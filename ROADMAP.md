# UACF / TSM Roadmap

## Incomplete technical gaps (do not claim complete)

Authoritative registry: [`docs/validation/NOT-COMPLETE-REGISTRY-2026-10-18.md`](docs/validation/NOT-COMPLETE-REGISTRY-2026-10-18.md)

| Gap | Status |
|-----|--------|
| Hierarchical-Z / GPU compute culling | **Not complete** — CPU depth pyramid and meshlet scaffolding exist; live GPU depth integration, browser/device validation, and performance evidence remain open |
| Transvoxel terrain stitching | **Partial** — Lengyel transition-cell table and 2:1 LOD scheduler exist; end-to-end county-scale mesh emission, seam validation, and performance evidence remain open |
| Full C/S state transitions | **Logic + bridge only** — variants/fetch bridge exist; bandwidth-adaptive streaming and full asset set incomplete |
| Coordinate validation | **Partial** — 13-station SHA-256 datum gate and batch harness exist; full-catalog report for CRS/datum/epoch/units/provenance across all counties remains open |
| Occlusion validation | **Partial** — renderer diagnostics and recovery scaffolding exist; multi-device correctness/performance profiles remain open |

## P0 — Release safety & unblockers
- [x] **#581** DEM staging recovery & ground-elevation provenance — **merged**
- [x] **#580** COPC multipart building roof sampling — **merged**
- [x] **#577** UE5.8 two-way physics, HLOD/SSE, and Cesium pin — **merged**
- [ ] Reconcile remaining **267** of **23,082** Posey building features (currently **22,815** height-linked)
- [x] Validate roof geometry, tileset, GLBs, artifact hashes, upload, and public Pages deployment (`b7c4cb3`)
- [x] Keep gap labels honest after every merge (see registry above and `README.md`)

## P1 — Platform foundations & terrain/building truth
- [x] SHA-256-verified 13-station `NAVD88`/`NGVD29` datum gate (`data/geodesy/tristate-station-datums-verified.json` + `backend/geodesy/datum_verification.py`)
- [x] Deterministic 2D Manning diffusive-wave + USDA NRCS SCS-CN solver (`backend/solvers/hydraulic_2d.py`) & Itzï 2D CLI adapter (`backend/api/v1/solver_2d.py`)
- [x] Fail-closed `POST /api/v1/solvers/hecras/inspect` HDF5 inspector & Bishop slope-stability screening
- [ ] Enforce shared capability/provider contracts and consistent timeout/cancellation semantics across all remaining packages
- [ ] Add database migration tests against supported PostgreSQL versions
- [ ] Attach full elevation evidence products (CRS, vertical datum, epoch, accuracy class) on every remaining DEM/terrain path

## P2 — Live fabric & product surface
- [x] **Online-first GitHub Pages contract:** live USGS Water Data OGC (`00065`) + NOAA NWS NWPS (`v1/gauges`) auto-fetch, flood-stage gauge meter, and live Gov API probe
- [x] Interactive 4D River-Valley Cross-Section & What-If Stage Offset SVG simulator (`FourDWorkstationView.tsx`)
- [x] Node engineering middleware bridges (`solver-2d-bridge.mjs`, `ce-c-bridge.mjs`) with browser-local fallbacks
- [ ] Complete dashboard, docs, playground, and admin views against stable authenticated APIs
- [x] Nightly `nfhl-drift-validate.yml` schema drift job (cron `'17 7 * * *'`, passing on `main`) & read-only USACE NLD2 adapter (`backend/adapters/nld_levee_adapter.py`, `GET /api/v1/nld/levees`)

## P3 — Cinematic & multi-engine 3D
- [x] Multi-engine 4D Workstation switching live between **MapLibre 4D**, **Babylon.js 9.26.1 3D Tiles 1.1**, and **Cesium 4D**
- [x] ACEScg + Lumen documentation gates on `main`
- [ ] Clean air-gapped Windows 11 UE5.8 Shipping executable acceptance with FPS/VRAM logs

## P4 — Evidence / LOMA & regulatory packets
- [x] CE-C Command HUD (`LAG`/`LFE` vs. effective `BFE`) and SHA-256 / Typst screening packet export
- [x] Live Tri-State **LOMA / LOMR-F / Risk Rating 2.0 / FEMA MIP** screening (`backend/adapters/loma_screening.py`, `POST /api/v1/floodplain/loma-screening`), Indiana DNR **INFIP 2.0 `eFARA` triage** (`POST /api/v1/indiana-dnr/efara-triage`), and browser-native `FloodplainPeWorkbench.tsx` (verified with `13101 Bonebank Rd` deep-dive addendum)
- [ ] Case 26-05-2022A human-gated review packet (FIRM → BAFL → field survey)

