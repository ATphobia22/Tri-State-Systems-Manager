import test from 'node:test';
import assert from 'node:assert/strict';
import {
  SpatialOctree,
  computeMortonCode3D,
  douglasPeucker,
  ecefToIndianaWest,
  ecefToWgs84,
  enuToEcefMatrix4,
  extrudeCityGmlLod4Building,
  indianaWestToEcef,
  multiplyMatrix4,
  transformPoint4,
  translationMatrix4,
  traverseHlodTree,
  visvalingamWhyatt,
  wgs84ToEcef,
} from '../src/lib/cartographic-lod4-hlod.ts';
import { FourTierSemanticIndex } from '../src/lib/four-tier-semantic-index.ts';
import { OpfsWorkerFabricClient } from '../src/lib/opfs-worker-fabric.ts';
import { serializeLod4ToX3domXml } from '../src/lib/three-x3dom-bridge.ts';
import {
  AWS_USGS_3DEP_INDIANA_EPT_SOURCES,
  TRI_STATE_ALL_COUNTIES_EPT_SOURCES,
  buildIndianaOpenDataSemanticRecords,
} from '../src/lib/indiana-open-data-sources.ts';
import {
  STANDARDS_AND_AGENCY_DB,
  buildStandardsAndAgencySemanticRecords,
} from '../src/lib/standards-and-agency-db.ts';
import {
  computeScsRunoffDepthIn,
  buildMultiLodCityJson20,
  exportLod4BuildingToCityJson20,
  routeMuskingumCungeHydrograph,
} from '../src/lib/citygml3-dynamizer-hms.ts';
import {
  TRI_STATE_MATERIAL_LIBRARY,
  buildCityJson20Appearance,
  buildGltf2PbrMaterials,
  synthesizeMaterialTileRgba,
} from '../src/lib/pbr-materials-and-appearances.ts';

test('Douglas-Peucker and Visvalingam-Whyatt simplify collinear noise', () => {
  const line = [
    [0, 0],
    [1, 0.02],
    [2, 0],
    [3, 2],
  ];
  const dp = douglasPeucker(line, 0.05);
  assert.equal(dp.length, 3);
  const vw = visvalingamWhyatt(line, 0.1);
  assert.equal(vw.length, 3);
});

test('EPSG:4326 <-> EPSG:4978 ECEF <-> EPSG:2966 roundtrips accurately', () => {
  const ecef = wgs84ToEcef(-87.895, 37.932, 120);
  const wgs = ecefToWgs84(ecef[0], ecef[1], ecef[2]);
  assert.ok(Math.abs(wgs.longitude + 87.895) < 1e-6);
  assert.ok(Math.abs(wgs.latitude - 37.932) < 1e-6);
  assert.ok(Math.abs(wgs.heightM - 120) < 1e-3);

  const sp = ecefToIndianaWest(ecef[0], ecef[1], ecef[2]);
  const ecef2 = indianaWestToEcef(sp.eastingUsFt, sp.northingUsFt, sp.elevationFt);
  assert.ok(Math.hypot(ecef[0] - ecef2[0], ecef[1] - ecef2[1], ecef[2] - ecef2[2]) < 0.02);
});

test('4x4 ENU-to-ECEF matrix and SpatialOctree Morton chunking work deterministically', () => {
  const enu = enuToEcefMatrix4(-87.895, 37.932, 115);
  const shifted = multiplyMatrix4(enu, translationMatrix4(10, 0, 0));
  const origin = transformPoint4(shifted, [0, 0, 0]);
  const base = wgs84ToEcef(-87.895, 37.932, 115);
  assert.ok(Math.hypot(origin[0] - base[0], origin[1] - base[1], origin[2] - base[2]) > 9.5);

  const octree = new SpatialOctree({ min: [0, 0, 0], max: [100, 100, 100] }, 4, 2);
  octree.insert('b1', { min: [10, 10, 0], max: [20, 20, 10] }, 'b1');
  octree.insert('b2', { min: [60, 60, 0], max: [70, 70, 10] }, 'b2');
  octree.insert('b3', { min: [12, 12, 0], max: [18, 18, 8] }, 'b3');
  const hits = octree.queryBounds({ min: [5, 5, 0], max: [25, 25, 15] });
  assert.equal(hits.length, 2);
  assert.ok(computeMortonCode3D(0.5, 0.5, 0.5) > 0);
});

