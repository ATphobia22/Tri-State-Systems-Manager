/**
 * scenario-runner.ts — event-to-inundation scenario orchestration with alerting.
 *
 * ## Chain design
 *
 * A `ScenarioDefinition` chains the two already-implemented model stages:
 *
 *   1. Hydrology (optional): `computeSCSRunoff` (SCS Curve Number, scs-cn-v1)
 *      converts a hyetograph over a lumped watershed into a hydrograph.
 *   2. Hydraulics: `runDiffusionWave` (diffusion-wave-2d-v1) spreads water
 *      over a 2D elevation grid (closed boundaries, impermeable plane).
 *
 * The runner does not re-implement any physics; it orchestrates, couples,
 * validates inputs resilient, and evaluates alert thresholds.
 *
 * ## Rainfall -> grid coupling assumption (documented approximation)
 *
 * The SCS module is *lumped* (one CN, one runoff depth for the whole
 * watershed) while the diffusion-wave module wants a *spatially uniform*
 * rainfall rate on the grid. The runner converts:
 *
 *   rainfallInPerHr = totalRunoffInches / durationHrs
 *
 * i.e. the total event runoff depth is spread uniformly in space AND time
 * over the whole simulation. This is a deliberate, documented approximation:
 * it preserves total runoff *volume* per unit area (impermeable plane —
 * nothing is lost to infiltration on either side), but it discards the
 * hyetograph shape and any spatial heterogeneity. Results are therefore
 * conservative inundation *screening* estimates, not calibrated flood
 * predictions. Everything produced here is labeled MODELED + DERIVED.
 *
 * ## Alert semantics
 *
 * - Every threshold present in `alertThresholds` produces exactly one
 *   `AlertRecord`.
 * - `triggered: true`  iff observed metric >= threshold (metric is
 *   comparable and finite).
 * - `triggered: false` iff the metric was computed and is strictly below
 *   the threshold.
 * - `triggered: 'unknown'` with `observed: null` iff the metric could not
 *   be computed at all (e.g. a `peakDischargeCfs` rule when the scenario
 *   has no rainfall input, hence no SCS runoff). An unknown rule never
 *   silently reports `false`.
 * - Alert records are themselves modeled/derived products and carry
 *   provenance. Thresholds are non-negative and finite; violations of any
 *   validation rule throw (resilient).
 *
 * ## Not authoritative
 *
 * Scenario outputs are NOT observations and NOT FEMA-effective values. Do
 * not present max depths, flooded extents, or peak discharges as regulatory
 * or observed facts. See the three-separate-truths doctrine: computational
 * results are evidence only through the pipeline, never by assertion.
 */

import { computeSCSRunoff, type SCSRunoffOutput } from './hydrology-runoff';
import { runDiffusionWave, type DiffusionWaveOutput } from './hydraulics-diffusion2d';
import { makeProvenance, type Provenance } from './provenance-labels';
import { tsmApiUrl } from './api-base';

/** Model version stamped on scenario products (provenance only, not a claim). */
export const SCENARIO_RUNNER_VERSION = 'scenario-runner-v1';

export interface ScenarioRainfallInput {
  /** Hyetograph times in hours (strictly increasing, per computeSCSRunoff). */
  timeHrs: number[];
  /** Average intensity (in/hr) over the interval starting at each time entry. */
  intensityInPerHr: number[];
  /** SCS Curve Number, 0 < CN <= 100. */
  curveNumber: number;
  /** Watershed area in square miles, > 0. */
  watershedAreaSqMi: number;
}

export interface ScenarioGridInput {
  nx: number;
  ny: number;
  dxFt: number;
  /** Ground elevation in ft, indexed [row][col], ny rows x nx cols. */
  elevationFt: number[][];
  manningN: number;
}

export interface ScenarioDefinition {
  name: string;
  /** Optional rainfall event. Absent => dry (no-rainfall) scenario. */
  rainfall?: ScenarioRainfallInput;
  grid: ScenarioGridInput;
  /** Total scenario duration in hours (> 0). */
  durationHrs: number;
  /** Explicit timestep in seconds (> 0); stability-checked by the wave model. */
  dtSec: number;
  alertThresholds: {
    maxDepthFt?: number;
    floodedCellCount?: number;
    peakDischargeCfs?: number;
  };
}

