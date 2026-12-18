"""LandXML & CSV (PNEZD/PENZD) Field-Survey Importer with 865 IAC 1-12-7 Validation.

Enforces fail-closed geodetic integrity:
- Horizontal CRS: EPSG:2966 (NAD83 / Indiana East, US survey ft) or EPSG:26916 (NAD83 / UTM 16N, m)
- Vertical datum: NAVD88
- Geoid model: GEOID18
- Relative Positional Accuracy (RPA) screening per Indiana 865 IAC 1-12-7 (95% confidence):
  - URBAN:    0.07 ft + 50 ppm   (21 mm + 50 ppm)
  - SUBURBAN: 0.13 ft + 100 ppm  (40 mm + 100 ppm; includes single-family residential lots)
  - RURAL:    0.26 ft + 200 ppm  (79 mm + 200 ppm)
- Route survey cap per 865 IAC 1-12-22: 0.50 ft maximum RPA.
- Safe XML parsing: rejects DTD / ENTITY declarations before ElementTree parsing.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import xml.etree.ElementTree as ET
from typing import Any

ALLOWED_EPSG = {
    2966: {"name": "NAD83 / Indiana East (ftUS)", "units": "ftUS"},
    26916: {"name": "NAD83 / UTM zone 16N (m)", "units": "m"},
}
RPA_CLASSES_IAC_865: dict[str, dict[str, float]] = {
    "URBAN": {"base_ft": 0.07, "base_m": 0.021, "ppm": 50.0},
    "SUBURBAN": {"base_ft": 0.13, "base_m": 0.040, "ppm": 100.0},
    "RURAL": {"base_ft": 0.26, "base_m": 0.079, "ppm": 200.0},
}
FT_PER_METER = 3.2808333333333335  # US survey foot
ROUTE_SURVEY_CAP_FT = 0.50


def validate_geodetic_profile(crs_epsg: int, vertical_datum: str, geoid_model: str) -> dict[str, Any]:
    """Fail-closed validation for TSM Tri-State geodetic frame."""
    if crs_epsg not in ALLOWED_EPSG:
        raise ValueError(
            f"Unsupported CRS EPSG:{crs_epsg}. Allowed: {sorted(ALLOWED_EPSG.keys())} "
            "(NAD83 / Indiana East ftUS or NAD83 / UTM Zone 16N m)."
        )
    if (vertical_datum or "").strip().upper() != "NAVD88":
        raise ValueError(f"Fail-closed vertical datum guard: requires NAVD88 (got '{vertical_datum}').")
    if (geoid_model or "").strip().upper() != "GEOID18":
        raise ValueError(f"Fail-closed geoid guard: requires GEOID18 (got '{geoid_model}').")
    return {
        "crs_epsg": crs_epsg,
        "crs_name": ALLOWED_EPSG[crs_epsg]["name"],
        "units": ALLOWED_EPSG[crs_epsg]["units"],
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
    }


def evaluate_865_iac_1_12_7(
    *,
    survey_class: str,
    baseline_distance_ft: float,
    measured_rpa_ft: float | None = None,
    is_route_survey: bool = False,
) -> dict[str, Any]:
    """Compute allowable Relative Positional Accuracy per Indiana 865 IAC 1-12-7 (95% confidence)."""
    cls = (survey_class or "").strip().upper()
    if cls not in RPA_CLASSES_IAC_865:
        raise ValueError(f"Invalid survey_class '{survey_class}'. Allowed: {sorted(RPA_CLASSES_IAC_865.keys())}.")
    if not math.isfinite(baseline_distance_ft) or baseline_distance_ft < 0:
        raise ValueError("baseline_distance_ft must be a finite non-negative number.")

    spec = RPA_CLASSES_IAC_865[cls]
    allowable_ft = spec["base_ft"] + (spec["ppm"] * 1e-6) * baseline_distance_ft
    if is_route_survey:
        allowable_ft = min(allowable_ft, ROUTE_SURVEY_CAP_FT)

    allowable_m = allowable_ft / FT_PER_METER
    compliant: bool | None = None
    if measured_rpa_ft is not None:
        if not math.isfinite(measured_rpa_ft) or measured_rpa_ft < 0:
            raise ValueError("measured_rpa_ft must be a finite non-negative number.")
        compliant = measured_rpa_ft <= allowable_ft

    return {
        "standard": "865 IAC 1-12-7" + (" / 865 IAC 1-12-22 (Route)" if is_route_survey else ""),
        "survey_class": cls,
        "confidence_level": "95%",
        "baseline_distance_ft": round(baseline_distance_ft, 3),
        "allowable_rpa_ft": round(allowable_ft, 4),
        "allowable_rpa_mm": round(allowable_m * 1000.0, 2),
        "measured_rpa_ft": round(measured_rpa_ft, 4) if measured_rpa_ft is not None else None,
        "compliant": compliant,
    }


def _summarize_points(points: list[dict[str, Any]]) -> dict[str, Any]:
    if not points:
        raise ValueError("Survey dataset contains zero valid points.")
    ns = [p["northing"] for p in points]
    es = [p["easting"] for p in points]
    zs = [p["elevation"] for p in points]
    max_baseline = math.hypot(max(ns) - min(ns), max(es) - min(es))
    return {
        "point_count": len(points),
        "min_northing": round(min(ns), 4),
        "max_northing": round(max(ns), 4),
        "min_easting": round(min(es), 4),
        "max_easting": round(max(es), 4),
        "min_elevation": round(min(zs), 4),
        "max_elevation": round(max(zs), 4),
        "mean_elevation": round(sum(zs) / len(zs), 4),
        "extent_diagonal": round(max_baseline, 4),
    }


def _wrap_packet(
    *,
    source_format: str,
    geodetic: dict[str, Any],
    points: list[dict[str, Any]],
    survey_class: str,
    measured_rpa_ft: float | None,
    is_route_survey: bool,
) -> dict[str, Any]:
    summary = _summarize_points(points)
    baseline_ft = (
        summary["extent_diagonal"]
        if geodetic["units"] == "ftUS"
        else summary["extent_diagonal"] * FT_PER_METER
    )
    rpa = evaluate_865_iac_1_12_7(
        survey_class=survey_class,
        baseline_distance_ft=baseline_ft,
        measured_rpa_ft=measured_rpa_ft,
        is_route_survey=is_route_survey,
    )
    body = {
        "source_format": source_format,
        "epistemic_class": "OBSERVED_FIELD_IMPORT_SCREENING",
        "seal_status": "REQUIRES_LICENSED_PLS_REVIEW",
        "human_authority_final": True,
        "geodetic_profile": geodetic,
        "summary": summary,
        "accuracy_check": rpa,
        "points": points,
    }
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {**body, "payload_sha256": digest}


def import_survey_csv(
    csv_text: str,
    *,
    crs_epsg: int = 2966,
    vertical_datum: str = "NAVD88",
    geoid_model: str = "GEOID18",
    column_order: str = "PNEZD",
    survey_class: str = "SUBURBAN",
    measured_rpa_ft: float | None = None,
    is_route_survey: bool = False,
) -> dict[str, Any]:
    """Import a PNEZD or PENZD field-survey CSV with strict geodetic & 865 IAC 1-12-7 checks."""
    geodetic = validate_geodetic_profile(crs_epsg, vertical_datum, geoid_model)
    order = (column_order or "").strip().upper()
    if order not in {"PNEZD", "PENZD"}:
        raise ValueError("column_order must be 'PNEZD' or 'PENZD'.")

    points: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    reader = csv.reader(io.StringIO(csv_text.strip()))
    for idx, row in enumerate(reader, start=1):
        if not row or all(not c.strip() for c in row):
            continue
        if len(row) < 4:
            raise ValueError(f"Row {idx} has fewer than 4 columns: {row}")
        pid = row[0].strip()
        # Skip optional header row
        if idx == 1 and re.match(r"^[a-zA-Z#]", pid):
            try:
                float(row[1])
            except ValueError:
                continue
        if pid in seen_ids:
            raise ValueError(f"Duplicate survey point ID '{pid}' at row {idx}.")
        seen_ids.add(pid)
        try:
            c1, c2, z = float(row[1]), float(row[2]), float(row[3])
        except ValueError as exc:
            raise ValueError(f"Non-numeric coordinate at row {idx}: {row}") from exc
        if not (math.isfinite(c1) and math.isfinite(c2) and math.isfinite(z)):
            raise ValueError(f"Non-finite coordinate at row {idx}.")
        northing, easting = (c1, c2) if order == "PNEZD" else (c2, c1)
        desc = row[4].strip() if len(row) >= 5 else ""
        points.append({"id": pid, "northing": northing, "easting": easting, "elevation": z, "description": desc})

    return _wrap_packet(
        source_format=f"CSV_{order}",
        geodetic=geodetic,
        points=points,
        survey_class=survey_class,
        measured_rpa_ft=measured_rpa_ft,
        is_route_survey=is_route_survey,
    )


def import_survey_landxml(
    xml_text: str,
    *,
    crs_epsg: int = 2966,
    vertical_datum: str = "NAVD88",
    geoid_model: str = "GEOID18",
    survey_class: str = "SUBURBAN",
    measured_rpa_ft: float | None = None,
    is_route_survey: bool = False,
) -> dict[str, Any]:
    """Safely import LandXML <CgPoint> survey points with strict geodetic & 865 IAC 1-12-7 checks."""
    geodetic = validate_geodetic_profile(crs_epsg, vertical_datum, geoid_model)
    if not xml_text or "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
        raise ValueError("Unsafe or empty LandXML input (DTD/ENTITY declarations rejected).")

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid LandXML syntax: {exc}") from exc

    points: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag != "CgPoint":
            continue
        pid = (elem.attrib.get("name") or elem.attrib.get("id") or f"PT_{len(points)+1}").strip()
        if pid in seen_ids:
            raise ValueError(f"Duplicate LandXML CgPoint name '{pid}'.")
        seen_ids.add(pid)
        parts = (elem.text or "").strip().split()
        if len(parts) < 3:
            raise ValueError(f"LandXML CgPoint '{pid}' must contain Northing Easting Elevation.")
        try:
            northing, easting, elev = float(parts[0]), float(parts[1]), float(parts[2])
        except ValueError as exc:
            raise ValueError(f"Non-numeric CgPoint '{pid}' coordinates.") from exc
        if not (math.isfinite(northing) and math.isfinite(easting) and math.isfinite(elev)):
            raise ValueError(f"Non-finite CgPoint '{pid}' coordinates.")
        desc = (elem.attrib.get("desc") or elem.attrib.get("code") or "").strip()
        points.append({"id": pid, "northing": northing, "easting": easting, "elevation": elev, "description": desc})

    return _wrap_packet(
        source_format="LANDXML_CGPOINT",
        geodetic=geodetic,
        points=points,
        survey_class=survey_class,
        measured_rpa_ft=measured_rpa_ft,
        is_route_survey=is_route_survey,
    )
