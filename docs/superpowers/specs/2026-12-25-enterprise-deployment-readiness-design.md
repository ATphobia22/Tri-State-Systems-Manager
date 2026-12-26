# Enterprise Deployment Readiness — Design

**Date:** 2026-12-25  
**Baseline:** `main` at `a6be0f19cae26744e1a872fc0215f142541e9018`  
**Execution branch:** `release/enterprise-finish-2026-12`

## Intent

Move Tri-State Systems Manager from a large, partially integrated repository with many independently passing CI workflows to a traceable enterprise release candidate. The outcome is a deployable, supportable system whose public claims are bounded by reproducible evidence, whose deployment is reproducible, and whose native and scientific capabilities are not promoted beyond what has actually been executed and validated.

## Goals

- Establish one release inventory connecting product surfaces, services, packages, data pipelines, native applications, owners, CI gates, deployment targets, and evidence.
- Make the supported production topology reproducible from clean checkout through build, migrations, deploy, smoke test, rollback, and recovery.
- Make CI enforce the release contract on the exact commit, including security, dependencies, provenance, accessibility, runtime compatibility, and artifact integrity.
- Close P0/P1 software defects and wiring gaps discovered by execution, not by file-presence assertions.
- Make Windows desktop/native delivery reproducible and honestly gated on actual hardware, applications, credentials, and evidence.
- Preserve the engineering assurance standard: OBSERVED, DERIVED, SCENARIO, and REGULATORY evidence remain distinct; synthetic fixtures are never field evidence.
- Produce versioned release artifacts, SBOMs, checksums, provenance attestations, operator runbooks, and rollback instructions.

## Non-goals / anti-goals

- Do not claim the entire project is complete merely because all existing workflows pass.
- Do not fabricate native receipts, private data, credentials, signatures, solver runs, survey data, or professional/agency approvals.
- Do not weaken tests or acceptance thresholds to obtain green CI.
- Do not treat every file or module-catalog identity as a working product capability.
- Do not automatically submit regulated filings or represent TSM as an emergency-warning authority.
- Do not publish private evidence, secrets, CEII, or personal data.

## Approaches

1. **One-shot repository-wide rewrite:** rejected. With 13,871 tracked paths and numerous separately deployable planes, a broad rewrite creates excessive regression and provenance risk.
2. **Single monolithic release workflow:** rejected as the sole solution. It obscures ownership and makes optional/external native and data gates block unrelated deployable surfaces.
3. **Evidence-led, workstream-based release program (selected):** inventory and gate each deployable plane independently, establish shared contracts, repair P0 blockers first, and compose them into a release manifest. Required gates fail closed; optional/external capabilities publish explicit BLOCKED/UNAVAILABLE states. This fits the existing multi-plane architecture and engineering assurance standard.

## Architecture and release boundaries

- **Public web:** GitHub Pages console and static assets; exact-commit build and post-deploy URL/asset/API smoke tests.
- **API and data services:** containerized services, PostgreSQL/PostGIS, migrations, health/readiness checks, secrets supplied by deployment environment, backup/restore, and operational telemetry. Deploy only the services actually present and supported by the repo.
- **Desktop/offline:** Tauri and Windows offline runtime distribution; reproducible builds, install/upgrade/uninstall tests, offline boot tests, checksums, signing policy, and SBOM.
- **Native engineering applications:** six adapters (Blender, Unity, Unreal, Twinmotion, Mapbox, Natron) with application-specific import/export execution, independent geometry/metadata/CRS/provenance checks, and per-app receipts. Unsupported automation is reported as blocked, not passed.
- **Scientific/geospatial pipelines:** source freshness, licensing, CRS/datum, coverage, checksums, reproducibility, numerical reference cases, and solver evidence.
- **Security/supply chain:** pinned actions, least-privilege workflow permissions, secret scanning, dependency policy, CodeQL, SBOM, artifact provenance, release signing, and vulnerability disposition.
- **Governance and evidence:** exact SHA linkage from source through workflow, artifact, deployment, and public release status.

## Global invariants

- The canonical engineering model is authoritative; adapters may transform at boundaries but preserve source identity, model version, CRS, vertical datum, axis order, units, provenance, and solver evidence.
- Mapbox GeoJSON coordinate transformation is adapter-local and must preserve canonical CRS metadata.
- Fixtures validate software behavior only; live source validation remains a separate gate.
- A 3DEP surface is not channel bathymetry; a screening model is not a completed HEC-RAS run.
- Missing external prerequisites must be explicitly named with owner, required secret/runner/data, and a reproducible acceptance test.
- Every release claim references evidence for the exact commit and declared operating scope.

## Release definition

The enterprise release is composed from independently gated deliverables. A plane can be released only when its required build, tests, security, provenance, deployment, smoke, recovery, and documentation gates pass. The aggregate release manifest lists each plane as PASS, BLOCKED, NOT APPLICABLE, or NOT COMPLETE and never hides a blocked plane behind an overall green badge.

## External prerequisites

Some gates require operator action outside repository write permissions: production DNS/hosting and service accounts; vault-managed secrets and signing certificates; secured Windows x64 runner registration and application licenses/installations; private datasets; and, where claimed, independent survey/solver/professional evidence. The implementation must provide exact setup instructions and verify each prerequisite when present; it must not invent or expose credentials.
