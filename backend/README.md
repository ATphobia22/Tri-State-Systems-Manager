# TSM Companion API (FastAPI)

A minimal, real FastAPI service that lives alongside — not inside — the Node
API in `tsm-console/server`. It handles evidence-packet intake, hydrologic-node reads, bounded Posey geospatial reads, HEC-RAS model-output intake, and a separately configured reviewer-authorization ledger boundary.

## Run

```bash
cd <repo-root>
python3 -m pip install -r backend/requirements.txt   # includes fastapi, uvicorn
TSM_REPO_ROOT=$(pwd) python3 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8790
```

Health check: `curl http://127.0.0.1:8790/health`

## Routes

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness probe |
| POST | `/api/evidence/push` | Validate packet SHA-256 + schema, write to local outbox, return signed intake receipt (202). 422 with validation details on invalid. **The receipt is intake-only; it never claims FEMA submission.** |
| GET | `/api/hydrologic/nodes` | Serve the USACE hydrologic node registry example (`data/schemas/examples/usace-hydrologic-node.example.json`). Read-only. |
| POST | `/api/webhooks/gauge-ingest` | Accept gauge reading arrays into quarantine with per-reading provenance hashes (202). Always `human_review_required: true`. |
| POST | `/evidence/lock-packet` | Validate explicit site/model elevations, calculate freeboard, and emit a hashed evidence-lock artifact. Human authorization remains explicit and the response never represents a FEMA determination. |
| GET | `/api/geospatial/posey/manifest` | Return the registered Posey 2020 asset manifest and CRS/provenance metadata. |
| GET | `/api/geospatial/posey/raster` | Stream bounded Posey terrain/orthophoto imagery only from allowlisted HTTPS sources; AOI, dimensions, pixel count, redirects, content type, and response bytes are strictly validated; rejected requests return explicit errors. |
| POST | `/api/engineering/ras-results` | Validate and persist operator-supplied HEC-RAS depth cells as provisional MODEL_OUTPUT evidence. Maximum 100,000 cells; no regulatory status is inferred. |
| POST | `/api/ledger/append` | Append an accepted model artifact to the local audit ledger only after a configured human reviewer allowlist authorizes it. Returns an explicit authorization error when `TSM_REVIEWER_SUBJECTS` is absent or the reviewer is unauthorized. |

## Governed external GIS discovery and incident overlays

The companion service now exposes read-only, offline-safe GIS source discovery
and operator-approved local incident layers:

- `GET /api/geospatial/source-discovery` — 71 candidate repositories and 12
  source links, with SHA-256 registry evidence; no automatic imports/downloads.
- `GET /api/geospatial/incident-layers` — approved local display metadata,
  never implicitly verified as regulatory or hydrologic ground truth.
- `GET /api/geospatial/incident-layers/{id}/geojson` — local GeoJSON with
  checksum, bounded WGS84 coordinates, geometry/style validation and
  allowlisted public attributes.

To stage a verified, legally reusable local incident file, use
`scripts/geospatial/stage-incident-layer.py` with explicit approval and
source metadata. Full guidance:
[`docs/geospatial/UPSTREAM-REUSE-AND-INCIDENT-LAYERS-2026-11-10.md`](../docs/geospatial/UPSTREAM-REUSE-AND-INCIDENT-LAYERS-2026-11-10.md).

These companion endpoints are **not** automatically wired into the Node
public map or Unreal executable; do not count them as Windows release evidence.

## Relation to the Node API

`tsm-console/server/token-proxy.mjs` is the primary TSM API (auth, proxying,
engineering routes). This companion service does not replace it and is not
wired into it. It exists because some integrations (evidence intake pipelines,
Python-based model tooling) are easier to serve from Python. If you need both,
run them side by side on different ports.

## Technical operating model

This service is provisional intake tooling only. Endpoint failures should be explicit and scoped to the affected operation; validation and authorization checks must not be bypassed, and a receipt never represents regulatory approval.

