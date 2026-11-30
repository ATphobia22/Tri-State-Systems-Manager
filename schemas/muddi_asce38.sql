-- OGC MUDDI v1.0 + ASCE 38-22 / 75-22 subsurface utility schema.
-- Authoritative engineering horizontal CRS: EPSG:2966 (NAD83 / Indiana West, US survey feet).
-- Z elevations: NAVD88 metres only after explicit GEOID18 evidence verification.
-- Source-native EPSG codes are retained in source_epsg; they are never silently relabelled.
-- QL-C and QL-D are records/surface evidence only and cannot become 3D clash solids.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

DO $$
BEGIN
  CREATE TYPE utility_quality_level AS ENUM ('QL-A', 'QL-B', 'QL-C', 'QL-D');
EXCEPTION
  WHEN duplicate_object THEN NULL;
END;
$$;

DO $$
BEGIN
  CREATE TYPE utility_domain AS ENUM (
    'potable_water', 'sanitary_sewer', 'stormwater', 'gas', 'liquid_pipeline',
    'electric_duct', 'telecom', 'unknown'
  );
EXCEPTION
  WHEN duplicate_object THEN NULL;
END;
$$;

CREATE TABLE IF NOT EXISTS muddi_utility_network (
  network_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  domain utility_domain NOT NULL,
  operator TEXT,
  source_system TEXT,
  source_epsg INTEGER,
  crs_epsg INTEGER CHECK (crs_epsg IS NULL OR crs_epsg = 2966),
  horizontal_crs_verified BOOLEAN NOT NULL DEFAULT false,
  vertical_datum TEXT NOT NULL DEFAULT 'UNKNOWN'
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  vertical_datum_verified BOOLEAN NOT NULL DEFAULT false,
  geoid_model TEXT NOT NULL DEFAULT 'UNKNOWN'
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  vertical_reference_evidence_sha256 CHAR(64),
  vertical_transform_operation TEXT,
  vertical_grid_sha256 CHAR(64),
  provenance_sha256 CHAR(64),
  certification_status TEXT NOT NULL DEFAULT 'UNVERIFIED'
    CHECK (certification_status IN ('UNVERIFIED','QUARANTINED','VISUAL_ONLY','CERTIFIED')),
  pe_signed BOOLEAN NOT NULL DEFAULT false,
  pe_signer TEXT,
  pe_signed_at TIMESTAMPTZ,
  valid_from TIMESTAMPTZ,
  valid_to TIMESTAMPTZ,
  scenario_id TEXT NOT NULL DEFAULT 'baseline',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT muddi_network_validity CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to > valid_from),
  CONSTRAINT muddi_network_hashes CHECK (
    (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$')
    AND (vertical_grid_sha256 IS NULL OR vertical_grid_sha256 ~ '^[0-9a-f]{64}$')
    AND (provenance_sha256 IS NULL OR provenance_sha256 ~ '^[0-9a-f]{64}$')
  ),
  CONSTRAINT muddi_network_certification_gate CHECK (
    certification_status <> 'CERTIFIED' OR (
      crs_epsg = 2966
      AND horizontal_crs_verified
      AND vertical_datum = 'NAVD88'
      AND vertical_datum_verified
      AND geoid_model = 'GEOID18'
      AND vertical_reference_evidence_sha256 IS NOT NULL
      AND vertical_grid_sha256 IS NOT NULL
      AND vertical_transform_operation IN ('NOAA_VDATUM_GEOID18','NGS_INTG_GEOID18','NATIVE_GEOID18_VERIFIED')
      AND provenance_sha256 IS NOT NULL
      AND pe_signed
      AND pe_signer IS NOT NULL
      AND length(btrim(pe_signer)) > 0
      AND pe_signed_at IS NOT NULL
    )
  )
);

