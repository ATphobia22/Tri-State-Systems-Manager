import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const repositoryRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../../../../');
const read = (path) => readFile(resolve(repositoryRoot, path), 'utf8');

test('Unreal plugin descriptor declares an enabled runtime module', async () => {
  const descriptor = JSON.parse(await read('tsm-native/Plugins/TSMTelemetry/TSMTelemetry.uplugin'));
  assert.equal(descriptor.EnabledByDefault, true);
  assert.equal(descriptor.Modules.length, 1);
  assert.equal(descriptor.Modules[0].Name, 'TSMTelemetry');
  assert.equal(descriptor.Modules[0].Type, 'Runtime');
});

test('Unreal module declares the HTTP and JSON dependencies required by the client', async () => {
  const build = await read('tsm-native/Plugins/TSMTelemetry/Source/TSMTelemetry/TSMTelemetry.Build.cs');
  for (const dependency of ['Core', 'CoreUObject', 'Engine', 'HTTP', 'Json', 'JsonUtilities']) {
    assert.match(build, new RegExp('"' + dependency + '"'));
  }
});

test('Unreal client enforces origin, query, spatial, time, and response contracts', async () => {
  const client = await read('tsm-native/Plugins/TSMTelemetry/Source/TSMTelemetry/Private/TSMTelemetryClient.cpp');
  assert.match(client, /https:\/\//i);
  assert.match(client, /http:\/\/localhost/i);
  assert.match(client, /TSM_TELEMETRY_SEARCH\/text|api\/v1\/telemetry\/search\/text/);
  assert.match(client, /IsTimezoneAwareIso8601/);
  assert.match(client, /FRegexPattern/);
  assert.match(client, /idnr_floodways/);
  assert.match(client, /parcels/);
  assert.match(client, /ResponseBytes\.Num\(\) > 4 \* 1024 \* 1024/);
  assert.match(client, /Response->GetResponseCode\(\) != 200/);
  assert.doesNotMatch(client, /TSM_TELEMETRY_(?:INGEST|ADMIN)_TOKEN/);
});

test('Unreal public header exposes asynchronous typed search without embedding secrets', async () => {
  const header = await read('tsm-native/Plugins/TSMTelemetry/Source/TSMTelemetry/Public/TSMTelemetryClient.h');
  assert.match(header, /FTSMTelemetrySearchOptions/);
  assert.match(header, /TFunction<void\(bool, const FString&\)>/);
  assert.match(header, /BoundingBox/);
  assert.match(header, /SpatialLayer/);
  assert.doesNotMatch(header, /SovereignSecureToken|password\s*=/i);
});
