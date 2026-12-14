/**
 * opfs-worker-fabric.ts — Main-thread client for the OPFS + Geospatial Web Worker
 * with direct deterministic fallback for SSR / Node test environments.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

import { douglasPeucker, visvalingamWhyatt, type Vec2 } from './cartographic-lod4-hlod.ts';

export interface OpfsCacheStats {
  readonly backend: 'OPFS_WORKER' | 'IN_MEMORY_FALLBACK';
  readonly entryCount: number;
  readonly keys: readonly string[];
}

export class OpfsWorkerFabricClient {
  private worker: Worker | null = null;
  private readonly memoryFallback = new Map<string, string>();
  private seq = 0;

  constructor() {
    if (typeof Worker !== 'undefined' && typeof window !== 'undefined') {
      try {
        this.worker = new Worker(new URL('../workers/geospatial-opfs-worker.ts', import.meta.url), {
          type: 'module',
        });
      } catch {
        this.worker = null;
      }
    }
  }

  private dispatch<T>(payload: Record<string, unknown>): Promise<T> {
    if (!this.worker) {
      return Promise.reject(new Error('Web Worker unavailable'));
    }
    const id = `opfs_${++this.seq}`;
    return new Promise<T>((resolve, reject) => {
      const handler = (event: MessageEvent<{ id: string; ok: boolean; result?: T; error?: string }>) => {
        if (event.data?.id !== id) return;
        this.worker?.removeEventListener('message', handler);
        if (event.data.ok) {
          resolve(event.data.result as T);
        } else {
          reject(new Error(event.data.error ?? 'OPFS worker error'));
        }
      };
      this.worker!.addEventListener('message', handler);
      this.worker!.postMessage({ ...payload, id });
    });
  }

  async putJson(key: string, value: unknown): Promise<{ persisted: boolean; bytes: number }> {
    const serialized = JSON.stringify(value);
    if (this.worker) {
      try {
        return await this.dispatch<{ persisted: boolean; bytes: number }>({
          type: 'OPFS_PUT',
          key,
          payload: serialized,
        });
      } catch {
        // Fall back to in-memory cache if OPFS quota/worker is blocked
      }
    }
    this.memoryFallback.set(key, serialized);
    return { persisted: false, bytes: serialized.length };
  }

  async getJson<T>(key: string): Promise<T | null> {
    if (this.worker) {
      try {
        const raw = await this.dispatch<string | null>({ type: 'OPFS_GET', key });
        return raw ? (JSON.parse(raw) as T) : null;
      } catch {
        // Fall through
      }
    }
    const raw = this.memoryFallback.get(key);
    return raw ? (JSON.parse(raw) as T) : null;
  }

  async listStats(): Promise<OpfsCacheStats> {
    if (this.worker) {
      try {
        const keys = await this.dispatch<string[]>({ type: 'OPFS_LIST' });
        return { backend: 'OPFS_WORKER', entryCount: keys.length, keys };
      } catch {
        // Fall through
      }
    }
    const keys = [...this.memoryFallback.keys()].sort();
    return { backend: 'IN_MEMORY_FALLBACK', entryCount: keys.length, keys };
  }

  async simplifyDouglasPeucker(points: readonly Vec2[], tolerance: number): Promise<Vec2[]> {
    if (this.worker) {
      try {
        return await this.dispatch<Vec2[]>({ type: 'SIMPLIFY_DP', points, tolerance });
      } catch {
        // Fall through
      }
    }
    return douglasPeucker(points, tolerance);
  }

  async simplifyVisvalingamWhyatt(points: readonly Vec2[], minArea: number): Promise<Vec2[]> {
    if (this.worker) {
      try {
        return await this.dispatch<Vec2[]>({ type: 'SIMPLIFY_VW', points, minArea });
      } catch {
        // Fall through
      }
    }
    return visvalingamWhyatt(points, minArea);
  }

  dispose(): void {
    this.worker?.terminate();
    this.worker = null;
  }
}
