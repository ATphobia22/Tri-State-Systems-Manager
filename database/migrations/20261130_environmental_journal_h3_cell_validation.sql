-- Enforce semantic H3 cell-index validity at the database capability boundary.
-- The SQL predicate is intentionally independent of the HTTP h3-py validator.
-- The HTTP API is not the only caller: the SECURITY DEFINER append function
-- is directly executable by the dedicated writer role.
BEGIN;

CREATE OR REPLACE FUNCTION tsm.is_valid_h3_cell_id(p_cell_id text)
RETURNS boolean
LANGUAGE sql
IMMUTABLE
STRICT
PARALLEL SAFE
SET search_path = pg_catalog, tsm
AS $function$
  WITH decoded AS (
    SELECT CASE
      WHEN p_cell_id ~ '^[0-9a-f]{15}$'
      THEN pg_catalog.decode('0' || p_cell_id, 'hex')
      ELSE NULL
    END AS bytes
  ),
  numeric_index AS (
    SELECT CASE WHEN bytes IS NULL THEN NULL ELSE (
      SELECT sum(pg_catalog.get_byte(bytes, i)::numeric *
                 pg_catalog.power(256::numeric, (7 - i)::numeric))
      FROM pg_catalog.generate_series(0, 7) AS i
    ) END AS n
    FROM decoded
  ),
  header AS (
    SELECT
      n,
      pg_catalog.mod(pg_catalog.floor(n / pg_catalog.power(2::numeric, 59::numeric)), 16)::integer AS mode,
      pg_catalog.mod(pg_catalog.floor(n / pg_catalog.power(2::numeric, 56::numeric)), 8)::integer AS reserved,
      pg_catalog.mod(pg_catalog.floor(n / pg_catalog.power(2::numeric, 52::numeric)), 16)::integer AS resolution,
      pg_catalog.mod(pg_catalog.floor(n / pg_catalog.power(2::numeric, 45::numeric)), 128)::integer AS base_cell
    FROM numeric_index
  ),
  digits AS (
    SELECT
      h.*,
      i,
      pg_catalog.mod(
        pg_catalog.floor(h.n / pg_catalog.power(2::numeric, (3 * (15 - i))::numeric)),
        8
      )::integer AS digit
    FROM header AS h
    CROSS JOIN pg_catalog.generate_series(1, 15) AS i
    WHERE h.n IS NOT NULL
  ),
  validity AS (
    SELECT
      h.n,
      h.mode,
      h.reserved,
      h.resolution,
      h.base_cell,
      pg_catalog.bool_and(
        CASE WHEN d.i <= h.resolution THEN d.digit <= 6 ELSE d.digit = 7 END
      ) AS digits_valid,
      COALESCE((
        SELECT first_digit.digit
        FROM digits AS first_digit
        WHERE first_digit.i <= h.resolution AND first_digit.digit <> 0
        ORDER BY first_digit.i
        LIMIT 1
      ), 0) AS first_nonzero_digit
    FROM header AS h
    JOIN digits AS d ON d.n = h.n
    GROUP BY h.n, h.mode, h.reserved, h.resolution, h.base_cell
  )
  SELECT CASE
    WHEN p_cell_id !~ '^[0-9a-f]{15}$' THEN false
    ELSE EXISTS (
      SELECT 1
      FROM validity AS v
      WHERE v.mode = 1
        AND v.reserved = 0
        AND v.resolution BETWEEN 0 AND 15
        AND v.base_cell BETWEEN 0 AND 121
        AND v.digits_valid
        AND NOT (
          v.base_cell = ANY (ARRAY[4,14,24,38,49,58,63,72,83,97,107,117])
          AND v.first_nonzero_digit = 1
        )
    )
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