CREATE TABLE IF NOT EXISTS muddi_utility_node (
  node_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  network_id UUID NOT NULL REFERENCES muddi_utility_network(network_id) ON DELETE CASCADE,
  node_type TEXT NOT NULL,
  quality_level utility_quality_level NOT NULL,
  geom geometry(PointZ, 2966) NOT NULL,
  source_epsg INTEGER,
  crs_epsg INTEGER CHECK (crs_epsg IS NULL OR crs_epsg = 2966),
  horizontal_crs_verified BOOLEAN NOT NULL DEFAULT false,
  vertical_datum TEXT NOT NULL DEFAULT 'UNKNOWN'
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  vertical_datum_verified BOOLEAN NOT NULL DEFAULT false,
  geoid_model TEXT NOT NULL DEFAULT 'UNKNOWN'
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  vertical_reference_evidence_sha256 CHAR(64),
  vertical_transform_operation TEXT,
  vertical_grid_sha256 CHAR(64),
  elev_navd88_m DOUBLE PRECISION,
  asce_75_22_surveyed BOOLEAN NOT NULL DEFAULT false,
  survey_date DATE,
  source_record TEXT,
  uncertainty_h_m DOUBLE PRECISION CHECK (uncertainty_h_m IS NULL OR uncertainty_h_m >= 0),
  uncertainty_v_m DOUBLE PRECISION CHECK (uncertainty_v_m IS NULL OR uncertainty_v_m >= 0),
  provenance_sha256 CHAR(64),
  certification_status TEXT NOT NULL DEFAULT 'UNVERIFIED'
    CHECK (certification_status IN ('UNVERIFIED','QUARANTINED','VISUAL_ONLY','CERTIFIED')),
  pe_signed BOOLEAN NOT NULL DEFAULT false,
  pe_signer TEXT,
  pe_signed_at TIMESTAMPTZ,
  valid_from TIMESTAMPTZ,
  valid_to TIMESTAMPTZ,
  scenario_id TEXT NOT NULL DEFAULT 'baseline',
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  CONSTRAINT muddi_node_validity CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to > valid_from),
  CONSTRAINT muddi_node_hashes CHECK (
    (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$')
    AND (vertical_grid_sha256 IS NULL OR vertical_grid_sha256 ~ '^[0-9a-f]{64}$')
    AND (provenance_sha256 IS NULL OR provenance_sha256 ~ '^[0-9a-f]{64}$')
  ),
  CONSTRAINT muddi_ql_a_requires_verified_elevation CHECK (
    quality_level <> 'QL-A' OR (
      elev_navd88_m IS NOT NULL
      AND crs_epsg = 2966
      AND horizontal_crs_verified
      AND vertical_datum = 'NAVD88'
      AND vertical_datum_verified
      AND geoid_model = 'GEOID18'
      AND vertical_reference_evidence_sha256 IS NOT NULL
      AND vertical_grid_sha256 IS NOT NULL
      AND vertical_transform_operation IN ('NOAA_VDATUM_GEOID18','NGS_INTG_GEOID18','NATIVE_GEOID18_VERIFIED')
      AND provenance_sha256 IS NOT NULL
    )
  ),
  CONSTRAINT muddi_node_certification_gate CHECK (
    certification_status <> 'CERTIFIED' OR (
      crs_epsg = 2966
      AND horizontal_crs_verified
      AND vertical_datum = 'NAVD88'
      AND vertical_datum_verified
      AND geoid_model = 'GEOID18'
      AND vertical_reference_evidence_sha256 IS NOT NULL
      AND vertical_grid_sha256 IS NOT NULL
      AND vertical_transform_operation IN ('NOAA_VDATUM_GEOID18','NGS_INTG_GEOID18','NATIVE_GEOID18_VERIFIED')
      AND provenance_sha256 IS NOT NULL
      AND pe_signed
      AND pe_signer IS NOT NULL
      AND length(btrim(pe_signer)) > 0
      AND pe_signed_at IS NOT NULL
    )
  )
);

