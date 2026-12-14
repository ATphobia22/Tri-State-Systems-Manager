/**
 * cartographic-lod4-hlod.ts — Cartographic Generalization, Coordinate Conversion,
 * Octree Chunking & 4x4 Matrices, CityGML LOD4 + GML ID Extruded Geometry,
 * and 3D Tiles HLOD Root-Tile Geometric Error Traversal.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

import { indianaWestToWgs84, wgs84ToIndianaWest } from './geodetic/tsm-coordinate-transformer.ts';

export type Vec2 = readonly [number, number];
export type Vec3 = readonly [number, number, number];
export type Matrix4 = readonly [
  number, number, number, number,
  number, number, number, number,
  number, number, number, number,
  number, number, number, number,
];

const WGS84_A = 6378137.0;
const WGS84_F = 1.0 / 298.257223563;
const WGS84_E2 = 2.0 * WGS84_F - WGS84_F * WGS84_F;
export const US_SURVEY_FOOT_TO_METER = 1200.0 / 3937.0;

// ---------------------------------------------------------------------------
// 1. Cartographic Generalization Algorithms
// ---------------------------------------------------------------------------

function perpendicularDistance(pt: Vec2, start: Vec2, end: Vec2): number {
  const dx = end[0] - start[0];
  const dy = end[1] - start[1];
  const lenSq = dx * dx + dy * dy;
  if (lenSq === 0) {
    return Math.hypot(pt[0] - start[0], pt[1] - start[1]);
  }
  const num = Math.abs(dy * pt[0] - dx * pt[1] + end[0] * start[1] - end[1] * start[0]);
  return num / Math.sqrt(lenSq);
}

/** Ramer-Douglas-Peucker polyline generalization. */
export function douglasPeucker(points: readonly Vec2[], tolerance: number): Vec2[] {
  if (points.length <= 2 || tolerance <= 0) {
    return points.map((p) => [p[0], p[1]] as const);
  }
  const keep = new Uint8Array(points.length);
  keep[0] = 1;
  keep[points.length - 1] = 1;
  const stack: Array<[number, number]> = [[0, points.length - 1]];

  while (stack.length > 0) {
    const [start, end] = stack.pop()!;
    if (end <= start + 1) continue;
    let maxDist = 0;
    let maxIdx = start;
    for (let i = start + 1; i < end; i++) {
      const dist = perpendicularDistance(points[i]!, points[start]!, points[end]!);
      if (dist > maxDist) {
        maxDist = dist;
        maxIdx = i;
      }
    }
    if (maxDist > tolerance) {
      keep[maxIdx] = 1;
      stack.push([start, maxIdx], [maxIdx, end]);
    }
  }

  const out: Vec2[] = [];
  for (let i = 0; i < points.length; i++) {
    if (keep[i]) out.push([points[i]![0], points[i]![1]]);
  }
  return out;
}

function triangleArea(a: Vec2, b: Vec2, c: Vec2): number {
  return 0.5 * Math.abs(a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]));
}

/** Visvalingam-Whyatt effective-area cartographic generalization. */
export function visvalingamWhyatt(points: readonly Vec2[], minArea: number): Vec2[] {
  if (points.length <= 2 || minArea <= 0) {
    return points.map((p) => [p[0], p[1]] as const);
  }
  const working: Vec2[] = points.map((p) => [p[0], p[1]]);
  while (working.length > 2) {
    let minIdx = -1;
    let smallest = Number.POSITIVE_INFINITY;
    for (let i = 1; i < working.length - 1; i++) {
      const area = triangleArea(working[i - 1]!, working[i]!, working[i + 1]!);
      if (area < smallest) {
        smallest = area;
        minIdx = i;
      }
    }
    if (minIdx !== -1 && smallest < minArea) {
      working.splice(minIdx, 1);
    } else {
      break;
    }
  }
  return working;
}

// ---------------------------------------------------------------------------
// 2. Coordinate Conversion (EPSG:4326 <-> EPSG:4978 ECEF <-> EPSG:2966)
// ---------------------------------------------------------------------------

