import {
  createCapacitorBridge,
  fetchNativeGaugeObservations,
  type NativeDataFabricBridge,
} from './native-data-fabric';
import { tsmApiUrl } from './api-base';
import { resilientFetchJson } from './resilient-fetch';

export type GaugeProvider = 'USGS' | 'NOAA_NWS';

export interface RiverGaugeDefinition {
  id: string;
  provider: GaugeProvider;
  name: string;
  river: string;
  usgsId?: string;
  nwsId?: string;
  variables: readonly string[];
  status: 'active' | 'candidate_realtime_station' | 'historical_or_research_reference';
}

export interface FetchCommunityGaugesOptions {
  /** Deterministic clock override for tests. */
  nowMs?: number;
  /** Maximum observation age before status becomes stale. */
  maxAgeMs?: number;
  /** Explicitly select the native bridge or read-only web snapshot path. */
  source?: 'auto' | 'native' | 'web';
  /** Optional injected native bridge for deterministic tests or host integration. */
  nativeBridge?: NativeDataFabricBridge;
}

export interface RiverGaugeObservation {
  gaugeId: string;
  provider: GaugeProvider | 'UNKNOWN';
  name: string;
  river: string;
  value: number | null;
  unit: string | null;
  observedAt: string | null;
  retrievedAt: string | null;
  qualifier: string | null;
  provisional: boolean;
  status: 'current' | 'stale' | 'unavailable' | 'candidate';
  dischargeCfs: number | null;
  sourceUri: string | null;
  provenancePath?: 'tsm-community' | 'usgs-direct' | 'lkg' | 'none';
  error?: string;
}

export const COMMUNITY_RIVER_GAUGES: readonly RiverGaugeDefinition[] = [
  { id: 'nws-NHRI3', provider: 'NOAA_NWS', name: 'Wabash River at New Harmony, IN', river: 'Wabash River', usgsId: '03378500', nwsId: 'NHRI3', variables: ['stage'], status: 'active' },
  { id: 'usgs-03377500', provider: 'USGS', name: 'Wabash River at Mt. Carmel, IL', river: 'Wabash River', usgsId: '03377500', variables: ['00065', '00060'], status: 'active' },
  { id: 'usgs-03322000', provider: 'USGS', name: 'Ohio River at Evansville, IN', river: 'Ohio River', usgsId: '03322000', variables: ['00065', '00060'], status: 'active' },
  { id: 'usgs-03304300', provider: 'USGS', name: 'Ohio River at Newburgh Lock and Dam, IN', river: 'Ohio River', usgsId: '03304300', nwsId: 'NBGI3', variables: ['00065'], status: 'active' },
  { id: 'usgs-03322420', provider: 'USGS', name: 'Ohio River at J.T. Myers Dam Pool near Uniontown, KY', river: 'Ohio River', usgsId: '03322420', variables: ['00065'], status: 'active' },
  { id: 'usgs-03381700', provider: 'USGS', name: 'Ohio River at Old Shawneetown, IL-KY', river: 'Ohio River', usgsId: '03381700', nwsId: 'SHNI2', variables: ['00065', '00060'], status: 'historical_or_research_reference' },
  { id: 'usgs-03399800', provider: 'USGS', name: 'Ohio River at Smithland Dam, Smithland, KY', river: 'Ohio River', usgsId: '03399800', variables: ['00065_headwater', '00065_tailwater', '00060'], status: 'active' },
  { id: 'usgs-03303280', provider: 'USGS', name: 'Ohio River at Cannelton Dam at Cannelton, IN', river: 'Ohio River', usgsId: '03303280', variables: ['00065', '00060'], status: 'active' },
  { id: 'usgs-03612600', provider: 'USGS', name: 'Ohio River at Olmsted, IL', river: 'Ohio River', usgsId: '03612600', variables: ['00065_headwater', '00065_tailwater', '00060'], status: 'active' },
  { id: 'usgs-03277200', provider: 'USGS', name: 'Ohio River at Markland Dam near Warsaw, KY', river: 'Ohio River', usgsId: '03277200', variables: ['00065', '00060'], status: 'active' },
  { id: 'usgs-03293551', provider: 'USGS', name: 'Ohio River upstream of McAlpine Dam at railroad bridge at Louisville, KY', river: 'Ohio River', usgsId: '03293551', variables: ['00065'], status: 'active' },
  { id: 'usgs-03294500', provider: 'USGS', name: 'Ohio River at Louisville, KY', river: 'Ohio River', usgsId: '03294500', variables: ['00065', '00060'], status: 'active' },
  { id: 'nws-MTVI3', provider: 'NOAA_NWS', name: 'Ohio River at Mount Vernon, IN', river: 'Ohio River', nwsId: 'MTVI3', variables: ['stage'], status: 'historical_or_research_reference' },
];

