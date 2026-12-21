import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const matrix = JSON.parse(await readFile(path.join(root, 'config/engineering-applications.json'), 'utf8'));

test('engineering application matrix includes all six requested applications', () => {
  assert.deepEqual(matrix.applications.map((item) => item.id).sort(), ['blender', 'mapbox', 'natron', 'twinmotion', 'unity', 'unreal']);
});

test('all third-party application distribution remains operator-controlled', () => {
  assert.equal(matrix.installationPolicy.operatorConsentRequired, true);
  assert.equal(matrix.installationPolicy.bundleThirdPartyApplications, false);
  assert.equal(matrix.installationPolicy.automaticCredentialProvisioning, false);
  assert.equal(matrix.installationPolicy.automaticCertificateIssuance, false);
  assert.ok(matrix.applications.every((item) => item.license.bundleInTsm === false));
});

test('all integrations have acceptance gates and official documentation', () => {
  for (const app of matrix.applications) {
    assert.ok(['partial', 'external-optional', 'planned'].includes(app.state), app.id);
    assert.ok(app.gates.length >= 3, app.id);
    assert.ok(app.interfaces.officialDocs.length > 0, app.id);
  }
});

test('Unity uses current CLI MCP rather than deprecated in-editor MCP server', () => {
  const unity = matrix.applications.find((item) => item.id === 'unity');
  assert.match(unity.interfaces.cli, /unity mcp/);
  assert.ok(unity.policy.some((item) => item.includes('deprecated')));
});

test('MapLibre remains the no-token offline renderer and Mapbox remains opt-in', () => {
  const mapbox = matrix.applications.find((item) => item.id === 'mapbox');
  assert.equal(mapbox.interfaces.primaryRuntime, 'MapLibre GL JS');
  assert.ok(mapbox.policy.some((item) => item.includes('access token')));
});

test('engineering authority remains outside presentation applications', () => {
  assert.ok(matrix.applications.every((item) => item.authorityClass !== 'engineering-authority'));
  assert.ok(matrix.releaseGates.some((item) => item.includes('source hashes')));
});
