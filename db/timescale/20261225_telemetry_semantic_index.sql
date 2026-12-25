-- TSM telemetry identity, datum provenance, PostGIS filtering, and transactional index outbox.
-- Requires PostgreSQL with TimescaleDB and PostGIS installed before applying.
BEGIN;
CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SEQUENCE IF NOT EXISTS public.tsm_gage_observation_vector_id_seq START WITH 1001 INCREMENT BY 1;
ALTER TABLE public.tsm_gage_observation
    ADD COLUMN IF NOT EXISTS vector_id BIGINT,
    ADD COLUMN IF NOT EXISTS quality_status TEXT NOT NULL DEFAULT 'PROVISIONAL',
    ADD COLUMN IF NOT EXISTS datum_gate_status TEXT NOT NULL DEFAULT 'BLOCKED_UNVERIFIED_DATUM',
    ADD COLUMN IF NOT EXISTS datum_snapshot_sha256 CHAR(64),
    ADD COLUMN IF NOT EXISTS source_content_sha256 CHAR(64),
    ADD COLUMN IF NOT EXISTS source_uri TEXT,
    ADD COLUMN IF NOT EXISTS station_geom geometry(Point, 4326),
    ADD COLUMN IF NOT EXISTS retrieval_id UUID,
    ADD COLUMN IF NOT EXISTS nwps_observed_category TEXT,
    ADD COLUMN IF NOT EXISTS nwps_forecast_category TEXT,
    ADD COLUMN IF NOT EXISTS nwps_flood_categories JSONB,
    ADD COLUMN IF NOT EXISTS nwps_stage_units TEXT,
    ADD COLUMN IF NOT EXISTS nwps_flow_units TEXT,
    ADD COLUMN IF NOT EXISTS nwps_content_sha256 CHAR(64),
    ADD COLUMN IF NOT EXISTS nwps_source_uri TEXT,
    ADD COLUMN IF NOT EXISTS nwps_retrieved_at TIMESTAMPTZ;

ALTER TABLE public.tsm_gage_observation
    ALTER COLUMN vector_id SET DEFAULT nextval('public.tsm_gage_observation_vector_id_seq');

UPDATE public.tsm_gage_observation
SET vector_id = nextval('public.tsm_gage_observation_vector_id_seq')
WHERE vector_id IS NULL;

SELECT setval(
    'public.tsm_gage_observation_vector_id_seq',
    GREATEST(COALESCE((SELECT MAX(vector_id) FROM public.tsm_gage_observation), 1000), 1000) + 1,
    false
);

ALTER TABLE public.tsm_gage_observation
    ALTER COLUMN vector_id SET NOT NULL;

