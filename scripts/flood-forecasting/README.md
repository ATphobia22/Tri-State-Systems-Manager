# TSM Flood Forecasting Toolkit

Flood-forecasting orchestration and data/model adapters for the Ohio–Wabash tri-state region. Availability is stage-specific: a listed adapter or printed command is not evidence that a forecast, rating curve, or model run was executed. All scripts share configuration via `tsm_config.py`.

## Current execution status

The current `run_all.py` command emits a deterministic, immutable planning manifest only. It does **not** execute TimesFM, GEOGloWS, OpenHydroNet, HydroMT/SFINCS, HEC-RAS/ras2fim, or a calibrated hydraulic model. Queued adapters remain queued; solver paths that are not implemented remain blocked. A manifest is not a forecast, observation, solver result, or warning.

```bash
# Emit a planning manifest with an immutable job identifier.
python run_all.py forecast-plan-20261129-001
```

The command writes `data/forecast_runs/<job-id>.json` and refuses to overwrite an existing file. It does not accept the historical `--step` examples; those were not supported by this runner.

OpenHydroNet smoke tests that use synthetic input are test-only. They must not be promoted to operational forecasts. HEC-RAS/ras2fim inundation generation and HydroMT/SFINCS execution remain unavailable until their actual solver adapters, model inputs, boundary conditions, calibration evidence, and validation runs are integrated.

## Quick Start

## Architecture

```
Data Sources          Models              Outputs
─────────────         ──────              ───────
USGS gages     ──┐
NWS NWPS       ──┤
GPM precip     ──┤──→ TimesFM ──→ 0-48h nowcast ──┐
TESSERA        ──┤                                 ├──→ Console flood layer
PRISM normals  ──┤──→ OpenHydroNet ──→ smoke only ──────────────────────────────┤
                    (SYNTHETIC input; production 7-day training not built)    │
WeatherNext    ──┘                                 │
GEOGloWS ──────────→ 10-day operational ──────────┘
HEC-RAS ──→ ras2fim (generation not implemented in current TSM wrapper)
```

## Scripts

