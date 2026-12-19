from __future__ import annotations

import pytest

from backend.engineering.rpa_certification_report import (
    build_certification_packet,
    compute_rpa_allowance_ft,
)


def test_rpa_allowance_indiana_classes_and_route_cap():
    urban = compute_rpa_allowance_ft("URBAN", 1000.0)
    assert urban["allowable_rpa_ft"] == pytest.approx(0.12, abs=1e-4)
    suburban = compute_rpa_allowance_ft("SUBURBAN", 1000.0)
    assert suburban["allowable_rpa_ft"] == pytest.approx(0.23, abs=1e-4)
    rural = compute_rpa_allowance_ft("RURAL", 2000.0, is_route_survey=True)
    assert rural["route_survey_cap_applied"] is True
    assert rural["allowable_rpa_ft"] == pytest.approx(0.50, abs=1e-4)


def test_certification_packet_passing_and_unsealed():
    pkt = build_certification_packet(
        project_name="Bonebank Road Screening Test",
        county="Posey",
        parcel_id="65-19-08-100-008.001-010",
        crs_epsg=2966,
        vertical_datum="NAVD88",
        geoid_model="GEOID18",
        survey_class="SUBURBAN",
        baseline_distance_ft=500.0,
        measured_rpa_ft=0.14,
        survey_point_count=12,
        survey_import_sha256="abc123",
        ec_check_summary={"tb1_compliant": True},
    )
    assert pkt["human_authority_final"] is True
    assert pkt["sealed_status"] == "UNSEALED_DRAFT_REQUIRES_LICENSED_PLS_PE"
    assert pkt["rpa_assessment"]["rpa_pass"] is True
    assert pkt["input_chain_sha256"]["survey_import_sha256"] == "abc123"
    assert "ec_check_sha256" in pkt["input_chain_sha256"]
    assert pkt["packet_sha256"] in pkt["markdown_report"]
    assert pkt["packet_sha256"] in pkt["typst_source"]


def test_certification_packet_fails_closed_on_bad_datum_and_crs():
    with pytest.raises(ValueError, match="CRS check failed"):
        build_certification_packet(project_name="X", county="Posey", crs_epsg=4326)
    with pytest.raises(ValueError, match="vertical datum"):
        build_certification_packet(project_name="X", county="Posey", vertical_datum="NGVD29")
    with pytest.raises(ValueError, match="geoid"):
        build_certification_packet(project_name="X", county="Posey", geoid_model="GEOID12B")


def test_certification_packet_flags_exceeded_rpa():
    pkt = build_certification_packet(
        project_name="Exceed Test",
        county="Vanderburgh",
        survey_class="URBAN",
        baseline_distance_ft=100.0,
        measured_rpa_ft=0.50,
    )
    assert pkt["rpa_assessment"]["rpa_pass"] is False
    assert pkt["rpa_assessment"]["rpa_status"] == "EXCEEDS_ALLOWABLE_RPA"
