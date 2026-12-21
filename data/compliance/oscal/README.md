# TSM OSCAL assurance artifacts

This directory is the single canonical location for TSM's Open Security Controls Assessment Language (OSCAL) content.

## Implemented in this revision

- `tsm-product-assurance.component-definition.json` is a real OSCAL 1.1.2 Component Definition for the TSM product.
- The document contains product metadata and a software component only. It intentionally contains no implemented-requirements list because TSM controls have not yet been assessed and mapped with sufficient evidence.
- The NIST OSCAL Java CLI is pinned to version 1.0.3 in CI and its detached release signature is verified before the CLI is executed.
- `../assurance-profiles-v1.json` defines two separate scopes: public product assurance and a federal agency deployment profile.

## Federal deployment is intentionally input-gated

Do not create a federal System Security Plan, Assessment Plan, Assessment Results or POA&M from the public product Component Definition. Those artifacts require the actual agency system boundary, information types, impact categorization, environment, inherited controls, selected/tailored baseline, assessment plan and agency-specific roles.

The federal profile is currently `BLOCKED_PENDING_AGENCY_SYSTEM_INPUTS`. Its control baseline is null and its authorization decision is `NOT_PROVIDED`. CI cannot change either value.

## NIST content and baseline policy

Use NIST's official OSCAL models, schemas and content as the authoritative inputs. The NIST CLI 1.0.3 implements OSCAL 1.1.2 and supports validation, format conversion and profile resolution. Pin the CLI version; never download an unreviewed `latest` binary in a release job.

Relevant authoritative sources:

- NIST OSCAL CLI: https://github.com/usnistgov/oscal-cli
- NIST OSCAL content: https://github.com/usnistgov/oscal-content
- NIST OSCAL models: https://csrc.nist.gov/Projects/open-security-controls-assessment-language/models
- NIST SP 800-37 Rev. 2 RMF: https://csrc.nist.gov/pubs/sp/800/37/r2/final
- NIST SP 800-53 Rev. 5: https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final
- NIST SP 800-53B Rev. 5: https://csrc.nist.gov/pubs/sp/800/53/b/upd1/final
- NIST SP 800-53A Rev. 5: https://csrc.nist.gov/pubs/sp/800/53/a/r5/final

A baseline must be selected only after the information system has been categorized under the applicable agency process. The profile therefore does not default to Low, Moderate or High.

## Tool selection

The NIST CLI is the validation authority for OSCAL syntax and model conformance in CI. Compliance Trestle can be evaluated as an optional Apache-2.0 authoring/GitOps companion, but it is not a second source of truth. OSCAL Hub and CISO Assistant remain separate, optional deployments and are not embedded in the Apache-2.0 runtime. The archived AWS OSCAL MCP server, experimental AI generation tools and unverified audit-receipt projects are not required runtime dependencies.

OSCAL validity proves structural validity only. It does not prove control effectiveness, system security, legal compliance, FedRAMP authorization or an Authority to Operate.