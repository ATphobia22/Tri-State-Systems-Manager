import { NullEngine } from '@babylonjs/core/Engines/nullEngine.js';
import { Scene } from '@babylonjs/core/scene.js';
import { describe, expect, it } from 'vitest';
import { createTsmBabylonTilesRenderer } from '../src/lib/babylon-tiles-renderer';
import { Wgs84RegionBoundingSphere, wgs84GeodeticToEcef } from '../src/lib/babylon-geospatial';
import { DEFAULT_GPU_MEMORY_BUDGET_BYTES } from '../src/lib/vram-telemetry';

describe('TSM Babylon 3D Tiles adapter', () => {
  it('replaces unsupported WGS84 region bounds with a conservative ECEF sphere', () => {
    const engine = new NullEngine();
    const scene = new Scene(engine);
    scene.useRightHandedSystem = true;
    const { renderer, disposeCompatibility } = createTsmBabylonTilesRenderer(
      'https://example.invalid/tileset.json',
      scene,
    );
    try {
      const tile = {
        boundingVolume: {
          region: [
            -1.5374391870931268,
            0.6559489171131412,
            -1.53038276429761,
            0.6640544002945509,
            0,
            500,
          ],
        },
        children: [],
      };
      const internals = renderer as unknown as {
        preprocessNode: (tile: unknown, tilesetDirectory: string, parentTile: unknown) => void;
      };
      internals.preprocessNode(tile, '', null);
      const bounds = (tile as typeof tile & { engineData: { boundingVolume: unknown } }).engineData.boundingVolume;
      expect(bounds).toBeInstanceOf(Wgs84RegionBoundingSphere);
      const center = wgs84GeodeticToEcef(-1.5339, 0.6600, 250);
      expect((bounds as Wgs84RegionBoundingSphere).distanceToPoint(center)).toBe(0);
    } finally {
      disposeCompatibility();
      renderer.dispose();
      scene.dispose();
      engine.dispose();
    }
  });

  it('applies a caller-selected application budget to the isolated tile cache', () => {
    const engine = new NullEngine();
    const scene = new Scene(engine);
    scene.useRightHandedSystem = true;
    const { renderer, disposeCompatibility } = createTsmBabylonTilesRenderer(
      'https://example.invalid/tileset.json',
      scene,
      1024,
      4096,
    );
    try {
      expect(renderer.lruCache.maxBytesSize).toBe(Math.floor(4096 * 0.6));
      expect(renderer.lruCache.minBytesSize).toBe(Math.floor(renderer.lruCache.maxBytesSize * 0.75));
      expect(renderer.lruCache.maxSize).toBe(512);
      expect(renderer.lruCache.minSize).toBe(384);
    } finally {
      disposeCompatibility();
      renderer.dispose();
      scene.dispose();
      engine.dispose();
    }
  });

  it('installs an isolated byte-budgeted cache and per-tile memory accounting plugin', () => {
    const engine = new NullEngine();
    const scene = new Scene(engine);
    scene.useRightHandedSystem = true;
    const { renderer, disposeCompatibility } = createTsmBabylonTilesRenderer(
      'https://example.invalid/tileset.json',
      scene,
      1024,
    );
    try {
      expect(renderer.errorTarget).toBe(20);
      expect(renderer.lruCache.maxBytesSize).toBe(Math.floor(DEFAULT_GPU_MEMORY_BUDGET_BYTES * 0.6));
      expect(renderer.lruCache.minBytesSize).toBe(Math.floor(renderer.lruCache.maxBytesSize * 0.75));
      expect(renderer.lruCache.maxSize).toBe(2048);
      expect(renderer.lruCache.minSize).toBe(1536);
      const plugin = renderer.getPluginByName('TSMBabylonMemoryAccounting') as {
        calculateBytesUsed: (tile: unknown, tileScene: unknown) => number;
      };
      expect(plugin.calculateBytesUsed({}, { meshes: [] })).toBe(0);
      const positions = new Float32Array(9);
      const mesh = {
        getVerticesDataKinds: () => ['position'],
        getVerticesData: () => positions,
        getIndices: () => null,
      };
      expect(plugin.calculateBytesUsed({}, { getChildMeshes: () => [mesh] })).toBe(positions.byteLength);
      expect(plugin.calculateBytesUsed({}, null)).toBe(1024);
    } finally {
      disposeCompatibility();
      renderer.dispose();
      scene.dispose();
      engine.dispose();
    }
  });
});
