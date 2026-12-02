#!/usr/bin/env python3
"""Emit CityGML 2.0 LoD1 Building solids from 2D footprints + measuredHeight."""
from __future__ import annotations
import argparse, json, xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Iterable
GML_NS, CORE_NS, BLDG_NS = "http://www.opengis.net/gml", "http://www.opengis.net/citygml/2.0", "http://www.opengis.net/citygml/building/2.0"
NSMAP = {"gml": GML_NS, "core": CORE_NS, "bldg": BLDG_NS}
def _register_ns():
    for p, u in NSMAP.items(): ET.register_namespace(p, u)
def close_ring(ring):
    if not ring: return ring
    if ring[0][0] != ring[-1][0] or ring[0][1] != ring[-1][1]: return ring + [ring[0]]
    return ring
def polygon_coords(geom):
    t, coords = geom.get("type"), geom.get("coordinates")
    if t == "Polygon": return [coords[0]] if coords else []
    if t == "MultiPolygon": return [poly[0] for poly in (coords or []) if poly]
    return []
def _surface_pts(parent, sid, pts):
    sm = ET.SubElement(parent, f"{{{GML_NS}}}surfaceMember")
    poly = ET.SubElement(sm, f"{{{GML_NS}}}Polygon"); poly.set(f"{{{GML_NS}}}id", sid)
    ext = ET.SubElement(poly, f"{{{GML_NS}}}exterior")
    lr = ET.SubElement(ext, f"{{{GML_NS}}}LinearRing")
    pos = ET.SubElement(lr, f"{{{GML_NS}}}posList"); pos.set("srsDimension", "3")
    pos.text = " ".join(f"{p[0]} {p[1]} {p[2]}" for p in pts)
def _surface(parent, sid, ring_2d, z):
    _surface_pts(parent, sid, [[float(p[0]), float(p[1]), z] for p in close_ring(ring_2d)])
def building_element(parent, gml_id, rings, height, ground_z=0.0):
    bldg = ET.SubElement(parent, f"{{{BLDG_NS}}}Building"); bldg.set(f"{{{GML_NS}}}id", gml_id)
    mh = ET.SubElement(bldg, f"{{{BLDG_NS}}}measuredHeight"); mh.set("uom", "m"); mh.text = f"{height:.3f}"
    lod1 = ET.SubElement(bldg, f"{{{BLDG_NS}}}lod1Solid")
    solid = ET.SubElement(lod1, f"{{{GML_NS}}}Solid")
    exterior = ET.SubElement(solid, f"{{{GML_NS}}}exterior")
    cs = ET.SubElement(exterior, f"{{{GML_NS}}}CompositeSurface")
    top_z = ground_z + height
    for ri, ring in enumerate(rings):
        ring = close_ring(ring)
        _surface(cs, f"{gml_id}_floor_{ri}", ring, ground_z)
        _surface(cs, f"{gml_id}_roof_{ri}", list(reversed(ring)), top_z)
        for i in range(len(ring) - 1):
            a, b = ring[i], ring[i + 1]
            wall_pts = [[float(a[0]), float(a[1]), ground_z], [float(b[0]), float(b[1]), ground_z],
                        [float(b[0]), float(b[1]), top_z], [float(a[0]), float(a[1]), top_z],
                        [float(a[0]), float(a[1]), ground_z]]
            _surface_pts(cs, f"{gml_id}_wall_{ri}_{i}", wall_pts)
def emit(features, height_attr, default_height, srs_name):
    _register_ns()
    root = ET.Element(f"{{{CORE_NS}}}CityModel"); root.set(f"{{{GML_NS}}}id", "tri-state-lod1")
    count = 0
    for i, feat in enumerate(features):
        geom, props = feat.get("geometry") or {}, feat.get("properties") or {}
        rings = polygon_coords(geom)
        if not rings: continue
        try: height = float(props[height_attr]) if props.get(height_attr) is not None else default_height
        except (TypeError, ValueError): height = default_height
        if height <= 0: height = default_height
        gml_id = str(props.get("id") or props.get("gml_id") or f"bldg_{i}")
        member = ET.SubElement(root, f"{{{CORE_NS}}}cityObjectMember")
        building_element(member, gml_id, rings, height); count += 1
    if count == 0: raise SystemExit("no polygon features to emit")
    return ET.ElementTree(root)
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--footprints", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--height-attr", default="measuredHeight")
    ap.add_argument("--default-height", type=float, default=6.0)
    ap.add_argument("--srs", default="EPSG:26916")
    args = ap.parse_args()
    data = json.loads(args.footprints.read_text(encoding="utf-8"))
    feats = data.get("features") if data.get("type") == "FeatureCollection" else [data]
    tree = emit(feats, args.height_attr, args.default_height, args.srs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tree.write(args.out, encoding="utf-8", xml_declaration=True)
    print(args.out); return 0
if __name__ == "__main__": raise SystemExit(main())