export interface AlertRecord {
  /** Stable rule identifier, e.g. 'max-depth-ft'. */
  ruleId: string;
  /** Metric the rule evaluates, e.g. 'maxDepthFt'. */
  metric: string;
  threshold: number;
  /** Observed metric value; null when the metric could not be computed. */
  observed: number | null;
  /** true/false when evaluated; 'unknown' when not computable — never silently false. */
  triggered: boolean | 'unknown';
  /** ISO-8601 timestamp of evaluation. */
  evaluatedAt: string;
  provenance: Provenance;
}

export type SolverEngineId = 'tsm-diffusion-2d' | 'itzi-2d-cli' | 'local-diffusion-2d';

export interface SolverCatalogEntry {
  id: string;
  name: string;
  category: string;
  available: boolean;
  license: string;
  authority_class: string;
  description: string;
}

export interface BackendScenarioExecutionMeta {
  mode: 'backend-2d-solver' | 'local-fallback';
  engine: string;
  bridgeMode?: string;
  cflDtMaxSec?: number | null;
  maxVelocityFps?: number;
  evidenceSha256?: string;
  executedAt: string;
  fallbackReason?: string;
}

export interface ScenarioResult {
  name: string;
  /** SCS hydrograph; present only when rainfall input was provided. */
  runoff?: SCSRunoffOutput;
  inundation: DiffusionWaveOutput;
  /** One record per threshold present in the definition. */
  alerts: AlertRecord[];
  provenance: Provenance;
  executionMeta?: BackendScenarioExecutionMeta;
}

function fail(message: string): never {
  throw new Error(`[scenario-runner] ${message}`);
}

function isPositiveInteger(v: unknown): v is number {
  return typeof v === 'number' && Number.isInteger(v) && v > 0;
}

function requireNonNegativeFinite(value: unknown, name: string): asserts value is number {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0) {
    fail(`${name} must be a finite number >= 0 (got ${String(value)}).`);
  }
}

function validateDefinition(def: ScenarioDefinition): void {
  if (def === null || typeof def !== 'object') {
    fail('definition must be an object.');
  }
  if (typeof def.name !== 'string' || def.name.trim().length === 0) {
    fail('name must be a non-empty string.');
  }
  if (typeof def.durationHrs !== 'number' || !Number.isFinite(def.durationHrs) || def.durationHrs <= 0) {
    fail(`durationHrs must be a finite number > 0 (got ${String(def.durationHrs)}).`);
  }
  if (typeof def.dtSec !== 'number' || !Number.isFinite(def.dtSec) || def.dtSec <= 0) {
    fail(`dtSec must be a finite number > 0 (got ${String(def.dtSec)}).`);
  }
  const grid = def.grid;
  if (grid === null || typeof grid !== 'object') {
    fail('grid must be an object.');
  }
  if (!isPositiveInteger(grid.nx)) fail(`grid.nx must be a positive integer (got ${String(grid.nx)}).`);
  if (!isPositiveInteger(grid.ny)) fail(`grid.ny must be a positive integer (got ${String(grid.ny)}).`);
  if (typeof grid.dxFt !== 'number' || !Number.isFinite(grid.dxFt) || grid.dxFt <= 0) {
    fail(`grid.dxFt must be a finite number > 0 (got ${String(grid.dxFt)}).`);
  }
  if (typeof grid.manningN !== 'number' || !Number.isFinite(grid.manningN) || grid.manningN <= 0) {
    fail(`grid.manningN must be a finite number > 0 (got ${String(grid.manningN)}).`);
  }
  // Grid dims consistent: the diffusion-wave model validates again, but the
  // runner validates early so a malformed scenario fails here, not mid-chain.
  if (!Array.isArray(grid.elevationFt) || grid.elevationFt.length !== grid.ny) {
    fail(
      `grid.elevationFt must have exactly ny=${grid.ny} rows (got ` +
        `${Array.isArray(grid.elevationFt) ? grid.elevationFt.length : 'non-array'}).`,
    );
  }
  for (let j = 0; j < grid.ny; j += 1) {
    const row = grid.elevationFt[j];
    if (!Array.isArray(row) || row.length !== grid.nx) {
      fail(`grid.elevationFt row ${j} must have exactly nx=${grid.nx} columns.`);
    }
  }
  const thresholds = def.alertThresholds;
  if (thresholds === null || typeof thresholds !== 'object') {
    fail('alertThresholds must be an object.');
  }
  if (thresholds.maxDepthFt !== undefined) requireNonNegativeFinite(thresholds.maxDepthFt, 'alertThresholds.maxDepthFt');
  if (thresholds.floodedCellCount !== undefined) {
    requireNonNegativeFinite(thresholds.floodedCellCount, 'alertThresholds.floodedCellCount');
  }
  if (thresholds.peakDischargeCfs !== undefined) {
    requireNonNegativeFinite(thresholds.peakDischargeCfs, 'alertThresholds.peakDischargeCfs');
  }
  // Rainfall shape is validated by computeSCSRunoff itself (resilient there).
}

