# TSM production stub and placeholder audit — 2026-11-29

## Scope and disposition

This is a source-level audit of explicit stub, placeholder, synthetic, and false-success paths found in the current TSM repository. It distinguishes code that was corrected in review branches from intentional research/demo scaffolds and unresolved integration gates. It is not a claim that the entire repository is production complete.

Baseline inspected: `main` at `05e31e7c25e298c7baa32951292862aeb57b1733`.

## Corrected in open review branches

| Area | Previous risk | Corrective change | Review |
|---|---|---|---|
| Building 3D Tiles CI | `.github/workflows/building-3d-tiles.yml` was literal `PLACEHOLDER`; workflow and full-tree hardening failed | Restored source-derived acquisition/build/checkpoint pipeline; PRs run bounded contract tests; full build is main-push/manual only | PR #771 |
| SSE tileset validator | `scripts/3d-tiles/sse_certification.py` returned success for any parseable JSON and ignored the tileset validation result in its exit status | Real hierarchy, bounds, geometricError, refine, transform, and content-URI checks; reference SSE decisions tested; actual Posey tileset checked in CI | PR #773 |
| Asset/twin/telemetry services | FastAPI scaffolds returned HTTP 200 and empty arrays, falsely resembling valid empty inventories | Readiness and data routes return HTTP 503 with `SERVICE_NOT_IMPLEMENTED` until persistence, providers, provenance, and authorization exist | PR #772 |
| Road closures | Adapter could manufacture IDs, routes, and timestamps from arbitrary input | Fails closed until an authoritative INDOT/IDOT/KYTC feed and validation contract are configured | PR #772 |
| IFC alignment | Stub minted a time-based job ID despite doing no parse or alignment | Fails closed with `IFC_ALIGNMENT_NOT_IMPLEMENTED`; no synthetic job is created | PR #772 |
| Building heights | Legacy building service inferred heights from generic fields/floor counts and defaulted to 7.2 m; source errors became empty success | Only positive OBSERVED/DERIVED, acceptable-status heights are retained; no default/floor heuristic; source failure raises `BUILDING_SOURCE_UNAVAILABLE` | PR #772 |
| GPU telemetry | JavaScript heap was used as a VRAM proxy; viewer supplied hardcoded 0.55 VRAM and 40 Mbps | VRAM is `null` because no supported browser measurement exists; Network Information downlink is labeled an estimate; hardcoded metrics removed | PR #772 |
| Tile stream adapter/tests | Runtime invented geometric error and camera distance from zoom; tests duplicated the algorithm instead of importing production modules | Adapter requires explicit per-tile and camera inputs; actual TypeScript modules are tested; viewer retains native renderer SSE until real inputs are available | PR #772 |
| Multi-provider storage | No TSM UI for Drive/S3-compatible/local operations; no bounded copy policy | TSM storage UI, operator-configured rclone remotes, local offline root, SHA-256 verification, immutable single-file copy, local capacity reporting, and one-active-transfer admission | PR #767 |

All listed pull requests remain drafts until their exact-head checks finish and review is obtained. A successful PR build is not a production deployment.

## Intentionally disabled or non-production scaffolds

These were not activated merely to make a placeholder disappear:

- `providers/postgis` and `providers/openapi`: explicit unconfigured capability providers; no production consumer was found in the source search performed for this audit. Require connection configuration, least-privilege credentials, schema contracts, and integration tests before activation.
- `packages/billing`: intentionally disabled; do not enable without an approved payment/security design.
- `domains/living-twin/hydro-viz/sph-adapter.ts`: presentation-only empty particle adapter; not a validated SPH solver.
- `tsm-console/src/lib/webgpu-volumetric-terrain.ts`: documented CPU bridge; no active production consumer found. It must not be described as a working volumetric GPU terrain pipeline.
- `scripts/flood-forecasting/openhydronet_tristate.py`: synthetic smoke fixture; synthetic inputs/outputs must remain separate from live hydrology evidence.
- `tsm-console/server/metrics-api.stub.mjs`: compatibility re-export, not an independent metrics implementation.
- `tsm-native/CMakeLists.txt`: interface target is for IDE indexing when native sources are absent; a successful CMake configure is not proof of a packaged Unreal/Tauri native product.
- `tsm-native/Source/TSMNative/TSMOfflineGaugeReader.cpp`: the apparent placeholder booleans are subsequently gated by JSON field reads; clean up the stale comment/defaults, but do not treat the comment alone as proof of an active stub.

## Unresolved production gates

### 1. State-word version alignment

There are multiple state-word contracts in the repository:

- `contracts/tsm-state-word-v1.json` is version 1 and matches `tsm-console/src/geospatial/state-word.ts` and `native/tristate-core/src/lod/state_decoder.ts`.
- `contracts/tsm-state-word-v2-draft.json` explicitly says DRAFT_NOT_IMPLEMENTED and defines a different bit layout.
- `tsm-console/src/lib/state-word-codec.ts` describes a different published layout with an R extension and is used by structural-metadata readers/rendering code.

The metadata reader must not interpret a state word without a verified layout version. Before using this path for production scheduling, define one authoritative versioned mapping, add explicit version checks, and provide shared golden vectors across Python, TypeScript, and native code. Do not migrate published assets by inference.

### 2. Cloud credentials and local runtime

The storage integration is operator-configured, not already authenticated to the user's Google Drive or R2 account. The repository does not receive OAuth secrets or API keys from this chat. Configure a dedicated rclone OAuth client and provider credentials in the deployment secret manager; never commit them or paste them into chat. Verify the exact remotes, access scopes, and destination policies before enabling remote copy.

### 3. Production release protections

The visible repository ruleset inspected for this audit prevents deletion and non-fast-forward updates. It does not include required pull-request reviews or required status checks. Branch-protection API access was not available to this session. Add required independent review, exact-head CI checks, and deployment environment approval before allowing production merges.

### 4. Deployment state

The latest successful Pages deployment found during this audit was built from `05513439379cd3d6b75acf481cf160de04555acc`. The newer `main` revision had a production build queued at inspection time. PR deployment jobs are skipped by design; no PR was deployed to production.

## Release rule

A component is production-ready only when its real source/provider is configured, its authority and provenance are explicit, its behavior is covered by tests against the implementation (not a copied test model), security boundaries are enforced, and the exact release commit passes required checks. A placeholder that returns 503 is safer than a fake success, but it is still not an implemented production service.
