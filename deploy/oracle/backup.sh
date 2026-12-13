#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

: "${OCI_REGION:?Set OCI_REGION in /etc/tsm/backup.env}"
: "${OCI_BACKUP_BUCKET:?Set OCI_BACKUP_BUCKET in /etc/tsm/backup.env}"
: "${TSM_BACKUP_AGE_RECIPIENT:?Set the offline age public recipient in /etc/tsm/backup.env}"

command -v oci >/dev/null 2>&1 || { echo "OCI CLI is required for encrypted off-host backups." >&2; exit 1; }
command -v age >/dev/null 2>&1 || { echo "age is required for encrypted off-host backups." >&2; exit 1; }

DATA_DIR="${TSM_EVIDENCE_HOST_DIR:-/srv/tsm/evidence}"
STORE_FILE="$DATA_DIR/evidence-store.json"
WORK_DIR="$(mktemp -d /srv/tsm/backups/backup.XXXXXX)"
trap 'rm -rf "$WORK_DIR"' EXIT

if [[ -f "$STORE_FILE" ]]; then
  cp -- "$STORE_FILE" "$WORK_DIR/evidence-store.json"
else
  printf '{"artifacts":[],"verifications":[],"merkleRoots":[],"merkleLeaves":[]}\n' > "$WORK_DIR/evidence-store.json"
fi

(
  cd "$WORK_DIR"
  sha256sum evidence-store.json > manifest.sha256
)
ARCHIVE="$WORK_DIR/tsm-evidence.tar.gz"
ENCRYPTED="$WORK_DIR/tsm-evidence.tar.gz.age"
tar -C "$WORK_DIR" -czf "$ARCHIVE" manifest.sha256 evidence-store.json
age --recipient "$TSM_BACKUP_AGE_RECIPIENT" --output "$ENCRYPTED" "$ARCHIVE"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OBJECT_NAME="tsm-evidence/${STAMP:0:4}/${STAMP:4:2}/${STAMP:6:2}/evidence-${STAMP}.tar.gz.age"
oci os object put \
  --bucket-name "$OCI_BACKUP_BUCKET" \
  --file "$ENCRYPTED" \
  --name "$OBJECT_NAME" \
  --auth instance_principal \
  --region "$OCI_REGION"

printf 'Encrypted TSM evidence backup uploaded: %s\n' "$OBJECT_NAME"
