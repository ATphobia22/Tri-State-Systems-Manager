import { execFile, spawn } from 'node:child_process';
import { promisify } from 'node:util';
import { constants as fsConstants, createReadStream } from 'node:fs';
import { link, lstat, mkdir, open, realpath, readdir, statfs, unlink } from 'node:fs/promises';
import path from 'node:path';
import { createHash, randomUUID } from 'node:crypto';

const execFileAsync = promisify(execFile);
const MAX_REMOTE_LIST_BYTES = 2 * 1024 * 1024;
const DEFAULT_MAX_TRANSFER_BYTES = 5 * 1024 * 1024 * 1024;
const MAX_ALLOWED_TRANSFER_BYTES = 100 * 1024 * 1024 * 1024;
const MAX_CLOUD_REMOTES = 16;
const MAX_CONCURRENT_STORAGE_TRANSFERS = 1;
let activeStorageTransfers = 0;
const REMOTE_NAME = /^[A-Za-z0-9_][A-Za-z0-9_.+@ -]{0,127}$/;

function acquireStorageTransfer() {
  if (activeStorageTransfers >= MAX_CONCURRENT_STORAGE_TRANSFERS) {
    throw new StorageError('STORAGE_TRANSFER_BUSY', 'A storage copy is already in progress. Retry after it completes.', 429);
  }
  activeStorageTransfers += 1;
  let released = false;
  return () => {
    if (released) return;
    released = true;
    activeStorageTransfers -= 1;
  };
}

export class StorageError extends Error {
  constructor(code, message, status = 400) {
    super(message);
    this.name = 'StorageError';
    this.code = code;
    this.status = status;
  }
}

function isLoopback(host) {
  return ['127.0.0.1', '::1', '[::1]', 'localhost'].includes(String(host).trim().toLowerCase());
}

export function getStorageConfig(env = process.env) {
  if (String(env.TSM_STORAGE_ENABLED || '').toLowerCase() !== '1') {
    throw new StorageError('STORAGE_DISABLED', 'TSM storage management is not enabled.', 503);
  }
  const root = String(env.TSM_STORAGE_LOCAL_ROOT || '').trim();
  if (!root || !path.isAbsolute(root)) {
    throw new StorageError('STORAGE_CONFIGURATION_INVALID', 'TSM_STORAGE_LOCAL_ROOT must be an absolute path.', 503);
  }
  const host = String(env.TSM_HOST || '0.0.0.0');
  const loopback = isLoopback(host);
  const allowRemote = String(env.TSM_STORAGE_ALLOW_REMOTE || '').toLowerCase() === '1';
  if (!loopback && !allowRemote) {
    throw new StorageError('STORAGE_LOOPBACK_REQUIRED', 'Storage management requires a loopback bind unless TSM_STORAGE_ALLOW_REMOTE=1 is explicitly set.', 403);
  }
  if (!loopback && ['disabled', ''].includes(String(env.TSM_AUTH_MODE || '').toLowerCase())) {
    throw new StorageError('STORAGE_REMOTE_AUTH_REQUIRED', 'Remote storage management requires OIDC authentication.', 403);
  }
  const rcloneConfig = String(env.TSM_RCLONE_CONFIG || '').trim();
  if (rcloneConfig && !path.isAbsolute(rcloneConfig)) {
    throw new StorageError('STORAGE_CONFIGURATION_INVALID', 'TSM_RCLONE_CONFIG must be an absolute path.', 503);
  }
  const configuredLimit = env.TSM_STORAGE_MAX_TRANSFER_BYTES === undefined
    ? DEFAULT_MAX_TRANSFER_BYTES
    : Number(env.TSM_STORAGE_MAX_TRANSFER_BYTES);
  if (!Number.isSafeInteger(configuredLimit) || configuredLimit < 1 || configuredLimit > MAX_ALLOWED_TRANSFER_BYTES) {
    throw new StorageError('STORAGE_CONFIGURATION_INVALID', 'TSM_STORAGE_MAX_TRANSFER_BYTES must be an integer between 1 byte and 100 GiB.', 503);
  }
  return {
    localRoot: path.resolve(root),
    rcloneBin: String(env.TSM_RCLONE_BIN || 'rclone').trim() || 'rclone',
    rcloneConfig: rcloneConfig || null,
    maxTransferBytes: configuredLimit,
    allowRemote,
    host,
  };
}

