import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const extension = JSON.parse(readFileSync(new URL('../schemas/tsm-asce38.ext.json', import.meta.url), 'utf8'));
const fixture = JSON.parse(readFileSync(new URL('./fixtures/cityjson/tsm-asce38-building.city.json', import.meta.url), 'utf8'));

test('TSM ASCE 38 CityJSON v2 extension declares Building attributes directly', () => {
  const attributes = extension.extraAttributes.Building;
  assert.ok(attributes);
  assert.equal(Object.hasOwn(attributes, 'properties'), false);
  assert.deepEqual(Object.keys(attributes).sort(), [
    '+TSM_ASCE38_height_source',
    '+TSM_ASCE38_ql',
    '+TSM_ASCE38_vertical_datum',
  ]);
  assert.equal(extension.versionCityJSON, '2.0');
});

test('ASCE 38 fixture values conform to the declared extension enums', () => {
  const schemas = extension.extraAttributes.Building;
  const values = fixture.CityObjects.TSM_TEST_BUILDING_0001.attributes;
  for (const [name, value] of Object.entries(values)) {
    assert.ok(schemas[name], 'missing extension schema for ' + name);
    assert.ok(schemas[name].enum.includes(value), 'fixture value is outside the schema enum for ' + name);
  }
});
