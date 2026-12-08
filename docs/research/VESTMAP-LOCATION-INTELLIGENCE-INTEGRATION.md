# VestMap location-intelligence integration assessment

**Reviewed:** 2026-12-08  
**TSM status:** research-only; no runtime dependency, API key, or production data feed has been added.

## Repositories and actual contents

- [ATphobia22/vestmap-claude-plugin](https://github.com/ATphobia22/vestmap-claude-plugin) is the current plugin repository. Its plugin metadata declares version 1.4.0 and an MIT license. The reviewed repository tree contains Claude plugin metadata, MCP configuration, skill markdown, reference documents, a CSV, and an HTML OM template. It does **not** contain the hosted VestMap MCP service implementation. The root tree reviewed did not contain a `LICENSE` file; verify the canonical upstream license text before copying or redistributing files.
- [ATphobia22/vestmap-skill](https://github.com/ATphobia22/vestmap-skill) identifies itself as a moved/reference archive. It directs users to the combined plugin marketplace. Its `SKILL.md` is useful methodology, not an executable GIS engine.
- The plugin's `.claude-plugin/plugin.json` configures a stdio MCP server using `npx -y vestmap-mcp@latest`, with `VESTMAP_API_KEY` and `VESTMAP_API_URL`. The API key is marked sensitive and required. The package is an external runtime, and the hosted API remains a third-party service with separate terms.

**No copyable backend implementation was found in either supplied repository.** The reusable material is the plugin configuration pattern and the documented query/validation methodology. TSM must not silently add an unpinned `npx @latest` dependency or claim that the hosted API is open source.

## Methodology worth reusing

The plugin skill documents a 2024 ESRI USA Demographics and Boundaries MapServer and proposes these geography levels:

| Geography | Layer ID | Skill's reported call reliability |
|---|---:|---:|
| Block Group | 12 | 97.5% |
| Census Tract | 11 | 97.5% |
| ZIP Code | 9 | 100% |
| County | 7 | 88% |
| State | 3 | 0% |
| Place / City | 20 | 28% |

These success rates are VestMap's reported historical observations, not independently measured TSM service-level guarantees. The field guide also recommends keeping each `query_gis_field` request to at most three fields, querying canonical `_CY` / `_FY` fields when bundled discovery omits a geography or produces an anomaly, and omitting null results rather than filling them with estimates.

Other documented source constraints are useful as validation rules: crime records are Block Group-only in the cited service; FEMA National Risk Index is tract-only; CBSA business counts are metro-only. These are product/layer-specific coverage statements, not permission to extrapolate values to other geographies.

## TSM integration boundary

TSM already has an ArcGIS REST client, a government-source registry, FEMA NFHL/NRI-related workflows, Census discovery, and a provenance/evidence framework. VestMap can be considered as an **optional market/location-intelligence provider**, not a new government authority and not a replacement for those systems.

1. Keep VestMap outputs in a separate third-party intelligence plane. Never label ESRI demographic estimates or VestMap API output as FEMA, Census, USGS, or a regulatory determination.
2. Keep the API key server-side in a secret manager or operator-provided environment variable. Never place it in Vite `VITE_*` variables, static Pages artifacts, browser local storage, logs, or committed configuration.
3. Before runtime adoption, verify the canonical upstream `LICENSE`, current notices, `vestmap-mcp` package provenance and exact version/integrity, hosted API terms, data redistribution rights, retention policy, rate limits, and outage behavior.
4. Replace `npx -y vestmap-mcp@latest` with a pinned and integrity-verified package version in any production runner. Keep the service opt-in and fail closed when credentials or service access are absent.
5. Preserve provider, dataset, field, geography/layer, vintage, units, query geometry, retrieval timestamp, raw payload digest, license/attribution, and null/error status in every returned record. Do not convert an unavailable value into zero.
6. Independently verify high-impact metrics against canonical layer fields and TSM's own source contracts. VestMap's private historical success rates and mismatch examples are leads for tests, not ground truth.
7. Keep demographic/market context separate from parcel ownership, effective FEMA flood zones, hydraulic model inputs, surveyed elevations, and certified engineering outputs.

## Decision

**Reuse now:** the query planning principles, explicit geography/layer mapping, field-level validation, null-handling discipline, and provenance requirements.

**Do not integrate yet:** the hosted MCP package, external API calls, or API credentials. No key was supplied, the runtime service source is not in the linked repositories, and data/service licensing has not been independently approved.

When an authorized VestMap account and data-use terms are available, implement a narrow server-side adapter behind the existing provider boundary and add deterministic tests for field allowlists, three-field batching, geography mapping, response validation, timeout handling, and evidence provenance before enabling it in the console.
