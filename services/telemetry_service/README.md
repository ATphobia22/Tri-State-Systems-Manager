# TSM telemetry gateway

The gateway joins USGS Water Data OGC latest-continuous observations, NOAA NWPS gauge metadata, the existing TSM TimescaleDB hypertable, PostGIS spatial filters, and a local TurboVec `IdMapIndex`. PostgreSQL remains authoritative. TurboVec is a rebuildable retrieval index only.

## Data invariants

- The datum snapshot and its SHA-256 sidecar are both mandatory. The service checks the digest, exactly 13 unique station IDs, target datum `NAVD88`, and geoid model `GEOID18` before accepting an observation.
- The station gate verifies the station reference; it does **not** establish a gage-zero offset. USGS 00065 remains `GAGE_DATUM`; the service never converts it into NAVD88 water-surface elevation. A separate verified gage-zero conversion is required for WSE.
- USGS 00060 and 00065 are retained with source timestamp, unit, approval status, qualifiers, and source-content SHA-256. NOAA `flood.categories` and observed/forecast category fields are stored as NOAA metadata with their source units.
- The canonical hypertable is `public.tsm_gage_observation`. `public.idnr_gauge_telemetry` is a compatibility view when that name is unused; it does not create a second telemetry source of truth.
- IDs are generated as positive PostgreSQL signed `BIGINT` values, validated before conversion to NumPy `uint64`. The hypertable unique indexes include the time partition column as required by TimescaleDB.
- Observation and embedding-outbox rows are committed in one database transaction. The worker persists `.tvim` before marking the outbox row indexed. A crash after index sync but before the DB update is replay-safe because stable IDs are checked before add.
- Search obtains an indexed-only candidate allowlist from SQL. Optional WGS84 bounding boxes and the allowlisted `idnr_floodways` / `parcels` layers are evaluated in PostGIS before TurboVec search.
- TurboVec uses `IdMapIndex`, 1536 dimensions, 4-bit encoding, and `.tvim` persistence. Embeddings are L2-normalized because TurboVec ranks by inner product. The index starts in its fully functional uncalibrated TurboQuant mode; TurboVec 1.1.2 calibration is an explicit operation, not an automatic first-add freeze. The service records the embedding endpoint/model configuration hash and calibration sample digest. A model or endpoint change invalidates the old index and causes an outbox rebuild.

## Database migration

Provision PostgreSQL with both TimescaleDB and PostGIS installed. Review existing duplicates before applying the natural-key unique index; the migration intentionally fails rather than deleting historical records.

```sh
psql "$TSM_DATABASE_URL_PSQL" -v ON_ERROR_STOP=1 -f db/timescale/20261225_telemetry_semantic_index.sql
```

Apply the migration before starting the service. The API does not auto-migrate production databases.

## Configuration

Use a secret manager or protected deployment environment. Do not commit populated values or place credentials in a client bundle.

| Variable | Required | Purpose |
|---|---:|---|
| `TSM_DATABASE_URL` | yes | SQLAlchemy async URL, normally `postgresql+asyncpg://...` |
| `TSM_DATABASE_URL_PSQL` | migration only | Native PostgreSQL URL for the `psql` client; use `postgresql://...`, not the SQLAlchemy `+asyncpg` scheme |
| `TSM_EMBEDDING_URL` | yes for readiness/search | Private OpenAI-compatible embeddings endpoint, including its `/embeddings` path |
| `TSM_EMBEDDING_MODEL` | yes | Model identifier; output must be 1536 finite dimensions |
| `TSM_EMBEDDING_API_KEY` | no | Optional Bearer credential for a private embedding endpoint |
| `TSM_TELEMETRY_INGEST_TOKEN` | yes for ingestion | Bearer token for manual ingest requests |
| `TSM_TELEMETRY_ADMIN_TOKEN` | yes for admin operations | Separate bearer token for index reconciliation and calibration |
| `TSM_TELEMETRY_INDEX_PATH` | no | Persistent `.tvim` path; default `var/telemetry/telemetry.tvim` |
| `TSM_USGS_POLL_INTERVAL_SECONDS` | no | Poll interval; default 900 seconds; values below 60 disable scheduled polling |
| `TSM_DATUM_SNAPSHOT` | no | Verified station JSON path |
| `TSM_DATUM_SHA_FILE` | no | SHA-256 sidecar path |

The embedding provider must return the OpenAI embeddings response shape: `data[index].embedding`. The service sends batches of at most 64, validates ordering and dimensions, and L2-normalizes every stored and query vector so TurboVec inner-product ranking has cosine semantics. The endpoint/model/normalization contract is SHA-256 recorded; changing it forces a deterministic outbox re-embedding and index rebuild.

### Node BFF configuration

Set these in the Node BFF environment, not in a browser bundle:

| Variable | Required in production | Purpose |
|---|---:|---|
| `TSM_TELEMETRY_SERVICE_URL` | yes | Private FastAPI origin, e.g. `http://127.0.0.1:8086` on a shared host or `http://telemetry-api:8000` on an approved private container network |
| `TSM_TELEMETRY_REQUIRED` | yes | Set `true`; the BFF readiness probe then requires the FastAPI `/ready` endpoint and both write tokens |
| `TSM_TELEMETRY_INGEST_TOKEN` | yes | Same 32+ character secret as the FastAPI ingest token |
| `TSM_TELEMETRY_ADMIN_TOKEN` | yes | Distinct 32+ character secret as the FastAPI admin token |

