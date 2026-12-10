# CityGML 3.0 → 3D Tiles Pipeline

**Research basis:** mapping-planes-lod-integration-20261018-0426

Reference pipeline using open-source tools; production implementation, licensing,
georeferencing and artifact validation remain separate release gates. A successful
conversion contract test is not evidence of a renderable or surveyed city twin.

## Local CityJSON stage versus real 3D Tiles

`scripts/geospatial/cityjson_to_3d_tiles.py` creates a space graph,
GeoJSON intermediate, and `tileset-candidate.json` with `renderable=false`.
It intentionally **does not** emit `tileset.json` or claim a working 3D Tiles
package: GeoJSON is not the supported renderable tile payload. A subsequent
independently validated 3D Tiles 1.1 builder must create a glTF/GLB asset
with approved CRS, vertical datum/geoid, units, ECEF placement, bounds,
feature identities, materials and geometric-error thresholds.

Do not infer WGS84 longitude/latitude from raw CityJSON X/Y when the input
uses EPSG:2966 or another projected CRS. Do not equate NAVD88 heights to
WGS84 ellipsoidal heights.

The repo's existing IGIO building-prism and tile packages are separate
derived-visualization paths and must retain their own source-count and
datum verification gates.

## Strict offline GLB packaging gate

Use `scripts/geospatial/tsm_tileset_packager.py` only with a **previously
generated, physically present, locally referenced 3D Tiles 1.1 GLB tree**:

```bash
python3 scripts/geospatial/tsm_tileset_packager.py \
  --tileset ./verified-glb-build/tileset.json \
  --out ./new-offline-tileset/
python3 -m unittest scripts.geospatial.test_tsm_tileset_packager -v
```

The source `tileset.json` and every referenced self-contained `.glb` must exist.
The stager rejects unsafe paths, external URLs, missing content, symlinks,
malformed GLB headers, degenerate bounds/transforms and unreviewed implicit
subtrees. It produces a new `tileset.json`, copies the GLB bytes, and writes
`offline-asset-manifest.json` with SHA-256 per file.

**It no longer emits a placeholder Posey tileset or invents content.**
Structural GLB staging does **not** validate feature coverage, geometry accuracy,
NAVD88↔ellipsoid transformations, material provenance or UE5.8 rendering.
These flags remain false in the manifest until independently demonstrated.
For implicit 3D Tiles or external glTF resources, use a separately reviewed
asset-closure/validator workflow. Do not claim Windows Shipping acceptance
from this package alone.

## Toolchain

| Tool | License | Role |
|------|---------|------|
| 3DCityDB v5 + citydb-tool | Apache-2.0 | CityGML 3.0/2.0 → PostGIS; validation; LOD normalization |
| citygml-tools | Apache-2.0 | CLI: validate, reproject, filter-lods, to/from-cityjson, upgrade 2.0→3.0 |
| cjio | Open source (Python) | CityJSON ops incl. `lod_filter` |
| pg2b3dm | MIT | PostGIS → 3D Tiles 1.0/1.1 (b3dm/glb, implicit tiling); produced 3DBAG's 10M-building tiles |
| val3dity | Open source | ISO 19107 geometry validation |
| roofer | GPL-3.0 (external tool, do not vendor) | Point cloud → CityJSONSequence LoD1.2/1.3/2.2 |

## CityGML 3.0 LOD model

- **LOD0–LOD3 only. LOD4 was removed.** Interiors are LOD-independent:
  indoor and outdoor representations of one building may sit at different LODs.
- Refined sub-tiers **LODx.y** (Biljecki et al. 2016): 16 levels 0.0–3.3.
  Supported in CityJSON; production use in 3DBAG (LoD1.2, 1.3, 2.2) and roofer.
- citydb-tool migration flags for 2.0→3.0: `--use-lod4-as-lod3`,
  `--map-lod0-roof-edge`, `--map-lod1-surface`.

## Pipeline steps

