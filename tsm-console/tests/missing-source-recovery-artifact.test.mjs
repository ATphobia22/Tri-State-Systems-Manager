import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const workflow = readFileSync(
  new URL('../../.github/workflows/missing-source-recovery.yml', import.meta.url),
  'utf8',
);

test('recovery artifact verification authenticates same-run artifact lookup', () => {
  const downloadStep = workflow.match(
    /- name: Download published recovery artifact for integrity verification([\s\S]*?)(?=\n      - name:|$)/,
  );
  assert.ok(downloadStep, 'missing recovery artifact download step');
  assert.match(
    downloadStep[1],
    /artifact-ids:\s*\$\{\{\s*steps\.upload-recovery-artifact\.outputs\.artifact-id\s*\}\}/,
  );
  assert.match(
    downloadStep[1],
    /github-token:\s*\$\{\{\s*github\.token\s*\}\}/,
  );
  assert.equal(
    (downloadStep[1].match(/^\\s*github-token:/gm) ?? []).length,
    1,
    'artifact download must declare exactly one GitHub token input',
  );
  assert.match(
    downloadStep[1],
    /repository:\s*\$\{\{\s*github\.repository\s*\}\}/,
  );
  assert.match(
    downloadStep[1],
    /run-id:\s*\$\{\{\s*github\.run_id\s*\}\}/,
  );
});
