import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const root = new URL('../../', import.meta.url);
const register = JSON.parse(readFileSync(new URL('integrations/open-source-candidate-register.json', root), 'utf8'));
const review = readFileSync(new URL('docs/research/OPEN-SOURCE-ECOSYSTEM-ADOPTION-REVIEW.md', root), 'utf8');

test('open-source candidates are gated and Babylon is preview-only', () => {
  assert.equal(register.status, 'controlled-babylon-preview-only');
  assert.equal(register.policy.canonicalUpstreamRequired, true);
  assert.equal(register.policy.licenseMustBeVerified, true);
  assert.equal(register.policy.independentValidationRequiredForEngineeringAlgorithms, true);
  assert.ok(register.candidates.length >= 5);
  assert.ok(register.candidates.every((candidate) => candidate.id === 'babylonjs' ? candidate.status === 'preview-integrated' : candidate.status === 'not-integrated'));
  const babylon = register.candidates.find((candidate) => candidate.id === 'babylonjs');
  assert.deepEqual(babylon.packages, ['@babylonjs/core@9.26.1', '@babylonjs/loaders@9.26.1', 'babylonjs-gltf2interface@9.26.1']);
  assert.equal(register.policy.previewIntegrationMustRemainNonAuthoritative, true);
  assert.equal(register.policy.productionReplacementRequiresFeatureMetadataAndStateWordParity, true);
  const pathTracingLicenses = new Map(register.candidates.map((candidate) => [candidate.id, candidate.license]));
  assert.equal(pathTracingLicenses.get('blender-cycles'), 'GPL-3.0-or-later');
  assert.equal(pathTracingLicenses.get('mitsuba3'), 'BSD-3-Clause');
  assert.equal(pathTracingLicenses.get('ospray'), 'Apache-2.0');
  assert.equal(pathTracingLicenses.get('embree'), 'Apache-2.0');
  assert.equal(pathTracingLicenses.get('svt-av1'), 'BSD-3-Clause-verify-current-notices');
  assert.equal(pathTracingLicenses.get('rav1e'), 'BSD-2-Clause-verify-current-notices');
  assert.equal(pathTracingLicenses.get('dav1d'), 'BSD-2-Clause-verify-current-notices');
  assert.equal(pathTracingLicenses.get('av2-avm'), 'BSD-3-Clause-Clear-code; separate AOMedia patent-license review required');
  assert.equal(pathTracingLicenses.get('openmvg'), 'MPL-2.0');
  assert.equal(pathTracingLicenses.get('openmvs'), 'AGPL-3.0');
  assert.equal(pathTracingLicenses.get('odx'), 'AGPL-3.0');
  assert.equal(pathTracingLicenses.get('opensplat'), 'AGPL-3.0');
  const webodm = register.candidates.find((candidate) => candidate.id === 'webodm');
  assert.match(webodm.role, /independent.*OpenDroneMap.*ODX/i);
  const vestmap = register.candidates.find((candidate) => candidate.id === 'vestmap-claude-plugin');
  assert.equal(vestmap.status, 'not-integrated');
  assert.equal(vestmap.requiresApiKey, true);
  assert.equal(vestmap.dataAuthority, 'commercial-third-party');
  assert.match(vestmap.license, /no root LICENSE file/i);
  assert.match(vestmap.decision, /server-side integration/i);
});

test('review preserves licensing and engineering validation gates', () => {
  assert.match(review, /Do not add a dependency merely because it is popular/i);
  assert.match(review, /GPL-3\.0/);
  assert.match(review, /independent cross-checks/i);
  assert.match(review, /only runtime candidate installed for this review is Babylon\.js 9\.26\.1/i);
  assert.match(review, /not an authoritative feature inspector/i);
});
