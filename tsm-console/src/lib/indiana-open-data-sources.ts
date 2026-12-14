/**
 * indiana-open-data-sources.ts — Verified external data sources & timestamped snapshots for all 9 TSM counties:
 *  - AWS Registry of Open Data (USGS 3DEP LiDAR Entwine Point Tiles across IN, KY, IL)
 *  - Indiana Geological & Water Survey Digital Collections (data.igws.iu.edu)
 *  - Indiana Geographic Information Office (in.gov/gis, gio.in.gov, imagery.gio.in.gov)
 *  - Verified SHA-256 timestamped Posey IGIO snapshot (2026-10-06T00:00:00Z) & Esri ArcGIS REST Query Spec
 *
 * SPDX-License-Identifier: Apache-2.0
 */

import type { SemanticFabricRecord } from './four-tier-semantic-index.ts';

export interface UsgsAwsEptSource {
  readonly county: string;
  readonly state: 'IN' | 'KY' | 'IL';
  readonly fips: string;
  readonly seat?: string;
  readonly dfirmId?: string;
  readonly primaryGage?: string;
  readonly datasetId: string;
  readonly pointCount?: number;
  readonly eptUrl: string;
  readonly horizontalEpsg: 3857;
  readonly dataType: 'laszip';
  readonly snapshotVersion: string;
}

export const AWS_USGS_3DEP_INDIANA_EPT_SOURCES: readonly UsgsAwsEptSource[] = [
  {
    county: 'Posey County',
    state: 'IN',
    fips: '18129',
    seat: 'Mount Vernon',
    dfirmId: '18129C',
    primaryGage: 'MTVI3',
    datasetId: 'USGS_LPC_IN_WT_B12_Posey_2013_LAS_2016',
    pointCount: 1915381474,
    eptUrl: 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/USGS_LPC_IN_WT_B12_Posey_2013_LAS_2016/ept.json',
    horizontalEpsg: 3857,
    dataType: 'laszip',
    snapshotVersion: '2026-12-10T23:35:00Z',
  },
  {
    county: 'Vanderburgh County',
    state: 'IN',
    fips: '18163',
    seat: 'Evansville',
    dfirmId: '18163C',
    primaryGage: 'EVVI3',
    datasetId: 'USGS_LPC_IN_WT_B12_Vanderburgh_2013_LAS_2016',
    pointCount: 981512629,
    eptUrl: 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/USGS_LPC_IN_WT_B12_Vanderburgh_2013_LAS_2016/ept.json',
    horizontalEpsg: 3857,
    dataType: 'laszip',
    snapshotVersion: '2026-12-10T23:35:00Z',
  },
  {
    county: 'Gibson County',
    state: 'IN',
    fips: '18051',
    seat: 'Princeton',
    dfirmId: '18051C',
    primaryGage: '03378500',
    datasetId: 'USGS_LPC_IN_WT_B12_Gibson_2013_LAS_2016',
    pointCount: 1991558989,
    eptUrl: 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/USGS_LPC_IN_WT_B12_Gibson_2013_LAS_2016/ept.json',
    horizontalEpsg: 3857,
    dataType: 'laszip',
    snapshotVersion: '2026-12-10T23:35:00Z',
  },
  {
    county: 'Warrick County',
    state: 'IN',
    fips: '18173',
    seat: 'Boonville',
    dfirmId: '18173C',
    primaryGage: 'NWBI3',
    datasetId: 'USGS_LPC_IN_WT_B12_Warrick_2013_LAS_2016',
    pointCount: 1645442273,
    eptUrl: 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/USGS_LPC_IN_WT_B12_Warrick_2013_LAS_2016/ept.json',
    horizontalEpsg: 3857,
    dataType: 'laszip',
    snapshotVersion: '2026-12-10T23:35:00Z',
  },
] as const;

export const TRI_STATE_ALL_COUNTIES_EPT_SOURCES: readonly UsgsAwsEptSource[] = [
  ...AWS_USGS_3DEP_INDIANA_EPT_SOURCES,
  {
    county: 'Union County',
    state: 'KY',
    fips: '21225',
    seat: 'Morganfield',
    dfirmId: '21225C',
    primaryGage: 'UNIK2',
    datasetId: 'KY_Statewide_1_2021',
    eptUrl: 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/KY_Statewide_1_2021/ept.json',
    horizontalEpsg: 3857,
    dataType: 'laszip',
    snapshotVersion: '2026-12-10T23:35:00Z',
  },
  {
    county: 'Henderson County',
    state: 'KY',
    fips: '21101',
    seat: 'Henderson',
    dfirmId: '21101C',
    primaryGage: 'EVVI3',
    datasetId: 'KY_Statewide_1_2021_HENDERSON',
    eptUrl: 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/KY_Statewide_1_2021/ept.json',
    horizontalEpsg: 3857,
    dataType: 'laszip',
    snapshotVersion: '2026-12-10T23:35:00Z',
  },
  {
    county: 'Gallatin County',
    state: 'IL',
    fips: '17059',
    seat: 'Shawneetown',
    dfirmId: '17059C',
    primaryGage: 'SHWI2',
    datasetId: 'IL_HicksDome_FluorsparDist_2_2019',
    eptUrl: 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/IL_HicksDome_FluorsparDist_2_2019/ept.json',
    horizontalEpsg: 3857,
    dataType: 'laszip',
    snapshotVersion: '2026-12-10T23:35:00Z',
  },
  {
    county: 'White County',
    state: 'IL',
    fips: '17193',
    seat: 'Carmi',
    dfirmId: '17193C',
    primaryGage: '03378500',
    datasetId: 'USGS_LPC_IL_District7_Edwards_2014_LAS_2017',
    eptUrl: 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/USGS_LPC_IL_District7_Edwards_2014_LAS_2017/ept.json',
    horizontalEpsg: 3857,
    dataType: 'laszip',
    snapshotVersion: '2026-12-10T23:35:00Z',
  },
  {
    county: 'Wabash County',
    state: 'IL',
    fips: '17185',
    seat: 'Mount Carmel',
    dfirmId: '17185C',
    primaryGage: 'MTCI2',
    datasetId: 'USGS_LPC_IL_District7_Wabash_2014_LAS_2017',
    eptUrl: 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/USGS_LPC_IL_District7_Wabash_2014_LAS_2017/ept.json',
    horizontalEpsg: 3857,
    dataType: 'laszip',
    snapshotVersion: '2026-12-10T23:35:00Z',
  },
] as const;

