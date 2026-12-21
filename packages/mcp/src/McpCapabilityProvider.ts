import type {
  CapabilityDefinition,
  CapabilityError,
  CapabilityId,
  CapabilityProvider,
  CapabilityRequest,
  CapabilityResult,
  ProviderHealth,
  SupportDecision,
} from '../../contracts/src/index.ts';

type JsonRpcId = string | number;
type JsonObject = Record<string, unknown>;
type McpEra = 'modern' | 'legacy';

interface JsonRpcResponse {
  jsonrpc?: string;
  id?: JsonRpcId;
  result?: JsonObject;
  error?: { code: number; message: string; data?: unknown };
}

export interface McpClientOptions {
  endpoint: string;
  headers?: Readonly<Record<string, string>>;
  timeoutMs?: number;
  maxResponseBytes?: number;
  clientName?: string;
  clientVersion?: string;
  requiredPermission?: string;
  fetchImplementation?: typeof fetch;
}

export class McpProtocolError extends Error {
  constructor(
    message: string,
    readonly code?: number,
    readonly httpStatus?: number,
    readonly data?: unknown,
  ) {
    super(message);
    this.name = 'McpProtocolError';
  }
}

const MODERN_VERSION = '2026-07-28';
const LEGACY_VERSION = '2025-11-25';
const CLIENT_INFO = 'io.modelcontextprotocol/clientInfo';
const CLIENT_CAPABILITIES = 'io.modelcontextprotocol/clientCapabilities';
const PROTOCOL_VERSION = 'io.modelcontextprotocol/protocolVersion';

function isObject(value: unknown): value is JsonObject {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function validateEndpoint(value: string): URL {
  let endpoint: URL;
  try {
    endpoint = new URL(value);
  } catch {
    throw new TypeError('MCP endpoint must be an absolute HTTP(S) URL.');
  }
  if (endpoint.protocol !== 'https:' && endpoint.protocol !== 'http:') {
    throw new TypeError('MCP endpoint must use HTTPS, or HTTP on loopback only.');
  }
  if (endpoint.username || endpoint.password || endpoint.hash || endpoint.search) {
    throw new TypeError('MCP endpoint must not contain credentials, query parameters or a URL fragment.');
  }
  const hostname = endpoint.hostname.toLowerCase();
  const loopback =
    hostname === 'localhost' ||
    hostname === '127.0.0.1' ||
    hostname === '[::1]' ||
    hostname === '::1';
  if (endpoint.protocol === 'http:' && !loopback) {
    throw new TypeError('Non-loopback MCP endpoints must use HTTPS.');
  }
  return endpoint;
}

function parseSsePayload(text: string): JsonRpcResponse {
  const messages: JsonRpcResponse[] = [];
  for (const block of text.split(/\r?\n\r?\n/)) {
    const dataLines = block
      .split(/\r?\n/)
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).replace(/^ /, ''));
    if (dataLines.length === 0) continue;
    const parsed: unknown = JSON.parse(dataLines.join('\n'));
    if (isObject(parsed) && parsed.jsonrpc === '2.0') messages.push(parsed as JsonRpcResponse);
  }
  const response = messages.at(-1);
  if (!response) throw new McpProtocolError('MCP SSE response did not contain a JSON-RPC message.');
  return response;
}

function normalizeTool(tool: JsonObject, serverId: string): CapabilityDefinition {
  const name = typeof tool.name === 'string' ? tool.name : '';
  if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/.test(name)) {
    throw new McpProtocolError('MCP server advertised a tool with an invalid name.');
  }
  const inputSchema = isObject(tool.inputSchema) ? tool.inputSchema : { type: 'object' };
  const outputSchema = isObject(tool.outputSchema) ? tool.outputSchema : { type: 'object' };
  return {
    id: `mcp.${serverId.replace(/[^A-Za-z0-9_-]/g, '_')}.${name}` as CapabilityId,
    name,
    description: typeof tool.description === 'string' ? tool.description : 'MCP tool',
    version: 'mcp',
    inputSchema,
    outputSchema,
    permissions: [`mcp:${serverId}:${name}`],
    tags: ['mcp', 'remote'],
  };
}

