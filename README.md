# Tri-State Systems Manager

### Explore the Ohio–Wabash River Valley in 4D — Free, Open-Source, Online-First

**Tri-State Systems Manager (TSM)** is a public-interest 4D digital twin and engineering-screening platform for **Indiana, Illinois, and Kentucky** (with Mount Vernon & Posey County, IN as the primary local focus). **4D** combines 3D terrain, rivers, buildings, and infrastructure with time — keeping live observations, historical records, modeled scenarios, and official agency rules strictly separate.

**Free for everyone · No login to explore · Open-source (Apache-2.0) · Online-first with local fallback · Human authority final**

<p align="center">
  <a href="https://atphobia22.github.io/Tri-State-Systems-Manager/"><strong>Open Public Console</strong></a>
  &nbsp;·&nbsp;
  <a href="https://atphobia22.github.io/Tri-State-Systems-Manager/workstation/"><strong>4D Workstation</strong></a>
  &nbsp;·&nbsp;
  <a href="https://atphobia22.github.io/Tri-State-Systems-Manager/atlas/"><strong>4D Atlas</strong></a>
  &nbsp;·&nbsp;
  <a href="https://atphobia22.github.io/Tri-State-Systems-Manager/cesium/"><strong>Cesium 4D Globe</strong></a>
  &nbsp;·&nbsp;
  <a href="https://atphobia22.github.io/Tri-State-Systems-Manager/scene-studio/"><strong>Babylon 3D Tiles</strong></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/ATphobia22/Tri-State-Systems-Manager/actions"><strong>Live CI &amp; Build Proof</strong></a>
</p>

> **Important:** TSM is a community mapping, research, and **engineering-screening** platform. It is **not** an emergency warning system, licensed land survey, FEMA flood-map determination, or certified hydraulic model. Always consult official government sources and licensed professionals for safety, property, or regulatory decisions.

---

## All Platform Capabilities

| Capability | What It Does | Implementation & Provenance |
|---|---|---|
| **Multi-Engine 3D / 4D Twin** | Switch live between **MapLibre 4D**, **Babylon.js 9.26.1 3D Tiles 1.1** (CityGML 3.0 / CityJSON 2.0 LOD0–LOD4 + PBR/water shaders), and **Cesium 4D** across 9 Tri-State counties and landmarks. | [`tsm-console/`](tsm-console/) · Live on GitHub Pages |
| **Online-First River & Flood Watch** | Auto-fetches live **USGS Water Data OGC API** (`00065` stage & `00060` discharge) and **NOAA NWS NWPS** flood-stage categories (Action / Minor / Moderate / Major) with an interactive gauge meter. | [`PagesUSGSGaugeReader.tsx`](tsm-console/src/components/PagesUSGSGaugeReader.tsx) |
| **2D Hydraulic & Runoff Solvers** | Runs deterministic **2D Manning diffusive-wave + USDA NRCS SCS-CN** rainfall–runoff simulations (Python FastAPI + Node middleware + browser fallback) and optional **Itzï 2D** CLI runs. | [`hydraulic_2d.py`](backend/solvers/hydraulic_2d.py) · [`solver_2d.py`](backend/api/v1/solver_2d.py) |
| **Geotech & HEC-RAS Inspection** | Runs **Bishop simplified slope-stability** screening and fail-closed **HEC-RAS 2D HDF5** inspection (`POST /api/v1/solvers/hecras/inspect`). | [`solver-2d-bridge.mjs`](tsm-console/server/engineering/solver-2d-bridge.mjs) |
| **13-Station NAVD88 / NGVD29 Datum Gate** | Verifies station altitudes against a SHA-256-pinned **USGS OGC + NWS NWPS** registry; fails closed on `NGVD29`-only (`03294500`) or unverified (`03293600`) gages and flags agency deltas (`03322000`). | [`datum_verification.py`](backend/geodesy/datum_verification.py) · [`tristate-station-datums-verified.json`](data/geodesy/tristate-station-datums-verified.json) |
| **Interactive 4D Cross-Section & CE-C Freeboard** | Plots LAG/LFE vs. FEMA effective BFE in `NAVD88` ft with a live **What-If River Stage Offset** slider and exports SHA-256-hashed CE-C / Typst screening packets. | [`FourDWorkstationView.tsx`](tsm-console/src/routes/FourDWorkstationView.tsx) · [`CeCCommandHud.tsx`](tsm-console/src/components/CeCCommandHud.tsx) |
| **9-County Parcels, Buildings & TerriaJS** | Explores Posey County XSoft parcels, **22,815** height-linked Posey 3D buildings (`23,082` IGIO target), and 9-county **TerriaJS** federated catalogs. | [`TriStateAnchorFabricPanel.tsx`](tsm-console/src/components/TriStateAnchorFabricPanel.tsx) |
| **Community Grant & Funding Matrix** | Organizes federal & state grant pathways (FEMA FMA/HMGP/BRIC, USACE Section 205, USDA, INDOT, OCRA) and required engineering evidence. | [`docs/grants/`](docs/grants/) |
| **Desktop, Offline & Native Targets** | Builds cross-platform **Tauri** desktop apps (`desktop-v0.3.0`), Linux/Windows offline runtime bundles, an **iOS** operator client, and **Unreal Engine 5.8 C++** pipelines. | [`tsm-native/`](tsm-native/) · [`.github/workflows/`](.github/workflows/) |

