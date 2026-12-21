from __future__ import annotations

import pytest

from backend.engineering.federal_hydrology_stats import (
    compute_expected_annual_damage,
    compute_lp3_flood_frequency,
    get_ehydro_bathymetry_reference,
)


def test_lp3_flood_frequency_monotonic_and_flagged():
    peaks = [12000, 15500, 18200, 21000, 14000, 19500, 26000, 13200, 17400, 29500, 16100, 22800]
    res = compute_lp3_flood_frequency(station_label="Sample Ohio Basin Gage", annual_peaks_cfs=peaks)
    assert res["human_authority_final"] is True
    assert res["record_length_n"] == 12
    discharges = [row["discharge"] for row in res["return_level_table"]]
    assert discharges == sorted(discharges)
    assert "SHORT_RECORD_UNDER_20_YEARS_HIGH_RARE_FLOOD_UNCERTAINTY" in res["warnings"]
    assert len(res["audit_sha256"]) == 64


def test_lp3_rejects_short_or_nonpositive_records():
    with pytest.raises(ValueError, match="At least 10"):
        compute_lp3_flood_frequency(station_label="Short", annual_peaks_cfs=[100, 200, 300])
    with pytest.raises(ValueError, match="strictly positive"):
        compute_lp3_flood_frequency(station_label="Zero", annual_peaks_cfs=[0] + [1000] * 10)


def test_ead_trapezoidal_integration_and_benefit():
    without = [
        {"aep": 0.50, "damage_usd": 0.0},
        {"aep": 0.10, "damage_usd": 100_000.0},
        {"aep": 0.01, "damage_usd": 500_000.0},
        {"aep": 0.002, "damage_usd": 1_000_000.0},
    ]
    with_proj = [
        {"aep": 0.50, "damage_usd": 0.0},
        {"aep": 0.10, "damage_usd": 20_000.0},
        {"aep": 0.01, "damage_usd": 150_000.0},
        {"aep": 0.002, "damage_usd": 400_000.0},
    ]
    res = compute_expected_annual_damage(
        study_name="Valley Protection Alternative",
        without_project_curve=without,
        with_project_curve=with_proj,
    )
    assert res["without_project_ead_usd"] == pytest.approx(53_000.0, abs=0.01)
    assert res["with_project_ead_usd"] == pytest.approx(13_850.0, abs=0.01)
    assert res["annual_inundation_reduction_benefit_usd"] == pytest.approx(39_150.0, abs=0.01)


def test_ehydro_reference_metadata():
    ref = get_ehydro_bathymetry_reference()
    assert ref["support_email"] == "eHydroSupport@usace.army.mil"
    assert "3DEP" in ref["terrain_separation_rule"]
    assert len(ref["catalog_sha256"]) == 64
