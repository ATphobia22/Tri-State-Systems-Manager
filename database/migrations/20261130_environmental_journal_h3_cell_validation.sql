-- Enforce semantic H3 cell-index validity at the database capability boundary.
-- The HTTP API is not the only caller: the SECURITY DEFINER append function
-- is directly executable by the dedicated writer role.
BEGIN;

CREATE OR REPLACE FUNCTION tsm.is_valid_h3_cell_id(p_cell_id text)
RETURNS boolean
LANGUAGE plpgsql
IMMUTABLE
STRICT
PARALLEL SAFE
SET search_path = pg_catalog, tsm
AS $function$
DECLARE
  v_index numeric := 0;
  v_bytes bytea;
  v_mode integer;
  v_reserved integer;
  v_resolution integer;
  v_base_cell integer;
  v_digit integer;
  v_shift integer;
  v_first_nonzero_digit integer := 0;
  v_is_pentagon boolean;
  i integer;
BEGIN
  IF p_cell_id !~ '^[0-9a-f]{15}$' THEN
    RETURN false;
  END IF;

  -- A canonical 15-character H3 index is the low 60 bits of the
  -- 64-bit index; its omitted high nibble is therefore zero.
  v_bytes := pg_catalog.decode('0' || p_cell_id, 'hex');
  FOR i IN 0..7 LOOP
    v_index := (v_index * 256) + pg_catalog.get_byte(v_bytes, i);
  END LOOP;

  v_mode := mod(pg_catalog.floor(v_index / pg_catalog.power(2::numeric, 59)), 16)::integer;
  v_reserved := mod(pg_catalog.floor(v_index / pg_catalog.power(2::numeric, 56)), 8)::integer;
  v_resolution := mod(pg_catalog.floor(v_index / pg_catalog.power(2::numeric, 52)), 16)::integer;
  v_base_cell := mod(pg_catalog.floor(v_index / pg_catalog.power(2::numeric, 45)), 128)::integer;

  RAISE NOTICE 'H3_HEADER index=% bytes=% mode=% reserved=% resolution=% base=%', v_index, pg_catalog.octet_length(v_bytes), v_mode, v_reserved, v_resolution, v_base_cell;
  IF v_mode <> 1 OR v_reserved <> 0 OR v_base_cell > 121 THEN
    RAISE NOTICE 'H3_REJECT_HEADER';
    RETURN false;
  END IF;

  v_is_pentagon := v_base_cell = ANY (ARRAY[4,14,24,38,49,58,63,72,83,97,107,117]);

  FOR i IN 1..15 LOOP
    v_shift := 3 * (15 - i);
    v_digit := mod(
      pg_catalog.floor(v_index / pg_catalog.power(2::numeric, v_shift)),
      8
    )::integer;

    IF i <= v_resolution THEN
      IF v_digit > 6 THEN
        RAISE NOTICE 'H3_REJECT_ACTIVE_DIGIT index=% shift=% digit=% resolution=%', i, v_shift, v_digit, v_resolution;
        RETURN false;
      END IF;
      IF v_is_pentagon AND v_first_nonzero_digit = 0 AND v_digit <> 0 THEN
        v_first_nonzero_digit := v_digit;
      END IF;
    ELSIF v_digit <> 7 THEN
      RAISE NOTICE 'H3_REJECT_UNUSED_DIGIT index=% shift=% digit=% resolution=%', i, v_shift, v_digit, v_resolution;
      RETURN false;
    END IF;
  END LOOP;

  RAISE NOTICE 'H3_DEBUG mode=% reserved=% resolution=% base=% pentagon=% first_nonzero=%',
    v_mode, v_reserved, v_resolution, v_base_cell, v_is_pentagon, v_first_nonzero_digit;

  IF v_is_pentagon AND v_first_nonzero_digit = 1 THEN
    RETURN false;
  END IF;

  RETURN true;
END
$function$;

DO $constraint$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM tsm.environmental_cell_journal
    WHERE NOT tsm.is_valid_h3_cell_id(cell_id)
  ) THEN
    RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_EXISTING_H3_CELL_INVALID';
  END IF;

  IF NOT EXISTS (
    SELECT 1
    FROM pg_catalog.pg_constraint
    WHERE conrelid = 'tsm.environmental_cell_journal'::regclass
      AND conname = 'environmental_cell_journal_cell_id_h3_valid'
  ) THEN
    ALTER TABLE tsm.environmental_cell_journal
      ADD CONSTRAINT environmental_cell_journal_cell_id_h3_valid
      CHECK (tsm.is_valid_h3_cell_id(cell_id));
  END IF;
END
$constraint$;

GRANT EXECUTE ON FUNCTION tsm.is_valid_h3_cell_id(text)
  TO tsm_environmental_journal_append_owner;
REVOKE ALL ON FUNCTION tsm.is_valid_h3_cell_id(text) FROM PUBLIC;

INSERT INTO tsm.schema_migrations(version)
VALUES ('20261130_environmental_journal_h3_cell_validation')
ON CONFLICT DO NOTHING;

COMMIT;
