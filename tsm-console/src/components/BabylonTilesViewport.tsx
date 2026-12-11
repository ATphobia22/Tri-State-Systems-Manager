import { useEffect, useRef, useState } from 'react';
import { Engine } from '@babylonjs/core/Engines/engine.js';
import { GeospatialCamera } from '@babylonjs/core/Cameras/geospatialCamera.js';
import { GeospatialClippingBehavior } from '@babylonjs/core/Behaviors/Cameras/geospatialClippingBehavior.js';
import { HemisphericLight } from '@babylonjs/core/Lights/hemisphericLight.js';
import { DirectionalLight } from '@babylonjs/core/Lights/directionalLight.js';
import { Color4 } from '@babylonjs/core/Maths/math.color.js';
import { Vector3 } from '@babylonjs/core/Maths/math.vector.js';
import type { AbstractMesh } from '@babylonjs/core/Meshes/abstractMesh.js';
import type { Material } from '@babylonjs/core/Materials/material.js';
import '@babylonjs/loaders/glTF/2.0/index.js';
import { createTsmBabylonTilesRenderer } from '../lib/babylon-tiles-renderer';
import { Wgs84RegionBoundingSphere, wgs84GeodeticToEcef } from '../lib/babylon-geospatial';
import {
  applyBabylonLightingPreset,
  BABYLON_CAMERA_PRESETS,
  createBuildingPresentationMaterials,
  type BuildingMaterialStyle,
  type BuildingPresentationMaterialSet,
} from '../lib/babylon-building-materials';
import { DEFAULT_GPU_MEMORY_BUDGET_BYTES, estimateBabylonSceneGpuMemoryBytes, VramTelemetryMonitor } from '../lib/vram-telemetry';

type TilesetDocument = {
  root?: {
    boundingVolume?: {
      region?: readonly [number, number, number, number, number, number];
    };
  };
};

type BabylonTilesViewportProps = {
  tilesetUrl: string;
  height?: number;
  gpuMemoryBudgetBytes?: number;
  hour?: number;
  cameraPresetId?: string;
  materialStyle?: BuildingMaterialStyle;
};

const sectionStyle = {
  position: 'relative' as const,
  width: '100%',
  minHeight: 360,
  overflow: 'hidden' as const,
  border: '1px solid #b9c9d6',
  borderRadius: 12,
  background: '#101c2a',
};

const canvasStyle = {
  display: 'block',
  width: '100%',
  height: '100%',
  minHeight: 360,
  touchAction: 'none' as const,
};

function getRegionCenter(region: readonly [number, number, number, number, number, number]): {
  longitude: number;
  latitude: number;
  height: number;
} {
  const [west, south, rawEast, north, minimumHeight, maximumHeight] = region;
  const east = rawEast < west ? rawEast + Math.PI * 2 : rawEast;
  return {
    longitude: (west + east) / 2,
    latitude: (south + north) / 2,
    height: (minimumHeight + maximumHeight) / 2,
  };
}

function applyPresentationMaterialToMeshes(
  meshes: readonly AbstractMesh[],
  style: BuildingMaterialStyle,
  materialSet: BuildingPresentationMaterialSet | null,
  originalMaterials: WeakMap<AbstractMesh, Material | null>,
): void {
  for (const mesh of meshes) {
    if (!originalMaterials.has(mesh)) {
      originalMaterials.set(mesh, mesh.material ?? null);
    }
    if (style === 'source-default' || !materialSet) {
      mesh.material = originalMaterials.get(mesh) ?? null;
      continue;
    }
    const lowerName = mesh.name.toLowerCase();
    mesh.material = lowerName.includes('roof') ? materialSet.roofMaterial : materialSet.wallMaterial;
  }
}