export function normalizeStoragePath(value) {
  if (typeof value !== 'string' || value.length === 0 || value.length > 1024 || value.includes('\0') || value.includes('\\')) {
    throw new StorageError('STORAGE_PATH_INVALID', 'Storage path must be a non-empty relative path using forward slashes.');
  }
  if (value.startsWith('/') || /^[A-Za-z]:/.test(value) || value.includes(':')) {
    throw new StorageError('STORAGE_PATH_INVALID', 'Absolute paths and remote prefixes are not accepted in storage path fields.');
  }
  const segments = value.split('/');
  if (segments.some((segment) => !segment || segment === '.' || segment === '..' || segment.startsWith('-'))) {
    throw new StorageError('STORAGE_PATH_INVALID', 'Storage path contains an empty, dot, parent, or option-like segment.');
  }
  return segments.join('/');
}

export function parseRcloneRemotes(raw) {
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch {
    throw new StorageError('STORAGE_REMOTE_LIST_INVALID', 'rclone returned an invalid remote list.', 502);
  }
  if (!Array.isArray(parsed)) {
    throw new StorageError('STORAGE_REMOTE_LIST_INVALID', 'rclone remote list must be a JSON array.', 502);
  }
  const seen = new Set();
  const remotes = [];
  for (const entry of parsed) {
    const name = entry?.Name;
    const type = entry?.Type;
    if (typeof name !== 'string' || !REMOTE_NAME.test(name) || name.endsWith(' ') || seen.has(name)) {
      throw new StorageError('STORAGE_REMOTE_NAME_INVALID', 'rclone returned an invalid or duplicate remote name.', 502);
    }
    seen.add(name);
    if (type === 'drive') remotes.push({ id: 'rclone:' + name, name, type, kind: 'google-drive' });
    if (type === 's3') remotes.push({ id: 'rclone:' + name, name, type, kind: 's3-compatible' });
  }
  if (remotes.length > MAX_CLOUD_REMOTES) {
    throw new StorageError('STORAGE_REMOTE_LIMIT_EXCEEDED', `At most ${MAX_CLOUD_REMOTES} Drive/S3 remotes may be exposed to TSM.`, 413);
  }
  return remotes;
}

export function buildProviderPath(providerId, relativePath, remotes) {
  const normalized = normalizeStoragePath(relativePath);
  if (typeof providerId !== 'string' || !providerId.startsWith('rclone:')) {
    throw new StorageError('STORAGE_PROVIDER_INVALID', 'A configured cloud provider is required for an rclone path.');
  }
  const remote = remotes.find((item) => item.id === providerId);
  if (!remote) throw new StorageError('STORAGE_PROVIDER_INVALID', 'Requested storage provider is not in the configured allow-list.', 404);
  return remote.name + ':' + normalized;
}

export function buildCopyArguments(sourcePath, destinationPath, maxTransferBytes = DEFAULT_MAX_TRANSFER_BYTES) {
  return [
    'copyto',
    '--immutable',
    '--checksum',
    '--transfers', '1',
    '--checkers', '2',
    '--retries', '3',
    '--low-level-retries', '10',
    '--max-transfer', String(maxTransferBytes),
    '--contimeout', '30s',
    '--timeout', '30m',
    '--log-level', 'ERROR',
    '--',
    sourcePath,
    destinationPath,
  ];
}

function rcloneArgs(args, config) {
  return [...(config.rcloneConfig ? ['--config', config.rcloneConfig] : []), ...args];
}

async function runRclone(args, config, options = {}) {
  try {
    const result = await execFileAsync(config.rcloneBin, rcloneArgs(args, config), {
      encoding: 'utf8',
      timeout: options.timeoutMs ?? 30_000,
      maxBuffer: options.maxBuffer || MAX_REMOTE_LIST_BYTES,
      windowsHide: true,
    });
    return result.stdout;
  } catch {
    throw new StorageError('STORAGE_PROVIDER_OPERATION_FAILED', 'Storage provider operation failed. Provider output and credentials were withheld.', 502);
  }
}

