import { requestJson } from './http-client.mjs';
import { normalizeSourceRecord } from './normalization.mjs';
import { recordSourceHealth } from './source-health.mjs';

// USGS Water Data API V1 is the production source. WaterServices is retained
// only for historical fixture/replay compatibility.
const BASE_URL = 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/latest-continuous';
const ITEMS_URL = new URL(`${BASE_URL}/items`);
const MONITORING_LOCATIONS_URL = 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/monitoring-locations';
const MAX_PAGES = 20;
const MAX_RECORDS = 10_000;
const PAGE_SIZE = 100;
const MAX_PAGE_BYTES = 2_000_000;
const ALLOWED_API_ORIGIN = 'https://api.waterdata.usgs.gov';
const ALLOWED_ITEMS_PATH = '/ogcapi/v1/collections/latest-continuous/items';

function normalizeApprovalStatuses(properties) {
  const raw = properties.approvals_status ?? properties.approval_status ?? [];
  const values = Array.isArray(raw) ? raw : [raw];
  return [...new Set(values
    .filter((value) => typeof value === 'string' && value.trim())
    .map((value) => value.trim()))];
}

function normalizeQualifier(value) {
  if (Array.isArray(value)) return value.find((entry) => typeof entry === 'string' && entry.trim())?.trim() || null;
  return typeof value === 'string' && value.trim() ? value.trim() : null;
}

function normalizeUtcInstant(value) {
  if (typeof value !== 'string' || !/(?:Z|[+-][0-9]{2}:[0-9]{2})$/i.test(value.trim())) {
    throw new TypeError('USGS observation time must include an explicit timezone');
  }
  const milliseconds = Date.parse(value);
  if (!Number.isFinite(milliseconds)) throw new TypeError('USGS observation time must be a valid timestamp');
  return new Date(milliseconds).toISOString();
}

function normalizeModernFeature(feature, retrievedAt) {
  const properties = feature?.properties || {};
  const stationId = properties.monitoring_location_number || String(properties.monitoring_location_id || '').replace(/^USGS-/, '');
  const parameterCode = properties.parameter_code;
  const unit = properties.unit_of_measure;
  const observedAt = properties.time;
  const rawValue = properties.value;
  if (!stationId || !parameterCode || !unit || !observedAt || rawValue == null) {
    throw new TypeError('USGS latest-continuous feature missing station, parameter, unit, time, or value');
  }
  const canonicalObservedAt = normalizeUtcInstant(observedAt);
  const numeric = Number(rawValue);
  if (!Number.isFinite(numeric)) throw new TypeError('USGS latest-continuous value is not numeric');
  const approvalStatuses = normalizeApprovalStatuses(properties);
  const qualifier = normalizeQualifier(properties.qualifier);
  const approved = approvalStatuses.some((value) => value.toLowerCase() === 'approved');
  const provisional = approvalStatuses.some((value) => ['working', 'provisional', 'provisional approval'].includes(value.toLowerCase()))
    || qualifier?.toUpperCase() === 'P'
    || !approved;
  const verticalDatum = parameterCode === '00065'
    ? String(properties.vertical_datum_name || properties.vertical_datum || 'GAGE_DATUM')
    : 'not-applicable';
  return normalizeSourceRecord({
    sourceId: `USGS-NWIS-${stationId}-${parameterCode}`,
    sourceUri: `${BASE_URL}/items`,
    observedAt: canonicalObservedAt,
    retrievedAt,
    status: provisional ? 'provisional' : 'current',
    dataClass: 'observation',
    unit,
    crs: 'EPSG:4326',
    verticalDatum,
    value: numeric,
    provenance: {
      provider: 'USGS Water Data API V1',
      featureId: feature.id == null ? null : String(feature.id),
      stationId,
      parameterCode,
      approvalStatuses,
      qualifier,
      lastModified: properties.last_modified || null,
      monitoringLocationId: properties.monitoring_location_id || null,
      monitoringLocationName: properties.monitoring_location_name || null,
      verticalDatumCode: properties.vertical_datum || null,
      verticalDatumName: properties.vertical_datum_name || null,
    },
  });
}

export function parseUsgsLatestContinuous(payload, retrievedAt) {
  const features = Array.isArray(payload?.features) ? payload.features : [];
  if (!features.length) throw new TypeError('USGS latest-continuous payload missing features');
  return features.map((feature) => normalizeModernFeature(feature, retrievedAt));
}

