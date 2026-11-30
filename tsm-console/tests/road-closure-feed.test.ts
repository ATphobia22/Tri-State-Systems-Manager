import { describe, expect, it } from 'vitest';
import {
  ingestClosures,
  RoadClosureFeedUnavailableError,
} from '../../src/lib/ops/road_closure_feed';

describe('road closure feed safety boundary', () => {
  it('does not synthesize closure records when no authoritative provider is configured', () => {
    expect(() => ingestClosures([])).toThrow(RoadClosureFeedUnavailableError);
  });

  it('rejects untrusted raw records until source identity and freshness validation exist', () => {
    expect(() => ingestClosures([{ id: 'fake', route: 'UNKNOWN' }])).toThrow(
      'No authoritative INDOT/IDOT/KYTC road-closure provider is configured',
    );
  });
});
