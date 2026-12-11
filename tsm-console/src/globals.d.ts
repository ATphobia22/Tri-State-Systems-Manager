// Asset module declarations required by TypeScript 7's stricter side-effect import checking.
declare module '*.css' {}
declare module '*?worker&url' {
  const url: string;
  export default url;
}

/** Vite client env bindings used by TSM browser plane. */
interface ImportMetaEnv {
  readonly BASE_URL: string;
  readonly VITE_TSM_API_BASE_URL?: string;
  /** Provenance-controlled Terrain-RGB XYZ template; resilient when unset/placeholder. */
  readonly VITE_TSM_TERRAIN_RGB_URL_TEMPLATE?: string;
  readonly VITE_TSM_TERRAIN_RGB_ENCODING?: string;
  readonly VITE_TSM_TERRAIN_RGB_TILE_SIZE?: string;
  readonly VITE_TSM_TERRAIN_RGB_MAXZOOM?: string;
  readonly VITE_TSM_MARTIN_BASE_URL?: string;
  readonly VITE_TSM_MARTIN_ROUTE_PREFIX?: string;
  readonly VITE_TSM_PAGES_ATLAS_HOME?: string;
  readonly VITE_TSM_PAGES_WORKSTATION_HOME?: string;
  readonly VITE_TSM_POSEY_SCREENING_GEOJSON_PATH?: string;
  readonly VITE_KEYCLOAK_URL?: string;
  readonly VITE_IDP_AUTHORITY?: string;
  readonly DEV: boolean;
  readonly MODE: string;
  readonly PROD: boolean;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

/** Runtime injection for packaged/offline deployments (desktop app). Set before the bundle loads. */
interface Window {
  readonly __TSM_CONFIG__?: { readonly apiBaseUrl?: string };
}
