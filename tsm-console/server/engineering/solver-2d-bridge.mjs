/**
 * Middleware bridge between TSM Node server (`token-proxy.mjs`) and the
 * FastAPI 2D Hydraulic/Hydrologic Solver (`/api/v1/solvers/*`), with a
 * deterministic Node-side 2D diffusive-wave + SCS-CN fallback when FastAPI
 * is offline.
 */
import crypto from 'node:crypto';

const SLOPE_FLOOR = 1e-12;
const IN_PER_HR_PER_SQMI_TO_CFS = 645.33;
const VALID_HORIZONTAL_CRS = new Set(['EPSG:2966', 'EPSG:26916']);

function canonicalJson(value) {
  if (Array.isArray(value)) {
    return `[${value.map((item) => canonicalJson(item)).join(',')}]`;
  }
  if (value && typeof value === 'object') {
    const keys = Object.keys(value).sort();
    return `{${keys.map((k) => `${JSON.stringify(k)}:${canonicalJson(value[k])}`).join(',')}}`;
  }
  return JSON.stringify(value);
}

function sha256Canonical(value) {
  return crypto.createHash('sha256').update(canonicalJson(value), 'utf8').digest('hex');
}

function defaultCatalog() {
  return [
    {
      id: 'tsm-diffusion-2d',
      name: 'TSM 2D Diffusive-Wave + SCS-CN',
      category: '2d-hydraulics',
      available: true,
      license: 'MIT',
      authority_class: 'MODEL_OUTPUT',
      description:
        'Explicit finite-difference Manning diffusive-wave 2D overland flow with CFL stability gate and USDA TR-55 SCS-CN runoff.',
    },
    {
      id: 'itzi-2d-cli',
      name: 'Itzi 2D Shallow-Water (GRASS GIS)',
      category: '2d-hydraulics',
      available: false,
      license: 'GPL-3.0-or-later',
      authority_class: 'MODEL_OUTPUT',
      description:
        'External 2D dynamic/diffusive shallow-water CLI solver (available when FastAPI companion has `itzi` and `grass` installed).',
    },
    {
      id: 'hec-hms-4.15-muskingum',
      name: 'HEC-HMS 4.15 / SCS-CN + Muskingum-Cunge',
      category: '1d-hydrology',
      available: true,
      license: 'USACE Public Domain',
      authority_class: 'MODEL_OUTPUT',
      description: 'USDA TR-55 SCS Curve Number excess rainfall + Muskingum-Cunge channel routing handoff.',
    },
    {
      id: 'hydraulic-1d-backwater',
      name: '1D Manning Backwater Transfer',
      category: '1d-hydraulics',
      available: true,
      license: 'MIT',
      authority_class: 'MODEL_OUTPUT',
      description: 'Evidence-gated 1D Manning friction slope + Ohio River backwater alpha interpolation.',
    },
  ];
}

export async function getSolverCatalog({ fastApiUrl = process.env.TSM_FASTAPI_URL || '' } = {}) {
  const trimmed = String(fastApiUrl || '').trim().replace(/\/$/, '');
  if (trimmed) {
    try {
      const resp = await fetch(`${trimmed}/api/v1/solvers/catalog`, {
        signal: AbortSignal.timeout(4000),
      });
      if (resp.ok) {
        const data = await resp.json();
        return {
          ...data,
          bridge_mode: 'fastapi-upstream',
        };
      }
    } catch {
      // Fall through to local middleware catalog
    }
  }
  return {
    ok: true,
    solvers: defaultCatalog(),
    horizontal_crs_supported: ['EPSG:2966', 'EPSG:26916'],
    vertical_datum: 'NAVD88',
    geoid_model: 'GEOID18',
    authority_class: 'MODEL_OUTPUT',
    human_review_required: true,
    bridge_mode: 'node-middleware-local',
  };
}

