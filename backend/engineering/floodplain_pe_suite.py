"""Licensed Surveyor (PLS), Professional Engineer (PE) & FEMA MIP Calculation Suite.

Implements verifiable, open-source civil engineering, hydrology, hydraulics, and FEMA NFIP
compliance screening primitives (zero stubs, zero proprietary paywalls):
- FEMA Elevation Certificate (EC) geometry & 44 CFR 60.3(c)(5) / Technical Bulletin 1 flood openings
- Open-channel hydraulics: Manning's equation, Froude number & bisection normal-depth solver
- Hydrology: Rational Method (Q = C*i*A) & NRCS/SCS TR-55 Curve Number runoff depth/volume
- NFIP Risk Rating 2.0 readiness & mitigation credit checklist (no fabricated dollar quotes)
- Deterministic SHA-256 sign-off provenance packet flagging human PLS/PE authority

Epistemic & Licensing Notice:
- Outputs are DERIVED_ENGINEERING_SCREENING — they NEVER replace a licensed Professional
  Surveyor (Indiana IC 25-21.5 / 865 IAC 1-12), Professional Engineer (864 IAC 1.1), or
  official FEMA MIP regulatory determination.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any

G_US = 32.174  # ft/s^2
MANNING_K_US = 1.4859  # 1 / (0.3048)^(1/3)


def get_pe_pls_standards_registry() -> dict[str, Any]:
    """Return verified federal, Indiana, and geodetic standards referenced by TSM."""
    return {
        "human_authority_final": True,
        "geodetic_profile": {
            "horizontal_crs": ["EPSG:2966 (NAD83 / Indiana East ftUS)", "EPSG:26916 (NAD83 / UTM Zone 16N m)"],
            "vertical_datum": "NAVD88",
            "geoid_model": "GEOID18",
        },
        "standards": [
            {"code": "44 CFR 60.3(c)(5) / FEMA TB-1", "scope": "Non-engineered flood openings: >=2 openings, >=1 sq in net per 1 sq ft enclosed area, bottom <=1.0 ft above higher adjacent grade."},
            {"code": "44 CFR 60.3(c)(2)", "scope": "Lowest floor (including basement) elevated to/above BFE in Zones A1-30, AE, and AH."},
            {"code": "44 CFR 65.10", "scope": "Mapping of areas protected by levee systems (freeboard, closures, seepage, O&M)."},
            {"code": "FEMA MIP / Online LOMC / eLOMA", "scope": "Official portal for LOMA, LOMR-F, LOMR, and CLOMR submissions.", "url": "https://hazards.fema.gov/femaportal/wps/portal/miphome"},
            {"code": "Indiana IC 25-21.5 / 865 IAC 1-12", "scope": "Indiana Professional Surveyor licensing, boundary surveys, relative positional accuracy (865 IAC 1-12-7), and Elevation Certificate authority."},
            {"code": "Indiana 864 IAC 1.1", "scope": "Indiana State Board of Registration for Professional Engineers rules."},
            {"code": "Indiana IC 14-28-1 / SEA 242", "scope": "Flood Control Act floodway permitting; SEA 242 repealed IC 14-28-1-40 mandate."},
            {"code": "NRCS TR-55", "scope": "Urban Hydrology for Small Watersheds (SCS Curve Number runoff method)."},
            {"code": "Indiana PLA License Lookup", "scope": "Verify active Indiana PLS/PE licenses before hiring.", "url": "https://www.in.gov/pla/license/"},
        ],
    }


def _require_navd88(datum: str) -> None:
    if (datum or "").strip().upper() != "NAVD88":
        raise ValueError(f"Fail-closed datum guard: requires NAVD88 (got '{datum}').")


def _require_finite(name: str, value: float) -> float:
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number.")
    return float(value)


def build_pe_signoff_packet(module: str, inputs: dict[str, Any], outputs: dict[str, Any]) -> dict[str, Any]:
    """Wrap engineering calculations in a deterministic SHA-256 provenance packet."""
    body = {
        "module": module,
        "epistemic_class": "DERIVED_ENGINEERING_SCREENING",
        "seal_status": "REQUIRES_LICENSED_PLS_OR_PE_REVIEW",
        "human_authority_final": True,
        "inputs": inputs,
        "outputs": outputs,
    }
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {**body, "payload_sha256": digest}


def evaluate_elevation_certificate(
    *,
    bfe_ft_navd88: float,
    lag_ft_navd88: float,
    lfe_ft_navd88: float,
    vertical_datum: str = "NAVD88",
    freeboard_required_ft: float = 2.0,
    enclosed_area_sqft: float | None = None,
    opening_count: int | None = None,
    net_open_area_sqin: float | None = None,
    max_opening_bottom_above_grade_ft: float | None = None,
    has_basement: bool = False,
) -> dict[str, Any]:
    """Compute FEMA EC geometry, freeboard, and 44 CFR 60.3(c)(5) / TB-1 opening checks."""
    _require_navd88(vertical_datum)
    bfe = _require_finite("bfe_ft_navd88", bfe_ft_navd88)
    lag = _require_finite("lag_ft_navd88", lag_ft_navd88)
    lfe = _require_finite("lfe_ft_navd88", lfe_ft_navd88)
    fb_req = _require_finite("freeboard_required_ft", freeboard_required_ft)
    if fb_req < 0:
        raise ValueError("freeboard_required_ft must be non-negative.")

    first_floor_height_ft = round(lfe - lag, 3)
    freeboard_ft = round(lfe - bfe, 3)
    lag_vs_bfe_ft = round(lag - bfe, 3)

    tb1_check: dict[str, Any] | None = None
    if enclosed_area_sqft is not None:
        area = _require_finite("enclosed_area_sqft", enclosed_area_sqft)
        if area < 0:
            raise ValueError("enclosed_area_sqft must be non-negative.")
        required_sqin = round(area, 2)  # 1 sq in per 1 sq ft (non-engineered)
        checks = {
            "min_two_openings": (opening_count or 0) >= 2,
            "net_open_area_sufficient": (net_open_area_sqin or 0.0) >= required_sqin,
            "opening_bottom_le_1ft": (
                max_opening_bottom_above_grade_ft is not None
                and max_opening_bottom_above_grade_ft <= 1.0
            ),
        }
        tb1_check = {
            "standard": "44 CFR 60.3(c)(5) / FEMA Technical Bulletin 1 (non-engineered)",
            "enclosed_area_sqft": area,
            "required_net_open_area_sqin": required_sqin,
            "provided_net_open_area_sqin": net_open_area_sqin,
            "opening_count": opening_count,
            "max_opening_bottom_above_grade_ft": max_opening_bottom_above_grade_ft,
            "checks": checks,
            "compliant": all(checks.values()),
        }

    outputs = {
        "vertical_datum": "NAVD88",
        "first_floor_height_ft": first_floor_height_ft,
        "freeboard_ft": freeboard_ft,
        "freeboard_required_ft": fb_req,
        "meets_freeboard": freeboard_ft >= fb_req,
        "lag_vs_bfe_ft": lag_vs_bfe_ft,
        "lag_at_or_above_bfe_for_loma_screening": lag >= bfe,
        "basement_counts_as_lowest_floor": has_basement,
        "flood_openings_tb1": tb1_check,
    }
    return build_pe_signoff_packet(
        "elevation_certificate_screening",
        {
            "bfe_ft_navd88": bfe,
            "lag_ft_navd88": lag,
            "lfe_ft_navd88": lfe,
            "vertical_datum": vertical_datum,
            "freeboard_required_ft": fb_req,
            "enclosed_area_sqft": enclosed_area_sqft,
            "opening_count": opening_count,
            "net_open_area_sqin": net_open_area_sqin,
            "max_opening_bottom_above_grade_ft": max_opening_bottom_above_grade_ft,
            "has_basement": has_basement,
        },
        outputs,
    )


def _trapezoid_geom(bottom_width_ft: float, side_slope_z: float, depth_ft: float) -> tuple[float, float, float, float]:
    area = (bottom_width_ft + side_slope_z * depth_ft) * depth_ft
    wetted_p = bottom_width_ft + 2.0 * depth_ft * math.sqrt(1.0 + side_slope_z * side_slope_z)
    top_width = bottom_width_ft + 2.0 * side_slope_z * depth_ft
    hyd_radius = area / wetted_p
    return area, wetted_p, top_width, hyd_radius


def compute_mannings_channel(
    *,
    bottom_width_ft: float,
    side_slope_z: float = 0.0,
    depth_ft: float | None = None,
    target_discharge_cfs: float | None = None,
    slope_ft_per_ft: float,
    mannings_n: float,
) -> dict[str, Any]:
    """Open-channel Manning's equation (US customary) + bisection normal-depth solver."""
    b = _require_finite("bottom_width_ft", bottom_width_ft)
    z = _require_finite("side_slope_z", side_slope_z)
    s = _require_finite("slope_ft_per_ft", slope_ft_per_ft)
    n = _require_finite("mannings_n", mannings_n)
    if b <= 0 or z < 0 or s <= 0 or n <= 0:
        raise ValueError("Require bottom_width_ft > 0, side_slope_z >= 0, slope_ft_per_ft > 0, mannings_n > 0.")

    mode = "GIVEN_DEPTH"
    if depth_ft is not None:
        y = _require_finite("depth_ft", depth_ft)
        if y <= 0:
            raise ValueError("depth_ft must be > 0.")
    elif target_discharge_cfs is not None:
        q_target = _require_finite("target_discharge_cfs", target_discharge_cfs)
        if q_target <= 0:
            raise ValueError("target_discharge_cfs must be > 0.")
        mode = "NORMAL_DEPTH_SOLVE"
        lo, hi = 1e-4, 100.0
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            a_m, _, _, r_m = _trapezoid_geom(b, z, mid)
            q_m = (MANNING_K_US / n) * a_m * (r_m ** (2.0 / 3.0)) * math.sqrt(s)
            if abs(q_m - q_target) <= max(1e-6, q_target * 1e-6):
                y = mid
                break
            if q_m < q_target:
                lo = mid
            else:
                hi = mid
        else:
            y = 0.5 * (lo + hi)
    else:
        raise ValueError("Provide either depth_ft or target_discharge_cfs.")

    area, wetted_p, top_width, hyd_radius = _trapezoid_geom(b, z, y)
    discharge_cfs = (MANNING_K_US / n) * area * (hyd_radius ** (2.0 / 3.0)) * math.sqrt(s)
    velocity_fps = discharge_cfs / area
    hyd_depth_ft = area / top_width
    froude = velocity_fps / math.sqrt(G_US * hyd_depth_ft)
    regime = "SUBCRITICAL" if froude < 0.99 else ("SUPERCRITICAL" if froude > 1.01 else "CRITICAL")

    outputs = {
        "mode": mode,
        "depth_ft": round(y, 4),
        "area_sqft": round(area, 3),
        "wetted_perimeter_ft": round(wetted_p, 3),
        "top_width_ft": round(top_width, 3),
        "hydraulic_radius_ft": round(hyd_radius, 4),
        "discharge_cfs": round(discharge_cfs, 3),
        "velocity_fps": round(velocity_fps, 3),
        "froude_number": round(froude, 4),
        "flow_regime": regime,
    }
    return build_pe_signoff_packet(
        "mannings_open_channel",
        {"bottom_width_ft": b, "side_slope_z": z, "depth_ft": depth_ft, "target_discharge_cfs": target_discharge_cfs, "slope_ft_per_ft": s, "mannings_n": n},
        outputs,
    )


