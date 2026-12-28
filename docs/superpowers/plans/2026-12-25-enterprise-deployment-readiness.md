# Enterprise Deployment Readiness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Establish a verified, reproducible, evidence-bounded enterprise release across TSM's web, service, desktop/offline, native engineering, and scientific-data planes.

**Architecture:** Inventory and gate independently deployable planes, then aggregate exact-commit evidence in a release manifest. Repair critical integration and deployment failures in dependency order; keep external runner, secrets, data, licenses, and professional evidence as explicit prerequisites.

**Tech Stack:** Existing TypeScript/Node workspaces, Python 3.11+, React/Vite, Tauri/Rust, Docker/Compose where already supported, PostgreSQL/PostGIS, PowerShell 5.1+, GitHub Actions, native application adapters.

**Spec:** `docs/superpowers/specs/2026-12-25-enterprise-deployment-readiness-design.md`

## Global Constraints

- Preserve the Engineering Assurance Standard and its evidence classes and release levels.
- Never claim a native adapter passed without executing the target application and validating round-trip evidence.
- Never treat fixture data as live government source evidence.
- Do not weaken an acceptance threshold to obtain a green workflow.
- Bind every release artifact and deployment smoke result to the exact source commit.
- Never commit secrets, private datasets, or operator credentials.

## Review Focus

- Missing optional environment variables must not silently produce a false healthy deployment.
- A workflow green on an earlier SHA must not satisfy the current release.
- Symlink/reparse-point and path traversal inputs must be rejected by evidence ingestion.
- A partial/empty government-data response must not be reported as complete coverage.
- Unsigned or self-signed artifacts must not be presented as publicly trusted releases.

---

## Task 1: Baseline inventory and release ledger

**Files:**
- Create: `docs/release/ENTERPRISE-RELEASE-MATRIX.md`
- Create: `docs/release/ENTERPRISE-RELEASE-STATUS.json`
- Modify: `docs/README.md` only if it has an established index pattern.

**Interfaces:**
- Consumes: current workflow inventory, product architecture, Engineering Assurance Standard.
- Produces: canonical release plane IDs, required gates, external prerequisite register, status taxonomy.

- [ ] Inventory all workflows and group by product plane and gate category.
- [ ] Map web, API/data, desktop/offline, Unreal/native adapters, scientific pipelines, security, and operations to concrete paths and workflows.
- [ ] Define release manifest schema with exact SHA, timestamp, plane, gate, result, evidence URL, and blocker fields.
- [ ] Test the manifest schema against valid, missing-evidence, stale-SHA, and invalid-status cases.
- [ ] Validate inventory completeness and duplicate IDs.
- [ ] Commit the release inventory and schema.

## Task 2: Exact-commit CI and security release gates

**Files:**
- Inspect/modify: `.github/workflows/ci.yml`, `.github/workflows/secret-scan.yml`, `.github/workflows/codeql.yml`, `.github/workflows/container-ci.yml`, `.github/workflows/tsm-security-lock-refresh.yml`, `package.json`, lockfiles, and release scripts.
- Create: `scripts/release/validate-release-evidence.mjs` and contract tests.

**Interfaces:**
- Consumes: Task 1 release-plane and manifest contracts.
- Produces: deterministic release-evidence validator and required security/build checks.

- [ ] Add failing tests for stale commit evidence, absent required gates, expired/missing artifacts, and malformed manifest.
- [ ] Implement validator with explicit PASS/BLOCKED/NOT_COMPLETE/NOT_APPLICABLE semantics.
- [ ] Bind CI evidence to `github.sha`; reject evidence from other commits.
- [ ] Audit workflow permissions and action pinning; make least privilege the default.
- [ ] Run dependency audit and resolve vulnerabilities without bypasses.
- [ ] Run the full applicable Node/Python/container checks on the branch.
- [ ] Commit with evidence.

## Task 3: Public web production build and deployment verification

**Files:**
- Inspect/modify: `.github/workflows/deploy-pages.yml`, `tsm-console/package.json`, Cypress specs, runtime config, Pages smoke scripts.
- Create/modify: deterministic browser tests and separate live-source verification workflow as needed.

**Interfaces:**
- Consumes: Task 1 release manifest and Task 2 exact-commit evidence validator.
- Produces: deployed URL, exact commit receipt, asset/API smoke result, rollback procedure.

- [ ] Test deterministic UI paths using fixtures without mocking the live-source acquisition gate.
- [ ] Verify live Census/TIGER boundary acquisition independently, including exact GEOIDs, CRS, geometry validity, and coverage.
- [ ] Verify Pages deployment commit identity and critical static assets after deploy.
- [ ] Verify browser accessibility and production console errors.
- [ ] Commit and require exact-SHA workflow success.

## Task 4: API, PostgreSQL/PostGIS, and operational deployment

**Files:**
- Inspect: backend services, migrations, Dockerfiles, Compose, health endpoints, deploy scripts, environment schemas.
- Create/modify: deployment manifests, migration preflight, backup/restore and smoke tests where supported.

