import test from 'node:test';
import assert from 'node:assert/strict';
import { TigerwebGeographyAdapter } from '../../packages/government/src/adapters/TigerwebGeographyAdapter.ts';
import { validateEvidenceEnvelope } from '../../packages/government/src/index.ts';
import { GovernmentSourceCapabilityProvider } from '../../packages/government/src/GovernmentSourceCapabilityProvider.ts';

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'content-type': 'application/json' },
  });
}

const layerMetadata = {
  id: 0,
  name: 'Census Tracts',
  type: 'Feature Layer',
  geometryType: 'esriGeometryPolygon',
  description: 'Census Tracts; January 1, 2026 vintage',
  objectIdField: 'OBJECTID',
  maxRecordCount: 2,
  fields: [
    { name: 'OBJECTID', type: 'esriFieldTypeOID' },
    { name: 'GEOID', type: 'esriFieldTypeString', length: 11 },
    { name: 'NAME', type: 'esriFieldTypeString', length: 100 },
    { name: 'STATE', type: 'esriFieldTypeString', length: 2 },
    { name: 'COUNTY', type: 'esriFieldTypeString', length: 3 },
    { name: 'TRACT', type: 'esriFieldTypeString', length: 6 },
  ],
};

function polygon(offset: number) {
  return {
    rings: [[
      [-87.9 + offset, 37.8],
      [-87.9 + offset, 37.9],
      [-87.8 + offset, 37.9],
      [-87.8 + offset, 37.8],
      [-87.9 + offset, 37.8],
    ]],
    spatialReference: { wkid: 4326 },
  };
}

function tractFeature(objectId: number, suffix: string, offset: number) {
  const geoid = '18129' + suffix;
  return {
    attributes: {
      OBJECTID: objectId,
      GEOID: geoid,
      NAME: 'Census Tract ' + suffix,
      STATE: '18',
      COUNTY: '129',
      TRACT: suffix,
    },
    geometry: polygon(offset),
  };
}

test('TIGERweb hierarchy query resolves all tract features by object IDs in bounded chunks', async () => {
  const requests: URL[] = [];
  const fetcher = (async (input: unknown) => {
    const url = new URL(String(input));
    requests.push(url);
    if (url.pathname.endsWith('/MapServer/0')) return jsonResponse(layerMetadata);
    if (url.pathname.endsWith('/MapServer/0/query') && url.searchParams.get('returnIdsOnly') === 'true') {
      return jsonResponse({ objectIdFieldName: 'OBJECTID', objectIds: [101, 102, 103] });
    }
    if (url.pathname.endsWith('/MapServer/0/query')) {
      const ids = (url.searchParams.get('objectIds') ?? '').split(',').map(Number);
      const byId = new Map([
        [101, tractFeature(101, '000100', 0)],
        [102, tractFeature(102, '000200', 0.2)],
        [103, tractFeature(103, '000300', 0.4)],
      ]);
      return jsonResponse({ features: ids.map((id) => byId.get(id)).filter(Boolean), exceededTransferLimit: false });
    }
    return jsonResponse({ error: { code: 404, message: 'Unknown test endpoint' } });
  }) as typeof fetch;

  const result = await new TigerwebGeographyAdapter().queryGeographies(
    { geographyType: 'tract', stateFips: '18', countyFips: '129', includeGeometry: true },
    { fetcher },
  );

  assert.equal(result.provenance.status, 'UNVERIFIED');
  assert.equal(result.result.geographyType, 'tract');
  assert.equal(result.result.serviceVintage, 'Current');
  assert.equal(result.result.layerDataVintage, 'January 1, 2026');
  assert.equal(result.result.geographies.length, 3);
  assert.deepEqual(result.result.geographies.map((item) => item.geoid), [
    '18129000100',
    '18129000200',
    '18129000300',
  ]);
  assert.ok(result.result.geographies.every((item) => item.parentGeoid === '18129'));
  assert.ok(result.result.geographies.every((item) => item.geometry?.type === 'Polygon'));
  assert.equal(result.result.geographies[0].geometry?.coordinates.length, 1);
  assert.equal(result.result.geographies[0].geometry?.coordinates[0].length, 5);
  assert.deepEqual(validateEvidenceEnvelope(result), []);
  assert.equal(requests.length, 4);
  const idRequest = requests.find((url) => url.searchParams.get('returnIdsOnly') === 'true');
  assert.ok(idRequest);
  assert.equal(idRequest.searchParams.get('where'), "STATE = '18' AND COUNTY = '129'");
  const featureRequests = requests.filter((url) => url.searchParams.has('objectIds'));
  assert.equal(featureRequests.length, 2);
  assert.equal(featureRequests[0].searchParams.get('objectIds'), '101,102');
  assert.equal(featureRequests[1].searchParams.get('objectIds'), '103');
  assert.equal(featureRequests[0].searchParams.get('outSR'), '4326');
  assert.equal(featureRequests[0].searchParams.get('returnGeometry'), 'true');
});

