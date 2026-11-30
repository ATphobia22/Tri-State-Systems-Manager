#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
python3 geodetic_etl/ky_from_above_client.py --probe
python3 geodetic_etl/il_ilhmp_client.py
python3 geodetic_etl/nfhl_client.py
python3 geodetic_etl/verify_ept.py
python3 geodetic_etl/generate_pdal_county_pipeline.py
python3 provenance_ledger/hash_artifact.py data/fabrics/ky/kyfromabove_probe.json data/fabrics/il/ilhmp_manifest.json data/fabrics/shared/nfhl_probe.json --event-type fabric_probe --actor host
echo "KY_IL_FABRICS_REFRESHED"
