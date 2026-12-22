"""Unit tests for godfirst_ecosystem_hub.py."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.engineering.godfirst_ecosystem_hub import (  # noqa: E402
    build_in_toto_provenance_statement,
    evaluate_community_first_priority,
    get_community_lifelines_directory,
    get_ecosystem_registry,
)


def test_ecosystem_registry_contains_all_seven_repos_and_license_boundaries():
    reg = get_ecosystem_registry()
    summary = reg["summary"]
    assert summary["total_repositories"] == 7
    assert summary["apache_2_0_count"] == 3
    assert summary["mit_compatible_count"] == 5
    assert summary["copyleft_boundary_count"] == 2
    assert summary["needs_spdx_header_count"] == 0
    assert reg["human_authority_final"] is True

    names = {r["name"] for r in reg["repositories"]}
    assert names == {
        "Tri-State-Systems-Manager",
        "godfirst-llm-ml-protocol",
        "Point-Township-Church",
        "Tri-State-Grant-Matrix",
        "I-CARE",
        "Tucker-Power-and-Utilities-",
        "Tucker-PCM",
    }


def test_community_lifelines_directory_has_911_988_211():
    directory = get_community_lifelines_directory()
    numbers = {item["number"] for item in directory["emergency_numbers"]}
    assert numbers == {"911", "988", "211"}
    assert len(directory["community_anchors"]) == 3
    assert directory["human_authority_final"] is True


def test_community_first_gate_blocks_unsafe_even_when_high_profit():
    result = evaluate_community_first_priority(
        action_title="Skip levee inspection to speed ribbon cutting",
        preserves_human_life_safety=False,
        protects_children_and_vulnerable=True,
        honest_no_deception=True,
        zero_dark_patterns=True,
        open_public_verification=True,
        estimated_financial_benefit_usd=5_000_000.0,
        election_cycle_pressure=True,
    )
    assert result["decision"] == "BLOCKED"
    assert "preserves_human_life_safety" in result["failed_gates"]
    assert result["override_by_money_or_election_permitted"] is False
    assert len(result["evidence_sha256"]) == 64


def test_community_first_gate_flags_external_pressure_for_human_review():
    result = evaluate_community_first_priority(
        action_title="Publish preliminary floodway screening memo",
        preserves_human_life_safety=True,
        protects_children_and_vulnerable=True,
        honest_no_deception=True,
        zero_dark_patterns=True,
        open_public_verification=True,
        election_cycle_pressure=True,
    )
    assert result["decision"] == "PASS_WITH_HEIGHTENED_HUMAN_REVIEW"
    assert result["failed_gates"] == []
    assert "ELECTION_CYCLE_PRESSURE_DECLARED" in result["pressure_flags"]


def test_community_first_gate_eligible_when_all_gates_pass():
    result = evaluate_community_first_priority(
        action_title="Open-source county floodwatch alert verification",
        preserves_human_life_safety=True,
        protects_children_and_vulnerable=True,
        honest_no_deception=True,
        zero_dark_patterns=True,
        open_public_verification=True,
    )
    assert result["decision"] == "ELIGIBLE_FOR_HUMAN_APPROVAL"
    assert result["human_authority_final"] is True


def test_in_toto_provenance_statement_deterministic_and_validates_digest():
    valid_digest = "a" * 64
    s1 = build_in_toto_provenance_statement(
        subject_name="tsm-hydrology-report.json",
        sha256_digest=valid_digest,
        source_commit="34812d9e96edde8b9f7f226a4bff772408586603",
        license_spdx="MIT",
    )
    s2 = build_in_toto_provenance_statement(
        subject_name="tsm-hydrology-report.json",
        sha256_digest=valid_digest,
        source_commit="34812d9e96edde8b9f7f226a4bff772408586603",
        license_spdx="MIT",
    )
    assert s1["_type"] == "https://in-toto.io/Statement/v1"
    assert s1["predicateType"] == "https://slsa.dev/provenance/v1"
    assert s1["statement_sha256"] == s2["statement_sha256"]

    with pytest.raises(ValueError):
        build_in_toto_provenance_statement(subject_name="bad.json", sha256_digest="not-a-sha256")
