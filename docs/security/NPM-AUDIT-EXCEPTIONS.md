# npm audit status and residual risk

**Reviewed:** 2026-12-10  
**Repository:** `ATphobia22/Tri-State-Systems-Manager`  
**Scope:** `tsm-console/package-lock.json`

## Current audit snapshot

The compatibility-tested lockfile was audited in [workflow run 48651873532](https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/48651873532) on the release candidate commit.

| Severity | Findings |
|---|---:|
| Info | 0 |
| Low | 0 |
| Moderate | 4 |
| High | 0 |
| Critical | 0 |
| **Total** | **4** |

The repository audit-policy validator returned `blockingFindings: 0` and `waiverApplied: false`. The previous high-severity `braces` and `picomatch` exceptions were not triggered by this audit report. This is **not** a zero-vulnerability audit: four moderate findings remain.

## Remaining moderate dependency chain

The audit report identifies these package names and installed lockfile versions:

- `glob@13.0.6` and `minimatch@10.2.6` in the root dependency tree, reached through `rimraf@6.1.3`.
- `glob@10.5.0` and `minimatch@9.0.9` nested under `@donmccurdy/caporal@0.0.10`, which is used by `@gltf-transform/cli@4.5.1`.

The relevant moderate advisories are:

- glob: GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c, and GHSA-c6wh-w8c3-cv3g.
- minimatch: GHSA-c859-jr93-m5j4.

The root glob/minimatch nodes are not marked `dev: true` in the current lockfile. Although these packages are part of CLI/tooling dependency paths and are not included in the browser bundle, they must not be described as exclusively dev-only.

## Compatibility decision

The advisory data lists patched glob releases at 14.0.6 or later for the affected 14.x line and minimatch 11.0.8 or later. The current consumers declare different major ranges: `rimraf@6.1.3` requires glob `^13.0.3`, while `@donmccurdy/caporal@0.0.10` requires glob `^10.3.3`.

A blanket override to glob 14 or minimatch 11 would bypass those upstream ranges and could change CLI behavior. No such major override was applied without compatibility evidence. A follow-up remediation should update or replace the constrained consumers, move build-only CLIs out of production dependency declarations where appropriate, regenerate the lockfile, and test the actual glTF Transform and Capacitor commands.

## Release-gate interpretation

- High and critical findings: **zero** in the audited lockfile.
- Waiver applied: **false** for this audit run.
- Moderate findings: **four**, retained and documented above.
- The strict `npm audit --audit-level=high` gate remains enabled. New high/critical findings fail the gate unless an exact, reviewed policy exception is explicitly present.

A passing release gate does not mean the remaining moderate advisories are fixed. Re-review this record when glob, minimatch, rimraf, Capacitor CLI, glTF Transform CLI, or the lockfile changes.
