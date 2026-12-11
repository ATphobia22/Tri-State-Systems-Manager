import triStateCounties from '../data/tri_state_counties.json';

export interface RiverValleyCameraPreset {
  readonly id: string;
  readonly label: string;
  readonly shortLabel: string;
  readonly kind: 'overview' | 'landmark' | 'county';
  readonly state?: string;
  readonly fips?: string;
  readonly seat?: string;
  readonly primaryGage?: string;
  readonly center: [number, number];
  readonly zoom: number;
  readonly pitch: number;
  readonly bearing: number;
}

const OVERVIEW_PRESET: RiverValleyCameraPreset = {
  id: 'engineering-eight',
  label: 'Tri-State River Valley Overview',
  shortLabel: 'Valley Overview',
  kind: 'overview',
  center: [-87.99, 37.96],
  zoom: 7.5,
  pitch: 40,
  bearing: 0,
};

const LANDMARK_PRESETS: readonly RiverValleyCameraPreset[] = [
  {
    id: 'jt-myers-dam',
    label: 'John T. Myers Locks & Dam (KY03060)',
    shortLabel: 'J.T. Myers L&D',
    kind: 'landmark',
    state: 'KY/IN',
    primaryGage: 'UNIK2',
    center: [-87.9983, 37.7972],
    zoom: 13.6,
    pitch: 58,
    bearing: -24,
  },
  {
    id: 'mount-vernon-riverfront',
    label: 'Mount Vernon 47620 Riverfront',
    shortLabel: 'Mount Vernon 47620',
    kind: 'landmark',
    state: 'IN',
    primaryGage: 'MTVI3',
    center: [-87.8950, 37.9323],
    zoom: 13.8,
    pitch: 56,
    bearing: 18,
  },
  {
    id: 'point-township-confluence',
    label: 'Point Township 47620 Confluence',
    shortLabel: 'Point Twp 47620',
    kind: 'landmark',
    state: 'IN',
    primaryGage: '03378500',
    center: [-87.9912, 37.8124],
    zoom: 12.8,
    pitch: 52,
    bearing: -35,
  },
];

const COUNTY_PRESETS: readonly RiverValleyCameraPreset[] = triStateCounties.counties.map((county) => {
  const [west, south, east, north] = county.bbox_wgs84;
  return {
    id: `county-${county.fips}`,
    label: `${county.name} County, ${county.state} (${county.seat})`,
    shortLabel: `${county.name} ${county.state}`,
    kind: 'county' as const,
    state: county.state,
    fips: county.fips,
    seat: county.seat,
    primaryGage: county.primary_gage,
    center: [(west + east) / 2, (south + north) / 2] as [number, number],
    zoom: 10.6,
    pitch: 46,
    bearing: 0,
  };
});

export const RIVER_VALLEY_CAMERA_PRESETS: readonly RiverValleyCameraPreset[] = [
  OVERVIEW_PRESET,
  ...LANDMARK_PRESETS,
  ...COUNTY_PRESETS,
];

export function findRiverValleyCameraPreset(id: string | null | undefined): RiverValleyCameraPreset {
  if (!id) return OVERVIEW_PRESET;
  return RIVER_VALLEY_CAMERA_PRESETS.find((preset) => preset.id === id) ?? OVERVIEW_PRESET;
}