function computeScsRunoffNode(rainfall) {
  const cn = Number(rainfall.curve_number);
  const area = Number(rainfall.watershed_area_sq_mi);
  const times = rainfall.time_hrs;
  const intensities = rainfall.intensity_in_per_hr;
  if (!Number.isFinite(cn) || cn <= 0 || cn > 100) {
    throw Object.assign(new Error(`curve_number must be in (0, 100], got ${cn}`), { status: 422, code: 'SOLVER_INPUT_INVALID' });
  }
  if (!Number.isFinite(area) || area <= 0) {
    throw Object.assign(new Error(`watershed_area_sq_mi must be > 0, got ${area}`), { status: 422, code: 'SOLVER_INPUT_INVALID' });
  }
  if (!Array.isArray(times) || !Array.isArray(intensities) || times.length === 0 || times.length !== intensities.length) {
    throw Object.assign(new Error('rainfall.time_hrs and intensity_in_per_hr must be non-empty and equal length'), { status: 422, code: 'SOLVER_INPUT_INVALID' });
  }

  const retentionIn = 1000 / cn - 10;
  const iaIn = 0.2 * retentionIn;
  const cumQ = (p) => (p <= iaIn ? 0 : ((p - iaIn) ** 2) / (p - iaIn + retentionIn));

  let cumPrecip = 0;
  let prevQ = 0;
  const dischargeCfs = [0];
  for (let i = 1; i < times.length; i += 1) {
    const dtHr = Number(times[i]) - Number(times[i - 1]);
    if (!Number.isFinite(dtHr) || dtHr <= 0) {
      throw Object.assign(new Error('rainfall.time_hrs must be strictly increasing'), { status: 422, code: 'SOLVER_INPUT_INVALID' });
    }
    const intensity = Number(intensities[i - 1]);
    if (!Number.isFinite(intensity) || intensity < 0) {
      throw Object.assign(new Error('rainfall.intensity_in_per_hr must be finite >= 0'), { status: 422, code: 'SOLVER_INPUT_INVALID' });
    }
    cumPrecip += intensity * dtHr;
    const qNow = cumQ(cumPrecip);
    const dq = qNow - prevQ;
    dischargeCfs.push(Number(((dq / dtHr) * area * IN_PER_HR_PER_SQMI_TO_CFS).toFixed(6)));
    prevQ = qNow;
  }

  return {
    time_hrs: times.map(Number),
    discharge_cfs: dischargeCfs,
    total_runoff_inches: Number(prevQ.toFixed(6)),
    peak_discharge_cfs: Number(Math.max(...dischargeCfs).toFixed(6)),
    model_version: 'tsm-scs-cn-node-v1.0.0',
  };
}

