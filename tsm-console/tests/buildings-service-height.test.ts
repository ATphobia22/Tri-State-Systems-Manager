import { describe, expect, it, vi } from 'vitest';
import {
  BuildingsSourceUnavailableError,
  fetchBuildings,
  normalizeBuildingHeight,
} from '../src/lib/buildingsService';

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
