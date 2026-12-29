import { randomUUID } from 'node:crypto';
import { queryGovernmentJson, sha256, type EvidenceEnvelope } from '../index.ts';

export type TigerwebGeographyType =
  | 'state'
  | 'county'
  | 'countySubdivision'
  | 'place'
  | 'censusDesignatedPlace'
  | 'tract'
  | 'blockGroup'
  | 'block';

export const TIGERWEB_GEOGRAPHY_TYPES: readonly TigerwebGeographyType[] = [
  'state',
  'county',
  'countySubdivision',
  'place',
  'censusDesignatedPlace',
  'tract',
  'blockGroup',
  'block',
] as const;

export interface TigerwebGeographyInput {
  readonly geographyType: TigerwebGeographyType;
  readonly stateFips?: string;
  readonly countyFips?: string;
  readonly includeGeometry?: boolean;
  readonly maxFeatures?: number;
}

export interface TigerwebGeographyAdapterOptions {
  readonly signal?: AbortSignal;
  readonly timeoutMs?: number;
  readonly fetcher?: typeof fetch;
}

export interface TigerwebGeoJsonPolygon {
  readonly type: 'Polygon';
  readonly coordinates: readonly (readonly (readonly [number, number])[])[];
}

export interface TigerwebGeoJsonMultiPolygon {
  readonly type: 'MultiPolygon';
  readonly coordinates: readonly (readonly (readonly (readonly [number, number])[])[])[];
}

export type TigerwebGeoJsonGeometry = TigerwebGeoJsonPolygon | TigerwebGeoJsonMultiPolygon;

export interface TigerwebGeography {
  readonly geoid: string;
  readonly name: string;
  readonly geographyType: TigerwebGeographyType;
  readonly parentGeoid: string | null;
  readonly attributes: Readonly<Record<string, unknown>>;
  readonly geometry?: TigerwebGeoJsonGeometry;
}

export interface TigerwebGeographyResult {
  readonly geographyType: TigerwebGeographyType;
  readonly service: string;
  readonly layerId: number;
  readonly layerName: string;
  readonly serviceVintage: 'Current';
  readonly layerDataVintage: string;
  readonly boundaryContext: string;
  readonly stateFips: string | null;
  readonly countyFips: string | null;
  readonly where: string;
  readonly count: number;
  readonly geographies: readonly TigerwebGeography[];
  readonly queryUrls: readonly string[];
  readonly unavailable: readonly { readonly reason: string }[];
}

interface LayerDefinition {
  readonly service: 'State_County' | 'Places_CouSub_ConCity_SubMCD' | 'Tracts_Blocks';
  readonly layerId: number;
  readonly layerName: string;
  readonly geoidLength: number;
  readonly requiresState: boolean;
  readonly requiresCounty: boolean;
  readonly countyFilter: boolean;
  readonly parentLength: number;
}

interface ArcGisField {
  readonly name: string;
  readonly type?: string;
}

interface ArcGisLayerMetadata {
  readonly id: number;
  readonly name: string;
  readonly geometryType: string;
  readonly description: string;
  readonly layerDataVintage: string;
  readonly objectIdField: string;
  readonly maxRecordCount: number;
  readonly fields: readonly ArcGisField[];
}

interface ArcGisFeature {
  readonly attributes: Readonly<Record<string, unknown>>;
  readonly geometry?: unknown;
}