/**
 * Follow bounded OGC rel=next links. Filters are reapplied because a provider
 * next link may carry only the pagination cursor. Untrusted cross-origin
 * pagination targets are rejected before any follow-up request.
 */
export async function fetchUsgsLatestContinuous({
  stationIds,
  parameterCodes,
  signal,
  request = requestJson,
  maxPages = MAX_PAGES,
  maxRecords = MAX_RECORDS,
  pageSize = PAGE_SIZE,
}) {
  if (!Array.isArray(stationIds) || stationIds.length === 0
      || stationIds.some((id) => typeof id !== 'string' || !/^\d{8,15}$/.test(id))) {
    throw new TypeError('one or more valid USGS monitoring location numbers are required');
  }
  if (!Array.isArray(parameterCodes) || parameterCodes.length === 0
      || parameterCodes.some((code) => typeof code !== 'string' || !/^\d{5}$/.test(code))) {
    throw new TypeError('one or more valid five-digit USGS parameter codes are required');
  }
  if (!Number.isInteger(maxPages) || maxPages < 1 || maxPages > 100) throw new RangeError('maxPages must be 1..100');
  if (!Number.isInteger(maxRecords) || maxRecords < 1 || maxRecords > 100_000) throw new RangeError('maxRecords must be 1..100000');
  if (!Number.isInteger(pageSize) || pageSize < 1 || pageSize > 10_000) throw new RangeError('pageSize must be 1..10000');

  const initialUrl = new URL(ITEMS_URL);
  initialUrl.searchParams.set('f', 'json');
  initialUrl.searchParams.set('monitoring_location_id', stationIds.map((id) => `USGS-${id}`).join(','));
  initialUrl.searchParams.set('parameter_code', parameterCodes.join(','));
  initialUrl.searchParams.set('limit', String(Math.min(pageSize, maxRecords)));
  const apiKey = process.env.USGS_API_KEY;
  if (apiKey) initialUrl.searchParams.set('api_key', apiKey);

  let nextUrl = initialUrl;
  const seen = new Set();
  const features = [];
  let pagesFetched = 0;
  while (nextUrl) {
    const requestUrl = nextUrl.toString();
    if (seen.has(requestUrl)) {
      const error = new Error('USGS pagination repeated a previously requested URL');
      error.code = 'USGS_PAGINATION_LOOP';
      throw error;
    }
    seen.add(requestUrl);
    if (pagesFetched >= maxPages) {
      const error = new Error('USGS pagination exceeded the configured page limit');
      error.code = 'USGS_PAGINATION_LIMIT_EXCEEDED';
      throw error;
    }
    const payload = await request(nextUrl, {
      signal,
      timeoutMs: 10_000,
      maxBytes: MAX_PAGE_BYTES,
      telemetryDomain: 'hydrology',
      sourceId: 'USGS-NWIS',
      redirect: 'error',
    });
    if (!Array.isArray(payload?.features)) throw new TypeError('USGS latest-continuous response is not a FeatureCollection');
    pagesFetched += 1;
    if (features.length + payload.features.length > maxRecords) {
      const error = new Error('USGS result exceeded the configured record limit; acquisition is incomplete');
      error.code = 'USGS_RECORD_LIMIT_EXCEEDED';
      throw error;
    }
    features.push(...payload.features);
    const nextLink = Array.isArray(payload.links)
      ? payload.links.find((link) => link && link.rel === 'next' && typeof link.href === 'string')
      : null;
    if (!nextLink) {
      nextUrl = null;
      continue;
    }
    const candidate = new URL(nextLink.href, nextUrl);
    if (candidate.origin !== ALLOWED_API_ORIGIN || candidate.pathname !== ALLOWED_ITEMS_PATH
        || candidate.username || candidate.password || candidate.hash) {
      const error = new Error('USGS pagination link escaped the approved API origin or collection');
      error.code = 'USGS_PAGINATION_TARGET_REJECTED';
      throw error;
    }
    for (const key of ['f', 'monitoring_location_id', 'parameter_code', 'limit']) {
      if (!candidate.searchParams.has(key)) candidate.searchParams.set(key, initialUrl.searchParams.get(key));
    }
    if (apiKey && !candidate.searchParams.has('api_key')) candidate.searchParams.set('api_key', apiKey);
    nextUrl = candidate;
  }
  return { features, pagesFetched };
}

