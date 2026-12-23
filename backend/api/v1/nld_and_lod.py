"""FastAPI router for USACE NLD2 levees and OGC CityJSON 2.0 LOD0-LOD4 conversion."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.adapters.indiana_dnr_best_available import evaluate_efara_triage, query_idnr_best_available_bbox
from backend.adapters.loma_screening import screen_property_floodplain
from backend.engineering.ec_pdf_parser import parse_ec_text
from backend.engineering.survey_importer import import_survey_csv, import_survey_landxml
from backend.engineering.floodplain_pe_suite import (
    compute_mannings_channel,
    compute_rational_peak,
    compute_scs_cn_runoff,
    evaluate_elevation_certificate,
    evaluate_rr2_readiness,
    get_pe_pls_standards_registry,
)
from backend.adapters.nld_levee_adapter import query_nld_systems
from backend.converters.cityjson_roundtrip import validate_cityjson_roundtrip
from backend.converters.lod_converter import LOD_SPECIFICATION_MATRIX, convert_building_to_cityjson
from backend.engineering.flood_watch_and_grants import (
    evaluate_flood_watch_thresholds,
    evaluate_mitigation_grant_readiness,
)
from backend.engineering.rpa_certification_report import build_certification_packet
from backend.engineering.financial_audit_guard import (
    build_financial_evidence_envelope,
    evaluate_bcr_sensitivity,
    evaluate_cost_escalation,
    evaluate_funding_and_deadline_integrity,
    evaluate_rate_benchmark_sanity,
    evaluate_sffas42_deferred_maintenance,
)
from backend.engineering.platform_readiness_ledger import (
    evaluate_canvas_render_receipt,
    evaluate_promotion_gate,
    get_platform_readiness_ledger,
)
from backend.engineering.godfirst_ecosystem_hub import (
    build_in_toto_provenance_statement,
    evaluate_community_first_priority,
    get_community_lifelines_directory,
    get_ecosystem_registry,
)
from backend.engineering.federal_hydrology_stats import (
    compute_expected_annual_damage,
    compute_lp3_flood_frequency,
    get_ehydro_bathymetry_reference,
)
from backend.geodesy.county_provenance_catalog import get_county_provenance_catalog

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


class ElevationCertificateRequest(BaseModel):
    bfe_ft_navd88: float
    lag_ft_navd88: float
    lfe_ft_navd88: float
    vertical_datum: str = Field(default="NAVD88")
    freeboard_required_ft: float = Field(default=2.0, ge=0.0)
    enclosed_area_sqft: float | None = Field(default=None, ge=0.0)
    opening_count: int | None = Field(default=None, ge=0)
    net_open_area_sqin: float | None = Field(default=None, ge=0.0)
    max_opening_bottom_above_grade_ft: float | None = None
    has_basement: bool = False


class ManningsChannelRequest(BaseModel):
    bottom_width_ft: float = Field(..., gt=0.0)
    side_slope_z: float = Field(default=0.0, ge=0.0)
    depth_ft: float | None = Field(default=None, gt=0.0)
    target_discharge_cfs: float | None = Field(default=None, gt=0.0)
    slope_ft_per_ft: float = Field(..., gt=0.0)
    mannings_n: float = Field(..., gt=0.0)


class RationalPeakRequest(BaseModel):
    runoff_coeff_c: float = Field(..., gt=0.0, le=1.0)
    intensity_in_hr: float = Field(..., gt=0.0)
    area_acres: float = Field(..., gt=0.0)


class ScsCnRunoffRequest(BaseModel):
    precipitation_in: float = Field(..., ge=0.0)
    curve_number: float = Field(..., ge=30.0, le=100.0)
    area_acres: float | None = Field(default=None, ge=0.0)


class Rr2ReadinessRequest(BaseModel):
    has_elevation_certificate: bool
    first_floor_height_ft: float | None = None
    machinery_above_bfe: bool | None = None
    has_compliant_tb1_vents: bool | None = None
    loma_eligible: bool = False
    in_sfha: bool = True


@router.get("/engineering/standards")
def get_engineering_standards() -> dict[str, Any]:
    """Return verified FEMA, Indiana PLS/PE, NRCS TR-55, and geodetic standards."""
    return get_pe_pls_standards_registry()


@router.post("/engineering/elevation-certificate")
def post_elevation_certificate(payload: ElevationCertificateRequest) -> dict[str, Any]:
    """Compute FEMA EC geometry, freeboard, and 44 CFR 60.3(c)(5) / TB-1 opening checks."""
    try:
        return evaluate_elevation_certificate(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/engineering/mannings-channel")
def post_mannings_channel(payload: ManningsChannelRequest) -> dict[str, Any]:
    """Open-channel Manning's equation & bisection normal-depth solver (US customary)."""
    try:
        return compute_mannings_channel(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/engineering/rational-peak")
def post_rational_peak(payload: RationalPeakRequest) -> dict[str, Any]:
    """Rational Method peak discharge (Q = C * i * A, cfs)."""
    try:
        return compute_rational_peak(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/engineering/scs-cn-runoff")
def post_scs_cn_runoff(payload: ScsCnRunoffRequest) -> dict[str, Any]:
    """NRCS/SCS TR-55 Curve Number runoff depth (in) and volume (acre-ft)."""
    try:
        return compute_scs_cn_runoff(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/engineering/rr2-readiness")
def post_rr2_readiness(payload: Rr2ReadinessRequest) -> dict[str, Any]:
    """Transparent NFIP Risk Rating 2.0 readiness checklist (no fabricated dollar quotes)."""
    return evaluate_rr2_readiness(**payload.model_dump())


class SurveyCsvImportRequest(BaseModel):
    csv_text: str = Field(..., min_length=1)
    crs_epsg: int = Field(default=2966)
    vertical_datum: str = Field(default="NAVD88")
    geoid_model: str = Field(default="GEOID18")
    column_order: str = Field(default="PNEZD")
    survey_class: str = Field(default="SUBURBAN")
    measured_rpa_ft: float | None = Field(default=None, ge=0.0)
    is_route_survey: bool = False


class SurveyLandXmlImportRequest(BaseModel):
    xml_text: str = Field(..., min_length=1)
    crs_epsg: int = Field(default=2966)
    vertical_datum: str = Field(default="NAVD88")
    geoid_model: str = Field(default="GEOID18")
    survey_class: str = Field(default="SUBURBAN")
    measured_rpa_ft: float | None = Field(default=None, ge=0.0)
    is_route_survey: bool = False


@router.post("/survey/import-csv")
def post_survey_import_csv(payload: SurveyCsvImportRequest) -> dict[str, Any]:
    """Import PNEZD/PENZD field-survey CSV with EPSG:2966/26916 + NAVD88/GEOID18 + 865 IAC 1-12-7 checks."""
    try:
        return import_survey_csv(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/survey/import-landxml")
def post_survey_import_landxml(payload: SurveyLandXmlImportRequest) -> dict[str, Any]:
    """Safely import LandXML CgPoint survey data with EPSG:2966/26916 + NAVD88/GEOID18 + 865 IAC 1-12-7 checks."""
    try:
        return import_survey_landxml(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class EcTextParseRequest(BaseModel):
    ec_text: str = Field(..., min_length=1)
    freeboard_required_ft: float = Field(default=2.0, ge=0.0)
    has_basement: bool = False


@router.post("/survey/parse-ec-text")
def post_survey_parse_ec_text(payload: EcTextParseRequest) -> dict[str, Any]:
    """Extract FEMA Elevation Certificate fields from text and cross-check TB-1 / freeboard."""
    try:
        return parse_ec_text(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class CertificationPacketRequest(BaseModel):
    project_name: str = Field(..., min_length=1, max_length=200)
    county: str = Field(..., min_length=1, max_length=100)
    state: str = Field(default="IN", min_length=2, max_length=2)
    parcel_id: str | None = None
    crs_epsg: int = Field(default=2966)
    vertical_datum: str = Field(default="NAVD88")
    geoid_model: str = Field(default="GEOID18")
    survey_class: str = Field(default="SUBURBAN")
    baseline_distance_ft: float = Field(default=500.0, ge=0.0)
    measured_rpa_ft: float | None = Field(default=None, ge=0.0)
    is_route_survey: bool = False
    survey_point_count: int = Field(default=0, ge=0)
    survey_import_sha256: str | None = None
    ec_check_summary: dict[str, Any] | None = None
    floodplain_screening_summary: dict[str, Any] | None = None
    no_rise_summary: dict[str, Any] | None = None


@router.post("/survey/certification-packet")
def post_survey_certification_packet(payload: CertificationPacketRequest) -> dict[str, Any]:
    """Generate unsealed Indiana 865 IAC 1-12-7 RPA JSON, Markdown, and Typst certification packet."""
    try:
        return build_certification_packet(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/geodesy/county-provenance-catalog")
def get_geodesy_county_provenance_catalog(
    state: str | None = Query(default=None, min_length=2, max_length=2),
) -> dict[str, Any]:
    """Return eight-county Tri-State (IN/KY/IL) CRS, datum, epoch, and provenance catalog."""
    try:
        return get_county_provenance_catalog(state_filter=state)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class CityJsonRoundtripRequest(BaseModel):
    cityjson_doc: dict[str, Any]


@router.post("/converters/cityjson-roundtrip")
def post_cityjson_roundtrip(payload: CityJsonRoundtripRequest) -> dict[str, Any]:
    """Validate CityJSON 2.0.x <-> CityGML 3.0 round-trip integrity and CRS/vertex bounds."""
    try:
        return validate_cityjson_roundtrip(payload.cityjson_doc)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class FloodWatchEvaluateRequest(BaseModel):
    station_id: str = Field(..., min_length=1, max_length=64)
    observed_stage_ft: float
    observed_datum: str = Field(default="NAVD88")
    observed_at_utc: str = Field(..., min_length=10)
    threshold_datum: str = Field(default="NAVD88")
    action_stage_ft: float | None = None
    minor_flood_ft: float | None = None
    moderate_flood_ft: float | None = None
    major_flood_ft: float | None = None
    max_age_minutes: int = Field(default=120, ge=1)
    now_utc: str | None = None


@router.post("/resilience/flood-watch-evaluate")
def post_flood_watch_evaluate(payload: FloodWatchEvaluateRequest) -> dict[str, Any]:
    """Classify gauge stage against flood thresholds with fail-closed datum and staleness checks."""
    try:
        return evaluate_flood_watch_thresholds(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class MitigationGrantReadinessRequest(BaseModel):
    community_name: str = Field(..., min_length=1, max_length=160)
    nfip_participating: bool
    has_active_hmp: bool
    has_elevation_certificate: bool
    has_bca_inputs: bool
    has_ehp_screening: bool
    has_local_cost_share_plan: bool
    is_repetitive_loss_property: bool = False
    is_severe_repetitive_loss: bool = False


@router.post("/resilience/mitigation-grant-readiness")
def post_mitigation_grant_readiness(payload: MitigationGrantReadinessRequest) -> dict[str, Any]:
    """Evaluate FEMA FMA / HMGP / BRIC mitigation grant readiness checklist."""
    try:
        return evaluate_mitigation_grant_readiness(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class BcrSensitivityRequest(BaseModel):
    project_name: str = Field(..., min_length=1, max_length=200)
    annual_benefits_usd: float = Field(..., ge=0.0)
    annual_costs_usd: float = Field(..., ge=0.0)
    analysis_horizon_years: int = Field(default=50, ge=1)
    discount_rates: list[float] | None = None
    upfront_cost_usd: float = Field(default=0.0, ge=0.0)
    includes_stable_or_declining_scenario: bool = False
    uses_assumed_one_to_one_mitigation_offset: bool = False
    agency_claimed_bcr: float | None = Field(default=None, ge=0.0)


@router.post("/audit/bcr-sensitivity")
def post_audit_bcr_sensitivity(payload: BcrSensitivityRequest) -> dict[str, Any]:
    """Multi-rate BCR stress test flagging discount-rate sensitivity and 1:1 mitigation offsets."""
    try:
        return evaluate_bcr_sensitivity(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class CostEscalationRequest(BaseModel):
    project_name: str = Field(..., min_length=1, max_length=200)
    original_authorized_cost_usd: float = Field(..., gt=0.0)
    current_estimated_cost_usd: float = Field(..., ge=0.0)
    original_completion_year: int
    current_completion_year: int
    incremental_funding_penalty_usd: float = Field(default=0.0, ge=0.0)
    foregone_interest_usd: float = Field(default=0.0, ge=0.0)
    excluded_liabilities: list[str] | None = None
    cap_multiplier: float = Field(default=1.20, gt=0.0)


@router.post("/audit/cost-escalation")
def post_audit_cost_escalation(payload: CostEscalationRequest) -> dict[str, Any]:
    """Track cost growth, schedule slip, foregone interest, and excluded liabilities."""
    try:
        return evaluate_cost_escalation(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class Sffas42DeferredMaintenanceRequest(BaseModel):
    entity_name: str = Field(..., min_length=1, max_length=200)
    fiscal_year: int
    beginning_balance_usd: float | None = None
    ending_balance_usd: float | None = None
    asset_level_disaggregated: bool
    documents_fix_as_fail_backlog: bool
    reported_portfolio_total_only: bool = False


@router.post("/audit/sffas42-deferred-maintenance")
def post_audit_sffas42(payload: Sffas42DeferredMaintenanceRequest) -> dict[str, Any]:
    """Validate deferred maintenance reporting against SFFAS 42 and GAO-19-20."""
    try:
        return evaluate_sffas42_deferred_maintenance(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class RateBenchmarkRequest(BaseModel):
    commodity_or_line_item: str = Field(..., min_length=1, max_length=160)
    agency_assumed_rate: float = Field(..., ge=0.0)
    independent_benchmark_rate: float = Field(..., gt=0.0)
    benchmark_source: str = Field(..., min_length=1, max_length=240)
    unit_label: str = Field(default="USD/ton")
    divergence_threshold_pct: float = Field(default=15.0, ge=0.0)
    alternative_modes_evaluated: bool = True


@router.post("/audit/rate-benchmark")
def post_audit_rate_benchmark(payload: RateBenchmarkRequest) -> dict[str, Any]:
    """Cross-check agency-assumed unit or transport rates against independent public benchmarks."""
    try:
        return evaluate_rate_benchmark_sanity(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class FinancialEvidenceEnvelopeRequest(BaseModel):
    claim_id: str = Field(..., min_length=1, max_length=80)
    claim_summary: str = Field(..., min_length=1, max_length=400)
    source_url: str = Field(..., min_length=1, max_length=500)
    source_sha256: str = Field(..., min_length=1, max_length=128)
    retrieved_at_utc: str = Field(..., min_length=10)
    access_status: str = Field(default="OBSERVED")
    conflicting_audit_sources: list[str] | None = None


@router.post("/audit/evidence-envelope")
def post_audit_evidence_envelope(payload: FinancialEvidenceEnvelopeRequest) -> dict[str, Any]:
    """Wrap a financial claim in an immutable SHA-256 evidence envelope with conflict links."""
    try:
        return build_financial_evidence_envelope(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class FundingDeadlineIntegrityRequest(BaseModel):
    program_or_contract_name: str = Field(..., min_length=1, max_length=200)
    labeled_status: str = Field(..., min_length=1, max_length=40)
    deadline_date_iso: str | None = None
    reference_date_iso: str | None = None
    funding_classification: str = Field(default="ILLUSTRATIVE_DRAFT")
    contract_obligation_usd: float = Field(default=0.0, ge=0.0)
    available_appropriation_usd: float = Field(default=0.0, ge=0.0)


@router.post("/audit/funding-deadline-integrity")
def post_audit_funding_deadline(payload: FundingDeadlineIntegrityRequest) -> dict[str, Any]:
    """Check deadline drift, draft-vs-committed labels, and Antideficiency Act exposure."""
    try:
        return evaluate_funding_and_deadline_integrity(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class Lp3FrequencyRequest(BaseModel):
    station_label: str = Field(..., min_length=1, max_length=200)
    annual_peaks_cfs: list[float] = Field(..., min_length=10)
    return_periods_yr: list[int] | None = None
    override_skew: float | None = None
    flow_unit: str = Field(default="cfs")


@router.post("/hydrology/lp3-frequency")
def post_hydrology_lp3(payload: Lp3FrequencyRequest) -> dict[str, Any]:
    """USGS Bulletin 17C screening LP3 flood-frequency analysis (Wilson-Hilferty approx.)."""
    try:
        return compute_lp3_flood_frequency(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class ExpectedAnnualDamageRequest(BaseModel):
    study_name: str = Field(..., min_length=1, max_length=200)
    without_project_curve: list[dict[str, float]] = Field(..., min_length=2)
    with_project_curve: list[dict[str, float]] | None = None


@router.post("/hydrology/expected-annual-damage")
def post_hydrology_ead(payload: ExpectedAnnualDamageRequest) -> dict[str, Any]:
    """USACE EM 1110-2-1619 / HEC-FDA trapezoidal Expected Annual Damage (EAD) integration."""
    try:
        return compute_expected_annual_damage(**payload.model_dump())
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/hydrology/ehydro-reference")
def get_hydrology_ehydro_reference() -> dict[str, Any]:
    """Canonical USACE eHydro & National Channel Framework bathymetry separation metadata."""
    return get_ehydro_bathymetry_reference()


@router.get("/ecosystem/registry")
def get_ecosystem_registry_endpoint() -> dict[str, Any]:
    """Return the verified 7-repository Tri-State ecosystem registry and SPDX license boundaries."""
    return get_ecosystem_registry()


@router.get("/ecosystem/community-lifelines")
def get_community_lifelines_endpoint() -> dict[str, Any]:
    """Return verified emergency lifelines (911/988/211) and Tri-State community anchor metadata."""
    return get_community_lifelines_directory()


class CommunityFirstCheckRequest(BaseModel):
    action_title: str = Field(..., min_length=1, max_length=240)
    preserves_human_life_safety: bool
    protects_children_and_vulnerable: bool
    honest_no_deception: bool
    zero_dark_patterns: bool
    open_public_verification: bool
    estimated_financial_benefit_usd: float = Field(0.0, ge=0.0)
    election_cycle_pressure: bool = False
    convenience_shortcut: bool = False
    reviewer_role: str = Field("Human Community / Licensed Authority", max_length=160)


@router.post("/governance/community-first-check")
def post_community_first_check(payload: CommunityFirstCheckRequest) -> dict[str, Any]:
    """Fail-closed God-First / Lives-Before-Money-and-Elections governance screening gate."""
    try:
        return evaluate_community_first_priority(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class ProvenanceStatementRequest(BaseModel):
    subject_name: str = Field(..., min_length=1, max_length=240)
    sha256_digest: str = Field(..., min_length=64, max_length=64)
    source_repo: str = Field("https://github.com/ATphobia22/Tri-State-Systems-Manager", max_length=300)
    source_commit: str = Field("HEAD", max_length=80)
    builder_id: str = Field("https://github.com/ATphobia22/Tri-State-Systems-Manager/actions", max_length=300)
    license_spdx: str = Field("MIT", max_length=80)
    epistemic_status: str = Field("COMPUTED_UNCERTIFIED", max_length=80)


@router.post("/governance/provenance-statement")
def post_provenance_statement(payload: ProvenanceStatementRequest) -> dict[str, Any]:
    """Generate a deterministic in-toto v1 / SLSA v1 provenance statement."""
    try:
        return build_in_toto_provenance_statement(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/readiness/ledger")
def get_readiness_ledger_endpoint() -> dict[str, Any]:
    """Return the canonical 6-subsystem maturity ledger and independent finding statuses."""
    return get_platform_readiness_ledger()


class PromotionGateRequest(BaseModel):
    subsystem_id: str = Field(..., min_length=1, max_length=120)
    target_state: str = Field(..., min_length=1, max_length=40)
    evidence_refs: list[str] = Field(default_factory=list)
    human_reviewed: bool = False
    is_config_only_check: bool = False


@router.post("/readiness/promotion-gate")
def post_promotion_gate(payload: PromotionGateRequest) -> dict[str, Any]:
    """Fail-closed gate blocking promotion to Operational without evidence & human review."""
    try:
        return evaluate_promotion_gate(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class CanvasRenderReceiptRequest(BaseModel):
    route: str = Field(..., min_length=1, max_length=120)
    canvas_width: int = Field(..., ge=0)
    canvas_height: int = Field(..., ge=0)
    non_background_pixel_ratio: float = Field(..., ge=0.0, le=1.0)
    dom_controls_present: bool
    min_non_background_ratio: float = Field(0.05, gt=0.0, le=1.0)


@router.post("/readiness/canvas-receipt")
def post_canvas_render_receipt(payload: CanvasRenderReceiptRequest) -> dict[str, Any]:
    """Fail-closed pixel acceptance check preventing blank-canvas false passes (#705)."""
    try:
        return evaluate_canvas_render_receipt(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
