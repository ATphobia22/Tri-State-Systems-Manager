import { describe, expect, it } from 'vitest';
import { applyStreamBudgetToTilesRenderer } from '../src/geospatial/tile-stream-runtime';
import { StateWordDecoder, STATE_WORD_DEFAULT } from '../src/geospatial/state-word';
import type { TileStreamBudget, TileStreamSample } from '../src/geospatial/tile-stream-controller';

const sample: TileStreamSample = {
  tileId: 'source-tile-001',
  geometricErrorM: 2,
  distanceM: 100,
  inFrustum: true,
  phase: 'DORMANT',
  stateWord: StateWordDecoder.encode(STATE_WORD_DEFAULT),
};
const budget: TileStreamBudget = {
  viewportHeightPx: 1080,
  fovYRadians: Math.PI / 3,
  maximumScreenSpaceErrorPx: 16,
  vramUsageRatio: null,
  bandwidthMbps: null,
};

describe('strict tile stream renderer adapter', () => {
  it('applies only a decision computed from explicit source and camera inputs', () => {
    const renderer = { errorTarget: 16, errorThreshold: 20 };
    const result = applyStreamBudgetToTilesRenderer(renderer, sample, budget);
    expect(result.decisions).toBe(1);
    expect(result.phase).toBe('ACTIVE');
    expect(result.lastSsePx).toBeGreaterThan(16);
    expect(renderer.errorTarget).toBe(12);
    expect(renderer.errorThreshold).toBe(15);
  });

  it('preserves core geometry when optional pressure metrics are unavailable', () => {
    const renderer = { errorTarget: 16, errorThreshold: 20 };
    const result = applyStreamBudgetToTilesRenderer(renderer, sample, budget);
    expect(result.stateWord).toBe(sample.stateWord);
    expect(StateWordDecoder.decode(result.stateWord).D).toBe(5);
  });
});
