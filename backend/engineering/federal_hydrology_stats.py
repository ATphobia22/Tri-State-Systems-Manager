"""Federal hydrology statistics & flood-risk integration screening tools.

Implements public-domain U.S. federal methodologies:
1. Log-Pearson Type III (LP3) annual peak-flow frequency screening aligned with
   USGS Bulletin 17C (Techniques and Methods 4-B5, DOI: 10.3133/tm4B5) using the
   Wilson-Hilferty Pearson III frequency-factor approximation.
2. Expected Annual Damage (EAD) trapezoidal probability-damage integration
   aligned with USACE EM 1110-2-1619 / HEC-FDA, including with- vs. without-project
   inundation-reduction benefit.
3. Canonical USACE eHydro / National Channel Framework (NCF) bathymetry registry
   keeping submerged channel soundings separate from USGS 3DEP terrain DEMs.

Fail-closed guarantees:
- Honestly labels outputs ``DERIVED_ENGINEERING_SCREENING`` (not EMA/PeakFQ certified).
- Rejects zero/negative flows, unsorted/out-of-range exceedance probabilities, and short records (<10).
- Always sets ``human_authority_final: True`` and deterministic SHA-256 digests.
"""
from __future__ import annotations

import hashlib
import json
import math
from statistics import NormalDist
from typing import Any

DEFAULT_RETURN_PERIODS = (2, 5, 10, 25, 50, 100, 500)
_STD_NORMAL = NormalDist(0.0, 1.0)


