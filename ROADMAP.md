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
- [ ] Add nightly `nfhl:validate` drift job and NLD read-only overlay verification

## P3 — Cinematic & multi-engine 3D
- [x] Multi-engine 4D Workstation switching live between **MapLibre 4D**, **Babylon.js 9.26.1 3D Tiles 1.1**, and **Cesium 4D**
- [x] ACEScg + Lumen documentation gates on `main`
- [ ] Clean air-gapped Windows 11 UE5.8 Shipping executable acceptance with FPS/VRAM logs

## P4 — Evidence / LOMA & regulatory packets
- [x] CE-C Command HUD (`LAG`/`LFE` vs. effective `BFE`) and SHA-256 / Typst screening packet export
- [ ] Case 26-05-2022A human-gated review packet (FIRM → BAFL → field survey)

## P5 — Engineering packages
- [x] Core surveying/COGO/geodesy modules and deterministic tests in `tools/survey/` & `tsm-console/src/lib/`
- [ ] Full LandXML / OpenMI / forecasting / approval-workflow package hardening and contract coverage

## Completion sequencing

1. **P0:** maintain a green, exact-SHA CI baseline and production artifact provenance; repair failures before feature expansion.
2. **P1:** finish geospatial evidence coverage and source-recovery tests using pinned authoritative datasets.
3. **P1:** finish county-scale terrain/mesh tests with recorded data, output hashes, seam checks, and performance measurements.
4. **P2:** finish GPU/browser/device integration only on supported hardware, with a CPU reference and measured compatibility matrix.
5. **P2–P5:** harden remaining API surfaces, LOMA evidence packets, and engineering packages with contract tests, observability, and accessibility checks.

The detailed acceptance criteria for the five terrain/geospatial gaps are in the [technical gaps registry](docs/validation/NOT-COMPLETE-REGISTRY-2026-10-18.md).

## Acceptance policy
A roadmap item is complete only when implementation, tests, documentation, security review, and observable CI evidence exist. Directory creation alone is not completion. A PoC validates an approach; it does not constitute a complete subsystem.
