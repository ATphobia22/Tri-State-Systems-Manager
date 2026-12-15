# TSM online-first runtime and open-source integration assessment

**Review date:** 2026-12-13  
**Targets:** React/Vite public console, iOS 17+ SwiftUI operator, Unreal Engine 5.8 native operator  
**Status:** Online-first iOS changes committed. Render API and AWS Cognito OIDC are provisioned. Automated production API acceptance passed against deployed build `a89a640153f0b5f41265f9e5369be99fc40d8585`: readiness, OIDC, CORS session/preflight, PKCE login, unauthenticated mutation denial and live USGS access for New Harmony and Mount Carmel. Full repository CI and production Pages publication remain separate gates.

## 1. Operating decision

TSM is changing to **online-first with local fallback**.

- Online-capable views attempt their configured live source/API first and support explicit refresh.
- Do not add uncontrolled background polling for river gauges or authoritative feeds.
- Preserve authority, endpoint, request parameters, retrieval time, observation time, source vintage, checksum, units, CRS/datum, qualifiers, validation and limitations.
- Failed, stale, unauthorized, malformed or incomplete responses remain explicit degraded states. Never turn failure into a zero reading, empty valid dataset or fabricated telemetry.
- Verified local scenes, source snapshots, SQLite/evidence ledgers and downloaded assets remain available when connectivity fails. Clearly label age and provenance.
- Mutations require authenticated identity, role/tenant authorization, idempotency, request correlation and immutable audit.
- Human approval remains required for engineering evidence and regulatory-facing transitions.

This does not authorize moving all data, credentials or engineering decisions into a hosted vendor platform.

## 2. Repository findings and changes

| Plane | Existing state | Change / next requirement |
|---|---|---|
| Web console | Configurable API origin through VITE_TSM_API_BASE_URL; GitHub Pages is static and cannot run Node. | Keep HTTPS API origin configurable via TSM_API_BASE_URL repository variable or reverse proxy. Do not invent a production hostname. |
| Web USGS reader | Direct USGS OGC API reader; explicit fetch; no polling. | Preserve explicit refresh and no-background-polling policy. |
| iOS operator | Manual USGS refresh; local source-unavailable demonstration records. | Added launch-time live refresh, canonical station registry, corrected Mount Carmel station ID, manual refresh retained. |
| FastAPI companion | Separate service, not primary Node API and not wired automatically to Pages. | Do not create competing API ownership accidentally. |
| Node API | Primary browser API; OIDC BFF and API-base configuration exist. | Deployed as `https://tsm-api-production.onrender.com` in Render Ohio (Free tier). Cognito OIDC is configured. `TSM_API_READ_ONLY=1` keeps authenticated writes disabled until durable storage is provisioned. Free tier may sleep when idle. |
| Unreal native | HTTP/JSON modules, manifest downloader, local evidence stores and offline runtime flag exist. | Add UE-native service adapters; preserve verified local data fallback. No SwiftPM or browser runtime in UE. |

### Provisioned endpoint and identity

- API origin: `https://tsm-api-production.onrender.com`
- Hosting: Render web service `tsm-api-production`, Ohio region, Free plan; deployment source branch `deploy/tsm-online-api`.
- Readiness: `GET /ready` returned HTTP 200 with `ready=true`, `auth_ready=true`, `auth_disabled=false`, and `offline_mode=false` on the live deployment.
- OIDC: AWS Cognito User Pool in `us-east-2`; issuer `https://cognito-idp.us-east-2.amazonaws.com/us-east-2_R0UHUtltv`; hosted login domain `tsm-operator-606075279198.auth.us-east-2.amazoncognito.com`.
- Browser callback: `https://tsm-api-production.onrender.com/api/auth/callback`; OAuth authorization-code flow with PKCE S256; API audience `tsm-console-api`; resource scope `tsm-console-api/access`.
- CORS allowlist: `https://atphobia22.github.io` only. Browser session cookies use Secure, HttpOnly and SameSite=None for the cross-origin Pages/API deployment.
- Cognito groups created: `tsm-operator` and `tsm-reviewer`. No user has been assigned either privileged group. Sign-up is available through `/api/auth/login`; a confirmed account must be explicitly assigned a group before privileged operations can be authorized.
- The Render Free plan has ephemeral storage and can sleep when idle. The next deployment enables `TSM_API_READ_ONLY=1`; authenticated mutation requests will be denied until a persistent disk or durable database/object-store adapter is provisioned and verified. Do not upgrade to a paid plan or enable writes without approval.
- The first live-source request exposed a strict timestamp parser mismatch: USGS OGC API returns valid RFC 3339 offsets such as `+00:00`, while the TSM telemetry envelope requires canonical UTC `Z` timestamps. The parser now normalizes explicit timezone offsets to UTC and rejects ambiguous timezone-less values. The live endpoint returns parsed stage/discharge observations for USGS 03378500 and 03377500 and preserves separate OGC observation and station metadata URIs. The source currently marks both readings stale based on their source timestamps; the API does not relabel them as fresh.
- The deployed build's online API acceptance workflow passed all seven checks: readiness, OIDC configuration, credentialed CORS session, CORS preflight, PKCE login redirect, unauthenticated mutation rejection and live USGS source access.
- The Pages deployment workflow now has a production acceptance probe for readiness, OIDC configuration/login, credentialed CORS/preflight, unauthenticated mutation denial and live USGS access. It targets this API origin unless overridden by `TSM_API_BASE_URL`. The workflow change is in PR #856 and is not active on main until that PR is merged.
- A separate `online-api-acceptance.yml` workflow runs the live API smoke contract on the dependency/online-first branch and pull requests. `sync-online-api-deploy-branch.yml` will rebuild the Render deployment branch from main after merge, excluding the unrelated unavailable FarmVibes LFS payloads that prevent Render from cloning the full repository.

