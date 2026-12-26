const MAX_TELEMETRY_RESPONSE_BYTES = 4 * 1024 * 1024;
const ALLOWED_PATHS = new Set([
  "/api/v1/telemetry/search/text",
  "/api/v1/telemetry/search",
  "/api/v1/telemetry/sources",
  "/api/v1/telemetry/reconcile",
  "/api/v1/telemetry/calibrate",
]);

export function resolveTelemetryServiceOrigin(rawValue = "") {
  const raw = String(rawValue).trim();
  if (!raw) return null;
  let parsed;
  try {
    parsed = new URL(raw);
  } catch {
    throw new TypeError("TSM_TELEMETRY_SERVICE_URL must be an absolute URL");
  }
  const host = parsed.hostname.toLowerCase();
  const localHttp = parsed.protocol === "http:" && [
    "localhost", "127.0.0.1", "::1", "[::1]", "telemetry-api",
  ].includes(host);
  const privateHttp = parsed.protocol === "http:" && (
    host.endsWith(".internal") || host.endsWith(".local") || host.endsWith(".svc")
  );
  if ((parsed.protocol !== "https:" && !localHttp && !privateHttp) ||
      parsed.username || parsed.password || parsed.search || parsed.hash ||
      (parsed.pathname !== "" && parsed.pathname !== "/")) {
    throw new TypeError("TSM_TELEMETRY_SERVICE_URL must be an HTTPS origin or approved private HTTP origin without credentials or path");
  }
  return parsed.origin;
}

export async function fetchTelemetryUpstream({
  serviceOrigin,
  pathname,
  search = "",
  method,
  body = null,
  authorizationToken = "",
  requestId = "",
  fetchImpl = globalThis.fetch,
  timeoutMs = 30_000,
}) {
  if (!serviceOrigin) throw new Error("Telemetry service origin is not configured");
  const isIngest = /^\/api\/v1\/ingest\/usgs\/[0-9]{8}$/.test(pathname);
  if (!ALLOWED_PATHS.has(pathname) && !isIngest) {
    throw new TypeError("Telemetry proxy path is not allowlisted");
  }
  const expectedMethod = pathname === "/api/v1/telemetry/sources" ? "GET" : "POST";
  if (method !== expectedMethod) throw new TypeError("Telemetry proxy method is not allowed");
  const target = new URL(pathname + search, serviceOrigin);
  const headers = {
    Accept: "application/json",
    "X-TSM-Request-ID": requestId,
  };
  const init = { method, headers, cache: "no-store", signal: AbortSignal.timeout(timeoutMs) };
  if (method === "POST") {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body ?? {});
  }
  if (authorizationToken) headers.Authorization = "Bearer " + authorizationToken;
  const upstream = await fetchImpl(target, init);
  const bytes = Buffer.from(await upstream.arrayBuffer());
  if (bytes.byteLength > MAX_TELEMETRY_RESPONSE_BYTES) {
    throw new RangeError("Telemetry service response exceeded the 4 MiB proxy limit");
  }
  return {
    status: upstream.status,
    contentType: upstream.headers.get("content-type") || "application/json",
    body: bytes,
  };
}


export async function probeTelemetryService({
  serviceOrigin,
  fetchImpl = globalThis.fetch,
  timeoutMs = 25_000,
}) {
  if (!serviceOrigin) return { ready: false, status: 0, payload: null };
  const response = await fetchImpl(new URL("/ready", serviceOrigin), {
    method: "GET",
    headers: { Accept: "application/json" },
    cache: "no-store",
    signal: AbortSignal.timeout(timeoutMs),
  });
  const payload = await response.json().catch(() => null);
  return {
    ready: response.ok && payload?.ready === true,
    status: response.status,
    payload,
  };
}