## Tests

```bash
python3 -m pytest backend/tests/test_api.py -v
```


## API hardening contract

The API surface is now treated as executable contract rather than documentation. Every documented FastAPI endpoint appears in the generated OpenAPI schema and has a regression test for route presence and validation behavior.

### Security boundaries

- Posey raster access is restricted to the registered site bounds and two HTTPS upstream hosts: Indiana geospatial imagery and the federal imagery geoplatform.
- Raster requests are bounded to 256–4096 pixels per dimension, 12 million pixels total, and 128 MiB of streamed response data.
- Redirects and JSON/text responses from raster upstreams are rejected.
- HEC-RAS results remain MODEL_OUTPUT/DERIVATION; the API does not convert model output into a regulatory determination.
- HEC-RAS payloads are capped at 100,000 cells and persist with both the supplied source-file SHA-256 and a canonical-payload SHA-256.
- Ledger mutation is unavailable until `TSM_REVIEWER_SUBJECTS` is explicitly configured. Human authorization is required and recorded; the ledger does not represent agency approval.
- No endpoint guesses CRS or vertical datum. Posey raster responses expose the registered CRS and whether the manifest has verified vertical-datum metadata.


## Regional asset and twin read API (source-staged MVP)

The companion process also mounts an authenticated-by-source **read-only**
asset/twin inventory, using the checked-in
`tsm-console/public/data/tsm-river-gauge-locations.geojson` (ten USGS
station **locations**, not telemetry):

| Method | Path | What is actually available |
|---|---|---|
| GET | `/api/assets` | Bounded source-backed asset list, SHA-256 source receipt, metadata |
| GET | `/api/assets/{asset_id}` | One `USGS-XXXXXXXX` location and evidence class |
| GET | `/api/twins/{asset_id}` | Twin *reference* with no invented observations or current state |
| POST | `/api/environmental/journal` | Append an H3 environmental record using the operator bearer token; duplicate IDs never overwrite. |
| GET | `/api/environmental/journal` | Anonymous read-only access to explicitly public records, with bounded cell filtering and keyset pagination. |

Unknown station IDs return 404; missing, malformed or unsafe source snapshots
return 503 with `ASSET_SOURCE_UNAVAILABLE`. There is **no** MQTT broker,
scheduled polling, anonymous write API, inferred NAVD88 elevation, or fake
predictive-maintenance health score in these routes.

Produce an offline snapshot for a local GIS/Unreal or other consumer:

```bash
python -m backend.app.asset_registry --output /tmp/tsm-station-assets.json
python -m pytest backend/tests/test_asset_registry_api.py -q
```

The exported JSON is contract-checked against
`schemas/regional-asset-snapshot-v1.schema.json` and carries an input
file SHA-256 and the source-declared review date, not a guessed retrieval
timestamp. This is an optional localhost API. GitHub Pages remains static
and does not automatically connect to this process.

See `docs/architecture/REGIONAL-OPERATING-SYSTEM-MVP-IMPLEMENTATION-2026-11-13.md`
for the broader BIM/GIS/IoT/AI/Unreal deployment map and unresolved gates.


## Shared H3 environmental journal

See [`docs/architecture/H3-ENVIRONMENTAL-JOURNAL-API.md`](../docs/architecture/H3-ENVIRONMENTAL-JOURNAL-API.md) for the PostgreSQL-backed append-only journal, operator bearer configuration, anonymous public-read boundary, migration, and source-provenance rules. The API does not poll agencies, convert station gage datum, or expose restricted user reports. Configure separate `TSM_ENVIRONMENTAL_JOURNAL_READ_DSN` (SELECT only on the public journal view) and `TSM_ENVIRONMENTAL_JOURNAL_WRITE_DSN` (EXECUTE only on the append function) login roles, plus the operator bearer settings; apply migrations separately. The role-boundary migration creates non-login reader/writer/append-owner groups, exposes a public-only view, and prevents either application group from reading the restricted base table.
