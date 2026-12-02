#!/usr/bin/env bash
# Production host bootstrap for Tri-State / Auto-3D City Builder
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

echo "[1/7] Dependencies"
if ! command -v pdal >/dev/null 2>&1; then
  if command -v conda >/dev/null 2>&1; then
    conda install -y -c conda-forge pdal gdal
  elif command -v micromamba >/dev/null 2>&1; then
    micromamba install -y -c conda-forge pdal gdal
  else
    echo "Install PDAL: conda install -c conda-forge pdal gdal"
    exit 1
  fi
fi
command -v docker >/dev/null 2>&1 || { echo "Install Docker Engine + Compose plugin"; exit 1; }
pdal --version
docker compose version

echo "[2/7] Fabrics + EPT verify"
export PYTHONPATH="${ROOT}/geodetic_etl:${PYTHONPATH:-}"
python3 geodetic_etl/ky_from_above_client.py --probe
python3 geodetic_etl/il_ilhmp_client.py
python3 geodetic_etl/nfhl_client.py --soft || true
python3 geodetic_etl/verify_ept.py || true
python3 geodetic_etl/generate_pdal_county_pipeline.py

echo "[3/7] PDAL county DEM/DSM/buildings"
mkdir -p data/dem data/lidar logs
shopt -s nullglob
for f in scripts/geospatial/counties/pdal_*_{ground,dsm,buildings}.json; do
  base=$(basename "$f" .json)
  echo "=== $base ==="
  pdal pipeline "$f" 2>&1 | tee "logs/${base}.log"
done
python3 provenance_ledger/hash_artifact.py data/dem/*.tif data/lidar/*.laz \
  --event-type ingest --actor host-pdal || true

echo "[4/7] PostGIS 3DCityDB"
export CITYDB_PASSWORD="${CITYDB_PASSWORD:-citydb}"
export CITYDB_SRID="${CITYDB_SRID:-26916}"
export CITYDB_USER="${CITYDB_USER:-citydb}"
export CITYDB_DB="${CITYDB_DB:-citydb}"
docker compose -f auto-3d-city-builder/docker/docker-compose.yml up -d citydb
for i in $(seq 1 36); do
  if docker compose -f auto-3d-city-builder/docker/docker-compose.yml exec -T citydb \
      pg_isready -U citydb -d citydb >/dev/null 2>&1; then
    break
  fi
  sleep 5
done
for s in schemas/001_tri_state_core.sql schemas/002_structure_freeboard_views.sql schemas/003_spatial_indexes.sql; do
  echo "apply $s"
  docker compose -f auto-3d-city-builder/docker/docker-compose.yml exec -T citydb \
    psql -U citydb -d citydb -v ON_ERROR_STOP=1 -f - < "$s"
done

echo "[5/7] CityGML import (all county LoD1)"
shopt -s nullglob
for gml in data/citygml/*_lod1.gml data/citygml/posey_lod1.gml; do
  [[ -f "$gml" ]] || continue
  echo "import $(basename "$gml")"
  bash auto-3d-city-builder/pipeline/import_citygml.sh data/citygml "$(basename "$gml")" || true
done

echo "[6/7] 3D Tiles"
bash auto-3d-city-builder/pipeline/build_3dtiles.sh tiles || true

echo "[7/7] Gates"
python3 tests/geodetic/test_geodetic_fail_closed.py
python3 provenance_ledger/verify_chain.py
echo "PRODUCTION_BOOTSTRAP_OK"