export function wgs84ToEcef(lonDeg: number, latDeg: number, heightM = 0): Vec3 {
  const lat = (latDeg * Math.PI) / 180;
  const lon = (lonDeg * Math.PI) / 180;
  const sinLat = Math.sin(lat);
  const cosLat = Math.cos(lat);
  const n = WGS84_A / Math.sqrt(1 - WGS84_E2 * sinLat * sinLat);
  return [
    (n + heightM) * cosLat * Math.cos(lon),
    (n + heightM) * cosLat * Math.sin(lon),
    (n * (1 - WGS84_E2) + heightM) * sinLat,
  ];
}

export function ecefToWgs84(x: number, y: number, z: number): { longitude: number; latitude: number; heightM: number } {
  const b = WGS84_A * (1 - WGS84_F);
  const ep2 = (WGS84_A * WGS84_A - b * b) / (b * b);
  const p = Math.hypot(x, y);
  const theta = Math.atan2(z * WGS84_A, p * b);
  const sinT = Math.sin(theta);
  const cosT = Math.cos(theta);
  const lat = Math.atan2(
    z + ep2 * b * sinT * sinT * sinT,
    p - WGS84_E2 * WGS84_A * cosT * cosT * cosT,
  );
  const lon = Math.atan2(y, x);
  const sinLat = Math.sin(lat);
  const n = WGS84_A / Math.sqrt(1 - WGS84_E2 * sinLat * sinLat);
  const heightM = p / Math.cos(lat) - n;
  return {
    longitude: (lon * 180) / Math.PI,
    latitude: (lat * 180) / Math.PI,
    heightM,
  };
}

export function indianaWestToEcef(eastingUsFt: number, northingUsFt: number, navd88Ft: number): Vec3 {
  const wgs = indianaWestToWgs84({ eastingUsFt, northingUsFt });
  return wgs84ToEcef(wgs.longitude, wgs.latitude, navd88Ft * US_SURVEY_FOOT_TO_METER);
}

export function ecefToIndianaWest(x: number, y: number, z: number): { eastingUsFt: number; northingUsFt: number; elevationFt: number } {
  const wgs = ecefToWgs84(x, y, z);
  const sp = wgs84ToIndianaWest({ latitude: wgs.latitude, longitude: wgs.longitude });
  return {
    eastingUsFt: sp.eastingUsFt,
    northingUsFt: sp.northingUsFt,
    elevationFt: wgs.heightM / US_SURVEY_FOOT_TO_METER,
  };
}

// ---------------------------------------------------------------------------
// 3. 4x4 Column-Major Transformation Matrices
// ---------------------------------------------------------------------------

export function identityMatrix4(): Matrix4 {
  return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
}

export function translationMatrix4(x: number, y: number, z: number): Matrix4 {
  return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1];
}

export function scaleMatrix4(sx: number, sy: number, sz: number): Matrix4 {
  return [sx, 0, 0, 0, 0, sy, 0, 0, 0, 0, sz, 0, 0, 0, 0, 1];
}

/** East-North-Up local tangent frame to EPSG:4978 ECEF 4x4 column-major matrix. */
export function enuToEcefMatrix4(lonDeg: number, latDeg: number, heightM = 0): Matrix4 {
  const [ox, oy, oz] = wgs84ToEcef(lonDeg, latDeg, heightM);
  const lat = (latDeg * Math.PI) / 180;
  const lon = (lonDeg * Math.PI) / 180;
  const sinLat = Math.sin(lat);
  const cosLat = Math.cos(lat);
  const sinLon = Math.sin(lon);
  const cosLon = Math.cos(lon);

  // Column 0: East, Column 1: North, Column 2: Up, Column 3: Origin
  return [
    -sinLon, cosLon, 0, 0,
    -sinLat * cosLon, -sinLat * sinLon, cosLat, 0,
    cosLat * cosLon, cosLat * sinLon, sinLat, 0,
    ox, oy, oz, 1,
  ];
}