def compute_rational_peak(*, runoff_coeff_c: float, intensity_in_hr: float, area_acres: float) -> dict[str, Any]:
    """Rational Method peak discharge: Q = C * i * A (cfs)."""
    c = _require_finite("runoff_coeff_c", runoff_coeff_c)
    i = _require_finite("intensity_in_hr", intensity_in_hr)
    a = _require_finite("area_acres", area_acres)
    if not (0.0 < c <= 1.0) or i <= 0 or a <= 0:
        raise ValueError("Require 0 < C <= 1, intensity_in_hr > 0, area_acres > 0.")
    q_cfs = c * i * a
    return build_pe_signoff_packet(
        "rational_peak_runoff",
        {"runoff_coeff_c": c, "intensity_in_hr": i, "area_acres": a},
        {"peak_discharge_cfs": round(q_cfs, 3), "equation": "Q = C * i * A"},
    )


def compute_scs_cn_runoff(*, precipitation_in: float, curve_number: float, area_acres: float | None = None) -> dict[str, Any]:
    """NRCS/SCS TR-55 Curve Number runoff depth (in) and optional volume (acre-ft)."""
    p = _require_finite("precipitation_in", precipitation_in)
    cn = _require_finite("curve_number", curve_number)
    if p < 0 or not (30.0 <= cn <= 100.0):
        raise ValueError("Require precipitation_in >= 0 and 30 <= curve_number <= 100.")
    s_in = (1000.0 / cn) - 10.0
    ia_in = 0.2 * s_in
    q_in = 0.0 if p <= ia_in else ((p - ia_in) ** 2) / (p - ia_in + s_in)
    vol_acft = round((q_in / 12.0) * area_acres, 4) if area_acres is not None and area_acres >= 0 else None
    outputs = {
        "max_retention_s_in": round(s_in, 4),
        "initial_abstraction_ia_in": round(ia_in, 4),
        "runoff_depth_in": round(q_in, 4),
        "runoff_volume_acre_ft": vol_acft,
        "equation": "NRCS TR-55 (Ia = 0.2*S)",
    }
    return build_pe_signoff_packet(
        "scs_cn_runoff_tr55",
        {"precipitation_in": p, "curve_number": cn, "area_acres": area_acres},
        outputs,
    )