function runDiffusionWaveNode(payload) {
  const crs = payload.horizontal_crs || 'EPSG:2966';
  const datum = payload.vertical_datum || 'NAVD88';
  const geoid = payload.geoid_model || 'GEOID18';
  if (!VALID_HORIZONTAL_CRS.has(crs)) {
    throw Object.assign(new Error(`horizontal_crs must be EPSG:2966 or EPSG:26916, got ${crs}`), { status: 422, code: 'SOLVER_INPUT_INVALID' });
  }
  if (datum !== 'NAVD88') {
    throw Object.assign(new Error(`vertical_datum must be NAVD88, got ${datum}`), { status: 422, code: 'SOLVER_INPUT_INVALID' });
  }
  const grid = payload.grid || {};
  const nx = Number(grid.nx);
  const ny = Number(grid.ny);
  const dx = Number(grid.dx_ft);
  const manningN = Number(grid.manning_n);
  const durationHrs = Number(payload.duration_hrs);
  const dtSec = Number(payload.dt_sec);
  const elev = grid.elevation_ft;

  if (!Number.isInteger(nx) || nx < 1 || nx > 256 || !Number.isInteger(ny) || ny < 1 || ny > 256) {
    throw Object.assign(new Error('grid.nx and grid.ny must be integers in [1, 256]'), { status: 422, code: 'SOLVER_INPUT_INVALID' });
  }
  if (!Number.isFinite(dx) || dx <= 0 || !Number.isFinite(manningN) || manningN <= 0) {
    throw Object.assign(new Error('grid.dx_ft and grid.manning_n must be > 0'), { status: 422, code: 'SOLVER_INPUT_INVALID' });
  }
  if (!Number.isFinite(durationHrs) || durationHrs <= 0 || !Number.isFinite(dtSec) || dtSec <= 0) {
    throw Object.assign(new Error('duration_hrs and dt_sec must be > 0'), { status: 422, code: 'SOLVER_INPUT_INVALID' });
  }
  if (!Array.isArray(elev) || elev.length !== ny || elev.some((r) => !Array.isArray(r) || r.length !== nx)) {
    throw Object.assign(new Error(`grid.elevation_ft must have shape (${ny}, ${nx})`), { status: 422, code: 'GRID_SHAPE_MISMATCH' });
  }

  let runoff = null;
  let effectiveRainInHr = Number(payload.rainfall_in_per_hr || 0);
  if (payload.rainfall) {
    runoff = computeScsRunoffNode(payload.rainfall);
    effectiveRainInHr = Math.max(0, runoff.total_runoff_inches) / durationHrs;
  }

  const h = Array.from({ length: ny }, (_, j) =>
    Array.from({ length: nx }, (__, i) => {
      const initV = grid.initial_depth_ft?.[j]?.[i] ?? 0;
      return Math.max(0, Number(initV));
    }),
  );

  // CFL stability check
  let dMax = 0;
  const checkFace = (zL, hL, zR, hR) => {
    const etaL = zL + hL;
    const etaR = zR + hR;
    const hFlow = Math.max(etaL, etaR) - Math.max(zL, zR);
    if (hFlow <= 0) return;
    const absS = Math.abs((etaL - etaR) / dx);
    if (absS < SLOPE_FLOOR) return;
    const d = Math.pow(hFlow, 5 / 3) / (manningN * Math.sqrt(absS));
    if (d > dMax) dMax = d;
  };
  for (let j = 0; j < ny; j += 1) {
    for (let i = 0; i < nx; i += 1) {
      if (i + 1 < nx) checkFace(elev[j][i], h[j][i], elev[j][i + 1], h[j][i + 1]);
      if (j + 1 < ny) checkFace(elev[j][i], h[j][i], elev[j + 1][i], h[j + 1][i]);
    }
  }
  const dtMax = dMax > 0 ? (dx * dx) / (4 * dMax) : Infinity;
  if (dtSec > dtMax) {
    throw Object.assign(
      new Error(`dt_sec=${dtSec} violates explicit diffusive CFL limit dt <= ${dtMax.toExponential(3)} s`),
      { status: 422, code: 'SOLVER_INPUT_INVALID' },
    );
  }

  const totalSec = durationHrs * 3600;
  const nSteps = Math.max(1, Math.ceil(totalSec / dtSec));
  const dt = totalSec / nSteps;
  const rainFtPerSec = (effectiveRainInHr / 12) / 3600;

  const flux = (zL, hL, zR, hR) => {
    const etaL = zL + hL;
    const etaR = zR + hR;
    const hFlow = Math.max(etaL, etaR) - Math.max(zL, zR);
    if (hFlow <= 0) return 0;
    const slope = (etaL - etaR) / dx;
    const absS = Math.abs(slope);
    if (absS < SLOPE_FLOOR) return 0;
    const mag = (1 / manningN) * Math.pow(hFlow, 5 / 3) * Math.sqrt(absS);
    return slope > 0 ? mag : -mag;
  };

  for (let step = 0; step < nSteps; step += 1) {
    const next = Array.from({ length: ny }, () => new Array(nx).fill(0));
    for (let j = 0; j < ny; j += 1) {
      for (let i = 0; i < nx; i += 1) {
        const qW = i > 0 ? flux(elev[j][i - 1], h[j][i - 1], elev[j][i], h[j][i]) : 0;
        const qE = i + 1 < nx ? flux(elev[j][i], h[j][i], elev[j][i + 1], h[j][i + 1]) : 0;
        const qN = j > 0 ? flux(elev[j - 1][i], h[j - 1][i], elev[j][i], h[j][i]) : 0;
        const qS = j + 1 < ny ? flux(elev[j][i], h[j][i], elev[j + 1][i], h[j + 1][i]) : 0;
        const divQ = (qE - qW + qS - qN) / dx;
        next[j][i] = Math.max(0, h[j][i] + dt * (rainFtPerSec - divQ));
      }
    }
    for (let j = 0; j < ny; j += 1) {
      for (let i = 0; i < nx; i += 1) {
        h[j][i] = next[j][i];
      }
    }
  }

  let maxDepthFt = 0;
  let floodedCellCount = 0;
  let totalVolumeFt3 = 0;
  for (let j = 0; j < ny; j += 1) {
    for (let i = 0; i < nx; i += 1) {
      const v = h[j][i];
      if (v > maxDepthFt) maxDepthFt = v;
      if (v > 0) floodedCellCount += 1;
      totalVolumeFt3 += v * dx * dx;
    }
  }

  const inundation = {
    engine: 'tsm-diffusion-2d',
    model_version: 'tsm-diffusion-2d-node-v1.0.0',
    nx,
    ny,
    dx_ft: dx,
    n_steps: nSteps,
    dt_used_sec: Number(dt.toFixed(6)),
    cfl_dt_max_sec: Number.isFinite(dtMax) ? Number(dtMax.toFixed(6)) : null,
    depth_ft: h.map((row) => row.map((v) => Number(v.toFixed(6)))),
    max_depth_ft: Number(maxDepthFt.toFixed(6)),
    flooded_cell_count: floodedCellCount,
    total_volume_ft3: Number(totalVolumeFt3.toFixed(4)),
    horizontal_crs: crs,
    vertical_datum: datum,
    geoid_model: geoid,
    authority_class: 'MODEL_OUTPUT',
    label: 'MODELED + DERIVED',
    human_review_required: true,
    is_simulation_demo: false,
  };

  const evaluatedAt = new Date().toISOString();
  const thresholds = payload.alert_thresholds || {};
  const alerts = [];
  if (thresholds.max_depth_ft !== undefined && thresholds.max_depth_ft !== null) {
    alerts.push({
      rule_id: 'max-depth-ft',
      metric: 'maxDepthFt',
      threshold: Number(thresholds.max_depth_ft),
      observed: inundation.max_depth_ft,
      triggered: inundation.max_depth_ft >= Number(thresholds.max_depth_ft),
      evaluated_at: evaluatedAt,
    });
  }
  if (thresholds.flooded_cell_count !== undefined && thresholds.flooded_cell_count !== null) {
    alerts.push({
      rule_id: 'flooded-cells',
      metric: 'floodedCellCount',
      threshold: Number(thresholds.flooded_cell_count),
      observed: inundation.flooded_cell_count,
      triggered: inundation.flooded_cell_count >= Number(thresholds.flooded_cell_count),
      evaluated_at: evaluatedAt,
    });
  }
  if (thresholds.peak_discharge_cfs !== undefined && thresholds.peak_discharge_cfs !== null) {
    const obs = runoff ? runoff.peak_discharge_cfs : null;
    alerts.push({
      rule_id: 'peak-discharge-cfs',
      metric: 'peakDischargeCfs',
      threshold: Number(thresholds.peak_discharge_cfs),
      observed: obs,
      triggered: obs === null ? 'unknown' : obs >= Number(thresholds.peak_discharge_cfs),
      evaluated_at: evaluatedAt,
    });
  }

  const resultBody = {
    name: String(payload.name || 'tsm-2d-scenario'),
    engine: inundation.model_version,
    runoff,
    inundation,
    alerts,
  };
  return {
    ok: true,
    ...resultBody,
    evidence_sha256: sha256Canonical(resultBody),
    executed_at: evaluatedAt,
    bridge_mode: 'node-middleware-local',
    authority_class: 'MODEL_OUTPUT',
    label: 'MODELED + DERIVED',
    human_review_required: true,
    is_simulation_demo: false,
    disclaimer:
      'Modeled 2D diffusive-wave engineering estimate only. Not a regulatory FEMA determination or warning product. Human review remains final.',
  };
}

