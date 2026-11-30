#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
mkdir -p logs
command -v tee >/dev/null 2>&1 || { echo "BLOCKED: tee is required for auditable logs" >&2; exit 2; }
bash auto-3d-city-builder/pipeline/run_pdal_then_citygml.sh 2>&1 | tee logs/full_dem_dsm_buildings.log
echo "FULL DEM/DSM/BUILDINGS/CITYGML pipeline completed with all stages successful"
