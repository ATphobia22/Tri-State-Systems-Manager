/**
 * Middleware bridge for CE-C 4D endpoints (`/api/ce-c/*`) and Geodesy
 * station-datum verification (`/api/v1/geodesy/*`).
 * Proxies to FastAPI (`TSM_FASTAPI_URL`) when configured/reachable, with
 * deterministic Node-side fallbacks when FastAPI is offline.
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '..', '..', '..');
const DATUM_SNAPSHOT_PATH = path.join(REPO_ROOT, 'data', 'geodesy', 'tristate-station-datums-verified.json');
const DATUM_SHA_PATH = path.join(REPO_ROOT, 'data', 'geodesy', 'tristate-station-datums-verified.json.sha256');

function sha256Canonical(obj) {
  const keys = obj && typeof obj === 'object' && !Array.isArray(obj) ? Object.keys(obj).sort() : undefined;
  const raw = JSON.stringify(obj, keys);
  return crypto.createHash('sha256').update(raw, 'utf8').digest('hex');
}

async function proxyGet(fastApiUrl, routePath) {
  const trimmed = String(fastApiUrl || '').trim().replace(/\/$/, '');
  if (!trimmed) return null;
  try {
    const resp = await fetch(`${trimmed}${routePath}`, { signal: AbortSignal.timeout(5000) });
    if (resp.ok) {
      const data = await resp.json();
      return { ...data, bridge_mode: 'fastapi-upstream' };
    }
  } catch {
    // Fall through to local Node middleware
  }
  return null;
}

async function proxyPost(fastApiUrl, routePath, payload) {
  const trimmed = String(fastApiUrl || '').trim().replace(/\/$/, '');
  if (!trimmed) return null;
  try {
    const resp = await fetch(`${trimmed}${routePath}`, {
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
      throw Object.assign(new Error(data?.detail?.detail || data?.error || 'CE-C validation failed'), {
        status: resp.status,
        code: data?.detail?.code || 'CE_C_INVALID',
      });
    }
  } catch (err) {
    if (err?.status && err.status < 500) throw err;
  }
  return null;
}

export async function getStationDatums({ fastApiUrl = process.env.TSM_FASTAPI_URL || '' } = {}) {
  const proxied = await proxyGet(fastApiUrl, '/api/v1/geodesy/station-datums');
  if (proxied) return proxied;

  if (!fs.existsSync(DATUM_SNAPSHOT_PATH)) {
    throw Object.assign(new Error('Verified station datum snapshot not found'), {
      status: 503,
      code: 'STATION_DATUM_SNAPSHOT_INVALID',
    });
  }
  const raw = fs.readFileSync(DATUM_SNAPSHOT_PATH, 'utf8');
  const actualSha = crypto.createHash('sha256').update(raw, 'utf8').digest('hex');
  if (fs.existsSync(DATUM_SHA_PATH)) {
    const expectedSha = fs.readFileSync(DATUM_SHA_PATH, 'utf8').trim().split(/\s+/)[0].toLowerCase();
    if (actualSha !== expectedSha) {
      throw Object.assign(new Error('Station datum snapshot SHA-256 mismatch'), {
        status: 503,
        code: 'STATION_DATUM_SNAPSHOT_INVALID',
      });
    }
  }
  const parsed = JSON.parse(raw);
  return {
    ok: true,
    ...parsed,
    snapshot_sha256: actualSha,
    authority_class: 'OBSERVATION_CONTROL',
    human_review_required: true,
    bridge_mode: 'node-middleware-local',
  };
}

export async function getCecTemporalFrames({ fastApiUrl = process.env.TSM_FASTAPI_URL || '' } = {}) {
  const proxied = await proxyGet(fastApiUrl, '/api/ce-c/temporal-frames');
  if (proxied) return proxied;

  return {
    horizontal_epsg: 2966,
    vertical_datum: 'NAVD88',
    geoid_model: 'GEOID18',
    human_authority_final: true,
    bridge_mode: 'node-middleware-local',
    frames: [
      {
        frame_id: 'T0_2020_LIDAR',
        label: 't0: 2020 IN GIO Bare-Earth Baseline',
        timestamp_iso: '2020-04-15T12:00:00Z',
        epistemic_class: 'OBSERVED',
        station_id: 'USGS-03378500',
        raw_gage_stage_ft: 14.2,
        verified_gage_zero_navd88_ft: 352.67,
        wse_navd88_ft: 366.87,
        datum_status: 'VERIFIED_NAVD88',
        notes: '2020 Indiana Statewide LiDAR acquisition baseline (NAVD88 / GEOID18).',
      },
      {
        frame_id: 'T_NOW_USGS',
        label: 't_now: Live USGS Snapshot (Manual Gage-Zero Gate)',
        timestamp_iso: '2026-12-11T16:30:00Z',
        epistemic_class: 'OBSERVED',
        station_id: 'USGS-03378500',
        raw_gage_stage_ft: 22.59,
        verified_gage_zero_navd88_ft: null,
        wse_navd88_ft: null,
        datum_status: 'BLOCKED_GAGE_DATUM_ONLY',
        notes: 'Raw GAGE_DATUM observation; NAVD88 conversion blocked until verified station zero is supplied.',
      },
      {
        frame_id: 'T_PLUS_100YR',
        label: 't+n: 100-Yr HEC-RAS Design Flood Scenario',
        timestamp_iso: '2027-06-01T00:00:00Z',
        epistemic_class: 'SCENARIO',
        station_id: 'USGS-03378500',
        raw_gage_stage_ft: 48.1,
        verified_gage_zero_navd88_ft: 352.67,
        wse_navd88_ft: 400.77,
        datum_status: 'VERIFIED_NAVD88',
        notes: 'Modeled 1% annual chance (100-yr) flood scenario.',
      },
    ],
  };
}

export async function evaluateCecFreeboard(payload, { fastApiUrl = process.env.TSM_FASTAPI_URL || '' } = {}) {
  const proxied = await proxyPost(fastApiUrl, '/api/ce-c/freeboard', payload);
  if (proxied) return proxied;

  const lag = Number(payload?.lag_navd88_ft);
  const bfe = Number(payload?.effective_bfe_navd88_ft);
  const wse = Number(payload?.modeled_wse_navd88_ft);
  const lfe = payload?.lfe_navd88_ft !== undefined && payload?.lfe_navd88_ft !== null
    ? Number(payload.lfe_navd88_ft)
    : null;
  if (!Number.isFinite(lag) || !Number.isFinite(bfe) || !Number.isFinite(wse) || (lfe !== null && !Number.isFinite(lfe))) {
    throw Object.assign(new Error('All NAVD88 elevations must be finite.'), { status: 422, code: 'NON_FINITE_ELEVATION' });
  }
  const lagFreeboard = Number((lag - bfe).toFixed(3));
  const lfeFreeboard = lfe !== null ? Number((lfe - bfe).toFixed(3)) : null;
  const inundationDepth = Number(Math.max(0, wse - lag).toFixed(3));
  const risk = inundationDepth > 0 ? 'INUNDATED' : lagFreeboard < 2.0 ? 'FREEBOARD_DEFICIENT' : 'ABOVE_BFE_SAFE';
  return {
    structure_id: String(payload?.structure_id || 'unknown'),
    horizontal_epsg: 2966,
    vertical_datum: 'NAVD88',
    geoid_model: 'GEOID18',
    lag_freeboard_ft: lagFreeboard,
    lfe_freeboard_ft: lfeFreeboard,
    inundation_depth_ft: inundationDepth,
    risk_classification: risk,
    certification_state: 'SCREENING_UNVERIFIED',
    human_authority_final: true,
    bridge_mode: 'node-middleware-local',
  };
}

export async function generateCecPacket(payload, { fastApiUrl = process.env.TSM_FASTAPI_URL || '' } = {}) {
  const proxied = await proxyPost(fastApiUrl, '/api/ce-c/packet', payload);
  if (proxied) return proxied;

  const lag = Number(payload?.lag_navd88_ft);
  const bfe = Number(payload?.effective_bfe_navd88_ft);
  const wse = Number(payload?.modeled_wse_navd88_ft);
  const lfe = payload?.lfe_navd88_ft !== undefined && payload?.lfe_navd88_ft !== null
    ? Number(payload.lfe_navd88_ft)
    : null;
  if (!Number.isFinite(lag) || !Number.isFinite(bfe) || !Number.isFinite(wse)) {
    throw Object.assign(new Error('Packet elevations must be finite'), { status: 422, code: 'NON_FINITE_ELEVATION' });
  }
  const packet = {
    structure_id: String(payload.structure_id),
    parcel_id: String(payload.parcel_id),
    firm_panel: String(payload.firm_panel),
    sfha_zone: String(payload.sfha_zone),
    frame_id: String(payload.frame_id),
    epistemic_class: String(payload.epistemic_class || 'SCENARIO'),
    horizontal_epsg: 2966,
    vertical_datum: 'NAVD88',
    geoid_model: 'GEOID18',
    lag_navd88_ft: Number(lag.toFixed(3)),
    lfe_navd88_ft: lfe !== null ? Number(lfe.toFixed(3)) : null,
    effective_bfe_navd88_ft: Number(bfe.toFixed(3)),
    modeled_wse_navd88_ft: Number(wse.toFixed(3)),
    lag_freeboard_ft: Number((lag - bfe).toFixed(3)),
    certification_state: 'SCREENING_UNVERIFIED',
    human_authority_final: true,
    generated_at_utc: new Date().toISOString(),
  };
  packet.payload_sha256 = sha256Canonical(packet);
  return {
    packet,
    typst_compiled: false,
    pdf_path: null,
    bridge_mode: 'node-middleware-local',
    disclaimer:
      'SCREENING_UNVERIFIED packet. Human PE review and wet/digital seal required before FEMA LOMA or IDNR regulatory submission.',
  };
}
