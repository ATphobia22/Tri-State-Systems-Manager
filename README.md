# Tri-State Systems Manager

### A Free, Open-Source 4D Digital Twin & How-To Guide for the Ohio–Wabash River Valley

**Tri-State Systems Manager (TSM)** is a public-interest **4D digital twin and engineering-screening platform** built for communities, planners, researchers, and engineers across **Indiana, Illinois, and Kentucky** (with Mount Vernon & Posey County, IN as the primary local focus).

**4D** means **3D space plus time**: terrain, rivers, roads, parcels, and buildings paired with exact observation dates, map effective dates, historical flood records, and hypothetical what-if scenarios.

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
  <a href="https://github.com/ATphobia22/Tri-State-Systems-Manager/actions"><strong>Live CI Proof</strong></a>
</p>

> **Safety & Authority Notice:** TSM is a community mapping, education, and **engineering-screening** tool. It is **not** an emergency warning system, licensed land survey, FEMA flood-map determination, or certified hydraulic model. Always verify with the issuing government agency and a licensed professional (PE/PLS/LPG) for decisions affecting life safety, property, insurance, or regulations.

---

## What TSM Is Designed For

| Audience | What You Can Do With TSM |
|---|---|
| **Residents, families & students** | Check live Ohio/Wabash river levels, explore 3D maps of local towns and landmarks, and inspect historical flood records without paywalls or logins. |
| **Local planners & civic groups** | Screen drainage, flood-zone, parcel, and wetland context; sketch planning ideas (`berm`, `road`, `retention`); and research federal/state grant pathways. |
| **Engineers, GIS analysts & surveyors** | Check horizontal CRS (`EPSG:2966` / `EPSG:26916`), vertical datums (`NAVD88` / `NGVD29` / `GEOID18`), run 2D Manning diffusive-wave & SCS-CN screening, and inspect freeboard (`LAG`/`LFE` vs. `BFE`). |
| **Peer reviewers & researchers** | Audit SHA-256 provenance receipts, verify the 13-station datum gate, reproduce unit tests in 60 seconds, and separate `OBSERVED` data from `DERIVED` or `SCENARIO` models. |

---

## How to Use TSM Right Now (No Install Required)

Open any route directly in your browser on desktop, tablet, or phone:

| Route | What Opens | Best For |
|---|---|---|
| [`/`](https://atphobia22.github.io/Tri-State-Systems-Manager/) or [`/workstation/`](https://atphobia22.github.io/Tri-State-Systems-Manager/workstation/) | **Tri-State 4D Workstation** | Switching between 3D/4D engines, live river checks, cross-section simulator, and CE-C packets |
| [`/atlas/`](https://atphobia22.github.io/Tri-State-Systems-Manager/atlas/) | **Full 4D Atlas** | Interactive GIS layers, historic sites, state parks, planning sketches, and grant matrix |
| [`/cesium/`](https://atphobia22.github.io/Tri-State-Systems-Manager/cesium/) | **Cesium 4D Globe** | Regional 3DEP terrain, roads, historical replay, and 3D Tiles scene |
| [`/scene-studio/`](https://atphobia22.github.io/Tri-State-Systems-Manager/scene-studio/) | **Babylon 3D Showcase** | CityGML 3.0 / CityJSON 2.0 3D Tiles 1.1 (`buildings-lidar-12450`) inspection |
| [`/river-watch/`](https://atphobia22.github.io/Tri-State-Systems-Manager/river-watch/) | **River Watch** | Focused USGS OGC `00065` stage and NOAA NWS NWPS flood-stage status |
| [`/flood-sim/`](https://atphobia22.github.io/Tri-State-Systems-Manager/flood-sim/) | **Flood Workbench** | SCS-CN runoff, 2D diffusive-wave screening, and scenario runner |
| [`/ledger/`](https://atphobia22.github.io/Tri-State-Systems-Manager/ledger/) | **Evidence Ledger** | Provenance status, Merkle chain context, and build verification |
| [`/geology-sources.html`](https://atphobia22.github.io/Tri-State-Systems-Manager/geology-sources.html) | **Geology Sources** | Curated IU ScholarWorks / IGWS historical geological publication archive |

---

## Step-by-Step How-To Guide

### 1. Explore the 4D River Valley in 3 Engines
1. Open the **[4D Workstation](https://atphobia22.github.io/Tri-State-Systems-Manager/workstation/)**.
2. Use the **3D & 4D Twin Engine** switcher in the top-right corner of the viewport to toggle live between:
   - **4D Valley Map** (`MapLibre 4D`): 2D/3D terrain, county boundaries, IGIO imagery, gauges, and civic layers.
   - **Babylon 3D Tiles** (`Babylon.js 9.26.1`): 3D Tiles 1.1 city model with LOD0–LOD4 material presets.
   - **Cesium 4D Globe** (`CesiumJS`): Regional terrain, roads, and temporal scene replay.
3. Jump to any of the 9 Tri-State counties or anchor landmarks (**John T. Myers Locks & Dam**, **Mount Vernon, IN 47620**, **Point Township / Hovey Lake**).
4. Adjust the **time-of-day lighting** control (`Day`, `Golden`, `Night`) and toggle **county boundaries**, **IGIO ortho imagery**, or **building meshes**.

### 2. Check Live River Levels & Flood Categories (Online-First)
1. Scroll to **Current river conditions — online-first from USGS & NOAA NWS** (or open `/river-watch/`).
2. On page load, TSM automatically queries the live **USGS Water Data OGC API** (`00065` gage height) and **NOAA NWS NWPS** (`v1/gauges`) flood thresholds.
3. Pick any registered Tri-State gauge from the dropdown (default: **USGS `03378500` — Wabash River at New Harmony, IN**).
4. Read the **Flood-Stage Badge** (`BELOW ACTION`, `ACTION`, `MINOR`, `MODERATE`, or `MAJOR`) and the **NWPS Flood-Stage Scale** bar alongside the timestamp and approval status.
5. Click **Fetch current gage height (00065)** anytime to refresh on demand. *Note: Stage remains in its original gage datum until verified against the 13-station NAVD88 datum gate.*
6. In the **Interactive 4D Cross-Section** section, click **Probe Live Gov APIs** to check live reachability and latency for USGS OGC, NOAA NWPS, and FEMA NFHL.

### 3. Test What-If Flood Scenarios & Freeboard
1. In the **River-Valley Freeboard & What-If Stage Profile** panel on the 4D Workstation, select a screening structure (`POSEY-MV-00142`, `POSEY-NH-00087`, or `VAND-EVV-00419`).
2. Drag the **What-If River Stage Offset** slider from **`-5 ft` to `+12 ft`**.
3. Watch the live SVG cross-section update the **Scenario WSE**, **FEMA Effective BFE**, **Ground (LAG)**, and **Lowest Floor Elevation (LFE)** lines, plus the **LFE CLEARANCE / ENCROACHMENT** indicator (always tagged `SCREENING_UNVERIFIED`).
4. For rainfall–runoff and 2D spreading, open **`/flood-sim/`** (or the **SCS Runoff Workbench**): enter storm depth, Curve Number (`CN`), and area to compute runoff volume and run the **2D Manning diffusive-wave** screening solver.

### 4. Inspect Datums, Structures & Export Screening Packets
1. Check the **CE-C Command HUD** to compare structure **LAG / LFE** against **Effective BFE** in `NAVD88` ft.
2. Open the **Four-Tier LOD4 Inspector** to inspect CityGML 3.0 / CityJSON 2.0 representation tiers (`LOD0`–`LOD4`).
3. Click **Export CE-C Packet** to download a SHA-256-hashed JSON packet (or compile a Typst PDF when connected to the TSM backend). Every packet explicitly marks `certification_state: SCREENING_UNVERIFIED` and `human_authority_final: true`.
4. To verify whether a river gauge can safely be converted to `NAVD88`, inspect [`data/geodesy/tristate-station-datums-verified.json`](data/geodesy/tristate-station-datums-verified.json):
   - **Verified `NAVD88` (10 stations)** — safe for datum-aligned screening.
   - **Agency delta flagged (`03322000` Evansville)** — displays the `0.06 ft` USGS (`328.32 ft`) vs. NWPS (`328.38 ft`) difference explicitly.
   - **Fail-closed (`03294500` Louisville `NGVD29`-only, `03293600` McAlpine Headwater missing datum)** — blocked from silent `NAVD88` math.

### 5. Use Planning Sketches, Civic Layers & the Grant Matrix
1. Open the **[4D Atlas](https://atphobia22.github.io/Tri-State-Systems-Manager/atlas/)**.
2. Expand the sidebars to toggle **NPS Historic Places**, **Indiana DNR Parks & Preserves**, **Illinois DNR**, **Kentucky State Parks**, **eHydro survey extents**, and **historic flood events**.
3. Use the client-only sketch tool to place **berm**, **road**, or **retention** points (exported as `HUMAN_PROPOSED_UNVERIFIED` GeoJSON — never uploaded or merged into official records).
4. Review the **Community Grant Matrix** to find federal/state funding programs (FEMA FMA/HMGP/BRIC, USACE Section 205, USDA NRCS, INDOT, OCRA) and always verify live deadlines on official grant portals.

---

## Complete Capabilities Reference

| Capability | Functions Included | Status / Location |
|---|---|---|
| **Multi-Engine 3D / 4D Rendering** | MapLibre 4D, Babylon.js 9.26.1 3D Tiles 1.1 (CityGML 3.0 / CityJSON 2.0 LOD0–LOD4 + PBR/water shaders), Cesium 4D | Live on GitHub Pages · [`tsm-console/`](tsm-console/) |
| **Online-First River & Flood Watch** | Live USGS OGC `00065` stage, NOAA NWS NWPS `v1/gauges` flood categories & flow meter, live API latency probe | Live on GitHub Pages · [`PagesUSGSGaugeReader.tsx`](tsm-console/src/components/PagesUSGSGaugeReader.tsx) |
| **Interactive 4D Cross-Section** | SVG elevation profile (LAG, LFE, Effective BFE, Scenario WSE), `-5` to `+12 ft` stage offset slider, encroachment badge | Live on GitHub Pages · [`FourDWorkstationView.tsx`](tsm-console/src/routes/FourDWorkstationView.tsx) |
| **2D Hydraulic & Runoff Solvers** | Deterministic 2D Manning diffusive-wave + USDA NRCS SCS-CN rainfall–runoff, optional **Itzï 2D** CLI adapter | Backend + Node + browser fallback · [`hydraulic_2d.py`](backend/solvers/hydraulic_2d.py) |
| **Geotech & HEC-RAS Inspection** | Bishop simplified slope-stability screening; fail-closed `POST /api/v1/solvers/hecras/inspect` HDF5 inspector | Backend + Node bridge · [`solver_2d.py`](backend/api/v1/solver_2d.py) |
| **13-Station Datum Gate** | SHA-256-pinned USGS OGC + NWPS vertical-datum audit; blocks `NGVD29`-only & unverified gages | [`datum_verification.py`](backend/geodesy/datum_verification.py) |
| **CE-C Packets & Provenance** | LAG/LFE freeboard math, SHA-256 JSON/Merkle digests, Typst PE report template | [`ce-c-bridge.mjs`](tsm-console/server/engineering/ce-c-bridge.mjs) |
| **9-County Parcels & Catalog** | Posey County XSoft parcels, **22,815** height-linked Posey 3D buildings (`23,082` IGIO target), TerriaJS catalog | [`TriStateAnchorFabricPanel.tsx`](tsm-console/src/components/TriStateAnchorFabricPanel.tsx) |
| **Community Grant Research** | Structured matrix of federal/state flood, stormwater, road, brownfield & community programs | [`docs/grants/`](docs/grants/) |
| **Desktop, Offline & Native Builds** | Tauri desktop (`desktop-v0.3.0`), Linux/Windows offline runtime bundles, iOS operator client, UE5.8 C++ pipelines | [`tsm-native/`](tsm-native/) · [`.github/workflows/`](.github/workflows/) |

---

## All Government Websites & Data Sources Used

| Agency / Source | Official Website / API | Role in TSM |
|---|---|---|
| **USGS Water Data OGC API** | [api.waterdata.usgs.gov/ogcapi/v1](https://api.waterdata.usgs.gov/ogcapi/v1/) · [waterdata.usgs.gov](https://waterdata.usgs.gov/) | Live continuous gage height (`00065`), discharge (`00060`), and `monitoring-locations` altitudes/datums |
| **USGS 3DEP & National Map** | [usgs.gov/3d-elevation-program](https://www.usgs.gov/3d-elevation-program) · [apps.nationalmap.gov](https://apps.nationalmap.gov/) | 1 m DEM rasters, Terrain-RGB tiles, LiDAR classification, ASPRS accuracy standards |
| **NOAA NWS & NWPS API** | [api.water.noaa.gov/nwps/v1](https://api.water.noaa.gov/nwps/v1/) · [water.noaa.gov](https://water.noaa.gov/) · [weather.gov](https://www.weather.gov/) | Flood-stage categories (Action/Minor/Moderate/Major), NWS LIDs, datum metadata |
| **NOAA NGS, VDatum & CO-OPS** | [geodesy.noaa.gov](https://geodesy.noaa.gov/) · [vdatum.noaa.gov](https://vdatum.noaa.gov/docs/services.html) · [tidesandcurrents.noaa.gov](https://tidesandcurrents.noaa.gov/) | `NAVD88`, `NGVD29`, `GEOID18`/`GEOID12B` models, survey-mark datasheets |
| **FEMA MSC, NFHL & OpenFEMA** | [msc.fema.gov](https://msc.fema.gov/) · [NFHL MapServer](https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer) | Effective FIRM panels, SFHA flood zones, BFEs, and mitigation program references |
| **USACE NID, NLD, HEC & eHydro** | [nld.usace.army.mil](https://www.nld.usace.army.mil/) · [hec.usace.army.mil](https://www.hec.usace.army.mil/software/hec-ras/) | Levee outlines, lock & dam IDs (e.g., JT Myers `KY03060`), eHydro surveys, HEC-HMS 4.15 / HEC-RAS 2D HDF5 |
| **Indiana GIO / IndianaMap** | [indianamap.org](https://www.indianamap.org/) · [elevation.gio.in.gov](https://elevation.gio.in.gov/) | Posey orthophotography, `23,082` footprints, road centerlines, elevation hub |
| **Indiana DNR & IGWS** | [in.gov/dnr/water](https://www.in.gov/dnr/water/) · [igws.indiana.edu](https://igws.indiana.edu/) | Floodplain planning context, Hovey Lake FWA, state parks, historical geological bibliography |
| **Posey County XSoft Parcels** | [Posey Public Parcels ArcGIS](https://services6.arcgis.com/) | Cadastral parcel IDs and geometries for Mount Vernon & Posey County screening |
| **Illinois & Kentucky GIS** | [clearinghouse.isgs.illinois.edu](https://clearinghouse.isgs.illinois.edu/) · [maps.dnr.illinois.gov](https://maps.dnr.illinois.gov/) · [kyfromabove.ky.gov](https://kyfromabove.ky.gov/) · [kygisserver.ky.gov](https://kygisserver.ky.gov/) | Cross-river LiDAR/DEM discovery and state park / civic layers for IL & KY counties |
| **National Park Service (NPS)** | [mapservices.nps.gov](https://mapservices.nps.gov/) · [nps.gov/subjects/gisandmapping](https://www.nps.gov/subjects/gisandmapping/) | National Register of Historic Places (`nrhp_locations`) civic overlay |
| **US Census TIGER/Line** | [census.gov/geographies/mapping-files](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html) | Exact county FIPS polygons (`18129`, `18163`, `18051`, `18173`, `17193`, `17059`, `21101`, `21225`) |
| **USDA NRCS, NAIP, USFWS & EPA** | [websoilsurvey.nrcs.usda.gov](https://websoilsurvey.nrcs.usda.gov/) · [naip-usdaonline.hub.arcgis.com](https://naip-usdaonline.hub.arcgis.com/) · [fws.gov NWI](https://www.fws.gov/program/national-wetlands-inventory/data-download) · [echo.epa.gov](https://echo.epa.gov/) · [epa.gov/enviroatlas](https://www.epa.gov/enviroatlas) | SSURGO hydrologic soil groups, NAIP imagery, wetland discovery (not yet ingested overlay), ECHO/EnviroAtlas |
| **NASA, FGDC & Federal Grants** | [earthdata.nasa.gov](https://www.earthdata.nasa.gov/) · [fgdc.gov](https://www.fgdc.gov/) · [geoplatform.gov](https://www.geoplatform.gov/) · [data.gov](https://catalog.data.gov/) · [grants.gov](https://www.grants.gov/) · [simpler.grants.gov](https://simpler.grants.gov/) · [sam.gov](https://sam.gov/) | Metadata discovery, climate context, and public grant opportunity tracking |

---

## How TSM Protects Data Integrity (Peer-Review Flow)

~~~mermaid
flowchart LR
  A["Live Gov APIs (USGS OGC / NWPS / FEMA / XSoft)"] -->|OBSERVED| B["13-Station SHA-256 Datum Gate (NAVD88 / GEOID18)"]
  B -->|Verified| C["2D Manning + SCS-CN / Bishop / CE-C Freeboard"]
  B -->|NGVD29-Only or Missing| D["FAIL CLOSED (Blocked from NAVD88 Math)"]
  C -->|DERIVED / SCENARIO| E["SHA-256 Packet + Typst PE Template"]
  E -->|Human Review| F["Licensed PE / Agency Authority (REGULATORY)"]
~~~

| Peer-Review Check | Inspect Live |
|---|---|
| **Build & Byte Integrity** | [`cesium-release-receipt.json`](https://atphobia22.github.io/Tri-State-Systems-Manager/cesium-release-receipt.json) · [`.sha256`](https://atphobia22.github.io/Tri-State-Systems-Manager/cesium-release-receipt.json.sha256) |
| **Geodesy & Datums** | [`tristate-station-datums-verified.json`](data/geodesy/tristate-station-datums-verified.json) · [`DATUMS.md`](docs/geodesy/DATUMS.md) |
| **Assurance Standard & Gaps** | [`ENGINEERING-ASSURANCE-STANDARD.md`](docs/architecture/ENGINEERING-ASSURANCE-STANDARD.md) · [`PEER-REVIEW-READINESS-2026-11-16.md`](docs/release/PEER-REVIEW-READINESS-2026-11-16.md) |

---

## Developer & Self-Hosting Quick Start

**Prerequisites:** Node.js **22.x** (for `tsm-console`) and Python **3.11+** (optional, for backend 2D solvers & geospatial tests).

### Run the Web Console Locally
~~~bash
git clone https://github.com/ATphobia22/Tri-State-Systems-Manager.git
cd Tri-State-Systems-Manager/tsm-console
npm ci
npm run dev
~~~

### Run Typecheck, Tests & Production Build
~~~bash
cd Tri-State-Systems-Manager/tsm-console
npm run check:type
npm run test:all
npm run build
~~~

### Run the Python Backend & Geospatial Verification Tests
~~~bash
# From repository root:
python3 -m unittest discover -s tests/geospatial -p "test_*.py" -v
python3 -m unittest discover -s tests/release -p "test_*.py" -v
node scripts/ci/validate-grant-matrix.mjs
~~~

### Optional: Connect Your Own Backend Solver API
Set `VITE_TSM_API_BASE_URL` (HTTPS) when building `tsm-console`, or inject `window.__TSM_CONFIG__ = { apiBaseUrl: "https://your-host" }` at runtime. When unset, the console automatically runs **online-first** against public federal APIs with browser-local screening fallbacks.

---

## License, Contributing & Dedication

Code is open-source under **[Apache-2.0](LICENSE)** (external government datasets and third-party assets remain governed by their respective terms). See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [ARCHITECTURE.md](ARCHITECTURE.md).

**In memory of Beverly Ann Tucker.**
