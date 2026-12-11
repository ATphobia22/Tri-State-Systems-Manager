# Tri-State Systems Manager: Digital-Twin City Reference Architecture

**Research reviewed:** 2026-12-10  
**Project extent:** Posey, Vanderburgh, Gibson and Warrick Counties (Indiana); White and Gallatin Counties (Illinois); Henderson and Union Counties (Kentucky).  
**Status:** Architecture and implementation guidance. This document does not certify data completeness, survey accuracy, construction readiness, or regulatory acceptance.

## 1. Executive architecture decision

TSM should be engineered as a **source-governed, semantically rich regional digital twin with a separate engineering-evidence system**. It should not be a single mesh, a single GIS map, or a device-state database.

The recommended division of responsibility is:

1. **Immutable source and evidence layer:** retain original agency files and acquisition receipts in content-addressed object storage; keep a machine-readable source registry, per-source manifests, licenses, spatial coverage, and quality decisions.
2. **Authoritative spatial and semantic layer:** use PostgreSQL/PostGIS for authoritative vector data and raster metadata, with 3DCityDB v5 as the semantic 3D city-model schema for CityGML 3.0 / CityJSON-compatible city objects.
3. **Interchange and validation layer:** use CityJSON / CityJSONSeq for compact semantic exchange and streaming; validate schemas, extension semantics, feature identity, geometry, and topology before import.
4. **Derived visualization layer:** publish OGC 3D Tiles 1.1 and glTF as reproducible, content-hashed derivatives. CesiumJS can stream these artifacts; it must not become the system of record.
5. **Feature and observation services:** expose queryable geospatial entities through OGC API – Features; expose timestamped sensor observations through OGC SensorThings API. Keep sensor observations and operational commands separate from surveyed/authoritative geometry.
6. **Engineering evidence layer:** gate engineering claims on source identity, datum/epoch, independent checkpoints, geometry and positional accuracy, lineage, and a signed acceptance receipt. A visually complete model or a passing file-integrity check is not engineering acceptance.