### iOS implementation committed

- Added Sources/Core/USGSStationRegistry.swift with explicit Wabash and Ohio station identities.
- The iOS observation service now queries the Wabash station registry when the dashboard appears and on manual refresh.
- Corrected Mount Carmel, IL to USGS 03377500. USGS 03322000 is Ohio River at Evansville, IN, not Mount Carmel.
- UI labels the mode ONLINE-FIRST / LOCAL FALLBACK.
- When live retrieval fails, the UI displays source-unavailable station metadata only; it does not claim to retain a persisted observation cache or invent a stage.
- Gage height remains in station gage datum. No NAVD88 conversion occurs without verified station-specific datum evidence.
- Added tests for station identity and the corrected demo station expectation.

The iOS code is committed but not yet claimed as Xcode/simulator verified. The PR's dedicated iOS source/simulator workflow must pass before merge.

## 3. Online data-plane design

1. Client requests use a configured HTTPS API origin or registered public authority endpoint. Never accept arbitrary hosts from untrusted payloads.
2. Public read endpoints may remain anonymous only where explicitly approved. Mutations require verified identity and authorization. Provider secrets never enter browser bundles or app binaries.
3. Source adapters validate host, TLS, status, content type, bounded response size, schema, timestamps, units, station/asset identity, qualifiers and terms.
4. Every source result carries provenance: authority, endpoint, normalized request, retrieval time, source vintage, observation time, checksum, parser version, CRS/datum, units, validation and limitations.
5. Persist verified snapshots with original metadata. Cache keys include source ID/version, normalized query/geometry, parameters and auth scope. Cache hits expose age and source vintage.
6. A mutation outbox stores client mutation ID/idempotency key, subject, tenant, resource ID, expected version, payload hash and creation time.
7. Server validates identity/authorization/idempotency, commits transactionally, records audit and returns canonical version/receipt.
8. Use optimistic concurrency for shared edits. Never auto-merge evidence approvals, datum changes, hydraulic inputs or regulatory classifications; route conflicts to human review.
9. Use bounded exponential backoff with jitter for retryable failures and honor Retry-After. Validation, authorization and conflict failures are not retried indefinitely. Rejected work remains inspectable.
10. On network loss, show last verified local data as stale/offline. Never infer live data from the cache or turn failure into a successful sync.

## 4. Open-source and hosted-service assessment

| Candidate | License / service boundary | TSM disposition |
|---|---|---|
| Apple URLSession | Apple platform API; no third-party package. Async requests, byte streams, upload/download and background transfer sessions. | Adopt as iOS networking baseline; already used by the observation service. |
| Unreal HTTP/JSON | Epic Engine modules governed by Unreal Engine terms. | Adopt UE-native HTTP/JSON interfaces with bounded requests, host allowlists, cancellation and checksums. |
| TSM Node API + OpenAPI | First-party TSM API/contract. | Preferred API boundary. Keep contract versioned and generate clients at build time. |
| AWS Amplify Swift | aws-amplify/amplify-swift declares Apache-2.0; current repository requires Swift 6.2 / Xcode 26.2. AppSync and other AWS services have hosted-service terms and usage charges. | Conditional, not adopted. Current iOS manifest uses Swift tools 5.9. Requires explicit toolchain upgrade, schema/security/cost review and service deployment. Gen 1 DataStore is a specific sync product, not a generic backend. |
| Legacy AWS AppSync iOS SDK | Upstream marks SDK deprecated, recommends Amplify; Amazon Software License. | Reject new direct adoption. |
| Redis 8+ | Official Redis licensing: RSALv2 / SSPLv1 / AGPLv3 tri-license. Only AGPLv3 is OSI-approved. Redis 7.2 and earlier BSD-3; 7.4–7.8 RSALv2/SSPLv1. | Not the default TSM cache. Exact version and chosen license require explicit review. |
| Valkey | valkey-io/valkey BSD-3-Clause; Redis-compatible Linux Foundation project. | Preferred optional in-memory cache/ephemeral queue if scale requires it. Not durable truth or a required runtime dependency. |
| PostgreSQL | PostgreSQL License, permissive BSD/MIT-like. | Preferred durable relational store where multi-user backend persistence is needed. |
| PostGIS | GPL-2.0-or-later. Upstream says ordinary applications querying a PostGIS database are not automatically GPL solely for that reason. Distributed PostGIS binaries have transitive component notices, including GEOS LGPL, PROJ/GDAL MIT-style and others. | Conditional server-side adoption. Generate complete notices and review distributed binaries or modifications. |
| SwiftProtobuf / gRPC / OpenAPI runtime | Apache-2.0 family with transitive notice requirements. | Conditional only where schemas/RPC contracts justify them. REST/OpenAPI remains default. |
| Firebase / Google SDK family | Apache-2.0 source packages coexist with proprietary/terms-governed binaries and separately governed hosted services. | No wholesale adoption. Product-specific modules only after privacy, terms, binary provenance, toolchain and backend review. Exclude advertising measurement from core engineering data paths. |

