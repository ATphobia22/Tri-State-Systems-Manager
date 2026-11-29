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
| 4. Historical/live observations and scenarios | `scripts/flood-forecasting/run_all.py`; existing USGS observation and telemetry adapters; H3 journal/scheduler work in PR #762; shared PostgreSQL journal API in PR #763 | PR #762 is browser-local IndexedDB persistence and a bounded event scheduler. PR #763 adds a separate operator-write/anonymous-read PostgreSQL journal, but it is not deployed or wired to IndexedDB sync; official weather ingestion and validated temporal simulation remain separate gates. |
| 5. Unified 3D/4D renderer | `tsm-console/src/routes/TriStateAtlasView.tsx`; `tsm-console/src/lib/webgpu-hierarchical-z.ts`; `tsm-console/src/lib/webgpu-hierarchical-z-cull.ts`; `tsm-console/src/lib/webgpu-volumetric-terrain.ts`; `tsm-console/src/gpu/open-world-raytracer.ts`; `scripts/geospatial/TERRAIN-QUANTIZED-MESH.md` | WebGPU experiments and WebGL fallback code exist. They do not prove visual parity or real-device frame-time/VRAM. External PMTiles/range work remains separately gated; production GLBs inspected in this snapshot contain no images or KTX2/BasisU textures. |
| 6. Hydraulic and geotechnical analysis | `backend/api/v1/hecras_solver.py`; `scripts/flood-forecasting/run_all.py`; `backend/db/postgis_raster_optimize.sql` | Adapters and contracts are not calibrated HEC-RAS 1D/2D, MODFLOW or SWMM results. No independent survey/solver benchmark deltas are accepted by this tracker. |
| 7. Provenance, uncertainty and human authority | `backend/sde_evidence_adapter.py`; `tests/test_sde_evidence_bridge.py`; `tests/test_tsm_geodetic_adapter.py`; `tsm-console/server/store/evidence-store.mjs` | Existing hash/ledger code is reusable. Full artifact-by-artifact chain audit, signed checkpoints, inclusion/consistency proofs and authorized human sign-off remain separate requirements. |
| 8. Review-ready civil reporting | No verified `ce_c_packet.typ` or Typst compile receipt was found in the current main-branch code search. | Do not claim Typst/PDF reporting acceptance until a real template is compiled, its PDF content is checked, and human signature fields remain reserved. |
| 9. Reproducible deployment and air-gap operation | `.github/workflows/offline-runtime-windows.yml`; `docs/OFFLINE-RUNTIME.md`; `docs/DEPLOYMENT.md`; `tsm-console/package.json` desktop build scripts | Tauri/offline packaging exists. A clean network-disabled Windows host, native UE5.8 Shipping binary, portable USB, backup/restore and complete offline profile still require separate receipts. |

### Cross-cutting interoperability gaps

- OGC API Features/CQL2 text+JSON conformance and advertised collection allowlists are not established by the current search or CI evidence. Do not advertise unsupported conformance classes.
- 3DCityDB v5 and CityGML/CityJSON tooling are documented; a pinned v5 image/schema migration, PostGIS integration test, import/export round-trip and least-privilege role test remain required.
- KTX2/BasisU is not present in the audited production GLB tiles. No facade image assets were embedded. LOD2 geometry is not photorealistic LOD3.
- H3 PR #762 keeps user-entered cell notes local. PR #763 adds an append-only shared PostgreSQL journal with restricted-by-default reports and anonymous public reads, but the companion API is not deployed and no IndexedDB synchronization is implemented. Per-cell entity lifecycle, explicitly simulated wildlife and official weather/season ingestion remain unimplemented.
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

## Evidence snapshot — 2026-11-28 (refreshed 22:04 UTC)

