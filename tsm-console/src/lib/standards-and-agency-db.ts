/**
 * standards-and-agency-db.ts — Reference Data Sources, Government Agency APIs,
 * Open Standards (OGC CityGML 3.0 / CityJSON 2.0 / 3D Tiles 1.1), and
 * Open-Source Licensing Registry for the 4D Tri-State River Valley Platform.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

import type { SemanticFabricRecord } from './four-tier-semantic-index.ts';

export interface StandardsAgencyEntry {
  readonly id: string;
  readonly category: 'GOVERNMENT_AGENCY' | 'OGC_STANDARD' | 'OPEN_SOURCE_TOOL' | 'CESIUM_3D_TILES';
  readonly title: string;
  readonly authority: string;
  readonly license: string;
  readonly url: string;
  readonly summary: string;
  readonly tags: readonly string[];
}

export const STANDARDS_AND_AGENCY_DB: readonly StandardsAgencyEntry[] = [
  {
    id: 'FEMA_NFHL_REST_MAPSERVER',
    category: 'GOVERNMENT_AGENCY',
    title: 'FEMA National Flood Hazard Layer (NFHL) ArcGIS REST MapServer',
    authority: 'FEMA / DHS',
    license: 'Public Domain (U.S. Government Work)',
    url: 'https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer',
    summary: '32 live layers including FIRM Panels (3), Base Flood Elevations (16), Cross-Sections (14), Levees (23), LOMRs (1), LOMAs (34), and Flood Hazard Zones (28).',
    tags: ['fema', 'nfhl', 'dfirm', 'bfe', 'arcgis-rest', 'flood'],
  },
  {
    id: 'ESRI_ARCGIS_REST_DEV_GUIDE',
    category: 'OGC_STANDARD',
    title: 'Esri ArcGIS REST APIs Developer Reference & FEMA Basemap Attribution',
    authority: 'Esri Developer',
    license: 'Public REST API Documentation',
    url: 'https://developers.arcgis.com/search/?q=FEMA&p=api-rest',
    summary: 'FeatureServer/MapServer query pagination (resultOffset, resultRecordCount, returnIdsOnly, outSR, exceededTransferLimit) and FEMA-attributed elevation hillshade styles.',
    tags: ['arcgis', 'rest', 'fema', 'pagination', 'query'],
  },
  {
    id: 'USACE_HEC_HMS_4_15',
    category: 'GOVERNMENT_AGENCY',
    title: 'USACE HEC-HMS 4.15 Hydrologic Modeling System',
    authority: 'U.S. Army Corps of Engineers Hydrologic Engineering Center',
    license: 'Public Domain (USACE Free Software)',
    url: 'https://www.hec.usace.army.mil/confluence/hmsdocs/hmsum/4.15',
    summary: 'Basin/Meteorologic/Control specifications, SCS Curve Number & Green-Ampt loss, Clark/Snyder/SCS unit hydrographs, Muskingum-Cunge reach routing, and USGS gage import.',
    tags: ['usace', 'hec-hms', 'hydrology', 'muskingum-cunge', 'scs', 'watershed'],
  },
  {
    id: 'USACE_GEOSPATIAL_OPENDATA',
    category: 'GOVERNMENT_AGENCY',
    title: 'USACE Geospatial Open Data Portal & Hydrographic Surveys (eHydro)',
    authority: 'U.S. Army Corps of Engineers',
    license: 'Public Domain (U.S. Government Open Data)',
    url: 'https://geospatial-usace.opendata.arcgis.com/search?groupIds=df70bc1371e3468b902e657cd26fc91c',
    summary: 'Authoritative USACE channel condition & hydrographic survey datasets for Ohio/Wabash River navigation and levee reaches.',
    tags: ['usace', 'ehydro', 'hydrographic', 'bathymetry', 'opendata'],
  },
  {
    id: 'OGC_CITYGML_3_0_STANDARD',
    category: 'OGC_STANDARD',
    title: 'OGC CityGML 3.0 (Part 1 Conceptual Model 20-010 & Part 2 GML Encoding 21-006r2)',
    authority: 'Open Geospatial Consortium (OGC) & TUM Chair of Geoinformatics',
    license: 'OGC Open Standard (Royalty-Free)',
    url: 'https://www.ogc.org/standards/citygml/',
    summary: 'Replaces LOD4 with unified Space/SpaceBoundary across LOD0-3, adds Versioning (bitemporal lifespan) and Dynamizer (4D time-varying sensor/simulation data).',
    tags: ['ogc', 'citygml', 'citygml-3.0', 'dynamizer', 'versioning', 'space'],
  },
  {
    id: 'TUM_CITYGML_3_0_PROJECT',
    category: 'OGC_STANDARD',
    title: 'TUM Chair of Geoinformatics — CityGML 3.0, 3DCityDB 5.0 & Dynamizers',
    authority: 'Technical University of Munich (TUM)',
    license: 'Apache-2.0 / LGPL-3.0 (3DCityDB & Schemas)',
    url: 'https://www.asg.ed.tum.de/en/gis/projects/citygml-30/',
    summary: 'UML/GML encodings (opengeospatial/CityGML-3.0Encodings), citygml2-to-citygml3, r:trån OpenDRIVE-to-CityGML, and 4D Dynamizer web streaming.',
    tags: ['tum', 'citygml-3.0', '3dcitydb', 'dynamizer', 'rtron'],
  },
  {
    id: 'CITYGML4J_TOOLS',
    category: 'OPEN_SOURCE_TOOL',
    title: 'citygml4j / citygml-tools (CityGML <-> CityJSON CLI & Library)',
    authority: 'citygml4j',
    license: 'Apache-2.0',
    url: 'https://github.com/citygml4j/citygml-tools',
    summary: 'Open-source Apache-2.0 CLI and Java library converting CityGML 1.0/2.0/3.0 XML to/from CityJSON 1.0/1.1/2.0 with textures and ADE support.',
    tags: ['citygml4j', 'citygml-tools', 'cityjson', 'apache-2.0', 'converter'],
  },
  {
    id: 'CITYJSON_2_0_CONVERSION',
    category: 'OGC_STANDARD',
    title: 'CityJSON 2.0 Specification, Conversion Tutorials & FlatCityBuf',
    authority: 'TU Delft 3D Geoinformation',
    license: 'OGC Community Standard / MIT & BSD Open-Source Tools',
    url: 'https://www.cityjson.org/tutorials/conversion/',
    summary: 'Compact quantized JSON encoding of CityGML with integer vertex transform, cjio CLI, FlatCityBuf binary streaming, and CityJSONSequences.',
    tags: ['cityjson', 'cityjson-2.0', 'cjio', 'flatcitybuf', 'tudelft'],
  },
  {
    id: 'ARCGIS_CITYGML_3D_WORKFLOW',
    category: 'OGC_STANDARD',
    title: 'ArcGIS 3D Workflows — CityGML to I3S Scene Layer Packages',
    authority: 'Esri',
    license: 'Documentation Reference',
    url: 'https://doc.arcgis.com/en/3d/workflows/content/citygml.htm',
    summary: 'Workflows for mapping CityGML buildings, bridges, tunnels, vegetation, and street furniture into 3D scene layers.',
    tags: ['arcgis', 'citygml', 'i3s', '3d-workflows'],
  },
  {
    id: 'CITYGMLWIKI_FREEWARE_AND_KIT',
    category: 'OPEN_SOURCE_TOOL',
    title: 'KIT CityGML Examples (FZK-Haus LoD 0-4, Energy ADE) & Open-Source Freeware',
    authority: 'Karlsruhe Institute of Technology (KIT) / CityGML Wiki',
    license: 'GNU FDL / MIT (GEORES) / Apache-2.0 (citygml4j)',
    url: 'https://www.citygmlwiki.org/index.php?title=KIT_CityGML_Examples',
    summary: 'Reference FZK-Haus LoD 0-4 and CityGML 3.0 LoD 2 models, KITModelViewer (FZKViewer), CityGML2X (X3D), libcitygml, and Random3Dcity.',
    tags: ['kit', 'fzk-haus', 'lod4', 'energy-ade', 'citygml2x', 'freeware'],
  },
  {
    id: 'CESIUM_SANDCASTLE_3DTILES',
    category: 'CESIUM_3D_TILES',
    title: 'Cesium Sandcastle, CesiumJS & 3D Tiles 1.1 Tooling',
    authority: 'CesiumGS',
    license: 'Apache-2.0',
    url: 'https://sandcastle.cesium.com/',
    summary: 'Apache-2.0 CesiumJS, 3d-tiles-tools, 3d-tiles-validator, EXT_structural_metadata, evaluateColor/makeStyleDirty styling, and 4D CZML time-dynamic scenes.',
    tags: ['cesium', 'sandcastle', '3d-tiles', 'czml', 'apache-2.0', '4d'],
  },
] as const;

export function buildStandardsAndAgencySemanticRecords(provenanceSha256: string): SemanticFabricRecord[] {
  return STANDARDS_AND_AGENCY_DB.map((entry) => ({
    id: entry.id,
    kind: 'DATA_FABRIC_SOURCE',
    title: `${entry.title} [${entry.license}]`,
    horizontalEpsg: 26916,
    verticalDatum: 'NAVD88',
    geoidModel: 'GEOID18',
    provenanceSha256,
    sourcePath: entry.url,
    tags: [...entry.tags, entry.category.toLowerCase()],
    summary: `${entry.authority}: ${entry.summary}`,
  }));
}
