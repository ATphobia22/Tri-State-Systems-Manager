export interface EngineeringCounty {
  readonly name: string;
  readonly state: 'IN' | 'IL' | 'KY';
  readonly geoid: string;
}

/** Exact engineering-eight scope from the committed Census boundary contract. */
export const EIGHT_COUNTY_SCOPE: readonly EngineeringCounty[] = [
  { name: 'Posey County', state: 'IN', geoid: '18129' },
  { name: 'Vanderburgh County', state: 'IN', geoid: '18163' },
  { name: 'Gibson County', state: 'IN', geoid: '18051' },
  { name: 'Warrick County', state: 'IN', geoid: '18173' },
  { name: 'White County', state: 'IL', geoid: '17193' },
  { name: 'Gallatin County', state: 'IL', geoid: '17059' },
  { name: 'Henderson County', state: 'KY', geoid: '21101' },
  { name: 'Union County', state: 'KY', geoid: '21225' },
] as const;

export const TIGERWEB_COUNTY_QUERY =
  'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_ACS2026/MapServer/82/query';

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function validatePosition(value: unknown): [number, number] {
  if (!Array.isArray(value) || value.length < 2
    || typeof value[0] !== 'number' || typeof value[1] !== 'number') {
    throw new Error('TIGERweb polygon ring contains an invalid coordinate position');
  }
  const longitude = value[0];
  const latitude = value[1];
  if (!Number.isFinite(longitude) || !Number.isFinite(latitude)
    || longitude < -180 || longitude > 180 || latitude < -90 || latitude > 90) {
    throw new Error('TIGERweb county geometry contains coordinates outside valid WGS84 longitude/latitude bounds');
  }
  return [longitude, latitude];
}

function validateLinearRing(value: unknown): void {
  if (!Array.isArray(value) || value.length < 4) {
    throw new Error('TIGERweb polygon rings must contain at least four positions');
  }
  const positions = value.map(validatePosition);
  const first = positions[0]!;
  const last = positions[positions.length - 1]!;
  if (first[0] !== last[0] || first[1] !== last[1]) {
    throw new Error('TIGERweb polygon ring is not closed');
  }
}

function validatePolygonCoordinates(coordinates: unknown, multiPolygon: boolean): void {
  const polygons = multiPolygon ? coordinates : [coordinates];
  if (!Array.isArray(polygons) || polygons.length === 0) {
    throw new Error('TIGERweb county geometry contains no polygons');
  }
  for (const polygon of polygons) {
    if (!Array.isArray(polygon) || polygon.length === 0) {
      throw new Error('TIGERweb polygon contains no linear rings');
    }
    for (const ring of polygon) validateLinearRing(ring);
  }
}

/** Accept one county feature only when its GEOID and WGS84 geometry validate. */
export function validateCountyBoundaryFeature(payload: unknown, expectedGeoid: string): Record<string, unknown> {
  if (!/^[0-9]{5}$/.test(expectedGeoid)) throw new Error('Expected county GEOID must contain exactly five digits');
  if (!isRecord(payload) || payload.type !== 'FeatureCollection' || !Array.isArray(payload.features)) {
    throw new Error('TIGERweb did not return a GeoJSON FeatureCollection');
  }
  if (payload.features.length !== 1) throw new Error('TIGERweb county query must return exactly one feature');
  const feature = payload.features[0];
  if (!isRecord(feature) || feature.type !== 'Feature' || !isRecord(feature.properties)) {
    throw new Error('TIGERweb county response contains an invalid feature');
  }
  const actualGeoid = String(feature.properties.GEOID ?? '');
  if (actualGeoid !== expectedGeoid) {
    throw new Error('TIGERweb county GEOID mismatch: expected ' + expectedGeoid + ', received ' + actualGeoid);
  }
  if (!isRecord(feature.geometry)
    || !['Polygon', 'MultiPolygon'].includes(String(feature.geometry.type))) {
    throw new Error('TIGERweb county geometry must be Polygon or MultiPolygon');
  }
  validatePolygonCoordinates(feature.geometry.coordinates, feature.geometry.type === 'MultiPolygon');
  return feature;
}


/** Return the exact WGS84 extent enclosing the validated county features. */
export function getCountyBoundaryBounds(features: readonly Record<string, unknown>[]): [[number, number], [number, number]] {
  let west = Number.POSITIVE_INFINITY;
  let south = Number.POSITIVE_INFINITY;
  let east = Number.NEGATIVE_INFINITY;
  let north = Number.NEGATIVE_INFINITY;

  const visit = (value: unknown): void => {
    if (!Array.isArray(value)) return;
    if (value.length >= 2 && typeof value[0] === 'number' && typeof value[1] === 'number') {
      west = Math.min(west, value[0]);
      south = Math.min(south, value[1]);
      east = Math.max(east, value[0]);
      north = Math.max(north, value[1]);
      return;
    }
    for (const child of value) visit(child);
  };

  for (const feature of features) {
    if (isRecord(feature.geometry) && isRecord(feature.geometry)) {
      visit(feature.geometry.coordinates);
    }
  }

  if (![west, south, east, north].every(Number.isFinite) || west >= east || south >= north) {
    throw new Error('Validated county features do not produce a non-empty WGS84 extent');
  }
  return [[west, south], [east, north]];
}