Do not add every SDK as a bundle. That would duplicate identity, cache, database, telemetry, transport and synchronization layers while increasing binary size, privacy scope, supply-chain risk and vendor coupling.

## 5. Deployment requirements

- Browser build uses VITE_TSM_API_BASE_URL; Pages workflow reads repository variable TSM_API_BASE_URL.
- API CORS uses the exact browser origin. Wildcard CORS is prohibited.
- OIDC issuer, audience, client ID, redirect URI, client secret and session secret belong only in the backend deployment secret store.
- Native clients use approved API origins and platform credential stores; no private client secret is embedded.
- PostgreSQL/PostGIS, backups, migrations, retention and tenant boundaries must be configured before production writes.
- Public source feeds require documented terms, rate limits, timeouts, response bounds, retry budgets and provenance receipts.

**Deployment blocker:** this change does not establish a production API hostname, cloud account, OIDC tenant, database or hosting permission. GitHub Pages is static and cannot serve the Node API. Do not call TSM fully online until the configured HTTPS API passes health, auth, CORS, live-source and end-to-end acceptance.

## 6. License compliance and release obligations

Before shipping a dependency or binary:
- Pin immutable release tag/commit, source URL, hash and SPDX license expression.
- Resolve full transitive graph for each platform/configuration.
- Preserve LICENSE, NOTICE, patent, trademark, font, asset and grammar notices.
- Distinguish source, binary SDKs and generated code.
- Generate SPDX SBOM and deterministic third-party acknowledgements.
- Scan vulnerabilities, secrets, provenance and license policy.
- Review hosted-service/data terms separately from source-code license.
- Keep test, CLI and authoring tools out of production runtime.
- Run iOS, web, UE, API auth/tenant, sync replay/conflict, offline degradation and desktop/mobile acceptance.

## 7. Acceptance gates

- [ ] iOS launch requests live USGS observations and manual refresh works.
- [ ] Station identity is correct: 03378500 New Harmony, 03377500 Mount Carmel, 03322000 Evansville.
- [ ] Live, stale, timeout, malformed, wrong-station, wrong-unit and network-failure cases pass.
- [ ] No telemetry is invented and no gage datum is mislabeled NAVD88.
- [x] HTTPS API endpoint passes readiness, OIDC login, CORS session/preflight, unauthenticated mutation denial and live USGS source acceptance on deployed build `a89a640153f0b5f41265f9e5369be99fc40d8585`.
- [ ] Main-branch Pages deployment is switched to the API after PR #856 is merged.
- [x] Node API OIDC configuration, PKCE login redirect and role-group mapping are configured; no privileged Cognito user has been assigned yet.
- [ ] Create/confirm the operator account and assign its approved Cognito group.
- [ ] Provision durable storage and verify persistence before enabling authenticated mutations.
- [ ] UE adapters pass target builds, cancellation, allowlist, payload bounds, checksum and local fallback tests.
- [ ] Mutation outbox passes replay, duplicate, timeout-after-commit, conflict, rejection and dead-letter tests.
- [ ] Snapshot freshness, vintage, classification and provenance survive sync.
- [ ] SBOM/notices and license review pass for shipped binaries.
- [ ] iOS, web, Windows UE Shipping and mobile acceptance workflows are green on the exact merge candidate SHA.

## 8. References

- Apple URLSession: https://developer.apple.com/documentation/foundation/urlsession
- AWS AppSync conflict detection/sync: https://docs.aws.amazon.com/appsync/latest/devguide/conflict-detection-and-sync.html
- AWS Amplify Swift: https://github.com/aws-amplify/amplify-swift
- Deprecated AppSync iOS SDK: https://github.com/awslabs/aws-mobile-appsync-sdk-ios
- Redis licensing: https://redis.io/legal/licenses/
- Valkey: https://github.com/valkey-io/valkey
- PostgreSQL license: https://www.postgresql.org/about/licence/
- PostGIS GPL FAQ: https://postgis.net/documentation/faq/gpl-license/
- TSM API governance: architecture/contracts/api-governance.json
- TSM deployment: docs/DEPLOYMENT-AND-OPERATIONS.md
- Native online/offline boundary: docs/native/WINDOWS-ONLINE-AND-CODE-SIGNING.md
