import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  McpCapabilityProvider,
  McpProtocolError,
} from '../../packages/mcp/src/McpCapabilityProvider.ts';
import type { CapabilityRequest } from '../../packages/contracts/src/index.ts';

function response(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json', ...headers },
  });
}

function request(capability: string, allow: string[] = []): CapabilityRequest {
  return {
    capability: capability as CapabilityRequest['capability'],
    input: { featureId: 'test-feature' },
    context: {
      requestId: 'mcp-test-request',
      permissions: { allow },
    },
  };
}

test('validates endpoint transport and blocks clear-text remote endpoints', () => {
  assert.throws(() => new McpCapabilityProvider({ endpoint: 'http://example.com/mcp' }), /HTTPS/);
  assert.throws(() => new McpCapabilityProvider({ endpoint: 'https://user:pass@example.com/mcp' }), /credentials/);
  assert.doesNotThrow(() => new McpCapabilityProvider({ endpoint: 'http://127.0.0.1:9000/mcp' }));
});

test('discovers modern stateless MCP tools and invokes only explicitly authorized tools', async () => {
  const calls: Array<Record<string, unknown>> = [];
  const fetchImplementation: typeof fetch = async (_input, init) => {
    const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
    calls.push(body);
    const method = String(body.method);
    if (method === 'server/discover') {
      return response({
        jsonrpc: '2.0',
        id: body.id,
        result: {
          resultType: 'complete',
          supportedVersions: ['2026-07-28'],
          capabilities: { tools: {} },
        },
      });
    }
    if (method === 'tools/list') {
      return response({
        jsonrpc: '2.0',
        id: body.id,
        result: {
          resultType: 'complete',
          tools: [{
            name: 'inspect_floodplain',
            description: 'Inspect a source-backed floodplain feature.',
            inputSchema: { type: 'object', properties: { featureId: { type: 'string' } } },
            outputSchema: { type: 'object' },
          }],
        },
      });
    }
    if (method === 'tools/call') {
      return response({
        jsonrpc: '2.0',
        id: body.id,
        result: {
          resultType: 'complete',
          structuredContent: { status: 'verified', featureId: 'test-feature' },
        },
      });
    }
    throw new Error(`Unexpected method: ${method}`);
  };
  const provider = new McpCapabilityProvider({
    endpoint: 'https://mcp.example.org/mcp',
    fetchImplementation,
  }, 'engineering-data');
  const [definition] = await provider.discover();
  assert.equal(definition?.name, 'inspect_floodplain');
  assert.equal(calls[0]?.method, 'server/discover');
  assert.equal(calls[0]?.params && (calls[0].params as Record<string, unknown>)._meta !== undefined, true);
  const denied = await provider.execute(request(definition.id));
  assert.equal(denied.success, false);
  assert.equal(denied.error?.code, 'FORBIDDEN');
  const allowed = await provider.execute(request(definition.id, [definition.permissions[0] ?? '']));
  assert.equal(allowed.success, true);
  assert.deepEqual(allowed.output, { status: 'verified', featureId: 'test-feature' });
  assert.equal(calls.filter((call) => call.method === 'tools/call').length, 1);
});

test('falls back to the legacy initialization handshake when modern discovery is unavailable', async () => {
  const calls: string[] = [];
  const fetchImplementation: typeof fetch = async (_input, init) => {
    const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
    const method = String(body.method);
    calls.push(method);
    if (method === 'server/discover') return response({ error: { code: -32601, message: 'Method not found' }, id: body.id, jsonrpc: '2.0' }, 400);
    if (method === 'initialize') {
      return response({
        jsonrpc: '2.0',
        id: body.id,
        result: { protocolVersion: '2025-11-25', capabilities: { tools: {} }, serverInfo: { name: 'legacy', version: '1' } },
      }, 200, { 'mcp-session-id': 'legacy-session' });
    }
    if (method === 'notifications/initialized') return new Response(null, { status: 202 });
    if (method === 'tools/list') {
      return response({ jsonrpc: '2.0', id: body.id, result: { tools: [] } }, 200);
    }
    throw new Error(`Unexpected method: ${method}`);
  };
  const provider = new McpCapabilityProvider({
    endpoint: 'https://mcp.example.org/mcp',
    fetchImplementation,
  });
  assert.deepEqual(await provider.discover(), []);
  assert.deepEqual(calls, ['server/discover', 'initialize', 'notifications/initialized', 'tools/list']);
});

test('maps remote tool execution failures to typed, non-retryable validation failures', async () => {
  const fetchImplementation: typeof fetch = async (_input, init) => {
    const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
    const method = String(body.method);
    if (method === 'server/discover') return response({ jsonrpc: '2.0', id: body.id, result: { supportedVersions: ['2026-07-28'], capabilities: { tools: {} } } });
    if (method === 'tools/list') return response({ jsonrpc: '2.0', id: body.id, result: { tools: [{ name: 'reject', inputSchema: { type: 'object' } }] } });
    if (method === 'tools/call') return response({ jsonrpc: '2.0', id: body.id, result: { isError: true, content: [{ type: 'text', text: 'Input datum is not supported.' }] } });
    throw new Error('Unexpected method');
  };
  const provider = new McpCapabilityProvider({ endpoint: 'https://mcp.example.org/mcp', fetchImplementation });
  const [definition] = await provider.discover();
  const result = await provider.execute(request(definition!.id, [definition!.permissions[0] ?? '']));
  assert.equal(result.success, false);
  assert.equal(result.error?.code, 'VALIDATION_FAILED');
  assert.equal(result.error?.message, 'Input datum is not supported.');
  assert.equal(result.error?.retryable, false);
});

test('rejects mismatched JSON-RPC IDs and caps response size', async () => {
  const badIdProvider = new McpCapabilityProvider({
    endpoint: 'https://mcp.example.org/mcp',
    fetchImplementation: async (_input, init) => {
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
      return response({ jsonrpc: '2.0', id: -1, result: { supportedVersions: ['2026-07-28'] } });
    },
  });
  await assert.rejects(() => badIdProvider.discover(), McpProtocolError);
  const largeProvider = new McpCapabilityProvider({
    endpoint: 'https://mcp.example.org/mcp',
    maxResponseBytes: 1024,
    fetchImplementation: async (_input, init) => {
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
      return response({ jsonrpc: '2.0', id: body.id, result: { supportedVersions: ['2026-07-28'], payload: 'x'.repeat(2_000) } });
    },
  });
  await assert.rejects(() => largeProvider.discover(), /exceeds 1024 bytes/);
});
