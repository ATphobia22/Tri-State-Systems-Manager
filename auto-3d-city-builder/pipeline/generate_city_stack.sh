#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT"
MANIFEST="${1:-auto-3d-city-builder/schemas/mount-vernon-in_manifest.json}"
[[ -f "$MANIFEST" ]] || { echo "missing $MANIFEST"; exit 1; }
export PYTHONPATH="${ROOT}/geodetic_etl:${PYTHONPATH:-}"
CITY_ID=$(python3 -c "import json;print(json.load(open('$MANIFEST'))['city_id'])")
echo "=== Auto-3D City Builder: $CITY_ID ==="
FP=$(python3 -c "import json;print(json.load(open('$MANIFEST')).get('inputs',{}).get('footprints_path',''))" 2>/dev/null || true)
OUT_GML=$(python3 -c "import json;print(json.load(open('$MANIFEST')).get('inputs',{}).get('citygml_path','data/citygml/'+json.load(open('$MANIFEST'))['city_id']+'_lod1.gml'))")
if [[ -n "$FP" && -f "$FP" ]]; then
  python3 geodetic_etl/emit_lod1_citygml.py --footprints "$FP" --out "$OUT_GML" --srs EPSG:26916
fi
if command -v pdal >/dev/null 2>&1; then
  FIPS=$(python3 -c "import json;print(json.load(open('$MANIFEST')).get('fips',''))" || true)
  if [[ -n "$FIPS" && -f "scripts/geospatial/counties/pdal_${FIPS}_ground.json" ]]; then
    pdal pipeline "scripts/geospatial/counties/pdal_${FIPS}_ground.json" || true
    pdal pipeline "scripts/geospatial/counties/pdal_${FIPS}_dsm.json" || true
  fi
fi
bash auto-3d-city-builder/pipeline/import_citygml.sh "$(dirname "$OUT_GML")" "$(basename "$OUT_GML")" || true
bash auto-3d-city-builder/pipeline/build_3dtiles.sh tiles || true
echo "CITY_STACK_OK city_id=$CITY_ID gml=$OUT_GML"
