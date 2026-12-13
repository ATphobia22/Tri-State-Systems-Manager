import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';

const workflow = await readFile(new URL('../../.github/workflows/deploy-pages.yml', import.meta.url), 'utf8');

test('production Pages deployment requires a configured HTTPS API origin', () => {
  assert.match(workflow, /VITE_TSM_API_BASE_URL:\s*\$\{\{\s*vars\.TSM_API_BASE_URL\s*\}\}/);
  assert.match(workflow, /name:\s*Require live API for production deployment[\s\S]*?if:\s*\$\{\{\s*github\.event_name\s*==\s*'push'/);
  assert.match(workflow, /TSM_API_BASE_URL is required for production Pages deployment/);
  assert.match(workflow, /VITE_TSM_API_BASE_URL must use HTTPS/);
});

test('pull-request verification may build without an API but cannot deploy', () => {
  assert.match(workflow, /name:\s*Allow API-less pull-request verification/);
  assert.match(workflow, /github\.event_name\s*==\s*'pull_request'/);
  assert.match(workflow, /does not prove an online production deployment/);
});


test('production deployment probes API readiness, OIDC, CORS and live USGS access before publication', () => {
  assert.match(workflow, /name:\\s*Verify online API production acceptance[\\s\\S]*?verify-online-api\\.mjs/);
  assert.match(workflow, /TSM_EXPECTED_CORS_ORIGIN:\\s*https:\\/\\/atphobia22\\.github\\.io/);
});
