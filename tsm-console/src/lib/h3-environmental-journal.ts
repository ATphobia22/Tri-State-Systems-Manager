import { isValidCell } from 'h3-js';
import {
  ENVIRONMENTAL_SCHEDULED_EVENT_STORE,
  parseEnvironmentalInstantNanoseconds as parseIsoInstantNanoseconds,
} from './environmental-journal-contract';

export const ENVIRONMENTAL_SAVE_VERSION = 2;
export const ENVIRONMENTAL_JOURNAL_DB = 'tsm-environmental-journal';
export const ENVIRONMENTAL_JOURNAL_STORE = 'records';
export const ENVIRONMENTAL_JOURNAL_DB_VERSION = 4;
export const ENVIRONMENTAL_SAVE_STORE = 'saves';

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
export type MigratedEnvironmentalSave = Record<string, unknown> & { schemaVersion: number };

export function migrateLegacySave(input: unknown): MigratedEnvironmentalSave {
  if (!input || typeof input !== 'object' || Array.isArray(input)) throw new TypeError('Legacy save must be an object.');
  const save = input as Record<string, unknown>;
  const version = save.schemaVersion === undefined ? 0 : save.schemaVersion;
  if (typeof version !== 'number' || !Number.isInteger(version) || version < 0 || version > ENVIRONMENTAL_SAVE_VERSION) {
    throw new TypeError('Unsupported save schema version.');
  }
  if (version === ENVIRONMENTAL_SAVE_VERSION) return { ...structuredClone(save), schemaVersion: version };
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

export function openEnvironmentalJournal(factory: IDBFactory = indexedDB, databaseName: string = ENVIRONMENTAL_JOURNAL_DB): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = factory.open(databaseName, ENVIRONMENTAL_JOURNAL_DB_VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      const store = db.objectStoreNames.contains(ENVIRONMENTAL_JOURNAL_STORE)
        ? request.transaction!.objectStore(ENVIRONMENTAL_JOURNAL_STORE)
        : db.createObjectStore(ENVIRONMENTAL_JOURNAL_STORE, { keyPath: 'recordId' });
      if (!store.indexNames.contains('cellId')) store.createIndex('cellId', 'cellId', { unique: false });
      if (!store.indexNames.contains('recordedAt')) store.createIndex('recordedAt', 'recordedAt', { unique: false });
      if (!db.objectStoreNames.contains(ENVIRONMENTAL_SCHEDULED_EVENT_STORE)) {
        const scheduled = db.createObjectStore(ENVIRONMENTAL_SCHEDULED_EVENT_STORE, { keyPath: 'eventId' });
        scheduled.createIndex('nextRunAtEpochMs', 'nextRunAtEpochMs', { unique: false });
      }
      if (!db.objectStoreNames.contains(ENVIRONMENTAL_SAVE_STORE)) {
        db.createObjectStore(ENVIRONMENTAL_SAVE_STORE, { keyPath: 'saveId' });
      }
    };
    // A blocked open request may still succeed after the older tab closes. Rejecting
    // immediately is useful to the caller, but a later success must close its connection
    // because the rejected promise can no longer transfer ownership to a consumer.
    let settled = false;
    request.onsuccess = () => {
      const db = request.result;
      db.onversionchange = () => db.close();
      if (settled) {
        db.close();
        return;
      }
      settled = true;
      resolve(db);
    };
    request.onerror = () => {
      if (settled) return;
      settled = true;
      reject(request.error ?? new Error('Unable to open environmental journal.'));
    };
    request.onblocked = () => {
      if (settled) return;
      settled = true;
      reject(new Error('Environmental journal upgrade is blocked by another open tab.'));
    };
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

export interface EnvironmentalJournalCursor {
  readonly recordedAt: string;
  readonly recordId: string;
}

export interface EnvironmentalJournalPage {
  readonly items: EnvironmentalRecord[];
  readonly hasMore: boolean;
  /** Cursor for the next, older page; null means the cell history is exhausted. */
  readonly nextCursor: EnvironmentalJournalCursor | null;
}

interface DatedJournalRecord {
  readonly record: EnvironmentalRecord;
  readonly instant: bigint;
}

function compareDatedJournalRecords(a: DatedJournalRecord, b: DatedJournalRecord): number {
  if (a.instant < b.instant) return -1;
  if (a.instant > b.instant) return 1;
  return compareCodeUnits(a.record.recordId, b.record.recordId);
}

/**
 * Read a stable, bounded-memory page of a cell's journal, newest first by
 * absolute instant with recordId as the deterministic tie-breaker.
 *
 * The existing cellId index is scanned sequentially, so CPU cost remains O(n)
 * for a cell with n records. Only limit + 1 records are retained in memory.
 * This deliberately avoids lexically ordering raw timestamps: ISO strings with
 * different UTC offsets do not sort by absolute time. A future schema migration
 * can add a normalized chronological compound index without rewriting history.
 */
export async function readCellJournalPage(
  db: IDBDatabase,
  cellId: string,
  limit = 100,
  before?: EnvironmentalJournalCursor,
): Promise<EnvironmentalJournalPage> {
  if (!isValidCell(cellId)) throw new TypeError('cellId must be a valid H3 index.');
  if (!Number.isInteger(limit) || limit < 1 || limit > 500) {
    throw new RangeError('Journal page limit must be an integer between 1 and 500.');
  }

  let beforeInstant: bigint | null = null;
  if (before !== undefined) {
    beforeInstant = parseIsoInstantNanoseconds(before.recordedAt);
    if (beforeInstant === null || typeof before.recordId !== 'string' ||
        !before.recordId.trim() || before.recordId.length > 160) {
      throw new TypeError('Journal cursor must contain a valid recordedAt instant and recordId.');
    }
  }

  const transaction = db.transaction(ENVIRONMENTAL_JOURNAL_STORE, 'readonly');
  let cursorError: unknown;
  const complete = new Promise<void>((resolve, reject) => {
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? cursorError ?? new Error('Journal read transaction failed.'));
    transaction.onabort = () => reject(cursorError ?? transaction.error ?? new Error('Journal read transaction aborted.'));
  });
  const request = transaction.objectStore(ENVIRONMENTAL_JOURNAL_STORE)
    .index('cellId').openCursor(IDBKeyRange.only(cellId));
  const retained: DatedJournalRecord[] = [];
  let eligibleCount = 0;

  request.onerror = () => {
    cursorError = request.error ?? new Error('Journal cell cursor failed.');
    transaction.abort();
  };
  request.onsuccess = () => {
    const cursor = request.result;
    if (!cursor) return;
    try {
      const record = cursor.value as EnvironmentalRecord;
      const instant = parseIsoInstantNanoseconds(record.recordedAt);
      if (instant === null) {
        throw new TypeError('Journal record ' + record.recordId + ' has an invalid recordedAt timestamp.');
      }
      const candidate: DatedJournalRecord = { record, instant };
      if (beforeInstant !== null) {
        const cursorComparison = instant < beforeInstant ? -1 :
          instant > beforeInstant ? 1 :
          compareCodeUnits(record.recordId, before!.recordId);
        if (cursorComparison >= 0) {
          cursor.continue();
          return;
        }
      }

      eligibleCount += 1;
      let low = 0;
      let high = retained.length;
      while (low < high) {
        const middle = Math.floor((low + high) / 2);
        if (compareDatedJournalRecords(retained[middle], candidate) <= 0) low = middle + 1;
        else high = middle;
      }
      retained.splice(low, 0, candidate);
      if (retained.length > limit + 1) retained.shift();
      cursor.continue();
    } catch (error) {
      cursorError = error;
      transaction.abort();
    }
  };

  await complete;
  const hasMore = eligibleCount > limit;
  // Public pages are newest-first; the cursor always points at the oldest
  // returned record so the next page contains strictly older history.
  const items = retained.slice(-limit).map(({ record }) => record).reverse();
  const oldest = items[items.length - 1];
  return {
    items,
    hasMore,
    nextCursor: hasMore && oldest
      ? { recordedAt: oldest.recordedAt, recordId: oldest.recordId }
      : null,
  };
}

