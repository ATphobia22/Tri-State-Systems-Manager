#!/usr/bin/env bash
set -euo pipefail
ROOT=${1:?output root}; GEOJSON=${2:?verified source GeoJSON}
EXPECTED=${EXPECTED_BUILDINGS:?EXPECTED_BUILDINGS must come from the live official inventory}; MAX_ITEMS=${HLOD_MAX_ITEMS:-50}; MAX_DEPTH=${HLOD_MAX_DEPTH:-6}
case "$EXPECTED" in *[!0-9]*|"") echo "EXPECTED_BUILDINGS must be a positive integer" >&2; exit 2;; esac
if [ "$EXPECTED" -lt 1 ]; then echo "EXPECTED_BUILDINGS must be positive" >&2; exit 2; fi
if [ -L "$ROOT" ] || [ -z "$ROOT" ] || [ "$ROOT" = "/" ] || [ "$ROOT" = "$HOME" ]; then
  echo "Refusing unsafe or symlinked output root" >&2
  exit 2
fi
if [ ! -f "$GEOJSON" ] || [ -L "$GEOJSON" ]; then
  echo "GEOJSON must be an ordinary verified source file" >&2
  exit 2
fi
# Audit 2026-10-07: BUILDING_EXTRUSION_FT fixed default REMOVED. Height must come
# from per-feature LiDAR-derived values (lidarHeightFt). Only pass --extrusion-ft
# deliberately for screening runs via BUILDING_EXTRUSION_FT_OVERRIDE.
EXTRUSION_ARGS=()
if [ -n "${BUILDING_EXTRUSION_FT_OVERRIDE:-}" ]; then
  EXTRUSION_ARGS=(--extrusion-ft "$BUILDING_EXTRUSION_FT_OVERRIDE")
  echo "WARNING: using deliberate screening fallback extrusion ${BUILDING_EXTRUSION_FT_OVERRIDE} ft" >&2
fi
rm -rf "$ROOT"; mkdir -p "$ROOT"/{flat,hlod,stitched,compressed}
python3 scripts/geospatial/build-building-3d-tiles.py --geojson "$GEOJSON" --out-dir "$ROOT/flat" "${EXTRUSION_ARGS[@]}" --expected-buildings "$EXPECTED"
python3 scripts/geospatial/validate-building-3d-tiles.py --tileset "$ROOT/flat/tileset.json" --tiles-dir "$ROOT/flat" --expected-buildings "$EXPECTED" --expected-glbs "$EXPECTED"
python3 scripts/geospatial/build-hlod-tileset.py --input "$ROOT/flat/tileset.json" --output "$ROOT/hlod/tileset.json" --max-items "$MAX_ITEMS" --max-depth "$MAX_DEPTH"
cp "$ROOT/flat/"*.glb "$ROOT/hlod/"
cp "$ROOT/flat/manifest.json" "$ROOT/hlod/manifest.json"
cp "$ROOT/flat/SHA256SUMS" "$ROOT/hlod/SHA256SUMS"
python3 - "$ROOT/hlod" <<'PY'
import hashlib,json,sys
from pathlib import Path
r=Path(sys.argv[1]); m=json.loads((r/"manifest.json").read_text()); m["stage"]="hlod"; m["content"]=sorted(p.name for p in r.glob("*.glb")); (r/"manifest.json").write_text(json.dumps(m,indent=2)+"\n")
paths=[r/"tileset.json",r/"manifest.json",*sorted(r.glob("*.glb"))]
(r/"SHA256SUMS").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in paths))
PY
python3 scripts/geospatial/validate-building-3d-tiles.py --tileset "$ROOT/hlod/tileset.json" --tiles-dir "$ROOT/hlod" --expected-buildings "$EXPECTED" --expected-glbs "$EXPECTED"
python3 scripts/geospatial/stitch-building-glbs.py --tileset "$ROOT/hlod/tileset.json" --tiles-dir "$ROOT/hlod" --output "$ROOT/stitched/tileset.json" --stitched-dir "$ROOT/stitched/stitched"
cp "$ROOT/hlod/manifest.json" "$ROOT/stitched/manifest.json"
python3 scripts/geospatial/validate-building-3d-tiles.py --tileset "$ROOT/stitched/tileset.json" --tiles-dir "$ROOT/stitched" --expected-buildings "$EXPECTED" --strict-hlod
bash scripts/geospatial/compress-hlod-glbs.sh "$ROOT/stitched" "$ROOT/compressed"
python3 scripts/geospatial/validate-building-3d-tiles.py --tileset "$ROOT/compressed/tileset.json" --tiles-dir "$ROOT/compressed" --expected-buildings "$EXPECTED" --require-draco --strict-hlod
echo "Building 3D Tiles pipeline complete: $ROOT/compressed"
