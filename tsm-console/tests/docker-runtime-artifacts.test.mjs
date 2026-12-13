import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const dockerfile = await readFile(new URL('../Dockerfile', import.meta.url), 'utf8');
const containerWorkflow = await readFile(new URL('../../.github/workflows/container-ci.yml', import.meta.url), 'utf8');

test('production runtime image includes the canonical river station registry', () => {
  assert.match(dockerfile, /COPY --from=build \/app\/artifacts \/artifacts/);
  assert.ok(dockerfile.includes('http://127.0.0.1:${PORT:-8787}/ready'), 'Docker healthcheck must honor the platform-provided PORT.');
});

test('production runtime exposes the deployed commit SHA through Render metadata', async () => {
  const server = await readFile(new URL('../server/token-proxy.mjs', import.meta.url), 'utf8');
  assert.match(server, /process\.env\.TSM_BUILD_SHA \|\| process\.env\.RENDER_GIT_COMMIT \|\| process\.env\.GITHUB_SHA/);
});

test('container image security gate validates the PORT-aware healthcheck expression', () => {
  assert.match(containerWorkflow, /127\\.0\\.0\\.1:\\$\\{PORT:-8787\\}\\/ready/);
  assert.match(containerWorkflow, /Config\\.Healthcheck\\.Test/);
});