CREATE TABLE IF NOT EXISTS muddi_utility_segment (
  segment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  network_id UUID NOT NULL REFERENCES muddi_utility_network(network_id) ON DELETE CASCADE,
  start_node_id UUID REFERENCES muddi_utility_node(node_id),
  end_node_id UUID REFERENCES muddi_utility_node(node_id),
  domain utility_domain NOT NULL,
  quality_level utility_quality_level NOT NULL,
  geom geometry(LineStringZ, 2966),
  source_epsg INTEGER,
  crs_epsg INTEGER CHECK (crs_epsg IS NULL OR crs_epsg = 2966),
  horizontal_crs_verified BOOLEAN NOT NULL DEFAULT false,
  vertical_datum TEXT NOT NULL DEFAULT 'UNKNOWN'
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  vertical_datum_verified BOOLEAN NOT NULL DEFAULT false,
  geoid_model TEXT NOT NULL DEFAULT 'UNKNOWN'
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  vertical_reference_evidence_sha256 CHAR(64),
  vertical_transform_operation TEXT,
  vertical_grid_sha256 CHAR(64),
  diameter_m DOUBLE PRECISION CHECK (diameter_m IS NULL OR diameter_m > 0),
  material TEXT,
  install_year INTEGER CHECK (install_year IS NULL OR install_year BETWEEN 1800 AND 2200),
  depth_cover_m DOUBLE PRECISION CHECK (depth_cover_m IS NULL OR depth_cover_m >= 0),
  elev_invert_navd88_m DOUBLE PRECISION,
  phmsa_npms_id TEXT,
  one_call_buffer_m DOUBLE PRECISION NOT NULL DEFAULT 0.61 CHECK (one_call_buffer_m > 0),
  provenance_sha256 CHAR(64),
  certification_status TEXT NOT NULL DEFAULT 'UNVERIFIED'
    CHECK (certification_status IN ('UNVERIFIED','QUARANTINED','VISUAL_ONLY','CERTIFIED')),
  pe_signed BOOLEAN NOT NULL DEFAULT false,
  pe_signer TEXT,
  pe_signed_at TIMESTAMPTZ,
  valid_from TIMESTAMPTZ,
  valid_to TIMESTAMPTZ,
  scenario_id TEXT NOT NULL DEFAULT 'baseline',
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  allow_3d_clash BOOLEAN GENERATED ALWAYS AS (
    quality_level IN ('QL-A','QL-B')
    AND crs_epsg = 2966
    AND horizontal_crs_verified
    AND vertical_datum = 'NAVD88'
    AND vertical_datum_verified
    AND geoid_model = 'GEOID18'
    AND vertical_reference_evidence_sha256 IS NOT NULL
    AND vertical_grid_sha256 IS NOT NULL
    AND vertical_transform_operation IN ('NOAA_VDATUM_GEOID18','NGS_INTG_GEOID18','NATIVE_GEOID18_VERIFIED')
    AND provenance_sha256 IS NOT NULL
    AND certification_status = 'CERTIFIED'
    AND pe_signed
  ) STORED,
  CONSTRAINT muddi_segment_validity CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to > valid_from),
  CONSTRAINT muddi_segment_hashes CHECK (
    (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$')
    AND (vertical_grid_sha256 IS NULL OR vertical_grid_sha256 ~ '^[0-9a-f]{64}$')
    AND (provenance_sha256 IS NULL OR provenance_sha256 ~ '^[0-9a-f]{64}$')
  ),
  CONSTRAINT muddi_segment_ql_a_requires_verified_invert CHECK (
    quality_level <> 'QL-A' OR (
      elev_invert_navd88_m IS NOT NULL
      AND crs_epsg = 2966
      AND horizontal_crs_verified
      AND vertical_datum = 'NAVD88'
      AND vertical_datum_verified
      AND geoid_model = 'GEOID18'
      AND vertical_reference_evidence_sha256 IS NOT NULL
      AND vertical_grid_sha256 IS NOT NULL
      AND vertical_transform_operation IN ('NOAA_VDATUM_GEOID18','NGS_INTG_GEOID18','NATIVE_GEOID18_VERIFIED')
      AND provenance_sha256 IS NOT NULL
    )
  ),
  CONSTRAINT muddi_segment_certification_gate CHECK (
    certification_status <> 'CERTIFIED' OR (
      crs_epsg = 2966
      AND horizontal_crs_verified
      AND vertical_datum = 'NAVD88'
      AND vertical_datum_verified
      AND geoid_model = 'GEOID18'
      AND vertical_reference_evidence_sha256 IS NOT NULL
      AND vertical_grid_sha256 IS NOT NULL
      AND vertical_transform_operation IN ('NOAA_VDATUM_GEOID18','NGS_INTG_GEOID18','NATIVE_GEOID18_VERIFIED')
      AND provenance_sha256 IS NOT NULL
      AND pe_signed
      AND pe_signer IS NOT NULL
      AND length(btrim(pe_signer)) > 0
      AND pe_signed_at IS NOT NULL
    )
  )
);

CREATE INDEX IF NOT EXISTS idx_muddi_segment_geom ON muddi_utility_segment USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_muddi_node_geom ON muddi_utility_node USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_muddi_segment_ql ON muddi_utility_segment (quality_level);
CREATE INDEX IF NOT EXISTS idx_muddi_segment_domain ON muddi_utility_segment (domain);
CREATE INDEX IF NOT EXISTS idx_muddi_network_scenario ON muddi_utility_network (scenario_id);
CREATE INDEX IF NOT EXISTS idx_muddi_segment_scenario ON muddi_utility_segment (scenario_id);

CREATE OR REPLACE VIEW muddi_811_ticket_polygons AS
SELECT
  s.segment_id,
  s.domain,
  s.quality_level,
  ST_Buffer(ST_Transform(s.geom, 4326)::geography, s.one_call_buffer_m)::geometry AS ticket_poly,
  s.phmsa_npms_id,
  s.metadata,
  s.certification_status,
  s.allow_3d_clash
FROM muddi_utility_segment s
WHERE s.geom IS NOT NULL;

COMMENT ON TABLE muddi_utility_segment IS
  'OGC MUDDI v1.0 segment with ASCE 38-22 QL. QL-C/D never extrude; QL-A/B clash requires PE-approved EPSG:2966 + NAVD88/GEOID18 evidence.';
