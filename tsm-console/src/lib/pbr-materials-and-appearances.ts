/**
 * pbr-materials-and-appearances.ts — Complete Tri-State River Valley PBR Material,
 * Procedural Texture Synthesizer, glTF 2.0 / 3D Tiles 1.1 Material Export, and
 * OGC CityGML 3.0 / CityJSON 2.0.2 Appearance (X3DMaterial + ParameterizedTexture) Registry.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

export type SemanticSurfaceType =
  | 'GroundSurface'
  | 'WallSurface'
  | 'RoofSurface'
  | 'Door'
  | 'Window'
  | 'InteriorWallSurface'
  | 'FloorSurface'
  | 'CeilingSurface'
  | 'WaterSurface'
  | 'FloodwallSurface'
  | 'RoadSurface';

export interface CityJsonMaterialDef {
  readonly name: string;
  readonly ambientIntensity: number;
  readonly diffuseColor: readonly [number, number, number];
  readonly emissiveColor: readonly [number, number, number];
  readonly specularColor: readonly [number, number, number];
  readonly shininess: number;
  readonly transparency: number;
  readonly isSmooth: boolean;
}

export interface CityJsonTextureDef {
  readonly type: 'PNG' | 'JPG';
  readonly image: string;
  readonly wrapMode: 'wrap' | 'clamp' | 'border' | 'mirror' | 'none';
  readonly textureType: 'specific' | 'typical' | 'unknown';
  readonly borderColor?: readonly [number, number, number, number];
}

export interface Gltf2PbrMaterial {
  readonly name: string;
  readonly pbrMetallicRoughness: {
    readonly baseColorFactor: readonly [number, number, number, number];
    readonly metallicFactor: number;
    readonly roughnessFactor: number;
  };
  readonly alphaMode: 'OPAQUE' | 'MASK' | 'BLEND';
  readonly doubleSided: boolean;
}

export interface WaterShaderUniforms {
  readonly deepColorRgb: readonly [number, number, number];
  readonly shallowColorRgb: readonly [number, number, number];
  readonly absorptionCoeff: readonly [number, number, number];
  readonly roughness: number;
  readonly waveSpeedMps: number;
  readonly normalScale: number;
  readonly shorelineFoamDepthFt: number;
  readonly fresnelBias: number;
}

export interface TriStateMaterialSpec {
  readonly id: string;
  readonly displayName: string;
  readonly surfaceType: SemanticSurfaceType;
  readonly license: 'Apache-2.0' | 'CC0-1.0';
  readonly proceduralPattern: 'clay_noise' | 'foliage' | 'water_ripple' | 'concrete' | 'limestone' | 'brick' | 'standing_seam' | 'asphalt' | 'glass' | 'gypsum' | 'timber';
  readonly cityJsonMaterial: CityJsonMaterialDef;
  readonly cityJsonTexture: CityJsonTextureDef;
  readonly gltfPbr: Gltf2PbrMaterial;
  readonly waterUniforms?: WaterShaderUniforms;
}

export const TRI_STATE_MATERIAL_LIBRARY: readonly TriStateMaterialSpec[] = [
  {
    id: 'ALLUVIAL_CLAY_TERRAIN',
    displayName: 'Ohio-Wabash Alluvial Floodplain Clay',
    surfaceType: 'GroundSurface',
    license: 'CC0-1.0',
    proceduralPattern: 'clay_noise',
    cityJsonMaterial: {
      name: 'AlluvialClayTerrain',
      ambientIntensity: 0.35,
      diffuseColor: [0.36, 0.31, 0.24],
      emissiveColor: [0, 0, 0],
      specularColor: [0.08, 0.08, 0.07],
      shininess: 0.08,
      transparency: 0,
      isSmooth: true,
    },
    cityJsonTexture: {
      type: 'PNG',
      image: 'textures/tristate/alluvial_clay_albedo.png',
      wrapMode: 'wrap',
      textureType: 'typical',
    },
    gltfPbr: {
      name: 'AlluvialClayTerrain',
      pbrMetallicRoughness: { baseColorFactor: [0.36, 0.31, 0.24, 1.0], metallicFactor: 0.0, roughnessFactor: 0.92 },
      alphaMode: 'OPAQUE',
      doubleSided: false,
    },
  },
  {
    id: 'RIPARIAN_VEGETATION',
    displayName: 'Bottomland Hardwood & Riparian Buffer',
    surfaceType: 'GroundSurface',
    license: 'CC0-1.0',
    proceduralPattern: 'foliage',
    cityJsonMaterial: {
      name: 'RiparianVegetation',
      ambientIntensity: 0.3,
      diffuseColor: [0.19, 0.35, 0.18],
      emissiveColor: [0, 0, 0],
      specularColor: [0.05, 0.08, 0.05],
      shininess: 0.05,
      transparency: 0,
      isSmooth: true,
    },
    cityJsonTexture: {
      type: 'PNG',
      image: 'textures/tristate/riparian_canopy_albedo.png',
      wrapMode: 'wrap',
      textureType: 'typical',
    },
    gltfPbr: {
      name: 'RiparianVegetation',
      pbrMetallicRoughness: { baseColorFactor: [0.19, 0.35, 0.18, 1.0], metallicFactor: 0.0, roughnessFactor: 0.88 },
      alphaMode: 'OPAQUE',
      doubleSided: true,
    },
  },
  {
    id: 'OHIO_RIVER_WATER',
    displayName: 'Ohio & Wabash River Hydrodynamic Water',
    surfaceType: 'WaterSurface',
    license: 'Apache-2.0',
    proceduralPattern: 'water_ripple',
    cityJsonMaterial: {
      name: 'OhioRiverWater',
      ambientIntensity: 0.25,
      diffuseColor: [0.09, 0.24, 0.31],
      emissiveColor: [0, 0, 0],
      specularColor: [0.75, 0.82, 0.88],
      shininess: 0.85,
      transparency: 0.28,
      isSmooth: true,
    },
    cityJsonTexture: {
      type: 'PNG',
      image: 'textures/tristate/river_water_normal.png',
      wrapMode: 'wrap',
      textureType: 'typical',
    },
    gltfPbr: {
      name: 'OhioRiverWater',
      pbrMetallicRoughness: { baseColorFactor: [0.09, 0.24, 0.31, 0.78], metallicFactor: 0.05, roughnessFactor: 0.12 },
      alphaMode: 'BLEND',
      doubleSided: true,
    },
    waterUniforms: {
      deepColorRgb: [0.04, 0.13, 0.18],
      shallowColorRgb: [0.24, 0.38, 0.34],
      absorptionCoeff: [0.42, 0.19, 0.14],
      roughness: 0.12,
      waveSpeedMps: 1.45,
      normalScale: 0.65,
      shorelineFoamDepthFt: 0.75,
      fresnelBias: 0.04,
    },
  },
  {
    id: 'CONCRETE_FLOODWALL_LEVEE',
    displayName: 'USACE Reinforced Concrete Floodwall',
    surfaceType: 'FloodwallSurface',
    license: 'CC0-1.0',
    proceduralPattern: 'concrete',
    cityJsonMaterial: {
      name: 'ConcreteFloodwall',
      ambientIntensity: 0.3,
      diffuseColor: [0.64, 0.65, 0.63],
      emissiveColor: [0, 0, 0],
      specularColor: [0.18, 0.18, 0.18],
      shininess: 0.15,
      transparency: 0,
      isSmooth: false,
    },
    cityJsonTexture: {
      type: 'PNG',
      image: 'textures/tristate/usace_concrete_albedo.png',
      wrapMode: 'wrap',
      textureType: 'typical',
    },
    gltfPbr: {
      name: 'ConcreteFloodwall',
      pbrMetallicRoughness: { baseColorFactor: [0.64, 0.65, 0.63, 1.0], metallicFactor: 0.0, roughnessFactor: 0.84 },
      alphaMode: 'OPAQUE',
      doubleSided: false,
    },
  },
  {
    id: 'LIMESTONE_FOUNDATION',
    displayName: 'Indiana Limestone Foundation & Pier',
    surfaceType: 'WallSurface',
    license: 'CC0-1.0',
    proceduralPattern: 'limestone',
    cityJsonMaterial: {
      name: 'IndianaLimestone',
      ambientIntensity: 0.3,
      diffuseColor: [0.76, 0.73, 0.66],
      emissiveColor: [0, 0, 0],
      specularColor: [0.15, 0.15, 0.14],
      shininess: 0.18,
      transparency: 0,
      isSmooth: false,
    },
    cityJsonTexture: {
      type: 'PNG',
      image: 'textures/tristate/indiana_limestone_albedo.png',
      wrapMode: 'wrap',
      textureType: 'typical',
    },
    gltfPbr: {
      name: 'IndianaLimestone',
      pbrMetallicRoughness: { baseColorFactor: [0.76, 0.73, 0.66, 1.0], metallicFactor: 0.0, roughnessFactor: 0.78 },
      alphaMode: 'OPAQUE',
      doubleSided: false,
    },
  },
  {
    id: 'BRICK_MASONRY_WALL',
    displayName: 'Tri-State Historic Brick Masonry',
    surfaceType: 'WallSurface',
    license: 'CC0-1.0',
    proceduralPattern: 'brick',
    cityJsonMaterial: {
      name: 'HistoricBrickMasonry',
      ambientIntensity: 0.28,
      diffuseColor: [0.56, 0.27, 0.21],
      emissiveColor: [0, 0, 0],
      specularColor: [0.12, 0.1, 0.1],
      shininess: 0.14,
      transparency: 0,
      isSmooth: false,
    },
    cityJsonTexture: {
      type: 'PNG',
      image: 'textures/tristate/historic_brick_albedo.png',
      wrapMode: 'wrap',
      textureType: 'typical',
    },
    gltfPbr: {
      name: 'HistoricBrickMasonry',
      pbrMetallicRoughness: { baseColorFactor: [0.56, 0.27, 0.21, 1.0], metallicFactor: 0.0, roughnessFactor: 0.82 },
      alphaMode: 'OPAQUE',
      doubleSided: false,
    },
  },
  {
    id: 'STANDING_SEAM_METAL_ROOF',
    displayName: 'Standing-Seam Galvanized Metal Roof',
    surfaceType: 'RoofSurface',
    license: 'CC0-1.0',
    proceduralPattern: 'standing_seam',
    cityJsonMaterial: {
      name: 'StandingSeamMetalRoof',
      ambientIntensity: 0.25,
      diffuseColor: [0.38, 0.43, 0.48],
      emissiveColor: [0, 0, 0],
      specularColor: [0.62, 0.66, 0.7],
      shininess: 0.68,
      transparency: 0,
      isSmooth: false,
    },
    cityJsonTexture: {
      type: 'PNG',
      image: 'textures/tristate/standing_seam_roof_albedo.png',
      wrapMode: 'wrap',
      textureType: 'typical',
    },
    gltfPbr: {
      name: 'StandingSeamMetalRoof',
      pbrMetallicRoughness: { baseColorFactor: [0.38, 0.43, 0.48, 1.0], metallicFactor: 0.78, roughnessFactor: 0.34 },
      alphaMode: 'OPAQUE',
      doubleSided: false,
    },
  },
  {
    id: 'ASPHALT_ROADWAY',
    displayName: 'Riverfront Asphalt Transportation Corridor',
    surfaceType: 'RoadSurface',
    license: 'CC0-1.0',
    proceduralPattern: 'asphalt',
    cityJsonMaterial: {
      name: 'AsphaltRoadway',
      ambientIntensity: 0.2,
      diffuseColor: [0.22, 0.23, 0.25],
      emissiveColor: [0, 0, 0],
      specularColor: [0.1, 0.1, 0.1],
      shininess: 0.1,
      transparency: 0,
      isSmooth: true,
    },
    cityJsonTexture: {
      type: 'PNG',
      image: 'textures/tristate/asphalt_road_albedo.png',
      wrapMode: 'wrap',
      textureType: 'typical',
    },
    gltfPbr: {
      name: 'AsphaltRoadway',
      pbrMetallicRoughness: { baseColorFactor: [0.22, 0.23, 0.25, 1.0], metallicFactor: 0.0, roughnessFactor: 0.89 },
      alphaMode: 'OPAQUE',
      doubleSided: false,
    },
  },
  {
    id: 'ARCHITECTURAL_GLASS',
    displayName: 'LOD3/LOD4 Architectural Window Glazing',
    surfaceType: 'Window',
    license: 'CC0-1.0',
    proceduralPattern: 'glass',
    cityJsonMaterial: {
      name: 'ArchitecturalGlass',
      ambientIntensity: 0.2,
      diffuseColor: [0.48, 0.68, 0.78],
      emissiveColor: [0, 0, 0],
      specularColor: [0.92, 0.96, 1.0],
      shininess: 0.95,
      transparency: 0.65,
      isSmooth: true,
    },
    cityJsonTexture: {
      type: 'PNG',
      image: 'textures/tristate/window_glass_albedo.png',
      wrapMode: 'clamp',
      textureType: 'typical',
    },
    gltfPbr: {
      name: 'ArchitecturalGlass',
      pbrMetallicRoughness: { baseColorFactor: [0.48, 0.68, 0.78, 0.35], metallicFactor: 0.1, roughnessFactor: 0.08 },
      alphaMode: 'BLEND',
      doubleSided: true,
    },
  },
  {
    id: 'INTERIOR_GYPSUM_WALL',
    displayName: 'LOD4 Interior Partition Wall',
    surfaceType: 'InteriorWallSurface',
    license: 'CC0-1.0',
    proceduralPattern: 'gypsum',
    cityJsonMaterial: {
      name: 'InteriorGypsumWall',
      ambientIntensity: 0.4,
      diffuseColor: [0.89, 0.88, 0.84],
      emissiveColor: [0, 0, 0],
      specularColor: [0.1, 0.1, 0.1],
      shininess: 0.12,
      transparency: 0,
      isSmooth: true,
    },
    cityJsonTexture: {
      type: 'PNG',
      image: 'textures/tristate/interior_gypsum_albedo.png',
      wrapMode: 'wrap',
      textureType: 'typical',
    },
    gltfPbr: {
      name: 'InteriorGypsumWall',
      pbrMetallicRoughness: { baseColorFactor: [0.89, 0.88, 0.84, 1.0], metallicFactor: 0.0, roughnessFactor: 0.85 },
      alphaMode: 'OPAQUE',
      doubleSided: true,
    },
  },
  {
    id: 'TIMBER_FLOOR',
    displayName: 'LOD4 Interior Hardwood Floor & Door',
    surfaceType: 'FloorSurface',
    license: 'CC0-1.0',
    proceduralPattern: 'timber',
    cityJsonMaterial: {
      name: 'TimberFloor',
      ambientIntensity: 0.32,
      diffuseColor: [0.49, 0.34, 0.21],
      emissiveColor: [0, 0, 0],
      specularColor: [0.22, 0.18, 0.14],
      shininess: 0.3,
      transparency: 0,
      isSmooth: true,
    },
    cityJsonTexture: {
      type: 'PNG',
      image: 'textures/tristate/timber_floor_albedo.png',
      wrapMode: 'wrap',
      textureType: 'typical',
    },
    gltfPbr: {
      name: 'TimberFloor',
      pbrMetallicRoughness: { baseColorFactor: [0.49, 0.34, 0.21, 1.0], metallicFactor: 0.0, roughnessFactor: 0.56 },
      alphaMode: 'OPAQUE',
      doubleSided: false,
    },
  },
];

export interface CityJson20AppearanceBlock {
  readonly 'default-theme-material': 'tristate-pbr';
  readonly 'default-theme-texture': 'tristate-textures';
  readonly materials: readonly CityJsonMaterialDef[];
  readonly textures: readonly CityJsonTextureDef[];
  readonly 'vertices-texture': readonly [number, number][];
}

export function buildCityJson20Appearance(): CityJson20AppearanceBlock {
  return {
    'default-theme-material': 'tristate-pbr',
    'default-theme-texture': 'tristate-textures',
    materials: TRI_STATE_MATERIAL_LIBRARY.map((m) => m.cityJsonMaterial),
    textures: TRI_STATE_MATERIAL_LIBRARY.map((m) => m.cityJsonTexture),
    'vertices-texture': [
      [0, 0],
      [1, 0],
      [1, 1],
      [0, 1],
    ],
  };
}

export function buildGltf2PbrMaterials(): Gltf2PbrMaterial[] {
  return TRI_STATE_MATERIAL_LIBRARY.map((m) => m.gltfPbr);
}

export function getMaterialIndexBySurface(surface: SemanticSurfaceType): number {
  const idx = TRI_STATE_MATERIAL_LIBRARY.findIndex((m) => m.surfaceType === surface);
  return idx >= 0 ? idx : 0;
}

/**
 * Deterministic procedural RGBA texture synthesizer (no external paid CDN required)
 * for WebGL/WebGPU/Canvas2D material binding across all LODs.
 */
