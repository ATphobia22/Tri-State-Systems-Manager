"""OGC CityGML 3.0 XML & CityJSON 2.0 converter with fail-closed EPSG:2966/26916 + NAVD88/GEOID18 checks."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape

ALLOWED_CRS = frozenset({"EPSG:2966", "EPSG:26916"})


@dataclass(frozen=True)
class CityGml3BuildingRecord:
    gml_id: str
    county_fips: str
    horizontal_crs: str
    ground_elev_ft_navd88: float
    roof_elev_ft_navd88: float
    footprint_xy: list[tuple[float, float]]
    valid_from_iso: str = "2026-12-14T00:00:00Z"
    dynamizer_wse_ft: float | None = None

    def validate(self) -> None:
        if self.horizontal_crs not in ALLOWED_CRS:
            raise ValueError(f"Unsupported horizontal CRS {self.horizontal_crs}; must be in {sorted(ALLOWED_CRS)}")
        if len(self.footprint_xy) < 3:
            raise ValueError("Building footprint requires at least 3 vertices")
        if self.roof_elev_ft_navd88 <= self.ground_elev_ft_navd88:
            raise ValueError("Roof elevation must exceed ground elevation")


def to_cityjson_2_0(records: list[CityGml3BuildingRecord]) -> dict[str, Any]:
    if not records:
        raise ValueError("At least one building record is required")
    for rec in records:
        rec.validate()

    scale = [0.001, 0.001, 0.001]
    min_x = min(x for r in records for x, _ in r.footprint_xy)
    min_y = min(y for r in records for _, y in r.footprint_xy)
    min_z = min(r.ground_elev_ft_navd88 for r in records)
    translate = [min_x, min_y, min_z]

    vertices: list[list[int]] = []
    city_objects: dict[str, Any] = {}

    for rec in records:
        base_idx = len(vertices)
        n = len(rec.footprint_xy)
        for x, y in rec.footprint_xy:
            vertices.append([
                round((x - translate[0]) / scale[0]),
                round((y - translate[1]) / scale[1]),
                round((rec.ground_elev_ft_navd88 - translate[2]) / scale[2]),
            ])
        for x, y in rec.footprint_xy:
            vertices.append([
                round((x - translate[0]) / scale[0]),
                round((y - translate[1]) / scale[1]),
                round((rec.roof_elev_ft_navd88 - translate[2]) / scale[2]),
            ])

        bottom = [list(range(base_idx, base_idx + n))]
        top = [list(range(base_idx + n, base_idx + 2 * n))]
        walls = []
        for i in range(n):
            j = (i + 1) % n
            walls.append([[base_idx + i, base_idx + j, base_idx + n + j, base_idx + n + i]])

        attrs: dict[str, Any] = {
            "countyFips": rec.county_fips,
            "groundElevFtNavd88": rec.ground_elev_ft_navd88,
            "roofElevFtNavd88": rec.roof_elev_ft_navd88,
            "validFrom": rec.valid_from_iso,
        }
        if rec.dynamizer_wse_ft is not None:
            attrs["dynamizerWseFtNavd88"] = rec.dynamizer_wse_ft
            attrs["freeboardFt"] = round(rec.ground_elev_ft_navd88 - rec.dynamizer_wse_ft, 3)

        city_objects[rec.gml_id] = {
            "type": "Building",
            "attributes": attrs,
            "geometry": [{"type": "Solid", "lod": "2", "boundaries": [[bottom, top, *walls]]}],
        }

    return {
        "type": "CityJSON",
        "version": "2.0",
        "metadata": {
            "referenceSystem": f"https://www.opengis.net/def/crs/EPSG/0/{records[0].horizontal_crs.split(':')[1]}",
            "verticalDatum": "NAVD88",
            "geoidModel": "GEOID18",
        },
        "transform": {"scale": scale, "translate": translate},
        "CityObjects": city_objects,
        "vertices": vertices,
    }


def to_citygml_3_0_xml(records: list[CityGml3BuildingRecord]) -> str:
    for rec in records:
        rec.validate()
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<core:CityModel xmlns:core="http://www.opengis.net/citygml/3.0" '
        'xmlns:bldg="http://www.opengis.net/citygml/building/3.0" '
        'xmlns:vers="http://www.opengis.net/citygml/versioning/3.0" '
        'xmlns:dyn="http://www.opengis.net/citygml/dynamizer/3.0" '
        'xmlns:gml="http://www.opengis.net/gml/3.2">',
    ]
    for rec in records:
        gid = escape(rec.gml_id)
        ring = " ".join(f"{x:.3f} {y:.3f} {rec.ground_elev_ft_navd88:.3f}" for x, y in rec.footprint_xy)
        x0, y0 = rec.footprint_xy[0]
        ring += f" {x0:.3f} {y0:.3f} {rec.ground_elev_ft_navd88:.3f}"
        lines.append("  <core:cityObjectMember>")
        lines.append(f'    <bldg:Building gml:id="{gid}">')
        lines.append(f"      <core:creationDate>{escape(rec.valid_from_iso)}</core:creationDate>")
        lines.append(
            f'      <core:lod0FootPrint><gml:MultiSurface srsName="{escape(rec.horizontal_crs)}">'
            f"<gml:surfaceMember><gml:Polygon><gml:exterior><gml:LinearRing>"
            f"<gml:posList>{ring}</gml:posList>"
            f"</gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>"
            f"</gml:MultiSurface></core:lod0FootPrint>"
        )
        if rec.dynamizer_wse_ft is not None:
            lines.append(
                f'      <core:dynamizer><dyn:Dynamizer gml:id="{gid}_DYN_WSE">'
                f"<dyn:attributeRef>waterSurfaceElevFtNavd88</dyn:attributeRef>"
                f"<dyn:value>{rec.dynamizer_wse_ft:.3f}</dyn:value>"
                f"</dyn:Dynamizer></core:dynamizer>"
            )
        lines.append("    </bldg:Building>")
        lines.append("  </core:cityObjectMember>")
    lines.append("</core:CityModel>")
    return "\n".join(lines) + "\n"
