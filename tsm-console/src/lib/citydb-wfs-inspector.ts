/**
 * Fail-closed OGC CityGML / 3DCityDB WFS 2.0 building inspection helpers.
 * Never fabricates building heights, gmlIds, or synthetic LOD metadata.
 */

export type CityGMLLOD = 'LOD1' | 'LOD2' | 'LOD3' | 'LOD4' | 'UNKNOWN';
export type HeightStatus = 'MEASURED' | 'UNKNOWN_HEIGHT';

export interface CityDBBuildingRecord {
  readonly gmlId: string;
  readonly objectId: string | number | null;
  readonly county: string | null;
  readonly lod: CityGMLLOD;
  readonly measuredHeightFt: number | null;
  readonly groundElevationNavd88Ft: number | null;
  readonly roofType: string | null;
  readonly heightStatus: HeightStatus;
  readonly wfs20Uri: string;
  readonly properties: Readonly<Record<string, unknown>>;
}

export type CityDBInspectionStatus =
  | 'OK'
  | 'MISSING_GML_ID'
  | 'WFS_ENDPOINT_NOT_CONFIGURED'
  | 'INVALID_WFS_ENDPOINT'
  | 'WFS_HTTP_ERROR'
  | 'FEATURE_NOT_FOUND'
  | 'NETWORK_ERROR';

export interface CityDBInspectionResult {
  readonly status: CityDBInspectionStatus;
  readonly gmlId: string | null;
  readonly record: CityDBBuildingRecord | null;
  readonly message: string;
  readonly requestUrl: string | null;
  readonly humanAuthorityFinal: true;
}

export interface RaycastObjectLike {
  readonly name?: string;
  readonly userData?: Record<string, unknown>;
  readonly parent?: RaycastObjectLike | null;
}

export interface RaycastHitLike {
  readonly object?: RaycastObjectLike | null;
  readonly faceIndex?: number | null;
}

const VALID_LODS: ReadonlySet<string> = new Set(['LOD1', 'LOD2', 'LOD3', 'LOD4']);

function asNonEmptyString(value: unknown): string | null {
  if (typeof value === 'string') {
    const trimmed = value.trim();
    return trimmed.length > 0 ? trimmed : null;
  }
  if (typeof value === 'number' && Number.isFinite(value)) {
    return String(value);
  }
  return null;
}

function asFiniteNumber(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === 'string' && value.trim().length > 0) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

function readGmlIdFromUserData(userData: Record<string, unknown> | undefined): string | null {
  if (!userData) return null;

  for (const key of ['gmlId', 'gml_id', 'GML_ID', 'gmlid', 'buildingId', 'resourceId']) {
    const found = asNonEmptyString(userData[key]);
    if (found) return found;
  }

  const feature = userData.feature as { getProperty?: (name: string) => unknown } | undefined;
  if (feature && typeof feature.getProperty === 'function') {
    for (const key of ['gmlId', 'gml_id', 'GML_ID']) {
      const found = asNonEmptyString(feature.getProperty(key));
      if (found) return found;
    }
  }

  const batchTable = userData.batchTable as Record<string, unknown> | undefined;
  if (batchTable && typeof batchTable === 'object') {
    for (const key of ['gmlId', 'gml_id', 'GML_ID']) {
      const found = asNonEmptyString(batchTable[key]);
      if (found) return found;
    }
  }

  return null;
}

/**
 * Walk the intersected Three.js object and its ancestor chain to extract a real gmlId.
 * Returns null if none is present (never fabricates a placeholder ID).
 */
export function extractGmlIdFromIntersection(hit: RaycastHitLike): string | null {
  let cursor: RaycastObjectLike | null | undefined = hit.object ?? null;
  let depth = 0;

  while (cursor && depth < 16) {
    const fromData = readGmlIdFromUserData(cursor.userData);
    if (fromData) return fromData;

    if (typeof cursor.name === 'string') {
      const trimmed = cursor.name.trim();
      if (/^(?:BLDG|GML|UUID)_[\w.-]+$/i.test(trimmed)) {
        return trimmed;
      }
    }

    cursor = cursor.parent ?? null;
    depth += 1;
  }

  return null;
}

/**
 * Construct an OGC WFS 2.0.0 GetFeature URL restricted to https://, http://, or relative paths.
 */
export function buildWfs20GetFeatureByGmlIdUrl(
  endpoint: string,
  gmlId: string,
  typeName = 'bldg:Building',
): string {
  const cleanEndpoint = endpoint.trim();
  const cleanGmlId = gmlId.trim();
  if (!cleanGmlId) {
    throw new Error('gmlId must be a non-empty string.');
  }
  if (!cleanEndpoint) {
    throw new Error('WFS 2.0 endpoint must be a non-empty URL.');
  }
  const isAllowed =
    cleanEndpoint.startsWith('https://') ||
    cleanEndpoint.startsWith('http://') ||
    cleanEndpoint.startsWith('/');
  if (!isAllowed) {
    throw new Error('WFS 2.0 endpoint must use https://, http://, or a relative path.');
  }

  const separator = cleanEndpoint.includes('?') ? '&' : '?';
  const params = new URLSearchParams({
    service: 'WFS',
    version: '2.0.0',
    request: 'GetFeature',
    typeNames: typeName.trim() || 'bldg:Building',
    outputFormat: 'application/json',
    resourceId: cleanGmlId,
  });
  return `${cleanEndpoint}${separator}${params.toString()}`;
}

