import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, mkdir, writeFile, readFile, rm, copyFile, symlink, statfs, readdir } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {
  buildCopyArguments,
  assertRemoteDestinationAbsent,
  buildProviderPath,
  copyStorageFile,
  getStorageConfig,
  listStorageProviders,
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
  assert.ok(args.includes('--max-transfer'));
  assert.ok(args.includes('--'));
  assert.deepEqual(args.slice(-2), ['/safe/source.bin', 'r2-assets:archive/source.bin']);
  assert.equal(args.some((arg) => ['sync', 'move', 'delete', 'purge', 'rmdir'].includes(arg)), false);
});

test('storage configuration is disabled by default and loopback-only unless explicitly enabled', () => {
  const localRoot = path.join(os.tmpdir(), 'tsm-storage-config');
  assert.throws(() => getStorageConfig({}), /not enabled/i);
  assert.throws(
    () => getStorageConfig({ TSM_STORAGE_ENABLED: '1', TSM_STORAGE_LOCAL_ROOT: localRoot, TSM_HOST: '0.0.0.0' }),
    /loopback/i,
  );
  const config = getStorageConfig({
    TSM_STORAGE_ENABLED: '1',
    TSM_STORAGE_LOCAL_ROOT: localRoot,
    TSM_HOST: '127.0.0.1',
  });
  assert.equal(config.localRoot, path.resolve(localRoot));
  assert.equal(config.allowRemote, false);
  assert.throws(
    () => getStorageConfig({
      TSM_STORAGE_ENABLED: '1',
      TSM_STORAGE_LOCAL_ROOT: localRoot,
      TSM_HOST: '0.0.0.0',
      TSM_STORAGE_ALLOW_REMOTE: '1',
    }),
    /OIDC/i,
  );
  const remoteConfig = getStorageConfig({
    TSM_STORAGE_ENABLED: '1',
    TSM_STORAGE_LOCAL_ROOT: localRoot,
    TSM_HOST: '0.0.0.0',
    TSM_STORAGE_ALLOW_REMOTE: '1',
    TSM_AUTH_MODE: 'required',
  });
  assert.equal(remoteConfig.allowRemote, true);
});