test('TIGERweb geography query resolves service layers for state, county, county subdivision, place, block group, and block', async () => {
  const cases = [
    { geographyType: 'state', service: 'State_County', layerId: 0, stateFips: '18', countyFips: undefined },
    { geographyType: 'county', service: 'State_County', layerId: 1, stateFips: '18', countyFips: '129' },
    { geographyType: 'countySubdivision', service: 'Places_CouSub_ConCity_SubMCD', layerId: 1, stateFips: '18', countyFips: '129' },
    { geographyType: 'place', service: 'Places_CouSub_ConCity_SubMCD', layerId: 4, stateFips: '18', countyFips: undefined },
    { geographyType: 'blockGroup', service: 'Tracts_Blocks', layerId: 1, stateFips: '18', countyFips: '129' },
    { geographyType: 'block', service: 'Tracts_Blocks', layerId: 2, stateFips: '18', countyFips: '129' },
  ] as const;

  for (const item of cases) {
    let metadataUrl = '';
    const fetcher = (async (input: unknown) => {
      const url = new URL(String(input));
      if (/\/MapServer\/\d+$/.test(url.pathname)) {
        metadataUrl = url.toString();
        const name = item.geographyType === 'state' ? 'States'
          : item.geographyType === 'county' ? 'Counties'
          : item.geographyType === 'countySubdivision' ? 'County Subdivisions'
          : item.geographyType === 'place' ? 'Incorporated Places'
          : item.geographyType === 'blockGroup' ? 'Census Block Groups' : '2020 Census Blocks';
        return jsonResponse({ ...layerMetadata, id: item.layerId, name, fields: layerMetadata.fields });
      }
      if (url.searchParams.get('returnIdsOnly') === 'true') return jsonResponse({ objectIdFieldName: 'OBJECTID', objectIds: [] });
      return jsonResponse({ features: [], exceededTransferLimit: false });
    }) as typeof fetch;

    const result = await new TigerwebGeographyAdapter().queryGeographies(
      { geographyType: item.geographyType, stateFips: item.stateFips, countyFips: item.countyFips, includeGeometry: true },
      { fetcher },
    );
    assert.equal(result.provenance.status, 'UNVERIFIED');
    assert.match(metadataUrl, new RegExp('/' + item.service + '/MapServer/' + item.layerId + '\\?f=json$'));
  }
});

test('TIGERweb query validates geographic scope and limits before any network request', async () => {
  let called = false;
  const never: typeof fetch = (async () => {
    called = true;
    return jsonResponse({});
  }) as typeof fetch;
  const adapter = new TigerwebGeographyAdapter();

  await assert.rejects(() => adapter.queryGeographies({ geographyType: 'unknown' as never }, { fetcher: never }), /TIGERWEB_GEOGRAPHY_TYPE_INVALID/);
  await assert.rejects(() => adapter.queryGeographies({ geographyType: 'tract', stateFips: 'XX', countyFips: '129' }, { fetcher: never }), /TIGERWEB_STATE_FIPS_INVALID/);
  await assert.rejects(() => adapter.queryGeographies({ geographyType: 'tract', stateFips: '18' }, { fetcher: never }), /TIGERWEB_COUNTY_FIPS_REQUIRED/);
  await assert.rejects(() => adapter.queryGeographies({ geographyType: 'block', stateFips: '18', countyFips: '1;DROP' }, { fetcher: never }), /TIGERWEB_COUNTY_FIPS_INVALID/);
  await assert.rejects(() => adapter.queryGeographies({ geographyType: 'county', stateFips: '18', maxFeatures: 20001 }, { fetcher: never }), /TIGERWEB_MAX_FEATURES_INVALID/);
  assert.equal(called, false);
});

