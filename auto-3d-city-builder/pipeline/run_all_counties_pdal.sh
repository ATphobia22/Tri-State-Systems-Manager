#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
command -v pdal >/dev/null 2>&1 || { echo "MISSING pdal: conda install -c conda-forge pdal gdal"; exit 1; }
python3 geodetic_etl/verify_ept.py
python3 geodetic_etl/generate_pdal_county_pipeline.py
mkdir -p data/dem data/lidar logs
shopt -s nullglob
for f in scripts/geospatial/counties/pdal_*_ground.json scripts/geospatial/counties/pdal_*_dsm.json scripts/geospatial/counties/pdal_*_buildings.json; do
  base=$(basename "$f" .json)
  echo "=== $base ==="
  pdal pipeline "$f" 2>&1 | tee "logs/${base}.log"
done
python3 provenance_ledger/hash_artifact.py data/dem/*.tif data/lidar/*.laz --event-type ingest --actor host-pdal || true
ls -lh data/dem data/lidar 2>/dev/null || true
echo "ALL_COUNTY_PDAL_COMPLETE"
