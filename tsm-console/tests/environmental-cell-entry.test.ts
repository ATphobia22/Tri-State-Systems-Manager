import { describe, expect, it } from 'vitest';
import { toH3Cell } from '../src/lib/h3-spatial-fabric';
import { createUserReportedCellRecord } from '../src/lib/environmental-cell-entry';

describe('user-reported H3 environmental cell entries', () => {
  it('creates a persistent H3 identity and hashes the canonical local entry payload', async () => {
    const record = await createUserReportedCellRecord({
      latitude: 38.15,
      longitude: -87.89,
      resolution: 9,
      kind: 'visitation',
      note: 'Visited the river access point; no water-level measurement was taken.',
    }, {
      recordId: 'visit-regression-001',
      recordedAt: '2026-11-28T18:00:00Z',
    });

    expect(record.cellId).toBe(toH3Cell(38.15, -87.89, 9));
    expect(record.kind).toBe('visitation');
    expect(record.evidenceClass).toBe('observed');
    expect(record.sourceUri).toBe('urn:tsm:user-reported:visitation:visit-regression-001');
    expect(record.values.reportingMode).toBe('user-reported');
    expect(record.values.verificationStatus).toBe('not-independently-verified');
    expect(record.sourceSha256).toMatch(/^[a-f0-9]{64}$/);

    const { sourceSha256, ...canonicalPayload } = record;
    const digest = await globalThis.crypto.subtle.digest(
      'SHA-256',
      new TextEncoder().encode(JSON.stringify(canonicalPayload)),
    );
    const expected = Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, '0')).join('');
    expect(sourceSha256).toBe(expected);
  });

  it('rejects invalid coordinates, resolution, kind, note and timestamps', async () => {
    const base = {
      latitude: 38.15,
      longitude: -87.89,
      resolution: 9,
      kind: 'weather' as const,
      note: 'Cloudy conditions reported by the user.',
    };
    await expect(createUserReportedCellRecord({ ...base, latitude: 91 }, { recordId: 'bad-lat' })).rejects.toThrow(/latitude|Latitude/i);
    await expect(createUserReportedCellRecord({ ...base, longitude: 181 }, { recordId: 'bad-lon' })).rejects.toThrow(/longitude|Longitude/i);
    await expect(createUserReportedCellRecord({ ...base, resolution: 16 }, { recordId: 'bad-resolution' })).rejects.toThrow(/resolution/i);
    await expect(createUserReportedCellRecord({ ...base, kind: 'wildlife' as never }, { recordId: 'bad-kind' })).rejects.toThrow(/kind/i);
    await expect(createUserReportedCellRecord({ ...base, note: '  ' }, { recordId: 'empty-note' })).rejects.toThrow(/note/i);
    await expect(createUserReportedCellRecord(base, { recordId: 'bad-time', recordedAt: '2026-11-28T12:00:00' })).rejects.toThrow(/ISO-8601/i);
  });
});
