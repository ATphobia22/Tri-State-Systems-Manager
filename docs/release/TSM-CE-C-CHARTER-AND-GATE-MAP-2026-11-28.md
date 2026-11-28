# TSM civil and geodetic digital-twin charter — phase map and 22-gate tracker

**Snapshot:** 2026-11-28 (UTC)  
**Repository:** [ATphobia22/Tri-State-Systems-Manager](https://github.com/ATphobia22/Tri-State-Systems-Manager)  
**Scope:** Posey County, Indiana (FIPS 18129), Mount Vernon 47620 first; retain the existing eight-county boundary contract. Any Wabash County, Illinois expansion requires a separately approved boundary configuration and evidence.

This document is a durable implementation map, not a design certification. It distinguishes code that exists, work in review branches, observed data, derived data, simulation, and evidence that remains unavailable. A CI pass, a source checksum, a rendered mesh, or an AI result is not a survey, engineering approval, FEMA determination, or regulatory certification. Human Authority Final.

## Operating invariants

- Preserve free anonymous public viewing; no sign-in, Cesium ion, paid API, or proprietary imagery is a core-runtime requirement.
- Keep the open-source core React/TypeScript/Vite + MapLibre/Cesium, with a separately packaged Tauri offline Windows runtime. Unreal Engine and HEC-RAS remain optional external integrations.
- Keep headless acquisition, validation, database work and solver interfaces independent of a headed renderer.
- Preserve original agency records and native CRS, vertical datum, units, epoch, licence, source URL/version and SHA-256. Unknown datum, failed transform or missing lineage quarantines the affected scientific product; it must not silently replace an unrelated visual layer.
- Keep `OBSERVED`, `DERIVED`, `ESTIMATED`, `SIMULATED` and `UNAVAILABLE` separate. A fallback/default/Overture value is never a measured height.
- Do not synthesize terrain, bathymetry, roof heights, facade photography, solver output, benchmark results, human approvals or certification.
- Preserve non-destructive scenario edits and immutable source/baseline records. Human approval is a separate signed state, not a CI status.

## Nine-phase implementation map

| Phase | Existing canonical modules / review work | Current boundary |
|---|---|---|
| 1. Architecture, identity and governance | `tsm-console/src/routes/TriStateAtlasView.tsx`; `tsm-console/src/components/RootLayout.tsx`; `backend/api/v1/twin_router.py`; `docs/architecture/OPEN-WORLD-4D-DIGITAL-TWIN-TRI-STATE-2026-11-14.md`; viewer consolidation PR #761 | The unified-viewer branch is still draft. Keep one canonical map/layer registry; do not add a competing app. |
| 2. Authoritative geodetic acquisition and terrain | `scripts/geospatial/auto-3d-city-builder/`; `scripts/geospatial/extract_lidar_heights.py`; `scripts/geospatial/extract_derived_heights_copc.py`; `scripts/geospatial/retry_adjacent_copc_heights.py`; PR #751 source-inventory and disposition workers | Fresh official Posey count is 23,082 IDs. The current fresh run reports 11,825 observed heights, 8,693 derived heights and 2,564 unavailable; ground DEM sampling is 246, with 22,836 unavailable. Adjacent COPC retry recovered 1/142 candidates and verified 121/121 tile downloads. This is incomplete coverage, not acceptance. |
| 3. Semantic city model and building exchange | `scripts/geospatial/citygml_compiler.py`; `docs/3D-TILES-CITYGML-PIPELINE.md`; `auto-3d-city-builder/pipeline/import_citygml.sh`; `backend/db/postgis_raster_optimize.sql`; `scripts/geospatial/reconcile_published_buildings.py`; `scripts/geospatial/validate_posey_building_dispositions.py` | CityGML/3DCityDB v5 commands and compiler documentation exist, but v5 schema compatibility, CityJSON round-trip and production database migrations are not independently evidenced. Do not treat a legacy v3 exporter as v5-compatible. |
| 4. Historical/live observations and scenarios | `scripts/flood-forecasting/run_all.py`; existing USGS observation and telemetry adapters; H3 journal/scheduler work in PR #762 | PR #762 is browser-local IndexedDB persistence and a bounded event scheduler. It is not a server-synchronized global journal, official weather ingestion, or a validated temporal simulation. |
| 5. Unified 3D/4D renderer | `tsm-console/src/routes/TriStateAtlasView.tsx`; `tsm-console/src/lib/webgpu-hierarchical-z.ts`; `tsm-console/src/lib/webgpu-hierarchical-z-cull.ts`; `tsm-console/src/lib/webgpu-volumetric-terrain.ts`; `tsm-console/src/gpu/open-world-raytracer.ts`; `scripts/geospatial/TERRAIN-QUANTIZED-MESH.md` | WebGPU experiments and WebGL fallback code exist. They do not prove visual parity or real-device frame-time/VRAM. External PMTiles/range work remains separately gated; production GLBs inspected in this snapshot contain no images or KTX2/BasisU textures. |
| 6. Hydraulic and geotechnical analysis | `backend/api/v1/hecras_solver.py`; `scripts/flood-forecasting/run_all.py`; `backend/db/postgis_raster_optimize.sql` | Adapters and contracts are not calibrated HEC-RAS 1D/2D, MODFLOW or SWMM results. No independent survey/solver benchmark deltas are accepted by this tracker. |
| 7. Provenance, uncertainty and human authority | `backend/sde_evidence_adapter.py`; `tests/test_sde_evidence_bridge.py`; `tests/test_tsm_geodetic_adapter.py`; `tsm-console/server/store/evidence-store.mjs` | Existing hash/ledger code is reusable. Full artifact-by-artifact chain audit, signed checkpoints, inclusion/consistency proofs and authorized human sign-off remain separate requirements. |
| 8. Review-ready civil reporting | No verified `ce_c_packet.typ` or Typst compile receipt was found in the current main-branch code search. | Do not claim Typst/PDF reporting acceptance until a real template is compiled, its PDF content is checked, and human signature fields remain reserved. |
| 9. Reproducible deployment and air-gap operation | `.github/workflows/offline-runtime-windows.yml`; `docs/OFFLINE-RUNTIME.md`; `docs/DEPLOYMENT.md`; `tsm-console/package.json` desktop build scripts | Tauri/offline packaging exists. A clean network-disabled Windows host, native UE5.8 Shipping binary, portable USB, backup/restore and complete offline profile still require separate receipts. |

### Cross-cutting interoperability gaps

- OGC API Features/CQL2 text+JSON conformance and advertised collection allowlists are not established by the current search or CI evidence. Do not advertise unsupported conformance classes.
- 3DCityDB v5 and CityGML/CityJSON tooling are documented; a pinned v5 image/schema migration, PostGIS integration test, import/export round-trip and least-privilege role test remain required.
- KTX2/BasisU is not present in the audited production GLB tiles. No facade image assets were embedded. LOD2 geometry is not photorealistic LOD3.
- H3 work in PR #762 keeps user-entered cell notes local. Global/server synchronization, per-cell entity lifecycle, explicitly simulated wildlife and official weather/season history remain unimplemented.
- The connected Drive folder is the required archive destination: `Tri-State System Manager/Building Reconstruction` (folder ID `1UQiTJ9DvK-wnwJZ3YyPph5zl-_VCkqj-`). A GitHub Actions artifact is not a Drive upload. A Drive receipt must include the destination file ID, byte count, SHA-256, source manifest and resumable checkpoint.

## 15 release gates + 7 CE-C definition-of-done gates

Every gate begins **UNVERIFIED**. A gate may be promoted only when its own independent evidence is attached, reproducible and reviewed. The monitoring workflow collects current-main CI and public publication evidence but never certifies a civil, hydraulic, geodetic or regulatory result.

| Gate | Requirement | Evidence needed for acceptance |
|---|---|---|
| 01 | Authoritative acquisition and checksums | Official source receipt, exact response/file SHA-256, licence, source version and complete inventory |
| 02 | Cross-state CRS and vertical datum | Native CRS/units/epoch, documented regional engineering CRS, independently verified horizontal/vertical transforms and fail-closed tests |
| 03 | Terrain and bathymetry | Authoritative DTM/DSM/bathymetry, datum controls, seam and submerged-survey checks |
| 04 | Building inventory and geometry | Fresh authoritative IDs, one disposition per ID, measured-height evidence, uncertainty and mesh parity |
| 05 | Semantic identities and relationships | Stable IDs, CityGML/CityJSON semantics, source relationships and topology tests |
| 06 | Historical and live observations | Official timestamps, station-specific units/datum, historical/live replay and scenario isolation |
| 07 | Non-destructive earthwork | Immutable baseline, reversible scenario edits, cut/fill volume method and independent volume checks |
| 08 | Hydraulic and geotechnical benchmarks | Calibrated model inputs, independent solver/survey reference deltas and uncertainty |
| 09 | Infrastructure topology and uncertainty | Authorized asset inventory, connectivity checks and explicit positional/attribute uncertainty |
| 10 | 3D Tiles and GLB integrity | Every content/subtree reference, GLB/metadata validity, per-ID reconciliation and SHA-256 |
| 11 | Headed cinematic navigation | Real headed browser/GPU traversal, screenshots, frame-time and VRAM measurements on named hardware |
| 12 | Anonymous public access | No-account route/API/query tests, not merely a successful HTTP landing page |
| 13 | Windows 11 offline Shipping | Clean network-disabled native Windows Shipping launch, package hashes and staged dependencies |
| 14 | Independent CI and deployment | Exact-main required checks, immutable build receipt and independent public-byte comparison |
| 15 | Human engineering review and regulatory screening | Qualified human review, signed disposition and applicable agency determinations |
| 16 | Geodetic/datum lock | Verified source transformations and pytest fail-closed CRS/datum negative paths |
| 17 | 3D photorealism/LoD | Validated LoD2/3, authentic source-backed textures, 3D Tiles validator and real-device performance benchmark |
| 18 | 4D continuity | Playwright historical/live/construction/flood scenario scrub, temporal ordering and state isolation |
| 19 | Hydraulic/civil accuracy | Independent survey/solver deltas and uncertainty; separate tolerances for linear values, volumes and velocities |
| 20 | Cryptographic provenance | Audit every artifact hash, deterministic ledger consistency/inclusion proofs and authorized human sign-off |
| 21 | Reporting | Actual Typst compile, review-ready PDF content verification and reserved human certification fields |
| 22 | Air-gap portability | Preloaded offline profile, no-network execution proof, Windows-native tests and portable dependency/data bundle |

The 0.05 ft (15.24 mm) target is only a specified linear benchmark where justified by the source and survey method; it is not a blanket countywide accuracy claim. Volume and velocity tolerances must be defined separately before testing.

## Evidence snapshot — 2026-11-28

- Main at audit: `03775a970a96b2ec1594a5f259ac2d47150cf98d`. Its exact-main check-run inventory had 28 checks: 25 success, 2 skipped and 1 cancelled; zero failures and zero pending checks were present at the read time.
- Main deployment run #46133901221 completed successfully. The separately downloadable production bundle was independently inspected; its archive SHA-256 was `e7b65c215218278816f9aa97eb24c18e78a69e1d4fafd97eefab695e409f9661`.
- That production bundle contained 718 GLB content tiles, 539 JSON subtrees, 539 subtree buffers and 1,797 manifest entries. All manifest hashes matched. The GLBs contained 20,517 unique feature IDs with no duplicate IDs. The screening GeoJSON contained 22,815 unique `sourceObjectId` values: 20,490 IDs overlapped, 27 mesh IDs were absent from the screening GeoJSON, and 2,325 GeoJSON IDs had no mesh. GLBs contained `EXT_mesh_features` and `EXT_structural_metadata`, but no images or KTX2/BasisU. The root tileset explicitly marks the mesh layer `DERIVED`, `PARTIAL_SOURCE_UNVERIFIED`, `sourceIdsReconciled=false`, `engineeringUse=false` and `regulatoryUse=false`. These are structural findings, not engineering acceptance.
- The latest observed production verification-watch run on main was #46150869721 at 2026-11-28T13:41:33Z. It succeeded and verified anonymous root/atlas/cesium routes plus sampled published bytes against the build receipt. No later watch run for the same main SHA was present at the 20:45Z read; the configured 20-minute schedule therefore has a cadence/evidence gap requiring investigation.
- Fresh Posey run #46176664462 reports official source identity count 23,082, but geometry download is not complete. It reports 11,825 observed heights, 8,693 derived heights, 2,564 unavailable heights, 246 DEM samples and 22,836 DEM-unavailable records. Adjacent COPC retry recovered 1 of 142 candidates; all 121/121 requested tiles verified. The run is informational and not engineering/regulatory acceptance.
- PR #762 H3 work is not merged. On its exact head `ab52fc5f479904af5656fa02aba0217b32080b08`, focused Parse Gate passed 502 Vitest tests (H3 journal 11, scheduler 9, cell entry 2); headed Cypress passed 27/27. macOS/Windows desktop packaging and the Windows offline runtime package remained in progress at the snapshot; the production web build and headed Cypress run had completed.
- PR #761 unified viewer remains draft despite 25 exact-head checks passing; independent human review is still required. Superseded PR #760 was closed only after its changed paths were verified in #761; no merge was performed.
- PR #751 remains gated by unavailable heights; PR #756 remains draft; stale PR #696 is 85 commits behind current main and is not a merge candidate.
- Drive upload of the audited production tile bundle and the named `TSM-building-database.zip` was not verified in this run. Do not treat downloaded GitHub Actions artifacts as Drive archival evidence.

## Update protocol

1. Refresh main SHA, open PR heads/bases, exact-head check runs, failed job logs, deployment run, public-byte receipt and the 20-minute watch cadence before changing this file.
2. Add evidence links, source hashes, command lines, actual counts and limitations; never replace an unavailable value with zero or a fabricated estimate.
3. Keep PR-only checks separate from main/deployment evidence. A draft or unreviewed PR is not an accepted release.
4. Promote a gate only after its own required evidence and authorized review are attached. Keep all other gates UNVERIFIED.
5. Do not merge a PR until it is non-draft, current-main based, conflict-free, independently reviewed and every required check on its exact head passes.
