import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');

test('public county inventory and Terria catalog mirror canonical source data', () => {
  assert.equal(read('../public/data/counties/tri-state-terria-catalog.json'), read('../../data/counties/tri-state-terria-catalog.json'));
  assert.equal(read('../public/data/counties/tri_state_counties.json'), read('../../data/counties/tri_state_counties.json'));
  assert.equal(read('../src/data/tri_state_counties.json'), read('../../data/counties/tri_state_counties.json'));
  assert.equal(read('../public/data/counties/tri_state_county_build_manifest.json'), read('../../data/counties/tri_state_county_build_manifest.json'));
});

test('nine-county public catalog declares the canonical CRS and vertical datum', () => {
  const counties = JSON.parse(read('../public/data/counties/tri_state_counties.json'));
  const manifest = JSON.parse(read('../public/data/counties/tri_state_county_build_manifest.json'));
  const catalog = JSON.parse(read('../public/data/counties/tri-state-terria-catalog.json'));
  assert.equal(counties.counties.length, 9);
  assert.equal(manifest.county_count, 9);
  assert.equal(manifest.layers_per_county, 7);
  assert.equal(counties.canonical_horizontal_crs, 'EPSG:26916');
  assert.equal(counties.canonical_vertical_datum, 'NAVD88');
  assert.equal(counties.geoid_model, 'GEOID18');
  assert.equal(catalog.catalog[0].members.length, 9);
});
