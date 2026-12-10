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

## Open-source city digital-twin implementation references

These references inform the TSM architecture; they do not replace local
source authority, CRS approval, licensing review, or independent validation.

| Reference | Verified capability | TSM adaptation |
|---|---|---|
| [Helsinki 3D](https://www.hel.fi/en/decision-making/information-on-helsinki/maps-and-geospatial-data/helsinki-3d) | Municipal city twin using Cesium, PostgreSQL/PostGIS, 3DCityDB and CityGML; semantic buildings and terrain | Reuse the separation of semantic urban data, terrain, and browser rendering. Helsinki's ETRS-GK25/N2000 references are not TSM datum settings. |
| [3DBAG](https://docs.3dbag.nl/) and [pipeline repositories](https://github.com/3DBAG) | Reproducible country-scale building reconstruction from authoritative building records and LiDAR-derived height data; multiple LODs, CityJSON, services and open pipeline components | Adapt the deterministic footprint + LiDAR + reconstruction + validation + versioned release pattern. Keep each external component's own license; roofer is an external GPL-3.0 tool, not vendored code. |
| [Open 3D City Model Catalog](https://catalog.open3d.city/) | STAC-based discovery metadata for CityJSON/CityGML, CRS, LODs and feature types | Add STAC-compatible catalog metadata for TSM datasets and tiles. The catalog is beta and explicitly warns that coverage and license metadata may be incomplete; verify every dataset at its source. |
| [OGC CityGML](https://www.ogc.org/standards/citygml/) and [CityJSON](https://www.ogc.org/standards/cityjson/) | Semantic city-object model and interoperable encodings | Retain CityGML/CityJSON as the semantic interchange and archival layer, independent of the renderer. |
| [Cesium 3D Tiles](https://github.com/CesiumGS/3d-tiles) | Hierarchical streaming for heterogeneous 3D content with feature metadata and glTF-based payloads in 3D Tiles 1.1 | Generate actual GLB-backed 3D Tiles only after source geometry, transforms, bounds, feature IDs, and datum operations pass their separate gates. |

### Ingestion and data-discovery rules

1. Discover candidate datasets through STAC/3D-city catalogs, government portals,
   and provider APIs; store the catalog item, provider URL, retrieval timestamp,
   license, version, checksum, declared CRS, vertical reference, coverage, and
   LOD as a source manifest.
2. Validate CityJSON against the official schema/validator before semantic
   compilation. The `cjdb` importer documentation explicitly assumes valid
   CityJSON input; a successful database import is not a substitute for
   schema validation.
3. Import only after horizontal CRS and vertical reference metadata pass the
   TSM source gate. Do not rely on a 2D CRS transform to alter Z coordinates.
4. Keep semantic CityObjects and stable source identifiers in the database;
   produce separate optimized render payloads for 3D Tiles.
5. Record source and derived hashes, tool versions, transformation operations,
   geometry/feature counts, and validation receipts in the TSM provenance chain.
6. Keep generated visual products in the DERIVED class. Professional review
   and authoritative control are required before any engineering certification.

## TSM ASCE 38-22 CityJSON Extension

The versioned extension contract is published at
`schemas/tsm-asce38.ext.json` and is referenced by CityJSON 2.0 documents
using the exact URL and version declared in that file.

- Building quality level is stored as `+TSM_ASCE38_ql` with values
  `QL-A`, `QL-B`, `QL-C`, or `QL-D`.
- Height provenance is stored as `+TSM_ASCE38_height_source` with values
  `OBSERVED` or `DERIVED`.
- The per-building vertical reference is stored as
  `+TSM_ASCE38_vertical_datum` with values `NAVD88` or `ellipsoid`.
- The root `+tsm_manifest` records canonical EPSG:26916 and the SHA-256
  digest of the sorted authoritative object-ID inventory.

CityJSON extension attributes and new root properties use the required leading
`+` namespace marker. These labels describe source classifications; they do
not establish survey accuracy, a verified vertical transformation, or
professional-engineer certification. The compiler preserves these values in
DERIVED GeoJSON while keeping `verticalDatumVerified`, `engineeringUse`,
and `regulatoryUse` false.

The canonical fixture is
`tests/fixtures/cityjson/tsm-asce38-building.city.json`. Validate it with the
pinned official validator and the local extension schema:

```bash
cargo install cjval --version 0.10.0 --features build-binary --locked
cjval --report tests/fixtures/cityjson/tsm-asce38-building.city.json \
  -e schemas/tsm-asce38.ext.json
python -m unittest discover -s scripts/geospatial -p 'test_citygml_compiler_crs_gate.py' -v
```

## CityJSON source CRS and vertical-reference gate

The compiler requires an explicit supported EPSG horizontal CRS in
`metadata.referenceSystem` (or the supported legacy `metadata.crs` field).
It never defaults missing metadata to EPSG:4326 and never transforms source
coordinates. The current supported set is EPSG:4326, EPSG:4269, EPSG:26916,
EPSG:2966, EPSG:2968, and EPSG:3857. Add another CRS only with a reviewed
coordinate-operation and downstream-consumer compatibility test.

Horizontal CRS and vertical datum are separate metadata. The compiler
preserves an explicit `verticalDatum`, `verticalCRS`, or `heightReference`
value when present, but always emits `verticalDatumVerified=false`.
A missing vertical reference remains null; no NAVD88, NGVD29, ellipsoidal
height, or gage datum is inferred from coordinate values. GEOID18 use still
requires compatible reference-frame realization, epoch, geographic coverage,
grid availability, transformation operation, and independent control checks.

Run the fail-closed contract tests:

```bash
python -m unittest discover -s scripts/geospatial -p 'test_citygml_compiler_crs_gate.py' -v
```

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
