import { describe, expect, it } from 'vitest';
import { Wgs84RegionBoundingSphere, wgs84GeodeticToEcef } from '../src/lib/babylon-geospatial';

const poseyRegion = [
  -1.5374391870931268,
  0.6559489171131412,
  -1.53038276429761,
  0.6640544002945509,
  0,
  500,
] as const;

describe('Babylon WGS84 region bounds', () => {
  it('converts WGS84 geodetic coordinates to Earth-centred Earth-fixed metres', () => {
    const point = wgs84GeodeticToEcef(-1.5339, 0.6600, 0);
    expect(point.x).toBeGreaterThan(100_000);
    expect(point.x).toBeLessThan(300_000);
    expect(point.y).toBeLessThan(-4_900_000);
    expect(point.y).toBeGreaterThan(-5_100_000);
    expect(point.z).toBeGreaterThan(3_800_000);
    expect(point.z).toBeLessThan(4_100_000);
  });

  it('builds a conservative ECEF sphere that encloses all region corners and heights', () => {
    const sphere = new Wgs84RegionBoundingSphere(poseyRegion);
    for (const longitude of [poseyRegion[0], poseyRegion[2]]) {
      for (const latitude of [poseyRegion[1], poseyRegion[3]]) {
        for (const height of [poseyRegion[4], poseyRegion[5]]) {
          const point = wgs84GeodeticToEcef(longitude, latitude, height);
          expect(sphere.distanceToPoint(point)).toBe(0);
        }
      }
    }
    expect(sphere.radius).toBeGreaterThan(10_000);
    expect(sphere.radius).toBeLessThan(100_000);
  });

  it('rejects invalid 3D Tiles region dimensions and latitude bounds', () => {
    expect(() => new Wgs84RegionBoundingSphere([0, 0, 0, 0, 0] as never)).toThrow(RangeError);
    expect(() => new Wgs84RegionBoundingSphere([0, -2, 1, 0, 0, 1] as never)).toThrow(RangeError);
  });

  it('rejects a frustum plane that fully excludes the region', () => {
    const sphere = new Wgs84RegionBoundingSphere(poseyRegion);
    expect(sphere.intersectsFrustum([{ normal: { x: 0, y: 0, z: 0 }, d: 0 }])).toBe(true);
    expect(sphere.intersectsFrustum([{
      normal: { x: -1, y: 0, z: 0 },
      d: sphere.center.x - sphere.radius - 1,
    }])).toBe(false);
  });
});
