import * as maplibregl from 'maplibre-gl';
import MaplibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-csp-worker.js?worker&url';

let workerInitialized = false;

/**
 * Configure MapLibre GL's CSP worker URL for subpath hosting (e.g. /Tri-State-Systems-Manager/)
 * and strict worker-src 'self' blob: CSP policies (including iOS Safari).
 */
export function initMaplibreWorker(): void {
  if (workerInitialized || typeof window === 'undefined') return;
  try {
    const resolvedUrl = new URL(MaplibreWorkerUrl, window.location.href).href;
    if (typeof maplibregl.setWorkerUrl === 'function') {
      maplibregl.setWorkerUrl(resolvedUrl);
    }
    workerInitialized = true;
  } catch {
    // Non-browser or mocked test environments may omit setWorkerUrl / URL resolution.
  }
}