test('TIGERweb query fails closed on ArcGIS errors, missing IDs, and incomplete feature pages', async () => {
  const adapter = new TigerwebGeographyAdapter();
  const metadataFetcher = async () => jsonResponse(layerMetadata);
  const arcgisError = await adapter.queryGeographies(
    { geographyType: 'tract', stateFips: '18', countyFips: '129' },
    { fetcher: (async (input: unknown) => {
      const url = new URL(String(input));
      if (url.pathname.endsWith('/MapServer/0')) return metadataFetcher();
      return jsonResponse({ error: { code: 400, message: 'Invalid where clause' } });
    }) as typeof fetch },
  );
  assert.equal(arcgisError.provenance.status, 'UNAVAILABLE');
  assert.equal(arcgisError.result.geographies.length, 0);
  assert.ok(arcgisError.result.unavailable[0].reason.includes('400'));

  const incomplete = await adapter.queryGeographies(
    { geographyType: 'tract', stateFips: '18', countyFips: '129' },
    { fetcher: (async (input: unknown) => {
      const url = new URL(String(input));
      if (url.pathname.endsWith('/MapServer/0')) return metadataFetcher();
      if (url.searchParams.get('returnIdsOnly') === 'true') return jsonResponse({ objectIds: [101, 102] });
      return jsonResponse({ features: [tractFeature(101, '000100', 0)], exceededTransferLimit: false });
    }) as typeof fetch },
  );
  assert.equal(incomplete.provenance.status, 'UNAVAILABLE');
  assert.equal(incomplete.result.geographies.length, 0);
  assert.ok(incomplete.result.unavailable[0].reason.includes('feature count'));
});

test('TIGERweb geometry validation rejects coordinates outside WGS84 longitude and latitude ranges', async () => {
  const adapter = new TigerwebGeographyAdapter();
  const result = await adapter.queryGeographies(
    { geographyType: 'tract', stateFips: '18', countyFips: '129' },
    { fetcher: (async (input: unknown) => {
      const url = new URL(String(input));
      if (url.pathname.endsWith('/MapServer/0')) return jsonResponse(layerMetadata);
      if (url.searchParams.get('returnIdsOnly') === 'true') return jsonResponse({ objectIds: [101] });
      return jsonResponse({
        features: [{
          ...tractFeature(101, '000100', 0),
          geometry: { rings: [[[250, 37], [251, 37], [251, 38], [250, 37]]], spatialReference: { wkid: 4326 } },
        }],
        exceededTransferLimit: false,
      });
    }) as typeof fetch },
  );
  assert.equal(result.provenance.status, 'UNAVAILABLE');
  assert.equal(result.result.geographies.length, 0);
  assert.ok(result.result.unavailable[0].reason.includes('WGS84'));
});

test('government source capability advertises TIGERweb geography querying and rejects unknown geography types', async () => {
  const provider = new GovernmentSourceCapabilityProvider();
  const supported = await provider.supports('source.lookup', {
    sourceId: 'census.tiger',
    action: 'geography',
    geographyType: 'tract',
    stateFips: '18',
    countyFips: '129',
    includeGeometry: true,
  });
  assert.equal(supported.supported, true);

  const unsupported = await provider.supports('source.lookup', {
    sourceId: 'census.tiger',
    action: 'geography',
    geographyType: 'postalTownship',
    stateFips: '18',
  });
  assert.equal(unsupported.supported, false);
  assert.equal(unsupported.reason, 'TIGERWEB_GEOGRAPHY_TYPE_INVALID');
});

test('TIGERweb query rejects a truncated object-ID response rather than returning partial geography', async () => {
  const adapter = new TigerwebGeographyAdapter();
  const result = await adapter.queryGeographies(
    { geographyType: 'tract', stateFips: '18', countyFips: '129' },
    { fetcher: (async (input: unknown) => {
      const url = new URL(String(input));
      if (url.pathname.endsWith('/MapServer/0')) return jsonResponse(layerMetadata);
      return jsonResponse({ objectIdFieldName: 'OBJECTID', objectIds: [101], exceededTransferLimit: true });
    }) as typeof fetch },
  );
  assert.equal(result.provenance.status, 'UNAVAILABLE');
  assert.deepEqual(result.result.geographies, []);
  assert.ok(result.result.unavailable[0].reason.includes('object ID response was truncated'));
});


