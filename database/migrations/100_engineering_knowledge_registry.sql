-- 100: Versioned, append-only engineering knowledge and authority register.
-- This stores research/evidence records. It does not certify engineering work.
CREATE SCHEMA IF NOT EXISTS tsm_knowledge;

CREATE TABLE IF NOT EXISTS tsm_knowledge.engineering_knowledge_records (
    record_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    record_key text NOT NULL,
    version text NOT NULL CHECK (version ~ '^[0-9]+[.][0-9]+[.][0-9]+$'),
    title text NOT NULL CHECK (length(btrim(title)) >= 3),
    discipline text[] NOT NULL CHECK (cardinality(discipline) > 0),
    classification text NOT NULL CHECK (classification IN (
        'law_regulation','adopted_code','agency_specification','agency_guidance',
        'consensus_standard','peer_reviewed_research','software_documentation',
        'internal_policy','derived_method'
    )),
    lifecycle_status text NOT NULL CHECK (lifecycle_status IN (
        'research','draft','technically_checked','pe_review_pending',
        'authorized_issue','superseded','rejected'
    )),
    evidence_class text NOT NULL CHECK (evidence_class IN (
        'observed','authoritative_published','derived','estimated',
        'simulated','illustrative','unknown','unavailable','quarantined'
    )),
    record_body jsonb NOT NULL CHECK (jsonb_typeof(record_body) = 'object'),
    record_sha256 char(64) NOT NULL CHECK (record_sha256 ~ '^[a-f0-9]{64}$'),
    source_snapshot_sha256 char(64) NOT NULL CHECK (source_snapshot_sha256 ~ '^[a-f0-9]{64}$'),
    created_by text NOT NULL DEFAULT current_user,
    created_at timestamptz NOT NULL DEFAULT now(),
    supersedes_record_id uuid REFERENCES tsm_knowledge.engineering_knowledge_records(record_id) ON DELETE RESTRICT,
    UNIQUE (record_key, version),
    CHECK (supersedes_record_id IS NULL OR supersedes_record_id <> record_id)
);

CREATE INDEX IF NOT EXISTS engineering_knowledge_status_idx
    ON tsm_knowledge.engineering_knowledge_records(lifecycle_status, created_at DESC);
CREATE INDEX IF NOT EXISTS engineering_knowledge_discipline_gin
    ON tsm_knowledge.engineering_knowledge_records USING gin(discipline);
CREATE INDEX IF NOT EXISTS engineering_knowledge_body_gin
    ON tsm_knowledge.engineering_knowledge_records USING gin(record_body);

CREATE TABLE IF NOT EXISTS tsm_knowledge.engineering_knowledge_sources (
    source_id uuid PRIMARY KEY,
    source_key text NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    authority text NOT NULL,
    title text NOT NULL,
    canonical_uri text NOT NULL CHECK (canonical_uri ~ '^https://'),
    edition_or_revision text NOT NULL,
    source_classification text NOT NULL,
    applicability text NOT NULL,
    limitations jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(limitations) = 'array'),
    review_status text NOT NULL CHECK (review_status IN (
        'not_reviewed','official_source_page_reviewed','official_publication_index_reviewed',
        'landing_page_reviewed_area_not_validated','official_portal_linked_specific_sections_not_reviewed',
        'official_portal_and_rule_document_reviewed_specific_project_applicability_pending',
        'official_source_page_not_full_technical_review','superseded','rejected'
    )),
    source_content_sha256 char(64) CHECK (source_content_sha256 IS NULL OR source_content_sha256 ~ '^[a-f0-9]{64}$'),
    register_record_sha256 char(64) NOT NULL CHECK (register_record_sha256 ~ '^[a-f0-9]{64}$'),
    checked_at date NOT NULL,
    created_by text NOT NULL DEFAULT current_user,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_key, version)
);

CREATE INDEX IF NOT EXISTS engineering_knowledge_sources_authority_idx
    ON tsm_knowledge.engineering_knowledge_sources(authority, checked_at DESC);
CREATE INDEX IF NOT EXISTS engineering_knowledge_sources_uri_idx
    ON tsm_knowledge.engineering_knowledge_sources(canonical_uri);

CREATE TABLE IF NOT EXISTS tsm_knowledge.engineering_knowledge_source_links (
    record_id uuid NOT NULL REFERENCES tsm_knowledge.engineering_knowledge_records(record_id) ON DELETE RESTRICT,
    source_id uuid NOT NULL REFERENCES tsm_knowledge.engineering_knowledge_sources(source_id) ON DELETE RESTRICT,
    relationship text NOT NULL CHECK (relationship IN ('governs','supports','contradicts','supersedes','context_only')),
    PRIMARY KEY (record_id, source_id, relationship)
);

