from __future__ import annotations

from urllib.error import URLError

from geodetic_etl import il_ilhmp_client, ky_from_above_client


def test_ilhmp_http_200_does_not_unlock_processing(monkeypatch) -> None:
    monkeypatch.setattr(ilhmp_client, "probe_ept", lambda url, timeout=15.0: 200)
    manifest = il_ilhmp_client.build_manifest()
    assert manifest["canonical_engineering_crs"] == "EPSG:2966"
    assert manifest["vertical_datum"] == "UNKNOWN"
    assert manifest["geoid_model"] == "UNKNOWN"
    assert manifest["processing_allowed"] is False
    assert manifest["certification_status"] == "QUARANTINED"
    for items in manifest["counties"].values():
        for item in items:
            if "ept" in item:
                assert item["last_observed_http_status"] == 200
                assert item["source_metadata_verified"] is False
                assert item["vertical_reference_verified"] is False
                assert item["processing_allowed"] is False


def test_ky_stac_success_does_not_unlock_processing(monkeypatch) -> None:
    monkeypatch.setattr(
        ky_from_above_client,
        "stac_search",
        lambda bbox, collections=None, limit=50: {
            "features": [{"id": "survey-tile-001"}],
            "numberMatched": 1,
        },
    )
    report = ky_from_above_client.probe_stac("21225")
    assert report["endpoint_available"] is True
    assert report["native_crs"] == "EPSG:3089"
    assert report["canonical_engineering_crs"] == "EPSG:2966"
    assert report["source_metadata_verified"] is False
    assert report["vertical_reference_verified"] is False
    assert report["processing_allowed"] is False
    assert report["certification_status"] == "QUARANTINED"


def test_ky_s3_inventory_error_is_reported_without_fabricated_keys(monkeypatch) -> None:
    monkeypatch.setattr(
        ky_from_above_client,
        "stac_search",
        lambda bbox, collections=None, limit=50: {"features": [], "numberMatched": 0},
    )

    def fail_s3(prefix: str, max_keys: int = 100) -> list[str]:
        raise URLError("offline")

    monkeypatch.setattr(ky_from_above_client, "list_s3_prefix", fail_s3)
    manifest = ky_from_above_client.build_manifest()
    assert manifest["s3_inventory_status"].startswith("UNAVAILABLE:")
    assert manifest["s3_dem_sample_keys"] == []
    assert manifest["processing_allowed"] is False
    assert all(county["endpoint_available"] for county in manifest["counties"])