export function synthesizeMaterialTileRgba(materialId: string, sizePx = 64): Uint8Array {
  const spec = TRI_STATE_MATERIAL_LIBRARY.find((m) => m.id === materialId) ?? TRI_STATE_MATERIAL_LIBRARY[0];
  const [r0, g0, b0, a0] = spec.gltfPbr.pbrMetallicRoughness.baseColorFactor;
  const out = new Uint8Array(sizePx * sizePx * 4);

  for (let y = 0; y < sizePx; y += 1) {
    for (let x = 0; x < sizePx; x += 1) {
      let mod = 1.0;
      if (spec.proceduralPattern === 'brick') {
        const row = Math.floor(y / 8);
        const mortarY = y % 8 === 0;
        const mortarX = (x + (row % 2) * 8) % 16 === 0;
        mod = mortarX || mortarY ? 0.62 : 0.94 + ((x * 7 + y * 13) % 11) * 0.01;
      } else if (spec.proceduralPattern === 'standing_seam') {
        mod = x % 8 === 0 ? 0.72 : 0.98;
      } else if (spec.proceduralPattern === 'water_ripple') {
        const wave = Math.sin((x / sizePx) * Math.PI * 4) * Math.cos((y / sizePx) * Math.PI * 4);
        mod = 0.92 + wave * 0.12;
      } else {
        const hash = ((x * 374761393 + y * 668265263) >>> 0) % 255;
        mod = 0.9 + (hash / 255) * 0.2;
      }
      const idx = (y * sizePx + x) * 4;
      out[idx] = Math.max(0, Math.min(255, Math.round(r0 * 255 * mod)));
      out[idx + 1] = Math.max(0, Math.min(255, Math.round(g0 * 255 * mod)));
      out[idx + 2] = Math.max(0, Math.min(255, Math.round(b0 * 255 * mod)));
      out[idx + 3] = Math.max(0, Math.min(255, Math.round(a0 * 255)));
    }
  }
  return out;
}