const LAYERS: Readonly<Record<TigerwebGeographyType, LayerDefinition>> = {
  state: {
    service: 'State_County', layerId: 0, layerName: 'States', geoidLength: 2,
    requiresState: false, requiresCounty: false, countyFilter: false, parentLength: 0,
  },
  county: {
    service: 'State_County', layerId: 1, layerName: 'Counties', geoidLength: 5,
    requiresState: true, requiresCounty: false, countyFilter: true, parentLength: 2,
  },
  countySubdivision: {
    service: 'Places_CouSub_ConCity_SubMCD', layerId: 1, layerName: 'County Subdivisions', geoidLength: 10,
    requiresState: true, requiresCounty: false, countyFilter: true, parentLength: 5,
  },
  place: {
    service: 'Places_CouSub_ConCity_SubMCD', layerId: 4, layerName: 'Incorporated Places', geoidLength: 7,
    requiresState: true, requiresCounty: false, countyFilter: false, parentLength: 2,
  },
  censusDesignatedPlace: {
    service: 'Places_CouSub_ConCity_SubMCD', layerId: 5, layerName: 'Census Designated Places', geoidLength: 7,
    requiresState: true, requiresCounty: false, countyFilter: false, parentLength: 2,
  },
  tract: {
    service: 'Tracts_Blocks', layerId: 0, layerName: 'Census Tracts', geoidLength: 11,
    requiresState: true, requiresCounty: true, countyFilter: true, parentLength: 5,
  },
  blockGroup: {
    service: 'Tracts_Blocks', layerId: 1, layerName: 'Census Block Groups', geoidLength: 12,
    requiresState: true, requiresCounty: true, countyFilter: true, parentLength: 11,
  },
  block: {
    service: 'Tracts_Blocks', layerId: 2, layerName: '2020 Census Blocks', geoidLength: 15,
    requiresState: true, requiresCounty: true, countyFilter: true, parentLength: 12,
  },
};

const VALID_STATE_FIPS = new Set([
  '01', '02', '04', '05', '06', '08', '09', '10', '11', '12', '13', '15', '16',
  '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29',
  '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42',
  '44', '45', '46', '47', '48', '49', '50', '51', '53', '54', '55', '56',
  '60', '66', '69', '72', '78',
]);

const MAX_FEATURES = 20_000;
const DEFAULT_FEATURES = 5_000;
const MAX_BATCH_SIZE = 100;
const VINTAGE_CONTEXT =
  'TIGERweb REST catalog Current context reflects boundaries in effect for the 2027 Boundary and Annexation Survey. Each layer metadata description is authoritative for its published geography vintage; the Current State_County Counties layer (layer 1) currently declares January 1, 2026. Service release context and layer data vintage are recorded separately.';

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown>
    : null;
}

function isErrorPayload(value: unknown): string | null {
  const root = asRecord(value);
  const error = asRecord(root?.error);
  if (!error) return null;
  const code = typeof error.code === 'number' ? String(error.code) : 'unknown';
  const message = typeof error.message === 'string' ? error.message : 'ArcGIS REST service error';
  return 'ArcGIS REST error ' + code + ': ' + message;
}

function normalizeStateFips(value: unknown): string | null {
  if (typeof value !== 'string') return null;
  const state = value.trim();
  return /^\d{2}$/.test(state) && VALID_STATE_FIPS.has(state) ? state : null;
}

function normalizeCountyFips(value: unknown): string | null {
  if (typeof value !== 'string') return null;
  const county = value.trim();
  return /^\d{3}$/.test(county) ? county : null;
}

function resolveWhere(input: TigerwebGeographyInput, definition: LayerDefinition): string {
  const clauses: string[] = [];
  if (input.stateFips) clauses.push("STATE = '" + input.stateFips + "'");
  if (input.countyFips && definition.countyFilter) clauses.push("COUNTY = '" + input.countyFips + "'");
  return clauses.length > 0 ? clauses.join(' AND ') : '1=1';
}

