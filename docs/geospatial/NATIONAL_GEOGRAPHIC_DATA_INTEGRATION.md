# National Geographic Data Integration

**Status:** Integrated source-discovery contract; upstream acquisition remains source- and layer-specific.  
**Canonical API:** `GET /api/geospatial/source-discovery`  
**Registry:** `data/registries/tsm-geospatial-upstream-discovery-20261110.json`  
**Geography key:** Census `GEOID`, qualified by geography type, source, and vintage.

## 1. Census baseline

TSM already has an official Census TIGER/Line 2026 county-boundary acquisition workflow and a nine-county roads/hydrography acquisition workflow. This integration extends the shared source registry and API contract; it does not misrepresent those bounded acquisitions as nationwide roads, water, parcels, or demographic coverage.

| Census product | Current state at 2026-12-27 | TSM use |
|---|---|---|
| 2026 TIGER/Line | Released 2026-10-14; legal boundaries/names as of 2026-01-01 | Versioned national geography, counties, places, tracts, blocks, roads and hydrography |
| TIGERweb REST | Current service vintage is dynamic and currently reflects 2027 BAS context | On-demand live boundary/feature queries; store layer ID, service metadata and retrieval timestamp |
| 2025 ACS 1-Year | Released 2026-10-29; only published geographies including counties/places with population >=65,000 | Recent socioeconomic and housing estimates where geography eligibility allows |
| 2021-2025 ACS 5-Year | Scheduled for 2027-01-21; not yet available on this document date | Tract, block-group and other small-area estimates after release |
| Census Geocoder | REST single-address and batch geocoding; address-range interpolation | Resolve supplied addresses to Census geographies; not rooftop or parcel survey coordinates |
| GEOINFO | Annual Census geography metadata | Validate geography availability and code structure for each data vintage |
| BAS/GUPS Web | Government boundary review and submission workflow | Reference for authorized government boundary maintenance; TSM does not submit changes on behalf of governments |

**Important ACS rule:** Do not use 2025 ACS 1-Year estimates for small counties or places below the 65,000 population threshold. For small-area comparisons, use the latest published ACS 5-Year vintage. The 2021-2025 ACS 5-Year release is scheduled for January 21, 2027; until release, use a clearly labeled published vintage such as 2020-2024. Always retain estimate, margin of error, universe, variable ID/label, period, geography, and vintage.

**Geographic identity rule:** Join TIGER geometry to Census statistics using the matching GEOID and compatible vintage. A GEOID is not globally unique without its geography type and vintage. Do not join 2025 ACS estimates to a boundary vintage by assumption; document the geography vintage and any crosswalk.

## 2. Federal source layers

The shared registry now catalogs the following authoritative discovery targets:

- **USGS Water Data OGC API:** current continuous gage height/discharge and monitoring-location metadata. Use the modern `api.waterdata.usgs.gov/ogcapi/v1` services, not the retired experimental Observations API.
- **NOAA NWPS:** official observations, forecasts, flood categories, impacts, and location metadata. Preserve observed/forecast/National Water Model distinctions and source units.
- **USGS 3DEP:** bare-earth terrain/elevation products. Per-product horizontal/vertical CRS, datum, units, epoch, tile coverage and checksum are mandatory. Terrain is not channel bathymetry.
- **USGS 3DHP:** preferred current hydrography program. USGS transitioned from maintaining NHD, WBD and NHDPlus HR to 3DHP production in 2024; 3DHP web services receive quarterly additions and downloadable products are updated early each fiscal year. Keep legacy datasets only as explicitly dated historical sources.
- **FEMA NFHL/MSC:** flood hazard zones, effective FIRM panels, BFEs, levees, LOMAs and LOMRs. Preserve panel effective dates and FIS metadata. NFHL display is not a parcel-level determination; effective FIRM/FIS documents control where service data conflict.
- **USDA NRCS SSURGO:** soil map units and tabular attributes for screening/context, not site-specific geotechnical certification.
- **USFWS NWI:** wetlands/deepwater habitat; web services support current display and downloadable data supports analysis. NWI mapping is not a jurisdictional wetlands determination.
- **EPA EnviroAtlas:** national/community environmental indicators; use dated layer inventories and verify availability per layer.
- **USDOT BTS NTAD:** transportation networks, facilities and infrastructure context; verify publication vintage and product completeness.

State sources already listed in the tri-state registry (IndianaMap/IGIO, IDNR, ISGS/Illinois, and Kentucky GeoNet/KyFromAbove) remain subject to per-layer license, coverage, CRS, vertical datum and acquisition verification.

## 3. Canonical data and evidence model

Every acquired dataset or API observation must carry:

- `source_id`, source URL, provider/authority class, retrieval timestamp in UTC;
- publication vintage, effective date or observation time, and geography type/GEOID where applicable;
- source SHA-256, media type, source CRS, axis order, vertical datum, units and coordinate epoch when supplied;
- license/terms review status, quality status, transformation pipeline and grid-file hashes;
- coverage report, feature/record counts, missing-area report and validation status.

Use the evidence states `DISCOVERY_ONLY`, `ACQUIRED_UNVERIFIED`, `VALIDATED`, `STALE`, and `UNAVAILABLE`. A successful HTTP request alone is not validation. Partial responses, pagination truncation, missing county features and stale caches must be surfaced, never converted into a complete-coverage claim.

