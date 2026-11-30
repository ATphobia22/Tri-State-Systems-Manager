-- IEC 61970 / IEC 61968 CIM topology schema for TSM.
-- Public HIFLD screening geometry is isolated from CEII/utility-proprietary records.
-- Authoritative engineering CRS: EPSG:2966 (US survey feet); vertical elevations are NAVD88 metres.
-- Unknown source CRS/datum remains UNVERIFIED and cannot be promoted to CERTIFIED.
-- CEII access is deny-by-default until a separately reviewed OIDC/RBAC policy is deployed.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS cim_public;
CREATE SCHEMA IF NOT EXISTS cim_ceii;

CREATE TABLE IF NOT EXISTS cim_public.transmission_line (
  line_id TEXT PRIMARY KEY,
  name TEXT,
  voltage_kv DOUBLE PRECISION CHECK (voltage_kv IS NULL OR voltage_kv > 0),
  owner TEXT,
  status TEXT,
  geom geometry(MultiLineString, 2966),
  source TEXT NOT NULL DEFAULT 'HIFLD',
  source_epsg INTEGER,
  crs_epsg INTEGER CHECK (crs_epsg IS NULL OR crs_epsg = 2966),
  horizontal_crs_verified BOOLEAN NOT NULL DEFAULT false,
  source_sha256 CHAR(64) CHECK (source_sha256 IS NULL OR source_sha256 ~ '^[0-9a-f]{64}$'),
  provenance_sha256 CHAR(64) CHECK (provenance_sha256 IS NULL OR provenance_sha256 ~ '^[0-9a-f]{64}$'),
  certification_status TEXT NOT NULL DEFAULT 'UNVERIFIED'
    CHECK (certification_status IN ('UNVERIFIED','QUARANTINED','VISUAL_ONLY','CERTIFIED')),
  last_checked DATE,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  CHECK (certification_status <> 'CERTIFIED' OR (
    crs_epsg = 2966 AND horizontal_crs_verified
    AND source_sha256 IS NOT NULL AND provenance_sha256 IS NOT NULL
  ))
);

