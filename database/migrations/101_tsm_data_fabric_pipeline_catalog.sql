-- 101: TSM real-world source, data-fabric and pipeline catalog.
-- Catalog evidence is descriptive; it never certifies survey, hydraulic or regulatory authority.
CREATE SCHEMA IF NOT EXISTS tsm_catalog;

CREATE TABLE IF NOT EXISTS tsm_catalog.registry_releases (
    registry_sha256 char(64) PRIMARY KEY CHECK (registry_sha256 ~ '^[a-f0-9]{64}$'),
    registry_version text NOT NULL,
    source_count integer NOT NULL CHECK (source_count >= 0),
    fabric_count integer NOT NULL CHECK (fabric_count >= 0),
    workflow_count integer NOT NULL CHECK (workflow_count >= 0),
    entrypoint_count integer NOT NULL CHECK (entrypoint_count >= 0),
    imported_at timestamptz NOT NULL DEFAULT now(),
    imported_by text NOT NULL DEFAULT current_user
);

CREATE TABLE IF NOT EXISTS tsm_catalog.source_registry (
    source_id text NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    publisher text NOT NULL CHECK (length(btrim(publisher)) > 0),
    title text NOT NULL CHECK (length(btrim(title)) > 0),
    canonical_uri text,
    authority_class text NOT NULL CHECK (authority_class IN (
        'CONTROLLED_FIELD','OFFICIAL_GOVERNMENT','AUTHORITATIVE_SCIENTIFIC',
        'PROJECT_CURATED','SECONDARY','DISCOVERY_ONLY','INFORMATIONAL_ONLY'
    )),
    verification_status text NOT NULL,
    data_domain text NOT NULL,
    access_protocol text NOT NULL,
    query_profile text NOT NULL,
    known_parameters text[] NOT NULL DEFAULT ARRAY[]::text[],
    source_registry_ref text NOT NULL,
    limitations jsonb NOT NULL CHECK (jsonb_typeof(limitations) = 'array'),
    record_body jsonb NOT NULL CHECK (jsonb_typeof(record_body) = 'object'),
    record_sha256 char(64) NOT NULL CHECK (record_sha256 ~ '^[a-f0-9]{64}$'),
    registry_snapshot_sha256 char(64) NOT NULL CHECK (registry_snapshot_sha256 ~ '^[a-f0-9]{64}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by text NOT NULL DEFAULT current_user,
    PRIMARY KEY (source_id, version),
    CHECK (canonical_uri IS NULL OR canonical_uri ~ '^https://')
);

CREATE INDEX IF NOT EXISTS source_registry_domain_status_idx
    ON tsm_catalog.source_registry (data_domain, verification_status);
CREATE INDEX IF NOT EXISTS source_registry_title_prefix_idx
    ON tsm_catalog.source_registry (lower(title) text_pattern_ops);
CREATE INDEX IF NOT EXISTS source_registry_publisher_prefix_idx
    ON tsm_catalog.source_registry (lower(publisher) text_pattern_ops);

CREATE TABLE IF NOT EXISTS tsm_catalog.data_fabrics (
    fabric_id text NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    domain text NOT NULL,
    title text NOT NULL,
    required_controls jsonb NOT NULL CHECK (jsonb_typeof(required_controls) = 'array'),
    record_body jsonb NOT NULL CHECK (jsonb_typeof(record_body) = 'object'),
    record_sha256 char(64) NOT NULL CHECK (record_sha256 ~ '^[a-f0-9]{64}$'),
    registry_snapshot_sha256 char(64) NOT NULL CHECK (registry_snapshot_sha256 ~ '^[a-f0-9]{64}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (fabric_id, version)
);

CREATE TABLE IF NOT EXISTS tsm_catalog.fabric_source_bindings (
    fabric_id text NOT NULL,
    fabric_version integer NOT NULL,
    source_id text NOT NULL,
    source_version integer NOT NULL,
    relationship text NOT NULL CHECK (relationship IN ('primary','supporting','context_only','archive_fallback')),
    PRIMARY KEY (fabric_id, fabric_version, source_id, source_version, relationship),
    FOREIGN KEY (fabric_id, fabric_version)
        REFERENCES tsm_catalog.data_fabrics(fabric_id, version) ON DELETE RESTRICT,
    FOREIGN KEY (source_id, source_version)
        REFERENCES tsm_catalog.source_registry(source_id, version) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS tsm_catalog.pipeline_definitions (
    pipeline_id text NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    inventory_kind text NOT NULL CHECK (inventory_kind IN ('workflow','entrypoint')),
    path text NOT NULL,
    domain text NOT NULL,
    review_status text NOT NULL CHECK (review_status IN (
        'NOT_REVIEWED','REVIEW_IN_PROGRESS','REVIEWED','VALIDATED','DEPRECATED','BLOCKED'
    )),
    execution_status text NOT NULL CHECK (execution_status IN (
        'NOT_ASSERTED','NOT_RUN','PASS','FAIL','BLOCKED','RETIRED'
    )),
    source_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    contract_refs text[] NOT NULL DEFAULT ARRAY[]::text[],
    notes text NOT NULL,
    record_body jsonb NOT NULL CHECK (jsonb_typeof(record_body) = 'object'),
    record_sha256 char(64) NOT NULL CHECK (record_sha256 ~ '^[a-f0-9]{64}$'),
    registry_snapshot_sha256 char(64) NOT NULL CHECK (registry_snapshot_sha256 ~ '^[a-f0-9]{64}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (pipeline_id, version, inventory_kind),
    UNIQUE (path, version, inventory_kind)
);

CREATE INDEX IF NOT EXISTS pipeline_domain_review_idx
    ON tsm_catalog.pipeline_definitions (domain, review_status, execution_status);

CREATE TABLE IF NOT EXISTS tsm_catalog.pipeline_source_bindings (
    pipeline_id text NOT NULL,
    pipeline_version integer NOT NULL,
    inventory_kind text NOT NULL,
    source_id text NOT NULL,
    source_version integer NOT NULL,
    role text NOT NULL CHECK (role IN ('input','reference','output','telemetry','configuration')),
    PRIMARY KEY (pipeline_id, pipeline_version, inventory_kind, source_id, source_version, role),
    FOREIGN KEY (pipeline_id, pipeline_version, inventory_kind)
        REFERENCES tsm_catalog.pipeline_definitions(pipeline_id, version, inventory_kind) ON DELETE RESTRICT,
    FOREIGN KEY (source_id, source_version)
        REFERENCES tsm_catalog.source_registry(source_id, version) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS tsm_catalog.standards_registry (
    standard_id text NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    title text NOT NULL,
    edition text NOT NULL,
    lifecycle_status text NOT NULL,
    reference_uri text NOT NULL CHECK (reference_uri ~ '^https://'),
    usage jsonb NOT NULL CHECK (jsonb_typeof(usage) = 'array'),
    conformance_claim text NOT NULL CHECK (conformance_claim = 'NOT_ASSERTED'),
    record_body jsonb NOT NULL CHECK (jsonb_typeof(record_body) = 'object'),
    record_sha256 char(64) NOT NULL CHECK (record_sha256 ~ '^[a-f0-9]{64}$'),
    registry_snapshot_sha256 char(64) NOT NULL CHECK (registry_snapshot_sha256 ~ '^[a-f0-9]{64}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (standard_id, version)
);

CREATE TABLE IF NOT EXISTS tsm_catalog.dataset_snapshots (
    snapshot_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id text NOT NULL,
    source_version integer NOT NULL,
    dataset_key text NOT NULL,
    source_vintage text NOT NULL,
    retrieved_at timestamptz NOT NULL,
    source_observed_at timestamptz,
    content_sha256 char(64) NOT NULL CHECK (content_sha256 ~ '^[a-f0-9]{64}$'),
    byte_length bigint NOT NULL CHECK (byte_length >= 0),
    native_crs text,
    horizontal_datum text,
    datum_realization text,
    coordinate_epoch numeric,
    vertical_datum text NOT NULL DEFAULT 'UNKNOWN',
    geoid_model text NOT NULL DEFAULT 'UNKNOWN',
    coordinate_operation text,
    vertical_grid_sha256 char(64),
    units text,
    license_id text,
    access_class text NOT NULL CHECK (access_class IN ('PUBLIC','CONTROLLED','RESTRICTED')),
    authority_class text NOT NULL CHECK (authority_class IN (
        'CONTROLLED_FIELD','OFFICIAL_GOVERNMENT','AUTHORITATIVE_SCIENTIFIC',
        'PROJECT_CURATED','SECONDARY','DISCOVERY_ONLY','INFORMATIONAL_ONLY'
    )),
    metadata jsonb NOT NULL CHECK (jsonb_typeof(metadata) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (source_id, source_version)
        REFERENCES tsm_catalog.source_registry(source_id, version) ON DELETE RESTRICT,
    UNIQUE (source_id, source_version, dataset_key, content_sha256),
    CHECK (vertical_grid_sha256 IS NULL OR vertical_grid_sha256 ~ '^[a-f0-9]{64}$')
);

CREATE TABLE IF NOT EXISTS tsm_catalog.pipeline_run_events (
    run_event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    pipeline_id text NOT NULL,
    pipeline_version integer NOT NULL,
    inventory_kind text NOT NULL,
    run_key text NOT NULL,
    run_status text NOT NULL CHECK (run_status IN (
        'QUEUED','RUNNING','SUCCEEDED','FAILED','BLOCKED','CANCELLED'
    )),
    started_at timestamptz,
    completed_at timestamptz,
    input_manifest_sha256 char(64),
    output_manifest_sha256 char(64),
    software_environment jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(software_environment) = 'object'),
    result_metadata jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(result_metadata) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (pipeline_id, pipeline_version, inventory_kind)
        REFERENCES tsm_catalog.pipeline_definitions(pipeline_id, version, inventory_kind) ON DELETE RESTRICT,
    CHECK (input_manifest_sha256 IS NULL OR input_manifest_sha256 ~ '^[a-f0-9]{64}$'),
    CHECK (output_manifest_sha256 IS NULL OR output_manifest_sha256 ~ '^[a-f0-9]{64}$'),
    CHECK (completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at)
);

CREATE TABLE IF NOT EXISTS tsm_catalog.quality_check_events (
    quality_event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id uuid NOT NULL REFERENCES tsm_catalog.dataset_snapshots(snapshot_id) ON DELETE RESTRICT,
    check_id text NOT NULL,
    check_version text NOT NULL,
    status text NOT NULL CHECK (status IN ('PASS','FAIL','WARN','UNKNOWN','NOT_APPLICABLE')),
    measured_value jsonb,
    acceptance_criteria jsonb NOT NULL,
    evidence_sha256 char(64),
    checked_at timestamptz NOT NULL DEFAULT now(),
    checked_by text NOT NULL,
    CHECK (evidence_sha256 IS NULL OR evidence_sha256 ~ '^[a-f0-9]{64}$')
);

CREATE OR REPLACE FUNCTION tsm_catalog.reject_catalog_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'TSM catalog records are append-only; insert a new version or event';
END;
$$;

DO $$
DECLARE
    target_table text;
BEGIN
    FOREACH target_table IN ARRAY ARRAY[
        'registry_releases','source_registry','data_fabrics','fabric_source_bindings',
        'pipeline_definitions','pipeline_source_bindings','standards_registry',
        'dataset_snapshots','pipeline_run_events','quality_check_events'
    ] LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS %I_append_only ON tsm_catalog.%I', target_table, target_table);
        EXECUTE format(
            'CREATE TRIGGER %I_append_only BEFORE UPDATE OR DELETE ON tsm_catalog.%I '
            'FOR EACH ROW EXECUTE FUNCTION tsm_catalog.reject_catalog_mutation()',
            target_table, target_table
        );
        EXECUTE format('DROP TRIGGER IF EXISTS %I_no_truncate ON tsm_catalog.%I', target_table, target_table);
        EXECUTE format(
            'CREATE TRIGGER %I_no_truncate BEFORE TRUNCATE ON tsm_catalog.%I '
            'FOR EACH STATEMENT EXECUTE FUNCTION tsm_catalog.reject_catalog_mutation()',
            target_table, target_table
        );
    END LOOP;
END;
$$;

CREATE OR REPLACE FUNCTION tsm_catalog.escape_like_literal(input_value text)
RETURNS text
LANGUAGE sql
IMMUTABLE
STRICT
PARALLEL SAFE
AS $$
    SELECT replace(
        replace(
            replace(input_value, E'\\', E'\\\\'),
            '%', E'\\%'
        ),
        '_', E'\\_'
    );
$$;

CREATE OR REPLACE FUNCTION tsm_catalog.search_sources(
    p_query text,
    p_match_mode text DEFAULT 'contains'
)
RETURNS TABLE (
    source_id text,
    version integer,
    title text,
    publisher text,
    canonical_uri text,
    authority_class text,
    verification_status text,
    data_domain text
)
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, tsm_catalog
AS $$
DECLARE
    escaped_query text;
BEGIN
    IF p_query IS NULL OR length(btrim(p_query)) = 0 OR length(p_query) > 256 THEN
        RAISE EXCEPTION 'TSM_CATALOG_QUERY_INVALID: query must contain 1..256 characters';
    END IF;
    IF p_match_mode IS NULL OR p_match_mode NOT IN ('exact','prefix','contains') THEN
        RAISE EXCEPTION 'TSM_CATALOG_MATCH_MODE_INVALID: allowed modes are exact, prefix, contains';
    END IF;

    escaped_query := tsm_catalog.escape_like_literal(p_query);

    RETURN QUERY
    SELECT s.source_id, s.version, s.title, s.publisher, s.canonical_uri,
           s.authority_class, s.verification_status, s.data_domain
      FROM tsm_catalog.source_registry AS s
     WHERE CASE p_match_mode
         WHEN 'exact' THEN
             lower(s.source_id) = lower(p_query)
             OR lower(s.title) = lower(p_query)
             OR lower(s.publisher) = lower(p_query)
         WHEN 'prefix' THEN
             s.source_id ILIKE escaped_query || '%' ESCAPE E'\\'
             OR s.title ILIKE escaped_query || '%' ESCAPE E'\\'
             OR s.publisher ILIKE escaped_query || '%' ESCAPE E'\\'
         WHEN 'contains' THEN
             s.source_id ILIKE '%' || escaped_query || '%' ESCAPE E'\\'
             OR s.title ILIKE '%' || escaped_query || '%' ESCAPE E'\\'
             OR s.publisher ILIKE '%' || escaped_query || '%' ESCAPE E'\\'
         ELSE false
     END
     ORDER BY s.source_id, s.version;
END;
$$;

REVOKE ALL ON SCHEMA tsm_catalog FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA tsm_catalog FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA tsm_catalog FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA tsm_catalog FROM PUBLIC;
