"""Indiana 865 IAC 1-12-7 RPA summary report & unsealed PLS/PE certification packet export.

Generates deterministic JSON, Markdown, and Typst-ready certification packets
combining field-survey import validation, optional Elevation Certificate TB-1 checks,
and optional floodplain / LOMA screening outputs with a SHA-256 chain of custody.

Fail-closed guarantees:
- Never fabricates PLS/PE license numbers, seals, signatures, or FEMA determinations.
- Always marks output ``human_authority_final: True`` and
  ``sealed_status: "UNSEALED_DRAFT_REQUIRES_LICENSED_PLS_PE"``.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

REQUIRED_CRS_EPSG = (2966, 26916)
REQUIRED_VERTICAL_DATUM = "NAVD88"
REQUIRED_GEOID = "GEOID18"

INDIANA_RPA_LIMITS_FT: dict[str, dict[str, float]] = {
    "URBAN": {"constant_ft": 0.07, "ppm": 50.0, "constant_mm": 21.0},
    "SUBURBAN": {"constant_ft": 0.13, "ppm": 100.0, "constant_mm": 40.0},
    "RURAL": {"constant_ft": 0.26, "ppm": 200.0, "constant_mm": 79.0},
}
ROUTE_SURVEY_CAP_FT = 0.50


def _canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _escape_typst(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("#", "\\#")
        .replace("$", "\\$")
        .replace("@", "\\@")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def compute_rpa_allowance_ft(
    survey_class: str,
    baseline_distance_ft: float,
    *,
    is_route_survey: bool = False,
) -> dict[str, Any]:
    """Compute Indiana 865 IAC 1-12-7 (95% confidence) or 865 IAC 1-12-22 RPA limit."""
    cls = survey_class.strip().upper()
    if cls not in INDIANA_RPA_LIMITS_FT:
        raise ValueError(f"Unsupported survey_class '{survey_class}'. Expected one of {sorted(INDIANA_RPA_LIMITS_FT)}.")
    if baseline_distance_ft < 0.0:
        raise ValueError("baseline_distance_ft must be non-negative.")

    spec = INDIANA_RPA_LIMITS_FT[cls]
    computed_ft = spec["constant_ft"] + (spec["ppm"] * 1e-6) * baseline_distance_ft
    citation = "865 IAC 1-12-7"
    capped = False
    allowable_ft = computed_ft
    if is_route_survey and computed_ft > ROUTE_SURVEY_CAP_FT:
        allowable_ft = ROUTE_SURVEY_CAP_FT
        citation = "865 IAC 1-12-7 / 865 IAC 1-12-22"
        capped = True

    return {
        "survey_class": cls,
        "baseline_distance_ft": round(baseline_distance_ft, 3),
        "constant_ft": spec["constant_ft"],
        "ppm": spec["ppm"],
        "computed_unclipped_ft": round(computed_ft, 4),
        "allowable_rpa_ft": round(allowable_ft, 4),
        "route_survey_cap_applied": capped,
        "authority_citation": citation,
        "confidence_level": "95% (2-sigma)",
    }


def build_certification_packet(
    *,
    project_name: str,
    county: str,
    state: str = "IN",
    parcel_id: str | None = None,
    crs_epsg: int = 2966,
    vertical_datum: str = "NAVD88",
    geoid_model: str = "GEOID18",
    survey_class: str = "SUBURBAN",
    baseline_distance_ft: float = 500.0,
    measured_rpa_ft: float | None = None,
    is_route_survey: bool = False,
    survey_point_count: int = 0,
    survey_import_sha256: str | None = None,
    ec_check_summary: dict[str, Any] | None = None,
    floodplain_screening_summary: dict[str, Any] | None = None,
    no_rise_summary: dict[str, Any] | None = None,
    pls_license_lookup_url: str = "https://www.in.gov/pla/license/",
) -> dict[str, Any]:
    """Assemble an unsealed, SHA-256-chained PLS/PE certification packet."""
    if not project_name.strip():
        raise ValueError("project_name is required.")
    if not county.strip():
        raise ValueError("county is required.")
    if crs_epsg not in REQUIRED_CRS_EPSG:
        raise ValueError(f"Fail-closed CRS check failed: EPSG:{crs_epsg} not in {REQUIRED_CRS_EPSG}.")
    if vertical_datum.strip().upper() != REQUIRED_VERTICAL_DATUM:
        raise ValueError(
            f"Fail-closed vertical datum check failed: '{vertical_datum}' != '{REQUIRED_VERTICAL_DATUM}'."
        )
    if geoid_model.strip().upper() != REQUIRED_GEOID:
        raise ValueError(f"Fail-closed geoid check failed: '{geoid_model}' != '{REQUIRED_GEOID}'.")
    if survey_point_count < 0:
        raise ValueError("survey_point_count must be non-negative.")
    if measured_rpa_ft is not None and measured_rpa_ft < 0.0:
        raise ValueError("measured_rpa_ft must be non-negative.")

    rpa = compute_rpa_allowance_ft(
        survey_class=survey_class,
        baseline_distance_ft=baseline_distance_ft,
        is_route_survey=is_route_survey,
    )
    if measured_rpa_ft is None:
        rpa_status = "PENDING_MEASURED_RPA"
        rpa_pass: bool | None = None
    elif measured_rpa_ft <= rpa["allowable_rpa_ft"]:
        rpa_status = "PASS_SCREENING"
        rpa_pass = True
    else:
        rpa_status = "EXCEEDS_ALLOWABLE_RPA"
        rpa_pass = False

    input_chain: dict[str, str] = {}
    if survey_import_sha256:
        input_chain["survey_import_sha256"] = survey_import_sha256.strip()
    if ec_check_summary is not None:
        input_chain["ec_check_sha256"] = _canonical_sha256(ec_check_summary)
    if floodplain_screening_summary is not None:
        input_chain["floodplain_screening_sha256"] = _canonical_sha256(floodplain_screening_summary)
    if no_rise_summary is not None:
        input_chain["no_rise_sha256"] = _canonical_sha256(no_rise_summary)

    sealing_checklist = [
        {
            "item": "Verify horizontal CRS (EPSG:2966 or EPSG:26916) and vertical datum (NAVD88 / GEOID18)",
            "authority": "865 IAC 1-12 / NGS",
            "status": "VERIFIED_BY_GATE",
        },
        {
            "item": "Confirm measured 95% confidence RPA meets Indiana class allowance",
            "authority": rpa["authority_citation"],
            "status": rpa_status,
        },
        {
            "item": "Verify licensed Indiana PLS/PE credentials before sealing",
            "authority": "IC 25-21.5 / 864 IAC 1.1",
            "status": "REQUIRES_HUMAN_VERIFICATION",
            "lookup_url": pls_license_lookup_url,
        },
        {
            "item": "Attach original field notes, benchmark ties, and wet/digital seal",
            "authority": "865 IAC 1-12-12 / 864 IAC 1.1-7",
            "status": "REQUIRES_LICENSED_SIGNATURE",
        },
    ]

    generated_at = datetime.now(timezone.utc).isoformat()
    core_payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "evidence_class": "DERIVED_ENGINEERING_SCREENING",
        "human_authority_final": True,
        "sealed_status": "UNSEALED_DRAFT_REQUIRES_LICENSED_PLS_PE",
        "project": {
            "project_name": project_name.strip(),
            "county": county.strip(),
            "state": state.strip().upper(),
            "parcel_id": parcel_id.strip() if parcel_id else None,
        },
        "geodetic_basis": {
            "crs_epsg": crs_epsg,
            "vertical_datum": REQUIRED_VERTICAL_DATUM,
            "geoid_model": REQUIRED_GEOID,
            "horizontal_unit": "ftUS" if crs_epsg == 2966 else "m",
            "vertical_unit": "ft",
        },
        "rpa_assessment": {
            **rpa,
            "survey_point_count": survey_point_count,
            "measured_rpa_ft": round(measured_rpa_ft, 4) if measured_rpa_ft is not None else None,
            "rpa_status": rpa_status,
            "rpa_pass": rpa_pass,
        },
        "input_chain_sha256": input_chain,
        "sealing_checklist": sealing_checklist,
    }
    packet_sha256 = _canonical_sha256(core_payload)

    md_lines = [
        f"# Unsealed PLS/PE Certification Packet: {core_payload['project']['project_name']}",
        "",
        f"- **Generated (UTC):** `{generated_at}`",
        f"- **Status:** `{core_payload['sealed_status']}` (`human_authority_final: true`)",
        f"- **County / State:** {core_payload['project']['county']}, {core_payload['project']['state']}",
        f"- **Parcel ID:** {core_payload['project']['parcel_id'] or 'Not supplied'}",
        f"- **Geodetic Basis:** `EPSG:{crs_epsg}` / `{REQUIRED_VERTICAL_DATUM}` / `{REQUIRED_GEOID}`",
        f"- **Packet SHA-256:** `{packet_sha256}`",
        "",
        "## Indiana 865 IAC 1-12-7 RPA Assessment",
        f"- **Survey Class:** `{rpa['survey_class']}` ({rpa['authority_citation']})",
        f"- **Baseline Distance:** `{rpa['baseline_distance_ft']} ft`",
        f"- **Allowable RPA (95%):** `{rpa['allowable_rpa_ft']} ft`",
        f"- **Measured RPA:** `{measured_rpa_ft if measured_rpa_ft is not None else 'Not supplied'} ft`",
        f"- **RPA Status:** `{rpa_status}`",
        f"- **Survey Point Count:** `{survey_point_count}`",
        "",
        "## Sealing & Review Checklist",
    ]
    for entry in sealing_checklist:
        md_lines.append(f"- [{entry['status']}] {entry['item']} ({entry['authority']})")

    md_lines.extend(
        [
            "",
            "## Input Evidence Chain (SHA-256)",
        ]
    )
    if input_chain:
        for k, v in sorted(input_chain.items()):
            md_lines.append(f"- `{k}`: `{v}`")
    else:
        md_lines.append("- None attached")

    typst_source = "\n".join(
        [
            f"// Auto-generated unsealed draft packet SHA-256: {packet_sha256}",
            '#set page(paper: "us-letter", margin: 0.75in)',
            '#set text(font: "Liberation Sans", size: 10pt)',
            f"= {_escape_typst(core_payload['project']['project_name'])}",
            f"*Status:* Unsealed Draft — Requires Licensed PLS/PE Review (`human_authority_final: true`)",
            f"*Location:* {_escape_typst(core_payload['project']['county'])}, {_escape_typst(core_payload['project']['state'])}",
            f"*Geodetic Basis:* `EPSG:{crs_epsg}` / `{REQUIRED_VERTICAL_DATUM}` / `{REQUIRED_GEOID}`",
            f"*Packet SHA-256:* `{packet_sha256}`",
            "== Indiana 865 IAC 1-12-7 RPA Screening",
            f"- Class: `{rpa['survey_class']}` ({rpa['authority_citation']})",
            f"- Baseline: `{rpa['baseline_distance_ft']} ft`",
            f"- Allowable RPA (95%): `{rpa['allowable_rpa_ft']} ft`",
            f"- Measured RPA: `{measured_rpa_ft if measured_rpa_ft is not None else 'Not supplied'} ft`",
            f"- Status: `{rpa_status}`",
            "== Licensed Sign-Off Block (Do Not Pre-Fill)",
            "#v(24pt)",
            "Licensed PLS / PE Name & License #: \\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_",
            "Signature & Date: \\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_",
            f"Verify via Indiana PLA: {pls_license_lookup_url}",
        ]
    )

    return {
        **core_payload,
        "generated_at_utc": generated_at,
        "packet_sha256": packet_sha256,
        "markdown_report": "\n".join(md_lines),
        "typst_source": typst_source,
    }
