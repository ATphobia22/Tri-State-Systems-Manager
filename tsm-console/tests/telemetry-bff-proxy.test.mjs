import assert from 'node:assert/strict';
import test from 'node:test';
import {
  fetchTelemetryUpstream,
  resolveTelemetryServiceOrigin,
} from '../server/telemetry/telemetry-api-proxy.mjs';

test('telemetry service origin accepts HTTPS and loopback only', () => {
  assert.equal(resolveTelemetryServiceOrigin('https://telemetry.example.test'), 'https://telemetry.example.test');
  assert.equal(resolveTelemetryServiceOrigin('http://127.0.0.1:8086'), 'http://127.0.0.1:8086');
  assert.equal(resolveTelemetryServiceOrigin('http://telemetry-api:8000'), 'http://telemetry-api:8000');
  assert.throws(() => resolveTelemetryServiceOrigin('http://telemetry.example.test'));
  assert.throws(() => resolveTelemetryServiceOrigin('https://user:pass@telemetry.example.test'));
  assert.throws(() => resolveTelemetryServiceOrigin('https://telemetry.example.test/private'));
});

test('telemetry proxy forwards only allowlisted routes with server-side bearer credentials', async () => {
  let observed;
  const result = await fetchTelemetryUpstream({
    serviceOrigin: 'http://127.0.0.1:8086',
    pathname: '/api/v1/ingest/usgs/03378500',
    method: 'POST',
    body: {},
    authorizationToken: 'server-only-secret',
    requestId: 'request-123',
    fetchImpl: async (url, init) => {
      observed = { url: String(url), init };
      return new Response(JSON.stringify({ status: 'INGESTION_ACCEPTED' }), {
        status: 202,
        headers: { 'Content-Type': 'application/json' },
      });
    },
  });
  assert.equal(observed.url, 'http://127.0.0.1:8086/api/v1/ingest/usgs/03378500');
  assert.equal(observed.init.headers.Authorization, 'Bearer server-only-secret');
  assert.equal(observed.init.headers['X-TSM-Request-ID'], 'request-123');
  assert.equal(result.status, 202);
  assert.match(result.body.toString('utf8'), /INGESTION_ACCEPTED/);
});

test('telemetry proxy rejects arbitrary paths and method mismatches', async () => {
  await assert.rejects(fetchTelemetryUpstream({
    serviceOrigin: 'https://telemetry.example.test',
    pathname: '/api/v1/telemetry/../admin',
    method: 'POST',
    fetchImpl: async () => { throw new Error('must not be called'); },
  }), /not allowlisted/);
  await assert.rejects(fetchTelemetryUpstream({
    serviceOrigin: 'https://telemetry.example.test',
    pathname: '/api/v1/telemetry/sources',
    method: 'POST',
    fetchImpl: async () => { throw new Error('must not be called'); },
  }), /method is not allowed/);
});
