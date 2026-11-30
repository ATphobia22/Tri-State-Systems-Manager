# Geodetic fabric status (verified 2026-11-30)

## Live EPT (HTTP 200)
- 18129 Posey IN — USGS_LPC_IN_WT_B12_Posey_2013_LAS_2016
- 21225 Union KY — USGS_LPC_KY_KYAPED_Area2_2012_LAS_2017 (+ NRCS)
- 21101 Henderson KY — USGS_LPC_KY_KYAPED_Area2_2012_LAS_2017
- 17193 White IL — District7 Edwards/Wayne candidates
- 17185 Wabash IL — USGS_LPC_IL_District7_Wabash_2014_LAS_2017
- 17059 Gallatin IL — EPT_UNAVAILABLE

## Host
```bash
conda install -c conda-forge pdal gdal
bash auto-3d-city-builder/pipeline/run_all_counties_pdal.sh
bash auto-3d-city-builder/pipeline/import_citygml.sh
```

## Gates
- python3 geodetic_etl/verify_ept.py
- python3 tests/geodetic/test_geodetic_fail_closed.py
- python3 provenance_ledger/verify_chain.py
