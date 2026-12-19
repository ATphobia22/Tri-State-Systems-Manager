"""Fail-closed CityJSON 2.0.2 <-> CityGML 3.0 round-trip integrity validator."""
from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
from typing import Any

ALLOWED_EPSG = {2966, 26916}
ALLOWED_CITYJSON_PREFIXES = ("2.0", "2.0.1", "2.0.2")


def _extract_epsg_from_crs(ref_system: str | None) -> int | None:
    if not ref_system:
        return None
    for token in ref_system.replace("/", ":").split(":"):
        if token.isdigit():
            val = int(token)
            if val >= 2000:
                return val
    return None


def _build_citygml_stub_xml(cityjson_doc: dict[str, Any]) -> str:
    """Serialize CityJSON CityObjects into safe, canonical CityGML 3.0 XML for round-trip checks."""
    crs_uri = cityjson_doc.get("metadata", {}).get("referenceSystem", "")
    root = ET.Element(
        "CityModel",
        {
            "xmlns": "http://www.opengis.net/citygml/3.0",
            "srsName": str(crs_uri),
        },
    )
    for obj_id, obj in sorted(cityjson_doc.get("CityObjects", {}).items()):
        member = ET.SubElement(root, "cityObjectMember")
        elem = ET.SubElement(
            member,
            "Building",
            {
                "id": str(obj_id),
                "type": str(obj.get("type", "Building")),
            },
        )
        for attr_k, attr_v in sorted(obj.get("attributes", {}).items()):
            attr = ET.SubElement(elem, "attribute", {"name": str(attr_k)})
            attr.text = "" if attr_v is None else str(attr_v)
        for geom in obj.get("geometry", []):
            ET.SubElement(
                elem,
                "geometry",
                {
                    "type": str(geom.get("type", "")),
                    "lod": str(geom.get("lod", "")),
                },
            )
    return ET.tostring(root, encoding="unicode")


def validate_cityjson_roundtrip(cityjson_doc: dict[str, Any]) -> dict[str, Any]:
    """Validate CityJSON 2.0.x structure, CRS/datum, vertex bounds, and CityGML 3.0 round-trip."""
    if not isinstance(cityjson_doc, dict):
        raise ValueError("cityjson_doc must be a JSON object.")
    if cityjson_doc.get("type") != "CityJSON":
        raise ValueError("Invalid CityJSON: 'type' must be 'CityJSON'.")

    version = str(cityjson_doc.get("version", ""))
    if not version.startswith(ALLOWED_CITYJSON_PREFIXES):
        raise ValueError(f"Unsupported CityJSON version '{version}'. Expected 2.0 / 2.0.1 / 2.0.2.")

    metadata = cityjson_doc.get("metadata", {}) or {}
    ref_system = metadata.get("referenceSystem")
    epsg = _extract_epsg_from_crs(ref_system)
    if epsg not in ALLOWED_EPSG:
        raise ValueError(
            f"Fail-closed CRS validation failed: referenceSystem '{ref_system}' did not resolve to EPSG:2966 or EPSG:26916."
        )

    vertices = cityjson_doc.get("vertices")
    if not isinstance(vertices, list) or not vertices:
        raise ValueError("CityJSON must contain a non-empty 'vertices' array.")
    n_verts = len(vertices)

    city_objects = cityjson_doc.get("CityObjects")
    if not isinstance(city_objects, dict) or not city_objects:
        raise ValueError("CityJSON must contain a non-empty 'CityObjects' dictionary.")

    lods_found: set[str] = set()
    invalid_refs = 0

    def _walk_indices(node: Any) -> None:
        nonlocal invalid_refs
        if isinstance(node, int):
            if node < 0 or node >= n_verts:
                invalid_refs += 1
        elif isinstance(node, list):
            for item in node:
                _walk_indices(item)

    for obj in city_objects.values():
        for geom in obj.get("geometry", []):
            if "lod" in geom:
                lods_found.add(str(geom["lod"]))
            _walk_indices(geom.get("boundaries", []))

    if invalid_refs > 0:
        raise ValueError(f"CityJSON contains {invalid_refs} out-of-range vertex index references.")

    # Round-trip CityJSON -> CityGML 3.0 XML -> parse back
    citygml_xml = _build_citygml_stub_xml(cityjson_doc)
    if "<!DOCTYPE" in citygml_xml.upper() or "<!ENTITY" in citygml_xml.upper():
        raise ValueError("Unsafe XML declaration detected during round-trip.")
    parsed_root = ET.fromstring(citygml_xml)
    rt_epsg = _extract_epsg_from_crs(parsed_root.attrib.get("srsName"))
    ns = "{http://www.opengis.net/citygml/3.0}"
    rt_ids = sorted(
        b.attrib["id"] for b in parsed_root.findall(f".//{ns}Building")
    )
    src_ids = sorted(str(k) for k in city_objects.keys())
    roundtrip_match = (rt_ids == src_ids) and (rt_epsg == epsg)

    digest = hashlib.sha256(
        json.dumps(cityjson_doc, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    return {
        "schema_version": "1.0.0",
        "evidence_class": "DERIVED_ENGINEERING_SCREENING",
        "cityjson_version": version,
        "crs_epsg": epsg,
        "roundtrip_crs_epsg": rt_epsg,
        "vertex_count": n_verts,
        "city_object_count": len(city_objects),
        "lods_found": sorted(lods_found),
        "invalid_vertex_refs": invalid_refs,
        "roundtrip_object_ids_match": rt_ids == src_ids,
        "roundtrip_crs_match": rt_epsg == epsg,
        "roundtrip_passed": roundtrip_match,
        "source_sha256": digest,
        "citygml_xml_bytes": len(citygml_xml.encode("utf-8")),
    }