The BFF accepts only the documented telemetry paths. Search is rate-limited; ingest requires the operator role; reconcile and calibration require the reviewer role and CSRF validation for browser sessions. Internal bearer tokens are injected server-side and are never sent to clients.

## Run locally

```sh
python -m pip install -r services/telemetry_service/requirements.txt
export TSM_DATABASE_URL='postgresql+asyncpg://...'
export TSM_EMBEDDING_URL='https://embedding.internal/v1/embeddings'
export TSM_EMBEDDING_MODEL='your-1536-dimension-model'
export TSM_EMBEDDING_API_KEY='optional-private-provider-key'
export TSM_TELEMETRY_INGEST_TOKEN='provided-by-secret-manager'
export TSM_TELEMETRY_ADMIN_TOKEN='separate-secret-from-secret-manager'
uvicorn services.telemetry_service.main:app --host 127.0.0.1 --port 8000
```

Production Compose is in `deploy/telemetry/compose.yml`; it binds the service only to loopback. The TSM Node BFF proxies the allowlisted telemetry routes from the public API origin to this private service using `TSM_TELEMETRY_SERVICE_URL`. Search is read-only and rate-limited; ingestion requires the TSM operator role and a server-side ingest token; index rebuild requires the reviewer role and a separate admin token. Set `TSM_TELEMETRY_REQUIRED=true` in the BFF deployment so `/ready` fails until the private gateway is configured. Do not expose port 8000 directly to the internet.

## API

- `GET /health`: process liveness only.
- `GET /ready`: database, index, verified datum snapshot, and embedding-provider readiness.
- `GET /api/v1/telemetry/sources`: source and datum-gate metadata.
- `POST /api/v1/ingest/usgs/{eight_digit_site_no}`: manual ingest; requires `Authorization: Bearer <TSM_TELEMETRY_INGEST_TOKEN>`.
- `POST /api/v1/telemetry/search/text`: semantic query plus optional gauge/time/bbox/spatial-layer filters.
- `POST /api/v1/telemetry/search`: precomputed 1536-dimensional query vector.
- `POST /api/v1/telemetry/reconcile?rebuild=true`: queue a full outbox replay and reset the semantic index; the continuous worker performs replay asynchronously. Requires the admin bearer token.
- `POST /api/v1/telemetry/calibrate`: explicitly calibrate TQ+ from a random representative sample of 1024–2048 pending, processing, or indexed observations; requires admin bearer token. The calibration re-encodes existing rows and records the sample SHA-256. Run it as a maintenance operation after sufficient observations have accumulated. Uncalibrated TurboQuant remains searchable. Calibration after a large uncalibrated ingest incurs a second-quantization cost; calibrate early when the representative sample is available.

Bounding boxes use `[west,south,east,north]` in EPSG:4326. Spatial layer names are allowlisted and geometry column/SRID are read from PostGIS metadata; station points are transformed to the layer SRID before intersection.

## Client platforms

The web console uses `tsm-console/src/lib/telemetry-api.ts` and the same-origin Node BFF route. The BFF forwards only allowlisted paths to the private FastAPI service, enforces operator/reviewer roles for ingestion, rebuild, and calibration, injects server-only bearer tokens, probes readiness, and rate-limits search. Configure `TSM_TELEMETRY_SERVICE_URL`, `TSM_TELEMETRY_REQUIRED=true`, and the same two distinct 32-character-or-longer ingest/admin tokens in both BFF and FastAPI deployments. The Capacitor iOS bridge exposes `TSMDataFabric.searchTelemetry()` and reads `TSM_TELEMETRY_API_BASE_URL` from Info.plist. Debug simulator builds default to `http://127.0.0.1:8086`; release builds must set the base URL to the TSM BFF API origin through the Xcode build setting (do not hardcode a production hostname). The standalone Swift operator core has a typed `TSMTelemetrySearchClient`, and the Unreal plugin has an asynchronous HTTP client for the same REST contract. The API is platform-neutral REST and can be consumed by the Swift operator app and future Android/native clients. This repository currently contains a Capacitor iOS target and a Swift Package operator app; it does not contain a React Native JSI or Android application target, so no nonexistent bridge is represented as implemented.

## Tests

```sh
python -m pytest tests/test_telemetry_service.py -q
cd tsm-console && npm run test:all
cd ../apps/ios-operator-cinematic && swift test
```

Live USGS/NWPS requests, production database migrations, actual embedding-model quality, and native device execution remain deployment/runtime acceptance checks rather than unit-test fixtures.


### Canonical telemetry response fields

- `quality_code`: `1=APPROVED`, `2=PROVISIONAL`, `3=ESTIMATED`, `0=UNAVAILABLE/OTHER`. New ingestion accepts only approved or provisional USGS observations; semantic search filters to codes 1 and 2.
- `vector_id`: positive PostgreSQL signed `BIGINT`, serialized in API JSON as a decimal string so JavaScript clients cannot lose precision.
- `00065` is gage height relative to the station gage datum. The compatibility view keeps NAVD88 water-surface elevation null until a separately verified gage-zero conversion exists.
