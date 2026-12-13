/**
 * Tri-State Systems Manager — Always-On Edge API Worker (Free Tier / Zero Cold Start)
 *
 * Implements CE-C 4D screening endpoints and edge-cached USGS OGC Water Data
 * proxying with strict fail-closed NAVD88/GEOID18 geodetic rules.
 * Human authority remains final; every packet is SCREENING_UNVERIFIED.
 */

const CORS_HEADERS = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type',
};

const USGS_OGC_URL =
  'https://api.waterdata.usgs.gov/ogcapi/v1/collections/latest-continuous/items';

const DEFAULT_STATIONS = [
  'USGS-03378500', // Wabash River at New Harmony, IN
  'USGS-03377500', // Wabash River at Mount Carmel, IL
  'USGS-03322000', // Ohio River at Evansville, IN
  'USGS-03304300', // Ohio River at Newburgh Lock and Dam, IN
  'USGS-03322420', // Ohio River at Uniontown Dam, KY
];

const TEMPORAL_FRAMES = [
  {
    frame_id: 'T0_2020_LIDAR',
    label: 't0: 2020 IN GIO Bare-Earth Baseline',
    timestamp_iso: '2020-04-15T12:00:00Z',
    epistemic_class: 'OBSERVED',
    station_id: 'USGS-03378500',
    raw_gage_stage_ft: 14.2,
    verified_gage_zero_navd88_ft: 329.85,
    wse_navd88_ft: 344.05,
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
    verified_gage_zero_navd88_ft: 329.85,
    wse_navd88_ft: 377.95,
    datum_status: 'VERIFIED_NAVD88',
    notes: 'Modeled 1% annual chance (100-yr) HEC-RAS water surface scenario.',
  },
  {
    frame_id: 'T_PLUS_BERM_P2',
    label: 't+n: Phase 2 Proposed Flood Berm + Compensatory Cut',
    timestamp_iso: '2028-09-01T00:00:00Z',
    epistemic_class: 'SCENARIO',
    station_id: 'USGS-03378500',
    raw_gage_stage_ft: 46.85,
    verified_gage_zero_navd88_ft: 329.85,
    wse_navd88_ft: 376.7,
    datum_status: 'VERIFIED_NAVD88',
    notes: 'Proposed 312 IAC compensatory storage + levee berm mitigation phase.',
  },
];

function jsonResponse(data, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      ...CORS_HEADERS,
      ...extraHeaders,
    },
  });
}

async function sha256Hex(text) {
  const bytes = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('');
}

