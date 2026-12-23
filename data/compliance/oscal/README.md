# TSM OSCAL assurance artifacts

This directory is the single canonical location for TSM's Open Security Controls Assessment Language (OSCAL) content.

## Implemented in this revision

- `tsm-product-assurance.component-definition.json` is an OSCAL 1.1.2 Component Definition describing the TSM software product.
- The document contains product metadata and a software component only. It intentionally contains no implemented-requirements list because TSM controls have not yet been assessed and mapped with sufficient evidence.
- CI uses Metaschema Framework OSCAL CLI v3.2.0, the maintained community successor compatible with the NIST CLI 1.0.3 feature set. The exact Maven Central distribution artifact is version-pinned and SHA-256 checked before execution.
- The CLI project is independently maintained by the Metaschema Framework community and is released under CC0-1.0. It is not an official NIST release. NIST's original CLI repository remains the source-history reference; its maintainers stated that releases were sunset due to resource constraints.
- `../assurance-profiles-v1.json` defines two separate scopes: public product assurance and a federal agency deployment profile.

## Federal deployment is intentionally input-gated

Do not create a federal System Security Plan, Assessment Plan, Assessment Results or POA&M from the public product Component Definition. Those artifacts require the actual agency system boundary, information types, impact categorization, environment, inherited controls, selected/tailored baseline, assessment plan and agency-specific roles.

The federal profile is currently `BLOCKED_PENDING_AGENCY_SYSTEM_INPUTS`. Its control baseline is null and its authorization decision is `NOT_PROVIDED`. CI cannot change either value.

## NIST content and baseline policy

Use NIST's official OSCAL models, schemas and content as the authoritative inputs. The validator is an independently maintained implementation of the OSCAL/Metaschema CLI, not a substitute for NIST's normative models. The TSM Component Definition pins its declared model version and CI validates it using the fixed CLI release.

Relevant authoritative sources:

- NIST OSCAL project and models: https://csrc.nist.gov/Projects/open-security-controls-assessment-language/models
- NIST OSCAL content: https://github.com/usnistgov/oscal-content
- Original NIST OSCAL CLI source/history: https://github.com/usnistgov/oscal-cli
- Maintained Metaschema Framework CLI: https://github.com/metaschema-framework/oscal-cli
- Exact CLI Maven artifact: https://central.sonatype.com/artifact/dev.metaschema.oscal/oscal-cli-enhanced/3.2.0
- NIST SP 800-37 Rev. 2 RMF: https://csrc.nist.gov/pubs/sp/800/37/r2/final
- NIST SP 800-53 Rev. 5: https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final
- NIST SP 800-53B Rev. 5: https://csrc.nist.gov/pubs/sp/800/53/b/upd1/final
- NIST SP 800-53A Rev. 5: https://csrc.nist.gov/pubs/sp/800/53/a/r5/final

A baseline must be selected only after the information system has been categorized under the applicable agency process. The profile therefore does not default to Low, Moderate or High.

## Tool selection

The pinned community CLI is a structural OSCAL validation tool, not a GRC system, control evidence evaluator or authorization service. Compliance Trestle can be evaluated as an optional Apache-2.0 authoring/GitOps companion, but it is not a second source of truth. OSCAL Hub and CISO Assistant remain separate, optional deployments and are not embedded in the Apache-2.0 runtime. The archived AWS OSCAL MCP server, experimental AI generation tools and unverified audit-receipt projects are not required runtime dependencies.

OSCAL validity proves structural validity only. It does not prove control effectiveness, system security, legal compliance, FedRAMP authorization or an Authority to Operate.