"""Read-only Indiana DNR Best Available Floodplain (FeatureServer/0) adapter.

Live ArcGIS REST Endpoint (verified 2026-12-17):
https://gisdata.in.gov/server/rest/services/Hosted/FloodHazard_BestAvai_DNR_Water_PROD/FeatureServer/0

Authority separation:
- Native CRS: EPSG:26916 (NAD83 / UTM Zone 16N, meters). Query outputs WGS84 GeoJSON when outSR=4326.
- Features with source_dnr in {"IDNR_MR", "IDNR_ZONEA"} are state planning/best-available studies
  and do NOT constitute effective federal FEMA FIRM/NFHL regulatory determinations.
"""
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable

IDNR_BEST_AVAIL_URL = (
    "https://gisdata.in.gov/server/rest/services/Hosted/"
    "FloodHazard_BestAvai_DNR_Water_PROD/FeatureServer/0"
)
USER_AGENT = "Tri-State-Systems-Manager/0.3 (+https://github.com/ATphobia22/Tri-State-Systems-Manager)"


def classify_idnr_source(source_dnr: str | None) -> str:
    """Distinguish FEMA NFHL reference features from IDNR state best-available studies."""
    code = (source_dnr or "").upper().strip()
    if code == "NFHL":
        return "FEMA_NFHL_REFERENCE"
    if code in {"IDNR_MR", "IDNR_ZONEA"}:
        return "STATE_BEST_AVAILABLE_PLANNING_ONLY"
    return "UNVERIFIED_SOURCE"


