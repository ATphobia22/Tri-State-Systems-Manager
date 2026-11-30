# Ohio–Wabash corridor expansion — implementation contract

## Scope boundary

The regional expansion uses two authoritative, source-identified mainstem datasets:
- Ohio River mainstem through the Indiana, Illinois, and Kentucky tri-state geography.
- Wabash River mainstem through the Indiana and Illinois tri-state geography.

The production route extents must be established from current USGS 3D Hydrography Program (3DHP) source records and documented route endpoints. Legacy NHDPlus HR is retained only as a dated fallback/reference when a current 3DHP reach is unavailable; it must not be silently relabelled current. 3DHP's downloadable product is open/non-proprietary, but its own metadata warns that temporal surface changes may occur and that it is not intended for site-specific regulatory determinations.

## County-scope derivation

`scripts/geo/derive_ohio_wabash_county_scope.py` accepts:
1. A mainstem-only GeoJSON FeatureCollection with exact `river_name` values (`Ohio River`, `Wabash River`) and stable `source_feature_id` values.
2. The exact 2026 TIGER/Line county polygons for Indiana, Illinois, and Kentucky.
3. Sidecar source manifests whose SHA-256 values are recomputed from the actual input bytes.

The script selects county polygons by exact geometric intersection with the supplied mainstem linework. It does not use bounding boxes or an arbitrary buffer. The receipt is explicitly `CANDIDATE_BANK_COUNTY_SCOPE_ONLY`; it is not a complete floodplain, riparian, or watershed corridor boundary and cannot authorize engineering or regulatory use.

## Full corridor expansion sequence

1. Resolve and record source-identified Ohio and Wabash mainstem route extents from 3DHP; record route IDs, source feature IDs, network continuity, publication vintage, and retrieval time.
2. Derive the bank-county index against 2026 TIGER county polygons and preserve exact boundary checksums.
3. Expand beyond bank counties using authoritative 3DHP catchments and WBD HUC12 units connected through the mainstem network; include tributaries only through explicit network topology, never by proximity alone.
4. Acquire 3DEP bare-earth DEM and original LAZ/COPC products by exact catchment/county AOI. Preserve each tile's native horizontal CRS, vertical reference, units, epoch, product vintage, classification, and source checksum.
5. Acquire state/county orthophotography, roads, parcels, structures, flood hazard, levees, bridges, culverts, and utility data only from documented lawful sources. Keep access restrictions and source-specific update cycles.
6. Build DTM/DSM, terrain and bathymetry, river cross-sections, bank/shoreline geometry, bridges and structures, buildings, vegetation, and semantic 3D Tiles/GLB. Keep observed, derived, estimated, and simulated products distinct.
7. Run actual hydraulic solvers only with complete model geometry, boundary conditions, calibration/validation observations, and licensed runtime. Never label an unexecuted model READY.
8. Publish regional tiles only after spatial completeness, CRS/datum, mesh/GLB, tile hierarchy, provenance, offline integrity, and privacy gates pass.
9. Package the same immutable source/tile manifests for online and air-gapped Windows distribution.

## Performance and reliability targets

Use spatially indexed PostGIS geometry, deterministic tile IDs, bounded tile sizes, hierarchical LOD, view-dependent geometric error, cache-aware streaming, cancellation-safe requests, and measurable GPU/CPU budgets. Benchmark cold and warm cache, network throttling, memory/VRAM, and worst-case dense urban and river scenes on named hardware. Do not claim a frame-rate target without recorded hardware and test evidence.

## Scientific limitations

- A river centerline intersection identifies bank counties only. It does not identify every county contributing runoff to a river reach.
- Watershed expansion requires connected catchment topology and verified WBD/3DHP products.
- 3DHP and NHDPlus HR are hydrography reference products, not a substitute for current field survey or site-specific regulatory data.
- 3DEP DEM resolution and vertical metadata must be evaluated per source tile; coarse DEMs are not building roof-height evidence.
- FEMA NFHL/FIRM, state flood programs, and HEC-RAS model outputs retain their separate authority and effective dates.
- Human Authority Final remains in force. No model or automated pipeline can issue PE certification.
