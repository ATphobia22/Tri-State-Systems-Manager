// UACF-compatible MCP provider. The implementation and security policy live
// in the canonical packages/mcp workspace; this entrypoint preserves the
// provider package name used by existing UACF consumers.
export {
  McpCapabilityProvider,
  McpProtocolError,
  type McpClientOptions,
} from '../../../packages/mcp/src/McpCapabilityProvider.ts';