function parseLayerMetadata(payload: unknown, definition: LayerDefinition): ArcGisLayerMetadata {
  const root = asRecord(payload);
  const serviceError = isErrorPayload(payload);
  if (serviceError) throw new Error(serviceError);
  if (!root) throw new Error('TIGERWEB_LAYER_METADATA_INVALID: response is not an object');

  const fields: ArcGisField[] = Array.isArray(root.fields)
    ? root.fields.flatMap((field): ArcGisField[] => {
      const item = asRecord(field);
      if (!item || typeof item.name !== 'string') return [];
      return [{
        name: item.name,
        ...(typeof item.type === 'string' ? { type: item.type } : {}),
      }];
    })
    : [];
  const objectIdField = typeof root.objectIdField === 'string'
    ? root.objectIdField
    : fields.find((field) => field.type === 'esriFieldTypeOID')?.name ?? '';
  const maxRecordCount = typeof root.maxRecordCount === 'number' ? root.maxRecordCount : 0;
  const id = typeof root.id === 'number' ? root.id : -1;
  const name = typeof root.name === 'string' ? root.name : '';
  const geometryType = typeof root.geometryType === 'string' ? root.geometryType : '';
  const description = typeof root.description === 'string' ? root.description : '';
  const vintageMatch = description.match(/([^;]+?)\\s+vintage\\.?$/i);
  const layerDataVintage = vintageMatch?.[1]?.trim() || 'NOT_DECLARED';

  if (id !== definition.layerId || name !== definition.layerName) {
    throw new Error('TIGERWEB_LAYER_IDENTITY_MISMATCH: expected ' + definition.layerName + ' layer ' + definition.layerId);
  }
  if (geometryType !== 'esriGeometryPolygon') {
    throw new Error('TIGERWEB_LAYER_GEOMETRY_UNSUPPORTED: expected polygon layer');
  }
  if (!objectIdField || !fields.some((field) => field.name.toUpperCase() === 'GEOID')) {
    throw new Error('TIGERWEB_LAYER_SCHEMA_INVALID: object ID and GEOID fields are required');
  }
  if (!fields.some((field) => field.name.toUpperCase() === 'NAME')) {
    throw new Error('TIGERWEB_LAYER_SCHEMA_INVALID: NAME field is required');
  }
  if (definition.requiresState && !fields.some((field) => field.name.toUpperCase() === 'STATE')) {
    throw new Error('TIGERWEB_LAYER_SCHEMA_INVALID: STATE field is required');
  }
  if (definition.countyFilter && !fields.some((field) => field.name.toUpperCase() === 'COUNTY')) {
    throw new Error('TIGERWEB_LAYER_SCHEMA_INVALID: COUNTY field is required for this geography');
  }
  if (!Number.isInteger(maxRecordCount) || maxRecordCount < 1) {
    throw new Error('TIGERWEB_LAYER_SCHEMA_INVALID: maxRecordCount is required');
  }

  return { id, name, geometryType, description, layerDataVintage, objectIdField, maxRecordCount, fields };
}

function getAttribute(attributes: Readonly<Record<string, unknown>>, fieldName: string): unknown {
  const actual = Object.keys(attributes).find((key) => key.toUpperCase() === fieldName.toUpperCase());
  return actual ? attributes[actual] : undefined;
}

function signedRingArea(ring: readonly (readonly [number, number])[]): number {
  let area = 0;
  for (let index = 0; index < ring.length - 1; index += 1) {
    const current = ring[index];
    const next = ring[index + 1];
    area += current[0] * next[1] - next[0] * current[1];
  }
  return area / 2;
}

function pointInRing(point: readonly [number, number], ring: readonly (readonly [number, number])[]): boolean {
  const [x, y] = point;
  let inside = false;
  for (let index = 0, previous = ring.length - 1; index < ring.length; previous = index, index += 1) {
    const xi = ring[index][0];
    const yi = ring[index][1];
    const xj = ring[previous][0];
    const yj = ring[previous][1];
    const crosses = (yi > y) !== (yj > y)
      && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi;
    if (crosses) inside = !inside;
  }
  return inside;
}

