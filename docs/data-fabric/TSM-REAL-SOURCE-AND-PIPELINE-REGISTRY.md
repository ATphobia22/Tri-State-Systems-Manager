# TSM real-source, spatial-fabric and pipeline registry

**Registry:** `data/registries/tsm-data-fabric-pipeline-registry-v1.json`  
**Schema:** `data/schemas/tsm-data-fabric-pipeline-registry-v1.schema.json`  
**PostgreSQL catalog:** `tsm_catalog` (migration 101)  
**Status:** Initial reconciliation inventory; not a source-acceptance, legal-compliance, survey, hydraulic, or PE certification.

## 1. Scope and evidence boundary

The inventory was generated from the repository `main` tree at base commit `1dfe79479428298d958c7cb86afdd3a9648f8d0f`:

- 190 tracked GitHub Actions workflow definitions.
- 97 tracked files under named `pipeline`, `pipelines`, `ingest`, `ingestion`, `acquisition`, `acquisitions`, or `etl` path segments.
- 45 source records drawn from the current Indiana data catalog, Indiana GIO harvest registry, live hydrology registry, geological fabric manifest, and official plan references.
- 5 cross-domain fabrics and 26 entries from the existing FGDC/ISO/OGC standards profile.

A workflow filename or source catalog row is not evidence that a pipeline ran, that a source endpoint is currently reachable, or that its output is fit for engineering use. Every workflow and entrypoint is deliberately marked `NOT_REVIEWED` / `NOT_ASSERTED`; no source binding is fabricated. The inventory is complete only for the recorded tree snapshot and the stated path patterns. It is not a claim that every script, API adapter, scheduled job, or external process in the repository has been discovered.

## 2. Indiana GIO / IGIO and FGDC governance

### Indiana: IC 4-23-7.3

The official Indiana GIS Mapping Standards chapter establishes the state GIS governance framework. The following sections are directly relevant to the TSM catalog:

- **IC 4-23-7.3-3:** framework data includes digital orthophotography, digital cadastre, PLSS, elevation, geodetic control, governmental boundary units, water features, addresses, and streets.
- **IC 4-23-7.3-12:** the statewide data integration plan includes an inventory of existing data, stakeholder requirements, data stewards, standards/schema, costs, workflows, transfer mechanisms, update frequency, maintenance, and data-sharing policies/mechanisms.
- **IC 4-23-7.3-14:** the State GIS Officer reviews and either adopts or vetoes the state's GIS data standards and statewide integration plan recommended by IGIC; the section also assigns administration and enforcement duties.
- **IC 4-23-7.3-16:** includes data depositories, publication/distribution, integration into the statewide base map, a historical archive, public access subject to applicable restrictions, and statewide framework layers.
- **IC 4-23-7.3-20:** a political subdivision generally retains control over sale, exchange, and distribution of GIS/framework data it provides through a data exchange agreement, subject to the statutory exceptions and agreement terms.
- **IC 4-23-7.3-15 and -22:** publication/access provisions remain subject to statutory disclosure exceptions and the Access to Public Records Act.

The 2025 Indiana Statewide Data Integration Plan organizes stewardship around the nine framework layers and recommends improved QA, data-use disclaimers, statewide ortho/LiDAR alignment with USGS 3DEP, support for the Indiana Geospatial Coordinate System (INGCS), and adoption of USGS 3DHP standards for water features. The plan itself describes IGIC recommendations to the IGIO. Do not label a recommendation as an adopted state standard until the State GIS Officer's adoption record is located and reviewed.

The 2025 IGIO Strategic Plan Addendum adds governance, stewardship, data discovery/access, framework-dataset business plans, data harvest improvement, data quality, and ADA/accessibility workstreams. Treat this as an organizational planning reference, not a binding technical specification by itself.

### Federal: FGDC and the Geospatial Data Act

The correct committee acronym is **FGDC** (Federal Geographic Data Committee). “FGC” is not the formal acronym used by the federal source material. 43 U.S.C. §2806 requires FGDC standards for National Geospatial Data Asset themes, including rules/conditions/guidelines, metadata content standards, consistency with international standards where practicable, and periodic review.

FGDC identifies CSDGM Version 2 (FGDC-STD-001-1998) as its current FGDC-authored CSDGM standard and encourages use of endorsed ISO geospatial metadata standards. TSM therefore needs two-way interoperability:

1. Parse and preserve legacy CSDGM records where supplied (including FEMA metadata).
2. Maintain an ISO-aligned canonical metadata model and implement/test any ISO XML export against the applicable licensed schemas and editions.

Parsing a CSDGM XML file is not ISO 19115/19139 conformance. A source registry record is not proof that the underlying data conforms to the metadata standard.

## 3. Standards and specifications mapped to TSM

| Authority / specification | TSM use | Mandatory evidence at ingestion or release |
|---|---|---|
| Indiana IC 4-23-7.3 and adopted state GIS standards | Indiana framework layers, data stewardship and exchange | Confirm adopted plan/standards, source steward, exchange terms, use/disclosure restrictions |
| 43 U.S.C. Chapter 46 / FGDC | Federal geospatial governance and NGDA metadata | Record applicable theme, FGDC/ISO metadata profile, source lineage and edition |
| FGDC CSDGM v2 / ISO 19115 family | Legacy and current dataset metadata | Preserve source XML; validate schema/profile; retain lineage, distribution and quality metadata |
| ISO 19111 / EPSG registry | Coordinate reference systems and operations | CRS identifier, datum realization, coordinate epoch, operation pipeline, grid files and operation accuracy |
| ISO 19157-1:2023 | Geospatial data quality | Quality element, scope, method, measured result, threshold, date and evidence |
| USGS 3DEP Lidar Base Specification | Point-cloud acquisition and elevation product interpretation | Acquisition contract/edition, QL, classification, density, accuracy report, CRS/datum/units and source files |
| USGS 3DHP / EDH specifications | Hydrography derived from elevation | Product vintage, feature-level source lineage, hydro-enforcement, network topology and known legacy NHD areas |
| USGS GeMS (2020) | Geologic map database schema | GeMS version, map scale, feature/attribute schema, source map and cross-state harmonization limitations |
| OGC GeoPackage / GeoTIFF 1.1 | Offline vector/raster packaging | SQLite integrity, table/extension conformance, CRS, georeferencing, tiling, metadata and checksums |
| OGC API Features / Records | Feature access and metadata discovery | Advertised conformance classes, collection queryables, CRS, pagination and content type |
| STAC 1.1 / STAC API 1.0 | Spatiotemporal assets (imagery, DEM, LiDAR, point clouds, vector) | Collection/item IDs, assets, roles, projection/raster extensions, datetime, checksums and license |
| OGC 3D Tiles 1.1 / CityGML 3.0 | 3D city and terrain delivery | Tileset metadata, content format, feature IDs, coordinate frame, bounds, geometric error and validator receipt |
| OGC WaterML 2.0 / USGS Water Data APIs | Time-series observations | Station, parameter, time, value, units, qualifiers, approval state, datum, provenance and freshness |
| USACE HEC-RAS verification/validation references | Hydraulic solver verification and model evidence | Exact solver build, geometry, roughness, boundary conditions, calibration, benchmark and run manifest |
| FEMA NFHL / effective FIRM products | Regulatory flood-hazard context | Effective date, panel/map revision, layer ID, status (effective/preliminary), metadata and acquisition receipt |
| NIST SP 800-218 | Secure software lifecycle | Threat/risk review, dependency provenance, CI controls, signed artifacts and release evidence |

A standards reference does not make TSM certified or compliant. Each source product and each output must be tested against the specific standard edition and conformance class actually applicable.

## 4. Real-world source fabrics

The registry separates these fabrics. Source IDs are stable catalog keys; the source's official metadata and product identifiers remain the authoritative product-level identity.

### 4.1 Indiana framework / cadastre / transportation

- Indiana Geographic Information Office (IGIO) Data Harvest / IndianaMap services: parcel boundaries, administrative boundaries, roads, addresses, imagery and PLSS.
- Indiana DNR Division of Water: Best Available Flood Hazard Mapping (BAFM/BAFL), effective flood cross-sections, coordinated discharges and floodplain portal.
- U.S. Census Bureau TIGER/Line: administrative and transportation context.
- Local/county assessor and surveyor sources: only when access, data exchange terms, steward and licensing are confirmed.

