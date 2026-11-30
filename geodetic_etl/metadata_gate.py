#!/usr/bin/env python3
"""Fail-closed EPT source and vertical-reference eligibility checks."""
from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)
_SOURCE_HORIZONTAL_EPSG = 3857
_SOURCE_VERTICAL_EPSG = 5703
_SOURCE_VERTICAL_DATUM = "NAVD88"
_REQUIRED_GEOID_MODEL = "GEOID18"
_ALLOWED_VERTICAL_OPERATIONS = {"NOAA_VDATUM_GEOID18", "NGS_INTG_GEOID18", "NATIVE_GEOID18_VERIFIED"}


def _valid_sha256(value: Any) -> bool:
    return isinstance(value, str) and _SHA256_RE.fullmatch(value) is not None


def is_geodetically_runnable(project: Mapping[str, Any]) -> bool:
    """Return true only when source CRS, vertical reference, and evidence are verified."""
    if project.get("source_metadata_verified") is not True:
        return False
    if project.get("source_horizontal_epsg") != _SOURCE_HORIZONTAL_EPSG:
        return False
    if project.get("source_vertical_epsg") != _SOURCE_VERTICAL_EPSG:
        return False
    if project.get("source_vertical_datum") != _SOURCE_VERTICAL_DATUM:
        return False
    if project.get("source_geoid_model") != _REQUIRED_GEOID_MODEL:
        return False
    if project.get("vertical_transform_verified") is not True:
        return False
    if project.get("vertical_transform_operation") not in _ALLOWED_VERTICAL_OPERATIONS:
        return False
    return all(
        _valid_sha256(project.get(field))
        for field in (
            "source_metadata_sha256",
            "ept_json_sha256",
            "vertical_grid_sha256",
            "vertical_reference_evidence_sha256",
        )
    )


def validate_ept_document(
    document: Mapping[str, Any] | Any,
    project: Mapping[str, Any],
) -> tuple[bool, tuple[str, ...]]:
    """Validate EPT's declared SRS against an independently verified source assertion."""
    errors: list[str] = []
    if not isinstance(document, Mapping):
        return False, ("EPT_METADATA_NOT_OBJECT",)

    if project.get("source_metadata_verified") is not True:
        errors.append("SOURCE_METADATA_NOT_VERIFIED")

    if not is_geodetically_runnable(project):
        errors.append("VERTICAL_REFERENCE_NOT_VERIFIED")

    srs = document.get("srs")
    if not isinstance(srs, Mapping):
        errors.append("EPT_SRS_MISSING")
    else:
        if srs.get("authority") != "EPSG":
            errors.append("EPT_SRS_AUTHORITY_UNVERIFIED")

        horizontal = srs.get("horizontal")
        if isinstance(horizontal, bool) or horizontal != _SOURCE_HORIZONTAL_EPSG:
            errors.append("EPT_HORIZONTAL_CRS_MISMATCH")

        vertical = srs.get("vertical")
        if vertical is None:
            errors.append("EPT_VERTICAL_CRS_MISSING")
        elif isinstance(vertical, bool) or vertical != _SOURCE_VERTICAL_EPSG:
            errors.append("EPT_VERTICAL_CRS_MISMATCH")

    return not errors, tuple(dict.fromkeys(errors))
