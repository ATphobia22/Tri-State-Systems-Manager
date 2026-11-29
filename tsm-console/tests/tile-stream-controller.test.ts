import { describe, expect, it } from 'vitest';
import { decideTileStream, type TileStreamBudget, type TileStreamSample } from '../src/geospatial/tile-stream-controller';
import { StateWordDecoder, STATE_WORD_DEFAULT } from '../src/geospatial/state-word';

const stateWord = StateWordDecoder.encode(STATE_WORD_DEFAULT);
const sample: TileStreamSample = {
  tileId: 'posey-building-18129-1001',
  geometricErrorM: 2,
  distanceM: 100,
  inFrustum: true,
  phase: 'DORMANT',
  stateWord,
};

function budget(vramUsageRatio: number | null, bandwidthMbps: number | null): TileStreamBudget {
  return {
    viewportHeightPx: 1080,
    fovYRadians: Math.PI / 3,
    maximumScreenSpaceErrorPx: 16,
    vramUsageRatio,
    bandwidthMbps,
  };
}

describe('production tile stream controller telemetry', () => {
  it('does not invent VRAM or bandwidth pressure when measurements are unavailable', () => {
    const decision = decideTileStream(sample, budget(null, null));
    expect(decision.phase).toBe('ACTIVE');
    expect(decision.stateWord).toBe(stateWord);
    expect(decision.lod.D).toBe(5);
  });

  it('degrades textures and components only when measured VRAM pressure is supplied', () => {
    const decision = decideTileStream(sample, budget(0.9, null));
    expect(decision.phase).toBe('ACTIVE');
    expect(decision.lod.T).toBe(1);
    expect(decision.lod.C).toBe(0);
    expect(decision.lod.D).toBe(5);
  });

  it('limits semantic payload only when a low network downlink estimate is supplied', () => {
    const decision = decideTileStream(sample, budget(null, 5));
    expect(decision.phase).toBe('ACTIVE');
    expect(decision.lod.S).toBe(1);
    expect(decision.lod.T).toBe(3);
    expect(decision.lod.C).toBe(2);
    expect(decision.lod.D).toBe(5);
  });

  it('rejects invalid telemetry rather than applying arbitrary degradation', () => {
    expect(() => decideTileStream(sample, budget(1.1, null))).toThrow(RangeError);
    expect(() => decideTileStream(sample, budget(null, -1))).toThrow(RangeError);
  });
});