**Controls:** A `Current` ArcGIS service is mutable. Snapshot the exact service/layer, service JSON, query arguments, returned feature IDs, source timestamp/vintage, response bytes and checksum. A statewide service's existence does not prove county coverage or a Posey County acquisition vintage. Parcel ownership attributes may be subject to separate licensing and distribution terms. Geometry-only access does not imply rights to redistribute owner information.

### 4.2 Geodesy / elevation / LiDAR / imagery

- USGS 3DEP and The National Map / TNMAccess.
- Indiana GIO elevation and imagery services.
- NOAA NGS geodetic control, GEOID18, NCAT and HTDP references.
- NOAA VDatum only for an explicitly supported regional transformation; do not assume it covers the project AOI.
- State/local control monuments and project survey evidence.

**Controls:** EPSG:2966 is the project horizontal target for the Indiana West area; it does not establish NAVD88. Preserve native horizontal datum realization/epoch, vertical datum, unit, operation, geoid model and grid checksum. GEOID18 use must be compatible with the input ellipsoid realization/epoch and the documented operation. Validate against independent control and uncertainty before promoting elevations. Do not assume all Indiana imagery or LiDAR is in EPSG:2966 or NAVD88.

### 4.3 Hydrography / hydraulics / floodplain

- USGS 3DHP / elevation-derived hydrography and legacy NHD where the 3DHP product indicates it remains.
- USGS StreamStats and modern Water Data OGC APIs.
- NOAA/NWS National Water Prediction Service (NWPS).
- USACE National Levee Database and CWMS where the project has an identified basin/model.
- FEMA effective NFHL/FIRM products and Indiana DNR best-available mapping.
- HEC-RAS geometry, plans, results and HDF output supplied by the project.

**Controls:** 3DHP services are updated quarterly and annual downloads have separate vintages. USGS cautions that 3DHP may not represent current conditions and is not intended for site-specific regulatory determinations. Effective FEMA mapping, preliminary mapping, state best-available data, historical studies and local model results must remain separate products with separate authority labels.

### 4.4 Geology / soils / subsurface

- Indiana Geological and Water Survey (IGWS).
- Illinois State Geological Survey (ISGS).
- Kentucky Geological Survey (KGS).
- USGS National Geologic Map Database and GeMS/SGMC releases.
- USDA NRCS SSURGO / Soil Data Access.
- Project surveyor/geotechnical consultant boreholes and laboratory results.

**Controls:** Preserve map scale, map vintage, geologic unit vocabulary, stratigraphic/lithologic fields, depth reference, coordinate reference, sampling method, lab method, license and original feature IDs. The regional GeMS SGMC compilation states that units are not harmonized across state boundaries and that only bedrock is represented for states where bedrock and surficial maps exist. It is regional context, not site-specific stratigraphy. The repository's geology manifest currently states that the TSM borehole schema exists without a corresponding site borehole dataset; do not fill it with inferred geology.

### 4.5 Telemetry / weather / environmental observations

- USGS Water Data APIs (continuous values, daily values, monitoring locations and time-series metadata).
- NOAA/NWS NWPS observed and forecast stage/flow products.
- USACE CWMS only for identified, authorized project/basin services.
- NWS weather and other environmental observations only where a specific station/product and provenance contract is recorded.

**Controls:** Keep observations, forecasts and model guidance in separate classes. The live hydrology registry currently specifies user-triggered read-only snapshots and prohibits automatic polling. Preserve station identity, parameter code, source time, retrieval time, unit, qualifier, approval status, datum and freshness. A gage stage is not automatically a NAVD88 water-surface elevation; gauge zero and datum conversion evidence are required.

## 5. SQL wildcard and source-query reference

### PostgreSQL catalog search

PostgreSQL `LIKE` matches the entire string:

- `%` matches zero or more characters.
- `_` matches exactly one character.
- `ESCAPE` defines the character used to treat a wildcard literally.
- `ILIKE` is PostgreSQL's case-insensitive extension.
- `SIMILAR TO` is a SQL-standard regex-like full-string match; PostgreSQL POSIX regular expressions use separate operators/functions.

Examples:

```sql
-- Any title beginning with "USGS".
SELECT source_id, title
FROM tsm_catalog.source_registry
WHERE title ILIKE 'USGS%';

-- A single arbitrary character between "road" and "name".
SELECT source_id, title
FROM tsm_catalog.source_registry
WHERE title ILIKE 'road_name';

-- Treat percent and underscore from user input as literal characters.
SELECT *
FROM tsm_catalog.search_sources('100%_DEM', 'contains');
```

