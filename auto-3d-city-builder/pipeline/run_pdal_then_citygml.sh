#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
mkdir -p data/dem data/lidar data/citygml

need() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "BLOCKED: required command not found: $1" >&2
    exit 2
  }
}

need python3
need pdal
need docker

python3 geodetic_etl/verify_ept.py --manifest data/counties/tri_state_counties.json --fips 18129

for pipeline in pdal_3dep_clip.json pdal_3dep_dsm.json pdal_3dep_buildings.json; do
  echo "=== PDAL: $pipeline ==="
  pdal pipeline "scripts/geospatial/$pipeline"
done

GML="${CITYGML:-data/citygml/posey_lod1.gml}"
if [[ ! -s "$GML" ]]; then
  echo "BLOCKED: measured/provenance-backed Posey LoD1 CityGML is absent; refusing sample-GML fallback." >&2
  exit 2
fi

(
  cd auto-3d-city-builder/docker
  CITYDB_SRID=26916 docker compose up -d citydb
)
bash auto-3d-city-builder/pipeline/import_citygml.sh "$(pwd)/data/citygml" "$(basename "$GML")"
echo "PDAL and CityDB import completed for $GML"
