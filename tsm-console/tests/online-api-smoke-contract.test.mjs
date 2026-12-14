import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import { verifyOnlineApi } from '../scripts/ci/verify-online-api.mjs';

const ORIGIN = 'https://atphobia22.github.io';

async function withApiServer(handler, run) {
  const server = http.createServer(handler);
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  try {
    await run('http://127.0.0.1:' + address.port);
  } finally {
    await new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
  }
}

function json(res, status, value, headers = {}) {
  res.writeHead(status, { 'content-type': 'application/json; charset=utf-8', ...headers });
  res.end(JSON.stringify(value));
}

test('online API smoke contract verifies readiness, OIDC, CORS, mutation denial and live USGS access', async () => {
  await withApiServer((req, res) => {
    if (req.url === '/ready') return json(res, 200, { ready: true, auth_ready: true, auth_disabled: false, offline_mode: false, api_read_only: true, write_mode: 'read-only', build_sha: 'test-sha' });
    if (req.url === '/api/auth/health') return json(res, 200, { auth_disabled: false, oidc_configured: true, browser_tokens_exposed: false });
    if (req.url === '/api/auth/session') return json(res, 200, { authenticated: false }, { 'access-control-allow-origin': ORIGIN, 'access-control-allow-credentials': 'true' });
    if (req.method === 'OPTIONS' && req.url === '/api/auth/logout') return res.writeHead(204, { 'access-control-allow-origin': ORIGIN, 'access-control-allow-credentials': 'true', 'access-control-allow-methods': 'GET, POST, OPTIONS', 'access-control-allow-headers': 'Content-Type, Authorization, X-TSM-CSRF' }).end();
    if (req.url === '/api/auth/login') return res.writeHead(302, { location: 'https://tsm.auth.us-east-2.amazoncognito.com/oauth2/authorize?response_type=code&code_challenge_method=S256&scope=openid%20profile%20email%20tsm-console-api%2Faccess&state=state-value&nonce=nonce-value', 'set-cookie': '__Host-tsm_oidc_tx=sealed; Path=/; SameSite=None; Secure; HttpOnly' }).end();
    if (req.method === 'POST' && req.url === '/api/evidence') return json(res, 401, { code: 'AUTHENTICATION_REQUIRED' }, { 'access-control-allow-origin': ORIGIN });
    if (req.method === 'POST' && req.url === '/api/community/observations') return json(res, 503, { code: 'API_READ_ONLY' }, { 'access-control-allow-origin': ORIGIN });
    if (req.method === 'POST' && req.url === '/api/telemetry/events') return json(res, 503, { code: 'API_READ_ONLY' });
    if (req.method === 'POST' && req.url === '/api/v1/alerts/syslog-receiver') return json(res, 503, { code: 'API_READ_ONLY' });
    if (req.url.startsWith('/api/hydrologic/community?')) return json(res, 200, { generatedAt: new Date().toISOString(), observations: [
      { stationId: '03378500', provider: 'USGS', sourceUri: 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/latest-continuous/items', stationSourceUri: 'https://waterdata.usgs.gov/monitoring-location/USGS-03378500/', value: null },
      { stationId: '03377500', provider: 'USGS', sourceUri: 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/latest-continuous/items', stationSourceUri: 'https://waterdata.usgs.gov/monitoring-location/USGS-03377500/', value: 12.5 }
    ] }, { 'access-control-allow-origin': ORIGIN, 'access-control-allow-credentials': 'true' });
    return json(res, 404, { error: 'not found' });
  }, async (baseUrl) => {
    const result = await verifyOnlineApi({ baseUrl, origin: ORIGIN, requireCommunityWriteLock: true, expectedBuildSha: 'test-sha' });
    assert.deepEqual(result.checks, ['readiness', 'oidc-configuration', 'cors-session', 'cors-preflight', 'oidc-login', 'unauthenticated-mutation-denied', 'community-writes-disabled', 'telemetry-ingestion-disabled', 'syslog-ingestion-disabled', 'live-usgs-source']);
  });
});

test('online API smoke contract rejects an offline or authentication-disabled API', async () => {
  await withApiServer((req, res) => {
    if (req.url === '/ready') return json(res, 200, { ready: true, auth_ready: true, auth_disabled: true, offline_mode: false });
    return json(res, 404, {});
  }, async (baseUrl) => {
    await assert.rejects(() => verifyOnlineApi({ baseUrl, origin: ORIGIN }), /authentication is disabled/);
  });
});

test('online API smoke contract rejects CORS that does not exactly match the Pages origin', async () => {
  await withApiServer((req, res) => {
    if (req.url === '/ready') return json(res, 200, { ready: true, auth_ready: true, auth_disabled: false, offline_mode: false, api_read_only: true, write_mode: 'read-only' });
    if (req.url === '/api/auth/health') return json(res, 200, { auth_disabled: false, oidc_configured: true, browser_tokens_exposed: false });
    if (req.url === '/api/auth/session') return json(res, 200, { authenticated: false }, { 'access-control-allow-origin': 'https://wrong.example', 'access-control-allow-credentials': 'true' });
    return json(res, 404, {});
  }, async (baseUrl) => {
    await assert.rejects(() => verifyOnlineApi({ baseUrl, origin: ORIGIN }), /CORS origin mismatch/);
  });
});