```bash
# 1. Validate + import CityGML 3.0 into 3DCityDB v5 (normalizes LODs)
citydb-tool import -H localhost -d citydb -u postgres city-models/*.gml

# 2. (Optional) filter to one LOD family for a per-LOD layer
citygml-tools filter-lods --keep 2 input.gml -o lod2-only.gml
cjio lod_filter --keep 2.2 model.city.json

# 3. Stage per-LOD PostGIS views with a `lod` column
psql -d citydb -c "
  CREATE OR REPLACE VIEW lod_buildings AS
  SELECT b.id, b.lod::text AS lod, b.geometry AS geom
  FROM building b WHERE b.lod IN ('1','2');"

# 4. Emit static 3D Tiles (implicit tiling, per-LOD geometricError)
pg2b3dm \
  --connection "host=localhost dbname=citydb user=postgres" \
  -t lod_buildings -c geom \
  --lodcolumn lod \
  -g 1000 --geometricerrorfactor 4 \
  --use_implicit_tiling \
  -o ./tiles/
```

Serve `./tiles/` as static files. Render in MapLibre via 3d-tiles-renderer
(`src/lib/tiles-3d-renderer-layer.ts`); SSE refinement comes free.

## LOD → geometricError heuristic

No tool automates this; it is a pipeline decision. Anchor to CityGML accuracy:

| LOD | Positional accuracy | Suggested root geometricError |
|-----|--------------------|-------------------------------|
| LOD1 | ~2.0 m | hundreds of meters (coarse) |
| LOD2 | ~1.0 m | tens of meters (2 m-class) |
| LOD3 | ~0.2 m | single meters (0.5 m-class) |

Tune until refinement pops at the right camera distances. Alternatives:
one tileset with ADD refinement (parent = low LOD, children = higher LOD),
or separate implicit tilesets per LOD toggled client-side.

## LOD2 from point clouds (roofer)

roofer is GPL-3.0 copyleft — use as an **external tool**, never vendored.

```bash
roofer --input pointcloud.las --output buildings.city.jsonl \
  --lod 2.2 --crs EPSG:2968
```

## Headless PBR baking (Blender)

Blender is GPL as a tool; baked output assets are unrestricted. One background
worker per map (UI-blocking calls avoided); parent enforces timeouts.

```bash
blender -b --factory-startup scene.blend --python scripts/3d-tiles/bake-pbr.py \
  -- --map normal --out ./baked/
```

See `scripts/3d-tiles/bake-pbr.py`. Then:

```bash
# Optimize + atlas: glTF-Transform (MIT) — explicit CI tooling, not app dependency
TSM_INSTALL_EXTERNAL_TOOLING=true node scripts/ci/install-external-tooling.mjs
./tsm-console/node_modules/.bin/gltf-transform optimize in.glb out.glb --compress draco --texture-compress webp
./tsm-console/node_modules/.bin/gltf-transform join lod2-*.glb merged.glb
```

UV atlasing: xatlas (check repo LICENSE before use). Atlas sub-regions are
addressed per-material via `KHR_texture_transform` UV offset/scale.

## Honest gaps

- **LOD3 from aerial data:** no good open-source solution (R&D gap).
- **AI LOD2:** production LOD2 is classical geometry (roofer); no turnkey AI generator.
- **5D state-word framework:** no implementation exists; see
  `src/lib/state-word-scheduler.ts` for TSM's clean-room client-side scheduler.
- **WebGPU volumetric terrain:** no browser library; use canvas flood-fill for
  near-term flood visualization.
- **MapLibre-native IBL:** does not exist; PBR/IBL requires the Three.js
  custom-layer path (`src/lib/pbr-ibl-setup.ts`).



## Open-source municipal digital-twin reference implementations

These projects are engineering references, not wholesale dependencies. Their
coordinate systems, licensing, data maturity, and operating models differ from
TSM's EPSG:26916 / NAVD88 requirements.

- **Helsinki 3D** — the City of Helsinki documents a municipal 3D model based on
  PostgreSQL/PostGIS, 3DCityDB, CityGML 2.0, and Cesium. Its documented urban
  model combines building and terrain information and uses ETRS-GK25 / N2000.
  Reuse the architecture pattern (semantic city objects, authoritative source
  registers, terrain alignment, open-data services), not its CRS or vertical
  datum assumptions. Official reference:
  https://www.hel.fi/en/decision-making/information-on-helsinki/maps-and-geospatial-data/helsinki-3d

