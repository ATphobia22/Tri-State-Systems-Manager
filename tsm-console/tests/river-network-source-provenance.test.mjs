import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const adapter = await readFile(new URL('../server/ingestion/river-network-api.mjs', import.meta.url), 'utf8');
const route = await readFile(new URL('../server/token-proxy.mjs', import.meta.url), 'utf8');

test('live USGS observations retain OGC API provenance and a distinct station metadata URI', () => {
  assert.match(adapter, /sourceUri: stage\.sourceUri \|\| station\.source_uri/);
  assert.match(adapter, /stationSourceUri: station\.source_uri \|\| null/);
  assert.match(route, /stationSourceUri: frame\.stationSourceUri \|\| null/);
});
