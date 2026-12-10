# Ohio–Wabash corridor expansion — implementation contract

## Scope boundary

The regional expansion uses two authoritative, source-identified mainstem datasets:
- Ohio River mainstem through the Indiana, Illinois, and Kentucky tri-state geography.
- Wabash River mainstem through the Indiana and Illinois tri-state geography.

The production route extents must be established from current USGS 3D Hydrography Program (3DHP) source records and documented route endpoints. The 3DHP national service is a mixed-vintage product: where elevation-derived hydrography (EDH) has not been collected, it is supplemented by legacy NHD data. Every ingested feature must therefore carry an explicit `EDH` or `NHD_LEGACY` source class and source evidence identifier; a service-level label of 3DHP does not prove that an individual feature is newly elevation-derived. The checked-in TSM adapter currently records new EDH coverage only at HUC8 `0601010403` (Holston River area, Tennessee), not the tri-state AOI; recheck the live USGS service coverage before any regional acquisition. NHDPlus HR remains a dated fallback/reference only where the current service cannot supply required topology or attributes. USGS states that 3DHP is open/non-proprietary, but its own metadata warns that temporal surface changes may occur and that it is not intended for site-specific regulatory determinations.

## Source acquisition

`scripts/geo/acquire_ohio_wabash_corridor_sources.py` queries the official 2026 TIGERweb Counties layer (82), the USGS 3DHP Flowline layer (50), and the 3DHP EDH Workunit Area layer (90). It pages ArcGIS results, validates layer schemas and exact county identities, clips the two named mainstems to the union of exact IN/IL/KY county polygons, splits geometry by EDH workunit overlap, and records `EDH` versus `NHD_LEGACY` provenance for every output line segment. It writes content-hashed GeoJSON inputs, sidecar manifests, and an acquisition receipt. No source data are fabricated; a service error, missing layer, missing stable flowline ID, or invalid geometry aborts acquisition.

Run it with:

```sh
python scripts/geo/acquire_ohio_wabash_corridor_sources.py --output data/regional/ohio-wabash-corridor
python scripts/geo/derive_ohio_wabash_county_scope.py --river-mainstems data/regional/ohio-wabash-corridor/ohio-wabash-mainstems.geojson --river-manifest data/regional/ohio-wabash-corridor/ohio-wabash-mainstems.source.json --county-boundaries data/regional/ohio-wabash-corridor/tristate-counties-2026.geojson --county-manifest data/regional/ohio-wabash-corridor/tristate-counties-2026.source.json --output data/regional/ohio-wabash-corridor/ohio-wabash-bank-county-scope.json
```

## Source acquisition

`scripts/geo/acquire_ohio_wabash_corridor_sources.py` queries the official 2026 TIGERweb Counties layer (82), the USGS 3DHP Flowline layer (50), and the 3DHP EDH Workunit Area layer (90). It pages ArcGIS results, validates layer schemas and exact county identities, clips the two named mainstems to the union of exact IN/IL/KY county polygons, splits geometry by EDH workunit overlap, and records `EDH` versus `NHD_LEGACY` provenance for every output line segment. It writes content-hashed GeoJSON inputs, sidecar manifests, and an acquisition receipt. No source data are fabricated; a service error, missing layer, missing stable flowline ID, or invalid geometry aborts acquisition.

Run it with:

```sh
python scripts/geo/acquire_ohio_wabash_corridor_sources.py --output data/regional/ohio-wabash-corridor
python scripts/geo/derive_ohio_wabash_county_scope.py --river-mainstems data/regional/ohio-wabash-corridor/ohio-wabash-mainstems.geojson --river-manifest data/regional/ohio-wabash-corridor/ohio-wabash-mainstems.source.json --county-boundaries data/regional/ohio-wabash-corridor/tristate-counties-2026.geojson --county-manifest data/regional/ohio-wabash-corridor/tristate-counties-2026.source.json --output data/regional/ohio-wabash-corridor/ohio-wabash-bank-county-scope.json
```

## County-scope derivation

`scripts/geo/derive_ohio_wabash_county_scope.py` accepts:
1. A mainstem-only GeoJSON FeatureCollection with exact `river_name` values (`Ohio River`, `Wabash River`), stable `source_feature_id` values, explicit per-feature `source_class` (`EDH` or `NHD_LEGACY`), and `source_evidence_id` linked to the relevant workunit/metadata evidence.
2. The exact 2026 TIGER/Line county polygons for Indiana, Illinois, and Kentucky.
3. Sidecar source manifests whose SHA-256 values are recomputed from the actual input bytes.

The script selects county polygons by exact geometric intersection with the supplied mainstem linework. It does not use bounding boxes or an arbitrary buffer. The receipt is explicitly `CANDIDATE_BANK_COUNTY_SCOPE_ONLY`; it is not a complete floodplain, riparian, or watershed corridor boundary and cannot authorize engineering or regulatory use.

## Watershed-corridor expansion

`scripts/geo/acquire_ohio_wabash_wbd_huc12.py` queries USGS WBD 12-digit subwatershed polygons from the National Map WBD FeatureServer layer 6. It uses the exact three-state county union for the query, uses its envelope only as a server-side candidate filter, then applies exact polygon intersection locally. HUC12s intersecting either named mainstem are seed units; all upstream HUC12s present in the queried tri-state area are added by traversing the official `ToHUC` downstream relation. Duplicate HUC codes, malformed codes, invalid polygons, missing mainstem evidence, and cycles fail closed.

This produces a **drainage-catchment acquisition scope**, not a floodplain boundary. It preserves HUC12, ToHUC, TNMID, GlobalID, state, HU type/modification, area, non-contributing area, and load date. The source service is a national WBD/NHD-derived regional framework refreshed October 2026; USGS warns that source data can be temporally stale and is not intended for site-specific regulatory determinations. HUC12s that cross state boundaries are retained as complete hydrologic units rather than cut into artificial subwatersheds.

## Full corridor expansion sequence

1. Resolve and record source-identified Ohio and Wabash mainstem route extents from 3DHP; record route IDs, source feature IDs, network continuity, publication vintage, and retrieval time.
2. Derive the bank-county index against 2026 TIGER county polygons and preserve exact boundary checksums.
3. Expand beyond bank counties using authoritative 3DHP catchments only where the source metadata proves that the catchments and flow-network derivatives exist for the selected reach; otherwise use dated WBD/NHDPlus HR topology as a clearly labelled legacy reference. Join catchments to mainstem features using source IDs and network topology, not name or proximity alone. Do not imply that current EDH catchments cover the tri-state region.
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
