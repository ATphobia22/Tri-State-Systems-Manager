-- Least-privilege access boundary for the shared H3 environmental journal.
-- Anonymous reads are mediated by a public-only view. Writes are mediated by
-- a SECURITY DEFINER function; application roles never receive base-table DML.
BEGIN;

DO $roles$
DECLARE
  role_name text;
  role_state record;
BEGIN
  FOREACH role_name IN ARRAY ARRAY[
    'tsm_environmental_journal_reader',
    'tsm_environmental_journal_writer'
  ] LOOP
    IF NOT EXISTS (
      SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = role_name
    ) THEN
      EXECUTE pg_catalog.format(
        'CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION INHERIT NOBYPASSRLS',
        role_name
      );
    END IF;

    SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
           rolreplication, rolbypassrls
      INTO role_state
      FROM pg_catalog.pg_roles
      WHERE rolname = role_name;

    IF role_state.rolcanlogin
       OR role_state.rolsuper
       OR role_state.rolcreatedb
       OR role_state.rolcreaterole
       OR role_state.rolreplication
       OR role_state.rolbypassrls THEN
      RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_GROUP_ROLE_HAS_ELEVATED_ATTRIBUTES: %', role_name;
    END IF;
  END LOOP;
END
$roles$;

GRANT USAGE ON SCHEMA tsm
  TO tsm_environmental_journal_reader, tsm_environmental_journal_writer;

REVOKE ALL PRIVILEGES ON TABLE tsm.environmental_cell_journal
  FROM PUBLIC, tsm_environmental_journal_reader, tsm_environmental_journal_writer;

CREATE OR REPLACE VIEW tsm.environmental_cell_journal_public
WITH (security_barrier = true)
AS
SELECT
  record_id,
  cell_id,
  recorded_at,
  kind,
  evidence_class,
  source_uri,
  source_sha256,
  source_hash_verification,
  source_license,
  values_json,
  payload_sha256,
  ingested_at
FROM tsm.environmental_cell_journal
WHERE visibility = 'public';

REVOKE ALL PRIVILEGES ON TABLE tsm.environmental_cell_journal_public
  FROM PUBLIC, tsm_environmental_journal_reader, tsm_environmental_journal_writer;
GRANT SELECT ON TABLE tsm.environmental_cell_journal_public
  TO tsm_environmental_journal_reader;

CREATE OR REPLACE FUNCTION tsm.append_environmental_cell_journal(
  p_record_id text,
  p_cell_id text,
  p_recorded_at timestamptz,
  p_kind text,
  p_evidence_class text,
  p_source_uri text,
  p_source_sha256 text,
  p_source_hash_verification text,
  p_source_license text,
  p_visibility text,
  p_values_json jsonb,
  p_payload_sha256 text,
  p_recorded_by text
)
RETURNS TABLE (record_id text, ingested_at timestamptz)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, tsm
AS $function$
DECLARE
  item record;
  normalized_key text;
BEGIN
  IF p_values_json IS NULL OR pg_catalog.jsonb_typeof(p_values_json) <> 'object' THEN
    RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_VALUES_MUST_BE_OBJECT';
  END IF;

  FOR item IN
    SELECT key, value FROM pg_catalog.jsonb_each(p_values_json)
  LOOP
    IF pg_catalog.char_length(item.key) NOT BETWEEN 1 AND 128
       OR pg_catalog.jsonb_typeof(item.value) NOT IN ('null', 'string', 'number', 'boolean')
       OR (
         pg_catalog.jsonb_typeof(item.value) = 'string'
         AND pg_catalog.char_length(item.value #>> '{}') > 4096
       ) THEN
      RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_VALUE_INVALID';
    END IF;

    IF p_visibility = 'public' THEN
      normalized_key := pg_catalog.regexp_replace(
        pg_catalog.lower(item.key), '[^a-z0-9]+', '', 'g'
      );
      IF normalized_key ~
        '(address|comment|contact|device|email|geolocation|gps|ipaddress|latitude|longitude|name|note|person|phone|postal|reporter|session|street|token|user|zipcode)' THEN
        RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_PUBLIC_PRIVATE_FIELD';
      END IF;
    END IF;
  END LOOP;

  RETURN QUERY
  INSERT INTO tsm.environmental_cell_journal AS journal (
    record_id, cell_id, recorded_at, kind, evidence_class,
    source_uri, source_sha256, source_hash_verification, source_license, visibility,
    values_json, payload_sha256, recorded_by
  )
  VALUES (
    p_record_id, p_cell_id, p_recorded_at, p_kind, p_evidence_class,
    p_source_uri, p_source_sha256, p_source_hash_verification, p_source_license, p_visibility,
    p_values_json, p_payload_sha256, p_recorded_by
  )
  ON CONFLICT (record_id) DO NOTHING
  RETURNING journal.record_id, journal.ingested_at;
END
$function$;

-- The SECURITY DEFINER owner is the only application-independent principal
-- granted the base-table rights needed by INSERT ... RETURNING.
DO $function_owner$
DECLARE
  function_owner name;
BEGIN
  SELECT r.rolname
    INTO function_owner
    FROM pg_catalog.pg_proc AS p
    JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
    JOIN pg_catalog.pg_roles AS r ON r.oid = p.proowner
    WHERE n.nspname = 'tsm'
      AND p.proname = 'append_environmental_cell_journal';

  IF function_owner IS NULL
     OR function_owner IN ('tsm_environmental_journal_reader', 'tsm_environmental_journal_writer') THEN
    RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_FUNCTION_OWNER_INVALID';
  END IF;

  EXECUTE pg_catalog.format('GRANT USAGE ON SCHEMA tsm TO %I', function_owner);
  EXECUTE pg_catalog.format(
    'GRANT INSERT ON TABLE tsm.environmental_cell_journal TO %I',
    function_owner
  );
  EXECUTE pg_catalog.format(
    'GRANT SELECT (record_id, ingested_at) ON TABLE tsm.environmental_cell_journal TO %I',
    function_owner
  );
END
$function_owner$;

REVOKE ALL PRIVILEGES ON FUNCTION tsm.append_environmental_cell_journal(
  text, text, timestamptz, text, text, text, text, text, text, text, jsonb, text, text
) FROM PUBLIC, tsm_environmental_journal_reader, tsm_environmental_journal_writer;
GRANT EXECUTE ON FUNCTION tsm.append_environmental_cell_journal(
  text, text, timestamptz, text, text, text, text, text, text, text, jsonb, text, text
) TO tsm_environmental_journal_writer;

INSERT INTO tsm.schema_migrations(version)
VALUES ('20261129_environmental_journal_role_boundary')
ON CONFLICT DO NOTHING;

COMMIT;