The TSM `search_sources(query, match_mode)` function intentionally exposes only `exact`, `prefix`, and `contains`. It escapes backslash, percent and underscore before adding its own contains/prefix wildcard. The query is a bound function argument, never concatenated into SQL. It rejects empty/oversized values and unknown match modes. Arbitrary regular-expression search is not exposed.

For direct application SQL, bind values using the database driver's parameter API (for example psycopg2 `%s` placeholders). Do not interpolate values into SQL strings. Escape user text when it is intended literally. Keep identifiers (table/column names) on a separate strict allow-list; SQL parameters cannot bind identifiers.

### ArcGIS REST Feature Service / Map Service query

Inspect the service root and layer JSON before querying. Record layer ID, field list/types, object ID field, geometry type, spatial reference, capabilities, max record count, pagination support, time metadata and advanced query capabilities.

Common query arguments (support is layer/service dependent):

- Attribute/time: `where`, `objectIds`, `time`, `historicMoment`, `gdbVersion`, `sqlFormat`.
- Spatial: `geometry`, `geometryType`, `inSR`, `spatialRel`, `distance`, `units`.
- Output: `outFields`, `returnGeometry`, `returnZ`, `returnM`, `outSR`, `geometryPrecision`, `maxAllowableOffset`, `f`.
- Paging/order: `resultOffset`, `resultRecordCount`, `orderByFields`, `resultPaginationToken`.
- Summaries: `returnCountOnly`, `returnIdsOnly`, `returnExtentOnly`, `outStatistics`, `groupByFieldsForStatistics`, `havingClause`, where supported.

Important distinctions:

- `where` uses the SQL-92 subset supported by that service's backing data store. Not every SQL operator is supported by every service.
- `outFields=*` means all attribute fields. It is not a `LIKE` wildcard search. Production requests should enumerate the fields needed.
- Do not assume `LIKE` wildcard/case behavior across every service. Check the service's advertised capabilities and test the actual query.
- Use `returnIdsOnly=true` to obtain IDs, then fetch bounded ID batches when the service's transfer limit requires it.
- `resultOffset`/`resultRecordCount` require pagination support and a stable order. For `resultPaginationToken`, keep the same `orderByFields` on every request; do not combine the token with `resultOffset`.
- Treat `exceededTransferLimit` as incomplete acquisition, not success. Persist page/ID checkpoints and reconcile the final feature count.
- URL-encode all query values. Use POST for large query payloads where the service supports it.

### OGC API Features / Records

For Features, discover `/collections`, then the collection's `/queryables`, `/schema`, and `/items`. Common parameters are `bbox`, `datetime`, `limit`, `offset`, `properties`, `sortby`, `crs`, `bbox-crs`, and optional `filter` / `filter-lang` when the relevant conformance class is advertised. A common `datetime` value is an RFC 3339 instant or interval. Follow each `rel=next` link until exhausted. Do not assume a CQL2 filter is supported merely because the endpoint is OGC.

OGC API Records is the catalog-discovery counterpart: use it to search and retrieve metadata records; it does not replace product-specific source acquisition.

### STAC

Discover the catalog root, `/conformance`, collection metadata and item assets. Search parameters may include `collections`, `ids`, `bbox`, `intersects`, `datetime`, `limit`, `query`, `filter`, `filter-lang`, `sortby`, `fields` and pagination token. Exact query support depends on API conformance and extensions. Retain item/collection IDs, asset href/roles, `proj:epsg`, `proj:shape`, `proj:transform`, raster band metadata, acquisition datetime, license and checksums.

### USGS Water Data OGC APIs

Start from the API landing page and collection metadata. For item requests, use the collection's queryables and the supported query parameters. The documented examples include `limit`, `api_key`, and `datetime`; the API uses `offset` in next-page links. Relevant observation properties include monitoring-location ID, parameter code, value, unit of measure, time, qualifier, approval status and last-modified time. The API key is optional for higher rate limits; never put secrets in the catalog URL or checked-in config.

Do not mix daily summary values and continuous observations. Capture the station and parameter identity, actual observation time, units and quality/approval state. Follow the server's `rel=next` link until there is no next page.

