# @tsm/provider-mcp

UACF-compatible external Model Context Protocol provider.

The canonical implementation is `packages/mcp/src/McpCapabilityProvider.ts`. This package entrypoint re-exports that implementation so existing provider-package consumers use the same tested code.

Supported protocol eras:
- Modern stateless MCP `2026-07-28`, using `server/discover`, per-request metadata and Streamable HTTP.
- Legacy MCP `2025-11-25`, using the initialize/initialized handshake and session header.

Security requirements:
- HTTPS for non-loopback endpoints; HTTP is accepted only for loopback.
- URL credentials, query parameters, fragments and redirects are rejected.
- Calls require explicit UACF permission `mcp:tools` by default; deployments may supply a narrower custom permission.
- Timeouts, response-size limits, JSON-RPC ID validation and typed failures are enforced.
- Provider credentials are passed through operator-controlled headers and are never written to repository files or logs.

Configure gateway endpoints with `UACF_MCP_ENDPOINTS` (comma-separated HTTPS URLs) and optionally set `UACF_MCP_BEARER_TOKEN` for the upstream MCP server. Separately, authenticate to the UACF gateway with `UACF_API_TOKEN` (at least 32 characters) and grant `mcp:tools` through `UACF_API_PERMISSIONS`. These are different credentials: the gateway token authorizes the TSM client; the MCP bearer token authenticates TSM to the remote tool server. Without a valid UACF bearer token, the gateway grants no capabilities, including on loopback. The gateway does not trust permissions supplied in request bodies.

Run the dedicated protocol tests with `npm run test:mcp`.
