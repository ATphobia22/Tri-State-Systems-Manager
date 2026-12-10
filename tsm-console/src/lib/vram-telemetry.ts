/**
 * TSM GPU allocation telemetry and orthogonal state-word degradation.
 * Browser APIs do not expose physical VRAM. The live scene is measured as an
 * estimated geometry/texture payload against an explicit TSM app budget.
 * This is not a hardware VRAM reading and never uses JS heap as a proxy.
 */
import { decodeStateWord, encodeStateWord, type StateWordValues } from './state-word-codec';

export const DEFAULT_GPU_MEMORY_BUDGET_BYTES = 512 * 1024 * 1024;
export const GPU_MEMORY_SOFT_LIMIT_RATIO = 0.85;
export const LOW_BANDWIDTH_THRESHOLD_MBPS = 10;

export interface TelemetrySnapshot {
  /** @deprecated Physical VRAM is not exposed by browser APIs; always null here. */
  vramUsageRatio: number | null;
  gpuMemoryEstimateBytes: number | null;
  /** Explicit application budget, not physical VRAM capacity. */
  gpuMemoryBudgetBytes: number;
  gpuMemoryPressureRatio: number | null;
  /** Diagnostic only; never used as a GPU memory signal. */
  jsHeapPressureRatio: number | null;
  bandwidthMbps: number | null;
  timestamp: number;
}

export interface DegradationResult {
  originalWord: number;
  degradedWord: number;
  degraded: boolean;
  reasons: string[];
}

