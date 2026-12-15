import { useEffect, useMemo, useRef, useState } from 'react';
import {
  SpatialOctree,
  douglasPeucker,
  extrudeCityGmlLod4Building,
  traverseHlodTree,
  visvalingamWhyatt,
  wgs84ToEcef,
  type HlodTileNode,
  type Vec2,
} from '../lib/cartographic-lod4-hlod';
import { wgs84ToIndianaWest } from '../lib/geodetic/tsm-coordinate-transformer';
import { FourTierSemanticIndex } from '../lib/four-tier-semantic-index';
import { buildIndianaOpenDataSemanticRecords } from '../lib/indiana-open-data-sources';
import { buildStandardsAndAgencySemanticRecords } from '../lib/standards-and-agency-db';
import { buildMultiLodCityJson20, exportLod4BuildingToCityJson20, routeMuskingumCungeHydrograph } from '../lib/citygml3-dynamizer-hms';
import { TRI_STATE_MATERIAL_LIBRARY } from '../lib/pbr-materials-and-appearances';
import { OpfsWorkerFabricClient } from '../lib/opfs-worker-fabric';
import { buildThreeLod4Mesh, serializeLod4ToX3domXml } from '../lib/three-x3dom-bridge';
import { WebGL2CanvasEngine } from '../lib/webgl2-canvas-shaders';

export interface FourTierLod4InspectorProps {
  readonly structureId: string;
  readonly lagNavd88Ft: number;
  readonly bfeNavd88Ft: number;
  readonly wseNavd88Ft: number;
  readonly provenanceSha256: string;
  readonly centroidLonDeg: number;
  readonly centroidLatDeg: number;
}

const SAMPLE_PARCEL_RING: readonly Vec2[] = [
  [-9, -6], [-3, -6.1], [0, -6.02], [4, -6.08], [9, -6],
  [9.1, 0], [9, 6], [2, 6.05], [-4, 6.02], [-9, 6],
];