test('TIGERweb ArcGIS rings preserve multipart exteriors and interior holes as GeoJSON MultiPolygon', async () => {
  const adapter = new TigerwebGeographyAdapter();
  const result = await adapter.queryGeographies(
    { geographyType: 'tract', stateFips: '18', countyFips: '129' },
    { fetcher: (async (input: unknown) => {
      const url = new URL(String(input));
      if (url.pathname.endsWith('/MapServer/0')) return jsonResponse(layerMetadata);
      if (url.searchParams.get('returnIdsOnly') === 'true') {
        return jsonResponse({ objectIdFieldName: 'OBJECTID', objectIds: [101] });
      }
      return jsonResponse({
        features: [{
          attributes: {
            OBJECTID: 101,
            GEOID: '18129000100',
            NAME: 'Census Tract 000100',
            STATE: '18',
            COUNTY: '129',
            TRACT: '000100',
          },
          geometry: {
            rings: [
              [[-88, 37], [-88, 38], [-87, 38], [-87, 37], [-88, 37]],
              [[-87.8, 37.2], [-87.2, 37.2], [-87.2, 37.8], [-87.8, 37.8], [-87.8, 37.2]],
              [[-86, 37], [-86, 38], [-85, 38], [-85, 37], [-86, 37]],
            ],
            spatialReference: { wkid: 4326 },
          },
        }],
        exceededTransferLimit: false,
      });
    }) as typeof fetch },
  );

  assert.equal(result.provenance.status, 'UNVERIFIED');
  assert.equal(result.result.geographies.length, 1);
  const geometry = result.result.geographies[0].geometry;
  assert.ok(geometry);
  if (geometry.type !== 'MultiPolygon') {
    throw new Error('Expected multipart boundary geometry to be encoded as MultiPolygon');
  }
  assert.equal(geometry.coordinates.length, 2);
  assert.equal(geometry.coordinates[0].length, 2);
  assert.equal(geometry.coordinates[1].length, 1);
  assert.deepEqual(validateEvidenceEnvelope(result), []);
});


test('government source capability executes the TIGERweb geography adapter before any live request for invalid scope', async () => {
  const provider = new GovernmentSourceCapabilityProvider();
  const result = await provider.execute({
    capability: 'source.lookup',
    input: {
      sourceId: 'census.tiger',
      action: 'geography',
      geographyType: 'tract',
      stateFips: 'XX',
      countyFips: '129',
    },
    context: {
      requestId: 'tigerweb-invalid-scope-test',
      permissions: { allow: ['tsm:government-data'] },
    },
  });

  assert.equal(result.success, false);
  if (result.success) throw new Error('Invalid TIGERweb scope must not execute');
  assert.equal(result.error.code, 'INVALID_INPUT');
  assert.equal(result.error.message, 'TIGERWEB_STATE_FIPS_INVALID');
});


test('TIGERweb records service Current context separately from the layer-declared geography vintage', async () => {
  const result = await new TigerwebGeographyAdapter().queryGeographies(
    { geographyType: 'county', stateFips: '18', includeGeometry: false },
    { fetcher: (async (input: unknown) => {
      const url = new URL(String(input));
      if (url.pathname.endsWith('/MapServer/1')) {
        return jsonResponse({
          ...layerMetadata,
          id: 1,
          name: 'Counties',
          description: 'Counties (or statistically equivalent entities); January 1, 2026 vintage',
        });
      }
      if (url.searchParams.get('returnIdsOnly') === 'true') {
        return jsonResponse({ objectIdFieldName: 'OBJECTID', objectIds: [] });
      }
      return jsonResponse({ features: [], exceededTransferLimit: false });
    }) as typeof fetch },
  );

  assert.equal(result.result.serviceVintage, 'Current');
  assert.equal(result.result.layerDataVintage, 'January 1, 2026');
  assert.match(result.result.boundaryContext, /2027 Boundary and Annexation Survey/);
});
