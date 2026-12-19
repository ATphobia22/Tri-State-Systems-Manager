"""Flood-watch threshold alert evaluator and FEMA FMA/HMGP/BRIC grant readiness checker.

Fail-closed guarantees:
- Quarantines stage comparisons when observation datum != threshold datum.
- Flags stale observations exceeding ``max_age_minutes``.
- Never fabricates FEMA grant awards, dollar quotes, or eligibility approvals.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any


def _sha256(obj: Any) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def evaluate_flood_watch_thresholds(
    *,
    station_id: str,
    observed_stage_ft: float,
    observed_datum: str,
    observed_at_utc: str,
    threshold_datum: str = "NAVD88",
    action_stage_ft: float | None = None,
    minor_flood_ft: float | None = None,
    moderate_flood_ft: float | None = None,
    major_flood_ft: float | None = None,
    max_age_minutes: int = 120,
    now_utc: str | None = None,
) -> dict[str, Any]:
    """Classify live/observed USGS or NWS gauge stage against flood thresholds."""
    if not station_id.strip():
        raise ValueError("station_id is required.")
    obs_dt = datetime.fromisoformat(observed_at_utc.replace("Z", "+00:00"))
    if obs_dt.tzinfo is None:
        obs_dt = obs_dt.replace(tzinfo=timezone.utc)
    ref_dt = (
        datetime.fromisoformat(now_utc.replace("Z", "+00:00"))
        if now_utc
        else datetime.now(timezone.utc)
    )
    if ref_dt.tzinfo is None:
        ref_dt = ref_dt.replace(tzinfo=timezone.utc)

    age_min = max(0.0, (ref_dt - obs_dt).total_seconds() / 60.0)
    obs_d = observed_datum.strip().upper()
    thr_d = threshold_datum.strip().upper()

    if obs_d != thr_d:
        status = "DATUM_MISMATCH_QUARANTINED"
        severity = "UNKNOWN"
        margin_to_next_ft = None
    elif age_min > max_age_minutes:
        status = "STALE_OBSERVATION"
        severity = "UNKNOWN"
        margin_to_next_ft = None
    else:
        status = "ACTIVE"
        if major_flood_ft is not None and observed_stage_ft >= major_flood_ft:
            severity = "MAJOR_FLOOD"
            margin_to_next_ft = round(observed_stage_ft - major_flood_ft, 2)
        elif moderate_flood_ft is not None and observed_stage_ft >= moderate_flood_ft:
            severity = "MODERATE_FLOOD"
            margin_to_next_ft = (
                round(major_flood_ft - observed_stage_ft, 2) if major_flood_ft is not None else None
            )
        elif minor_flood_ft is not None and observed_stage_ft >= minor_flood_ft:
            severity = "MINOR_FLOOD"
            margin_to_next_ft = (
                round(moderate_flood_ft - observed_stage_ft, 2) if moderate_flood_ft is not None else None
            )
        elif action_stage_ft is not None and observed_stage_ft >= action_stage_ft:
            severity = "ACTION"
            margin_to_next_ft = (
                round(minor_flood_ft - observed_stage_ft, 2) if minor_flood_ft is not None else None
            )
        else:
            severity = "NORMAL"
            margin_to_next_ft = (
                round(action_stage_ft - observed_stage_ft, 2) if action_stage_ft is not None else None
            )

    result = {
        "schema_version": "1.0.0",
        "evidence_class": "DERIVED_ENGINEERING_SCREENING",
        "human_authority_final": True,
        "station_id": station_id.strip(),
        "observed_stage_ft": observed_stage_ft,
        "observed_datum": obs_d,
        "threshold_datum": thr_d,
        "observation_age_minutes": round(age_min, 1),
        "max_age_minutes": max_age_minutes,
        "status": status,
        "severity": severity,
        "margin_ft": margin_to_next_ft,
        "thresholds_ft": {
            "action": action_stage_ft,
            "minor": minor_flood_ft,
            "moderate": moderate_flood_ft,
            "major": major_flood_ft,
        },
    }
    return {**result, "evaluation_sha256": _sha256(result)}


def evaluate_mitigation_grant_readiness(
    *,
    community_name: str,
    nfip_participating: bool,
    has_active_hmp: bool,
    has_elevation_certificate: bool,
    has_bca_inputs: bool,
    has_ehp_screening: bool,
    has_local_cost_share_plan: bool,
    is_repetitive_loss_property: bool = False,
    is_severe_repetitive_loss: bool = False,
) -> dict[str, Any]:
    """Readiness checklist across FEMA FMA, HMGP, and BRIC (zero fabricated dollar awards)."""
    if not community_name.strip():
        raise ValueError("community_name is required.")

    common_checks = {
        "nfip_participating": nfip_participating,
        "active_hazard_mitigation_plan": has_active_hmp,
        "benefit_cost_analysis_inputs": has_elevation_certificate and has_bca_inputs,
        "ehp_shpo_usace_screening": has_ehp_screening,
        "local_cost_share_plan": has_local_cost_share_plan,
    }
    ready_count = sum(1 for v in common_checks.values() if v)
    total_count = len(common_checks)

    programs = {
        "FMA": {
            "program_name": "Flood Mitigation Assistance (FMA)",
            "requires_nfip": True,
            "priority_flag": is_repetitive_loss_property or is_severe_repetitive_loss,
            "ready_for_subapplication_review": nfip_participating and ready_count == total_count,
            "missing_items": [k for k, v in common_checks.items() if not v],
        },
        "HMGP": {
            "program_name": "Hazard Mitigation Grant Program (HMGP)",
            "requires_disaster_declaration": True,
            "ready_for_subapplication_review": has_active_hmp and ready_count == total_count,
            "missing_items": [k for k, v in common_checks.items() if not v],
        },
        "BRIC": {
            "program_name": "Building Resilient Infrastructure and Communities (BRIC)",
            "requires_hmp": True,
            "ready_for_subapplication_review": has_active_hmp and ready_count == total_count,
            "missing_items": [k for k, v in common_checks.items() if not v],
        },
    }

    payload = {
        "schema_version": "1.0.0",
        "evidence_class": "DERIVED_ENGINEERING_SCREENING",
        "human_authority_final": True,
        "community_name": community_name.strip(),
        "readiness_score_ratio": f"{ready_count}/{total_count}",
        "common_checks": common_checks,
        "programs": programs,
        "disclaimer": (
            "Readiness screening checklist only. Does not constitute FEMA/IDHS grant eligibility, "
            "Benefit-Cost Ratio certification, or funding award commitment."
        ),
    }
    return {**payload, "packet_sha256": _sha256(payload)}
