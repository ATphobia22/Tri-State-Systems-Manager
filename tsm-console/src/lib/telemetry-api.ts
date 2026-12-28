export type TelemetrySearchRequest = {
  query: string;
  gauge_id?: string;
  since?: string;
  until?: string;
  bbox?: [number, number, number, number];
  spatial_layer?: 'idnr_floodways' | 'parcels';
  k?: number;
  max_candidates?: number;
};

export type TelemetrySearchResult = {
  score: number;
  vector_id: string;
  site_no: string;
  parameter_code: '00060' | '00065' | string;
  time: string;
  value_ft: number | null;
  value_raw: number;
  vertical_datum: string | null;
  quality_status: string;
  quality_code: number;
  datum_gate_status: string;
  datum_snapshot_sha256: string;
  source_content_sha256: string;
  source_uri: string;
  nwps_observed_category: string | null;
  nwps_forecast_category: string | null;
  nwps_flood_categories: Record<string, { stage?: number; flow?: number }> | null;
  nwps_stage_units?: string | null;
  nwps_flow_units?: string | null;
  nwps_content_sha256?: string | null;
  nwps_source_uri?: string | null;
  nwps_retrieved_at?: string | null;
};

export type TelemetrySearchResponse = {
  results: TelemetrySearchResult[];
  candidate_count: number;
  returned_count: number;
  index: 'turbovec-idmap' | string;
  calibration_state: 'uncalibrated' | 'calibrated' | string;
  filtering: string;
};

export type TelemetryCalibrationResponse = {
  status: 'CALIBRATED' | string;
  calibration_state: 'calibrated' | string;
  sample_size: number;
  sample_sha256: string;
  embedding_model: string;
  embedding_config_sha256: string;
  indexed_vector_count: number;
};

export type TelemetryIngestResponse = {
  status: string;
  gauge_id: string;
  inserted: number;
  rejected: number;
  reason: string | null;
};

function resolveEndpoint(baseUrl: string, path: string): URL {
  const base = new URL(baseUrl);
  const localDevelopment = base.protocol === 'http:' &&
    (base.hostname === 'localhost' || base.hostname === '127.0.0.1' || base.hostname === '[::1]');
  if (base.protocol !== 'https:' && !localDevelopment) {
    throw new TypeError('Telemetry API must use HTTPS outside localhost development');
  }
  if (base.username || base.password || base.search || base.hash || (base.pathname !== '' && base.pathname !== '/')) {
    throw new TypeError('Telemetry API base URL must be an origin without credentials, path, query, or fragment');
  }
  return new URL(path, base.href.endsWith('/') ? base : new URL(base.href + '/'));
}

async function requestJson<T>(url: URL, init: RequestInit): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  headers.set('Content-Type', 'application/json');
  if (init.method === 'POST') headers.set('X-TSM-CSRF', '1');
  const response = await fetch(url, {
    ...init,
    cache: 'no-store',
    credentials: 'include',
    redirect: 'error',
    headers,
  });
  const body = await response.json().catch(() => null) as unknown;
  if (!response.ok) {
    const detail = body && typeof body === 'object' && 'detail' in body
      ? String((body as { detail: unknown }).detail)
      : 'HTTP ' + response.status;
    throw new Error('Telemetry API request failed: ' + detail);
  }
  if (!body || typeof body !== 'object') {
    throw new TypeError('Telemetry API returned a non-object JSON response');
  }
  return body as T;
}

export function searchTelemetry(
  baseUrl: string,
  request: TelemetrySearchRequest,
  signal?: AbortSignal,
): Promise<TelemetrySearchResponse> {
  if (!request.query.trim() || request.query.length > 2048) {
    throw new TypeError('Telemetry search query must contain 1–2048 characters');
  }
  if (request.gauge_id && !/^[0-9]{8}$/.test(request.gauge_id)) {
    throw new TypeError('gauge_id must be an eight-digit USGS station number');
  }
  if (request.bbox) {
    const [west, south, east, north] = request.bbox;
    if (![west, south, east, north].every(Number.isFinite) ||
        west < -180 || east > 180 || west >= east ||
        south < -90 || north > 90 || south >= north) {
      throw new TypeError('bbox must be a valid EPSG:4326 [west,south,east,north] extent');
    }
  }
  return requestJson<TelemetrySearchResponse>(
    resolveEndpoint(baseUrl, '/api/v1/telemetry/search/text'),
    { method: 'POST', body: JSON.stringify(request), signal },
  );
}

export function ingestUSGSGauge(
  baseUrl: string,
  gaugeId: string,
  signal?: AbortSignal,
): Promise<TelemetryIngestResponse> {
  if (!/^[0-9]{8}$/.test(gaugeId)) {
    throw new TypeError('gaugeId must be an eight-digit USGS station number');
  }
  return requestJson<TelemetryIngestResponse>(
    resolveEndpoint(baseUrl, '/api/v1/ingest/usgs/' + gaugeId),
    { method: 'POST', body: '{}', signal },
  );
}

export function calibrateTelemetryIndex(
  baseUrl: string,
  sampleSize = 1024,
  signal?: AbortSignal,
): Promise<TelemetryCalibrationResponse> {
  if (!Number.isInteger(sampleSize) || sampleSize < 1024 || sampleSize > 2048) {
    throw new RangeError('Calibration sample size must be an integer from 1024 through 2048');
  }
  return requestJson<TelemetryCalibrationResponse>(
    resolveEndpoint(baseUrl, '/api/v1/telemetry/calibrate'),
    { method: 'POST', body: JSON.stringify({ sample_size: sampleSize }), signal },
  );
}
