# MCP, LLM gateway and CLI integration

This integration is an adapter layer for the existing UACF provider router. It does not replace UACP, the capability registry, evidence contracts, or the domain-specific authorization layer.

## Protocol baseline

The adapter negotiates modern **Model Context Protocol 2026-07-28** (stateless per-request metadata) and falls back to the legacy **2025-11-25** initialize/session protocol only when the endpoint reports that modern discovery is unavailable. It uses JSON-RPC 2.0 over Streamable HTTP. Modern calls carry protocol version, client identity and client capabilities in `params._meta`, with the protocol and method headers. Tool descriptions and schemas are untrusted remote input.

The provider enforces:
- HTTPS for non-loopback endpoints; clear-text HTTP is accepted only on loopback.
- No URL-embedded credentials, fragments, or redirects.
- Request timeouts, bounded response sizes, JSON-RPC ID matching and typed failures.
- Explicit per-tool or per-server permission in the UACF request context.
- No implicit shell execution, arbitrary URL fetching, credential discovery, or auto-approval.

## TSM integration contract

Use `packages/mcp/src/McpCapabilityProvider.ts` through the existing `CapabilityProvider` interface. Register a provider only from operator-controlled configuration. Keep endpoint allowlists and authorization policy outside LLM-generated input. A server's self-reported identity is descriptive only and is never a trust anchor.

The current UACP capability envelope remains the internal TSM contract. MCP is the external interoperability protocol; it is not a replacement for UACP.

## FerryLLM middleware

FerryLLM 0.3.2 is an optional local protocol gateway, not a required runtime dependency. Its upstream repository and crates.io package are MIT licensed. Run it only on loopback unless an authenticated, TLS-terminated network deployment is deliberately configured. Keep provider API keys and client API keys in process environment variables; never commit them to TOML, project files, installer payloads or logs. The checked-in configuration disables prompt-cache injection and binds to loopback.

The repository config at `config/llm/ferryllm.toml` binds to `127.0.0.1` and reads credentials from environment variable names. The optional Windows bootstrap script can install the Rust toolchain and FerryLLM CLI; it does not create keys or launch a public listener.

## LLM CLI

The `llm` project by Simon Willison is Apache-2.0; the Windows toolchain pins release 0.38 and Python 3.12. It is optional and installed through `pipx` when requested. It is useful for repeatable prompt execution, local SQLite logging and embedding workflows. Model credentials remain environment- or user-configured and are not provisioned by TSM.

## Installation

From an elevated or ordinary PowerShell session, depending on whether winget is installing prerequisites:

```powershell
.\scripts\windows\Install-TSM-LLM-Toolchain.ps1 -InstallFerryLlm -InstallLlmCli
```

The script checks Windows x64, uses winget for Rustup and Python when needed, installs optional command-line tools, verifies executable discovery and writes a local installation receipt under the user's LocalAppData directory. It does not install Blender, Unity, Mapbox SDKs, Natron, Unreal Engine or Twinmotion; those have separate vendor licensing and installation channels.

## Engineering boundary

AI-generated tool calls may assist discovery, data preparation and workflow orchestration. They may not approve survey control, alter datum authority, certify a hydraulic model, issue a flood determination, sign an engineering deliverable, or bypass a human release gate. Model outputs must retain their source, version, parameters, units, CRS, vertical datum, time basis, uncertainty and reproducibility evidence.
