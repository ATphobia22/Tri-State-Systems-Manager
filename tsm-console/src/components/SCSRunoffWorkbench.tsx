import { useState, type FormEvent, type ChangeEvent } from 'react';
import { computeSCSRunoff, type SCSRunoffOutput } from '../lib/hydrology-runoff';
import { buildUniformEventRunoffInput, type UniformEventRunoffForm } from '../lib/workstation-models';

const EMPTY_FORM: UniformEventRunoffForm = {
  curveNumber: '',
  watershedAreaSqMi: '',
  rainfallInches: '',
  durationHours: '',
};

export default function SCSRunoffWorkbench(): JSX.Element {
  const [form, setForm] = useState<UniformEventRunoffForm>(EMPTY_FORM);
  const [result, setResult] = useState<SCSRunoffOutput | null>(null);
  const [error, setError] = useState<string | null>(null);

  const update = (field: keyof UniformEventRunoffForm) => (event: ChangeEvent<HTMLInputElement>): void => {
    setForm((current) => ({ ...current, [field]: event.target.value }));
    setResult(null);
    setError(null);
  };

  const calculate = (event: FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    try {
      const input = buildUniformEventRunoffInput(form);
      setResult(computeSCSRunoff(input));
      setError(null);
    } catch (cause) {
      setResult(null);
      setError(cause instanceof Error ? cause.message : 'Runoff calculation could not be completed.');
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
