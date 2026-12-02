import assert from 'node:assert/strict';
import test from 'node:test';
import { Wgs84RegionBoundingSphere, wgs84GeodeticToEcef } from '../src/lib/babylon-geospatial.ts';

const poseyRegion = [
  -1.5374391870931268,
  0.6559489171131412,
  -1.53038276429761,
  0.6640544002945509,
  0,
  500,
] as const;

test('converts WGS84 geodetic coordinates to Earth-centred Earth-fixed metres', () => {
  const point = wgs84GeodeticToEcef(-1.5339, 0.6600, 0);
  assert.ok(point.x > 100_000 && point.x < 300_000);
  assert.ok(point.y < -4_900_000 && point.y > -5_100_000);
  assert.ok(point.z > 3_800_000 && point.z < 4_100_000);
});

test('builds a conservative ECEF sphere that encloses all region corners and heights', () => {
  const sphere = new Wgs84RegionBoundingSphere(poseyRegion);
  for (const longitude of [poseyRegion[0], poseyRegion[2]]) {
    for (const latitude of [poseyRegion[1], poseyRegion[3]]) {
      for (const height of [poseyRegion[4], poseyRegion[5]]) {
        const point = wgs84GeodeticToEcef(longitude, latitude, height);
        assert.ok(sphere.distanceToPoint(point) === 0);
      }
    }
  }
  assert.ok(sphere.radius > 10_000);
  assert.ok(sphere.radius < 100_000);
});

test('rejects invalid 3D Tiles region dimensions and latitude bounds', () => {
  assert.throws(() => new Wgs84RegionBoundingSphere([0, 0, 0, 0, 0] as never), RangeError);
  assert.throws(() => new Wgs84RegionBoundingSphere([0, -2, 1, 0, 0, 1] as never), RangeError);
});

test('sphere frustum test rejects a plane that fully excludes the region', () => {
  const sphere = new Wgs84RegionBoundingSphere(poseyRegion);
  assert.equal(sphere.intersectsFrustum([{ normal: { x: 0, y: 0, z: 0 }, d: 0 }]), true);
  assert.equal(sphere.intersectsFrustum([{
    normal: { x: -1, y: 0, z: 0 },
    d: sphere.center.x - sphere.radius - 1,
  }]), false);
});