This architecture follows the separation of semantic model, spatial database, exchange encoding, streamed rendering, and operational observations used across mature open geospatial standards and city-twin projects. The standards are complementary rather than competing products: [OGC CityGML](https://www.ogc.org/standards/citygml/), [3DCityDB v5](https://docs.3dcitydb.org/latest/), [OGC 3D Tiles](https://www.ogc.org/standards/3dtiles/), [OGC API – Features](https://www.ogc.org/standards/ogcapi-features/), and [OGC SensorThings](https://www.ogc.org/standards/sensorthings/).

## 2. Reference implementations and what TSM should reuse

| Reference | What it demonstrates | TSM adoption | What must not be copied blindly |
|---|---|---|---|
| [Helsinki 3D](https://www.hel.fi/en/decision-making/information-on-helsinki/maps-and-geospatial-data/helsinki-3d) | Municipal 3D city model, open data delivery, PostgreSQL/PostGIS, 3DCityDB, CityGML, Cesium visualization | Semantic object organization, authoritative geospatial database, downloadable/area-based products, database-to-viewer separation | Helsinki uses ETRS-GK25 and N2000. Those coordinate and height systems are not TSM's. Its published accuracy is tied to its own city-plan base map. |
| [Project PLATEAU](https://www.mlit.go.jp/plateau/en/) | National municipal digital-twin program; open 3D city models, local-government partnerships, multi-domain urban use cases; roughly 250 cities listed as open data | County/city semantic catalogs, standardized acquisition, consistent model packages, use-case-driven city data and public data governance | Do not assume PLATEAU schema extensions, Japanese source data, licensing, datum or classification rules match Indiana, Illinois or Kentucky. Map each import to TSM's local profile. |
| [3DBAG](https://docs.3dbag.nl/) | Automated, repeatable, country-scale 3D building data production with multiple LoDs and documented input/output formats | Batchable building reconstruction, reproducible data refresh, source lineage, per-building LoD and QA reporting | Dutch datasets and accuracy statistics do not prove US county coverage or height accuracy. Preserve TSM feature identities and US vertical reference evidence. |
| [DTCC Platform](https://github.com/dtcc-platform) | Open platform for city modelling, simulation and visualization, maintained by the Digital Twin Cities Centre at Chalmers | Evaluate simulation interfaces, modelling abstractions, Python workflows, and separation of model generation from visualization | Treat repositories as capability candidates. Review maturity, maintenance, license, numerical model validity, and resource requirements before production dependency adoption. |
| [3DCityDB v5](https://github.com/3dcitydb/3dcitydb) | Open-source, spatial-relational semantic 3D city database mapped to the CityGML 3.0 conceptual model; supports city object hierarchy and analysis | Target semantic database for Buildings, BuildingParts and other city objects; integrate import/export and query with PostGIS | Do not make 3DCityDB a replacement for the immutable original source archive or the provenance ledger. Keep source-specific evidence and engineering approvals outside the visual database schema. |
| [CityJSON and cjval](https://www.cityjson.org/) / [cjval](https://github.com/cityjson/cjval) | JSON-based CityGML-compatible urban model exchange, streaming with CityJSONSeq, extension support and validation | Canonical ingest/exchange format for validated semantic features; schema/extension/geometry checks before database loading | The TSM ASCE 38 extension and local validation profile must be versioned and validated. A generic schema pass is not proof of survey accuracy or source authority. |
| [OGC 3D Tiles](https://www.ogc.org/standards/3dtiles/) | Hierarchical streaming of buildings, photogrammetry, point clouds, BIM/CAD and other large 3D geospatial content; 1.1 adds modern glTF and metadata capabilities | Derived delivery format for large county-scale datasets, implicit tiling and per-feature structural metadata | Tiles are presentation artifacts. Never infer the authoritative building record or engineering approval from a tileset alone. |
| [FIWARE](https://github.com/FIWARE) / [Eclipse Ditto](https://github.com/eclipse-ditto/ditto) | Context brokers and IoT device-state twin patterns, access control and event/connectivity integration | Optional operational-state plane for pumps, gauges, weather stations, public works assets and facility telemetry | Neither is an authoritative cadastral/terrain/semantic city database. Do not make mutable device state overwrite source geometry or engineering records. |
| [OGC SensorThings API](https://www.ogc.org/standards/sensorthings/) | Geospatial web API for Things, Sensors, Datastreams, Observations and Features of Interest; version 2.0 was published on 2026-11-30 | Standardized sensor and time-series exchange, observation metadata and location binding | Preserve calibration, units, quality flags, time zones, sample intervals and source identity. A live reading is not a design value or a validated flood/structural determination. |
| [GeoSolutions Digital Twin Toolbox](https://github.com/geosolutions-it/digital-twin-toolbox) | Docker-oriented experimental workflows for converting vector and LAS/LAZ sources into 3D Tiles | Inspect processing topology and tool choices for vector/LiDAR workers | The project describes itself as work in progress and not production-ready, and is GPL-3.0. Use as a technique reference only unless TSM performs explicit license review and independent hardening. |

Sources for standards and program status are linked above. OGC describes CityGML 3.0 as a semantic conceptual model for virtual 3D city objects, 3D Tiles as a hierarchical streaming format, and SensorThings as a geospatial interface for heterogeneous sensing systems. [CityGML](https://www.ogc.org/standards/citygml/) · [3D Tiles](https://www.ogc.org/standards/3dtiles/) · [SensorThings API 2.0 announcement](https://www.ogc.org/announcement/sensorthings-api-version-2-0-standard/).

## 3. Recommended target architecture

### 3.1 Data acquisition and immutable source evidence

Every source family must enter through a registry-backed adapter. Adapters should be idempotent, bounded, resumable and explicit about failed requests. A 404, timeout, unavailable tile, empty response or parse failure must not be cached as an empty successful dataset.

Required source manifest fields:

- Stable source ID, provider, dataset/product title, source URI, publisher, license/terms, access date, effective date or vintage, and source contact.
- SHA-256 for the exact downloaded bytes, original filename/media type, byte length, archive inventory, and acquisition tool/version.
- Geographic coverage, county GEOIDs, tile/feature counts, missing extents, overlap/duplicate report, and source-native object identifiers.
- Horizontal CRS WKT/EPSG and axis order; vertical datum, height unit, coordinate epoch, geoid model/grid where relevant; explicit coordinate operation and grid-file checksums.
- Processing commit, container image digest, dependency lock, parameters, input hashes, output hashes, rejected IDs/reasons, and validation receipts.

Raw source bytes are immutable. Reprocessing writes a new derived artifact set with a new manifest; it does not overwrite the source. Keep agency assertions, observations, model estimates and engineering decisions as distinct provenance classes.

### 3.2 Regional semantic model

Use CityGML 3.0 concepts for semantic object identity and relationships. Start with these thematic modules:

- **Buildings:** Building, BuildingPart, address, use, construction year, height observations, LoD, footprint and roof evidence.
- **Transportation:** roads, rail, paths, bridges, culverts, tunnels, pavement/traffic attributes and connectivity.
- **Relief and terrain:** bare-earth terrain, surface model, breaklines, contours, slope and aspect derivatives.
- **Water and flood:** streams, rivers, lakes, waterbodies, drainage, watershed boundaries, flood zones, flood depth/time scenarios and observed water levels.
- **Vegetation and land use:** land-cover classes, canopy, tree objects where sourced, parcels/land-use zoning where licensed, and environmental constraints.
- **Infrastructure and facilities:** public assets, drainage, utilities, structures and operational components. Restricted utility geometry and security-sensitive attributes must remain in an access-controlled service and must never enter the anonymous public tileset.
- **Observations and events:** gauges, weather, traffic and asset telemetry with observed property, unit, phenomenon time, result time, quality status and source/calibration metadata.

Use stable feature IDs derived from provider identity and source-native keys; do not create durable IDs from row order, file order, geometry centroid or tile position. Preserve parent/child and cross-theme relationships through transformations.

### 3.3 Spatial and geodetic control

TSM's current regional design specifies EPSG:26916 for horizontal working geometry and NAVD88 for verified vertical elevations. Retain source-native coordinates and record the exact operation used to transform into the regional frame. A CRS label alone is insufficient where the source has a dynamic datum, coordinate epoch, bound CRS, vertical grid requirement or compound CRS.

For each 3D feature, preserve:
- source horizontal CRS and axis order;
- source vertical datum and units;
- source epoch or an explicit UNKNOWN / NOT_PROVIDED state;
- target horizontal CRS and target vertical reference;
- PROJ operation/pipeline, grid filenames and SHA-256 digests;
- transformation software version and operation accuracy metadata;
- independent checkpoint and residual evidence, where engineering use is claimed.

For NAVD88 orthometric height H and geoid separation N, the relationship to ellipsoidal height h is conventionally expressed as h = H + N, but TSM must not apply this relationship unless the source datum, geoid model, horizontal frame, grid and sign convention are proven. Never substitute a nearby grid, assumed unit, default EPSG code, or visual alignment for missing evidence. Missing vertical-datum evidence remains a blocked state.

### 3.4 Processing and delivery

Recommended stage sequence:

1. Acquire agency source and verify archive/member hashes.
2. Validate source schema, source IDs, license and geometry.
3. Normalize only through a recorded horizontal/vertical transformation.
4. Build semantic CityJSON/CityJSONSeq records and run the pinned cjval profile plus geometry/topology checks.
5. Stage authoritative objects and relations in PostGIS/3DCityDB.
6. Generate terrain, point-cloud, building and infrastructure derivatives with pinned GDAL/OGR, PROJ, PDAL and reconstruction workers.
7. Produce OGC 3D Tiles 1.1/glTF from accepted records, preserving source IDs and selected attributes as structural metadata.
8. Verify tileset graph, bounding volumes, transforms, content references, GLB structure, identity coverage, manifest and all content hashes.
9. Run visual regression and device/resource acceptance.
10. Promote only the resulting immutable release manifest after required gates pass.

Use a content-addressed artifact store and a manifest-driven job graph. Checkpoint each expensive LiDAR/photogrammetry stage by input hash, algorithm version and exact parameters. A resumed job must verify the checkpoint and all upstream input hashes before continuation. Make output publication atomic and never overwrite an accepted release directory.

### 3.5 APIs and live operational state

- Use **OGC API – Features** for discoverable, paginated feature collections and single-feature queries. The Core part has WGS 84 geometry requirements; the CRS-by-reference extension is relevant when offering additional CRSs. Do not silently relabel EPSG:26916 coordinates as longitude/latitude.
- Use **OGC SensorThings API** for sensor metadata and observations. It provides Things, Locations, Datastreams, Sensors, ObservedProperties, Observations and FeaturesOfInterest. Map sensors to stable TSM asset IDs; preserve phenomenon time and result time separately.
- Consider **FIWARE NGSI-LD** where context federation, linked-data relationships and event-driven integration with multiple agencies or organizations become necessary.
- Consider **Eclipse Ditto** where the use case genuinely needs device state, desired/reported properties, policy enforcement or device connectivity. It should be an optional operational subsystem, not the regional spatial authority.
- Keep API authorization server-side. Public map services should publish public context only; private utility and operator data should use separate authenticated APIs, separate artifact storage and auditable access controls.

## 4. Eight-county implementation program

All eight counties are in the defined product extent, but extent membership is not evidence that every thematic layer has been acquired, reconciled or validated. The current repository identifies Posey County/Mount Vernon as the most developed pilot area and separately records incomplete regional coverage and quality gates. Use Posey as the pipeline proving ground, not as a proxy for the other seven counties.

| County | State / GEOID | Starting disposition | Required regional build work |
|---|---|---|---|
| Posey | IN / 18129 | Pilot baseline; still has documented inventory/coverage gaps | Reconcile official building footprints with source inventory; complete county-wide terrain/LiDAR coverage; close source vertical datum and independent checkpoint gaps; expand beyond the bounded Mount Vernon pilot. |
| Vanderburgh | IN / 18163 | County inventory and source evidence required | Acquire official county boundary, building/parcel, roads/bridges, terrain/LiDAR, hydrography/flood and imagery; create county coverage/quality ledger and first semantic building release. |
| Gibson | IN / 18051 | County inventory and source evidence required | Same common dataset matrix; include rural road networks, water/drainage and terrain seam coverage; document all missing or restricted sources explicitly. |
| Warrick | IN / 18173 | County inventory and source evidence required | Same common dataset matrix; test cross-county continuity with Posey and Vanderburgh adjacency where relevant, without expanding the product boundary implicitly. |
| White | IL / 17193 | County inventory and source evidence required | Establish Illinois publisher/source licensing, state data CRS/datum transformation receipts, terrain/building/road/hydro coverage and county-edge continuity. |
| Gallatin | IL / 17059 | County inventory and source evidence required | Establish Illinois source inventory and coverage; prioritize river/floodplain, terrain and transportation coverage alongside buildings. |
| Henderson | KY / 21101 | County inventory and source evidence required | Establish Kentucky publisher/source inventory and licensing; validate CRS and vertical reference, riverfront/floodplain and transportation interfaces. |
| Union | KY / 21225 | County inventory and source evidence required | Establish Kentucky source inventory and licensing; validate county boundary, terrain, building and rural road coverage plus cross-county continuity. |

For each county, create a versioned data-coverage matrix across at least: boundary, parcels/land use, building footprints, building heights, roads/rail/bridges, terrain DEM/DSM/LiDAR, hydrography/drainage, FEMA/regulatory flood layers, land cover/vegetation, current imagery, historical imagery, and restricted infrastructure. Add a separate source inventory row per publisher/product/vintage, not a single county-level COMPLETE boolean.

### County release gate

A county release is not COMPLETE until all configured required themes have explicit dispositions:
- VALIDATED — coverage and QA met the theme's threshold;
- PARTIAL — quantified usable coverage with mapped gaps;
- UNAVAILABLE — provider has no usable source for this theme;
- RESTRICTED — data exists but cannot be publicly served;
- BLOCKED — source, license, CRS, datum, identity or geometry evidence is insufficient.

The county coverage report must show denominator, valid coverage, missing coverage, overlap, counts, source vintages, rejected features, transformation status and last successful refresh. The UI should render PARTIAL, BLOCKED and UNAVAILABLE honestly; it must never interpolate a full county layer from nearby or synthetic features.

## 5. Engineering acceptance gates

| Gate | Minimum acceptance evidence | Must not be inferred from |
|---|---|---|
| Source provenance | Publisher and license, exact source URI/vintage, acquisition manifest, byte-level SHA-256, native IDs, reproducible processing recipe | A downloaded filename, a public URL or a plausible map |
| Spatial reference | Explicit valid horizontal CRS, axis order, transformation operation, datum/epoch and grid receipt | Default EPSG:4326, viewer alignment or nearest-zone guess |
| Vertical control | Explicit vertical datum and units, source/geoid evidence, exact operation and independent checks where required | Numeric Z, an EPT horizontal SRS, a filename or nominal geoid shift |
| Building geometry | Valid source polygons, preserved components/holes, topology metrics, source-ID and count reconciliation, measured/derived height lineage | A rendered block, extrusion estimate or missing-feature interpolation |
| Terrain | Classified source point cloud or authoritative DEM, coverage/resolution, vertical control, void report, edge/seam and independent checkpoint tests | One county AOI, preview mesh or an unverified raster |
| 3D Tiles | 3D Tiles 1.1 validation, content URI existence, GLB integrity, structural metadata, transforms/bounds, complete identity and hash inventory | A tileset.json file that happens to load |
| Live observations | Sensor/stream identity, calibration and unit metadata, timestamps, quality flags, delivery gaps and retention policy | A current value without provenance |
| Engineering authority | Independent survey/control checks, project-specific accuracy criteria, signed review, versioned acceptance receipt and authorized approver | CI green, visual QA, a successful conversion or complete file hashes |
| Device/runtime performance | Repeated browser and mobile tests across low/mid/high capability devices, memory/GPU/thermal budgets, offline/online and context-loss recovery | Desktop-only frame rate or one successful browser run |
| Security | Public/private data separation, role-based authorization, secret scanning, dependency/SBOM review, provenance audit and access logs | A client-side hidden layer or obscured URL |

Maintain separate DATA_INTEGRITY, VISUAL_ACCEPTANCE, ENGINEERING_ACCEPTANCE and REGULATORY_ACCEPTANCE outcomes. They are not synonyms and cannot automatically promote one another.

## 6. Recommended repository implementation sequence

### P0 — stabilize the canonical production pipeline

- Keep main as the only publication branch; resolve feature work through current-head PR checks.
- Keep the production Building 3D Tiles workflow, the separate CityGML/CityJSON contract validator, strict CRS gates and source-archive release workflow.
- Require the source lidarHeightDatumVerified evidence flag before the vertical bridge produces accepted candidate features; reject missing/false values.
- Keep legacy import entrypoints fail-closed until a separate acceptance service verifies source, datum, geometry, identity and database readiness.
- Run the full build, backend/frontend tests, geospatial tests, parse/type checks, Windows offline runtime, visual/browser E2E, CodeQL and secret scanning on the exact merge SHA.

### P1 — establish a county-wide inventory and coverage ledger

- Materialize exact official county boundaries for all eight counties with version, source link and checksum.
- Add provider/product-specific source inventory and coverage footprints for every theme in Section 4.
- Generate a county-by-theme dashboard from manifests instead of hard-coded completion labels.
- Prioritize unresolved building identities, absent LiDAR tiles, vertical datum gaps, incomplete terrain and source freshness.

### P2 — build repeatable data acquisition and staging

- Create one adapter per source product with pagination, retries, rate limits, bounded downloads, cache validators, checksums, resumable checkpoints and structured failure reasons.
- Use PDAL for LAS/LAZ/COPC processing, GDAL/OGR for raster/vector conversion, and PROJ for explicit coordinate operations.
- Create deterministic CityJSONSeq/GeoParquet staging exports with county and source IDs, then validate before database import.
- Maintain separate public and restricted ingestion namespaces with explicit access policy and publication allowlists.

### P3 — expand semantic 3D coverage

- Add thematic CityGML/CityJSON profiles for buildings, building parts, transportation, bridges, water bodies, vegetation and relief.
- Add explicit LoD and height-source attributes per feature. Keep observed, derived and estimated heights distinct.
- Use 3DBAG/PLATEAU as repeatable multi-LoD production references; implement their useful methods in TSM's licensed, tested pipeline rather than copying data or assumptions.
- Build cross-county identity and seam checks so a feature or tile crossing a county line is not duplicated, clipped incorrectly or assigned to the wrong county.

### P4 — harden county-scale terrain and 3D streaming

- Complete measured county terrain and building pipelines with adaptive quadtree/octree or equivalent multiresolution selection and tested terrain edge stitching.
- Validate every transition, seam orientation, LOD threshold, no-data boundary and vertical discontinuity using real coverage and automated metrics.
- Publish 3D Tiles 1.1 with structural metadata and stable object identity; use implicit tiling for large regular datasets where profiling proves it beneficial.
- Add GPU-driven occlusion/LOD only behind feature detection, device budgets and runtime fallbacks. Compare CPU culling, frustum culling, Hierarchical-Z and GPU paths with repeatable device traces.

### P5 — deliver interoperable services and temporal operations

- Expose feature query endpoints and documented CRS behavior using OGC API – Features.
- Add SensorThings entities/observations only as telemetry sources are connected and calibrated.
- Prototype FIWARE or Ditto only against specific integration requirements, with threat model, authorization model, data retention and ownership clarified.
- Add event time, valid time, ingestion time and source revision to time-varying flood, traffic, infrastructure and environmental records.

### P6 — prove engineering fitness and operations

- Define discipline-specific acceptance profiles: survey/control, civil/site, transportation, drainage/flood, utility coordination and asset operations.
- Require independent checkpoints and accuracy reports for each model class and source vintage.
- Perform low/mid/high device testing, offline tests, recovery tests, concurrency and cache pressure tests.
- Publish signed release manifests, operational dashboards, data freshness SLAs, rollback packages and a county-level known-limitations report.

## 7. Immediate build backlog for TSM

| Priority | Deliverable | Exit criterion |
|---|---|---|
| P0 | Exact-head branch/PR and CI reconciliation | No unsafe merge; current-main checks pass; stale branch work is ported selectively |
| P0 | Vertical datum verification contract | Bridge rejects unverified input; synthetic fixture is explicitly test-only; all tiler/bridge audit tests pass |
| P0 | County-boundary and source register contract | Eight official boundaries and every source entry have versioned provenance |
| P1 | Eight-county theme coverage generator | County-by-theme coverage, missing extents and source vintages are machine-produced |
| P1 | Building identity reconciliation | All input IDs are reconciled into accepted, rejected or unavailable sets without silent omission |
| P1 | Terrain/LiDAR source inventory | Every tile has CRS/datum metadata, digest, point classification, coverage and source receipt |
| P2 | Semantic 3D database and CityJSON import | Schema-valid CityJSON imports with source IDs preserved in 3DCityDB/PostGIS |
| P2 | Multi-theme 3D Tiles delivery | Buildings, roads/bridges, hydro and terrain stream with metadata and validated tile contents |
| P2 | Feature and observation API design | OGC API Features and SensorThings contracts pass interoperability and auth tests |
| P3 | Regional simulation workloads | Flood, drainage, traffic or infrastructure models have source provenance, calibration, uncertainty and independent validation |
| P3 | Engineering acceptance and release | Explicit discipline, accuracy, approver and signed acceptance evidence; no CI-only approval |

## 8. Dependency and license governance

- Pin external actions, container images, binaries, schemas and datasets to immutable tags/digests or commits; produce a software bill of materials for release builds.
- Review license obligations at both code and dataset level. GPL-3.0 projects such as GeoSolutions Digital Twin Toolbox are technique references unless a deliberate compatibility review approves reuse. Do not vendor unreviewed code.
- Treat provider terms, attribution, privacy, critical-infrastructure sensitivity and derivative/publication rights as first-class registry fields.
- Track upstream API/format version changes with compatibility tests. Pin CityJSON schemas, cjval, 3DCityDB, CityDB tiler, PDAL, PROJ, GDAL and rendering libraries independently.
- Do not upgrade a geospatial dependency solely because a newer version exists; verify CRS behavior, grid availability, native binary ABI, WASM/browser support, deterministic output and performance against regression fixtures.

## 9. Authoritative references

- OGC CityGML: https://www.ogc.org/standards/citygml/
- OGC 3D Tiles: https://www.ogc.org/standards/3dtiles/
- OGC API – Features: https://www.ogc.org/standards/ogcapi-features/
- OGC SensorThings API: https://www.ogc.org/standards/sensorthings/
- OGC SensorThings API 2.0 announcement (2026-11-30): https://www.ogc.org/announcement/sensorthings-api-version-2-0-standard/
- 3DCityDB v5 documentation: https://docs.3dcitydb.org/latest/
- CityJSON specification and tools: https://www.cityjson.org/
- CityJSON validator: https://github.com/cityjson/cjval
- Helsinki 3D: https://www.hel.fi/en/decision-making/information-on-helsinki/maps-and-geospatial-data/helsinki-3d
- Japan MLIT Project PLATEAU: https://www.mlit.go.jp/plateau/en/
- 3DBAG: https://docs.3dbag.nl/
- DTCC Platform: https://github.com/dtcc-platform
- FIWARE: https://github.com/FIWARE
- Eclipse Ditto: https://github.com/eclipse-ditto/ditto
- GeoSolutions Digital Twin Toolbox: https://github.com/geosolutions-it/digital-twin-toolbox

---

**Implementation principle:** every county and every layer must be traceable from the rendered feature back to the exact source bytes, native object ID, coordinate operation and validation receipt. A model that looks complete but cannot prove those facts is a visualization, not an engineering digital twin.