/**
 * Parse a WFS 2.0 / GeoJSON feature into a CityDBBuildingRecord.
 * Fail-closed rule: missing or non-finite measuredHeightFt yields heightStatus = 'UNKNOWN_HEIGHT'.
 */
export function parseCityDBBuildingFeature(
  feature: { id?: unknown; properties?: Record<string, unknown> | null },
  fallbackGmlId: string,
  wfs20Uri: string,
): CityDBBuildingRecord {
  const props = feature.properties && typeof feature.properties === 'object' ? feature.properties : {};
  const gmlId =
    asNonEmptyString(props.gmlId) ??
    asNonEmptyString(props.gml_id) ??
    asNonEmptyString(props.GML_ID) ??
    asNonEmptyString(feature.id) ??
    fallbackGmlId;

  const rawLod = (asNonEmptyString(props.lod) ?? asNonEmptyString(props.LOD) ?? '').toUpperCase();
  const lod: CityGMLLOD = VALID_LODS.has(rawLod) ? (rawLod as CityGMLLOD) : 'UNKNOWN';

  const measuredHeightFt =
    asFiniteNumber(props.measuredHeightFt) ??
    asFiniteNumber(props.measured_height_ft) ??
    asFiniteNumber(props.height_ft);

  const groundElevationNavd88Ft =
    asFiniteNumber(props.groundElevationNavd88Ft) ??
    asFiniteNumber(props.ground_elevation_navd88_ft) ??
    asFiniteNumber(props.navd88_ft);

  const objectIdRaw = props.objectId ?? props.objectid ?? props.OBJECTID ?? null;
  const objectId =
    typeof objectIdRaw === 'number' && Number.isFinite(objectIdRaw)
      ? objectIdRaw
      : asNonEmptyString(objectIdRaw);

  return {
    gmlId,
    objectId,
    county: asNonEmptyString(props.county) ?? asNonEmptyString(props.COUNTY),
    lod,
    measuredHeightFt,
    groundElevationNavd88Ft,
    roofType: asNonEmptyString(props.roofType) ?? asNonEmptyString(props.roof_type),
    heightStatus: measuredHeightFt !== null ? 'MEASURED' : 'UNKNOWN_HEIGHT',
    wfs20Uri,
    properties: Object.freeze({ ...props }),
  };
}

export interface FetchCityDBBuildingOptions {
  readonly endpoint?: string | null;
  readonly gmlId: string | null;
  readonly typeName?: string;
  readonly fetchImpl?: typeof fetch;
  readonly signal?: AbortSignal;
}

/**
 * Fetch a CityDBBuildingRecord from an OGC WFS 2.0 endpoint by gmlId with fail-closed statuses.
 */
export async function fetchCityDBBuildingByGmlId({
  endpoint,
  gmlId,
  typeName = 'bldg:Building',
  fetchImpl = globalThis.fetch,
  signal,
}: FetchCityDBBuildingOptions): Promise<CityDBInspectionResult> {
  if (!gmlId || !gmlId.trim()) {
    return {
      status: 'MISSING_GML_ID',
      gmlId: null,
      record: null,
      message: 'Clicked mesh has no CityGML gmlId metadata attached.',
      requestUrl: null,
      humanAuthorityFinal: true,
    };
  }

  const cleanEndpoint = endpoint?.trim() ?? '';
  if (!cleanEndpoint) {
    return {
      status: 'WFS_ENDPOINT_NOT_CONFIGURED',
      gmlId: gmlId.trim(),
      record: null,
      message: 'No WFS 2.0 endpoint is configured for CityDB building attribute lookup.',
      requestUrl: null,
      humanAuthorityFinal: true,
    };
  }

  let requestUrl: string;
  try {
    requestUrl = buildWfs20GetFeatureByGmlIdUrl(cleanEndpoint, gmlId, typeName);
  } catch (err) {
    return {
      status: 'INVALID_WFS_ENDPOINT',
      gmlId: gmlId.trim(),
      record: null,
      message: err instanceof Error ? err.message : 'Invalid WFS 2.0 endpoint URL.',
      requestUrl: null,
      humanAuthorityFinal: true,
    };
  }

  try {
    const response = await fetchImpl(requestUrl, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal,
    });
    if (!response.ok) {
      return {
        status: 'WFS_HTTP_ERROR',
        gmlId: gmlId.trim(),
        record: null,
        message: `WFS 2.0 request failed with HTTP ${response.status}.`,
        requestUrl,
        humanAuthorityFinal: true,
      };
    }

    const payload = (await response.json()) as {
      features?: Array<{ id?: unknown; properties?: Record<string, unknown> | null }>;
    };
    const feature = Array.isArray(payload.features) ? payload.features[0] : undefined;
    if (!feature) {
      return {
        status: 'FEATURE_NOT_FOUND',
        gmlId: gmlId.trim(),
        record: null,
        message: `No CityDB building feature returned for gmlId "${gmlId.trim()}".`,
        requestUrl,
        humanAuthorityFinal: true,
      };
    }

    const record = parseCityDBBuildingFeature(feature, gmlId.trim(), requestUrl);
    return {
      status: 'OK',
      gmlId: record.gmlId,
      record,
      message: `Loaded ${record.gmlId} (${record.heightStatus}).`,
      requestUrl,
      humanAuthorityFinal: true,
    };
  } catch (err) {
    return {
      status: 'NETWORK_ERROR',
      gmlId: gmlId.trim(),
      record: null,
      message: err instanceof Error ? err.message : 'WFS 2.0 network request failed.',
      requestUrl,
      humanAuthorityFinal: true,
    };
  }
}
