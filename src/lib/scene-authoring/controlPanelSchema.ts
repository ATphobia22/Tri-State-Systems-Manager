export type ControlKind = 'slider' | 'toggle' | 'select' | 'number' | 'time' | 'heading';

export interface ControlDef {
  id: string;
  group: 'sun' | 'weather' | 'terrain' | 'water' | 'vegetation' | 'crowdTraffic' | 'built' | 'render';
  label: string;
  path: string;
  kind: ControlKind;
  min?: number;
  max?: number;
  step?: number;
  unit?: string;
  options?: { value: string | number; label: string }[];
  visualizationOnly?: boolean;
}

export const SCENE_AUTHORING_CONTROLS: ControlDef[] = [
  { id: 'tod', group: 'sun', label: 'Time of day', path: 'sun.timeOfDayHours', kind: 'time', min: 0, max: 24, step: 0.05, unit: 'h' },
  { id: 'doy', group: 'sun', label: 'Day of year', path: 'sun.dayOfYear', kind: 'slider', min: 1, max: 366, step: 1 },
  { id: 'exposure', group: 'sun', label: 'Exposure', path: 'sun.exposure', kind: 'slider', min: -4, max: 4, step: 0.05 },
  { id: 'atmo', group: 'sun', label: 'Atmosphere', path: 'sun.atmosphereIntensity', kind: 'slider', min: 0, max: 2, step: 0.02 },
  { id: 'clouds', group: 'weather', label: 'Cloud cover', path: 'weather.cloudCover', kind: 'slider', min: 0, max: 1, step: 0.01 },
  { id: 'rain', group: 'weather', label: 'Rain', path: 'weather.rainMmPerHour', kind: 'slider', min: 0, max: 50, step: 0.5, unit: 'mm/h' },
  { id: 'fog', group: 'weather', label: 'Fog', path: 'weather.fogDensity', kind: 'slider', min: 0, max: 1, step: 0.01 },
  { id: 'windSpd', group: 'weather', label: 'Wind speed', path: 'weather.windSpeedMps', kind: 'slider', min: 0, max: 30, step: 0.1, unit: 'm/s' },
  { id: 'windDir', group: 'weather', label: 'Wind direction', path: 'weather.windDirectionDeg', kind: 'slider', min: 0, max: 360, step: 1, unit: '°' },
  { id: 'temp', group: 'weather', label: 'Temperature', path: 'weather.temperatureC', kind: 'slider', min: -30, max: 45, step: 0.5, unit: '°C' },
  { id: 'season', group: 'weather', label: 'Season', path: 'weather.season', kind: 'select', options: [
    { value: 'winter', label: 'Winter' }, { value: 'spring', label: 'Spring' },
    { value: 'summer', label: 'Summer' }, { value: 'autumn', label: 'Autumn' },
  ]},
  { id: 'exag', group: 'terrain', label: 'Elevation exaggeration', path: 'terrain.elevationExaggeration', kind: 'slider', min: 0.1, max: 5, step: 0.1, visualizationOnly: true },
  { id: 'elevRamp', group: 'terrain', label: 'Elevation ramp', path: 'terrain.showElevationRamp', kind: 'toggle', visualizationOnly: true },
  { id: 'slope', group: 'terrain', label: 'Slope view', path: 'terrain.showSlopeDegrees', kind: 'toggle', visualizationOnly: true },
  { id: 'waterEn', group: 'water', label: 'Dynamic water', path: 'water.enabled', kind: 'toggle' },
  { id: 'waveAmp', group: 'water', label: 'Wave amplitude', path: 'water.waveAmplitudeM', kind: 'slider', min: 0, max: 1.5, step: 0.01, unit: 'm' },
  { id: 'flowSpd', group: 'water', label: 'Flow speed', path: 'water.flowSpeedMps', kind: 'slider', min: 0, max: 3, step: 0.05, unit: 'm/s' },
  { id: 'floodOv', group: 'water', label: 'Flood depth overlay', path: 'water.showFloodDepthOverlay', kind: 'toggle' },
  { id: 'vegDen', group: 'vegetation', label: 'Vegetation density', path: 'vegetation.density', kind: 'slider', min: 0, max: 1, step: 0.01 },
  { id: 'grassH', group: 'vegetation', label: 'Grass height', path: 'vegetation.grassHeightM', kind: 'slider', min: 0.02, max: 0.6, step: 0.01, unit: 'm' },
  { id: 'pedDen', group: 'crowdTraffic', label: 'Pedestrian density', path: 'crowdTraffic.pedestrianDensity', kind: 'slider', min: 0, max: 1, step: 0.01 },
  { id: 'vehDen', group: 'crowdTraffic', label: 'Vehicle density', path: 'crowdTraffic.vehicleDensity', kind: 'slider', min: 0, max: 1, step: 0.01 },
  { id: 'shadows', group: 'render', label: 'Shadows', path: 'render.shadows', kind: 'toggle' },
  { id: 'refl', group: 'render', label: 'Reflections', path: 'render.reflections', kind: 'toggle' },
  { id: 'ao', group: 'render', label: 'Ambient occlusion', path: 'render.ambientOcclusion', kind: 'toggle' },
  { id: 'quality', group: 'render', label: 'Quality', path: 'render.quality', kind: 'select', options: [
    { value: 'draft', label: 'Draft' }, { value: 'preview', label: 'Preview' }, { value: 'production', label: 'Production' },
  ]},
];

export function getControlsByGroup(group: ControlDef['group']): ControlDef[] {
  return SCENE_AUTHORING_CONTROLS.filter((c) => c.group === group);
}
