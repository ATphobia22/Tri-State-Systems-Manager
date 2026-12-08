import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const root = new URL('../', import.meta.url);
const router = readFileSync(new URL('src/lib/router.tsx', root), 'utf8');
const layout = readFileSync(new URL('src/components/RootLayout.tsx', root), 'utf8');
const experiences = readFileSync(new URL('src/routes/ExperiencesView.tsx', root), 'utf8');
const sceneStudio = readFileSync(new URL('src/routes/SceneStudioView.tsx', root), 'utf8');

test('every primary experience navigation destination has a route', () => {
  assert.match(layout, /to: '\/experiences'/);
  assert.match(router, /path: 'experiences'.*ExperiencesView/s);
  assert.match(router, /path: 'experience\/living-river'/);
  assert.match(router, /path: 'experience\/scenario-sandbox'/);
  assert.match(router, /path: 'experience\/evidence-storyboard'/);
  assert.match(experiences, /experience\/living-river/);
  assert.match(experiences, /experience\/scenario-sandbox/);
  assert.match(experiences, /experience\/evidence-storyboard/);
});

test('all primary live-console navigation links resolve to registered routes', () => {
  const navLinks = [...layout.matchAll(/to:\s*['"]([^'"]+)['"]/g)]
    .map((match) => match[1])
    .filter((path) => path.startsWith('/'));
  const routePaths = new Set([...router.matchAll(/path:\s*['"]([^'"]+)['"]/g)].map((match) => {
    const path = match[1];
    return path.startsWith('/') ? path : '/' + path;
  }));
  assert.ok(navLinks.length > 0, 'primary navigation should expose routes');
  for (const path of navLinks) {
    assert.ok(routePaths.has(path), 'navigation path has no registered route: ' + path);
  }
});

test('Scene Studio route is reachable from primary navigation', () => {
  assert.match(layout, /to: '\/scene-studio'/);
  assert.match(layout, /routes: \[[^\]]*'\/scene-studio'/s);
  assert.match(router, /path: 'scene-studio'.*SceneStudioView/s);
});

test('Scene Studio uses existing source-backed map layers and labels visual-only controls', () => {
  assert.match(sceneStudio, /MAP_PLANE_FABRIC/);
  assert.match(sceneStudio, /TriStateDigitalTwinMap/);
  assert.match(sceneStudio, /Visual weather effect/);
  assert.match(sceneStudio, /not live weather observations/i);
  assert.match(sceneStudio, /not changed/i);
  assert.match(sceneStudio, /No third-party pack is downloaded/i);
  assert.match(sceneStudio, /GPU budget guard/);
  assert.match(sceneStudio, /tsm-babylon-gpu-budget/);
  assert.match(sceneStudio, /gpuMemoryBudgetBytes=\{gpuBudgetMiB \* 1024 \* 1024\}/);
  assert.match(sceneStudio, /Babylon.js migration target/);
  assert.match(sceneStudio, /BabylonTilesViewport/);
  const babylonViewport = readFileSync(new URL('src/components/BabylonTilesViewport.tsx', root), 'utf8');
  assert.match(babylonViewport, /planetRadius: 6_378_137/);
  assert.match(babylonViewport, /new GeospatialCamera/);
  assert.match(babylonViewport, /createdEngine\.version < 2/);
  assert.match(babylonViewport, /webglcontextlost/);
  assert.match(babylonViewport, /webglcontextrestored/);
  assert.match(babylonViewport, /monitorRef\.current\?\.setGpuMemoryBudgetBytes/);
  assert.match(babylonViewport, /renderer\.lruCache\.maxBytesSize/);
  assert.match(babylonViewport, /cache\.itemSet\.size/);
  assert.match(babylonViewport, /cache\.isFull\(\)/);
  assert.match(sceneStudio, /3d-tiles\/buildings-lidar-12450\/tileset.json/);
  assert.match(sceneStudio, /Babylon scene estimator and per-tile cache-accounting plugin are wired/);
  assert.match(sceneStudio, /SUMO/);
  assert.match(sceneStudio, /Recast Navigation/);
  assert.match(sceneStudio, /Video codecs and playback/);
  assert.match(sceneStudio, /SVT-AV1/);
  assert.match(sceneStudio, /rav1e/);
  assert.match(sceneStudio, /dav1d/);
  assert.match(sceneStudio, /Terrain sculpting is not enabled/i);
  assert.match(sceneStudio, /Dynamic shadow controls and editable terrain sculpting are not live/i);
  assert.match(sceneStudio, /not an authoritative feature inspector/i);
  assert.match(sceneStudio, /Thin instances for grass, foliage and crowds/);
});

test('Pages deployment publishes direct-entry shells for every Scene Studio experience route', () => {
  const deployment = readFileSync(new URL('../.github/workflows/deploy-pages.yml', root), 'utf8');
  const routeLoop = deployment.match(/for route in ([^;]+); do/);
  assert.ok(routeLoop, 'Pages deployment must retain an explicit SPA route directory list');
  const publishedRoutes = new Set(routeLoop[1].trim().split(/\\s+/));
  for (const path of [
    'scene-studio',
    'experiences',
    'experience/living-river',
    'experience/scenario-sandbox',
    'experience/evidence-storyboard',
  ]) {
    assert.ok(publishedRoutes.has(path), 'Pages deployment is missing direct route entry: ' + path);
  }
});
