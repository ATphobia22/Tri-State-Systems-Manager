#!/usr/bin/env bash
# Deploy path: refresh fabrics → county PDAL → CityGML import → PostGIS schemas 001-002
# CEII/PE seals remain outside public automation.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
export PYTHONPATH="${ROOT}/geodetic_etl:${PYTHONPATH:-}"
echo "=== 1. Refresh KY/IL/IN fabrics ==="
python3 geodetic_etl/ky_from_above_client.py --probe
python3 geodetic_etl/il_ilhmp_client.py
python3 geodetic_etl/nfhl_client.py
python3 geodetic_etl/verify_ept.py
echo "=== 2. Generate county PDAL (ASPRS class 2/6 + first-return) ==="
python3 geodetic_etl/generate_pdal_county_pipeline.py
echo "=== 3. County PDAL execution (requires pdal) ==="
if command -v pdal >/dev/null 2>&1; then
  mkdir -p data/dem data/lidar logs
  shopt -s nullglob
  for f in scripts/geospatial/counties/pdal_*_{ground,dsm,buildings}.json; do
    base=$(basename "$f" .json)
    echo "--- pdal $base ---"
    pdal pipeline "$f" 2>&1 | tee "logs/${base}.log"
  done
  python3 provenance_ledger/hash_artifact.py data/dem/*.tif data/lidar/*.laz --event-type ingest --actor host-pdal || true
else
  echo "SKIP pdal: conda install -c conda-forge pdal gdal"
  echo "Then: bash auto-3d-city-builder/pipeline/run_all_counties_pdal.sh"
fi
echo "=== 4. CityGML import (requires docker + citydb) ==="
bash auto-3d-city-builder/pipeline/import_citygml.sh || true
echo "=== 5. PostGIS schemas 001-002 ==="
if command -v psql >/dev/null 2>&1 && [[ -n "${DATABASE_URL:-}${PGHOST:-}" ]]; then
  psql "${DATABASE_URL:-}" -v ON_ERROR_STOP=1 -f schemas/001_tri_state_core.sql
  psql "${DATABASE_URL:-}" -v ON_ERROR_STOP=1 -f schemas/002_structure_freeboard_views.sql
  echo "SCHEMA_APPLY_OK"
elif command -v docker >/dev/null 2>&1; then
  docker compose -f auto-3d-city-builder/docker/docker-compose.yml up -d citydb || true
  sleep 5
  docker compose -f auto-3d-city-builder/docker/docker-compose.yml exec -T citydb psql -U citydb -d citydb -v ON_ERROR_STOP=1 -f - < schemas/001_tri_state_core.sql || true
  docker compose -f auto-3d-city-builder/docker/docker-compose.yml exec -T citydb psql -U citydb -d citydb -v ON_ERROR_STOP=1 -f - < schemas/002_structure_freeboard_views.sql || true
  echo "SCHEMA_DOCKER_ATTEMPTED"
else
  echo "SKIP schema: set DATABASE_URL or start docker citydb"
fi
python3 tests/geodetic/test_geodetic_fail_closed.py
python3 provenance_ledger/verify_chain.py
echo "DEPLOY_PATH_COMPLETE (CEII/PE outside automation)"