CREATE TABLE IF NOT EXISTS tsm_knowledge.engineering_knowledge_review_events (
    review_event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    record_id uuid NOT NULL REFERENCES tsm_knowledge.engineering_knowledge_records(record_id) ON DELETE RESTRICT,
    reviewer_identity text NOT NULL,
    reviewer_role text NOT NULL,
    disposition text NOT NULL CHECK (disposition IN (
        'technical_check_passed','technical_check_failed','pe_review_requested',
        'pe_authorized_issue','authority_accepted','rejected','superseded'
    )),
    authorized_purpose text,
    evidence_uri text,
    evidence_sha256 char(64) CHECK (evidence_sha256 IS NULL OR evidence_sha256 ~ '^[a-f0-9]{64}$'),
    comment text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS engineering_knowledge_review_record_idx
    ON tsm_knowledge.engineering_knowledge_review_events(record_id, created_at DESC);

CREATE OR REPLACE FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Engineering knowledge records are append-only; create a new version or review event';
END;
$$;

DROP TRIGGER IF EXISTS engineering_knowledge_records_append_only
    ON tsm_knowledge.engineering_knowledge_records;
CREATE TRIGGER engineering_knowledge_records_append_only
    BEFORE UPDATE OR DELETE ON tsm_knowledge.engineering_knowledge_records
    FOR EACH ROW EXECUTE FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation();

DROP TRIGGER IF EXISTS engineering_knowledge_sources_append_only
    ON tsm_knowledge.engineering_knowledge_sources;
CREATE TRIGGER engineering_knowledge_sources_append_only
    BEFORE UPDATE OR DELETE ON tsm_knowledge.engineering_knowledge_sources
    FOR EACH ROW EXECUTE FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation();

DROP TRIGGER IF EXISTS engineering_knowledge_reviews_append_only
    ON tsm_knowledge.engineering_knowledge_review_events;
CREATE TRIGGER engineering_knowledge_reviews_append_only
    BEFORE UPDATE OR DELETE ON tsm_knowledge.engineering_knowledge_review_events
    FOR EACH ROW EXECUTE FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation();

DROP TRIGGER IF EXISTS engineering_knowledge_links_append_only
    ON tsm_knowledge.engineering_knowledge_source_links;
CREATE TRIGGER engineering_knowledge_links_append_only
    BEFORE UPDATE OR DELETE ON tsm_knowledge.engineering_knowledge_source_links
    FOR EACH ROW EXECUTE FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation();

REVOKE ALL ON SCHEMA tsm_knowledge FROM PUBLIC;
REVOKE ALL ON tsm_knowledge.engineering_knowledge_records FROM PUBLIC;
REVOKE ALL ON tsm_knowledge.engineering_knowledge_sources FROM PUBLIC;
REVOKE ALL ON tsm_knowledge.engineering_knowledge_source_links FROM PUBLIC;
REVOKE ALL ON tsm_knowledge.engineering_knowledge_review_events FROM PUBLIC;
REVOKE ALL ON FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation() FROM PUBLIC;
),
    title text NOT NULL CHECK (length(btrim(title)) >= 3),
    discipline text[] NOT NULL CHECK (cardinality(discipline) > 0),
    classification text NOT NULL CHECK (classification IN (
        'law_regulation','adopted_code','agency_specification','agency_guidance',
        'consensus_standard','peer_reviewed_research','software_documentation',
        'internal_policy','derived_method'
    )),
    lifecycle_status text NOT NULL CHECK (lifecycle_status IN (
        'research','draft','technically_checked','pe_review_pending',
        'authorized_issue','superseded','rejected'
    )),
    evidence_class text NOT NULL CHECK (evidence_class IN (
        'observed','authoritative_published','derived','estimated',
        'simulated','illustrative','unknown','unavailable','quarantined'
    )),
    record_body jsonb NOT NULL CHECK (jsonb_typeof(record_body) = 'object'),
    record_sha256 char(64) NOT NULL CHECK (record_sha256 ~ '^[a-f0-9]{64}$'),
    source_snapshot_sha256 char(64) NOT NULL CHECK (source_snapshot_sha256 ~ '^[a-f0-9]{64}$'),
    created_by text NOT NULL DEFAULT current_user,
    created_at timestamptz NOT NULL DEFAULT now(),
    supersedes_record_id uuid REFERENCES tsm_knowledge.engineering_knowledge_records(record_id) ON DELETE RESTRICT,
    UNIQUE (record_key, version),
    CHECK (supersedes_record_id IS NULL OR supersedes_record_id <> record_id)
);

CREATE INDEX IF NOT EXISTS engineering_knowledge_status_idx
    ON tsm_knowledge.engineering_knowledge_records(lifecycle_status, created_at DESC);
CREATE INDEX IF NOT EXISTS engineering_knowledge_discipline_gin
    ON tsm_knowledge.engineering_knowledge_records USING gin(discipline);
CREATE INDEX IF NOT EXISTS engineering_knowledge_body_gin
    ON tsm_knowledge.engineering_knowledge_records USING gin(record_body);