### NOAA NWPS

The published API exposes gauge listing/detail, ratings, gauge riverflow, stageflow, reach detail and reach streamflow resources. Resolve the NWPS gauge identifier from the gauge resource; do not assume a USGS station number is the same identifier. The stageflow endpoint distinguishes observed and forecast products. Read the live OpenAPI schema for exact optional query arguments and enum values before each adapter change. Preserve the returned gauge datum, product/forecast identity, issue time, valid time and attribution.

### TNMAccess / 3DEP

Use TNMAccess dataset and product discovery resources, not hard-coded download filenames. Record dataset code, product ID, product extent, format, publication/vintage, download URL, source metadata and checksum. The National Map elevation ImageServer is a separate service path; its service metadata and requested image/export parameters must be recorded independently from TNM downloadable products.

## 6. Required ingestion contract

Every acquisition should follow this controlled sequence:

1. Discover the official source and source product; inspect service metadata, API schema and legal terms.
2. Freeze the exact request arguments (with credentials redacted), service/layer/product IDs and retrieval time.
3. Acquire immutable source bytes. Save source metadata, headers, pagination links, feature IDs and response receipts.
4. Compute SHA-256 before transformation. Preserve original bytes and source file names.
5. Quarantine if license, privacy, coverage, CRS, datum, units, schema or completeness is unknown.
6. Validate geometry type, coordinate ranges, topology, duplicate IDs, feature counts, extents, time range and native resolution/scale.
7. Validate horizontal datum realization/epoch and vertical datum independently. Record exact coordinate operation, transformation grids and checksums. No unverified vertical conversion.
8. Normalize units without destroying native values. Store native and normalized values separately.
9. Record transformation code/version, parameters, software versions, input hashes, output hashes and lineage edges.
10. Run domain QA: LiDAR class/density/accuracy, raster seams, water network topology, flood-map status, geology scale, sensor quality and model calibration as applicable.
11. Promote atomically only after all required checks pass. Preserve quarantine and failure receipts.
12. Require human/PE review before engineering or regulatory certification. A data-source authority class is not an approval to use a result for design.

Minimum metadata: source ID, publisher, product/layer ID, canonical URI, request parameters, retrieval UTC, source publication/vintage, content SHA-256, license, coverage, native CRS, datum realization/epoch, vertical datum, geoid, operation, units, scale/resolution, uncertainty, source feature IDs, schema version, transformation version, QA evidence, authority class, limitations, steward and access class.

## 7. Pipeline improvements to apply

1. **One canonical registry:** keep the existing detailed source catalogs as source evidence, but import stable source IDs into `tsm_catalog`. Do not copy a source record into multiple conflicting registries without a canonical ID and supersession rule.
2. **Metadata-first adapters:** discover OpenAPI, ArcGIS layer JSON, OGC conformance/queryables, STAC collections and source metadata before constructing queries.
3. **Resumable acquisition:** stable IDs, bounded pages, cursor/offset checkpoints, retry with backoff for transient errors, idempotent writes, and explicit terminal page/count reconciliation.
4. **No false-success fallback:** empty datasets, missing endpoints, unavailable sources and unsupported API arguments must remain explicit outcomes. Do not substitute demo geometry, a stale statewide layer or a different source silently.
5. **Separate bronze/silver/gold:** immutable raw source receipts; normalized curated data; semantic engineering products. Never overwrite raw data.
6. **Spatial indexes:** PostGIS GiST for geometry, H3 for hierarchical regional indexing, B-tree for source/time/feature IDs. H3 is an index/aggregation aid, not a replacement for authoritative geometry or survey control.
7. **Temporal model:** store `source_observed_at`, `retrieved_at`, `valid_from`, `valid_to`, source vintage and scenario separately. Do not treat retrieval time as observation time.
8. **Uncertainty and quality:** retain horizontal/vertical accuracy, resolution, map scale, model calibration and observation qualifiers. Unknown is a first-class value, not zero.
9. **Offline portability:** package source bytes, metadata, manifests, transformations, grids, schema, tools and license notices; no runtime call should be required to reproduce a frozen snapshot.
10. **Operational observability:** record pipeline run state, input/output manifest hashes, software environment, metrics, warnings, failure class and restart checkpoint.
11. **Security/privacy:** no secrets in query logs; redact auth parameters; enforce least-privilege access; honor source licensing, data-exchange agreements and protected address/parcel attributes.
12. **Independent release gates:** schema tests, real PostGIS integration, source adapter contract tests, vertical control checks, domain benchmark tests, and human approval for certification.

