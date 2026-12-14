import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const workflow = await readFile(new URL('../../.github/workflows/ios-operator-cinematic.yml', import.meta.url), 'utf8');

test('Swift signing-key bootstrap requests decompressed OpenPGP data', () => {
  assert.match(workflow, /curl\s+--compressed\s+[^\n]*https:\/\/swift\.org\/keys\/\$filename/);
});

test('Swift signing-key bootstrap pins the official active key fingerprints', () => {
  assert.match(workflow, /automatic-signing-key-4\.asc:E813C892820A6FA13755B268F167DF1ACF9CE069/);
  assert.match(workflow, /release-key-swift-6\.x\.asc:52BB7E3DE28A71BE22EC05FFEF80A866B47A981F/);
});