test('CityGML LOD4 extrusion, X3DOM XML, and HLOD geometric error traversal', () => {
  const mesh = extrudeCityGmlLod4Building({
    gmlId: 'GML_MV_001',
    footprintLocalM: [
      [-8, -5],
      [8, -5],
      [8, 5],
      [-8, 5],
    ],
    baseElevationM: 112,
    eaveHeightM: 4.5,
    ridgeHeightM: 7.0,
    lodLevel: 4,
    centroidLonDeg: -87.895,
    centroidLatDeg: 37.932,
  });
  assert.ok(mesh.triangleCount >= 12);
  assert.ok(mesh.openings.some((o) => o.kind === 'DOOR'));
  assert.ok(mesh.openings.some((o) => o.kind === 'WINDOW'));

  const xml = serializeLod4ToX3domXml(mesh, 1.25);
  assert.match(xml, /<X3D/);
  assert.match(xml, /GML_MV_001/);

  const hlod = traverseHlodTree(
    {
      id: 'ROOT',
      geometricError: 60,
      refine: 'ADD',
      boundingSphere: [0, 0, 0, 100],
      contentUri: 'coarse.glb',
      contentType: 'TERRAIN_TIN',
      children: [
        {
          id: 'LEAF',
          geometricError: 0.4,
          refine: 'REPLACE',
          boundingSphere: [0, 0, 0, 15],
          contentUri: 'lod4/GML_MV_001.glb',
          contentType: 'LOD4_GML',
        },
      ],
    },
    [25, 0, 10],
    900,
    16,
  );
  assert.equal(hlod.selectedTiles.length, 2);
});

test('4-Tier Semantic Index and OPFS Worker fallback operate fail-closed', async () => {
  const index = new FourTierSemanticIndex();
  const validSha = 'a'.repeat(64);
  index.upsert({
    id: 'GML_MV_001',
    kind: 'GML_LOD4_STRUCTURE',
    title: 'Mount Vernon Pumping Station LOD4',
    gmlId: 'GML_MV_001',
    h3Res10: '8a269a0b48c7fff',
    horizontalEpsg: 2966,
    verticalDatum: 'NAVD88',
    geoidModel: 'GEOID18',
    provenanceSha256: validSha,
    sourcePath: 'tiles_3d/hlod_octree_lod4.py',
    tags: ['lod4', 'navd88'],
    summary: 'Extruded LOD4 structure in Mount Vernon.',
  });
  index.upsert({
    id: 'UNVERIFIED_GEOID12B',
    kind: 'DATA_FABRIC_SOURCE',
    title: 'Legacy GEOID12B Grid',
    horizontalEpsg: 2966,
    verticalDatum: 'NAVD88',
    geoidModel: 'GEOID12B',
    provenanceSha256: validSha,
    sourcePath: 'legacy.tif',
    tags: ['geoid12b'],
    summary: 'Must be filtered out when requireVerifiedDatum is true.',
  });

  const hits = index.search('GML_MV_001', { requireVerifiedDatum: true });
  assert.equal(hits.length, 1);
  assert.equal(hits[0]?.matchedTier, 1);
  assert.equal(hits[0]?.datumVerified, true);

  const client = new OpfsWorkerFabricClient();
  await client.putJson('test_key', { ok: true });
  const loaded = await client.getJson('test_key');
  assert.equal(loaded?.ok, true);
  client.dispose();
});

test('Tri-State 9-county AWS 3DEP EPT & IGWS/IGIO sources enforce fail-closed EPSG:2966/GEOID18 gate', () => {
  assert.equal(AWS_USGS_3DEP_INDIANA_EPT_SOURCES.length, 4);
  assert.equal(TRI_STATE_ALL_COUNTIES_EPT_SOURCES.length, 9);
  const index = new FourTierSemanticIndex();
  for (const rec of buildIndianaOpenDataSemanticRecords('d'.repeat(64))) {
    index.upsert(rec);
  }
  const allPosey = index.search('Posey', { requireVerifiedDatum: false });
  assert.ok(allPosey.some((h) => h.record.id === 'USGS_LPC_IN_WT_B12_Posey_2013_LAS_2016'));
  const allGallatin = index.search('Gallatin', { requireVerifiedDatum: false });
  assert.ok(allGallatin.some((h) => h.record.id === 'IL_HicksDome_FluorsparDist_2_2019'));
  const allWabash = index.search('Wabash', { requireVerifiedDatum: false });
  assert.ok(allWabash.some((h) => h.record.id === 'USGS_LPC_IL_District7_Wabash_2014_LAS_2017'));
  const verifiedPosey = index.search('Posey', { requireVerifiedDatum: true });
  assert.equal(verifiedPosey.length, 0);
});