async function ensureLocalRoot(config) {
  await mkdir(config.localRoot, { recursive: true, mode: 0o700 });
  const info = await lstat(config.localRoot);
  if (!info.isDirectory() || info.isSymbolicLink()) {
    throw new StorageError('STORAGE_LOCAL_ROOT_INVALID', 'The configured local storage root must be a real directory, not a symbolic link.', 503);
  }
  return realpath(config.localRoot);
}

function isWithin(root, candidate) {
  const relative = path.relative(root, candidate);
  return relative !== '' && relative !== '..' && !relative.startsWith('..' + path.sep) && !path.isAbsolute(relative);
}

async function resolveLocalFile(config, relativePath) {
  const root = await ensureLocalRoot(config);
  const normalized = normalizeStoragePath(relativePath);
  const candidate = path.resolve(root, ...normalized.split('/'));
  if (!isWithin(root, candidate)) throw new StorageError('STORAGE_PATH_INVALID', 'Local path escapes the configured storage root.');
  const info = await lstat(candidate);
  if (!info.isFile() || info.isSymbolicLink()) {
    throw new StorageError('STORAGE_FILE_REQUIRED', 'Only regular files can be transferred.', 400);
  }
  const actual = await realpath(candidate);
  if (!isWithin(root, actual)) throw new StorageError('STORAGE_PATH_INVALID', 'Local file resolves outside the configured storage root.');
  return { absolutePath: actual, size: info.size };
}

async function prepareLocalDestination(config, relativePath) {
  const root = await ensureLocalRoot(config);
  const normalized = normalizeStoragePath(relativePath);
  const candidate = path.resolve(root, ...normalized.split('/'));
  if (!isWithin(root, candidate)) throw new StorageError('STORAGE_PATH_INVALID', 'Local destination escapes the configured storage root.');
  const parent = path.dirname(candidate);
  await mkdir(parent, { recursive: true, mode: 0o700 });
  const actualParent = await realpath(parent);
  if (actualParent !== root && !isWithin(root, actualParent)) {
    throw new StorageError('STORAGE_PATH_INVALID', 'Local destination parent resolves outside the configured storage root.');
  }
  const destinationPath = path.join(actualParent, path.basename(candidate));
  try {
    const existing = await lstat(destinationPath);
    if (existing.isSymbolicLink() || !existing.isFile()) {
      throw new StorageError('STORAGE_DESTINATION_EXISTS', 'Destination already exists or is not a regular file.', 409);
    }
    throw new StorageError('STORAGE_DESTINATION_EXISTS', 'Destination already exists; overwrite is disabled.', 409);
  } catch (error) {
    if (error instanceof StorageError) throw error;
    if (error?.code !== 'ENOENT') throw new StorageError('STORAGE_LOCAL_DESTINATION_FAILED', 'Local destination could not be inspected.', 500);
  }
  // Stage beside the final path so publication is a same-volume, exclusive
  // hard-link operation. The final name is never opened for writing by rclone.
  const stagingPath = path.join(actualParent, '.' + path.basename(candidate) + '.tsm-' + randomUUID() + '.partial');
  return { destinationPath, stagingPath };
}

async function hashLocalFile(filePath, maxBytes) {
  const hash = createHash('sha256');
  let bytes = 0;
  for await (const chunk of createReadStream(filePath)) {
    bytes += chunk.length;
    if (bytes > maxBytes) throw new StorageError('STORAGE_TRANSFER_LIMIT_EXCEEDED', 'File exceeds the configured transfer limit.', 413);
    hash.update(chunk);
  }
  return { sha256: hash.digest('hex'), bytes };
}

async function hashRemoteFile(remotePath, config) {
  return new Promise((resolve, reject) => {
    const hash = createHash('sha256');
    let bytes = 0;
    let settled = false;
    const child = spawn(config.rcloneBin, rcloneArgs(['cat', remotePath], config), {
      windowsHide: true,
      stdio: ['ignore', 'pipe', 'ignore'],
    });
    const finish = (error, result) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (error) reject(error);
      else resolve(result);
    };
    const timer = setTimeout(() => {
      child.kill();
      finish(new StorageError('STORAGE_HASH_TIMEOUT', 'Storage verification exceeded its time limit.', 504));
    }, 30 * 60 * 1000);
    timer.unref?.();
    child.stdout.on('data', (chunk) => {
      bytes += chunk.length;
      if (bytes > config.maxTransferBytes) {
        child.kill();
        finish(new StorageError('STORAGE_TRANSFER_LIMIT_EXCEEDED', 'File exceeds the configured transfer limit.', 413));
        return;
      }
      hash.update(chunk);
    });
    child.on('error', () => finish(new StorageError('STORAGE_HASH_FAILED', 'Could not stream storage object for SHA-256 verification.', 502)));
    child.on('close', (code) => {
      if (code === 0) finish(null, { sha256: hash.digest('hex'), bytes });
      else finish(new StorageError('STORAGE_HASH_FAILED', 'Could not stream storage object for SHA-256 verification.', 502));
    });
  });
}

