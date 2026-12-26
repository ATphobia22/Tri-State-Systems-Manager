from __future__ import annotations

from datetime import datetime, timezone

import pytest

from services.telemetry_service.main import (
    build_observation_text,
    parse_usgs_payload,
    validate_station_gate,
    validate_vector_id,
)


def test_parse_usgs_latest_continuous_extracts_only_00060_and_00065():
    payload = {
        "features": [
            {"properties": {"monitoring_location_id": "USGS-03378500", "parameter_code": "00065",
                            "value": "12.7", "unit_of_measure": "ft",
                            "time": "2026-12-25T12:00:00Z", "approval_status": "Provisional",
                            "qualifier": "Ice"}},
            {"properties": {"monitoring_location_id": "USGS-03378500", "parameter_code": "00060",
                            "value": "4200", "unit_of_measure": "ft3/s",
                            "time": "2026-12-25T12:00:00Z", "approval_status": "Approved"}},
            {"properties": {"monitoring_location_id": "USGS-03378500", "parameter_code": "00065",
                            "value": "-999", "unit_of_measure": "ft",
                            "time": "2026-12-25T12:00:00Z"}},
            {"properties": {"monitoring_location_id": "USGS-OTHER", "parameter_code": "00065",
                            "value": "99", "unit_of_measure": "ft",
                            "time": "2026-12-25T12:00:00Z"}},
        ]
    }
    rows = parse_usgs_payload(payload, "03378500")
    assert [row["parameter_code"] for row in rows] == ["00060", "00065"]
    assert rows[0]["value"] == 4200.0
    assert rows[1]["value"] == 12.7
    assert rows[1]["qualifiers"] == ["Ice"]
    assert rows[1]["quality_status"] == "PROVISIONAL"
    assert rows[1]["quality_code"] == 2
    assert rows[0]["quality_code"] == 1


def test_parse_usgs_rejects_nonfinite_invalid_time_and_unknown_units():
    payload = {"features": [
        {"properties": {"monitoring_location_id": "USGS-03378500", "parameter_code": "00065",
                        "value": "NaN", "unit_of_measure": "ft", "time": "2026-12-25T12:00:00Z"}},
        {"properties": {"monitoring_location_id": "USGS-03378500", "parameter_code": "00065",
                        "value": "2", "unit_of_measure": "meters", "time": "2026-12-25T12:00:00Z"}},
        {"properties": {"monitoring_location_id": "USGS-03378500", "parameter_code": "00065",
                        "value": "2", "unit_of_measure": "ft", "time": "not-a-time"}},
    ]}
    assert parse_usgs_payload(payload, "03378500") == []


def test_station_datum_gate_requires_sha_verified_navd88_geoid18():
    station = {
        "site_no": "03378500",
        "datum_status": "VERIFIED_NAVD88",
        "usgs_vertical_datum": "NAVD88",
        "verified_navd88_ft": 352.71,
    }
    assert validate_station_gate(station, "a" * 64, "GEOID18")["verified"] is True
    assert validate_station_gate({**station, "datum_status": "NGVD29_CONVERSION_REQUIRED"},
                                 "a" * 64, "GEOID18")["verified"] is False
    assert validate_station_gate(station, "", "GEOID18")["verified"] is False
    assert validate_station_gate(station, "a" * 64, "GEOID12B")["verified"] is False


@pytest.mark.parametrize("value", [0, -1, 2**63, True, 1.5, "1"])
def test_vector_id_rejects_values_outside_positive_postgres_bigint(value):
    with pytest.raises(ValueError):
        validate_vector_id(value)


def test_vector_id_accepts_positive_signed_bigint():
    assert validate_vector_id(1001) == 1001
    assert validate_vector_id(2**63 - 1) == 2**63 - 1


def test_observation_embedding_text_preserves_measurement_semantics():
    row = {
        "site_no": "03378500",
        "parameter_code": "00065",
        "value": 12.7,
        "unit": "ft",
        "observed_at": datetime(2026, 12, 25, tzinfo=timezone.utc),
        "vertical_datum": "GAGE_DATUM",
        "datum_gate_status": "VERIFIED_NAVD88_STATION_REFERENCE",
        "quality_status": "PROVISIONAL",
        "quality_code": 2,
    }
    text = build_observation_text(row)
    assert "03378500" in text
    assert "GAGE_DATUM" in text
    assert "not a NAVD88 water-surface elevation" in text



def test_nwps_categories_are_normalized_without_inventing_missing_levels():
    from services.telemetry_service.main import extract_nwps_flood_categories

    result = extract_nwps_flood_categories({
        "ObservedFloodCategory": "minor",
        "ForecastFloodCategory": "moderate",
        "flood": {
            "stageUnits": "ft",
            "flowUnits": "kcfs",
            "categories": {
                "action": {"stage": 12.0, "flow": 4.0},
                "minor": {"stage": 14.0, "flow": 5.0},
                "moderate": {"stage": 16.0, "flow": 6.0},
                "major": {"stage": 18.0, "flow": 7.0},
            },
        },
    })
    assert result["observed"] == "minor"
    assert result["forecast"] == "moderate"
    assert result["categories"]["major"] == {"stage": 18.0, "flow": 7.0}
    assert result["stage_units"] == "ft"


