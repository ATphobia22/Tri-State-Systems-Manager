import { NullEngine } from '@babylonjs/core/Engines/nullEngine.js';
import { Scene } from '@babylonjs/core/scene.js';
import { describe, expect, it } from 'vitest';
import { createTsmBabylonTilesRenderer } from '../src/lib/babylon-tiles-renderer';
import { DEFAULT_GPU_MEMORY_BUDGET_BYTES } from '../src/lib/vram-telemetry';

describe('TSM Babylon 3D Tiles adapter', () => {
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
      expect(renderer.lruCache.minBytesSize).toBe(Math.floor(4096 * 0.6 * 0.75));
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
      const plugin = renderer.getPluginByName('TSMBabylonMemoryAccounting') as {
        calculateBytesUsed: (tile: unknown, tileScene: unknown) => number;
      };
      expect(plugin.calculateBytesUsed({}, { meshes: [] })).toBe(0);
      expect(plugin.calculateBytesUsed({}, null)).toBe(1024);
    } finally {
      disposeCompatibility();
      renderer.dispose();
      scene.dispose();
      engine.dispose();
    }
  });
});