test('provider inventory returns separate Drive accounts and S3 remotes without exposing descriptions', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'tsm-storage-inventory-'));
  const env = { TSM_STORAGE_ENABLED: '1', TSM_STORAGE_LOCAL_ROOT: root, TSM_HOST: '127.0.0.1' };
  const calls = [];
  const runCommand = async (args) => {
    calls.push(args);
    if (args[0] === 'listremotes') return JSON.stringify([
      { Name: 'drive-primary', Type: 'drive', Description: 'private description' },
      { Name: 'drive-archive', Type: 'drive' },
      { Name: 'r2-assets', Type: 's3' },
      { Name: 'ignored-sftp', Type: 'sftp' },
    ]);
    if (args[0] === 'lsd') return '';
    if (args[0] === 'about') return JSON.stringify({ total: 1000, used: 400, free: 600 });
    throw new Error('unexpected command');
  };
  try {
    const result = await listStorageProviders({ env, runCommand });
    assert.deepEqual(result.providers.map((provider) => provider.id), [
      'local', 'rclone:drive-primary', 'rclone:drive-archive', 'rclone:r2-assets',
    ]);
    assert.equal(result.providers[1].quota.free, 600);
    assert.equal(JSON.stringify(result).includes('private description'), false);
    assert.equal(result.policy.deletesEnabled, false);
    assert.equal(result.policy.syncEnabled, false);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('local-to-local copy writes a SHA-256 receipt and refuses to overwrite', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'tsm-storage-copy-'));
  const env = { TSM_STORAGE_ENABLED: '1', TSM_STORAGE_LOCAL_ROOT: root, TSM_HOST: '127.0.0.1' };
  await mkdir(path.join(root, 'source'), { recursive: true });
  await writeFile(path.join(root, 'source', 'terrain.bin'), Buffer.from('source terrain bytes'));
  const calls = [];
  const runCommand = async (args) => {
    calls.push(args);
    if (args[0] === 'listremotes') return '[]';
    if (args[0] === 'copyto') {
      await mkdir(path.dirname(args.at(-1)), { recursive: true });
      await copyFile(args.at(-2), args.at(-1));
      return '';
    }
    throw new Error('unexpected command: ' + args[0]);
  };
  try {
    const receipt = await copyStorageFile({
      sourceProvider: 'local',
      sourcePath: 'source/terrain.bin',
      destinationProvider: 'local',
      destinationPath: 'archive/terrain.bin',
    }, { env, runCommand });
    assert.equal(receipt.status, 'verified');
    assert.match(receipt.sourceSha256, /^[a-f0-9]{64}$/);
    assert.equal(receipt.sourceSha256, receipt.destinationSha256);
    assert.equal(await readFile(path.join(root, 'archive', 'terrain.bin'), 'utf8'), 'source terrain bytes');
    const audit = await readFile(path.join(root, '.tsm-storage-audit', 'operations.jsonl'), 'utf8');
    assert.match(audit, new RegExp(receipt.operationId));
    await assert.rejects(
      copyStorageFile({
        sourceProvider: 'local',
        sourcePath: 'source/terrain.bin',
        destinationProvider: 'local',
        destinationPath: 'archive/terrain.bin',
      }, { env, runCommand }),
      (error) => error.code === 'STORAGE_DESTINATION_EXISTS',
    );
    assert.equal(calls.filter((args) => args[0] === 'copyto').length, 1);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('local destination publication rejects a concurrent create without overwriting it', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'tsm-storage-race-'));
  const env = { TSM_STORAGE_ENABLED: '1', TSM_STORAGE_LOCAL_ROOT: root, TSM_HOST: '127.0.0.1' };
  const sourceDirectory = path.join(root, 'source');
  const destinationDirectory = path.join(root, 'archive');
  const destinationFile = path.join(destinationDirectory, 'terrain.bin');
  await mkdir(sourceDirectory, { recursive: true });
  await writeFile(path.join(sourceDirectory, 'terrain.bin'), 'source bytes');
  const runCommand = async (args) => {
    if (args[0] === 'listremotes') return '[]';
    if (args[0] === 'copyto') {
      await mkdir(destinationDirectory, { recursive: true });
      // Simulate another process winning the final destination after TSM's
      // initial preflight but before the verified staging file is published.
      await writeFile(destinationFile, 'concurrent writer bytes', { flag: 'wx' });
      await copyFile(args.at(-2), args.at(-1));
      return '';
    }
    throw new Error('unexpected command: ' + args[0]);
  };
  try {
    await assert.rejects(
      copyStorageFile({
        sourceProvider: 'local',
        sourcePath: 'source/terrain.bin',
        destinationProvider: 'local',
        destinationPath: 'archive/terrain.bin',
      }, { env, runCommand }),
      (error) => error.code === 'STORAGE_DESTINATION_EXISTS' && error.status === 409,
    );
    assert.equal(await readFile(destinationFile, 'utf8'), 'concurrent writer bytes');
    const remaining = await readdir(destinationDirectory);
    assert.deepEqual(remaining, ['terrain.bin']);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('remote destination preflight rejects existing objects and permits absent names', async () => {
  const remotes = parseRcloneRemotes(JSON.stringify([{ Name: 'drive-primary', Type: 'drive' }]));
  const config = getStorageConfig({
    TSM_STORAGE_ENABLED: '1',
    TSM_STORAGE_LOCAL_ROOT: '/tmp/tsm-storage-test',
    TSM_HOST: '127.0.0.1',
  });
  const existing = async (args) => {
    assert.deepEqual(args.slice(0, 2), ['lsjson', 'drive-primary:archive']);
    return JSON.stringify([{ Name: 'existing.tif', IsDir: false, Size: 12 }]);
  };
  await assert.rejects(
    assertRemoteDestinationAbsent('rclone:drive-primary', 'archive/existing.tif', remotes, config, existing),
    (error) => error.code === 'STORAGE_DESTINATION_EXISTS',
  );
  const absent = async () => JSON.stringify([{ Name: 'other.tif', IsDir: false, Size: 8 }]);
  await assert.doesNotReject(
    assertRemoteDestinationAbsent('rclone:drive-primary', 'archive/new.tif', remotes, config, absent),
  );
});

test('local path resolution rejects parent-directory symlinks that escape the offline root', async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'tsm-storage-root-'));
  const outside = await mkdtemp(path.join(os.tmpdir(), 'tsm-storage-outside-'));
  const env = { TSM_STORAGE_ENABLED: '1', TSM_STORAGE_LOCAL_ROOT: root, TSM_HOST: '127.0.0.1' };
  await writeFile(path.join(outside, 'outside.bin'), 'must not be copied');
  try {
    await symlink(outside, path.join(root, 'escape'), 'dir');
  } catch (error) {
    await rm(root, { recursive: true, force: true });
    await rm(outside, { recursive: true, force: true });
    if (['EPERM', 'EACCES', 'ENOSYS'].includes(error?.code)) return t.skip('symlink creation is not permitted on this runner');
    throw error;
  }
  const runCommand = async (args) => {
    if (args[0] === 'listremotes') return '[]';
    throw new Error('copy must not be reached');
  };
  try {
    await assert.rejects(
      copyStorageFile({
        sourceProvider: 'local',
        sourcePath: 'escape/outside.bin',
        destinationProvider: 'local',
        destinationPath: 'safe/outside.bin',
      }, { env, runCommand }),
      (error) => error.code === 'STORAGE_PATH_INVALID',
    );
  } finally {
    await rm(root, { recursive: true, force: true });
    await rm(outside, { recursive: true, force: true });
  }
});

