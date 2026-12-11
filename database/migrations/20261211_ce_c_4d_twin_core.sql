BEGIN;

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_raster;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS tsm_twin;

-- Authority & Epistemic Classification Domain
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'epistemic_status') THEN
        CREATE TYPE tsm_twin.epistemic_status AS ENUM (
            'OBSERVED',
            'DERIVED',
            'SCENARIO',
            'REGULATORY'
        );
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'pe_certification_state') THEN
        CREATE TYPE tsm_twin.pe_certification_state AS ENUM (
            'SCREENING_UNVERIFIED',
            'PENDING_PE_REVIEW',
            'PE_CERTIFIED',
            'QUARANTINED'
        );
    END IF;
END$$;

-- Cryptographic Provenance & Merkle Registry
CREATE TABLE IF NOT EXISTS tsm_twin.provenance_artifacts (
    artifact_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    artifact_uri TEXT NOT NULL,
    sha256_hex CHAR(64) NOT NULL UNIQUE,
    merkle_leaf_hash CHAR(64) NOT NULL,
    merkle_root_hash CHAR(64),
    horizontal_epsg INTEGER NOT NULL CHECK (horizontal_epsg = 2966),
    vertical_datum TEXT NOT NULL CHECK (vertical_datum = 'NAVD88'),
    geoid_model TEXT NOT NULL CHECK (geoid_model = 'GEOID18'),
    epistemic_class tsm_twin.epistemic_status NOT NULL,
    certification_state tsm_twin.pe_certification_state NOT NULL DEFAULT 'SCREENING_UNVERIFIED',
    signed_by_pe_license TEXT,
    signed_by_pe_name TEXT,
    signed_at_utc TIMESTAMPTZ,
    ingested_at_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata JSONB NOT NULL DEFAULT '{}'::JSONB
);

-- 4D Scenarios & Phased Construction Registry
CREATE TABLE IF NOT EXISTS tsm_twin.scenarios (
    scenario_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    scenario_type TEXT NOT NULL CHECK (
        scenario_type IN ('HISTORICAL_T0', 'LIVE_GAGE_T_NOW', 'DESIGN_STORM', 'CONSTRUCTION_PHASE')
    ),
    return_period_years INTEGER,
    valid_from TIMESTAMPTZ NOT NULL,
    valid_to TIMESTAMPTZ,
    epistemic_class tsm_twin.epistemic_status NOT NULL DEFAULT 'SCENARIO',
    provenance_id UUID REFERENCES tsm_twin.provenance_artifacts(artifact_id)
);

-- Parcels with H3 Spatial Index & Temporal Validity (EPSG:2966 NAD83 Indiana West ftUS)
CREATE TABLE IF NOT EXISTS tsm_twin.parcels (
    parcel_uid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    state_parcel_id TEXT NOT NULL,
    county_fips CHAR(5) NOT NULL,
    h3_res10 VARCHAR(16) NOT NULL,
    geom geometry(MultiPolygon, 2966) NOT NULL,
    effective_firm_panel TEXT,
    sfha_zone TEXT,
    regulatory_bfe_navd88_ft NUMERIC(8, 3),
    valid_from TIMESTAMPTZ NOT NULL DEFAULT '2020-01-01T00:00:00Z',
    valid_to TIMESTAMPTZ,
    scenario_id TEXT NOT NULL DEFAULT 'BASELINE_T0' REFERENCES tsm_twin.scenarios(scenario_id),
    provenance_id UUID NOT NULL REFERENCES tsm_twin.provenance_artifacts(artifact_id)
);

CREATE INDEX IF NOT EXISTS idx_parcels_geom ON tsm_twin.parcels USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_parcels_h3 ON tsm_twin.parcels (h3_res10);
CREATE INDEX IF NOT EXISTS idx_parcels_temporal ON tsm_twin.parcels (scenario_id, valid_from, valid_to);

-- LOD2/LOD3 Structures & Elevation Audit Attributes (LAG, FFE, LFE, Freeboard)
CREATE TABLE IF NOT EXISTS tsm_twin.structures (
    structure_uid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    igio_building_id TEXT NOT NULL,
    parcel_uid UUID REFERENCES tsm_twin.parcels(parcel_uid),
    h3_res10 VARCHAR(16) NOT NULL,
    footprint_geom geometry(MultiPolygonZ, 2966) NOT NULL,
    roof_ridge_elev_navd88_ft NUMERIC(8, 3) NOT NULL,
    eave_elev_navd88_ft NUMERIC(8, 3) NOT NULL,
    lag_navd88_ft NUMERIC(8, 3) NOT NULL,
    lfe_navd88_ft NUMERIC(8, 3),
    ffe_navd88_ft NUMERIC(8, 3),
    certification_state tsm_twin.pe_certification_state NOT NULL DEFAULT 'SCREENING_UNVERIFIED',
    valid_from TIMESTAMPTZ NOT NULL DEFAULT '2020-01-01T00:00:00Z',
    valid_to TIMESTAMPTZ,
    scenario_id TEXT NOT NULL DEFAULT 'BASELINE_T0' REFERENCES tsm_twin.scenarios(scenario_id),
    provenance_id UUID NOT NULL REFERENCES tsm_twin.provenance_artifacts(artifact_id)
);

