import { useCallback, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import CommunityFloodHistory from '../components/CommunityFloodHistory';
import PagesUSGSGaugeReader from '../components/PagesUSGSGaugeReader';
import PublishedReleaseEvidence from '../components/PublishedReleaseEvidence';
import RiverGaugeBoard from '../components/RiverGaugeBoard';
import SCSRunoffWorkbench from '../components/SCSRunoffWorkbench';
import TriStateDigitalTwinMap from '../components/TriStateDigitalTwinMap';
import TriStateAnchorFabricPanel from '../components/TriStateAnchorFabricPanel';
import { EIGHT_COUNTY_SCOPE } from '../lib/eight-county-scope';
import {
  findRiverValleyCameraPreset,
  RIVER_VALLEY_CAMERA_PRESETS,
} from '../lib/river-valley-camera-presets';
import { supportsWebGL2 } from './AtlasGraphicsGuard';
import './FourDWorkstationView.css';

type SceneLight = 'day' | 'golden' | 'night';

const REGIONAL_LAYERS = Object.freeze({
  gauges: true,
  surveys: true,
  historic: false,
  dnr: false,
  preserves: false,
  illinois: false,
  kentucky: false,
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

  const [activeViewId, setActiveViewId] = useState<string>(() => findRiverValleyCameraPreset(searchParams.get('view')).id);
  const [sceneHour, setSceneHour] = useState<number>(() => parseInitialHour(searchParams.get('hour')));
  const [showBoundaries, setShowBoundaries] = useState<boolean>(() => searchParams.get('bounds') === '1');
  const [showPartialBuildingMeshes, setShowPartialBuildingMeshes] = useState<boolean>(() => searchParams.get('mesh') === '1');
  const [boundaryStatus, setBoundaryStatus] = useState('Off. No county geometry has been requested.');
  const [mapStatus, setMapStatus] = useState('Map initialization pending.');
  const [permalinkCopied, setPermalinkCopied] = useState(false);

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
  const onBoundaryStatus = useCallback((status: string) => setBoundaryStatus(status), []);

  return (
    <main className="tsm-workstation" data-testid="tsm-workstation-root">
      <header className="tsm-workstation-header">
        <div>
          <p className="tsm-workstation-eyebrow">TRI-STATE SYSTEMS MANAGER · 4D RIVER VALLEY PORTAL</p>
          <h1>Tri-State 4D Workstation</h1>
          <p>Viewport-first Tri-State River Valley engineering console · 9-county spatial scope, temporal lighting, event runoff, river observations, and published release evidence.</p>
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
            <span className="tsm-workstation-eyebrow">MAPLIBRE · 4D REGIONAL VIEWPORT</span>
            <h2 id="tsm-workstation-map-title">Nine-county river valley &amp; landmark portal</h2>
            <p>MapLibre is the primary regional viewport. Jump across all 9 Tri-State counties and key Ohio–Wabash engineering landmarks, or load exact Census county GEOIDs.</p>
          </div>
          <div className="tsm-workstation-map-status" data-testid="tsm-workstation-map-status" role="status" aria-live="polite">{mapStatus}</div>
        </div>

        <div className="tsm-workstation-map-frame tsm-workstation-hero-frame" data-testid="tsm-workstation-map">
          {mapSupported ? (
            <TriStateDigitalTwinMap
              regionalAtlas
              regionalView={regionalView}
              regionalLayers={REGIONAL_LAYERS}
              hideSidebar
              lightPreset={sceneLightForHour(sceneHour)}
              showIndianaImagery={false}
              showEightCountyBoundaries={showBoundaries}
              regionalBuildingMeshes={showPartialBuildingMeshes}
              onCountyBoundaryStatusChange={onBoundaryStatus}
              onStatusChange={onMapStatus}
            />
          ) : (
            <div className="tsm-workstation-map-fallback" role="status">
              <h3>Interactive map unavailable in this browser</h3>
              <p>WebGL2 could not be initialized. Runoff, river observations, historical records, county scope, and release evidence remain available below.</p>
            </div>
          )}

          <div className="tsm-workstation-hud-top-left" aria-label="Active viewport telemetry and datum">
            <span className="tsm-hud-badge">{activePreset.kind === 'landmark' ? 'LANDMARK' : activePreset.kind === 'county' ? `COUNTY · ${activePreset.fips}` : 'REGIONAL OVERVIEW'}</span>
            <strong>{activePreset.label}</strong>
            <small>
              {activePreset.primaryGage ? `Primary gage: ${activePreset.primaryGage} · ` : ''}
              EPSG:26916 · NAVD88 · Human Authority Final
            </small>
          </div>

          <div className="tsm-workstation-hud-top-right" aria-label="Viewport quick actions">
            <Link to="/cesium" className="tsm-hud-pill">Cesium 4D</Link>
            <Link to="/scene-studio" className="tsm-hud-pill">Babylon Showcase</Link>
            <button type="button" className="tsm-hud-pill-btn" onClick={handleCopyPermalink}>
              {permalinkCopied ? 'Permalink copied' : 'Copy permalink'}
            </button>
          </div>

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

      <PublishedReleaseEvidence />

      <footer className="tsm-workstation-footer">
        <strong>Human authority remains final.</strong>
        <span>Presentation is not evidence, and evidence is not regulatory approval. Missing or unverified source coverage remains explicitly unavailable.</span>
      </footer>
    </main>
  );
}
