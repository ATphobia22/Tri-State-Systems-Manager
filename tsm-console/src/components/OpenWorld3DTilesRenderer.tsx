import { useCallback, useEffect, useRef } from 'react';
import type { ThreeEvent } from '@react-three/fiber';
import { TilesRenderer } from '3d-tiles-renderer/r3f';

import {
  extractGmlIdFromIntersection,
  fetchCityDBBuildingByGmlId,
  type CityDBInspectionResult,
} from '../lib/citydb-wfs-inspector';
import type { ThreeDTilesSource } from '../lib/martin-tile-fabric';
import { TSM_TILES_CACHE_POLICY } from '../lib/tiles-cache-policy';

export interface OpenWorld3DTilesRendererProps {
  readonly source: ThreeDTilesSource;
  readonly enabled?: boolean;
  readonly lruMaxSizeTiles?: number;
  readonly lruMinSizeTiles?: number;
  readonly lruMaxBytes?: number;
  readonly lruMinBytes?: number;
  /** Optional OGC WFS 2.0.0 endpoint used to inspect clicked CityDB building records by gmlId. */
  readonly wfs20Endpoint?: string | null;
  /** Optional WFS 2.0 feature type name (defaults to bldg:Building). */
  readonly wfsTypeName?: string;
  /** Optional callback receiving the raycasted gmlId and fail-closed WFS 2.0 inspection result. */
  readonly onBuildingSelect?: (result: CityDBInspectionResult) => void;
}

/**
 * Production 3D Tiles renderer boundary with fail-closed Three.js raycast building inspection.
 * Visualization-only. Both tile-count and byte thresholds are configured on
 * the renderer's LRU cache. Byte limits are eviction thresholds, not a hard
 * process/GPU memory cap; active tiles can remain resident over budget.
 */
export function OpenWorld3DTilesRenderer({
  source,
  enabled = true,
  lruMaxSizeTiles = TSM_TILES_CACHE_POLICY.lruMaxSizeTiles,
  lruMinSizeTiles = TSM_TILES_CACHE_POLICY.lruMinSizeTiles,
  lruMaxBytes = TSM_TILES_CACHE_POLICY.maxCacheBytes,
  lruMinBytes = TSM_TILES_CACHE_POLICY.minCacheBytes,
  wfs20Endpoint = null,
  wfsTypeName = 'bldg:Building',
  onBuildingSelect,
}: OpenWorld3DTilesRendererProps) {
  const activeRequestRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      activeRequestRef.current?.abort();
    };
  }, []);

  const handleBuildingClick = useCallback(
    (event: ThreeEvent<MouseEvent>) => {
      if (!onBuildingSelect) {
        return;
      }
      event.stopPropagation();

      activeRequestRef.current?.abort();
      const controller = new AbortController();
      activeRequestRef.current = controller;

      const gmlId = extractGmlIdFromIntersection({
        object: event.object,
        faceIndex: event.faceIndex ?? null,
      });

      void fetchCityDBBuildingByGmlId({
        endpoint: wfs20Endpoint,
        gmlId,
        typeName: wfsTypeName,
        signal: controller.signal,
      }).then((result) => {
        if (!controller.signal.aborted) {
          onBuildingSelect(result);
        }
      });
    },
    [onBuildingSelect, wfs20Endpoint, wfsTypeName],
  );

  if (!source.enabled) {
    return null;
  }

  return (
    <group onClick={handleBuildingClick}>
      <TilesRenderer
        url={source.tilesetUrl}
        enabled={enabled}
        lruCache-maxSize={lruMaxSizeTiles}
        lruCache-minSize={lruMinSizeTiles}
        lruCache-maxBytesSize={lruMaxBytes}
        lruCache-minBytesSize={lruMinBytes}
        data-tsm-max-cache-bytes={lruMaxBytes}
        data-tsm-min-cache-bytes={lruMinBytes}
        data-tsm-error-target-bytes={TSM_TILES_CACHE_POLICY.errorTargetBytes}
        data-tsm-cache-authority={TSM_TILES_CACHE_POLICY.authority}
      />
    </group>
  );
}