CREATE TABLE IF NOT EXISTS tsm_knowledge.engineering_knowledge_sources (
    source_id uuid PRIMARY KEY,
    source_key text NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    authority text NOT NULL,
    title text NOT NULL,
    canonical_uri text NOT NULL CHECK (canonical_uri ~ '^https://'),
    edition_or_revision text NOT NULL,
    source_classification text NOT NULL,
    applicability text NOT NULL,
    limitations jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(limitations) = 'array'),
    review_status text NOT NULL CHECK (review_status IN (
        'not_reviewed','official_source_page_reviewed','official_publication_index_reviewed',
        'landing_page_reviewed_area_not_validated','official_portal_linked_specific_sections_not_reviewed',
        'official_portal_and_rule_document_reviewed_specific_project_applicability_pending',
        'official_source_page_not_full_technical_review','superseded','rejected'
    )),
    source_content_sha256 char(64) CHECK (source_content_sha256 IS NULL OR source_content_sha256 ~ '^[a-f0-9]{64}$'),
    register_record_sha256 char(64) NOT NULL CHECK (register_record_sha256 ~ '^[a-f0-9]{64}$'),
    checked_at date NOT NULL,
    created_by text NOT NULL DEFAULT current_user,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_key, version)
);

CREATE INDEX IF NOT EXISTS engineering_knowledge_sources_authority_idx
    ON tsm_knowledge.engineering_knowledge_sources(authority, checked_at DESC);
CREATE INDEX IF NOT EXISTS engineering_knowledge_sources_uri_idx
    ON tsm_knowledge.engineering_knowledge_sources(canonical_uri);

CREATE TABLE IF NOT EXISTS tsm_knowledge.engineering_knowledge_source_links (
    record_id uuid NOT NULL REFERENCES tsm_knowledge.engineering_knowledge_records(record_id) ON DELETE RESTRICT,
    source_id uuid NOT NULL REFERENCES tsm_knowledge.engineering_knowledge_sources(source_id) ON DELETE RESTRICT,
    relationship text NOT NULL CHECK (relationship IN ('governs','supports','contradicts','supersedes','context_only')),
    PRIMARY KEY (record_id, source_id, relationship)
);

CREATE TABLE IF NOT EXISTS tsm_knowledge.engineering_knowledge_review_events (
    review_event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    record_id uuid NOT NULL REFERENCES tsm_knowledge.engineering_knowledge_records(record_id) ON DELETE RESTRICT,
    reviewer_identity text NOT NULL,
    reviewer_role text NOT NULL,
    disposition text NOT NULL CHECK (disposition IN (
        'technical_check_passed','technical_check_failed','pe_review_requested',
        'pe_authorized_issue','authority_accepted','rejected','superseded'
    )),
    authorized_purpose text,
    evidence_uri text,
    evidence_sha256 char(64) CHECK (evidence_sha256 IS NULL OR evidence_sha256 ~ '^[a-f0-9]{64}$'),
    comment text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS engineering_knowledge_review_record_idx
    ON tsm_knowledge.engineering_knowledge_review_events(record_id, created_at DESC);

CREATE OR REPLACE FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Engineering knowledge records are append-only; create a new version or review event';
END;
$$;

DROP TRIGGER IF EXISTS engineering_knowledge_records_append_only
    ON tsm_knowledge.engineering_knowledge_records;
CREATE TRIGGER engineering_knowledge_records_append_only
    BEFORE UPDATE OR DELETE ON tsm_knowledge.engineering_knowledge_records
    FOR EACH ROW EXECUTE FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation();

DROP TRIGGER IF EXISTS engineering_knowledge_sources_append_only
    ON tsm_knowledge.engineering_knowledge_sources;
CREATE TRIGGER engineering_knowledge_sources_append_only
    BEFORE UPDATE OR DELETE ON tsm_knowledge.engineering_knowledge_sources
    FOR EACH ROW EXECUTE FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation();

DROP TRIGGER IF EXISTS engineering_knowledge_reviews_append_only
    ON tsm_knowledge.engineering_knowledge_review_events;
CREATE TRIGGER engineering_knowledge_reviews_append_only
    BEFORE UPDATE OR DELETE ON tsm_knowledge.engineering_knowledge_review_events
    FOR EACH ROW EXECUTE FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation();

DROP TRIGGER IF EXISTS engineering_knowledge_links_append_only
    ON tsm_knowledge.engineering_knowledge_source_links;
CREATE TRIGGER engineering_knowledge_links_append_only
    BEFORE UPDATE OR DELETE ON tsm_knowledge.engineering_knowledge_source_links
    FOR EACH ROW EXECUTE FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation();

REVOKE ALL ON SCHEMA tsm_knowledge FROM PUBLIC;
REVOKE ALL ON tsm_knowledge.engineering_knowledge_records FROM PUBLIC;
REVOKE ALL ON tsm_knowledge.engineering_knowledge_sources FROM PUBLIC;
REVOKE ALL ON tsm_knowledge.engineering_knowledge_source_links FROM PUBLIC;
REVOKE ALL ON tsm_knowledge.engineering_knowledge_review_events FROM PUBLIC;
REVOKE ALL ON FUNCTION tsm_knowledge.reject_engineering_knowledge_mutation() FROM PUBLIC;
