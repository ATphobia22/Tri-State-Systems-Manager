# Finishing Touches — COMPLETE (2026-10-19)

## Sealed on main

| Item | Evidence |
|------|----------|
| Tile stream controller + runtime | `tile-stream-controller.ts` and `tile-stream-runtime.ts` are tested policy helpers. They are not applied to `ThreeDTilesLayer` until per-tile geometric error, camera distance, phase, and real telemetry are supplied; `3d-tiles-renderer` retains its native SSE behavior. |
| Geospatial barrel | `tsm-console/src/geospatial/index.ts` |
| Stream unit tests | Vitest tests in `tests/tile-stream-controller.test.ts`, `tests/tile-stream-runtime.test.ts`, and `tests/vram-telemetry.test.ts` exercise the actual TypeScript modules. |
| Transvoxel Lengyel tables + adaptive mesh | `transvoxel_tables.py`, `transvoxel_transition_mesh.py` |
| Synthetic DEM Stage 1–2 CI | `dem_to_transvoxel_selftest.py` |
| CityJSON → 3D Tiles | `cityjson_to_3d_tiles.py` |
| SSE live cert | `sse_live_cert.py` |
| Ops CI | `geospatial-blueprint-ops.yml` (success on main) |
| Pages deploy concurrency | single `github-pages` lane |

## Explicit local-only (not CI-hosted)

- Full Posey DEM cook via `dem_to_transvoxel.py` requires `DEM_PATH` + rasterio/skimage/trimesh on a machine with the Indiana DEM GeoTIFF.
- CityEngine offline authoring remains optional.

## Authority

DERIVED for all compiled/procedural meshes. Regulatory elevations remain NAVD88 evidence plane only.
