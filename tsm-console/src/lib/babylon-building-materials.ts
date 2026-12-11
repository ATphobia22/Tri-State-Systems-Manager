import type { Scene } from '@babylonjs/core/scene.js';
import type { HemisphericLight } from '@babylonjs/core/Lights/hemisphericLight.js';
import type { DirectionalLight } from '@babylonjs/core/Lights/directionalLight.js';
import { Color3, Color4 } from '@babylonjs/core/Maths/math.color.js';
import { Vector3 } from '@babylonjs/core/Maths/math.vector.js';
import { DynamicTexture } from '@babylonjs/core/Materials/Textures/dynamicTexture.js';
import { PBRMaterial } from '@babylonjs/core/Materials/PBR/pbrMaterial.js';

export type BuildingMaterialStyle = 'source-default' | 'masonry-slate' | 'limestone-copper';

export interface BabylonCameraPreset {
  readonly id: string;
  readonly label: string;
  readonly longitudeDeg?: number;
  readonly latitudeDeg?: number;
  readonly heightM?: number;
  readonly radiusM: number;
  readonly pitchRad: number;
  readonly yawRad: number;
}

export const BABYLON_CAMERA_PRESETS: readonly BabylonCameraPreset[] = [
  {
    id: 'regional-overview',
    label: 'Tileset Overview',
    radiusM: 2_800,
    pitchRad: 0.72,
    yawRad: -0.35,
  },
  {
    id: 'mount-vernon-riverfront',
    label: 'Mount Vernon 47620 Riverfront',
    longitudeDeg: -87.8950,
    latitudeDeg: 37.9323,
    heightM: 120,
    radiusM: 850,
    pitchRad: 0.95,
    yawRad: -0.45,
  },
  {
    id: 'jt-myers-dam',
    label: 'J.T. Myers Locks & Dam (KY03060)',
    longitudeDeg: -87.9983,
    latitudeDeg: 37.7972,
    heightM: 105,
    radiusM: 1_200,
    pitchRad: 0.88,
    yawRad: 0.55,
  },
  {
    id: 'point-township-confluence',
    label: 'Point Township 47620 Confluence',
    longitudeDeg: -87.9912,
    latitudeDeg: 37.8124,
    heightM: 112,
    radiusM: 1_400,
    pitchRad: 0.85,
    yawRad: -0.75,
  },
  {
    id: 'street-oblique',
    label: 'Architectural Street Oblique',
    radiusM: 340,
    pitchRad: 1.18,
    yawRad: 0.35,
  },
  {
    id: 'top-down-plan',
    label: 'Top-Down Plan View',
    radiusM: 1_800,
    pitchRad: 0.05,
    yawRad: 0.0,
  },
] as const;

export interface BuildingPresentationMaterialSet {
  readonly wallMaterial: PBRMaterial;
  readonly roofMaterial: PBRMaterial;
  dispose: () => void;
}

function createFacadeTexture(scene: Scene, style: Exclude<BuildingMaterialStyle, 'source-default'>): DynamicTexture {
  const tex = new DynamicTexture(`tsm-facade-${style}`, { width: 512, height: 512 }, scene, true);
  const ctx = tex.getContext();
  const isMasonry = style === 'masonry-slate';

  ctx.fillStyle = isMasonry ? '#8e5140' : '#cfc9bc';
  ctx.fillRect(0, 0, 512, 512);

  // Subtle horizontal masonry or limestone coursing
  ctx.strokeStyle = isMasonry ? 'rgba(235, 224, 212, 0.25)' : 'rgba(130, 124, 112, 0.22)';
  ctx.lineWidth = 2;
  for (let y = 0; y < 512; y += 16) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(512, y);
    ctx.stroke();
  }

  // Architectural window bays (4 columns x 4 stories)
  for (let row = 0; row < 4; row++) {
    for (let col = 0; col < 4; col++) {
      const x = 24 + col * 124;
      const y = 26 + row * 124;
      ctx.fillStyle = isMasonry ? '#243547' : '#2a3d4f';
      ctx.fillRect(x, y, 76, 84);
      ctx.strokeStyle = isMasonry ? '#dfd7cb' : '#f1ede4';
      ctx.lineWidth = 4;
      ctx.strokeRect(x, y, 76, 84);
      // Window mullion & subtle sky reflection
      ctx.fillStyle = 'rgba(186, 218, 240, 0.24)';
      ctx.fillRect(x + 4, y + 4, 32, 36);
    }
  }

  tex.wrapU = 1;
  tex.wrapV = 1;
  tex.uScale = 2;
  tex.vScale = 2;
  tex.update();
  return tex;
}

