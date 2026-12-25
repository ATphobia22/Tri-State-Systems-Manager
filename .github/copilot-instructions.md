# Tri-State Systems Manager (TSM) — Repository Instructions

## Mission & Authority
- TSM is an **Apache-2.0**, zero-paywall 4D digital twin, engineering, surveying, hydrology, financial audit, and legal compliance platform for the Ohio-Wabash Tri-State River Valley (Indiana, Illinois, Kentucky).
- **Platform classification:** `ADVANCED_ENGINEERING_DEVELOPMENT_PLATFORM` (`certified_production_flood_management: false`, `human_authority_final: true`).
- **God-First / Lives-Before-Money rule:** Human life safety, child/vulnerable protection, radical honesty, zero dark patterns, and open public verification never get overridden by financial ROI, election timing, or convenience shortcuts.

## Non-Negotiable Engineering Rules
1. **Fail-closed geodetic integrity:** Enforce `EPSG:2966` (NAD83 / Indiana East ftUS) and `EPSG:26916` (NAD83 / UTM Zone 16N m), `NAVD88`, and `GEOID18`. Never fabricate surveyed heights, `gmlId`s, flood zones, or LOD2 roofs (`heightStatus: 'UNKNOWN_HEIGHT'` when unmeasured).
2. **Honest epistemic & maturity labeling:** Label screening outputs explicitly (`OBSERVED`, `DERIVED`, `DERIVED_ENGINEERING_SCREENING`, `DERIVED_FINANCIAL_AUDIT_SCREENING`, `COMPUTED_UNCERTIFIED`). Use the 5 maturity states in `data/compliance/tsm-readiness-ledger-v1.json` (`Operational`, `Partial`, `Experimental`, `Planned`, `Blocked`).
3. **Zero stubs / zero secrets:** Never commit tokens, PATs, credentials, or placeholder stubs. Keep protected contracts intact (`PagesUSGSGaugeReader.tsx`, `backend/api/v1/twin_router.py`).
4. **License hygiene:** Never vendor GPL-3.0 (`Tri-State-Grant-Matrix`, `I-CARE`) or incompatible source files verbatim into this Apache-2.0 repository; integrate them via documented API/catalog boundaries in `data-sources/tristate-ecosystem-registry.json`.
5. **REST & PowerShell standards:** Follow Microsoft REST API Guidelines (consistent JSON envelopes, explicit error codes, versioned contracts synced to `backend/app/openapi.json`). Specify `X-GitHub-Api-Version: 2026-03-10` on new GitHub REST integrations when ready to handle breaking changes. Lint `.ps1` scripts with `PSScriptAnalyzer` (`Invoke-ScriptAnalyzer -EnableExit`).