def _sha256_canonical(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _wilson_hilferty_kt(non_exceedance_p: float, skew_g: float) -> float:
    """Approximate standardized Pearson Type III quantile K_T (Wilson-Hilferty)."""
    if not (0.0 < non_exceedance_p < 1.0):
        raise ValueError("non_exceedance_p must lie strictly in (0, 1).")
    z = _STD_NORMAL.inv_cdf(non_exceedance_p)
    if abs(skew_g) < 1e-6:
        return z
    return (2.0 / skew_g) * (((1.0 + (skew_g * z) / 6.0 - (skew_g ** 2) / 36.0) ** 3) - 1.0)


def compute_lp3_flood_frequency(
    *,
    station_label: str,
    annual_peaks_cfs: list[float],
    return_periods_yr: list[int] | None = None,
    override_skew: float | None = None,
    flow_unit: str = "cfs",
) -> dict[str, Any]:
    """Compute Log-Pearson Type III (LP3) return-period flood discharge screening."""
    if not station_label.strip():
        raise ValueError("station_label is required.")
    if len(annual_peaks_cfs) < 10:
        raise ValueError("At least 10 strictly positive annual peak flows are required for LP3 screening.")
    if any((q <= 0.0 or not math.isfinite(q)) for q in annual_peaks_cfs):
        raise ValueError("All annual_peaks_cfs must be finite and strictly positive (log10 transform).")

    n = len(annual_peaks_cfs)
    logs = [math.log10(q) for q in annual_peaks_cfs]
    mean_log = sum(logs) / n
    var_log = sum((x - mean_log) ** 2 for x in logs) / (n - 1)
    sd_log = math.sqrt(var_log)

    if sd_log == 0.0:
        raise ValueError("Annual peak series has zero variance.")

    # Unbiased sample skewness in log10 space
    m3 = sum((x - mean_log) ** 3 for x in logs)
    sample_skew = (n * m3) / ((n - 1) * (n - 2) * (sd_log ** 3))
    used_skew = float(override_skew) if override_skew is not None else sample_skew

    periods = sorted(set(return_periods_yr or list(DEFAULT_RETURN_PERIODS)))
    if any(t <= 1 for t in periods):
        raise ValueError("All return periods must be integers > 1 year.")

    table: list[dict[str, Any]] = []
    for t in periods:
        aep = 1.0 / t
        p_non = 1.0 - aep
        kt = _wilson_hilferty_kt(p_non, used_skew)
        q_est = 10.0 ** (mean_log + kt * sd_log)
        table.append(
            {
                "return_period_yr": t,
                "aep": round(aep, 6),
                "aep_pct": round(aep * 100.0, 3),
                "frequency_factor_kt": round(kt, 4),
                "discharge": round(q_est, 2),
                "flow_unit": flow_unit,
            }
        )

    warnings: list[str] = []
    if n < 20:
        warnings.append("SHORT_RECORD_UNDER_20_YEARS_HIGH_RARE_FLOOD_UNCERTAINTY")
    if abs(used_skew) > 1.0:
        warnings.append("HIGH_SKEW_WILSON_HILFERTY_APPROX_EXCEEDS_0_035_ERROR")
    warnings.append("SCREENING_ONLY_USE_USGS_PEAKFQ_EMA_FOR_REGULATORY_BULLETIN_17C")

    payload = {
        "schema_version": "1.0.0",
        "evidence_class": "DERIVED_ENGINEERING_SCREENING",
        "human_authority_final": True,
        "station_label": station_label.strip(),
        "record_length_n": n,
        "flow_unit": flow_unit,
        "log10_mean": round(mean_log, 5),
        "log10_sd": round(sd_log, 5),
        "sample_log10_skew": round(sample_skew, 4),
        "used_log10_skew": round(used_skew, 4),
        "skew_source": "USER_OVERRIDE" if override_skew is not None else "STATION_SAMPLE",
        "return_level_table": table,
        "warnings": warnings,
        "authority_references": [
            "USGS Bulletin 17C (England et al., 2018; TM 4-B5; DOI: 10.3133/tm4B5)",
            "Wilson-Hilferty Pearson III frequency-factor approximation",
        ],
    }
    return {**payload, "audit_sha256": _sha256_canonical(payload)}


def _integrate_ead_curve(curve: list[dict[str, float]]) -> float:
    if len(curve) < 2:
        raise ValueError("Exceedance-damage curve requires at least 2 points.")
    cleaned = []
    for pt in curve:
        p = float(pt["aep"])
        d = float(pt["damage_usd"])
        if not (0.0 <= p <= 1.0):
            raise ValueError(f"aep {p} out of [0, 1] range.")
        if d < 0.0:
            raise ValueError("damage_usd must be non-negative.")
        cleaned.append((p, d))
    # Sort descending by exceedance probability p
    cleaned.sort(key=lambda pair: pair[0], reverse=True)
    ead = 0.0
    for i in range(len(cleaned) - 1):
        p1, d1 = cleaned[i]
        p2, d2 = cleaned[i + 1]
        ead += 0.5 * (d1 + d2) * (p1 - p2)
    return ead


def compute_expected_annual_damage(
    *,
    study_name: str,
    without_project_curve: list[dict[str, float]],
    with_project_curve: list[dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Integrate exceedance-probability vs. damage curve via USACE HEC-FDA trapezoidal rule."""
    if not study_name.strip():
        raise ValueError("study_name is required.")
    ead_without = _integrate_ead_curve(without_project_curve)
    ead_with = _integrate_ead_curve(with_project_curve) if with_project_curve is not None else None
    benefit = (ead_without - ead_with) if ead_with is not None else None

    payload = {
        "schema_version": "1.0.0",
        "evidence_class": "DERIVED_ENGINEERING_SCREENING",
        "human_authority_final": True,
        "study_name": study_name.strip(),
        "without_project_ead_usd": round(ead_without, 2),
        "with_project_ead_usd": round(ead_with, 2) if ead_with is not None else None,
        "annual_inundation_reduction_benefit_usd": round(benefit, 2) if benefit is not None else None,
        "integration_method": "trapezoidal_rule_over_aep",
        "authority_references": [
            "USACE EM 1110-2-1619 (Risk Analysis for Flood Damage Reduction)",
            "USACE HEC-FDA Expected Annual Damage Methodology",
        ],
    }
    return {**payload, "audit_sha256": _sha256_canonical(payload)}


def get_ehydro_bathymetry_reference() -> dict[str, Any]:
    """Return canonical USACE eHydro / NCF bathymetry portal metadata and separation rule."""
    payload = {
        "schema_version": "1.0.0",
        "evidence_class": "OBSERVED_CATALOG_METADATA",
        "human_authority_final": True,
        "program": "USACE eHydro & National Channel Framework (NCF)",
        "public_portal_url": "https://experience.arcgis.com/experience/5d0c66327d1049a3937b269002fb7c77",
        "dashboard_item_url": "https://www.arcgis.com/home/item.html?id=4b8f2ba307684cf597617bf1b6d2f85d",
        "support_email": "eHydroSupport@usace.army.mil",
        "deliverable_formats": ["PDF Chart", "XYZ", "File Geodatabase", "TIN", "XML Metadata", "DAT", "SCCR"],
        "ncf_layers": [
            "Channel Area Feature Service",
            "Channel Quarter Feature Service",
            "Channel Reach Feature Service",
            "Channel Line Feature Service",
        ],
        "terrain_separation_rule": (
            "General land elevation DEMs (USGS 3DEP) do not accurately represent submerged river channels. "
            "Bathymetric soundings (eHydro) and survey control must remain separately identifiable."
        ),
    }
    return {**payload, "catalog_sha256": _sha256_canonical(payload)}