export default function BabylonTilesViewport({
  tilesetUrl,
  height = 520,
  gpuMemoryBudgetBytes = DEFAULT_GPU_MEMORY_BUDGET_BYTES,
  hour = 17,
  cameraPresetId = 'regional-overview',
  materialStyle = 'masonry-slate',
}: BabylonTilesViewportProps): JSX.Element {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const rendererRef = useRef<ReturnType<typeof createTsmBabylonTilesRenderer>['renderer'] | null>(null);
  const monitorRef = useRef<VramTelemetryMonitor | null>(null);
  const gpuBudgetRef = useRef(gpuMemoryBudgetBytes);
  const hourRef = useRef(hour);
  const materialStyleRef = useRef<BuildingMaterialStyle>(materialStyle);

  const sceneRef = useRef<import('@babylonjs/core/scene.js').Scene | null>(null);
  const cameraRef = useRef<GeospatialCamera | null>(null);
  const ambientLightRef = useRef<HemisphericLight | null>(null);
  const sunLightRef = useRef<DirectionalLight | null>(null);
  const upRef = useRef<Vector3 | null>(null);
  const regionCenterEcefRef = useRef<Vector3 | null>(null);
  const materialSetRef = useRef<BuildingPresentationMaterialSet | null>(null);
  const originalMaterialsRef = useRef<WeakMap<AbstractMesh, Material | null>>(new WeakMap());

  const [status, setStatus] = useState('Babylon.js viewport waiting for initialization');
  const [regionLoaded, setRegionLoaded] = useState(false);
  const [webglVersion, setWebglVersion] = useState<number | null>(null);
  const [cachedTileCount, setCachedTileCount] = useState(0);
  const [cacheLimitMiBState, setCacheLimitMiBState] = useState(Math.round(gpuMemoryBudgetBytes * 0.6 / (1024 * 1024)));

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    let disposed = false;
    let engine: Engine | null = null;
    let scene: import('@babylonjs/core/scene.js').Scene | null = null;
    let renderer: ReturnType<typeof createTsmBabylonTilesRenderer>['renderer'] | null = null;
    let disposeCompatibility: (() => void) | null = null;
    let monitor: VramTelemetryMonitor | null = null;
    let resizeObserver: ResizeObserver | null = null;
    let renderCallback: (() => void) | null = null;
    let renderObserver: import('@babylonjs/core/Misc/observable.js').Observer<import('@babylonjs/core/scene.js').Scene> | null = null;
    let resizeHandler: (() => void) | null = null;
    let contextLostHandler: ((event: Event) => void) | null = null;
    let contextRestoredHandler: (() => void) | null = null;
    let loadErrorHandler: ((event: { error: Error; url: string | URL }) => void) | null = null;

    const disposeResources = (): void => {
      resizeObserver?.disconnect();
      if (resizeHandler) window.removeEventListener('resize', resizeHandler);
      if (contextLostHandler) canvas.removeEventListener('webglcontextlost', contextLostHandler, false);
      if (contextRestoredHandler) canvas.removeEventListener('webglcontextrestored', contextRestoredHandler, false);
      monitor?.stop();
      if (scene && renderObserver) scene.onBeforeRenderObservable.remove(renderObserver);
      if (engine && renderCallback) engine.stopRenderLoop(renderCallback);
      if (renderer && loadErrorHandler) renderer.removeEventListener('load-error', loadErrorHandler);
      materialSetRef.current?.dispose();
      materialSetRef.current = null;
      disposeCompatibility?.();
      renderer?.dispose();
      scene?.dispose();
      engine?.dispose();
      resizeObserver = null;
      resizeHandler = null;
      monitor = null;
      monitorRef.current = null;
      rendererRef.current = null;
      sceneRef.current = null;
      cameraRef.current = null;
      ambientLightRef.current = null;
      sunLightRef.current = null;
      upRef.current = null;
      regionCenterEcefRef.current = null;
      renderObserver = null;
      renderer = null;
      disposeCompatibility = null;
      scene = null;
      engine = null;
    };

    const initialize = async (): Promise<void> => {
      setRegionLoaded(false);
      setStatus('Loading the source tileset and Babylon.js scene');
      const response = await fetch(tilesetUrl, { credentials: 'same-origin' });
      if (!response.ok) throw new Error('Tileset request failed with HTTP ' + response.status);
      const document = await response.json() as TilesetDocument;
      if (disposed) return;
      const region = document.root?.boundingVolume?.region;
      if (!region || region.length !== 6 || !region.every(Number.isFinite)) {
        throw new Error('Babylon preview requires a validated WGS84 root region bounding volume');
      }

      const center = getRegionCenter(region);
      const ecef = wgs84GeodeticToEcef(center.longitude, center.latitude, center.height);
      const bounds = new Wgs84RegionBoundingSphere(region);
      const up = new Vector3(
        Math.cos(center.latitude) * Math.cos(center.longitude),
        Math.cos(center.latitude) * Math.sin(center.longitude),
        Math.sin(center.latitude),
      );

      const createdEngine = new Engine(canvas, true, {
        useLargeWorldRendering: true,
        preserveDrawingBuffer: false,
        stencil: true,
        doNotHandleContextLost: false,
      });
      engine = createdEngine;
      setWebglVersion(createdEngine.version);
      if (createdEngine.version < 2) {
        throw new Error('WebGL2 is required for the Babylon 3D Tiles preview; this browser created a WebGL1 context.');
      }
      contextLostHandler = (event: Event): void => {
        event.preventDefault();
        setStatus('WebGL2 context lost; waiting for browser restoration');
      };
      contextRestoredHandler = (): void => {
        createdEngine.resize();
        renderer?.update();
        setStatus('WebGL2 context restored; resuming 3D Tiles rendering');
      };
      canvas.addEventListener('webglcontextlost', contextLostHandler, false);
      canvas.addEventListener('webglcontextrestored', contextRestoredHandler, false);
      createdEngine.setHardwareScalingLevel(1 / Math.max(1, Math.min(window.devicePixelRatio || 1, 2)));
      const { Scene } = await import('@babylonjs/core/scene.js');
      if (disposed) return;
      const createdScene = new Scene(createdEngine);
      scene = createdScene;
      sceneRef.current = createdScene;
      createdScene.useRightHandedSystem = true;
      createdScene.clearColor = new Color4(0.035, 0.065, 0.10, 1);

      const centerVec = new Vector3(ecef.x, ecef.y, ecef.z);
      regionCenterEcefRef.current = centerVec.clone();
      upRef.current = up;

      const camera = new GeospatialCamera('tsm-babylon-camera', createdScene, { planetRadius: 6_378_137 });
      camera.center = centerVec;
      camera.radius = Math.max(1_500, Math.min(100_000, bounds.radius * 2.1));
      camera.pitch = 0.65;
      camera.yaw = -0.25;
      camera.limits.radiusMin = 25;
      camera.limits.radiusMax = 500_000;
      camera.maxZ = 50_000_000;
      camera.addBehavior(new GeospatialClippingBehavior());
      camera.attachControl(true);
      cameraRef.current = camera;

      const ambient = new HemisphericLight('tsm-babylon-ambient', up, createdScene);
      ambient.intensity = 0.9;
      ambientLightRef.current = ambient;

      const sun = new DirectionalLight('tsm-babylon-sun', up.scale(-1), createdScene);
      sunLightRef.current = sun;
      applyBabylonLightingPreset(createdScene, ambient, sun, up, hourRef.current);

      if (materialStyleRef.current !== 'source-default') {
        materialSetRef.current = createBuildingPresentationMaterials(createdScene, materialStyleRef.current);
      }

      const created = createTsmBabylonTilesRenderer(tilesetUrl, createdScene, undefined, gpuBudgetRef.current);
      renderer = created.renderer;
      rendererRef.current = renderer;
      disposeCompatibility = created.disposeCompatibility;
      loadErrorHandler = (event) => setStatus('Babylon tile load failed: ' + event.url + ' · ' + event.error.message);
      renderer.addEventListener('load-error', loadErrorHandler);

      let frame = 0;
      renderObserver = createdScene.onBeforeRenderObservable.add(() => {
        try {
          renderer?.update();
          frame += 1;
          if (frame % 30 === 0 && materialStyleRef.current !== 'source-default') {
            applyPresentationMaterialToMeshes(
              createdScene.meshes,
              materialStyleRef.current,
              materialSetRef.current,
              originalMaterialsRef.current,
            );
          }
          if ((frame === 15 || frame % 30 === 0) && renderer) {
            const cache = renderer.lruCache as unknown as {
              cachedBytes: number;
              itemSet: Map<unknown, unknown>;
              maxBytesSize: number;
              maxSize: number;
              isFull: () => boolean;
            };
            const cacheMiB = cache.cachedBytes / (1024 * 1024);
            const cacheLimitMiB = cache.maxBytesSize / (1024 * 1024);
            setCachedTileCount(cache.itemSet.size);
            setCacheLimitMiBState(Math.round(cacheLimitMiB));
            const cacheFull = cache.isFull() ? ' · cache cap reached; LOD refinement paused' : '';
            setStatus(
              'Babylon.js · ' + renderer.visibleTiles.size + ' visible · ' +
              cache.itemSet.size + '/' + cache.maxSize + ' cached tiles · ' +
              cacheMiB.toFixed(1) + '/' + cacheLimitMiB.toFixed(0) + ' MiB' + cacheFull,
            );
          }
        } catch (error) {
          const message = error instanceof Error ? error.message : String(error);
          setStatus('Babylon tile update failed: ' + message);
        }
      });

      monitor = new VramTelemetryMonitor(
        2_000,
        (degraded, telemetry) => {
          if (!degraded) return;
          const reasons: string[] = [];
          if (telemetry.gpuMemoryPressureRatio !== null && telemetry.gpuMemoryPressureRatio > 0.85) {
            reasons.push('GPU payload budget');
          }
          if (telemetry.bandwidthMbps !== null && telemetry.bandwidthMbps < 10) {
            reasons.push('network budget');
          }
          if (reasons.length === 0) return;
          const bytes = estimateBabylonSceneGpuMemoryBytes(createdScene);
          const value = bytes === null ? 'unknown' : (bytes / (1024 * 1024)).toFixed(1) + ' MiB';
          setStatus('TSM guard (' + reasons.join(' + ') + '): Babylon scene payload ' + value + '; feature state-word degradation awaits metadata parity');
        },
        () => estimateBabylonSceneGpuMemoryBytes(createdScene),
        gpuBudgetRef.current,
      );
      monitorRef.current = monitor;
      monitor.start();

      const callback = (): void => createdScene.render();
      renderCallback = callback;
      createdEngine.runRenderLoop(callback);
      if (typeof ResizeObserver !== 'undefined') {
        resizeObserver = new ResizeObserver(() => createdEngine.resize());
        resizeObserver.observe(canvas);
      } else {
        resizeHandler = () => createdEngine.resize();
        window.addEventListener('resize', resizeHandler);
      }
      setRegionLoaded(true);
      setStatus('Babylon.js loaded the WGS84 region; requesting 3D Tiles content');
    };

    void initialize().catch((error: unknown) => {
      if (disposed) return;
      const message = error instanceof Error ? error.message : String(error);
      disposeResources();
      setStatus('Babylon preview unavailable: ' + message);
    });

    return () => {
      disposed = true;
      disposeResources();
    };
  }, [tilesetUrl]);

  useEffect(() => {
    hourRef.current = hour;
    if (sceneRef.current && ambientLightRef.current && sunLightRef.current && upRef.current) {
      applyBabylonLightingPreset(sceneRef.current, ambientLightRef.current, sunLightRef.current, upRef.current, hour);
    }
  }, [hour]);

  useEffect(() => {
    const camera = cameraRef.current;
    const defaultCenter = regionCenterEcefRef.current;
    if (!camera || !defaultCenter) return;
    const preset = BABYLON_CAMERA_PRESETS.find((item) => item.id === cameraPresetId);
    if (!preset) return;
    if (preset.longitudeDeg !== undefined && preset.latitudeDeg !== undefined) {
      const ecef = wgs84GeodeticToEcef(
        (preset.longitudeDeg * Math.PI) / 180,
        (preset.latitudeDeg * Math.PI) / 180,
        preset.heightM ?? 110,
      );
      camera.center = new Vector3(ecef.x, ecef.y, ecef.z);
    } else {
      camera.center = defaultCenter.clone();
    }
    camera.radius = preset.radiusM;
    camera.pitch = preset.pitchRad;
    camera.yaw = preset.yawRad;
  }, [cameraPresetId, regionLoaded]);

  useEffect(() => {
    materialStyleRef.current = materialStyle;
    const scene = sceneRef.current;
    if (!scene) return;
    materialSetRef.current?.dispose();
    materialSetRef.current = materialStyle === 'source-default'
      ? null
      : createBuildingPresentationMaterials(scene, materialStyle);
    applyPresentationMaterialToMeshes(
      scene.meshes,
      materialStyle,
      materialSetRef.current,
      originalMaterialsRef.current,
    );
  }, [materialStyle]);

  useEffect(() => {
    gpuBudgetRef.current = gpuMemoryBudgetBytes;
    const renderer = rendererRef.current;
    if (renderer) {
      const cacheBudgetBytes = Math.floor(gpuMemoryBudgetBytes * 0.6);
      renderer.lruCache.maxBytesSize = cacheBudgetBytes;
      renderer.lruCache.minBytesSize = Math.floor(cacheBudgetBytes * 0.75);
      const maxTileCount = Math.max(512, Math.min(4_000, Math.floor(gpuMemoryBudgetBytes / (256 * 1024))));
      renderer.lruCache.maxSize = maxTileCount;
      renderer.lruCache.minSize = Math.floor(maxTileCount * 0.75);
    }
    monitorRef.current?.setGpuMemoryBudgetBytes(gpuMemoryBudgetBytes);
    setCacheLimitMiBState(Math.round(gpuMemoryBudgetBytes * 0.6 / (1024 * 1024)));
  }, [gpuMemoryBudgetBytes]);

  return (
    <section style={{ ...sectionStyle, height }} aria-label="Babylon.js 3D Tiles migration preview">
      <canvas ref={canvasRef} data-testid="babylon-scene-canvas" data-webgl-version={webglVersion} style={canvasStyle} aria-label="Interactive Babylon.js 3D Tiles viewport" />
      <div data-testid="babylon-tiles-status" data-region-loaded={regionLoaded ? 'true' : 'false'} data-cached-tiles={cachedTileCount} data-cache-limit-mib={cacheLimitMiBState} role="status" aria-live="polite" style={{
        position: 'absolute', left: 12, right: 12, bottom: 12, zIndex: 2,
        padding: '8px 12px', borderRadius: 8, color: '#f1f5f9',
        background: 'rgba(10, 24, 40, .82)', fontSize: '.78rem',
      }}>{status}</div>
    </section>
  );
}
