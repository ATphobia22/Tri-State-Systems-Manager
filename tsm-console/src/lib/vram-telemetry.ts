/**
 * TSM VRAM Telemetry & State-Word Degradation
 *
 * Applies load-shedding only when an actual pressure metric is available.
 * WebGPU currently exposes no VRAM usage measurement, so VRAM remains null.
 *
 * Degradation policy (from blueprint):
 * - VRAM > 85%: Drop T (texture) to T_1, strip C (components) to C_0
 * - Bandwidth < 10 Mbps: Limit S (semantic depth) to S_1
 * - Core geometry (D) is NEVER degraded — only visual/semantic fidelity
 */

import { decodeStateWord, encodeStateWord, StateWordValues } from './state-word-codec';

export interface TelemetrySnapshot {
  /** Actual GPU VRAM ratio. Null until a browser API exposes measured VRAM usage. */
  vramUsageRatio: number | null;
  /** Estimated browser downlink in Mbps, null if the Network Information API is unavailable */
  bandwidthMbps: number | null;
  /** Timestamp of snapshot */
  timestamp: number;
}

export interface DegradationResult {
  originalWord: number;
  degradedWord: number;
  degraded: boolean;
  reasons: string[];
}

/**
 * Get current GPU VRAM usage ratio.
 * No supported browser API currently exposes measured adapter memory usage.
 */
export async function getVramUsage(): Promise<number | null> {
  // WebGPU does not expose adapter memory consumption. JavaScript heap usage is
  // not GPU VRAM and must never be substituted for this metric.
  return null;
}

/**
 * Estimate network bandwidth via the Network Information API.
 * Returns null if unavailable.
 */
export function getBandwidthEstimate(): number | null {
  if (typeof navigator === 'undefined') return null;
  const conn = (navigator as Navigator & { connection?: { downlink?: unknown } }).connection;
  if (!conn || typeof conn.downlink !== 'number' ||
      !Number.isFinite(conn.downlink) || conn.downlink < 0) {
    return null;
  }
  // Network Information API downlink is an estimate, not a measured transfer rate.
  return conn.downlink;
}

/**
 * Capture a full telemetry snapshot.
 */
export async function captureTelemetry(): Promise<TelemetrySnapshot> {
  const vramUsageRatio = await getVramUsage();
  const bandwidthMbps = getBandwidthEstimate();
  return { vramUsageRatio, bandwidthMbps, timestamp: Date.now() };
}

/**
 * Evaluate whether a state-word should be degraded based on telemetry.
 * Returns the (possibly degraded) state-word and reasons.
 *
 * Degradation rules:
 * 1. VRAM > 85%: T → min(T, 1), C → 0 (strip PBR, remove sub-components)
 * 2. Bandwidth < 10 Mbps: S → min(S, 1) (limit semantic payload)
 * 3. D (geometry) is NEVER touched — core spatial data is sacred
 */
export function evaluateDegradation(
  stateWord: number,
  telemetry: TelemetrySnapshot
): DegradationResult {
  if (telemetry.vramUsageRatio !== null &&
      (!Number.isFinite(telemetry.vramUsageRatio) || telemetry.vramUsageRatio < 0 || telemetry.vramUsageRatio > 1)) {
    throw new RangeError('vramUsageRatio must be null or a finite ratio in [0, 1]');
  }
  if (telemetry.bandwidthMbps !== null &&
      (!Number.isFinite(telemetry.bandwidthMbps) || telemetry.bandwidthMbps < 0)) {
    throw new RangeError('bandwidthMbps must be null or a finite non-negative estimate');
  }
  const state: StateWordValues = {
    B: decodeStateWord(stateWord, 'B'),
    D: decodeStateWord(stateWord, 'D'),
    C: decodeStateWord(stateWord, 'C'),
    T: decodeStateWord(stateWord, 'T'),
    S: decodeStateWord(stateWord, 'S'),
  };
  const reasons: string[] = [];
  let degraded = false;

  // Rule 1: VRAM pressure — shed texture and component complexity
  if (telemetry.vramUsageRatio !== null && telemetry.vramUsageRatio > 0.85) {
    if (state.T > 1) {
      state.T = 1;
      degraded = true;
      reasons.push(`VRAM ${(telemetry.vramUsageRatio * 100).toFixed(0)}% > 85%: T→1 (procedural color)`);
    }
    if (state.C > 0) {
      state.C = 0;
      degraded = true;
      reasons.push(`VRAM pressure: C→0 (strip sub-components)`);
    }
  }

  // Rule 2: Bandwidth congestion — limit semantic payload
  if (telemetry.bandwidthMbps !== null && telemetry.bandwidthMbps < 10.0) {
    if (state.S > 1) {
      state.S = 1;
      degraded = true;
      reasons.push(`Bandwidth ${telemetry.bandwidthMbps.toFixed(1)} Mbps < 10: S→1 (basic semantics)`);
    }
  }

  return {
    originalWord: stateWord,
    degradedWord: degraded ? encodeStateWord(state) : stateWord,
    degraded,
    reasons,
  };
}

/**
 * Telemetry monitor that periodically checks conditions and calls back
 * when degradation thresholds are crossed.
 */
export class VramTelemetryMonitor {
  private intervalId: ReturnType<typeof setInterval> | null = null;
  private lastDegraded = false;

  constructor(
    private checkIntervalMs = 5000,
    private onDegradationChange?: (degraded: boolean, telemetry: TelemetrySnapshot) => void
  ) {}

  start(): void {
    if (this.intervalId) return;
    this.intervalId = setInterval(async () => {
      const telemetry = await captureTelemetry();
      const isDegraded =
        (telemetry.vramUsageRatio !== null && telemetry.vramUsageRatio > 0.85) ||
        (telemetry.bandwidthMbps !== null && telemetry.bandwidthMbps < 10.0);

      if (isDegraded !== this.lastDegraded) {
        this.lastDegraded = isDegraded;
        this.onDegradationChange?.(isDegraded, telemetry);
      }
    }, this.checkIntervalMs);
  }

  stop(): void {
    if (this.intervalId) {
      clearInterval(this.intervalId);
      this.intervalId = null;
    }
  }
}
