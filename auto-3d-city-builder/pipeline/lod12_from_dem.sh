#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT"
export PYTHONPATH="${ROOT}/geodetic_etl:${PYTHONPATH:-}"
DEM="${DEM:-data/dem/posey_18129_ground_1m.tif}"
DSM="${DSM:-data/dem/posey_18129_dsm_1m.tif}"
FOOTPRINTS="${FOOTPRINTS:-data/footprints/posey_buildings_26916.geojson}"
OUT_GML="${OUT_GML:-data/citygml/posey_lod1.gml}"
HEIGHT_ATTR="${HEIGHT_ATTR:-measuredHeight}"
DEFAULT_HEIGHT="${DEFAULT_HEIGHT:-6.0}"
mkdir -p data/dem data/citygml data/footprints
if [[ ! -f "$DEM" ]] && command -v pdal >/dev/null 2>&1; then
  [[ -f scripts/geospatial/counties/pdal_18129_ground.json ]] && pdal pipeline scripts/geospatial/counties/pdal_18129_ground.json || pdal pipeline scripts/geospatial/pdal_3dep_clip.json
fi
if [[ ! -f "$DSM" ]] && command -v pdal >/dev/null 2>&1; then
  pdal pipeline scripts/geospatial/counties/pdal_18129_dsm.json 2>/dev/null || pdal pipeline scripts/geospatial/pdal_3dep_dsm.json 2>/dev/null || true
fi
[[ -f "$FOOTPRINTS" ]] || { echo "missing $FOOTPRINTS"; exit 1; }
python3 geodetic_etl/emit_lod1_citygml.py --footprints "$FOOTPRINTS" --out "$OUT_GML" --height-attr "$HEIGHT_ATTR" --default-height "$DEFAULT_HEIGHT" --srs EPSG:26916
bash auto-3d-city-builder/pipeline/import_citygml.sh data/citygml "$(basename "$OUT_GML")" || true
echo "LOD12_PATH_OK GML=$OUT_GML"
