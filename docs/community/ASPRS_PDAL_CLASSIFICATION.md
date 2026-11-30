# ASPRS LAS classification → TSM PDAL products

| Code | ASPRS name | TSM product | PDAL filters.range |
|------|------------|-------------|--------------------|
| 2 | Ground | bare-earth DEM 1 m | Classification[2:2] |
| 6 | Building | buildings LAZ | Classification[6:6] |
| — | First return | DSM 1 m | ReturnNumber[1:1] |
| 7 | Low Point (noise) | excluded | not selected |
| 9 | Water | hydro mask optional | Classification[9:9] |
| 11 | Road Surface | optional ground+transport | with class 2 |
| 17 | Bridge Deck | optional ground+transport | with class 2 |
| 18 | High Noise | excluded | not selected |

Writers reproject to EPSG:26916. Stage order: readers.ept → filters.range → filters.reprojection → writers.gdal|las.

Deploy: `bash auto-3d-city-builder/pipeline/deploy_tri_state_path.sh`
