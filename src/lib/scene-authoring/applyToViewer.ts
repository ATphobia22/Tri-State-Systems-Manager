import type { SceneAuthoringState } from './SceneAuthoringState';

export interface SceneViewerAdapters {
  atmosphere?: Partial<{
    setTimeOfDayHours(h: number): void;
    setDayOfYear(d: number): void;
    setExposure(ev: number): void;
    setAtmosphereIntensity(v: number): void;
    setCloudCover(v: number): void;
    setFogDensity(v: number): void;
    setRainRate(mmPerHour: number): void;
    setWind(speedMps: number, directionDeg: number): void;
  }>;
  terrain?: Partial<{
    setElevationExaggeration(x: number): void;
    setElevationRampVisible(on: boolean): void;
    setSlopeVisible(on: boolean, thresholdDeg: number): void;
    setSurfaceMaterial(id: string): void;
  }>;
  water?: Partial<{
    setEnabled(on: boolean): void;
    setWaves(amplitudeM: number, lengthM: number): void;
    setFlow(directionDeg: number, speedMps: number): void;
    setShorelineBlend(m: number): void;
    setFloodDepthOverlay(on: boolean, maxDepthM: number): void;
  }>;
  vegetation?: Partial<{
    setDensity(v: number): void;
    setGrassHeight(m: number): void;
    setWindResponse(v: number): void;
    setCanopyVisible(on: boolean): void;
    setSeasonalBlend(v: number, season: string): void;
  }>;
  crowd?: Partial<{
    setPedestrianDensity(v: number): void;
    setVehicleDensity(v: number): void;
    setTrafficBehavior(mode: string): void;
  }>;
  built?: Partial<{
    setBuildingMaterial(preset: string): void;
    setRoofStyle(style: string): void;
    setStreetFurnitureDensity(v: number): void;
  }>;
  render?: Partial<{
    setShadows(on: boolean, softness: number): void;
    setReflections(on: boolean): void;
    setAO(on: boolean, radiusM: number): void;
    setQuality(q: string): void;
    setMaxFps(fps: number): void;
  }>;
}

export function applySceneAuthoring(state: SceneAuthoringState, adapters: SceneViewerAdapters): void {
  const a = adapters.atmosphere;
  if (a) {
    a.setTimeOfDayHours?.(state.sun.timeOfDayHours);
    a.setDayOfYear?.(state.sun.dayOfYear);
    a.setExposure?.(state.sun.exposure);
    a.setAtmosphereIntensity?.(state.sun.atmosphereIntensity);
    a.setCloudCover?.(state.weather.cloudCover);
    a.setFogDensity?.(state.weather.fogDensity);
    a.setRainRate?.(state.weather.rainMmPerHour);
    a.setWind?.(state.weather.windSpeedMps, state.weather.windDirectionDeg);
  }
  const t = adapters.terrain;
  if (t) {
    t.setElevationExaggeration?.(state.terrain.elevationExaggeration);
    t.setElevationRampVisible?.(state.terrain.showElevationRamp);
    t.setSlopeVisible?.(state.terrain.showSlopeDegrees, state.terrain.slopeThresholdDeg);
    t.setSurfaceMaterial?.(state.terrain.surfaceMaterialId);
  }
  const w = adapters.water;
  if (w) {
    w.setEnabled?.(state.water.enabled);
    w.setWaves?.(state.water.waveAmplitudeM, state.water.waveLengthM);
    w.setFlow?.(state.water.flowDirectionDeg, state.water.flowSpeedMps);
    w.setShorelineBlend?.(state.water.shorelineBlendM);
    w.setFloodDepthOverlay?.(state.water.showFloodDepthOverlay, state.water.floodDepthMaxM);
  }
  const v = adapters.vegetation;
  if (v) {
    v.setDensity?.(state.vegetation.density);
    v.setGrassHeight?.(state.vegetation.grassHeightM);
    v.setWindResponse?.(state.vegetation.windResponse);
    v.setCanopyVisible?.(state.vegetation.showCanopy);
    v.setSeasonalBlend?.(state.vegetation.seasonalBlend, state.weather.season);
  }
  const c = adapters.crowd;
  if (c) {
    c.setPedestrianDensity?.(state.crowdTraffic.pedestrianDensity);
    c.setVehicleDensity?.(state.crowdTraffic.vehicleDensity);
    c.setTrafficBehavior?.(state.crowdTraffic.trafficBehavior);
  }
  const b = adapters.built;
  if (b) {
    b.setBuildingMaterial?.(state.built.buildingMaterialPreset);
    b.setRoofStyle?.(state.built.roofStyle);
    b.setStreetFurnitureDensity?.(state.built.streetFurnitureDensity);
  }
  const r = adapters.render;
  if (r) {
    r.setShadows?.(state.render.shadows, state.render.shadowSoftness);
    r.setReflections?.(state.render.reflections);
    r.setAO?.(state.render.ambientOcclusion, state.render.aoRadiusM);
    r.setQuality?.(state.render.quality);
    r.setMaxFps?.(state.render.maxFps);
  }
}
