BEGIN;
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS twin;

CREATE TABLE IF NOT EXISTS twin.county (
  fips char(5) PRIMARY KEY,
  name text NOT NULL,
  state char(2) NOT NULL CHECK (state IN ('IN','KY','IL')),
  seat text,
  role text,
  bbox_wgs84 geometry(Polygon,4326),
  bbox_26916 geometry(Polygon,26916),
  ept_projects text[] NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS twin.dataset_manifest (
  id bigserial PRIMARY KEY,
  fips char(5) REFERENCES twin.county(fips),
  layer_kind text NOT NULL,
  source_uri text NOT NULL,
  source_epsg integer,
  epsg integer CHECK (epsg IS NULL OR epsg = 26916),
  horizontal_crs_verified boolean NOT NULL DEFAULT false,
  vertical_datum text NOT NULL DEFAULT 'UNKNOWN' CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  vertical_datum_verified boolean NOT NULL DEFAULT false,
  geoid_model text NOT NULL DEFAULT 'UNKNOWN' CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  vertical_reference_evidence_sha256 char(64),
  sha256 char(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  bytes bigint CHECK (bytes IS NULL OR bytes >= 0),
  valid_from timestamptz,
  valid_to timestamptz,
  scenario_id text NOT NULL DEFAULT 'baseline',
  certification_status text NOT NULL DEFAULT 'UNVERIFIED'
    CHECK (certification_status IN ('UNVERIFIED','QUARANTINED','VISUAL_ONLY','CERTIFIED')),
  pe_signed boolean NOT NULL DEFAULT false,
  pe_signer text,
  pe_signed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT dataset_sha_unique UNIQUE (sha256),
  CONSTRAINT dataset_validity_window CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to > valid_from),
  CONSTRAINT dataset_vertical_evidence_hash CHECK (
    vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$'
  ),
  CONSTRAINT dataset_pe_signoff_gate CHECK (
    NOT pe_signed OR (
      epsg = 26916
      AND horizontal_crs_verified
      AND vertical_datum_verified
      AND vertical_datum = 'NAVD88'
      AND geoid_model = 'GEOID18'
      AND vertical_reference_evidence_sha256 IS NOT NULL
      AND pe_signer IS NOT NULL
      AND length(btrim(pe_signer)) > 0
      AND pe_signed_at IS NOT NULL
    )
  ),
  CONSTRAINT dataset_certification_gate CHECK (
    certification_status <> 'CERTIFIED' OR (
      epsg = 26916
      AND horizontal_crs_verified
      AND vertical_datum_verified
      AND vertical_datum = 'NAVD88'
      AND geoid_model = 'GEOID18'
      AND vertical_reference_evidence_sha256 IS NOT NULL
      AND pe_signed
      AND pe_signer IS NOT NULL
      AND pe_signed_at IS NOT NULL
    )
  )
);

CREATE TABLE IF NOT EXISTS twin.structure (
  id bigserial PRIMARY KEY,
  fips char(5) NOT NULL REFERENCES twin.county(fips),
  external_id text,
  geom_26916 geometry(PolygonZ,26916) NOT NULL,
  horizontal_crs_verified boolean NOT NULL DEFAULT false,
  vertical_datum text NOT NULL DEFAULT 'UNKNOWN' CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  vertical_datum_verified boolean NOT NULL DEFAULT false,
  geoid_model text NOT NULL DEFAULT 'UNKNOWN' CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  vertical_reference_evidence_sha256 char(64),
  measured_height_m double precision CHECK (measured_height_m IS NULL OR measured_height_m > 0),
  lag_m double precision,
  bfe_m double precision,
  freeboard_m double precision GENERATED ALWAYS AS (
    CASE
      WHEN lag_m IS NOT NULL
       AND bfe_m IS NOT NULL
       AND vertical_datum = 'NAVD88'
       AND geoid_model = 'GEOID18'
       AND vertical_datum_verified
      THEN lag_m - bfe_m
    END
  ) STORED,
  lod smallint NOT NULL DEFAULT 1 CHECK (lod BETWEEN 0 AND 4),
  height_source text NOT NULL DEFAULT 'UNAVAILABLE'
    CHECK (height_source IN ('OBSERVED','DERIVED','UNAVAILABLE')),
  scenario_id text NOT NULL DEFAULT 'baseline',
  valid_from timestamptz,
  valid_to timestamptz,
  provenance_sha256 char(64) CHECK (provenance_sha256 IS NULL OR provenance_sha256 ~ '^[0-9a-f]{64}$'),
  certification_status text NOT NULL DEFAULT 'UNVERIFIED'
    CHECK (certification_status IN ('UNVERIFIED','QUARANTINED','VISUAL_ONLY','CERTIFIED')),
  pe_signed boolean NOT NULL DEFAULT false,
  pe_signer text,
  pe_signed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT structure_validity_window CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to > valid_from),
  CONSTRAINT structure_vertical_evidence_hash CHECK (
    vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$'
  ),
  CONSTRAINT structure_pe_signoff_gate CHECK (
    NOT pe_signed OR (
      horizontal_crs_verified
      AND vertical_datum = 'NAVD88'
      AND vertical_datum_verified
      AND geoid_model = 'GEOID18'
      AND vertical_reference_evidence_sha256 IS NOT NULL
      AND provenance_sha256 IS NOT NULL
      AND pe_signer IS NOT NULL
      AND length(btrim(pe_signer)) > 0
      AND pe_signed_at IS NOT NULL
    )
  ),
  CONSTRAINT structure_certification_gate CHECK (
    certification_status <> 'CERTIFIED' OR (
      horizontal_crs_verified
      AND vertical_datum = 'NAVD88'
      AND vertical_datum_verified
      AND geoid_model = 'GEOID18'
      AND vertical_reference_evidence_sha256 IS NOT NULL
      AND provenance_sha256 IS NOT NULL
      AND pe_signed
      AND pe_signer IS NOT NULL
      AND pe_signed_at IS NOT NULL
    )
  )
);

CREATE INDEX IF NOT EXISTS idx_structure_geom ON twin.structure USING GIST (geom_26916);

CREATE TABLE IF NOT EXISTS twin.provenance_event (
  id bigserial PRIMARY KEY,
  event_type text NOT NULL,
  subject_sha256 char(64) NOT NULL CHECK (subject_sha256 ~ '^[0-9a-f]{64}$'),
  parent_sha256 char(64) CHECK (parent_sha256 IS NULL OR parent_sha256 ~ '^[0-9a-f]{64}$'),
  actor text NOT NULL,
  detail jsonb NOT NULL DEFAULT '{}',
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
