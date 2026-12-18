"""FastAPI router for USACE NLD2 levees and OGC CityJSON 2.0 LOD0-LOD4 conversion."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.adapters.indiana_dnr_best_available import evaluate_efara_triage, query_idnr_best_available_bbox
from backend.adapters.loma_screening import screen_property_floodplain
from backend.adapters.nld_levee_adapter import query_nld_systems
from backend.converters.lod_converter import LOD_SPECIFICATION_MATRIX, convert_building_to_cityjson

router = APIRouter(prefix="/api/v1", tags=["nld-and-lod"])


class CityJsonLodRequest(BaseModel):
    building_id: str = Field(..., min_length=1, max_length=128)
    footprint_xy: list[list[float]] = Field(..., min_length=3)
    base_elevation_ft: float
    roof_height_ft: float | None = None
    target_lod: str = Field(default="1", pattern=r"^[0-4]$")
    crs_epsg: int = Field(default=2966)
    height_provenance: str = Field(default="DERIVED_SCREENING")
    roof_type: str = Field(default="flat")


@router.get("/nld/levees")
def get_nld_levees(
    state: str = Query(default="IN", min_length=2, max_length=2),
    county: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> dict[str, Any]:
    """Query public USACE National Levee Database (NLD2) systems read-only."""
    try:
        return query_nld_systems(state=state, county=county, query_text=q)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/lod/spec")
def get_lod_specification() -> dict[str, Any]:
    """Return canonical OGC CityGML 3.0 / CityJSON 2.0 LOD0-LOD4 specification matrix."""
    return {
        "standard": "OGC CityGML 3.0 / CityJSON 2.0.2 / 3D Tiles 1.1",
        "references": [
            "https://www.ogc.org/standards/citygml/",
            "https://www.cityjson.org/specs/",
            "https://docs.ogc.org/cs/22-025r4/22-025r4.html",
        ],
        "levels": LOD_SPECIFICATION_MATRIX,
    }


@router.post("/converters/cityjson-lod")
def convert_cityjson_lod(payload: CityJsonLodRequest) -> dict[str, Any]:
    """Convert a footprint + elevation record into a CityJSON 2.0 LOD0-LOD4 object."""
    try:
        return convert_building_to_cityjson(
            building_id=payload.building_id,
            footprint_xy=payload.footprint_xy,
            base_elevation_ft=payload.base_elevation_ft,
            roof_height_ft=payload.roof_height_ft,
            target_lod=payload.target_lod,
            crs_epsg=payload.crs_epsg,
            height_provenance=payload.height_provenance,
            roof_type=payload.roof_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/indiana-dnr/best-available")
def get_indiana_dnr_best_available(
    min_lon: float = Query(...),
    min_lat: float = Query(...),
    max_lon: float = Query(...),
    max_lat: float = Query(...),
    limit: int = Query(default=100, ge=1, le=2000),
) -> dict[str, Any]:
    """Query Indiana DNR Best Available Floodplain polygons read-only (EPSG:26916 -> GeoJSON)."""
    try:
        return query_idnr_best_available_bbox(
            min_lon=min_lon,
            min_lat=min_lat,
            max_lon=max_lon,
            max_lat=max_lat,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class EfaraTriageRequest(BaseModel):
    lowest_floor_ft: float
    bfe_ft: float | None = None
    vertical_datum: str = Field(default="NAVD88")
    source_dnr: str | None = None
    nearest_fep_same_stream: bool = True
    has_delineated_floodway: bool = True
    has_mapped_floodplain: bool = True
    in_other_stream_floodplain_without_floodway: bool = False
    upstream_drainage_sqmi: float | None = None
    fld_zone: str | None = None
    freeboard_required_ft: float = Field(default=2.0, ge=0.0)
    has_basement: bool = False
    map_scale: int = Field(default=12000)


@router.post("/indiana-dnr/efara-triage")
def post_indiana_dnr_efara_triage(payload: EfaraTriageRequest) -> dict[str, Any]:
    """Fail-closed INFIP 2.0 eFARA & freeboard screening (requires NAVD88)."""
    try:
        return evaluate_efara_triage(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class LomaScreeningRequest(BaseModel):
    lon: float = Field(..., ge=-180.0, le=180.0)
    lat: float = Field(..., ge=-90.0, le=90.0)
    address: str | None = None
    state: str = Field(default="IN", min_length=2, max_length=2)
    surveyed_lag_ft_navd88: float | None = None
    surveyed_lfe_ft_navd88: float | None = None
    on_engineered_fill: bool | None = None
    has_engineered_flood_vents: bool | None = None
    has_basement: bool = False
    parcel_sample_points: list[list[float]] | None = None


@router.post("/floodplain/loma-screening")
def post_floodplain_loma_screening(payload: LomaScreeningRequest) -> dict[str, Any]:
    """Run live FEMA NFHL + USGS EPQS (+ IN DNR when IN) LOMA/LOMR-F/RR2.0 screening."""
    try:
        return screen_property_floodplain(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
