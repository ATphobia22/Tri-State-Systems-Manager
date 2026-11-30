/** Static Pages community-source contracts — no live-network claims. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const read = (p) => readFileSync(resolve(root, p), 'utf8');
const view = read('src/routes/TriStateAtlasView.tsx');
const map = read('src/components/TriStateDigitalTwinMap.tsx');
const grant = read('src/components/CommunityGrantMatrix.tsx');
const gauge = read('src/components/PagesUSGSGaugeReader.tsx');
const historic = read('src/components/CommunityFloodHistory.tsx');
const stations = JSON.parse(read('public/data/tsm-river-gauge-locations.geojson'));
const surveys = JSON.parse(read('public/data/ehydro-survey-extents.geojson'));
const floods = JSON.parse(read('src/data/community-flood-history.json'));
const workflow = read('../.github/workflows/deploy-pages.yml');
const router = read('src/lib/router.tsx');
const vite = read('vite.config.ts');

test('Pages grant inventory is a byte-identical repository source snapshot', () => {
  assert.equal(read('public/data/community-grant-matrix-2026-10-08.csv'),
    read('../docs/grants/47620-Grant-Master-Matrix-2026-10-08.csv'));
  assert.match(grant, /2026-10-08/);
  assert.match(grant, /current eligibility is unverified/);
  assert.match(view, /<CommunityGrantMatrix\s*\/>/);
});

test('Pages direct USGS reader is user-triggered, on official API and datum-aware', () => {
  assert.ok(gauge.includes("const ENDPOINT = 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/latest-continuous/items';"), 'gauge reader must use the exact official USGS endpoint');
  assert.match(gauge, /parameter_code', '00065'/);
  assert.match(gauge, /onClick=\{\(\) => void getReading\(\)\}/);
  assert.doesNotMatch(gauge, /setInterval\s*\(/);
  assert.match(gauge, /no NAVD88 conversion/);
  assert.match(view, /<PagesUSGSGaugeReader\s*\/>/);
  assert.equal(stations.features.length, 10);
  assert.ok(stations.features.every((item) => item.properties.locationOnly));
});

test('Historic flood events are cited stages, never spatial inundation surfaces', () => {
  assert.ok(floods.events.length >= 3);
  assert.ok(floods.stations.every(({ sourceUrl }) => new URL(sourceUrl).hostname === 'api.water.noaa.gov'));
  assert.equal(floods.verticalReference, 'GAGE_DATUM');
  assert.match(historic, /Each station uses its own gage datum/);
  assert.match(historic, /Flood depth at a parcel requires separate terrain and hydraulic evidence/);
  assert.match(view, /<CommunityFloodHistory\s*\/>/);
});

test('NPS and Indiana DNR layers are official, source-labeled and site-tappable', () => {
  assert.equal(surveys.features.length, 20);
  const registry = read('src/lib/regional-civic-sites.ts');
  const npsSource = registry.match(/historic:\s*'([^']+)'/)?.[1];
  assert.ok(npsSource, 'NPS authority source must be registered');
  assert.equal(new URL(npsSource).origin, 'https://mapservices.nps.gov');
  assert.equal(new URL(npsSource).pathname, '/arcgis/rest/services/cultural_resources/nrhp_locations/MapServer/0');
  assert.ok(registry.includes('Sites_StateParks/FeatureServer/8'));
  assert.ok(registry.includes('DNRGIS_DnrNPSites_DNR_IN_1/FeatureServer/18'));
  assert.ok(registry.includes('maps.dnr.illinois.gov/geoservices/rest/services/BaseLayers/MapServer/11'));
  assert.ok(registry.includes('kygisserver.ky.gov/arcgis/rest/services/WGS84WM_Services/Ky_State_Parks_Features_WGS84WM/MapServer/5'));
  assert.ok(registry.includes('maxAllowableOffset'));
  assert.ok(map.includes('atlas-civic-illinois-fill'));
  assert.ok(map.includes('atlas-civic-kentucky-points'));
  assert.ok(registry.includes('returnGeometry'));
  assert.ok(registry.includes('esriSpatialRelIntersects'));
  assert.ok(registry.includes('httpsLink'));
  assert.ok(vite.includes("'https://mapservices.nps.gov'"));
  assert.ok(vite.includes("'https://gisdata.in.gov'"));
  assert.ok(vite.includes("'https://maps.dnr.illinois.gov'"));
  assert.ok(vite.includes("'https://kygisserver.ky.gov'"));
  assert.ok(view.includes('historic: true, dnr: true, preserves: false'));
  assert.ok(view.includes('checked={regionalLayers.historic}'));
  assert.ok(view.includes('checked={regionalLayers.dnr}'));
  assert.ok(view.includes('checked={regionalLayers.illinois}'));
  assert.ok(view.includes('checked={regionalLayers.kentucky}'));
  assert.ok(map.includes('setSelectedSite(civicSiteInfo(kind, featureProps))'));
  assert.ok(map.includes('This map location is approximate'));
  assert.ok(map.includes('Ohio River Datum; no NAVD88 offset asserted'));
});

test('Berm/road/retention sketches remain client-only WGS84 planning geometry', () => {
  assert.match(view, /type ProposalMode = 'berm' \| 'road' \| 'retention'/);
  assert.match(view, /onProposalPoint=\{addProposalPoint\}/);
  assert.match(view, /HUMAN_PROPOSED_UNVERIFIED/);
  assert.match(view, /application\/geo\+json/);
  assert.match(view, /does not consume your map sketches/);
  assert.match(map, /atlas-proposals/);
});

test('Pages root selects the 4D workstation while preserving Atlas and memorial routes', () => {
  assert.match(workflow, /VITE_TSM_PAGES_WORKSTATION_HOME: 'true'/);
  assert.match(router, /VITE_TSM_PAGES_WORKSTATION_HOME/);
  assert.match(router, /redirect\('\/workstation'\)/);
  assert.match(router, /path: 'workstation'/);
  assert.match(router, /path: 'memorial'/);
  assert.match(router, /path: 'atlas'/);
  const readmeLinks = [...read('../README.md').matchAll(/\[[^\]]+\]\(([^)]+)\)/g)].map((match) => match[1]);
  assert.ok(readmeLinks.includes('https://atphobia22.github.io/Tri-State-Systems-Manager/workstation/'));
});

test('Pages publishes a direct Atlas entry on the same base path as the console', () => {
  assert.match(workflow, /cp dist\/index\.html dist\/atlas\/index\.html/);
  assert.match(workflow, /cmp -s dist\/index\.html dist\/atlas\/index\.html/);
  assert.match(workflow, /curl --fail [^\n]+\/atlas\//);
  assert.match(read('../README.md'), /https:\/\/atphobia22\.github\.io\/Tri-State-Systems-Manager\/atlas\//);
});

test('MapLibre CSS must load eagerly to prevent lazy-route stylesheet preload errors on Pages', () => {
  const main = read('src/main.tsx');
  assert.match(main, /import 'maplibre-gl\/dist\/maplibre-gl\.css'/);
  assert.match(workflow, /MapLibre stylesheet missing from eager entry CSS/);
  assert.match(workflow, /Missing built stylesheet/);
});

test('Pages Atlas route CSS is linked eagerly, not deferred to route-time preload', () => {
  const main = read('src/main.tsx');
  assert.match(main, /import '\.\/routes\/TriStateAtlasView\.css'/);
  assert.match(workflow, /TriStateAtlasView stylesheet missing from eager entry CSS/);
});

test('Pages River Watch uses the direct reader instead of a dead static /api endpoint', () => {
  const river = read('src/routes/RiverWatchView.tsx');
  assert.match(river, /<PagesUSGSGaugeReader\s*\/>/);
  assert.match(river, /VITE_TSM_PAGES_ATLAS_HOME/);
  assert.match(river, /!pages && <details/);
  assert.match(gauge, /Official monitoring location and fallback/);
  assert.match(view, /to="\/memorial"/);
});

test('Pages deep links preserve the workstation, memorial and map entry points', () => {
  const shell = read('src/components/RootLayout.tsx');
  assert.match(shell, /to: '\/workstation', label: '4D Workstation'/);
  assert.match(shell, /to: '\/memorial', label: 'Beverly Ann Tucker Memorial'/);
  assert.match(workflow, /dist\/workstation\/index\.html/);
  assert.match(workflow, /dist\/memorial\/index\.html/);
  assert.match(workflow, /dist\/river-watch\/index\.html/);
  assert.match(workflow, /dist\/cinematic\/index\.html/);
  const main = read('src/main.tsx');
  assert.match(main, /import '\.\/routes\/FourDWorkstationView\.css'/);
  assert.match(main, /import '\.\/routes\/CesiumRegionalTwinView\.css'/);
  assert.match(main, /import 'cesium\/Build\/Cesium\/Widgets\/widgets\.css'/);
  const route = read('src/routes/CesiumRegionalTwinView.tsx');
  assert.doesNotMatch(route, /import 'cesium\/Build\/Cesium\/Widgets\/widgets\.css'/);
  assert.doesNotMatch(route, /import '\.\/CesiumRegionalTwinView\.css'/);
  assert.match(workflow, /FourDWorkstationView stylesheet missing from eager entry CSS/);
  assert.match(workflow, /Lazy Pages route CSS chunk must not be emitted/);
  assert.match(workflow, /CesiumRegionalTwinView stylesheet missing from eager entry CSS/);
});

test('Atlas defaults to a visible map, not two expanded control columns', () => {
  assert.match(view, /\[leftOpen, setLeftOpen\] = useState\(false\)/);
  assert.match(view, /\[rightOpen, setRightOpen\] = useState\(false\)/);
});
