import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, loadEnv, type IndexHtmlTransformResult } from 'vite';
import react from '@vitejs/plugin-react';
import { viteStaticCopy } from 'vite-plugin-static-copy';

const rootDir = path.dirname(fileURLToPath(import.meta.url));

const isGitHubPagesBuild = process.env.GITHUB_ACTIONS === 'true';
const githubRepository = process.env.GITHUB_REPOSITORY?.split('/')[1];
const githubPagesBasePath = process.env.VITE_PAGES_BASE_PATH?.trim()
  || (githubRepository ? `/${githubRepository}/` : '/');

function cspPlugin() {
  return {
    name: 'tsm-csp',
    transformIndexHtml(_html: string): IndexHtmlTransformResult {
      const keycloakUrl = process.env.VITE_KEYCLOAK_URL || process.env.VITE_IDP_AUTHORITY || '';
      let keycloakOrigin = '';
      try { keycloakOrigin = keycloakUrl ? new URL(keycloakUrl).origin : ''; } catch { throw new Error('VITE_KEYCLOAK_URL/VITE_IDP_AUTHORITY must be an absolute URL'); }
      const connect = [
        "'self'",
        'https://api.waterdata.usgs.gov',
        'https://tigerweb.geo.census.gov',
        'https://water.noaa.gov',
        'https://api.water.noaa.gov',
        'https://elevation.nationalmap.gov',
        'https://basemap.nationalmap.gov',
        'https://di-ingov.img.arcgis.com',
        'https://gisdata.in.gov',
        'https://maps.dnr.illinois.gov',
        'https://kygisserver.ky.gov',
        'https://hazards.fema.gov',
        'https://mapservices.nps.gov',
        'https://*.arcgis.com',
        'https://*.openstreetmap.org https://tiles.openfreemap.org https://basemaps.cartocdn.com https://*.basemaps.cartocdn.com https://s3.amazonaws.com https://tiles.mapterhorn.com https://atphobia22.github.io',
        'wss:',
        keycloakOrigin,
      ].filter(Boolean).join(' ');
      // Cesium ion is strictly opt-in: the loosened script/connect allowances below apply
      // ONLY to builds that set VITE_CESIUM_ION_TOKEN. Token-less builds keep the strict
      // policy (no 'unsafe-eval', no cesium.com origins). CesiumJS requires 'unsafe-eval'
      // — that is why it was removed in 2026-10-14, and why it stays out by default.
      const cesiumEnabled = (process.env.VITE_CESIUM_ION_TOKEN || '').trim().length > 0;
      const cesiumScriptSrc = cesiumEnabled ? " 'unsafe-eval' https://cesium.com" : '';
      // tile.googleapis.com serves Google Photorealistic 3D Tiles directly (ion
      // only brokers the session); without it the tileset fetch is CSP-blocked.
      const cesiumConnectSrc = cesiumEnabled
        ? ' https://api.cesium.com https://assets.ion.cesium.com https://assets.cesium.com https://tile.googleapis.com'
        : '';
      const policy = [
        "default-src 'self'",
        "base-uri 'self'",
        "object-src 'none'",
        "script-src 'self' 'wasm-unsafe-eval'" + cesiumScriptSrc,
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob: https:",
        "font-src 'self' data:",
        "worker-src 'self' blob:",
        "connect-src " + connect + cesiumConnectSrc,
        "manifest-src 'self'",
        "media-src 'self' blob:",
        "frame-src 'self'",
        "form-action 'self'",
      ].join('; ');
      return [{ tag: 'meta', attrs: { 'http-equiv': 'Content-Security-Policy', content: policy }, injectTo: 'head-prepend' }];
    },
  };
}

export default defineConfig(({ mode, command }) => {
  Object.assign(process.env, loadEnv(mode, process.cwd(), 'VITE_'));
  const base = isGitHubPagesBuild ? githubPagesBasePath : '/';
  return {
    ssr: {
      noExternal: ['3d-tiles-renderer'],
    },
    resolve: {
      alias: {
        '@': path.resolve(rootDir, 'src'),
      },
    },
    base,
    define: { CESIUM_BASE_URL: JSON.stringify(base + 'vendor/cesium/') },
    // The CSP meta tag blocks @vitejs/plugin-react's inline Fast Refresh
    // preamble in dev (script-src has no 'unsafe-inline'), so the app never
    // mounts ("can't detect preamble"). The CSP is a production hardening
    // measure, so it only applies to builds.
    plugins: [
      react(),
      viteStaticCopy({
        targets: [
          ...['Assets', 'ThirdParty', 'Workers'].map((dir) => ({
            src: `node_modules/cesium/Build/Cesium/${dir}/**/*`,
            dest: `vendor/cesium/${dir}`,
            rename: { stripBase: 5 },
          })),
          { src: 'node_modules/cesium/LICENSE.md', dest: 'vendor/cesium', rename: { stripBase: true } },
        ],
      }),
      ...(command === 'build' ? [cspPlugin()] : []),
    ],
    server: {
      port: 5173,
      proxy: {
        '/api': {
          target: 'http://localhost:8787',
          changeOrigin: true,
        },
      },
    },
    build: {
      outDir: 'dist',
      sourcemap: false,
      rolldownOptions: {
        output: {
          codeSplitting: {
            groups: [
              {
                name: 'three-vendor',
                test: /[\\/]node_modules[\\/](?:three|@react-three)[\\/]/,
              },
              {
                name: 'maplibre-vendor',
                test: /[\\/]node_modules[\\/]maplibre-gl[\\/]/,
              },
              {
                name: 'geospatial-vendor',
                test: /[\\/]node_modules[\\/]geotiff[\\/]/,
              },
            ],
          },
        },
      },
    },
  };
});
