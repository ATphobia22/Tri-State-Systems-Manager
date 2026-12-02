# End-to-end status — Tri-State Auto-3D City Builder

## Completed (sandbox + main)

| Stage | Result |
|-------|--------|
| KY/IL/IN fabric probes | Live |
| EPT HTTP 200 | ALL_EPT_LIVE_PASS (Gallatin UNAVAILABLE) |
| County PDAL JSON | 15 generated, 1 skipped |
| ASPRS classification | Class 2/6 + first-return |
| LoD1 CityGML emit | Posey + Union + Henderson + Wabash + White + Gallatin |
| PostGIS schemas 001–003 | Present (apply on host) |
| Deploy dry-run | DEPLOY_PATH_COMPLETE |
| Geodetic fail-closed | PASS |
| Provenance chain | OK |
| City stack generator | CITY_STACK_OK |

## Host-only (pdal + docker)

```bash
conda install -c conda-forge pdal gdal
bash auto-3d-city-builder/pipeline/bootstrap_host.sh
```

## CEII / PE
Outside public automation.
