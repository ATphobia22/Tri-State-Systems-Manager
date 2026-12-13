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
