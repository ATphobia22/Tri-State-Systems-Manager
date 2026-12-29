# TSM/UACF Government Data Fabric

This package separates source registration, bounded source retrieval, metadata/schema validation, content hashing, and dataset promotion. The in-code source registry is a catalogue, not a claim that all providers are fully integrated.

## Implemented in this milestone
- Read-only FEMA NFHL layer queries registered as UACF capability `geo.nfhl.query`.
- Allowlisted JSON source retrieval for registered REST JSON endpoints, citations, trace IDs, and SHA-256 evidence hashes.
- Static source metadata for FEMA, USGS, NOAA, Census, EPA, USDA, DOT/FHWA, and USACE.
- Dataset, geometry, and layer-metadata validators plus JSON Schema.
- PostgreSQL migration proposal for sources, ingestion runs, datasets, and provenance.

## Explicit boundaries
The SQL migration is not automatically applied and no PostGIS instance is provisioned by this package. Download/catalog sources require specialized adapters. Dataset promotion is not the same as importing a full authoritative feature dataset. MapLibre/vector-tile publication and production digital-twin ingestion require storage, CRS/datum validation, licensing review, and deployment configuration. Unimplemented capabilities must remain unavailable rather than returning fabricated results.

## Validation
Run `npm run test:government-fabric` and `npm run build:uacf`. Live FEMA metadata drift validation is run by the dedicated scheduled workflow.

## Experimental live HTTP connector module (2026-11-09)

The existing typed UACF fabric at `src/index.ts` remains canonical. The separate zero-dependency `src/index.mjs` provides a **read-only, experimental** NWS/USGS/FEMA live transport; it is **not yet registered** as a UACF capability or PostGIS ingestion job. Do not mistake the two `GOVERNMENT_SOURCES` representations for an interchangeable schema.

Configure `TSM_NWS_USER_AGENT` with a real application identifier before using the NWS API. Run `node --test tests/contracts/government-fabric.test.mjs` from the repository root. The live transport returns SHA-256 hashes of retrieved response bytes and explicitly marks evidence provisional. Its FEMA function retrieves service layer metadata, not a regulatory determination; its USGS station function currently obtains IV JSON with embedded site metadata, not a full station catalog. Forecast point lookup and forecast retrieval produce separate evidence records.

Before promotion into the existing fabric, add typed adapters that translate the experimental transport envelopes into the canonical `EvidenceEnvelope<T>` and `GovernmentSource` types, with schema validation, datum metadata, bounded pagination, retry policy, stale-data status, tests and source registration. The module has no persistent storage, PMTiles output, MapLibre integration or Windows offline staging.

Google Drive searches surfaced candidate architecture blueprints, TSM map packs, dashboards, and FEMA/LOMA guidance; no Drive document is automatically accepted as authoritative data or imported into this package.

## 2026-11-09 specialized UACF integration and publication pipeline

The canonical `GovernmentSourceCapabilityProvider` now advertises `source.lookup`, a bounded, user-initiated dispatcher for: `usda.ssurgo:point`, `fema.loma:discover/case`, `fema.lomr:discover/case`, `epa.facilities:zip`, `army-corps.levees:metadata`, and `census.tiger:metadata`. Existing NLD, ECHO and TIGERweb implementation is reused. LOMA/LOMR lookup is **NFHL layer discovery and constrained spatial-case attribute querying**, not a complete nationwide FEMA MSC determination database; many cases may be absent.

`sql/001_government_fabric_postgis.sql` establishes optional PostGIS tables for source identity, immutable datasets and geometry features. `src/fabric/PostgisGovernmentRepository.ts` is an injected SQL-pool repository that checks raw GeoJSON against a required PASS snapshot manifest and SHA-256 hash, checks source provenance and coordinates, then performs transactional ingestion. Nothing is automatically migrated, provisioned or connected to an operational database; caller must provide connection, authorization, license metadata, and ingestion service. All geometries must be explicitly transformed to EPSG:4326 before import. No regulatory acceptance is inferred.