def test_nwps_missing_or_invalid_categories_remain_unavailable():
    from services.telemetry_service.main import extract_nwps_flood_categories

    assert extract_nwps_flood_categories(None)["categories"] is None
    result = extract_nwps_flood_categories({
        "flood": {"categories": {"major": {"stage": "NaN", "flow": 1}}}
    })
    assert result["categories"] == {"major": {"flow": 1.0}}



def test_checked_in_thirteen_station_snapshot_matches_its_sha256_sidecar():
    from services.telemetry_service.main import load_datum_snapshot, validate_station_gate

    snapshot, digest = load_datum_snapshot()
    assert len(snapshot["stations"]) == 13
    assert len(digest) == 64
    statuses = [
        validate_station_gate(station, digest, snapshot["geoid_model"])["verified"]
        for station in snapshot["stations"]
    ]
    assert any(statuses)
    assert not all(statuses)



def test_text_search_normalizes_query_and_requires_timezone_aware_filters():
    from pydantic import ValidationError
    from services.telemetry_service.main import TextSearchRequest

    with pytest.raises(ValidationError):
        TextSearchRequest(query="stage", since=datetime(2026, 12, 25, 12, 0, 0))
    request = TextSearchRequest(
        query="  stage near floodway  ",
        since=datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc),
        until=datetime(2026, 12, 25, 13, 0, 0, tzinfo=timezone.utc),
        bbox=[-88.0, 37.0, -87.0, 39.0],
        spatial_layer="idnr_floodways",
    )
    assert request.query == "stage near floodway"
    assert request.since.utcoffset().total_seconds() == 0


def test_telemetry_migration_preserves_existing_hypertable_and_gage_height_semantics():
    from pathlib import Path

    migration = (
        Path(__file__).resolve().parents[1]
        / "db"
        / "timescale"
        / "20261225_telemetry_semantic_index.sql"
    ).read_text(encoding="utf-8")
    assert "create_hypertable(" in migration
    assert "migrate_data => TRUE" in migration
    assert "CREATE UNIQUE INDEX IF NOT EXISTS tsm_gage_observation_vector_time_uq" in migration
    assert "ADD COLUMN IF NOT EXISTS quality_code INTEGER" in migration
    assert "quality_code IN (0,1,2,3)" in migration
    assert "quality_code," in migration
    assert "CREATE TABLE IF NOT EXISTS public.tsm_telemetry_vector_outbox" in migration
    assert "calibration_sample_sha256 CHAR(64)" in migration
    assert "embedding_config_sha256 CHAR(64)" in migration
    assert "calibration_state TEXT NOT NULL DEFAULT 'uncalibrated'" in migration
    assert "NULL::DOUBLE PRECISION AS water_surface_elevation_navd88_ft" in migration
    assert "CASE WHEN parameter_code = '00065' THEN value_ft END AS gage_height_ft" in migration



def test_calibration_request_enforces_representative_sample_bounds():
    from pydantic import ValidationError
    from services.telemetry_service.main import CalibrationRequest

    assert CalibrationRequest(sample_size=1024).sample_size == 1024
    assert CalibrationRequest(sample_size=2048).sample_size == 2048
    with pytest.raises(ValidationError):
        CalibrationRequest(sample_size=512)
    with pytest.raises(ValidationError):
        CalibrationRequest(sample_size=4096)



def test_parse_usgs_rejects_unknown_or_missing_approval_status():
    base = {
        "monitoring_location_id": "USGS-03378500",
        "parameter_code": "00065",
        "value": "12.7",
        "unit_of_measure": "ft",
        "time": "2026-12-25T12:00:00Z",
    }
    payload = {"features": [
        {"properties": {**base, "approval_status": "estimated"}},
        {"properties": base},
    ]}
    assert parse_usgs_payload(payload, "03378500") == []



def test_discharge_embedding_text_does_not_invent_a_vertical_datum():
    row = {
        "site_no": "03378500",
        "parameter_code": "00060",
        "value": 4200.0,
        "unit": "ft3/s",
        "observed_at": datetime(2026, 12, 25, tzinfo=timezone.utc),
        "vertical_datum": None,
        "datum_gate_status": "VERIFIED_NAVD88_STATION_REFERENCE",
        "quality_status": "APPROVED",
        "quality_code": 1,
    }
    text = build_observation_text(row)
    assert "vertical reference NOT_APPLICABLE" in text
    assert "no vertical datum applies" in text
    assert "vertical reference GAGE_DATUM" not in text