async function getRemoteFileSize(remotePath, config, runCommand) {
  const raw = await runCommand(['lsjson', remotePath, '--stat'], config, { timeoutMs: 30_000, maxBuffer: 256 * 1024 });
  let metadata;
  try { metadata = JSON.parse(raw); } catch { throw new StorageError('STORAGE_REMOTE_METADATA_INVALID', 'Remote file metadata is invalid.', 502); }
  const size = Number(metadata?.Size);
  if (metadata?.IsDir === true || !Number.isSafeInteger(size) || size < 0) {
    throw new StorageError('STORAGE_FILE_REQUIRED', 'Only a single regular file can be transferred.', 400);
  }
  return size;
}

export async function assertRemoteDestinationAbsent(providerId, relativePath, remotes, config, runCommand = runRclone) {
  const remote = remotes.find((item) => item.id === providerId);
  if (!remote) throw new StorageError('STORAGE_PROVIDER_INVALID', 'Destination provider is not in the configured allow-list.', 404);
  const normalized = normalizeStoragePath(relativePath);
  const segments = normalized.split('/');
  const fileName = segments.pop();
  const parentPath = segments.join('/');
  const parentRemote = parentPath ? buildProviderPath(providerId, parentPath, remotes) : remote.name + ':';
  const raw = await runCommand(['lsjson', parentRemote, '--files-only', '--max-depth', '1'], config, {
    timeoutMs: 30_000,
    maxBuffer: MAX_REMOTE_LIST_BYTES,
  });
  let entries;
  try { entries = JSON.parse(raw); } catch { throw new StorageError('STORAGE_REMOTE_LIST_INVALID', 'Destination directory listing is invalid.', 502); }
  if (!Array.isArray(entries)) throw new StorageError('STORAGE_REMOTE_LIST_INVALID', 'Destination directory listing must be an array.', 502);
  if (entries.some((item) => item?.Name === fileName || item?.Path === fileName)) {
    throw new StorageError('STORAGE_DESTINATION_EXISTS', 'Remote destination already exists; overwrite is disabled.', 409);
  }
}

async function hashStorageFile(providerId, relativePath, remotes, config, runCommand) {
  if (providerId === 'local') {
    const local = await resolveLocalFile(config, relativePath);
    if (local.size > config.maxTransferBytes) throw new StorageError('STORAGE_TRANSFER_LIMIT_EXCEEDED', 'File exceeds the configured transfer limit.', 413);
    return hashLocalFile(local.absolutePath, config.maxTransferBytes);
  }
  const remotePath = buildProviderPath(providerId, relativePath, remotes);
  const size = await getRemoteFileSize(remotePath, config, runCommand);
  if (size > config.maxTransferBytes) throw new StorageError('STORAGE_TRANSFER_LIMIT_EXCEEDED', 'File exceeds the configured transfer limit.', 413);
  const hashed = await hashRemoteFile(remotePath, config);
  if (hashed.bytes !== size) throw new StorageError('STORAGE_SOURCE_CHANGED', 'Remote file size changed during SHA-256 verification.', 409);
  return hashed;
}

