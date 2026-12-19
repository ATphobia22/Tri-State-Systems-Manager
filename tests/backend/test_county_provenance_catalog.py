from __future__ import annotations

import pytest

from backend.geodesy.county_provenance_catalog import get_county_provenance_catalog


def test_catalog_contains_all_eight_tristate_counties():
    cat = get_county_provenance_catalog()
    assert cat["county_count"] == 8
    names = {c["county"] for c in cat["counties"]}
    assert names == {"Posey", "Vanderburgh", "Warrick", "Gibson", "Henderson", "Union", "Gallatin", "White"}
    posey = next(c for c in cat["counties"] if c["county"] == "Posey")
    assert posey["building_total_reported"] == 23082
    assert posey["building_height_linked"] == 22815
    assert posey["building_height_remaining"] == 267
    assert len(cat["catalog_sha256"]) == 64


def test_catalog_state_filter_and_rejection():
    ky = get_county_provenance_catalog("KY")
    assert ky["county_count"] == 2
    assert all(c["state"] == "KY" for c in ky["counties"])
    with pytest.raises(ValueError, match="Unsupported state_filter"):
        get_county_provenance_catalog("OH")
