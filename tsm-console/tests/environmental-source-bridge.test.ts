import { describe, expect, it } from 'vitest';
import { toH3Cell } from '../src/lib/h3-spatial-fabric';
import { createEnvironmentalRecordFromOfficialSource } from '../src/lib/environmental-source-bridge';

const cellId = toH3Cell(37.95, -87.9, 9);

describe('official environmental source bridge', () => {
  it('preserves USGS station, parameter, unit, timestamp and vertical datum provenance', async () => {
    const record = await createEnvironmentalRecordFromOfficialSource({
      recordId: 'usgs-03378500-00065-20261128T120000Z',
      cellId,
      kind: 'environment',
      source: {
        evidenceClass: 'observed',
        sourceId: 'USGS-NWIS-03378500-00065',
        sourceUri: 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/latest-continuous/items?monitoring_location_id=USGS-03378500',
        observedAt: '2026-11-28T12:00:00Z',
        retrievedAt: '2026-11-28T12:01:00Z',
        unit: 'ft',
        verticalDatum: 'GAGE_DATUM',
        value: 8.23,
        provenance: { provider: 'USGS Water Data API V1', stationId: '03378500', parameterCode: '00065' },
      },
      values: { stage: 8.23 },
    });
    expect(record.evidenceClass).toBe('observed');
    expect(record.values.sourceRecordId).toBe('USGS-NWIS-03378500-00065');
    expect(record.values.sourceUnit).toBe('ft');
    expect(record.values.sourceVerticalDatum).toBe('GAGE_DATUM');
    expect(record.values.sourceDigestScope).toContain('not-raw-response-bytes');
    expect(record.sourceSha256).toMatch(/^[a-f0-9]{64}$/);
  });

  it('accepts official NWS records while retaining forecast-valid time', async () => {
    const record = await createEnvironmentalRecordFromOfficialSource({
      recordId: 'nws-pah-hourly-1',
      cellId,
      kind: 'weather',
      source: {
        evidenceClass: 'derived',
        sourceId: 'NWS-WEATHER-FORECAST-HOURLY',
        sourceUri: 'https://api.weather.gov/gridpoints/PAH/1,2/forecast/hourly',
        startTime: '2026-11-28T13:00:00-06:00',
        endTime: '2026-11-28T14:00:00-06:00',
        retrievedAt: '2026-11-28T12:00:00Z',
        provenance: { provider: 'NOAA National Weather Service' },
      },
      values: { temperatureF: 52, precipitationProbabilityPercent: 20 },
    });
    expect(record.evidenceClass).toBe('derived');
    expect(record.recordedAt).toBe('2026-11-28T13:00:00-06:00');
    expect(record.values.sourceProvider).toBe('NOAA National Weather Service');
    expect(record.values.sourceEvidenceClass).toBe('derived');
    expect(record.values.sourceObservedAt).toBeNull();
    expect(record.values.sourceValidStart).toBe('2026-11-28T13:00:00-06:00');
    expect(record.values.sourceValidEnd).toBe('2026-11-28T14:00:00-06:00');
    expect(record.values.sourceVerticalDatum).toBe('not-provided');
  });

  it('requires timestamps that match the declared evidence class', async () => {
    const common = {
      sourceId: 'NWS-WEATHER-FORECAST-HOURLY',
      sourceUri: 'https://api.weather.gov/gridpoints/PAH/1,2/forecast/hourly',
      retrievedAt: '2026-11-28T12:00:00Z',
    };
    await expect(createEnvironmentalRecordFromOfficialSource({
      recordId: 'forecast-missing-valid-time',
      cellId,
      kind: 'weather',
      source: { ...common, evidenceClass: 'derived', observedAt: '2026-11-28T12:00:00Z' },
      values: { temperatureF: 52 },
    })).rejects.toThrow(/derived source records require.*startTime/i);

    await expect(createEnvironmentalRecordFromOfficialSource({
      recordId: 'observation-missing-observed-time',
      cellId,
      kind: 'weather',
      source: { ...common, evidenceClass: 'observed', startTime: '2026-11-28T12:00:00Z' },
      values: { temperatureF: 52 },
    })).rejects.toThrow(/observed source records require observedAt/i);
  });

  it('rejects non-official hosts and non-HTTPS source URIs', async () => {
    const source = {
      evidenceClass: 'observed' as const,
      sourceId: 'untrusted',
      sourceUri: 'https://example.com/observation',
      observedAt: '2026-11-28T12:00:00Z',
    };
    await expect(createEnvironmentalRecordFromOfficialSource({
      recordId: 'untrusted-1', cellId, kind: 'environment', source, values: {},
    })).rejects.toThrow(/official NOAA\/NWS and USGS/);
  });

  it('produces a deterministic digest for semantically identical normalized records', async () => {
    const base = {
      recordId: 'deterministic-1',
      cellId,
      kind: 'weather' as const,
      values: { temperatureC: 12 },
    };
    const a = await createEnvironmentalRecordFromOfficialSource({
      ...base,
      source: {
        evidenceClass: 'observed',
        sourceId: 'NWS-1',
        sourceUri: 'https://api.weather.gov/stations/KPAH/observations/latest',
        observedAt: '2026-11-28T12:00:00Z',
        provenance: { provider: 'NOAA National Weather Service', station: 'KPAH' },
      },
    });
    const b = await createEnvironmentalRecordFromOfficialSource({
      ...base,
      source: {
        evidenceClass: 'observed',
        provenance: { station: 'KPAH', provider: 'NOAA National Weather Service' },
        observedAt: '2026-11-28T12:00:00Z',
        sourceUri: 'https://api.weather.gov/stations/KPAH/observations/latest',
        sourceId: 'NWS-1',
      },
    });
    expect(a.sourceSha256).toBe(b.sourceSha256);
  });
  it('changes the normalized-source digest when a measured value changes', async () => {
    const input = {
      recordId: 'digest-change-1',
      cellId,
      kind: 'environment' as const,
      values: { stage: 8.23 },
      source: {
        evidenceClass: 'observed',
        sourceId: 'USGS-NWIS-03378500-00065',
        sourceUri: 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/latest-continuous/items',
        observedAt: '2026-11-28T12:00:00Z',
        unit: 'ft',
        verticalDatum: 'GAGE_DATUM',
        value: 8.23,
      },
    };
    const original = await createEnvironmentalRecordFromOfficialSource(input);
    const changed = await createEnvironmentalRecordFromOfficialSource({
      ...input,
      source: { ...input.source, value: 8.24 },
    });
    expect(changed.sourceSha256).not.toBe(original.sourceSha256);
  });


  it('rejects runtime objects and sparse arrays that would collide under JSON hashing', async () => {
    const base = {
      recordId: 'canonical-json-rejects-non-json',
      cellId,
      kind: 'weather' as const,
      values: { temperatureC: 12 },
    };
    const source = {
      evidenceClass: 'observed' as const,
      sourceId: 'NWS-1',
      sourceUri: 'https://api.weather.gov/stations/KPAH/observations/latest',
      observedAt: '2026-11-28T12:00:00Z',
    };

    await expect(createEnvironmentalRecordFromOfficialSource({
      ...base,
      source: { ...source, provenance: { capturedAt: new Date('2026-11-28T12:00:00Z') } },
    })).rejects.toThrow(/plain JSON objects/);

    await expect(createEnvironmentalRecordFromOfficialSource({
      ...base,
      source: { ...source, provenance: { metadata: new Map([['station', 'KPAH']]) } },
    })).rejects.toThrow(/plain JSON objects/);

    const sparse = new Array(1);
    await expect(createEnvironmentalRecordFromOfficialSource({
      ...base,
      source: { ...source, provenance: { samples: sparse } },
    })).rejects.toThrow(/dense/);
  });

});
