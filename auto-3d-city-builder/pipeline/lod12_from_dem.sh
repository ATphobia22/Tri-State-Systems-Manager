#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DEM="${DEM:-$ROOT/data/dem/posey_ground_1m.tif}"
DSM="${DSM:-$ROOT/data/dem/posey_dsm_1m.tif}"
CITYGML="${CITYGML:-$ROOT/data/citygml/posey_lod1.gml}"

command -v python3 >/dev/null 2>&1 || { echo "BLOCKED: python3 is required for geodetic preflight" >&2; exit 2; }
command -v pdal >/dev/null 2>&1 || { echo "BLOCKED: PDAL is required" >&2; exit 2; }
python3 "$ROOT/geodetic_etl/verify_ept.py" --manifest "$ROOT/data/counties/tri_state_counties.json" --fips 18129

mkdir -p "$(dirname "$DEM")"
[[ -s "$DEM" ]] || pdal pipeline "$ROOT/scripts/geospatial/pdal_3dep_clip.json"
[[ -s "$DSM" ]] || pdal pipeline "$ROOT/scripts/geospatial/pdal_3dep_dsm.json"

if [[ ! -s "$CITYGML" ]]; then
  echo "BLOCKED: no measured/provenance-backed Posey LoD1 CityGML exists; this script does not synthesize geometry." >&2
  exit 2
fi

echo "Validated source preflight and DTM/DSM inputs. Existing CityGML: $CITYGML"
