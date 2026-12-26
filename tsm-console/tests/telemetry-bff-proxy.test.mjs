import assert from 'node:assert/strict';
import test from 'node:test';
import {
  fetchTelemetryUpstream,
  probeTelemetryService,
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


test('telemetry readiness probe requires an HTTP 200 payload with ready=true', async () => {
  const ready = await probeTelemetryService({
    serviceOrigin: 'http://127.0.0.1:8086',
    fetchImpl: async (url, init) => {
      assert.equal(String(url), 'http://127.0.0.1:8086/ready');
      assert.equal(init.method, 'GET');
      return new Response(JSON.stringify({ ready: true }), { status: 200 });
    },
  });
  assert.equal(ready.ready, true);
  const notReady = await probeTelemetryService({
    serviceOrigin: 'http://127.0.0.1:8086',
    fetchImpl: async () => new Response(JSON.stringify({ ready: false }), { status: 503 }),
  });
  assert.equal(notReady.ready, false);
});


test('telemetry calibration is an allowlisted POST and carries only the server admin token', async () => {
  let observed;
  const result = await fetchTelemetryUpstream({
    serviceOrigin: 'http://127.0.0.1:8086',
    pathname: '/api/v1/telemetry/calibrate',
    method: 'POST',
    body: { sample_size: 1024 },
    authorizationToken: 'server-admin-secret',
    fetchImpl: async (url, init) => {
      observed = { url: String(url), init };
      return new Response(JSON.stringify({ status: 'CALIBRATED' }), { status: 200 });
    },
  });
  assert.equal(observed.url, 'http://127.0.0.1:8086/api/v1/telemetry/calibrate');
  assert.equal(observed.init.headers.Authorization, 'Bearer server-admin-secret');
  assert.deepEqual(JSON.parse(observed.init.body), { sample_size: 1024 });
  assert.equal(result.status, 200);
});
