#!/usr/bin/env node
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const root = resolve(new URL('../../', import.meta.url).pathname);

for (const requiredFile of ['LICENSE', 'NOTICE', 'THIRD_PARTY_LICENSES.md', 'pyproject.toml']) {
  const fullPath = resolve(root, requiredFile);
  assert.ok(existsSync(fullPath), `Missing required open-source licensing file: ${requiredFile}`);
  assert.ok(readFileSync(fullPath, 'utf8').trim().length > 0, `Licensing file is empty: ${requiredFile}`);
}

const licenseText = readFileSync(resolve(root, 'LICENSE'), 'utf8');
assert.match(licenseText, /Apache License\s+Version 2\.0/i, 'Root LICENSE must be Apache License 2.0');

const noticeText = readFileSync(resolve(root, 'NOTICE'), 'utf8');
assert.match(noticeText, /Apache License, Version 2\.0/i, 'NOTICE must reference Apache-2.0');
assert.match(noticeText, /OpenStreetMap/i, 'NOTICE must include OpenStreetMap attribution');

const rootPkg = JSON.parse(readFileSync(resolve(root, 'package.json'), 'utf8'));
assert.equal(rootPkg.license, 'Apache-2.0', 'Root package.json must declare "license": "Apache-2.0"');

const consolePkg = JSON.parse(readFileSync(resolve(root, 'tsm-console/package.json'), 'utf8'));
assert.equal(consolePkg.license, 'Apache-2.0', 'tsm-console/package.json must declare "license": "Apache-2.0"');

const pyproject = readFileSync(resolve(root, 'pyproject.toml'), 'utf8');
assert.match(pyproject, /license\s*=\s*"Apache-2\.0"/, 'pyproject.toml must declare Apache-2.0');

console.log('OSS_LICENSES_VERIFIED: LICENSE, NOTICE, THIRD_PARTY_LICENSES.md, pyproject.toml, and package.json manifests all match Apache-2.0.');
