# TSM Platform Integration and Distribution Architecture

**Architecture contract:** `architecture/contracts/tsm-platform-integration-v1.json`  
**Worker registry:** `data/compliance/tsm-worker-catalog-v1.json`  
**Deployment assurance:** `data/compliance/assurance-profiles-v1.json`  
**Distribution registry:** `data/compliance/tsm-distribution-channels-v1.json`

## 1. Architecture integration contract

TSM remains a four-plane system. The four-plane JSON, module catalog, capability registry, engineering data model, metadata catalog, data-product contracts, lineage registry and source registries retain their canonical ownership. The integration graph expresses typed dependencies between these existing owners; it does not redefine their schemas.

| Plane | Existing owners | Integrated responsibility |
|---|---|---|
| Evidence and Data Governance | Source registry, data-product contracts, ingestion workers, metadata/lineage, semantic index, evidence ledger | Acquire, validate, classify, index, hash and retain source evidence with provenance. |
| Scientific and Simulation | Hydrology, hydraulics, geodesy, solver and digital-twin packages | Produce versioned derived outputs, uncertainty and model evidence without changing source authority. |
| Governance and Decision | Capability registry, autonomy ladder, policy and authority boundary, OSCAL profiles | Apply policy, map evidence to requirements, record human review and preserve agency decision authority. |
| Public Experience and Visualization | TSM Console, MapLibre, 3D/native clients, public/offline views | Display derived and source-backed information, package approved assets and expose provenance; never become the evidence authority. |

The dependency graph is acyclic and validated by `scripts/architecture/validate_platform_integration.py`. Module owners are paths, not descriptive aliases. Every cross-module dependency must resolve to a checked-in canonical file or workflow.

## 2. Data fabric, indexing and storage

### Data contracts and lineage

The Enterprise Data Architecture, Metadata Catalog, Data Product Contract and Lineage Registry remain authoritative. A promoted data product must carry its source versions, schema, owner/steward, quality and freshness policy, classification and provenance. Derived artifacts preserve their material input edges.

### Semantic retrieval

The existing four-tier semantic index retains this order:

1. Exact identifiers and GML IDs.
2. H3 spatial buckets.
3. Token-based retrieval.
4. Trigram similarity and existing provenance/datum gates.

The Python and TypeScript implementations are adapters for their respective runtimes. Similarity scores select candidates; they do not create authoritative evidence, certify geodetic datum or replace direct source checks. Index rebuilds must be repeatable from source metadata.

### Integrity, deduplication and compression

Keep the current techniques separate:

- The SDE Rust crate uses Rabin content-defined chunk boundaries and SHA-256 object identities. It is a deduplication store, not a compression codec.
- Do not describe current SDE results as 40–70% production savings. Its documented proxy corpus is not representative of production reasoning graphs; benchmark actual corpus bytes and all object, manifest, ledger, backup and encryption overhead.
- The current CLI reads complete inputs into memory and the crate documentation does not recommend multi-gigabyte DEM/LAZ ingestion. Do not route large geospatial streams through it until bounded streaming and crash recovery are implemented and benchmarked.
- LAZ, Draco, 3D Tiles, VDB and other asset compression remain format-specific presentation/distribution transformations. Preserve the original authoritative inputs and record derivation manifests.
- Cryptographic hashes provide integrity evidence, not confidentiality, issuer identity, engineering correctness, legal admissibility or agency approval.

### Persistence and orchestration

Use the existing PostgreSQL/PostGIS migrations and data contracts for durable structured records; use the existing append-only evidence and provenance formats for integrity-bearing evidence; use the filesystem/object store only according to the data classification and lifecycle contract. Do not add another database or message bus solely to connect existing modules.

The existing batch-first orchestration model remains default. Streaming is a Connected Mode capability only and must not activate in Sovereign/Air-Gap mode. Workers use bounded concurrency, explicit resource/time limits, idempotent inputs, typed outputs, failure status and deterministic ordering. Missing adapters fail closed.

The acronym “NPR” is not expanded or assigned to a component in this architecture because no verified repository module or source definition was identified for it.

