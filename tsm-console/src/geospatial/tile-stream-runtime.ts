/**
 * Strict adapter for applying the TSM stream decision to 3d-tiles-renderer.
 * Every geometric, camera, phase, and telemetry input is supplied by the caller;
 * this module does not invent tile error, camera distance, or resource pressure.
 */

import {
  decideTileStream,
  type TileStreamBudget,
  type TileStreamDecision,
  type TileStreamSample,
} from './tile-stream-controller';

export interface TilesRendererStreamHooks {
  /** nasa-ammos/3d-tiles-renderer style error target in pixels */
  errorTarget?: number;
  errorThreshold?: number;
}

export interface StreamRuntimeTelemetry {
  lastSsePx: number;
  phase: TileStreamDecision['phase'];
  stateWord: number;
  shouldRefine: boolean;
  decisions: number;
}

export function applyStreamBudgetToTilesRenderer(
  tiles: TilesRendererStreamHooks,
  sample: TileStreamSample,
  budget: TileStreamBudget,
): StreamRuntimeTelemetry {
  const decision = decideTileStream(sample, budget);

  // Map the source-derived per-tile SSE decision onto renderer error targets.
  let errorTarget = budget.maximumScreenSpaceErrorPx;
  if (decision.phase === 'ACTIVE' && decision.shouldRefine) {
    errorTarget = Math.max(4, budget.maximumScreenSpaceErrorPx * 0.75);
  } else if (decision.phase === 'DORMANT') {
    errorTarget = budget.maximumScreenSpaceErrorPx * 1.5;
  } else if (decision.phase === 'UNLOADED') {
    errorTarget = budget.maximumScreenSpaceErrorPx * 4;
  }
  tiles.errorTarget = errorTarget;
  if (typeof tiles.errorThreshold === 'number') {
    tiles.errorThreshold = errorTarget * 1.25;
  }

  return {
    lastSsePx: decision.ssePx,
    phase: decision.phase,
    stateWord: decision.stateWord,
    shouldRefine: decision.shouldRefine,
    decisions: 1,
  };
}
