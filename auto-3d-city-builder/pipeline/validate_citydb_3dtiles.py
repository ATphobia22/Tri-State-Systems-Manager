#!/usr/bin/env python3
"""Fail-closed validation and provenance packaging for CityDB 3D Tiles 1.1 output."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


HEX_SHA256 = re.compile(r"^[a-f0-9]{64}$")
METADATA_EXTENSION = "EXT_structural_metadata"


class ValidationError(ValueError):
    """Raised when an input receipt or generated tileset violates TSM policy."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"cannot read JSON document {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValidationError(f"JSON document must contain an object: {path}")
    return value


def require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a non-empty string")
    return value.strip()


def require_sha256(value: Any, field: str) -> str:
    if not isinstance(value, str) or HEX_SHA256.fullmatch(value) is None:
        raise ValidationError(f"{field} must be a lowercase SHA-256 hex digest")
    return value


def validate_input_receipt(receipt: dict[str, Any]) -> dict[str, Any]:
    required = {
        "schema_version", "dataset_id", "canonical_epsg", "source_horizontal_crs",
        "horizontal_transform_operation", "horizontal_transform_evidence_sha256", "source_manifest_uri",
        "official_sorted_objectids_sha256", "database_import_receipt_uri",
        "vertical_datum", "vertical_datum_verified", "source_vertical_datum",
        "vertical_operation", "source_manifest_sha256", "database_import_sha256",
        "database_feature_count", "verified_by", "reviewer_role", "reviewed_at",
    }
    missing = sorted(required - receipt.keys())
    if missing:
        raise ValidationError("input receipt is missing required fields: " + ", ".join(missing))
    unknown = sorted(receipt.keys() - required)
    if unknown:
        raise ValidationError("input receipt contains unsupported fields: " + ", ".join(unknown))
    if receipt["schema_version"] != "1.0.0":
        raise ValidationError("unsupported input receipt schema_version")
    require_text(receipt["dataset_id"], "dataset_id")
    if receipt["canonical_epsg"] != 26916:
        raise ValidationError("canonical_epsg must be 26916 (NAD83 / UTM zone 16N)")
    source_crs = require_text(receipt["source_horizontal_crs"], "source_horizontal_crs")
    if re.fullmatch(r"EPSG:[0-9]{3,6}", source_crs) is None:
        raise ValidationError("source_horizontal_crs must use an explicit EPSG identifier")
    require_text(receipt["horizontal_transform_operation"], "horizontal_transform_operation")
    require_sha256(receipt["horizontal_transform_evidence_sha256"], "horizontal_transform_evidence_sha256")
    if receipt["vertical_datum"] != "NAVD88" or receipt["vertical_datum_verified"] is not True:
        raise ValidationError("vertical datum must be explicitly verified as NAVD88")
    source_vertical = receipt["source_vertical_datum"]
    if source_vertical not in {"NAVD88", "ELLIPSOID_WGS84", "NGVD29"}:
        raise ValidationError("source_vertical_datum must be NAVD88, ELLIPSOID_WGS84, or NGVD29")
    operation = receipt["vertical_operation"]
    if not isinstance(operation, dict):
        raise ValidationError("vertical_operation must be an object")
    allowed_operation_fields = {"method", "operation_name", "evidence_uri", "evidence_sha256", "grid_name", "grid_sha256"}
    unknown_operation_fields = sorted(operation.keys() - allowed_operation_fields)
    if unknown_operation_fields:
        raise ValidationError("vertical_operation contains unsupported fields: " + ", ".join(unknown_operation_fields))
    method = operation.get("method")
    if method not in {"IDENTITY_NAVD88", "GEOID18", "VERTCON3"}:
        raise ValidationError("vertical_operation.method must be IDENTITY_NAVD88, GEOID18, or VERTCON3")
    require_text(operation.get("operation_name"), "vertical_operation.operation_name")
    evidence_uri = require_text(operation.get("evidence_uri"), "vertical_operation.evidence_uri")
    if not urlsplit(evidence_uri).scheme:
        raise ValidationError("vertical_operation.evidence_uri must be an absolute URI")
    require_sha256(operation.get("evidence_sha256"), "vertical_operation.evidence_sha256")
    if method == "IDENTITY_NAVD88" and source_vertical != "NAVD88":
        raise ValidationError("IDENTITY_NAVD88 requires source_vertical_datum NAVD88")
    if method == "GEOID18":
        if source_vertical != "ELLIPSOID_WGS84":
            raise ValidationError("GEOID18 conversion requires source_vertical_datum ELLIPSOID_WGS84")
        if operation.get("grid_name") != "GEOID18":
            raise ValidationError("GEOID18 conversion must identify the GEOID18 grid")
        require_sha256(operation.get("grid_sha256"), "vertical_operation.grid_sha256")
    if method == "VERTCON3":
        if source_vertical != "NGVD29":
            raise ValidationError("VERTCON3 conversion requires source_vertical_datum NGVD29")
        require_text(operation.get("grid_name"), "vertical_operation.grid_name")
        require_sha256(operation.get("grid_sha256"), "vertical_operation.grid_sha256")
    for field in ("source_manifest_uri", "database_import_receipt_uri"):
        evidence_uri = require_text(receipt[field], field)
        if not urlsplit(evidence_uri).scheme:
            raise ValidationError(field + " must be an absolute URI")
    require_sha256(receipt["official_sorted_objectids_sha256"], "official_sorted_objectids_sha256")
    require_sha256(receipt["source_manifest_sha256"], "source_manifest_sha256")
    require_sha256(receipt["database_import_sha256"], "database_import_sha256")
    count = receipt["database_feature_count"]
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValidationError("database_feature_count must be a positive integer")
    require_text(receipt["verified_by"], "verified_by")
    require_text(receipt["reviewer_role"], "reviewer_role")
    reviewed_at = require_text(receipt["reviewed_at"], "reviewed_at")
    try:
        parsed = datetime.fromisoformat(reviewed_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError("reviewed_at must be an RFC 3339 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValidationError("reviewed_at must include an explicit timezone")
    return receipt


def parse_glb(path: Path) -> dict[str, Any]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ValidationError(f"cannot read GLB {path}: {exc}") from exc
    if len(data) < 20:
        raise ValidationError(f"{path}: GLB is truncated")
    magic, version, total_length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2 or total_length != len(data):
        raise ValidationError(f"{path}: invalid GLB 2.0 header or total length")
    offset = 12
    document: dict[str, Any] | None = None
    while offset < len(data):
        if offset + 8 > len(data):
            raise ValidationError(f"{path}: truncated GLB chunk header")
        chunk_length, chunk_type = struct.unpack_from("<I4s", data, offset)
        offset += 8
        if chunk_length < 0 or offset + chunk_length > len(data):
            raise ValidationError(f"{path}: GLB chunk exceeds file boundary")
        chunk = data[offset:offset + chunk_length]
        offset += chunk_length
        if chunk_type == b"JSON":
            try:
                value = json.loads(chunk.rstrip(b" \t\r\n\x00").decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValidationError(f"{path}: invalid GLB JSON chunk: {exc}") from exc
            if not isinstance(value, dict):
                raise ValidationError(f"{path}: GLB JSON chunk must be an object")
            document = value
    if document is None:
        raise ValidationError(f"{path}: GLB has no JSON chunk")
    if document.get("asset", {}).get("version") != "2.0":
        raise ValidationError(f"{path}: glTF asset.version must be 2.0")
    if METADATA_EXTENSION not in document.get("extensionsUsed", []):
        raise ValidationError(f"{path}: {METADATA_EXTENSION} is not declared in extensionsUsed")
    extension = document.get("extensions", {}).get(METADATA_EXTENSION)
    if not isinstance(extension, dict):
        raise ValidationError(f"{path}: {METADATA_EXTENSION} payload is missing")
    property_tables = extension.get("propertyTables")
    if not isinstance(property_tables, list) or not property_tables:
        raise ValidationError(f"{path}: structural metadata has no property tables")
    for index, table in enumerate(property_tables):
        if not isinstance(table, dict) or not isinstance(table.get("properties"), dict) or not table["properties"]:
            raise ValidationError(f"{path}: property table {index} has no properties")
        count = table.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 1:
            raise ValidationError(f"{path}: property table {index} has invalid feature count")
    return document


def validate_tileset(tileset_path: Path) -> tuple[dict[str, Any], list[Path]]:
    tileset = read_json(tileset_path)
    asset = tileset.get("asset")
    if not isinstance(asset, dict) or asset.get("version") != "1.1":
        raise ValidationError("tileset asset.version must be exactly 1.1")
    root = tileset.get("root")
    if not isinstance(root, dict):
        raise ValidationError("tileset root must be an object")
    if not isinstance(root.get("boundingVolume"), dict):
        raise ValidationError("tileset root must declare a boundingVolume")
    geometric_error = tileset.get("geometricError")
    if isinstance(geometric_error, bool) or not isinstance(geometric_error, (int, float)) or not math.isfinite(geometric_error) or geometric_error < 0:
        raise ValidationError("tileset geometricError must be finite and non-negative")
    tile_root = tileset_path.parent.resolve()
    for path in tile_root.rglob("*"):
        if path.is_symlink():
            raise ValidationError(f"symlink content is not allowed: {path}")
    glbs = sorted(path for path in tile_root.rglob("*.glb") if path.is_file())
    if not glbs:
        raise ValidationError("tileset contains no GLB payloads")
    for path in glbs:
        parse_glb(path)
    subtrees = sorted(path for path in tile_root.rglob("*.subtree") if path.is_file())
    for path in subtrees:
        if path.stat().st_size == 0:
            raise ValidationError(f"empty implicit subtree: {path}")
    return tileset, glbs


def write_provenance_manifest(
    tile_root: Path,
    tileset_path: Path,
    receipt_path: Path,
    receipt: dict[str, Any],
    glbs: list[Path],
    tool_image: str,
) -> dict[str, Any]:
    files = sorted(path for path in tile_root.rglob("*") if path.is_file() and path.name not in {"tsm-tileset-manifest.json", "SHA256SUMS"})
    file_records = [
        {"path": path.relative_to(tile_root).as_posix(), "sha256": sha256_file(path), "size_bytes": path.stat().st_size}
        for path in files
    ]
    manifest = {
        "schema_version": "1.0.0",
        "dataset_id": receipt["dataset_id"],
        "created_at": datetime.now().astimezone().isoformat(),
        "tool": {"name": "citydb-3dtiler", "image": tool_image},
        "format": {"name": "OGC 3D Tiles", "version": "1.1", "payload": "glTF 2.0"},
        "metadata_extension": METADATA_EXTENSION,
        "canonical_epsg": 26916,
        "vertical_datum": "NAVD88",
        "vertical_datum_verified": True,
        "vertical_operation_method": receipt["vertical_operation"]["method"],
        "input_receipt_sha256": sha256_file(receipt_path),
        "source_manifest_uri": receipt["source_manifest_uri"],
        "source_manifest_sha256": receipt["source_manifest_sha256"],
        "official_sorted_objectids_sha256": receipt["official_sorted_objectids_sha256"],
        "database_import_receipt_uri": receipt["database_import_receipt_uri"],
        "database_import_sha256": receipt["database_import_sha256"],
        "database_feature_count": receipt["database_feature_count"],
        "tileset_sha256": sha256_file(tileset_path),
        "glb_count": len(glbs),
        "authority_class": "DERIVED",
        "engineering_use": False,
        "regulatory_use": False,
        "files": file_records,
    }
    manifest_path = tile_root / "tsm-tileset-manifest.json"
    temporary = manifest_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(manifest_path)
    sums = []
    for path in sorted(p for p in tile_root.rglob("*") if p.is_file() and p.name != "SHA256SUMS"):
        sums.append(f"{sha256_file(path)}  {path.relative_to(tile_root).as_posix()}\n")
    (tile_root / "SHA256SUMS").write_text("".join(sums), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tileset", required=True, type=Path)
    parser.add_argument("--input-receipt", required=True, type=Path)
    parser.add_argument("--tool-image", required=True)
    args = parser.parse_args()
    try:
        receipt = validate_input_receipt(read_json(args.input_receipt))
        if not args.tileset.is_file():
            raise ValidationError(f"tileset does not exist: {args.tileset}")
        tileset, glbs = validate_tileset(args.tileset)
        manifest = write_provenance_manifest(args.tileset.parent, args.tileset, args.input_receipt, receipt, glbs, args.tool_image)
        print(json.dumps({
            "ok": True,
            "tileset": str(args.tileset),
            "asset_version": tileset["asset"]["version"],
            "glb_count": len(glbs),
            "structural_metadata_extension": METADATA_EXTENSION,
            "input_receipt_sha256": manifest["input_receipt_sha256"],
            "authority_class": manifest["authority_class"],
            "engineering_use": manifest["engineering_use"],
            "regulatory_use": manifest["regulatory_use"],
        }, sort_keys=True))
        return 0
    except (OSError, ValidationError, KeyError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
