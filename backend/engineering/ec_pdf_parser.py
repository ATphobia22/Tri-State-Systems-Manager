"""FEMA Elevation Certificate (EC) Text Extractor & TB-1 / Freeboard Cross-Checker.

Accepts raw text extracted from a FEMA Elevation Certificate PDF (e.g., via pypdf / pdfplumber
or copy-paste), extracts structured Section A/B/C fields, and cross-checks against:
- Fail-closed NAVD88 vertical datum guard
- Local freeboard screening (default >= 2.0 ft above BFE)
- 44 CFR 60.3(c)(5) / FEMA Technical Bulletin 1 non-engineered flood openings
- Preliminary LAG vs. BFE LOMA screening indicator

Never fabricates missing fields or replaces a licensed PLS/PE seal.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from backend.engineering.floodplain_pe_suite import evaluate_elevation_certificate


def _find_first(pattern: str, text: str) -> str | None:
    m = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
    return m.group(1).strip() if m else None


def _find_float(pattern: str, text: str) -> float | None:
    raw = _find_first(pattern, text)
    if raw is None:
        return None
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        return None


def _find_int(pattern: str, text: str) -> int | None:
    val = _find_float(pattern, text)
    return int(round(val)) if val is not None else None


def parse_ec_text(
    ec_text: str,
    *,
    freeboard_required_ft: float = 2.0,
    has_basement: bool = False,
) -> dict[str, Any]:
    """Extract structured FEMA Elevation Certificate fields and run TB-1/freeboard checks."""
    if not ec_text or not ec_text.strip():
        raise ValueError("EC text payload cannot be empty.")

    cid = _find_first(r"(?:Community\s+ID|B2\.?\s*NFIP\s*Community\s*Number)\s*[:#]?\s*(\d{6})", ec_text)
    firm_panel = _find_first(r"(?:Map\s*/?\s*Panel\s*(?:Number)?|B4\.?)\s*[:#]?\s*(\d{5}[A-Z]\d{4}[A-Z])", ec_text)
    flood_zone = _find_first(r"(?:B8\.?\s*Flood\s*Zone(?:\(s\))?|Flood\s*Zone)\s*[:#]?\s*(AE|AO|AH|AR|A99|VE|V|A|X|B|C|D)\b", ec_text)
    datum_raw = _find_first(r"(?:Vertical\s*Datum|C2\.?[^\n]*Datum|B10\.?[^\n]*Datum)\s*[:#]?\s*(NAVD\s*88|NGVD\s*29)", ec_text)
    vertical_datum = datum_raw.replace(" ", "").upper() if datum_raw else None

    bfe_ft = _find_float(r"(?:B9\.?\s*Base\s*Flood\s*Elevation|Base\s*Flood\s*Elevation(?:\s*\(BFE\))?)\s*[:=]?\s*(-?\d+(?:\.\d+)?)", ec_text)
    lfe_ft = _find_float(r"(?:C2\.a\.?\s*(?:Top\s*of\s*Bottom\s*Floor|Lowest\s*Floor\s*Elevation)?|Lowest\s*Floor\s*Elevation(?:\s*\(LFE\))?)\s*[:=]?\s*(-?\d+(?:\.\d+)?)", ec_text)
    lag_ft = _find_float(r"(?:C2\.f\.?\s*(?:Lowest\s*Adjacent\s*Grade)?|Lowest\s*Adjacent\s*Grade(?:\s*\(LAG\))?)\s*[:=]?\s*(-?\d+(?:\.\d+)?)", ec_text)
    hag_ft = _find_float(r"(?:C2\.g\.?\s*(?:Highest\s*Adjacent\s*Grade)?|Highest\s*Adjacent\s*Grade(?:\s*\(HAG\))?)\s*[:=]?\s*(-?\d+(?:\.\d+)?)", ec_text)

    enclosed_area = _find_float(r"(?:A8\.b\.?|Enclosed\s*Area)\s*[:=]?\s*(\d+(?:,\d{3})*(?:\.\d+)?)", ec_text)
    opening_count = _find_int(r"(?:A8\.c\.?|Number\s*of\s*(?:Permanent\s*)?Flood\s*Openings)\s*[:=]?\s*(\d+)", ec_text)
    net_open_sqin = _find_float(r"(?:A8\.d\.?|Total\s*Net\s*Open\s*Area)\s*[:=]?\s*(\d+(?:,\d{3})*(?:\.\d+)?)", ec_text)
    max_open_bottom = _find_float(r"(?:Max\s*Opening\s*Bottom|Bottom\s*of\s*Openings?\s*Above\s*Grade)\s*[:=]?\s*(\d+(?:\.\d+)?)", ec_text)

    extracted = {
        "cid": cid,
        "firm_panel": firm_panel,
        "flood_zone": flood_zone.upper() if flood_zone else None,
        "vertical_datum": vertical_datum,
        "bfe_ft": bfe_ft,
        "lfe_ft": lfe_ft,
        "lag_ft": lag_ft,
        "hag_ft": hag_ft,
        "enclosed_area_sqft": enclosed_area,
        "opening_count": opening_count,
        "net_open_area_sqin": net_open_sqin,
        "max_opening_bottom_above_grade_ft": max_open_bottom,
    }

    missing_required = [
        k for k in ("vertical_datum", "bfe_ft", "lfe_ft", "lag_ft")
        if extracted[k] is None
    ]

    cross_check: dict[str, Any] | None = None
    status = "INCOMPLETE_EXTRACTION"
    if not missing_required:
        cross_check = evaluate_elevation_certificate(
            bfe_ft_navd88=float(bfe_ft),  # type: ignore[arg-type]
            lag_ft_navd88=float(lag_ft),  # type: ignore[arg-type]
            lfe_ft_navd88=float(lfe_ft),  # type: ignore[arg-type]
            vertical_datum=str(vertical_datum),
            freeboard_required_ft=freeboard_required_ft,
            enclosed_area_sqft=enclosed_area,
            opening_count=opening_count,
            net_open_area_sqin=net_open_sqin,
            max_opening_bottom_above_grade_ft=max_open_bottom,
            has_basement=has_basement,
        )
        status = "CROSS_CHECKED"

    body = {
        "module": "ec_pdf_text_parser",
        "epistemic_class": "EXTRACTED_SCREENING_REQUIRES_VERIFICATION",
        "seal_status": "REQUIRES_LICENSED_PLS_OR_PE_REVIEW",
        "human_authority_final": True,
        "status": status,
        "missing_required_fields": missing_required,
        "extracted": extracted,
        "cross_check": cross_check,
    }
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {**body, "payload_sha256": digest}
