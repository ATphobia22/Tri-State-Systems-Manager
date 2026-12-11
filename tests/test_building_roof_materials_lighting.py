import importlib.util
import json
import struct
import sys
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "geospatial" / "build-building-3d-tiles.py"
spec = importlib.util.spec_from_file_location("building_tiles_detailed", MODULE_PATH)
assert spec is not None and spec.loader is not None
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


class BuildingRoofAndMaterialTests(unittest.TestCase):
    def _sample_poly(self):
        return mod.geometry_for_feature({
            "type": "Polygon",
            "coordinates": [[
                [-87.8952, 37.9321],
                [-87.8950, 37.9321],
                [-87.8950, 37.9323],
                [-87.8952, 37.9323],
                [-87.8952, 37.9321],
            ]],
        })

    def test_gabled_and_hipped_roofs_produce_valid_multimaterial_glb(self):
        polys = self._sample_poly()
        origin = mod.surface(-87.8951, 37.9322)
        axes = mod.enu_basis(-87.8951, 37.9322)

        for shape in ("gabled", "hipped", "flat"):
            ridge = 0.0 if shape == "flat" else 2.8
            mesh = mod.build_pitched_roof_prism(
                polys, base_z_m=110.0, eave_z_m=116.0, ridge_height_m=ridge,
                origin=origin, axes=axes, roof_shape=shape,
            )
            self.assertGreater(len(mesh["wall_positions"]), 0)
            self.assertGreater(len(mesh["roof_positions"]), 0)
            self.assertEqual(len(mesh["wall_positions"]), len(mesh["wall_uvs"]))
            self.assertEqual(len(mesh["roof_positions"]), len(mesh["roof_uvs"]))

            raw_glb = mod.glb_detailed(mesh)
            magic, version, length = struct.unpack("<4sII", raw_glb[:12])
            self.assertEqual(magic, b"glTF")
            self.assertEqual(version, 2)
            self.assertEqual(length, len(raw_glb))

            json_len, json_tag = struct.unpack("<I4s", raw_glb[12:20])
            self.assertEqual(json_tag, b"JSON")
            doc = json.loads(raw_glb[20:20 + json_len].decode("utf-8"))
            self.assertEqual(len(doc["materials"]), 2)
            self.assertEqual(doc["materials"][0]["name"], "tsm-wall-pbr")
            self.assertEqual(doc["materials"][1]["name"], "tsm-roof-pbr")
            self.assertEqual(len(doc["meshes"][0]["primitives"]), 2)
            self.assertIn("TEXCOORD_0", doc["meshes"][0]["primitives"][0]["attributes"])
            self.assertIn("TEXCOORD_0", doc["meshes"][0]["primitives"][1]["attributes"])


if __name__ == "__main__":
    unittest.main()
