import { lazy, Suspense, useMemo, useState, type CSSProperties } from 'react';
import { Link } from 'react-router';
import TriStateDigitalTwinMap, { defaultMapPlaneVisibility } from '../components/TriStateDigitalTwinMap';
import { MAP_PLANE_FABRIC, type MapPlaneLayer } from '../lib/map-plane-fabric';
import type { CinematicLightPreset } from '../lib/cinematic/light-presets';
import { BABYLON_CAMERA_PRESETS, type BuildingMaterialStyle } from '../lib/babylon-building-materials';

const BabylonTilesViewport = lazy(() => import('../components/BabylonTilesViewport'));

type WeatherPreview = 'clear' | 'mist' | 'rain';
const RENDERABLE_LAYERS: readonly MapPlaneLayer[] = MAP_PLANE_FABRIC.filter((layer) => layer.mapRenderable);

function lightForHour(hour: number): CinematicLightPreset {
  if (hour < 6 || hour >= 20) return 'night';
  if (hour >= 16) return 'golden';
  return 'day';
}

const sectionStyle: CSSProperties = { border: '1px solid #d6e0e8', borderRadius: 12, padding: 16, background: '#fff', display: 'flex', flexDirection: 'column', gap: 10 };
const labelStyle: CSSProperties = { color: '#29445d', fontWeight: 700, fontSize: '.88rem' };
const buttonStyle: CSSProperties = { minHeight: 40, padding: '8px 12px', borderRadius: 8, border: '1px solid #9db3c3', background: '#f7fafc', color: '#17324d', fontWeight: 700, cursor: 'pointer' };

