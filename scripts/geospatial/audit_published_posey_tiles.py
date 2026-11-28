#!/usr/bin/env python3
"""Audit published Posey 3D Tiles against official source OBJECTIDs.

This checks immutable bytes, 3D Tiles/GLB metadata and ID reconciliation. It
never certifies height accuracy, vertical datum, photorealism, survey quality,
or regulatory use. Exit 2 means an audit receipt was written but coverage or
integrity is incomplete.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
from pathlib import Path, PurePosixPath
from typing import Any


class AuditError(ValueError):
    """Malformed or unsafe audit input."""


def _safe_relative(value: str) -> bool:
    p = PurePosixPath(value)
    return bool(value) and not p.is_absolute() and "\\" not in value and all(
        part not in ("", ".", "..") for part in p.parts
    )


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuditError(f"invalid JSON: {path}") from exc


def _oid_from_record(record: dict[str, Any], field: str) -> int:
    attrs = record.get("attributes") or record.get("properties") or {}
    if not isinstance(attrs, dict):
        raise AuditError("source feature has no attributes/properties object")
    value = attrs.get(field)
    if value is None:
        folded = {str(k).casefold(): v for k, v in attrs.items()}
        value = folded.get(field.casefold())
    if type(value) is not int or value < 0:
        raise AuditError(f"invalid source OBJECTID field {field!r}")
    return value


def read_source_ids(inventory_path: Path, pages_dir: Path) -> tuple[dict[str, Any], set[int]]:
    inventory = _read_json(inventory_path)
    if inventory.get("source_identity_complete") is not True:
        raise AuditError("official source identity is not marked complete")
    field = inventory.get("source_objectid_field")
    if not isinstance(field, str) or not field.strip():
        raise AuditError("source inventory has no OBJECTID field")
    page_paths = sorted(pages_dir.glob("*.json"))
    if not page_paths:
        raise AuditError("no raw source pages found")
    ids: list[int] = []
    for page in page_paths:
        payload = _read_json(page)
        features = payload.get("features") if isinstance(payload, dict) else payload
        if not isinstance(features, list):
            raise AuditError(f"source page has no features array: {page.name}")
        for feature in features:
            if not isinstance(feature, dict):
                raise AuditError(f"invalid source feature in {page.name}")
            ids.append(_oid_from_record(feature, field))
    unique = set(ids)
    if len(ids) != len(unique):
        raise AuditError("duplicate OBJECTID in official source pages")
    expected = inventory.get("official_feature_count")
    if type(expected) is not int or len(unique) != expected:
        raise AuditError(f"official source count mismatch: {len(unique)} != {expected}")
    digest = hashlib.sha256(
        (json.dumps(sorted(unique), separators=(",", ":")) + "\n").encode()
    ).hexdigest()
    expected_digest = inventory.get("official_sorted_objectids_sha256")
    if not isinstance(expected_digest, str) or digest != expected_digest:
        raise AuditError("official sorted OBJECTID digest mismatch")
    return {
        "inventory_sha256": hashlib.sha256(inventory_path.read_bytes()).hexdigest(),
        "official_sorted_objectids_sha256": digest,
        "official_feature_count": len(unique),
        "source_page_count": len(page_paths),
        "source_crs_wkid": inventory.get("source_crs_wkid"),
        "source_has_z": inventory.get("source_has_z"),
        "survey_grade": inventory.get("survey_grade"),
        "heights_complete": inventory.get("heights_complete"),
        "dem_coverage_verified": inventory.get("dem_coverage_verified"),
    }, unique


def read_screening_ids(path: Path) -> set[int]:
    doc = _read_json(path)
    features = doc.get("features") if isinstance(doc, dict) else None
    if not isinstance(features, list):
        raise AuditError("screening GeoJSON has no features array")
    ids: list[int] = []
    for feature in features:
        props = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(props, dict):
            raise AuditError("screening feature has no properties")
        value = props.get("sourceObjectId", props.get("OBJECTID", props.get("objectid")))
        if isinstance(value, str) and value.isdigit():
            value = int(value)
        if type(value) is not int or value < 0:
            raise AuditError("screening feature has invalid sourceObjectId")
        ids.append(value)
    if len(ids) != len(set(ids)):
        raise AuditError("duplicate sourceObjectId in screening GeoJSON")
    return set(ids)


def _parse_glb(path: Path) -> tuple[set[int], dict[str, int]]:
    blob = path.read_bytes()
    if len(blob) < 20:
        raise AuditError(f"truncated GLB: {path}")
    magic, version, total = struct.unpack_from("<III", blob, 0)
    if magic != 0x46546C67 or version != 2 or total != len(blob):
        raise AuditError(f"invalid GLB header: {path}")
    offset = 12
    doc = None
    binary = None
    while offset + 8 <= len(blob):
        length, kind = struct.unpack_from("<I4s", blob, offset)
        offset += 8
        if length % 4 or length > len(blob) - offset:
            raise AuditError(f"GLB chunk exceeds file or is not 4-byte aligned: {path}")
        chunk = blob[offset:offset + length]
        offset += length
        if kind == b"JSON":
            try:
                doc = json.loads(chunk.decode("utf-8").rstrip(" \t\r\n\0"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise AuditError(f"invalid GLB JSON: {path}") from exc
        elif kind == b"BIN\0":
            binary = chunk
    if offset != len(blob) or not isinstance(doc, dict) or doc.get("asset", {}).get("version") != "2.0":
        raise AuditError(f"invalid GLB chunk layout or glTF version: {path}")
    if binary is None:
        raise AuditError(f"GLB has no binary chunk: {path}")
    tables = doc.get("extensions", {}).get("EXT_structural_metadata", {}).get("propertyTables", [])
    buffer_views = doc.get("bufferViews", [])
    ids: set[int] = set()
    rows = 0
    for table in tables:
        count = table.get("count")
        values_index = table.get("properties", {}).get("OBJECTID", {}).get("values")
        if type(count) is not int or count < 0 or type(values_index) is not int:
            raise AuditError(f"GLB lacks OBJECTID structural metadata: {path}")
        if values_index < 0 or values_index >= len(buffer_views):
            raise AuditError(f"GLB OBJECTID bufferView index out of range: {path}")
        view = buffer_views[values_index]
        start = view.get("byteOffset", 0)
        length = view.get("byteLength")
        if type(start) is not int or type(length) is not int or start < 0 or length < count * 4 or start + count * 4 > len(binary):
            raise AuditError(f"GLB OBJECTID bufferView is truncated: {path}")
        values = struct.unpack_from("<" + "I" * count, binary, start)
        if len(values) != len(set(values)) or any(value == 0 for value in values):
            raise AuditError(f"duplicate or invalid OBJECTID in GLB tile: {path}")
        ids.update(values)
        rows += count
    if rows == 0:
        raise AuditError(f"GLB contains no structural OBJECTID rows: {path}")
    for mesh in doc.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            feature_ids = primitive.get("extensions", {}).get("EXT_mesh_features", {}).get("featureIds", [])
            for feature_id in feature_ids:
                count = feature_id.get("featureCount")
                table_index = feature_id.get("propertyTable")
                if type(count) is not int or count < 0 or type(table_index) is not int or table_index < 0 or table_index >= len(tables):
                    raise AuditError(f"invalid EXT_mesh_features reference: {path}")
                if count != tables[table_index].get("count"):
                    raise AuditError(f"EXT_mesh_features count does not match property table: {path}")
    return ids, {
        "feature_rows": rows,
        "textures": len(doc.get("textures", [])),
        "images": len(doc.get("images", [])),
    }


def verify_checksum_manifest(folder: Path) -> dict[str, Any]:
    manifest = folder / "SHA256SUMS"
    if not manifest.is_file():
        raise AuditError("3D Tiles SHA256SUMS manifest missing")
    entries = 0
    verified = 0
    failures: list[str] = []
    seen: set[str] = set()
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"([0-9a-fA-F]{64})  (.+)", line)
        if not match:
            failures.append(f"malformed manifest line {entries + 1}")
            continue
        expected, relative = match.groups()
        if not _safe_relative(relative) or relative in seen:
            failures.append(f"unsafe or duplicate manifest path: {relative}")
            continue
        seen.add(relative)
        path = folder / relative
        if not path.is_file():
            failures.append(f"missing manifest file: {relative}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != expected.lower():
            failures.append(f"checksum mismatch: {relative}")
        else:
            verified += 1
        entries += 1
    actual = {
        p.relative_to(folder).as_posix()
        for p in folder.rglob("*")
        if p.is_file() and p.name != "SHA256SUMS"
    }
    for relative in sorted(actual - seen):
        failures.append(f"unmanifested file: {relative}")
    return {"entries": entries, "verified": verified, "failures": failures}


def audit(
    inventory_path: Path,
    source_pages_dir: Path,
    screening_geojson: Path,
    root_tileset_path: Path,
) -> dict[str, Any]:
    source_receipt, source_ids = read_source_ids(inventory_path, source_pages_dir)
    screening_ids = read_screening_ids(screening_geojson)
    root_tileset = _read_json(root_tileset_path)
    root_uri = root_tileset.get("root", {}).get("content", {}).get("uri")
    if not isinstance(root_uri, str) or not _safe_relative(root_uri):
        raise AuditError("root tileset has no safe nested tileset URI")
    root_folder = root_tileset_path.parent.resolve()
    nested_path = (root_folder / root_uri).resolve()
    if root_folder not in nested_path.parents or not nested_path.is_file():
        raise AuditError("root tileset nested content reference is missing or escapes root")
    nested = _read_json(nested_path)
    nested_folder = nested_path.parent
    checksum = verify_checksum_manifest(nested_folder)
    content_uri = nested.get("root", {}).get("content", {}).get("uri")
    if not isinstance(content_uri, str) or not _safe_relative(content_uri) or "{" not in content_uri:
        raise AuditError("nested tileset has no safe implicit content URI template")
    content_folder = (nested_folder / content_uri.split("{", 1)[0].rstrip("/")).resolve()
    if nested_folder.resolve() not in content_folder.parents or not content_folder.is_dir():
        raise AuditError("nested tileset content folder is missing or escapes root")
    glbs = sorted(content_folder.rglob("*.glb"))
    if not glbs:
        raise AuditError("nested tileset contains no GLB content")
    mesh_ids: set[int] = set()
    mesh_duplicates: set[int] = set()
    mesh_rows = 0
    texture_count = image_count = 0
    for glb in glbs:
        ids, counts = _parse_glb(glb)
        mesh_duplicates.update(mesh_ids.intersection(ids))
        mesh_ids.update(ids)
        mesh_rows += counts["feature_rows"]
        texture_count += counts["textures"]
        image_count += counts["images"]
    source_missing_screening = source_ids - screening_ids
    source_missing_mesh = source_ids - mesh_ids
    mesh_outside_source = mesh_ids - source_ids
    screening_outside_source = screening_ids - source_ids
    mesh_not_screening = mesh_ids - screening_ids
    screening_not_mesh = screening_ids - mesh_ids
    ktx2_count = sum(1 for p in nested_folder.rglob("*") if p.is_file() and p.suffix.lower() == ".ktx2")
    coverage_complete = not (
        source_missing_screening or source_missing_mesh or mesh_outside_source
        or screening_outside_source or mesh_duplicates or checksum["failures"]
    )
    return {
        "classification": "STRUCTURAL_AND_ID_AUDIT_ONLY_NOT_ENGINEERING_ACCEPTANCE",
        "source": source_receipt,
        "screening": {
            "feature_count": len(screening_ids),
            "missing_source_ids": len(source_missing_screening),
            "extra_ids_not_in_source": len(screening_outside_source),
        },
        "mesh": {
            "glb_count": len(glbs),
            "feature_row_count": mesh_rows,
            "unique_objectid_count": len(mesh_ids),
            "duplicate_objectid_count": len(mesh_duplicates),
            "source_ids_missing_from_mesh": len(source_missing_mesh),
            "mesh_ids_not_in_source": len(mesh_outside_source),
            "mesh_ids_not_in_screening": len(mesh_not_screening),
            "screening_ids_not_in_mesh": len(screening_not_mesh),
            "texture_count": texture_count,
            "image_count": image_count,
            "ktx2_asset_count": ktx2_count,
        },
        "tiles": {
            "root_tileset": str(root_tileset_path),
            "nested_tileset": str(nested_path),
            "nested_content_uri_template": content_uri,
            "checksum_manifest_entries": checksum["entries"],
            "checksum_manifest_verified": checksum["verified"],
            "checksum_failures": checksum["failures"],
        },
        "coverage_complete": coverage_complete,
        "engineering_use": False,
        "regulatory_use": False,
        "photorealistic_lod3_verified": False,
        "vertical_datum_verified": False,
        "survey_accuracy_verified": False,
        "human_engineering_review": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-inventory", type=Path, required=True)
    parser.add_argument("--source-pages-dir", type=Path, required=True)
    parser.add_argument("--screening-geojson", type=Path, required=True)
    parser.add_argument("--root-tileset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.source_inventory, args.source_pages_dir, args.screening_geojson, args.root_tileset)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "source": result["source"]["official_feature_count"],
        "screening": result["screening"]["feature_count"],
        "mesh": result["mesh"]["unique_objectid_count"],
        "coverage_complete": result["coverage_complete"],
        "checksum_failures": len(result["tiles"]["checksum_failures"]),
    }, sort_keys=True))
    return 0 if result["coverage_complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