| Script | Purpose | Source |
|--------|---------|--------|
| `tsm_config.py` | Shared config (gages, bbox, paths) | — |
| `run_all.py` | Planning-manifest emitter only; does not execute adapters | — |
| `tsm_usgs_ingest.py` | USGS gage data via dataretrieval-python | [DOI-USGS/dataretrieval-python](https://github.com/DOI-USGS/dataretrieval-python) |
| `timesfm-gage-nowcast.py` | TimesFM 3.0 zero-shot nowcasting (0-48h) | [ATphobia22/timesfm](https://github.com/ATphobia22/timesfm) |
| `tsm-tristate-openhydronet-config.yml` | OpenHydroNet basin config | [ATphobia22/flood-forecasting](https://github.com/ATphobia22/flood-forecasting) |
| `openhydronet_tristate.py` | OpenHydroNet FloodHub LSTM smoke run (SYNTHETIC input); references `$OPENHYDRONET_HOME`, does not vendor | [googlehydrology/googlehydrology](https://github.com/googlehydrology/googlehydrology) |
| `prepare-static-attributes.py` | Basin attributes (DEM, TESSERA PCs) | — |
| `weathernext-forcing.py` | WeatherNext 2 meteorological forcing | [ATphobia22/weathernext](https://github.com/ATphobia22/weathernext) |
| `geoglows_forecast.py` | GEOGloWS v2 streamflow (10-day) | [ATphobia22/pygeoglows](https://github.com/ATphobia22/pygeoglows) |
| `tessera-tristate-download.py` | TESSERA land embeddings (Icechunk) | [ATphobia22/tessera](https://github.com/ATphobia22/tessera) |
| `antecedent_precip.py` | Antecedent precipitation index | [erdc/Antecedent-Precipitation-Tool](https://github.com/erdc/Antecedent-Precipitation-Tool) |
| `ras2fim_tristate.py` | Lists candidate model entries and converts precomputed rating-curve CSVs; HEC-RAS/ras2fim generation is not implemented | [NOAA-OWP/ras2fim](https://github.com/NOAA-OWP/ras2fim) |
| `tnm_bulk_download.py` | USGS National Map bulk downloads | https://apps.nationalmap.gov/downloader/ |
| `tsm_usgs_lidar_ept.py` | USGS 3DEP LiDAR EPT config | [ATphobia22/usgs-lidar](https://github.com/ATphobia22/usgs-lidar) |
| `earthdata_tristate.py` | NASA Earthdata (GPM, Landsat, Sentinel) | [ATphobia22/earthaccess](https://github.com/ATphobia22/earthaccess) |
| `bfe_ingestion.py` | BFE synthesis: InFRM estBFE query + FIS PDF parsing | https://webapps.usgs.gov/infrm/estbfe/ |

## Gages

| Site | Name | Station / land-surface altitude | Stage thresholds |
|------|------|----------------------------------|------------------|
| 03381700 | Ohio River at Old Shawneetown, IL-KY | 309.10 ft NAVD88 (not a gage-zero offset) | Action 30 ft; minor 33 ft; moderate 43 ft; major 53 ft, all gage height |
| 03378500 | Wabash River at New Harmony, IN | 352.71 ft NAVD88; historic metadata also lists 353.07 ft NGVD29 | Action 10 ft; minor 15 ft; moderate 20 ft; major 23 ft, all gage height |
| MTVI3 | Ohio River at Mount Vernon, IN (NWS) | No verified gage-zero conversion recorded here | 35 ft stage threshold; verify current NWPS metadata |

Raw USGS parameter 00065 is source-gage-datum height, not NAVD88 WSE. Station altitude must never be applied as a stage-to-WSE offset. The candidate 352.67 ft NAVD88 gage-zero relationship for USGS 03378500 remains unpublished in TSM pending source-product reconciliation. Sources: [USGS 03381700](https://waterdata.usgs.gov/monitoring-location/USGS-03381700/), [USGS 03378500](https://waterdata.usgs.gov/monitoring-location/USGS-03378500/).

## Data Flow

1. **Ingest**: Pull latest gage heights from USGS NWIS
2. **Antecedent**: Check if conditions are wetter/drier than normal
3. **Nowcast**: TimesFM predicts next 48h from recent gage data (zero-shot, no training)
4. **Forecast**: GEOGloWS provides 10-day operational streamflow
5. **Rating**: precomputed rating curves may convert discharge → flood depth; the current wrapper does not generate curves
6. **Alert**: Compare current/forecast stages to NWS flood thresholds

## Requirements

```bash
# Core
pip install pandas numpy requests

# USGS
pip install dataretrieval

# TimesFM (run on local machine, not this VM)
pip install torch transformers

# TESSERA
pip install "icechunk>=2" "numcodecs[pcodec]" xarray dask s3fs pyproj

# GEOGloWS
pip install geoglows

# NASA Earthdata (requires free Earthdata login)
pip install earthaccess
```

## Notes

- **TimesFM** requires PyTorch — run on your local machine, not this VM (proxy blocks large wheels)
- **GEOGloWS** river IDs must be found manually at https://apps.geoglows.org/ (pygeoglows `latlon_to_river` is broken in v2)
- **TESSERA** full tri-state is 130+ GB — use the anchor window (20km) by default
- **TESSERA sample clip (privacy-safe)**: `python tessera-tristate-download.py --sample-clip` pulls a ~3 MB
  one-year window in the general Point Township vicinity with rounded coordinates (deliberately NOT
  anchor-targeted). It writes `tessera_2025_sample_800m.npy` plus a `.manifest.json` with SHA-256, store URL,
  access date, vintage (2017-2025), CRS (EPSG:32616), and the CC-BY-SA license. Access path verified live
  2026-10-23/24 (icechunk 2.x — the store is Icechunk v2 format, 1.x cannot open it; group `16N`:
  time 2017–2025, embeddings int8, scales float32, northing descending). Anonymous read-only S3 — the script
  never writes to the bucket or creates AWS resources. Egress caveat: this VM's proxy truncates S3 streams
  above ~4MB, so the script reissues large chunk reads as <=2MB range requests (same bytes, same order);
  on an unrestricted network the wrapper is a harmless no-op for small ranges.
- **TESSERA full-bbox download (NOT approved by default)**: `python tessera-tristate-download.py --full-tristate`
  downloads the entire tri-state bbox as 20km tiles (~130+ GB). The script asks for an explicit y/N
  confirmation and states the approval requirement. Do NOT run it without the user's explicit approval, and
  not on a disk without the headroom. Store: `s3://tessera-embeddings/v1.1/dclimate.icechunk` (us-west-2),
  registry entry https://registry.opendata.aws/tessera/ — dataset is CC-BY-SA (attribute dClimate; derived
  products share alike).
- **ras2fim**: `ras2fim_tristate.py --ras-project ... --flows ...` reports UNAVAILABLE and returns success (resilient, never blocking) until actual HEC-RAS/NOAA-OWP execution is implemented. It generates no rasters or rating curves. The `rating` orchestration step lists candidate catalog entries and is reported unavailable. A precomputed-CSV conversion is not evidence of model execution.
- **Earthdata** requires free NASA Earthdata login at https://urs.earthdata.nasa.gov/

## License

Scripts are Apache 2.0. Data sources retain their original licenses:
- TESSERA embeddings: CC-BY-SA (share-alike applies to derived products)
- USGS data: Public domain
- OpenHydroNet: Apache 2.0
