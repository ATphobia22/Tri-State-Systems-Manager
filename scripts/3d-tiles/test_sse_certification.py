#!/usr/bin/env python3
"""Regression tests for SSE arithmetic and real 3D Tiles hierarchy validation."""
from __future__ import annotations

import importlib.util
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("sse_certification.py")
SPEC = importlib.util.spec_from_file_location("tsm_sse_certification", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"cannot load SSE validator: {SCRIPT}")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def valid_tileset() -> dict:
    return {
        "asset": {"version": "1.1"},
        "geometricError": 100.0,
        "root": {
            "boundingVolume": {"box": [0, 0, 0, 10, 0, 0, 0, 10, 0, 0, 0, 10]},
            "geometricError": 100.0,
            "refine": "REPLACE",
            "children": [
                {
                    "boundingVolume": {"sphere": [0, 0, 0, 5]},
                    "geometricError": 10.0,
                    "content": {"uri": "content/0.glb"},
                }
            ],
        },
    }


class SseReferenceTests(unittest.TestCase):
    def test_reference_cases_check_values_and_refinement_decisions(self) -> None:
        self.assertTrue(MODULE.run_certification())

    def test_close_view_crosses_refinement_threshold(self) -> None:
        value = MODULE.calculate_sse(1.0, 1080, 50.0, 60.0)
        self.assertAlmostEqual(value, 18.706, places=2)
        self.assertTrue(MODULE.should_refine(value, 16.0))

    def test_invalid_sse_inputs_are_rejected(self) -> None:
        for args in (
            (-1.0, 1080, 100.0, 60.0),
            (1.0, 0, 100.0, 60.0),
            (1.0, 1080, 0.0, 60.0),
            (1.0, 1080, 100.0, 180.0),
            (True, 1080, 100.0, 60.0),
        ):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    MODULE.calculate_sse(*args)
        with self.assertRaises(ValueError):
            MODULE.should_refine(float("nan"))
        with self.assertRaises(ValueError):
            MODULE.should_refine(1.0, 0.0)


class TilesetStructureTests(unittest.TestCase):
    def validate(self, payload: dict) -> bool:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tileset.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            return MODULE.validate_tileset_sse(path)

    def test_valid_hierarchy_is_traversed_and_accepted(self) -> None:
        self.assertTrue(self.validate(valid_tileset()))

    def test_empty_tileset_cannot_return_success(self) -> None:
        self.assertFalse(self.validate({"asset": {"version": "1.1"}, "geometricError": 0, "root": {}}))

    def test_negative_or_boolean_geometric_error_is_rejected(self) -> None:
        for bad in (-1, True, float("nan")):
            with self.subTest(geometric_error=bad):
                payload = valid_tileset()
                payload["root"]["geometricError"] = bad
                self.assertFalse(self.validate(payload))

    def test_malformed_bounds_and_refinement_are_rejected(self) -> None:
        payload = valid_tileset()
        payload["root"]["boundingVolume"] = {"box": [0, 1, 2]}
        payload["root"]["refine"] = "MAYBE"
        self.assertFalse(self.validate(payload))

    def test_non_finite_transform_is_rejected(self) -> None:
        payload = valid_tileset()
        payload["root"]["transform"] = [1.0] * 15 + [math.inf]
        self.assertFalse(self.validate(payload))

    def test_missing_content_uri_is_rejected(self) -> None:
        payload = valid_tileset()
        payload["root"]["children"][0]["content"] = {"uri": ""}
        self.assertFalse(self.validate(payload))


if __name__ == "__main__":
    unittest.main()