function createRoofTexture(scene: Scene, style: Exclude<BuildingMaterialStyle, 'source-default'>): DynamicTexture {
  const tex = new DynamicTexture(`tsm-roof-${style}`, { width: 256, height: 256 }, scene, true);
  const ctx = tex.getContext();
  const isSlate = style === 'masonry-slate';

  ctx.fillStyle = isSlate ? '#3c4552' : '#4a7568';
  ctx.fillRect(0, 0, 256, 256);

  ctx.strokeStyle = isSlate ? 'rgba(22, 27, 34, 0.45)' : 'rgba(28, 52, 46, 0.42)';
  ctx.lineWidth = 2;
  for (let x = 0; x < 256; x += 16) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, 256);
    ctx.stroke();
  }
  if (isSlate) {
    for (let y = 0; y < 256; y += 24) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(256, y);
      ctx.stroke();
    }
  }

  tex.wrapU = 1;
  tex.wrapV = 1;
  tex.uScale = 3;
  tex.vScale = 3;
  tex.update();
  return tex;
}

export function createBuildingPresentationMaterials(
  scene: Scene,
  style: Exclude<BuildingMaterialStyle, 'source-default'>,
): BuildingPresentationMaterialSet {
  const wallTex = createFacadeTexture(scene, style);
  const roofTex = createRoofTexture(scene, style);

  const wallMaterial = new PBRMaterial(`tsm-wall-pbr-${style}`, scene);
  wallMaterial.albedoTexture = wallTex;
  wallMaterial.roughness = style === 'masonry-slate' ? 0.82 : 0.76;
  wallMaterial.metallic = 0.06;

  const roofMaterial = new PBRMaterial(`tsm-roof-pbr-${style}`, scene);
  roofMaterial.albedoTexture = roofTex;
  roofMaterial.roughness = style === 'masonry-slate' ? 0.58 : 0.42;
  roofMaterial.metallic = style === 'masonry-slate' ? 0.18 : 0.45;

  return {
    wallMaterial,
    roofMaterial,
    dispose: () => {
      wallMaterial.dispose(true, true);
      roofMaterial.dispose(true, true);
      wallTex.dispose();
      roofTex.dispose();
    },
  };
}

export function applyBabylonLightingPreset(
  scene: Scene,
  ambient: HemisphericLight,
  sun: DirectionalLight,
  up: Vector3,
  hour: number,
): void {
  const clampedHour = Math.max(0, Math.min(23, Math.round(hour)));
  const isNight = clampedHour < 6 || clampedHour >= 20;
  const isGolden = !isNight && (clampedHour < 8 || clampedHour >= 16);

  // Build local east/north tangent frame from ECEF surface up
  const ref = Math.abs(up.z) < 0.9 ? new Vector3(0, 0, 1) : new Vector3(1, 0, 0);
  const east = Vector3.Cross(ref, up).normalize();
  const north = Vector3.Cross(up, east).normalize();

  const sunAngle = ((clampedHour - 6) / 14) * Math.PI;
  const elevation = isNight ? 0.35 : Math.max(0.18, Math.sin(sunAngle) * 1.15);
  const azimuth = isNight ? -0.8 : Math.cos(sunAngle) * 1.25;

  const sunDir = up
    .scale(-Math.sin(elevation))
    .add(east.scale(-Math.cos(azimuth) * 0.7))
    .add(north.scale(-Math.sin(azimuth) * 0.35))
    .normalize();
  sun.direction = sunDir;

  if (isNight) {
    scene.clearColor = new Color4(0.025, 0.045, 0.08, 1);
    ambient.intensity = 0.45;
    ambient.diffuse = new Color3(0.45, 0.58, 0.82);
    ambient.groundColor = new Color3(0.10, 0.14, 0.22);
    sun.intensity = 0.55;
    sun.diffuse = new Color3(0.55, 0.68, 0.92);
  } else if (isGolden) {
    scene.clearColor = new Color4(0.16, 0.20, 0.30, 1);
    ambient.intensity = 0.68;
    ambient.diffuse = new Color3(0.96, 0.82, 0.68);
    ambient.groundColor = new Color3(0.22, 0.26, 0.36);
    sun.intensity = 1.45;
    sun.diffuse = new Color3(1.0, 0.74, 0.46);
  } else {
    scene.clearColor = new Color4(0.11, 0.19, 0.28, 1);
    ambient.intensity = 0.82;
    ambient.diffuse = new Color3(0.95, 0.97, 1.0);
    ambient.groundColor = new Color3(0.28, 0.34, 0.40);
    sun.intensity = 1.35;
    sun.diffuse = new Color3(1.0, 0.97, 0.90);
  }
}