async function appendReceipt(config, receipt) {
  const root = await ensureLocalRoot(config);
  const auditDir = path.join(root, '.tsm-storage-audit');
  await mkdir(auditDir, { recursive: true, mode: 0o700 });
  const auditDirectoryInfo = await lstat(auditDir);
  if (!auditDirectoryInfo.isDirectory() || auditDirectoryInfo.isSymbolicLink()) {
    throw new StorageError('STORAGE_AUDIT_PATH_INVALID', 'Storage audit directory must be a real directory.', 500);
  }
  const actualAuditDir = await realpath(auditDir);
  if (actualAuditDir !== root && !isWithin(root, actualAuditDir)) {
    throw new StorageError('STORAGE_AUDIT_PATH_INVALID', 'Storage audit directory escaped the local root.', 500);
  }
  const auditFile = path.join(actualAuditDir, 'operations.jsonl');
  const flags = fsConstants.O_WRONLY | fsConstants.O_CREAT | fsConstants.O_APPEND |
    (fsConstants.O_NOFOLLOW ?? 0);
  let handle;
  try {
    // Open the final file without following a symlink where the platform
    // supports O_NOFOLLOW. Validate the opened inode and canonical path before
    // writing, avoiding the lstat-then-appendFile time-of-check/time-of-use gap.
    handle = await open(auditFile, flags, 0o600);
    const [openedInfo, pathInfo, actualAuditFile] = await Promise.all([
      handle.stat(),
      lstat(auditFile),
      realpath(auditFile),
    ]);
    if (!openedInfo.isFile() || !pathInfo.isFile() || pathInfo.isSymbolicLink()) {
      throw new StorageError('STORAGE_AUDIT_PATH_INVALID', 'Storage audit target must be a regular file.', 500);
    }
    if (openedInfo.dev !== pathInfo.dev || openedInfo.ino !== pathInfo.ino ||
        (Number.isFinite(openedInfo.nlink) && openedInfo.nlink > 1) ||
        path.dirname(actualAuditFile) !== actualAuditDir || !isWithin(root, actualAuditFile)) {
      throw new StorageError('STORAGE_AUDIT_PATH_INVALID', 'Storage audit target changed or resolves outside the local root.', 500);
    }
    await handle.chmod(0o600);
    await handle.writeFile(JSON.stringify(receipt) + '\n', { encoding: 'utf8' });
    await handle.sync();
  } catch (error) {
    if (error instanceof StorageError) throw error;
    if (error?.code === 'ELOOP' || error?.code === 'EMLINK') {
      throw new StorageError('STORAGE_AUDIT_PATH_INVALID', 'Storage audit target must not be a symbolic or multiply-linked file.', 500);
    }
    throw new StorageError('STORAGE_AUDIT_WRITE_FAILED', 'Storage operation receipt could not be safely appended.', 500);
  } finally {
    await handle?.close().catch(() => {});
  }
}

export async function listStorageProviders({ env = process.env, runCommand = runRclone } = {}) {
  const config = getStorageConfig(env);
  await ensureLocalRoot(config);
  const raw = await runCommand(['listremotes', '--json'], config, { timeoutMs: 20_000 });
  const remotes = parseRcloneRemotes(raw);
  let localQuota = null;
  try {
    const filesystem = await statfs(config.localRoot);
    const blockSize = Number(filesystem.bsize);
    const total = Number(filesystem.blocks) * blockSize;
    const used = (Number(filesystem.blocks) - Number(filesystem.bfree)) * blockSize;
    const free = Number(filesystem.bavail) * blockSize;
    if ([total, used, free].every((value) => Number.isSafeInteger(value) && value >= 0)) {
      localQuota = { total, used, free };
    }
  } catch {
    // Capacity reporting is advisory; local file operations remain available.
    localQuota = null;
  }
  const cloud = await Promise.all(remotes.map(async (remote) => {
    let connection = 'unverified';
    try {
      await runCommand(['lsd', remote.name + ':', '--max-depth', '1'], config, { timeoutMs: 30_000 });
      connection = 'reachable';
    } catch {
      connection = 'unavailable';
    }
    let quota = null;
    try {
      const rawQuota = await runCommand(['about', remote.name + ':', '--json'], config, { timeoutMs: 30_000, maxBuffer: 64 * 1024 });
      const value = JSON.parse(rawQuota);
      quota = Object.fromEntries(['total', 'used', 'free', 'trashed', 'other', 'objects']
        .filter((key) => Number.isSafeInteger(value?.[key]) && value[key] >= 0)
        .map((key) => [key, value[key]]));
    } catch {
      quota = null;
    }
    return { ...remote, connection, quota };
  }));
  return {
    enabled: true,
    providers: [
      { id: 'local', kind: 'local', name: 'Local offline storage', connection: 'reachable', quota: localQuota },
      ...cloud,
    ],
    policy: {
      operation: 'single-file-copy',
      destinationOverwrite: false,
      sha256Verification: true,
      deletesEnabled: false,
      syncEnabled: false,
      maximumTransferBytes: config.maxTransferBytes,
      maxConcurrentTransfers: MAX_CONCURRENT_STORAGE_TRANSFERS,
    },
  };
}