- Current main SHA: `03775a970a96b2ec1594a5f259ac2d47150cf98d`. The exact-main check-run API snapshot contained 31 records: 26 success, 3 skipped and 2 cancelled, with no failed or in-progress entries at read time. This raw inventory can include superseded attempts; the production watch scopes checks to exact-main workflow-run/check-suite attempts.
- Main production deployment run #46133901221 completed successfully for that SHA. Latest observed main verification-watch run #46191538174 completed successfully at 2026-11-28T21:25:45Z for the same SHA. Its build-pinned publication proof reports `REMOTE_SAMPLES_MATCH_BUILD`, 3 sampled files matching the build out of 14,040 manifested files, receipt SHA-256 `401605351c2d783025c99bc6cf024a59bb5dc21690c3bab8bec6192fcf422dfd`, `regulatoryAcceptance=false`, and `surveyAccuracyVerified=false`. This is sampled publication evidence, not a full-file mirror or scientific acceptance.
- The main watch workflow is scheduled at minutes 7, 27 and 47. No 21:47Z run was present in the refreshed main run list at 22:04Z; the latest observed run remained 21:25:45Z. Treat this as a cadence/evidence gap, not a successful 21:47 verification.
- Posey PR #751 exact head `649501febf9b8b732ccdffe4cde551856d67af9a` is 13 commits ahead and 0 behind current main. Its Building 3D Tiles gate failed. Run #46176664462 reports 23,082 footprint IDs, 11,825 observed heights, 8,693 derived heights and 2,564 unavailable; 246 DEM samples and 22,836 DEM-unavailable records; adjacent COPC retry recovered 1 of 142 candidates and verified 121/121 requested tiles. This is incomplete source coverage, not countywide acceptance.
- COPC reconciliation PR #756 exact head `ebfaf629276100375fbc1d3f01398b7d86b0d3cb` is 11 commits ahead and 0 behind main, remains draft, and its Building 3D Tiles gate failed. Run #46176133008 reports 11,826 observed, 8,689 derived and 2,567 unavailable; 247/247 tiles verified; adjacent retry recovered 538/682 candidates, leaving 144 unresolved. Do not combine its counts with PR #751's later run.
- Legacy PR #696 remains open but is diverged: its head `c73156b871c01e7f85336ee176703adcc9de8d5e` is 4 commits ahead and 85 behind main. Its earlier Building 3D Tiles gate failed. It is not a merge candidate; PR #756 is the newer reconciliation branch.
- PR #759 audit/gate-map branch head `fe7ea0625167d3cd4df8f6d73a753a452f4d7c59` is 26 commits ahead and 0 behind main. Its 15 exact-head workflow runs completed successfully, but the PR remains draft and still requires independent review.
- PR #761 unified-viewer branch head `49561e089a1701a3d23276d849ce4be2c0e26c52` is 5 commits ahead and 0 behind main. Its 25 exact-head checks are 23 success and 2 skipped; it remains draft. The viewer has not been accepted or merged.
- PR #762 H3 local-journal/scheduler branch head `9e59e4deb04144ad81738b1a4e0aef1b52ba0a8a` is 36 commits ahead and 0 behind main. Its 24 check runs are 19 success, 2 skipped and 3 in progress (Linux, Windows and macOS desktop jobs). It is non-draft but has no recorded review; do not merge while packaging checks remain active.
- PR #763 adds the separate shared PostgreSQL journal API. It is open, non-draft, based on main, not deployed, and has no recorded review. Its current head was updated after the initial CI attempt; only the newest exact-head check state is authoritative. It does not synchronize local IndexedDB records.
- PR #755 was merged into main at `03775a970a96b2ec1594a5f259ac2d47150cf98d` on 2026-11-28T10:10:27Z.
- PR #753 and #754 are still separate open implementation candidates with overlapping backend router/site-constant paths. Their green checks do not replace independent review or a deliberate reconciliation decision.
- Drive upload of validated tiles, manifests and the named `TSM-building-database.zip` was not independently verified. GitHub Actions artifacts and Library-indexed files are not Drive archival receipts.

## Update protocol

1. Refresh main SHA, open PR heads/bases, exact-head check runs, failed job logs, deployment run, public-byte receipt and the 20-minute watch cadence before changing this file.
2. Add evidence links, source hashes, command lines, actual counts and limitations; never replace an unavailable value with zero or a fabricated estimate.
3. Keep PR-only checks separate from main/deployment evidence. A draft or unreviewed PR is not an accepted release.
4. Promote a gate only after its own required evidence and authorized review are attached. Keep all other gates UNVERIFIED.
5. Do not merge a PR until it is non-draft, current-main based, conflict-free, independently reviewed and every required check on its exact head passes.


## Evidence delta — 2026-11-29 (UTC)

This delta supersedes only the status/counts above where newer run evidence exists; the 2026-11-28 snapshot is retained as historical evidence.