type SceneLike = { traverse?: (callback: (node: unknown) => void) => void };
type TextureLike = {
  isTexture?: boolean;
  image?: unknown;
  source?: { data?: unknown };
  mipmaps?: unknown[];
  generateMipmaps?: boolean;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function assertPositiveSafeInteger(value: number, label: string): void {
  if (!Number.isSafeInteger(value) || value <= 0) {
    throw new RangeError(`${label} must be a positive safe integer`);
  }
}

function dimensions(value: unknown): { width: number; height: number } | null {
  if (!isRecord(value)) return null;
  const width = Number(value.width);
  const height = Number(value.height);
  if (!Number.isSafeInteger(width) || !Number.isSafeInteger(height) || width <= 0 || height <= 0) return null;
  return { width, height };
}

/** Conservative estimate of unique geometry buffers and texture payloads in a Three.js scene. */
export function estimateSceneGpuMemoryBytes(root: unknown): number | null {
  if (!isRecord(root) || typeof root.traverse !== 'function') return null;
  const seenBuffers = new Set<object>();
  const seenTextures = new Set<object>();
  const seenObjects = new Set<object>();
  let totalBytes = 0;

  const addView = (value: unknown): void => {
    if (!ArrayBuffer.isView(value)) return;
    const view = value as ArrayBufferView;
    const backing = view.buffer as object;
    if (seenBuffers.has(backing)) return;
    seenBuffers.add(backing);
    totalBytes += view.buffer.byteLength;
  };

  const addImage = (image: unknown): void => {
    if (ArrayBuffer.isView(image)) {
      addView(image);
      return;
    }
    if (Array.isArray(image)) {
      for (const face of image) addImage(face);
      return;
    }
    if (!isRecord(image)) return;
    if ('data' in image && ArrayBuffer.isView(image.data)) {
      addView(image.data);
      return;
    }
    const size = dimensions(image);
    if (size) totalBytes += size.width * size.height * 4;
  };

  const addTexture = (value: unknown): void => {
    if (!isRecord(value) || value.isTexture !== true || seenTextures.has(value)) return;
    seenTextures.add(value);
    const texture = value as TextureLike;
    const image = texture.image ?? texture.source?.data;
    if (Array.isArray(texture.mipmaps) && texture.mipmaps.length > 0) {
      for (const mip of texture.mipmaps) addImage(mip);
      if (image && texture.mipmaps.every((mip) => isRecord(mip) && 'data' in mip)) return;
      if (image && !ArrayBuffer.isView(image)) addImage(image);
      return;
    }
    addImage(image);
    if (texture.generateMipmaps === true) {
      const size = dimensions(image);
      if (size) {
        let width = size.width;
        let height = size.height;
        while (width > 1 || height > 1) {
          width = Math.max(1, Math.floor(width / 2));
          height = Math.max(1, Math.floor(height / 2));
          totalBytes += width * height * 4;
        }
      }
    }
  };

  const addAttribute = (attribute: unknown): void => {
    if (!isRecord(attribute)) return;
    addView(attribute.array);
    if (isRecord(attribute.data)) addView(attribute.data.array);
  };

  const scanTextures = (value: unknown, depth: number): void => {
    if (depth > 5 || !isRecord(value) || seenObjects.has(value)) return;
    if (value.isTexture === true) {
      addTexture(value);
      return;
    }
    seenObjects.add(value);
    for (const child of Object.values(value)) {
      if (Array.isArray(child)) {
        for (const item of child) scanTextures(item, depth + 1);
      } else if (isRecord(child)) {
        scanTextures(child, depth + 1);
      }
    }
  };

  try {
    // Scene-level IBL and textured backgrounds are GPU allocations too, even
    // though they are not attached to an individual mesh material.
    scanTextures(root.environment, 0);
    scanTextures(root.background, 0);
    (root as SceneLike).traverse?.((candidate: unknown) => {
      if (!isRecord(candidate)) return;
      const geometry = candidate.geometry;
      if (isRecord(geometry)) {
        const attributes = isRecord(geometry.attributes) ? Object.values(geometry.attributes) : [];
        for (const attribute of attributes) addAttribute(attribute);
        if (isRecord(geometry.index)) addView(geometry.index.array);
        if (isRecord(geometry.morphAttributes)) {
          for (const morphSet of Object.values(geometry.morphAttributes)) {
            const morphAttributes = Array.isArray(morphSet) ? morphSet : [morphSet];
            for (const attribute of morphAttributes) addAttribute(attribute);
          }
        }
      }
      // Instanced geometry and skeleton animation allocate buffers/textures
      // outside BufferGeometry.attributes and material texture properties.
      addAttribute(candidate.instanceMatrix);
      addAttribute(candidate.instanceColor);
      scanTextures(candidate.skeleton, 0);
      const materials = Array.isArray(candidate.material)
        ? candidate.material
        : candidate.material ? [candidate.material] : [];
      for (const material of materials) scanTextures(material, 0);
    });
  } catch {
    return null;
  }
  return Number.isSafeInteger(totalBytes) && totalBytes >= 0 ? totalBytes : null;
}

type BabylonTextureLike = {
  getSize?: () => unknown;
  getInternalTexture?: () => unknown;
  generateMipMaps?: boolean;
  isCube?: boolean;
  is3D?: boolean;
  is2DArray?: boolean;
};

function numericArrayBytes(value: unknown): number {
  if (ArrayBuffer.isView(value)) return (value as ArrayBufferView).byteLength;
  if (Array.isArray(value) && value.every((item) => typeof item === 'number')) return value.length * 4;
  return 0;
}

/**
 * Estimate Babylon.js scene geometry/texture payload without pretending to
 * read physical VRAM. Unknown compressed texture sizes fail closed to null.
 */
export function estimateBabylonSceneGpuMemoryBytes(scene: unknown): number | null {
  if (!isRecord(scene)) return null;
  let meshes: unknown[] | null = null;
  try {
    if (Array.isArray(scene.meshes)) {
      meshes = scene.meshes;
    } else if (typeof scene.getMeshes === 'function') {
      meshes = (scene.getMeshes as () => unknown[])();
    } else if (typeof scene.getChildMeshes === 'function') {
      meshes = (scene.getChildMeshes as (directDescendantsOnly?: boolean) => unknown[])(false);
    }
  } catch {
    return null;
  }
  if (!Array.isArray(meshes)) return null;

  const seenBuffers = new Set<object>();
  const seenTextureObjects = new Set<object>();
  const seenTextures = new Set<object>();
  let totalBytes = 0;
  let unknownAllocation = false;

  const addArray = (value: unknown): void => {
    if (ArrayBuffer.isView(value)) {
      const view = value as ArrayBufferView;
      const backing = view.buffer as object;
      if (seenBuffers.has(backing)) return;
      seenBuffers.add(backing);
      totalBytes += view.buffer.byteLength;
      return;
    }
    totalBytes += numericArrayBytes(value);
  };

  const readTextureSize = (value: unknown): { width: number; height: number; depth: number } | null => {
    if (!isRecord(value)) return null;
    const width = Number(value.width);
    const height = Number(value.height);
    const depth = Number(value.depth ?? 1);
    if (![width, height, depth].every(Number.isSafeInteger) || width <= 0 || height <= 0 || depth <= 0) return null;
    return { width, height, depth };
  };

  const addTexture = (value: unknown): void => {
    if (!isRecord(value) || seenTextureObjects.has(value)) return;
    seenTextureObjects.add(value);
    const texture = value as BabylonTextureLike;
    let internal: unknown = null;
    try {
      internal = texture.getInternalTexture?.() ?? null;
    } catch {
      unknownAllocation = true;
      return;
    }
    const identity = isRecord(internal) ? internal : value;
    if (seenTextures.has(identity)) return;
    seenTextures.add(identity);

    let size: { width: number; height: number; depth: number } | null = null;
    try {
      size = readTextureSize(internal) ?? readTextureSize(texture.getSize?.());
    } catch {
      unknownAllocation = true;
      return;
    }
    if (!size) {
      unknownAllocation = true;
      return;
    }
    if (isRecord(internal) && internal.isCompressed === true && typeof internal.byteSize !== 'number') {
      unknownAllocation = true;
      return;
    }

    const textureType = isRecord(internal) ? Number(internal.type) : 0;
    const bytesPerChannel = !Number.isFinite(textureType) || textureType === 0 ? 1 : textureType === 2 ? 2 : 4;
    const cube = texture.isCube === true || (isRecord(internal) && internal.isCube === true);
    const layeredTexture = texture.is3D === true || texture.is2DArray === true ||
      (isRecord(internal) && (internal.is3D === true || internal.is2DArray === true));
    const depth = layeredTexture ? size.depth : 1;
    const faces = cube ? 6 : 1;
    const explicitBytes = isRecord(internal) && typeof internal.byteSize === 'number' &&
      Number.isSafeInteger(internal.byteSize) && internal.byteSize >= 0 ? internal.byteSize : null;
    if (explicitBytes !== null) {
      totalBytes += explicitBytes;
      return;
    }

    let width = size.width;
    let height = size.height;
    let mipDepth = depth;
    const reportedMipLevels = isRecord(internal) && Number.isSafeInteger(internal.mipLevelCount)
      ? Number(internal.mipLevelCount)
      : 1;
    const mipLevelCount = reportedMipLevels > 1
      ? reportedMipLevels
      : texture.generateMipMaps === true ? 0 : 1;
    const addMip = (): void => {
      totalBytes += width * height * mipDepth * faces * 4 * bytesPerChannel;
      width = Math.max(1, Math.floor(width / 2));
      height = Math.max(1, Math.floor(height / 2));
      mipDepth = Math.max(1, Math.floor(mipDepth / 2));
    };
    if (mipLevelCount > 1) {
      for (let level = 0; level < mipLevelCount; level++) addMip();
    } else if (mipLevelCount === 0) {
      while (true) {
        const terminalLevel = width === 1 && height === 1 && mipDepth === 1;
        addMip();
        if (terminalLevel) break;
      }
    } else {
      addMip();
    }
  };

  const addThinInstanceBuffer = (mesh: Record<string, unknown>, kind: string): void => {
    if (typeof mesh.thinInstanceGetBuffer !== 'function') return;
    try {
      const buffer = (mesh.thinInstanceGetBuffer as (name: string) => unknown)(kind);
      if (isRecord(buffer) && typeof buffer.getData === 'function') {
        addArray((buffer.getData as () => unknown)());
      } else {
        addArray(buffer);
      }
    } catch {
      unknownAllocation = true;
    }
  };

  try {
    addTexture(scene.environmentTexture);
    for (const texture of Array.isArray(scene.textures) ? scene.textures : []) addTexture(texture);
    for (const candidate of meshes) {
      if (!isRecord(candidate)) continue;
      if (typeof candidate.getVerticesDataKinds === 'function' && typeof candidate.getVerticesData === 'function') {
        const kinds = (candidate.getVerticesDataKinds as () => unknown[])();
        if (!Array.isArray(kinds)) {
          unknownAllocation = true;
        } else {
          for (const kind of kinds) {
            if (typeof kind !== 'string') continue;
            addArray((candidate.getVerticesData as (name: string) => unknown)(kind));
          }
        }
      }
      if (typeof candidate.getIndices === 'function') addArray((candidate.getIndices as () => unknown)());
      addThinInstanceBuffer(candidate, 'matrix');
      addThinInstanceBuffer(candidate, 'instanceColor');
      if (Array.isArray(candidate.instances)) totalBytes += candidate.instances.length * 16 * Float32Array.BYTES_PER_ELEMENT;

      const morphManager = candidate.morphTargetManager;
      if (isRecord(morphManager) && typeof morphManager.getTarget === 'function' &&
        Number.isSafeInteger(morphManager.numTargets)) {
        const targetCount = Number(morphManager.numTargets);
        for (let targetIndex = 0; targetIndex < targetCount; targetIndex++) {
          const target = (morphManager.getTarget as (index: number) => unknown)(targetIndex);
          if (!isRecord(target)) continue;
          for (const accessorName of ['getPositions', 'getNormals', 'getTangents', 'getUVs', 'getColors']) {
            const accessor = target[accessorName];
            if (typeof accessor === 'function') addArray((accessor as () => unknown).call(target));
          }
        }
      }

      if (isRecord(candidate.skeleton)) {
        addTexture(candidate.skeleton.boneTexture);
        if (!candidate.skeleton.boneTexture && typeof candidate.skeleton.getTransformMatrices === 'function') {
          addArray((candidate.skeleton.getTransformMatrices as (mesh: unknown) => unknown)(candidate));
        }
      }
      const material = candidate.material;
      if (isRecord(material) && typeof material.getActiveTextures === 'function') {
        const textures = (material.getActiveTextures as () => unknown[])();
        if (Array.isArray(textures)) for (const texture of textures) addTexture(texture);
      }
    }
  } catch {
    return null;
  }
  return !unknownAllocation && Number.isSafeInteger(totalBytes) && totalBytes >= 0 ? totalBytes : null;
}

/** Physical VRAM usage is unavailable in the current browser platform. */
export async function getVramUsage(): Promise<number | null> {
  return null;
}

/** JavaScript heap pressure is diagnostic only; it is not a GPU memory measurement. */
export function getJsHeapPressureRatio(): number | null {
  if (typeof performance === 'undefined') return null;
  const memory = (performance as Performance & {
    memory?: { usedJSHeapSize?: number; jsHeapSizeLimit?: number };
  }).memory;
  const used = memory?.usedJSHeapSize;
  const limit = memory?.jsHeapSizeLimit;
  if (typeof used !== 'number' || typeof limit !== 'number' || !Number.isFinite(used) ||
      !Number.isFinite(limit) || used < 0 || limit <= 0) return null;
  return used / limit;
}

export function getBandwidthEstimate(): number | null {
  if (typeof navigator === 'undefined') return null;
  const connection = (navigator as Navigator & { connection?: { downlink?: number } }).connection;
  const downlink = connection?.downlink;
  return typeof downlink === 'number' && Number.isFinite(downlink) && downlink >= 0 ? downlink : null;
}

export async function captureTelemetry(
  getGpuMemoryEstimate: (() => number | null) | undefined = undefined,
  gpuMemoryBudgetBytes = DEFAULT_GPU_MEMORY_BUDGET_BYTES,
): Promise<TelemetrySnapshot> {
  assertPositiveSafeInteger(gpuMemoryBudgetBytes, 'gpuMemoryBudgetBytes');
  let gpuMemoryEstimateBytes: number | null = null;
  if (getGpuMemoryEstimate) {
    try {
      const estimate = getGpuMemoryEstimate();
      if (typeof estimate === 'number' && Number.isSafeInteger(estimate) && estimate >= 0) {
        gpuMemoryEstimateBytes = estimate;
      }
    } catch {
      gpuMemoryEstimateBytes = null;
    }
  }
  return {
    vramUsageRatio: null,
    gpuMemoryEstimateBytes,
    gpuMemoryBudgetBytes,
    gpuMemoryPressureRatio: gpuMemoryEstimateBytes === null ? null : gpuMemoryEstimateBytes / gpuMemoryBudgetBytes,
    jsHeapPressureRatio: getJsHeapPressureRatio(),
    bandwidthMbps: getBandwidthEstimate(),
    timestamp: Date.now(),
  };
}

export function evaluateDegradation(stateWord: number, telemetry: TelemetrySnapshot): DegradationResult {
  const state: StateWordValues = {
    B: decodeStateWord(stateWord, 'B'),
    D: decodeStateWord(stateWord, 'D'),
    C: decodeStateWord(stateWord, 'C'),
    T: decodeStateWord(stateWord, 'T'),
    S: decodeStateWord(stateWord, 'S'),
  };
  const reasons: string[] = [];
  let degraded = false;
  const gpuPressure = telemetry.gpuMemoryPressureRatio ?? telemetry.vramUsageRatio;
  if (gpuPressure !== null && Number.isFinite(gpuPressure) && gpuPressure > GPU_MEMORY_SOFT_LIMIT_RATIO) {
    if (state.T > 1) {
      state.T = 1;
      degraded = true;
      reasons.push(`Estimated GPU payload ${(gpuPressure * 100).toFixed(0)}% of TSM budget > 85%: T→1`);
    }
    if (state.C > 0) {
      state.C = 0;
      degraded = true;
      reasons.push('Estimated GPU payload pressure: C→0');
    }
  }
  const bandwidth = telemetry.bandwidthMbps;
  if (bandwidth !== null && Number.isFinite(bandwidth) && bandwidth >= 0 &&
      bandwidth < LOW_BANDWIDTH_THRESHOLD_MBPS && state.S > 1) {
    state.S = 1;
    degraded = true;
    reasons.push(`Bandwidth ${bandwidth.toFixed(1)} Mbps < 10: S→1`);
  }
  return {
    originalWord: stateWord,
    degradedWord: degraded ? encodeStateWord(state) : stateWord,
    degraded,
    reasons,
  };
}

/** Periodic monitor with single-flight sampling and deterministic teardown. */
export class VramTelemetryMonitor {
  private intervalId: ReturnType<typeof setInterval> | null = null;
  private inFlight = false;
  private generation = 0;

  constructor(
    private readonly checkIntervalMs = 5000,
    private readonly onDegradationChange?: (degraded: boolean, telemetry: TelemetrySnapshot) => void,
    private readonly getGpuMemoryEstimate?: () => number | null,
    private gpuMemoryBudgetBytes = DEFAULT_GPU_MEMORY_BUDGET_BYTES,
  ) {
    assertPositiveSafeInteger(checkIntervalMs, 'checkIntervalMs');
    assertPositiveSafeInteger(gpuMemoryBudgetBytes, 'gpuMemoryBudgetBytes');
  }

  setGpuMemoryBudgetBytes(bytes: number): void {
    assertPositiveSafeInteger(bytes, 'gpuMemoryBudgetBytes');
    this.gpuMemoryBudgetBytes = bytes;
  }

  start(): void {
    if (this.intervalId !== null) return;
    const generation = ++this.generation;
    this.intervalId = setInterval(async () => {
      if (this.inFlight || generation !== this.generation) return;
      this.inFlight = true;
      try {
        const telemetry = await captureTelemetry(this.getGpuMemoryEstimate, this.gpuMemoryBudgetBytes);
        if (generation !== this.generation) return;
        const pressure = telemetry.gpuMemoryPressureRatio;
        const degraded = (pressure !== null && pressure > GPU_MEMORY_SOFT_LIMIT_RATIO) ||
          (telemetry.bandwidthMbps !== null && telemetry.bandwidthMbps < LOW_BANDWIDTH_THRESHOLD_MBPS);
        this.onDegradationChange?.(degraded, telemetry);
      } catch {
        if (generation === this.generation) {
          this.onDegradationChange?.(false, {
            vramUsageRatio: null,
            gpuMemoryEstimateBytes: null,
            gpuMemoryBudgetBytes: this.gpuMemoryBudgetBytes,
            gpuMemoryPressureRatio: null,
            jsHeapPressureRatio: getJsHeapPressureRatio(),
            bandwidthMbps: null,
            timestamp: Date.now(),
          });
        }
      } finally {
        if (generation === this.generation) this.inFlight = false;
      }
    }, this.checkIntervalMs);
  }

  stop(): void {
    this.generation += 1;
    if (this.intervalId !== null) {
      clearInterval(this.intervalId);
      this.intervalId = null;
    }
    this.inFlight = false;
  }
}
