# TSM platform integration and distribution plan

**Date:** 2026-12-21  
**Target branch:** `main`  
**Scope:** Join the existing TSM architecture without replacing canonical subsystems; support product assurance and agency-specific federal deployment as separate profiles.

## Design decisions

1. Preserve `data/schemas/tsm-four-plane-architecture-v1.json`, `architecture/module-catalog/tsm-module-catalog-v1.json`, `integrations/registry/capabilities.json`, existing data-product contracts and source registries as canonical owners.
2. Add one directed integration graph and a worker catalog that reference existing paths. Do not introduce another data catalog, event bus, semantic index, source registry, evidence ledger or package builder.
3. Keep TSM Product Assurance and Federal Deployment Assurance separate. The first describes the public software product. The second is blocked until the agency system boundary, information types, impact category, hosting environment, baseline tailoring, assessment and authorization roles are supplied.
4. Validate OSCAL with Metaschema Framework CLI v3.2.0, independently maintained under CC0-1.0. CI downloads only the fixed Maven artifact and verifies its pinned SHA-256 before execution. NIST's official OSCAL models and controls content remain normative; the CLI is not represented as an official NIST release.
5. Use specialized deterministic CI workers for repeatable validation. Map Agent Skills to the development and review responsibilities; do not import them as application runtime code. Existing `packages/agent-runtime` autonomy policy remains authoritative.
6. Keep source archive, public web, desktop, native/offline and container distribution pipelines distinct. The new distribution registry is an index, not a competing build system.
7. Preserve the distinction between semantic indexing, deduplication and compression: semantic index ranks/retrieves; SDE performs content-defined deduplication; visual asset compression stays in presentation pipelines. None may mutate source evidence.

## Files added in this change

- `architecture/contracts/tsm-platform-integration-v1.json`: typed dependency graph across the four planes.
- `data/compliance/assurance-profiles-v1.json`: separate public product and federal deployment profiles.
- `data/compliance/tsm-worker-catalog-v1.json`: scoped specialists, commands, process-skill references and autonomy gates.
- `data/compliance/tsm-distribution-channels-v1.json`: existing release channels and explicit publication limitations.
- `data/compliance/oscal/tsm-product-assurance.component-definition.json`: product-only OSCAL 1.1.2 component definition, with no unverified control claims.
- `scripts/architecture/validate_platform_integration.py` and `tests/architecture/test_platform_integration.py`: deterministic path, graph, worker, release and assurance validation.
- `.github/workflows/platform-integration-validation.yml`: focused graph/contract tests and checksum-pinned OSCAL CLI validation.
- `docs/architecture/PLATFORM-INTEGRATION-AND-DISTRIBUTION.md`: deployment, worker, data-fabric and package operating guide.

## Verification and release gates

- Parse every registry as JSON and verify unique IDs and all repository path references.
- Reject unknown modules, missing worker owners, dependency cycles, path traversal, invalid autonomy levels, missing process-skill references and release channels with missing workflows.
- Require exactly the product and federal assurance profiles; reject an asserted ATO, an automatically selected federal baseline or an automated authorization decision.
- Validate the product Component Definition with Metaschema Framework OSCAL CLI 3.2.0 after checking the pinned Maven artifact SHA-256.
- Run the existing repository CI and channel-specific workflows on the proposed commit before merge.

## Completion boundary

The code, contracts and CI added here provide a deployable product-assurance foundation and a fail-closed federal deployment intake boundary. They do **not** claim that the TSM product is FISMA-compliant, that any federal system has been categorized or assessed, or that an agency has issued an ATO. Agency deployment artifacts must be generated only after the required agency inputs and decisions exist. No license change is included; the core remains Apache-2.0.