def evaluate_rr2_readiness(
    *,
    has_elevation_certificate: bool,
    first_floor_height_ft: float | None = None,
    machinery_above_bfe: bool | None = None,
    has_compliant_tb1_vents: bool | None = None,
    loma_eligible: bool = False,
    in_sfha: bool = True,
) -> dict[str, Any]:
    """Transparent NFIP Risk Rating 2.0 readiness checklist (never fabricates dollar premiums)."""
    items = [
        {"factor": "Elevation Certificate (PLS/PE certified)", "status": "READY" if has_elevation_certificate else "ACTION_NEEDED", "impact": "Establishes verified LAG, LFE, and First Floor Height for rating."},
        {"factor": "First Floor Height (FFH)", "status": "DOCUMENTED" if first_floor_height_ft is not None else "MISSING", "impact": f"Recorded FFH: {first_floor_height_ft} ft." if first_floor_height_ft is not None else "Higher FFH typically lowers Risk Rating 2.0 premiums."},
        {"factor": "Machinery & Equipment Above BFE", "status": "CREDIT_READY" if machinery_above_bfe is True else "VERIFY", "impact": "Elevating HVAC, water heater, and electrical panels reduces loss exposure."},
        {"factor": "Compliant Flood Openings (TB-1)", "status": "CREDIT_READY" if has_compliant_tb1_vents is True else "VERIFY", "impact": "Required below-BFE crawlspace/enclosure vents prevent hydrostatic wall failure."},
        {"factor": "LOMA / LOMR-F Review", "status": "PURSUE_LOMA" if loma_eligible else ("STAY_IN_SFHA_OPTIMIZE_CREDITS" if in_sfha else "OUTSIDE_SFHA"), "impact": "Removes federal mandatory requirement if LAG >= BFE on natural ground."},
    ]
    ready_count = sum(1 for it in items if it["status"] in {"READY", "DOCUMENTED", "CREDIT_READY", "PURSUE_LOMA", "OUTSIDE_SFHA"})
    outputs = {
        "pricing_disclaimer": "TSM does NOT fabricate FEMA proprietary Risk Rating 2.0 actuarial dollar quotes. Use an NFIP agent and compare private flood quotes.",
        "readiness_score": f"{ready_count}/{len(items)}",
        "checklist": items,
    }
    return build_pe_signoff_packet(
        "risk_rating_2_0_readiness",
        {
            "has_elevation_certificate": has_elevation_certificate,
            "first_floor_height_ft": first_floor_height_ft,
            "machinery_above_bfe": machinery_above_bfe,
            "has_compliant_tb1_vents": has_compliant_tb1_vents,
            "loma_eligible": loma_eligible,
            "in_sfha": in_sfha,
        },
        outputs,
    )
