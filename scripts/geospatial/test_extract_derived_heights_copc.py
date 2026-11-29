#!/usr/bin/env python3
"""Regression: COPC tiles are decompressed once per tile, not once per building."""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from scripts.geospatial import extract_derived_heights_copc as copc


class CopcTileReuseTests(unittest.TestCase):
    def setUp(self):
        self.ring = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0),
                     (0.0, 10.0), (0.0, 0.0)]
        # 10 ground returns at 100 ft and 10 footprint-clipped Class 1
        # roof returns at 120 ft, meeting the unmodified extraction thresholds.
        self.las = SimpleNamespace(
            x=np.array([5.0] * 20),
            y=np.array([5.0] * 20),
            z=np.array([100.0] * 10 + [120.0] * 10),
            classification=np.array([2] * 10 + [1] * 10),
        )

    def test_multiple_buildings_share_one_decompression(self):
        with patch.object(copc.laspy, "read", return_value=self.las) as read:
            arrays = copc.load_tile_arrays("one-tile.copc.laz")
            first = copc.extract_derived_height("one-tile.copc.laz", self.ring, arrays)
            second = copc.extract_derived_height("one-tile.copc.laz", self.ring, arrays)
            read.assert_called_once_with("one-tile.copc.laz")
        self.assertEqual(first["lidarHeightStatus"], "OK")
        self.assertEqual(first["heightProvenance"], "DERIVED")
        self.assertEqual(first["lidarHeightFt"], 20.0)
        self.assertEqual(first, second)

    def test_backward_compatible_single_building_path(self):
        with patch.object(copc.laspy, "read", return_value=self.las) as read:
            result = copc.extract_derived_height("tile.laz", self.ring)
            read.assert_called_once_with("tile.laz")
        self.assertEqual(result["lidarHeightStatus"], "OK")

    def test_unreadable_tile_is_explicitly_unavailable(self):
        with patch.object(copc.laspy, "read", side_effect=OSError("corrupt tile")):
            result = copc.extract_derived_height("tile.laz", self.ring)
        self.assertEqual(result["lidarHeightStatus"], "error:tile-read-failed:corrupt tile")


class FootprintTopologyTests(unittest.TestCase):
    """True roof points must belong to actual footprint shells, not courtyards."""

    @staticmethod
    def ring(west, south, east, north):
        return [(west, south), (east, south), (east, north),
                (west, north), (west, south)]

    def test_polygon_hole_rejects_tree_points_in_courtyard(self):
        outer = self.ring(0, 0, 10, 10)
        hole = self.ring(4, 4, 6, 6)
        polygons = [[outer, hole]]
        self.assertTrue(copc.point_in_footprint(2, 2, polygons))
        self.assertFalse(copc.point_in_footprint(5, 5, polygons))
        arr = (np.array([1.] * 10 + [5.] * 10),
               np.array([1.] * 10 + [5.] * 10),
               np.array([100.] * 10 + [120.] * 10),
               np.array([2] * 10 + [1] * 10))
        result = copc.extract_derived_height("tile.laz", polygons, arr)
        self.assertTrue(result["lidarHeightStatus"].startswith("insufficient-roof-points:"))

    def test_multipart_buildings_keep_secondary_roof_geometry(self):
        first = self.ring(0, 0, 3, 3)
        second = self.ring(20, 20, 30, 30)
        polygons = [[first], [second]]
        arr = (np.array([25.] * 20), np.array([25.] * 20),
               np.array([100.] * 10 + [120.] * 10),
               np.array([2] * 10 + [1] * 10))
        result = copc.extract_derived_height("tile.laz", polygons, arr)
        self.assertEqual(result["lidarHeightStatus"], "OK")
        self.assertEqual(result["lidarHeightFt"], 20.0)

    def test_conversion_preserves_holes_and_all_parts(self):
        def make_poly(rings):
            return [[[x, y] for x, y in ring] for ring in rings]
        geo = {"type": "MultiPolygon", "coordinates": [
            make_poly([self.ring(0, 0, 10, 10), self.ring(4, 4, 6, 6)]),
            make_poly([self.ring(20, 20, 30, 30)]),
        ]}
        with patch.object(copc, "lonlat_to_spw", side_effect=lambda x, y: (x, y)):
            parts = copc.get_footprint_polygons_spw(geo)
            self.assertEqual([len(p) for p in parts], [2, 1])
            self.assertEqual(copc.get_footprint_ring_spw(geo), self.ring(0, 0, 10, 10))
        self.assertFalse(copc.point_in_footprint(5, 5, parts))
        self.assertTrue(copc.point_in_footprint(25, 25, parts))

    def test_invalid_footprint_coordinates_never_produce_height(self):
        for coord in ([200, 20], [float("nan"), 20], [0], [True, 20]):
            geom = {"type": "Polygon", "coordinates": [[
                [0, 0], [1, 0], coord, [0, 1], [0, 0]
            ]]}
            with self.subTest(coord=coord):
                with self.assertRaises(ValueError):
                    copc.get_footprint_polygons_spw(geom)


