#!/usr/bin/env bash
set -Eeuo pipefail
IFS=$'\n\t'

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
COMPOSE_FILE="$ROOT/auto-3d-city-builder/docker/docker-compose.yml"
VALIDATOR="$ROOT/auto-3d-city-builder/pipeline/validate_citydb_3dtiles.py"

usage() {
  printf 'Usage: %s <output-directory> <verified-input-receipt.json>\n' "$0" >&2
  printf 'Required environment: CITYDB_PASSWORD\n' >&2
  printf 'Optional environment: CITYDB_TILER_IMAGE, CITYDB_DB, CITYDB_USER, CITYDB_DOCKER_PROJECT, CITYDB_DOCKER_NETWORK, TSM_TILE_BUILD_ID\n' >&2
}

if [[ $# -ne 2 ]]; then
  usage
  exit 2
fi

if [[ -z "${CITYDB_PASSWORD:-}" ]]; then
  printf 'ERROR: CITYDB_PASSWORD must be supplied; insecure defaults are disabled.\n' >&2
  exit 2
fi

if [[ ! -f "$COMPOSE_FILE" || ! -f "$VALIDATOR" ]]; then
  printf 'ERROR: required repository pipeline files are missing.\n' >&2
  exit 2
fi

OUTPUT_PARENT="$(mkdir -p "$1" && cd "$1" && pwd -P)"
RECEIPT_INPUT="$(cd "$(dirname "$2")" && pwd -P)/$(basename "$2")"
if [[ ! -f "$RECEIPT_INPUT" ]]; then
  printf 'ERROR: verified input receipt does not exist: %s\n' "$RECEIPT_INPUT" >&2
  exit 2
fi

CITYDB_DB="${CITYDB_DB:-citydb}"
CITYDB_USER="${CITYDB_USER:-citydb}"
CITYDB_DOCKER_PROJECT="${CITYDB_DOCKER_PROJECT:-tsm-citydb}"
CITYDB_DOCKER_NETWORK="${CITYDB_DOCKER_NETWORK:-${CITYDB_DOCKER_PROJECT}_default}"
CITYDB_TILER_IMAGE="${CITYDB_TILER_IMAGE:-ghcr.io/3dcitydb/citydb-3dtiler:1.0.0}"
CITYDB_SRID="${CITYDB_SRID:-26916}"
CITYDB_SRSNAME="${CITYDB_SRSNAME:-urn:ogc:def:crs:EPSG::26916}"
OUTPUT_FOLDER="candidate"
BUILD_ID="${TSM_TILE_BUILD_ID:-buildings-3dtiles-1.1-$(date -u +%Y%m%dT%H%M%SZ)}"

if [[ "$CITYDB_SRID" != "26916" || "$CITYDB_SRSNAME" != "urn:ogc:def:crs:EPSG::26916" ]]; then
  printf 'ERROR: CityDB export is locked to EPSG:26916; received SRID=%s SRSNAME=%s\n' "$CITYDB_SRID" "$CITYDB_SRSNAME" >&2
  exit 2
fi

if [[ ! "$CITYDB_TILER_IMAGE" =~ ^ghcr\.io/3dcitydb/citydb-3dtiler:1\.0\.0(@sha256:[a-f0-9]{64})?$ ]]; then
  printf 'ERROR: use the verified citydb-3dtiler 1.0.0 release tag or its immutable sha256 digest.\n' >&2
  exit 2
fi

if [[ ! "$BUILD_ID" =~ ^[A-Za-z0-9._-]+$ ]]; then
  printf 'ERROR: TSM_TILE_BUILD_ID may contain only letters, numbers, dot, underscore, and hyphen.\n' >&2
  exit 2
fi

FINAL_DIR="$OUTPUT_PARENT/$BUILD_ID"
if [[ -e "$FINAL_DIR" ]]; then
  printf 'ERROR: refusing to overwrite an existing tileset release: %s\n' "$FINAL_DIR" >&2
  exit 2
fi

STAGING_DIR="$(mktemp -d "$OUTPUT_PARENT/.tsm-citydb-tiles.XXXXXX")"
cleanup() {
  local status=$?
  if [[ -n "${STAGING_DIR:-}" && -d "$STAGING_DIR" ]]; then
    rm -rf -- "$STAGING_DIR"
  fi
  exit "$status"
}
trap cleanup EXIT INT TERM

export CITYDB_PASSWORD CITYDB_SRID CITYDB_SRSNAME
export POSTGRES_USER="$CITYDB_USER"
export POSTGRES_DB="$CITYDB_DB"

command -v docker >/dev/null 2>&1 || {
  printf 'ERROR: Docker is required for the pinned CityDB toolchain.\n' >&2
  exit 127
}
docker compose version >/dev/null
docker image pull "$CITYDB_TILER_IMAGE"

docker compose \
  --project-name "$CITYDB_DOCKER_PROJECT" \
  --file "$COMPOSE_FILE" \
  up -d --wait citydb

docker network inspect "$CITYDB_DOCKER_NETWORK" >/dev/null

run_citydb_tiler() {
  docker run --rm \
    --network "$CITYDB_DOCKER_NETWORK" \
    --volume "$STAGING_DIR:/home/tester/citydb-3dtiler/shared:rw" \
    "$CITYDB_TILER_IMAGE" \
    --db-host citydb \
    --db-port 5432 \
    --db-name "$CITYDB_DB" \
    --db-schema citydb \
    --db-username "$CITYDB_USER" \
    --db-password "$CITYDB_PASSWORD" \
    --type-name Building,BuildingPart \
    "$@"
}

printf 'Generating CityDB advice for Building and BuildingPart features.\n'
run_citydb_tiler advise
if [[ ! -s "$STAGING_DIR/advice.yml" ]]; then
  printf 'ERROR: citydb-3dtiler did not produce a non-empty advice.yml.\n' >&2
  exit 1
fi

printf 'Generating 3D Tiles 1.1 with all available semantic attributes.\n'
run_citydb_tiler tile \
  --tiles-version 1.1 \
  --attributes all \
  --attribute-structure nested \
  --output-folder "$OUTPUT_FOLDER"

TILESET="$STAGING_DIR/$OUTPUT_FOLDER/tileset.json"
if [[ ! -s "$TILESET" ]]; then
  printf 'ERROR: citydb-3dtiler returned without producing tileset.json.\n' >&2
  exit 1
fi

python3 "$VALIDATOR" \
  --tileset "$TILESET" \
  --input-receipt "$RECEIPT_INPUT" \
  --tool-image "$CITYDB_TILER_IMAGE"

mv -- "$STAGING_DIR/$OUTPUT_FOLDER" "$FINAL_DIR"
printf 'Verified CityDB 3D Tiles 1.1 release: %s\n' "$FINAL_DIR"
printf 'SHA-256 manifest: %s\n' "$FINAL_DIR/SHA256SUMS"