export default {
  async fetch(request) {
    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }

    const url = new URL(request.url);
    const path = url.pathname;

    if (request.method === 'GET' && (path === '/' || path === '/health' || path === '/ready')) {
      return jsonResponse({
        status: 'ok',
        service: 'tsm-edge-worker',
        horizontal_epsg: 2966,
        vertical_datum: 'NAVD88',
        geoid_model: 'GEOID18',
        human_authority_final: true,
      });
    }

    if (request.method === 'GET' && path === '/api/ce-c/temporal-frames') {
      return jsonResponse({
        horizontal_epsg: 2966,
        vertical_datum: 'NAVD88',
        geoid_model: 'GEOID18',
        human_authority_final: true,
        frames: TEMPORAL_FRAMES,
      });
    }

    if (request.method === 'POST' && path === '/api/ce-c/freeboard') {
      let body;
      try {
        body = await request.json();
      } catch {
        return jsonResponse({ code: 'INVALID_JSON' }, 400);
      }

      const lag = Number(body.lag_navd88_ft);
      const bfe = Number(body.effective_bfe_navd88_ft);
      const wse = Number(body.modeled_wse_navd88_ft);
      const lfe = body.lfe_navd88_ft !== null && body.lfe_navd88_ft !== undefined
        ? Number(body.lfe_navd88_ft)
        : null;

      if (!Number.isFinite(lag) || !Number.isFinite(bfe) || !Number.isFinite(wse) || (lfe !== null && !Number.isFinite(lfe))) {
        return jsonResponse({ code: 'NON_FINITE_ELEVATION', detail: 'All NAVD88 elevations must be finite.' }, 422);
      }

      const lagFreeboard = Number((lag - bfe).toFixed(3));
      const lfeFreeboard = lfe !== null ? Number((lfe - bfe).toFixed(3)) : null;
      const inundationDepth = Number(Math.max(0, wse - lag).toFixed(3));
      const risk = inundationDepth > 0
        ? 'INUNDATED'
        : lagFreeboard < 2.0
          ? 'FREEBOARD_DEFICIENT'
          : 'ABOVE_BFE_SAFE';

      return jsonResponse({
        structure_id: String(body.structure_id || 'UNKNOWN'),
        horizontal_epsg: 2966,
        vertical_datum: 'NAVD88',
        geoid_model: 'GEOID18',
        lag_freeboard_ft: lagFreeboard,
        lfe_freeboard_ft: lfeFreeboard,
        inundation_depth_ft: inundationDepth,
        risk_classification: risk,
        certification_state: 'SCREENING_UNVERIFIED',
        human_authority_final: true,
      });
    }

    if (request.method === 'POST' && path === '/api/ce-c/packet') {
      let body;
      try {
        body = await request.json();
      } catch {
        return jsonResponse({ code: 'INVALID_JSON' }, 400);
      }

      const lag = Number(body.lag_navd88_ft);
      const bfe = Number(body.effective_bfe_navd88_ft);
      const wse = Number(body.modeled_wse_navd88_ft);
      const lfe = body.lfe_navd88_ft !== null && body.lfe_navd88_ft !== undefined
        ? Number(body.lfe_navd88_ft)
        : null;

      if (!Number.isFinite(lag) || !Number.isFinite(bfe) || !Number.isFinite(wse)) {
        return jsonResponse({ code: 'NON_FINITE_ELEVATION' }, 422);
      }

      const packet = {
        structure_id: String(body.structure_id || 'UNKNOWN'),
        parcel_id: String(body.parcel_id || 'UNKNOWN'),
        firm_panel: String(body.firm_panel || 'UNKNOWN'),
        sfha_zone: String(body.sfha_zone || 'UNKNOWN'),
        frame_id: String(body.frame_id || 'T_PLUS_100YR'),
        epistemic_class: String(body.epistemic_class || 'SCENARIO'),
        horizontal_epsg: 2966,
        vertical_datum: 'NAVD88',
        geoid_model: 'GEOID18',
        lag_navd88_ft: Number(lag.toFixed(3)),
        lfe_navd88_ft: lfe !== null && Number.isFinite(lfe) ? Number(lfe.toFixed(3)) : null,
        effective_bfe_navd88_ft: Number(bfe.toFixed(3)),
        modeled_wse_navd88_ft: Number(wse.toFixed(3)),
        lag_freeboard_ft: Number((lag - bfe).toFixed(3)),
        certification_state: 'SCREENING_UNVERIFIED',
        human_authority_final: true,
        generated_at_utc: new Date().toISOString(),
      };
      packet.payload_sha256 = await sha256Hex(JSON.stringify(packet));

      return jsonResponse({
        packet,
        typst_compiled: false,
        pdf_path: null,
        disclaimer: 'SCREENING_UNVERIFIED packet. Human PE review and wet/digital seal required before FEMA LOMA or IDNR regulatory submission.',
      });
    }

    if (request.method === 'GET' && path === '/api/usgs/latest') {
      const stations = url.searchParams.get('stations') || DEFAULT_STATIONS.join(',');
      const upstream = `${USGS_OGC_URL}?f=json&monitoring_location_id=${encodeURIComponent(stations)}&parameter_code=00060,00065&limit=20`;
      try {
        const res = await fetch(upstream, {
          headers: { Accept: 'application/geo+json, application/json' },
          cf: { cacheTtl: 60, cacheEverything: true },
        });
        const text = await res.text();
        return new Response(text, {
          status: res.status,
          headers: {
            'Content-Type': 'application/json; charset=utf-8',
            'Cache-Control': 'public, max-age=60',
            ...CORS_HEADERS,
          },
        });
      } catch {
        return jsonResponse({ code: 'USGS_UPSTREAM_UNAVAILABLE' }, 502);
      }
    }

    return jsonResponse({ code: 'NOT_FOUND', path }, 404);
  },
};
