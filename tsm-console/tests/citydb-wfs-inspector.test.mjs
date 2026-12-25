import assert from 'node:assert/strict';
import test from 'node:test';

import {
  buildWfs20GetFeatureByGmlIdUrl,
  extractGmlIdFromIntersection,
  fetchCityDBBuildingByGmlId,
  parseCityDBBuildingFeature,
} from '../src/lib/citydb-wfs-inspector.ts';

test('extractGmlIdFromIntersection walks ancestor chain and returns null when absent', () => {
  const hit = {
    object: {
      name: 'roof_mesh',
      userData: {},
      parent: {
        name: 'parent_group',
        userData: { gmlId: 'BLDG_POSEY_1042' },
        parent: null,
      },
    },
  };
  assert.equal(extractGmlIdFromIntersection(hit), 'BLDG_POSEY_1042');
  assert.equal(extractGmlIdFromIntersection({ object: { name: 'plain_mesh', userData: {} } }), null);
  assert.equal(extractGmlIdFromIntersection({ object: { name: 'BLDG_9981', userData: {} } }), 'BLDG_9981');
});

test('buildWfs20GetFeatureByGmlIdUrl builds WFS 2.0.0 URL and rejects unsafe schemes', () => {
  const url = buildWfs20GetFeatureByGmlIdUrl('https://geo.example.gov/wfs', 'BLDG_123', 'bldg:Building');
  assert.match(url, /^https:\/\/geo\.example\.gov\/wfs\?/);
  assert.match(url, /service=WFS/);
  assert.match(url, /version=2\.0\.0/);
  assert.match(url, /request=GetFeature/);
  assert.match(url, /resourceId=BLDG_123/);
  assert.throws(() => buildWfs20GetFeatureByGmlIdUrl('javascript:alert(1)', 'BLDG_123'));
});

test('parseCityDBBuildingFeature enforces UNKNOWN_HEIGHT when measuredHeightFt is missing', () => {
  const unknown = parseCityDBBuildingFeature(
    { id: 'BLDG_7', properties: { county: 'Posey', lod: 'LOD2' } },
    'BLDG_7',
    'https://geo.example.gov/wfs?resourceId=BLDG_7',
  );
  assert.equal(unknown.heightStatus, 'UNKNOWN_HEIGHT');
  assert.equal(unknown.measuredHeightFt, null);

  const measured = parseCityDBBuildingFeature(
    { id: 'BLDG_8', properties: { county: 'Posey', lod: 'lod2', measuredHeightFt: 28.4, groundElevationNavd88Ft: 378.2 } },
    'BLDG_8',
    'https://geo.example.gov/wfs?resourceId=BLDG_8',
  );
  assert.equal(measured.heightStatus, 'MEASURED');
  assert.equal(measured.measuredHeightFt, 28.4);
  assert.equal(measured.lod, 'LOD2');
});

test('fetchCityDBBuildingByGmlId handles missing gmlId, missing endpoint, and valid WFS response', async () => {
  const noId = await fetchCityDBBuildingByGmlId({ endpoint: 'https://geo.example.gov/wfs', gmlId: null });
  assert.equal(noId.status, 'MISSING_GML_ID');

  const noUrl = await fetchCityDBBuildingByGmlId({ endpoint: '', gmlId: 'BLDG_1' });
  assert.equal(noUrl.status, 'WFS_ENDPOINT_NOT_CONFIGURED');

  const ok = await fetchCityDBBuildingByGmlId({
    endpoint: 'https://geo.example.gov/wfs',
    gmlId: 'BLDG_42',
    fetchImpl: async () =>
      new Response(
        JSON.stringify({
          type: 'FeatureCollection',
          features: [
            {
              id: 'BLDG_42',
              properties: { county: 'Posey', lod: 'LOD2', measuredHeightFt: 24.5, roofType: 'gable' },
            },
          ],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
  });
  assert.equal(ok.status, 'OK');
  assert.equal(ok.record?.gmlId, 'BLDG_42');
  assert.equal(ok.record?.heightStatus, 'MEASURED');
  assert.equal(ok.humanAuthorityFinal, true);
});
