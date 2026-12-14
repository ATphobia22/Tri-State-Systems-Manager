/**
 * citygml3-dynamizer-hms.ts — CityGML 3.0 (Space/SpaceBoundary, Bitemporal Versioning,
 * 4D Dynamizer), CityJSON 2.0 Quantized Serialization, and USACE HEC-HMS 4.15
 * Muskingum-Cunge / SCS Curve Number Hydrologic Routing Bridge.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

import type { Lod4ExtrudedMesh } from './cartographic-lod4-hlod.ts';

export interface CityGml3Version {
  readonly gmlId: string;
  readonly validFromIso: string;
  readonly validToIso?: string;
  readonly creationDateIso: string;
  readonly reasonForUpdate: string;
}

export interface CityGml3DynamizerSample {
  readonly timestampIso: string;
  readonly waterSurfaceElevFtNavd88: number;
  readonly dischargeCfs: number;
  readonly freeboardFt: number;
}

export interface CityGml3Dynamizer {
  readonly gmlId: string;
  readonly attributeRef: string;
  readonly sensorSource: 'USACE_HEC_HMS_4_15' | 'USGS_NWIS_OGC';
  readonly verticalDatum: 'NAVD88';
  readonly geoidModel: 'GEOID18';
  readonly samples: readonly CityGml3DynamizerSample[];
}

export interface CityJson20Document {
  readonly type: 'CityJSON';
  readonly version: '2.0';
  readonly metadata: {
    readonly referenceSystem: string;
    readonly title: string;
    readonly verticalDatum: 'NAVD88';
    readonly geoidModel: 'GEOID18';
  };
  readonly transform: {
    readonly scale: [number, number, number];
    readonly translate: [number, number, number];
  };
  readonly CityObjects: Record<
    string,
    {
      readonly type: 'Building';
      readonly attributes: Record<string, string | number | boolean>;
      readonly geometry: Array<{
        readonly type: 'Solid';
        readonly lod: '3';
        readonly boundaries: number[][][][];
      }>;
    }
  >;
  readonly vertices: [number, number, number][];
}

export interface MuskingumCungeParams {
  readonly reachLengthFt: number;
  readonly waveCelerityFps: number;
  readonly diffusivityFt2PerSec: number;
  readonly dtSeconds: number;
}

/**
 * Computes USACE HEC-HMS 4.15 SCS Curve Number runoff depth (inches).
 */
export function computeScsRunoffDepthIn(precipIn: number, curveNumber: number): number {
  if (!Number.isFinite(precipIn) || precipIn <= 0) return 0;
  const cn = Math.max(30, Math.min(98, curveNumber));
  const s = 1000 / cn - 10;
  const ia = 0.2 * s;
  if (precipIn <= ia) return 0;
  const excess = precipIn - ia;
  return (excess * excess) / (precipIn - ia + s);
}

/**
 * Routes an inflow hydrograph through a river reach using the HEC-HMS 4.15
 * Muskingum-Cunge finite-difference formulation (C0, C1, C2 coefficients).
 */
export function routeMuskingumCungeHydrograph(
  inflowCfs: readonly number[],
  params: MuskingumCungeParams,
): number[] {
  if (inflowCfs.length === 0) return [];
  const celerity = Math.max(0.5, params.waveCelerityFps);
  const k = params.reachLengthFt / celerity;
  const dx = Math.max(1, params.reachLengthFt);
  const x = Math.max(0, Math.min(0.5, 0.5 * (1 - (2 * params.diffusivityFt2PerSec) / (celerity * dx))));
  const denom = 2 * k * (1 - x) + params.dtSeconds;
  const c0 = (params.dtSeconds - 2 * k * x) / denom;
  const c1 = (params.dtSeconds + 2 * k * x) / denom;
  const c2 = (2 * k * (1 - x) - params.dtSeconds) / denom;

  const outflow: number[] = [inflowCfs[0]];
  for (let i = 1; i < inflowCfs.length; i += 1) {
    const q = Math.max(0, c0 * inflowCfs[i] + c1 * inflowCfs[i - 1] + c2 * outflow[i - 1]);
    outflow.push(Number(q.toFixed(3)));
  }
  return outflow;
}

/**
 * Upgrades a CityGML 2.0 LOD4 building mesh into a CityGML 3.0 Dynamizer-bound
 * CityJSON 2.0 document with quantized integer coordinates.
 */
export function exportLod4BuildingToCityJson20(
  building: Lod4ExtrudedMesh,
  dynamizer?: CityGml3Dynamizer,
  version?: CityGml3Version,
): CityJson20Document {
  const scale: [number, number, number] = [0.001, 0.001, 0.001];
  let minX = Infinity;
  let minY = Infinity;
  let minZ = Infinity;
  for (let i = 0; i < building.positions.length; i += 3) {
    if (building.positions[i] < minX) minX = building.positions[i];
    if (building.positions[i + 1] < minY) minY = building.positions[i + 1];
    if (building.positions[i + 2] < minZ) minZ = building.positions[i + 2];
  }
  const translate: [number, number, number] = [
    Number.isFinite(minX) ? minX : 0,
    Number.isFinite(minY) ? minY : 0,
    Number.isFinite(minZ) ? minZ : 0,
  ];

  const quantizedVertices: [number, number, number][] = [];
  for (let i = 0; i < building.positions.length; i += 3) {
    quantizedVertices.push([
      Math.round((building.positions[i] - translate[0]) / scale[0]),
      Math.round((building.positions[i + 1] - translate[1]) / scale[1]),
      Math.round((building.positions[i + 2] - translate[2]) / scale[2]),
    ]);
  }

  const shellFaces: number[][][] = [];
  for (let i = 0; i < building.indices.length; i += 3) {
    shellFaces.push([[building.indices[i], building.indices[i + 1], building.indices[i + 2]]]);
  }

  const minFreeboard = dynamizer?.samples.reduce((m, s) => Math.min(m, s.freeboardFt), Infinity);

  return {
    type: 'CityJSON',
    version: '2.0',
    metadata: {
      referenceSystem: 'https://www.opengis.net/def/crs/EPSG/0/2966',
      title: `Tri-State CityGML 3.0 / CityJSON 2.0 Export — ${building.gmlId}`,
      verticalDatum: 'NAVD88',
      geoidModel: 'GEOID18',
    },
    transform: { scale, translate },
    CityObjects: {
      [building.gmlId]: {
        type: 'Building',
        attributes: {
          gmlId: building.gmlId,
          sourceLodLevel: building.lodLevel,
          openingsCount: building.openings.length,
          cityGml3Lod: 3,
          spaceClass: 'BuildingSpace',
          versionValidFrom: version?.validFromIso ?? '2026-12-14T00:00:00Z',
          dynamizerSource: dynamizer?.sensorSource ?? 'NONE',
          minFreeboardFt: Number.isFinite(minFreeboard) ? Number(minFreeboard!.toFixed(2)) : 0,
        },
        geometry: [
          {
            type: 'Solid',
            lod: '3',
            boundaries: [shellFaces],
          },
        ],
      },
    },
    vertices: quantizedVertices,
  };
}