CREATE TABLE IF NOT EXISTS cim_public.substation (
  sub_id TEXT PRIMARY KEY,
  name TEXT,
  voltage_kv DOUBLE PRECISION CHECK (voltage_kv IS NULL OR voltage_kv > 0),
  owner TEXT,
  geom geometry(Point, 2966),
  source TEXT NOT NULL DEFAULT 'HIFLD',
  source_epsg INTEGER,
  crs_epsg INTEGER CHECK (crs_epsg IS NULL OR crs_epsg = 2966),
  horizontal_crs_verified BOOLEAN NOT NULL DEFAULT false,
  pad_elev_navd88_m DOUBLE PRECISION,
  vertical_datum TEXT NOT NULL DEFAULT 'UNKNOWN'
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  vertical_datum_verified BOOLEAN NOT NULL DEFAULT false,
  geoid_model TEXT NOT NULL DEFAULT 'UNKNOWN'
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  vertical_reference_evidence_sha256 CHAR(64),
  vertical_transform_operation TEXT,
  vertical_grid_sha256 CHAR(64),
  source_sha256 CHAR(64) CHECK (source_sha256 IS NULL OR source_sha256 ~ '^[0-9a-f]{64}$'),
  provenance_sha256 CHAR(64) CHECK (provenance_sha256 IS NULL OR provenance_sha256 ~ '^[0-9a-f]{64}$'),
  certification_status TEXT NOT NULL DEFAULT 'UNVERIFIED'
    CHECK (certification_status IN ('UNVERIFIED','QUARANTINED','VISUAL_ONLY','CERTIFIED')),
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  CONSTRAINT cim_substation_hashes CHECK (
    (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$')
    AND (vertical_grid_sha256 IS NULL OR vertical_grid_sha256 ~ '^[0-9a-f]{64}$')
  ),
  CONSTRAINT cim_substation_elevation_gate CHECK (
    pad_elev_navd88_m IS NULL OR (
      vertical_datum = 'NAVD88'
      AND vertical_datum_verified
      AND geoid_model = 'GEOID18'
      AND vertical_reference_evidence_sha256 IS NOT NULL
      AND vertical_grid_sha256 IS NOT NULL
      AND vertical_transform_operation IN ('NOAA_VDATUM_GEOID18','NGS_INTG_GEOID18','NATIVE_GEOID18_VERIFIED')
    )
  ),
  CONSTRAINT cim_substation_certification_gate CHECK (
    certification_status <> 'CERTIFIED' OR (
      crs_epsg = 2966 AND horizontal_crs_verified
      AND vertical_datum = 'NAVD88' AND vertical_datum_verified
      AND geoid_model = 'GEOID18'
      AND vertical_reference_evidence_sha256 IS NOT NULL
      AND vertical_grid_sha256 IS NOT NULL
      AND vertical_transform_operation IN ('NOAA_VDATUM_GEOID18','NGS_INTG_GEOID18','NATIVE_GEOID18_VERIFIED')
      AND source_sha256 IS NOT NULL AND provenance_sha256 IS NOT NULL
    )
  )
);

CREATE INDEX IF NOT EXISTS idx_cim_line_geom ON cim_public.transmission_line USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_cim_sub_geom ON cim_public.substation USING GIST (geom);

CREATE TABLE IF NOT EXISTS cim_ceii.feeder (
  feeder_id TEXT PRIMARY KEY,
  sub_id TEXT,
  nominal_kv DOUBLE PRECISION CHECK (nominal_kv IS NULL OR nominal_kv > 0),
  phase_config TEXT,
  conductor_ampacity DOUBLE PRECISION CHECK (conductor_ampacity IS NULL OR conductor_ampacity > 0),
  geom geometry(MultiLineString, 2966),
  source_epsg INTEGER,
  crs_epsg INTEGER CHECK (crs_epsg IS NULL OR crs_epsg = 2966),
  horizontal_crs_verified BOOLEAN NOT NULL DEFAULT false,
  protection_zone TEXT,
  scada_read_only BOOLEAN NOT NULL DEFAULT true CHECK (scada_read_only),
  nda_reference TEXT NOT NULL,
  source_sha256 CHAR(64) CHECK (source_sha256 IS NULL OR source_sha256 ~ '^[0-9a-f]{64}$'),
  provenance_sha256 CHAR(64) CHECK (provenance_sha256 IS NULL OR provenance_sha256 ~ '^[0-9a-f]{64}$'),
  certification_status TEXT NOT NULL DEFAULT 'QUARANTINED'
    CHECK (certification_status IN ('UNVERIFIED','QUARANTINED','VISUAL_ONLY','CERTIFIED')),
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  CHECK (certification_status <> 'CERTIFIED' OR (
    crs_epsg = 2966 AND horizontal_crs_verified
    AND source_sha256 IS NOT NULL AND provenance_sha256 IS NOT NULL
  ))
);

REVOKE ALL ON SCHEMA cim_ceii FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA cim_ceii FROM PUBLIC;

ALTER TABLE cim_ceii.feeder ENABLE ROW LEVEL SECURITY;
ALTER TABLE cim_ceii.feeder FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS cim_ceii_deny_by_default ON cim_ceii.feeder;
CREATE POLICY cim_ceii_deny_by_default
  ON cim_ceii.feeder
  USING (false)
  WITH CHECK (false);

COMMENT ON SCHEMA cim_public IS
  'Public HIFLD screening only. All engineering geometry uses EPSG:2966 after verified reprojection.';
COMMENT ON SCHEMA cim_ceii IS
  'CEII/NDA data is deny-by-default. No feeder/customer linkage or SCADA write path is exposed.';
COMMENT ON TABLE cim_ceii.feeder IS
  'Restricted CEII feeder topology. Read-only SCADA flag is enforced; RLS denies access until a reviewed OIDC/RBAC policy is installed.';
