#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
export PYTHONPATH="${ROOT}/geodetic_etl:${PYTHONPATH:-}"
echo "=== 1. Refresh fabrics ==="
python3 geodetic_etl/ky_from_above_client.py --probe || true
python3 geodetic_etl/il_ilhmp_client.py || true
python3 geodetic_etl/nfhl_client.py || true
python3 geodetic_etl/verify_ept.py || echo "WARN: EPT verify non-zero"
echo "=== 2. Generate county PDAL ==="
python3 geodetic_etl/generate_pdal_county_pipeline.py
echo "=== 3. PDAL (requires pdal) ==="
if command -v pdal >/dev/null 2>&1; then
  mkdir -p data/dem data/lidar logs
  shopt -s nullglob
  for f in scripts/geospatial/counties/pdal_*_{ground,dsm,buildings}.json; do
    pdal pipeline "$f" 2>&1 | tee "logs/$(basename "$f" .json).log"
  done
  python3 provenance_ledger/hash_artifact.py data/dem/*.tif data/lidar/*.laz --event-type ingest --actor host-pdal || true
else
  echo "SKIP pdal: conda install -c conda-forge pdal gdal"
fi
echo "=== 4. CityGML import ==="
bash auto-3d-city-builder/pipeline/import_citygml.sh || true
echo "=== 5. PostGIS schemas 001-003 ==="
if command -v psql >/dev/null 2>&1 && [[ -n "${DATABASE_URL:-}${PGHOST:-}" ]]; then
  psql "${DATABASE_URL:-}" -v ON_ERROR_STOP=1 -f schemas/001_tri_state_core.sql
  psql "${DATABASE_URL:-}" -v ON_ERROR_STOP=1 -f schemas/002_structure_freeboard_views.sql
  psql "${DATABASE_URL:-}" -v ON_ERROR_STOP=1 -f schemas/003_spatial_indexes.sql
  echo SCHEMA_APPLY_OK
elif command -v docker >/dev/null 2>&1; then
  docker compose -f auto-3d-city-builder/docker/docker-compose.yml up -d citydb || true
  sleep 5
  for s in schemas/001_tri_state_core.sql schemas/002_structure_freeboard_views.sql schemas/003_spatial_indexes.sql; do
    docker compose -f auto-3d-city-builder/docker/docker-compose.yml exec -T citydb psql -U citydb -d citydb -v ON_ERROR_STOP=1 -f - < "$s" || true
  done
  echo SCHEMA_DOCKER_ATTEMPTED
else
  echo "SKIP schema: set DATABASE_URL or docker citydb"
fi
python3 tests/geodetic/test_geodetic_fail_closed.py || true
python3 provenance_ledger/verify_chain.py || true
echo "DEPLOY_PATH_COMPLETE (CEII/PE outside automation)"