export async function execute2DSolver(
  payload,
  { fastApiUrl = process.env.TSM_FASTAPI_URL || '' } = {},
) {
  const trimmed = String(fastApiUrl || '').trim().replace(/\/$/, '');
  if (trimmed) {
    try {
      const resp = await fetch(`${trimmed}/api/v1/solvers/2d/run`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(payload),
        signal: AbortSignal.timeout(15000),
      });
      const data = await resp.json().catch(() => null);
      if (resp.ok && data) {
        return {
          ...data,
          bridge_mode: 'fastapi-upstream',
        };
      }
      if (resp.status >= 400 && resp.status < 500 && data) {
        throw Object.assign(new Error(data?.detail?.detail || data?.error || 'Solver validation failed'), {
          status: resp.status,
          code: data?.detail?.code || 'SOLVER_INPUT_INVALID',
        });
      }
    } catch (error) {
      if (error?.status && error.status < 500) throw error;
      // Fall through to deterministic Node 2D solver when FastAPI is offline
    }
  }
  return runDiffusionWaveNode(payload);
}


export async function executeBishopGeotech(
  payload,
  { fastApiUrl = process.env.TSM_FASTAPI_URL || '' } = {},
) {
  const trimmed = String(fastApiUrl || '').trim().replace(/\/$/, '');
  if (trimmed) {
    try {
      const resp = await fetch(`${trimmed}/api/v1/solvers/geotech/bishop`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(payload),
        signal: AbortSignal.timeout(10000),
      });
      const data = await resp.json().catch(() => null);
      if (resp.ok && data) {
        return { ...data, bridge_mode: 'fastapi-upstream' };
      }
      if (resp.status >= 400 && resp.status < 500 && data) {
        throw Object.assign(new Error(data?.detail?.detail || data?.error || 'Geotech validation failed'), {
          status: resp.status,
          code: data?.detail?.code || 'GEOTECH_INPUT_INVALID',
        });
      }
    } catch (error) {
      if (error?.status && error.status < 500) throw error;
    }
  }

  // Deterministic Node-side Bishop simplified-method fallback
  const cohesion = Number(payload?.cohesion_kpa);
  const phiDeg = Number(payload?.friction_angle_deg);
  const weights = payload?.slice_weights_kn;
  const widths = payload?.slice_widths_m;
  const alphasDeg = payload?.alpha_angles_deg;
  const pore = payload?.pore_pressure_kpa;
  const fosThreshold = Number(payload?.fos_threshold ?? 1.2);
  const maxIter = Number(payload?.max_iterations ?? 100);
  const tol = Number(payload?.tolerance ?? 0.001);

  if (!Number.isFinite(cohesion) || cohesion < 0 || !Number.isFinite(phiDeg) || phiDeg < 0 || phiDeg >= 90) {
    throw Object.assign(new Error('Invalid cohesion_kpa or friction_angle_deg'), { status: 422, code: 'GEOTECH_INPUT_INVALID' });
  }
  if (!Array.isArray(weights) || !Array.isArray(widths) || !Array.isArray(alphasDeg) || !Array.isArray(pore) ||
      weights.length === 0 || weights.length !== widths.length || weights.length !== alphasDeg.length || weights.length !== pore.length) {
    throw Object.assign(new Error('All slice arrays must be non-empty and identical length'), { status: 422, code: 'GEOTECH_INPUT_INVALID' });
  }

  const phi = (phiDeg * Math.PI) / 180;
  const tanPhi = Math.tan(phi);
  let sumDriving = 0;
  for (let i = 0; i < weights.length; i += 1) {
    const a = (Number(alphasDeg[i]) * Math.PI) / 180;
    sumDriving += Number(weights[i]) * Math.sin(a);
  }
  if (sumDriving <= 1e-12) {
    return {
      ok: true,
      factor_of_safety: 999.0,
      converged: true,
      iterations: 0,
      status: 'NO_DRIVING_FORCE',
      critical_threshold_violated: false,
      method_version: 'TSM-BISHOP-SIMPLIFIED-NODE-V1',
      input_sha256: sha256Canonical(payload),
      bridge_mode: 'node-middleware-local',
      authority_class: 'MODEL_OUTPUT',
      human_review_required: true,
    };
  }

  let fos = 1.5;
  let converged = false;
  let iterations = 0;
  for (let iter = 1; iter <= maxIter; iter += 1) {
    iterations = iter;
    let sumResisting = 0;
    for (let i = 0; i < weights.length; i += 1) {
      const a = (Number(alphasDeg[i]) * Math.PI) / 180;
      const mAlpha = Math.cos(a) + (Math.sin(a) * tanPhi) / fos;
      if (mAlpha <= 1e-6) {
        throw Object.assign(new Error('Bishop m_alpha denominator approached zero'), { status: 422, code: 'GEOTECH_INPUT_INVALID' });
      }
      const w = Number(weights[i]);
      const b = Number(widths[i]);
      const u = Number(pore[i]);
      const num = cohesion * b + (w - u * b) * tanPhi;
      sumResisting += num / mAlpha;
    }
    const nextFos = sumResisting / sumDriving;
    if (Math.abs(nextFos - fos) < tol) {
      fos = nextFos;
      converged = true;
      break;
    }
    fos = nextFos;
  }

  return {
    ok: true,
    factor_of_safety: Number(fos.toFixed(4)),
    converged,
    iterations,
    status: fos < fosThreshold ? 'CRITICAL_BELOW_THRESHOLD' : 'ABOVE_THRESHOLD',
    critical_threshold_violated: fos < fosThreshold,
    method_version: 'TSM-BISHOP-SIMPLIFIED-NODE-V1',
    input_sha256: sha256Canonical(payload),
    bridge_mode: 'node-middleware-local',
    authority_class: 'MODEL_OUTPUT',
    human_review_required: true,
  };
}