/**
 * Converts total SCS runoff depth (inches) into a uniform grid rainfall rate
 * (in/hr) spread over the whole scenario duration.
 *
 * Documented approximation: uniform in space AND time; preserves total
 * runoff volume per unit area on the impermeable plane.
 */
function uniformRainfallRateInPerHr(totalRunoffInches: number, durationHrs: number): number {
  // durationHrs > 0 is validated before this is called.
  return Math.max(0, totalRunoffInches) / durationHrs;
}

function scenarioProvenance(): Provenance {
  return makeProvenance(['MODELED', 'DERIVED'], { modelVersion: SCENARIO_RUNNER_VERSION });
}

function evaluateRule(
  ruleId: string,
  metric: string,
  threshold: number,
  observed: number | null,
): AlertRecord {
  return {
    ruleId,
    metric,
    threshold,
    observed,
    triggered: observed === null ? 'unknown' : observed >= threshold,
    evaluatedAt: new Date().toISOString(),
    provenance: scenarioProvenance(),
  };
}

export function runScenario(def: ScenarioDefinition): ScenarioResult {
  validateDefinition(def);

  // Stage 1 — hydrology (optional). Throws resilient on malformed rainfall.
  let runoff: SCSRunoffOutput | undefined;
  let rainfallInPerHr: number | undefined;
  if (def.rainfall !== undefined) {
    runoff = computeSCSRunoff({
      curveNumber: def.rainfall.curveNumber,
      watershedAreaSqMi: def.rainfall.watershedAreaSqMi,
      rainfallTimeHrs: def.rainfall.timeHrs,
      rainfallIntensityInPerHr: def.rainfall.intensityInPerHr,
    });
    rainfallInPerHr = uniformRainfallRateInPerHr(runoff.totalRunoffInches, def.durationHrs);
  }

  // Stage 2 — hydraulics over the grid.
  const inundation: DiffusionWaveOutput = runDiffusionWave(
    {
      nx: def.grid.nx,
      ny: def.grid.ny,
      dxFt: def.grid.dxFt,
      elevationFt: def.grid.elevationFt,
      manningN: def.grid.manningN,
      ...(rainfallInPerHr !== undefined ? { rainfallInPerHr } : {}),
    },
    def.durationHrs,
    def.dtSec,
  );

  // Stage 3 — alert evaluation. One record per threshold present.
  const alerts: AlertRecord[] = [];
  const t = def.alertThresholds;
  if (t.maxDepthFt !== undefined) {
    alerts.push(evaluateRule('max-depth-ft', 'maxDepthFt', t.maxDepthFt, inundation.maxDepthFt));
  }
  if (t.floodedCellCount !== undefined) {
    alerts.push(evaluateRule('flooded-cells', 'floodedCellCount', t.floodedCellCount, inundation.floodedCellCount));
  }
  if (t.peakDischargeCfs !== undefined) {
    // No rainfall input => no SCS hydrograph => peak discharge not computable.
    // Report 'unknown', never silently false.
    const observed = runoff === undefined ? null : runoff.peakDischargeCfs;
    alerts.push(evaluateRule('peak-discharge-cfs', 'peakDischargeCfs', t.peakDischargeCfs, observed));
  }

  return {
    name: def.name,
    ...(runoff !== undefined ? { runoff } : {}),
    inundation,
    alerts,
    provenance: scenarioProvenance(),
  };
}


