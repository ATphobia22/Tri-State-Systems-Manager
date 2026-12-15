import test from 'node:test';
import assert from 'node:assert/strict';
import {
  parseUsgsInstantaneousValues,
  parseUsgsLatestContinuous,
  fetchUsgsInstantaneousValues,
} from './usgs-nwis.mjs';

test('parses legacy USGS 00065 and 00060 values with source timestamps and units', () => {
  const payload = { value: { timeSeries: [
    { sourceInfo: { siteCode: [{ value: '03378500' }] }, variable: { variableCode: [{ value: '00065' }], unit: { unitCode: 'ft' } }, values: [{ value: [{ value: '8.23', dateTime: '2026-09-07T12:00:00Z', qualifiers: ['P'] }] }] },
    { sourceInfo: { siteCode: [{ value: '03378500' }] }, variable: { variableCode: [{ value: '00060' }], unit: { unitCode: 'ft3/s' } }, values: [{ value: [{ value: '1000', dateTime: '2026-09-07T12:00:00Z', qualifiers: [] }] }] },
  ] } };
  const records = parseUsgsInstantaneousValues(payload, '2026-09-07T12:01:00Z');
  assert.equal(records.length, 2);
  assert.equal(records[0].sourceId, 'USGS-NWIS-03378500-00065');
  assert.equal(records[0].unit, 'ft');
  assert.equal(records[0].observedAt, '2026-09-07T12:00:00Z');
  assert.equal(records[1].unit, 'ft3/s');
});

test('rejects unitless legacy USGS values', () => {
  assert.throws(() => parseUsgsInstantaneousValues({
    value: { timeSeries: [{ variable: { variableCode: [{ value: '00065' }] }, values: [{ value: [{ value: '8.2', dateTime: '2026-09-07T12:00:00Z' }] }] }] },
  }, '2026-09-07T12:01:00Z'), /unit/i);
});

function modernFeature({
  id = 'observation-1',
  station = '03378500',
  parameter = '00065',
  value = '8.23',
  unit = 'ft',
  time = '2026-11-30T17:00:00Z',
  approvals = ['Approved'],
  qualifier = null,
} = {}) {
  return {
    type: 'Feature',
    id,
    properties: {
      monitoring_location_id: `USGS-${station}`,
      parameter_code: parameter,
      value,
      unit_of_measure: unit,
      time,
      approvals_status: approvals,
      qualifier,
      vertical_datum_name: 'GAGE DATUM',
      last_modified: '2026-11-30T17:01:00Z',
    },
    geometry: { type: 'Point', coordinates: [-87.9, 37.9] },
  };
}

test('modern API normalizes explicit offset timestamps to canonical UTC instants', () => {
  const records = parseUsgsLatestContinuous({
    features: [modernFeature({ time: '2026-11-30T12:00:00-05:00' })],
  }, '2026-11-30T17:02:00Z');
  assert.equal(records[0].observedAt, '2026-11-30T17:00:00.000Z');
});

test('modern API rejects observation timestamps without an explicit timezone', () => {
  assert.throws(() => parseUsgsLatestContinuous({
    features: [modernFeature({ time: '2026-11-30T12:00:00' })],
  }, '2026-11-30T17:02:00Z'), /explicit timezone/);
});

test('modern API uses plural approvals_status and keeps unapproved data provisional', () => {
  const retrievedAt = '2026-11-30T17:02:00Z';
  const records = parseUsgsLatestContinuous({
    features: [
      modernFeature({ id: 'approved', approvals: ['Approved'] }),
      modernFeature({ id: 'working', value: '8.24', approvals: ['Working'] }),
      modernFeature({ id: 'qualifier-p', value: '8.25', approvals: ['Approved'], qualifier: 'P' }),
    ],
  }, retrievedAt);
  assert.deepEqual(records.map((record) => record.status), ['current', 'provisional', 'provisional']);
  assert.equal(records[0].provenance.featureId, 'approved');
  assert.deepEqual(records[1].provenance.approvalStatuses, ['Working']);
  assert.equal(records[2].provenance.qualifier, 'P');
  assert.equal(records[0].verticalDatum, 'GAGE DATUM');
});

test('modern API follows bounded next links and reapplies station and parameter filters', async () => {
  const requests = [];
  const pages = [
    {
      features: [modernFeature({ id: 'page-1', approvals: ['Approved'] })],
      links: [{ rel: 'next', href: '/ogcapi/v1/collections/latest-continuous/items?offset=1&limit=100' }],
    },
    {
      features: [modernFeature({ id: 'page-2', value: '8.24', approvals: ['Working'] })],
      links: [],
    },
  ];
  const records = await fetchUsgsInstantaneousValues({
    stationIds: ['03378500'],
    parameterCodes: ['00065'],
    request: async (url, options) => {
      requests.push({ url: new URL(url), options });
      return pages.shift();
    },
  });
  assert.equal(requests.length, 2);
  assert.equal(requests[0].url.searchParams.get('monitoring_location_id'), 'USGS-03378500');
  assert.equal(requests[1].url.searchParams.get('monitoring_location_id'), 'USGS-03378500');
  assert.equal(requests[1].url.searchParams.get('parameter_code'), '00065');
  assert.equal(requests[1].url.searchParams.get('offset'), '1');
  assert.equal(requests[1].options.redirect, 'error');
  assert.equal(records.length, 2);
  assert.deepEqual(records.map((record) => record.status), ['current', 'provisional']);
});

test('modern API rejects cross-origin pagination links', async () => {
  await assert.rejects(fetchUsgsInstantaneousValues({
    stationIds: ['03378500'],
    parameterCodes: ['00065'],
    request: async () => ({
      features: [modernFeature()],
      links: [{ rel: 'next', href: 'https://attacker.example/collect' }],
    }),
  }), /pagination link escaped/);
});

test('modern API rejects an unfinished result set when page budget is exhausted', async () => {
  await assert.rejects(fetchUsgsInstantaneousValues({
    stationIds: ['03378500'],
    parameterCodes: ['00065'],
    maxPages: 1,
    request: async () => ({
      features: [modernFeature()],
      links: [{ rel: 'next', href: '/ogcapi/v1/collections/latest-continuous/items?offset=1&limit=100' }],
    }),
  }), /page limit/);
});

test('modern API rejects malformed feature collections and empty observations', async () => {
  await assert.rejects(fetchUsgsInstantaneousValues({
    stationIds: ['03378500'], parameterCodes: ['00065'],
    request: async () => ({ notFeatures: [] }),
  }), /not a FeatureCollection/);
  await assert.rejects(fetchUsgsInstantaneousValues({
    stationIds: ['03378500'], parameterCodes: ['00065'],
    request: async () => ({ features: [], links: [] }),
  }), /missing features/);
});
