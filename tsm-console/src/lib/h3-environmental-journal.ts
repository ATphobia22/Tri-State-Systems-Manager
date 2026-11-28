import { isValidCell } from 'h3-js';

export const ENVIRONMENTAL_SAVE_VERSION = 2;
export const ENVIRONMENTAL_JOURNAL_DB = 'tsm-environmental-journal';
export const ENVIRONMENTAL_JOURNAL_STORE = 'records';

export type EvidenceClass = 'observed' | 'derived' | 'simulated';
export interface EnvironmentalRecord {
  readonly recordId: string;
  readonly cellId: string;
  readonly recordedAt: string;
  readonly kind: 'weather' | 'season' | 'visitation' | 'environment';
  readonly evidenceClass: EvidenceClass;
  readonly sourceUri?: string;
  readonly sourceSha256?: string;
  readonly values: Readonly<Record<string, string | number | boolean | null>>;
}

const ISO_INSTANT = /^(\d{4})-(\d{2})-(\d{2})[Tt](\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?([Zz]|([+-])(\d{2}):(\d{2}))$/;

/**
 * Parse a timezone-qualified ISO-8601 instant without Date.parse's permissive
 * locale parsing or millisecond-only precision. Invalid calendar dates,
 * missing offsets and invalid offset fields fail closed.
 */
function parseIsoInstantNanoseconds(value: string): bigint | null {
  if (typeof value !== 'string') return null;
  const match = ISO_INSTANT.exec(value);
  if (!match || match[0] !== value) return null;

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const hour = Number(match[4]);
  const minute = Number(match[5]);
  const second = Number(match[6]);
  const fraction = (match[7] ?? '').padEnd(9, '0');
  const offsetSign = match[9] === '-' ? -1 : 1;
  const offsetHour = Number(match[10] ?? '0');
  const offsetMinute = Number(match[11] ?? '0');

  if (month < 1 || month > 12 || hour > 23 || minute > 59 || second > 59 ||
      offsetHour > 23 || offsetMinute > 59) return null;

  const date = new Date(0);
  date.setUTCFullYear(year, month - 1, day);
  date.setUTCHours(hour, minute, second, 0);
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 ||
      date.getUTCDate() !== day || date.getUTCHours() !== hour ||
      date.getUTCMinutes() !== minute || date.getUTCSeconds() !== second) return null;

  const fractionalNanoseconds = BigInt(fraction || '0');
  date.setUTCMilliseconds(Number(fractionalNanoseconds / 1_000_000n));
  const localInstant = BigInt(date.getTime()) * 1_000_000n +
    (fractionalNanoseconds % 1_000_000n);
  const offsetNanoseconds = BigInt(offsetSign * (offsetHour * 60 + offsetMinute)) *
    60_000_000_000n;
  return localInstant - offsetNanoseconds;
}

function compareCodeUnits(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0;
}

export function validateEnvironmentalRecord(record: EnvironmentalRecord): void {
  if (!record || typeof record !== 'object') throw new TypeError('Record must be an object.');
  if (typeof record.cellId !== 'string' || !isValidCell(record.cellId)) {
    throw new TypeError('cellId must be a valid persistent H3 index.');
  }
  if (typeof record.recordId !== 'string' || !record.recordId.trim() || record.recordId.length > 160) {
    throw new TypeError('recordId must be a non-empty string of at most 160 characters.');
  }
  if (parseIsoInstantNanoseconds(record.recordedAt) === null) {
    throw new TypeError('recordedAt must be a timezone-qualified ISO-8601 timestamp.');
  }
  if (!['weather', 'season', 'visitation', 'environment'].includes(record.kind)) throw new TypeError('Unsupported journal kind.');
  if (!['observed', 'derived', 'simulated'].includes(record.evidenceClass)) throw new TypeError('Evidence class is required.');
  if (record.evidenceClass === 'observed' &&
      (typeof record.sourceUri !== 'string' || !record.sourceUri.trim() ||
       !/^[a-f0-9]{64}$/i.test(record.sourceSha256 ?? ''))) {
    throw new TypeError('Observed records require a non-empty source URI and SHA-256 provenance.');
  }
  if (!record.values || typeof record.values !== 'object' || Array.isArray(record.values)) throw new TypeError('values must be a key-value object.');
  for (const [key, value] of Object.entries(record.values)) {
    if (!key || key.length > 128 || (typeof value === 'number' && !Number.isFinite(value))) {
      throw new TypeError('Journal value key or number is invalid.');
    }
    if (value !== null && !['string', 'number', 'boolean'].includes(typeof value)) throw new TypeError('Journal values must be scalar and serializable.');
  }
}

