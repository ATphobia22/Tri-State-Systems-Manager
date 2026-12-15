# Tri-State Systems Manager — Deployment and Operations

> **Current policy (2026-12-13): online-first with local fallback.** The Node API exposes `/api/hydrologic/community` and `/api/hydrologic/live` through server-side adapters. Community writes, alerts, and ingestion mutation routes remain retired. User-triggered read-only snapshots are enabled; automatic river-gauge polling remains prohibited. Production deployments must configure the HTTPS API origin. Configure `TSM_AUTH_MODE=required` and OIDC secrets for privileged operations; public read access remains a separate policy.

## Production boundary

TSM has two runtime planes:

1. **Browser console** — Vite-built static application.
2. **Node API** — authoritative-source adapters, hydrologic aggregation, evidence services and engineering endpoints.

GitHub Pages can host the static browser plane, but it cannot execute the Node API. Production Pages deployments now require a real HTTPS Node API origin through `VITE_TSM_API_BASE_URL` / repository variable `TSM_API_BASE_URL`; the deploy workflow blocks main-branch and explicitly requested production deployments when that value is missing or not HTTPS. Pull-request verification may build without an API, but that artifact is not proof of an online production deployment.

## Current production endpoint

- API origin: `https://tsm-api-production.onrender.com`
- Host: Render `tsm-api-production`, Ohio region, Free tier; the Free tier may sleep when idle and is not an always-on SLA.
- OIDC provider: AWS Cognito User Pool in `us-east-2`; issuer `https://cognito-idp.us-east-2.amazonaws.com/us-east-2_R0UHUtltv`; hosted login at `https://tsm-operator-606075279198.auth.us-east-2.amazoncognito.com`.
- Callback URI: `https://tsm-api-production.onrender.com/api/auth/callback`; authorization-code flow with PKCE S256; audience `tsm-console-api`; scope `tsm-console-api/access`.
- Browser CORS allowlist: `https://atphobia22.github.io`. Session cookies are Secure, HttpOnly and SameSite=None.
- Cognito groups: `tsm-operator`, `tsm-reviewer`. Self-signup is enabled, but group membership is explicitly assigned by an administrator; no privileged user has been assigned yet.
- API writes are disabled with `TSM_API_READ_ONLY=1`. The Render Free filesystem is ephemeral; authenticated mutations return `503 API_READ_ONLY` after identity/role validation. Provision durable storage and test persistence before changing this setting.
- Automated acceptance passed on build `a89a640153f0b5f41265f9e5369be99fc40d8585`: readiness, OIDC configuration, credentialed CORS session, CORS preflight, PKCE login redirect, unauthenticated mutation rejection and live USGS source access for stations 03378500 and 03377500. The source currently reports both observations as stale, and the API preserves that status.
- The Pages workflow uses `TSM_API_BASE_URL` when configured and otherwise targets this API origin. Its production smoke gate is in PR #856; the published Pages site is not switched until that PR is merged.
- After merge, `sync-online-api-deploy-branch.yml` rebuilds the Render deployment branch from main while excluding unrelated unavailable FarmVibes LFS payloads that the API image does not use.

## Container deployment

From `tsm-console/`:

```bash
docker compose up --build
```

The local stack exposes:

- Web console: `http://localhost:3000`
- API: `http://localhost:8787`
- API readiness: `http://localhost:8787/ready`
- Community river observations: `http://localhost:8787/api/hydrologic/community`

The web container uses `VITE_TSM_API_BASE_URL=http://localhost:8787`. For a hosted environment, replace it with the HTTPS API origin and set `CORS_ORIGIN` to the exact HTTPS browser origin.

## Build-only deployment

```bash
cd tsm-console
npm ci
npm run ci:full
npm run build
npm run preview
```

CI is the authoritative repository verification environment when a local Node toolchain is unavailable. Do not bypass failing integrity, security, provenance, typecheck, build or test gates.

## Live River Watch

The browser uses `/api/hydrologic/community`, which performs server-side aggregation against registered NOAA NWPS and modern USGS sources only after explicit user action. Each observation retains source identity, observed time, retrieval time, qualifier, discharge where available, freshness state and source URI. No background polling is allowed.

The UI deliberately shows `LIVE OBSERVATION`, `STALE`, `CANDIDATE — NOT LIVE`, or `SOURCE UNAVAILABLE`; it never substitutes a guessed value for a missing upstream observation.

## Engineering evidence

Engineering model outputs are not regulatory determinations. Before construction, a qualified engineer must verify survey control, geotechnical investigation, groundwater/pore pressure, material qualification, hydraulic boundary conditions, project geometry, stability/settlement/scour analyses and applicable agency approvals.

Dredged material is not presumed to be structural fill. Section 204 is not presumed to fund a road or berm. Those are project-specific authority, environmental, material and engineering determinations.

## Privacy

The public application is community-scoped. Do not add private residence addresses, parcel identifiers, account credentials, sealed survey information or house-specific engineering targets to public runtime contracts, manifests or UI components.

## Operational checks

Before release, verify:

- `/ready` returns `ready: true`.
- `/api/hydrologic/community` returns a registry version and per-station provenance.
- upstream failures remain explicit and do not become synthetic observations.
- `npm run check:type`, `npm run build` and `npm run test:all` succeed in CI.
- production browser configuration points to the intended HTTPS API.
- `CORS_ORIGIN` is restricted to the intended browser origin.
- no secrets are committed or exposed to the browser.
- the deployed commit SHA is recorded with the release evidence.

## Safety and authority

TSM is decision support. It does not replace the responsible floodplain administrator, agency, licensed professional engineer/surveyor, emergency management authority, environmental review, or official flood/emergency instructions.

## Systems-engineering quality controls

TSM uses an explicit machine-readable quality contract at `data/engineering/system-quality-contract-v1.json`. The contract applies systems-engineering principles across the browser, API, ingestion, geospatial, simulation, evidence and deployment planes:

- requirements traceability and deterministic reproduction;
- resilient authority/provenance boundaries;
- bounded network, retry, cache, polling and memory behavior;
- route-level and large-asset lazy loading;
- source-freshness and readiness observability;
- layered verification from static analysis through headed end-to-end validation;
- artifact provenance and independent verification before release.

The CI gate is `npm run check:system-quality`. The contract is intentionally a control-plane specification: it does not invent runtime measurements or convert a target into a claimed achieved SLO. Runtime measurements should be supplied by the deployment's telemetry plane and evaluated against the contract.
