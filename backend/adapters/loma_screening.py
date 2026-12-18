"""Tri-State Property Floodplain, BFE & FEMA MIP LOMA / LOMR-F Screening Adapter.

Read-only federal/state screening tool for any property in Indiana, Kentucky, or Illinois:
- FEMA NFHL MapServer (Layers 1 S_LOMR, 3 S_FIRM_Pan, 14 S_XS, 16 S_BFE, 22 S_Pol_Ar, 28 S_Fld_Haz_Ar)
- USGS EPQS v1/json (explicit units=Feet; interpolated 3DEP DEM — NEVER a certified survey!)
- Indiana DNR Best Available Floodplain (FeatureServer/0; source_dnr kept separate from FEMA NFHL)

Epistemic & Regulatory Integrity:
- Fail-closed vertical datum guard: comparisons require NAVD88.
- Never manufactures a regulatory FEMA determination, survey LAG, or LOMA approval.
- Only a licensed surveyor/PE (Elevation Certificate) and FEMA MIP make final determinations.
"""
from __future__ import annotations

import hashlib
import json
import math
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable

NFHL_BASE = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer"
EPQS_BASE = "https://epqs.nationalmap.gov/v1/json"
IDNR_BEST_AVAIL = (
    "https://gisdata.in.gov/server/rest/services/Hosted/"
    "FloodHazard_BestAvai_DNR_Water_PROD/FeatureServer/0"
)
FEMA_MIP_HOME = "https://hazards.fema.gov/femaportal/wps/portal/miphome"
FEMA_ONLINE_LOMC = "https://hazards.fema.gov/femaportal/wps/portal/OnlineLOMC"
USER_AGENT = "Tri-State-Systems-Manager/0.3 (+https://github.com/ATphobia22/Tri-State-Systems-Manager)"

# Approximate bounding box covering the IN/KY/IL Tri-State River Valley region
TRISTATE_BOUNDS = (-91.6, 36.4, -84.7, 41.8)


