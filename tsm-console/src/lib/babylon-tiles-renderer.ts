import { TilesRenderer as BabylonTilesRenderer } from '3d-tiles-renderer/babylonjs';
import { TilesFadePlugin } from '3d-tiles-renderer/babylonjs/plugins';
import { ImplicitTilingPlugin } from '3d-tiles-renderer/core/plugins';
import { LRUCache } from '3d-tiles-renderer/core';
import type { Scene } from '@babylonjs/core/scene.js';
import { DEFAULT_GPU_MEMORY_BUDGET_BYTES, estimateBabylonSceneGpuMemoryBytes } from './vram-telemetry';
import { Wgs84RegionBoundingSphere, type Wgs84Region } from './babylon-geospatial';

export const UNKNOWN_BABYLON_TILE_ESTIMATE_BYTES = 128 * 1024 * 1024;

type TileLike = {
  boundingVolume?: { region?: readonly number[] };
  engineData?: { boundingVolume?: unknown; scene?: unknown };
};
type PreprocessNode = (this: RendererInternals, tile: unknown, tilesetDirectory: string, parentTile?: unknown) => void;
type RendererInternals = {
  preprocessNode: PreprocessNode;
};

export type TSMBabylonTilesRenderer = BabylonTilesRenderer & {
  errorTarget: number;
};

export function createTsmBabylonTilesRenderer(
  tilesetUrl: string,
  scene: Scene,
  unknownTileEstimateBytes = UNKNOWN_BABYLON_TILE_ESTIMATE_BYTES,
  gpuMemoryBudgetBytes = DEFAULT_GPU_MEMORY_BUDGET_BYTES,
): { renderer: TSMBabylonTilesRenderer; disposeCompatibility: () => void } {
  if (!Number.isSafeInteger(unknownTileEstimateBytes) || unknownTileEstimateBytes <= 0) {
    throw new RangeError('Unknown Babylon tile estimate must be a positive safe integer');
  }
  if (!Number.isSafeInteger(gpuMemoryBudgetBytes) || gpuMemoryBudgetBytes <= 0) {
    throw new RangeError('Babylon GPU memory budget must be a positive safe integer');
  }

  const renderer = new BabylonTilesRenderer(tilesetUrl, scene) as TSMBabylonTilesRenderer;
  renderer.errorTarget = 20;
  renderer.lruCache = new LRUCache();
  renderer.lruCache.maxBytesSize = Math.floor(gpuMemoryBudgetBytes * 0.6);
  renderer.lruCache.minBytesSize = Math.floor(renderer.lruCache.maxBytesSize * 0.75);
  const maxTileCount = Math.max(512, Math.min(4_000, Math.floor(gpuMemoryBudgetBytes / (256 * 1024))));
  renderer.lruCache.maxSize = maxTileCount;
  renderer.lruCache.minSize = Math.floor(maxTileCount * 0.75);
  renderer.registerPlugin(new ImplicitTilingPlugin());
  renderer.registerPlugin(new TilesFadePlugin({ fadeDuration: 250 }));

  const internals = renderer as unknown as RendererInternals;
  const originalPreprocessNode = internals.preprocessNode;
  if (typeof originalPreprocessNode !== 'function') {
    renderer.dispose();
    throw new Error('Pinned 3D Tiles Renderer Babylon adapter does not expose preprocessNode');
  }

  const wrappedPreprocessNode: PreprocessNode = function (this: RendererInternals, tile, tilesetDirectory, parentTile): void {
    originalPreprocessNode.call(this, tile, tilesetDirectory, parentTile);
    const typedTile = tile as TileLike;
    const region = typedTile.boundingVolume?.region;
    if (!region) return;
    if (!typedTile.engineData) {
      throw new Error('Babylon tile preprocessing did not initialize engineData');
    }
    typedTile.engineData.boundingVolume = new Wgs84RegionBoundingSphere(region as Wgs84Region);
  };
  internals.preprocessNode = wrappedPreprocessNode;

  const memoryAccountingPlugin = {
    name: 'TSMBabylonMemoryAccounting',
    calculateBytesUsed(_tile: unknown, tileScene: unknown): number {
      return estimateBabylonSceneGpuMemoryBytes(tileScene) ?? unknownTileEstimateBytes;
    },
  };
  renderer.registerPlugin(memoryAccountingPlugin);

  let disposed = false;
  const disposeCompatibility = (): void => {
    if (disposed) return;
    disposed = true;
    internals.preprocessNode = originalPreprocessNode;
    renderer.unregisterPlugin(memoryAccountingPlugin);
  };

  return { renderer, disposeCompatibility };
}
