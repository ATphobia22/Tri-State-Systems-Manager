BEGIN;
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS twin;
CREATE TABLE IF NOT EXISTS twin.county (
  fips char(5) PRIMARY KEY, name text NOT NULL, state char(2) NOT NULL CHECK (state IN ('IN','KY','IL')),
  seat text, role text, bbox_wgs84 geometry(Polygon,4326), bbox_26916 geometry(Polygon,26916),
  ept_projects text[] NOT NULL DEFAULT '{}', created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS twin.dataset_manifest (
  id bigserial PRIMARY KEY, fips char(5) REFERENCES twin.county(fips),
  layer_kind text NOT NULL, source_uri text NOT NULL, epsg integer NOT NULL CHECK (epsg = 26916),
  vertical_datum text NOT NULL DEFAULT 'NAVD88', geoid_model text DEFAULT 'GEOID18',
  sha256 char(64) NOT NULL, bytes bigint, valid_from timestamptz, valid_to timestamptz,
  scenario_id text NOT NULL DEFAULT 'baseline', pe_signed boolean NOT NULL DEFAULT false,
  pe_signer text, pe_signed_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT dataset_sha_unique UNIQUE (sha256)
);
CREATE TABLE IF NOT EXISTS twin.structure (
  id bigserial PRIMARY KEY, fips char(5) NOT NULL REFERENCES twin.county(fips),
  external_id text, geom_26916 geometry(PolygonZ,26916) NOT NULL,
  measured_height_m double precision, lag_m double precision, bfe_m double precision,
  freeboard_m double precision GENERATED ALWAYS AS (CASE WHEN lag_m IS NOT NULL AND bfe_m IS NOT NULL THEN lag_m - bfe_m END) STORED,
  lod smallint NOT NULL DEFAULT 1 CHECK (lod BETWEEN 0 AND 4),
  height_source text NOT NULL DEFAULT 'UNAVAILABLE' CHECK (height_source IN ('OBSERVED','DERIVED','UNAVAILABLE')),
  scenario_id text NOT NULL DEFAULT 'baseline', valid_from timestamptz, valid_to timestamptz,
  provenance_sha256 char(64), created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_structure_geom ON twin.structure USING GIST (geom_26916);
CREATE TABLE IF NOT EXISTS twin.provenance_event (
  id bigserial PRIMARY KEY, event_type text NOT NULL, subject_sha256 char(64) NOT NULL,
  parent_sha256 char(64), actor text NOT NULL, detail jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO twin.county (fips,name,state,seat,role,ept_projects) VALUES
 ('18129','Posey','IN','Mount Vernon','primary_anchor',ARRAY['USGS_LPC_IN_WT_B12_Posey_2013_LAS_2016']),
 ('21225','Union','KY','Morganfield','ohio_river_south',ARRAY['USGS_LPC_KY_Statewide_Phase1_2011_2013']),
 ('21101','Henderson','KY','Henderson','ohio_river_south',ARRAY['USGS_LPC_KY_Statewide_Phase1_2011_2013']),
 ('17059','Gallatin','IL','Shawneetown','ohio_wabash_west',ARRAY['USGS_LPC_IL_Southern_2014']),
 ('17193','White','IL','Carmi','wabash_west',ARRAY['USGS_LPC_IL_Southern_2014']),
 ('17185','Wabash','IL','Mount Carmel','wabash_west',ARRAY['USGS_LPC_IL_Southern_2014'])
ON CONFLICT (fips) DO UPDATE SET ept_projects = EXCLUDED.ept_projects;
COMMIT;
