#!/usr/bin/env bash
set -euo pipefail
GML_DIR="${1:-data/citygml}"
GML_FILE="${2:-}"
SRID="${CITYDB_SRID:-26916}"
DB_USER="${CITYDB_USER:-citydb}"
DB_NAME="${CITYDB_DB:-citydb}"
DB_PASS="${CITYDB_PASSWORD:-citydb}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
if [[ -z "$GML_FILE" ]]; then
  if [[ -f "$GML_DIR/posey_lod1.gml" ]]; then GML_FILE="posey_lod1.gml"
  else GML_FILE="mount_vernon_lod1_sample.gml"; fi
fi
SRC="$GML_DIR/$GML_FILE"
[[ -f "$SRC" ]] || { echo "missing $SRC"; exit 1; }
if ! command -v docker >/dev/null 2>&1; then
  echo "SKIP docker: host must run citydb-tool import for $SRC"
  exit 0
fi
docker compose -f auto-3d-city-builder/docker/docker-compose.yml up -d citydb
for i in $(seq 1 36); do
  docker compose -f auto-3d-city-builder/docker/docker-compose.yml exec -T citydb pg_isready -U "$DB_USER" -d "$DB_NAME" 2>/dev/null && break
  sleep 5
done
docker run --rm --network host -v "$(cd "$GML_DIR" && pwd):/data:ro" 3dcitydb/citydb-tool:latest \
  import citygml -H localhost -d "$DB_NAME" -u "$DB_USER" -p "$DB_PASS" --srid "$SRID" "/data/$GML_FILE"
echo "IMPORT_OK $SRC SRID=$SRID"
