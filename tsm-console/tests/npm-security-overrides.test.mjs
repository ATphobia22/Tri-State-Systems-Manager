import assert from 'node:assert/strict';
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);
const packageJson = require('../package.json');
const packageLock = require('../package-lock.json');
const publishedTilesPackageLock = require('../../tools/published-tiles-validator/package-lock.json');
const tar = require('tar');
const capacitorTemplate = require('../node_modules/@capacitor/cli/dist/util/template.js');

test('security overrides and lockfile resolve only patched dependency versions', () => {
  assert.equal(packageJson.overrides['cross-spawn'], '7.1.1');
  assert.equal(packageJson.overrides.dompurify, '3.5.1');
  assert.equal(packageJson.overrides.tar, '8.0.5');
  assert.equal(packageJson.overrides.ws, '7.5.14');
  assert.equal(packageJson.overrides.mqtt.ws, '8.23.0');

  const expected = new Map([
    ['node_modules/cross-spawn', '7.1.1'],
    ['node_modules/dompurify', '3.5.1'],
    ['node_modules/tar', '8.0.5'],
    ['node_modules/ws', '7.5.14'],
    ['node_modules/mqtt/node_modules/ws', '8.23.0'],
  ]);

  for (const [path, version] of expected) {
    const entry = packageLock.packages[path];
    assert.ok(entry, 'Missing lockfile package ' + path);
    assert.equal(entry.version, version, 'Unexpected vulnerable package version at ' + path);
    assert.match(entry.resolved, /^https:\/\/registry\.npmjs\.org\//);
    assert.match(entry.integrity, /^sha512-/);
  }

  const publishedTilesDompurify = publishedTilesPackageLock.packages['node_modules/dompurify'];
  assert.ok(publishedTilesDompurify, 'Missing published-tiles-validator DOMPurify lock entry');
  assert.equal(publishedTilesDompurify.version, '3.5.1');
  assert.match(publishedTilesDompurify.resolved, /^https:\/\/registry\.npmjs\.org\//);
  assert.match(publishedTilesDompurify.integrity, /^sha512-/);
});

test('Capacitor CLI template extraction remains functional with tar 8', async () => {
  assert.equal(typeof tar.create, 'function');
  assert.equal(typeof tar.extract, 'function');
  assert.equal(typeof capacitorTemplate.extractTemplate, 'function');

  const root = await mkdtemp(join(tmpdir(), 'tsm-capacitor-tar8-'));
  try {
    const source = join(root, 'source');
    const destination = join(root, 'destination');
    const archive = join(root, 'platform-template.tar');
    await mkdir(source, { recursive: true });
    await writeFile(join(source, 'template-check.txt'), 'capacitor-tar8-compatible\n', 'utf8');
    await tar.create({ cwd: source, file: archive }, ['template-check.txt']);
    await capacitorTemplate.extractTemplate(archive, destination);
    assert.equal(
      await readFile(join(destination, 'template-check.txt'), 'utf8'),
      'capacitor-tar8-compatible\n',
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