## 3. Specialist workers and skills

`data/compliance/tsm-worker-catalog-v1.json` maps domain-specialist worker responsibilities to existing package or repository owners.

| Worker | Technical responsibility | Execution authority |
|---|---|---|
| Architecture contract validator | Validate IDs, paths, dependency DAG and repository contracts | Deterministic CI, read-only |
| Data fabric contract worker | Validate source adapters, data contracts, lineage and CRS/datum handling | Existing ingestion framework and CI |
| Semantic index worker | Validate exact/spatial/token/trigram retrieval behavior | Deterministic code/tests |
| Evidence integrity worker | Validate hashes, Merkle links, evidence manifests and authority boundaries | Deterministic verification; no approval authority |
| OSCAL assurance validator | Validate OSCAL syntax and assurance profile state | Pinned, checksum-verified Metaschema CLI in CI |
| Release assembly worker | Verify channel inventory, commit/artifact identity and manifest references | Existing release workflows |
| Agency authorization reviewer | Review categorization, controls, assessment results, POA&M and authorization | Human invocation only |

Agent Skills references in the worker catalog point to relevant development/review procedures: context engineering, specification and planning, TDD, source verification, security, performance, CI/CD, shipping and code review. They are not bundled as runtime dependencies or executed as untrusted prompt content from CI.

The application agent runtime's existing autonomy ladder remains the runtime authority: S1 advisory by default; S2 requires a human approval gate; S3 is not enabled by this catalog. No paid model API, proprietary agent orchestration service or remote LLM is required for the deterministic pipeline.

## 4. Assurance profiles

### TSM Product Assurance

The product profile covers the public codebase, build pipeline, source archive, public web deployment, desktop installers, native/offline packages and container runtime. Its first OSCAL artifact is a Component Definition for the TSM product, validated against OSCAL 1.1.2 using Metaschema Framework CLI v3.2.0 (CC0-1.0). This is a community-maintained OSCAL implementation, not an official NIST binary; the exact Maven Central distribution is checksum-pinned.

The Component Definition deliberately has no `control-implementations`. The controls have not yet been assessed and mapped to evidence. The profile therefore reports `NOT_ASSESSED`, not “compliant.”

### Federal Deployment Assurance

A federal deployment is an independent system boundary, even when based on the same product source. The federal profile remains blocked until agency inputs are supplied. It requires a system owner, mission purpose, boundary and interconnections, information types, impact categorization, deployment environment, inherited controls, selected/tailored baseline, assessment plan and results, findings/POA&M and the Authorizing Official's decision.

NIST SP 800-37 Rev. 2 describes the RMF lifecycle; SP 800-53B supplies security/privacy control baselines; SP 800-53A supplies assessment procedures. A baseline is not selected by convenience: system categorization and agency policy determine the applicable baseline and tailoring. No federal SSP is fabricated from the product Component Definition. CI cannot issue an ATO.

## 5. OSCAL pipeline

1. Author OSCAL source documents under `data/compliance/oscal/`.
2. Validate syntax and OSCAL model conformance with the pinned Metaschema Framework CLI v3.2.0. CI verifies the exact Maven distribution against the committed SHA-256 before executing it.
3. Keep NIST's official OSCAL models, schemas and content as normative sources. The community CLI is a validator implementation, not the source of regulatory requirements or an official NIST release.
4. Validate TSM-specific deployment/profile intake separately; OSCAL schema validity is not a control-effectiveness judgement.
5. Link each control implementation statement to exact source evidence, test/build result, artifact digest, scope, timestamp and reviewer. Do not infer controls from file names alone.
6. Record assessment findings and remediation in OSCAL Assessment Results and POA&M documents after an assessment exists.
7. Update the root document UUID and `metadata.last-modified` on each new OSCAL document revision.
8. Require human approval for control status promotion and agency authorization.

Compliance Trestle may be introduced as an optional authoring companion after a version/license/dependency review. It must write OSCAL source documents and cannot create an alternative TSM evidence ledger. OSCAL Hub and CISO Assistant remain optional external services. The archived AWS OSCAL MCP server is not a required dependency.

