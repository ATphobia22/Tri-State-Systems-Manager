# H3 Hexagonal Grid — Benefits, Coordinate Systems, and TSM Engineering

**Version:** 1.1.0  
**Date:** 2026-11-28  
**Spec:** [H3](https://h3geo.org) / [uber/h3](https://github.com/uber/h3)  
**Runtime code:** `tsm-console/src/lib/h3-spatial-fabric.ts`  
**Persistent journal:** `tsm-console/src/lib/h3-environmental-journal.ts`

---

## 1. Why hexagons (benefits)

| Benefit | Explanation |
|---------|-------------|
| **Uniform neighbors** | Every hex has **6 equidistant neighbors**. Squares have 4 orthogonal + 4 diagonal at √2 distance — anisotropic neighborhoods bias distance and flow analysis. |
| **Better area isotropy** | For a given resolution, hex cells are **approximately equal area** worldwide (aside from 12 pentagons). Lat/lon rectangles shrink toward the poles. |
| **Hierarchy** | Aperture-7 subdivision: each parent splits into **7** children; edge scales ≈ √7. Enables roll-up (site → corridor → county) without remeshing. |
| **Compact rings** | k-ring / gridDisk algorithms are simple; disk size = `3k(k+1)+1`. |
| **Stable IDs** | 64-bit cell IDs are stable primary keys for evidence, parcels, gage vicinity — preferred over volatile UE World Partition cell names. |
| **Analytics** | Ideal for aggregation (flood exposure counts, stage samples per cell, H3-indexed OSM loads via openstreetmap_h3). |

### Global construction (brief)

1. Sphere circumscribed **icosahedron** (Dymaxion orientation).  
2. Hex grid on each planar face; **gnomonic** projection to the sphere.  
3. **122 base cells** at resolution 0 (110 hex + **12 pentagons** at icosahedron vertices).  
4. Practice input CRS: **EPSG:4326** lon/lat into H3.

---

## 2. Coordinate systems used with H3

### Geographic

| System | Use |
|--------|-----|
| **WGS84 lon/lat (EPSG:4326)** | `latLngToCell` / `cellToLatLng` |
| **Cell boundary** | `cellToBoundary` polygon |
| **Local projected (EPSG:2966)** | Convert to lon/lat **before** H3 |

### Discrete hex coordinates

| System | Components | Constraint |
|--------|------------|------------|
| **Cube** | `(i, j, k)` | `i + j + k = 0` |
| **Axial** | `(q, r)` | `s = -q - r` |
| **FaceIJK** | face + IJK | H3 internal |

**Cube distance:** `max(|Δi|, |Δj|, |Δk|)`

### H3 index

64-bit ID (hex string). Resolution **0–15**.  
`|gridDisk(k)| = 3k(k+1)+1` · `|gridRing(k)| = 6k` (k>0).

---

## 3. TSM resolution policy

| Use case | Res | Approx edge |
|----------|-----|-------------|
| Regional | **5** | ~8.5 km |
| Community | **7** | ~1.2 km |
| Local / gage | **9** | ~174 m |
| Site | **11** | ~25 m |
| Evidence default | **9** | — |

---

## 4. Spatial runtime

The current console implementation uses `h3-js`:
- `toH3Cell(latitude, longitude, resolution)` validates finite WGS84 coordinates and resolution 0–15 before calling `latLngToCell`.
- `summarizeH3Cell(cell)` exposes the H3 resolution, center and boundary.
- `h3Neighborhood(cell, ringDistance)` uses `gridDisk` with a bounded ring distance.
- H3 IDs are spatial keys only. They do not replace native source CRS, horizontal/vertical datum, epoch, units, source IDs or transformation evidence.

---

## 5. Persistent environmental journal (schema v2)

The journal implementation is `tsm-console/src/lib/h3-environmental-journal.ts` and is intentionally scoped to browser-local persistence primitives.

| Contract | Current implementation |
|---|---|
| Stable cell identity | Validate persistent H3 cell index before accepting a record |
| Record kinds | `weather`, `season`, `visitation`, `environment` |
| Evidence classes | `observed`, `derived`, `simulated` remain distinct |
| Observed provenance | Require non-empty string source URI and 64-character SHA-256 |
| Timestamp | Timezone-qualified ISO-8601/RFC 3339 parsing; preserve nanosecond fractional ordering |
| Ordering | Absolute-instant ordering; stable record-ID tie-break |
| Storage | IndexedDB database `tsm-environmental-journal`, object store `records`, indexes on `cellId` and `recordedAt` |
| Append behavior | IndexedDB `add`; duplicate record IDs reject rather than overwrite |
| Legacy save | Schema 0/1 → 2; unlocated records remain `requires-source-remap`; opaque non-array legacy history is preserved |
| Due-event helper | Pure deterministic due-event selection; no hidden timers, network calls or side effects |

### Explicit implementation boundary

This increment does **not** yet implement a connected government weather/season acquisition pipeline, a durable scheduled-event queue, a background scheduler, a UI visitation workflow, wildlife behavior, or a global multi-user server journal. The pure `dueEnvironmentalEvents` helper orders caller-supplied events; it is not a persistent scheduler. IndexedDB is browser-local and does not by itself synchronize browser, server and native Windows histories.

A future scheduler must add explicit event persistence, idempotent processing/claim semantics, bounded retry/dead-letter behavior, clock policy, cancellation, and cross-tab concurrency tests before it is treated as production scheduling. Observed weather or hydrology must retain station/source timestamps, units, datum and checksums. Wildlife records must be marked `simulated`; no real animal telemetry is implied.

### Regression suite

`tsm-console/tests/h3-environmental-journal.test.ts` covers H3 identity, observed provenance, non-finite values, timezone/calendar parsing, RFC 3339 offset semantics, nanosecond ordering, deterministic due events, and non-fabricating legacy migration.

Focused command:

```sh
cd tsm-console
npx vitest run tests/h3-environmental-journal.test.ts
```

At PR head `66ad52f38f5b90756b1eb3cf43eebb1f70fb5f5e`, GitHub TSM Parse Gate reported 77 Vitest files / 490 tests passing, including 10 H3 journal tests. This is software-test evidence only; it does not certify environmental acquisition, datum accuracy, engineering outputs, offline IndexedDB migration or regulatory acceptance. Recheck exact-head CI after any subsequent commit.

---

## 6. Engineering and authority boundary

H3 does not replace NAVD88/gage datum or FEMA SFHA. H3 cells are not survey boundaries, parcels, hydraulic mesh cells, or proof of source coverage. Any aggregation that crosses cell boundaries must retain source-feature IDs and document the spatial assignment rule and resolution.

Human authority remains final.
