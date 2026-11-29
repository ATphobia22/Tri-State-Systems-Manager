import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  captureTelemetry,
  evaluateDegradation,
  getBandwidthEstimate,
  getVramUsage,
} from '../src/lib/vram-telemetry';
import { decodeStateWord, encodeStateWord } from '../src/lib/state-word-codec';

const word = encodeStateWord({ B: 1, D: 3, C: 2, T: 3, S: 2 });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('GPU and network telemetry honesty', () => {
  it('reports VRAM as unavailable instead of substituting JavaScript heap usage', async () => {
    expect(await getVramUsage()).toBeNull();
    const snapshot = await captureTelemetry();
    expect(snapshot.vramUsageRatio).toBeNull();
    expect(snapshot.timestamp).toBeGreaterThan(0);
  });

  it('uses the browser downlink field only as an estimate', () => {
    vi.stubGlobal('navigator', { connection: { downlink: 8.5 } });
    expect(getBandwidthEstimate()).toBe(8.5);
    vi.unstubAllGlobals();
  });

  it('does not degrade a state word when no pressure measurements exist', () => {
    const result = evaluateDegradation(word, {
      vramUsageRatio: null,
      bandwidthMbps: null,
      timestamp: 1,
    });
    expect(result.degraded).toBe(false);
    expect(result.degradedWord).toBe(word);
  });

  it('degrades only texture and components when actual VRAM pressure is provided', () => {
    const result = evaluateDegradation(word, {
      vramUsageRatio: 0.9,
      bandwidthMbps: null,
      timestamp: 1,
    });
    const lod = {
      B: decodeStateWord(result.degradedWord, 'B'),
      D: decodeStateWord(result.degradedWord, 'D'),
      C: decodeStateWord(result.degradedWord, 'C'),
      T: decodeStateWord(result.degradedWord, 'T'),
      S: decodeStateWord(result.degradedWord, 'S'),
    };
    expect(lod).toEqual({ B: 1, D: 3, C: 0, T: 1, S: 2 });
  });

  it('rejects invalid VRAM ratios and downlink estimates', () => {
    expect(() => evaluateDegradation(word, { vramUsageRatio: 1.1, bandwidthMbps: null, timestamp: 1 })).toThrow(RangeError);
    expect(() => evaluateDegradation(word, { vramUsageRatio: null, bandwidthMbps: -1, timestamp: 1 })).toThrow(RangeError);
  });
});
