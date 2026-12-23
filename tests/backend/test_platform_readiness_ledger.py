"""Unit tests for platform_readiness_ledger.py."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.engineering.platform_readiness_ledger import (  # noqa: E402
    evaluate_canvas_render_receipt,
    evaluate_promotion_gate,
    get_platform_readiness_ledger,
)


def test_ledger_has_five_findings_and_six_subsystems():
    ledger = get_platform_readiness_ledger()
    assert ledger["certified_production_flood_management"] is False
    assert ledger["human_authority_final"] is True
    assert ledger["summary"]["total_findings"] == 5
    assert ledger["summary"]["total_subsystems"] == 6
    assert len(ledger["remediation_order"]) == 8


def test_promotion_gate_blocks_config_only_and_missing_evidence():
    res = evaluate_promotion_gate(
        subsystem_id="native-unreal-and-six-app-suite",
        target_state="Operational",
        evidence_refs=["ci-config-check-passed"],
        human_reviewed=True,
        is_config_only_check=True,
    )
    assert res["decision"] == "DENIED"
    assert "CONFIG_ONLY_CHECK_CANNOT_PROMOTE_TO_OPERATIONAL" in res["blockers"]
    assert "NATIVE_SHIPPING_OR_SHA256_RECEIPT_REQUIRED" in res["blockers"]


def test_promotion_gate_allows_when_receipt_and_human_review_present():
    res = evaluate_promotion_gate(
        subsystem_id="public-3d-map-rendering",
        target_state="Operational",
        evidence_refs=["https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/12345"],
        human_reviewed=True,
        is_config_only_check=False,
    )
    assert res["decision"] == "ELIGIBLE_FOR_PROMOTION"
    assert res["blockers"] == []
    assert len(res["gate_sha256"]) == 64


def test_canvas_receipt_rejects_blank_map_even_with_dom_controls():
    res = evaluate_canvas_render_receipt(
        route="/atlas/",
        canvas_width=1280,
        canvas_height=720,
        non_background_pixel_ratio=0.008,
        dom_controls_present=True,
    )
    assert res["status"] == "FAIL"
    assert "BLANK_OR_FLAT_CANVAS_DETECTED" in res["failure_reasons"]


def test_canvas_receipt_passes_rendered_map():
    res = evaluate_canvas_render_receipt(
        route="/cesium/",
        canvas_width=1280,
        canvas_height=720,
        non_background_pixel_ratio=0.62,
        dom_controls_present=True,
    )
    assert res["status"] == "PASS"
    assert res["failure_reasons"] == []
    assert len(res["receipt_sha256"]) == 64
