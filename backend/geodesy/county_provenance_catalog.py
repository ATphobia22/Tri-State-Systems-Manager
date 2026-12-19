"""Eight-county Tri-State (IN / KY / IL) CRS, datum, epoch, and provenance catalog.

Reports verified geodetic parameters and honest local-ingestion coverage across
Posey, Vanderburgh, Warrick, Gibson (IN), Henderson, Union (KY), and Gallatin, White (IL).
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

EIGHT_COUNTY_CATALOG: list[dict[str, Any]] = [
    {
        "county": "Posey",
        "state": "IN",
        "fips": "18129",
        "primary_epsg": 2966,
        "regional_epsg": 26916,
        "horizontal_unit": "ftUS",
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "vertical_unit": "ft",
        "nad83_epoch": "NAD83(2011) epoch 2010.00",
        "authoritative_portals": [
            "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer",
            "https://experience.arcgis.com/experience/8bf315c8212f44c387f528be429327c5",
            "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
        ],
        "building_total_reported": 23082,
        "building_height_linked": 22815,
        "building_height_remaining": 267,
        "coverage_status": "PARTIAL_HEIGHT_LINKED",
    },
    {
        "county": "Vanderburgh",
        "state": "IN",
        "fips": "18163",
        "primary_epsg": 2966,
        "regional_epsg": 26916,
        "horizontal_unit": "ftUS",
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "vertical_unit": "ft",
        "nad83_epoch": "NAD83(2011) epoch 2010.00",
        "authoritative_portals": [
            "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer",
            "https://experience.arcgis.com/experience/8bf315c8212f44c387f528be429327c5",
            "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
        ],
        "building_total_reported": None,
        "building_height_linked": None,
        "building_height_remaining": None,
        "coverage_status": "CATALOGED_ONLINE_ADAPTER_ONLY",
    },
    {
        "county": "Warrick",
        "state": "IN",
        "fips": "18173",
        "primary_epsg": 2966,
        "regional_epsg": 26916,
        "horizontal_unit": "ftUS",
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "vertical_unit": "ft",
        "nad83_epoch": "NAD83(2011) epoch 2010.00",
        "authoritative_portals": [
            "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer",
            "https://experience.arcgis.com/experience/8bf315c8212f44c387f528be429327c5",
            "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
        ],
        "building_total_reported": None,
        "building_height_linked": None,
        "building_height_remaining": None,
        "coverage_status": "CATALOGED_ONLINE_ADAPTER_ONLY",
    },
    {
        "county": "Gibson",
        "state": "IN",
        "fips": "18051",
        "primary_epsg": 2966,
        "regional_epsg": 26916,
        "horizontal_unit": "ftUS",
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "vertical_unit": "ft",
        "nad83_epoch": "NAD83(2011) epoch 2010.00",
        "authoritative_portals": [
            "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer",
            "https://experience.arcgis.com/experience/8bf315c8212f44c387f528be429327c5",
            "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
        ],
        "building_total_reported": None,
        "building_height_linked": None,
        "building_height_remaining": None,
        "coverage_status": "CATALOGED_ONLINE_ADAPTER_ONLY",
    },
    {
        "county": "Henderson",
        "state": "KY",
        "fips": "21101",
        "primary_epsg": 26916,
        "regional_epsg": 26916,
        "state_plane_reference_epsg": 3089,
        "horizontal_unit": "m",
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "vertical_unit": "ft",
        "nad83_epoch": "NAD83(2011) epoch 2010.00",
        "authoritative_portals": [
            "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer",
            "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
        ],
        "building_total_reported": None,
        "building_height_linked": None,
        "building_height_remaining": None,
        "coverage_status": "CATALOGED_ONLINE_ADAPTER_ONLY",
    },
    {
        "county": "Union",
        "state": "KY",
        "fips": "21225",
        "primary_epsg": 26916,
        "regional_epsg": 26916,
        "state_plane_reference_epsg": 3089,
        "horizontal_unit": "m",
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "vertical_unit": "ft",
        "nad83_epoch": "NAD83(2011) epoch 2010.00",
        "authoritative_portals": [
            "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer",
            "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
        ],
        "building_total_reported": None,
        "building_height_linked": None,
        "building_height_remaining": None,
        "coverage_status": "CATALOGED_ONLINE_ADAPTER_ONLY",
    },
    {
        "county": "Gallatin",
        "state": "IL",
        "fips": "17059",
        "primary_epsg": 26916,
        "regional_epsg": 26916,
        "state_plane_reference_epsg": 3435,
        "horizontal_unit": "m",
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "vertical_unit": "ft",
        "nad83_epoch": "NAD83(2011) epoch 2010.00",
        "authoritative_portals": [
            "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer",
            "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
        ],
        "building_total_reported": None,
        "building_height_linked": None,
        "building_height_remaining": None,
        "coverage_status": "CATALOGED_ONLINE_ADAPTER_ONLY",
    },
    {
        "county": "White",
        "state": "IL",
        "fips": "17193",
        "primary_epsg": 26916,
        "regional_epsg": 26916,
        "state_plane_reference_epsg": 3435,
        "horizontal_unit": "m",
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "vertical_unit": "ft",
        "nad83_epoch": "NAD83(2011) epoch 2010.00",
        "authoritative_portals": [
            "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer",
            "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
        ],
        "building_total_reported": None,
        "building_height_linked": None,
        "building_height_remaining": None,
        "coverage_status": "CATALOGED_ONLINE_ADAPTER_ONLY",
    },
]


def get_county_provenance_catalog(state_filter: str | None = None) -> dict[str, Any]:
    """Return the fail-closed eight-county Tri-State provenance catalog."""
    st = state_filter.strip().upper() if state_filter else None
    counties = [c for c in EIGHT_COUNTY_CATALOG if st is None or c["state"] == st]
    if st is not None and not counties:
        raise ValueError(f"Unsupported state_filter '{state_filter}'. Expected IN, KY, or IL.")

    payload = {
        "schema_version": "1.0.0",
        "evidence_class": "OBSERVED_CATALOG_METADATA",
        "human_authority_final": True,
        "county_count": len(counties),
        "allowed_platform_crs_epsg": [2966, 26916],
        "required_vertical_datum": "NAVD88",
        "required_geoid_model": "GEOID18",
        "counties": counties,
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {**payload, "catalog_sha256": digest}