export function multiplyMatrix4(a: Matrix4, b: Matrix4): Matrix4 {
  const out = new Array<number>(16).fill(0);
  for (let col = 0; col < 4; col++) {
    for (let row = 0; row < 4; row++) {
      out[col * 4 + row] =
        a[row]! * b[col * 4]! +
        a[4 + row]! * b[col * 4 + 1]! +
        a[8 + row]! * b[col * 4 + 2]! +
        a[12 + row]! * b[col * 4 + 3]!;
    }
  }
  return out as unknown as Matrix4;
}

export function transformPoint4(m: Matrix4, p: Vec3): Vec3 {
  const x = m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12];
  const y = m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13];
  const z = m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14];
  const w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15];
  const invW = w !== 0 ? 1 / w : 1;
  return [x * invW, y * invW, z * invW];
}

// ---------------------------------------------------------------------------
// 4. Spatial Octree Chunking & Morton Codes
// ---------------------------------------------------------------------------

export interface OctreeBounds {
  readonly min: Vec3;
  readonly max: Vec3;
}

export interface OctreeItem<T> {
  readonly id: string;
  readonly center: Vec3;
  readonly bounds: OctreeBounds;
  readonly mortonKey: number;
  readonly payload: T;
}

export interface OctreeNode<T> {
  readonly depth: number;
  readonly bounds: OctreeBounds;
  readonly items: OctreeItem<T>[];
  children: Array<OctreeNode<T>> | null;
}

export function computeMortonCode3D(nx: number, ny: number, nz: number): number {
  const clamp10 = (v: number): number => Math.floor(Math.max(0, Math.min(0.999999, v)) * 1024);
  const expand = (v: number): number => {
    let x = v & 0x3ff;
    x = (x | (x << 16)) & 0x030000ff;
    x = (x | (x << 8)) & 0x0300f00f;
    x = (x | (x << 4)) & 0x030c30c3;
    x = (x | (x << 2)) & 0x09249249;
    return x;
  };
  return (expand(clamp10(nx)) | (expand(clamp10(ny)) << 1) | (expand(clamp10(nz)) << 2)) >>> 0;
}

function boundsIntersect(a: OctreeBounds, b: OctreeBounds): boolean {
  return (
    a.min[0] <= b.max[0] && a.max[0] >= b.min[0] &&
    a.min[1] <= b.max[1] && a.max[1] >= b.min[1] &&
    a.min[2] <= b.max[2] && a.max[2] >= b.min[2]
  );
}

export class SpatialOctree<T> {
  readonly root: OctreeNode<T>;
  readonly maxDepth: number;
  readonly maxItemsPerNode: number;

  constructor(bounds: OctreeBounds, maxDepth = 6, maxItemsPerNode = 8) {
    this.maxDepth = maxDepth;
    this.maxItemsPerNode = maxItemsPerNode;
    this.root = { depth: 0, bounds, items: [], children: null };
  }

  insert(id: string, bounds: OctreeBounds, payload: T): OctreeItem<T> {
    const center: Vec3 = [
      (bounds.min[0] + bounds.max[0]) * 0.5,
      (bounds.min[1] + bounds.max[1]) * 0.5,
      (bounds.min[2] + bounds.max[2]) * 0.5,
    ];
    const rx = Math.max(1e-6, this.root.bounds.max[0] - this.root.bounds.min[0]);
    const ry = Math.max(1e-6, this.root.bounds.max[1] - this.root.bounds.min[1]);
    const rz = Math.max(1e-6, this.root.bounds.max[2] - this.root.bounds.min[2]);
    const mortonKey = computeMortonCode3D(
      (center[0] - this.root.bounds.min[0]) / rx,
      (center[1] - this.root.bounds.min[1]) / ry,
      (center[2] - this.root.bounds.min[2]) / rz,
    );
    const item: OctreeItem<T> = { id, center, bounds, mortonKey, payload };
    this.insertIntoNode(this.root, item);
    return item;
  }

  private insertIntoNode(node: OctreeNode<T>, item: OctreeItem<T>): void {
    if (node.children === null) {
      node.items.push(item);
      if (node.items.length > this.maxItemsPerNode && node.depth < this.maxDepth) {
        this.subdivide(node);
      }
      return;
    }
    const octant = this.pickOctant(node.bounds, item.center);
    this.insertIntoNode(node.children[octant]!, item);
  }

