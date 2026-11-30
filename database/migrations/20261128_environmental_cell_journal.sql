-- Shared, append-only H3 environmental history for the public twin.
-- Writes are service-operator authenticated; anonymous readers see only
-- explicitly published records. User-reported notes default to restricted.
BEGIN;

CREATE TABLE IF NOT EXISTS tsm.environmental_cell_journal (
  record_id text PRIMARY KEY CHECK (record_id ~ '^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$'),
  cell_id text NOT NULL CHECK (cell_id ~ '^[0-9a-f]{15}$'),
  recorded_at timestamptz NOT NULL,
  kind text NOT NULL CHECK (kind IN ('weather','season','visitation','environment')),
  evidence_class text NOT NULL CHECK (evidence_class IN ('observed','derived','simulated')),
  source_uri text,
  source_sha256 char(64) CHECK (source_sha256 IS NULL OR source_sha256 ~ '^[0-9a-f]{64}$'),
  source_hash_verification text NOT NULL CHECK (source_hash_verification IN ('not-applicable','operator-declared-not-fetched')),
  source_license text,
  visibility text NOT NULL DEFAULT 'restricted' CHECK (visibility IN ('restricted','public')),
  values_json jsonb NOT NULL CHECK (jsonb_typeof(values_json) = 'object'),
  payload_sha256 char(64) NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
  recorded_by text NOT NULL CHECK (length(recorded_by) BETWEEN 1 AND 128),
  ingested_at timestamptz NOT NULL DEFAULT now(),
  CHECK (source_uri IS NULL OR length(source_uri) BETWEEN 1 AND 2048),
  CHECK (source_license IS NULL OR length(source_license) BETWEEN 1 AND 256),
  CHECK (evidence_class <> 'observed' OR (source_uri IS NOT NULL AND source_sha256 IS NOT NULL)),
  CHECK ((source_sha256 IS NULL AND source_hash_verification = 'not-applicable') OR (source_sha256 IS NOT NULL AND source_hash_verification = 'operator-declared-not-fetched')),
  CHECK (visibility <> 'public' OR (source_uri LIKE 'https://%' AND source_license IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS environmental_cell_journal_cell_time_idx
  ON tsm.environmental_cell_journal (cell_id, recorded_at DESC, record_id DESC);
CREATE INDEX IF NOT EXISTS environmental_cell_journal_public_time_idx
  ON tsm.environmental_cell_journal (recorded_at DESC, record_id DESC)
  WHERE visibility = 'public';

CREATE OR REPLACE FUNCTION tsm.prevent_environmental_cell_journal_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'ENVIRONMENTAL_CELL_JOURNAL_APPEND_ONLY'
    USING ERRCODE = '55000';
END;
$$;

DROP TRIGGER IF EXISTS environmental_cell_journal_no_update_delete
  ON tsm.environmental_cell_journal;
CREATE TRIGGER environmental_cell_journal_no_update_delete
  BEFORE UPDATE OR DELETE ON tsm.environmental_cell_journal
  FOR EACH ROW EXECUTE FUNCTION tsm.prevent_environmental_cell_journal_mutation();

DROP TRIGGER IF EXISTS environmental_cell_journal_no_truncate
  ON tsm.environmental_cell_journal;
CREATE TRIGGER environmental_cell_journal_no_truncate
  BEFORE TRUNCATE ON tsm.environmental_cell_journal
  FOR EACH STATEMENT EXECUTE FUNCTION tsm.prevent_environmental_cell_journal_mutation();

REVOKE ALL ON TABLE tsm.environmental_cell_journal FROM PUBLIC;
REVOKE ALL ON FUNCTION tsm.prevent_environmental_cell_journal_mutation() FROM PUBLIC;

INSERT INTO tsm.schema_migrations(version)
VALUES ('20261128_environmental_cell_journal')
ON CONFLICT DO NOTHING;

COMMIT;
