# Changelog

All notable changes to **Tri-State Systems Manager** (`ATphobia22/Tri-State-Systems-Manager`, Apache-2.0) are documented in this file.

## Unreleased (2026-12)

Platform classification: `ADVANCED_ENGINEERING_DEVELOPMENT_PLATFORM` (`certified_production_flood_management: false`, `human_authority_final: true`).

### Added
- **PR #921 (`6fe2fc83`):** `.github/copilot-instructions.md`, `.github/workflows/powershell-static-analysis.yml` (`PSScriptAnalyzer`), and `data-sources/microsoft-open-source-tooling-catalog.json`.
- **PR #919 (`981d4ec1`):** Three.js raycaster click handler and fail-closed OGC WFS 2.0 `CityDBBuildingRecord` inspector (`tsm-console/src/lib/citydb-wfs-inspector.ts`, `OpenWorld3DTilesRenderer.tsx`, unit tests).
- **PR #918 (`a6be0f19`):** `data/compliance/tsm-readiness-ledger-v1.json`, `backend/engineering/platform_readiness_ledger.py`, and 3 FastAPI routes (`/readiness/ledger`, `/readiness/promotion-gate`, `/readiness/canvas-receipt`).
- **PR #915 (`07bd3974`):** 4-plane platform integration, OSCAL 1.1.2 Component Definition, separate public/federal assurance profiles, and worker/distribution catalogs.
- **PR #914 (`6d2eaf27`):** `data-sources/tristate-ecosystem-registry.json`, `backend/engineering/godfirst_ecosystem_hub.py`, and the 8th `Lighthouse & Governance` tab.
- **PR #913 (`34812d9e`):** `backend/engineering/federal_hydrology_stats.py` (USGS Bulletin 17C LP3, USACE EM 1110-2-1619 EAD, eHydro/NCF bathymetry separation) and the 7th `Financial Audit` tab.
- Readiness probe `GET /ready` in `backend/app/main.py` alongside `GET /health`.

### Fixed
- **PR #922 (`02535505`):** External-tooling install resilience in `scripts/ci/install-external-tooling.mjs` (`--legacy-peer-deps`/`--no-audit`/`--no-fund` retries, isolated `.external-tooling/` fallback, atomic `{ flag: 'wx' }` package.json write clearing the CodeQL TOCTOU race alert) and dual-path resolution in `scripts/ci/validate-external-tooling.mjs`.
- **PR #917 (`e6ec70d1`):** Added `overrides.plist = "5.0.1"` in `tsm-console/package.json` resolving all 5 high-severity npm audit findings (`GHSA-rwwr-mcmf-whxp`) and synced Apache-2.0 SPDX licensing metadata across sibling repositories.
- Unescaped literal `\n` sequences in legacy root `docker-compose.yml` into valid multi-line Compose YAML.

### Changed
- **PR #916 (`92b367a9`):** Updated `docutils` from `0.20.1` to `0.23.1`.
- **PR #912 (`9b7468f4`):** Updated GitHub Actions dependency group (6 updates).
- **PR #911 (`8b6c7fdd`):** Updated `tsm-console` minor dependency group (17 updates).