  private pickOctant(b: OctreeBounds, c: Vec3): number {
    const mx = (b.min[0] + b.max[0]) * 0.5;
    const my = (b.min[1] + b.max[1]) * 0.5;
    const mz = (b.min[2] + b.max[2]) * 0.5;
    return (c[0] >= mx ? 1 : 0) | (c[1] >= my ? 2 : 0) | (c[2] >= mz ? 4 : 0);
  }

  private subdivide(node: OctreeNode<T>): void {
    const { min, max } = node.bounds;
    const mx = (min[0] + max[0]) * 0.5;
    const my = (min[1] + max[1]) * 0.5;
    const mz = (min[2] + max[2]) * 0.5;
    const children: Array<OctreeNode<T>> = [];
    for (let i = 0; i < 8; i++) {
      const cMin: Vec3 = [
        i & 1 ? mx : min[0],
        i & 2 ? my : min[1],
        i & 4 ? mz : min[2],
      ];
      const cMax: Vec3 = [
        i & 1 ? max[0] : mx,
        i & 2 ? max[1] : my,
        i & 4 ? max[2] : mz,
      ];
      children.push({
        depth: node.depth + 1,
        bounds: { min: cMin, max: cMax },
        items: [],
        children: null,
      });
    }
    node.children = children;
    const existing = node.items.splice(0, node.items.length);
    for (const item of existing) {
      const octant = this.pickOctant(node.bounds, item.center);
      node.children[octant]!.items.push(item);
    }
  }

  queryBounds(query: OctreeBounds): Array<OctreeItem<T>> {
    const results: Array<OctreeItem<T>> = [];
    const visit = (node: OctreeNode<T>): void => {
      if (!boundsIntersect(node.bounds, query)) return;
      for (const item of node.items) {
        if (boundsIntersect(item.bounds, query)) results.push(item);
      }
      if (node.children) {
        for (const child of node.children) visit(child);
      }
    };
    visit(this.root);
    return results.sort((a, b) => a.mortonKey - b.mortonKey);
  }

  chunkStats(): { nodeCount: number; leafCount: number; itemCount: number; maxDepthReached: number } {
    let nodeCount = 0;
    let leafCount = 0;
    let itemCount = 0;
    let maxDepthReached = 0;
    const visit = (node: OctreeNode<T>): void => {
      nodeCount += 1;
      itemCount += node.items.length;
      if (node.depth > maxDepthReached) maxDepthReached = node.depth;
      if (!node.children) {
        leafCount += 1;
      } else {
        for (const c of node.children) visit(c);
      }
    };
    visit(this.root);
    return { nodeCount, leafCount, itemCount, maxDepthReached };
  }
}

// ---------------------------------------------------------------------------
// 5. CityGML LOD4 + GML ID Extruded Textured Geometry
// ---------------------------------------------------------------------------

export interface GmlBuildingInput {
  readonly gmlId: string;
  readonly footprintLocalM: readonly Vec2[];
  readonly baseElevationM: number;
  readonly eaveHeightM: number;
  readonly ridgeHeightM: number;
  readonly lodLevel: 1 | 2 | 3 | 4;
  readonly centroidLonDeg: number;
  readonly centroidLatDeg: number;
}

export interface Lod4OpeningFeature {
  readonly gmlOpeningId: string;
  readonly kind: 'WINDOW' | 'DOOR';
  readonly wallIndex: number;
  readonly uCenter: number;
  readonly vCenter: number;
  readonly widthM: number;
  readonly heightM: number;
}

export interface Lod4ExtrudedMesh {
  readonly gmlId: string;
  readonly lodLevel: 1 | 2 | 3 | 4;
  readonly positions: Float32Array;
  readonly normals: Float32Array;
  readonly uvs: Float32Array;
  readonly indices: Uint32Array;
  readonly enuToEcef: Matrix4;
  readonly openings: readonly Lod4OpeningFeature[];
  readonly triangleCount: number;
}

function normalizeVec3(x: number, y: number, z: number): Vec3 {
  const len = Math.hypot(x, y, z) || 1;
  return [x / len, y / len, z / len];
}

