# H3 Hexagonal Grid — Benefits, Coordinate Systems, and TSM Engineering

**Version:** 1.2.0  
**Date:** 2026-11-28  
**Spec:** [H3](https://h3geo.org) / [uber/h3](https://github.com/uber/h3)  
**Runtime code:** `tsm-console/src/lib/h3-spatial-fabric.ts`  
**Persistent journal:** `tsm-console/src/lib/h3-environmental-journal.ts`  
**Persistent scheduler:** `tsm-console/src/lib/h3-environmental-scheduler.ts`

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
| Storage | IndexedDB database `tsm-environmental-journal` (database version 3), `records` store with `cellId` / `recordedAt` indexes; legacy save schema remains version 2 |
| Append behavior | IndexedDB `add`; duplicate record IDs reject rather than overwrite |
| Legacy save | Schema 0/1 → 2; unlocated records remain `requires-source-remap`; opaque non-array legacy history is preserved |
| Due-event helper | Pure deterministic due-event selection; no hidden timers, network calls or side effects |

### Explicit implementation boundary

### Persistent scheduler (IndexedDB database version 3)

The scheduler implementation is `tsm-console/src/lib/h3-environmental-scheduler.ts`. It uses the separate `scheduledEvents` object store and an indexed `nextRunAtEpochMs` key; the legacy-save schema version remains 2.

| Contract | Implementation |
|---|---|
| Event scope | `weather-refresh`, `season-transition`, `visitation-rollup`, `environmental-snapshot`; optional validated H3 `cellId` for per-cell work |
| Durable enqueue | IndexedDB `add`; duplicate event IDs reject rather than overwrite |
| Cross-tab claim | One read-write transaction claims due records and moves their indexed next-run time to a lease expiry |
| Recovery | Expired leases may be reclaimed with a new lease token; stale workers cannot complete a reclaimed event |
| Retry policy | Bounded attempts and exponential retry delay; exhausted events move to `dead-letter` |
| Cancellation | Queued events cancel immediately; leased events set a cooperative cancellation request |
| Long jobs | Lease renewal is explicit; handlers should renew before expiry and check cancellation before costly side effects |
| Execution | `runEnvironmentalScheduler` processes a bounded sequential batch; callers decide when to invoke it |

Delivery is **at-least-once**, not exactly-once. A worker can crash after an external side effect and before its completion transaction commits, so handlers must be idempotent by `eventId`. The scheduler contains no hidden timer, network request, weather acquisition, or wildlife simulation. Scheduling uses millisecond precision; environmental journal ordering retains nanosecond precision.

This remains browser-local IndexedDB. It does not synchronize browser, server and native Windows histories, implement a multi-user global server journal, or itself acquire official weather/season observations. A caller must supply a real handler and an explicit run trigger. Observed weather or hydrology must retain station/source timestamps, units, datum and checksums. Wildlife records must be marked `simulated`; no real animal telemetry is implied.

### Regression suite

`tsm-console/tests/h3-environmental-journal.test.ts` covers H3 identity, observed provenance, non-finite values, timezone/calendar parsing, RFC 3339 offset semantics, nanosecond ordering, deterministic due events, and non-fabricating legacy migration. `tsm-console/tests/h3-environmental-scheduler.test.ts` covers duplicate rejection, concurrent claims, lease recovery/renewal, stale-token rejection, retry/dead-letter, cancellation and input validation.

Focused command:

```sh
cd tsm-console
npx vitest run tests/h3-environmental-journal.test.ts tests/h3-environmental-scheduler.test.ts
```

Run the focused Vitest command above on the current PR head and require the headed IndexedDB migration/Cypress workflow before merge. CI results are software-test evidence only; they do not certify environmental acquisition, datum accuracy, engineering outputs, offline IndexedDB migration or regulatory acceptance. Browser-local persistence does not establish native Windows synchronization or a global multi-user server journal.

---

## 6. Engineering and authority boundary

H3 does not replace NAVD88/gage datum or FEMA SFHA. H3 cells are not survey boundaries, parcels, hydraulic mesh cells, or proof of source coverage. Any aggregation that crosses cell boundaries must retain source-feature IDs and document the spatial assignment rule and resolution.

Human authority remains final.


## 7. Local user-reported cell history UI

The River Watch route includes a browser-local entry panel for visitation, weather, season, and environment notes. Users enter WGS84 coordinates explicitly; the existing H3 runtime derives the persistent cell ID. The UI does not read device geolocation.

Each entry is marked observed with reportingMode=user-reported, locationMethod=user-entered-coordinates, and verificationStatus=not-independently-verified. Its urn:tsm:user-reported source URI identifies the local entry, and its SHA-256 is computed over the canonical entry payload. That digest is an integrity fingerprint of the user entry, not an external government source checksum.

Records append to IndexedDB and are readable by H3 cell. No server synchronization, official weather acquisition, multi-user global journal, animal telemetry, or engineering observation is implied. The official USGS reader remains separate and source-linked. User-reported notes must not be promoted to independently verified measurements or used to satisfy civil/hydraulic release gates.


## IndexedDB save migration and official source bridge (2026-11-29)

The browser journal database schema is version 4. The upgrade preserves the existing `records` and `scheduledEvents` stores and adds a separate `saves` object store keyed by `saveId`. A legacy save is migrated and inserted in one read/write transaction. Re-importing the same identifier does not replace an existing save; opaque legacy history is retained and records without a verifiable H3 identity remain flagged for source remapping.

`tsm-console/src/lib/environmental-source-bridge.ts` accepts already-normalized NOAA/NWS and USGS source records and maps their provider, source ID, source URI, observation/valid time, unit, vertical datum and normalized values into an observed H3 journal entry. Its SHA-256 is over the canonical normalized record representation, **not** the original HTTP response bytes. This is a provenance digest for the normalized representation and must not be described as an agency-issued checksum.

The browser Cypress contract covers a real IndexedDB v2-to-v4 upgrade, preservation of journal rows, save import, non-destructive repeat import, and read-back. This remains local browser persistence: it is not a global multi-user journal, automatic source polling, server synchronization, or proof of official observation completeness. The existing NWS and USGS server adapters remain the acquisition boundary; scheduled acquisition and source-to-cell spatial assignment require separate validated workflows.


## Newest-first journal pagination correction (2026-11-29)

The public `readCellJournalPage` contract is newest-first by absolute timestamp, with a deterministic descending `recordId` tie-break for equal instants. `nextCursor` identifies the oldest record in the returned page; the next request returns strictly older records. The River Watch UI appends older pages after the current page and renders the array directly, so the visible list remains newest-first. The headed Cypress IndexedDB regression uses 205 records with equal absolute instants, checks 100/100/5 descending pages, verifies cursor boundaries, and confirms complete identity accounting without gaps or duplicates. This ordering fix does not change the browser-local-only storage boundary or imply server synchronization.
