/**
 * Scenario Studio panel — cascading impact rehearsal on Twin Canvas.
 * SIMULATION_DEMO only; human-triggered; missing evidence stays explicitly unavailable.
 */
import { useEffect, useMemo, useState } from 'react';
import {
  ADAPTATION_OPTIONS,
  SCENARIO_EVENTS,
  SCREENING_CRITICAL_FACILITIES,
  runScenarioStudio,
  type AdaptationId,
  type CriticalFacility,
  type ScenarioEventId,
  type ScenarioStudioResult,
  type ImpactSeverity,
} from '../lib/scenario-studio';
import { loadCriticalFacilitiesCatalog } from '../lib/critical-facilities';
import {
  downloadEvidencePackage,
  exportScenarioStudioEvidence,
} from '../lib/scenario-evidence-export';
import FloodScenarioAnimation from './FloodScenarioAnimation';
import {
  fetchSolverCatalog,
  runScenarioWithBackend,
  type ScenarioDefinition,
  type ScenarioResult,
  type SolverCatalogEntry,
  type SolverEngineId,
} from '../lib/scenario-runner';

const POSEY_VALLEY_PATCH_DEM: number[][] = [
  [368.0, 366.5, 364.2, 362.0, 362.1, 364.5, 366.8, 368.5],
  [367.5, 365.8, 363.5, 361.4, 361.6, 363.8, 366.2, 368.1],
  [367.0, 365.1, 362.8, 360.8, 361.0, 363.2, 365.7, 367.6],
  [366.5, 364.6, 362.1, 360.2, 360.4, 362.6, 365.1, 367.0],
  [366.0, 364.0, 361.5, 359.7, 359.9, 362.1, 364.5, 366.4],
  [365.6, 363.5, 361.0, 359.2, 359.4, 361.6, 364.0, 365.9],
  [365.1, 363.0, 360.5, 358.8, 359.0, 361.1, 363.5, 365.4],
  [364.8, 362.6, 360.1, 358.4, 358.6, 360.7, 363.1, 365.0],
];

function buildCoupled2DScenario(eventId: ScenarioEventId, adaptationId: AdaptationId): ScenarioDefinition {
  const cnByEvent: Record<ScenarioEventId, { cn: number; peakInHr: number }> = {
    'screening-100yr': { cn: 82, peakInHr: 2.1 },
    'screening-500yr': { cn: 88, peakInHr: 3.4 },
    'historical-1937-context': { cn: 91, peakInHr: 3.9 },
    'compound-rain-rise': { cn: 86, peakInHr: 2.8 },
  };
  const manningFactorByAdapt: Record<AdaptationId, number> = {
    none: 0.045,
    'temporary-road-closure': 0.048,
    'elevated-access-route': 0.05,
    'facility-hardening-awareness': 0.046,
    'buyout-zone-awareness': 0.055,
  };
  const cfg = cnByEvent[eventId] ?? cnByEvent['screening-100yr'];
  return {
    name: `posey-${eventId}-${adaptationId}`,
    durationHrs: 2,
    dtSec: 20,
    grid: {
      nx: 8,
      ny: 8,
      dxFt: 100,
      manningN: manningFactorByAdapt[adaptationId] ?? 0.045,
      elevationFt: POSEY_VALLEY_PATCH_DEM,
    },
    rainfall: {
      curveNumber: cfg.cn,
      watershedAreaSqMi: 1.4,
      timeHrs: [0, 0.5, 1.0, 1.5, 2.0],
      intensityInPerHr: [0.4, cfg.peakInHr, cfg.peakInHr * 0.65, 0.25, 0],
    },
    alertThresholds: {
      maxDepthFt: 0.5,
      floodedCellCount: 16,
      peakDischargeCfs: 350,
    },
  };
}

const SEV_COLOR: Record<ImpactSeverity, string> = {
  none: '#64748b',
  watch: '#38bdf8',
  elevated: '#fbbf24',
  severe: '#f87171',
};

type Props = {
  onResult?: (result: ScenarioStudioResult | null) => void;
};

