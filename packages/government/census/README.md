# Census adapter

Source families: Census API, TIGER/Line, places, blocks, tracts, and counties. Statistical boundaries and TIGER geometry are geographic context, not parcel boundaries or legal surveys. Record vintage, geography identifiers, coordinate reference system, and licensing/attribution metadata.


## Current national integration baseline (2026-12-27)

- 2026 TIGER/Line was released 2026-10-14; boundaries and names are as of 2026-01-01. The repository's existing TIGER 2026 acquisition workflows cover the configured nine-county scope, not every national feature class.
- TIGERweb's Current vintage is dynamic and currently reflects the 2027 Boundary and Annexation Survey context. Capture service metadata and layer IDs for every live query.
- 2025 ACS 1-Year estimates were released 2026-10-29 and are available only for eligible geographies including counties and places with population 65,000 or more. The 2021-2025 ACS 5-Year estimates are scheduled for 2027-01-21; do not treat them as published before that date.
- Use `GEOID + geography type + vintage + source ID` as the geography join identity. Preserve estimate and margin of error for ACS values.
- Census Geocoder coordinates are interpolated from TIGER address ranges; they are not rooftop, parcel, or survey-grade positions.
- Census boundaries are statistical/governmental reference geometry, not parcel boundaries or legal surveys.

The cross-platform catalog and source authority rules are exposed at `GET /api/geospatial/source-discovery`; see [National Geographic Data Integration](../../../docs/geospatial/NATIONAL_GEOGRAPHIC_DATA_INTEGRATION.md).


## ACS estimates adapter

`CensusAcsAdapter` is an on-demand read-only adapter for the currently published datasets:

- 2025 ACS 1-Year: state, county and place geographies where Census publishes the 65,000 population-threshold product.
- 2020-2024 ACS 5-Year: state, county, place, tract and block-group geographies.
- Requests specify table variable stems; the adapter fetches both estimate (`E`) and margin-of-error (`M`) columns.
- Each result includes `geographyType`, a concatenated Census GEOID, dataset vintage, name, raw estimate/MOE strings and normalized numeric estimate/MOE.
- Unpublished 2021-2025 ACS 5-Year requests are rejected until Census releases the product scheduled for 2027-01-21.
- Keyless requests may be rate-limited or unavailable; the adapter returns an explicit `UNAVAILABLE` evidence envelope instead of inventing records. Census API keys, if configured for higher request rates, must remain server-side.
- UACF capability: `source.lookup` with `sourceId=census.acs`, `action=estimates`, plus dataset/year/geography/variables and required FIPS selectors.

Example input for Posey County tract estimates: `dataset=acs5`, `year=2024`, `geography=tract`, `stateFips=18`, `countyFips=129`, `variables=[B01003_001]`.
