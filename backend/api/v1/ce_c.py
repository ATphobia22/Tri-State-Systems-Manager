from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from hydraulics.temporal_engine import default_tristate_temporal_frames
from provenance_ledger.merkle_ledger import MerkleProvenanceLedger
from reporting_typst.generate_packet import compile_ce_c_typst_packet

router = APIRouter(prefix="/api/ce-c", tags=["ce-c-4d"])

REPO_ROOT = Path(os.environ.get("TSM_REPO_ROOT", Path(__file__).resolve().parents[3]))
DEFAULT_LEDGER_PATH = Path(
    os.environ.get("TSM_LEDGER_PATH", REPO_ROOT / "provenance_ledger" / "tsm_merkle_ledger.jsonl")
)


class FreeboardEvalRequest(BaseModel):
    structure_id: str = Field(..., min_length=1, max_length=128)
    lag_navd88_ft: float
    lfe_navd88_ft: float | None = None
    effective_bfe_navd88_ft: float
    modeled_wse_navd88_ft: float


class TypstPacketRequest(BaseModel):
    structure_id: str = Field(..., min_length=1, max_length=128)
    parcel_id: str = Field(..., min_length=1, max_length=128)
    firm_panel: str = Field(..., min_length=1, max_length=64)
    sfha_zone: str = Field(..., min_length=1, max_length=32)
    lag_navd88_ft: float
    lfe_navd88_ft: float | None = None
    effective_bfe_navd88_ft: float
    modeled_wse_navd88_ft: float
    frame_id: str = Field(..., min_length=1, max_length=64)
    epistemic_class: Literal["OBSERVED", "DERIVED", "SCENARIO", "REGULATORY"] = "SCENARIO"


@router.get("/temporal-frames")
def get_temporal_frames() -> dict[str, Any]:
    """Return 4D temporal frames (t0, t_now, t+n) with fail-closed gage-zero status."""
    frames = [frame.to_dict() for frame in default_tristate_temporal_frames()]
    return {
        "horizontal_epsg": 2966,
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "human_authority_final": True,
        "frames": frames,
    }


@router.post("/freeboard")
def evaluate_freeboard(req: FreeboardEvalRequest) -> dict[str, Any]:
    """Compute LAG/LFE freeboard against effective BFE and modeled NAVD88 WSE."""
    values = [req.lag_navd88_ft, req.effective_bfe_navd88_ft, req.modeled_wse_navd88_ft]
    if req.lfe_navd88_ft is not None:
        values.append(req.lfe_navd88_ft)
    if not all(math.isfinite(v) for v in values):
        raise HTTPException(
            status_code=422,
            detail={"code": "NON_FINITE_ELEVATION", "detail": "All NAVD88 elevations must be finite."},
        )

    lag_freeboard = round(req.lag_navd88_ft - req.effective_bfe_navd88_ft, 3)
    lfe_freeboard = (
        round(req.lfe_navd88_ft - req.effective_bfe_navd88_ft, 3)
        if req.lfe_navd88_ft is not None
        else None
    )
    inundation_depth = round(max(0.0, req.modeled_wse_navd88_ft - req.lag_navd88_ft), 3)

    if inundation_depth > 0.0:
        risk = "INUNDATED"
    elif lag_freeboard < 2.0:
        risk = "FREEBOARD_DEFICIENT"
    else:
        risk = "ABOVE_BFE_SAFE"

    return {
        "structure_id": req.structure_id,
        "horizontal_epsg": 2966,
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "lag_freeboard_ft": lag_freeboard,
        "lfe_freeboard_ft": lfe_freeboard,
        "inundation_depth_ft": inundation_depth,
        "risk_classification": risk,
        "certification_state": "SCREENING_UNVERIFIED",
        "human_authority_final": True,
    }


@router.get("/provenance")
def get_provenance_status() -> dict[str, Any]:
    """Verify the append-only SHA-256 Merkle provenance ledger."""
    ledger = MerkleProvenanceLedger(DEFAULT_LEDGER_PATH)
    entries = ledger.read_entries()
    ok, message = ledger.verify_integrity()
    return {
        "ledger_path": str(DEFAULT_LEDGER_PATH),
        "entry_count": len(entries),
        "verified": ok,
        "message": message,
        "latest_merkle_root": entries[-1].merkle_root if entries else None,
        "human_authority_final": True,
    }


@router.post("/packet")
def generate_ce_c_packet(req: TypstPacketRequest) -> dict[str, Any]:
    """Assemble and optionally compile a CE-C Typst engineering packet."""
    lag_freeboard = round(req.lag_navd88_ft - req.effective_bfe_navd88_ft, 3)
    generated_at = datetime.now(timezone.utc).isoformat()
    payload: dict[str, Any] = {
        "structure_id": req.structure_id,
        "parcel_id": req.parcel_id,
        "firm_panel": req.firm_panel,
        "sfha_zone": req.sfha_zone,
        "frame_id": req.frame_id,
        "epistemic_class": req.epistemic_class,
        "horizontal_epsg": 2966,
        "vertical_datum": "NAVD88",
        "geoid_model": "GEOID18",
        "lag_navd88_ft": round(req.lag_navd88_ft, 3),
        "lfe_navd88_ft": round(req.lfe_navd88_ft, 3) if req.lfe_navd88_ft is not None else None,
        "effective_bfe_navd88_ft": round(req.effective_bfe_navd88_ft, 3),
        "modeled_wse_navd88_ft": round(req.modeled_wse_navd88_ft, 3),
        "lag_freeboard_ft": lag_freeboard,
        "certification_state": "SCREENING_UNVERIFIED",
        "human_authority_final": True,
        "generated_at_utc": generated_at,
    }
    payload_sha256 = hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    ).hexdigest()
    payload["payload_sha256"] = payload_sha256

    typst_compiled = False
    pdf_path: str | None = None
    template_path = REPO_ROOT / "reporting_typst" / "ce_c_packet.typ"
    if shutil.which("typst") and template_path.exists():
        out_pdf = REPO_ROOT / "reports" / f"ce_c_{req.structure_id}_{req.frame_id}.pdf"
        compile_ce_c_typst_packet(payload, template_path=template_path, output_pdf_path=out_pdf)
        typst_compiled = out_pdf.exists()
        if typst_compiled:
            pdf_path = str(out_pdf)

    return {
        "packet": payload,
        "typst_compiled": typst_compiled,
        "pdf_path": pdf_path,
        "disclaimer": (
            "SCREENING_UNVERIFIED packet. Human PE review and wet/digital seal required "
            "before FEMA LOMA or IDNR regulatory submission."
        ),
    }
