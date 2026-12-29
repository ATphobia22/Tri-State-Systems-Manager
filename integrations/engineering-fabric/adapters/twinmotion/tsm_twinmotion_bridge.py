# SPDX-License-Identifier: Apache-2.0
"""Fail-closed Twinmotion and Unreal Engine 5.x adapter receipt & Datasmith bridge.

Validates a ``TSM-AdapterReceipt-1.0`` package (SHA-256 integrity, path confinement,
and geodetic CRS/vertical-datum metadata), computes double-precision local ENU
scene offsets in Unreal centimeters without altering authoritative engineering
coordinates, and emits a well-formed ``.udatasmith`` presentation manifest
carrying explicit provenance tags.

Twinmotion and Unreal visual output is strictly ``PRESENTATION_EVIDENCE`` and
never supersedes licensed survey, terrain, or hydraulic solver records
(``human_authority_final = True``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SUPPORTED_SCHEMA_VERSION = "TSM-AdapterReceipt-1.0"
SUPPORTED_TARGETS = frozenset({"twinmotion", "unreal"})
SUPPORTED_EXTENSIONS = frozenset({".udatasmith", ".glb", ".gltf", ".ifc", ".fbx"})
ALLOWED_HORIZONTAL_CRS = frozenset({"EPSG:2966", "EPSG:26916"})
ALLOWED_VERTICAL_DATUM = frozenset({"NAVD88"})
ALLOWED_GEOID_MODELS = frozenset({"GEOID18"})
ALLOWED_UNITS = frozenset({"meter", "meters", "m", "us_survey_foot", "ft_us"})

US_SURVEY_FOOT_TO_METER = 1200.0 / 3937.0
METER_TO_UNREAL_CM = 100.0
MAX_LOCAL_OFFSET_M = 1_000_000.0


class GeodeticIntegrityError(ValueError):
    """Raised when required CRS, vertical datum, geoid, or epoch metadata is invalid."""


class ReceiptIntegrityError(ValueError):
    """Raised when a receipt fails schema, path confinement, or SHA-256 checks."""


@dataclass(frozen=True)
class VerifiedAsset:
    """An adapter package asset whose path and SHA-256 hash have been verified."""

    asset_id: str
    package_path: str
    resolved_path: Path
    extension: str
    sha256: str
    size_bytes: int
    translation_cm: tuple[float, float, float]


@dataclass(frozen=True)
class VerifiedReceipt:
    """Validated adapter receipt with geodetic anchor metadata and verified assets."""

    schema_version: str
    target: str
    model_id: str
    model_version: str
    horizontal_crs: str
    vertical_datum: str
    geoid_model: str
    epoch: str
    units: str
    origin_xyz_m: tuple[float, float, float]
    assets: tuple[VerifiedAsset, ...]
    epistemic_status: str = "PRESENTATION_EVIDENCE"
    human_authority_final: bool = True


def _unit_to_meters(units: str) -> float:
    norm = units.strip().lower()
    if norm in {"meter", "meters", "m"}:
        return 1.0
    if norm in {"us_survey_foot", "ft_us"}:
        return US_SURVEY_FOOT_TO_METER
    raise GeodeticIntegrityError(f"Unsupported linear unit: {units!r}")


def _validate_finite_triple(values: Any, label: str) -> tuple[float, float, float]:
    if not isinstance(values, (list, tuple)) or len(values) != 3:
        raise GeodeticIntegrityError(f"{label} must be a 3-element numeric sequence")
    out: list[float] = []
    for idx, raw in enumerate(values):
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise GeodeticIntegrityError(f"{label}[{idx}] must be numeric")
        val = float(raw)
        if not math.isfinite(val):
            raise GeodeticIntegrityError(f"{label}[{idx}] must be finite")
        out.append(val)
    return (out[0], out[1], out[2])


def to_unreal_cm_offset(
    point_xyz: tuple[float, float, float],
    origin_xyz_m: tuple[float, float, float],
    units: str,
) -> tuple[float, float, float]:
    """Convert engineering (E, N, Z) to local Unreal/Twinmotion centimeters.

    Uses double precision relative to ``origin_xyz_m`` (meters) and preserves the
    authoritative engineering coordinates separately in the manifest metadata.
    Unreal Engine uses a left-handed Z-up coordinate convention in centimeters;
    East (+X), North (-Y), Up (+Z) matches ENU-to-UE local handedness.
    """
    scale = _unit_to_meters(units)
    dx_m = point_xyz[0] * scale - origin_xyz_m[0]
    dy_m = point_xyz[1] * scale - origin_xyz_m[1]
    dz_m = point_xyz[2] * scale - origin_xyz_m[2]
    for axis, delta in (("X", dx_m), ("Y", dy_m), ("Z", dz_m)):
        if abs(delta) > MAX_LOCAL_OFFSET_M:
            raise GeodeticIntegrityError(
                f"Local offset on {axis} exceeds {MAX_LOCAL_OFFSET_M:.0f} m safety limit: {delta:.2f} m"
            )
    return (
        round(dx_m * METER_TO_UNREAL_CM, 4),
        round(-dy_m * METER_TO_UNREAL_CM, 4),
        round(dz_m * METER_TO_UNREAL_CM, 4),
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_adapter_receipt(receipt_path: str | Path) -> VerifiedReceipt:
    """Validate a ``TSM-AdapterReceipt-1.0`` JSON file fail-closed."""
    receipt_file = Path(receipt_path).resolve()
    if not receipt_file.is_file():
        raise ReceiptIntegrityError(f"Receipt file not found: {receipt_file}")

    try:
        payload = json.loads(receipt_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ReceiptIntegrityError(f"Invalid receipt JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise ReceiptIntegrityError("Receipt root must be a JSON object")

    schema_version = payload.get("schemaVersion")
    if schema_version != SUPPORTED_SCHEMA_VERSION:
        raise ReceiptIntegrityError(
            f"Unsupported schemaVersion {schema_version!r}; expected {SUPPORTED_SCHEMA_VERSION!r}"
        )

    target = str(payload.get("target", "")).strip().lower()
    if target not in SUPPORTED_TARGETS:
        raise ReceiptIntegrityError(
            f"Unsupported target {target!r}; expected one of {sorted(SUPPORTED_TARGETS)}"
        )

    model_id = str(payload.get("modelId", "")).strip()
    model_version = str(payload.get("modelVersion", "")).strip()
    if not model_id or not model_version:
        raise ReceiptIntegrityError("modelId and modelVersion are required non-empty strings")

    geo = payload.get("geodetic")
    if not isinstance(geo, dict):
        raise GeodeticIntegrityError("Receipt must include a 'geodetic' metadata object")

    horizontal_crs = str(geo.get("horizontalCrs", "")).strip().upper()
    if horizontal_crs not in ALLOWED_HORIZONTAL_CRS:
        raise GeodeticIntegrityError(
            f"Disallowed horizontalCrs {horizontal_crs!r}; allowed: {sorted(ALLOWED_HORIZONTAL_CRS)}"
        )

    vertical_datum = str(geo.get("verticalDatum", "")).strip().upper()
    if vertical_datum not in ALLOWED_VERTICAL_DATUM:
        raise GeodeticIntegrityError(
            f"Disallowed verticalDatum {vertical_datum!r}; allowed: {sorted(ALLOWED_VERTICAL_DATUM)}"
        )

    geoid_model = str(geo.get("geoidModel", "")).strip().upper()
    if geoid_model not in ALLOWED_GEOID_MODELS:
        raise GeodeticIntegrityError(
            f"Disallowed geoidModel {geoid_model!r}; allowed: {sorted(ALLOWED_GEOID_MODELS)}"
        )

    epoch = str(geo.get("epoch", "")).strip()
    if not epoch:
        raise GeodeticIntegrityError("geodetic.epoch is required")

    units = str(geo.get("units", "")).strip().lower()
    if units not in ALLOWED_UNITS:
        raise GeodeticIntegrityError(f"Unsupported geodetic.units {units!r}")

    scale = _unit_to_meters(units)
    raw_origin = _validate_finite_triple(geo.get("originXYZ"), "geodetic.originXYZ")
    origin_xyz_m = (raw_origin[0] * scale, raw_origin[1] * scale, raw_origin[2] * scale)

    raw_assets = payload.get("assets")
    if not isinstance(raw_assets, list) or not raw_assets:
        raise ReceiptIntegrityError("Receipt must contain a non-empty 'assets' list")

    package_root = receipt_file.parent
    verified_assets: list[VerifiedAsset] = []
    seen_ids: set[str] = set()

    for idx, item in enumerate(raw_assets):
        if not isinstance(item, dict):
            raise ReceiptIntegrityError(f"assets[{idx}] must be an object")

        asset_id = str(item.get("id", "")).strip()
        if not asset_id or asset_id in seen_ids:
            raise ReceiptIntegrityError(f"assets[{idx}] has missing or duplicate id: {asset_id!r}")
        seen_ids.add(asset_id)

        rel_path = str(item.get("packagePath", "")).strip()
        if not rel_path:
            raise ReceiptIntegrityError(f"Asset {asset_id!r} missing packagePath")

        resolved = (package_root / rel_path).resolve()
        try:
            resolved.relative_to(package_root)
        except ValueError as exc:
            raise ReceiptIntegrityError(
                f"Asset {asset_id!r} escapes package directory: {rel_path!r}"
            ) from exc

        if not resolved.is_file():
            raise ReceiptIntegrityError(f"Asset {asset_id!r} file not found: {rel_path!r}")

        ext = resolved.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise ReceiptIntegrityError(
                f"Asset {asset_id!r} has unsupported extension {ext!r}; allowed: {sorted(SUPPORTED_EXTENSIONS)}"
            )

        expected_sha = str(item.get("sha256", "")).strip().lower()
        if len(expected_sha) != 64 or any(ch not in "0123456789abcdef" for ch in expected_sha):
            raise ReceiptIntegrityError(f"Asset {asset_id!r} has invalid SHA-256 hex digest")

        actual_sha = _sha256_file(resolved)
        if actual_sha != expected_sha:
            raise ReceiptIntegrityError(
                f"Asset {asset_id!r} SHA-256 mismatch: expected {expected_sha}, got {actual_sha}"
            )

        if "anchorXYZ" in item:
            anchor = _validate_finite_triple(item["anchorXYZ"], f"assets[{idx}].anchorXYZ")
            translation_cm = to_unreal_cm_offset(anchor, origin_xyz_m, units)
        else:
            translation_cm = (0.0, 0.0, 0.0)

        verified_assets.append(
            VerifiedAsset(
                asset_id=asset_id,
                package_path=rel_path,
                resolved_path=resolved,
                extension=ext,
                sha256=actual_sha,
                size_bytes=resolved.stat().st_size,
                translation_cm=translation_cm,
            )
        )

    return VerifiedReceipt(
        schema_version=schema_version,
        target=target,
        model_id=model_id,
        model_version=model_version,
        horizontal_crs=horizontal_crs,
        vertical_datum=vertical_datum,
        geoid_model=geoid_model,
        epoch=epoch,
        units=units,
        origin_xyz_m=origin_xyz_m,
        assets=tuple(verified_assets),
    )


def build_datasmith_manifest_xml(receipt: VerifiedReceipt) -> str:
    """Build a deterministic ``.udatasmith`` XML scene manifest from a verified receipt."""
    root = ET.Element("DatasmithUnrealScene")
    ET.SubElement(root, "Version").text = "5.5"
    ET.SubElement(root, "SDKVersion").text = "5.5.0"

    host = ET.SubElement(root, "Host")
    host.text = "Tri-State Systems Manager"

    app = ET.SubElement(root, "Application", Vendor="ATphobia22", ProductName="TSM-AdapterBridge", ProductVersion=receipt.model_version)
    app.text = receipt.model_id

    meta = ET.SubElement(root, "MetaData", name=f"TSM_{receipt.model_id}_Provenance", reference=receipt.model_id)
    provenance_fields = {
        "schema_version": receipt.schema_version,
        "target": receipt.target,
        "model_id": receipt.model_id,
        "model_version": receipt.model_version,
        "horizontal_crs": receipt.horizontal_crs,
        "vertical_datum": receipt.vertical_datum,
        "geoid_model": receipt.geoid_model,
        "epoch": receipt.epoch,
        "units": receipt.units,
        "origin_easting_m": f"{receipt.origin_xyz_m[0]:.4f}",
        "origin_northing_m": f"{receipt.origin_xyz_m[1]:.4f}",
        "origin_elevation_m": f"{receipt.origin_xyz_m[2]:.4f}",
        "epistemic_status": receipt.epistemic_status,
        "human_authority_final": "true" if receipt.human_authority_final else "false",
    }
    for key, value in provenance_fields.items():
        ET.SubElement(meta, "KeyValueProperty", name=key, type="String", val=value)

    for asset in receipt.assets:
        tx, ty, tz = asset.translation_cm
        actor = ET.SubElement(root, "ActorMesh", name=asset.asset_id, label=asset.asset_id, layer="TSM_Verified")
        ET.SubElement(actor, "mesh", name=asset.asset_id)
        ET.SubElement(
            actor,
            "Transform",
            tx=f"{tx:.4f}",
            ty=f"{ty:.4f}",
            tz=f"{tz:.4f}",
            sx="1.0",
            sy="1.0",
            sz="1.0",
            qx="0.0",
            qy="0.0",
            qz="0.0",
            qw="1.0",
        )
        asset_meta = ET.SubElement(root, "MetaData", name=f"TSM_Asset_{asset.asset_id}", reference=asset.asset_id)
        ET.SubElement(asset_meta, "KeyValueProperty", name="package_path", type="String", val=asset.package_path)
        ET.SubElement(asset_meta, "KeyValueProperty", name="sha256", type="String", val=asset.sha256)
        ET.SubElement(asset_meta, "KeyValueProperty", name="size_bytes", type="String", val=str(asset.size_bytes))

    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TSM Twinmotion / Unreal Datasmith adapter bridge")
    sub = parser.add_subparsers(dest="command", required=True)

    p_verify = sub.add_parser("verify-receipt", help="Verify receipt schema, datums, and asset SHA-256 hashes")
    p_verify.add_argument("receipt", type=Path)

    p_build = sub.add_parser("build-manifest", help="Verify receipt and write a .udatasmith XML manifest")
    p_build.add_argument("receipt", type=Path)
    p_build.add_argument("-o", "--output", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        verified = verify_adapter_receipt(args.receipt)
        if args.command == "verify-receipt":
            print(
                json.dumps(
                    {
                        "ok": True,
                        "target": verified.target,
                        "modelId": verified.model_id,
                        "modelVersion": verified.model_version,
                        "horizontalCrs": verified.horizontal_crs,
                        "verticalDatum": verified.vertical_datum,
                        "geoidModel": verified.geoid_model,
                        "assetCount": len(verified.assets),
                        "epistemicStatus": verified.epistemic_status,
                        "humanAuthorityFinal": verified.human_authority_final,
                    },
                    indent=2,
                )
            )
            return 0

        xml_text = build_datasmith_manifest_xml(verified)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(xml_text, encoding="utf-8")
        print(json.dumps({"ok": True, "output": str(args.output), "assetCount": len(verified.assets)}))
        return 0
    except (GeodeticIntegrityError, ReceiptIntegrityError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(_main())
