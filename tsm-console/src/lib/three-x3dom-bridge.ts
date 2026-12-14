/**
 * three-x3dom-bridge.ts — Interoperable Three.js + Declarative X3DOM Scene Adapter
 * for CityGML LOD4 GML-ID Extruded Geometry & 3D Tiles HLOD Nodes.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

import * as THREE from 'three';
import type { Lod4ExtrudedMesh } from './cartographic-lod4-hlod.ts';

export interface ThreeLod4Bundle {
  readonly gmlId: string;
  readonly geometry: THREE.BufferGeometry;
  readonly material: THREE.MeshStandardMaterial;
  readonly mesh: THREE.Mesh;
  readonly worldMatrix: THREE.Matrix4;
}

export function buildThreeLod4Mesh(
  lod4: Lod4ExtrudedMesh,
  freeboardFt: number,
): ThreeLod4Bundle {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(lod4.positions, 3));
  geometry.setAttribute('normal', new THREE.BufferAttribute(lod4.normals, 3));
  geometry.setAttribute('uv', new THREE.BufferAttribute(lod4.uvs, 2));
  geometry.setIndex(new THREE.BufferAttribute(lod4.indices, 1));
  geometry.computeBoundingSphere();

  const colorHex = freeboardFt < 0 ? 0xe11d48 : freeboardFt < 1.0 ? 0xf59e0b : 0x0ea5e9;
  const material = new THREE.MeshStandardMaterial({
    color: colorHex,
    roughness: 0.58,
    metalness: 0.14,
  });

  const mesh = new THREE.Mesh(geometry, material);
  mesh.name = `CityGML_${lod4.gmlId}_LOD${lod4.lodLevel}`;
  mesh.userData = {
    gmlId: lod4.gmlId,
    lodLevel: lod4.lodLevel,
    openingsCount: lod4.openings.length,
    horizontalEpsg: 2966,
    verticalDatum: 'NAVD88',
    geoidModel: 'GEOID18',
  };

  const worldMatrix = new THREE.Matrix4().fromArray([...lod4.enuToEcef]);
  mesh.matrixAutoUpdate = false;
  mesh.matrix.copy(worldMatrix);

  return { gmlId: lod4.gmlId, geometry, material, mesh, worldMatrix };
}

function escapeXml(value: string): string {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&apos;');
}

/**
 * Serializes a CityGML LOD4 mesh into a standards-compliant declarative X3DOM
 * (<X3D><Scene><Transform><Shape><IndexedFaceSet>) XML document.
 */
export function serializeLod4ToX3domXml(lod4: Lod4ExtrudedMesh, freeboardFt: number): string {
  const coords: string[] = [];
  for (let i = 0; i < lod4.positions.length; i += 3) {
    coords.push(`${lod4.positions[i]!.toFixed(3)} ${lod4.positions[i + 1]!.toFixed(3)} ${lod4.positions[i + 2]!.toFixed(3)}`);
  }
  const texCoords: string[] = [];
  for (let i = 0; i < lod4.uvs.length; i += 2) {
    texCoords.push(`${lod4.uvs[i]!.toFixed(3)} ${lod4.uvs[i + 1]!.toFixed(3)}`);
  }
  const coordIndices: string[] = [];
  for (let i = 0; i < lod4.indices.length; i += 3) {
    coordIndices.push(`${lod4.indices[i]} ${lod4.indices[i + 1]} ${lod4.indices[i + 2]} -1`);
  }

  const diffuse = freeboardFt < 0 ? '0.88 0.11 0.28' : freeboardFt < 1.0 ? '0.96 0.62 0.04' : '0.06 0.65 0.91';
  const safeId = escapeXml(lod4.gmlId);

  return [
    `<X3D profile="Interchange" version="3.3" xmlns:xsd="http://www.w3.org/2001/XMLSchema-instance">`,
    `  <Scene>`,
    `    <MetadataSet name="TSM_GEODETIC_CONTRACT">`,
    `      <MetadataString name="horizontalEPSG" value='"EPSG:2966"'/>`,
    `      <MetadataString name="verticalDatum" value='"NAVD88"'/>`,
    `      <MetadataString name="geoidModel" value='"GEOID18"'/>`,
    `      <MetadataString name="gmlId" value='"${safeId}"'/>`,
    `    </MetadataSet>`,
    `    <Transform DEF="X3D_${safeId}_LOD${lod4.lodLevel}">`,
    `      <Shape DEF="Shape_${safeId}">`,
    `        <Appearance>`,
    `          <Material diffuseColor="${diffuse}" specularColor="0.2 0.2 0.2" shininess="0.35"/>`,
    `        </Appearance>`,
    `        <IndexedFaceSet solid="false" coordIndex="${coordIndices.join(' ')}">`,
    `          <Coordinate point="${coords.join(', ')}"/>`,
    `          <TextureCoordinate point="${texCoords.join(', ')}"/>`,
    `        </IndexedFaceSet>`,
    `      </Shape>`,
    `    </Transform>`,
    `  </Scene>`,
    `</X3D>`,
  ].join('\n');
}
