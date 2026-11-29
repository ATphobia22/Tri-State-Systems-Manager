#!/usr/bin/env python3
"""
DERIVED height extraction from Indiana 2020 COPC for gap buildings.

The 2020 statewide QL2 delivery did not classify building points (zero Class 6).
This script derives heights from elevated Class 1 (unclassified) returns clipped
to building footprints, using the same resilient thresholds as the OBSERVED
(3DEP EPT Class 6) pipeline.

Methodology:
- Ground: median of Class 2 points within footprint (+ small buffer)
- Roof candidates: Class 1 points >6 ft above ground median, within footprint
- Height = median(roof candidates) - median(ground)
- MIN_ROOF_POINTS = 5, MIN_GROUND_POINTS = 10 (same as OBSERVED)
- Tree confound bands:
  - stddev <= 10 ft → OK (DERIVED_CLEAN)
  - 10 < stddev <= 15 ft → OK with heightQuality=DERIVED_TREE_MARGIN
  - stddev > 15 ft → UNAVAILABLE (tree-confound-unreliable)
- Implausible: height <= 0 or > 328 ft (100m, same as OBSERVED)

Provenance (gate #6):
- OBSERVED: "3DEP EPT Class 6 building points" (12,450 buildings)
- DERIVED: "Indiana 2020 COPC elevated Class 1 returns (footprint-clipped)"

CRS: NAD83(HARN) / Indiana West (ftUS) + NAVD88 height - Geoid12B (ftUS)
Z values in feet. Height = median(roof) - median(ground) cancels the
Geoid12B-vs-Geoid18 difference.

Resilient: buildings where DERIVED extraction fails get
lidarHeightStatus="UNAVAILABLE", never synthetic heights.
"""