**Interfaces:**
- Consumes: Task 1 release inventory; existing API and database contracts.
- Produces: reproducible service topology, migration safety checks, health/readiness and recovery evidence.

- [ ] Map each API/service to an actual deployable artifact and port.
- [ ] Test clean-database migrations, idempotency, failure rollback, and PostGIS extension availability.
- [ ] Enforce secret/env validation and production-safe defaults.
- [ ] Add readiness/liveness, structured logs, backup/restore drill, and deploy smoke tests.
- [ ] Execute a staging deployment if credentials/environment are available; otherwise record exact operator steps and BLOCKED evidence.

## Task 5: Desktop and offline runtime release

**Files:**
- Inspect: Tauri configuration, desktop workflows, Windows offline runtime, packaging scripts, updater manifests.
- Create/modify: installer smoke tests, SBOM/checksum manifest, signing verification.

**Interfaces:**
- Consumes: Task 2 release evidence and Task 4 runtime configuration.
- Produces: versioned Windows/macOS/Linux packages only for supported targets, offline verification evidence, and signed provenance.

- [ ] Build on clean supported runners.
- [ ] Test installation, first launch, offline boot, upgrade, rollback/uninstall.
- [ ] Verify signatures and updater metadata; explicitly distinguish ephemeral signatures from trusted publisher signatures.
- [ ] Generate SBOM and checksums; upload immutable artifacts.
- [ ] Commit evidence and release notes.

## Task 6: Six native engineering adapters

**Files:**
- Inspect/modify: `integrations/engineering-fabric/adapters/{blender,unity,unreal,twinmotion,mapbox,natron}`, native scripts, receipt schema, Windows workflow.
- Create: per-application test scripts and adapter acceptance tests where native APIs permit.

**Interfaces:**
- Consumes: canonical model contract and Task 1/2 evidence formats.
- Produces: six independent application round-trip receipts, plus aggregate receipt.

- [ ] Verify application discovery/version and fail if absent or unsupported.
- [ ] Implement deterministic import/export automation for Blender, Unity, and Unreal.
- [ ] Implement and verify Twinmotion Datasmith interchange path with real application execution.
- [ ] Implement Mapbox adapter transformation and metadata-preservation test.
- [ ] Implement Natron project/render or explicitly scope it as a non-round-trip presentation adapter if its data model cannot represent canonical engineering geometry.
- [ ] Compare geometry, metadata, CRS, datum, axis order, units, provenance, and solver evidence independently.
- [ ] Provision/register a dedicated Windows x64 runner only through authorized operator setup; require the six applications, licenses, secure evidence volume, and `TSM_NATIVE_EVIDENCE_DIR`.
- [ ] Execute the real workflow; never synthesize receipts.
- [ ] Commit adapter evidence and documented limitations.

## Task 7: Scientific/geospatial data and solver assurance

**Files:**
- Inspect: source registries, acquisition workflows, geodesy, DEM/terrain pipelines, HEC-RAS bridges, model evidence contracts.
- Create/modify: data freshness/coverage manifests, numerical reference tests, reproducible solver evidence capture.

**Interfaces:**
- Consumes: release manifest and canonical evidence contract.
- Produces: source-specific freshness, coverage, provenance, numerical validation, and solver status.

- [ ] Validate CRS/vertical datum/units/epoch and source licensing for each promoted dataset.
- [ ] Verify missing/partial/out-of-date source handling and cache freshness.
- [ ] Add independent reference cases and declared error metrics for claimed scientific solvers.
- [ ] Separate terrain elevation from channel bathymetry and screening from hydraulic validation.
- [ ] Execute HEC-RAS/SWMM or other external solver tests only where binaries and validated inputs are present.
- [ ] Publish bounded coverage and evidence levels.

## Task 8: Final release orchestration and operations handoff

**Files:**
- Create: `.github/workflows/enterprise-release.yml`, `docs/release/ENTERPRISE-OPERATIONS-RUNBOOK.md`, release notes and final evidence manifest.
- Modify: release workflow triggers only after constituent gates exist.

**Interfaces:**
- Consumes: evidence from Tasks 1–7.
- Produces: release candidate status, immutable artifacts, deploy/rollback/recovery procedures.

- [ ] Aggregate exact-commit gate results without masking blocked planes.
- [ ] Run clean-room build and release candidate verification.
- [ ] Perform final security, accessibility, performance, recovery, and provenance review.
- [ ] Generate SBOM, checksums, provenance, release notes, and operator runbook.
- [ ] Tag/publish only after all required gates pass and operator approvals are present.
- [ ] Record unresolved external prerequisites as BLOCKED; do not call the aggregate project complete while required planes remain blocked.

## Execution notes

- Work on `release/enterprise-finish-2026-12`; do not write directly to `main`.
- Each task is TDD-first and independently verifiable.
- External prerequisites are not waived by documentation or fixtures.
- The current baseline includes 13,871 tracked paths and a broad set of independent workflows; do not attempt a one-shot rewrite.
