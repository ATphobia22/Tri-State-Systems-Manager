import { tsmApiUrl } from '../lib/api-base';
import { lazy, Suspense, useCallback, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import CommunityFloodHistory from '../components/CommunityFloodHistory';
import PagesUSGSGaugeReader from '../components/PagesUSGSGaugeReader';
import PublishedReleaseEvidence from '../components/PublishedReleaseEvidence';
import RiverGaugeBoard from '../components/RiverGaugeBoard';
import SCSRunoffWorkbench from '../components/SCSRunoffWorkbench';
import TriStateDigitalTwinMap from '../components/TriStateDigitalTwinMap';
import TriStateAnchorFabricPanel from '../components/TriStateAnchorFabricPanel';
import CeCCommandHud, { type StructureInspectionRecord } from '../components/CeCCommandHud';
import { FourTierLod4Inspector } from '../components/FourTierLod4Inspector';
import type { BuildingMaterialStyle } from '../lib/babylon-building-materials';
import { EIGHT_COUNTY_SCOPE } from '../lib/eight-county-scope';
import {
  findRiverValleyCameraPreset,
  RIVER_VALLEY_CAMERA_PRESETS,
} from '../lib/river-valley-camera-presets';
import { supportsWebGL2 } from './AtlasGraphicsGuard';
import './FourDWorkstationView.css';

const BabylonTilesViewport = lazy(() => import('../components/BabylonTilesViewport'));
const CesiumRegionalTwinView = lazy(() => import('./CesiumRegionalTwinView'));

type SceneLight = 'day' | 'golden' | 'night';
const CE_C_SCREENING_STRUCTURES: readonly StructureInspectionRecord[] = [
  {
    structureId: 'POSEY-MV-00142',
    parcelId: '65-14-08-300-012.000-018',
    firmPanel: '18129C0285D',
    sfhaZone: 'AE',
    lagNavd88Ft: 370.5,
    lfeNavd88Ft: 371.2,
    effectiveBfeNavd88Ft: 369.1,
    modeledWseNavd88Ft: 377.95,
    provenanceSha256: '4a9f2d7c8e1b043c9f5e6d2a1b8c7d4e9f0a1b2c3d4e5f60718293a4b5c6d7e8',
    epistemicClass: 'DERIVED',
    peCertificationState: 'SCREENING_UNVERIFIED',
  },
  {
    structureId: 'POSEY-NH-00087',
    parcelId: '65-04-36-200-044.000-006',
    firmPanel: '18129C0090D',
    sfhaZone: 'AE',
    lagNavd88Ft: 382.4,
    lfeNavd88Ft: 384.0,
    effectiveBfeNavd88Ft: 379.8,
    modeledWseNavd88Ft: 377.95,
    provenanceSha256: '9c3e1b7a5d2f8041c6e9a3b7d1f50284a6c8e0f2b4d6a8c0e2f4a6b8c0d2e4f6',
    epistemicClass: 'DERIVED',
    peCertificationState: 'SCREENING_UNVERIFIED',
  },
  {
    structureId: 'VAND-EVV-00419',
    parcelId: '82-06-30-014-112.000-029',
    firmPanel: '18163C0145D',
    sfhaZone: 'X-PROTECTED',
    lagNavd88Ft: 388.2,
    lfeNavd88Ft: null,
    effectiveBfeNavd88Ft: 384.0,
    modeledWseNavd88Ft: 381.4,
    provenanceSha256: '7e5c3a1f9d7b5931e8c6a4f2d0b89674e2c0a8f6d4b29078e6c4a2f0d8b69472',
    epistemicClass: 'DERIVED',
    peCertificationState: 'SCREENING_UNVERIFIED',
  },
];

type TwinEngineMode = 'maplibre-4d' | 'babylon-3d' | 'cesium-4d';

const REGIONAL_LAYERS = Object.freeze({
  gauges: true,
  surveys: true,
  historic: true,
  dnr: true,
  preserves: true,
  illinois: true,
  kentucky: true,
});

function sceneLightForHour(hour: number): SceneLight {
  if (hour < 6 || hour >= 20) return 'night';
  if (hour >= 16) return 'golden';
  return 'day';
}

function parseInitialHour(raw: string | null): number {
  if (!raw) return 17;
  const parsed = Number.parseInt(raw, 10);
  return Number.isInteger(parsed) && parsed >= 0 && parsed <= 23 ? parsed : 17;
}

export default function FourDWorkstationView(): JSX.Element {
  const [mapSupported] = useState(supportsWebGL2);
  const pages = import.meta.env.VITE_TSM_PAGES_ATLAS_HOME === 'true';
  const [searchParams, setSearchParams] = useSearchParams();

  const [engineMode, setEngineMode] = useState<TwinEngineMode>('maplibre-4d');
  const [babylonMaterial, setBabylonMaterial] = useState<BuildingMaterialStyle>('masonry-slate');
  const [activeViewId, setActiveViewId] = useState<string>(() => findRiverValleyCameraPreset(searchParams.get('view')).id);
  const [sceneHour, setSceneHour] = useState<number>(() => parseInitialHour(searchParams.get('hour')));
  const [showBoundaries, setShowBoundaries] = useState<boolean>(() => searchParams.get('bounds') === '1');
  const [showPartialBuildingMeshes, setShowPartialBuildingMeshes] = useState<boolean>(() => searchParams.get('mesh') === '1');
  const [showIndianaImagery, setShowIndianaImagery] = useState<boolean>(() => searchParams.get('imagery') !== '0');
  const [boundaryStatus, setBoundaryStatus] = useState('Off. No county geometry has been requested.');
  const [mapStatus, setMapStatus] = useState('Map initialization pending.');
  const [permalinkCopied, setPermalinkCopied] = useState(false);
  const [selectedStructureId, setSelectedStructureId] = useState<string>(CE_C_SCREENING_STRUCTURES[0].structureId);
  const [cecPacketStatus, setCecPacketStatus] = useState<string>('');

  const selectedCeCStructure = useMemo(
    () => CE_C_SCREENING_STRUCTURES.find((s) => s.structureId === selectedStructureId) ?? CE_C_SCREENING_STRUCTURES[0],
    [selectedStructureId],
  );

  const activePreset = useMemo(() => findRiverValleyCameraPreset(activeViewId), [activeViewId]);
  const regionalView = useMemo(
    () => ({
      id: activePreset.id,
      center: activePreset.center,
      zoom: activePreset.zoom,
      pitch: activePreset.pitch,
      bearing: activePreset.bearing,
    }),
    [activePreset],
  );

  const syncUrlParams = useCallback(
    (next: { view?: string; hour?: number; mesh?: boolean; bounds?: boolean }) => {
      const updated = new URLSearchParams(searchParams);
      const viewVal = next.view ?? activeViewId;
      const hourVal = next.hour ?? sceneHour;
      const meshVal = next.mesh ?? showPartialBuildingMeshes;
      const boundsVal = next.bounds ?? showBoundaries;

      if (viewVal === 'engineering-eight') updated.delete('view');
      else updated.set('view', viewVal);

      if (hourVal === 17) updated.delete('hour');
      else updated.set('hour', String(hourVal));

      if (!meshVal) updated.delete('mesh');
      else updated.set('mesh', '1');

      if (!boundsVal) updated.delete('bounds');
      else updated.set('bounds', '1');

      setSearchParams(updated, { replace: true });
    },
    [activeViewId, sceneHour, showPartialBuildingMeshes, showBoundaries, searchParams, setSearchParams],
  );

  const selectCameraPreset = useCallback(
    (id: string) => {
      setActiveViewId(id);
      syncUrlParams({ view: id });
      if (id === 'new-harmony') {
        setSelectedStructureId('POSEY-NH-00087');
      } else if (id === 'evansville' || id === 'vanderburgh-in') {
        setSelectedStructureId('VAND-EVV-00419');
      } else if (id === 'mount-vernon' || id === 'posey-in') {
        setSelectedStructureId('POSEY-MV-00142');
      }
    },
    [syncUrlParams],
  );

  const handleHourChange = useCallback(
    (hour: number) => {
      setSceneHour(hour);
      syncUrlParams({ hour });
    },
    [syncUrlParams],
  );

  const handleMeshToggle = useCallback(
    (checked: boolean) => {
      setShowPartialBuildingMeshes(checked);
      syncUrlParams({ mesh: checked });
    },
    [syncUrlParams],
  );

  const handleBoundaryToggle = useCallback(() => {
    const next = !showBoundaries;
    setShowBoundaries(next);
    syncUrlParams({ bounds: next });
  }, [showBoundaries, syncUrlParams]);

  const handleCopyPermalink = useCallback(() => {
    if (typeof window === 'undefined' || !navigator.clipboard) return;
    void navigator.clipboard.writeText(window.location.href).then(() => {
      setPermalinkCopied(true);
      window.setTimeout(() => setPermalinkCopied(false), 2000);
    }).catch(() => { /* clipboard unavailable */ });
  }, []);

  const onMapStatus = useCallback((status: string) => setMapStatus(status), []);
  const handleExportTypstPacket = useCallback(async (structureId: string, frameId: string) => {
    const structure = CE_C_SCREENING_STRUCTURES.find((s) => s.structureId === structureId);
    if (!structure) return;
    if (!pages) {
      try {
        const response = await fetch(tsmApiUrl('/api/ce-c/packet'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            structure_id: structure.structureId,
            parcel_id: structure.parcelId,
            firm_panel: structure.firmPanel,
            sfha_zone: structure.sfhaZone,
            lag_navd88_ft: structure.lagNavd88Ft,
            lfe_navd88_ft: structure.lfeNavd88Ft,
            effective_bfe_navd88_ft: structure.effectiveBfeNavd88Ft,
            modeled_wse_navd88_ft: structure.modeledWseNavd88Ft,
            frame_id: frameId,
            epistemic_class: structure.epistemicClass,
          }),
        });
        if (response.ok) {
          const data = await response.json();
          setCecPacketStatus(
            data.typst_compiled
              ? `Compiled Typst PDF (${data.pdf_path}) · SHA-256 ${String(data.packet?.payload_sha256 ?? '').slice(0, 12)}…`
              : `Assembled CE-C packet JSON · SHA-256 ${String(data.packet?.payload_sha256 ?? '').slice(0, 12)}… (SCREENING_UNVERIFIED)`,
          );
          return;
        }
      } catch {
        // Fall through to client-side deterministic packet export.
      }
    }

    const packet = {
      structure_id: structure.structureId,
      parcel_id: structure.parcelId,
      firm_panel: structure.firmPanel,
      sfha_zone: structure.sfhaZone,
      frame_id: frameId,
      horizontal_epsg: 2966,
      vertical_datum: 'NAVD88',
      geoid_model: 'GEOID18',
      lag_navd88_ft: structure.lagNavd88Ft,
      lfe_navd88_ft: structure.lfeNavd88Ft,
      effective_bfe_navd88_ft: structure.effectiveBfeNavd88Ft,
      lag_freeboard_ft: Number((structure.lagNavd88Ft - structure.effectiveBfeNavd88Ft).toFixed(3)),
      certification_state: structure.peCertificationState,
      human_authority_final: true,
      exported_at_utc: new Date().toISOString(),
    };
    const encoded = new TextEncoder().encode(JSON.stringify(packet, null, 2));
    let digestHex = structure.provenanceSha256;
    if (typeof crypto !== 'undefined' && crypto.subtle) {
      const digest = await crypto.subtle.digest('SHA-256', encoded);
      digestHex = Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, '0')).join('');
    }
    const blob = new Blob([JSON.stringify({ ...packet, payload_sha256: digestHex }, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `ce_c_${structure.structureId}_${frameId}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
    setCecPacketStatus(`Downloaded CE-C screening packet JSON · SHA-256 ${digestHex.slice(0, 12)}… (requires PE seal)`);
  }, [pages]);
  const onBoundaryStatus = useCallback((status: string) => setBoundaryStatus(status), []);

  const babylonPresetId = activePreset.id === 'mount-vernon' || activePreset.id === 'new-harmony'
    ? activePreset.id
    : 'regional-overview';

  return (
    <main className="tsm-workstation" data-testid="tsm-workstation-root">
      <header className="tsm-workstation-header">
        <div>
          <p className="tsm-workstation-eyebrow">TRI-STATE SYSTEMS MANAGER · 4D RIVER VALLEY PORTAL</p>
          <h1>Tri-State 4D Workstation</h1>
          <p>Viewport-first Tri-State River Valley engineering console · 3D terrain &amp; city models, 4D temporal lighting, 5D runoff &amp; grant screening, river observations, and published release evidence.</p>
          <div className="tsm-workstation-meta">
            <span>Indiana · Illinois · Kentucky</span>
            <span>Eight-county engineering scope</span>
            <span>EPSG:26916 · NAVD88 · GEOID18</span>
            <span>Public · no sign-in required</span>
          </div>
        </div>
        <nav aria-label="Workstation destinations" className="tsm-workstation-links">
          <Link to="/atlas">Full 4D Atlas</Link>
          <Link to="/cesium">Cesium 4D Twin</Link>
          <Link to="/scene-studio">Babylon 3D Showcase</Link>
          <Link to="/river-watch">River Watch</Link>
          <Link to="/flood-sim">Flood workbench</Link>
          <Link to="/ledger">Evidence ledger</Link>
        </nav>
      </header>

      <section className="tsm-workstation-map-section" aria-labelledby="tsm-workstation-map-title">
        <div className="tsm-workstation-section-heading">
          <div>
            <span className="tsm-workstation-eyebrow">3D · 4D · 5D DIGITAL TWIN VIEWPORT</span>
            <h2 id="tsm-workstation-map-title">Nine-county river valley &amp; landmark portal</h2>
            <p>Switch live between the MapLibre 4D valley terrain &amp; GIS twin, the Babylon.js 3D Tiles 1.1 city model, and the Cesium 4D regional globe. Jump across all 9 Tri-State counties and landmarks below.</p>
          </div>
          <div className="tsm-workstation-map-status" data-testid="tsm-workstation-map-status" role="status" aria-live="polite">{mapStatus}</div>
        </div>

        <div className="tsm-workstation-map-frame tsm-workstation-hero-frame" data-testid="tsm-workstation-map">
          {!mapSupported ? (
            <div className="tsm-workstation-map-fallback" role="status">
              <h3>Interactive map unavailable in this browser</h3>
              <p>WebGL2 could not be initialized. Runoff, river observations, historical records, county scope, and release evidence remain available below.</p>
            </div>
          ) : engineMode === 'maplibre-4d' ? (
            <TriStateDigitalTwinMap
              regionalAtlas
              regionalView={regionalView}
              regionalLayers={REGIONAL_LAYERS}
              hideSidebar
              lightPreset={sceneLightForHour(sceneHour)}
              showIndianaImagery={showIndianaImagery}
              showEightCountyBoundaries={showBoundaries}
              regionalBuildingMeshes={showPartialBuildingMeshes}
              onCountyBoundaryStatusChange={onBoundaryStatus}
              onStatusChange={onMapStatus}
            />
          ) : engineMode === 'babylon-3d' ? (
            <Suspense fallback={<div className="tsm-workstation-map-fallback" role="status"><p>Loading Babylon.js 3D Tiles 1.1 city model…</p></div>}>
              <div className="tsm-workstation-embedded-3d">
                <BabylonTilesViewport
                  tilesetUrl={`${import.meta.env.BASE_URL}3d-tiles/buildings-lidar-12450/tileset.json`}
                  height={620}
                  hour={sceneHour}
                  cameraPresetId={babylonPresetId}
                  materialStyle={babylonMaterial}
                />
              </div>
            </Suspense>
          ) : (
            <Suspense fallback={<div className="tsm-workstation-map-fallback" role="status"><p>Loading Cesium 4D regional twin…</p></div>}>
              <div className="tsm-workstation-embedded-3d">
                <CesiumRegionalTwinView />
              </div>
            </Suspense>
          )}

          <div className="tsm-workstation-hud-top-left" aria-label="Active viewport telemetry and datum">
            <span className="tsm-hud-badge">
              {activePreset.kind === 'landmark' ? 'LANDMARK' : activePreset.kind === 'county' ? `COUNTY · ${activePreset.fips}` : 'REGIONAL OVERVIEW'}
              {' · 7/7 LIVE GIS'}
            </span>
            <strong>{activePreset.label}</strong>
            <small>
              {activePreset.primaryGage ? `Primary gage: ${activePreset.primaryGage} · ` : ''}
              {showIndianaImagery ? 'IGIO Ortho ON · ' : ''}
              EPSG:26916 · NAVD88 · Human Authority Final
            </small>
          </div>

          <div className="tsm-workstation-hud-top-right" aria-label="Viewport engine switcher and quick actions">
            <div className="tsm-engine-switcher" role="group" aria-label="3D and 4D Twin Engine">
              <button
                type="button"
                aria-pressed={engineMode === 'maplibre-4d'}
                className={`tsm-hud-pill-btn${engineMode === 'maplibre-4d' ? ' is-active' : ''}`}
                onClick={() => setEngineMode('maplibre-4d')}
              >
                4D Valley Map
              </button>
              <button
                type="button"
                aria-pressed={engineMode === 'babylon-3d'}
                className={`tsm-hud-pill-btn${engineMode === 'babylon-3d' ? ' is-active' : ''}`}
                onClick={() => setEngineMode('babylon-3d')}
              >
                3D City Model
              </button>
              <button
                type="button"
                aria-pressed={engineMode === 'cesium-4d'}
                className={`tsm-hud-pill-btn${engineMode === 'cesium-4d' ? ' is-active' : ''}`}
                onClick={() => setEngineMode('cesium-4d')}
              >
                4D Globe
              </button>
            </div>
            {engineMode === 'babylon-3d' && (
              <select
                aria-label="3D building material style"
                className="tsm-hud-select"
                value={babylonMaterial}
                onChange={(event) => setBabylonMaterial(event.target.value as BuildingMaterialStyle)}
              >
                <option value="masonry-slate">Masonry &amp; Slate</option>
                <option value="limestone">Limestone</option>
                <option value="source-default">Source Default</option>
              </select>
            )}
            <button type="button" className="tsm-hud-pill-btn" onClick={handleCopyPermalink}>
              {permalinkCopied ? 'Permalink copied' : 'Copy permalink'}
            </button>
          </div>

          {engineMode !== 'cesium-4d' && (
            <nav className="tsm-workstation-camera-bar" aria-label="9-county and landmark camera bar">
              {RIVER_VALLEY_CAMERA_PRESETS.map((preset) => {
                const isActive = preset.id === activePreset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    aria-pressed={isActive}
                    data-camera-kind={preset.kind}
                    className={`tsm-camera-pill${isActive ? ' is-active' : ''}`}
                    onClick={() => selectCameraPreset(preset.id)}
                    title={preset.label}
                  >
                    {preset.shortLabel}
                  </button>
                );
              })}
            </nav>
          )}
        </div>

        <div className="tsm-workstation-map-tools">
          <section className="tsm-workstation-panel tsm-workstation-time">
            <span className="tsm-workstation-eyebrow">4D · VISUAL TIME</span>
            <label htmlFor="tsm-workstation-scene-hour">Scene lighting time <strong>{String(sceneHour).padStart(2, '0')}:00</strong></label>
            <input id="tsm-workstation-scene-hour" type="range" min="0" max="23" step="1" value={sceneHour}
              onChange={(event) => handleHourChange(Number(event.target.value))} />
            <p>Changes presentation lighting only. It does not advance USGS observations, historical events, rainfall, forecasts, or hydraulic simulations.</p>
          </section>
          <section className="tsm-workstation-panel tsm-workstation-county" aria-labelledby="tsm-workstation-county-title">
            <span className="tsm-workstation-eyebrow">BOUNDARY CONTRACT · TIGERWEB ACS2026</span>
            <h3 id="tsm-workstation-county-title">Eight-county engineering scope</h3>
            <ul>
              {EIGHT_COUNTY_SCOPE.map((county) => (
                <li key={county.geoid}><strong>{county.name}</strong><span>{county.state} · GEOID {county.geoid}</span></li>
              ))}
            </ul>
            <label className="tsm-workstation-mesh-toggle">
              <input data-testid="tsm-workstation-mesh-toggle" type="checkbox" checked={showPartialBuildingMeshes}
                onChange={(event) => handleMeshToggle(event.target.checked)} />
              <span><strong>Posey 3D buildings</strong><small>Explicit opt-in · partial 12,450-tile LoD1 preview · not a complete height-verified census</small></span>
            </label>
            <label className="tsm-workstation-mesh-toggle">
              <input data-testid="tsm-workstation-imagery-toggle" type="checkbox" checked={showIndianaImagery}
                onChange={(event) => setShowIndianaImagery(event.target.checked)} />
              <span><strong>Indiana best-available orthoimagery</strong><small>Live IGIO/ArcGIS transparent aerial overlay across the Indiana corridor</small></span>
            </label>
            <button type="button" onClick={handleBoundaryToggle}>
              {showBoundaries ? 'Hide county boundaries' : 'Load exact eight-county boundaries'}
            </button>
            <p data-testid="tsm-workstation-boundary-status" role="status" aria-live="polite">{boundaryStatus}</p>
            <small>County scope is not a claim of complete data coverage. Each source layer retains its own acquisition, vintage, CRS, datum, and validation status.</small>
          </section>
        </div>
      </section>

      <section className="tsm-workstation-panel tsm-workstation-history" aria-label="Historical river timeline">
        <span className="tsm-workstation-eyebrow">TIME · SOURCE-DATED RECORDS</span>
        <h2>Historical river timeline</h2>
        <p>Historical event snapshots are separate from the visual scene clock and current USGS readings. Each value retains its station reference and source qualifier.</p>
        <CommunityFloodHistory />
      </section>

      <section id="tsm-workstation-runoff">
        <SCSRunoffWorkbench />
      </section>

      <section className="tsm-workstation-panel tsm-workstation-cec" aria-labelledby="tsm-workstation-cec-title">
        <span className="tsm-workstation-eyebrow">CE-C 4D · FREEBOARD &amp; TYPST PE PACKET</span>
        <h2 id="tsm-workstation-cec-title">Civil Engineering Freeboard &amp; Provenance HUD</h2>
        <p>Inspect EPSG:2966 / NAVD88 (GEOID18) structure freeboard, enforce the fail-closed USGS gage-zero gate, and export SHA-256 provenance packets for PE review.</p>
        <div className="tsm-workstation-cec-controls">
          <label htmlFor="tsm-cec-structure-select">Screening structure</label>
          <select
            id="tsm-cec-structure-select"
            value={selectedStructureId}
            onChange={(event) => setSelectedStructureId(event.target.value)}
          >
            {CE_C_SCREENING_STRUCTURES.map((s) => (
              <option key={s.structureId} value={s.structureId}>
                {s.structureId} · {s.parcelId} (Zone {s.sfhaZone})
              </option>
            ))}
          </select>
        </div>
        <CeCCommandHud
          selectedStructure={selectedCeCStructure}
          onExportTypstPacket={handleExportTypstPacket}
        />
        {cecPacketStatus && (
          <p className="tsm-workstation-method" role="status" aria-live="polite">{cecPacketStatus}</p>
        )}
      </section>

      <FourTierLod4Inspector
        structureId={selectedCeCStructure.structureId}
        lagNavd88Ft={selectedCeCStructure.lagNavd88Ft}
        bfeNavd88Ft={selectedCeCStructure.effectiveBfeNavd88Ft}
        wseNavd88Ft={selectedCeCStructure.modeledWseNavd88Ft}
        provenanceSha256={selectedCeCStructure.provenanceSha256}
        centroidLonDeg={activePreset.center[0]}
        centroidLatDeg={activePreset.center[1]}
      />

      <section className="tsm-workstation-panel tsm-workstation-river" aria-labelledby="tsm-workstation-river-title">
        <span className="tsm-workstation-eyebrow">RIVER BOARD · USER-TRIGGERED OBSERVATIONS</span>
        <h2 id="tsm-workstation-river-title">River board</h2>
        <p>Request an official USGS observation on demand. A gage height stays on its station reference; it is not a NAVD88 water-surface elevation.</p>
        <PagesUSGSGaugeReader />
        {!pages && import.meta.env.VITE_TSM_API_BASE_URL?.trim() ? (
          <details className="tsm-workstation-advanced-river">
            <summary>Advanced TSM server-backed river board</summary>
            <RiverGaugeBoard />
          </details>
        ) : (
          <p className="tsm-workstation-method">{pages ? 'The server-backed RiverGaugeBoard is intentionally disabled on static Pages, matching the existing River Watch contract. The direct USGS reader above is the public path.' : 'The server-backed RiverGaugeBoard requires a configured TSM API origin. The direct USGS reader above remains available without that backend.'}</p>
        )}
      </section>

      <TriStateAnchorFabricPanel />

      <section
        className="tsm-workstation-panel"
        data-testid="tsm-capabilities-gov-sources"
        aria-labelledby="tsm-capabilities-gov-title"
        style={{ marginTop: '1.25rem' }}
      >
        <span className="tsm-workstation-eyebrow">
          OPEN-SOURCE CAPABILITIES &amp; AUTHORITATIVE GOVERNMENT SOURCES
        </span>
        <h2 id="tsm-capabilities-gov-title" style={{ marginTop: '0.35rem', marginBottom: '0.5rem' }}>
          Platform Capabilities &amp; Government Data Sources
        </h2>
        <p style={{ marginBottom: '0.85rem' }}>
          Tri-State Systems Manager is free, open-source (Apache-2.0), and local-first. All modeled outputs are labeled{' '}
          <code>DERIVED</code> or <code>SCREENING_UNVERIFIED</code> and remain separate from official agency determinations.
        </p>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '0.85rem' }}>
          <article style={{ border: '1px solid #cbd5e1', borderRadius: '8px', padding: '0.85rem', background: '#ffffff' }}>
            <h3 style={{ margin: '0 0 0.4rem', fontSize: '1rem' }}>Core Engineering &amp; 4D Twin Capabilities</h3>
            <ul style={{ margin: 0, paddingLeft: '1.15rem', fontSize: '0.85rem', color: '#334155', lineHeight: 1.55 }}>
              <li><strong>3D/4D Engines:</strong> MapLibre 4D Valley Twin, Babylon.js 9.26.1 3D Tiles 1.1 (CityGML 3.0 / CityJSON 2.0 LOD0–LOD4), and Cesium 4D Globe.</li>
              <li><strong>2D Hydraulics &amp; Hydrology:</strong> Deterministic 2D Manning diffusive-wave + USDA NRCS SCS-CN runoff, Itzï 2D CLI adapter, and fail-closed HEC-RAS 2D HDF5 inspection.</li>
              <li><strong>Geotech &amp; CE-C Freeboard:</strong> Bishop simplified slope-stability screening and LAG/LFE vs. effective BFE freeboard packets with SHA-256 provenance.</li>
              <li><strong>13-Station Datum Gate:</strong> Fails closed on <code>NGVD29</code>-only (<code>03294500</code>) or unverified (<code>03293600</code>) gauges and flags agency datum deltas (<code>03322000</code>).</li>
            </ul>
          </article>
          <article style={{ border: '1px solid #cbd5e1', borderRadius: '8px', padding: '0.85rem', background: '#ffffff' }}>
            <h3 style={{ margin: '0 0 0.4rem', fontSize: '1rem' }}>Government Sources Used</h3>
            <ul style={{ margin: 0, paddingLeft: '1.15rem', fontSize: '0.85rem', color: '#334155', lineHeight: 1.55 }}>
              <li><strong>USGS Water Data OGC API &amp; 3DEP:</strong> <code>latest-continuous</code>, <code>monitoring-locations</code>, and 1 m DEM elevation rasters.</li>
              <li><strong>NOAA NWS NWPS &amp; NGS:</strong> <code>v1/gauges</code> flood categories, NAVD88/NGVD29 datums, GEOID18, and VDatum 4.9.</li>
              <li><strong>FEMA &amp; USACE:</strong> NFHL REST, OpenFEMA, National Inventory of Dams (NID), National Levee Database (NLD), eHydro, HEC-HMS 4.15, and HEC-RAS.</li>
              <li><strong>State &amp; Local GIS:</strong> Indiana GIO/IndianaMap, IGWS, IDNR, Posey County XSoft Parcels, Illinois ISGS/ILHMP, Kentucky KyFromAbove, Census TIGER/Line, USDA NRCS SSURGO, and EPA ECHO.</li>
            </ul>
          </article>
        </div>
      </section>

      <PublishedReleaseEvidence />

      <footer className="tsm-workstation-footer">
        <strong>Human authority remains final.</strong>
        <span>Presentation is not evidence, and evidence is not regulatory approval. Missing or unverified source coverage remains explicitly unavailable.</span>
      </footer>
    </main>
  );
}