export default function ScenarioStudioPanel({ onResult }: Props): React.JSX.Element {
  const [eventId, setEventId] = useState<ScenarioEventId>('screening-100yr');
  const [adaptationId, setAdaptationId] = useState<AdaptationId>('none');
  const [result, setResult] = useState<ScenarioStudioResult | null>(null);
  const [facilities, setFacilities] = useState<readonly CriticalFacility[]>(SCREENING_CRITICAL_FACILITIES);
  const [catalogNote, setCatalogNote] = useState('Loading facility inventory…');
  const [reviewer, setReviewer] = useState('');
  const [reason, setReason] = useState('');
  const [exportBusy, setExportBusy] = useState(false);
  const [exportMsg, setExportMsg] = useState<string | null>(null);
  const [solverEngine, setSolverEngine] = useState<SolverEngineId>('tsm-diffusion-2d');
  const [solverCatalog, setSolverCatalog] = useState<SolverCatalogEntry[]>([]);
  const [solverBridgeMode, setSolverBridgeMode] = useState<string>('checking…');
  const [solver2DBusy, setSolver2DBusy] = useState(false);
  const [solver2DResult, setSolver2DResult] = useState<ScenarioResult | null>(null);
  const [solver2DError, setSolver2DError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchSolverCatalog()
      .then((cat) => {
        if (cancelled) return;
        setSolverCatalog(cat.solvers);
        setSolverBridgeMode(cat.bridgeMode);
      })
      .catch(() => {
        if (!cancelled) setSolverBridgeMode('client-offline');
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    loadCriticalFacilitiesCatalog()
      .then((c) => {
        if (cancelled) return;
        setFacilities(c.features);
        setCatalogNote(`${c.authorityClass} · ${c.features.length} facilities · ${c.source.slice(0, 80)}`);
      })
      .catch(() => {
        if (!cancelled) setCatalogNote('Using built-in screening pins');
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const eventMeta = useMemo(
    () => SCENARIO_EVENTS.find((e) => e.id === eventId) ?? SCENARIO_EVENTS[0],
    [eventId],
  );

  const run = (): void => {
    const next = runScenarioStudio(eventId, adaptationId, facilities);
    setResult(next);
    setExportMsg(null);
    onResult?.(next);
  };

  const runCoupled2DSolver = async (): Promise<void> => {
    setSolver2DBusy(true);
    setSolver2DError(null);
    try {
      const def = buildCoupled2DScenario(eventId, adaptationId);
      const res2d = await runScenarioWithBackend(def, {
        engine: solverEngine,
        horizontalCrs: 'EPSG:2966',
      });
      setSolver2DResult(res2d);
    } catch (err) {
      setSolver2DError(err instanceof Error ? err.message : '2D solver execution failed');
    } finally {
      setSolver2DBusy(false);
    }
  };

  const clear = (): void => {
    setResult(null);
    setSolver2DResult(null);
    setSolver2DError(null);
    setExportMsg(null);
    onResult?.(null);
  };

  const exportMerkle = async (): Promise<void> => {
    if (!result) return;
    setExportBusy(true);
    setExportMsg(null);
    try {
      const exp = await exportScenarioStudioEvidence(result, {
        reviewer_identity: reviewer || undefined,
        review_reason: reason || undefined,
      });
      downloadEvidencePackage(exp.package, `tsm-scenario-${exp.evidence_id}.json`);
      setExportMsg(`Stamped ${exp.evidence_id} · root ${exp.merkleRoot.slice(0, 12)}… · ${exp.label}`);
    } catch (e) {
      setExportMsg(e instanceof Error ? e.message : 'Export failed');
    } finally {
      setExportBusy(false);
    }
  };

  return (
    <div
      role="region"
      aria-label="Scenario Studio cascading impacts"
      style={{
        marginTop: 10,
        padding: 10,
        borderRadius: 8,
        border: '1px solid #334155',
        background: 'rgba(15,23,42,0.9)',
      }}
    >
      <strong style={{ color: '#fbbf24' }}>Scenario Studio · cascading impacts</strong>
      <div style={{ marginTop: 4, color: '#94a3b8', fontSize: 11 }}>
        SIMULATION_DEMO / SCENARIO · relative screening only · not SFHA · not a warning system · human authority final
      </div>
      <div style={{ marginTop: 4, fontSize: 10, color: '#64748b' }}>{catalogNote}</div>

      <label style={{ display: 'block', marginTop: 8, fontSize: 11, color: '#cbd5e1' }}>
        Event
        <select
          value={eventId}
          onChange={(e) => setEventId(e.target.value as ScenarioEventId)}
          style={{ display: 'block', width: '100%', marginTop: 4, minHeight: 40, background: '#020617', color: '#e2e8f0', border: '1px solid #1e293b', borderRadius: 6 }}
        >
          {SCENARIO_EVENTS.map((e) => (
            <option key={e.id} value={e.id}>
              {e.label}
            </option>
          ))}
        </select>
      </label>
      <div style={{ marginTop: 4, fontSize: 11, color: '#64748b' }}>{eventMeta.description}</div>

      <label style={{ display: 'block', marginTop: 8, fontSize: 11, color: '#cbd5e1' }}>
        Adaptation
        <select
          value={adaptationId}
          onChange={(e) => setAdaptationId(e.target.value as AdaptationId)}
          style={{ display: 'block', width: '100%', marginTop: 4, minHeight: 40, background: '#020617', color: '#e2e8f0', border: '1px solid #1e293b', borderRadius: 6 }}
        >
          {ADAPTATION_OPTIONS.map((a) => (
            <option key={a.id} value={a.id}>
              {a.label}
            </option>
          ))}
        </select>
      </label>

      <div style={{ display: 'flex', gap: 6, marginTop: 8, flexWrap: 'wrap' }}>
        <button
          type="button"
          onClick={run}
          style={{
            minHeight: 44,
            padding: '0.5rem 0.9rem',
            borderRadius: 8,
            border: '1px solid #854d0e',
            background: 'rgba(251,191,36,0.15)',
            color: '#fbbf24',
            fontWeight: 700,
            cursor: 'pointer',
          }}
        >
          Run scenario (human-triggered)
        </button>
        <button
          type="button"
          onClick={clear}
          style={{
            minHeight: 44,
            padding: '0.5rem 0.9rem',
            borderRadius: 8,
            border: '1px solid #1e293b',
            background: '#020617',
            color: '#94a3b8',
            cursor: 'pointer',
          }}
        >
          Clear
        </button>
      </div>

      {result && (
        <div style={{ marginTop: 10 }}>
          <div style={{ color: '#fbbf24', fontWeight: 600 }}>
            Residual risk index (screening): {result.residualRiskIndex.toFixed(3)} · {result.label}
          </div>
          <div style={{ fontSize: 11, color: '#64748b', marginTop: 2 }}>
            Ran {result.runAt} · {result.event.evidenceNote}
          </div>
          <ul style={{ margin: '8px 0 0', paddingLeft: 16, fontSize: 11 }}>
            {result.impacts.map((row) => (
              <li key={row.assetId} style={{ marginBottom: 4, color: SEV_COLOR[row.severity] }}>
                <strong>{row.assetName}</strong> ({row.category}) — {row.severity} · {row.score.toFixed(2)}
              </li>
            ))}
          </ul>

          <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid #334155' }}>
            <strong style={{ fontSize: 11, color: '#a78bfa' }}>Merkle-stamped evidence export</strong>
            <div style={{ fontSize: 10, color: '#64748b', marginTop: 2 }}>
              Local client ledger · SCENARIO only · optional reviewer fields do not elevate to REGULATORY
            </div>
            <label style={{ display: 'block', marginTop: 6, fontSize: 11, color: '#cbd5e1' }}>
              Reviewer (optional)
              <input
                value={reviewer}
                onChange={(e) => setReviewer(e.target.value)}
                placeholder="name or role"
                style={{ display: 'block', width: '100%', marginTop: 4, minHeight: 36, background: '#020617', color: '#e2e8f0', border: '1px solid #1e293b', borderRadius: 6 }}
              />
            </label>
            <label style={{ display: 'block', marginTop: 6, fontSize: 11, color: '#cbd5e1' }}>
              Reason (optional)
              <input
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="why exporting this scenario"
                style={{ display: 'block', width: '100%', marginTop: 4, minHeight: 36, background: '#020617', color: '#e2e8f0', border: '1px solid #1e293b', borderRadius: 6 }}
              />
            </label>
            <button
              type="button"
              disabled={exportBusy}
              onClick={() => void exportMerkle()}
              style={{
                marginTop: 8,
                minHeight: 44,
                padding: '0.5rem 0.9rem',
                borderRadius: 8,
                border: '1px solid #5b21b6',
                background: 'rgba(167,139,250,0.15)',
                color: '#c4b5fd',
                fontWeight: 700,
                cursor: exportBusy ? 'wait' : 'pointer',
              }}
            >
              {exportBusy ? 'Stamping…' : 'Export Merkle-stamped package'}
            </button>
            {exportMsg && (
              <div style={{ marginTop: 6, fontSize: 11, color: '#a78bfa' }}>{exportMsg}</div>
            )}
          </div>

          <p style={{ marginTop: 8, fontSize: 10, color: '#78716c' }}>{result.disclaimer}</p>
        </div>
      )}

      <div style={{ marginTop: 12, paddingTop: 10, borderTop: '1px solid #334155' }}>
        <strong style={{ fontSize: 11, color: '#38bdf8' }}>
          2D Hydraulic Solver Backend (SCS-CN + Diffusive Wave)
        </strong>
        <div style={{ fontSize: 10, color: '#64748b', marginTop: 2 }}>
          Bridge: {solverBridgeMode} · CRS: EPSG:2966 / NAVD88 / GEOID18 · MODELED + DERIVED
        </div>
        <label style={{ display: 'block', marginTop: 6, fontSize: 11, color: '#cbd5e1' }}>
          Solver engine
          <select
            value={solverEngine}
            onChange={(e) => setSolverEngine(e.target.value as SolverEngineId)}
            style={{
              display: 'block',
              width: '100%',
              marginTop: 4,
              minHeight: 38,
              background: '#020617',
              color: '#e2e8f0',
              border: '1px solid #1e293b',
              borderRadius: 6,
            }}
          >
            <option value="tsm-diffusion-2d">TSM 2D Diffusive-Wave + SCS-CN (Backend)</option>
            <option value="itzi-2d-cli">Itzi 2D Shallow-Water CLI (GRASS GIS)</option>
            <option value="local-diffusion-2d">Local Browser 2D Diffusive-Wave (Offline)</option>
          </select>
        </label>
        {solverCatalog.length > 0 && (
          <div style={{ marginTop: 4, fontSize: 10, color: '#94a3b8' }}>
            Registered engines: {solverCatalog.map((s) => `${s.id} (${s.available ? 'ready' : 'unavailable'})`).join(' · ')}
          </div>
        )}
        <button
          type="button"
          disabled={solver2DBusy}
          onClick={() => void runCoupled2DSolver()}
          style={{
            marginTop: 8,
            minHeight: 40,
            padding: '0.45rem 0.85rem',
            borderRadius: 8,
            border: '1px solid #0284c7',
            background: 'rgba(56,189,248,0.14)',
            color: '#38bdf8',
            fontWeight: 700,
            cursor: solver2DBusy ? 'wait' : 'pointer',
          }}
        >
          {solver2DBusy ? 'Running 2D solver…' : 'Run 2D hydraulic pipeline'}
        </button>
        {solver2DError && (
          <div style={{ marginTop: 6, fontSize: 11, color: '#f87171' }}>{solver2DError}</div>
        )}
        {solver2DResult && (
          <div style={{ marginTop: 8, padding: 8, borderRadius: 6, background: '#020617', border: '1px solid #1e293b', fontSize: 11 }}>
            <div style={{ color: '#38bdf8', fontWeight: 600 }}>
              Max depth: {solver2DResult.inundation.maxDepthFt.toFixed(3)} ft · Flooded cells: {solver2DResult.inundation.floodedCellCount} · Vol: {solver2DResult.inundation.totalVolumeFt3.toFixed(0)} ft³
            </div>
            {solver2DResult.runoff && (
              <div style={{ color: '#cbd5e1', marginTop: 3 }}>
                SCS Runoff: {solver2DResult.runoff.totalRunoffInches.toFixed(3)} in · Peak Q: {solver2DResult.runoff.peakDischargeCfs.toFixed(1)} cfs
              </div>
            )}
            <div style={{ color: '#94a3b8', marginTop: 3, fontSize: 10 }}>
              Mode: {solver2DResult.executionMeta?.mode} · Engine: {solver2DResult.executionMeta?.engine}
              {solver2DResult.executionMeta?.cflDtMaxSec ? ` · CFL dt_max: ${solver2DResult.executionMeta.cflDtMaxSec.toFixed(2)}s` : ''}
            </div>
            {solver2DResult.executionMeta?.evidenceSha256 && (
              <div style={{ color: '#a78bfa', marginTop: 2, fontSize: 10, wordBreak: 'break-all' }}>
                SHA-256: {solver2DResult.executionMeta.evidenceSha256}
              </div>
            )}
            {solver2DResult.executionMeta?.fallbackReason && (
              <div style={{ color: '#fbbf24', marginTop: 2, fontSize: 10 }}>
                Fallback: {solver2DResult.executionMeta.fallbackReason}
              </div>
            )}
          </div>
        )}
      </div>

      <FloodScenarioAnimation />
    </div>
  );
}