DO $
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'tsm_gage_observation_quality_status_check') THEN
        ALTER TABLE public.tsm_gage_observation
            ADD CONSTRAINT tsm_gage_observation_quality_status_check
            CHECK (quality_status IN ('APPROVED','PROVISIONAL','ESTIMATED','UNAVAILABLE'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'tsm_gage_observation_datum_gate_check') THEN
        ALTER TABLE public.tsm_gage_observation
            ADD CONSTRAINT tsm_gage_observation_datum_gate_check
            CHECK (datum_gate_status IN ('VERIFIED_NAVD88_STATION_REFERENCE','BLOCKED_UNVERIFIED_DATUM'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'tsm_gage_observation_hashes_check') THEN
        ALTER TABLE public.tsm_gage_observation
            ADD CONSTRAINT tsm_gage_observation_hashes_check
            CHECK (
                (datum_snapshot_sha256 IS NULL OR datum_snapshot_sha256 ~ '^[0-9a-f]{64}

CREATE UNIQUE INDEX IF NOT EXISTS tsm_gage_observation_vector_time_uq
    ON public.tsm_gage_observation (vector_id, time);
CREATE UNIQUE INDEX IF NOT EXISTS tsm_gage_observation_natural_key_uq
    ON public.tsm_gage_observation (site_no, parameter_code, time);
CREATE INDEX IF NOT EXISTS tsm_gage_observation_site_time_idx
    ON public.tsm_gage_observation (site_no, time DESC);
CREATE INDEX IF NOT EXISTS tsm_gage_observation_station_geom_gix
    ON public.tsm_gage_observation USING GIST (station_geom);

CREATE TABLE IF NOT EXISTS public.tsm_telemetry_vector_outbox (
    vector_id BIGINT PRIMARY KEY CHECK (vector_id > 0),
    observed_at TIMESTAMPTZ NOT NULL,
    embedding_text TEXT NOT NULL CHECK (length(embedding_text) BETWEEN 1 AND 8192),
    payload JSONB NOT NULL,
    state TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (state IN ('PENDING','PROCESSING','INDEXED','FAILED')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    last_error TEXT,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS tsm_telemetry_vector_outbox_pending_idx
    ON public.tsm_telemetry_vector_outbox (next_attempt_at, created_at)
    WHERE state IN ('PENDING','PROCESSING');

CREATE TABLE IF NOT EXISTS public.tsm_telemetry_index_metadata (
    index_name TEXT PRIMARY KEY,
    dimension INTEGER NOT NULL CHECK (dimension > 0 AND dimension % 8 = 0),
    bit_width INTEGER NOT NULL CHECK (bit_width IN (2,3,4)),
    index_format TEXT NOT NULL CHECK (index_format = 'turbovec-tvim'),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    indexed_vector_count BIGINT NOT NULL DEFAULT 0 CHECK (indexed_vector_count >= 0)
);
INSERT INTO public.tsm_telemetry_index_metadata
    (index_name, dimension, bit_width, index_format)
VALUES ('gage-observations', 1536, 4, 'turbovec-tvim')
ON CONFLICT (index_name) DO NOTHING;

-- Compatibility view: canonical storage remains the existing TSM hypertable.
DO $$
BEGIN
    IF to_regclass('public.idnr_gauge_telemetry') IS NULL THEN
        EXECUTE $view$
            CREATE VIEW public.idnr_gauge_telemetry AS
            SELECT vector_id, site_no AS gauge_id, time AS timestamp,
                   CASE WHEN parameter_code = '00065' THEN value_ft END AS gage_height_ft,
                   NULL::DOUBLE PRECISION AS water_surface_elevation_navd88_ft,
                   CASE WHEN parameter_code = '00060' THEN value_raw END AS discharge_cfs,
                   parameter_code, value_raw, quality_status, datum_gate_status,
                   datum_snapshot_sha256, source_content_sha256, station_geom,
                   nwps_observed_category, nwps_forecast_category, nwps_flood_categories,
                   nwps_stage_units, nwps_flow_units, nwps_content_sha256,
                   nwps_source_uri, nwps_retrieved_at
            FROM public.tsm_gage_observation
        $view$;
    END IF;
END
$$;

COMMENT ON TABLE public.idnr_gauge_telemetry IS
    'Compatibility surface over tsm_gage_observation. Parameter 00065 is station-relative gage height, never NAVD88 WSE.';
COMMIT;
)
                AND (source_content_sha256 IS NULL OR source_content_sha256 ~ '^[0-9a-f]{64}

CREATE UNIQUE INDEX IF NOT EXISTS tsm_gage_observation_vector_time_uq
    ON public.tsm_gage_observation (vector_id, time);
CREATE UNIQUE INDEX IF NOT EXISTS tsm_gage_observation_natural_key_uq
    ON public.tsm_gage_observation (site_no, parameter_code, time);
CREATE INDEX IF NOT EXISTS tsm_gage_observation_site_time_idx
    ON public.tsm_gage_observation (site_no, time DESC);
CREATE INDEX IF NOT EXISTS tsm_gage_observation_station_geom_gix
    ON public.tsm_gage_observation USING GIST (station_geom);

CREATE TABLE IF NOT EXISTS public.tsm_telemetry_vector_outbox (
    vector_id BIGINT PRIMARY KEY CHECK (vector_id > 0),
    observed_at TIMESTAMPTZ NOT NULL,
    embedding_text TEXT NOT NULL CHECK (length(embedding_text) BETWEEN 1 AND 8192),
    payload JSONB NOT NULL,
    state TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (state IN ('PENDING','PROCESSING','INDEXED','FAILED')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    last_error TEXT,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS tsm_telemetry_vector_outbox_pending_idx
    ON public.tsm_telemetry_vector_outbox (next_attempt_at, created_at)
    WHERE state IN ('PENDING','PROCESSING');

CREATE TABLE IF NOT EXISTS public.tsm_telemetry_index_metadata (
    index_name TEXT PRIMARY KEY,
    dimension INTEGER NOT NULL CHECK (dimension > 0 AND dimension % 8 = 0),
    bit_width INTEGER NOT NULL CHECK (bit_width IN (2,3,4)),
    index_format TEXT NOT NULL CHECK (index_format = 'turbovec-tvim'),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    indexed_vector_count BIGINT NOT NULL DEFAULT 0 CHECK (indexed_vector_count >= 0)
);
INSERT INTO public.tsm_telemetry_index_metadata
    (index_name, dimension, bit_width, index_format)
VALUES ('gage-observations', 1536, 4, 'turbovec-tvim')
ON CONFLICT (index_name) DO NOTHING;

-- Compatibility view: canonical storage remains the existing TSM hypertable.
DO $$
BEGIN
    IF to_regclass('public.idnr_gauge_telemetry') IS NULL THEN
        EXECUTE $view$
            CREATE VIEW public.idnr_gauge_telemetry AS
            SELECT vector_id, site_no AS gauge_id, time AS timestamp,
                   CASE WHEN parameter_code = '00065' THEN value_ft END AS water_surface_elevation_ft,
                   CASE WHEN parameter_code = '00060' THEN value_raw END AS discharge_cfs,
                   parameter_code, value_raw, quality_status, datum_gate_status,
                   datum_snapshot_sha256, source_content_sha256, station_geom,
                   nwps_observed_category, nwps_forecast_category, nwps_flood_categories
            FROM public.tsm_gage_observation
        $view$;
    END IF;
END
$$;

COMMENT ON VIEW public.idnr_gauge_telemetry IS
    'Compatibility view over tsm_gage_observation. 00065 is station-relative gage height, not NAVD88 WSE.';
COMMIT;
)
            );
    END IF;
END
$;

CREATE UNIQUE INDEX IF NOT EXISTS tsm_gage_observation_vector_time_uq
    ON public.tsm_gage_observation (vector_id, time);
CREATE UNIQUE INDEX IF NOT EXISTS tsm_gage_observation_natural_key_uq
    ON public.tsm_gage_observation (site_no, parameter_code, time);
CREATE INDEX IF NOT EXISTS tsm_gage_observation_site_time_idx
    ON public.tsm_gage_observation (site_no, time DESC);
CREATE INDEX IF NOT EXISTS tsm_gage_observation_station_geom_gix
    ON public.tsm_gage_observation USING GIST (station_geom);

CREATE TABLE IF NOT EXISTS public.tsm_telemetry_vector_outbox (
    vector_id BIGINT PRIMARY KEY CHECK (vector_id > 0),
    observed_at TIMESTAMPTZ NOT NULL,
    embedding_text TEXT NOT NULL CHECK (length(embedding_text) BETWEEN 1 AND 8192),
    payload JSONB NOT NULL,
    state TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (state IN ('PENDING','PROCESSING','INDEXED','FAILED')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    last_error TEXT,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS tsm_telemetry_vector_outbox_pending_idx
    ON public.tsm_telemetry_vector_outbox (next_attempt_at, created_at)
    WHERE state IN ('PENDING','PROCESSING');

CREATE TABLE IF NOT EXISTS public.tsm_telemetry_index_metadata (
    index_name TEXT PRIMARY KEY,
    dimension INTEGER NOT NULL CHECK (dimension > 0 AND dimension % 8 = 0),
    bit_width INTEGER NOT NULL CHECK (bit_width IN (2,3,4)),
    index_format TEXT NOT NULL CHECK (index_format = 'turbovec-tvim'),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    indexed_vector_count BIGINT NOT NULL DEFAULT 0 CHECK (indexed_vector_count >= 0)
);
INSERT INTO public.tsm_telemetry_index_metadata
    (index_name, dimension, bit_width, index_format)
VALUES ('gage-observations', 1536, 4, 'turbovec-tvim')
ON CONFLICT (index_name) DO NOTHING;

-- Compatibility view: canonical storage remains the existing TSM hypertable.
DO $$
BEGIN
    IF to_regclass('public.idnr_gauge_telemetry') IS NULL THEN
        EXECUTE $view$
            CREATE VIEW public.idnr_gauge_telemetry AS
            SELECT vector_id, site_no AS gauge_id, time AS timestamp,
                   CASE WHEN parameter_code = '00065' THEN value_ft END AS water_surface_elevation_ft,
                   CASE WHEN parameter_code = '00060' THEN value_raw END AS discharge_cfs,
                   parameter_code, value_raw, quality_status, datum_gate_status,
                   datum_snapshot_sha256, source_content_sha256, station_geom,
                   nwps_observed_category, nwps_forecast_category, nwps_flood_categories
            FROM public.tsm_gage_observation
        $view$;
    END IF;
END
$$;

COMMENT ON VIEW public.idnr_gauge_telemetry IS
    'Compatibility view over tsm_gage_observation. 00065 is station-relative gage height, not NAVD88 WSE.';
COMMIT;