/** Legacy WaterServices parser retained only for historical fixtures/replay compatibility. */
export function parseUsgsInstantaneousValues(payload, retrievedAt) {
  const series = payload?.value?.timeSeries;
  if (!Array.isArray(series)) throw new TypeError('USGS payload missing timeSeries');
  const records = [];
  for (const item of series) {
    const stationId = item?.sourceInfo?.siteCode?.[0]?.value;
    const parameterCode = item?.variable?.variableCode?.[0]?.value;
    const unit = item?.variable?.unit?.unitCode;
    const values = item?.values?.[0]?.value;
    if (!stationId || !parameterCode || !unit) throw new TypeError('USGS series missing station, parameter, or unit');
    if (!Array.isArray(values)) continue;
    for (const value of values) {
      if (value?.value == null || !value?.dateTime) throw new TypeError('USGS value missing numeric value or timestamp');
      const numeric = Number(value.value);
      if (!Number.isFinite(numeric)) throw new TypeError('USGS value is not numeric');
      const qualifier = value.qualifiers?.includes('P') ? 'P' : null;
      records.push(normalizeSourceRecord({ sourceId: `USGS-NWIS-${stationId}-${parameterCode}`, sourceUri: 'https://waterservices.usgs.gov/nwis/iv/', observedAt: value.dateTime, retrievedAt, status: qualifier === 'P' ? 'provisional' : 'current', dataClass: 'observation', unit, crs: 'EPSG:4326', verticalDatum: parameterCode === '00065' ? 'GAGE_DATUM' : 'not-applicable', value: numeric, provenance: { provider: 'USGS NWIS legacy fixture', stationId, parameterCode, qualifiers: value.qualifiers || [], qualifier } }));
    }
  }
  return records;
}

export async function fetchUsgsInstantaneousValues({
  stationIds,
  parameterCodes = ['00065', '00060'],
  startTime,
  endTime,
  signal,
  request = requestJson,
  maxPages = MAX_PAGES,
  maxRecords = MAX_RECORDS,
}) {
  if (!Array.isArray(stationIds) || stationIds.length === 0) throw new TypeError('at least one USGS stationId is required');
  if (startTime || endTime) {
    const error = new RangeError('USGS latest-continuous does not support arbitrary historical intervals; use the continuous collection for replay');
    error.code = 'USGS_HISTORICAL_QUERY_REQUIRES_CONTINUOUS_API';
    throw error;
  }
  const retrievedAt = new Date().toISOString();
  try {
    const pageSet = await fetchUsgsLatestContinuous({
      stationIds, parameterCodes, signal, request, maxPages, maxRecords,
    });
    const records = parseUsgsLatestContinuous({ features: pageSet.features }, retrievedAt)
      .filter((record) => stationIds.includes(record.provenance.stationId)
        && parameterCodes.includes(record.provenance.parameterCode));
    if (!records.length) throw new TypeError('USGS latest-continuous returned no requested observations');
    for (const stationId of stationIds) {
      recordSourceHealth(`USGS-NWIS-${stationId}`, {
        ok: records.some((record) => record.provenance.stationId === stationId),
        recordCount: records.filter((record) => record.provenance.stationId === stationId).length,
        pagesFetched: pageSet.pagesFetched,
      });
    }
    return records;
  } catch (error) {
    for (const stationId of stationIds) recordSourceHealth(`USGS-NWIS-${stationId}`, { ok: false, error: error.message });
    throw error;
  }
}

export async function fetchUsgsStationMetadata({ stationId, signal, request = requestJson }) {
  if (typeof stationId !== 'string' || !/^\d{8,15}$/.test(stationId)) throw new TypeError('valid USGS monitoring location number is required');
  const url = new URL(`${MONITORING_LOCATIONS_URL}/items`);
  url.searchParams.set('f', 'json');
  url.searchParams.set('id', `USGS-${stationId}`);
  url.searchParams.set('limit', '1');
  const payload = await request(url, { signal, timeoutMs: 10_000, maxBytes: 1_000_000, redirect: 'error' });
  return { sourceId: `USGS-NWIS-STATION-${stationId}`, stationId, sourceUri: url.toString(), retrievedAt: new Date().toISOString(), dataClass: 'evidence', payload, provenance: { provider: 'USGS Water Data API V1' } };
}