/** Compatibility helper returning only the newest bounded page. */
export async function readCellJournal(
  db: IDBDatabase,
  cellId: string,
  limit = 100,
): Promise<EnvironmentalRecord[]> {
  return (await readCellJournalPage(db, cellId, limit)).items;
}


export interface EnvironmentalSaveEnvelope {
  readonly saveId: string;
  readonly schemaVersion: number;
  readonly migratedAt: string;
  readonly payload: Record<string, unknown>;
}

function validateSaveId(saveId: string): void {
  if (typeof saveId !== 'string' || !saveId.trim() || saveId.length > 160) {
    throw new TypeError('saveId must be a non-empty string of at most 160 characters.');
  }
}

function transactionCompletion(transaction: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error('Environmental save transaction failed.'));
    transaction.onabort = () => reject(transaction.error ?? new Error('Environmental save transaction aborted.'));
  });
}

/**
 * Read a persisted save, or import and migrate a legacy payload exactly once.
 * Existing saves are never replaced by an import. Schema upgrades are committed
 * in the same IndexedDB transaction as the read to avoid a read/write race.
 */
export async function loadOrMigrateEnvironmentalSave(
  db: IDBDatabase,
  saveId: string,
  legacyPayload?: unknown,
): Promise<Record<string, unknown> | null> {
  validateSaveId(saveId);
  const transaction = db.transaction(ENVIRONMENTAL_SAVE_STORE, 'readwrite');
  const complete = transactionCompletion(transaction);
  const store = transaction.objectStore(ENVIRONMENTAL_SAVE_STORE);
  const request = store.get(saveId);
  let payload: Record<string, unknown> | null = null;

  request.onsuccess = () => {
    const existing = request.result as EnvironmentalSaveEnvelope | undefined;
    if (existing) {
      if (!existing.payload || typeof existing.payload !== 'object' || Array.isArray(existing.payload)) {
        transaction.abort();
        return;
      }
      const migrated = migrateLegacySave(existing.payload);
      payload = migrated;
      const storedPayloadVersion = existing.payload.schemaVersion;
      // The envelope and payload are separate compatibility contracts. Repair
      // either side when a legacy or interrupted import claims a newer envelope
      // version than the payload actually contains; otherwise the migration is
      // returned to the caller but never durably committed.
      if (migrated.schemaVersion !== existing.schemaVersion ||
          migrated.schemaVersion !== storedPayloadVersion) {
        store.put({
          saveId,
          schemaVersion: migrated.schemaVersion,
          migratedAt: new Date().toISOString(),
          payload: migrated,
        } satisfies EnvironmentalSaveEnvelope);
      }
      return;
    }
    if (legacyPayload === undefined) return;
    const migrated = migrateLegacySave(legacyPayload);
    payload = migrated;
    store.add({
      saveId,
      schemaVersion: migrated.schemaVersion,
      migratedAt: new Date().toISOString(),
      payload: migrated,
    } satisfies EnvironmentalSaveEnvelope);
  };

  await complete;
  return payload === null ? null : structuredClone(payload);
}

/** Read the persisted save envelope without changing its contents. */
export async function readEnvironmentalSave(
  db: IDBDatabase,
  saveId: string,
): Promise<Record<string, unknown> | null> {
  validateSaveId(saveId);
  const transaction = db.transaction(ENVIRONMENTAL_SAVE_STORE, 'readonly');
  const request = transaction.objectStore(ENVIRONMENTAL_SAVE_STORE).get(saveId);
  const envelope = await requestResult(request) as EnvironmentalSaveEnvelope | undefined;
  if (!envelope) return null;
  if (!envelope.payload || typeof envelope.payload !== 'object' || Array.isArray(envelope.payload)) {
    throw new TypeError('Persisted environmental save payload is invalid.');
  }
  return structuredClone(envelope.payload);
}