export function gaugeEndpoint(_definition?: RiverGaugeDefinition): string {
  return tsmApiUrl('/api/hydrologic/community');
}

/**
 * Selects a data-fabric path without initiating a network request.
 * Native is preferred only when the host reports the plugin available;
 * capability-probe failures safely select the read-only web snapshot path.
 */
export function getPreferredGaugeDataSource(
  bridge: NativeDataFabricBridge = createCapacitorBridge(),
): 'native' | 'web' {
  try {
    return bridge.isAvailable() ? 'native' : 'web';
  } catch {
    return 'web';
  }
}

const LKG_KEY = 'tsm.river-gauges.lkg.v1';

function isFresh(observedAt: string | null, nowMs: number, maxAgeMs: number): boolean {
  if (!observedAt) return false;
  const timestamp = Date.parse(observedAt);
  return Number.isFinite(timestamp) && nowMs - timestamp >= 0 && nowMs - timestamp <= maxAgeMs;
}

function unavailable(
  definition: RiverGaugeDefinition,
  nowMs: number,
  error?: string,
  provenancePath: RiverGaugeObservation['provenancePath'] = 'none',
): RiverGaugeObservation {
  return {
    gaugeId: definition.usgsId ?? definition.nwsId ?? definition.id,
    provider: definition.provider,
    name: definition.name,
    river: definition.river,
    value: null,
    unit: null,
    observedAt: null,
    retrievedAt: new Date(nowMs).toISOString(),
    qualifier: null,
    provisional: false,
    status: definition.status === 'active' ? 'unavailable' : 'candidate',
    dischargeCfs: null,
    sourceUri: null,
    provenancePath,
    error,
  };
}

/** Compatibility export: unavailable observation without a provenance path. */
export function unavailableGaugeObservation(definition: RiverGaugeDefinition, nowMs: number, error?: string): RiverGaugeObservation {
  return unavailable(definition, nowMs, error, 'none');
}

export function candidateGaugeObservation(definition: RiverGaugeDefinition): RiverGaugeObservation {
  const key = definition.usgsId ?? definition.nwsId ?? definition.id;
  return {
    gaugeId: key,
    provider: definition.provider,
    name: definition.name,
    river: definition.river,
    value: null,
    unit: null,
    observedAt: null,
    retrievedAt: null,
    qualifier: null,
    provisional: false,
    status: 'candidate',
    dischargeCfs: null,
    sourceUri: null,
    provenancePath: 'none',
  };
}

/** Reject all known no-data sentinels at the final client boundary. Genuine zero is valid. */
export function sanitizeGaugeValue(raw: unknown): number | null {
  return typeof raw === 'number' && Number.isFinite(raw) &&
    raw !== -999 && raw !== -9999 && raw !== -8888 ? raw : null;
}

export function normalizeCommunityGaugeObservation(
  definition: RiverGaugeDefinition,
  payload: Record<string, unknown>,
  nowMs: number,
  maxAgeMs: number,
  provenancePath: RiverGaugeObservation['provenancePath'],
): RiverGaugeObservation {
  const value = sanitizeGaugeValue(payload.value) ?? sanitizeGaugeValue(payload.stage_ft);
  const dischargeCfs = sanitizeGaugeValue(payload.dischargeCfs) ??
    sanitizeGaugeValue(payload.discharge_cfs);
  const observedAt =
    typeof payload.observedAt === 'string'
      ? payload.observedAt
      : typeof payload.observation_time === 'string'
        ? payload.observation_time
        : null;
  const freshnessStatus = isFresh(observedAt, nowMs, maxAgeMs) ? 'current' : 'stale';
  const provider: GaugeProvider | 'UNKNOWN' =
    payload.provider === 'NOAA' || payload.provider === 'NOAA_NWS'
      ? 'NOAA_NWS'
      : payload.provider === 'USGS'
        ? 'USGS'
        : definition.provider;
  return {
    gaugeId: definition.usgsId ?? definition.nwsId ?? definition.id,
    provider,
    name: definition.name,
    river: definition.river,
    value,
    unit: typeof payload.unit === 'string' ? payload.unit : 'ft',
    observedAt,
    retrievedAt:
      typeof payload.retrievedAt === 'string' ? payload.retrievedAt : new Date(nowMs).toISOString(),
    qualifier: typeof payload.qualifier === 'string' ? payload.qualifier : null,
    provisional: Boolean(payload.provisional ?? (payload.qualifier === 'P')),
    status:
      payload.status === 'unavailable' || (value === null && dischargeCfs === null)
        ? 'unavailable'
        : provenancePath === 'lkg' ? 'stale' : freshnessStatus,
    dischargeCfs,
    sourceUri: typeof payload.sourceUri === 'string' ? payload.sourceUri : null,
    provenancePath,
    error: typeof payload.error === 'string' ? payload.error : undefined,
  };
}

