import { toH3Cell } from './h3-spatial-fabric';
import type { EnvironmentalRecord } from './h3-environmental-journal';
import { parseEnvironmentalInstantNanoseconds } from './environmental-journal-contract';

export interface UserReportedCellEntryInput {
  readonly latitude: number;
  readonly longitude: number;
  readonly resolution: number;
  readonly kind: EnvironmentalRecord['kind'];
  readonly note: string;
}

export interface UserReportedCellEntryOptions {
  readonly recordedAt?: string;
  readonly recordId?: string;
  readonly cryptoProvider?: Pick<Crypto, 'randomUUID' | 'subtle'>;
}

function toHex(bytes: Uint8Array): string {
  return Array.from(bytes, (value) => value.toString(16).padStart(2, '0')).join('');
}

/**
 * Build a local user-reported journal entry.
 *
 * The SHA-256 digest covers the canonical entry payload. The URN identifies
 * this local user-entry source; it is not an external agency receipt.
 */
export async function createUserReportedCellRecord(
  input: UserReportedCellEntryInput,
  options: UserReportedCellEntryOptions = {},
): Promise<EnvironmentalRecord> {
  if (!input || typeof input !== 'object') throw new TypeError('Entry input must be an object.');
  if (!Number.isFinite(input.latitude) || !Number.isFinite(input.longitude)) {
    throw new TypeError('Latitude and longitude must be finite numbers.');
  }
  if (!Number.isInteger(input.resolution) || input.resolution < 0 || input.resolution > 15) {
    throw new TypeError('H3 resolution must be an integer between 0 and 15.');
  }
  if (!['weather', 'season', 'visitation', 'environment'].includes(input.kind)) {
    throw new TypeError('Unsupported environmental journal kind.');
  }
  if (typeof input.note !== 'string' || !input.note.trim() || input.note.trim().length > 2000) {
    throw new TypeError('A note of 1–2000 characters is required.');
  }

  const cellId = toH3Cell(input.latitude, input.longitude, input.resolution);
  const cryptoProvider = options.cryptoProvider ?? globalThis.crypto;
  if (!cryptoProvider || typeof cryptoProvider.randomUUID !== 'function' ||
      !cryptoProvider.subtle || typeof cryptoProvider.subtle.digest !== 'function') {
    throw new Error('Secure random IDs and Web Crypto SHA-256 are required for local provenance.');
  }

  const recordId = options.recordId ?? cryptoProvider.randomUUID();
  if (typeof recordId !== 'string' || !recordId.trim() || recordId.length > 160) {
    throw new TypeError('recordId must be a non-empty string of at most 160 characters.');
  }
  const recordedAt = options.recordedAt ?? new Date().toISOString();
  if (parseEnvironmentalInstantNanoseconds(recordedAt) === null) {
    throw new TypeError('recordedAt must be a timezone-qualified ISO-8601 timestamp.');
  }

  const sourceUri = 'urn:tsm:user-reported:' + input.kind + ':' + recordId;
  const values = {
    note: input.note.trim(),
    reportingMode: 'user-reported',
    locationMethod: 'user-entered-coordinates',
    latitude: input.latitude,
    longitude: input.longitude,
    h3Resolution: input.resolution,
    verificationStatus: 'not-independently-verified',
  } as const;
  const unsignedRecord = {
    recordId,
    cellId,
    recordedAt,
    kind: input.kind,
    evidenceClass: 'observed' as const,
    sourceUri,
    values,
  };
  const canonicalBytes = new TextEncoder().encode(JSON.stringify(unsignedRecord));
  const digest = await cryptoProvider.subtle.digest('SHA-256', canonicalBytes);
  const sourceSha256 = toHex(new Uint8Array(digest));

  return { ...unsignedRecord, sourceSha256 };
}
