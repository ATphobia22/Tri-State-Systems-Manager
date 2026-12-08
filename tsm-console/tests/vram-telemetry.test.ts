import { describe, expect, it, vi } from 'vitest';
import {
  DEFAULT_GPU_MEMORY_BUDGET_BYTES,
  captureTelemetry,
  estimateSceneGpuMemoryBytes,
  estimateBabylonSceneGpuMemoryBytes,
  evaluateDegradation,
  getVramUsage,
  VramTelemetryMonitor,
} from '../src/lib/vram-telemetry';
import { decodeStateWord, encodeStateWord } from '../src/lib/state-word-codec';

const BASE_WORD = encodeStateWord({ B: 2, D: 3, C: 3, T: 3, S: 3 });

describe('TSM GPU memory budget telemetry', () => {
  it('never reports JavaScript heap usage as physical VRAM', async () => {
    expect(await getVramUsage()).toBeNull();
    const snapshot = await captureTelemetry(() => 64, 1024);
    expect(snapshot.vramUsageRatio).toBeNull();
    expect(snapshot.gpuMemoryEstimateBytes).toBe(64);
    expect(snapshot.gpuMemoryPressureRatio).toBeCloseTo(0.0625);
    expect(snapshot.gpuMemoryBudgetBytes).toBe(1024);
  });

  it('returns unknown when no inspectable scene graph is available', () => {
    expect(estimateSceneGpuMemoryBytes(null)).toBeNull();
    expect(estimateSceneGpuMemoryBytes({})).toBeNull();
  });

  it('counts unique geometry backing buffers and texture payloads once', () => {
    const geometryBuffer = new Float32Array(30);
    const indexBuffer = new Uint16Array(6);
    const imageBuffer = new Uint8Array(4 * 4 * 4);
    const texture = { isTexture: true, image: { data: imageBuffer, width: 4, height: 4 }, generateMipmaps: false };
    const geometry = {
      attributes: { position: { array: geometryBuffer }, normal: { array: geometryBuffer } },
      index: { array: indexBuffer },
    };
    const scene = { traverse(callback: (node: unknown) => void) { callback({ geometry, material: { map: texture, normalMap: texture } }); } };
    expect(estimateSceneGpuMemoryBytes(scene)).toBe(geometryBuffer.byteLength + indexBuffer.byteLength + imageBuffer.byteLength);
  });

  it('uses a conservative full mip-chain estimate for browser image objects', () => {
    const scene = { traverse(callback: (node: unknown) => void) {
      callback({ material: { map: { isTexture: true, image: { width: 4, height: 4 }, generateMipmaps: true } } });
    } };
    expect(estimateSceneGpuMemoryBytes(scene)).toBe(4 * 4 * 4 + 2 * 2 * 4 + 1 * 1 * 4);
  });

  it('counts scene environment, background, morph, instanced, and skeleton GPU resources', () => {
    const environment = { isTexture: true, image: { width: 8, height: 4 }, generateMipmaps: false };
    const background = { isTexture: true, image: { width: 2, height: 2 }, generateMipmaps: false };
    const boneTexture = { isTexture: true, image: { width: 4, height: 4 }, generateMipmaps: false };
    const morphBuffer = new Float32Array(9);
    const instanceBuffer = new Float32Array(16 * 3);
    const scene = {
      environment,
      background,
      traverse(callback: (node: unknown) => void) {
        callback({
          geometry: { morphAttributes: { position: [{ array: morphBuffer }] } },
          instanceMatrix: { array: instanceBuffer },
          skeleton: { boneTexture },
        });
      },
    };
    expect(estimateSceneGpuMemoryBytes(scene)).toBe(
      8 * 4 * 4 + 2 * 2 * 4 + 4 * 4 * 4 + morphBuffer.byteLength + instanceBuffer.byteLength,
    );
  });

  it('estimates Babylon mesh, thin-instance, texture, and scene-environment allocations', () => {
    const positions = new Float32Array(9);
    const indices = new Uint16Array(3);
    const instanceMatrices = new Float32Array(32);
    const internalTexture = { width: 4, height: 4, depth: 1, type: 0, isCube: false, is3D: false, mipLevelCount: 1 };
    const texture = {
      getSize: () => ({ width: 4, height: 4, depth: 1 }),
      getInternalTexture: () => internalTexture,
    };
    const mesh = {
      getVerticesDataKinds: () => ['position', 'normal'],
      getVerticesData: (kind: string) => kind === 'position' || kind === 'normal' ? positions : null,
      getIndices: () => indices,
      thinInstanceGetBuffer: (kind: string) => kind === 'matrix' ? instanceMatrices : null,
      material: { getActiveTextures: () => [texture] },
    };
    const scene = { meshes: [mesh], textures: [texture], environmentTexture: texture };
    expect(estimateBabylonSceneGpuMemoryBytes(scene)).toBe(
      positions.byteLength + indices.byteLength + instanceMatrices.byteLength + 4 * 4 * 4,
    );
  });

  it('counts Babylon morph-target and CPU skeleton animation buffers', () => {
    const morphPositions = new Float32Array(9);
    const morphNormals = new Float32Array(9);
    const boneMatrices = new Float32Array(32);
    const morphTarget = {
      getPositions: () => morphPositions,
      getNormals: () => morphNormals,
      getTangents: () => null,
      getUVs: () => null,
    };
    const mesh = {
      getVerticesDataKinds: () => [],
      getVerticesData: () => null,
      getIndices: () => null,
      morphTargetManager: { numTargets: 1, getTarget: () => morphTarget },
      skeleton: { boneTexture: null, getTransformMatrices: () => boneMatrices },
    };
    expect(estimateBabylonSceneGpuMemoryBytes({ meshes: [mesh] })).toBe(
      morphPositions.byteLength + morphNormals.byteLength + boneMatrices.byteLength,
    );
  });

  it('counts Babylon 2D-array texture layers', () => {
    const texture = {
      is2DArray: true,
      getSize: () => ({ width: 2, height: 2, depth: 3 }),
      getInternalTexture: () => ({ width: 2, height: 2, depth: 3, type: 0, is2DArray: true, mipLevelCount: 1 }),
    };
    expect(estimateBabylonSceneGpuMemoryBytes({ meshes: [], textures: [texture] })).toBe(2 * 2 * 3 * 4);
  });

  it('uses the correct per-channel byte width for float Babylon textures', () => {
    const texture = {
      getSize: () => ({ width: 2, height: 2, depth: 1 }),
      getInternalTexture: () => ({ width: 2, height: 2, depth: 1, type: 1, mipLevelCount: 1 }),
    };
    expect(estimateBabylonSceneGpuMemoryBytes({ meshes: [], textures: [texture] })).toBe(2 * 2 * 16);
  });

  it('fails closed when a compressed Babylon texture has no byte-size metadata', () => {
    const texture = {
      getSize: () => ({ width: 64, height: 64, depth: 1 }),
      getInternalTexture: () => ({ width: 64, height: 64, depth: 1, isCompressed: true, mipLevelCount: 1 }),
    };
    expect(estimateBabylonSceneGpuMemoryBytes({ meshes: [], textures: [texture] })).toBeNull();
  });

  it('estimates Babylon TransformNode tile roots through getChildMeshes', () => {
    const vertices = new Float32Array(12);
    const mesh = {
      getVerticesDataKinds: () => ['position'],
      getVerticesData: () => vertices,
      getIndices: () => null,
      getActiveMeshes: () => [],
      material: null,
    };
    const tileRoot = { getChildMeshes: () => [mesh] };
    expect(estimateBabylonSceneGpuMemoryBytes(tileRoot)).toBe(vertices.byteLength);
  });

  it('includes generated Babylon mip levels even when the internal texture reports one base level', () => {
    const texture = {
      generateMipMaps: true,
      getSize: () => ({ width: 4, height: 4, depth: 1 }),
      getInternalTexture: () => ({ width: 4, height: 4, depth: 1, type: 0, mipLevelCount: 1 }),
    };
    expect(estimateBabylonSceneGpuMemoryBytes({ meshes: [], textures: [texture] })).toBe(
      4 * 4 * 4 + 2 * 2 * 4 + 1 * 1 * 4,
    );
  });

  it('fails closed to unknown if scene traversal throws', () => {
    expect(estimateSceneGpuMemoryBytes({ traverse() { throw new Error('scene disposed'); } })).toBeNull();
  });

  it('degrades texture and components above the soft budget without changing B or D', async () => {
    const result = evaluateDegradation(BASE_WORD, await captureTelemetry(() => 900, 1000));
    expect(result.degraded).toBe(true);
    expect(decodeStateWord(result.degradedWord, 'B')).toBe(2);
    expect(decodeStateWord(result.degradedWord, 'D')).toBe(3);
    expect(decodeStateWord(result.degradedWord, 'C')).toBe(0);
    expect(decodeStateWord(result.degradedWord, 'T')).toBe(1);
    expect(decodeStateWord(result.degradedWord, 'S')).toBe(3);
  });

  it('degrades semantic payload independently under low bandwidth', () => {
    const result = evaluateDegradation(BASE_WORD, {
      vramUsageRatio: null, gpuMemoryEstimateBytes: null,
      gpuMemoryBudgetBytes: DEFAULT_GPU_MEMORY_BUDGET_BYTES,
      gpuMemoryPressureRatio: null, jsHeapPressureRatio: 0.99,
      bandwidthMbps: 2, timestamp: 1,
    });
    expect(result.degraded).toBe(true);
    expect(decodeStateWord(result.degradedWord, 'B')).toBe(2);
    expect(decodeStateWord(result.degradedWord, 'D')).toBe(3);
    expect(decodeStateWord(result.degradedWord, 'S')).toBe(1);
    expect(decodeStateWord(result.degradedWord, 'T')).toBe(3);
  });

  it('updates the GPU application budget while the monitor is running', async () => {
    vi.useFakeTimers();
    try {
      const snapshots: number[] = [];
      const degradation: boolean[] = [];
      const monitor = new VramTelemetryMonitor(
        100,
        (degraded, telemetry) => {
          degradation.push(degraded);
          snapshots.push(telemetry.gpuMemoryBudgetBytes);
        },
        () => 900,
        1000,
      );
      monitor.start();
      await vi.advanceTimersByTimeAsync(100);
      monitor.setGpuMemoryBudgetBytes(2000);
      await vi.advanceTimersByTimeAsync(100);
      expect(snapshots).toEqual([1000, 2000]);
      expect(degradation).toEqual([true, false]);
      monitor.stop();
    } finally {
      vi.useRealTimers();
    }
  });

  it('stops its sampling interval without emitting later telemetry callbacks', async () => {
    vi.useFakeTimers();
    try {
      const changes: boolean[] = [];
      const monitor = new VramTelemetryMonitor(100, (degraded) => changes.push(degraded), () => 900, 1000);
      monitor.start();
      await vi.advanceTimersByTimeAsync(100);
      expect(changes).toEqual([true]);
      monitor.stop();
      await vi.advanceTimersByTimeAsync(300);
      expect(changes).toEqual([true]);
    } finally {
      vi.useRealTimers();
    }
  });

  it('does not infer GPU pressure from JavaScript heap pressure', () => {
    const result = evaluateDegradation(BASE_WORD, {
      vramUsageRatio: null, gpuMemoryEstimateBytes: null,
      gpuMemoryBudgetBytes: DEFAULT_GPU_MEMORY_BUDGET_BYTES,
      gpuMemoryPressureRatio: null, jsHeapPressureRatio: 0.99,
      bandwidthMbps: null, timestamp: 1,
    });
    expect(result.degraded).toBe(false);
    expect(result.degradedWord).toBe(BASE_WORD);
  });
});
