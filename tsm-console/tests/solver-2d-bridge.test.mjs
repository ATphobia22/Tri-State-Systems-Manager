import test from 'node:test';
import assert from 'node:assert/strict';
import { getSolverCatalog, execute2DSolver, executeBishopGeotech } from '../server/engineering/solver-2d-bridge.mjs';

test('getSolverCatalog falls back cleanly to local middleware catalog when FastAPI is absent', async () => {
  const catalog = await getSolverCatalog({ fastApiUrl: '' });
  assert.equal(catalog.ok, true);
  assert.equal(catalog.bridge_mode, 'node-middleware-local');
  assert.ok(Array.isArray(catalog.solvers));
  assert.ok(catalog.solvers.some((s) => s.id === 'tsm-diffusion-2d' && s.available === true));
});

test('execute2DSolver runs deterministic 2D diffusion-wave + SCS-CN in Node middleware', async () => {
  const res = await execute2DSolver(
    {
      name: 'node-bridge-test',
      horizontal_crs: 'EPSG:2966',
      vertical_datum: 'NAVD88',
      geoid_model: 'GEOID18',
      duration_hrs: 1,
      dt_sec: 20,
      grid: {
        nx: 4,
        ny: 4,
        dx_ft: 100,
        manning_n: 0.045,
        elevation_ft: [
          [364, 362, 362, 364],
          [363.5, 361.5, 361.5, 363.5],
          [363, 361, 361, 363],
          [362.5, 360.5, 360.5, 362.5],
        ],
      },
      rainfall: {
        curve_number: 86,
        watershed_area_sq_mi: 1.2,
        time_hrs: [0, 0.5, 1],
        intensity_in_per_hr: [2.0, 3.0, 0],
      },
      alert_thresholds: {
        max_depth_ft: 0.05,
        flooded_cell_count: 4,
        peak_discharge_cfs: 50,
      },
    },
    { fastApiUrl: '' },
  );
  assert.equal(res.ok, true);
  assert.equal(res.bridge_mode, 'node-middleware-local');
  assert.equal(res.authority_class, 'MODEL_OUTPUT');
  assert.ok(res.inundation.max_depth_ft > 0);
  assert.ok(res.inundation.flooded_cell_count > 0);
  assert.equal(res.evidence_sha256.length, 64);
  assert.equal(res.alerts.length, 3);
});

test('execute2DSolver rejects invalid horizontal CRS fail-closed', async () => {
  await assert.rejects(
    () =>
      execute2DSolver(
        {
          name: 'bad-crs',
          horizontal_crs: 'EPSG:4326',
          vertical_datum: 'NAVD88',
          duration_hrs: 1,
          dt_sec: 20,
          grid: { nx: 2, ny: 2, dx_ft: 100, manning_n: 0.04, elevation_ft: [[1, 1], [1, 1]] },
        },
        { fastApiUrl: '' },
      ),
    /EPSG:2966/,
  );
});

test('executeBishopGeotech computes deterministic Factor of Safety in Node middleware', async () => {
  const res = await executeBishopGeotech(
    {
      cohesion_kpa: 12,
      friction_angle_deg: 28,
      slice_weights_kn: [120, 180, 140],
      slice_widths_m: [2, 2, 2],
      alpha_angles_deg: [12, 22, 30],
      pore_pressure_kpa: [10, 15, 12],
      fos_threshold: 1.2,
    },
    { fastApiUrl: '' },
  );
  assert.equal(res.ok, true);
  assert.equal(res.bridge_mode, 'node-middleware-local');
  assert.equal(res.converged, true);
  assert.ok(res.factor_of_safety > 0);
});