export async function listStoragePath(providerId, relativePath = '', { env = process.env, runCommand = runRclone } = {}) {
  const config = getStorageConfig(env);
  const remotes = parseRcloneRemotes(await runCommand(['listremotes', '--json'], config, { timeoutMs: 20_000 }));
  if (providerId === 'local') {
    const root = await ensureLocalRoot(config);
    const directory = relativePath ? path.resolve(root, ...normalizeStoragePath(relativePath).split('/')) : root;
    if (directory !== root && !isWithin(root, directory)) throw new StorageError('STORAGE_PATH_INVALID', 'Local path escapes the configured storage root.');
    const actual = await realpath(directory);
    if (actual !== root && !isWithin(root, actual)) throw new StorageError('STORAGE_PATH_INVALID', 'Local directory resolves outside the configured storage root.');
    const entries = await readdir(actual, { withFileTypes: true });
    const visibleEntries = entries.filter((entry) => !entry.isSymbolicLink() && !(relativePath === '' && entry.name === '.tsm-storage-audit') && !/\.tsm-[0-9a-f-]{36}\.partial$/i.test(entry.name));
    const output = [];
    for (const entry of visibleEntries.slice(0, 500)) {
      const full = path.join(actual, entry.name);
      const info = await lstat(full);
      output.push({ name: entry.name, isDirectory: info.isDirectory(), size: info.isFile() ? info.size : null, modifiedAt: info.mtime.toISOString() });
    }
    return { providerId, path: relativePath, entries: output, truncated: visibleEntries.length > output.length };
  }
  const remote = remotes.find((item) => item.id === providerId);
  if (!remote) throw new StorageError('STORAGE_PROVIDER_INVALID', 'Requested storage provider is not in the configured allow-list.', 404);
  const remotePath = relativePath ? buildProviderPath(providerId, relativePath, remotes) : remote.name + ':';
  const raw = await runCommand(['lsjson', remotePath, '--max-depth', '1'], config, { timeoutMs: 30_000, maxBuffer: MAX_REMOTE_LIST_BYTES });
  let entries;
  try { entries = JSON.parse(raw); } catch { throw new StorageError('STORAGE_REMOTE_LIST_INVALID', 'Remote directory listing is invalid.', 502); }
  if (!Array.isArray(entries)) throw new StorageError('STORAGE_REMOTE_LIST_INVALID', 'Remote directory listing must be an array.', 502);
  return {
    providerId,
    path: relativePath,
    entries: entries.slice(0, 500).map((item) => ({
      name: String(item.Name || item.Path || ''),
      isDirectory: item.IsDir === true,
      size: Number.isSafeInteger(item.Size) && item.Size >= 0 ? item.Size : null,
      modifiedAt: typeof item.ModTime === 'string' ? item.ModTime : null,
    })),
    truncated: entries.length > 500,
  };
}

