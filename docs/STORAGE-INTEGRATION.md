# TSM multi-provider storage management

**Status:** implementation increment; opt-in and disabled by default.

TSM's storage manager is a local/operator-controlled interface over rclone. It supports a local offline root and any number of configured rclone remotes whose backend type is exactly `drive` or `s3`. This allows multiple separately authenticated Google Drive accounts and S3-compatible stores (including Cloudflare R2) without putting provider credentials in browser code. Each account retains its own provider quota and policy; TSM does not pool quota or bypass provider limits.

## Architecture and boundaries

- **Local filesystem:** `TSM_STORAGE_LOCAL_ROOT` is the offline working root and the location for local operation receipts. TSM reports filesystem total, used, and available bytes when the host filesystem exposes them; an unavailable capacity query is shown as not reported.
- **Google Drive:** each rclone remote of type `drive` is a separate account/drive configuration. TSM displays its configured remote name and quota when the backend reports quota.
- **S3-compatible:** each rclone remote of type `s3` is a separately configured bucket/account/endpoint. Configure Cloudflare R2 using rclone's S3 backend and its Cloudflare endpoint.
- **Transfer engine:** TSM launches rclone with an argument array (never a shell command). Provider configuration, OAuth refresh tokens and S3 credentials remain in the operator-managed rclone configuration/environment.
- **Audit receipt:** successful and verification-failed transfers append a JSONL receipt under `.tsm-storage-audit/operations.jsonl` in the local root. Receipts contain provider IDs, relative paths, byte count, timestamps and SHA-256 digests, never provider credentials. The JSONL file is opened with no-follow semantics where supported, checked against its opened inode and canonical in-root path, permission-restricted, appended through the verified file handle, and fsynced. It is an operational receipt, not a cryptographically signed or tamper-proof ledger.

The management page is available at `/storage` and is linked from Operations. API access requires the TSM operator role. Storage management is loopback-only by default; remote hosting requires an explicit opt-in and OIDC authentication.

## Windows setup

1. Install the official rclone binary and confirm `rclone version` works in the same environment that launches the TSM API.
2. Run `rclone config` interactively to create one or more Google Drive remotes (for example `drive-primary` and `drive-archive`) and one or more S3-compatible remotes (for example `r2-assets`).
3. For Drive, use an operator-owned Google OAuth client rather than relying on rclone's shared client ID. Keep the rclone configuration encrypted where practical and restrict the configuration file ACL to the Windows account running TSM. If the config is encrypted, inject `RCLONE_CONFIG_PASS` into the API process from the host secret manager; never put it in a checked-in `.env` file or Vite/browser variables.
4. For Cloudflare R2, configure an S3 remote with the R2 endpoint and least-privilege bucket credentials. Do not use account-wide credentials when bucket-scoped access keys are sufficient.
5. Configure the TSM API process environment:

```powershell
$env:TSM_STORAGE_ENABLED = "1"
$env:TSM_HOST = "127.0.0.1"
$env:TSM_LOCAL_MODE = "1"
$env:TSM_AUTH_MODE = "disabled"
$env:TSM_STORAGE_LOCAL_ROOT = "D:\TSM-Storage"
$env:TSM_RCLONE_BIN = "C:\Tools\rclone\rclone.exe"
$env:TSM_RCLONE_CONFIG = "$env:APPDATA\rclone\rclone.conf"
# Optional; default is 5 GiB, maximum supported is 100 GiB.
$env:TSM_STORAGE_MAX_TRANSFER_BYTES = "5368709120"
```

If `TSM_RCLONE_CONFIG` is omitted, rclone uses its normal per-user configuration lookup. The local root is created if absent. The API refuses a non-absolute local root or a root that is itself a symbolic link. For OIDC-authenticated browser sessions, set `CORS_ORIGIN` to the exact origin serving the TSM interface (for example `http://localhost:5173` in local Vite development).

## Remote deployment

Remote access is disabled unless `TSM_STORAGE_ALLOW_REMOTE=1` is set. Do not enable it with `TSM_AUTH_MODE=disabled`. Remote deployment must use the existing OIDC session and operator-role enforcement, a private network path, and a host-level secret manager/ACL for the rclone configuration. Do not place rclone config, OAuth refresh tokens, S3 access keys, or config passwords in Vite variables, source files, GitHub artifacts, logs, or browser storage.

## Supported operations

- Inspect configured provider names, connectivity, and quota where supported.
- Browse one directory level at a time.
- Copy one file from any configured provider to another provider or the local root.
- Stream SHA-256 over source and destination and compare exact byte counts.
- Append a local operation receipt.

The destination is immutable: existing destination files are not overwritten. Local destinations are copied to a same-directory staging file, SHA-256 verified, then published with an exclusive atomic hard-link operation; if another process creates the final name during transfer, publication fails with a conflict and preserves the concurrent file. Local filesystems that do not support hard links fail closed for local publication. Drive destination parent folders must already exist; S3-compatible backends may use virtual prefixes. The interface does not create remote folders. Copy operations use bounded retries, a process-wide single-active-transfer admission limit, checksum-aware transfer behavior, and an independent SHA-256 verification pass. Run one TSM API process per local root; the admission limit is process-local, so multi-instance deployments require a shared distributed lock and shared audit design before they can safely share a root. A concurrent copy receives HTTP 429 and can be retried after the active transfer finishes. A failed verification leaves a published remote destination in place for operator inspection; TSM does not automatically delete or roll it back.

**Not implemented by this increment:** rclone remote creation/editing, OAuth authorization UI, folder-tree sync, bidirectional sync, move, delete, purge, public-link creation, automatic replication, scheduled backup, retention deletion, or object-store public publishing. No destructive rclone command is exposed.

## Provenance and engineering boundary

Storage success means only that bytes were copied and the resulting file matched the source bytes by SHA-256. It does not establish source authority, licensing, CRS, vertical datum, geodetic accuracy, engineering suitability, human approval, or regulatory acceptance. Original source metadata and engineering evidence remain separate TSM records. Public 3D Tiles/PMTiles delivery and HTTP range/CORS/cache configuration remain a separate publishing concern; Drive is not assumed to be a runtime tile CDN.

## Troubleshooting

- `STORAGE_DISABLED`: set `TSM_STORAGE_ENABLED=1` in the API process environment and restart it.
- `STORAGE_LOOPBACK_REQUIRED`: set `TSM_HOST=127.0.0.1` for desktop/local operation, or follow the remote OIDC requirements above.
- No cloud remotes: run `rclone listremotes --long` as the same OS user that runs TSM. Only remotes with type `drive` or `s3` are shown; TSM exposes at most 16 cloud remotes per instance.
- Provider unavailable: run `rclone lsd <remote>:` in the same environment and reauthorize/repair the remote locally. TSM deliberately withholds provider error output to avoid leaking credential-bearing responses.
- Quota unavailable: some S3-compatible backends do not report quota. This is not interpreted as zero remaining capacity.
