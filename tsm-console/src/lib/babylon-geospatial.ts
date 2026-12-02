export type CartesianPoint = Readonly<{ x: number; y: number; z: number }>;
export type FrustumPlaneLike = Readonly<{ normal: CartesianPoint; d: number }>;
export type Wgs84Region = readonly [west: number, south: number, east: number, north: number, minimumHeight: number, maximumHeight: number];

const WGS84_SEMI_MAJOR_METERS = 6_378_137;
const WGS84_FLATTENING = 1 / 298.257223563;
const WGS84_ECCENTRICITY_SQUARED = WGS84_FLATTENING * (2 - WGS84_FLATTENING);

export function wgs84GeodeticToEcef(longitudeRadians: number, latitudeRadians: number, heightMeters: number): CartesianPoint {
  if (![longitudeRadians, latitudeRadians, heightMeters].every(Number.isFinite)) {
    throw new RangeError('WGS84 coordinates must be finite numbers');
  }
  if (latitudeRadians < -Math.PI / 2 || latitudeRadians > Math.PI / 2) {
    throw new RangeError('WGS84 latitude must be between -pi/2 and pi/2 radians');
  }
  const sinLatitude = Math.sin(latitudeRadians);
  const cosLatitude = Math.cos(latitudeRadians);
  const sinLongitude = Math.sin(longitudeRadians);
  const cosLongitude = Math.cos(longitudeRadians);
  const primeVerticalRadius = WGS84_SEMI_MAJOR_METERS /
    Math.sqrt(1 - WGS84_ECCENTRICITY_SQUARED * sinLatitude * sinLatitude);
  return {
    x: (primeVerticalRadius + heightMeters) * cosLatitude * cosLongitude,
    y: (primeVerticalRadius + heightMeters) * cosLatitude * sinLongitude,
    z: (primeVerticalRadius * (1 - WGS84_ECCENTRICITY_SQUARED) + heightMeters) * sinLatitude,
  };
}

/**
 * A conservative ECEF sphere for a 3D Tiles region bounding volume.
 * Per the 3D Tiles specification, region bounds are WGS84 geodetic and are
 * not transformed by the tile's local content transform.
 */
export class Wgs84RegionBoundingSphere {
  readonly center: CartesianPoint;
  readonly radius: number;

  constructor(region: Wgs84Region, edgeSamples = 32) {
    if (region.length !== 6 || !region.every(Number.isFinite)) {
      throw new RangeError('3D Tiles region must contain six finite WGS84 values');
    }
    const [west, south, rawEast, north, minimumHeight, maximumHeight] = region;
    const east = rawEast < west ? rawEast + Math.PI * 2 : rawEast;
    if (south < -Math.PI / 2 || north > Math.PI / 2 || south > north ||
      east - west <= 0 || east - west > Math.PI * 2 ||
      minimumHeight > maximumHeight || edgeSamples < 4 || !Number.isInteger(edgeSamples)) {
      throw new RangeError('3D Tiles region bounds are invalid');
    }

    const points: CartesianPoint[] = [];
    const addEdge = (longitude: number, latitude: number): void => {
      points.push(wgs84GeodeticToEcef(longitude, latitude, minimumHeight));
      points.push(wgs84GeodeticToEcef(longitude, latitude, maximumHeight));
    };
    for (let index = 0; index <= edgeSamples; index++) {
      const fraction = index / edgeSamples;
      const longitude = west + (east - west) * fraction;
      const latitude = south + (north - south) * fraction;
      addEdge(longitude, south);
      addEdge(longitude, north);
      addEdge(west, latitude);
      addEdge(east, latitude);
    }

    const minimum = {
      x: Math.min(...points.map((point) => point.x)),
      y: Math.min(...points.map((point) => point.y)),
      z: Math.min(...points.map((point) => point.z)),
    };
    const maximum = {
      x: Math.max(...points.map((point) => point.x)),
      y: Math.max(...points.map((point) => point.y)),
      z: Math.max(...points.map((point) => point.z)),
    };
    this.center = {
      x: (minimum.x + maximum.x) / 2,
      y: (minimum.y + maximum.y) / 2,
      z: (minimum.z + maximum.z) / 2,
    };
    const sampledRadius = Math.max(...points.map((point) => Math.hypot(
      point.x - this.center.x,
      point.y - this.center.y,
      point.z - this.center.z,
    )));
    this.radius = sampledRadius + Math.max(1, sampledRadius * 1e-4);
  }

  distanceToPoint(point: CartesianPoint): number {
    return Math.max(0, Math.hypot(
      point.x - this.center.x,
      point.y - this.center.y,
      point.z - this.center.z,
    ) - this.radius);
  }

  intersectsFrustum(planes: readonly FrustumPlaneLike[]): boolean {
    return planes.every((plane) =>
      plane.normal.x * this.center.x +
      plane.normal.y * this.center.y +
      plane.normal.z * this.center.z +
      plane.d >= -this.radius,
    );
  }
}
