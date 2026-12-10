#!/usr/bin/env python3
"""Reference-test the 3D Tiles SSE equation and structurally validate tileset inputs.

This tool is not a visual-render certification, GPU benchmark, or engineering
acceptance test. It verifies the arithmetic contract and the finite,
well-formed geometricError/bounding-volume inputs used by a renderer.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class SSETestCase:
    name: str
    geometric_error_m: float
    viewport_height_px: int
    distance_m: float
    fov_degrees: float
    expected_sse_px: float
    expected_refine: bool
    tolerance_px: float = 0.01


def _finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def calculate_sse(
    geometric_error_m: float,
    viewport_height_px: int,
    distance_m: float,
    fov_degrees: float,
) -> float:
    """Calculate SSE = (geometricError * viewportHeight) / (2 * distance * tan(fov/2))."""
    if not _finite_number(geometric_error_m) or geometric_error_m < 0:
        raise ValueError("geometric_error_m must be finite and non-negative")
    if isinstance(viewport_height_px, bool) or not isinstance(viewport_height_px, int) or viewport_height_px <= 0:
        raise ValueError("viewport_height_px must be a positive integer")
    if not _finite_number(distance_m) or distance_m <= 0:
        raise ValueError("distance_m must be finite and positive")
    if not _finite_number(fov_degrees) or not 0 < fov_degrees < 180:
        raise ValueError("fov_degrees must be finite and between 0 and 180")
    denominator = 2.0 * distance_m * math.tan(math.radians(fov_degrees) / 2.0)
    if not math.isfinite(denominator) or denominator <= 0:
        raise ValueError("SSE denominator is invalid")
    result = (geometric_error_m * viewport_height_px) / denominator
    if not math.isfinite(result):
        raise ValueError("calculated SSE is not finite")
    return result


def should_refine(sse_px: float, threshold_px: float = 16.0) -> bool:
    """Return whether SSE reaches the configured renderer refinement threshold."""
    if not _finite_number(sse_px) or sse_px < 0:
        raise ValueError("sse_px must be finite and non-negative")
    if not _finite_number(threshold_px) or threshold_px <= 0:
        raise ValueError("threshold_px must be finite and positive")
    return sse_px >= threshold_px


REFERENCE_CASES = (
    SSETestCase(
        name="Reference calculation: 1m error at 1000m",
        geometric_error_m=1.0,
        viewport_height_px=1080,
        distance_m=1000.0,
        fov_degrees=60.0,
        expected_sse_px=0.935,
        expected_refine=False,
    ),
    SSETestCase(
        name="Equivalent scale: 0.5m error at 500m",
        geometric_error_m=0.5,
        viewport_height_px=1080,
        distance_m=500.0,
        fov_degrees=60.0,
        expected_sse_px=0.935,
        expected_refine=False,
    ),
    SSETestCase(
        name="Terrain reference: 5m error at 2000m",
        geometric_error_m=5.0,
        viewport_height_px=1080,
        distance_m=2000.0,
        fov_degrees=60.0,
        expected_sse_px=2.338,
        expected_refine=False,
    ),
    SSETestCase(
        name="Close view: 1m error at 50m",
        geometric_error_m=1.0,
        viewport_height_px=1080,
        distance_m=50.0,
        fov_degrees=60.0,
        expected_sse_px=18.706,
        expected_refine=True,
    ),
    SSETestCase(
        name="Far view: 10m error at 10000m",
        geometric_error_m=10.0,
        viewport_height_px=1080,
        distance_m=10000.0,
        fov_degrees=60.0,
        expected_sse_px=0.935,
        expected_refine=False,
    ),
)


def run_certification() -> bool:
    """Run reference arithmetic and threshold-decision tests; no renderer is certified."""
    print("=" * 64)
    print("TSM 3D Tiles SSE reference validation")
    print("=" * 64)
    all_passed = True
    for case in REFERENCE_CASES:
        try:
            calculated = calculate_sse(
                case.geometric_error_m,
                case.viewport_height_px,
                case.distance_m,
                case.fov_degrees,
            )
            actual_refine = should_refine(calculated)
            value_ok = abs(calculated - case.expected_sse_px) <= case.tolerance_px
            decision_ok = actual_refine is case.expected_refine
            passed = value_ok and decision_ok
        except (TypeError, ValueError) as exc:
            calculated = float("nan")
            actual_refine = False
            passed = False
            print(f"[FAIL] {case.name}: {exc}")
        if not passed:
            all_passed = False
        print(
            f"[{'PASS' if passed else 'FAIL'}] {case.name}: "
            f"SSE={calculated:.3f}px expected={case.expected_sse_px:.3f}px; "
            f"refine={actual_refine} expected={case.expected_refine} "
            f"(configured threshold 16px)"
        )
    print("REFERENCE FORMULA VALIDATION: " + ("PASS" if all_passed else "FAIL"))
    print("This does not certify camera paths, renderer behavior, visual quality, or frame time.")
    return all_passed


def _validate_bounding_volume(value: Any, location: str, errors: list[str]) -> bool:
    if not isinstance(value, dict):
        errors.append(f"{location}: boundingVolume must be an object")
        return False
    present = [key for key in ("box", "sphere", "region") if key in value]
    if len(present) != 1:
        errors.append(f"{location}: boundingVolume must contain exactly one of box, sphere, region")
        return False
    kind = present[0]
    raw = value[kind]
    expected_length = {"box": 12, "sphere": 4, "region": 6}[kind]
    if not isinstance(raw, list) or len(raw) != expected_length or not all(_finite_number(x) for x in raw):
        errors.append(f"{location}: {kind} must contain {expected_length} finite numeric values")
        return False
    numbers = [float(x) for x in raw]
    if kind == "box":
        axes = (numbers[3:6], numbers[6:9], numbers[9:12])
        if any(math.sqrt(sum(component * component for component in axis)) <= 0 for axis in axes):
            errors.append(f"{location}: box half-axis vectors must have non-zero length")
            return False
    elif kind == "sphere":
        if numbers[3] <= 0:
            errors.append(f"{location}: sphere radius must be positive")
            return False
    else:
        west, south, east, north, minimum_height, maximum_height = numbers
        if not (-math.pi <= west <= math.pi and -math.pi <= east <= math.pi):
            errors.append(f"{location}: region longitude bounds must be radians in [-pi, pi]")
            return False
        if not (-math.pi / 2 <= south <= north <= math.pi / 2):
            errors.append(f"{location}: region latitude bounds must be ordered within [-pi/2, pi/2]")
            return False
        if minimum_height > maximum_height:
            errors.append(f"{location}: region minimum height exceeds maximum height")
            return False
    return True


def validate_tileset_sse(tileset_path: Path) -> bool:
    """Validate the actual tileset hierarchy and geometricError inputs; never return a stub pass."""
    errors: list[str] = []
    if not tileset_path.is_file():
        print(f"FAIL: tileset not found: {tileset_path}", file=sys.stderr)
        return False
    try:
        if tileset_path.stat().st_size > 64 * 1024 * 1024:
            raise ValueError("tileset JSON exceeds the 64 MiB validation limit")
        with tileset_path.open(encoding="utf-8") as stream:
            tileset = json.load(stream)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"FAIL: cannot read tileset JSON: {exc}", file=sys.stderr)
        return False

    if not isinstance(tileset, dict):
        print("FAIL: tileset root must be a JSON object", file=sys.stderr)
        return False
    asset = tileset.get("asset")
    if not isinstance(asset, dict) or asset.get("version") not in ("1.0", "1.1"):
        errors.append("tileset.asset.version must be '1.0' or '1.1'")
    if not _finite_number(tileset.get("geometricError")) or tileset["geometricError"] < 0:
        errors.append("tileset.geometricError must be finite and non-negative")

    root = tileset.get("root")
    if not isinstance(root, dict):
        errors.append("tileset.root must be an object")
        root = None

    node_count = 0
    content_count = 0
    if root is not None:
        stack: list[tuple[dict[str, Any], str, int]] = [(root, "root", 0)]
        while stack:
            tile, location, depth = stack.pop()
            node_count += 1
            if node_count > 1_000_000:
                errors.append("tileset exceeds the 1,000,000 tile validation limit")
                break
            if depth > 128:
                errors.append(f"{location}: hierarchy exceeds the 128-level validation limit")
                continue
            if not isinstance(tile, dict):
                errors.append(f"{location}: tile must be an object")
                continue
            geometric_error = tile.get("geometricError")
            if not _finite_number(geometric_error) or geometric_error < 0:
                errors.append(f"{location}: geometricError must be finite and non-negative")
            _validate_bounding_volume(tile.get("boundingVolume"), location, errors)

            refine = tile.get("refine")
            if refine is not None and refine not in ("ADD", "REPLACE"):
                errors.append(f"{location}: refine must be ADD or REPLACE")
            transform = tile.get("transform")
            if transform is not None and (
                not isinstance(transform, list)
                or len(transform) != 16
                or not all(_finite_number(value) for value in transform)
            ):
                errors.append(f"{location}: transform must contain 16 finite numeric values")

            contents: list[Any] = []
            if "content" in tile:
                contents.append(tile["content"])
            if "contents" in tile:
                if not isinstance(tile["contents"], list):
                    errors.append(f"{location}: contents must be an array")
                else:
                    contents.extend(tile["contents"])
            for index, content in enumerate(contents):
                if not isinstance(content, dict):
                    errors.append(f"{location}.content[{index}]: content must be an object")
                    continue
                uri = content.get("uri", content.get("url"))
                if not isinstance(uri, str) or not uri.strip():
                    errors.append(f"{location}.content[{index}]: uri/url must be a non-empty string")
                else:
                    content_count += 1

            children = tile.get("children", [])
            if not isinstance(children, list):
                errors.append(f"{location}: children must be an array")
                continue
            for index, child in enumerate(children):
                stack.append((child, f"{location}.children[{index}]", depth + 1))

    if content_count == 0:
        errors.append("tileset has no content URI; empty hierarchy is not a successful tileset")
    if errors:
        for error in errors[:100]:
            print(f"FAIL: {error}", file=sys.stderr)
        if len(errors) > 100:
            print(f"FAIL: {len(errors) - 100} additional validation errors omitted", file=sys.stderr)
        print(f"TILESET STRUCTURAL SSE INPUT VALIDATION: FAIL ({len(errors)} finding(s))")
        return False

    print(
        f"TILESET STRUCTURAL SSE INPUT VALIDATION: PASS "
        f"({node_count} tile node(s), {content_count} content URI(s))"
    )
    print("No camera-path, renderer, visual-quality, GPU, or frame-time acceptance is implied.")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tileset", nargs="?", type=Path, help="optional local tileset.json to validate")
    args = parser.parse_args(argv)
    success = run_certification()
    if args.tileset is not None:
        success = validate_tileset_sse(args.tileset) and success
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
