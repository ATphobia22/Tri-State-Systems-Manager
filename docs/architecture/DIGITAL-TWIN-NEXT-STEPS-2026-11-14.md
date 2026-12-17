# Digital Twin — Next Steps & Gap Closure (Updated 2026-12-17)

**Status:** Online-first GitHub Pages contract live with graceful local snapshot fallback; 13-station `NAVD88`/`NGVD29` datum gate enforced fail-closed for elevation math.

## Current twin surfaces

| Route | Role |
|-------|------|
| `/` & `/workstation/` | Tri-State 4D Workstation (MapLibre 4D, Babylon.js 3D Tiles 1.1, Cesium 4D) |
| `/atlas/` | Full 4D Atlas (GIS layers, civic overlays, planning sketches, grant matrix) |
| `/cesium/` | Cesium 4D regional terrain & temporal replay |
| `/scene-studio/` | Babylon.js 3D Tiles 1.1 CityGML 3.0 / CityJSON 2.0 showcase |
| `/river-watch/` | Online-first USGS OGC `00065` & NOAA NWS NWPS flood-stage reader |
| `/flood-sim/` | SCS-CN runoff & 2D Manning diffusive-wave screening workbench |
| `/ledger/` | Provenance & evidence ledger |

## P0–P5 Priority Stack (Current Status)

### P0 — Unblock main (**Complete — merged**)
1. **#581** DEM staging recovery — **merged**
2. **#580** COPC multipart roof sampling — **merged**
3. **#577** UE5.8 physics / HLOD / Cesium pin — **merged**

### P1 — Terrain & building truth (**In progress**)
- DEM recovery planner & ground-elevation provenance — merged (`#581`).
- Remaining **267** of **23,082** Posey building features still need height reconciliation (`22,815` height-linked published).

### P2 — Live fabric (**Online-first live on Pages**)
- **Implemented:** `@tsm/hydrology` `fetchStageResilient` + live **USGS OGC `00065`** & **NOAA NWS NWPS `v1/gauges`** auto-fetch reader, flood-stage gauge meter, and live Gov API probe on GitHub Pages.
- **Open:** Read-only NLD overlay expansion and TimesFM screening validation (`SIMULATION_DEMO` only).

### P3 — Cinematic (**Partial**)
- Multi-engine 4D Workstation (MapLibre / Babylon.js / Cesium) live; ACEScg + Lumen gates documented on `main`.
- **Open:** Clean air-gapped Windows 11 UE5.8 Shipping acceptance.

### P4 — Evidence / LOMA (**Human-gated**)
- CE-C freeboard packets (`LAG`/`LFE` vs. effective `BFE`) and SHA-256 / Typst template wired (`SCREENING_UNVERIFIED`).
- **Open:** Case 26-05-2022A human-gated FIRM → BAFL → survey review.

### P5 — Engineering packages (**Partial**)
- Wired: 2D Manning diffusive-wave + SCS-CN, Itzï 2D CLI adapter, Bishop slope stability, fail-closed HEC-RAS 2D HDF5 inspector, 13-station datum gate.
- **Open:** Hardened LandXML / OpenMI / forecasting / release-gates / approval-workflows packages.

## Datum & quality policy
- Never mix `NGVD29` and `NAVD88` silently (`03294500` Louisville & `03293600` McAlpine Headwater fail closed; `03322000` Evansville flags its `0.06 ft` USGS vs. NWPS delta).
- Always label provenance (`OBSERVED` / `DERIVED` / `SCENARIO` / `REGULATORY` — TSM never manufactures `REGULATORY` status).
