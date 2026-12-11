import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const dist = path.resolve(process.argv[2] || 'dist');
const files = [];

function walk(dir) {
  for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, ent.name);
    if (ent.isDirectory()) {
      walk(full);
      continue;
    }
    if (!ent.isFile()) continue;
    const rel = path.relative(dist, full).split(path.sep).join('/');
    if (rel === 'cesium-release-receipt.json' || rel === 'cesium-release-receipt.json.sha256') continue;
    const buf = fs.readFileSync(full);
    files.push({
      path: rel,
      bytes: buf.length,
      sha256: crypto.createHash('sha256').update(buf).digest('hex'),
    });
  }
}

walk(dist);
files.sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0));

const gitSha = /^[0-9a-f]{40}$/.test(process.env.TSM_GIT_SHA || '')
  ? process.env.TSM_GIT_SHA
  : '0'.repeat(40);
const runId = /^[1-9][0-9]*$/.test(process.env.TSM_RUN_ID || '')
  ? process.env.TSM_RUN_ID
  : '1';

const receipt = {
  schema: 'tsm.cesium.published-release-receipt.v1',
  classification: 'RELEASE_BYTE_INTEGRITY_ONLY',
  gitSha,
  githubRunId: runId,
  generatedAtUtc: new Date().toISOString(),
  publicationVerification: 'DOCKER_BUILD_RECEIPT',
  surveyAccuracyVerified: false,
  regulatoryAcceptance: false,
  fileCount: files.length,
  totalAssetBytes: files.reduce((sum, file) => sum + file.bytes, 0),
  files,
};

const body = JSON.stringify(receipt, null, 2) + '\n';
fs.writeFileSync(path.join(dist, 'cesium-release-receipt.json'), body, 'utf8');
const digest = crypto.createHash('sha256').update(body, 'utf8').digest('hex');
fs.writeFileSync(
  path.join(dist, 'cesium-release-receipt.json.sha256'),
  `${digest}  cesium-release-receipt.json\n`,
  'utf8',
);
console.log(`Generated Docker release receipt: ${files.length} files, ${receipt.totalAssetBytes} bytes`);
