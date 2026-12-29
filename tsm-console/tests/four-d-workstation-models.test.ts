import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { EIGHT_COUNTY_SCOPE, getCountyBoundaryBounds, TIGERWEB_COUNTY_QUERY, validateCountyBoundaryFeature } from '../src/lib/eight-county-scope';
import { buildUniformEventRunoffInput, parsePublicBuildReceipt, parsePublishedBuildingEvidence } from '../src/lib/workstation-models';
import { computeSCSRunoff } from '../src/lib/hydrology-runoff';
import { isUsgsStationId, parseGaugeStationRegistry, safeUsgsLocationUri } from '../src/lib/usgs-station-registry';

describe('4D workstation source contracts', () => {
  it('keeps the public Pages workstation route and its CSS in the eager application entry', () => {
    const router = readFileSync(new URL('../src/lib/router.tsx', import.meta.url), 'utf8');
    const entry = readFileSync(new URL('../src/main.tsx', import.meta.url), 'utf8');
    const workflow = readFileSync(new URL('../../.github/workflows/deploy-pages.yml', import.meta.url), 'utf8');
    expect(router).toContain("VITE_TSM_PAGES_WORKSTATION_HOME === 'true'");
    expect(router).toContain("redirect('/workstation')");
    expect(router).toContain("element: <FourDWorkstationView />");
    expect(entry).toContain("./routes/FourDWorkstationView.css");
    expect(workflow).toContain("four-d-workstation-boot.cy.ts");
    expect(workflow).toContain("dist/workstation/index.html");
  });

  it('observes the MapLibre container and disposes both resize hooks', () => {
    const mapSource = readFileSync(new URL('../src/components/TriStateDigitalTwinMap.tsx', import.meta.url), 'utf8');
    expect(mapSource).toContain('new ResizeObserver(() => resizeMap())');
    expect(mapSource).toContain('resizeObserver?.observe(mapContainer)');
    expect(mapSource).toContain('resizeObserver?.disconnect()');
    expect(mapSource).toContain("window.addEventListener('resize', resizeMap, { passive: true })");
    expect(mapSource).toContain("window.removeEventListener('resize', resizeMap)");
  });

  it('uses the TIGERweb Current States and Counties service county polygon layer', () => {
    expect(TIGERWEB_COUNTY_QUERY).toBe('https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/1/query');
  });

  it('validates the public USGS station registry and restricts external links to official station URLs', () => {
    const registry = JSON.parse(readFileSync(new URL('../public/data/tsm-river-gauge-locations.geojson', import.meta.url), 'utf8')) as unknown;
    const stations = parseGaugeStationRegistry(registry);
    expect(stations.length).toBeGreaterThan(0);
    expect(stations.every((station) => isUsgsStationId(station.stationId))).toBe(true);
    expect(stations.every((station) => safeUsgsLocationUri(station.sourceUri, station.stationId) !== null)).toBe(true);
    expect(isUsgsStationId('03378500')).toBe(true);
    expect(isUsgsStationId('javascript:alert(1)')).toBe(false);
    expect(safeUsgsLocationUri('javascript:alert(1)', '03378500')).toBeNull();
    expect(safeUsgsLocationUri('https://attacker.example/monitoring-location/USGS-03378500/', '03378500')).toBeNull();
    expect(safeUsgsLocationUri('https://waterdata.usgs.gov/monitoring-location/USGS-03378500/', '03322000')).toBeNull();
    expect(parseGaugeStationRegistry({
      type: 'FeatureCollection',
      features: [
        { properties: { stationId: '03378500', name: 'Wabash River', river: 'Wabash', sourceUri: 'https://waterdata.usgs.gov/monitoring-location/USGS-03378500/' } },
        { properties: { stationId: '03378500', name: 'Duplicate', river: 'Wabash', sourceUri: 'https://waterdata.usgs.gov/monitoring-location/USGS-03378500/' } },
        { properties: { stationId: '03322000', name: 'Unsafe', river: 'Ohio', sourceUri: 'javascript:alert(1)' } },
      ],
    })).toHaveLength(1);
  });

  it('matches the committed engineering-eight Census scope exactly', () => {
    const contract = JSON.parse(readFileSync(new URL('../../data/regional/eight-county-exact-spatial-validation-v1.json', import.meta.url), 'utf8')) as { counties: Array<{ geoid: string }> };
    expect(EIGHT_COUNTY_SCOPE.map((item) => item.geoid)).toEqual(contract.counties.map((item: { geoid: string }) => item.geoid));
    expect(EIGHT_COUNTY_SCOPE).toHaveLength(8);
    expect(new Set(EIGHT_COUNTY_SCOPE.map((item) => item.geoid)).size).toBe(8);
  });

  it('accepts one exact-GEOID WGS84 TIGERweb polygon feature', () => {
    const feature = {
      type: 'Feature',
      properties: { GEOID: '18129', NAME: 'Posey County' },
      geometry: { type: 'Polygon', coordinates: [[[-88, 37], [-87, 37], [-87, 38], [-88, 37]]] },
    };
    expect(validateCountyBoundaryFeature({ type: 'FeatureCollection', features: [feature] }, '18129')).toEqual(feature);
  });

  it('derives the map extent from validated WGS84 county polygon coordinates', () => {
    const feature = {
      type: 'Feature',
      properties: { GEOID: '18129' },
      geometry: { type: 'Polygon', coordinates: [[[-88, 37], [-87, 37], [-87, 38], [-88, 37]]] },
    };
    expect(getCountyBoundaryBounds([feature])).toEqual([[-88, 37], [-87, 38]]);
  });

  it('rejects a mismatched county, malformed collection, and invalid coordinates', () => {
    const feature = {
      type: 'Feature',
      properties: { GEOID: '18163' },
      geometry: { type: 'Polygon', coordinates: [[[-88, 37], [-87, 37], [-87, 38], [-88, 37]]] },
    };
    expect(() => validateCountyBoundaryFeature({ type: 'FeatureCollection', features: [feature] }, '18129')).toThrow(/GEOID/);
    expect(() => validateCountyBoundaryFeature({ type: 'FeatureCollection', features: [] }, '18129')).toThrow(/exactly one/);
    const invalid = { ...feature, properties: { GEOID: '18129' }, geometry: { type: 'Polygon', coordinates: [[[200, 37], [201, 37], [201, 38], [200, 37]]] } };
    expect(() => validateCountyBoundaryFeature({ type: 'FeatureCollection', features: [invalid] }, '18129')).toThrow(/WGS84/);
    const openRing = { ...feature, properties: { GEOID: '18129' }, geometry: { type: 'Polygon', coordinates: [[[-88, 37], [-87, 37], [-87, 38], [-88, 38]]] } };
    expect(() => validateCountyBoundaryFeature({ type: 'FeatureCollection', features: [openRing] }, '18129')).toThrow(/not closed/);
  });

  it('builds a user-supplied uniform event hyetograph without hidden defaults', () => {
    const input = buildUniformEventRunoffInput({ curveNumber: '80', watershedAreaSqMi: '1', rainfallInches: '3', durationHours: '3' });
    expect(input.rainfallTimeHrs).toEqual([0, 3]);
    expect(input.rainfallIntensityInPerHr).toEqual([1, 0]);
    expect(computeSCSRunoff(input).totalRunoffInches).toBeCloseTo(1.25, 10);
  });

  it('rejects blank, non-finite, and out-of-range runoff inputs', () => {
    expect(() => buildUniformEventRunoffInput({ curveNumber: '', watershedAreaSqMi: '1', rainfallInches: '2', durationHours: '1' })).toThrow(/Curve Number/);
    expect(() => buildUniformEventRunoffInput({ curveNumber: '101', watershedAreaSqMi: '1', rainfallInches: '2', durationHours: '1' })).toThrow(/Curve Number/);
    expect(() => buildUniformEventRunoffInput({ curveNumber: '80', watershedAreaSqMi: '0', rainfallInches: '2', durationHours: '1' })).toThrow(/area/);
    expect(() => buildUniformEventRunoffInput({ curveNumber: '80', watershedAreaSqMi: '1', rainfallInches: '-1', durationHours: '1' })).toThrow(/rainfall/);
    expect(() => buildUniformEventRunoffInput({ curveNumber: '80', watershedAreaSqMi: '1', rainfallInches: '2', durationHours: '0' })).toThrow(/duration/);
  });

  it('validates sorted receipt inventory, byte totals, and exact artifact digests', () => {
    const rawReceipt = {
      schema: 'tsm.cesium.published-release-receipt.v1',
      classification: 'RELEASE_BYTE_INTEGRITY_ONLY',
      gitSha: 'a'.repeat(40),
      githubRunId: '12345',
      generatedAtUtc: '2026-11-29T22:00:00Z',
      fileCount: 2,
      totalAssetBytes: 579,
      publicationVerification: 'NOT_PERFORMED_BY_BUILD',
      surveyAccuracyVerified: false,
      regulatoryAcceptance: false,
      files: [
        { path: '3d-tiles/buildings-3d.json', bytes: 456, sha256: 'b'.repeat(64) },
        { path: '3d-tiles/tileset.json', bytes: 123, sha256: 'c'.repeat(64) },
      ],
    };
    const receipt = parsePublicBuildReceipt(rawReceipt);
    expect(receipt.tilesetSha256).toBe('c'.repeat(64));
    expect(receipt.tilesetBytes).toBe(123);
    expect(receipt.buildingsGeoJsonSha256).toBe('b'.repeat(64));
    expect(receipt.buildingsGeoJsonBytes).toBe(456);
    expect(receipt.surveyAccuracyVerified).toBe(false);
    expect(receipt.regulatoryAcceptance).toBe(false);
    expect(() => parsePublicBuildReceipt({ ...rawReceipt, files: [...rawReceipt.files].reverse() })).toThrow(/sorted and unique/);
    expect(() => parsePublicBuildReceipt({ ...rawReceipt, totalAssetBytes: 580 })).toThrow(/totalAssetBytes/);
  });

  it('parses the deployed metadata and labels the 22,815 / 23,082 values as counts only', () => {
    const raw = JSON.parse(readFileSync(new URL('../public/3d-tiles/tileset.json', import.meta.url), 'utf8')) as unknown;
    const evidence = parsePublishedBuildingEvidence(raw);
    expect(evidence.publishedFeatureCount).toBe(22815);
    expect(evidence.expectedAuthoritativeFeatureCount).toBe(23082);
    expect(evidence.countDifference).toBe(267);
    expect(evidence.countRatioPercent).toBeCloseTo(98.8433, 4);
    expect(evidence.sourceIdsReconciled).toBe(false);
    expect(evidence.authorityClass).toBe('DERIVED');
    expect(evidence.geojsonCountIsNotMeshCount).toBe(true);
    expect(evidence.meshCoverageIndependentlyAccepted).toBe(false);
    expect(evidence.completenessStatus).toBe('PARTIAL_SOURCE_UNVERIFIED');
  });
});
