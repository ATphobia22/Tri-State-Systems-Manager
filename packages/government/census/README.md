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
