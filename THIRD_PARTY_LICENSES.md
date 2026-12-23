# Third-Party Open-Source Licenses & Attribution Register

Tri-State Systems Manager is licensed under the **Apache License, Version 2.0** (`LICENSE`).

## 1. Core Frontend & 3D/4D Visualization (`tsm-console/`)

| Component | SPDX License | Role |
|---|---|---|
| `react`, `react-dom`, `react-router` | `MIT` | UI & routing shell |
| `maplibre-gl` | `BSD-3-Clause` | 4D regional terrain & vector GIS viewport |
| `@babylonjs/core`, `@babylonjs/loaders` | `Apache-2.0` | 3D Tiles 1.1 city model renderer (preview-integrated) |
| `cesium` | `Apache-2.0` | 4D regional globe & temporal viewer |
| `three` | `MIT` | Auxiliary WebGL scene utilities |
| `h3-js` | `Apache-2.0` | Hexagonal spatial indexing |
| `lucide-react` | `ISC` | UI iconography |
| `vite`, `typescript`, `vitest`, `cypress` | `MIT` / `Apache-2.0` | Build, typecheck, and E2E test tooling |

## 2. Backend, Geodetic ETL & Hydraulics (`backend/`, `geodetic_etl/`, `hydraulics/`, `provenance_ledger/`, `tiles_3d/`, `reporting_typst/`)

| Component | SPDX License | Role |
|---|---|---|
| `fastapi`, `uvicorn`, `pydantic`, `httpx` | `MIT` / `BSD-3-Clause` | Twin & CE-C 4D API service |
| `rasterio`, `numpy`, `scipy`, `pandas`, `geopandas` | `BSD-3-Clause` | Raster datum validation, nDSM LOD2, depth/velocity & cut/fill |
| `pyproj` | `MIT` | `EPSG:2966` (`NAVD88` / `GEOID18`) CRS gate |
| `h3` | `Apache-2.0` | PostGIS/H3 spatial indexing |
| `cryptography`, `reportlab` | `Apache-2.0` / `BSD-3-Clause` | Provenance & reporting primitives |
| `typst` | `Apache-2.0` | PE-ready CE-C compliance packet compilation |

## 3. Build/CI-Only Tools

| Component | SPDX License | Role / Boundary |
|---|---|---|
| Metaschema Framework OSCAL CLI 3.2.0 | `CC0-1.0` | OSCAL model validation in `.github/workflows/platform-integration-validation.yml` only; downloaded as a fixed Maven artifact with a pinned SHA-256. Not linked into TSM runtime or distributed in TSM product packages. |

## 4. Copyleft Isolation Policy

- Copyleft tools evaluated in `integrations/open-source-candidate-register.json` (`GPL-3.0-or-later` / `AGPL-3.0`, such as Blender Cycles, OpenMVS, ODX, OpenSplat) are **not integrated** into the Apache-2.0 runtime.
- Any future integration of strong-copyleft tools must remain isolated behind out-of-process CLI/service boundaries or separate license-compliant distributions.