/** Versioned, loss-preserving migration. Unlocated legacy records are not assigned fabricated H3 cells. */
export function migrateLegacySave(input: unknown): Record<string, unknown> {
  if (!input || typeof input !== 'object' || Array.isArray(input)) throw new TypeError('Legacy save must be an object.');
  const save = input as Record<string, unknown>;
  const version = save.schemaVersion === undefined ? 0 : save.schemaVersion;
  if (typeof version !== 'number' || !Number.isInteger(version) || version < 0 || version > ENVIRONMENTAL_SAVE_VERSION) {
    throw new TypeError('Unsupported save schema version.');
  }
  if (version === ENVIRONMENTAL_SAVE_VERSION) return structuredClone(save);
  // Only transform the legacy history when its container is the expected array.
  // Opaque/non-array payloads may belong to an older producer; preserve them byte-for-value
  // rather than silently replacing them with [] and falsely claiming a lossless migration.
  const hasArrayHistory = Array.isArray(save.cellHistory);
  const migratedHistory = hasArrayHistory ? (save.cellHistory as unknown[]).map((item: unknown) => {
    const entry: Record<string, unknown> = item && typeof item === 'object' ? item as Record<string, unknown> : { legacyValue: item };
    const h3Cell = typeof entry.cellId === 'string' && isValidCell(entry.cellId) ? entry.cellId : null;
    return { ...entry, h3Cell, spatialStatus: h3Cell ? 'identified' : 'requires-source-remap' };
  }) : undefined;
  return {
    ...structuredClone(save),
    schemaVersion: ENVIRONMENTAL_SAVE_VERSION,
    ...(hasArrayHistory ? { cellHistory: migratedHistory } : {}),
    migration: { from: version, to: ENVIRONMENTAL_SAVE_VERSION, preservesLegacyPayload: true },
  };
}

export function dueEnvironmentalEvents<T extends { eventId: string; dueAt: string }>(events: readonly T[], now: string): T[] {
  const instant = parseIsoInstantNanoseconds(now);
  if (instant === null) throw new TypeError('Scheduler clock must be a timezone-qualified ISO-8601 timestamp.');
  const scheduled = events.map((event) => {
    const dueAt = parseIsoInstantNanoseconds(event.dueAt);
    if (dueAt === null) throw new TypeError('Event ' + event.eventId + ' has an invalid dueAt timestamp.');
    return { event, dueAt };
  });
  return scheduled.filter(({ dueAt }) => dueAt <= instant)
    .sort((a, b) => a.dueAt < b.dueAt ? -1 : a.dueAt > b.dueAt ? 1 : compareCodeUnits(a.event.eventId, b.event.eventId))
    .map(({ event }) => event);
}

function requestResult<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error('IndexedDB request failed.'));
  });
}

export function openEnvironmentalJournal(factory: IDBFactory = indexedDB): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = factory.open(ENVIRONMENTAL_JOURNAL_DB, ENVIRONMENTAL_SAVE_VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      const store = db.objectStoreNames.contains(ENVIRONMENTAL_JOURNAL_STORE)
        ? request.transaction!.objectStore(ENVIRONMENTAL_JOURNAL_STORE)
        : db.createObjectStore(ENVIRONMENTAL_JOURNAL_STORE, { keyPath: 'recordId' });
      if (!store.indexNames.contains('cellId')) store.createIndex('cellId', 'cellId', { unique: false });
      if (!store.indexNames.contains('recordedAt')) store.createIndex('recordedAt', 'recordedAt', { unique: false });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error('Unable to open environmental journal.'));
    request.onblocked = () => reject(new Error('Environmental journal upgrade is blocked by another open tab.'));
  });
}

/** Append-only storage: duplicate record IDs fail rather than overwrite source history. */
export async function appendEnvironmentalRecord(db: IDBDatabase, record: EnvironmentalRecord): Promise<void> {
  validateEnvironmentalRecord(record);
  const transaction = db.transaction(ENVIRONMENTAL_JOURNAL_STORE, 'readwrite');
  const complete = new Promise<void>((resolve, reject) => {
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error('Journal transaction failed.'));
    transaction.onabort = () => reject(transaction.error ?? new Error('Journal transaction aborted.'));
  });
  transaction.objectStore(ENVIRONMENTAL_JOURNAL_STORE).add(structuredClone(record));
  await complete;
}

export function sortJournalRecords<T extends { recordedAt: string; recordId: string }>(records: readonly T[]): T[] {
  const dated = records.map((record) => {
    const instant = parseIsoInstantNanoseconds(record.recordedAt);
    if (instant === null) throw new TypeError('Journal record ' + record.recordId + ' has an invalid recordedAt timestamp.');
    return { record, instant };
  });
  return dated.sort((a, b) => a.instant < b.instant ? -1 : a.instant > b.instant ? 1 : compareCodeUnits(a.record.recordId, b.record.recordId))
    .map(({ record }) => record);
}

export async function readCellJournal(db: IDBDatabase, cellId: string): Promise<EnvironmentalRecord[]> {
  if (!isValidCell(cellId)) throw new TypeError('cellId must be a valid H3 index.');
  const transaction = db.transaction(ENVIRONMENTAL_JOURNAL_STORE, 'readonly');
  const records = await requestResult(transaction.objectStore(ENVIRONMENTAL_JOURNAL_STORE).index('cellId').getAll(cellId));
  return sortJournalRecords(records);
}