function arcGisPolygonToGeoJson(value: unknown): TigerwebGeoJsonGeometry {
  const geometry = asRecord(value);
  const spatialReference = asRecord(geometry?.spatialReference);
  const wkid = typeof spatialReference?.wkid === 'number' ? spatialReference.wkid : null;
  const latestWkid = typeof spatialReference?.latestWkid === 'number' ? spatialReference.latestWkid : null;
  if (wkid !== 4326 && latestWkid !== 4326) {
    throw new Error('TIGERWEB_GEOMETRY_WGS84_REQUIRED: returned polygon is not explicitly EPSG:4326');
  }
  if (!Array.isArray(geometry?.rings) || geometry.rings.length === 0) {
    throw new Error('TIGERWEB_GEOMETRY_INVALID: polygon rings are missing');
  }

  const exteriors: { ring: [number, number][]; holes: [number, number][][]; area: number }[] = [];
  const holes: { ring: [number, number][]; area: number }[] = [];
  geometry.rings.forEach((ringValue, ringIndex) => {
    if (!Array.isArray(ringValue) || ringValue.length < 4) {
      throw new Error('TIGERWEB_GEOMETRY_INVALID: ring ' + ringIndex + ' has fewer than four positions');
    }
    const ring = ringValue.map((positionValue) => {
      if (!Array.isArray(positionValue) || positionValue.length < 2) {
        throw new Error('TIGERWEB_GEOMETRY_INVALID: coordinate pair is malformed');
      }
      const longitude = positionValue[0];
      const latitude = positionValue[1];
      if (typeof longitude !== 'number' || !Number.isFinite(longitude) || longitude < -180 || longitude > 180
        || typeof latitude !== 'number' || !Number.isFinite(latitude) || latitude < -90 || latitude > 90) {
        throw new Error('TIGERWEB_GEOMETRY_WGS84_RANGE_INVALID');
      }
      return [longitude, latitude] as [number, number];
    });
    const first = ring[0];
    const last = ring[ring.length - 1];
    if (first[0] !== last[0] || first[1] !== last[1]) {
      throw new Error('TIGERWEB_GEOMETRY_INVALID: polygon ring is not closed');
    }
    const area = signedRingArea(ring);
    if (!Number.isFinite(area) || area === 0) {
      throw new Error('TIGERWEB_GEOMETRY_INVALID: ring has zero or invalid area');
    }
    // ArcGIS polygon rings use clockwise exterior rings and counter-clockwise holes.
    if (area < 0) {
      exteriors.push({ ring: ring.reverse(), holes: [], area: Math.abs(area) });
    } else {
      holes.push({ ring: ring.reverse(), area: Math.abs(area) });
    }
  });

  if (exteriors.length === 0) {
    throw new Error('TIGERWEB_GEOMETRY_INVALID: no clockwise exterior ring was returned');
  }

  for (const hole of holes) {
    const containers = exteriors
      .filter((exterior) => pointInRing(hole.ring[0], exterior.ring))
      .sort((left, right) => left.area - right.area);
    const parent = containers[0];
    if (!parent) {
      throw new Error('TIGERWEB_GEOMETRY_INVALID: an interior ring is not contained by an exterior ring');
    }
    // GeoJSON requires exterior rings counter-clockwise and interior rings clockwise.
    parent.holes.push(hole.ring);
  }

  const polygons = exteriors.map((exterior) => [exterior.ring, ...exterior.holes]);
  if (polygons.length === 1) {
    return { type: 'Polygon', coordinates: polygons[0] };
  }
  return { type: 'MultiPolygon', coordinates: polygons };
}

function deriveParentGeoid(geoid: string, definition: LayerDefinition): string | null {
  return definition.parentLength === 0 ? null : geoid.slice(0, definition.parentLength);
}

function makeEnvelope(
  result: TigerwebGeographyResult,
  evidence: EvidenceEnvelope<unknown>['evidence'],
  citations: EvidenceEnvelope<unknown>['citations'],
  input: TigerwebGeographyInput,
  status: 'UNVERIFIED' | 'UNAVAILABLE',
): EvidenceEnvelope<TigerwebGeographyResult> {
  const traceId = randomUUID();
  const generatedAt = new Date().toISOString();
  const outputHash = sha256(result);
  const normalizedInput = {
    geographyType: input.geographyType,
    ...(input.stateFips !== undefined ? { stateFips: input.stateFips } : {}),
    ...(input.countyFips !== undefined ? { countyFips: input.countyFips } : {}),
    ...(input.includeGeometry !== undefined ? { includeGeometry: input.includeGeometry } : {}),
    ...(input.maxFeatures !== undefined ? { maxFeatures: input.maxFeatures } : {}),
  };
  const inputHash = sha256({ sourceId: 'census-tigerweb', input: normalizedInput, queryUrls: result.queryUrls });
  return {
    result,
    traceId,
    hash: outputHash,
    citations,
    evidence,
    provenance: {
      traceId,
      provider: 'census-tigerweb',
      providerVersion: '1',
      generatedAt,
      inputHash,
      outputHash,
      status,
    },
    hashes: { input: inputHash, output: outputHash },
  };
}