export async function fetchSolverCatalog(
  fetcher: typeof fetch = globalThis.fetch,
): Promise<{ solvers: SolverCatalogEntry[]; bridgeMode: string }> {
  try {
    const resp = await fetcher(tsmApiUrl('/api/v1/solvers/catalog'));
    if (resp.ok) {
      const data = await resp.json();
      if (Array.isArray(data?.solvers)) {
        return {
          solvers: data.solvers as SolverCatalogEntry[],
          bridgeMode: String(data.bridge_mode || 'backend-api'),
        };
      }
    }
  } catch {
    // Static GitHub Pages or offline environment
  }
  return {
    solvers: [
      {
        id: 'local-diffusion-2d',
        name: 'Local Browser 2D Diffusive-Wave + SCS-CN',
        category: '2d-hydraulics',
        available: true,
        license: 'MIT',
        authority_class: 'MODEL_OUTPUT',
        description: 'Client-side explicit Manning diffusive-wave 2D solver with CFL stability gate.',
      },
    ],
    bridgeMode: 'client-offline',
  };
}

export async function runScenarioWithBackend(
  def: ScenarioDefinition,
  options: {
    engine?: SolverEngineId;
    horizontalCrs?: 'EPSG:2966' | 'EPSG:26916';
    fetcher?: typeof fetch;
  } = {},
): Promise<ScenarioResult> {
  validateDefinition(def);
  const engine = options.engine ?? 'tsm-diffusion-2d';
  const fetcher = options.fetcher ?? globalThis.fetch;

  if (engine === 'local-diffusion-2d') {
    const localResult = runScenario(def);
    return {
      ...localResult,
      executionMeta: {
        mode: 'local-fallback',
        engine: 'local-diffusion-2d',
        executedAt: new Date().toISOString(),
      },
    };
  }

  const requestBody = {
    name: def.name,
    engine,
    horizontal_crs: options.horizontalCrs ?? 'EPSG:2966',
    vertical_datum: 'NAVD88',
    geoid_model: 'GEOID18',
    duration_hrs: def.durationHrs,
    dt_sec: def.dtSec,
    grid: {
      nx: def.grid.nx,
      ny: def.grid.ny,
      dx_ft: def.grid.dxFt,
      manning_n: def.grid.manningN,
      elevation_ft: def.grid.elevationFt,
    },
    ...(def.rainfall
      ? {
          rainfall: {
            curve_number: def.rainfall.curveNumber,
            watershed_area_sq_mi: def.rainfall.watershedAreaSqMi,
            time_hrs: def.rainfall.timeHrs,
            intensity_in_per_hr: def.rainfall.intensityInPerHr,
          },
        }
      : {}),
    alert_thresholds: {
      ...(def.alertThresholds.maxDepthFt !== undefined ? { max_depth_ft: def.alertThresholds.maxDepthFt } : {}),
      ...(def.alertThresholds.floodedCellCount !== undefined ? { flooded_cell_count: def.alertThresholds.floodedCellCount } : {}),
      ...(def.alertThresholds.peakDischargeCfs !== undefined ? { peak_discharge_cfs: def.alertThresholds.peakDischargeCfs } : {}),
    },
  };

  try {
    const resp = await fetcher(tsmApiUrl('/api/v1/solvers/2d/run'), {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(requestBody),
    });
    if (resp.ok) {
      const data = await resp.json();
      const prov = makeProvenance(['MODELED', 'DERIVED'], {
        modelVersion: String(data.engine || engine),
      });
      const alerts: AlertRecord[] = Array.isArray(data.alerts)
        ? data.alerts.map((a: Record<string, unknown>) => ({
            ruleId: String(a.rule_id || ''),
            metric: String(a.metric || ''),
            threshold: Number(a.threshold ?? 0),
            observed: a.observed === null || a.observed === undefined ? null : Number(a.observed),
            triggered: a.triggered === 'unknown' ? 'unknown' : Boolean(a.triggered),
            evaluatedAt: String(a.evaluated_at || new Date().toISOString()),
            provenance: prov,
          }))
        : [];
      const runoff: SCSRunoffOutput | undefined = data.runoff
        ? {
            timeHrs: data.runoff.time_hrs,
            dischargeCfs: data.runoff.discharge_cfs,
            totalRunoffInches: data.runoff.total_runoff_inches,
            peakDischargeCfs: data.runoff.peak_discharge_cfs,
            provenance: prov,
          }
        : undefined;
      return {
        name: String(data.name || def.name),
        ...(runoff ? { runoff } : {}),
        inundation: {
          depthFt: data.inundation.depth_ft,
          maxDepthFt: data.inundation.max_depth_ft,
          floodedCellCount: data.inundation.flooded_cell_count,
          totalVolumeFt3: data.inundation.total_volume_ft3,
          provenance: prov,
        },
        alerts,
        provenance: prov,
        executionMeta: {
          mode: 'backend-2d-solver',
          engine: String(data.engine || engine),
          bridgeMode: data.bridge_mode ? String(data.bridge_mode) : undefined,
          cflDtMaxSec: data.inundation?.cfl_dt_max_sec ?? null,
          maxVelocityFps: data.inundation?.max_velocity_fps,
          evidenceSha256: data.evidence_sha256 ? String(data.evidence_sha256) : undefined,
          executedAt: String(data.executed_at || new Date().toISOString()),
        },
      };
    }
    const errText = await resp.text().catch(() => `HTTP ${resp.status}`);
    if (resp.status >= 400 && resp.status < 500) {
      fail(`Backend 2D solver rejected scenario (${resp.status}): ${errText}`);
    }
    const fallback = runScenario(def);
    return {
      ...fallback,
      executionMeta: {
        mode: 'local-fallback',
        engine: 'local-diffusion-2d',
        executedAt: new Date().toISOString(),
        fallbackReason: `Backend returned HTTP ${resp.status}; executed local 2D diffusion-wave solver.`,
      },
    };
  } catch (err) {
    if (err instanceof Error && err.message.startsWith('[scenario-runner]')) {
      throw err;
    }
    const fallback = runScenario(def);
    return {
      ...fallback,
      executionMeta: {
        mode: 'local-fallback',
        engine: 'local-diffusion-2d',
        executedAt: new Date().toISOString(),
        fallbackReason: err instanceof Error ? err.message : 'Backend unreachable; executed local 2D diffusion-wave solver.',
      },
    };
  }
}