test('audit receipt writer refuses symlink targets and preserves the external file', async (t) => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'tsm-storage-audit-root-'));
  const outside = await mkdtemp(path.join(os.tmpdir(), 'tsm-storage-audit-outside-'));
  const auditDirectory = path.join(root, '.tsm-storage-audit');
  await mkdir(auditDirectory, { recursive: true });
  const outsideFile = path.join(outside, 'operations.jsonl');
  await writeFile(outsideFile, 'external sentinel\n');
  try {
    await symlink(outsideFile, path.join(auditDirectory, 'operations.jsonl'), 'file');
  } catch (error) {
    await rm(root, { recursive: true, force: true });
    await rm(outside, { recursive: true, force: true });
    if (['EPERM', 'EACCES', 'ENOSYS'].includes(error?.code)) return t.skip('symlink creation is not permitted on this runner');
    throw error;
  }
  const env = { TSM_STORAGE_ENABLED: '1', TSM_STORAGE_LOCAL_ROOT: root, TSM_HOST: '127.0.0.1' };
  await mkdir(path.join(root, 'source'), { recursive: true });
  await writeFile(path.join(root, 'source', 'terrain.bin'), 'source bytes');
  const runCommand = async (args) => {
    if (args[0] === 'listremotes') return '[]';
    if (args[0] === 'copyto') {
      await mkdir(path.dirname(args.at(-1)), { recursive: true });
      await copyFile(args.at(-2), args.at(-1));
      return '';
    }
    throw new Error('unexpected command: ' + args[0]);
  };
  try {
    await assert.rejects(
      copyStorageFile({
        sourceProvider: 'local',
        sourcePath: 'source/terrain.bin',
        destinationProvider: 'local',
        destinationPath: 'archive/terrain.bin',
      }, { env, runCommand }),
      (error) => error.code === 'STORAGE_AUDIT_PATH_INVALID',
    );
    assert.equal(await readFile(outsideFile, 'utf8'), 'external sentinel\n');
  } finally {
    await rm(root, { recursive: true, force: true });
    await rm(outside, { recursive: true, force: true });
  }
});