- **Main:** `03775a970a96b2ec1594a5f259ac2d47150cf98d` remains the latest observed `main` SHA. No PR was merged during this iteration.
- **Exact-main CI:** the production-watch artifact recorded 16 exact-main push workflow runs, all successful. Its check inventory contained 27 completed records (23 success, 3 skipped, 1 cancelled); the cancelled record had no exact workflow-run binding. The production-watch gate itself passed.
- **Published deployment:** watch run [#46191538174](https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/46191538174) succeeded at 2026-11-28T21:25:45Z for the exact main SHA. Root, atlas and Cesium routes were independently reachable. The build-pinned receipt reports `REMOTE_SAMPLES_MATCH_BUILD`, 3 verified samples of 14,040 manifested files, receipt SHA-256 `401605351c2d783025c99bc6cf024a59bb5dc21690c3bab8bec6192fcf422dfd`, `regulatoryAcceptance=false` and `surveyAccuracyVerified=false`. This is sampled publication evidence, not a complete remote mirror.
- **Watch cadence:** `.github/workflows/production-verification-watch.yml` remains configured for minutes 7, 27 and 47. No later scheduled run than #27 appeared in the latest main run inventory as of 2026-11-29T01:35Z. The cadence gap remains open. The main-branch watch artifact still contains 15 release-gate rows; the 22-row ledger in this draft PR has not reached main.
- **H3 PR #762:** exact head `a7c8b66bf05271e50be1a3a1ed0727a1c76f3327`, based on current main. This iteration replaced deterministic colon-concatenated scheduler lease tokens with 256-bit Web Crypto tokens and added a regression test for the old worker/event-ID collision. The official-source bridge now requires explicit `observed` or `derived` evidence class, uses `observedAt` only for observations and `startTime` only for forecast-valid time, stores forecast validity separately, and labels missing vertical datum `not-provided` rather than `not-applicable`. Focused H3 tests passed: scheduler 14/14, source bridge 7/7, journal 11/11. The full console suite passed 80 test files / 514 tests; `npm run ci` passed; backend pytest/unittest passed 629 with 10 skipped, 3 warnings and 20 subtests. CodeQL, headed visual, remote runtime, Storybook, native UE5.8 contract, typecheck and geospatial checks passed at the recorded head. Production console build and Windows x64 packaging were still running at snapshot time. No human review is recorded; do not merge.
- **H3 PR #763:** exact head `195a50aa1b60d8320d5ed1efd69fbaf4cba6d3b0`, based on current main; all 22 observed checks completed without failure. No human review is recorded. Its shared PostgreSQL journal API remains a separate PR and is not yet synchronized with the browser IndexedDB journal.
- **Viewer PR #761:** remains draft on base `45e3ce92f0de9e3ea5be764e31a37e22d64861cf`; its checks were green, but it is not merged and its base is behind current main.
- **Posey PR #751:** latest failed build-tiles run #46195922240 / job 141165699719 confirms the live official inventory at 23,082 IDs. Height disposition: 11,826 observed, 8,692 derived, 2,564 unavailable; DEM sampled for 246 and unavailable for 22,836. Adjacent COPC retry recovered 1 of 142 candidates and verified 121/121 requested tiles. The failure is the unresolved 2,564-height acceptance gate, not a successful countywide build.
- **COPC reconciliation PR #756:** remains draft on stale base `45e3ce92f0de9e3ea5be764e31a37e22d64861cf`. Run #46205762924 was still executing the neighboring-tile retry step at the last inspection; no final count or accepted tile artifact is available yet. Do not reuse earlier #696 counts as this run's result.
- **Legacy PR #696:** remains non-mergeable and 85 commits behind current main. Its older run #44841474840 had 20,515/23,082 height-linked (11,826 observed + 8,689 derived), 2,567 unavailable; 538/682 adjacent candidates recovered and 247/247 tiles verified. It is superseded for reconciliation by #756.
- **Building archive:** the accessible Library copy `/TSM-building-database.zip` (archive SHA-256 `65caf8f3a94eaf804e5d1965bd7e302c20843d9b4bb10566fe4d8970f77bf5c9`) contains a 23,082-row SQLite snapshot. Independent re-check returned SQLite integrity `ok`, no foreign-key errors, 12 invalid footprints, 1 geometry mismatch, 12,155 `DEFAULT_RURAL_MEDIAN` heights and 10,927 `OVERTURE_NEAREST_20M` heights; assets/jobs/reviews are all empty. Its own README labels it a snapshot audit only, with no independent source or elevation verification. A non-null height in this archive is not a measured height.
- **Starter archive and Drive:** `tsm-open-core-starter.zip` is listed in the Library at `/Tri-State Systems Manager/tsm-open-core-starter.zip` (5,575 bytes), but its bytes could not be materialized/read in this session; no integration is claimed. The connected Google Drive folder and upload API were not available in this run. The Library archive and GitHub Actions artifacts are not Drive receipts; no validated reconstruction tile was uploaded to the requested Drive folder.
- **Historical watch failures:** prior run #46108743182 was against old main `45e3ce92f0de9e3ea5be764e31a37e22d64861cf`. Its logs showed the parse gate rejecting non-public package-lock resolved URLs and CI/geospatial checks rejecting an unpinned `:latest` image in `auto-3d-city-builder/docker/docker-compose.yml`. Current main's exact-main workflow set is green; retain these as historical failures, not current main failures.

All 22 gates remain **UNVERIFIED** until their own independent evidence and required human review exist. CI and sampled publication do not establish survey accuracy, solver validation, regulatory acceptance or human engineering approval.
