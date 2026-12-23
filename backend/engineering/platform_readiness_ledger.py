"""Honest 6-Subsystem Platform Readiness Ledger & Fail-Closed Promotion Gates.

Addresses independent engineering review findings (#705, #658, #624) by:
  - Assigning explicit maturity states (Operational, Partial, Experimental, Planned, Blocked).
  - Blocking promotion to Operational without source-linked evidence references.
  - Separating CI contract/config checks from native Shipping or hydraulic certification.
  - Evaluating deployed map-canvas pixel receipts so DOM-only checks cannot mask blank maps.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

LEDGER_PATH = Path(__file__).resolve().parents[2] / "data" / "compliance" / "tsm-readiness-ledger-v1.json"
VALID_STATES = ("Operational", "Partial", "Experimental", "Planned", "Blocked")


def _sha256_canonical(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def get_platform_readiness_ledger(ledger_path: Path | None = None) -> dict[str, Any]:
    """Return the canonical 6-subsystem maturity ledger and finding statuses."""
    path = ledger_path or LEDGER_PATH
    with path.open("r", encoding="utf-8") as fh:
        ledger = json.load(fh)

    subsystems = ledger.get("subsystems", [])
    state_counts: dict[str, int] = {s: 0 for s in VALID_STATES}
    for sub in subsystems:
        st = sub.get("state")
        if st in state_counts:
            state_counts[st] += 1

    return {
        **ledger,
        "summary": {
            "total_findings": len(ledger.get("findings", [])),
            "total_subsystems": len(subsystems),
            "state_counts": state_counts,
        },
        "human_authority_final": True,
    }


def evaluate_promotion_gate(
    *,
    subsystem_id: str,
    target_state: str,
    evidence_refs: list[str],
    human_reviewed: bool,
    is_config_only_check: bool = False,
    ledger_path: Path | None = None,
) -> dict[str, Any]:
    """Fail-closed gate controlling promotion of a subsystem maturity state."""
    if target_state not in VALID_STATES:
        raise ValueError(f"target_state must be one of {VALID_STATES}")

    ledger = get_platform_readiness_ledger(ledger_path)
    match = next((s for s in ledger["subsystems"] if s["id"] == subsystem_id), None)
    if match is None:
        raise ValueError(f"Unknown subsystem_id: {subsystem_id}")

    cleaned_refs = [r.strip() for r in evidence_refs if isinstance(r, str) and r.strip()]
    blockers: list[str] = []

    if target_state == "Operational":
        if not cleaned_refs:
            blockers.append("MISSING_SOURCE_LINKED_EVIDENCE_REFS")
        if not human_reviewed:
            blockers.append("MISSING_HUMAN_REVIEW_SIGN_OFF")
        if is_config_only_check:
            blockers.append("CONFIG_ONLY_CHECK_CANNOT_PROMOTE_TO_OPERATIONAL")
        if subsystem_id == "native-unreal-and-six-app-suite" and not any(
            "receipt" in r.lower() or "shipping" in r.lower() or "sha256" in r.lower()
            for r in cleaned_refs
        ):
            blockers.append("NATIVE_SHIPPING_OR_SHA256_RECEIPT_REQUIRED")

    decision = "DENIED" if blockers else "ELIGIBLE_FOR_PROMOTION"
    result = {
        "epistemic_status": "DERIVED_READINESS_GATE",
        "subsystem_id": subsystem_id,
        "current_state": match["state"],
        "target_state": target_state,
        "decision": decision,
        "blockers": blockers,
        "evidence_ref_count": len(cleaned_refs),
        "human_reviewed": bool(human_reviewed),
        "certified_production_flood_management": False,
        "human_authority_final": True,
    }
    result["gate_sha256"] = _sha256_canonical(result)
    return result


def evaluate_canvas_render_receipt(
    *,
    route: str,
    canvas_width: int,
    canvas_height: int,
    non_background_pixel_ratio: float,
    dom_controls_present: bool,
    min_non_background_ratio: float = 0.05,
) -> dict[str, Any]:
    """Fail-closed pixel acceptance check preventing blank-canvas false passes (#705)."""
    if not route or not route.strip().startswith("/"):
        raise ValueError("route must start with '/'")
    if canvas_width < 0 or canvas_height < 0:
        raise ValueError("canvas dimensions cannot be negative")
    if not (0.0 <= non_background_pixel_ratio <= 1.0):
        raise ValueError("non_background_pixel_ratio must be within [0.0, 1.0]")
    if not (0.0 < min_non_background_ratio <= 1.0):
        raise ValueError("min_non_background_ratio must be within (0.0, 1.0]")

    reasons: list[str] = []
    if canvas_width < 320 or canvas_height < 200:
        reasons.append("CANVAS_DIMENSIONS_TOO_SMALL")
    if not dom_controls_present:
        reasons.append("DOM_CONTROLS_MISSING")
    if non_background_pixel_ratio < min_non_background_ratio:
        reasons.append("BLANK_OR_FLAT_CANVAS_DETECTED")

    status = "PASS" if not reasons else "FAIL"
    receipt = {
        "epistemic_status": "DEPLOYED_VISUAL_ACCEPTANCE_SCREENING",
        "reference_issue": "#705",
        "route": route.strip(),
        "canvas_width": int(canvas_width),
        "canvas_height": int(canvas_height),
        "non_background_pixel_ratio": round(float(non_background_pixel_ratio), 6),
        "min_non_background_ratio": round(float(min_non_background_ratio), 6),
        "dom_controls_present": bool(dom_controls_present),
        "status": status,
        "failure_reasons": reasons,
        "human_authority_final": True,
    }
    receipt["receipt_sha256"] = _sha256_canonical(receipt)
    return receipt