export interface BishopGeotechInput {
  cohesionKpa: number;
  frictionAngleDeg: number;
  sliceWeightsKn: number[];
  sliceWidthsM: number[];
  alphaAnglesDeg: number[];
  porePressureKpa: number[];
  fosThreshold?: number;
}

export interface BishopGeotechResult {
  factorOfSafety: number;
  converged: boolean;
  iterations: number;
  status: string;
  criticalThresholdViolated: boolean;
  methodVersion: string;
  inputSha256?: string;
  mode: 'backend-geotech' | 'local-fallback';
}

export async function runBishopSlopeCheck(
  input: BishopGeotechInput,
  fetcher: typeof fetch = globalThis.fetch,
): Promise<BishopGeotechResult> {
  const body = {
    cohesion_kpa: input.cohesionKpa,
    friction_angle_deg: input.frictionAngleDeg,
    slice_weights_kn: input.sliceWeightsKn,
    slice_widths_m: input.sliceWidthsM,
    alpha_angles_deg: input.alphaAnglesDeg,
    pore_pressure_kpa: input.porePressureKpa,
    fos_threshold: input.fosThreshold ?? 1.2,
  };
  try {
    const resp = await fetcher(tsmApiUrl('/api/v1/solvers/geotech/bishop'), {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (resp.ok) {
      const data = await resp.json();
      return {
        factorOfSafety: Number(data.factor_of_safety),
        converged: Boolean(data.converged),
        iterations: Number(data.iterations ?? 0),
        status: String(data.status || 'ABOVE_THRESHOLD'),
        criticalThresholdViolated: Boolean(data.critical_threshold_violated),
        methodVersion: String(data.method_version || 'TSM-BISHOP-SIMPLIFIED'),
        inputSha256: data.input_sha256 ? String(data.input_sha256) : undefined,
        mode: 'backend-geotech',
      };
    }
  } catch {
    // Fall back to deterministic client Bishop calculation
  }

  const phi = (input.frictionAngleDeg * Math.PI) / 180;
  const tanPhi = Math.tan(phi);
  const fosThreshold = input.fosThreshold ?? 1.2;
  let sumDriving = 0;
  for (let i = 0; i < input.sliceWeightsKn.length; i += 1) {
    sumDriving += input.sliceWeightsKn[i] * Math.sin((input.alphaAnglesDeg[i] * Math.PI) / 180);
  }
  if (sumDriving <= 1e-12) {
    return {
      factorOfSafety: 999.0,
      converged: true,
      iterations: 0,
      status: 'NO_DRIVING_FORCE',
      criticalThresholdViolated: false,
      methodVersion: 'TSM-BISHOP-CLIENT-FALLBACK',
      mode: 'local-fallback',
    };
  }
  let fos = 1.5;
  let converged = false;
  let iterations = 0;
  for (let iter = 1; iter <= 100; iter += 1) {
    iterations = iter;
    let sumResisting = 0;
    for (let i = 0; i < input.sliceWeightsKn.length; i += 1) {
      const a = (input.alphaAnglesDeg[i] * Math.PI) / 180;
      const mAlpha = Math.cos(a) + (Math.sin(a) * tanPhi) / fos;
      const w = input.sliceWeightsKn[i];
      const b = input.sliceWidthsM[i];
      const u = input.porePressureKpa[i];
      sumResisting += (input.cohesionKpa * b + (w - u * b) * tanPhi) / mAlpha;
    }
    const nextFos = sumResisting / sumDriving;
    if (Math.abs(nextFos - fos) < 0.001) {
      fos = nextFos;
      converged = true;
      break;
    }
    fos = nextFos;
  }
  return {
    factorOfSafety: Number(fos.toFixed(4)),
    converged,
    iterations,
    status: fos < fosThreshold ? 'CRITICAL_BELOW_THRESHOLD' : 'ABOVE_THRESHOLD',
    criticalThresholdViolated: fos < fosThreshold,
    methodVersion: 'TSM-BISHOP-CLIENT-FALLBACK',
    mode: 'local-fallback',
  };
}


export interface VerifiedStationDatumRecord {
  site_no: string;
  nwps_lid: string | null;
  name: string;
  river: string;
  verified_navd88_ft: number | null;
  nwps_ngvd29_ft: number | null;
  datum_status: string;
  notes: string;
}

export async function fetchVerifiedStationDatums(
  fetcher: typeof fetch = globalThis.fetch,
): Promise<{ stations: VerifiedStationDatumRecord[]; snapshotSha256?: string }> {
  try {
    const resp = await fetcher(tsmApiUrl('/api/v1/geodesy/station-datums'));
    if (resp.ok) {
      const data = await resp.json();
      if (Array.isArray(data?.stations)) {
        return {
          stations: data.stations as VerifiedStationDatumRecord[],
          snapshotSha256: data.snapshot_sha256 ? String(data.snapshot_sha256) : undefined,
        };
      }
    }
  } catch {
    // Offline fallback
  }
  return { stations: [] };
}
