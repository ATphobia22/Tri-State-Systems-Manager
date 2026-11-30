/** Tri-State public mapping layer contracts — no invented geometries. */
export const CANONICAL_EPSG = 26916 as const;
export const KY_FROM_ABOVE = {
  stac: 'https://spved5ihrl.execute-api.us-west-2.amazonaws.com',
  s3Http: 'https://kyfromabove.s3.us-west-2.amazonaws.com',
  nativeCrs: 'EPSG:3089',
  canonicalCrs: 'EPSG:26916',
  products: ['dem_phase1', 'dem_phase2', 'dem_phase3', 'ortho_phase2', 'lidar'] as const,
  portal: 'https://kyfromabove.ky.gov/',
} as const;
export const IL_ILHMP = {
  portal: 'https://clearinghouse.isgs.illinois.edu/data/elevation/lidar/',
  heightModernization: 'https://clearinghouse.isgs.illinois.edu/data/elevation/illinois-height-modernization-ilhmp',
  canonicalCrs: 'EPSG:26916',
} as const;
export const FEMA_NFHL = {
  mapServer: 'https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer',
  layers: { floodHazardZones: 28, baseFloodElevations: 16, firmPanels: 3, crossSections: 14 },
  attribution: 'FEMA National Flood Hazard Layer (effective)',
} as const;
export const HENDERSON_KY_GIS = {
  featureServer: 'https://services.arcgis.com/Iwwqwcdc5CWG2jt9/ArcGIS/rest/services/HCCGIS_webmap_WFL1/FeatureServer',
  layers: { addresses: 3, parcels: 5, zoningCity: 8, zoningCorydon: 9, cityLimits: 34 },
} as const;
export const KY_FLOOD_PORTAL = {
  library: 'https://watermaps.ky.gov/Kentucky_Flood_Data_Library/',
  openData: 'https://opengisdata.ky.gov/',
} as const;
export interface CountyFabricRef {
  fips: string; state: 'IN' | 'KY' | 'IL'; name: string;
  elevationSources: string[]; floodSources: string[]; parcelSources: string[];
  runnableElevation: boolean;
}
export const TRI_STATE_COUNTY_FABRICS: CountyFabricRef[] = [
  { fips: '18129', state: 'IN', name: 'Posey', elevationSources: ['USGS_EPT:USGS_LPC_IN_WT_B12_Posey_2013_LAS_2016'], floodSources: ['FEMA_NFHL'], parcelSources: ['Posey_County_Assessor_public'], runnableElevation: true },
  { fips: '21225', state: 'KY', name: 'Union', elevationSources: ['KyFromAbove_STAC', 'USGS_EPT:USGS_LPC_KY_KYAPED_Area2_2012_LAS_2017'], floodSources: ['FEMA_NFHL', 'KY_Flood_Hazard_Portal'], parcelSources: ['UNION_KY_PVA'], runnableElevation: true },
  { fips: '21101', state: 'KY', name: 'Henderson', elevationSources: ['KyFromAbove_STAC', 'USGS_EPT:USGS_LPC_KY_KYAPED_Area2_2012_LAS_2017'], floodSources: ['FEMA_NFHL', 'KY_Flood_Hazard_Portal'], parcelSources: ['HENDERSON_KY_GIS'], runnableElevation: true },
  { fips: '17059', state: 'IL', name: 'Gallatin', elevationSources: ['ILHMP_Clearinghouse_LAS_2011', 'ILHMP_Clearinghouse_LAS_2020'], floodSources: ['FEMA_NFHL'], parcelSources: ['County_Assessor'], runnableElevation: false },
  { fips: '17193', state: 'IL', name: 'White', elevationSources: ['USGS_EPT:USGS_LPC_IL_District7_Edwards_2014_LAS_2017', 'ILHMP_Clearinghouse'], floodSources: ['FEMA_NFHL'], parcelSources: ['County_Assessor'], runnableElevation: true },
  { fips: '17185', state: 'IL', name: 'Wabash', elevationSources: ['USGS_EPT:USGS_LPC_IL_District7_Wabash_2014_LAS_2017'], floodSources: ['FEMA_NFHL'], parcelSources: ['County_Assessor'], runnableElevation: true },
];
export function layersForCounty(fips: string): CountyFabricRef | undefined {
  return TRI_STATE_COUNTY_FABRICS.find((c) => c.fips === fips);
}
