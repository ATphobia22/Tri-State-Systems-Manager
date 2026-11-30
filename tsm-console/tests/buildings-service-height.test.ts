import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  BuildingsSourceUnavailableError,
  fetchBuildings,
  normalizeBuildingHeight,
} from '../src/lib/buildingsService';

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('building height provenance boundary', () => {
  it('does not invent height from generic fields, floor counts, or fixed defaults', () => {
    expect(normalizeBuildingHeight({ height: 12 })).toBeNull();
    expect(normalizeBuildingHeight({ levels: 3 })).toBeNull();
    expect(normalizeBuildingHeight({ height_m: 7.2 })).toBeNull();
  });

  it('accepts only positive source-provenanced observed or derived heights', () => {
    expect(normalizeBuildingHeight({
      heightProvenance: 'OBSERVED',
      lidarHeightStatus: 'OK',
      lidarHeightM: 12.4,
    })).toBe(12.4);
    expect(normalizeBuildingHeight({
      heightProvenance: 'DERIVED',
      height_m: 8.25,
      lidarHeightStatus: 'OK',
    })).toBe(8.25);
    expect(normalizeBuildingHeight({
      heightProvenance: 'SIMULATED',
      height_m: 8.25,
    })).toBeNull();
    expect(normalizeBuildingHeight({
      heightProvenance: 'OBSERVED',
      lidarHeightStatus: 'UNVERIFIED',
      height_m: 8.25,
    })).toBeNull();
  });

  it('strips an unproven source height before exposing a building feature', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        type: 'FeatureCollection',
        features: [{
          type: 'Feature',
          geometry: { type: 'Polygon', coordinates: [] },
          properties: { sourceObjectId: 1001, height_m: 7.2 },
        }],
      }),
    }));
    const result = await fetchBuildings([0, 0, 1, 1]);
    expect(result.features).toHaveLength(1);
    expect(result.features[0].properties).not.toHaveProperty('height_m');
    vi.unstubAllGlobals();
  });

  it('preserves a positive observed height with an OK status', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        type: 'FeatureCollection',
        features: [{
          type: 'Feature',
          geometry: { type: 'Polygon', coordinates: [] },
          properties: {
            sourceObjectId: 1002,
            heightProvenance: 'OBSERVED',
            lidarHeightStatus: 'OK',
            lidarHeightM: 11.5,
          },
        }],
      }),
    }));
    const result = await fetchBuildings([0, 0, 1, 1]);
    expect(result.features[0].properties.height_m).toBe(11.5);
    vi.unstubAllGlobals();
  });

  it('returns a valid empty API result without treating it as a source failure', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ type: 'FeatureCollection', features: [] }),
    });
    vi.stubGlobal('fetch', fetchMock);
    const result = await fetchBuildings([0, 0, 1, 1]);
    expect(result).toEqual({ type: 'FeatureCollection', features: [] });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toContain('/api/gis/buildings?');
  });

  it('filters published MultiPolygon footprints using every coordinate pair', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: false, status: 503 })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          type: 'FeatureCollection',
          features: [{
            type: 'Feature',
            geometry: {
              type: 'MultiPolygon',
              coordinates: [[[[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75], [0.25, 0.25]]]],
            },
            properties: { igioObjectId: 12345 },
          }],
        }),
      });
    vi.stubGlobal('fetch', fetchMock);
    const result = await fetchBuildings([0, 0, 1, 1]);
    expect(result.features).toHaveLength(1);
    expect(result.features[0].properties.igioObjectId).toBe(12345);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('does not return an empty collection when both building sources fail', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')));
    await expect(fetchBuildings([0, 0, 1, 1])).rejects.toMatchObject({
      code: 'BUILDING_SOURCE_UNAVAILABLE',
    });
    vi.unstubAllGlobals();
  });

  it('rejects invalid bounds before issuing source requests', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    await expect(fetchBuildings([1, 0, 0, 1])).rejects.toThrow(RangeError);
    expect(fetchMock).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });
});
