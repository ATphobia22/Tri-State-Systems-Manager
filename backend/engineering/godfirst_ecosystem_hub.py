"""God-First Ecosystem Registry, Community Lifelines & SLSA/in-toto Provenance Hub.

Clean-room, MIT-compatible governance and cross-repository integration module for
Tri-State Systems Manager (TSM). Honors license boundaries across all seven
ATphobia22 repositories (never vendoring GPL-3.0 or unlicensed source code directly).

Epistemic & Authority Rule:
  All automated scoring and provenance outputs are advisory screening tools only.
  Technology informs people; it does not silently govern them.
  human_authority_final is always True.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REGISTRY_PATH = Path(__file__).resolve().parents[2] / "data-sources" / "tristate-ecosystem-registry.json"


def _canonical_sha256(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def get_ecosystem_registry(registry_path: Path | None = None) -> dict[str, Any]:
    """Load the verified 7-repository Tri-State ecosystem registry and license summary."""
    path = registry_path or REGISTRY_PATH
    with path.open("r", encoding="utf-8") as fh:
        registry = json.load(fh)

    repos = registry.get("repositories", [])
    license_counts: dict[str, int] = {}
    for repo in repos:
        lic = str(repo.get("spdx_license", "UNSPECIFIED"))
        license_counts[lic] = license_counts.get(lic, 0) + 1

    return {
        **registry,
        "summary": {
            "total_repositories": len(repos),
            "license_breakdown": license_counts,
            "apache_2_0_count": license_counts.get("Apache-2.0", 0),
            "mit_compatible_count": license_counts.get("MIT", 0) + license_counts.get("Apache-2.0", 0),
            "copyleft_boundary_count": license_counts.get("GPL-3.0", 0),
            "needs_spdx_header_count": license_counts.get("UNSPECIFIED", 0),
            "total_open_standards": len(registry.get("open_standards", [])),
        },
        "human_authority_final": True,
    }


def get_community_lifelines_directory() -> dict[str, Any]:
    """Return verified emergency lifelines and Tri-State community anchor references."""
    return {
        "epistemic_status": "VERIFIED_PUBLIC_DIRECTORY_METADATA",
        "human_authority_final": True,
        "region": "Ohio-Wabash Tri-State River Valley (Indiana, Illinois, Kentucky)",
        "emergency_numbers": [
            {
                "number": "911",
                "service": "Emergency Police, Fire & EMS",
                "availability": "24/7",
                "scope": "Immediate life-safety emergency",
            },
            {
                "number": "988",
                "service": "Suicide & Crisis Lifeline",
                "availability": "24/7 Call or Text",
                "scope": "Mental health & crisis support",
            },
            {
                "number": "211",
                "service": "Community Health & Human Services Referral",
                "availability": "24/7 (regional coverage varies)",
                "scope": "Shelter, food, utilities, disaster assistance",
            },
        ],
        "community_anchors": [
            {
                "name": "Point Township Church of the Nazarene",
                "source_repo": "https://github.com/ATphobia22/Point-Township-Church",
                "live_url": "https://atphobia22.github.io/Point-Township-Church/",
                "address": "12611 Bonebank Road, Mount Vernon, IN 47620",
                "phone": "(812) 838-5182",
                "secondary_ministry": "Beyond the Walls — 424 Vine Street, Mount Vernon, IN 47620",
                "note": "Published Sunday schedule: Sunday School 9:00 a.m., Worship 9:45 a.m. Confirm by phone.",
            },
            {
                "name": "iCARE — Integrated Community Assistance, Resources & Empowerment",
                "source_repo": "https://github.com/ATphobia22/I-CARE",
                "live_url": "https://atphobia22.github.io/I-CARE/",
                "coverage": "61 Beacons of Light, 22-town coverage, 9-county snapshot",
                "spdx_license": "GPL-3.0 (external link boundary)",
            },
            {
                "name": "Tri-State River Valley Grant Matrix",
                "source_repo": "https://github.com/ATphobia22/Tri-State-Grant-Matrix",
                "live_url": "https://atphobia22.github.io/Tri-State-Grant-Matrix/",
                "api_readiness_url": "https://tri-state-grants-api.atphobia22.workers.dev/readyz",
                "coverage": "9-county public-access grant research & daily SHA-256 source monitoring",
                "spdx_license": "GPL-3.0 (external API/catalog boundary)",
            },
        ],
    }


def evaluate_community_first_priority(
    *,
    action_title: str,
    preserves_human_life_safety: bool,
    protects_children_and_vulnerable: bool,
    honest_no_deception: bool,
    zero_dark_patterns: bool,
    open_public_verification: bool,
    estimated_financial_benefit_usd: float = 0.0,
    election_cycle_pressure: bool = False,
    convenience_shortcut: bool = False,
    reviewer_role: str = "Human Community / Licensed Authority",
) -> dict[str, Any]:
    """Fail-closed God-First / Lives-Before-Money-and-Elections decision gate.

    Any failure on a non-negotiable life-safety, child-protection, honesty, or
    anti-deception gate results in BLOCKED regardless of financial upside,
    election timing, or convenience shortcuts.
    """
    if not action_title or not action_title.strip():
        raise ValueError("action_title must be a non-empty string.")
    if estimated_financial_benefit_usd < 0:
        raise ValueError("estimated_financial_benefit_usd cannot be negative.")

    mandatory_gates = {
        "preserves_human_life_safety": bool(preserves_human_life_safety),
        "protects_children_and_vulnerable": bool(protects_children_and_vulnerable),
        "honest_no_deception": bool(honest_no_deception),
        "zero_dark_patterns": bool(zero_dark_patterns),
        "open_public_verification": bool(open_public_verification),
    }
    failed_gates = [name for name, passed in mandatory_gates.items() if not passed]

    pressure_flags = []
    if election_cycle_pressure:
        pressure_flags.append("ELECTION_CYCLE_PRESSURE_DECLARED")
    if convenience_shortcut:
        pressure_flags.append("CONVENIENCE_SHORTCUT_DECLARED")

    if failed_gates:
        decision = "BLOCKED"
        rationale = (
            "Blocked under God-First / Lives-Before-Money governance: mandatory gate(s) failed "
            f"({', '.join(failed_gates)}). Financial benefit (${estimated_financial_benefit_usd:,.2f}), "
            "election timing, and convenience never override human life, truth, or child safety."
        )
    elif pressure_flags:
        decision = "PASS_WITH_HEIGHTENED_HUMAN_REVIEW"
        rationale = (
            "All 5 mandatory gates passed, but declared external pressure flag(s) "
            f"({', '.join(pressure_flags)}) require documented independent human sign-off."
        )
    else:
        decision = "ELIGIBLE_FOR_HUMAN_APPROVAL"
        rationale = (
            "All 5 mandatory life-safety, child-protection, honesty, anti-deception, and "
            "open-verification gates passed. Ready for final human review."
        )

    body = {
        "epistemic_status": "DERIVED_GOVERNANCE_SCREENING",
        "protocol_reference": "godfirst-llm-ml-protocol (G1P v1.0.0, MIT)",
        "action_title": action_title.strip(),
        "decision": decision,
        "mandatory_gates": mandatory_gates,
        "failed_gates": failed_gates,
        "pressure_flags": pressure_flags,
        "estimated_financial_benefit_usd": round(float(estimated_financial_benefit_usd), 2),
        "override_by_money_or_election_permitted": False,
        "reviewer_role": reviewer_role.strip() or "Human Community / Licensed Authority",
        "rationale": rationale,
        "human_authority_final": True,
    }
    body["evidence_sha256"] = _canonical_sha256(body)
    return body


def build_in_toto_provenance_statement(
    *,
    subject_name: str,
    sha256_digest: str,
    source_repo: str = "https://github.com/ATphobia22/Tri-State-Systems-Manager",
    source_commit: str = "HEAD",
    builder_id: str = "https://github.com/ATphobia22/Tri-State-Systems-Manager/actions",
    license_spdx: str = "MIT",
    epistemic_status: str = "COMPUTED_UNCERTIFIED",
) -> dict[str, Any]:
    """Generate a deterministic in-toto v1 / SLSA v1 provenance statement."""
    if not subject_name or not subject_name.strip():
        raise ValueError("subject_name must be a non-empty string.")
    digest = sha256_digest.strip().lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("sha256_digest must be a 64-character hexadecimal SHA-256 string.")
    if not source_repo.startswith("https://"):
        raise ValueError("source_repo must be an https:// URL.")

    statement = {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": [
            {
                "name": subject_name.strip(),
                "digest": {"sha256": digest},
            }
        ],
        "predicateType": "https://slsa.dev/provenance/v1",
        "predicate": {
            "buildDefinition": {
                "buildType": "https://tristate-systems-manager.org/provenance/v1",
                "externalParameters": {
                    "source_repo": source_repo.strip(),
                    "source_commit": source_commit.strip() or "HEAD",
                    "license_spdx": license_spdx.strip() or "UNSPECIFIED",
                    "epistemic_status": epistemic_status.strip() or "COMPUTED_UNCERTIFIED",
                },
                "resolvedDependencies": [],
            },
            "runDetails": {
                "builder": {"id": builder_id.strip()},
                "metadata": {
                    "invocationTimestampUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "humanAuthorityFinal": True,
                },
            },
        },
    }
    statement_digest_target = {
        "subject": statement["subject"],
        "predicateType": statement["predicateType"],
        "buildDefinition": statement["predicate"]["buildDefinition"],
    }
    statement["statement_sha256"] = _canonical_sha256(statement_digest_target)
    return statement
