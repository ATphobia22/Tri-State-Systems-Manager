import { spawnSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const root = fileURLToPath(new URL('../..', import.meta.url));
const manifest = JSON.parse(readFileSync(join(root, 'integrations/third-party-toolchain.json'), 'utf8'));
if (manifest.installPolicy !== 'ci-network-only') {
  throw new Error('external tooling install policy changed unexpectedly');
}
if (process.env.TSM_INSTALL_EXTERNAL_TOOLING !== 'true') {
  console.log(JSON.stringify({ ok: true, skipped: true, reason: 'TSM_INSTALL_EXTERNAL_TOOLING is not true' }));
  process.exit(0);
}

const tools = manifest.tools.filter((item) => item.mode === 'ci-tooling');
const specs = tools.map((tool) => `${tool.name}@${tool.version}`);
const consoleDir = join(root, 'tsm-console');
const isolatedDir = join(consoleDir, '.external-tooling');

function runInstall(cwd, args) {
  return spawnSync('npm', args, {
    cwd,
    stdio: 'inherit',
    env: process.env,
  });
}

// First attempt inside tsm-console with --legacy-peer-deps so existing overrides
// do not cause ERESOLVE conflicts with ci-tooling transitive dependencies.
let installedMode = 'console';
let succeeded = false;
for (let attempt = 1; attempt <= 2; attempt += 1) {
  const res = runInstall(consoleDir, [
    'install',
    '--no-save',
    '--package-lock=false',
    '--ignore-scripts',
    '--legacy-peer-deps',
    '--no-audit',
    '--no-fund',
    ...specs,
  ]);
  if (res.status === 0) {
    succeeded = true;
    break;
  }
  console.warn(`Attempt ${attempt} installing external tooling inside tsm-console exited with ${res.status}.`);
}

// Fallback to an isolated package directory so workspace:* or override conflicts
// in tsm-console/package.json cannot block external CLI tooling installation.
if (!succeeded) {
  installedMode = 'isolated';
  mkdirSync(isolatedDir, { recursive: true });
  const pkgJsonPath = join(isolatedDir, 'package.json');
  try {
    writeFileSync(
      pkgJsonPath,
      JSON.stringify({ name: 'tsm-external-tooling', private: true }, null, 2),
      { flag: 'wx' },
    );
  } catch (err) {
    if (err?.code !== 'EEXIST') {
      throw err;
    }
  }
  const isoRes = runInstall(isolatedDir, [
    'install',
    '--no-save',
    '--package-lock=false',
    '--ignore-scripts',
    '--legacy-peer-deps',
    '--no-audit',
    '--no-fund',
    ...specs,
  ]);
  if (isoRes.status === 0) {
    succeeded = true;
  }
}

if (!succeeded) {
  throw new Error(`failed to install external tooling: ${specs.join(', ')}`);
}
console.log(JSON.stringify({ ok: true, mode: installedMode, installed: specs }));
