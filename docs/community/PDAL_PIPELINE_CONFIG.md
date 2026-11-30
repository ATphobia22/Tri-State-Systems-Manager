# PDAL pipeline configuration (TSM)

## Stage order
1. readers.ept — filename …/ept.json, bounds EPSG:3857, threads≥8, requests≥15 (TSM: 24)
2. filters.range — ASPRS class or return
3. filters.reprojection — out_srs EPSG:26916
4. writers.gdal | writers.las

## Classification
| Product | limits |
|---------|--------|
| Ground | Classification[2:2] |
| Buildings | Classification[6:6] |
| DSM | ReturnNumber[1:1] |
| Drop noise | Classification![7:7] |

## writers.gdal
resolution 1.0 · output_type idw|max · radius 2.0–2.5 · window_size 6 · nodata -9999

County: `pdal pipeline scripts/geospatial/counties/pdal_<FIPS>_{ground,dsm,buildings}.json`
