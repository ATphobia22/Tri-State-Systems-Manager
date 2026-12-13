import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const REQUIRED_STATIONS = ['03378500', '03377500'];
const EXPECTED_LOGIN_SCOPE = 'tsm-console-api/access';

async function readJson(response, label) {
  const type = response.headers.get('content-type') || '';
  assert.match(type, /application\/json/i, label + ' must return JSON.');
  return response.json();
}

function assertCors(response, origin, label) {
  assert.equal(response.headers.get('access-control-allow-origin'), origin, label + ' CORS origin mismatch.');
  assert.equal(response.headers.get('access-control-allow-credentials'), 'true', label + ' must allow credentialed browser requests.');
}

export async function verifyOnlineApi({ baseUrl, origin, fetchImpl = fetch, requireCommunityWriteLock = false, expectedBuildSha = null }) {
  assert.equal(typeof baseUrl, 'string', 'TSM_API_BASE_URL is required.');
  assert.equal(typeof origin, 'string', 'TSM_EXPECTED_CORS_ORIGIN is required.');
  const base = new URL(baseUrl);
  const trustedOrigin = new URL(origin).origin;
  assert.ok(base.protocol === 'https:' || ['localhost', '127.0.0.1', '::1'].includes(base.hostname), 'Production API must use HTTPS.');
  assert.equal(base.pathname, '/', 'API base URL must be an origin without a path.');
  assert.equal(base.search, '', 'API base URL must not contain a query.');
  assert.equal(base.hash, '', 'API base URL must not contain a fragment.');

  const request = (path, init = {}) => fetchImpl(new URL(path, base), { redirect: 'manual', ...init });

  const readyResponse = await request('/ready', { headers: { accept: 'application/json' } });
  assert.equal(readyResponse.status, 200, 'API readiness endpoint must return HTTP 200.');
  const ready = await readJson(readyResponse, '/ready');
  assert.equal(ready.ready, true, 'API readiness flag must be true.');
  assert.equal(ready.auth_ready, true, 'OIDC authentication must be ready.');
  assert.equal(ready.auth_disabled, false, 'API authentication is disabled.');
  assert.equal(ready.offline_mode, false, 'API is configured for offline mode.');
  assert.equal(ready.api_read_only, true, 'API writes must remain disabled until durable storage is provisioned.');
  assert.equal(ready.write_mode, 'read-only', 'Production API must advertise its read-only write policy.');
  if (expectedBuildSha) assert.equal(ready.build_sha, expectedBuildSha, 'Production API must be running the exact deployment commit under acceptance.');
  const checks = ['readiness'];

  const authHealthResponse = await request('/api/auth/health', { headers: { accept: 'application/json' } });
  assert.equal(authHealthResponse.status, 200, 'OIDC health endpoint must return HTTP 200.');
  const authHealth = await readJson(authHealthResponse, '/api/auth/health');
  assert.equal(authHealth.auth_disabled, false, 'OIDC authentication is disabled.');
  assert.equal(authHealth.oidc_configured, true, 'OIDC provider configuration is incomplete.');
  assert.equal(authHealth.browser_tokens_exposed, false, 'Browser tokens must remain server-managed.');
  checks.push('oidc-configuration');

  const sessionResponse = await request('/api/auth/session', {
    headers: { accept: 'application/json', origin: trustedOrigin },
  });
  assert.equal(sessionResponse.status, 200, 'Unauthenticated session lookup must return HTTP 200.');
  assertCors(sessionResponse, trustedOrigin, '/api/auth/session');
  const session = await readJson(sessionResponse, '/api/auth/session');
  assert.equal(session.authenticated, false, 'Smoke test must not inherit an authenticated browser session.');
  checks.push('cors-session');

  const preflight = await request('/api/auth/logout', {
    method: 'OPTIONS',
    headers: {
      origin: trustedOrigin,
      'access-control-request-method': 'POST',
      'access-control-request-headers': 'content-type,x-tsm-csrf',
    },
  });
  assert.equal(preflight.status, 204, 'CORS preflight must return HTTP 204.');
  assertCors(preflight, trustedOrigin, 'CORS preflight');
  assert.match(preflight.headers.get('access-control-allow-methods') || '', /POST/);
  assert.match((preflight.headers.get('access-control-allow-headers') || '').toLowerCase(), /x-tsm-csrf/);
  checks.push('cors-preflight');

  const loginResponse = await request('/api/auth/login', { headers: { accept: 'text/html' } });
  assert.equal(loginResponse.status, 302, 'OIDC login must redirect to the identity provider.');
  const location = loginResponse.headers.get('location');
  assert.ok(location, 'OIDC login redirect must include a Location header.');
  const authorization = new URL(location);
  assert.equal(authorization.protocol, 'https:', 'Identity provider authorization endpoint must use HTTPS.');
  assert.equal(authorization.searchParams.get('response_type'), 'code');
  assert.equal(authorization.searchParams.get('code_challenge_method'), 'S256', 'OIDC login must enforce PKCE S256.');
  assert.ok(authorization.searchParams.get('state'), 'OIDC state parameter is required.');
  assert.ok(authorization.searchParams.get('nonce'), 'OIDC nonce parameter is required.');
  const scopes = new Set(String(authorization.searchParams.get('scope') || '').split(/\s+/));
  assert.ok(scopes.has('openid'), 'OIDC authorization must request the openid scope.');
  assert.ok(scopes.has(EXPECTED_LOGIN_SCOPE), 'OIDC authorization must request the TSM API audience scope.');
  const transactionCookie = loginResponse.headers.get('set-cookie') || '';
  assert.match(transactionCookie, /__Host-tsm_oidc_tx=/);
  assert.match(transactionCookie, /Secure/i);
  assert.match(transactionCookie, /SameSite=None/i);
  assert.match(transactionCookie, /HttpOnly/i);
  checks.push('oidc-login');

  const mutationResponse = await request('/api/evidence', {
    method: 'POST',
    headers: { accept: 'application/json', 'content-type': 'application/json', origin: trustedOrigin },
    body: '{}',
  });
  assert.equal(mutationResponse.status, 401, 'Unauthenticated evidence mutation must be rejected with HTTP 401.');
  const mutation = await readJson(mutationResponse, 'Unauthenticated mutation');
  assert.equal(mutation.code, 'AUTHENTICATION_REQUIRED', 'Unauthenticated mutation must fail at the authentication boundary.');
  checks.push('unauthenticated-mutation-denied');

  if (requireCommunityWriteLock) {
    const communityWriteResponse = await request('/api/community/observations', {
      method: 'POST',
      headers: { accept: 'application/json', 'content-type': 'application/json', origin: trustedOrigin },
      body: '{}',
    });
    assert.equal(communityWriteResponse.status, 503, 'Community writes must remain disabled while production storage is ephemeral.');
    const communityWrite = await readJson(communityWriteResponse, 'Read-only community submission');
    assert.equal(communityWrite.code, 'API_READ_ONLY', 'Community writes must be rejected by the production read-only policy.');
    checks.push('community-writes-disabled');

    const telemetryWriteResponse = await request('/api/telemetry/events', {
      method: 'POST',
      headers: { accept: 'application/json', 'content-type': 'application/json' },
      body: '{}',
    });
    assert.equal(telemetryWriteResponse.status, 503, 'Telemetry ingestion must remain disabled while production storage is read-only.');
    const telemetryWrite = await readJson(telemetryWriteResponse, 'Read-only telemetry ingestion');
    assert.equal(telemetryWrite.code, 'API_READ_ONLY', 'Telemetry ingestion must be rejected by the production read-only policy.');
    checks.push('telemetry-ingestion-disabled');

    const syslogWriteResponse = await request('/api/v1/alerts/syslog-receiver', {
      method: 'POST',
      headers: { accept: 'application/json', 'content-type': 'application/json' },
      body: '{}',
    });
    assert.equal(syslogWriteResponse.status, 503, 'Syslog ingestion must remain disabled while production storage is read-only.');
    const syslogWrite = await readJson(syslogWriteResponse, 'Read-only syslog ingestion');
    assert.equal(syslogWrite.code, 'API_READ_ONLY', 'Syslog ingestion must be rejected by the production read-only policy.');
    checks.push('syslog-ingestion-disabled');
  }

  const liveResponse = await request('/api/hydrologic/community?stationIds=03378500,03377500&includeNoaa=false', {
    headers: { accept: 'application/json', origin: trustedOrigin },
  });
  assert.equal(liveResponse.status, 200, 'Live USGS snapshot route must return HTTP 200.');
  assertCors(liveResponse, trustedOrigin, 'Live USGS route');
  const live = await readJson(liveResponse, 'Live USGS snapshot');
  assert.ok(Array.isArray(live.observations), 'Live USGS snapshot must contain an observations array.');
  const observations = new Map(live.observations.map((item) => [String(item.stationId), item]));
  for (const stationId of REQUIRED_STATIONS) {
    const observation = observations.get(stationId);
    assert.ok(observation, 'Live source response is missing registered station ' + stationId + '.');
    assert.equal(observation.provider, 'USGS', 'Station ' + stationId + ' must be sourced from USGS.');
    assert.match(String(observation.sourceUri || ''), /^https:\/\/api\.waterdata\.usgs\.gov\/ogcapi\//, 'Station ' + stationId + ' must carry the live USGS observation API URI.');
    assert.match(String(observation.stationSourceUri || ''), /^https:\/\/waterdata\.usgs\.gov\/monitoring-location\/USGS-/, 'Station ' + stationId + ' must carry the official station metadata URI.');
  }
  assert.equal(typeof live.generatedAt, 'string', 'Live source response must include retrieval-generation time.');
  assert.ok(Number.isFinite(Date.parse(live.generatedAt)), 'Live source generation time must be a valid timestamp.');
  checks.push('live-usgs-source');

  return { apiOrigin: base.origin, corsOrigin: trustedOrigin, buildSha: ready.build_sha || null, checks };
}

async function main() {
  const baseUrl = process.env.TSM_API_BASE_URL || process.env.VITE_TSM_API_BASE_URL || '';
  const origin = process.env.TSM_EXPECTED_CORS_ORIGIN || 'https://atphobia22.github.io';
  const expectedBuildSha = process.env.TSM_EXPECTED_BUILD_SHA || null;
  const requireCommunityWriteLock = process.env.TSM_REQUIRE_COMMUNITY_WRITE_LOCK === 'true';
  const result = await verifyOnlineApi({ baseUrl, origin, expectedBuildSha, requireCommunityWriteLock });
  console.log(JSON.stringify({ status: 'passed', ...result }));
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  main().catch((error) => {
    console.error('[TSM online API acceptance] ' + (error instanceof Error ? error.message : String(error)));
    process.exitCode = 1;
  });
}