test('Standards & Agency DB + CityJSON 2.0 + HEC-HMS 4.15 Muskingum-Cunge work end-to-end', () => {
  assert.ok(STANDARDS_AND_AGENCY_DB.length >= 11);
  const index = new FourTierSemanticIndex();
  for (const rec of buildStandardsAndAgencySemanticRecords('e'.repeat(64))) {
    index.upsert(rec);
  }
  const femaHits = index.search('FEMA', { requireVerifiedDatum: true });
  assert.ok(femaHits.some((h) => h.record.id === 'FEMA_NFHL_REST_MAPSERVER'));
  const citygmlHits = index.search('CityGML 3.0', { requireVerifiedDatum: true });
  assert.ok(citygmlHits.length >= 1);

  const runoffIn = computeScsRunoffDepthIn(4.5, 82);
  assert.ok(runoffIn > 2.0 && runoffIn < 4.5);
  const outflow = routeMuskingumCungeHydrograph([1000, 4000, 8000, 5000, 2000], {
    reachLengthFt: 5280,
    waveCelerityFps: 5.0,
    diffusivityFt2PerSec: 1200,
    dtSeconds: 900,
  });
  assert.equal(outflow.length, 5);
  assert.ok(Math.max(...outflow) > 4000 && Math.max(...outflow) <= 8000);

  const lod4 = extrudeCityGmlLod4Building({
    gmlId: 'GML_MV_001',
    footprintLocalM: [[-5, -4], [5, -4], [5, 4], [-5, 4]],
    baseElevationM: 0,
    eaveHeightM: 4,
    ridgeHeightM: 6.5,
    lodLevel: 4,
    centroidLonDeg: -87.895,
    centroidLatDeg: 37.932,
  });
  const cj = exportLod4BuildingToCityJson20(lod4, {
    gmlId: 'GML_MV_001',
    attributeRef: 'waterSurfaceElevFtNavd88',
    sensorSource: 'USACE_HEC_HMS_4_15',
    verticalDatum: 'NAVD88',
    geoidModel: 'GEOID18',
    samples: [{
      timestampIso: '2026-12-14T17:00:00Z',
      waterSurfaceElevFtNavd88: 391.0,
      dischargeCfs: Math.max(...outflow),
      freeboardFt: 4.2,
    }],
  });
  assert.equal(cj.type, 'CityJSON');
  assert.equal(cj.version, '2.0');
  assert.equal(cj.CityObjects.GML_MV_001.attributes.minFreeboardFt, 4.2);
});

test('All LOD0-LOD4 geometries, CityJSON Appearance, glTF 2.0 PBR materials, and procedural RGBA tiles build cleanly', () => {
  assert.ok(TRI_STATE_MATERIAL_LIBRARY.length >= 11);
  const water = TRI_STATE_MATERIAL_LIBRARY.find((m) => m.id === 'OHIO_RIVER_WATER');
  assert.ok(water?.waterUniforms && water.waterUniforms.waveSpeedMps > 0);

  const gltfMats = buildGltf2PbrMaterials();
  assert.equal(gltfMats.length, TRI_STATE_MATERIAL_LIBRARY.length);

  const appearance = buildCityJson20Appearance();
  assert.equal(appearance.materials.length, TRI_STATE_MATERIAL_LIBRARY.length);
  assert.equal(appearance.textures.length, TRI_STATE_MATERIAL_LIBRARY.length);

  const tile = synthesizeMaterialTileRgba('BRICK_MASONRY_WALL', 16);
  assert.equal(tile.length, 16 * 16 * 4);

  const lod4 = extrudeCityGmlLod4Building({
    gmlId: 'GML_MV_MULTI',
    footprintLocalM: [[-6, -4], [6, -4], [6, 4], [-6, 4]],
    baseElevationM: 0,
    eaveHeightM: 4,
    ridgeHeightM: 6.8,
    lodLevel: 4,
    centroidLonDeg: -87.895,
    centroidLatDeg: 37.932,
  });
  const multi = buildMultiLodCityJson20(lod4, ['0', '1', '2', '3', '4']);
  assert.deepEqual(
    multi.CityObjects.GML_MV_MULTI.geometry.map((g) => g.lod),
    ['0', '1', '2', '3', '4'],
  );
  assert.equal(multi.appearance.materials.length, TRI_STATE_MATERIAL_LIBRARY.length);
});
