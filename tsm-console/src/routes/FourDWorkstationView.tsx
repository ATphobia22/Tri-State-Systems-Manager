import { useCallback, useState } from 'react';
import { Link } from 'react-router';
import CommunityFloodHistory from '../components/CommunityFloodHistory';
import PagesUSGSGaugeReader from '../components/PagesUSGSGaugeReader';
import PublishedReleaseEvidence from '../components/PublishedReleaseEvidence';
import RiverGaugeBoard from '../components/RiverGaugeBoard';
import SCSRunoffWorkbench from '../components/SCSRunoffWorkbench';
import TriStateDigitalTwinMap from '../components/TriStateDigitalTwinMap';
import TriStateAnchorFabricPanel from '../components/TriStateAnchorFabricPanel';
import { EIGHT_COUNTY_SCOPE } from '../lib/eight-county-scope';
import { supportsWebGL2 } from './AtlasGraphicsGuard';
import './FourDWorkstationView.css';

type SceneLight = 'day' | 'golden' | 'night';

const REGIONAL_VIEW = {
  id: 'engineering-eight',
  center: [-87.99, 37.96] as [number, number],
  zoom: 7.5,
  pitch: 40,
  bearing: 0,
};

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

export default function FourDWorkstationView(): JSX.Element {
  const [mapSupported] = useState(supportsWebGL2);
  const pages = import.meta.env.VITE_TSM_PAGES_ATLAS_HOME === 'true';
  const [sceneHour, setSceneHour] = useState(17);
  const [showBoundaries, setShowBoundaries] = useState(false);
  const [showPartialBuildingMeshes, setShowPartialBuildingMeshes] = useState(false);
  const [boundaryStatus, setBoundaryStatus] = useState('Off. No county geometry has been requested.');
  const [mapStatus, setMapStatus] = useState('Map initialization pending.');

  const onMapStatus = useCallback((status: string) => setMapStatus(status), []);
  const onBoundaryStatus = useCallback((status: string) => setBoundaryStatus(status), []);

  return (
    <main className="tsm-workstation" data-testid="tsm-workstation-root">
      <header className="tsm-workstation-header">
        <div>
          <p className="tsm-workstation-eyebrow">TRI-STATE SYSTEMS MANAGER · PUBLIC OPERATIONS SURFACE</p>
          <h1>Tri-State 4D Workstation</h1>
          <p>Eight-county regional atlas, temporal context, event runoff, river observations, and published release evidence.</p>
          <div className="tsm-workstation-meta">
            <span>Indiana · Illinois · Kentucky</span>
            <span>Eight-county engineering scope</span>
            <span>Public · no sign-in required</span>
          </div>
        </div>
        <nav aria-label="Workstation destinations" className="tsm-workstation-links">
          <Link to="/atlas">Full 4D Atlas</Link>
          <Link to="/river-watch">River Watch</Link>
          <Link to="/flood-sim">Flood workbench</Link>
          <Link to="/ledger">Evidence ledger</Link>
        </nav>
      </header>

      <section className="tsm-workstation-map-section" aria-labelledby="tsm-workstation-map-title">
        <div className="tsm-workstation-section-heading">
          <div>
            <span className="tsm-workstation-eyebrow">MAPLIBRE · REGIONAL VIEW</span>
            <h2 id="tsm-workstation-map-title">Eight-county atlas</h2>
            <p>MapLibre is the primary regional map. The boundary overlay uses exact Census county GEOIDs, not a bounding-box approximation.</p>
          </div>
          <div className="tsm-workstation-map-status" data-testid="tsm-workstation-map-status" role="status" aria-live="polite">{mapStatus}</div>
        </div>
        <div className="tsm-workstation-map-frame" data-testid="tsm-workstation-map">
          {mapSupported ? (
            <TriStateDigitalTwinMap
              regionalAtlas
              regionalView={REGIONAL_VIEW}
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
        </div>
        <div className="tsm-workstation-map-tools">
          <section className="tsm-workstation-panel tsm-workstation-time">
            <span className="tsm-workstation-eyebrow">4D · VISUAL TIME</span>
            <label htmlFor="tsm-workstation-scene-hour">Scene lighting time <strong>{String(sceneHour).padStart(2, '0')}:00</strong></label>
            <input id="tsm-workstation-scene-hour" type="range" min="0" max="23" step="1" value={sceneHour}
              onChange={(event) => setSceneHour(Number(event.target.value))} />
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
                onChange={(event) => setShowPartialBuildingMeshes(event.target.checked)} />
              <span><strong>Posey 3D buildings</strong><small>Explicit opt-in · partial 12,450-tile LoD1 preview · not a complete height-verified census</small></span>
            </label>
            <button type="button" onClick={() => setShowBoundaries((value) => !value)}>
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