export const IGWS_AND_IGIO_REFERENCES = [
  {
    id: 'IGWS_MT_VERNON_QUAD_93307',
    title: 'IGWS Posey County / Mt. Vernon Quad Geophysical Log (ref=93307)',
    url: 'https://data.igws.iu.edu/pages/download.php?direct=1&noattach=true&ref=93307&ext=pdf',
    summary: 'Indiana Geological & Water Survey subsurface & elevation record for Posey County, Mt. Vernon Quad T.7S R.14W S.14.',
  },
  {
    id: 'IGWS_SHADED_RELIEF_DEM_39292',
    title: 'IGWS Shaded Relief DEM of Indiana (ref=39292)',
    url: 'https://data.igws.iu.edu/pages/download.php?direct=1&noattach=true&ref=39292&ext=pdf',
    summary: 'IGWS Digital Collections statewide DEM shaded relief reference.',
  },
  {
    id: 'IGIO_PORTAL_INDEX',
    title: 'Indiana Geographic Information Office (IGIO) & IndianaMap Hub',
    url: 'https://www.in.gov/gis/index',
    summary: 'Official IndianaMap Data Gallery, 2025-2028 Orthoimagery & LiDAR Program, and Data Harvest.',
  },
  {
    id: 'IGIO_POSEY_SNAPSHOT_20261006',
    title: 'Verified Posey County IGIO Building Footprints Snapshot (2026-10-06T00:00:00Z)',
    url: 'https://github.com/ATphobia22/Tri-State-Systems-Manager/releases/download/igio-posey-20261006/posey-buildings-igio-23082.geojson',
    summary: 'SHA-256 pinned timestamped snapshot (23,082 Posey footprints, sha256 d8a46b86...bb559f) used when gisdata.in.gov returns HTTP 503.',
  },
  {
    id: 'TRI_STATE_ALL_COUNTIES_SNAPSHOT_V1',
    title: 'TSM Tri-State 9-County Verified Timestamped Snapshot Manifest (2026-12-14T16:51:23Z)',
    url: 'public/data/counties/tri-state-counties-verified-snapshot.json',
    summary: 'SHA-256 sealed boundary, PDAL, DFIRM, and AWS 3DEP EPT snapshot across all 9 Tri-State counties (IN, KY, IL).',
  },
  {
    id: 'ARCGIS_REST_FEATURE_QUERY_SPEC',
    title: 'Esri ArcGIS REST API — Feature Service Query & Pagination Reference',
    url: 'https://developers.arcgis.com/rest/services-reference/enterprise/query-feature-service-layer/',
    summary: 'Official specification for resultOffset, resultRecordCount, returnIdsOnly, outSR, and exceededTransferLimit pagination. Note: services.arcgis.com/hBEMHCkbQdfV906F Building_Footprint (Pune/India, EPSG:3857) is excluded from Indiana spatial fabrics.',
  },
] as const;

export function buildIndianaOpenDataSemanticRecords(provenanceSha256: string): SemanticFabricRecord[] {
  const eptRecords: SemanticFabricRecord[] = TRI_STATE_ALL_COUNTIES_EPT_SOURCES.map((src) => {
    const ptsLabel = src.pointCount ? ` (${(src.pointCount / 1e9).toFixed(2)}B pts)` : '';
    return {
      id: src.datasetId,
      kind: 'DATA_FABRIC_SOURCE',
      title: `AWS USGS 3DEP LiDAR EPT — ${src.county}, ${src.state}${ptsLabel}`,
      horizontalEpsg: src.horizontalEpsg,
      verticalDatum: 'UNSPECIFIED_EPT_RAW',
      geoidModel: 'UNSPECIFIED',
      provenanceSha256,
      sourcePath: src.eptUrl,
      tags: ['aws', 'usgs-lidar', 'ept', 'potree', src.county.toLowerCase(), src.state.toLowerCase(), src.fips, src.snapshotVersion],
      summary: `Public AWS Open Data Entwine Point Tiles (${src.dataType}, EPSG:3857, snapshot ${src.snapshotVersion}). Screening only until reprojected to EPSG:2966/26916 + NAVD88/GEOID18.`,
    };
  });

  const refRecords: SemanticFabricRecord[] = IGWS_AND_IGIO_REFERENCES.map((ref) => ({
    id: ref.id,
    kind: 'DATA_FABRIC_SOURCE',
    title: ref.title,
    horizontalEpsg: 3857,
    verticalDatum: 'REFERENCE_ARCHIVE',
    geoidModel: 'UNSPECIFIED',
    provenanceSha256,
    sourcePath: ref.url,
    tags: ['igws', 'igio', 'indiana', 'tri-state', 'posey', 'mount-vernon'],
    summary: ref.summary,
  }));

  return [...eptRecords, ...refRecords];
}