export class McpCapabilityProvider implements CapabilityProvider {
  readonly id: string;
  readonly version = `mcp-${MODERN_VERSION}`;
  private definitions: CapabilityDefinition[] = [];
  private era: McpEra | undefined;
  private protocolVersion: string | undefined;
  private sessionId: string | undefined;
  private requestSequence = 0;
  private lastHealth: ProviderHealth = { healthy: false, lastChecked: new Date(0).toISOString() };
  private readonly endpoint: URL;
  private readonly fetcher: typeof fetch;
  private readonly timeoutMs: number;
  private readonly maxResponseBytes: number;
  private readonly clientName: string;
  private readonly clientVersion: string;
  private readonly requiredPermission: string;

  constructor(private readonly options: McpClientOptions, id?: string) {
    this.endpoint = validateEndpoint(options.endpoint);
    this.id = `mcp:${id ?? this.endpoint.host}`;
    this.fetcher = options.fetchImplementation ?? fetch;
    this.timeoutMs = options.timeoutMs ?? 15_000;
    this.maxResponseBytes = options.maxResponseBytes ?? 8 * 1024 * 1024;
    this.clientName = options.clientName ?? 'tri-state-systems-manager';
    this.clientVersion = options.clientVersion ?? '1.0.0';
    this.requiredPermission = options.requiredPermission ?? `mcp:${this.id}`;
    if (!Number.isInteger(this.timeoutMs) || this.timeoutMs < 100 || this.timeoutMs > 300_000) {
      throw new RangeError('MCP timeoutMs must be an integer between 100 and 300000.');
    }
    if (!Number.isInteger(this.maxResponseBytes) || this.maxResponseBytes < 1024) {
      throw new RangeError('MCP maxResponseBytes must be an integer of at least 1024.');
    }
    const reservedHeaders = new Set([
      'accept', 'content-type', 'content-length', 'host', 'connection',
      'transfer-encoding', 'mcp-protocol-version', 'mcp-method', 'mcp-session-id',
    ]);
    for (const [name, value] of Object.entries(options.headers ?? {})) {
      if (!/^[A-Za-z0-9!#$%&'*+.^_|~-]+$/.test(name) || /[\r\n]/.test(value)) {
        throw new TypeError('MCP custom headers must use valid names and single-line values.');
      }
      if (reservedHeaders.has(name.toLowerCase())) {
        throw new TypeError(`MCP custom header is reserved by the protocol: ${name}`);
      }
    }
  }

  get capabilities(): readonly CapabilityDefinition[] {
    return this.definitions;
  }

  async discover(): Promise<readonly CapabilityDefinition[]> {
    if (this.era === undefined) await this.negotiateProtocol();
    const listed = await this.rpc('tools/list', {}, this.era === 'modern');
    const tools = listed.result?.tools;
    if (!Array.isArray(tools)) {
      throw new McpProtocolError('MCP tools/list response did not contain a tools array.');
    }
    const normalized = tools.map((tool) => {
      if (!isObject(tool)) throw new McpProtocolError('MCP tools/list returned a non-object tool.');
      return normalizeTool(tool, this.id);
    });
    const ids = new Set<string>();
    for (const definition of normalized) {
      if (ids.has(definition.id)) throw new McpProtocolError(`MCP server advertised duplicate tool: ${definition.name}`);
      ids.add(definition.id);
    }
    this.definitions = normalized;
    this.lastHealth = {
      healthy: true,
      latencyMs: this.lastHealth.latencyMs ?? 0,
      errorRate: 0,
      lastChecked: new Date().toISOString(),
    };
    return this.definitions;
  }

  async health(): Promise<ProviderHealth> {
    const started = Date.now();
    try {
      if (this.era === undefined) await this.negotiateProtocol();
      await this.rpc('ping', {}, this.era === 'modern');
      this.lastHealth = {
        healthy: true,
        latencyMs: Date.now() - started,
        errorRate: 0,
        lastChecked: new Date().toISOString(),
      };
    } catch {
      this.lastHealth = {
        healthy: false,
        latencyMs: Date.now() - started,
        errorRate: 1,
        lastChecked: new Date().toISOString(),
      };
    }
    return this.lastHealth;
  }

  async supports(capability: CapabilityId, _input: unknown): Promise<SupportDecision> {
    if (this.definitions.length === 0) await this.discover();
    return { supported: this.definitions.some((definition) => definition.id === capability) };
  }

  async execute(request: CapabilityRequest): Promise<CapabilityResult> {
    const definition = this.definitions.find((candidate) => candidate.id === request.capability);
    const started = Date.now();
    const permission = definition?.permissions[0] ?? this.requiredPermission;
    const allowed = request.context.permissions.allow.includes('*') ||
      request.context.permissions.allow.includes(this.requiredPermission) ||
      request.context.permissions.allow.includes(permission);
    if (!allowed || request.context.permissions.deny?.includes(permission)) {
      return this.result(request, started, {
        success: false,
        error: {
          code: 'FORBIDDEN',
          message: `MCP tool invocation requires explicit permission: ${permission}`,
          retryable: false,
          traceId: request.context.requestId,
        },
      });
    }
    if (!definition) {
      return this.result(request, started, {
        success: false,
        error: {
          code: 'NOT_FOUND',
          message: `MCP capability not found: ${request.capability}`,
          retryable: false,
          traceId: request.context.requestId,
        },
      });
    }
    if (!isObject(request.input)) {
      return this.result(request, started, {
        success: false,
        error: {
          code: 'INVALID_INPUT',
          message: 'MCP tool input must be a JSON object.',
          retryable: false,
          traceId: request.context.requestId,
        },
      });
    }
    try {
      if (this.era === undefined) await this.negotiateProtocol();
      const response = await this.rpc('tools/call', {
        name: definition.name,
        arguments: request.input,
      }, this.era === 'modern');
      const toolResult = response.result ?? {};
      if (toolResult.isError === true || toolResult.resultType === 'input_required') {
        return this.result(request, started, {
          success: false,
          error: {
            code: 'VALIDATION_FAILED',
            message: this.describeToolError(toolResult),
            retryable: false,
            traceId: request.context.requestId,
          },
        });
      }
      const structured = toolResult.structuredContent;
      const output = isObject(structured) ? structured : {
        content: Array.isArray(toolResult.content) ? toolResult.content : [],
        ...(typeof toolResult.resultType === 'string' ? { resultType: toolResult.resultType } : {}),
      };
      return this.result(request, started, { success: true, output });
    } catch (error) {
      const protocolError = error instanceof McpProtocolError ? error : undefined;
      return this.result(request, started, {
        success: false,
        error: {
          code: protocolError?.httpStatus === 401 ? 'UNAUTHORIZED' :
            protocolError?.httpStatus === 403 ? 'FORBIDDEN' :
            protocolError?.httpStatus === 429 ? 'RATE_LIMITED' :
            protocolError?.httpStatus === 408 ? 'TIMEOUT' : 'PROVIDER_UNAVAILABLE',
          message: error instanceof Error ? error.message : 'Unknown MCP provider failure.',
          retryable: protocolError?.httpStatus === 429 || (protocolError?.httpStatus ?? 0) >= 500,
          traceId: request.context.requestId,
        },
      });
    }
  }

  private result(
    request: CapabilityRequest,
    started: number,
    value: Pick<CapabilityResult, 'success' | 'output' | 'error'>,
  ): CapabilityResult {
    const completedAt = new Date().toISOString();
    const error = value.error;
    return {
      success: value.success,
      output: value.output,
      error,
      provenance: [{
        sourceType: 'provider',
        sourceId: this.id,
        provider: this.id,
        version: this.version,
        timestamp: completedAt,
        parentTraceId: request.context.requestId,
      }],
      citations: [],
      usage: { durationMs: Date.now() - started },
      events: [{
        type: value.success ? 'capability.completed' : 'capability.failed',
        traceId: request.context.requestId,
        timestamp: completedAt,
        capability: request.capability,
        ...(error ? { reason: error.message } : {}),
      }],
      provider: {
        providerId: this.id,
        version: this.version,
        attempt: 1,
        startedAt: new Date(started).toISOString(),
        completedAt,
      },
      traceId: request.context.requestId,
    };
  }

  private describeToolError(result: JsonObject): string {
    const messages = Array.isArray(result.content)
      ? result.content
          .filter(isObject)
          .filter((item) => item.type === 'text' && typeof item.text === 'string')
          .map((item) => item.text as string)
      : [];
    return messages.join('\n').slice(0, 4_000) || 'MCP tool reported an execution error.';
  }

  private async readBoundedText(response: Response, limit: number): Promise<string> {
    const reader = response.body?.getReader();
    if (!reader) {
      const text = await response.text();
      if (new TextEncoder().encode(text).byteLength > limit) {
        throw new McpProtocolError(`MCP response exceeds ${limit} bytes.`);
      }
      return text;
    }
    const chunks: Uint8Array[] = [];
    let totalBytes = 0;
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        totalBytes += value.byteLength;
        if (totalBytes > limit) {
          try { await reader.cancel(); } catch { /* the stream may already be aborted */ }
          throw new McpProtocolError(`MCP response exceeds ${limit} bytes.`);
        }
        chunks.push(value);
      }
    } finally {
      reader.releaseLock();
    }
    const bytes = new Uint8Array(totalBytes);
    let offset = 0;
    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    try {
      return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
    } catch {
      throw new McpProtocolError('MCP server returned a response that is not valid UTF-8.');
    }
  }

  private async negotiateProtocol(): Promise<void> {
    try {
      const discovered = await this.rpc('server/discover', {}, true, MODERN_VERSION);
      const versions = discovered.result?.supportedVersions;
      if (!Array.isArray(versions) || !versions.every((version) => typeof version === 'string')) {
        throw new McpProtocolError('MCP server/discover did not return supportedVersions.');
      }
      if (versions.includes(MODERN_VERSION)) {
        this.era = 'modern';
        this.protocolVersion = MODERN_VERSION;
        return;
      }
      if (versions.includes(LEGACY_VERSION)) {
        await this.initializeLegacy();
        return;
      }
      throw new McpProtocolError(`MCP server supports no compatible protocol version: ${versions.join(', ')}`);
    } catch (error) {
      if (error instanceof McpProtocolError && error.code === -32022) {
        const supported = isObject(error.data) && Array.isArray(error.data.supported)
          ? error.data.supported.filter((version): version is string => typeof version === 'string')
          : [];
        if (supported.includes(LEGACY_VERSION)) {
          await this.initializeLegacy();
          return;
        }
        throw error;
      }
      if (error instanceof McpProtocolError &&
          (error.code === -32601 || [400, 404, 405].includes(error.httpStatus ?? 0))) {
        await this.initializeLegacy();
        return;
      }
      throw error;
    }
  }

  private async initializeLegacy(): Promise<void> {
    const initialized = await this.rpc('initialize', {
      protocolVersion: LEGACY_VERSION,
      capabilities: {},
      clientInfo: { name: this.clientName, version: this.clientVersion },
    }, false, LEGACY_VERSION);
    const negotiated = initialized.result?.protocolVersion;
    if (typeof negotiated !== 'string' || negotiated !== LEGACY_VERSION) {
      throw new McpProtocolError('MCP legacy initialize did not negotiate the requested protocol version.');
    }
    this.protocolVersion = negotiated;
    this.era = 'legacy';
    await this.notify('notifications/initialized', {});
  }

  private async notify(method: string, params: JsonObject): Promise<void> {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), this.timeoutMs);
    const headers: Record<string, string> = {
      ...this.options.headers,
      accept: 'application/json, text/event-stream',
      'content-type': 'application/json',
      'mcp-protocol-version': this.protocolVersion ?? LEGACY_VERSION,
      'mcp-method': method,
    };
    if (this.sessionId) headers['mcp-session-id'] = this.sessionId;
    try {
      const response = await this.fetcher(this.endpoint, {
        method: 'POST',
        headers,
        body: JSON.stringify({ jsonrpc: '2.0', method, params }),
        signal: controller.signal,
        redirect: 'error',
      });
      if (response.status !== 202 && !response.ok) {
        throw new McpProtocolError(`MCP notification failed with HTTP ${response.status}.`, undefined, response.status);
      }
      const sessionId = response.headers.get('mcp-session-id');
      if (sessionId) this.sessionId = sessionId;
    } catch (error) {
      if (controller.signal.aborted) throw new McpProtocolError('MCP initialization notification timed out.', undefined, 408);
      if (error instanceof McpProtocolError) throw error;
      throw new McpProtocolError(error instanceof Error ? error.message : 'MCP notification failed.');
    } finally {
      clearTimeout(timeout);
    }
  }

  private async rpc(
    method: string,
    params: JsonObject,
    modern: boolean,
    explicitVersion?: string,
  ): Promise<JsonRpcResponse> {
    const id = ++this.requestSequence;
    const version = explicitVersion ?? this.protocolVersion ?? MODERN_VERSION;
    const requestParams = modern
      ? {
          ...params,
          _meta: {
            [PROTOCOL_VERSION]: version,
            [CLIENT_INFO]: { name: this.clientName, version: this.clientVersion },
            [CLIENT_CAPABILITIES]: {},
          },
        }
      : params;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), this.timeoutMs);
    const headers: Record<string, string> = {
      ...this.options.headers,
      accept: 'application/json, text/event-stream',
      'content-type': 'application/json',
      'mcp-protocol-version': version,
      'mcp-method': method,
    };
    if (this.sessionId) headers['mcp-session-id'] = this.sessionId;
    try {
      const response = await this.fetcher(this.endpoint, {
        method: 'POST',
        headers,
        body: JSON.stringify({ jsonrpc: '2.0', id, method, params: requestParams }),
        signal: controller.signal,
        redirect: 'error',
      });
      if (!response.ok) {
        const responseText = await this.readBoundedText(response, Math.min(this.maxResponseBytes, 64 * 1024));
        let protocol: JsonRpcResponse | undefined;
        try {
          const parsed: unknown = JSON.parse(responseText);
          if (isObject(parsed)) protocol = parsed as JsonRpcResponse;
        } catch {
          protocol = undefined;
        }
        throw new McpProtocolError(
          protocol?.error?.message ?? `MCP HTTP request failed with status ${response.status}.`,
          protocol?.error?.code,
          response.status,
          protocol?.error?.data,
        );
      }
      const declaredLength = Number(response.headers.get('content-length') ?? 0);
      if (declaredLength > this.maxResponseBytes) {
        throw new McpProtocolError(`MCP response exceeds ${this.maxResponseBytes} bytes.`);
      }
      const text = await this.readBoundedText(response, this.maxResponseBytes);
      const contentType = response.headers.get('content-type')?.toLowerCase() ?? '';
      const parsed = contentType.includes('text/event-stream')
        ? parseSsePayload(text)
        : JSON.parse(text) as JsonRpcResponse;
      if (!isObject(parsed) || parsed.jsonrpc !== '2.0') {
        throw new McpProtocolError('MCP server returned an invalid JSON-RPC response.');
      }
      const rpcError = isObject(parsed.error) ? parsed.error : undefined;
      if (rpcError) {
        const message = typeof rpcError.message === 'string' ? rpcError.message : 'MCP JSON-RPC error.';
        const code = typeof rpcError.code === 'number' ? rpcError.code : undefined;
        throw new McpProtocolError(message, code, undefined, rpcError.data);
      }
      if (parsed.id !== id || !isObject(parsed.result)) {
        throw new McpProtocolError('MCP response ID or result does not match the request.');
      }
      const sessionId = response.headers.get('mcp-session-id');
      if (!modern && sessionId) this.sessionId = sessionId;
      if (modern && sessionId) {
        throw new McpProtocolError('Modern stateless MCP server unexpectedly returned a session ID.');
      }
      return parsed;
    } catch (error) {
      if (controller.signal.aborted) {
        throw new McpProtocolError(`MCP request timed out after ${this.timeoutMs} ms.`, undefined, 408);
      }
      if (error instanceof McpProtocolError) throw error;
      if (error instanceof SyntaxError) throw new McpProtocolError('MCP server returned malformed JSON.');
      throw new McpProtocolError(error instanceof Error ? error.message : 'MCP network request failed.');
    } finally {
      clearTimeout(timeout);
    }
  }
}
