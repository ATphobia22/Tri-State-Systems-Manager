from __future__ import annotations

import pytest

from backend.converters.cityjson_roundtrip import validate_cityjson_roundtrip


def _sample_cityjson(epsg: int = 2966) -> dict:
    return {
        "type": "CityJSON",
        "version": "2.0.2",
        "metadata": {
            "referenceSystem": f"https://www.opengis.net/def/crs/EPSG/0/{epsg}",
        },
        "vertices": [[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]],
        "CityObjects": {
            "bldg_001": {
                "type": "Building",
                "attributes": {"height_provenance": "DERIVED_SCREENING"},
                "geometry": [
                    {
                        "type": "MultiSurface",
                        "lod": "1",
                        "boundaries": [[[0, 1, 2, 3]]],
                    }
                ],
            }
        },
    }


def test_cityjson_roundtrip_passes_epsg_2966():
    res = validate_cityjson_roundtrip(_sample_cityjson(2966))
    assert res["roundtrip_passed"] is True
    assert res["crs_epsg"] == 2966
    assert res["lods_found"] == ["1"]
    assert res["invalid_vertex_refs"] == 0


def test_cityjson_roundtrip_rejects_bad_crs_and_oob_vertices():
    with pytest.raises(ValueError, match="CRS validation failed"):
        validate_cityjson_roundtrip(_sample_cityjson(4326))
    bad = _sample_cityjson(26916)
    bad["CityObjects"]["bldg_001"]["geometry"][0]["boundaries"] = [[[0, 1, 99]]]
    with pytest.raises(ValueError, match="out-of-range vertex"):
        validate_cityjson_roundtrip(bad)
