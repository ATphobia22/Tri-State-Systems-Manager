from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import rasterio
from pyproj import CRS

AUTHORITATIVE_HORIZONTAL_EPSG = 2966  # NAD83 / Indiana West (ftUS)
AUTHORITATIVE_VERTICAL_DATUM = "NAVD88"
AUTHORITATIVE_GEOID_MODEL = "GEOID18"
US_SURVEY_FOOT_TO_METER = 1200.0 / 3937.0


class GeodeticIntegrityError(RuntimeError):
    """Raised when a dataset fails horizontal CRS, vertical datum, or geoid verification."""


@dataclass(frozen=True)
class GeodeticReceipt:
    file_path: str
    sha256: str
    horizontal_epsg: int
    horizontal_units: str
    vertical_datum: str
    geoid_model: str
    epistemic_class: Literal["OBSERVED", "DERIVED", "SCENARIO", "REGULATORY"]
    verified_at_utc: str
    status: Literal["VERIFIED_DATUM", "QUARANTINED"]
    reason: str | None = None


def compute_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def quarantine_artifact(
    source_path: Path,
    quarantine_dir: Path,
    reason: str,
    epistemic_class: Literal["OBSERVED", "DERIVED", "SCENARIO", "REGULATORY"] = "DERIVED",
) -> GeodeticReceipt:
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    sha256 = compute_sha256(source_path)
    dest_path = quarantine_dir / f"{sha256[:12]}_{source_path.name}"
    if source_path.resolve() != dest_path.resolve():
        shutil.copy2(source_path, dest_path)

    receipt = GeodeticReceipt(
        file_path=str(dest_path),
        sha256=sha256,
        horizontal_epsg=-1,
        horizontal_units="UNKNOWN",
        vertical_datum="UNKNOWN",
        geoid_model="UNKNOWN",
        epistemic_class=epistemic_class,
        verified_at_utc=datetime.now(timezone.utc).isoformat(),
        status="QUARANTINED",
        reason=reason,
    )
    receipt_path = dest_path.with_suffix(dest_path.suffix + ".quarantine.json")
    receipt_path.write_text(json.dumps(asdict(receipt), indent=2), encoding="utf-8")
    return receipt


def validate_raster_datum(
    raster_path: Path,
    quarantine_dir: Path,
    expected_epsg: int = AUTHORITATIVE_HORIZONTAL_EPSG,
    expected_vertical_datum: str = AUTHORITATIVE_VERTICAL_DATUM,
    expected_geoid: str = AUTHORITATIVE_GEOID_MODEL,
) -> GeodeticReceipt:
    if not raster_path.exists():
        raise FileNotFoundError(f"Raster not found: {raster_path}")

    with rasterio.open(raster_path) as dataset:
        raw_crs = dataset.crs
        tags = dataset.tags()

    if raw_crs is None:
        quarantine_artifact(raster_path, quarantine_dir, "Missing horizontal CRS WKT/EPSG")
        raise GeodeticIntegrityError(f"FAIL-CLOSED: {raster_path} lacks horizontal CRS.")

    crs = CRS.from_user_input(raw_crs)
    epsg = crs.to_epsg()
    if epsg != expected_epsg:
        reason = f"Horizontal EPSG mismatch: got {epsg}, expected {expected_epsg}"
        quarantine_artifact(raster_path, quarantine_dir, reason)
        raise GeodeticIntegrityError(f"FAIL-CLOSED: {reason}")

    axis_unit = crs.axis_info[0].unit_name.lower() if crs.axis_info else ""
    if "us survey foot" not in axis_unit and "foot_us" not in axis_unit:
        reason = f"Linear unit mismatch for EPSG:{expected_epsg}: got '{axis_unit}', expected US survey foot"
        quarantine_artifact(raster_path, quarantine_dir, reason)
        raise GeodeticIntegrityError(f"FAIL-CLOSED: {reason}")

    wkt_upper = crs.to_wkt().upper()
    vdatum = tags.get("VERTICAL_DATUM", "").strip().upper()
    if not vdatum and expected_vertical_datum in wkt_upper:
        vdatum = expected_vertical_datum

    geoid = tags.get("GEOID_MODEL", "").strip().upper()
    if not geoid and expected_geoid in wkt_upper:
        geoid = expected_geoid

    if vdatum != expected_vertical_datum:
        reason = (
            f"Vertical datum mismatch: got '{vdatum or 'UNDECLARED'}', "
            f"expected '{expected_vertical_datum}'. Ellipsoidal/NGVD29 mixing blocked."
        )
        quarantine_artifact(raster_path, quarantine_dir, reason)
        raise GeodeticIntegrityError(f"FAIL-CLOSED: {reason}")

    if geoid != expected_geoid:
        reason = (
            f"Geoid model mismatch: got '{geoid or 'UNDECLARED'}', "
            f"expected '{expected_geoid}' (do not silently relabel GEOID12B)."
        )
        quarantine_artifact(raster_path, quarantine_dir, reason)
        raise GeodeticIntegrityError(f"FAIL-CLOSED: {reason}")

    return GeodeticReceipt(
        file_path=str(raster_path.resolve()),
        sha256=compute_sha256(raster_path),
        horizontal_epsg=epsg,
        horizontal_units="US survey foot",
        vertical_datum=vdatum,
        geoid_model=geoid,
        epistemic_class="DERIVED",
        verified_at_utc=datetime.now(timezone.utc).isoformat(),
        status="VERIFIED_DATUM",
    )