test('configured cloud remote count is bounded', () => {
  const many = Array.from({ length: 17 }, (_, index) => ({ Name: 'drive-' + index, Type: 'drive' }));
  assert.throws(() => parseRcloneRemotes(JSON.stringify(many)), /16/);
});


test('local provider reports the actual offline filesystem capacity', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'tsm-storage-capacity-'));
  const env = { TSM_STORAGE_ENABLED: '1', TSM_STORAGE_LOCAL_ROOT: root, TSM_HOST: '127.0.0.1' };
  try {
    let filesystemCapacity;
    try {
      const stats = await statfs(root);
      const blockSize = Number(stats.bsize);
      filesystemCapacity = [Number(stats.blocks) * blockSize,
        (Number(stats.blocks) - Number(stats.bfree)) * blockSize,
        Number(stats.bavail) * blockSize];
    } catch {
      filesystemCapacity = null;
    }
    const result = await listStorageProviders({
      env,
      runCommand: async (args) => {
        if (args[0] === 'listremotes') return '[]';
        throw new Error('unexpected command: ' + args[0]);
      },
    });
    const local = result.providers.find((provider) => provider.id === 'local');
    assert.ok(local);
    const capacityIsRepresentable = filesystemCapacity?.every((value) => Number.isSafeInteger(value) && value >= 0) === true;
    if (capacityIsRepresentable) {
      assert.ok(local.quota);
      assert.equal(local.quota.total, filesystemCapacity[0]);
      assert.ok(local.quota.used >= 0 && local.quota.free >= 0);
      assert.ok(local.quota.used + local.quota.free <= local.quota.total);
      assert.ok(Math.abs(local.quota.free - filesystemCapacity[2]) <= 64 * 1024 * 1024);
    } else {
      assert.equal(local.quota, null);
    }
    assert.equal(result.policy.maxConcurrentTransfers, 1);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('storage copy admission rejects concurrent transfers and releases its slot', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'tsm-storage-concurrency-'));
  const env = { TSM_STORAGE_ENABLED: '1', TSM_STORAGE_LOCAL_ROOT: root, TSM_HOST: '127.0.0.1' };
  await mkdir(path.join(root, 'source'), { recursive: true });
  await writeFile(path.join(root, 'source', 'terrain.bin'), Buffer.from('bounded transfer bytes'));
  let releaseCopy;
  let signalCopyStarted;
  const copyGate = new Promise((resolve) => { releaseCopy = resolve; });
  const copyStarted = new Promise((resolve) => { signalCopyStarted = resolve; });
  let copyCount = 0;
  const runCommand = async (args) => {
    if (args[0] === 'listremotes') return '[]';
    if (args[0] === 'copyto') {
      copyCount += 1;
      if (copyCount > 1) throw Object.assign(new Error('concurrent copy reached the transfer engine'), { code: 'UNEXPECTED_CONCURRENT_COPY' });
      signalCopyStarted();
      await copyGate;
      await mkdir(path.dirname(args.at(-1)), { recursive: true });
      await copyFile(args.at(-2), args.at(-1));
      return '';
    }
    throw new Error('unexpected command: ' + args[0]);
  };
  const input = {
    sourceProvider: 'local',
    sourcePath: 'source/terrain.bin',
    destinationProvider: 'local',
    destinationPath: 'archive/terrain.bin',
  };
  try {
    const first = copyStorageFile(input, { env, runCommand });
    await copyStarted;
    await assert.rejects(
      copyStorageFile(input, { env, runCommand }),
      (error) => error.code === 'STORAGE_TRANSFER_BUSY' && error.status === 429,
    );
    releaseCopy();
    const receipt = await first;
    assert.equal(receipt.status, 'verified');
    assert.equal(copyCount, 1);
  } finally {
    releaseCopy();
    await rm(root, { recursive: true, force: true });
  }
});