function makeUnavailableEnvelope(
  input: TigerwebGeographyInput,
  definition: LayerDefinition,
  where: string,
  queryUrls: readonly string[],
  reason: string,
  priorEvidence: EvidenceEnvelope<unknown>['evidence'] = [],
  priorCitations: EvidenceEnvelope<unknown>['citations'] = [],
): EvidenceEnvelope<TigerwebGeographyResult> {
  const retrievedAt = new Date().toISOString();
  const failureUrl = queryUrls[queryUrls.length - 1]
    ?? 'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/' + definition.service + '/MapServer/' + definition.layerId + '?f=json';
  const result: TigerwebGeographyResult = {
    geographyType: input.geographyType,
    service: definition.service,
    layerId: definition.layerId,
    layerName: definition.layerName,
    serviceVintage: 'Current',
    layerDataVintage: 'NOT_AVAILABLE',
    boundaryContext: VINTAGE_CONTEXT,
    stateFips: input.stateFips ?? null,
    countyFips: input.countyFips ?? null,
    where,
    count: 0,
    geographies: [],
    queryUrls,
    unavailable: [{ reason }],
  };
  const evidence = [
    ...priorEvidence,
    {
      sourceId: 'census-tigerweb',
      authority: 'CENSUS' as const,
      retrievedAt,
      sha256: sha256({ sourceId: 'census-tigerweb', failureUrl, reason }),
      mediaType: 'application/json',
    },
  ];
  const citations = [
    ...priorCitations,
    { url: failureUrl, title: 'Census TIGERweb geography query (attempted)', retrievedAt },
  ];
  return makeEnvelope(result, evidence, citations, input, 'UNAVAILABLE');
}

function validateInput(input: TigerwebGeographyInput): { definition: LayerDefinition; input: TigerwebGeographyInput; where: string; maxFeatures: number; includeGeometry: boolean } {
  if (!input || typeof input !== 'object' || !TIGERWEB_GEOGRAPHY_TYPES.includes(input.geographyType)) {
    throw new Error('TIGERWEB_GEOGRAPHY_TYPE_INVALID');
  }
  const definition = LAYERS[input.geographyType];
  const stateFips = input.stateFips === undefined ? undefined : normalizeStateFips(input.stateFips);
  if (input.stateFips !== undefined && !stateFips) throw new Error('TIGERWEB_STATE_FIPS_INVALID');
  const countyFips = input.countyFips === undefined ? undefined : normalizeCountyFips(input.countyFips);
  if (input.countyFips !== undefined && !countyFips) throw new Error('TIGERWEB_COUNTY_FIPS_INVALID');
  if (definition.requiresState && !stateFips) throw new Error('TIGERWEB_STATE_FIPS_REQUIRED');
  if (definition.requiresCounty && !countyFips) throw new Error('TIGERWEB_COUNTY_FIPS_REQUIRED');
  if (countyFips && !stateFips) throw new Error('TIGERWEB_STATE_FIPS_REQUIRED');
  if (countyFips && !definition.countyFilter) {
    throw new Error('TIGERWEB_COUNTY_FILTER_UNSUPPORTED_FOR_GEOGRAPHY');
  }
  const maxFeatures = input.maxFeatures ?? DEFAULT_FEATURES;
  if (!Number.isInteger(maxFeatures) || maxFeatures < 1 || maxFeatures > MAX_FEATURES) {
    throw new Error('TIGERWEB_MAX_FEATURES_INVALID');
  }
  if (input.includeGeometry !== undefined && typeof input.includeGeometry !== 'boolean') {
    throw new Error('TIGERWEB_INCLUDE_GEOMETRY_INVALID');
  }
  const normalizedInput: TigerwebGeographyInput = {
    ...input,
    ...(stateFips ? { stateFips } : {}),
    ...(countyFips ? { countyFips } : {}),
  };
  return {
    definition,
    input: normalizedInput,
    where: resolveWhere(normalizedInput, definition),
    maxFeatures,
    includeGeometry: input.includeGeometry !== false,
  };
}

export class TigerwebGeographyAdapter {
  readonly sourceId = 'census-tigerweb';
  readonly endpoint = 'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb';