## P5 — Engineering packages
- [x] Core surveying/COGO/geodesy modules and deterministic tests in `tools/survey/` & `tsm-console/src/lib/`
- [x] **PLS / PE / FEMA MIP Suite** (`backend/engineering/floodplain_pe_suite.py`): EC + **44 CFR 60.3(c)(5) / FEMA TB-1** flood openings, Manning's + bisection normal-depth solver, Rational Method, **NRCS TR-55 SCS-CN**, Risk Rating 2.0 readiness, OpenAPI synced (`backend/app/openapi.json`)
- [ ] Full LandXML / OpenMI / forecasting / approval-workflow package hardening and contract coverage

## P6 — Surveyor & PE Field Certification Suite (planned)
- [x] LandXML / CSV (`PNEZD`/`PENZD`) field-survey importer (`backend/engineering/survey_importer.py`, `POST /api/v1/survey/import-csv`, `POST /api/v1/survey/import-landxml`) with fail-closed `EPSG:2966`/`26916` + `NAVD88`/`GEOID18` and Indiana `865 IAC 1-12-7` / `865 IAC 1-12-22` RPA checks
- [x] Elevation Certificate text field extractor & `44 CFR 60.3(c)(5)` / `FEMA TB-1` cross-checker (`backend/engineering/ec_pdf_parser.py`, `POST /api/v1/survey/parse-ec-text`)
- [x] `865 IAC 1-12-7` relative positional accuracy reporting & unsealed PLS/PE workflow export (`backend/engineering/rpa_certification_report.py`, `POST /api/v1/survey/certification-packet` — JSON, Markdown, and Typst drafts with SHA-256 chain; `human_authority_final: true`)

## P7 — Full Eight-County Tri-State Coverage (IN / KY / IL) (planned)
- [ ] Reconcile remaining 267 of 23,082 Posey County building heights
- [ ] Extend verified parcel, 3DEP DEM, FIRM/NFHL, and datum coverage across Vanderburgh, Warrick, Gibson (IN), Henderson, Union (KY), and Gallatin, White (IL)
- [x] County-level CRS/datum/epoch/units provenance catalog report (`backend/geodesy/county_provenance_catalog.py`, `GET /api/v1/geodesy/county-provenance-catalog`)

## P8 — Zero-Copy Binary Streaming & Open Standards (planned)
- [x] FlatBuffers schema & streaming profile (`schemas/flatbuffers/tsm_hydro_frame.fbs`) for bulk 3DEP terrain, Indiana DNR FEPs, and 4D hydraulic time-step frames (`docs/architecture/BINARY-DATA-PROFILES.md`)
- [x] OGC CityGML 3.0 / CityJSON 2.0.2 round-trip structural/CRS/vertex validator (`backend/converters/cityjson_roundtrip.py`, `POST /api/v1/converters/cityjson-roundtrip`)
- [ ] Optional ConnectRPC / `openmi.proto` service smoke-tested with `grpcurl`

## P9 — Community Resilience, Alerts & Mitigation Grants (planned)
- [ ] Offline-first field telemetry sync (Meshtastic / local cache) with provenance hashes
- [x] Flood-watch threshold alert evaluator with fail-closed datum & staleness checks (`backend/engineering/flood_watch_and_grants.py`, `POST /api/v1/resilience/flood-watch-evaluate`)
- [x] Mitigation grant readiness packet evaluator for FEMA FMA / HMGP / BRIC (`POST /api/v1/resilience/mitigation-grant-readiness`)

## P10 — Governance, Packaging & Long-Term Verification (planned)
- [x] Version-controlled editable `.drawio` architecture diagram (`docs/architecture/tsm-4d-architecture.drawio`)
- [ ] Reproducible air-gapped Docker Compose bundle & Windows 11 UE5.8 Shipping acceptance logs
- [ ] Ongoing nightly federal API drift monitoring & open community PE peer-review archive

## Completion sequencing

1. **P0:** maintain a green, exact-SHA CI baseline and production artifact provenance; repair failures before feature expansion.
2. **P1:** finish geospatial evidence coverage and source-recovery tests using pinned authoritative datasets.
3. **P1:** finish county-scale terrain/mesh tests with recorded data, output hashes, seam checks, and performance measurements.
4. **P2:** finish GPU/browser/device integration only on supported hardware, with a CPU reference and measured compatibility matrix.
5. **P2–P5:** harden remaining API surfaces, LOMA evidence packets, and engineering packages with contract tests, observability, and accessibility checks.

The detailed acceptance criteria for the five terrain/geospatial gaps are in the [technical gaps registry](docs/validation/NOT-COMPLETE-REGISTRY-2026-10-18.md).

## Acceptance policy
A roadmap item is complete only when implementation, tests, documentation, security review, and observable CI evidence exist. Directory creation alone is not completion. A PoC validates an approach; it does not constitute a complete subsystem.
