import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildCopyArguments,
  buildProviderPath,
  getStorageConfig,
  normalizeStoragePath,
  parseRcloneRemotes,
} from '../server/storage/storage-runtime.mjs';

test('rclone remote parsing exposes only Google Drive and S3 remotes', () => {
  const remotes = parseRcloneRemotes(JSON.stringify([
    { Name: 'drive-primary', Type: 'drive', Description: 'primary' },
    { Name: 'drive-archive', Type: 'drive', Description: 'archive' },
    { Name: 'r2-assets', Type: 's3', Description: 'Cloudflare R2' },
    { Name: 'personal-sftp', Type: 'sftp', Description: 'must not be exposed' },
    { Name: 'encrypted-drive', Type: 'crypt', Description: 'must not be exposed' },
  ]));
  assert.deepEqual(remotes.map(({ id, kind }) => ({ id, kind })), [
    { id: 'rclone:drive-primary', kind: 'google-drive' },
    { id: 'rclone:drive-archive', kind: 'google-drive' },
    { id: 'rclone:r2-assets', kind: 's3-compatible' },
  ]);
  assert.equal(JSON.stringify(remotes).includes('Description'), false);
});

test('rclone remote parsing rejects malformed names and malformed JSON', () => {
  assert.throws(() => parseRcloneRemotes('{not-json'), /remote list/i);
  assert.throws(
    () => parseRcloneRemotes(JSON.stringify([{ Name: '../escape', Type: 'drive' }])),
    /remote name/i,
  );
});

test('storage paths accept normalized relative paths only', () => {
  assert.equal(normalizeStoragePath('Posey/source/buildings.geojson'), 'Posey/source/buildings.geojson');
  assert.equal(normalizeStoragePath('folder with spaces/file.tif'), 'folder with spaces/file.tif');
  for (const value of ['', '../secret', 'a/../../secret', '/absolute/file', 'C:/secret', 'a\\b', 'a//b', 'a/./b']) {
    assert.throws(() => normalizeStoragePath(value), /path/i, value);
  }
});

test('provider paths are built only from the discovered remote allow-list', () => {
  const remotes = parseRcloneRemotes(JSON.stringify([
    { Name: 'drive-primary', Type: 'drive' },
    { Name: 'r2-assets', Type: 's3' },
  ]));
  assert.equal(buildProviderPath('rclone:drive-primary', 'archives/source.zip', remotes), 'drive-primary:archives/source.zip');
  assert.equal(buildProviderPath('rclone:r2-assets', 'tiles/tileset.json', remotes), 'r2-assets:tiles/tileset.json');
  assert.throws(() => buildProviderPath('rclone:unknown', 'file.bin', remotes), /provider/i);
  assert.throws(() => buildProviderPath('rclone:drive-primary', '../outside', remotes), /path/i);
});

test('copy arguments are immutable, checksum-aware, and never destructive', () => {
  const args = buildCopyArguments('/safe/source.bin', 'r2-assets:archive/source.bin');
  assert.equal(args[0], 'copyto');
  assert.ok(args.includes('--immutable'));
  assert.ok(args.includes('--checksum'));
  assert.ok(args.includes('--retries'));
  assert.ok(args.includes('--'));
  assert.deepEqual(args.slice(-2), ['/safe/source.bin', 'r2-assets:archive/source.bin']);
  assert.equal(args.some((arg) => ['sync', 'move', 'delete', 'purge', 'rmdir'].includes(arg)), false);
});

test('storage configuration is disabled by default and loopback-only unless explicitly enabled', () => {
  assert.throws(() => getStorageConfig({}), /disabled/i);
  assert.throws(
    () => getStorageConfig({ TSM_STORAGE_ENABLED: '1', TSM_STORAGE_LOCAL_ROOT: '/tmp/tsm', TSM_HOST: '0.0.0.0' }),
    /loopback/i,
  );
  const config = getStorageConfig({
    TSM_STORAGE_ENABLED: '1',
    TSM_STORAGE_LOCAL_ROOT: '/tmp/tsm-storage',
    TSM_HOST: '127.0.0.1',
  });
  assert.equal(config.localRoot, '/tmp/tsm-storage');
  assert.equal(config.allowRemote, false);
});
