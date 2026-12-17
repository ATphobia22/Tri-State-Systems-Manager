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
