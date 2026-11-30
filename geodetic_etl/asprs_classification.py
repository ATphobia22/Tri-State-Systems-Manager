#!/usr/bin/env python3
"""ASPRS LAS classification codes used by TSM PDAL pipelines (LAS 1.4)."""
from __future__ import annotations
ASPRS = {
    0: "Never classified", 1: "Unassigned", 2: "Ground",
    3: "Low Vegetation", 4: "Medium Vegetation", 5: "High Vegetation",
    6: "Building", 7: "Low Point (noise)", 9: "Water",
    10: "Rail", 11: "Road Surface", 13: "Wire - Guard",
    14: "Wire - Conductor", 15: "Transmission Tower", 17: "Bridge Deck", 18: "High Noise",
}
GROUND_ONLY = "Classification[2:2]"
BUILDING_ONLY = "Classification[6:6]"
WATER_ONLY = "Classification[9:9]"
NOT_NOISE = "Classification![7:7],Classification![18:18]"
FIRST_RETURN = "ReturnNumber[1:1]"
GROUND_AND_TRANSPORT = "Classification[2:2],Classification[11:11],Classification[17:17]"
PRODUCT_LIMITS = {
    "ground": GROUND_ONLY,
    "ground_transport": GROUND_AND_TRANSPORT,
    "dsm": FIRST_RETURN,
    "buildings": BUILDING_ONLY,
    "water": WATER_ONLY,
}
def describe(code: int) -> str:
    return ASPRS.get(code, f"User/Reserved({code})")
if __name__ == "__main__":
    for k, v in sorted(ASPRS.items()):
        print(f"{k:3d}  {v}")