- **3DBAG** — the TU Delft / 3DGI national building dataset documents an
  automated, multi-LoD CityJSON delivery workflow with source-data documentation
  and geometry quality control using val3dity. It is a strong reference for
  reproducible building reconstruction, LoD handling, delivery formats, and
  geometry QA. Its national-scale Dutch source data and quality statistics are
  not evidence of Posey County coverage or accuracy. Documentation:
  https://docs.3dbag.nl/ and https://www.cityjson.org/datasets/

- **GeoSolutions Digital Twin Toolbox** — an open-source Docker-oriented
  repository with draft Shapefile and LAS-to-3D-Tiles workflows. Its README
  explicitly states that the project is a work in progress and is not production
  ready. The repository is GPL-3.0; treat it as a technique reference and
  perform license review before reusing code or incorporating dependencies.
  Repository: https://github.com/geosolutions-it/digital-twin-toolbox

- **CityJSON cjval** — the official CityJSON / CityJSONSeq validator checks core
  schemas, extension schemas, vertex indices, parent-child consistency,
  semantics, textures, and materials. TSM pins the 0.10.0 release in CI and
  supplies its local ASCE 38 extension schema:
  https://github.com/cityjson/cjval

- **Geodan pg2b3dm** — the PostGIS-to-3D-Tiles exporter supports 3D Tiles 1.1,
  implicit tiling, glTF 2.0, and `EXT_structural_metadata`. The CityDB v5
  exporter wraps this tool and maps selected database attributes into glTF
  metadata. Its documented options—not guessed flags—are the basis for the TSM
  CLI invocation:
  https://geodan.github.io/pg2b3dm/

Adoption rules for TSM:

1. Keep CityJSON as a semantic exchange format, 3DCityDB/PostGIS as the
   authoritative spatial database, and 3D Tiles as a derived delivery format.
2. Preserve source object identifiers and source manifest hashes across each
   conversion boundary.
3. Validate geometry and extension semantics before import, then validate
   structural metadata and content integrity after tiling.
4. Keep public context layers separate from restricted utility and infrastructure
   content. Restricted source geometry must remain self-hosted.
5. Never copy another city's horizontal or vertical reference system into TSM
   without a documented coordinate operation and evidence receipt.

## CityDB v5 to 3D Tiles 1.1 production export

The separate CityDB v5 export path uses the released
`ghcr.io/3dcitydb/citydb-3dtiler:1.0.0` image. The upstream CLI contract is
`tile --tiles-version 1.1 --attributes all --attribute-structure nested`.
The exporter wraps pg2b3dm and supplies database attributes to glTF structural
metadata. The upstream interface does **not** use `--format 1.1` or
`--add-structural-metadata`; those flags are not valid for this CLI.

The production entry point is
`auto-3d-city-builder/pipeline/build_3dtiles.sh`. It:

1. Requires an explicit CityDB import receipt validated against
   `auto-3d-city-builder/schemas/citydb-tile-input-receipt-v1.schema.json`.
2. Requires EPSG:26916 and an independently evidenced NAVD88 vertical datum.
   Supported vertical operations are identity NAVD88, GEOID18, and VERTCON3,
   each with its evidence URI and SHA-256 digest.
3. Starts the pinned 3DCityDB v5 PostGIS service and connects the pinned
   citydb-3dtiler 1.0.0 image on the private Compose network.
4. Generates Building and BuildingPart tiles with 3D Tiles 1.1 and all
   available semantic attributes.
5. Rejects a missing tileset, non-1.1 output, missing GLB files, or GLB files
   without `EXT_structural_metadata` property tables.
6. Writes a provenance manifest and SHA-256 inventory, then atomically
   publishes the verified build directory without overwriting an existing one.

The export is always classified as `DERIVED`; the generated manifest explicitly
sets `engineering_use` and `regulatory_use` to false. A verified datum receipt
does not turn a visualization into a survey or engineering certification.

Example invocation after preparing a genuine, reviewed input receipt:

```bash
export CITYDB_PASSWORD
bash auto-3d-city-builder/pipeline/build_3dtiles.sh \
  ./artifacts/citydb-tiles \
  ./data/receipts/citydb-import-verified.json
```

The script intentionally fails if the receipt is absent or incomplete. Do not
create a receipt from the catalog-level
`data/geospatial/crs-vertical-datum-evidence-report-v1.json`: that report
documents source coverage and explicitly records one critical missing datum;
it is not proof that a particular CityDB import has been vertically verified.