def _default_fetch_json(url: str, timeout_s: float = 15.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _ms_to_iso_date(ms: Any) -> str | None:
    if not isinstance(ms, (int, float)) or not math.isfinite(ms):
        return None
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")


def evaluate_loma_pathways(
    *,
    fld_zone: str | None,
    sfha_tf: str | None,
    reference_bfe_ft_navd88: float | None,
    ground_dem_ft_navd88: float | None = None,
    surveyed_lag_ft_navd88: float | None = None,
    surveyed_lfe_ft_navd88: float | None = None,
    vertical_datum: str = "NAVD88",
    on_engineered_fill: bool | None = None,
    has_engineered_flood_vents: bool | None = None,
    has_basement: bool = False,
) -> dict[str, Any]:
    """Evaluate all four FEMA MIP pathways transparently and fail-closed."""
    if (vertical_datum or "").strip().upper() != "NAVD88":
        raise ValueError(
            f"Fail-closed datum guard: LOMA screening requires NAVD88 (got '{vertical_datum}')."
        )

    zone = (fld_zone or "").strip().upper()
    in_sfha = (sfha_tf or "").strip().upper() == "T" or zone.startswith("A") or zone.startswith("V")

    active_elev = surveyed_lag_ft_navd88 if surveyed_lag_ft_navd88 is not None else ground_dem_ft_navd88
    elev_basis = (
        "SURVEYED_LAG"
        if surveyed_lag_ft_navd88 is not None
        else ("INTERPOLATED_3DEP_DEM" if ground_dem_ft_navd88 is not None else "UNAVAILABLE")
    )

    margin_ft: float | None = None
    if active_elev is not None and reference_bfe_ft_navd88 is not None:
        margin_ft = round(float(active_elev) - float(reference_bfe_ft_navd88), 3)

    if not in_sfha and zone:
        loma_status = "LIKELY_NOT_NEEDED_OUTSIDE_SFHA"
        loma_note = f"Mapped zone '{zone}' is outside the high-risk SFHA. Consider LOMA-OAS if lender questions boundary."
    elif surveyed_lag_ft_navd88 is not None and reference_bfe_ft_navd88 is not None:
        if surveyed_lag_ft_navd88 >= reference_bfe_ft_navd88:
            if on_engineered_fill is True:
                loma_status = "INELIGIBLE_USE_LOMR_F"
                loma_note = "Surveyed LAG is at/above BFE on post-FIRM engineered fill; evaluate LOMR-F instead of LOMA."
            else:
                loma_status = "POTENTIAL_LOMA_CANDIDATE"
                loma_note = (
                    f"Surveyed LAG ({surveyed_lag_ft_navd88:.2f} ft) is {margin_ft:+.2f} ft vs BFE "
                    f"({reference_bfe_ft_navd88:.2f} ft NAVD88). Confirm natural ground & submit via FEMA MIP."
                )
        else:
            loma_status = "BELOW_BFE_UNLIKELY"
            loma_note = (
                f"Surveyed LAG ({surveyed_lag_ft_navd88:.2f} ft) is {margin_ft:+.2f} ft below BFE "
                f"({reference_bfe_ft_navd88:.2f} ft NAVD88). Standard LOMA unlikely."
            )
    elif ground_dem_ft_navd88 is not None and reference_bfe_ft_navd88 is not None:
        if margin_ft is not None and margin_ft >= 0:
            loma_status = "SCREENING_PROMISING_SURVEY_REQUIRED"
            loma_note = (
                f"Interpolated 3DEP DEM ({ground_dem_ft_navd88:.2f} ft) is {margin_ft:+.2f} ft vs nearby BFE. "
                "A licensed surveyor Elevation Certificate (LAG) is REQUIRED before filing."
            )
        else:
            loma_status = "SCREENING_BELOW_BFE_SURVEY_REQUIRED"
            loma_note = (
                f"Interpolated 3DEP DEM ({ground_dem_ft_navd88:.2f} ft) is {margin_ft:+.2f} ft below nearby BFE. "
                "Standard LOMA looks unlikely at this point, though only a surveyor's LAG is authoritative."
            )
    else:
        loma_status = "INSUFFICIENT_DATA"
        loma_note = "Missing mapped BFE or elevation data. Obtain Posey/county FIS profile and Elevation Certificate."

    rr2_notes: list[str] = []
    if surveyed_lfe_ft_navd88 is not None and reference_bfe_ft_navd88 is not None:
        lfe_diff = round(float(surveyed_lfe_ft_navd88) - float(reference_bfe_ft_navd88), 2)
        rr2_notes.append(f"Lowest floor elevation vs BFE: {lfe_diff:+.2f} ft (basement={has_basement}).")
    if has_engineered_flood_vents:
        rr2_notes.append("Engineered flood vents noted — may qualify for enclosed-space Risk Rating 2.0 credit.")
    rr2_notes.append("First Floor Height, machinery elevation, and private flood quotes can lower premiums even inside Zone AE.")

    return {
        "in_sfha": in_sfha,
        "elevation_basis": elev_basis,
        "margin_vs_reference_bfe_ft": margin_ft,
        "pathways": {
            "LOMA": {
                "status": loma_status,
                "fema_fee_usd": 0,
                "note": loma_note,
                "portal_url": FEMA_ONLINE_LOMC,
            },
            "LOMR_F": {
                "eligible_to_evaluate": bool(
                    in_sfha
                    and on_engineered_fill is True
                    and active_elev is not None
                    and reference_bfe_ft_navd88 is not None
                    and active_elev >= reference_bfe_ft_navd88
                ),
                "requires_community_acknowledgment": True,
                "note": "Letter of Map Revision Based on Fill; requires community signature and FEMA review fee.",
                "portal_url": FEMA_MIP_HOME,
            },
            "RISK_RATING_2_0_EC": {
                "recommended": in_sfha,
                "notes": rr2_notes,
            },
            "LOMR": {
                "note": (
                    "To revise the effective FIRM BFE or floodplain boundary itself, a licensed PE must "
                    "submit certified H&H modeling (HEC-HMS / HEC-RAS) through FEMA MIP."
                ),
                "portal_url": FEMA_MIP_HOME,
            },
        },
    }


def screen_property_floodplain(
    *,
    lon: float,
    lat: float,
    address: str | None = None,
    state: str = "IN",
    surveyed_lag_ft_navd88: float | None = None,
    surveyed_lfe_ft_navd88: float | None = None,
    on_engineered_fill: bool | None = None,
    has_engineered_flood_vents: bool | None = None,
    has_basement: bool = False,
    parcel_sample_points: list[list[float]] | None = None,
    fetcher: Callable[[str, float], Any] | None = None,
    timeout_s: float = 15.0,
) -> dict[str, Any]:
    """Run live read-only FEMA NFHL + USGS EPQS (+ IN DNR when IN) LOMA screening."""
    if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
        raise ValueError("Invalid WGS84 coordinates")
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise ValueError("Coordinates must be finite")

    fetch_fn = fetcher or _default_fetch_json
    queried_at = datetime.now(timezone.utc).isoformat()
    errors: dict[str, str] = {}

    def safe_get(key: str, url: str) -> Any:
        try:
            return fetch_fn(url, timeout_s)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            errors[key] = str(exc)
            return None

    pt_params = {
        "geometry": f"{lon},{lat}",
        "geometryType": "esriGeometryPoint",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "returnGeometry": "false",
        "f": "json",
    }
    bbox = f"{lon - 0.015},{lat - 0.015},{lon + 0.015},{lat + 0.015}"

    # 1. FEMA NFHL Flood Hazard Zone (Layer 28)
    hz_data = safe_get("nfhl_zone", f"{NFHL_BASE}/28/query?{urllib.parse.urlencode({**pt_params, 'outFields': 'DFIRM_ID,FLD_AR_ID,FLD_ZONE,ZONE_SUBTY,SFHA_TF,STATIC_BFE,V_DATUM,SOURCE_CIT'})}")
    hz_attrs = ((hz_data or {}).get("features") or [{}])[0].get("attributes") or {}

    # 2. FEMA FIRM Panel (Layer 3)
    pan_data = safe_get("nfhl_panel", f"{NFHL_BASE}/3/query?{urllib.parse.urlencode({**pt_params, 'outFields': 'DFIRM_ID,FIRM_PAN,EFF_DATE,SCALE,PANEL_TYP'})}")
    panels = []
    for f in (pan_data or {}).get("features") or []:
        a = f.get("attributes") or {}
        panels.append({
            "dfirm_id": a.get("DFIRM_ID"),
            "firm_pan": a.get("FIRM_PAN"),
            "eff_date": _ms_to_iso_date(a.get("EFF_DATE")),
            "scale": a.get("SCALE"),
            "panel_type": a.get("PANEL_TYP"),
        })

    # 3. NFIP Community ID (Layer 22)
    pol_data = safe_get("nfhl_community", f"{NFHL_BASE}/22/query?{urllib.parse.urlencode({**pt_params, 'outFields': 'DFIRM_ID,POL_NAME1,CID,COMM_NO,ST_FIPS,CO_FIPS'})}")
    pol_attrs = ((pol_data or {}).get("features") or [{}])[0].get("attributes") or {}

    # 4. Nearby Cross-Sections (Layer 14) and BFE lines (Layer 16)
    env_params = {
        "geometry": bbox,
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "returnGeometry": "false",
        "resultRecordCount": "10",
        "f": "json",
    }
    xs_data = safe_get("nfhl_xs", f"{NFHL_BASE}/14/query?{urllib.parse.urlencode({**env_params, 'outFields': 'XS_LN_ID,WSEL_REG,LEN_UNIT,V_DATUM,SOURCE_CIT'})}")
    xs_vals = []
    for f in (xs_data or {}).get("features") or []:
        a = f.get("attributes") or {}
        if isinstance(a.get("WSEL_REG"), (int, float)) and a.get("WSEL_REG") > -9000:
            xs_vals.append({
                "xs_id": a.get("XS_LN_ID"),
                "wsel_reg_ft": float(a["WSEL_REG"]),
                "v_datum": a.get("V_DATUM"),
                "source_cit": a.get("SOURCE_CIT"),
            })

    bfe_data = safe_get("nfhl_bfe", f"{NFHL_BASE}/16/query?{urllib.parse.urlencode({**env_params, 'outFields': 'ELEV,LEN_UNIT,V_DATUM,SOURCE_CIT'})}")
    bfe_vals = []
    for f in (bfe_data or {}).get("features") or []:
        a = f.get("attributes") or {}
        if isinstance(a.get("ELEV"), (int, float)) and a.get("ELEV") > -9000:
            bfe_vals.append({
                "elev_ft": float(a["ELEV"]),
                "v_datum": a.get("V_DATUM"),
                "source_cit": a.get("SOURCE_CIT"),
            })

    # 5. Nearby active LOMRs (Layer 1)
    lomr_data = safe_get("nfhl_lomr", f"{NFHL_BASE}/1/query?{urllib.parse.urlencode({**env_params, 'outFields': 'CASE_NO,EFF_DATE,STATUS'})}")
    lomrs = [
        {
            "case_no": (f.get("attributes") or {}).get("CASE_NO"),
            "eff_date": _ms_to_iso_date((f.get("attributes") or {}).get("EFF_DATE")),
            "status": (f.get("attributes") or {}).get("STATUS"),
        }
        for f in ((lomr_data or {}).get("features") or [])
    ]

    # 6. Static BFE if present and valid (ignore -9999 sentinel)
    static_bfe = hz_attrs.get("STATIC_BFE")
    valid_static_bfe = float(static_bfe) if isinstance(static_bfe, (int, float)) and static_bfe > -9000 else None
    ref_bfe = (
        valid_static_bfe
        if valid_static_bfe is not None
        else (bfe_vals[0]["elev_ft"] if bfe_vals else (xs_vals[0]["wsel_reg_ft"] if xs_vals else None))
    )

    # 7. USGS EPQS raw elevation (explicit Feet)
    epqs = safe_get("usgs_epqs", f"{EPQS_BASE}?x={lon}&y={lat}&units=Feet&wkid=4326&includeDate=true")
    centroid_dem_ft: float | None = None
    dem_acq: str | None = None
    if isinstance(epqs, dict) and isinstance(epqs.get("value"), (int, float)) and epqs["value"] > -9000:
        centroid_dem_ft = round(float(epqs["value"]), 3)
        dem_acq = (epqs.get("attributes") or {}).get("AcquisitionDate")

    parcel_samples: list[dict[str, Any]] = []
    if parcel_sample_points:
        for pair in parcel_sample_points[:12]:
            if len(pair) == 2:
                px, py = float(pair[0]), float(pair[1])
                s = safe_get(f"epqs_{px:.5f}_{py:.5f}", f"{EPQS_BASE}?x={px}&y={py}&units=Feet&wkid=4326&includeDate=true")
                if isinstance(s, dict) and isinstance(s.get("value"), (int, float)) and s["value"] > -9000:
                    parcel_samples.append({"lon": px, "lat": py, "dem_ft": round(float(s["value"]), 3)})

    # 8. Optional Indiana DNR Best Available check
    idnr_info: dict[str, Any] | None = None
    if (state or "").strip().upper() == "IN":
        idnr_data = safe_get("indiana_dnr", f"{IDNR_BEST_AVAIL}/query?{urllib.parse.urlencode({**pt_params, 'outFields': 'objectid,dfirm_id,fld_zone,sfha_tf,static_bfe,source_dnr'})}")
        idnr_attrs = ((idnr_data or {}).get("features") or [{}])[0].get("attributes") or {}
        if idnr_attrs:
            idnr_info = {
                "objectid": idnr_attrs.get("objectid"),
                "fld_zone": idnr_attrs.get("fld_zone"),
                "source_dnr": idnr_attrs.get("source_dnr"),
                "note": "Indiana DNR Best Available is kept separate from effective FEMA FIRM authority.",
            }

    pathways = evaluate_loma_pathways(
        fld_zone=hz_attrs.get("FLD_ZONE"),
        sfha_tf=hz_attrs.get("SFHA_TF"),
        reference_bfe_ft_navd88=ref_bfe,
        ground_dem_ft_navd88=centroid_dem_ft,
        surveyed_lag_ft_navd88=surveyed_lag_ft_navd88,
        surveyed_lfe_ft_navd88=surveyed_lfe_ft_navd88,
        vertical_datum="NAVD88",
        on_engineered_fill=on_engineered_fill,
        has_engineered_flood_vents=has_engineered_flood_vents,
        has_basement=has_basement,
    )

    result: dict[str, Any] = {
        "queried_at_utc": queried_at,
        "address": address,
        "state": (state or "").strip().upper(),
        "location_wgs84": {"lon": lon, "lat": lat},
        "epistemic_class": "DERIVED_SCREENING",
        "human_authority_final": True,
        "vertical_datum": "NAVD88",
        "fema_nfhl": {
            "dfirm_id": hz_attrs.get("DFIRM_ID"),
            "fld_zone": hz_attrs.get("FLD_ZONE"),
            "sfha_tf": hz_attrs.get("SFHA_TF"),
            "static_bfe_raw": static_bfe,
            "reference_bfe_ft_navd88": ref_bfe,
            "source_cit": hz_attrs.get("SOURCE_CIT"),
            "firm_panels": panels,
            "community": {
                "name": pol_attrs.get("POL_NAME1"),
                "cid": pol_attrs.get("CID"),
                "co_fips": pol_attrs.get("CO_FIPS"),
                "st_fips": pol_attrs.get("ST_FIPS"),
            },
            "nearby_cross_sections": xs_vals,
            "nearby_bfe_lines": bfe_vals,
            "nearby_lomrs": lomrs,
        },
        "usgs_3dep_epqs": {
            "centroid_dem_ft": centroid_dem_ft,
            "acquisition_date": dem_acq,
            "warning": "Interpolated 3DEP DEM — NOT a certified survey or Lowest Adjacent Grade (LAG).",
            "parcel_samples": parcel_samples,
        },
        "indiana_dnr_best_available": idnr_info,
        "screening": pathways,
        "contacts": {
            "fema_fmix_phone": "1-877-336-2627",
            "fema_mip_home": FEMA_MIP_HOME,
            "indiana_dnr_email": "water_inquiry@dnr.IN.gov",
            "indiana_dnr_phone": "1-877-928-3755 (option 1)",
        },
        "upstream_errors": errors,
    }
    result["payload_sha256"] = hashlib.sha256(
        json.dumps(result, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return result