export function extrudeCityGmlLod4Building(input: GmlBuildingInput): Lod4ExtrudedMesh {
  const ring = input.footprintLocalM;
  if (ring.length < 3) {
    throw new Error(`GML building ${input.gmlId} requires at least 3 footprint vertices.`);
  }

  const positions: number[] = [];
  const normals: number[] = [];
  const uvs: number[] = [];
  const indices: number[] = [];
  const openings: Lod4OpeningFeature[] = [];

  const pushTri = (
    a: Vec3, b: Vec3, c: Vec3,
    na: Vec3, nb: Vec3, nc: Vec3,
    uva: Vec2, uvb: Vec2, uvc: Vec2,
  ): void => {
    const base = positions.length / 3;
    positions.push(a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2]);
    normals.push(na[0], na[1], na[2], nb[0], nb[1], nb[2], nc[0], nc[1], nc[2]);
    uvs.push(uva[0], uva[1], uvb[0], uvb[1], uvc[0], uvc[1]);
    indices.push(base, base + 1, base + 2);
  };

  const z0 = input.baseElevationM;
  const zEave = input.baseElevationM + input.eaveHeightM;
  const zRidge = input.baseElevationM + Math.max(input.eaveHeightM, input.ridgeHeightM);

  // Compute footprint centroid for pitched roof ridge
  let cx = 0;
  let cy = 0;
  for (const pt of ring) {
    cx += pt[0];
    cy += pt[1];
  }
  cx /= ring.length;
  cy /= ring.length;

  // Extrude vertical facade walls + generate LOD3/LOD4 window/door opening metadata
  for (let i = 0; i < ring.length; i++) {
    const p0 = ring[i]!;
    const p1 = ring[(i + 1) % ring.length]!;
    const dx = p1[0] - p0[0];
    const dy = p1[1] - p0[1];
    const wallLen = Math.hypot(dx, dy) || 1;
    const n = normalizeVec3(dy, -dx, 0);

    const v0: Vec3 = [p0[0], p0[1], z0];
    const v1: Vec3 = [p1[0], p1[1], z0];
    const v2: Vec3 = [p1[0], p1[1], zEave];
    const v3: Vec3 = [p0[0], p0[1], zEave];

    const uRepeat = Math.max(1, wallLen / 3.0);
    const vRepeat = Math.max(1, input.eaveHeightM / 3.0);

    pushTri(v0, v1, v2, n, n, n, [0, 0], [uRepeat, 0], [uRepeat, vRepeat]);
    pushTri(v0, v2, v3, n, n, n, [0, 0], [uRepeat, vRepeat], [0, vRepeat]);

    if (input.lodLevel >= 3 && wallLen >= 2.5) {
      if (i === 0) {
        openings.push({
          gmlOpeningId: `${input.gmlId}_DOOR_0`,
          kind: 'DOOR',
          wallIndex: i,
          uCenter: 0.5,
          vCenter: Math.min(0.45, 1.1 / Math.max(1, input.eaveHeightM)),
          widthM: 1.05,
          heightM: 2.15,
        });
      }
      const bays = Math.min(4, Math.floor(wallLen / 3.2));
      for (let b = 0; b < bays; b++) {
        openings.push({
          gmlOpeningId: `${input.gmlId}_WIN_${i}_${b}`,
          kind: 'WINDOW',
          wallIndex: i,
          uCenter: (b + 0.5) / bays,
          vCenter: 0.62,
          widthM: 1.2,
          heightM: 1.35,
        });
      }
    }

    // Pitched roof (LOD2+) or flat roof (LOD1)
    const roofPeak: Vec3 = [cx, cy, input.lodLevel >= 2 ? zRidge : zEave];
    const ux = p1[0] - p0[0];
    const uy = p1[1] - p0[1];
    const uz = 0;
    const vx = roofPeak[0] - p0[0];
    const vy = roofPeak[1] - p0[1];
    const vz = roofPeak[2] - zEave;
    const rn = normalizeVec3(
      uy * vz - uz * vy,
      uz * vx - ux * vz,
      ux * vy - uy * vx,
    );
    pushTri(v3, v2, roofPeak, rn, rn, rn, [0, 0], [uRepeat, 0], [uRepeat * 0.5, 1]);
  }

  // Ground floor slab (LOD4 interior floor base)
  const floorN: Vec3 = [0, 0, -1];
  const floorCenter: Vec3 = [cx, cy, z0];
  for (let i = 0; i < ring.length; i++) {
    const p0 = ring[i]!;
    const p1 = ring[(i + 1) % ring.length]!;
    pushTri(
      [p1[0], p1[1], z0],
      [p0[0], p0[1], z0],
      floorCenter,
      floorN,
      floorN,
      floorN,
      [1, 0],
      [0, 0],
      [0.5, 0.5],
    );
  }

  return {
    gmlId: input.gmlId,
    lodLevel: input.lodLevel,
    positions: new Float32Array(positions),
    normals: new Float32Array(normals),
    uvs: new Float32Array(uvs),
    indices: new Uint32Array(indices),
    enuToEcef: enuToEcefMatrix4(input.centroidLonDeg, input.centroidLatDeg, input.baseElevationM),
    openings,
    triangleCount: indices.length / 3,
  };
}