## 4. Cross-platform consumption

The API publishes one versioned catalog at `/api/geospatial/source-discovery`; `platformContracts` specifies how each client is expected to consume it. The contract is available now, but a published consumer specification does not prove that every native application has a live client wired to it.

| Platform | Consumer contract |
|---|---|
| Web console | Existing MapLibre GL JS offline-first renderer; GeoJSON/vector tiles; visible source/vintage/attribution. Mapbox remains an optional display adapter |
| iOS operator | HTTPS JSON catalog and telemetry APIs; URLSession; versioned, checksummed offline bundles |
| Android | HTTPS JSON catalog; Mapbox Maps SDK; explicit CRS and attribution |
| Unity | Validate receipt and SHA-256 before import; preserve source metadata; explicit coordinate transform |
| Unreal | Validate canonical receipt and metadata; import GeoJSON/GeoTIFF/3D Tiles only with CRS/datum contract |
| Blender | Immutable source assets with provenance manifest; geospatial transforms remain explicit |
| Twinmotion | Datasmith visualization interchange; no engineering acceptance without native round-trip evidence |
| Natron | Presentation/compositing only; not a canonical GIS or engineering model authority |
| Mapbox adapter | Display-only transformation to WGS84/longitude-latitude at the adapter boundary; canonical geometry is never overwritten |
| Backend | PostGIS geometry plus normalized source, GEOID, vintage, CRS, checksum, quality and license metadata |

The Mapbox account currently exposes only an unrestricted default public token, not one restricted to the production Pages origin. Do not embed that token in the production build. Create a dedicated public token with URL restrictions for each deployed origin and least-privilege scopes, then supply it through `VITE_MAPBOX_ACCESS_TOKEN`. Never expose a secret `sk.` token to client code.

## 5. Map and coordinate policy

- Store authoritative geometry in its source CRS and retain source bytes unchanged.
- Use `OGC:CRS84` longitude/latitude ordering for RFC 7946 GeoJSON delivery; do not confuse it with EPSG:4326 axis conventions in every library.
- Transform to Mapbox display coordinates only at the adapter boundary with an explicit transformation pipeline.
- Do not infer NAVD88/GEOID18 from NAD83, WGS84, or a horizontal CRS label.
- Never convert USGS gage height directly to NAVD88 water-surface elevation without verified gage-zero control.
- Preserve vertical datum, epoch, geoid model, units and transformation-grid provenance for terrain, structures and hydraulic outputs.
- Keep Census statistical geographies distinct from parcels, legal surveys, tax lots and municipal authority boundaries.

## 6. Current implementation and remaining gates

**Implemented in this branch:**
- 14 new official source records added to the shared registry (26 total);
- a versioned platform-consumer contract added to the registry;
- FastAPI source-discovery response now exposes the same `platformContracts` object to web/native/desktop consumers;
- typed `CensusAcsAdapter` added for published 2025 ACS 1-Year and 2020-2024 ACS 5-Year tables, preserving estimate/MOE pairs and GEOID/vintage identity;
- the UACF government source capability exposes bounded `census.acs:estimates` lookups;
- regression tests assert current Census vintages, ACS release schedule, USGS 3DHP migration, FEMA authority class and platform contracts;
- existing Census TIGER 2026 acquisition workflows remain intact and independent.

**Not claimed as complete:**
- Nationwide acquisition of every TIGER geography and all federal/state layers;
- full ACS variable ingestion and statistical MOE-aware dashboards;
- a nationwide parcel fabric (Census TIGER is not a parcel source);
- production Mapbox token rotation/restriction;
- web/iOS/Android/Unity/Unreal runtime clients consuming the new catalog endpoint (the shared API contract is published, but not every client is wired);
- native Unity/Unreal/Twinmotion/Blender/Natron runtime round-trip evidence;
- agency boundary submissions, regulatory determinations or professional engineering acceptance.

## 7. Official sources

- Census TIGER/Line: https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html
- Census API user guide: https://www.census.gov/data/developers/guidance/api-user-guide.html
- Census TIGERweb: https://tigerweb.geo.census.gov/tigerwebmain/TIGERweb_restmapservice.html
- Census Geocoder: https://geocoding.geo.census.gov/geocoder/Geocoding_Services_API.html
- 2025 ACS release schedule: https://www.census.gov/programs-surveys/acs/news/data-releases/2025/release.html
- USGS Water Data OGC API: https://api.waterdata.usgs.gov/docs/ogcapi/
- USGS 3DHP products: https://www.usgs.gov/3d-hydrography-program/access-3dhp-data-products
- FEMA NFHL: https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer
- NOAA NWPS API: https://water.noaa.gov/about/api
- USDA SSURGO: https://www.nrcs.usda.gov/resources/data-and-reports/soil-survey-geographic-database-ssurgo
- USFWS NWI downloads: https://www.fws.gov/program/national-wetlands-inventory/data-download
- EPA EnviroAtlas: https://www.epa.gov/enviroatlas/data-download
- USDOT BTS NTAD: https://www.bts.gov/ntad
