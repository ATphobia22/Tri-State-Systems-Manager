/**
 * Engineering Scenario Sandbox — calculate/compare with explicit uncertainty
 * and live 2D coupled SCS-CN + Diffusive-Wave hydraulic pipeline execution.
 */
import { useEffect, useMemo, useState } from "react";
import { computeLagBfeFreeboard } from "../lib/lag-bfe-freeboard";
import {
  fetchSolverCatalog,
  fetchVerifiedStationDatums,
  runBishopSlopeCheck,
  runScenarioWithBackend,
  type BishopGeotechResult,
  type ScenarioResult,
  type SolverCatalogEntry,
  type SolverEngineId,
  type VerifiedStationDatumRecord,
} from "../lib/scenario-runner";
import { getSignatureExperience } from "./signatureExperiences";

const exp = getSignatureExperience("engineering-scenario-sandbox")!;

const SANDBOX_ELEVATION_GRID: number[][] = [
  [376.0, 374.5, 373.0, 372.0, 373.2, 375.0],
  [375.5, 374.0, 372.5, 371.5, 372.7, 374.6],
  [375.0, 373.4, 372.0, 371.0, 372.2, 374.1],
  [374.6, 373.0, 371.5, 370.5, 371.8, 373.7],
  [374.2, 372.6, 371.1, 370.1, 371.4, 373.3],
  [373.8, 372.2, 370.8, 369.8, 371.0, 372.9],
];

