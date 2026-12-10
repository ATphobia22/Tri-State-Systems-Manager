# VestMap location-intelligence integration assessment

**Reviewed:** 2026-12-08  
**TSM status:** research-only; no runtime dependency, API key, or production data feed has been added.

## Repositories and actual contents

- [ATphobia22/vestmap-claude-plugin](https://github.com/ATphobia22/vestmap-claude-plugin) is the user-supplied fork; the canonical upstream is [VestMap-App/vestmap-claude-plugin](https://github.com/VestMap-App/vestmap-claude-plugin). The upstream README and plugin manifest declare MIT, but the reviewed upstream tree contains no root `LICENSE` file. Treat MIT as publisher-declared until the complete license text/notices are supplied or confirmed. The repository contains Claude plugin metadata, MCP configuration, skill markdown, reference documents, a CSV, and an HTML OM template; it does **not** contain the hosted VestMap MCP service implementation.
- [ATphobia22/vestmap-skill](https://github.com/ATphobia22/vestmap-skill) identifies itself as a moved/reference archive. It directs users to the combined plugin marketplace. Its `SKILL.md` is useful methodology, not an executable GIS engine.
- The plugin's `.claude-plugin/plugin.json` (manifest version 1.4.0) configures a stdio MCP server using `npx -y vestmap-mcp@latest`, with sensitive `VESTMAP_API_KEY` and `VESTMAP_API_URL` environment variables. The unpinned `@latest` install is not acceptable for a production supply chain. The npm listing showed `vestmap-mcp` 1.8.0 on 2026-12-08, so the manifest version is not the runtime package version; pin and verify the package independently.
- There is also a separate vendor-hosted Streamable HTTP MCP endpoint, `https://backendapi.vestmap.com/mcp`, with account/OAuth sign-in. The vendor's November 24, 2026 setup guide states a 7-day trial followed by $99/month. This contradicts the archived skill's blanket “FREE AND UNLIMITED” instruction; TSM must not rely on that cost claim or disable quota/consent checks.

**No copyable backend implementation was found in either supplied repository or the canonical upstream tree.** The reusable material is the plugin configuration pattern and the documented query/validation methodology. TSM must not silently add an unpinned `npx @latest` dependency or claim that the hosted API/data service is open source.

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
3. Before runtime adoption, obtain/verify the complete MIT license text and notices, `vestmap-mcp` package provenance and exact version/integrity, hosted OAuth/API terms, subscription price and usage quotas, data redistribution rights, retention policy, rate limits, and outage behavior.
4. Replace `npx -y vestmap-mcp@latest` with a pinned and integrity-verified package version in any production runner. Keep the service opt-in and fail closed when credentials or service access are absent.
5. Preserve provider, dataset, field, geography/layer, vintage, units, query geometry, retrieval timestamp, raw payload digest, license/attribution, and null/error status in every returned record. Do not convert an unavailable value into zero.
6. Independently verify high-impact metrics against canonical layer fields and TSM's own source contracts. VestMap's private historical success rates and mismatch examples are leads for tests, not ground truth.
7. Keep demographic/market context separate from parcel ownership, effective FEMA flood zones, hydraulic model inputs, surveyed elevations, and certified engineering outputs.
8. If using the hosted MCP endpoint, treat it as a paid third-party OAuth integration and store refresh/session credentials only in a server-side secret vault. If using local stdio, pin `vestmap-mcp` to an exact verified package version and pass its API key through the process environment only.

## Decision

**Reuse now:** the query planning principles, explicit geography/layer mapping, field-level validation, null-handling discipline, and provenance requirements.

**Do not integrate yet:** the local MCP package or hosted OAuth/API calls. No VestMap account authorization was supplied, the runtime service source is not in the linked repositories, and data/service licensing and commercial terms have not been independently approved.

When an authorized VestMap account and data-use terms are available, implement a narrow server-side adapter behind the existing provider boundary and add deterministic tests for field allowlists, three-field batching, geography mapping, response validation, timeout handling, and evidence provenance before enabling it in the console.

## Sources and version notes

- Canonical plugin README and install modes: https://github.com/VestMap-App/vestmap-claude-plugin
- Canonical plugin manifest (v1.4.0, MIT-declared, stdio API-key mode): https://github.com/VestMap-App/vestmap-claude-plugin/blob/main/.claude-plugin/plugin.json
- Vendor-hosted OAuth MCP setup guide (updated 2026-11-24; endpoint and current advertised pricing): https://vestmap.com/post/add-location-data-mcp-connector-to-claude
- npm package listing (observed 2026-12-08: vestmap-mcp 1.8.0, MIT metadata): https://www.npmjs.com/package/vestmap-mcp

The plugin manifest version, npm package version, and hosted service release are separate version surfaces. Pin the actual package artifact or use the hosted endpoint with an authenticated account; do not infer one version from another.
