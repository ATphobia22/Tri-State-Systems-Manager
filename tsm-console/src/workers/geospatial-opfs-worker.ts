/**
 * geospatial-opfs-worker.ts — Dedicated Web Worker for Origin Private File System
 * (OPFS) tile/evidence persistence, cartographic generalization, and Octree Morton indexing.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

import {
  computeMortonCode3D,
  douglasPeucker,
  visvalingamWhyatt,
  wgs84ToEcef,
  type Vec2,
} from '../lib/cartographic-lod4-hlod.ts';

export type WorkerCommand =
  | { id: string; type: 'OPFS_PUT'; key: string; payload: string }
  | { id: string; type: 'OPFS_GET'; key: string }
  | { id: string; type: 'OPFS_LIST' }
  | { id: string; type: 'SIMPLIFY_DP'; points: Vec2[]; tolerance: number }
  | { id: string; type: 'SIMPLIFY_VW'; points: Vec2[]; minArea: number }
  | { id: string; type: 'ECEF_MORTON'; lon: number; lat: number; heightM: number };

const CACHE_DIR = 'tsm-4d-tiles-opfs';

async function getOpfsCacheDir(): Promise<FileSystemDirectoryHandle | null> {
  if (typeof navigator === 'undefined' || !navigator.storage?.getDirectory) {
    return null;
  }
  const root = await navigator.storage.getDirectory();
  return root.getDirectoryHandle(CACHE_DIR, { create: true });
}

function sanitizeKey(key: string): string {
  return key.replace(/[^a-zA-Z0-9._-]/g, '_').slice(0, 120) || 'entry';
}

async function opfsPut(key: string, payload: string): Promise<{ persisted: boolean; bytes: number }> {
  const dir = await getOpfsCacheDir();
  if (!dir) return { persisted: false, bytes: payload.length };
  const fileHandle = await dir.getFileHandle(`${sanitizeKey(key)}.json`, { create: true });
  const encoded = new TextEncoder().encode(payload);
  const syncCapable = fileHandle as FileSystemFileHandle & {
    createSyncAccessHandle?: () => Promise<{
      truncate(size: number): void;
      write(buffer: BufferSource, options?: { at: number }): number;
      flush(): void;
      close(): void;
    }>;
  };
  if (typeof syncCapable.createSyncAccessHandle === 'function') {
    const access = await syncCapable.createSyncAccessHandle();
    try {
      access.truncate(0);
      access.write(encoded, { at: 0 });
      access.flush();
    } finally {
      access.close();
    }
  } else {
    const writable = await fileHandle.createWritable();
    await writable.write(encoded);
    await writable.close();
  }
  return { persisted: true, bytes: encoded.byteLength };
}

async function opfsGet(key: string): Promise<string | null> {
  const dir = await getOpfsCacheDir();
  if (!dir) return null;
  try {
    const fileHandle = await dir.getFileHandle(`${sanitizeKey(key)}.json`, { create: false });
    const file = await fileHandle.getFile();
    return await file.text();
  } catch {
    return null;
  }
}

async function opfsList(): Promise<string[]> {
  const dir = await getOpfsCacheDir();
  if (!dir) return [];
  const entries: string[] = [];
  const iterable = dir as unknown as { keys(): AsyncIterableIterator<string> };
  for await (const name of iterable.keys()) {
    entries.push(name);
  }
  return entries.sort();
}

const ctx = globalThis as unknown as {
  onmessage: ((event: MessageEvent<WorkerCommand>) => void) | null;
  postMessage: (message: unknown) => void;
};

if (typeof ctx.postMessage === 'function') {
  ctx.onmessage = async (event: MessageEvent<WorkerCommand>) => {
    const cmd = event.data;
    try {
      switch (cmd.type) {
        case 'OPFS_PUT': {
          const result = await opfsPut(cmd.key, cmd.payload);
          ctx.postMessage({ id: cmd.id, ok: true, result });
          break;
        }
        case 'OPFS_GET': {
          const result = await opfsGet(cmd.key);
          ctx.postMessage({ id: cmd.id, ok: true, result });
          break;
        }
        case 'OPFS_LIST': {
          const result = await opfsList();
          ctx.postMessage({ id: cmd.id, ok: true, result });
          break;
        }
        case 'SIMPLIFY_DP': {
          const result = douglasPeucker(cmd.points, cmd.tolerance);
          ctx.postMessage({ id: cmd.id, ok: true, result });
          break;
        }
        case 'SIMPLIFY_VW': {
          const result = visvalingamWhyatt(cmd.points, cmd.minArea);
          ctx.postMessage({ id: cmd.id, ok: true, result });
          break;
        }
        case 'ECEF_MORTON': {
          const ecef = wgs84ToEcef(cmd.lon, cmd.lat, cmd.heightM);
          const morton = computeMortonCode3D(
            (cmd.lon + 180) / 360,
            (cmd.lat + 90) / 180,
            Math.max(0, Math.min(0.999, (cmd.heightM + 500) / 10000)),
          );
          ctx.postMessage({ id: cmd.id, ok: true, result: { ecef, morton } });
          break;
        }
      }
    } catch (error) {
      ctx.postMessage({
        id: cmd.id,
        ok: false,
        error: error instanceof Error ? error.message : String(error),
      });
    }
  };
}
