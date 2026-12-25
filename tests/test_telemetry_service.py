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
    }
    text = build_observation_text(row)
    assert "03378500" in text
    assert "GAGE_DATUM" in text
    assert "not a NAVD88 water-surface elevation" in text
