"""Financial document integrity & anti-manipulation auditing engine.

Implements six evidence-first checks derived from federal oversight findings
(GAO-19-20, GAO-17-147, CBO Pub. 60803, SFFAS 42, Antideficiency Act Pub. L. 97-258)
and TSM / Tri-State-Grant-Matrix / TMRDS / G1P provenance practices:

1. Multi-rate BCR & assumption stress-testing (prevents single-rate cherry-picking).
2. Cost-escalation, schedule-slip & excluded-liability tracker.
3. SFFAS 42 deferred maintenance asset-level balance validation.
4. Independent benchmark rate & alternative-mode sanity check.
5. Immutable SHA-256 evidence envelope with conflicting-audit pairing.
6. Funding-reality, Antideficiency Act & deadline-drift integrity gate.

Fail-closed guarantees:
- Never fabricates agency determinations, grant awards, or certified audit opinions.
- Always sets ``human_authority_final: True`` and deterministic SHA-256 digests.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

DEFAULT_DISCOUNT_RATES = (0.0275, 0.03, 0.04, 0.07)


def _sha256_canonical(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _pv_uniform_annuity(annual_value: float, rate: float, years: int) -> float:
    if years <= 0:
        raise ValueError("years must be positive.")
    if rate < 0.0:
        raise ValueError("discount rate must be non-negative.")
    if rate == 0.0:
        return annual_value * years
    return annual_value * ((1.0 - (1.0 + rate) ** (-years)) / rate)


def evaluate_bcr_sensitivity(
    *,
    project_name: str,
    annual_benefits_usd: float,
    annual_costs_usd: float,
    analysis_horizon_years: int = 50,
    discount_rates: list[float] | None = None,
    upfront_cost_usd: float = 0.0,
    includes_stable_or_declining_scenario: bool = False,
    uses_assumed_one_to_one_mitigation_offset: bool = False,
    agency_claimed_bcr: float | None = None,
) -> dict[str, Any]:
    """Recompute BCR across multiple discount rates and flag assumption risks."""
    if not project_name.strip():
        raise ValueError("project_name is required.")
    if annual_benefits_usd < 0.0 or annual_costs_usd < 0.0 or upfront_cost_usd < 0.0:
        raise ValueError("Monetary values must be non-negative.")
    if analysis_horizon_years <= 0:
        raise ValueError("analysis_horizon_years must be positive.")

    rates = list(discount_rates) if discount_rates else list(DEFAULT_DISCOUNT_RATES)
    if not rates:
        raise ValueError("discount_rates cannot be empty.")

    schedule: list[dict[str, Any]] = []
    for r in rates:
        pv_ben = _pv_uniform_annuity(annual_benefits_usd, r, analysis_horizon_years)
        pv_cost = upfront_cost_usd + _pv_uniform_annuity(annual_costs_usd, r, analysis_horizon_years)
        bcr = (pv_ben / pv_cost) if pv_cost > 0.0 else None
        schedule.append(
            {
                "discount_rate": r,
                "pv_benefits_usd": round(pv_ben, 2),
                "pv_costs_usd": round(pv_cost, 2),
                "computed_bcr": round(bcr, 3) if bcr is not None else None,
                "clears_1_0": (bcr >= 1.0) if bcr is not None else None,
                "clears_0_75_dac": (bcr >= 0.75) if bcr is not None else None,
                "clears_2_5_omb_lock_hurdle": (bcr >= 2.5) if bcr is not None else None,
            }
        )

    flags: list[str] = []
    if not includes_stable_or_declining_scenario:
        flags.append("MISSING_STABLE_OR_DECLINING_SCENARIO")
    if uses_assumed_one_to_one_mitigation_offset:
        flags.append("ASSUMED_ONE_TO_ONE_MITIGATION_OFFSET")
    bcrs = [row["computed_bcr"] for row in schedule if row["computed_bcr"] is not None]
    if bcrs and min(bcrs) < 1.0 <= max(bcrs):
        flags.append("DISCOUNT_RATE_SENSITIVE_CROSSES_UNITY")
    if agency_claimed_bcr is not None and bcrs:
        if agency_claimed_bcr > max(bcrs) + 0.15:
            flags.append("CLAIMED_BCR_EXCEEDS_MAX_RECOMPUTED")
        if 2.4 <= agency_claimed_bcr <= 2.9:
            flags.append("NEAR_OMB_2_5_LOCK_HURDLE")

    payload = {
        "schema_version": "1.0.0",
        "evidence_class": "DERIVED_FINANCIAL_AUDIT_SCREENING",
        "human_authority_final": True,
        "project_name": project_name.strip(),
        "analysis_horizon_years": analysis_horizon_years,
        "agency_claimed_bcr": agency_claimed_bcr,
        "discount_rate_schedule": schedule,
        "review_flags": flags,
        "authority_references": [
            "CBO Pub. 60803 (Sep 2024)",
            "WRDA 1974 (Pub. L. 93-251)",
            "OMB Waterway Lock 2.5x BCR Hurdle",
        ],
    }
    return {**payload, "audit_sha256": _sha256_canonical(payload)}


def evaluate_cost_escalation(
    *,
    project_name: str,
    original_authorized_cost_usd: float,
    current_estimated_cost_usd: float,
    original_completion_year: int,
    current_completion_year: int,
    incremental_funding_penalty_usd: float = 0.0,
    foregone_interest_usd: float = 0.0,
    excluded_liabilities: list[str] | None = None,
    cap_multiplier: float = 1.20,
) -> dict[str, Any]:
    """Track cost growth, schedule slip, and unpriced/excluded liabilities."""
    if not project_name.strip():
        raise ValueError("project_name is required.")
    if original_authorized_cost_usd <= 0.0:
        raise ValueError("original_authorized_cost_usd must be positive.")
    if current_estimated_cost_usd < 0.0 or incremental_funding_penalty_usd < 0.0 or foregone_interest_usd < 0.0:
        raise ValueError("Cost fields must be non-negative.")

    growth_usd = current_estimated_cost_usd - original_authorized_cost_usd
    growth_pct = (growth_usd / original_authorized_cost_usd) * 100.0
    ratio = current_estimated_cost_usd / original_authorized_cost_usd
    slip_years = current_completion_year - original_completion_year
    adjusted_total = current_estimated_cost_usd + incremental_funding_penalty_usd + foregone_interest_usd
    excl = [item.strip() for item in (excluded_liabilities or []) if item.strip()]

    flags: list[str] = []
    if ratio > cap_multiplier:
        flags.append("AUTHORIZATION_CAP_EXCEEDED")
    if slip_years > 0:
        flags.append("SCHEDULE_SLIP_DETECTED")
    if incremental_funding_penalty_usd > 0.0:
        flags.append("INCREMENTAL_FUNDING_PENALTY_PRESENT")
    if foregone_interest_usd > 0.0:
        flags.append("FOREGONE_INTEREST_COST_PRESENT")
    if excl:
        flags.append("EXCLUDED_OR_UNPRICED_LIABILITIES")

    payload = {
        "schema_version": "1.0.0",
        "evidence_class": "DERIVED_FINANCIAL_AUDIT_SCREENING",
        "human_authority_final": True,
        "project_name": project_name.strip(),
        "original_authorized_cost_usd": round(original_authorized_cost_usd, 2),
        "current_estimated_cost_usd": round(current_estimated_cost_usd, 2),
        "cost_growth_usd": round(growth_usd, 2),
        "cost_growth_pct": round(growth_pct, 2),
        "cost_multiplier": round(ratio, 3),
        "schedule_slip_years": slip_years,
        "incremental_funding_penalty_usd": round(incremental_funding_penalty_usd, 2),
        "foregone_interest_usd": round(foregone_interest_usd, 2),
        "total_adjusted_exposure_usd": round(adjusted_total, 2),
        "excluded_liabilities": excl,
        "cap_multiplier_threshold": cap_multiplier,
        "review_flags": flags,
        "authority_references": ["GAO-17-147 (Olmsted)", "GAO-19-20 (Inland Waterways)"],
    }
    return {**payload, "audit_sha256": _sha256_canonical(payload)}


def evaluate_sffas42_deferred_maintenance(
    *,
    entity_name: str,
    fiscal_year: int,
    beginning_balance_usd: float | None,
    ending_balance_usd: float | None,
    asset_level_disaggregated: bool,
    documents_fix_as_fail_backlog: bool,
    reported_portfolio_total_only: bool = False,
) -> dict[str, Any]:
    """Validate deferred maintenance reporting against SFFAS 42 & GAO-19-20."""
    if not entity_name.strip():
        raise ValueError("entity_name is required.")
    flags: list[str] = []
    if beginning_balance_usd is None or ending_balance_usd is None:
        flags.append("MISSING_SFFAS42_BEGINNING_OR_ENDING_BALANCE")
    if reported_portfolio_total_only or not asset_level_disaggregated:
        flags.append("PORTFOLIO_LUMP_SUM_WITHOUT_ASSET_BREAKDOWN")
    if not documents_fix_as_fail_backlog:
        flags.append("FIX_AS_FAIL_BACKLOG_UNDOCUMENTED")

    delta_usd = (
        round(ending_balance_usd - beginning_balance_usd, 2)
        if beginning_balance_usd is not None and ending_balance_usd is not None
        else None
    )
    payload = {
        "schema_version": "1.0.0",
        "evidence_class": "DERIVED_FINANCIAL_AUDIT_SCREENING",
        "human_authority_final": True,
        "entity_name": entity_name.strip(),
        "fiscal_year": fiscal_year,
        "beginning_balance_usd": beginning_balance_usd,
        "ending_balance_usd": ending_balance_usd,
        "net_change_usd": delta_usd,
        "asset_level_disaggregated": asset_level_disaggregated,
        "documents_fix_as_fail_backlog": documents_fix_as_fail_backlog,
        "sffas42_screening_pass": len(flags) == 0,
        "review_flags": flags,
        "authority_references": ["SFFAS 42", "GAO-14-704G", "GAO-19-20"],
    }
    return {**payload, "audit_sha256": _sha256_canonical(payload)}


def evaluate_rate_benchmark_sanity(
    *,
    commodity_or_line_item: str,
    agency_assumed_rate: float,
    independent_benchmark_rate: float,
    benchmark_source: str,
    unit_label: str = "USD/ton",
    divergence_threshold_pct: float = 15.0,
    alternative_modes_evaluated: bool = True,
) -> dict[str, Any]:
    """Compare agency-assumed unit/transport rate against an independent public benchmark."""
    if not commodity_or_line_item.strip():
        raise ValueError("commodity_or_line_item is required.")
    if independent_benchmark_rate <= 0.0:
        raise ValueError("independent_benchmark_rate must be positive.")
    if agency_assumed_rate < 0.0:
        raise ValueError("agency_assumed_rate must be non-negative.")

    diff_usd = agency_assumed_rate - independent_benchmark_rate
    diff_pct = (diff_usd / independent_benchmark_rate) * 100.0
    flags: list[str] = []
    if abs(diff_pct) > divergence_threshold_pct:
        flags.append("RATE_DIVERGENCE_EXCEEDS_THRESHOLD")
    if not alternative_modes_evaluated:
        flags.append("ALTERNATIVE_MODES_OMITTED")

    payload = {
        "schema_version": "1.0.0",
        "evidence_class": "DERIVED_FINANCIAL_AUDIT_SCREENING",
        "human_authority_final": True,
        "commodity_or_line_item": commodity_or_line_item.strip(),
        "unit_label": unit_label.strip(),
        "agency_assumed_rate": round(agency_assumed_rate, 4),
        "independent_benchmark_rate": round(independent_benchmark_rate, 4),
        "benchmark_source": benchmark_source.strip(),
        "variance_amount": round(diff_usd, 4),
        "variance_pct": round(diff_pct, 2),
        "divergence_threshold_pct": divergence_threshold_pct,
        "alternative_modes_evaluated": alternative_modes_evaluated,
        "review_flags": flags,
    }
    return {**payload, "audit_sha256": _sha256_canonical(payload)}


def build_financial_evidence_envelope(
    *,
    claim_id: str,
    claim_summary: str,
    source_url: str,
    source_sha256: str,
    retrieved_at_utc: str,
    access_status: str = "OBSERVED",
    conflicting_audit_sources: list[str] | None = None,
) -> dict[str, Any]:
    """Bind a financial claim to an immutable source receipt and optional oversight conflicts."""
    if not claim_id.strip() or not claim_summary.strip():
        raise ValueError("claim_id and claim_summary are required.")
    allowed_status = {"OBSERVED", "STALE", "HTTP_403_ACCESS_LIMITED", "SOURCE_UNAVAILABLE", "COMPUTED_UNCERTIFIED"}
    st = access_status.strip().upper()
    if st not in allowed_status:
        raise ValueError(f"Unsupported access_status '{access_status}'. Expected one of {sorted(allowed_status)}.")

    conflicts = [c.strip() for c in (conflicting_audit_sources or []) if c.strip()]
    payload = {
        "schema_version": "1.0.0",
        "evidence_class": "OBSERVED_SOURCE_ENVELOPE" if st == "OBSERVED" else "UNVERIFIED_OR_LIMITED",
        "human_authority_final": True,
        "claim_id": claim_id.strip(),
        "claim_summary": claim_summary.strip(),
        "source_url": source_url.strip(),
        "source_sha256": source_sha256.strip(),
        "retrieved_at_utc": retrieved_at_utc.strip(),
        "access_status": st,
        "conflicting_audit_sources": conflicts,
        "has_conflicting_audit": len(conflicts) > 0,
    }
    return {**payload, "envelope_sha256": _sha256_canonical(payload)}


def evaluate_funding_and_deadline_integrity(
    *,
    program_or_contract_name: str,
    labeled_status: str,
    deadline_date_iso: str | None = None,
    reference_date_iso: str | None = None,
    funding_classification: str = "ILLUSTRATIVE_DRAFT",
    contract_obligation_usd: float = 0.0,
    available_appropriation_usd: float = 0.0,
) -> dict[str, Any]:
    """Check deadline drift, draft-vs-committed labels, and Antideficiency Act exposure."""
    if not program_or_contract_name.strip():
        raise ValueError("program_or_contract_name is required.")
    if contract_obligation_usd < 0.0 or available_appropriation_usd < 0.0:
        raise ValueError("Dollar amounts must be non-negative.")

    allowed_cls = {"ILLUSTRATIVE_DRAFT", "PLANNING_ESTIMATE", "COMMITTED_APPROPRIATION", "SIGNED_AGENCY_RECEIPT"}
    fcls = funding_classification.strip().upper()
    if fcls not in allowed_cls:
        raise ValueError(f"Unsupported funding_classification '{funding_classification}'.")

    ref_date = (
        datetime.fromisoformat(reference_date_iso).date()
        if reference_date_iso
        else datetime.now(timezone.utc).date()
    )
    deadline_passed = False
    if deadline_date_iso:
        dl_date = datetime.fromisoformat(deadline_date_iso).date()
        deadline_passed = ref_date > dl_date

    flags: list[str] = []
    if labeled_status.strip().upper() == "OPEN" and deadline_passed:
        flags.append("DEADLINE_DRIFT_OPEN_PAST_CLOSE")
    if contract_obligation_usd > available_appropriation_usd:
        flags.append("ANTIDEFICIENCY_ACT_EXPOSURE")
    if fcls in {"ILLUSTRATIVE_DRAFT", "PLANNING_ESTIMATE"} and contract_obligation_usd > 0.0:
        flags.append("DRAFT_NOT_COMMITTED_APPROPRIATION")

    payload = {
        "schema_version": "1.0.0",
        "evidence_class": "DERIVED_FINANCIAL_AUDIT_SCREENING",
        "human_authority_final": True,
        "program_or_contract_name": program_or_contract_name.strip(),
        "labeled_status": labeled_status.strip().upper(),
        "deadline_date_iso": deadline_date_iso,
        "reference_date_iso": ref_date.isoformat(),
        "deadline_passed": deadline_passed,
        "funding_classification": fcls,
        "contract_obligation_usd": round(contract_obligation_usd, 2),
        "available_appropriation_usd": round(available_appropriation_usd, 2),
        "unfunded_gap_usd": round(max(0.0, contract_obligation_usd - available_appropriation_usd), 2),
        "review_flags": flags,
        "authority_references": ["Antideficiency Act (Pub. L. 97-258)"],
    }
    return {**payload, "audit_sha256": _sha256_canonical(payload)}
