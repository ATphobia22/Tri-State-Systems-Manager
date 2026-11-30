#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
echo "[1/6] Dependencies"
if ! command -v pdal >/dev/null 2>&1; then
  if command -v conda >/dev/null 2>&1; then conda install -y -c conda-forge pdal gdal
  elif command -v micromamba >/dev/null 2>&1; then micromamba install -y -c conda-forge pdal gdal
  else echo "Install PDAL: conda install -c conda-forge pdal gdal"; exit 1; fi
fi
command -v docker >/dev/null 2>&1 || { echo "Install Docker Engine + Compose"; exit 1; }
pdal --version; docker compose version
echo "[2/6] Fabrics + EPT"
export PYTHONPATH="${ROOT}/geodetic_etl:${PYTHONPATH:-}"
python3 geodetic_etl/ky_from_above_client.py --probe
python3 geodetic_etl/il_ilhmp_client.py
python3 geodetic_etl/nfhl_client.py --soft || true
python3 geodetic_etl/verify_ept.py || true
python3 geodetic_etl/generate_pdal_county_pipeline.py
echo "[3/6] PDAL county pipelines"
mkdir -p data/dem data/lidar logs
shopt -s nullglob
for f in scripts/geospatial/counties/pdal_*_{ground,dsm,buildings}.json; do
  base=$(basename "$f" .json)
  echo "=== $base ==="
  pdal pipeline "$f" 2>&1 | tee "logs/${base}.log"
done
python3 provenance_ledger/hash_artifact.py data/dem/*.tif data/lidar/*.laz --event-type ingest --actor host-pdal || true
echo "[4/6] PostGIS 3DCityDB"
export CITYDB_PASSWORD="${CITYDB_PASSWORD:-citydb}"
export CITYDB_SRID="${CITYDB_SRID:-26916}"
docker compose -f auto-3d-city-builder/docker/docker-compose.yml up -d citydb
for i in $(seq 1 36); do
  docker compose -f auto-3d-city-builder/docker/docker-compose.yml exec -T citydb pg_isready -U citydb -d citydb >/dev/null 2>&1 && break
  sleep 5
done
for s in schemas/001_tri_state_core.sql schemas/002_structure_freeboard_views.sql schemas/003_spatial_indexes.sql; do
  docker compose -f auto-3d-city-builder/docker/docker-compose.yml exec -T citydb psql -U citydb -d citydb -v ON_ERROR_STOP=1 -f - < "$s"
done
echo "[5/6] CityGML import"
bash auto-3d-city-builder/pipeline/import_citygml.sh
echo "[6/6] Gates"
python3 tests/geodetic/test_geodetic_fail_closed.py
python3 provenance_ledger/verify_chain.py
echo "PRODUCTION_BOOTSTRAP_OK"
