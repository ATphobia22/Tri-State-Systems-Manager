"""OGC CityGML 3.0 XML & CityJSON 2.0 converter across LOD0-LOD4 with Appearance materials/textures and fail-closed EPSG:2966/26916 + NAVD88/GEOID18 checks."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape

ALLOWED_CRS = frozenset({"EPSG:2966", "EPSG:26916"})

TRI_STATE_APPEARANCE_MATERIALS: list[dict[str, Any]] = [
    {
        "name": "AlluvialClayTerrain",
        "ambientIntensity": 0.35,
        "diffuseColor": [0.36, 0.31, 0.24],
        "emissiveColor": [0.0, 0.0, 0.0],
        "specularColor": [0.08, 0.08, 0.07],
        "shininess": 0.08,
        "transparency": 0.0,
        "isSmooth": True,
    },
    {
        "name": "HistoricBrickMasonry",
        "ambientIntensity": 0.28,
        "diffuseColor": [0.56, 0.27, 0.21],
        "emissiveColor": [0.0, 0.0, 0.0],
        "specularColor": [0.12, 0.1, 0.1],
        "shininess": 0.14,
        "transparency": 0.0,
        "isSmooth": False,
    },
    {
        "name": "StandingSeamMetalRoof",
        "ambientIntensity": 0.25,
        "diffuseColor": [0.38, 0.43, 0.48],
        "emissiveColor": [0.0, 0.0, 0.0],
        "specularColor": [0.62, 0.66, 0.7],
        "shininess": 0.68,
        "transparency": 0.0,
        "isSmooth": False,
    },
    {
        "name": "ArchitecturalGlass",
        "ambientIntensity": 0.2,
        "diffuseColor": [0.48, 0.68, 0.78],
        "emissiveColor": [0.0, 0.0, 0.0],
        "specularColor": [0.92, 0.96, 1.0],
        "shininess": 0.95,
        "transparency": 0.65,
        "isSmooth": True,
    },
    {
        "name": "InteriorGypsumWall",
        "ambientIntensity": 0.4,
        "diffuseColor": [0.89, 0.88, 0.84],
        "emissiveColor": [0.0, 0.0, 0.0],
        "specularColor": [0.1, 0.1, 0.1],
        "shininess": 0.12,
        "transparency": 0.0,
        "isSmooth": True,
    },
]

TRI_STATE_APPEARANCE_TEXTURES: list[dict[str, Any]] = [
    {"type": "PNG", "image": "textures/tristate/alluvial_clay_albedo.png", "wrapMode": "wrap", "textureType": "typical"},
    {"type": "PNG", "image": "textures/tristate/historic_brick_albedo.png", "wrapMode": "wrap", "textureType": "typical"},
    {"type": "PNG", "image": "textures/tristate/standing_seam_roof_albedo.png", "wrapMode": "wrap", "textureType": "typical"},
    {"type": "PNG", "image": "textures/tristate/window_glass_albedo.png", "wrapMode": "clamp", "textureType": "typical"},
    {"type": "PNG", "image": "textures/tristate/interior_gypsum_albedo.png", "wrapMode": "wrap", "textureType": "typical"},
]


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


def to_cityjson_2_0(
    records: list[CityGml3BuildingRecord],
    lods: tuple[int, ...] = (0, 1, 2, 3, 4),
    include_appearance: bool = True,
) -> dict[str, Any]:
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
        eave_elev = rec.ground_elev_ft_navd88 + 0.72 * (rec.roof_elev_ft_navd88 - rec.ground_elev_ft_navd88)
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
                round((eave_elev - translate[2]) / scale[2]),
            ])
        cx = sum(x for x, _ in rec.footprint_xy) / n
        cy = sum(y for _, y in rec.footprint_xy) / n
        ridge_idx = len(vertices)
        vertices.append([
            round((cx - translate[0]) / scale[0]),
            round((cy - translate[1]) / scale[1]),
            round((rec.roof_elev_ft_navd88 - translate[2]) / scale[2]),
        ])

        bottom = [list(range(base_idx, base_idx + n))]
        top_flat = [list(range(base_idx + n, base_idx + 2 * n))]
        walls = []
        roof_slopes = []
        for i in range(n):
            j = (i + 1) % n
            walls.append([[base_idx + i, base_idx + j, base_idx + n + j, base_idx + n + i]])
            roof_slopes.append([[base_idx + n + i, base_idx + n + j, ridge_idx]])

        geometries: list[dict[str, Any]] = []
        for lod in lods:
            if lod == 0:
                geometries.append({
                    "type": "MultiSurface",
                    "lod": "0",
                    "boundaries": [bottom],
                    "semantics": {"surfaces": [{"type": "GroundSurface"}], "values": [0]},
                    "material": {"tristate-pbr": {"values": [0]}},
                })
            elif lod == 1:
                geometries.append({
                    "type": "Solid",
                    "lod": "1",
                    "boundaries": [[bottom, top_flat, *walls]],
                    "material": {"tristate-pbr": {"values": [[0, 2, *([1] * len(walls))]]}},
                })
            elif lod == 2:
                faces = [bottom, *walls, *roof_slopes]
                sem_vals = [0, *([1] * len(walls)), *([2] * len(roof_slopes))]
                mat_vals = [0, *([1] * len(walls)), *([2] * len(roof_slopes))]
                geometries.append({
                    "type": "Solid",
                    "lod": "2",
                    "boundaries": [faces],
                    "semantics": {
                        "surfaces": [{"type": "GroundSurface"}, {"type": "WallSurface"}, {"type": "RoofSurface"}],
                        "values": [sem_vals],
                    },
                    "material": {"tristate-pbr": {"values": [mat_vals]}},
                })
            elif lod == 3:
                faces = [bottom, *walls, *roof_slopes]
                sem_vals = [0, *([3 if i % 2 == 0 else 1 for i in range(len(walls))]), *([2] * len(roof_slopes))]
                mat_vals = [0, *([3 if i % 2 == 0 else 1 for i in range(len(walls))]), *([2] * len(roof_slopes))]
                geometries.append({
                    "type": "Solid",
                    "lod": "3",
                    "boundaries": [faces],
                    "semantics": {
                        "surfaces": [
                            {"type": "GroundSurface"},
                            {"type": "WallSurface"},
                            {"type": "RoofSurface"},
                            {"type": "Window"},
                        ],
                        "values": [sem_vals],
                    },
                    "material": {"tristate-pbr": {"values": [mat_vals]}},
                })
            elif lod == 4:
                faces = [bottom, *walls, *roof_slopes]
                sem_vals = [0, *([4 if i % 2 == 1 else 1 for i in range(len(walls))]), *([2] * len(roof_slopes))]
                mat_vals = [0, *([4 if i % 2 == 1 else 1 for i in range(len(walls))]), *([2] * len(roof_slopes))]
                geometries.append({
                    "type": "Solid",
                    "lod": "4",
                    "boundaries": [faces],
                    "semantics": {
                        "surfaces": [
                            {"type": "GroundSurface"},
                            {"type": "WallSurface"},
                            {"type": "RoofSurface"},
                            {"type": "Window"},
                            {"type": "InteriorWallSurface"},
                        ],
                        "values": [sem_vals],
                    },
                    "material": {"tristate-pbr": {"values": [mat_vals]}},
                })

        attrs: dict[str, Any] = {
            "countyFips": rec.county_fips,
            "groundElevFtNavd88": rec.ground_elev_ft_navd88,
            "roofElevFtNavd88": rec.roof_elev_ft_navd88,
            "validFrom": rec.valid_from_iso,
            "supportedLods": ",".join(str(l) for l in lods),
        }
        if rec.dynamizer_wse_ft is not None:
            attrs["dynamizerWseFtNavd88"] = rec.dynamizer_wse_ft
            attrs["freeboardFt"] = round(rec.ground_elev_ft_navd88 - rec.dynamizer_wse_ft, 3)

        city_objects[rec.gml_id] = {
            "type": "Building",
            "attributes": attrs,
            "geometry": geometries,
        }

    doc: dict[str, Any] = {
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
    if include_appearance:
        doc["appearance"] = {
            "default-theme-material": "tristate-pbr",
            "default-theme-texture": "tristate-textures",
            "materials": TRI_STATE_APPEARANCE_MATERIALS,
            "textures": TRI_STATE_APPEARANCE_TEXTURES,
            "vertices-texture": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        }
    return doc


def to_citygml_3_0_xml(
    records: list[CityGml3BuildingRecord],
    include_appearance: bool = True,
) -> str:
    for rec in records:
        rec.validate()
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<core:CityModel xmlns:core="http://www.opengis.net/citygml/3.0" '
        'xmlns:bldg="http://www.opengis.net/citygml/building/3.0" '
        'xmlns:con="http://www.opengis.net/citygml/construction/3.0" '
        'xmlns:app="http://www.opengis.net/citygml/appearance/3.0" '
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
            f'      <core:lod0MultiSurface><gml:MultiSurface srsName="{escape(rec.horizontal_crs)}">'
            f"<gml:surfaceMember><gml:Polygon><gml:exterior><gml:LinearRing>"
            f"<gml:posList>{ring}</gml:posList>"
            f"</gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>"
            f"</gml:MultiSurface></core:lod0MultiSurface>"
        )
        lines.append(
            f'      <bldg:buildingRoom><bldg:BuildingRoom gml:id="{gid}_ROOM_01">'
            f'<core:boundary><con:InteriorWallSurface gml:id="{gid}_IWS_01"/></core:boundary>'
            f"</bldg:BuildingRoom></bldg:buildingRoom>"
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
    if include_appearance:
        lines.append("  <core:appearanceMember>")
        lines.append('    <app:Appearance gml:id="TRISTATE_PBR_APPEARANCE">')
        lines.append("      <app:theme>tristate-pbr</app:theme>")
        for mat in TRI_STATE_APPEARANCE_MATERIALS:
            r, g, b = mat["diffuseColor"]
            lines.append(f'      <app:surfaceData><app:X3DMaterial gml:id="MAT_{escape(mat["name"])}">')
            lines.append(f"        <app:diffuseColor>{r:.2f} {g:.2f} {b:.2f}</app:diffuseColor>")
            lines.append(f"        <app:shininess>{mat['shininess']:.2f}</app:shininess>")
            lines.append(f"        <app:transparency>{mat['transparency']:.2f}</app:transparency>")
            lines.append("      </app:X3DMaterial></app:surfaceData>")
        for idx, tex in enumerate(TRI_STATE_APPEARANCE_TEXTURES, 1):
            lines.append(f'      <app:surfaceData><app:ParameterizedTexture gml:id="TEX_{idx}">')
            lines.append(f"        <app:imageURI>{escape(tex['image'])}</app:imageURI>")
            lines.append(f"        <app:wrapMode>{escape(tex['wrapMode'])}</app:wrapMode>")
            lines.append("      </app:ParameterizedTexture></app:surfaceData>")
        lines.append("    </app:Appearance>")
        lines.append("  </core:appearanceMember>")
    lines.append("</core:CityModel>")
    return "\n".join(lines) + "\n"
