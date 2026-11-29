import type { EnvironmentalRecord } from './h3-environmental-journal';
import { validateEnvironmentalRecord } from './h3-environmental-journal';

export interface NormalizedEnvironmentalSourceRecord {
  readonly sourceId: string;
  readonly sourceUri: string;
  readonly observedAt?: string;
  readonly startTime?: string;
  readonly endTime?: string;
  readonly retrievedAt?: string;
  readonly unit?: string;
  readonly verticalDatum?: string;
  readonly value?: number | string | null;
  readonly temperatureC?: number | null;
  readonly pressurePa?: number | null;
  readonly provenance?: Readonly<Record<string, unknown>>;
}

export interface EnvironmentalSourceBridgeInput {
  readonly recordId: string;
  readonly cellId: string;
  readonly kind: EnvironmentalRecord['kind'];
  readonly source: NormalizedEnvironmentalSourceRecord;
  readonly values: Readonly<Record<string, string | number | boolean | null>>;
  readonly cryptoProvider?: Pick<Crypto, 'subtle'>;
}

/**
 * Canonicalize JSON-compatible data only. Reject runtime objects that JSON
 * would silently erase (Date, Map, Set, typed arrays), sparse arrays, accessors,
 * symbols and non-enumerable properties so distinct inputs cannot share a digest
 * merely because their non-JSON state was omitted.
 */
function canonicalJson(value: unknown): string {
  if (value === null || typeof value === 'string' || typeof value === 'boolean') {
    return JSON.stringify(value) ?? 'null';
  }
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) throw new TypeError('Source record contains a non-finite number.');
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    const ownKeys = Reflect.ownKeys(value);
    if (ownKeys.some((key) => typeof key !== 'string')) {
      throw new TypeError('Source record arrays cannot contain symbol properties.');
    }
    const stringKeys = ownKeys as string[];
    if (stringKeys.some((key) => key !== 'length' &&
        (!/^(0|[1-9]\\d*)$/.test(key) || Number(key) >= value.length))) {
      throw new TypeError('Source record arrays cannot contain extra properties.');
    }
    const parts: string[] = [];
    for (let index = 0; index < value.length; index += 1) {
      const descriptor = Object.getOwnPropertyDescriptor(value, String(index));
      if (!descriptor || !descriptor.enumerable || !('value' in descriptor)) {
        throw new TypeError('Source record arrays must be dense and contain data properties only.');
      }
      parts.push(canonicalJson(descriptor.value));
    }
    return '[' + parts.join(',') + ']';
  }
  if (!value || typeof value !== 'object') {
    throw new TypeError('Source record must contain JSON-compatible values.');
  }

  const prototype = Object.getPrototypeOf(value);
  if (prototype !== Object.prototype && prototype !== null) {
    throw new TypeError('Source record objects must be plain JSON objects.');
  }
  const ownKeys = Reflect.ownKeys(value);
  if (ownKeys.some((key) => typeof key !== 'string')) {
    throw new TypeError('Source record objects cannot contain symbol properties.');
  }
  const entries = (ownKeys as string[]).map((key) => {
    const descriptor = Object.getOwnPropertyDescriptor(value, key);
    if (!descriptor || !descriptor.enumerable || !('value' in descriptor)) {
      throw new TypeError('Source record objects must use enumerable data properties.');
    }
    return { key, value: descriptor.value };
  });
  entries.sort((a, b) => a.key < b.key ? -1 : a.key > b.key ? 1 : 0);
  return '{' + entries.map(({ key, value: entryValue }) =>
    JSON.stringify(key) + ':' + canonicalJson(entryValue)).join(',') + '}';
}

function toHex(bytes: Uint8Array): string {
  return Array.from(bytes, (value) => value.toString(16).padStart(2, '0')).join('');
}

/**
 * Convert an already acquired and normalized NOAA/NWS or USGS observation into
 * a source-linked H3 journal record. The digest is explicitly over the
 * canonical normalized record, not the upstream HTTP response bytes.
 */
export async function createEnvironmentalRecordFromOfficialSource(
  input: EnvironmentalSourceBridgeInput,
): Promise<EnvironmentalRecord> {
  if (!input || typeof input !== 'object' || !input.source || typeof input.source !== 'object') {
    throw new TypeError('An acquired normalized source record is required.');
  }
  const sourceUri = input.source.sourceUri;
  let parsed: URL;
  try { parsed = new URL(sourceUri); } catch { throw new TypeError('Source URI must be an absolute HTTPS URL.'); }
  const allowed = parsed.protocol === 'https:' && (
    parsed.hostname === 'api.weather.gov' ||
    parsed.hostname === 'api.waterdata.usgs.gov'
  );
  if (!allowed) throw new TypeError('Only official NOAA/NWS and USGS source endpoints may enter this adapter.');
  if (typeof input.source.sourceId !== 'string' || !input.source.sourceId.trim()) {
    throw new TypeError('Normalized source record requires sourceId.');
  }
  const observedAt = input.source.observedAt || input.source.startTime;
  if (typeof observedAt !== 'string' || !Number.isFinite(Date.parse(observedAt))) {
    throw new TypeError('Official source record requires a valid observation or forecast-valid timestamp.');
  }
  const cryptoProvider = input.cryptoProvider ?? globalThis.crypto;
  if (!cryptoProvider?.subtle || typeof cryptoProvider.subtle.digest !== 'function') {
    throw new Error('Web Crypto SHA-256 is required to preserve source-record provenance.');
  }

  const canonicalSource = canonicalJson(input.source);
  const digest = await cryptoProvider.subtle.digest('SHA-256', new TextEncoder().encode(canonicalSource));
  const provider = String(input.source.provenance?.provider || (
    parsed.hostname === 'api.weather.gov' ? 'NOAA National Weather Service' : 'USGS Water Data API'
  ));
  const record: EnvironmentalRecord = {
    recordId: input.recordId,
    cellId: input.cellId,
    recordedAt: observedAt,
    kind: input.kind,
    evidenceClass: 'observed',
    sourceUri,
    sourceSha256: toHex(new Uint8Array(digest)),
    values: {
      ...input.values,
      sourceProvider: provider,
      sourceRecordId: input.source.sourceId,
      sourceObservedAt: observedAt,
      sourceRetrievedAt: input.source.retrievedAt || null,
      sourceUnit: input.source.unit || null,
      sourceVerticalDatum: input.source.verticalDatum || 'not-applicable',
      sourceDigestScope: 'canonical-normalized-source-record-not-raw-response-bytes',
    },
  };
  validateEnvironmentalRecord(record);
  return Object.freeze(record);
}