`scripts/publish-pmtiles.mjs` builds immutable PMTiles from a previously validated EPSG:4326 GeoJSON FeatureCollection and matching manifest using preinstalled Tippecanoe 2.17+. Example:

```bash
node packages/government/scripts/publish-pmtiles.mjs \
  /verified/flood-zones.geojson /verified/manifest.json \
  /published/flood-zones.pmtiles flood_zones
```

The CLI emits `flood-zones.pmtiles.manifest.json` with both raw-source and tile SHA-256 values. Tiling does not scientifically validate geometries; output is labeled `BUILT_NOT_FIELD_VERIFIED`. Host both artifacts at stable immutable HTTPS URLs before using the MapLibre overlay.

The RealWorldTwinMap has an opt-in government tiles layer via `VITE_TSM_GOVERNMENT_PMTILES_MANIFEST` and `VITE_TSM_GOVERNMENT_PMTILES_URL`. It reads the published manifest, requires required metadata, and does not fabricate missing features. **The browser does not hash the entire remote PMTiles archive**; the release/ingestion process must check the archive against its SHA-256 before publishing. Existing MapLibre PMTiles support remains intact. The native Windows UE Shipping executable does not consume this web overlay without an independently built local snapshot adapter.

Execute `npm run build:uacf`, `npm run test:government-fabric`, `npm --prefix tsm-console run check:type`, and the main CI workflow after checkout. Passing CI alone does not verify agency service access, PostGIS deployment, 3D Tiles, Windows native packaging, or regulatory decisions.

Relevant primary documentation: https://sdmdataaccess.nrcs.usda.gov/webservicehelp.aspx ; https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer ; https://nld.sec.usace.army.mil/data-services/services/ ; https://tigerweb.geo.census.gov/tigerwebmain/TIGERweb_restmapservice.html ; https://docs.protomaps.com/pmtiles/create .


## TIGERweb geography hierarchy and polygon retrieval

The canonical `GovernmentSourceCapabilityProvider` now exposes the TIGERweb geography path through `source.lookup`:

```json
{
  "sourceId": "census.tiger",
  "action": "geography",
  "geographyType": "tract",
  "stateFips": "18",
  "countyFips": "129",
  "includeGeometry": true,
  "maxFeatures": 5000
}
```

Supported `geographyType` values are `state`, `county`, `countySubdivision`, `place`, `censusDesignatedPlace`, `tract`, `blockGroup`, and `block`. State and county filters are strict FIPS strings; the adapter does not accept caller-supplied SQL `where` clauses. County is required for tract, block-group, and block queries. Place and Census-designated-place queries are state-scoped because a Census place can cross county boundaries; passing a county filter for those types is rejected instead of silently omitting cross-county portions.

The adapter uses the published TIGERweb `State_County`, `Places_CouSub_ConCity_SubMCD`, and `Tracts_Blocks` MapServer layers. It reads the selected layer's live metadata first and checks its layer identity, polygon geometry type, object-ID field, GEOID and NAME fields, required state/county filters, and `maxRecordCount`. It then requests all qualifying object IDs and downloads the features in bounded object-ID batches. If a service response sets `exceededTransferLimit`, the batch is recursively split. Any ArcGIS error, missing feature, unexpected/duplicate object ID, invalid GEOID, or invalid geometry returns an `UNAVAILABLE` envelope with an empty feature set; partial results are never returned as a complete boundary set.

Geometry is requested in EPSG:4326 and converted from ArcGIS rings to GeoJSON `Polygon` or `MultiPolygon`, preserving disjoint exterior parts and assigning interior rings as holes using Esri ring orientation and containment. Linear rings must be closed and have nonzero area; coordinates must be finite WGS84 longitude/latitude values. Requests are chunked at no more than 100 object IDs (and never above the service metadata `maxRecordCount`); batches that exceed transfer limits are recursively split. The full returned attribute set is retained, including Census class, functional-status, and national-standard-code fields where the layer provides them. Every feature has a canonical GEOID, the layer's geography type, and a parent GEOID derived from the documented code hierarchy. Outputs remain `UNVERIFIED`; they require the existing dataset/geometry validation and explicit promotion workflow before durable publication.

