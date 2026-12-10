/**
 * TSM Auto-3D City Builder — CesiumJS production viewer
 * Local 3D Tiles 1.1 (EXT_structural_metadata) + optional public ion context only.
 * Policy: never stream CEII / QL-A restricted utility layers via public ion.
 *
 * npm i cesium
 * Serve tiles/ and this app from same origin (or configure CORS).
 */
import {
  Viewer,
  Cesium3DTileset,
  Cesium3DTileStyle,
  Ion,
  createWorldTerrainAsync,
  Math as CesiumMath,
  HeadingPitchRange,
  ScreenSpaceEventHandler,
  ScreenSpaceEventType,
  defined,
} from "cesium";
import "cesium/Build/Cesium/Widgets/widgets.css";

const params = new URLSearchParams(window.location.search);
const TILESET_URL = params.get("tileset") || "./tiles/tileset.json";
const ION_TOKEN = params.get("ionToken") || window.CESIUM_ION_TOKEN || "";
const ENABLE_PUBLIC_ION_CONTEXT = params.get("ionContext") === "1";

if (ION_TOKEN) {
  Ion.defaultAccessToken = ION_TOKEN;
}

const viewer = new Viewer("cesiumContainer", {
  animation: false,
  timeline: false,
  baseLayerPicker: true,
  geocoder: false,
  homeButton: true,
  sceneModePicker: false,
  navigationHelpButton: false,
  fullscreenButton: true,
  terrainProvider: undefined,
});

async function init() {
  if (ION_TOKEN && ENABLE_PUBLIC_ION_CONTEXT) {
    try {
      viewer.terrainProvider = await createWorldTerrainAsync({
        requestWaterMask: true,
        requestVertexNormals: true,
      });
    } catch (e) {
      console.warn("World Terrain unavailable; continuing with ellipsoid", e);
    }
  }

  let tileset;
  try {
    tileset = await Cesium3DTileset.fromUrl(TILESET_URL, {
      maximumScreenSpaceError: 16,
      skipLevelOfDetail: true,
      baseScreenSpaceError: 1024,
      skipScreenSpaceErrorFactor: 16,
      skipLevels: 1,
      immediatelyLoadDesiredLevelOfDetail: false,
      loadSiblings: false,
      cullWithChildrenBounds: true,
    });
    viewer.scene.primitives.add(tileset);
  } catch (err) {
    console.error("Failed to load local tileset:", TILESET_URL, err);
    throw err;
  }

  tileset.style = new Cesium3DTileStyle({
    color: {
      conditions: [
        ["${ql} === 'QL-A'", "color('#c0392b', 0.95)"],
        ["${ql} === 'QL-B'", "color('#e67e22', 0.9)"],
        ["${ql} === 'QL-C'", "color('#f1c40f', 0.85)"],
        ["${ql} === 'QL-D'", "color('#27ae60', 0.8)"],
        ["true", "color('#95a5a6', 0.75)"],
      ],
    },
    show: true,
  });

  if (ION_TOKEN && ENABLE_PUBLIC_ION_CONTEXT) {
    try {
      const osm = await Cesium3DTileset.fromIonAssetId(96188, {
        maximumScreenSpaceError: 24,
      });
      osm.style = new Cesium3DTileStyle({
        color: "color('#ffffff', 0.35)",
      });
      viewer.scene.primitives.add(osm);
    } catch (e) {
      console.warn("Public ion context layer skipped", e);
    }
  }

  await viewer.zoomTo(
    tileset,
    new HeadingPitchRange(0, CesiumMath.toRadians(-35), tileset.boundingSphere.radius * 2.2)
  );

  const handler = new ScreenSpaceEventHandler(viewer.scene.canvas);
  handler.setInputAction((movement) => {
    const picked = viewer.scene.pick(movement.position);
    if (!defined(picked) || !defined(picked.getProperty)) {
      return;
    }
    const props = {};
    const names = picked.getPropertyIds ? picked.getPropertyIds() : [];
    for (const id of names) {
      props[id] = picked.getProperty(id);
    }
    if (typeof picked.getPropertyInherited === "function") {
      for (const key of ["ql", "height_source", "vertical_datum", "objectId", "ID"]) {
        if (props[key] === undefined) {
          const v = picked.getPropertyInherited(key);
          if (v !== undefined) props[key] = v;
        }
      }
    }
    console.info("TSM feature", props);
    if (window.onTsmFeaturePick) window.onTsmFeaturePick(props);
  }, ScreenSpaceEventType.LEFT_CLICK);

  return { viewer, tileset };
}

init().catch((e) => {
  document.body.insertAdjacentHTML(
    "beforeend",
    `<pre style="color:#c0392b;padding:1rem">Cesium init failed: ${e.message}</pre>`
  );
});

export { viewer, init };
