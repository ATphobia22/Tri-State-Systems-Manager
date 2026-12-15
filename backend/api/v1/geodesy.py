"""FastAPI router for verified Tri-State station NAVD88/NGVD29 vertical datums."""
from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException

from backend.geodesy.datum_verification import (
    load_verified_station_datums,
    verify_station_datum_live,
)

router = APIRouter(prefix="/api/v1/geodesy", tags=["geodesy"])
_SITE_RE = re.compile(r"^[A-Za-z0-9_-]{4,24}$")


@router.get("/station-datums")
def get_station_datums() -> dict[str, Any]:
    """Return the SHA-256-verified Tri-State station NAVD88/NGVD29 datum registry."""
    try:
        snapshot = load_verified_station_datums()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "STATION_DATUM_SNAPSHOT_INVALID", "detail": str(exc)},
        ) from exc
    return {
        "ok": True,
        **snapshot,
        "authority_class": "OBSERVATION_CONTROL",
        "human_review_required": True,
    }


@router.get("/station-datums/{site_no}/verify")
async def verify_station_datum(site_no: str) -> dict[str, Any]:
    """Verify a station's NAVD88 datum live against USGS OGC + NWS NWPS (fail-closed on NGVD29-only)."""
    if not _SITE_RE.fullmatch(site_no):
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_SITE_NO", "detail": "site_no must match ^[A-Za-z0-9_-]{4,24}$"},
        )
    try:
        result = await verify_station_datum_live(site_no)
    except LookupError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "STATION_NOT_FOUND", "detail": str(exc)},
        ) from exc
    return {
        "ok": True,
        **result,
        "authority_class": "OBSERVATION_CONTROL",
    }
