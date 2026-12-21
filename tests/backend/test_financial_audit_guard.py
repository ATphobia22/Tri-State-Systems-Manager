from __future__ import annotations

import pytest

from backend.engineering.financial_audit_guard import (
    build_financial_evidence_envelope,
    evaluate_bcr_sensitivity,
    evaluate_cost_escalation,
    evaluate_funding_and_deadline_integrity,
    evaluate_rate_benchmark_sanity,
    evaluate_sffas42_deferred_maintenance,
)


def test_bcr_sensitivity_flags_discount_rate_flip_and_offsets():
    res = evaluate_bcr_sensitivity(
        project_name="Sample Lock Replacement",
        annual_benefits_usd=100.0,
        annual_costs_usd=10.0,
        upfront_cost_usd=1200.0,
        analysis_horizon_years=50,
        includes_stable_or_declining_scenario=False,
        uses_assumed_one_to_one_mitigation_offset=True,
        agency_claimed_bcr=2.6,
    )
    assert res["human_authority_final"] is True
    assert "MISSING_STABLE_OR_DECLINING_SCENARIO" in res["review_flags"]
    assert "ASSUMED_ONE_TO_ONE_MITIGATION_OFFSET" in res["review_flags"]
    assert "NEAR_OMB_2_5_LOCK_HURDLE" in res["review_flags"]
    assert len(res["discount_rate_schedule"]) == 4
    assert len(res["audit_sha256"]) == 64


def test_cost_escalation_flags_olmsted_style_overrun():
    res = evaluate_cost_escalation(
        project_name="Olmsted Reference Case",
        original_authorized_cost_usd=775_000_000.0,
        current_estimated_cost_usd=2_918_000_000.0,
        original_completion_year=1998,
        current_completion_year=2018,
        incremental_funding_penalty_usd=229_000_000.0,
        foregone_interest_usd=400_000_000.0,
        excluded_liabilities=["Unfunded enabling bridge"],
    )
    assert res["cost_multiplier"] > 3.7
    assert "AUTHORIZATION_CAP_EXCEEDED" in res["review_flags"]
    assert "SCHEDULE_SLIP_DETECTED" in res["review_flags"]
    assert "EXCLUDED_OR_UNPRICED_LIABILITIES" in res["review_flags"]


def test_sffas42_flags_portfolio_lump_sum():
    res = evaluate_sffas42_deferred_maintenance(
        entity_name="USACE Civil Works Portfolio",
        fiscal_year=2017,
        beginning_balance_usd=None,
        ending_balance_usd=2_000_000_000.0,
        asset_level_disaggregated=False,
        documents_fix_as_fail_backlog=False,
        reported_portfolio_total_only=True,
    )
    assert res["sffas42_screening_pass"] is False
    assert "PORTFOLIO_LUMP_SUM_WITHOUT_ASSET_BREAKDOWN" in res["review_flags"]
    assert "MISSING_SFFAS42_BEGINNING_OR_ENDING_BALANCE" in res["review_flags"]


def test_rate_benchmark_sanity_flags_divergence():
    res = evaluate_rate_benchmark_sanity(
        commodity_or_line_item="Rail Coal Rate",
        agency_assumed_rate=30.0,
        independent_benchmark_rate=20.0,
        benchmark_source="DOE published regional rail coal rate",
        alternative_modes_evaluated=False,
    )
    assert res["variance_pct"] == pytest.approx(50.0, abs=0.01)
    assert "RATE_DIVERGENCE_EXCEEDS_THRESHOLD" in res["review_flags"]
    assert "ALTERNATIVE_MODES_OMITTED" in res["review_flags"]


def test_evidence_envelope_and_conflict_pairing():
    env = build_financial_evidence_envelope(
        claim_id="CLM-001",
        claim_summary="Reported tonnage projection",
        source_url="https://www.gao.gov/assets/gao-19-20.pdf",
        source_sha256="deadbeef",
        retrieved_at_utc="2026-12-21T18:00:00Z",
        access_status="OBSERVED",
        conflicting_audit_sources=["GAO-17-147"],
    )
    assert env["has_conflicting_audit"] is True
    assert len(env["envelope_sha256"]) == 64
    with pytest.raises(ValueError, match="Unsupported access_status"):
        build_financial_evidence_envelope(
            claim_id="X",
            claim_summary="Y",
            source_url="https://example.gov",
            source_sha256="0",
            retrieved_at_utc="2026-12-21T18:00:00Z",
            access_status="INVALID",
        )


def test_funding_and_deadline_integrity_gate():
    res = evaluate_funding_and_deadline_integrity(
        program_or_contract_name="Multi-year Lock Contract",
        labeled_status="OPEN",
        deadline_date_iso="2026-06-01",
        reference_date_iso="2026-12-21",
        funding_classification="ILLUSTRATIVE_DRAFT",
        contract_obligation_usd=350_000_000.0,
        available_appropriation_usd=214_000_000.0,
    )
    assert "DEADLINE_DRIFT_OPEN_PAST_CLOSE" in res["review_flags"]
    assert "ANTIDEFICIENCY_ACT_EXPOSURE" in res["review_flags"]
    assert "DRAFT_NOT_COMMITTED_APPROPRIATION" in res["review_flags"]
    assert res["unfunded_gap_usd"] == 136_000_000.0
