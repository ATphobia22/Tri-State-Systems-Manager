from __future__ import annotations

from backend.engineering.flood_watch_and_grants import (
    evaluate_flood_watch_thresholds,
    evaluate_mitigation_grant_readiness,
)


def test_flood_watch_classifies_minor_flood_and_normal():
    minor = evaluate_flood_watch_thresholds(
        station_id="USGS-03322250",
        observed_stage_ft=36.5,
        observed_datum="NAVD88",
        observed_at_utc="2026-12-18T20:00:00Z",
        now_utc="2026-12-18T20:30:00Z",
        threshold_datum="NAVD88",
        action_stage_ft=30.0,
        minor_flood_ft=35.0,
        moderate_flood_ft=40.0,
        major_flood_ft=45.0,
    )
    assert minor["status"] == "ACTIVE"
    assert minor["severity"] == "MINOR_FLOOD"
    assert minor["margin_ft"] == 3.5


def test_flood_watch_quarantines_datum_mismatch_and_stale():
    mismatch = evaluate_flood_watch_thresholds(
        station_id="USGS-03322250",
        observed_stage_ft=36.5,
        observed_datum="NGVD29",
        observed_at_utc="2026-12-18T20:00:00Z",
        now_utc="2026-12-18T20:30:00Z",
        threshold_datum="NAVD88",
        minor_flood_ft=35.0,
    )
    assert mismatch["status"] == "DATUM_MISMATCH_QUARANTINED"
    assert mismatch["severity"] == "UNKNOWN"

    stale = evaluate_flood_watch_thresholds(
        station_id="USGS-03322250",
        observed_stage_ft=36.5,
        observed_datum="NAVD88",
        observed_at_utc="2026-12-18T10:00:00Z",
        now_utc="2026-12-18T20:30:00Z",
        threshold_datum="NAVD88",
        max_age_minutes=120,
    )
    assert stale["status"] == "STALE_OBSERVATION"


def test_mitigation_grant_readiness_checklist():
    res = evaluate_mitigation_grant_readiness(
        community_name="Posey County, IN",
        nfip_participating=True,
        has_active_hmp=True,
        has_elevation_certificate=True,
        has_bca_inputs=False,
        has_ehp_screening=False,
        has_local_cost_share_plan=True,
        is_repetitive_loss_property=True,
    )
    assert res["readiness_score_ratio"] == "3/5"
    assert res["programs"]["FMA"]["priority_flag"] is True
    assert res["programs"]["FMA"]["ready_for_subapplication_review"] is False
    assert "benefit_cost_analysis_inputs" in res["programs"]["FMA"]["missing_items"]
    assert res["human_authority_final"] is True
