#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

: "${OCI_REGION:?Set OCI_REGION in /etc/tsm/backup.env}"
: "${OCI_BACKUP_BUCKET:?Set OCI_BACKUP_BUCKET in /etc/tsm/backup.env}"
: "${TSM_BACKUP_OBJECT:?Set TSM_BACKUP_OBJECT to the exact object name}"
: "${TSM_BACKUP_AGE_IDENTITY_FILE:?Set TSM_BACKUP_AGE_IDENTITY_FILE to the offline age identity file}"

command -v oci >/dev/null 2>&1 || { echo "OCI CLI is required." >&2; exit 1; }
command -v age >/dev/null 2>&1 || { echo "age is required." >&2; exit 1; }

RELEASE_ROOT="/opt/tsm/current"
COMPOSE_FILE="$RELEASE_ROOT/deploy/oracle/compose.yml"
PRODUCTION_ENV="${TSM_PRODUCTION_ENV_FILE:-/etc/tsm/production.env}"
DATA_DIR="${TSM_EVIDENCE_HOST_DIR:-/srv/tsm/evidence}"
WORK_DIR="$(mktemp -d /srv/tsm/backups/restore.XXXXXX)"
STORE_FILE="$DATA_DIR/evidence-store.json"
OLD_STORE="$WORK_DIR/evidence-store.previous.json"
RESTORE_STORE="$WORK_DIR/evidence-store.json"
trap 'rm -rf "$WORK_DIR"' EXIT

[[ -f "$COMPOSE_FILE" ]] || { echo "No active TSM release at $RELEASE_ROOT." >&2; exit 1; }
[[ -r "$PRODUCTION_ENV" ]] || { echo "Production environment file is unavailable." >&2; exit 1; }
[[ -r "$TSM_BACKUP_AGE_IDENTITY_FILE" ]] || { echo "age identity file is unavailable." >&2; exit 1; }

oci os object get \
  --bucket-name "$OCI_BACKUP_BUCKET" \
  --name "$TSM_BACKUP_OBJECT" \
  --file "$WORK_DIR/backup.tar.gz.age" \
  --auth instance_principal \
  --region "$OCI_REGION"

age --decrypt --identity "$TSM_BACKUP_AGE_IDENTITY_FILE" \
  --output "$WORK_DIR/backup.tar.gz" "$WORK_DIR/backup.tar.gz.age"
python3 - "$WORK_DIR/backup.tar.gz" <<'PY'
import sys
import tarfile

expected = {"evidence-store.json", "manifest.sha256"}
with tarfile.open(sys.argv[1], "r:gz") as archive:
    members = archive.getmembers()
    if len(members) != len(expected) or {member.name for member in members} != expected:
        raise SystemExit("Backup archive must contain only the evidence store and its checksum manifest.")
    for member in members:
        if not member.isfile() or member.size < 0 or member.size > 2_000_000_000:
            raise SystemExit("Backup archive contains an unsafe member type or size.")
PY
tar -xzf "$WORK_DIR/backup.tar.gz" --no-same-owner --no-same-permissions -C "$WORK_DIR"
(
  cd "$WORK_DIR"
  sha256sum --check --status manifest.sha256
)
python3 - "$RESTORE_STORE" <<'PY'
import json
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
state = json.loads(path.read_text(encoding="utf-8"))
required = ("artifacts", "verifications", "merkleRoots", "merkleLeaves")
if not isinstance(state, dict) or any(not isinstance(state.get(key), list) for key in required):
    raise SystemExit("Backup evidence store schema is invalid.")
PY

install -d -m 0750 -o 100 -g 100 "$DATA_DIR"
if [[ -f "$STORE_FILE" ]]; then cp -- "$STORE_FILE" "$OLD_STORE"; fi
COMPOSE=(docker compose --project-name tsm --env-file "$PRODUCTION_ENV" -f "$COMPOSE_FILE")
"${COMPOSE[@]}" stop api
install -m 0600 -o 100 -g 100 "$RESTORE_STORE" "$STORE_FILE.restore"
mv -f "$STORE_FILE.restore" "$STORE_FILE"
"${COMPOSE[@]}" up -d api

for attempt in $(seq 1 60); do
  if "${COMPOSE[@]}" exec -T api wget -qO- http://127.0.0.1:8787/ready 2>/dev/null | grep -q '"ready":true'; then
    echo "Evidence store restored and API readiness verified."
    exit 0
  fi
  sleep 5
done

echo "Restored API did not become ready; restoring the previous evidence file." >&2
"${COMPOSE[@]}" stop api || true
if [[ -f "$OLD_STORE" ]]; then
  install -m 0600 -o 100 -g 100 "$OLD_STORE" "$STORE_FILE.rollback"
  mv -f "$STORE_FILE.rollback" "$STORE_FILE"
else
  rm -f "$STORE_FILE"
fi
"${COMPOSE[@]}" up -d api || true
exit 1
