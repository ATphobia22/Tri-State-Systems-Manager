# Posey published 3D Tiles and source reconciliation audit — 2026-11-28 UTC

Classification: **STRUCTURAL_AND_ID_AUDIT_ONLY_NOT_ENGINEERING_ACCEPTANCE**.

This is a reproducible byte/identity audit of the published main-branch tileset against the official Indiana Posey footprint inventory captured by the current source-inventory candidate workflow. It does not certify roof heights, ground elevations, datum transformations, survey accuracy, photorealism, engineering use, or regulatory acceptance.

## Exact inputs

| Input | Workflow / commit | SHA-256 |
|---|---|---|
| Main GitHub Pages artifact | [deploy run #46133901221](https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/46133901221), main `03775a970a96b2ec1594a5f259ac2d47150cf98d` | `10dfb678d03c4275c90e9d50a8bbc292fe8de860333e3520a063bf0cb57911a7` |
| Standalone building tiles artifact | same deployment run | `6f909dc9422fe36561a219e8d3ff37704ce46fb61ef61dd48b0f71ac90ab65f1` |
| Official Posey source inventory artifact | [PR #751 source inventory run #46176664630](https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/46176664630) | `11578f49605efa28e3dbfb90643c7c591fae123f943abc5c69f792a46c83565e` |
| Source inventory JSON | from the source-inventory artifact | `e7f8af97567449368882afb835404f94c3ca4a499e32b69e4ad452c875e0595f` |
| Height-gap evidence artifact | [PR #751 height-gap run #46176664462](https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/46176664462) | `9141bc251676e964acb81c5c83f97d2f62a7c2d2608f879addc4cb6e541ac803` |

The source inventory reports 23,082 official Posey OBJECTIDs, 116 downloaded geometry pages, complete source identity, source CRS WKID 3857, no Z values, and `survey_grade=false`, `heights_complete=false`, `dem_coverage_verified=false`. Its sorted-ID digest is `899240c53ceb40aa63a2b1ee1f97e0b0e34326ddf708d8fdd74d0fa8b506689a`. The source inventory is a PR #751 candidate artifact, not a merged main-branch data release; the published tiles are from the exact main deployment run above.

## Independently reproduced published asset counts

The `github-pages` artifact contains 14,041 files (approximately 365 MiB extracted). The root `3d-tiles/tileset.json` points to `buildings-lidar-12450/tileset.json`. The nested building tileset contains:

| Check | Result |
|---|---:|
| GLB tile files | 718 |
| Unique OBJECTIDs decoded from `EXT_structural_metadata` | 20,517 |
| Duplicate mesh OBJECTIDs | 0 |
| Mesh OBJECTIDs absent from official source IDs | 0 |
| Official source IDs absent from mesh | **2,565** |
| SHA256SUMS entries | 1,797 |
| SHA256SUMS entries verified | **1,797** |
| Unmanifested tile files | 0 |
| GLB texture references | 0 |
| GLB image references | 0 |
| KTX2 assets in building tile folder | 0 |

The GLBs declare `EXT_mesh_features` and `EXT_structural_metadata`. Their OBJECTID values are unique across the 718 files and fall in the observed ID range 740296–763375. This verifies the tile package's structural metadata and checksums, not the geometric correctness of each mesh or the vertical accuracy of its coordinates.

The screening GeoJSON contains 22,815 unique `sourceObjectId` values. Reconciliation against the 23,082 official IDs found:

- 267 official IDs absent from the screening GeoJSON; no screening IDs outside the official inventory.
- 2,565 official IDs absent from the 20,517-feature mesh.
- 27 mesh IDs absent from the screening GeoJSON.
- 2,325 screening GeoJSON IDs absent from the mesh.

The root tileset itself declares `sourceIdsReconciled=false`, `sourceInventoryVerified=false`, `completenessStatus=PARTIAL_SOURCE_UNVERIFIED`, `geojsonCountIsNotMeshCount=true`, and `meshCoverageIndependentlyAccepted=false`. Those declarations are consistent with this audit.

The separate `tsm-buildings-3d-tiles` workflow artifact contains only `buildings-3d.json`, the root `tileset.json`, and `SHA256SUMS`; it does not include the nested `buildings-lidar-12450` content. It is therefore not a self-contained portable 3D Tiles package. The complete referenced content is present in the GitHub Pages artifact.

The published Posey preview tileset records 20,517 preview meshes against 23,082 footprints and uses a single GEOID18 separation at one anchor for approximate display alignment. Its own metadata says `engineeringUse=false`. A single-anchor offset is not a regional vertical transformation and does not satisfy the datum lock.

No KTX2, texture images, or photorealistic facade evidence were found in the current building GLBs. The 28 terrain GLBs are also derived visualization assets; this does not establish bathymetry or a verified DTM/DSM.

## Current source-height evidence (PR #751 candidate run)

The official inventory/height workflow reports:

| Classification | Count |
|---|---:|
| Observed height records | 11,825 |
| Derived height records | 8,693 |
| Unavailable heights | **2,564** |
| DEM-sampled buildings | 246 |
| DEM-unavailable buildings | **22,836** |

Unavailable-height reasons: 272 insufficient ground returns, 24 insufficient roof returns, and 2,268 tree-confounded roof returns. The adjacent-COPC retry inspected 142 candidates, recovered 1 building, left 141 unavailable, and verified 121/121 referenced tiles. The workflow labels the result informational-only, with engineering and regulatory use false. The 2,565 mesh gap, 2,564 unavailable-height count, and 267 missing screening geometries are separate reconciliations and must not be conflated.

## Reproduction

The new standard-library-only auditor is `scripts/geospatial/audit_published_posey_tiles.py`. Its fixtures are in `tests/test_audit_published_posey_tiles.py`. For the exact artifacts above, after extracting the three inputs:

```bash
python3 -m py_compile scripts/geospatial/audit_published_posey_tiles.py
python3 -m unittest discover -s tests -p 'test_audit_published_posey_tiles.py' -v
python3 scripts/geospatial/audit_published_posey_tiles.py \
  --source-inventory /path/to/posey-source-inventory.json \
  --source-pages-dir /path/to/raw-pages \
  --screening-geojson /path/to/3d-tiles/buildings-3d.json \
  --root-tileset /path/to/3d-tiles/tileset.json \
  --output /path/to/posey-published-tiles-audit.json
```

The real artifact run returned exit code **2** and preserved its JSON receipt because coverage is incomplete. The 11 deterministic tests pass; they exercise complete fixtures, missing source IDs, extra IDs, duplicate mesh IDs, checksum mismatch, unmanifested files, malformed metadata, source digest mismatch, missing nested tileset, and CLI fail-closed behavior. CI runs fixtures only; it does not claim to download or certify production source data.

## Next production actions

1. Reconcile the 2,565 missing mesh IDs against the official 23,082-ID inventory, preserving unavailable reasons per ID.
2. Publish newly measured/derived building geometry only with its original provenance and classification; do not promote the 8,693 derived heights to observed.
3. Rebuild the bounded tile package so the root, nested tileset, subtrees, GLBs, and checksum manifest are portable together.
4. Recover DEM coverage and establish source-specific horizontal/vertical transformations; do not use the single-anchor display offset for engineering.
5. Acquire lawful original facade imagery before attempting textured LOD3; KTX2 remains absent.
6. Keep the full 15 release gates and 7 CE-C DoD gates open until independent evidence and qualified human review exist.

This audit does not approve a merge, an engineering product, a building height, a datum transformation, or regulatory use.
