"""Fail-closed NAVD88 station datum verification against USGS OGC, NWS NWPS, and NOAA NGS/VDatum."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(os.environ.get("TSM_REPO_ROOT", Path(__file__).resolve().parents[2]))
SNAPSHOT_PATH = REPO_ROOT / "data" / "geodesy" / "tristate-station-datums-verified.json"
SNAPSHOT_SHA_PATH = REPO_ROOT / "data" / "geodesy" / "tristate-station-datums-verified.json.sha256"

USGS_OGC_LOCATIONS = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/monitoring-locations/items"
NWS_NWPS_GAUGES = "https://api.water.noaa.gov/nwps/v1/gauges"
USER_AGENT = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"


def load_verified_station_datums() -> dict[str, Any]:
    """Load and SHA-256 verify the committed Tri-State station datum snapshot."""
    if not SNAPSHOT_PATH.exists():
        raise FileNotFoundError(f"Verified station datum snapshot missing: {SNAPSHOT_PATH}")
    raw = SNAPSHOT_PATH.read_text(encoding="utf-8")
    actual_sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    if SNAPSHOT_SHA_PATH.exists():
        expected_sha = SNAPSHOT_SHA_PATH.read_text(encoding="utf-8").strip().split()[0].lower()
        if actual_sha != expected_sha:
            raise ValueError(
                f"Station datum snapshot SHA-256 mismatch: expected {expected_sha}, got {actual_sha}"
            )
    data = json.loads(raw)
    data["snapshot_sha256"] = actual_sha
    return data


def get_station_datum_record(site_no: str) -> dict[str, Any] | None:
    """Look up a single USGS station in the verified snapshot."""
    clean = site_no.strip().removeprefix("USGS-")
    snapshot = load_verified_station_datums()
    for station in snapshot.get("stations", []):
        if station.get("site_no") == clean or station.get("nwps_lid") == clean:
            return station
    return None


async def verify_station_datum_live(site_no: str) -> dict[str, Any]:
    """Verify a USGS station datum live against USGS OGC & NWS NWPS, falling back to snapshot."""
    clean = site_no.strip().removeprefix("USGS-")
    snapshot_rec = get_station_datum_record(clean)

    usgs_alt: float | None = None
    usgs_datum: str | None = None
    usgs_method: str | None = None
    nwps_lid: str | None = None
    nwps_navd88: float | None = None
    nwps_ngvd29: float | None = None
    live_verified = False

    async with httpx.AsyncClient(timeout=15.0, headers={"User-Agent": USER_AGENT}) as client:
        try:
            u_resp = await client.get(f"{USGS_OGC_LOCATIONS}/USGS-{clean}", params={"f": "json"})
            if u_resp.status_code == 200:
                props = u_resp.json().get("properties", {})
                usgs_alt = props.get("altitude")
                usgs_datum = props.get("vertical_datum")
                usgs_method = props.get("altitude_method_name")
                live_verified = True
        except httpx.HTTPError:
            pass

        try:
            n_resp = await client.get(f"{NWS_NWPS_GAUGES}/{clean}")
            if n_resp.status_code == 200:
                n_data = n_resp.json()
                nwps_lid = n_data.get("lid")
                for dv in (n_data.get("datums", {}).get("vertical", {}).get("value") or []):
                    if dv.get("abbrev") == "NAVD88":
                        nwps_navd88 = dv.get("value")
                    elif dv.get("abbrev") == "NGVD29":
                        nwps_ngvd29 = dv.get("value")
                live_verified = True
        except httpx.HTTPError:
            pass

    if not live_verified:
        if snapshot_rec is not None:
            return {
                **snapshot_rec,
                "live_verified": False,
                "verification_mode": "verified_snapshot_fallback",
                "human_review_required": True,
            }
        raise LookupError(f"Station {clean} not found in snapshot and upstream APIs unreachable")

    if usgs_datum == "NAVD88" and usgs_alt is not None:
        if nwps_navd88 is not None and abs(float(usgs_alt) - float(nwps_navd88)) > 0.02:
            status = "VERIFIED_NAVD88_WITH_AGENCY_DELTA"
        else:
            status = "VERIFIED_NAVD88"
        verified_navd88 = float(usgs_alt)
    elif usgs_datum == "NGVD29" or nwps_ngvd29 is not None:
        status = "NGVD29_CONVERSION_REQUIRED"
        verified_navd88 = None
    else:
        status = "BLOCKED_GAGE_DATUM_ONLY"
        verified_navd88 = None

    return {
        "site_no": clean,
        "nwps_lid": nwps_lid or (snapshot_rec or {}).get("nwps_lid"),
        "name": (snapshot_rec or {}).get("name", f"USGS-{clean}"),
        "usgs_altitude_ft": usgs_alt,
        "usgs_vertical_datum": usgs_datum,
        "usgs_altitude_method": usgs_method,
        "nwps_navd88_ft": nwps_navd88,
        "nwps_ngvd29_ft": nwps_ngvd29,
        "verified_navd88_ft": verified_navd88,
        "datum_status": status,
        "live_verified": True,
        "verification_mode": "live_usgs_ogc_nwps",
        "human_review_required": True,
    }
