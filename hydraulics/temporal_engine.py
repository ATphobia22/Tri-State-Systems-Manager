from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Literal

from hydraulics.freeboard_solver import GageObservation

EpistemicClass = Literal["OBSERVED", "DERIVED", "SCENARIO", "REGULATORY"]


@dataclass(frozen=True)
class TemporalStateFrame:
    frame_id: str
    label: str
    timestamp_iso: str
    epistemic_class: EpistemicClass
    station_id: str
    raw_gage_stage_ft: float
    verified_gage_zero_navd88_ft: float | None
    wse_navd88_ft: float | None
    datum_status: Literal["VERIFIED_NAVD88", "BLOCKED_GAGE_DATUM_ONLY"]
    notes: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TemporalComparisonResult:
    baseline_frame_id: str
    target_frame_id: str
    baseline_wse_navd88_ft: float
    target_wse_navd88_ft: float
    wse_delta_ft: float
    structure_lag_navd88_ft: float
    effective_bfe_navd88_ft: float
    baseline_freeboard_ft: float
    target_freeboard_ft: float
    inundation_change_ft: float


def build_temporal_frame(
    frame_id: str,
    label: str,
    epistemic_class: EpistemicClass,
    observation: GageObservation,
    notes: str = "",
) -> TemporalStateFrame:
    """Construct a 4D temporal frame while enforcing fail-closed NAVD88 gage-zero conversion."""
    try:
        wse_navd88 = observation.to_wse_navd88_ft()
        datum_status: Literal["VERIFIED_NAVD88", "BLOCKED_GAGE_DATUM_ONLY"] = "VERIFIED_NAVD88"
    except ValueError:
        wse_navd88 = None
        datum_status = "BLOCKED_GAGE_DATUM_ONLY"

    return TemporalStateFrame(
        frame_id=frame_id,
        label=label,
        timestamp_iso=observation.observed_at_utc,
        epistemic_class=epistemic_class,
        station_id=observation.station_id,
        raw_gage_stage_ft=round(observation.raw_stage_ft, 3),
        verified_gage_zero_navd88_ft=(
            round(observation.verified_gage_zero_navd88_ft, 3)
            if observation.verified_gage_zero_navd88_ft is not None
            else None
        ),
        wse_navd88_ft=wse_navd88,
        datum_status=datum_status,
        notes=notes,
    )


def default_tristate_temporal_frames() -> list[TemporalStateFrame]:
    """Return the canonical t0 / t_now / t+n storm / t+n mitigation frames for the Wabash/Ohio corridor."""
    return [
        build_temporal_frame(
            frame_id="T0_2020_LIDAR",
            label="t0: 2020 IN GIO Bare-Earth Baseline",
            epistemic_class="OBSERVED",
            observation=GageObservation(
                station_id="USGS-03378500",
                raw_stage_ft=14.20,
                verified_gage_zero_navd88_ft=329.85,
                observed_at_utc="2020-04-15T12:00:00Z",
                is_provisional=False,
            ),
            notes="2020 Indiana Statewide LiDAR acquisition baseline (NAVD88 / GEOID18).",
        ),
        build_temporal_frame(
            frame_id="T_NOW_USGS",
            label="t_now: Live USGS Snapshot (Manual Gage-Zero Gate)",
            epistemic_class="OBSERVED",
            observation=GageObservation(
                station_id="USGS-03378500",
                raw_stage_ft=22.59,
                verified_gage_zero_navd88_ft=None,
                observed_at_utc="2026-12-11T16:30:00Z",
                is_provisional=True,
            ),
            notes="Raw GAGE_DATUM observation; NAVD88 conversion blocked until verified station zero is supplied.",
        ),
        build_temporal_frame(
            frame_id="T_PLUS_100YR",
            label="t+n: 100-Yr HEC-RAS Design Flood Scenario",
            epistemic_class="SCENARIO",
            observation=GageObservation(
                station_id="USGS-03378500",
                raw_stage_ft=48.10,
                verified_gage_zero_navd88_ft=329.85,
                observed_at_utc="2027-06-01T00:00:00Z",
                is_provisional=False,
            ),
            notes="Modeled 1% annual chance (100-yr) HEC-RAS water surface scenario.",
        ),
        build_temporal_frame(
            frame_id="T_PLUS_BERM_P2",
            label="t+n: Phase 2 Proposed Flood Berm + Compensatory Cut",
            epistemic_class="SCENARIO",
            observation=GageObservation(
                station_id="USGS-03378500",
                raw_stage_ft=46.85,
                verified_gage_zero_navd88_ft=329.85,
                observed_at_utc="2028-09-01T00:00:00Z",
                is_provisional=False,
            ),
            notes="Proposed 312 IAC compensatory storage + levee berm mitigation phase.",
        ),
    ]


def compare_temporal_frames(
    baseline: TemporalStateFrame,
    target: TemporalStateFrame,
    structure_lag_navd88_ft: float,
    effective_bfe_navd88_ft: float,
) -> TemporalComparisonResult:
    """Compare two verified NAVD88 temporal frames; fail closed if either lacks NAVD88 WSE."""
    if baseline.wse_navd88_ft is None:
        raise ValueError(
            f"FAIL-CLOSED: Baseline frame {baseline.frame_id} lacks verified NAVD88 WSE ({baseline.datum_status})."
        )
    if target.wse_navd88_ft is None:
        raise ValueError(
            f"FAIL-CLOSED: Target frame {target.frame_id} lacks verified NAVD88 WSE ({target.datum_status})."
        )

    baseline_depth = max(0.0, baseline.wse_navd88_ft - structure_lag_navd88_ft)
    target_depth = max(0.0, target.wse_navd88_ft - structure_lag_navd88_ft)

    return TemporalComparisonResult(
        baseline_frame_id=baseline.frame_id,
        target_frame_id=target.frame_id,
        baseline_wse_navd88_ft=round(baseline.wse_navd88_ft, 3),
        target_wse_navd88_ft=round(target.wse_navd88_ft, 3),
        wse_delta_ft=round(target.wse_navd88_ft - baseline.wse_navd88_ft, 3),
        structure_lag_navd88_ft=round(structure_lag_navd88_ft, 3),
        effective_bfe_navd88_ft=round(effective_bfe_navd88_ft, 3),
        baseline_freeboard_ft=round(structure_lag_navd88_ft - effective_bfe_navd88_ft, 3),
        target_freeboard_ft=round(structure_lag_navd88_ft - target.wse_navd88_ft, 3),
        inundation_change_ft=round(target_depth - baseline_depth, 3),
    )