The TIGERweb `Current` service context is recorded as `serviceVintage: "Current"`; each returned layer also records `layerDataVintage` parsed from that layer's live ArcGIS metadata description. The Census Bureau states that the Current service reflects boundaries in effect for the 2027 Boundary and Annexation Survey (BAS), but that service-level context must not be confused with a layer's declared data vintage. For example, the Current `State_County` Counties layer (layer 1) currently describes its county geography as `January 1, 2026 vintage`; the States and Counties service metadata also lists other vintage-specific layers. The adapter records these values separately, preserving the exact layer description and using `NOT_DECLARED` when no vintage is published. TSM does not treat Census statistical boundaries as parcel boundaries, legal surveys, or hydrologic model boundaries.

County subdivisions are Census geography entities; where the Census classifies townships as county subdivisions, those records can provide township context. Incorporated places and Census-designated places are separate geography types and are not forced into a township hierarchy. A place name, ZIP/ZCTA, city label, or Census place polygon is not a postal address boundary or parcel geometry.

The TIGERweb Nation-Based, State-Based, and County-Based tabular HTML files provide the same attribute data as the Map Services and are Section 508 accessibility alternatives. They are useful as attribute cross-checks and offline reference tables, but do not replace MapServer polygon geometry. The current U.S. States table is the `BAS27` Current snapshot, data as of November 30, 2026; county and county-subdivision tables are served from the appropriate state/county data-file pages. Use the Geography Attribute Glossary to interpret fields such as `GEOID` (fully concatenated geographic identifier), `STATE`, `COUNTY`, `COUSUB`, `PLACE`, `NAME`, `MTFCC`, `FUNCSTAT`, `LSADC`, and land/water area attributes.

Run `npm run test:government-fabric` to execute the adapter, hierarchy, pagination, provenance, geometry, and capability-dispatch contracts.

### Official TIGERweb and ArcGIS REST references

- [TIGERweb REST service directory](https://tigerweb.geo.census.gov/tigerwebmain/TIGERweb_restmapservice.html) — current service families, including States and Counties, Places and County Subdivisions, Census Tracts and Blocks, Hydrography, and Transportation.
- [TIGERweb Geographic Attribute Glossary](https://tigerweb.geo.census.gov/tigerwebmain/TIGERweb_attribute_glossary.html) — official field names and semantics for GEOID, STATE, COUNTY, COUSUB, PLACE, MTFCC, FUNCSTAT, LSADC, AREALAND, AREAWATER, and related codes.
- [TIGERweb Nation-Based Data Files](https://tigerweb.geo.census.gov/tigerwebmain/TIGERweb_nation_based_files.html), [State-Based Data Files](https://tigerweb.geo.census.gov/tigerwebmain/TIGERweb_state_based_files.html), and [County-Based Data Files](https://tigerweb.geo.census.gov/tigerwebmain/TIGERweb_county_based_files.html) — accessible tabular attribute equivalents.
- [U.S. States — Current/BAS27 table](https://tigerweb.geo.census.gov/tigerwebmain/Files/bas27/tigerweb_bas27_state_us.html) — official Current attributes, data as of November 30, 2026.
- [ArcGIS REST Query (Feature Service/Layer)](https://developers.arcgis.com/rest/services-reference/enterprise/query-feature-service-layer/) — query parameters, object-ID queries, output geometry, and transfer-limit behavior.

The TIGERweb REST catalog's `Current` release context reflects boundaries in effect for the 2027 Boundary and Annexation Survey (BAS). This is service-level context, not a blanket data-vintage assertion for every layer. Preserve each layer's own metadata-declared vintage; the current Counties layer 1 declares January 1, 2026, while the TSM block layer is explicitly named `2020 Census Blocks`. Historic ACS snapshots and previously acquired offline bundles retain their original vintage and hashes; they are never relabeled as Current.
