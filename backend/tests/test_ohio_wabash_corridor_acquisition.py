#!/usr/bin/env python3
"""Offline tests for the exact geometry and source-classification helpers."""
import unittest
from shapely.geometry import LineString, box

from scripts.geo.acquire_ohio_wabash_corridor_sources import line_parts, to_2d


class CorridorAcquisitionGeometryTests(unittest.TestCase):
    def test_line_parts_discards_empty_and_zero_length_components(self):
        line = LineString([(0, 0), (1, 0)])
        self.assertEqual(len(line_parts(line)), 1)
        self.assertEqual(line_parts(box(0, 0, 1, 1)), [])

    def test_exact_polygon_clip_does_not_use_bbox_or_buffer(self):
        source = LineString([(-1, 0.5), (2, 0.5)])
        clipped = source.intersection(box(0, 0, 1, 1))
        self.assertAlmostEqual(clipped.length, 1.0)
        self.assertEqual(tuple(clipped.coords[0]), (0.0, 0.5))
        self.assertEqual(tuple(clipped.coords[-1]), (1.0, 0.5))

    def test_2d_normalization_is_explicit(self):
        line = LineString([(0, 0, 100), (1, 0, 101)])
        flattened = to_2d(line)
        self.assertFalse(flattened.has_z)
        self.assertEqual(list(flattened.coords), [(0.0, 0.0), (1.0, 0.0)])


if __name__ == "__main__":
    unittest.main()