CREATE INDEX IF NOT EXISTS idx_structures_geom ON tsm_twin.structures USING GIST (footprint_geom);

-- Civil Hydraulic Conveyance: Culverts, Bridges & Levees/Berms
CREATE TABLE IF NOT EXISTS tsm_twin.hydraulic_structures (
    asset_uid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_code TEXT NOT NULL,
    asset_type TEXT NOT NULL CHECK (asset_type IN ('CULVERT', 'BRIDGE', 'LEVEE', 'FLOOD_BERM', 'OUTLET')),
    geom geometry(GeometryZ, 2966) NOT NULL,
    upstream_invert_navd88_ft NUMERIC(8, 3),
    downstream_invert_navd88_ft NUMERIC(8, 3),
    crest_elev_navd88_ft NUMERIC(8, 3),
    mannings_n NUMERIC(5, 4) NOT NULL CHECK (mannings_n > 0),
    diameter_or_span_ft NUMERIC(7, 2),
    valid_from TIMESTAMPTZ NOT NULL,
    valid_to TIMESTAMPTZ,
    scenario_id TEXT NOT NULL REFERENCES tsm_twin.scenarios(scenario_id),
    provenance_id UUID NOT NULL REFERENCES tsm_twin.provenance_artifacts(artifact_id)
);

-- Subsurface Utilities (Water, Sanitary Sewer, Storm Mains, Electric Ducts)
CREATE TABLE IF NOT EXISTS tsm_twin.subsurface_utilities (
    utility_uid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    system_domain TEXT NOT NULL CHECK (system_domain IN ('WATER', 'SANITARY_SEWER', 'STORMWATER', 'ELECTRIC', 'FIBER')),
    geom geometry(LineStringZ, 2966) NOT NULL,
    crown_elev_navd88_ft NUMERIC(8, 3) NOT NULL,
    invert_elev_navd88_ft NUMERIC(8, 3) NOT NULL,
    nominal_diameter_in NUMERIC(6, 2) NOT NULL,
    material TEXT NOT NULL,
    valid_from TIMESTAMPTZ NOT NULL,
    valid_to TIMESTAMPTZ,
    scenario_id TEXT NOT NULL REFERENCES tsm_twin.scenarios(scenario_id),
    provenance_id UUID NOT NULL REFERENCES tsm_twin.provenance_artifacts(artifact_id)
);

-- Geotechnical Soil Borings & Stratigraphy
CREATE TABLE IF NOT EXISTS tsm_twin.geotech_borings (
    boring_uid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    boring_id TEXT NOT NULL UNIQUE,
    location geometry(PointZ, 2966) NOT NULL,
    ground_surface_navd88_ft NUMERIC(8, 3) NOT NULL,
    water_table_navd88_ft NUMERIC(8, 3),
    uscs_soil_class TEXT NOT NULL,
    hydraulic_conductivity_ft_day NUMERIC(10, 4),
    valid_from TIMESTAMPTZ NOT NULL,
    valid_to TIMESTAMPTZ,
    provenance_id UUID NOT NULL REFERENCES tsm_twin.provenance_artifacts(artifact_id)
);

-- Guardrail Trigger: Prevent uncertified updates from overwriting PE_CERTIFIED structures
CREATE OR REPLACE FUNCTION tsm_twin.enforce_pe_certification_lock()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.certification_state = 'PE_CERTIFIED'
       AND NEW.certification_state <> 'PE_CERTIFIED' THEN
        RAISE EXCEPTION 'FAIL-CLOSED: Cannot overwrite PE_CERTIFIED structure (%) with uncertified state (%)',
            OLD.structure_uid, NEW.certification_state;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_structures_pe_lock ON tsm_twin.structures;
CREATE TRIGGER trg_structures_pe_lock
    BEFORE UPDATE ON tsm_twin.structures
    FOR EACH ROW EXECUTE FUNCTION tsm_twin.enforce_pe_certification_lock();

COMMIT;
