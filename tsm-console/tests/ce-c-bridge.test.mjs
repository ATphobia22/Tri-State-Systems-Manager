import test from 'node:test';
import assert from 'node:assert/strict';
import {
  getStationDatums,
  getCecTemporalFrames,
  evaluateCecFreeboard,
  generateCecPacket,
} from '../server/engineering/ce-c-bridge.mjs';

test('getStationDatums loads SHA-256 verified 13-station NAVD88 snapshot', async () => {
  const res = await getStationDatums({ fastApiUrl: '' });
  assert.equal(res.ok, true);
  assert.equal(res.bridge_mode, 'node-middleware-local');
  assert.equal(res.stations.length, 13);
  assert.equal(res.snapshot_sha256.length, 64);
});

test('getCecTemporalFrames returns 4D temporal frames with fail-closed gage-zero gate', async () => {
  const res = await getCecTemporalFrames({ fastApiUrl: '' });
  assert.equal(res.horizontal_epsg, 2966);
  assert.equal(res.vertical_datum, 'NAVD88');
  assert.ok(res.frames.some((f) => f.datum_status === 'BLOCKED_GAGE_DATUM_ONLY'));
});

test('evaluateCecFreeboard and generateCecPacket compute deterministic NAVD88 freeboard + SHA-256', async () => {
  const fb = await evaluateCecFreeboard(
    {
      structure_id: 'BONEBANK-01',
      lag_navd88_ft: 377.2,
      effective_bfe_navd88_ft: 369.1,
      modeled_wse_navd88_ft: 371.5,
    },
    { fastApiUrl: '' },
  );
  assert.equal(fb.lag_freeboard_ft, 8.1);
  assert.equal(fb.risk_classification, 'ABOVE_BFE_SAFE');

  const pkt = await generateCecPacket(
    {
      structure_id: 'BONEBANK-01',
      parcel_id: '65-12-34-100',
      firm_panel: '18129C0125C',
      sfha_zone: 'AE',
      lag_navd88_ft: 377.2,
      effective_bfe_navd88_ft: 369.1,
      modeled_wse_navd88_ft: 371.5,
      frame_id: 'T_PLUS_100YR',
    },
    { fastApiUrl: '' },
  );
  assert.equal(pkt.packet.payload_sha256.length, 64);
  assert.equal(pkt.packet.certification_state, 'SCREENING_UNVERIFIED');
});
