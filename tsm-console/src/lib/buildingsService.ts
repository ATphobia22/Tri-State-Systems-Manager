/**
 * Community building footprint service.
 * No private residence fallback geometry is embedded in the application.
 */

import {
  attachStateWordToFeatureProperties,
  STATE_WORD_DEFAULT,
  StateWordDecoder,
} from '../geospatial/state-word';

export type BBox = [number, number, number, number];

export interface GeoJSONFeature {
  type: 'Feature';
  geometry: {
    type: string;
    coordinates: unknown;
  };
  properties: Record<string, unknown> & {
    height?: number;
    height_m?: number;
  };
}

export interface GeoJSONFeatureCollection {
  type: 'FeatureCollection';
  features: GeoJSONFeature[];
}

const EMPTY_FC: GeoJSONFeatureCollection = { type: 'FeatureCollection', features: [] };

export function normalizeBuildingHeight(props: Record<string, unknown>): number | null {
  const provenance = String(props.heightProvenance ?? props.lidarHeightProvenance ?? '').toUpperCase();
  if (provenance !== 'OBSERVED' && provenance !== 'DERIVED') return null;
  const status = props.lidarHeightStatus ?? props.heightStatus;
  if (status !== undefined && String(status).toUpperCase() !== 'OK') return null;
  for (const candidate of [props.lidarHeightM, props.height_m, props.heightM]) {
    if (typeof candidate === 'number' && Number.isFinite(candidate) && candidate > 0) {
      return candidate;
    }
  }
  // Generic "height", floor-count heuristics, and fixed extrusion defaults are
  // not source-derived height evidence and must never become height_m.
  return null;
}

function enrichHeights(fc: GeoJSONFeatureCollection): GeoJSONFeatureCollection {
  return {
    ...fc,
    features: fc.features.map((f) => {
      const properties = { ...f.properties };
      const height = normalizeBuildingHeight(properties);
      if (height === null) delete properties.height_m;
      else properties.height_m = height;
      return {
        ...f,
        properties: attachStateWordToFeatureProperties(properties, STATE_WORD_DEFAULT),
      };
    }),
  };
}

async function fetchPublishedIgIoBuildings(bbox: BBox): Promise<GeoJSONFeatureCollection> {
  const res = await fetch('/data/posey-buildings-igio-enriched.geojson');
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const raw = (await res.json()) as {
    type: string;
    features: Array<{ geometry: GeoJSONFeature['geometry']; properties?: Record<string, unknown> }>;
  };
  if (raw.type !== 'FeatureCollection' || !Array.isArray(raw.features)) {
    throw new Error('BUILDING_SOURCE_INVALID_FEATURE_COLLECTION');
  }

  const [xmin, ymin, xmax, ymax] = bbox;
  const features = raw.features
    .filter((feature) => {
      const rawCoords: unknown = feature.geometry?.coordinates;
      const coordinates: unknown[] = Array.isArray(rawCoords) ? (rawCoords as unknown[]).flat(2) : [];
      const xs = coordinates.filter((v): v is number => typeof v === 'number').filter((_: unknown, i: number) => i % 2 === 0);
      const ys = coordinates.filter((v): v is number => typeof v === 'number').filter((_: unknown, i: number) => i % 2 === 1);
      if (!xs.length || !ys.length) return false;
      return (
        Math.max(...xs) >= xmin &&
        Math.min(...xs) <= xmax &&
        Math.max(...ys) >= ymin &&
        Math.min(...ys) <= ymax
      );
    })
    .map((feature) => ({
      type: 'Feature' as const,
      geometry: feature.geometry,
      properties: {
        id: String(feature.properties?.igioObjectId ?? ''),
        source: 'Indiana GIO Building Footprints 2016-2020',
        ...(feature.properties ?? {}),
      },
    }));

  return enrichHeights({ type: 'FeatureCollection', features });
}

export class BuildingsSourceUnavailableError extends Error {
  readonly code = 'BUILDING_SOURCE_UNAVAILABLE';

  constructor(cause: unknown) {
    super('No validated building source is currently available; an empty response is not substituted for a failed source.', { cause });
    this.name = 'BuildingsSourceUnavailableError';
  }
}

export async function fetchBuildings(bbox: BBox): Promise<GeoJSONFeatureCollection> {
  if (bbox.length !== 4 || !bbox.every(Number.isFinite) || bbox[0] >= bbox[2] || bbox[1] >= bbox[3]) {
    throw new RangeError('bbox must be finite [xmin, ymin, xmax, ymax] with positive area');
  }
  let apiError: unknown;
  try {
    const params = new URLSearchParams({
      xmin: String(bbox[0]),
      ymin: String(bbox[1]),
      xmax: String(bbox[2]),
      ymax: String(bbox[3]),
    });
    const res = await fetch(`/api/gis/buildings?${params}`);
    if (!res.ok) throw new Error(`GIS_BUILDINGS_HTTP_${res.status}`);
    const data = (await res.json()) as GeoJSONFeatureCollection;
    if (data?.type !== 'FeatureCollection' || !Array.isArray(data.features)) {
      throw new Error('GIS_BUILDINGS_INVALID_FEATURE_COLLECTION');
    }
    if (data.features.length > 0) return enrichHeights(data);
  } catch (error) {
    apiError = error;
  }
  try {
    // A valid, empty FeatureCollection is a legitimate zero-result query.
    // Network/HTTP/schema failures remain errors if the published fallback fails.
    return await fetchPublishedIgIoBuildings(bbox);
  } catch (fallbackError) {
    throw new BuildingsSourceUnavailableError(new AggregateError(
      [apiError, fallbackError].filter((error) => error !== undefined),
      'GIS and published building sources are unavailable',
    ));
  }
}

export function degradeBuildingStateWord(
  feature: GeoJSONFeature,
  vramUsageRatio: number | null,
  bandwidthMbps: number | null,
): number {
  const current =
    typeof feature.properties.tsmStateWord === 'number'
      ? feature.properties.tsmStateWord
      : StateWordDecoder.encode(STATE_WORD_DEFAULT);
  return StateWordDecoder.evaluateDegradation(current, vramUsageRatio, bandwidthMbps);
}

export { EMPTY_FC, StateWordDecoder, STATE_WORD_DEFAULT };