---

## All Government Websites & Data Sources Used

TSM relies exclusively on public, open-access federal, state, and local government sources (with zero paywalls):

| Agency / Source | Website / API Endpoint | How TSM Uses It |
|---|---|---|
| **USGS Water Data OGC API** | [api.waterdata.usgs.gov/ogcapi/v1](https://api.waterdata.usgs.gov/ogcapi/v1/) · [waterdata.usgs.gov](https://waterdata.usgs.gov/) | Live continuous gage height (`00065`), discharge (`00060`), and `monitoring-locations` altitudes/datums |
| **USGS 3DEP & The National Map** | [usgs.gov/3d-elevation-program](https://www.usgs.gov/3d-elevation-program) · [apps.nationalmap.gov](https://apps.nationalmap.gov/) | 1 m DEM elevation rasters, Terrain-RGB tiles, LiDAR classification, and ASPRS accuracy standards |
| **NOAA NWS & NWPS API** | [api.water.noaa.gov/nwps/v1](https://api.water.noaa.gov/nwps/v1/) · [water.noaa.gov](https://water.noaa.gov/) · [weather.gov](https://www.weather.gov/) | Flood-stage categories (Action / Minor / Moderate / Major), NWS LIDs, and vertical datum metadata |
| **NOAA NGS, VDatum & CO-OPS** | [geodesy.noaa.gov](https://geodesy.noaa.gov/) · [vdatum.noaa.gov](https://vdatum.noaa.gov/docs/services.html) · [tidesandcurrents.noaa.gov](https://tidesandcurrents.noaa.gov/) | `NAVD88`, `NGVD29`, `GEOID18`/`GEOID12B` separation, and survey-mark datasheets |
| **FEMA MSC, NFHL & OpenFEMA** | [msc.fema.gov](https://msc.fema.gov/) · [hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer](https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer) | Effective FIRM panels, SFHA flood zones, Base Flood Elevations (BFEs), and LOMA/program context |
| **USACE NID, NLD, HEC & eHydro** | [nld.usace.army.mil](https://www.nld.usace.army.mil/) · [hec.usace.army.mil](https://www.hec.usace.army.mil/software/hec-ras/) | Levee outlines, lock & dam IDs (e.g., JT Myers `KY03060`), eHydro surveys, HEC-HMS 4.15 & HEC-RAS 2D HDF5 schemas |
| **Indiana GIO / IndianaMap** | [indianamap.org](https://www.indianamap.org/) · [elevation.gio.in.gov](https://elevation.gio.in.gov/) | Posey County orthophotography, `23,082` building footprints, road centerlines, and elevation hub |
| **Indiana DNR (IDNR / INFIP)** | [in.gov/dnr/water](https://www.in.gov/dnr/water/) | State floodplain planning context, Hovey Lake FWA, and state parks / nature preserves |
| **Indiana Geological & Water Survey** | [igws.indiana.edu](https://igws.indiana.edu/) · [Geology Browser](https://atphobia22.github.io/Tri-State-Systems-Manager/geology-sources.html) | Curated IU ScholarWorks / Henry H. Gray historical geological bibliography (citation-only) |
| **Posey County XSoft Parcels** | [Posey County Public Parcels ArcGIS](https://services6.arcgis.com/) | Cadastral parcel IDs and geometries for Mount Vernon & Posey County screening |
| **Illinois & Kentucky GIS** | [clearinghouse.isgs.illinois.edu](https://clearinghouse.isgs.illinois.edu/) · [maps.dnr.illinois.gov](https://maps.dnr.illinois.gov/) · [kyfromabove.ky.gov](https://kyfromabove.ky.gov/) · [kygisserver.ky.gov](https://kygisserver.ky.gov/) | Cross-river LiDAR/DEM discovery and state park / civic boundary layers for White, Gallatin, Henderson, and Union counties |
| **National Park Service (NPS)** | [mapservices.nps.gov](https://mapservices.nps.gov/) · [nps.gov/subjects/gisandmapping](https://www.nps.gov/subjects/gisandmapping/) | National Register of Historic Places (`nrhp_locations`) civic overlay |
| **US Census Bureau TIGER/Line** | [census.gov/geographies/mapping-files](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html) | Exact 8-county / 9-county FIPS polygons (`18129`, `18163`, `18051`, `18173`, `17193`, `17059`, `21101`, `21225`) |
| **USDA NRCS & FSA NAIP** | [websoilsurvey.nrcs.usda.gov](https://websoilsurvey.nrcs.usda.gov/) · [naip-usdaonline.hub.arcgis.com](https://naip-usdaonline.hub.arcgis.com/) | SSURGO hydrologic soil groups for Curve Number screening and NAIP imagery context |
| **USFWS NWI & US EPA** | [fws.gov/program/national-wetlands-inventory](https://www.fws.gov/program/national-wetlands-inventory/data-download) · [echo.epa.gov](https://echo.epa.gov/) · [epa.gov/enviroatlas](https://www.epa.gov/enviroatlas) | Wetland discovery (not yet an ingested overlay) and ECHO/EnviroAtlas environmental facility context |
| **NASA, FGDC & Federal Grants** | [earthdata.nasa.gov](https://www.earthdata.nasa.gov/) · [fgdc.gov](https://www.fgdc.gov/) · [geoplatform.gov](https://www.geoplatform.gov/) · [data.gov](https://catalog.data.gov/) · [grants.gov](https://www.grants.gov/) · [simpler.grants.gov](https://simpler.grants.gov/) · [sam.gov](https://sam.gov/) | Metadata discovery, climate/earth-observation context, and public grant opportunity tracking |

---

## Innovative Peer-Review & Verification Hub

TSM separates **facts** from **models** using four strict epistemic classes: `OBSERVED` (dated agency measurement), `DERIVED` (computed from named inputs), `SCENARIO` (what-if simulation), and `REGULATORY` (official agency action — never generated by TSM).

~~~mermaid
flowchart LR
  A["Live Gov APIs (USGS OGC / NWPS / FEMA / XSoft)"] -->|OBSERVED| B["13-Station SHA-256 Datum Gate (NAVD88 / GEOID18)"]
  B -->|Pass Verified| C["2D Manning + SCS-CN / Bishop / CE-C Freeboard"]
  B -->|NGVD29-Only or Missing| D["FAIL CLOSED (Blocked from NAVD88 Math)"]
  C -->|DERIVED / SCENARIO| E["SHA-256 Packet + Typst PE Template"]
  E -->|Human Review| F["Licensed PE / Agency Authority (REGULATORY)"]
~~~

### Peer-Review Scorecard

| Audit Gate | What It Proves | Inspect Live |
|---|---|---|
| **GitHub Pages Build & Bytes** | Vite production build, headed Chromium Cesium checks, and SHA-256 release receipt | [`cesium-release-receipt.json`](https://atphobia22.github.io/Tri-State-Systems-Manager/cesium-release-receipt.json) · [`.sha256`](https://atphobia22.github.io/Tri-State-Systems-Manager/cesium-release-receipt.json.sha256) |
| **Geodetic & Datum Integrity** | `EPSG:2966` / `EPSG:26916`, `NAVD88`, `GEOID18`, and 13-station datum verification | [`tristate-station-datums-verified.json`](data/geodesy/tristate-station-datums-verified.json) · [`DATUMS.md`](docs/geodesy/DATUMS.md) |
| **2D Solvers & Provenance** | Deterministic Manning + SCS-CN conservation, Bishop stability, and Merkle/Typst schemas | [`ENGINEERING-ASSURANCE-STANDARD.md`](docs/architecture/ENGINEERING-ASSURANCE-STANDARD.md) · [`PEER-REVIEW-PACKAGE.md`](docs/PEER-REVIEW-PACKAGE.md) |
| **Honest Remaining Gaps** | Site-specific bathymetry, 30+ field survey checkpoints, air-gapped UE5.8 Windows Shipping, and PE/FEMA certification remain external | [`PEER-REVIEW-READINESS-2026-11-16.md`](docs/release/PEER-REVIEW-READINESS-2026-11-16.md) |

<details>
<summary><strong>Reproduce Locally in 60 Seconds (Click to expand commands)</strong></summary>

~~~bash
git clone https://github.com/ATphobia22/Tri-State-Systems-Manager.git
cd Tri-State-Systems-Manager/tsm-console
npm ci
npm run check:type
npm run test:all
npm run build
npm run dev
~~~

Run Python geodesy & geospatial verification from the repository root:

~~~bash
python3 -m unittest discover -s tests/geospatial -p "test_*.py" -v
python3 -m unittest discover -s tests/release -p "test_*.py" -v
node scripts/ci/validate-grant-matrix.mjs
~~~

</details>

---

## License & Dedication

Code is open-source under **[Apache-2.0](LICENSE)** (datasets and third-party assets remain subject to their respective public/agency terms). See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [ARCHITECTURE.md](ARCHITECTURE.md).

**In memory of Beverly Ann Tucker.**