## 6. Packaging and distribution

One platform has multiple products, not one universal archive. `data/compliance/tsm-distribution-channels-v1.json` indexes these independently:

| Channel | Existing workflow | Output | Current boundary |
|---|---|---|---|
| Public web | `deploy-pages.yml` | Public browser experience | Presentation client only |
| Source archive | `source-archive-release.yml` | Exact-commit archive, source inventory, manifest, SHA-256 sidecars | Git LFS pointers remain separate from external payloads |
| Desktop | `tsm-desktop-release.yml` | Windows, macOS and Linux installers/update metadata | Trusted publisher signing depends on configured keys/certificates |
| Native/offline | `tsm-native.yml` and cross-state preflight | Native runtime and separate offline data bundles | Platform build, signing and offline tests are distinct release gates |
| Container | `container-ci.yml` | Build and runtime validation | Does not publish an OCI image to a registry |
| npm workspaces | Root `package.json` and `ci.yml` | Internal monorepo packages | Private workspaces; not public npm packages |

Each package should be traceable to one source commit and one channel workflow run. A common release envelope identifies repository, commit, workflow run, artifact name, SHA-256, SBOM, provenance and license report. The channel-specific workflow remains responsible for actually building/publishing that artifact.

The source archive intentionally does not absorb large offline datasets or desktop installers. Those assets must be separately versioned, checksum-verified and inventoried. This avoids enormous duplicated archives and makes product-specific updates possible.

SLSA provenance is a useful target for artifact origin and build traceability. TSM must not claim a SLSA level until each released artifact has generated, distributed and verified provenance meeting that level's requirements.

## 7. Verification commands

Run from the repository root:

```bash
python scripts/architecture/validate_platform_integration.py --root .
PYTHONPATH=. python -m unittest discover -s tests/architecture -p 'test_*.py' -v
python -m py_compile scripts/architecture/validate_platform_integration.py semantic_index/four_tier_loop.py
cargo test --manifest-path crates/sovereign-dedup-engine/Cargo.toml
```

The focused workflow repeats the integration-contract tests, downloads Metaschema CLI v3.2.0, verifies its fixed SHA-256 and validates the product Component Definition. The existing repository-wide CI and other applicable release workflows remain mandatory; this focused workflow does not replace them.

## 8. External references

- [NIST OSCAL models](https://csrc.nist.gov/Projects/open-security-controls-assessment-language/models) and [NIST OSCAL Content](https://github.com/usnistgov/oscal-content) — normative sources.
- [NIST OSCAL CLI source/history](https://github.com/usnistgov/oscal-cli) — original implementation; NIST maintainers announced that releases were sunset.
- [Metaschema Framework OSCAL CLI](https://github.com/metaschema-framework/oscal-cli) — independently maintained, CC0-1.0 implementation; exact [v3.2.0 artifact](https://central.sonatype.com/artifact/dev.metaschema.oscal/oscal-cli-enhanced/3.2.0).
- [NIST SP 800-37 Rev. 2](https://csrc.nist.gov/pubs/sp/800/37/r2/final), [SP 800-53 Rev. 5](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final), [SP 800-53B Rev. 5](https://csrc.nist.gov/pubs/sp/800/53/b/upd1/final), and [SP 800-53A Rev. 5](https://csrc.nist.gov/pubs/sp/800/53/a/r5/final).
- [SLSA Build Provenance](https://slsa.dev/spec/v1.0/provenance).
- [From Legacy Documentation to OSCAL (2026)](https://www.alphaxiv.org/abs/2607.08288) — deterministic source-grounded stages can constrain fabricated threat intelligence, while extraction errors still require a review point.
- [A-SAW: The Agentic Software Architecture Workflow (2026)](https://www.alphaxiv.org/abs/2610.13647) — versioned architectural context and typed catalogs help preserve consistency; polished output is not a substitute for human review.
- [Toward Information-Aware and Verifiable Agentic Systems (2026)](https://www.alphaxiv.org/abs/2612.03971) — supports explicit verification and artifact traceability in agentic software work.