export default function EngineeringScenarioSandboxView(): React.JSX.Element {
  const [lag, setLag] = useState(377.2);
  const [bfe, setBfe] = useState(375.0);
  const [curveNumber, setCurveNumber] = useState(84);
  const [peakIntensityInHr, setPeakIntensityInHr] = useState(2.4);
  const [engine, setEngine] = useState<SolverEngineId>("tsm-diffusion-2d");
  const [catalog, setCatalog] = useState<SolverCatalogEntry[]>([]);
  const [bridgeMode, setBridgeMode] = useState("checking…");
  const [busy, setBusy] = useState(false);
  const [scenarioResult, setScenarioResult] = useState<ScenarioResult | null>(null);
  const [scenarioError, setScenarioError] = useState<string | null>(null);
  const [bishopBusy, setBishopBusy] = useState(false);
  const [bishopResult, setBishopResult] = useState<BishopGeotechResult | null>(null);
  const [stationDatums, setStationDatums] = useState<VerifiedStationDatumRecord[]>([]);

  const result = useMemo(
    () => computeLagBfeFreeboard({ lagFt: lag, bfeFt: bfe, verticalDatum: "NAVD88" }),
    [lag, bfe],
  );

  useEffect(() => {
    let cancelled = false;
    fetchVerifiedStationDatums()
      .then((res) => {
        if (!cancelled) setStationDatums(res.stations);
      })
      .catch(() => {});
    fetchSolverCatalog()
      .then((cat) => {
        if (cancelled) return;
        setCatalog(cat.solvers);
        setBridgeMode(cat.bridgeMode);
      })
      .catch(() => {
        if (!cancelled) setBridgeMode("client-offline");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleRunBishop = async (): Promise<void> => {
    setBishopBusy(true);
    try {
      const res = await runBishopSlopeCheck({
        cohesionKpa: 12,
        frictionAngleDeg: 28,
        sliceWeightsKn: [120, 180, 140],
        sliceWidthsM: [2, 2, 2],
        alphaAnglesDeg: [12, 22, 30],
        porePressureKpa: [10, 15, 12],
        fosThreshold: 1.2,
      });
      setBishopResult(res);
    } finally {
      setBishopBusy(false);
    }
  };

  const handleRun2D = async (): Promise<void> => {
    setBusy(true);
    setScenarioError(null);
    try {
      const res = await runScenarioWithBackend(
        {
          name: "sandbox-coupled-2d",
          durationHrs: 2,
          dtSec: 20,
          grid: {
            nx: 6,
            ny: 6,
            dxFt: 100,
            manningN: 0.045,
            elevationFt: SANDBOX_ELEVATION_GRID,
          },
          rainfall: {
            curveNumber,
            watershedAreaSqMi: 1.2,
            timeHrs: [0, 0.5, 1.0, 1.5, 2.0],
            intensityInPerHr: [0.3, peakIntensityInHr, peakIntensityInHr * 0.6, 0.2, 0],
          },
          alertThresholds: {
            maxDepthFt: Math.max(0.1, lag - bfe),
            floodedCellCount: 12,
            peakDischargeCfs: 300,
          },
        },
        { engine, horizontalCrs: "EPSG:2966" },
      );
      setScenarioResult(res);
    } catch (err) {
      setScenarioError(err instanceof Error ? err.message : "2D scenario run failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ padding: 16, maxWidth: 960, margin: "0 auto", color: "#e2e8f0" }}>
      <h1 style={{ color: "#a78bfa" }}>{exp.title}</h1>
      <p>{exp.promise}</p>

      <div style={{ display: "grid", gap: 12, gridTemplateColumns: "1fr 1fr", marginTop: 16 }}>
        <label>
          LAG (ft, same datum as BFE)
          <input
            type="number"
            step="0.1"
            value={lag}
            onChange={(e) => setLag(Number(e.target.value))}
            style={{ display: "block", width: "100%", marginTop: 4 }}
          />
        </label>
        <label>
          BFE (ft)
          <input
            type="number"
            step="0.1"
            value={bfe}
            onChange={(e) => setBfe(Number(e.target.value))}
            style={{ display: "block", width: "100%", marginTop: 4 }}
          />
        </label>
      </div>

      <div
        style={{
          marginTop: 16,
          padding: 12,
          borderRadius: 8,
          border: "1px solid #334155",
          background: "#0f172a",
        }}
      >
        <div>
          freeboard = LAG − BFE = <strong>{result.freeboardRoundedFt} ft</strong> ({result.verticalDatum})
        </div>
        <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 8 }}>{result.disclaimer}</div>
        <div style={{ fontSize: 11, color: "#fbbf24", marginTop: 8 }}>Authority: {result.authority}</div>
      </div>

      <h2 style={{ fontSize: 16, marginTop: 24, color: "#38bdf8" }}>
        Coupled 2D Hydraulic + SCS-CN Pipeline ({bridgeMode})
      </h2>
      <div style={{ display: "grid", gap: 12, gridTemplateColumns: "1fr 1fr 1fr", marginTop: 8 }}>
        <label>
          SCS Curve Number (1–100)
          <input
            type="number"
            min="1"
            max="100"
            value={curveNumber}
            onChange={(e) => setCurveNumber(Number(e.target.value))}
            style={{ display: "block", width: "100%", marginTop: 4 }}
          />
        </label>
        <label>
          Peak Rainfall Intensity (in/hr)
          <input
            type="number"
            min="0"
            step="0.1"
            value={peakIntensityInHr}
            onChange={(e) => setPeakIntensityInHr(Number(e.target.value))}
            style={{ display: "block", width: "100%", marginTop: 4 }}
          />
        </label>
        <label>
          Solver Engine
          <select
            value={engine}
            onChange={(e) => setEngine(e.target.value as SolverEngineId)}
            style={{ display: "block", width: "100%", marginTop: 4 }}
          >
            <option value="tsm-diffusion-2d">tsm-diffusion-2d (Backend)</option>
            <option value="itzi-2d-cli">itzi-2d-cli (GRASS CLI)</option>
            <option value="local-diffusion-2d">local-diffusion-2d (Browser)</option>
          </select>
        </label>
      </div>

      {catalog.length > 0 && (
        <div style={{ fontSize: 11, color: "#94a3b8", marginTop: 6 }}>
          Available solvers: {catalog.map((s) => `${s.id} [${s.available ? "ready" : "unavailable"}]`).join(" · ")}
        </div>
      )}

      <button
        type="button"
        disabled={busy}
        onClick={() => void handleRun2D()}
        style={{
          marginTop: 12,
          padding: "8px 16px",
          borderRadius: 8,
          border: "1px solid #0284c7",
          background: "rgba(56,189,248,0.16)",
          color: "#38bdf8",
          fontWeight: 700,
          cursor: busy ? "wait" : "pointer",
        }}
      >
        {busy ? "Running 2D Solver…" : "Run Coupled 2D Scenario"}
      </button>

      {scenarioError && (
        <div style={{ marginTop: 8, color: "#f87171", fontSize: 12 }}>{scenarioError}</div>
      )}

      {scenarioResult && (
        <div
          style={{
            marginTop: 12,
            padding: 12,
            borderRadius: 8,
            border: "1px solid #1e293b",
            background: "#020617",
            fontSize: 12,
          }}
        >
          <div>
            <strong>Max Depth:</strong> {scenarioResult.inundation.maxDepthFt.toFixed(3)} ft ·{" "}
            <strong>Flooded Cells:</strong> {scenarioResult.inundation.floodedCellCount} ·{" "}
            <strong>Total Volume:</strong> {scenarioResult.inundation.totalVolumeFt3.toFixed(0)} ft³
          </div>
          {scenarioResult.runoff && (
            <div style={{ marginTop: 4 }}>
              <strong>SCS Runoff:</strong> {scenarioResult.runoff.totalRunoffInches.toFixed(3)} in ·{" "}
              <strong>Peak Discharge:</strong> {scenarioResult.runoff.peakDischargeCfs.toFixed(1)} cfs
            </div>
          )}
          <div style={{ marginTop: 4, color: "#94a3b8", fontSize: 11 }}>
            Mode: {scenarioResult.executionMeta?.mode} · Engine: {scenarioResult.executionMeta?.engine}
            {scenarioResult.executionMeta?.evidenceSha256
              ? ` · SHA-256: ${scenarioResult.executionMeta.evidenceSha256}`
              : ""}
          </div>
          {scenarioResult.alerts.length > 0 && (
            <ul style={{ marginTop: 8, paddingLeft: 18 }}>
              {scenarioResult.alerts.map((a) => (
                <li key={a.ruleId}>
                  {a.metric}: observed={a.observed === null ? "n/a" : a.observed.toFixed(2)} vs threshold={a.threshold} →{" "}
                  <strong>{String(a.triggered)}</strong>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <h2 style={{ fontSize: 16, marginTop: 24, color: "#34d399" }}>
        Levee / Riverbank Bishop Slope Stability Check
      </h2>
      <button
        type="button"
        disabled={bishopBusy}
        onClick={() => void handleRunBishop()}
        style={{
          marginTop: 8,
          padding: "8px 14px",
          borderRadius: 8,
          border: "1px solid #059669",
          background: "rgba(52,211,153,0.14)",
          color: "#34d399",
          fontWeight: 700,
          cursor: bishopBusy ? "wait" : "pointer",
        }}
      >
        {bishopBusy ? "Evaluating Bishop FoS…" : "Run Bishop Slope Stability"}
      </button>
      {bishopResult && (
        <div style={{ marginTop: 10, padding: 10, borderRadius: 8, border: "1px solid #1e293b", background: "#020617", fontSize: 12 }}>
          <strong>Factor of Safety (FoS):</strong> {bishopResult.factorOfSafety.toFixed(3)} ·{" "}
          <strong>Status:</strong> {bishopResult.status} ·{" "}
          <strong>Iterations:</strong> {bishopResult.iterations} ({bishopResult.mode})
        </div>
      )}

      {stationDatums.length > 0 && (
        <div style={{ marginTop: 24 }}>
          <h2 style={{ fontSize: 16, color: "#fbbf24" }}>
            Verified Tri-State Station NAVD88 Datum Gate ({stationDatums.length} stations)
          </h2>
          <div style={{ maxHeight: 200, overflowY: "auto", border: "1px solid #334155", borderRadius: 8, padding: 8, background: "#020617", fontSize: 11 }}>
            {stationDatums.map((st) => (
              <div key={st.site_no} style={{ padding: "4px 0", borderBottom: "1px solid #1e293b" }}>
                <strong>USGS-{st.site_no}</strong> ({st.nwps_lid ?? "no-lid"}) — {st.name}:{" "}
                {st.verified_navd88_ft !== null ? `${st.verified_navd88_ft} ft NAVD88` : "NAVD88 BLOCKED"}{" "}
                <span style={{ color: st.datum_status === "VERIFIED_NAVD88" ? "#34d399" : "#fbbf24" }}>
                  [{st.datum_status}]
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      <h2 style={{ fontSize: 16, marginTop: 24 }}>Math contracts</h2>
      <ul>
        {exp.mathContracts.map((m) => (
          <li key={m}>{m}</li>
        ))}
      </ul>

      <h2 style={{ fontSize: 16, marginTop: 24 }}>Sources</h2>
      <ul>
        {exp.sources.map((s) => (
          <li key={s.name}>
            <strong>{s.name}</strong> [{s.authority}] — {s.use}
          </li>
        ))}
      </ul>
    </div>
  );
}
