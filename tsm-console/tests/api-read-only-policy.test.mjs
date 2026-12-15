import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const source = await readFile(new URL('../server/token-proxy.mjs', import.meta.url), 'utf8');

test('read-only mode blocks authenticated mutations after identity and role validation', () => {
  assert.match(source, /const API_READ_ONLY = \['1', 'true', 'yes'\]/);
  const roleGate = source.indexOf('requireRoles(requestAuth, String(process.env.TSM_OPERATOR_ROLE');
  const readOnlyGate = source.indexOf('if (API_READ_ONLY) return json');
  assert.ok(roleGate >= 0 && readOnlyGate > roleGate, 'read-only guard must run after authentication and role checks');
  assert.match(source, /api_read_only: API_READ_ONLY/);
  assert.match(source, /write_mode: API_READ_ONLY \? 'read-only' : 'enabled'/);
});

test('read-only mode prevents community observations from being persisted to ephemeral storage', () => {
  const routeStart = source.indexOf("if (req.method === 'POST' && url.pathname === '/api/community/observations')");
  const submit = source.indexOf('submitCommunityObservation', routeStart);
  const readOnlyGate = source.indexOf('if (API_READ_ONLY)', routeStart);
  assert.ok(routeStart >= 0, 'community observation submission route must exist');
  assert.ok(readOnlyGate > routeStart && readOnlyGate < submit, 'read-only guard must reject community writes before evidence-store persistence');
});

test('read-only mode rejects telemetry and syslog ingestion before accepting ephemeral events', () => {
  const telemetryStart = source.indexOf("if (req.method === 'POST' && url.pathname === '/api/telemetry/events')");
  const telemetryValidator = source.indexOf('validateTelemetryIngress(req)', telemetryStart);
  const telemetryGuard = source.indexOf('if (API_READ_ONLY)', telemetryStart);
  assert.ok(telemetryStart >= 0, 'telemetry ingestion route must exist');
  assert.ok(telemetryGuard > telemetryStart && telemetryGuard < telemetryValidator, 'telemetry ingestion must be blocked before signature validation or event persistence');

  const syslogStart = source.indexOf("if (req.method === 'POST' && url.pathname === '/api/v1/alerts/syslog-receiver')");
  const syslogAccept = source.indexOf('acceptSyslog(raw, signature)', syslogStart);
  const syslogGuard = source.indexOf('if (API_READ_ONLY)', syslogStart);
  assert.ok(syslogStart >= 0, 'syslog receiver route must exist');
  assert.ok(syslogGuard > syslogStart && syslogGuard < syslogAccept, 'syslog ingestion must be blocked before accepting ephemeral events');
});