export async function fetchCommunityGauges(
  definitions: readonly RiverGaugeDefinition[] = COMMUNITY_RIVER_GAUGES,
  options: FetchCommunityGaugesOptions = {},
): Promise<RiverGaugeObservation[]> {
  const nowMs = options.nowMs ?? Date.now();
  const maxAgeMs = options.maxAgeMs ?? 30 * 60 * 1000;
  const source = options.source ?? 'auto';

  if (source !== 'web') {
    const bridge = options.nativeBridge ?? createCapacitorBridge();
    let nativeAvailable = false;
    try {
      nativeAvailable = bridge.isAvailable();
    } catch {
      nativeAvailable = false;
    }
    if (source === 'native' || (source === 'auto' && nativeAvailable)) {
      try {
        return await fetchNativeGaugeObservations(definitions, { nowMs, bridge });
      } catch (error) {
        const message = error instanceof Error ? error.message : 'Native data fabric request failed';
        if (source === 'native') {
          // Explicit native request: fail closed rather than silently swapping sources.
          return definitions.map((definition) =>
            definition.status === 'active'
              ? unavailableGaugeObservation(definition, nowMs, message)
              : candidateGaugeObservation(definition),
          );
        }
        // 'auto': fall through to the web fetch path below.
      }
    }
  }

  const activeDefinitions = definitions.filter((d) => d.status === 'active');
  const result = new Map<string, RiverGaugeObservation>();

  for (const definition of definitions.filter((item) => item.status !== 'active')) {
    result.set(
      definition.usgsId ?? definition.nwsId ?? definition.id,
      unavailable(definition, nowMs, undefined, 'none'),
    );
  }

  const community = await resilientFetchJson<{
    observations?: Array<Record<string, unknown>>;
    stations?: Array<Record<string, unknown>>;
  }>(gaugeEndpoint(), {
    timeoutMs: 5000,
    retries: 2,
    lkgKey: LKG_KEY,
  });

  const observations = Array.isArray(community.data?.observations)
    ? community.data!.observations!
    : Array.isArray(community.data?.stations)
      ? community.data!.stations!
      : [];

  if (community.ok && observations.length) {
    for (const definition of activeDefinitions) {
      const key = definition.usgsId ?? definition.nwsId ?? definition.id;
      const remote = observations.find(
        (item) =>
          item.stationId === key ||
          item.nwsId === key ||
          item.usgs_id === key ||
          item.nws_id === key ||
          item.gaugeId === key,
      );
      if (remote) {
        result.set(
          key,
          normalizeCommunityGaugeObservation(definition, remote, nowMs, maxAgeMs, 'tsm-community'),
        );
      }
    }
  }

  // No direct browser-to-provider fallback. If the TSM API is unavailable,
  // keep the observation unavailable (or explicitly stale from last-known-good).
  for (const definition of activeDefinitions) {
    const key = definition.usgsId ?? definition.nwsId ?? definition.id;
    if (!result.has(key)) {
      result.set(
        key,
        unavailable(
          definition,
          nowMs,
          community.error,
          community.source === 'lkg' ? 'lkg' : 'none',
        ),
      );
    }
  }

  if (community.source === 'lkg' && community.data) {
    for (const definition of activeDefinitions) {
      const key = definition.usgsId ?? definition.nwsId ?? definition.id;
      const existing = result.get(key);
      if (existing?.value != null) continue;
      const remote = observations.find((item) => item.stationId === key || item.nwsId === key || item.usgs_id === key);
      if (remote) {
        result.set(key, normalizeCommunityGaugeObservation(definition, remote, nowMs, maxAgeMs, 'lkg'));
      }
    }
  }

  return definitions.map(
    (definition) =>
      result.get(definition.usgsId ?? definition.nwsId ?? definition.id) ??
      unavailable(definition, nowMs),
  );
}
// NOTE (2026-10-06): the 60s polling helper startGaugePoll was removed.
// Live values are fetched only via explicit user action (Fetch live snapshot);
// no polling, no background refresh, per standing telemetry policy.