class TreeConfoundBandTests(unittest.TestCase):
    """DERIVED tree-confound soft band: 10–15 ft OK with quality flag; >15 rejected."""

    def setUp(self):
        self.ring = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0),
                     (0.0, 10.0), (0.0, 0.0)]

    def _run(self, roof_z_values):
        n_ground = 12
        n_roof = len(roof_z_values)
        xs = np.array([5.0] * (n_ground + n_roof))
        ys = np.array([5.0] * (n_ground + n_roof))
        zs = np.array([100.0] * n_ground + list(roof_z_values))
        classes = np.array([2] * n_ground + [1] * n_roof)
        return copc.extract_derived_height(
            "tile.laz", self.ring, (xs, ys, zs, classes)
        )

    def test_clean_band_under_ten_ft_is_derived_clean(self):
        # Tight roof cluster → stddev well under 10 ft
        roof = [119.0, 120.0, 120.5, 121.0, 119.5, 120.2, 120.8, 119.8]
        result = self._run(roof)
        self.assertEqual(result["lidarHeightStatus"], "OK")
        self.assertEqual(result["heightProvenance"], "DERIVED")
        self.assertEqual(result.get("heightQuality"), "DERIVED_CLEAN")

    def test_tree_margin_band_accepted_with_quality_flag(self):
        # Spread designed so stdev is between 10 and 15 ft
        roof = [112.0, 114.0, 118.0, 122.0, 128.0, 134.0, 138.0, 142.0]
        from statistics import stdev
        self.assertTrue(10.0 < stdev(roof) <= 15.0, stdev(roof))
        result = self._run(roof)
        self.assertEqual(result["lidarHeightStatus"], "OK")
        self.assertEqual(result["heightProvenance"], "DERIVED")
        self.assertEqual(result.get("heightQuality"), "DERIVED_TREE_MARGIN")
        self.assertEqual(result.get("lidarHeightConfidence"), "LOW")

    def test_tree_confound_above_max_still_rejected(self):
        # Wide spread → stdev > 15 ft
        roof = [105.0, 110.0, 130.0, 150.0, 170.0, 190.0, 115.0, 175.0]
        from statistics import stdev
        self.assertGreater(stdev(roof), 15.0, stdev(roof))
        result = self._run(roof)
        self.assertTrue(
            result["lidarHeightStatus"].startswith("tree-confound-unreliable:")
        )


class TreeConfoundBandTests(unittest.TestCase):
    def setUp(self):
        self.ring = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0),
                     (0.0, 10.0), (0.0, 0.0)]

    def run_roof_band(self, roof_z):
        z = np.array([100.0] * 10 + list(roof_z), dtype=float)
        classification = np.array([2] * 10 + [1] * len(roof_z), dtype=int)
        xy = np.array([5.0] * len(z), dtype=float)
        arrays = (xy, xy.copy(), z, classification)
        return copc.extract_derived_height("tile.laz", self.ring, arrays)

    def test_clean_band_retains_normal_derived_confidence(self):
        result = self.run_roof_band([120.0] * 5 + [130.0] * 5)
        self.assertEqual(result["lidarHeightStatus"], "OK")
        self.assertEqual(result["heightProvenance"], "DERIVED")
        self.assertEqual(result["heightQuality"], "DERIVED_CLEAN")
        self.assertEqual(result["lidarHeightConfidence"], "MEDIUM")

    def test_10_to_15_ft_margin_is_derived_and_forced_low_confidence(self):
        # Sample standard deviation is approximately 10.54 ft.
        result = self.run_roof_band([120.0] * 5 + [140.0] * 5)
        self.assertEqual(result["lidarHeightStatus"], "OK")
        self.assertEqual(result["heightProvenance"], "DERIVED")
        self.assertEqual(result["heightQuality"], "DERIVED_TREE_MARGIN")
        self.assertEqual(result["lidarHeightConfidence"], "LOW")

    def test_above_15_ft_tree_confounded_returns_remain_unavailable(self):
        # Sample standard deviation is approximately 21.08 ft.
        result = self.run_roof_band([120.0] * 5 + [160.0] * 5)
        self.assertTrue(result["lidarHeightStatus"].startswith("tree-confound-unreliable:"))
        self.assertEqual(result["heightQuality"], "DERIVED_TREE_REJECTED")
        self.assertNotIn("lidarHeightFt", result)


if __name__ == "__main__":
    unittest.main()