## 8. Commands

From the repository root:

```bash
python -m json.tool data/registries/tsm-data-fabric-pipeline-registry-v1.json >/dev/null
python -m json.tool data/schemas/tsm-data-fabric-pipeline-registry-v1.schema.json >/dev/null
python -m pytest backend/tests/test_data_fabric_pipeline_registry.py -q

export TSM_POSTGRES_DSN='postgresql://<role>@127.0.0.1:5432/<database>'
python scripts/run_migrations.py
python scripts/catalog/import_data_fabric_pipeline_registry.py
python scripts/catalog/import_data_fabric_pipeline_registry.py

python -m pytest backend/tests/test_data_fabric_pipeline_registry_postgres.py -q
```

The two importer runs should be idempotent. The importer is offline and will not test remote source reachability. The dedicated GitHub Actions workflow uses disposable PostgreSQL and runs both imports plus the wildcard integration tests.

## 9. Unresolved acceptance work

- Review the 190 workflow definitions individually: triggers, permissions, scripts, secrets, dependencies, source bindings, artifact contracts, idempotence, retries and last successful run.
- Review the 97 pipeline/acquisition/ingestion paths and connect them to workflow IDs, source IDs, data schemas, and generated artifacts.
- Replace unreviewed inventory statuses only with CI/job evidence and owner review.
- Obtain the official State GIS Officer adoption records for current Indiana GIS standards and the statewide integration plan.
- Confirm the current Indiana Geospatial Coordinate System realization, supported transformations and any project survey-control requirements before selecting a different horizontal realization.
- Acquire and validate actual 3DEP/3DHP, IGIO, IGWS, ISGS, KGS, SSURGO, FEMA, IDNR, USACE and telemetry snapshots for the exact AOI; catalog-only references are not data acquisitions.
- Reconcile the known 267-building source identity gap and county coverage before asserting completeness.
- Verify every data sharing agreement, license, redistribution right and retention schedule for the relevant steward.
- Exercise the catalog migration and importer on a real disposable PostGIS instance; a green static schema test alone is insufficient.
- Validate any certified engineering conclusion under the responsible licensed professional's review and applicable agency requirements.

## 10. Primary source references

- Indiana Code IC 4-23-7.3: https://www.in.gov/gis/files/Indiana-Code-GIS-IC-4-23-7.3.pdf
- 2025 Indiana Statewide Data Integration Plan: https://igic.memberclicks.net/assets/docs/Resources/2025%20Indiana%20Statewide%20DIP%20FINAL_20250520.pdf
- IGIO Strategic Plan Addendum (2025): https://www.in.gov/gis/files/IGIO-Strategic-Plan-Addendum-FINAL.pdf
- Geospatial Data Act / 43 U.S.C. Chapter 46: https://www.fgdc.gov/technical-guidance
- FGDC CSDGM: https://www.fgdc.gov/metadata/csdgm-standard
- FGDC ISO metadata guidance: https://www.fgdc.gov/metadata/iso-standards
- PostgreSQL pattern matching: https://www.postgresql.org/docs/current/functions-matching.html
- ArcGIS Feature Service query: https://developers.arcgis.com/rest/services-reference/enterprise/query-feature-service-layer/
- USGS Water Data OGC APIs: https://api.waterdata.usgs.gov/docs/ogcapi
- USGS TNMAccess API: https://tnmaccess.nationalmap.gov/api/v1/docs
- USGS 3DHP product specification: https://www.usgs.gov/ngp-standards-and-specifications/3d-hydrography-program-product-specification
- USGS 3DHP access and release cadence: https://www.usgs.gov/3d-hydrography-program/access-3dhp-data-products
- USGS GeMS: https://ngmdb.usgs.gov/Info/standards/GeMS/
- NOAA VDatum: https://www.vdatum.noaa.gov/
- OGC STAC: https://www.ogc.org/standards/stac/
- OGC API Records: https://www.ogc.org/standards/ogcapi-records/