export async function copyStorageFile(input, { env = process.env, runCommand = runRclone } = {}) {
  const releaseTransfer = acquireStorageTransfer();
  try {
    const config = getStorageConfig(env);
    const sourcePath = normalizeStoragePath(input?.sourcePath);
    const destinationPath = normalizeStoragePath(input?.destinationPath);
    const remotes = parseRcloneRemotes(await runCommand(['listremotes', '--json'], config, { timeoutMs: 20_000 }));
    const sourceProvider = String(input?.sourceProvider || '');
    const destinationProvider = String(input?.destinationProvider || '');
    if (sourceProvider !== 'local' && !remotes.some((remote) => remote.id === sourceProvider)) {
      throw new StorageError('STORAGE_PROVIDER_INVALID', 'Source provider is not configured.', 404);
    }
    if (destinationProvider !== 'local' && !remotes.some((remote) => remote.id === destinationProvider)) {
      throw new StorageError('STORAGE_PROVIDER_INVALID', 'Destination provider is not configured.', 404);
    }
    if (sourceProvider === destinationProvider && sourcePath === destinationPath) {
      throw new StorageError('STORAGE_COPY_IDENTITY', 'Source and destination must be different paths.', 400);
    }

    let sourceRclonePath;
    if (sourceProvider === 'local') {
      const local = await resolveLocalFile(config, sourcePath);
      if (local.size > config.maxTransferBytes) throw new StorageError('STORAGE_TRANSFER_LIMIT_EXCEEDED', 'File exceeds the configured transfer limit.', 413);
      sourceRclonePath = local.absolutePath;
    } else {
      sourceRclonePath = buildProviderPath(sourceProvider, sourcePath, remotes);
      const size = await getRemoteFileSize(sourceRclonePath, config, runCommand);
      if (size > config.maxTransferBytes) throw new StorageError('STORAGE_TRANSFER_LIMIT_EXCEEDED', 'File exceeds the configured transfer limit.', 413);
    }

    let destinationRclonePath;
    let localDestination = null;
    if (destinationProvider === 'local') {
      localDestination = await prepareLocalDestination(config, destinationPath);
      destinationRclonePath = localDestination.stagingPath;
    } else {
      destinationRclonePath = buildProviderPath(destinationProvider, destinationPath, remotes);
      await assertRemoteDestinationAbsent(destinationProvider, destinationPath, remotes, config, runCommand);
    }

    const sourceHash = await hashStorageFile(sourceProvider, sourcePath, remotes, config, runCommand);
    const operationId = randomUUID();
    try {
      await runCommand(buildCopyArguments(sourceRclonePath, destinationRclonePath, config.maxTransferBytes), config, { timeoutMs: 0, maxBuffer: 256 * 1024 });

      if (localDestination) {
        // Verify staged bytes before publishing. link() is atomic and fails
        // with EEXIST if another process created the final path after preflight.
        const stagedHash = await hashLocalFile(localDestination.stagingPath, config.maxTransferBytes);
        if (stagedHash.sha256 !== sourceHash.sha256 || stagedHash.bytes !== sourceHash.bytes) {
          const failedReceipt = {
            operationId,
            completedAt: new Date().toISOString(),
            source: { providerId: sourceProvider, path: sourcePath },
            destination: { providerId: destinationProvider, path: destinationPath },
            bytes: sourceHash.bytes,
            sourceSha256: sourceHash.sha256,
            destinationSha256: stagedHash.sha256,
            status: 'verification_failed',
            verification: 'sha256',
          };
          await appendReceipt(config, failedReceipt);
          throw new StorageError('STORAGE_VERIFICATION_FAILED', 'Staged local object did not match the source SHA-256; it was not published.', 502);
        }
        try {
          await link(localDestination.stagingPath, localDestination.destinationPath);
        } catch (error) {
          if (error?.code === 'EEXIST') {
            throw new StorageError('STORAGE_DESTINATION_EXISTS', 'Local destination was created by another process; overwrite is disabled.', 409);
          }
          throw new StorageError('STORAGE_LOCAL_PUBLISH_FAILED', 'The local filesystem could not atomically publish the verified file without overwriting an existing destination. Use a local filesystem that supports hard links.', 503);
        }
        await unlink(localDestination.stagingPath).catch(() => {});
      }

      const destinationHash = await hashStorageFile(destinationProvider, destinationPath, remotes, config, runCommand);
      const receipt = {
        operationId,
        completedAt: new Date().toISOString(),
        source: { providerId: sourceProvider, path: sourcePath },
        destination: { providerId: destinationProvider, path: destinationPath },
        bytes: sourceHash.bytes,
        sourceSha256: sourceHash.sha256,
        destinationSha256: destinationHash.sha256,
        status: sourceHash.sha256 === destinationHash.sha256 && sourceHash.bytes === destinationHash.bytes ? 'verified' : 'verification_failed',
        verification: 'sha256',
      };
      await appendReceipt(config, receipt);
      if (receipt.status !== 'verified') {
        throw new StorageError('STORAGE_VERIFICATION_FAILED', 'Copied object did not match the source SHA-256; destination was retained for inspection and was not deleted.', 502);
      }
      return receipt;
    } finally {
      if (localDestination) await unlink(localDestination.stagingPath).catch(() => {});
    }
  } finally {
    releaseTransfer();
  }
}