// ---------------------------------------------------------------------------
// 6. 3D Tiles HLOD Heterogeneous Tree Root-Tile Geometric Error Traversal
// ---------------------------------------------------------------------------

export interface HlodTileNode {
  readonly id: string;
  readonly geometricError: number;
  readonly refine: 'ADD' | 'REPLACE';
  readonly boundingSphere: readonly [number, number, number, number]; // [cx, cy, cz, radius]
  readonly contentUri?: string;
  readonly contentType: 'TERRAIN_TIN' | 'LOD4_GML' | 'HYDRAULIC_WSE' | 'POINT_CLOUD';
  readonly children?: readonly HlodTileNode[];
}

export interface HlodTraversalResult {
  readonly selectedTiles: readonly HlodTileNode[];
  readonly visitedCount: number;
  readonly maxDepth: number;
  readonly maxSseObserved: number;
}

export function computeScreenSpaceError(
  geometricError: number,
  distanceM: number,
  viewportHeightPx: number,
  fovYRadians = Math.PI / 3,
): number {
  const safeDist = Math.max(0.25, distanceM);
  const sseDenominator = 2 * Math.tan(fovYRadians * 0.5);
  return (geometricError * viewportHeightPx) / (safeDist * sseDenominator);
}

/**
 * Traverses a heterogeneous 3D Tiles HLOD hierarchy starting at the root tile,
 * selecting tiles whose screen-space error meets the target threshold.
 */
export function traverseHlodTree(
  root: HlodTileNode,
  cameraPosition: Vec3,
  viewportHeightPx: number,
  maxSsePx = 16,
  fovYRadians = Math.PI / 3,
): HlodTraversalResult {
  const selectedTiles: HlodTileNode[] = [];
  let visitedCount = 0;
  let maxDepth = 0;
  let maxSseObserved = 0;

  const visit = (node: HlodTileNode, depth: number): void => {
    visitedCount += 1;
    if (depth > maxDepth) maxDepth = depth;

    const [sx, sy, sz, radius] = node.boundingSphere;
    const centerDist = Math.hypot(cameraPosition[0] - sx, cameraPosition[1] - sy, cameraPosition[2] - sz);
    const surfaceDist = Math.max(0.5, centerDist - radius);
    const sse = computeScreenSpaceError(node.geometricError, surfaceDist, viewportHeightPx, fovYRadians);
    if (sse > maxSseObserved) maxSseObserved = sse;

    const hasChildren = Boolean(node.children && node.children.length > 0);
    if (sse <= maxSsePx || !hasChildren) {
      if (node.contentUri) selectedTiles.push(node);
      return;
    }

    if (node.refine === 'ADD' && node.contentUri) {
      selectedTiles.push(node);
    }

    for (const child of node.children ?? []) {
      visit(child, depth + 1);
    }
  };

  visit(root, 0);
  return { selectedTiles, visitedCount, maxDepth, maxSseObserved };
}
