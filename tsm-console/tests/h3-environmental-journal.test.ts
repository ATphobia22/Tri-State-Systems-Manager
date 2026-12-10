import { describe, expect, it } from 'vitest';
import { toH3Cell } from '../src/lib/h3-spatial-fabric';
import { dueEnvironmentalEvents, migrateLegacySave, openEnvironmentalJournal, sortJournalRecords, validateEnvironmentalRecord } from '../src/lib/h3-environmental-journal';

describe('H3 persistent environmental journal contracts', () => {
  it('closes a late IndexedDB connection after a blocked open has already rejected', async () => {
    let closed = false;
    const db = {
      onversionchange: null,
      close() { closed = true; },
    } as unknown as IDBDatabase;
    const request = {
      result: db,
      onblocked: null,
      onsuccess: null,
      onerror: null,
      onupgradeneeded: null,
    } as unknown as IDBOpenDBRequest;
    const factory = { open: () => request } as unknown as IDBFactory;

    const opening = openEnvironmentalJournal(factory, 'tsm-blocked-open-regression');
    (request.onblocked as (() => void) | null)?.();
    await expect(opening).rejects.toThrow(/blocked/);

    (request.onsuccess as (() => void) | null)?.();
    expect(closed).toBe(true);
  });


  const cellId = toH3Cell(38.130891, -87.941415, 9);
  it('requires provenance for observed environmental values', () => {
    const record = { recordId: 'obs-1', cellId, recordedAt: '2026-11-28T12:00:00Z', kind: 'weather', evidenceClass: 'observed', values: { temperatureC: 12 } } as const;
    expect(() => validateEnvironmentalRecord(record)).toThrow(/provenance/);
    expect(() => validateEnvironmentalRecord({ ...record, sourceUri: 'https://agency.example/data', sourceSha256: 'a'.repeat(64) })).not.toThrow();
  });
  it('rejects invalid H3 IDs and non-finite values', () => {
    expect(() => validateEnvironmentalRecord({ recordId: 'x', cellId: 'not-h3', recordedAt: '2026-01-01', kind: 'weather', evidenceClass: 'simulated', values: {} })).toThrow(/H3/);
    expect(() => validateEnvironmentalRecord({ recordId: 'x', cellId, recordedAt: '2026-01-01T00:00:00Z', kind: 'weather', evidenceClass: 'simulated', values: { stage: NaN } })).toThrow(/invalid/);
  });
  it('requires an explicit timezone and rejects normalized or locale-dependent dates', () => {
    const base = { recordId: 'time-1', cellId, kind: 'weather', evidenceClass: 'simulated', values: {} } as const;
    for (const recordedAt of [
      '2026-11-28T12:00:00',
      '11/28/2026 12:00:00',
      '2026-02-30T12:00:00Z',
      '2026-11-28T24:00:00Z',
      '2026-11-28T12:00:00+25:00',
      '2026-11-28T12:00:00Z\n',
    ]) {
      expect(() => validateEnvironmentalRecord({ ...base, recordedAt })).toThrow(/ISO-8601/);
    }
    expect(() => validateEnvironmentalRecord({ ...base, recordedAt: '2026-11-28T12:00:00.123456789-06:00' })).not.toThrow();
  });
  it('preserves RFC 3339 -00:00 as a known UTC instant with an unknown local offset', () => {
    const record = { recordId: 'unknown-local-offset', cellId, recordedAt: '2026-11-28T12:00:00-00:00', kind: 'weather', evidenceClass: 'observed', sourceUri: 'https://agency.example/data', sourceSha256: 'a'.repeat(64), values: {} } as const;
    expect(() => validateEnvironmentalRecord(record)).not.toThrow();
    expect(dueEnvironmentalEvents([{ eventId: 'known-utc', dueAt: '2026-11-28T12:00:00-00:00' }], '2026-11-28T12:00:00Z').map(event => event.eventId)).toEqual(['known-utc']);
  });
  it('rejects malformed runtime record IDs and source URIs', () => {
    const record = { recordId: 'valid-id', cellId, recordedAt: '2026-11-28T12:00:00Z', kind: 'weather', evidenceClass: 'observed', sourceUri: 'https://agency.example/data', sourceSha256: 'a'.repeat(64), values: {} } as const;
    expect(() => validateEnvironmentalRecord({ ...record, recordId: 42 as unknown as string })).toThrow(/recordId/);
    expect(() => validateEnvironmentalRecord({ ...record, sourceUri: 42 as unknown as string })).toThrow(/source URI/);
  });
  it('migrates legacy cell history without inventing a spatial identity', () => {
    const migrated = migrateLegacySave({ visited: true, cellHistory: [{ legacyId: 'old-4', season: 'winter' }] });
    expect(migrated.schemaVersion).toBe(2);
    expect(migrated.cellHistory).toEqual([{ legacyId: 'old-4', season: 'winter', h3Cell: null, spatialStatus: 'requires-source-remap' }]);
    expect(migrateLegacySave(migrated)).toEqual(migrated);
  });
  it('preserves opaque legacy cellHistory payloads instead of replacing them with an empty list', () => {
    for (const legacyCellHistory of ['legacy-history-v1', { imported: true, rows: [1, 2, 3] }]) {
      const migrated = migrateLegacySave({ schemaVersion: 1, cellHistory: legacyCellHistory, unrelated: 'kept' });
      expect(migrated.cellHistory).toEqual(legacyCellHistory);
      expect(migrated.unrelated).toBe('kept');
      expect(migrated.migration).toEqual({ from: 1, to: 2, preservesLegacyPayload: true });
    }
  });
  it('sorts journal timestamps by absolute instant across timezone offsets', () => {
    const records = [
      { recordId: 'later', recordedAt: '2026-01-01T02:00:00+02:00' },
      { recordId: 'earlier', recordedAt: '2025-12-31T22:30:00Z' },
      { recordId: 'same-instant-b', recordedAt: '2026-01-01T00:00:00+01:00' },
      { recordId: 'same-instant-a', recordedAt: '2025-12-31T23:00:00Z' },
    ];
    expect(sortJournalRecords(records).map((r) => r.recordId)).toEqual(['earlier', 'same-instant-a', 'same-instant-b', 'later']);
    expect(records[0].recordId).toBe('later'); // input remains immutable
  });
  it('preserves sub-millisecond chronology when sorting journal records', () => {
    const records = [
      { recordId: 'a-later', recordedAt: '2026-01-01T00:00:00.0000009Z' },
      { recordId: 'z-earlier', recordedAt: '2026-01-01T00:00:00.0000001Z' },
    ];
    expect(sortJournalRecords(records).map((r) => r.recordId)).toEqual(['z-earlier', 'a-later']);
  });
  it('orders due events deterministically and leaves future events queued', () => {
    const events = [{ eventId: 'b', dueAt: '2026-01-01T00:00:00Z' }, { eventId: 'a', dueAt: '2026-01-01T00:00:00Z' }, { eventId: 'later', dueAt: '2027-01-01T00:00:00Z' }];
    expect(dueEnvironmentalEvents(events, '2026-06-01T00:00:00Z').map(e => e.eventId)).toEqual(['a', 'b']);
    expect(() => dueEnvironmentalEvents([{ eventId: 'bad', dueAt: '2026-01-01' }], '2026-06-01T00:00:00Z')).toThrow(/invalid dueAt/);
  });
});