export function FourTierLod4Inspector(props: FourTierLod4InspectorProps) {
  const [query, setQuery] = useState(props.structureId);
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [opfsStatus, setOpfsStatus] = useState('OPFS cache ready');
  const [x3domPreview, setX3domPreview] = useState<string | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const semanticIndex = useMemo(() => {
    const idx = new FourTierSemanticIndex();
    const gmlId = `GML_${props.structureId}`;
    idx.upsert({
      id: gmlId,
      kind: 'GML_LOD4_STRUCTURE',
      title: `CityGML LOD4 Structure ${props.structureId}`,
      gmlId,
      h3Res10: '8a269a0b48c7fff',
      horizontalEpsg: 2966,
      verticalDatum: 'NAVD88',
      geoidModel: 'GEOID18',
      provenanceSha256: props.provenanceSha256,
      sourcePath: 'tsm-console/src/lib/cartographic-lod4-hlod.ts',
      tags: ['citygml', 'lod4', 'gml-id', 'extruded', 'epsg:2966'],
      summary: `Extruded LOD4 building shell & openings for ${props.structureId} in NAVD88/GEOID18.`,
    });
    idx.upsert({
      id: 'WASM_RUST_KERNEL',
      kind: 'DATA_FABRIC_SOURCE',
      title: 'Rust/WASM Geospatial Compute Kernel',
      h3Res10: '8a269a0b48c7fff',
      horizontalEpsg: 2966,
      verticalDatum: 'NAVD88',
      geoidModel: 'GEOID18',
      provenanceSha256: props.provenanceSha256,
      sourcePath: 'crates/tsm-geospatial-wasm/src/lib.rs',
      tags: ['rust', 'wasm', 'octree', 'morton', 'douglas-peucker', 'visvalingam-whyatt'],
      summary: 'Deterministic Rust/WASM kernel for EPSG:2966, ECEF, Octree Morton keys, and generalization.',
    });
    idx.upsert({
      id: 'WGSL_GLSL_SHADERS',
      kind: 'SHADER_PROGRAM',
      title: 'WebGL2 GLSL ES 3.00 & WebGPU WGSL Water/LOD4 Shaders',
      horizontalEpsg: 2966,
      verticalDatum: 'NAVD88',
      geoidModel: 'GEOID18',
      provenanceSha256: props.provenanceSha256,
      sourcePath: 'tsm-console/src/lib/webgl2-canvas-shaders.ts',
      tags: ['webgl2', 'glsl', 'wgsl', 'shaders', 'threejs', 'x3dom'],
      summary: 'Custom vertex and fragment shaders with NAVD88 flood depth and Fresnel wave normals.',
    });
    idx.upsert({
      id: 'POSTGIS_H3_LOD4_SQL',
      kind: 'POSTGIS_MIGRATION',
      title: 'PostGIS PolyhedralSurfaceZ & H3 Semantic Migration',
      h3Res10: '8a269a0b48c7fff',
      horizontalEpsg: 2966,
      verticalDatum: 'NAVD88',
      geoidModel: 'GEOID18',
      provenanceSha256: props.provenanceSha256,
      sourcePath: 'database/migrations/20261214_ce_c_lod4_semantic_h3.sql',
      tags: ['postgis', 'h3', 'rollback', 'merkle', 'lod4'],
      summary: 'PostgreSQL/PostGIS DDL for LOD4 GML buildings, 4-Tier semantic index, and deterministic rollback.',
    });
    for (const rec of buildIndianaOpenDataSemanticRecords(props.provenanceSha256)) {
      idx.upsert(rec);
    }
    for (const rec of buildStandardsAndAgencySemanticRecords(props.provenanceSha256)) {
      idx.upsert(rec);
    }
    return idx;
  }, [props.provenanceSha256, props.structureId]);

  const hits = useMemo(
    () => semanticIndex.search(query, { h3Res10: '8a269a0b48c7fff', requireVerifiedDatum: verifiedOnly, limit: 5 }),
    [query, semanticIndex, verifiedOnly],
  );

  const metrics = useMemo(() => {
    const dp = douglasPeucker(SAMPLE_PARCEL_RING, 0.25);
    const vw = visvalingamWhyatt(SAMPLE_PARCEL_RING, 0.35);
    const sp = wgs84ToIndianaWest({ latitude: props.centroidLatDeg, longitude: props.centroidLonDeg });
    const ecef = wgs84ToEcef(props.centroidLonDeg, props.centroidLatDeg, props.lagNavd88Ft * 0.3048006096);
    const lod4 = extrudeCityGmlLod4Building({
      gmlId: `GML_${props.structureId}`,
      footprintLocalM: dp,
      baseElevationM: 0,
      eaveHeightM: 4.5,
      ridgeHeightM: 7.2,
      lodLevel: 4,
      centroidLonDeg: props.centroidLonDeg,
      centroidLatDeg: props.centroidLatDeg,
    });
    const threeBundle = buildThreeLod4Mesh(lod4, props.lagNavd88Ft - props.bfeNavd88Ft);
    const octree = new SpatialOctree<string>({ min: [-50, -50, -10], max: [50, 50, 40] }, 4, 4);
    const octItem = octree.insert(lod4.gmlId, { min: [-9, -6, 0], max: [9, 6, 7.2] }, lod4.gmlId);

    const hlodRoot: HlodTileNode = {
      id: 'HLOD_ROOT',
      geometricError: 64,
      refine: 'ADD',
      boundingSphere: [0, 0, 0, 120],
      contentUri: 'terrain_coarse.glb',
      contentType: 'TERRAIN_TIN',
      children: [
        {
          id: lod4.gmlId,
          geometricError: 0.5,
          refine: 'REPLACE',
          boundingSphere: [0, 0, 3.5, 18],
          contentUri: `lod4/${lod4.gmlId}.glb`,
          contentType: 'LOD4_GML',
        },
      ],
    };
    const traversal = traverseHlodTree(hlodRoot, [32, 32, 18], 900, 16);
    const hmsOutflow = routeMuskingumCungeHydrograph([1200, 4800, 9600, 7400, 4100], {
      reachLengthFt: 5280,
      waveCelerityFps: 5.5,
      diffusivityFt2PerSec: 1200,
      dtSeconds: 900,
    });
    const multiLod = buildMultiLodCityJson20(lod4, ['0', '1', '2', '3', '4']);
    const cityJson = exportLod4BuildingToCityJson20(lod4, {
      gmlId: lod4.gmlId,
      attributeRef: 'waterSurfaceElevFtNavd88',
      sensorSource: 'USACE_HEC_HMS_4_15',
      verticalDatum: 'NAVD88',
      geoidModel: 'GEOID18',
      samples: [{
        timestampIso: '2026-12-14T17:00:00Z',
        waterSurfaceElevFtNavd88: props.wseNavd88Ft,
        dischargeCfs: Math.max(...hmsOutflow),
        freeboardFt: props.lagNavd88Ft - props.wseNavd88Ft,
      }],
    });
    return {
      dpCount: dp.length,
      vwCount: vw.length,
      sp,
      ecef,
      lod4,
      threeMeshName: threeBundle.mesh.name,
      mortonKey: octItem.mortonKey,
      traversal,
      hmsPeakCfs: Math.max(...hmsOutflow),
      cityJsonVertices: cityJson.vertices.length,
      multiLodCount: multiLod.CityObjects[lod4.gmlId].geometry.length,
      materialCount: TRI_STATE_MATERIAL_LIBRARY.length,
    };
  }, [props]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const engine = new WebGL2CanvasEngine(canvas);
    const wseDeltaM = (props.wseNavd88Ft - props.lagNavd88Ft) * 0.3048006096;
    engine.uploadLod4Mesh(metrics.lod4, wseDeltaM);
    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      engine.renderFrame({
        wseElevM: wseDeltaM,
        freeboardFt: props.lagNavd88Ft - props.bfeNavd88Ft,
        timeSec: (now - start) * 0.001,
      });
      raf = requestAnimationFrame(tick);
    };
    if (engine.isWebGL2Active) {
      raf = requestAnimationFrame(tick);
    }
    return () => {
      cancelAnimationFrame(raf);
      engine.dispose();
    };
  }, [metrics.lod4, props.bfeNavd88Ft, props.lagNavd88Ft, props.wseNavd88Ft]);

  const handlePersistOpfs = async () => {
    const client = new OpfsWorkerFabricClient();
    try {
      const res = await client.putJson(`lod4_${props.structureId}`, {
        gmlId: metrics.lod4.gmlId,
        mortonKey: metrics.mortonKey,
        triangles: metrics.lod4.triangleCount,
        openings: metrics.lod4.openings.length,
        provenanceSha256: props.provenanceSha256,
      });
      const stats = await client.listStats();
      setOpfsStatus(`${stats.backend}: ${stats.entryCount} cached (${res.bytes} B)`);
    } finally {
      client.dispose();
    }
  };

  return (
    <section className="tsm-workstation-panel" data-testid="four-tier-lod4-inspector">
      <div className="tsm-workstation-section-heading">
        <div>
          <span className="tsm-workstation-eyebrow">4-TIER SEMANTIC FABRIC · LOD4 · WEBGL2 · OPFS</span>
          <h3>Spatial Kernel, HLOD &amp; Semantic Index Inspector</h3>
        </div>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <label style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "0.8rem" }}>
            <input type="checkbox" checked={verifiedOnly} onChange={(e) => setVerifiedOnly(e.target.checked)} />
            <span>EPSG:2966/GEOID18 only</span>
          </label>
          <button type="button" onClick={() => void handlePersistOpfs()}>
            Cache LOD4 in OPFS Worker
          </button>
          <button
            type="button"
            onClick={() => setX3domPreview(x3domPreview ? null : serializeLod4ToX3domXml(metrics.lod4, props.lagNavd88Ft - props.bfeNavd88Ft))}
          >
            {x3domPreview ? 'Hide X3DOM XML' : 'Inspect X3DOM XML'}
          </button>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(240px, 1fr) 260px', gap: '16px', alignItems: 'start' }}>
        <div>
          <label htmlFor="four-tier-search-input" style={{ display: 'block', marginBottom: '6px', fontSize: '0.85rem' }}>
            4-Tier Semantic Search (GML ID, H3, Shader, Migration, Rust/WASM)
          </label>
          <input
            id="four-tier-search-input"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', marginBottom: '10px' }}
          />
          <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'grid', gap: '6px' }}>
            {hits.map((hit) => (
              <li key={hit.record.id} style={{ padding: '8px 10px', borderRadius: '6px', background: 'rgba(15, 23, 42, 0.55)', fontSize: '0.82rem' }}>
                <strong>Tier {hit.matchedTier}</strong> · {hit.record.title} ({hit.record.sourcePath}) · score {hit.score}
              </li>
            ))}
          </ul>
          <p style={{ marginTop: '10px', fontSize: '0.8rem', opacity: 0.85 }}>
            EPSG:2966 ({metrics.sp.eastingUsFt.toFixed(1)}, {metrics.sp.northingUsFt.toFixed(1)} ftUS) ·
            ECEF ({metrics.ecef[0].toFixed(0)}, {metrics.ecef[1].toFixed(0)}, {metrics.ecef[2].toFixed(0)} m) ·
            DP/VW vertices {metrics.dpCount}/{metrics.vwCount} · Octree Morton {metrics.mortonKey} ·
            HLOD selected {metrics.traversal.selectedTiles.length} tiles · HEC-HMS 4.15 peak {metrics.hmsPeakCfs.toFixed(0)} cfs · CityJSON 2.0 ({metrics.cityJsonVertices} verts) · {metrics.threeMeshName} · {opfsStatus}
          </p>
        </div>
        <div>
          <canvas
            ref={canvasRef}
            width={260}
            height={170}
            aria-label="WebGL2 LOD4 custom shader preview"
            style={{ width: '100%', height: '170px', borderRadius: '8px', border: '1px solid rgba(148,163,184,0.25)' }}
          />
        </div>
      </div>

      {x3domPreview && (
        <pre style={{ marginTop: '10px', maxHeight: '160px', overflow: 'auto', fontSize: '0.72rem', padding: '10px', borderRadius: '6px', background: '#090d16' }}>
          {x3domPreview}
        </pre>
      )}
    </section>
  );
}
