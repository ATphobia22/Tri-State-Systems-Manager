import { useState, type FormEvent, type ChangeEvent } from 'react';
import { computeSCSRunoff, type SCSRunoffOutput } from '../lib/hydrology-runoff';
import { buildUniformEventRunoffInput, type UniformEventRunoffForm } from '../lib/workstation-models';
import { runScenarioWithBackend, type ScenarioResult } from '../lib/scenario-runner';

const EMPTY_FORM: UniformEventRunoffForm = {
  curveNumber: '',
  watershedAreaSqMi: '',
  rainfallInches: '',
  durationHours: '',
};

const WORKBENCH_DEM_PATCH: number[][] = [
  [368.0, 366.2, 364.0, 362.5, 364.1, 366.5],
  [367.5, 365.7, 363.4, 361.9, 363.6, 366.0],
  [367.0, 365.1, 362.8, 361.3, 363.0, 365.4],
  [366.4, 364.5, 362.2, 360.7, 362.4, 364.8],
  [365.9, 364.0, 361.6, 360.1, 361.8, 364.2],
  [365.4, 363.5, 361.1, 359.6, 361.3, 363.7],
];

export default function SCSRunoffWorkbench(): JSX.Element {
  const [form, setForm] = useState<UniformEventRunoffForm>(EMPTY_FORM);
  const [result, setResult] = useState<SCSRunoffOutput | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [handoffBusy, setHandoffBusy] = useState(false);
  const [handoffResult, setHandoffResult] = useState<ScenarioResult | null>(null);
  const [handoffError, setHandoffError] = useState<string | null>(null);

  const update = (field: keyof UniformEventRunoffForm) => (event: ChangeEvent<HTMLInputElement>): void => {
    setForm((current) => ({ ...current, [field]: event.target.value }));
    setResult(null);
    setHandoffResult(null);
    setHandoffError(null);
    setError(null);
  };

  const calculate = (event: FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    try {
      const input = buildUniformEventRunoffInput(form);
      setResult(computeSCSRunoff(input));
      setHandoffResult(null);
      setHandoffError(null);
      setError(null);
    } catch (cause) {
      setResult(null);
      setError(cause instanceof Error ? cause.message : 'Runoff calculation could not be completed.');
    }
  };

  const routeTo2DSolver = async (): Promise<void> => {
    setHandoffBusy(true);
    setHandoffError(null);
    try {
      const input = buildUniformEventRunoffInput(form);
      const durationHrs = Math.max(0.25, Number(form.durationHours) || 1);
      const res2d = await runScenarioWithBackend({
        name: 'scs-workbench-2d-handoff',
        durationHrs,
        dtSec: 20,
        grid: {
          nx: 6,
          ny: 6,
          dxFt: 100,
          manningN: 0.045,
          elevationFt: WORKBENCH_DEM_PATCH,
        },
        rainfall: {
          curveNumber: input.curveNumber,
          watershedAreaSqMi: input.watershedAreaSqMi,
          timeHrs: input.rainfallTimeHrs,
          intensityInPerHr: input.rainfallIntensityInPerHr,
        },
        alertThresholds: {
          maxDepthFt: 0.5,
          floodedCellCount: 12,
        },
      });
      setHandoffResult(res2d);
    } catch (cause) {
      setHandoffError(cause instanceof Error ? cause.message : '2D solver handoff failed.');
    } finally {
      setHandoffBusy(false);
    }
  };

  return (
    <section className="tsm-workstation-panel" aria-labelledby="tsm-runoff-title">
      <div className="tsm-workstation-panel-heading">
        <span className="tsm-workstation-eyebrow">HYDROLOGY · USER INPUT</span>
        <h2 id="tsm-runoff-title">Event runoff workbench</h2>
        <p>Enter the event assumptions. No rainfall, watershed area, or Curve Number is prefilled.</p>
      </div>
      <form className="tsm-runoff-form" onSubmit={calculate}>
        <label>
          Curve Number (0–100)
          <input type="number" min="0.01" max="100" step="0.01" inputMode="decimal"
            data-testid="runoff-curve-number" value={form.curveNumber} onChange={update('curveNumber')} required />
        </label>
        <label>
          Watershed area (square miles)
          <input type="number" min="0.000001" step="any" inputMode="decimal"
            data-testid="runoff-area" value={form.watershedAreaSqMi} onChange={update('watershedAreaSqMi')} required />
        </label>
        <label>
          Event rainfall (inches)
          <input type="number" min="0" step="any" inputMode="decimal"
            data-testid="runoff-rainfall" value={form.rainfallInches} onChange={update('rainfallInches')} required />
        </label>
        <label>
          Event duration (hours)
          <input type="number" min="0.000001" step="any" inputMode="decimal"
            data-testid="runoff-duration" value={form.durationHours} onChange={update('durationHours')} required />
        </label>
        <div className="tsm-runoff-actions">
          <button data-testid="runoff-calculate" type="submit">Calculate SCS runoff</button>
          <button type="button" className="tsm-workstation-secondary" onClick={() => {
            setForm(EMPTY_FORM);
            setResult(null);
            setHandoffResult(null);
            setHandoffError(null);
            setError(null);
          }}>Clear inputs</button>
        </div>
      </form>
      {error && <p className="tsm-workstation-error" role="alert">{error}</p>}
      {result && (
        <div className="tsm-runoff-result" data-testid="runoff-result" aria-live="polite">
          <div><span>Total event runoff depth</span><strong>{result.totalRunoffInches.toFixed(3)} in</strong></div>
          <div><span>Event-average discharge</span><strong>{(result.dischargeCfs[1] ?? 0).toFixed(2)} cfs</strong></div>
          <p>MODELED · DERIVED · {result.provenance.modelVersion}. One uniform-rainfall interval; this is not a routed peak-flow hydrograph.</p>
          <div style={{ marginTop: 8 }}>
            <button
              type="button"
              disabled={handoffBusy}
              onClick={() => void routeTo2DSolver()}
              className="tsm-workstation-secondary"
            >
              {handoffBusy ? 'Routing into 2D solver…' : 'Route into 2D Diffusive-Wave Solver'}
            </button>
          </div>
          {handoffError && <p className="tsm-workstation-error" role="alert">{handoffError}</p>}
          {handoffResult && (
            <div style={{ marginTop: 8, fontSize: 12 }}>
              <strong>2D Inundation Handoff ({handoffResult.executionMeta?.mode}):</strong>{' '}
              Max depth {handoffResult.inundation.maxDepthFt.toFixed(3)} ft ·{' '}
              Flooded cells {handoffResult.inundation.floodedCellCount} ·{' '}
              Vol {handoffResult.inundation.totalVolumeFt3.toFixed(0)} ft³
              {handoffResult.executionMeta?.evidenceSha256 && (
                <div style={{ fontSize: 11, opacity: 0.85, wordBreak: 'break-all' }}>
                  SHA-256: {handoffResult.executionMeta.evidenceSha256}
                </div>
              )}
            </div>
          )}
        </div>
      )}
      <p className="tsm-workstation-method">
        Method: USDA NRCS SCS Curve Number event runoff, Ia = 0.2S. Assumes uniform rainfall and a lumped watershed.
        No channel routing, baseflow, antecedent-moisture adjustment, calibration, or observed rainfall is included.
        Results are screening calculations, not forecasts, regulatory determinations, or engineering designs.
      </p>
    </section>
  );
}