export default function SceneStudioView(): JSX.Element {
  const [hour, setHour] = useState(17);
  const [gpuBudgetMiB, setGpuBudgetMiB] = useState(512);
  const [cameraPresetId, setCameraPresetId] = useState<string>('regional-overview');
  const [materialStyle, setMaterialStyle] = useState<BuildingMaterialStyle>('masonry-slate');
  const [weather, setWeather] = useState<WeatherPreview>('clear');
  const [layerVisibility, setLayerVisibility] = useState<Record<string, boolean>>(defaultMapPlaneVisibility);
  const [mapStatus, setMapStatus] = useState('MapLibre scene initializing');
  const lightPreset = useMemo(() => lightForHour(hour), [hour]);
  const atmosphereStyle = useMemo<CSSProperties>(() => ({
    position: 'absolute', inset: 0, pointerEvents: 'none', zIndex: 2,
    backgroundImage: weather === 'mist'
      ? 'linear-gradient(180deg, rgba(220,232,240,.10), rgba(220,232,240,.36))'
      : weather === 'rain'
        ? 'repeating-linear-gradient(112deg, transparent 0 13px, rgba(205,225,245,.18) 14px 15px), linear-gradient(rgba(34,53,73,.08), rgba(34,53,73,.18))'
        : 'none',
  }), [weather]);

  const setPreset = (preset: CinematicLightPreset): void => setHour(preset === 'day' ? 12 : preset === 'golden' ? 18 : 22);

  return (
    <main style={{ padding: 'clamp(1rem, 2.5vw, 2rem)', color: '#17324d', maxWidth: 1600, margin: '0 auto' }}>
      <p style={{ color: '#287d85', fontWeight: 800, letterSpacing: '.12em', fontSize: '.72rem' }}>TSM SCENE AUTHORING</p>
      <h1 style={{ margin: '0 0 8px' }}>Scene Studio</h1>
      <p style={{ color: '#526477', maxWidth: 900, lineHeight: 1.6 }}>Control the existing regional scene, inspect source layers, and review the local asset and reconstruction pipelines. Environmental effects are presentation-only unless explicitly connected to an authoritative observation or model.</p>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, margin: '16px 0 20px' }}>
        <span style={{ background: '#e6f3f4', color: '#145e68', borderRadius: 999, padding: '6px 10px', fontSize: '.78rem', fontWeight: 800 }}>MapLibre geospatial viewport</span>
        <span style={{ background: '#eef2f7', color: '#29445d', borderRadius: 999, padding: '6px 10px', fontSize: '.78rem', fontWeight: 800 }}>Visual preview only</span>
        <span style={{ background: '#eef2f7', color: '#29445d', borderRadius: 999, padding: '6px 10px', fontSize: '.78rem', fontWeight: 800 }}>No synthetic terrain</span>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'flex-start', gap: 16 }}>
        <aside style={{ flex: '0 1 360px', minWidth: 280, display: 'flex', flexDirection: 'column', gap: 14 }}>
          <section style={sectionStyle} aria-labelledby="scene-light-heading">
            <h2 id="scene-light-heading" style={{ margin: 0, fontSize: '1.05rem' }}>Lighting and time</h2>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {(['day', 'golden', 'night'] as const).map((preset) => (
                <button key={preset} type="button" style={{ ...buttonStyle, background: lightPreset === preset ? '#d8eff0' : '#f7fafc', borderColor: lightPreset === preset ? '#287d85' : '#9db3c3' }} aria-pressed={lightPreset === preset} onClick={() => setPreset(preset)}>{preset === 'day' ? 'Day' : preset === 'golden' ? 'Golden hour' : 'Night'}</button>
              ))}
            </div>
            <label style={labelStyle} htmlFor="tsm-scene-hour">Presentation time: {String(hour).padStart(2, '0')}:00</label>
            <input id="tsm-scene-hour" type="range" min="0" max="23" step="1" value={hour} onChange={(event) => setHour(Number(event.target.value))} />
            <small style={{ color: '#64788b', lineHeight: 1.45 }}>Changes MapLibre's presentation light/sky preset. It does not alter observation timestamps or simulate solar irradiance.</small>
          </section>

          <section style={sectionStyle} aria-labelledby="scene-weather-heading">
            <h2 id="scene-weather-heading" style={{ margin: 0, fontSize: '1.05rem' }}>Atmosphere preview</h2>
            <label style={labelStyle} htmlFor="tsm-scene-weather">Visual weather effect</label>
            <select id="tsm-scene-weather" value={weather} onChange={(event) => setWeather(event.target.value as WeatherPreview)} style={{ minHeight: 42, borderRadius: 8, border: '1px solid #9db3c3', padding: 8 }}>
              <option value="clear">Clear</option><option value="mist">Mist overlay</option><option value="rain">Rain overlay</option>
            </select>
            <small style={{ color: '#64788b', lineHeight: 1.45 }}>These overlays are illustrative only. They are not live weather observations, forecasts, rainfall inputs or hydraulic boundary conditions.</small>
          </section>

          <section style={sectionStyle} aria-labelledby="scene-layers-heading">
            <h2 id="scene-layers-heading" style={{ margin: 0, fontSize: '1.05rem' }}>Source-backed map layers</h2>
            <p style={{ margin: 0, color: '#64788b', fontSize: '.82rem' }}>Toggle the existing Map Plane Fabric. Layer names and authorities come from the repository registry.</p>
            <div style={{ maxHeight: 320, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8 }}>
              {RENDERABLE_LAYERS.map((layer) => (
                <label key={layer.id} style={{ display: 'grid', gridTemplateColumns: '20px 1fr', gap: 8, alignItems: 'start', color: '#29445d', fontSize: '.83rem' }}>
                  <input type="checkbox" checked={Boolean(layerVisibility[layer.id])} onChange={(event) => setLayerVisibility((current) => ({ ...current, [layer.id]: event.target.checked }))} />
                  <span><strong>{layer.title}</strong><small style={{ display: 'block', color: '#64788b' }}>{layer.authority}</small></span>
                </label>
              ))}
            </div>
          </section>

          <section style={sectionStyle} aria-labelledby="scene-babylon-heading">
            <h2 id="scene-babylon-heading" style={{ margin: 0, fontSize: '1.05rem' }}>Babylon.js migration target</h2>
            <p style={{ margin: 0, color: '#526477', lineHeight: 1.5, fontSize: '.86rem' }}>MapLibre remains the geospatial base map. Babylon.js is the target 3D runtime for assets, PBR/Node materials, vegetation, vehicles, crowds, and water presentation. No new Three.js-only scene features are planned.</p>
            <p style={{ margin: 0, color: '#526477', lineHeight: 1.5, fontSize: '.86rem' }}>The Babylon scene estimator and per-tile cache-accounting plugin are wired into the geometry preview, with WGS84 region bounds for the current implicit tileset. The preview still lacks TSM structural-metadata/state-word parity and is not yet the production feature inspector.</p>
            <a href="https://github.com/NASA-AMMOS/3DTilesRendererJS/tree/master/src/babylonjs/renderer" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Babylon 3D Tiles renderer source</a>
            <a href="https://doc.babylonjs.com/features/featuresDeepDive/materials/using/introToPBR" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>PBR material workflow</a>
            <a href="https://doc.babylonjs.com/features/featuresDeepDive/materials/node_material" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Node Material Editor</a>
            <a href="https://doc.babylonjs.com/toolsAndResources/assetLibraries/materialsLibrary/waterMat" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Water Material (visual only)</a>
            <a href="https://doc.babylonjs.com/features/featuresDeepDive/mesh/copies/thinInstances" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Thin instances for grass, foliage and crowds</a>
            <a href="https://doc.babylonjs.com/features/featuresDeepDive/materials/using/proceduralTextures" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Procedural grass textures</a>
            <small style={{ color: '#64788b', lineHeight: 1.45 }}>Dynamic shadow controls and editable terrain sculpting are not live in this viewport yet. They are gated on the Babylon scene and geospatial metadata migration; no shadow or terrain edits are being simulated here.</small>
          </section>
          <section style={sectionStyle} aria-labelledby="scene-gpu-heading">
            <h2 id="scene-gpu-heading" style={{ margin: 0, fontSize: '1.05rem' }}>GPU budget guard</h2>
            <p style={{ margin: 0, color: '#526477', lineHeight: 1.5, fontSize: '.86rem' }}>Babylon preview application payload budget: {gpuBudgetMiB} MiB. Sixty percent is assigned to the tile LRU byte cache; a separate tile-count cap scales with budget (512–4,000 resident tiles). The remaining forty percent is reserved for other scene and renderer allocations. This is an estimated application budget, not physical VRAM telemetry.</p>
            <label style={labelStyle} htmlFor="tsm-babylon-gpu-budget">Babylon preview budget: {gpuBudgetMiB} MiB</label>
            <input id="tsm-babylon-gpu-budget" type="range" min="256" max="2048" step="64" value={gpuBudgetMiB} onChange={(event) => setGpuBudgetMiB(Number(event.target.value))} />
            <p style={{ margin: 0, color: '#526477', lineHeight: 1.5, fontSize: '.86rem' }}>Above 85% estimated pressure, the current renderer reduces texture/component quality (T→1, C→0); low bandwidth reduces semantic payload (S→1). Base geometry and datum dimensions (B/D) are preserved. The Babylon preview uses the same explicit allocation estimate and an isolated tile-cache budget; state-word degradation remains gated on metadata parity.</p>
            <a href="https://developer.mozilla.org/en-US/docs/Web/API/GPUAdapter/limits" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Why WebGPU limits are not VRAM telemetry</a>
          </section>

          <section style={sectionStyle} aria-labelledby="scene-runtime-heading">
            <h2 id="scene-runtime-heading" style={{ margin: 0, fontSize: '1.05rem' }}>Rendering backends</h2>
            <p style={{ margin: 0, color: '#526477', lineHeight: 1.5, fontSize: '.86rem' }}>Browser architecture target: MapLibre for geospatial source layers + Babylon.js for 3D scene rendering. The existing Three.js 3D Tiles adapter is migration debt; this Scene Studio viewport does not load it.</p>
            <p style={{ margin: 0, color: '#526477', lineHeight: 1.5, fontSize: '.86rem' }}>Babylon.js is the browser 3D target. TSM now supplies WGS84 region handling and a tile byte-accounting plugin around the NASA-AMMOS adapter; TSM feature-metadata/state-word parity remains the production migration gate. Native optional path: Unreal Engine Lumen for real-time GI/reflections and Path Tracer for offline-quality output. These are Epic-licensed engine features, not browser APIs or OSI open-source components.</p>
            <a href="https://dev.epicgames.com/documentation/unreal-engine/lumen-global-illumination-and-reflections-in-unreal-engine" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Epic Lumen documentation</a>
            <a href="https://doc.babylonjs.com/features/featuresDeepDive/geospatial/geospatialCamera" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Babylon GeospatialCamera and clipping documentation</a>
            <a href="https://github.com/NASA-AMMOS/3DTilesRendererJS/tree/v0.5.4/src/babylonjs" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>NASA-AMMOS Babylon 3D Tiles adapter</a>
            <a href="https://dev.epicgames.com/documentation/unreal-engine/path-tracer-in-unreal-engine" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Epic Path Tracer documentation</a>
            <a href="https://github.com/blender/blender" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Blender Cycles · GPL-3.0-or-later offline path tracer</a>
            <a href="https://github.com/mitsuba-renderer/mitsuba3" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Mitsuba 3 · BSD-3-Clause offline path tracer</a>
            <a href="https://github.com/RenderKit/OSPRay" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>OSPRay · Apache-2.0 CPU ray tracing</a>
            <a href="https://github.com/RenderKit/embree" target="_blank" rel="noreferrer" style={{ color: '#145e68', fontWeight: 700 }}>Embree · Apache-2.0 ray tracing kernels</a>
          </section>
        </aside>

        <section style={{ flex: '1 1 700px', minWidth: 300, minHeight: 620, display: 'flex', flexDirection: 'column', gap: 8 }} aria-label="Live regional scene viewport">
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 8, alignItems: 'center' }}>
            <h2 style={{ margin: 0, fontSize: '1.05rem' }}>Regional viewport</h2>
            <span role="status" aria-live="polite" style={{ color: '#64788b', fontSize: '.8rem' }}>{mapStatus}</span>
          </div>
          <div style={{ position: 'relative', flex: 1, minHeight: 580, border: '1px solid #b9c9d6', borderRadius: 12, overflow: 'hidden', background: '#e8eef2' }}>
            <TriStateDigitalTwinMap hideSidebar visible={layerVisibility} onVisibleChange={setLayerVisibility} lightPreset={lightPreset} onStatusChange={setMapStatus} />
            <div aria-hidden="true" style={atmosphereStyle} />
          </div>
          <small style={{ color: '#64788b' }}>Map layers remain source-backed. The weather overlay and lighting are visual settings only; the map's engineering evidence and elevations are not changed.</small>
        </section>
      </div>

      <section style={{ ...sectionStyle, marginTop: 20 }} aria-labelledby="babylon-preview-heading">
        <h2 id="babylon-preview-heading" style={{ margin: 0, fontSize: '1.1rem' }}>Babylon.js 3D Tiles migration preview</h2>
        <p style={{ margin: 0, color: '#64788b', lineHeight: 1.55, fontSize: '.86rem' }}>This is a separate Babylon.js geospatial viewport loading the repository's local 3D Tiles 1.1 implicit tileset. It uses WGS84 region bounds and an isolated byte-accounted tile cache. Feature-property tables and TSM state-word styling are not yet ported, so this is a geometry migration preview—not an authoritative feature inspector or a replacement for the current evidence map.</p>
        <p style={{ margin: 0, color: '#64788b', fontSize: '.82rem' }}>WebGL2 is required. Context-loss and restoration events are reported in the viewport status; the browser's physical VRAM remains undisclosed.</p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
            <span style={labelStyle}>Camera angle:</span>
            {BABYLON_CAMERA_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                aria-pressed={cameraPresetId === preset.id}
                style={{
                  ...buttonStyle,
                  minHeight: 34,
                  padding: '5px 10px',
                  fontSize: '.8rem',
                  background: cameraPresetId === preset.id ? '#d8eff0' : '#f7fafc',
                  borderColor: cameraPresetId === preset.id ? '#287d85' : '#9db3c3',
                }}
                onClick={() => setCameraPresetId(preset.id)}
              >
                {preset.label}
              </button>
            ))}
          </div>
          <label style={{ ...labelStyle, display: 'flex', alignItems: 'center', gap: 8 }}>
            Building material (visual):
            <select
              value={materialStyle}
              onChange={(event) => setMaterialStyle(event.target.value as BuildingMaterialStyle)}
              style={{ minHeight: 34, borderRadius: 8, border: '1px solid #9db3c3', padding: '4px 8px' }}
            >
              <option value="masonry-slate">Brick / Masonry + Slate Roof PBR</option>
              <option value="limestone-copper">Indiana Limestone + Standing-Seam Roof PBR</option>
              <option value="source-default">Source GLB default material</option>
            </select>
          </label>
        </div>
        <Suspense fallback={<p role="status" style={{ color: '#64788b' }}>Loading the local Babylon.js runtime…</p>}>
          <BabylonTilesViewport tilesetUrl={`${import.meta.env.BASE_URL}3d-tiles/buildings-lidar-12450/tileset.json`} height={560} gpuMemoryBudgetBytes={gpuBudgetMiB * 1024 * 1024} hour={hour} cameraPresetId={cameraPresetId} materialStyle={materialStyle} />
        </Suspense>
      </section>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 300px), 1fr))', gap: 14, marginTop: 20 }}>
        <section style={sectionStyle}>
          <h2 style={{ margin: 0, fontSize: '1.05rem' }}>Asset catalog sources</h2>
          <p style={{ margin: 0, color: '#64788b', fontSize: '.84rem' }}>Discovery only. No third-party pack is downloaded or presented as installed in this build.</p>
          <a href="https://ambientcg.com/" target="_blank" rel="noreferrer">ambientCG · CC0 materials and HDRIs</a>
          <a href="https://polyhaven.com/" target="_blank" rel="noreferrer">Poly Haven · CC0 HDRIs, textures and models</a>
          <a href="https://kenney.nl/assets" target="_blank" rel="noreferrer">Kenney · CC0 stylized assets</a>
          <a href="https://quaternius.com/" target="_blank" rel="noreferrer">Quaternius · verify each pack's license</a>
          <a href="https://www.blender.org/" target="_blank" rel="noreferrer">Blender · local authoring and procedural asset pipeline</a>
        </section>
        <section style={sectionStyle}>
          <h2 style={{ margin: 0, fontSize: '1.05rem' }}>Video codecs and playback</h2>
          <p style={{ margin: 0, color: '#64788b', fontSize: '.84rem' }}>Offline AV1 encoding candidates are not installed. For browser playback, prefer WebCodecs and hardware decode when the target browser reports support.</p>
          <a href="https://ffmpeg.org/" target="_blank" rel="noreferrer">FFmpeg · LGPL/GPL depending on build configuration</a>
          <a href="https://github.com/AOMediaCodec/SVT-AV1" target="_blank" rel="noreferrer">SVT-AV1 · BSD-3-Clause-Clear encoder</a>
          <a href="https://github.com/xiph/rav1e" target="_blank" rel="noreferrer">rav1e · BSD-2-Clause encoder</a>
          <a href="https://aomedia.googlesource.com/aom/" target="_blank" rel="noreferrer">libaom · AV1 reference encoder/decoder</a>
          <a href="https://av2.aomedia.org/v1.0.0/" target="_blank" rel="noreferrer">AV2 v1.0.0 specification · 2026-05-28</a>
          <a href="https://github.com/AOMediaCodec/avm/tree/v1.0.0" target="_blank" rel="noreferrer">AVM · AV2 reference software (BSD-3-Clause-Clear; patent review required)</a>
          <a href="https://github.com/videolan/dav1d" target="_blank" rel="noreferrer">dav1d · BSD-2-Clause decoder</a>
        </section>
        <section style={sectionStyle}>
          <h2 style={{ margin: 0, fontSize: '1.05rem' }}>Photogrammetry tools</h2>
          <p style={{ margin: 0, color: '#64788b', fontSize: '.84rem' }}>Local processing candidates; each output still requires GCP, CRS and vertical-datum QA.</p>
          <a href="https://github.com/openMVG/openMVG" target="_blank" rel="noreferrer">OpenMVG · camera solution / SfM</a>
          <a href="https://github.com/colmap/colmap" target="_blank" rel="noreferrer">COLMAP · SfM / MVS</a>
          <a href="https://github.com/cdcseacave/openMVS" target="_blank" rel="noreferrer">OpenMVS · dense reconstruction</a>
          <a href="https://alicevision.org/" target="_blank" rel="noreferrer">AliceVision / Meshroom</a>
          <a href="https://docs.nerf.studio/" target="_blank" rel="noreferrer">Nerfstudio · appearance reconstruction</a>
          <a href="https://github.com/micmacIGN/micmac" target="_blank" rel="noreferrer">MicMac · metric photogrammetry</a>
          <a href="https://github.com/WebODM/ODX" target="_blank" rel="noreferrer">ODX · AGPL-3.0 photogrammetry engine (3D Tiles/COG/COPC exports)</a>
          <a href="https://docs.webodm.org/" target="_blank" rel="noreferrer">WebODM · AGPL-3.0 authoring app (ODX, MicMac, LGT engines)</a>
          <a href="https://github.com/WebODM/OpenSplat" target="_blank" rel="noreferrer">OpenSplat · AGPL-3.0 Gaussian splatting (derived appearance only)</a>
          <a href="https://github.com/OpenDroneMap/ODM" target="_blank" rel="noreferrer">OpenDroneMap / ODM · separate AGPL-3.0 project</a>
        </section>
        <section style={sectionStyle}>
          <h2 style={{ margin: 0, fontSize: '1.05rem' }}>Crowds, vehicles and vegetation</h2>
          <p style={{ margin: 0, color: '#64788b', fontSize: '.84rem' }}>Simulation candidates, not yet connected as live TSM scene actors. Their outputs should be deterministic and bounded, then rendered as instanced scene assets.</p>
          <a href="https://github.com/eclipse-sumo/sumo" target="_blank" rel="noreferrer">Eclipse SUMO · microscopic traffic and pedestrian flow</a>
          <a href="https://github.com/recastnavigation/recastnavigation" target="_blank" rel="noreferrer">Recast Navigation · navmesh and DetourCrowd steering</a>
          <a href="https://github.com/carla-simulator/carla" target="_blank" rel="noreferrer">CARLA · native vehicle and sensor simulation (MIT code; CC-BY assets)</a>
          <a href="https://www.blender.org/features/geometry-nodes/" target="_blank" rel="noreferrer">Blender Geometry Nodes · procedural vegetation and asset authoring</a>
        </section>
        <section style={sectionStyle}>
          <h2 style={{ margin: 0, fontSize: '1.05rem' }}>Water, shadows and terrain editing</h2>
          <p style={{ margin: 0, color: '#64788b', fontSize: '.84rem' }}>The current weather overlay is presentation-only. Physical water must be driven by validated HEC-RAS/SWMM results. Babylon shadow generators are the browser target once the 3D migration is complete; high-end path tracing remains an optional native Unreal workflow.</p>
          <p style={{ margin: 0, color: '#64788b', fontSize: '.84rem' }}>Terrain sculpting is not enabled in this route yet. The next implementation must write versioned design proposals and cut/fill deltas without overwriting surveyed or authoritative terrain.</p>
        </section>
        <section style={sectionStyle}>
          <h2 style={{ margin: 0, fontSize: '1.05rem' }}>CAD / BIM interchange</h2>
          <p style={{ margin: 0, color: '#64788b', fontSize: '.84rem' }}>Datasmith is native Unreal tooling. Direct Link is marked Beta in Unreal Engine 5.9; import, Auto Sync and camera synchronization depend on the source application and exact exporter version.</p>
          <a href="https://dev.epicgames.com/documentation/unreal-engine/datasmith-supported-software-and-file-types" target="_blank" rel="noreferrer">Datasmith supported software matrix</a>
          <a href="https://dev.epicgames.com/documentation/unreal-engine/using-datasmith-direct-link-in-unreal-engine" target="_blank" rel="noreferrer">Datasmith Direct Link workflow</a>
          <a href="https://github.com/IfcOpenShell/IfcOpenShell" target="_blank" rel="noreferrer">IfcOpenShell · IFC processing</a>
          <a href="https://www.cityjson.org/" target="_blank" rel="noreferrer">CityJSON · semantic city objects</a>
          <a href="https://github.com/PixarAnimationStudios/OpenUSD" target="_blank" rel="noreferrer">OpenUSD · scene interchange</a>
          <a href="https://www.khronos.org/gltf/" target="_blank" rel="noreferrer">glTF · browser delivery</a>
        </section>
      </div>
      <p style={{ color: '#64788b', fontSize: '.82rem', marginTop: 16 }}>For the complete technology assessment and adoption decisions, see <Link to="/platform" style={{ color: '#145e68' }}>Platform Capabilities</Link> and the repository research record.</p>
    </main>
  );
}