  async queryGeographies(
    input: TigerwebGeographyInput,
    options: TigerwebGeographyAdapterOptions = {},
  ): Promise<EvidenceEnvelope<TigerwebGeographyResult>> {
    const validated = validateInput(input);
    const { definition, input: normalizedInput, where, maxFeatures, includeGeometry } = validated;
    const queryUrls: string[] = [];
    const evidence: Array<EvidenceEnvelope<unknown>['evidence'][number]> = [];
    const citations: Array<EvidenceEnvelope<unknown>['citations'][number]> = [];

    const addEnvelope = (envelope: EvidenceEnvelope<unknown>) => {
      evidence.push(...envelope.evidence);
      citations.push(...envelope.citations);
    };

    try {
      const metadataUrl = new URL(
        this.endpoint + '/' + definition.service + '/MapServer/' + definition.layerId,
      );
      metadataUrl.searchParams.set('f', 'json');
      queryUrls.push(metadataUrl.toString());
      const metadataEnvelope = await queryGovernmentJson<unknown>(this.sourceId, metadataUrl.toString(), options);
      addEnvelope(metadataEnvelope);
      const metadata = parseLayerMetadata(metadataEnvelope.result, definition);

      const outFields = '*';
      const idsUrl = new URL(
        this.endpoint + '/' + definition.service + '/MapServer/' + definition.layerId + '/query',
      );
      idsUrl.searchParams.set('where', where);
      idsUrl.searchParams.set('returnIdsOnly', 'true');
      idsUrl.searchParams.set('returnGeometry', 'false');
      idsUrl.searchParams.set('f', 'json');
      queryUrls.push(idsUrl.toString());
      const idsEnvelope = await queryGovernmentJson<unknown>(this.sourceId, idsUrl.toString(), options);
      addEnvelope(idsEnvelope);
      const idsError = isErrorPayload(idsEnvelope.result);
      if (idsError) throw new Error(idsError);
      const idPayload = asRecord(idsEnvelope.result);
      if (idPayload?.exceededTransferLimit === true) {
        throw new Error('TIGERWEB_OBJECT_ID_TRANSFER_LIMIT: object ID response was truncated');
      }
      const objectIds = idPayload?.objectIds;
      if (!Array.isArray(objectIds) || !objectIds.every((id) => typeof id === 'number' && Number.isInteger(id))) {
        throw new Error('TIGERWEB_OBJECT_IDS_INVALID: query did not return an integer objectIds array');
      }
      if (objectIds.length > maxFeatures) {
        throw new Error('TIGERWEB_MAX_FEATURES_EXCEEDED: ' + objectIds.length + ' exceeds ' + maxFeatures);
      }

      const batchLimit = Math.min(MAX_BATCH_SIZE, metadata.maxRecordCount);
      const features: ArcGisFeature[] = [];
      const seenObjectIds = new Set<number>();
      const fetchBatch = async (ids: readonly number[]): Promise<void> => {
        const featureUrl = new URL(
          this.endpoint + '/' + definition.service + '/MapServer/' + definition.layerId + '/query',
        );
        featureUrl.searchParams.set('objectIds', ids.join(','));
        featureUrl.searchParams.set('outFields', outFields);
        featureUrl.searchParams.set('returnGeometry', String(includeGeometry));
        if (includeGeometry) featureUrl.searchParams.set('outSR', '4326');
        featureUrl.searchParams.set('f', 'json');
        queryUrls.push(featureUrl.toString());
        const pageEnvelope = await queryGovernmentJson<unknown>(this.sourceId, featureUrl.toString(), options);
        addEnvelope(pageEnvelope);
        const pageError = isErrorPayload(pageEnvelope.result);
        if (pageError) throw new Error(pageError);
        const page = asRecord(pageEnvelope.result);
        if (!Array.isArray(page?.features)) {
          throw new Error('TIGERWEB_FEATURE_PAGE_INVALID: features array is missing');
        }
        if (page.exceededTransferLimit === true) {
          if (ids.length <= 1) throw new Error('TIGERWEB_TRANSFER_LIMIT_UNRESOLVED: one feature exceeds the service response limit');
          const midpoint = Math.ceil(ids.length / 2);
          await fetchBatch(ids.slice(0, midpoint));
          await fetchBatch(ids.slice(midpoint));
          return;
        }
        const requestedIds = new Set(ids);
        const pageFeatures = page.features.map((feature) => {
          const item = asRecord(feature);
          const attributes = asRecord(item?.attributes);
          if (!attributes) throw new Error('TIGERWEB_FEATURE_ATTRIBUTES_INVALID');
          const oid = getAttribute(attributes, metadata.objectIdField);
          if (typeof oid !== 'number' || !Number.isInteger(oid)) {
            throw new Error('TIGERWEB_FEATURE_OBJECT_ID_INVALID');
          }
          if (!requestedIds.has(oid)) throw new Error('TIGERWEB_FEATURE_OBJECT_ID_UNEXPECTED');
          if (seenObjectIds.has(oid)) throw new Error('TIGERWEB_FEATURE_OBJECT_ID_DUPLICATE');
          seenObjectIds.add(oid);
          return { attributes, geometry: item?.geometry } satisfies ArcGisFeature;
        });
        if (pageFeatures.length !== ids.length) {
          throw new Error('TIGERWEB_FEATURE_COUNT_MISMATCH: feature count does not match requested object IDs');
        }
        for (const feature of pageFeatures) features.push(feature);
      };

      for (let index = 0; index < objectIds.length; index += batchLimit) {
        const ids = objectIds.slice(index, index + batchLimit) as number[];
        await fetchBatch(ids);
      }
      if (features.length !== objectIds.length || seenObjectIds.size !== objectIds.length) {
        throw new Error('TIGERWEB_FEATURE_COUNT_MISMATCH: one or more requested object IDs are missing');
      }

      const geographies = features.map((feature): TigerwebGeography => {
        const geoidValue = getAttribute(feature.attributes, 'GEOID');
        const nameValue = getAttribute(feature.attributes, 'NAME');
        if (typeof geoidValue !== 'string' || geoidValue.length !== definition.geoidLength || !/^\d+$/.test(geoidValue)) {
          throw new Error('TIGERWEB_GEOID_INVALID: geography identifier does not match expected length ' + definition.geoidLength);
        }
        if (normalizedInput.stateFips && !geoidValue.startsWith(normalizedInput.stateFips)) {
          throw new Error('TIGERWEB_GEOID_STATE_MISMATCH: GEOID is outside requested state');
        }
        if (normalizedInput.countyFips && (definition.parentLength >= 5 || normalizedInput.geographyType === 'county')
          && !geoidValue.startsWith(normalizedInput.stateFips + normalizedInput.countyFips)) {
          throw new Error('TIGERWEB_GEOID_COUNTY_MISMATCH: GEOID is outside requested county');
        }
        if (typeof nameValue !== 'string' || !nameValue.trim()) {
          throw new Error('TIGERWEB_FEATURE_NAME_INVALID');
        }
        const geometry = includeGeometry ? arcGisPolygonToGeoJson(feature.geometry) : undefined;
        return {
          geoid: geoidValue,
          name: nameValue,
          geographyType: normalizedInput.geographyType,
          parentGeoid: deriveParentGeoid(geoidValue, definition),
          attributes: feature.attributes,
          ...(geometry ? { geometry } : {}),
        };
      });

      const result: TigerwebGeographyResult = {
        geographyType: normalizedInput.geographyType,
        service: definition.service,
        layerId: definition.layerId,
        layerName: definition.layerName,
        serviceVintage: 'Current',
        layerDataVintage: metadata.layerDataVintage,
        boundaryContext: VINTAGE_CONTEXT,
        stateFips: normalizedInput.stateFips ?? null,
        countyFips: normalizedInput.countyFips ?? null,
        where,
        count: geographies.length,
        geographies,
        queryUrls,
        unavailable: [],
      };
      return makeEnvelope(result, evidence, citations, normalizedInput, 'UNVERIFIED');
    } catch (error) {
      const reason = error instanceof Error ? error.message : String(error);
      return makeUnavailableEnvelope(normalizedInput, definition, where, queryUrls, reason, evidence, citations);
    }
  }
}
