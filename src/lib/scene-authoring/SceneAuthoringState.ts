export type Season = 'winter' | 'spring' | 'summer' | 'autumn';
export type RenderQuality = 'draft' | 'preview' | 'production';

export interface SunAtmosphereControls {
  timeOfDayHours: number;
  dayOfYear: number;
  sunAzimuthDeg: number | null;
  sunElevationDeg: number | null;
  exposure: number;
  atmosphereIntensity: number;
  rayleighScale: number;
}

export interface WeatherControls {
  cloudCover: number;
  rainMmPerHour: number;
  fogDensity: number;
  windSpeedMps: number;
  windDirectionDeg: number;
  temperatureC: number;
  season: Season;
}

export interface TerrainControls {
  elevationExaggeration: number;
  showElevationRamp: boolean;
  showSlopeDegrees: boolean;
  slopeThresholdDeg: number;
  surfaceMaterialId: string;
  sculptBrushRadiusM: number;
  sculptStrengthM: number;
  sculptEnabled: boolean;
}

export interface WaterControls {
  enabled: boolean;
  waveAmplitudeM: number;
  waveLengthM: number;
  flowDirectionDeg: number;
  flowSpeedMps: number;
  shorelineBlendM: number;
  floodDepthMaxM: number;
  showFloodDepthOverlay: boolean;
  waterSurfaceSource: 'none' | 'gage' | 'scenario';
  scenarioId: string | null;
}

export interface VegetationControls {
  density: number;
  speciesPreset: string;
  seasonalBlend: number;
  grassHeightM: number;
  windResponse: number;
  showCanopy: boolean;
}

export interface CrowdTrafficControls {
  pedestrianDensity: number;
  pedestrianSpeedMps: number;
  vehicleDensity: number;
  vehicleMix: { passenger: number; lightTruck: number; heavy: number };
  trafficBehavior: 'calm' | 'normal' | 'congested';
  seed: number;
}

export interface BuiltEnvironmentControls {
  buildingMaterialPreset: string;
  facadeVariant: number;
  roofStyle: string;
  roadMaterialPreset: string;
  streetFurnitureDensity: number;
  showUtilitiesOverlay: boolean;
}

export interface RenderControls {
  shadows: boolean;
  shadowSoftness: number;
  reflections: boolean;
  ambientOcclusion: boolean;
  aoRadiusM: number;
  quality: RenderQuality;
  maxFps: number;
  rtcEnabled: boolean;
}

export interface SceneAuthoringState {
  version: 1;
  cityId: string;
  sun: SunAtmosphereControls;
  weather: WeatherControls;
  terrain: TerrainControls;
  water: WaterControls;
  vegetation: VegetationControls;
  crowdTraffic: CrowdTrafficControls;
  built: BuiltEnvironmentControls;
  render: RenderControls;
}

export const DEFAULT_SCENE_AUTHORING: SceneAuthoringState = {
  version: 1,
  cityId: 'mount-vernon-in',
  sun: { timeOfDayHours: 14.5, dayOfYear: 172, sunAzimuthDeg: null, sunElevationDeg: null, exposure: 0.0, atmosphereIntensity: 1.0, rayleighScale: 1.0 },
  weather: { cloudCover: 0.25, rainMmPerHour: 0, fogDensity: 0.05, windSpeedMps: 3.5, windDirectionDeg: 220, temperatureC: 22, season: 'summer' },
  terrain: { elevationExaggeration: 1.0, showElevationRamp: false, showSlopeDegrees: false, slopeThresholdDeg: 15, surfaceMaterialId: 'soil_loam', sculptBrushRadiusM: 25, sculptStrengthM: 0.5, sculptEnabled: false },
  water: { enabled: true, waveAmplitudeM: 0.15, waveLengthM: 12, flowDirectionDeg: 180, flowSpeedMps: 0.4, shorelineBlendM: 3, floodDepthMaxM: 5, showFloodDepthOverlay: false, waterSurfaceSource: 'none', scenarioId: null },
  vegetation: { density: 0.6, speciesPreset: 'ohio_valley_mixed', seasonalBlend: 1.0, grassHeightM: 0.12, windResponse: 0.7, showCanopy: true },
  crowdTraffic: { pedestrianDensity: 0.2, pedestrianSpeedMps: 1.3, vehicleDensity: 0.15, vehicleMix: { passenger: 0.75, lightTruck: 0.2, heavy: 0.05 }, trafficBehavior: 'normal', seed: 47620 },
  built: { buildingMaterialPreset: 'brick_midwest', facadeVariant: 0, roofStyle: 'gable_asphalt', roadMaterialPreset: 'asphalt_worn', streetFurnitureDensity: 0.4, showUtilitiesOverlay: false },
  render: { shadows: true, shadowSoftness: 0.35, reflections: true, ambientOcclusion: true, aoRadiusM: 1.5, quality: 'preview', maxFps: 60, rtcEnabled: true },
};

export function clamp01(v: number): number {
  return Math.min(1, Math.max(0, v));
}

export function normalizeSceneAuthoring(
  partial: Partial<SceneAuthoringState> & { cityId?: string },
): SceneAuthoringState {
  const base = structuredClone(DEFAULT_SCENE_AUTHORING);
  const merged: SceneAuthoringState = {
    ...base,
    ...partial,
    version: 1,
    cityId: partial.cityId ?? base.cityId,
    sun: { ...base.sun, ...partial.sun },
    weather: { ...base.weather, ...partial.weather },
    terrain: { ...base.terrain, ...partial.terrain },
    water: { ...base.water, ...partial.water },
    vegetation: { ...base.vegetation, ...partial.vegetation },
    crowdTraffic: {
      ...base.crowdTraffic,
      ...partial.crowdTraffic,
      vehicleMix: { ...base.crowdTraffic.vehicleMix, ...partial.crowdTraffic?.vehicleMix },
    },
    built: { ...base.built, ...partial.built },
    render: { ...base.render, ...partial.render },
  };
  merged.weather.cloudCover = clamp01(merged.weather.cloudCover);
  merged.weather.fogDensity = clamp01(merged.weather.fogDensity);
  merged.vegetation.density = clamp01(merged.vegetation.density);
  merged.crowdTraffic.pedestrianDensity = clamp01(merged.crowdTraffic.pedestrianDensity);
  merged.crowdTraffic.vehicleDensity = clamp01(merged.crowdTraffic.vehicleDensity);
  if (merged.terrain.elevationExaggeration < 0.1) merged.terrain.elevationExaggeration = 0.1;
  if (merged.terrain.elevationExaggeration > 5) merged.terrain.elevationExaggeration = 5;
  return merged;
}
