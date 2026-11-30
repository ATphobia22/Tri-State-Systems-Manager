from __future__ import annotations

from geodetic_etl.metadata_gate import is_geodetically_runnable, validate_ept_document
from geodetic_etl.generate_pdal_county_pipeline import pipeline_ground


VALID_PROJECT = {
    "source_metadata_verified": True,
    "source_horizontal_epsg": 3857,
    "source_vertical_epsg": 5703,
    "source_vertical_datum": "NAVD88",
    "source_geoid_model": "GEOID18",
    "source_metadata_sha256": "a" * 64,
    "ept_json_sha256": "b" * 64,
    "vertical_transform_verified": True,
    "vertical_transform_operation": "NATIVE_GEOID18_VERIFIED",
    "vertical_grid_sha256": "d" * 64,
    "vertical_reference_evidence_sha256": "c" * 64,
}


def valid_ept_document() -> dict[str, object]:
    return {
        "srs": {
            "authority": "EPSG",
            "horizontal": 3857,
            "vertical": 5703,
        },
        "bounds": [-9791000.0, 4562000.0, -9779000.0, 4577000.0],
    }


def test_complete_verified_ept_reference_is_eligible_for_processing() -> None:
    assert is_geodetically_runnable(VALID_PROJECT)
    valid, errors = validate_ept_document(valid_ept_document(), VALID_PROJECT)
    assert valid
    assert errors == ()


def test_missing_metadata_never_becomes_runnable() -> None:
    assert not is_geodetically_runnable({})
    valid, errors = validate_ept_document(valid_ept_document(), {})
    assert not valid
    assert "SOURCE_METADATA_NOT_VERIFIED" in errors
    assert "VERTICAL_REFERENCE_NOT_VERIFIED" in errors


def test_wrong_horizontal_or_vertical_epsg_is_rejected() -> None:
    for field, value in (
        ("source_horizontal_epsg", 26916),
        ("source_vertical_epsg", 5702),
    ):
        project = {**VALID_PROJECT, field: value}
        assert not is_geodetically_runnable(project)
    document = valid_ept_document()
    document["srs"]["horizontal"] = 26916
    valid, errors = validate_ept_document(document, VALID_PROJECT)
    assert not valid
    assert "EPT_HORIZONTAL_CRS_MISMATCH" in errors


def test_wrong_datum_or_geoid_model_is_rejected() -> None:
    for field, value in (
        ("source_vertical_datum", "ELLIPSOIDAL"),
        ("source_geoid_model", "GEOID12B"),
    ):
        assert not is_geodetically_runnable({**VALID_PROJECT, field: value})


def test_missing_or_malformed_evidence_hashes_are_rejected() -> None:
    for field in (
        "source_metadata_sha256",
        "ept_json_sha256",
        "vertical_grid_sha256",
        "vertical_reference_evidence_sha256",
    ):
        assert not is_geodetically_runnable({**VALID_PROJECT, field: "not-a-sha256"})
        assert not is_geodetically_runnable({key: value for key, value in VALID_PROJECT.items() if key != field})


def test_ept_document_without_explicit_vertical_srs_is_rejected() -> None:
    document = valid_ept_document()
    del document["srs"]["vertical"]
    valid, errors = validate_ept_document(document, VALID_PROJECT)
    assert not valid
    assert "EPT_VERTICAL_CRS_MISSING" in errors


def test_unverified_vertical_transform_is_rejected() -> None:
    project = {**VALID_PROJECT, "vertical_transform_verified": False}
    assert not is_geodetically_runnable(project)
    valid, errors = validate_ept_document(valid_ept_document(), project)
    assert not valid
    assert "VERTICAL_REFERENCE_NOT_VERIFIED" in errors

def test_pdal_generator_requires_verified_source_and_compound_crs() -> None:
    county = {
        "fips": "18129",
        "name": "Posey",
        "state": "IN",
        "bbox_3857": [-9791000.0, 4562000.0, -9779000.0, 4577000.0],
    }
    first = {**VALID_PROJECT, "name": "Posey_Source_A"}
    second = {**VALID_PROJECT, "name": "Posey_Source_B"}
    pipeline = pipeline_ground(county, [first, second])["pipeline"]
    readers = [stage for stage in pipeline if stage["type"] == "readers.ept"]
    merge = next(stage for stage in pipeline if stage["type"] == "filters.merge")
    reprojection = next(stage for stage in pipeline if stage["type"] == "filters.reprojection")
    assert len(readers) == 2
    assert merge["inputs"] == ["ept_source_0", "ept_source_1"]
    assert reprojection["in_srs"] == "EPSG:3857+5703"
    assert reprojection["out_srs"] == "EPSG:26916+5703"


def test_pdal_generator_rejects_unverified_source() -> None:
    county = {
        "fips": "18129",
        "name": "Posey",
        "state": "IN",
        "bbox_3857": [-9791000.0, 4562000.0, -9779000.0, 4577000.0],
    }
    try:
        pipeline_ground(county, [{"name": "Posey_Unverified"}])
    except ValueError as exc:
        assert "lacks verified CRS/datum evidence" in str(exc)
    else:
        raise AssertionError("unverified EPT source was accepted")

def test_unrecognized_vertical_operation_is_rejected() -> None:
    project = {**VALID_PROJECT, "vertical_transform_operation": "ASSUMED"}
    assert not is_geodetically_runnable(project)