def _default_fetch_json(url: str, timeout_s: float = 12.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/geo+json, application/json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def query_idnr_best_available_bbox(
    min_lon: float,
    min_lat: float,
    max_lon: float,
    max_lat: float,
    limit: int = 100,
    timeout_s: float = 12.0,
    fetcher: Callable[[str, float], Any] | None = None,
) -> dict[str, Any]:
    """Query IDNR Best Available Floodplain polygons intersecting a WGS84 bounding box."""
    if not (min_lon < max_lon and min_lat < max_lat):
        raise ValueError("Invalid bounding box: require min_lon < max_lon and min_lat < max_lat")
    capped_limit = max(1, min(int(limit), 2000))

    params = {
        "where": "1=1",
        "geometry": f"{min_lon},{min_lat},{max_lon},{max_lat}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "outSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "objectid,dfirm_id,fld_zone,zone_subty,sfha_tf,static_bfe,v_datum,source_dnr",
        "resultRecordCount": str(capped_limit),
        "f": "geojson",
    }
    url = f"{IDNR_BEST_AVAIL_URL}/query?{urllib.parse.urlencode(params)}"
    fetch_fn = fetcher or _default_fetch_json
    queried_at = datetime.now(timezone.utc).isoformat()

    try:
        data = fetch_fn(url, timeout_s)
        raw_features = data.get("features", []) if isinstance(data, dict) else []
        enriched: list[dict[str, Any]] = []
        for feat in raw_features:
            if not isinstance(feat, dict):
                continue
            props = dict(feat.get("properties") or {})
            props["tsm_authority_class"] = classify_idnr_source(props.get("source_dnr"))
            props["tsm_epistemic_class"] = "OBSERVED"
            enriched.append({**feat, "properties": props})

        result: dict[str, Any] = {
            "status": "OK",
            "source_agency": "Indiana DNR Division of Water / IGIO",
            "source_url": url,
            "queried_at_utc": queried_at,
            "count": len(enriched),
            "features": enriched,
            "regulatory_notice": (
                "State Best Available floodplain data are kept separate from effective FEMA FIRM/NFHL "
                "authority (see Indiana SEA 242 / HEA 1401)."
            ),
            "human_authority_final": True,
        }
        result["payload_sha256"] = hashlib.sha256(
            json.dumps(result, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return result
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        result = {
            "status": "SOURCE_UNAVAILABLE",
            "source_agency": "Indiana DNR Division of Water / IGIO",
            "source_url": url,
            "queried_at_utc": queried_at,
            "count": 0,
            "features": [],
            "error": str(exc),
            "epistemic_class": "UNAVAILABLE",
            "human_authority_final": True,
        }
        result["payload_sha256"] = hashlib.sha256(
            json.dumps(result, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return result


def evaluate_efara_triage(
    *,
    lowest_floor_ft: float,
    bfe_ft: float | None = None,
    vertical_datum: str = "NAVD88",
    source_dnr: str | None = None,
    nearest_fep_same_stream: bool = True,
    has_delineated_floodway: bool = True,
    has_mapped_floodplain: bool = True,
    in_other_stream_floodplain_without_floodway: bool = False,
    upstream_drainage_sqmi: float | None = None,
    fld_zone: str | None = None,
    freeboard_required_ft: float = 2.0,
    has_basement: bool = False,
    map_scale: int = 12000,
) -> dict[str, Any]:
    """Fail-closed Indiana DNR INFIP 2.0 eFARA & freeboard screening helper.

    Derived from Indiana DNR Division of Water INFIP 2.0 Presentation & Quick Guide
    (portal.pdf, Sept 2022) and Indiana statutory context (IC 14-28-1, SEA 242).
    """
    import math

    if not isinstance(lowest_floor_ft, (int, float)) or not math.isfinite(lowest_floor_ft):
        raise ValueError("lowest_floor_ft must be a finite number")
    if bfe_ft is not None and (not isinstance(bfe_ft, (int, float)) or not math.isfinite(bfe_ft)):
        raise ValueError("bfe_ft must be a finite number when provided")
    if not isinstance(freeboard_required_ft, (int, float)) or not math.isfinite(freeboard_required_ft) or freeboard_required_ft < 0:
        raise ValueError("freeboard_required_ft must be a finite non-negative number")
    if map_scale not in {6000, 12000, 24000}:
        raise ValueError("map_scale must be one of 6000, 12000, or 24000 (INFIP 2.0 options)")

    datum_norm = (vertical_datum or "").strip().upper()
    if datum_norm != "NAVD88":
        raise ValueError(
            f"Fail-closed datum guard: eFARA screening requires NAVD88 (got '{vertical_datum}'). "
            "Convert elevations explicitly before screening."
        )

    dnr_review_triggers: list[str] = []
    if bfe_ft is None:
        dnr_review_triggers.append("BFE_UNAVAILABLE_ON_PAGE_1")
    if not nearest_fep_same_stream:
        dnr_review_triggers.append("NEAREST_FEP_DIFFERENT_STREAM")
    if not has_delineated_floodway:
        dnr_review_triggers.append("NO_DELINEATED_FLOODWAY")
    if not has_mapped_floodplain:
        dnr_review_triggers.append("STREAM_HAS_NO_MAPPED_FLOODPLAIN")
    if in_other_stream_floodplain_without_floodway:
        dnr_review_triggers.append("OTHER_STREAM_FLOODPLAIN_WITHOUT_OWN_FLOODWAY")

    zone_norm = (fld_zone or "").strip().upper()
    fara_triggers: list[str] = []
    if zone_norm == "A" or zone_norm.startswith("ZONE A"):
        fara_triggers.append("ZONE_A_AREA")
    if not has_mapped_floodplain:
        fara_triggers.append("UNMAPPED_FLOOD_PRONE_AREA")
    if upstream_drainage_sqmi is not None and math.isfinite(upstream_drainage_sqmi) and upstream_drainage_sqmi > 1.0:
        fara_triggers.append("UPSTREAM_DRAINAGE_OVER_1_SQMI")

    freeboard_margin_ft: float | None = None
    meets_freeboard: bool | None = None
    if bfe_ft is not None:
        freeboard_margin_ft = round(float(lowest_floor_ft) - float(bfe_ft), 3)
        meets_freeboard = freeboard_margin_ft >= float(freeboard_required_ft)

    authority_class = classify_idnr_source(source_dnr)
    result: dict[str, Any] = {
        "epistemic_class": "DERIVED",
        "human_authority_final": True,
        "authority_class": authority_class,
        "vertical_datum": "NAVD88",
        "map_scale": map_scale,
        "lowest_floor_ft_navd88": float(lowest_floor_ft),
        "bfe_ft_navd88": float(bfe_ft) if bfe_ft is not None else None,
        "has_basement_note": (
            "Basement counts as lowest floor for local freeboard screening." if has_basement else None
        ),
        "freeboard_required_ft": float(freeboard_required_ft),
        "freeboard_margin_ft": freeboard_margin_ft,
        "meets_freeboard_screening": meets_freeboard,
        "requires_dnr_staff_review": len(dnr_review_triggers) > 0,
        "dnr_staff_review_triggers": dnr_review_triggers,
        "fara_recommended": len(fara_triggers) > 0,
        "fara_triggers": fara_triggers,
        "insurance_notice": (
            "ONLY the currently effective FEMA FIRM/NFHL governs mandatory flood insurance. "
            "Indiana DNR Best Available Floodplain Layer (BAFL) does NOT relieve mandatory coverage."
        ),
        "contacts": {
            "indiana_dnr_water_email": "water_inquiry@dnr.IN.gov",
            "indiana_dnr_infip_email": "infipinquiry@dnr.IN.gov",
            "indiana_dnr_phone": "1-877-928-3755 (option 1) / 317-232-4160",
            "fema_loma_oas_phone": "1-877-336-2627",
            "usace_louisville_regulatory_phone": "(502) 315-6686",
        },
        "source_reference": "https://www.inafsm.org/assets/Conference/2022/portal.pdf",
    }
    result["payload_sha256"] = hashlib.sha256(
        json.dumps(result, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return result
