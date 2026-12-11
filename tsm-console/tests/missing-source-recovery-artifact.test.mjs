import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const workflow = readFileSync(
  new URL('../../.github/workflows/missing-source-recovery.yml', import.meta.url),
  'utf8',
);

test('recovery artifact verification authenticates the immutable same-run upload', () => {
  const downloadStep = workflow.match(
    /- name: Download published recovery artifact for integrity verification([\\s\\S]*?)(?=\\n      - name:|$)/,
  );
  assert.ok(downloadStep, 'missing recovery artifact download step');
  assert.match(downloadStep[1], /RECOVERY_ARTIFACT_ID:\\s*\\$\\{\\{\\s*steps\\.recovery_upload\\.outputs\\.artifact-id\\s*\\}\\}/);
  assert.match(downloadStep[1], /GITHUB_TOKEN:\\s*\\$\\{\\{\\s*secrets\\.GITHUB_TOKEN\\s*\\}\\}/);
  assert.equal(
    (downloadStep[1].match(/^\\s*GITHUB_TOKEN:/gm) ?? []).length,
    1,
    'artifact verification must declare exactly one GitHub token environment variable',
  );
  assert.match(
    downloadStep[1],
    /https:\\/\\/api\\.github\\.com\\/repos\\/\\$env:GITHUB_REPOSITORY\\/actions\\/artifacts\\/\\$artifactId\\/zip/,
  );
  assert.match(downloadStep[1], /Authorization = "Bearer \\$env:GITHUB_TOKEN"/);
});
