BEGIN;

ALTER TABLE twin.dataset_manifest
  ADD COLUMN IF NOT EXISTS source_epsg integer,
  ADD COLUMN IF NOT EXISTS horizontal_crs_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS vertical_datum_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS vertical_reference_evidence_sha256 char(64),
  ADD COLUMN IF NOT EXISTS vertical_transform_operation text,
  ADD COLUMN IF NOT EXISTS vertical_grid_sha256 char(64),
  ADD COLUMN IF NOT EXISTS certification_status text NOT NULL DEFAULT 'UNVERIFIED';

ALTER TABLE twin.dataset_manifest
  ALTER COLUMN epsg DROP NOT NULL,
  ALTER COLUMN vertical_datum SET DEFAULT 'UNKNOWN',
  ALTER COLUMN geoid_model SET DEFAULT 'UNKNOWN';

UPDATE twin.dataset_manifest SET geoid_model = 'UNKNOWN' WHERE geoid_model IS NULL;

ALTER TABLE twin.dataset_manifest
  ALTER COLUMN geoid_model SET NOT NULL;

ALTER TABLE twin.dataset_manifest
  DROP CONSTRAINT IF EXISTS dataset_manifest_epsg_check,
  DROP CONSTRAINT IF EXISTS dataset_manifest_vertical_datum_check,
  DROP CONSTRAINT IF EXISTS dataset_manifest_geoid_model_check,
  DROP CONSTRAINT IF EXISTS dataset_vertical_evidence_hash,
  DROP CONSTRAINT IF EXISTS dataset_vertical_grid_hash,
  DROP CONSTRAINT IF EXISTS dataset_pe_signoff_gate,
  DROP CONSTRAINT IF EXISTS dataset_certification_gate;

ALTER TABLE twin.dataset_manifest
  ADD CONSTRAINT dataset_manifest_epsg_check
    CHECK (epsg IS NULL OR epsg = 26916),
  ADD CONSTRAINT dataset_manifest_vertical_datum_check
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  ADD CONSTRAINT dataset_manifest_geoid_model_check
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  ADD CONSTRAINT dataset_vertical_evidence_hash
    CHECK (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}
  ADD CONSTRAINT dataset_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND vertical_grid_sha256 IS NOT NULL
        AND vertical_transform_operation IN ('NOAA_VDATUM_GEOID18','NGS_INTG_GEOID18','NATIVE_GEOID18_VERIFIED')
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT dataset_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

DROP VIEW IF EXISTS twin.v_freeboard_deficit;
DROP VIEW IF EXISTS twin.v_county_structure_counts;
DROP INDEX IF EXISTS idx_structure_freeboard_neg;

ALTER TABLE twin.structure
  ADD COLUMN IF NOT EXISTS horizontal_crs_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS vertical_datum text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_datum_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS geoid_model text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_reference_evidence_sha256 char(64),
  ADD COLUMN IF NOT EXISTS vertical_transform_operation text,
  ADD COLUMN IF NOT EXISTS vertical_grid_sha256 char(64),
  ADD COLUMN IF NOT EXISTS certification_status text NOT NULL DEFAULT 'UNVERIFIED',
  ADD COLUMN IF NOT EXISTS pe_signed boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS pe_signer text,
  ADD COLUMN IF NOT EXISTS pe_signed_at timestamptz;

ALTER TABLE twin.structure
  ALTER COLUMN vertical_datum SET DEFAULT 'UNKNOWN',
  ALTER COLUMN geoid_model SET DEFAULT 'UNKNOWN';

ALTER TABLE twin.structure
  DROP COLUMN IF EXISTS freeboard_m;

ALTER TABLE twin.structure
  ADD COLUMN freeboard_m double precision GENERATED ALWAYS AS (
    CASE
      WHEN lag_m IS NOT NULL
       AND bfe_m IS NOT NULL
       AND vertical_datum = 'NAVD88'
       AND geoid_model = 'GEOID18'
       AND vertical_datum_verified
      THEN lag_m - bfe_m
    END
  ) STORED;

ALTER TABLE twin.structure
  DROP CONSTRAINT IF EXISTS structure_vertical_datum_check,
  DROP CONSTRAINT IF EXISTS structure_geoid_model_check,
  DROP CONSTRAINT IF EXISTS structure_vertical_evidence_hash,
  DROP CONSTRAINT IF EXISTS structure_vertical_grid_hash,
  DROP CONSTRAINT IF EXISTS structure_pe_signoff_gate,
  DROP CONSTRAINT IF EXISTS structure_certification_gate;

ALTER TABLE twin.structure
  ADD CONSTRAINT structure_vertical_datum_check
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  ADD CONSTRAINT structure_geoid_model_check
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  ADD CONSTRAINT structure_vertical_evidence_hash
    CHECK (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}
  ADD CONSTRAINT structure_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND vertical_grid_sha256 IS NOT NULL
        AND vertical_transform_operation IN ('NOAA_VDATUM_GEOID18','NGS_INTG_GEOID18','NATIVE_GEOID18_VERIFIED')
        AND provenance_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT structure_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

CREATE INDEX IF NOT EXISTS idx_structure_freeboard_neg
  ON twin.structure (freeboard_m)
  WHERE freeboard_m IS NOT NULL AND freeboard_m < 0;

ALTER TABLE twin.provenance_event
  ADD COLUMN IF NOT EXISTS ledger_sequence bigint GENERATED ALWAYS AS IDENTITY,
  ADD COLUMN IF NOT EXISTS event_sha256 char(64),
  ADD COLUMN IF NOT EXISTS merkle_root_sha256 char(64);

ALTER TABLE twin.provenance_event
  DROP CONSTRAINT IF EXISTS provenance_event_event_sha256_check,
  DROP CONSTRAINT IF EXISTS provenance_event_merkle_root_sha256_check;

ALTER TABLE twin.provenance_event
  ADD CONSTRAINT provenance_event_event_sha256_check
    CHECK (event_sha256 IS NULL OR event_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT provenance_event_merkle_root_sha256_check
    CHECK (merkle_root_sha256 IS NULL OR merkle_root_sha256 ~ '^[0-9a-f]{64}$');

CREATE UNIQUE INDEX IF NOT EXISTS idx_provenance_event_hash_unique
  ON twin.provenance_event (event_sha256)
  WHERE event_sha256 IS NOT NULL;

CREATE OR REPLACE FUNCTION twin.enforce_provenance_append_only()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'PROVENANCE_LEDGER_APPEND_ONLY: % is not permitted', TG_OP;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_no_mutation ON twin.provenance_event;
CREATE TRIGGER provenance_event_no_mutation
BEFORE UPDATE OR DELETE ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_append_only();

CREATE OR REPLACE FUNCTION twin.enforce_provenance_parent_chain()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  latest_event_sha256 char(64);
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(20261130, 1);

  IF NEW.event_sha256 IS NULL OR NEW.merkle_root_sha256 IS NULL THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_EVENT_AND_MERKLE_HASHES_REQUIRED';
  END IF;

  IF EXISTS (
    SELECT 1
      FROM twin.provenance_event
     WHERE event_sha256 IS NULL OR merkle_root_sha256 IS NULL
  ) THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_LEGACY_EVENTS_REQUIRE_RECONCILIATION';
  END IF;

  SELECT event_sha256
    INTO latest_event_sha256
    FROM twin.provenance_event
   ORDER BY ledger_sequence DESC
   LIMIT 1;

  IF latest_event_sha256 IS NULL THEN
    IF NEW.parent_sha256 IS NOT NULL THEN
      RAISE EXCEPTION 'PROVENANCE_LEDGER_ROOT_EVENT_MUST_NOT_HAVE_PARENT';
    END IF;
  ELSIF NEW.parent_sha256 IS DISTINCT FROM latest_event_sha256 THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_PARENT_MISMATCH';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_parent_chain ON twin.provenance_event;
CREATE TRIGGER provenance_event_parent_chain
BEFORE INSERT ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_parent_chain();

CREATE OR REPLACE VIEW twin.v_freeboard_deficit AS
SELECT id, fips, external_id, lag_m, bfe_m, freeboard_m,
       CASE WHEN freeboard_m IS NULL THEN 'UNKNOWN'
            WHEN freeboard_m < 0 THEN 'BELOW_BFE'
            WHEN freeboard_m < 0.3048 THEN 'LOW_FREEBOARD'
            ELSE 'OK' END AS freeboard_class,
       height_source, lod, scenario_id, certification_status
FROM twin.structure;

CREATE OR REPLACE VIEW twin.v_county_structure_counts AS
SELECT c.fips, c.name, c.state, count(s.id) AS structure_count,
       count(s.id) FILTER (WHERE s.freeboard_m < 0) AS below_bfe_count,
       count(s.id) FILTER (WHERE s.certification_status = 'CERTIFIED') AS certified_structure_count
FROM twin.county c
LEFT JOIN twin.structure s ON s.fips = c.fips
GROUP BY c.fips, c.name, c.state;

COMMIT;
),
  ADD CONSTRAINT dataset_vertical_grid_hash
    CHECK (vertical_grid_sha256 IS NULL OR vertical_grid_sha256 ~ '^[0-9a-f]{64}
  ADD CONSTRAINT dataset_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT dataset_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

DROP VIEW IF EXISTS twin.v_freeboard_deficit;
DROP VIEW IF EXISTS twin.v_county_structure_counts;
DROP INDEX IF EXISTS idx_structure_freeboard_neg;

ALTER TABLE twin.structure
  ADD COLUMN IF NOT EXISTS horizontal_crs_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS vertical_datum text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_datum_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS geoid_model text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_reference_evidence_sha256 char(64),
  ADD COLUMN IF NOT EXISTS certification_status text NOT NULL DEFAULT 'UNVERIFIED',
  ADD COLUMN IF NOT EXISTS pe_signed boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS pe_signer text,
  ADD COLUMN IF NOT EXISTS pe_signed_at timestamptz;

ALTER TABLE twin.structure
  ALTER COLUMN vertical_datum SET DEFAULT 'UNKNOWN',
  ALTER COLUMN geoid_model SET DEFAULT 'UNKNOWN';

ALTER TABLE twin.structure
  DROP COLUMN IF EXISTS freeboard_m;

ALTER TABLE twin.structure
  ADD COLUMN freeboard_m double precision GENERATED ALWAYS AS (
    CASE
      WHEN lag_m IS NOT NULL
       AND bfe_m IS NOT NULL
       AND vertical_datum = 'NAVD88'
       AND geoid_model = 'GEOID18'
       AND vertical_datum_verified
      THEN lag_m - bfe_m
    END
  ) STORED;

ALTER TABLE twin.structure
  DROP CONSTRAINT IF EXISTS structure_vertical_datum_check,
  DROP CONSTRAINT IF EXISTS structure_geoid_model_check,
  DROP CONSTRAINT IF EXISTS structure_vertical_evidence_hash,
  DROP CONSTRAINT IF EXISTS structure_pe_signoff_gate,
  DROP CONSTRAINT IF EXISTS structure_certification_gate;

ALTER TABLE twin.structure
  ADD CONSTRAINT structure_vertical_datum_check
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  ADD CONSTRAINT structure_geoid_model_check
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  ADD CONSTRAINT structure_vertical_evidence_hash
    CHECK (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT structure_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT structure_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

CREATE INDEX IF NOT EXISTS idx_structure_freeboard_neg
  ON twin.structure (freeboard_m)
  WHERE freeboard_m IS NOT NULL AND freeboard_m < 0;

ALTER TABLE twin.provenance_event
  ADD COLUMN IF NOT EXISTS ledger_sequence bigint GENERATED ALWAYS AS IDENTITY,
  ADD COLUMN IF NOT EXISTS event_sha256 char(64),
  ADD COLUMN IF NOT EXISTS merkle_root_sha256 char(64);

ALTER TABLE twin.provenance_event
  DROP CONSTRAINT IF EXISTS provenance_event_event_sha256_check,
  DROP CONSTRAINT IF EXISTS provenance_event_merkle_root_sha256_check;

ALTER TABLE twin.provenance_event
  ADD CONSTRAINT provenance_event_event_sha256_check
    CHECK (event_sha256 IS NULL OR event_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT provenance_event_merkle_root_sha256_check
    CHECK (merkle_root_sha256 IS NULL OR merkle_root_sha256 ~ '^[0-9a-f]{64}$');

CREATE UNIQUE INDEX IF NOT EXISTS idx_provenance_event_hash_unique
  ON twin.provenance_event (event_sha256)
  WHERE event_sha256 IS NOT NULL;

CREATE OR REPLACE FUNCTION twin.enforce_provenance_append_only()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'PROVENANCE_LEDGER_APPEND_ONLY: % is not permitted', TG_OP;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_no_mutation ON twin.provenance_event;
CREATE TRIGGER provenance_event_no_mutation
BEFORE UPDATE OR DELETE ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_append_only();

CREATE OR REPLACE FUNCTION twin.enforce_provenance_parent_chain()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  latest_event_sha256 char(64);
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(20261130, 1);

  IF NEW.event_sha256 IS NULL OR NEW.merkle_root_sha256 IS NULL THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_EVENT_AND_MERKLE_HASHES_REQUIRED';
  END IF;

  IF EXISTS (
    SELECT 1
      FROM twin.provenance_event
     WHERE event_sha256 IS NULL OR merkle_root_sha256 IS NULL
  ) THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_LEGACY_EVENTS_REQUIRE_RECONCILIATION';
  END IF;

  SELECT event_sha256
    INTO latest_event_sha256
    FROM twin.provenance_event
   ORDER BY ledger_sequence DESC
   LIMIT 1;

  IF latest_event_sha256 IS NULL THEN
    IF NEW.parent_sha256 IS NOT NULL THEN
      RAISE EXCEPTION 'PROVENANCE_LEDGER_ROOT_EVENT_MUST_NOT_HAVE_PARENT';
    END IF;
  ELSIF NEW.parent_sha256 IS DISTINCT FROM latest_event_sha256 THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_PARENT_MISMATCH';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_parent_chain ON twin.provenance_event;
CREATE TRIGGER provenance_event_parent_chain
BEFORE INSERT ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_parent_chain();

CREATE OR REPLACE VIEW twin.v_freeboard_deficit AS
SELECT id, fips, external_id, lag_m, bfe_m, freeboard_m,
       CASE WHEN freeboard_m IS NULL THEN 'UNKNOWN'
            WHEN freeboard_m < 0 THEN 'BELOW_BFE'
            WHEN freeboard_m < 0.3048 THEN 'LOW_FREEBOARD'
            ELSE 'OK' END AS freeboard_class,
       height_source, lod, scenario_id, certification_status
FROM twin.structure;

CREATE OR REPLACE VIEW twin.v_county_structure_counts AS
SELECT c.fips, c.name, c.state, count(s.id) AS structure_count,
       count(s.id) FILTER (WHERE s.freeboard_m < 0) AS below_bfe_count,
       count(s.id) FILTER (WHERE s.certification_status = 'CERTIFIED') AS certified_structure_count
FROM twin.county c
LEFT JOIN twin.structure s ON s.fips = c.fips
GROUP BY c.fips, c.name, c.state;

COMMIT;
),
  ADD CONSTRAINT dataset_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT dataset_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

DROP VIEW IF EXISTS twin.v_freeboard_deficit;
DROP VIEW IF EXISTS twin.v_county_structure_counts;
DROP INDEX IF EXISTS idx_structure_freeboard_neg;

ALTER TABLE twin.structure
  ADD COLUMN IF NOT EXISTS horizontal_crs_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS vertical_datum text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_datum_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS geoid_model text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_reference_evidence_sha256 char(64),
  ADD COLUMN IF NOT EXISTS certification_status text NOT NULL DEFAULT 'UNVERIFIED',
  ADD COLUMN IF NOT EXISTS pe_signed boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS pe_signer text,
  ADD COLUMN IF NOT EXISTS pe_signed_at timestamptz;

ALTER TABLE twin.structure
  ALTER COLUMN vertical_datum SET DEFAULT 'UNKNOWN',
  ALTER COLUMN geoid_model SET DEFAULT 'UNKNOWN';

ALTER TABLE twin.structure
  DROP COLUMN IF EXISTS freeboard_m;

ALTER TABLE twin.structure
  ADD COLUMN freeboard_m double precision GENERATED ALWAYS AS (
    CASE
      WHEN lag_m IS NOT NULL
       AND bfe_m IS NOT NULL
       AND vertical_datum = 'NAVD88'
       AND geoid_model = 'GEOID18'
       AND vertical_datum_verified
      THEN lag_m - bfe_m
    END
  ) STORED;

ALTER TABLE twin.structure
  DROP CONSTRAINT IF EXISTS structure_vertical_datum_check,
  DROP CONSTRAINT IF EXISTS structure_geoid_model_check,
  DROP CONSTRAINT IF EXISTS structure_vertical_evidence_hash,
  DROP CONSTRAINT IF EXISTS structure_pe_signoff_gate,
  DROP CONSTRAINT IF EXISTS structure_certification_gate;

ALTER TABLE twin.structure
  ADD CONSTRAINT structure_vertical_datum_check
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  ADD CONSTRAINT structure_geoid_model_check
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  ADD CONSTRAINT structure_vertical_evidence_hash
    CHECK (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT structure_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT structure_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

CREATE INDEX IF NOT EXISTS idx_structure_freeboard_neg
  ON twin.structure (freeboard_m)
  WHERE freeboard_m IS NOT NULL AND freeboard_m < 0;

ALTER TABLE twin.provenance_event
  ADD COLUMN IF NOT EXISTS ledger_sequence bigint GENERATED ALWAYS AS IDENTITY,
  ADD COLUMN IF NOT EXISTS event_sha256 char(64),
  ADD COLUMN IF NOT EXISTS merkle_root_sha256 char(64);

ALTER TABLE twin.provenance_event
  DROP CONSTRAINT IF EXISTS provenance_event_event_sha256_check,
  DROP CONSTRAINT IF EXISTS provenance_event_merkle_root_sha256_check;

ALTER TABLE twin.provenance_event
  ADD CONSTRAINT provenance_event_event_sha256_check
    CHECK (event_sha256 IS NULL OR event_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT provenance_event_merkle_root_sha256_check
    CHECK (merkle_root_sha256 IS NULL OR merkle_root_sha256 ~ '^[0-9a-f]{64}$');

CREATE UNIQUE INDEX IF NOT EXISTS idx_provenance_event_hash_unique
  ON twin.provenance_event (event_sha256)
  WHERE event_sha256 IS NOT NULL;

CREATE OR REPLACE FUNCTION twin.enforce_provenance_append_only()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'PROVENANCE_LEDGER_APPEND_ONLY: % is not permitted', TG_OP;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_no_mutation ON twin.provenance_event;
CREATE TRIGGER provenance_event_no_mutation
BEFORE UPDATE OR DELETE ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_append_only();

CREATE OR REPLACE FUNCTION twin.enforce_provenance_parent_chain()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  latest_event_sha256 char(64);
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(20261130, 1);

  IF NEW.event_sha256 IS NULL OR NEW.merkle_root_sha256 IS NULL THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_EVENT_AND_MERKLE_HASHES_REQUIRED';
  END IF;

  IF EXISTS (
    SELECT 1
      FROM twin.provenance_event
     WHERE event_sha256 IS NULL OR merkle_root_sha256 IS NULL
  ) THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_LEGACY_EVENTS_REQUIRE_RECONCILIATION';
  END IF;

  SELECT event_sha256
    INTO latest_event_sha256
    FROM twin.provenance_event
   ORDER BY ledger_sequence DESC
   LIMIT 1;

  IF latest_event_sha256 IS NULL THEN
    IF NEW.parent_sha256 IS NOT NULL THEN
      RAISE EXCEPTION 'PROVENANCE_LEDGER_ROOT_EVENT_MUST_NOT_HAVE_PARENT';
    END IF;
  ELSIF NEW.parent_sha256 IS DISTINCT FROM latest_event_sha256 THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_PARENT_MISMATCH';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_parent_chain ON twin.provenance_event;
CREATE TRIGGER provenance_event_parent_chain
BEFORE INSERT ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_parent_chain();

CREATE OR REPLACE VIEW twin.v_freeboard_deficit AS
SELECT id, fips, external_id, lag_m, bfe_m, freeboard_m,
       CASE WHEN freeboard_m IS NULL THEN 'UNKNOWN'
            WHEN freeboard_m < 0 THEN 'BELOW_BFE'
            WHEN freeboard_m < 0.3048 THEN 'LOW_FREEBOARD'
            ELSE 'OK' END AS freeboard_class,
       height_source, lod, scenario_id, certification_status
FROM twin.structure;

CREATE OR REPLACE VIEW twin.v_county_structure_counts AS
SELECT c.fips, c.name, c.state, count(s.id) AS structure_count,
       count(s.id) FILTER (WHERE s.freeboard_m < 0) AS below_bfe_count,
       count(s.id) FILTER (WHERE s.certification_status = 'CERTIFIED') AS certified_structure_count
FROM twin.county c
LEFT JOIN twin.structure s ON s.fips = c.fips
GROUP BY c.fips, c.name, c.state;

COMMIT;
),
  ADD CONSTRAINT structure_vertical_grid_hash
    CHECK (vertical_grid_sha256 IS NULL OR vertical_grid_sha256 ~ '^[0-9a-f]{64}
  ADD CONSTRAINT structure_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT structure_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

CREATE INDEX IF NOT EXISTS idx_structure_freeboard_neg
  ON twin.structure (freeboard_m)
  WHERE freeboard_m IS NOT NULL AND freeboard_m < 0;

ALTER TABLE twin.provenance_event
  ADD COLUMN IF NOT EXISTS ledger_sequence bigint GENERATED ALWAYS AS IDENTITY,
  ADD COLUMN IF NOT EXISTS event_sha256 char(64),
  ADD COLUMN IF NOT EXISTS merkle_root_sha256 char(64);

ALTER TABLE twin.provenance_event
  DROP CONSTRAINT IF EXISTS provenance_event_event_sha256_check,
  DROP CONSTRAINT IF EXISTS provenance_event_merkle_root_sha256_check;

ALTER TABLE twin.provenance_event
  ADD CONSTRAINT provenance_event_event_sha256_check
    CHECK (event_sha256 IS NULL OR event_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT provenance_event_merkle_root_sha256_check
    CHECK (merkle_root_sha256 IS NULL OR merkle_root_sha256 ~ '^[0-9a-f]{64}$');

CREATE UNIQUE INDEX IF NOT EXISTS idx_provenance_event_hash_unique
  ON twin.provenance_event (event_sha256)
  WHERE event_sha256 IS NOT NULL;

CREATE OR REPLACE FUNCTION twin.enforce_provenance_append_only()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'PROVENANCE_LEDGER_APPEND_ONLY: % is not permitted', TG_OP;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_no_mutation ON twin.provenance_event;
CREATE TRIGGER provenance_event_no_mutation
BEFORE UPDATE OR DELETE ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_append_only();

CREATE OR REPLACE FUNCTION twin.enforce_provenance_parent_chain()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  latest_event_sha256 char(64);
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(20261130, 1);

  IF NEW.event_sha256 IS NULL OR NEW.merkle_root_sha256 IS NULL THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_EVENT_AND_MERKLE_HASHES_REQUIRED';
  END IF;

  IF EXISTS (
    SELECT 1
      FROM twin.provenance_event
     WHERE event_sha256 IS NULL OR merkle_root_sha256 IS NULL
  ) THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_LEGACY_EVENTS_REQUIRE_RECONCILIATION';
  END IF;

  SELECT event_sha256
    INTO latest_event_sha256
    FROM twin.provenance_event
   ORDER BY ledger_sequence DESC
   LIMIT 1;

  IF latest_event_sha256 IS NULL THEN
    IF NEW.parent_sha256 IS NOT NULL THEN
      RAISE EXCEPTION 'PROVENANCE_LEDGER_ROOT_EVENT_MUST_NOT_HAVE_PARENT';
    END IF;
  ELSIF NEW.parent_sha256 IS DISTINCT FROM latest_event_sha256 THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_PARENT_MISMATCH';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_parent_chain ON twin.provenance_event;
CREATE TRIGGER provenance_event_parent_chain
BEFORE INSERT ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_parent_chain();

CREATE OR REPLACE VIEW twin.v_freeboard_deficit AS
SELECT id, fips, external_id, lag_m, bfe_m, freeboard_m,
       CASE WHEN freeboard_m IS NULL THEN 'UNKNOWN'
            WHEN freeboard_m < 0 THEN 'BELOW_BFE'
            WHEN freeboard_m < 0.3048 THEN 'LOW_FREEBOARD'
            ELSE 'OK' END AS freeboard_class,
       height_source, lod, scenario_id, certification_status
FROM twin.structure;

CREATE OR REPLACE VIEW twin.v_county_structure_counts AS
SELECT c.fips, c.name, c.state, count(s.id) AS structure_count,
       count(s.id) FILTER (WHERE s.freeboard_m < 0) AS below_bfe_count,
       count(s.id) FILTER (WHERE s.certification_status = 'CERTIFIED') AS certified_structure_count
FROM twin.county c
LEFT JOIN twin.structure s ON s.fips = c.fips
GROUP BY c.fips, c.name, c.state;

COMMIT;
),
  ADD CONSTRAINT dataset_vertical_grid_hash
    CHECK (vertical_grid_sha256 IS NULL OR vertical_grid_sha256 ~ '^[0-9a-f]{64}
  ADD CONSTRAINT dataset_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT dataset_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

DROP VIEW IF EXISTS twin.v_freeboard_deficit;
DROP VIEW IF EXISTS twin.v_county_structure_counts;
DROP INDEX IF EXISTS idx_structure_freeboard_neg;

ALTER TABLE twin.structure
  ADD COLUMN IF NOT EXISTS horizontal_crs_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS vertical_datum text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_datum_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS geoid_model text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_reference_evidence_sha256 char(64),
  ADD COLUMN IF NOT EXISTS certification_status text NOT NULL DEFAULT 'UNVERIFIED',
  ADD COLUMN IF NOT EXISTS pe_signed boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS pe_signer text,
  ADD COLUMN IF NOT EXISTS pe_signed_at timestamptz;

ALTER TABLE twin.structure
  ALTER COLUMN vertical_datum SET DEFAULT 'UNKNOWN',
  ALTER COLUMN geoid_model SET DEFAULT 'UNKNOWN';

ALTER TABLE twin.structure
  DROP COLUMN IF EXISTS freeboard_m;

ALTER TABLE twin.structure
  ADD COLUMN freeboard_m double precision GENERATED ALWAYS AS (
    CASE
      WHEN lag_m IS NOT NULL
       AND bfe_m IS NOT NULL
       AND vertical_datum = 'NAVD88'
       AND geoid_model = 'GEOID18'
       AND vertical_datum_verified
      THEN lag_m - bfe_m
    END
  ) STORED;

ALTER TABLE twin.structure
  DROP CONSTRAINT IF EXISTS structure_vertical_datum_check,
  DROP CONSTRAINT IF EXISTS structure_geoid_model_check,
  DROP CONSTRAINT IF EXISTS structure_vertical_evidence_hash,
  DROP CONSTRAINT IF EXISTS structure_pe_signoff_gate,
  DROP CONSTRAINT IF EXISTS structure_certification_gate;

ALTER TABLE twin.structure
  ADD CONSTRAINT structure_vertical_datum_check
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  ADD CONSTRAINT structure_geoid_model_check
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  ADD CONSTRAINT structure_vertical_evidence_hash
    CHECK (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT structure_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT structure_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

CREATE INDEX IF NOT EXISTS idx_structure_freeboard_neg
  ON twin.structure (freeboard_m)
  WHERE freeboard_m IS NOT NULL AND freeboard_m < 0;

ALTER TABLE twin.provenance_event
  ADD COLUMN IF NOT EXISTS ledger_sequence bigint GENERATED ALWAYS AS IDENTITY,
  ADD COLUMN IF NOT EXISTS event_sha256 char(64),
  ADD COLUMN IF NOT EXISTS merkle_root_sha256 char(64);

ALTER TABLE twin.provenance_event
  DROP CONSTRAINT IF EXISTS provenance_event_event_sha256_check,
  DROP CONSTRAINT IF EXISTS provenance_event_merkle_root_sha256_check;

ALTER TABLE twin.provenance_event
  ADD CONSTRAINT provenance_event_event_sha256_check
    CHECK (event_sha256 IS NULL OR event_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT provenance_event_merkle_root_sha256_check
    CHECK (merkle_root_sha256 IS NULL OR merkle_root_sha256 ~ '^[0-9a-f]{64}$');

CREATE UNIQUE INDEX IF NOT EXISTS idx_provenance_event_hash_unique
  ON twin.provenance_event (event_sha256)
  WHERE event_sha256 IS NOT NULL;

CREATE OR REPLACE FUNCTION twin.enforce_provenance_append_only()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'PROVENANCE_LEDGER_APPEND_ONLY: % is not permitted', TG_OP;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_no_mutation ON twin.provenance_event;
CREATE TRIGGER provenance_event_no_mutation
BEFORE UPDATE OR DELETE ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_append_only();

CREATE OR REPLACE FUNCTION twin.enforce_provenance_parent_chain()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  latest_event_sha256 char(64);
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(20261130, 1);

  IF NEW.event_sha256 IS NULL OR NEW.merkle_root_sha256 IS NULL THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_EVENT_AND_MERKLE_HASHES_REQUIRED';
  END IF;

  IF EXISTS (
    SELECT 1
      FROM twin.provenance_event
     WHERE event_sha256 IS NULL OR merkle_root_sha256 IS NULL
  ) THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_LEGACY_EVENTS_REQUIRE_RECONCILIATION';
  END IF;

  SELECT event_sha256
    INTO latest_event_sha256
    FROM twin.provenance_event
   ORDER BY ledger_sequence DESC
   LIMIT 1;

  IF latest_event_sha256 IS NULL THEN
    IF NEW.parent_sha256 IS NOT NULL THEN
      RAISE EXCEPTION 'PROVENANCE_LEDGER_ROOT_EVENT_MUST_NOT_HAVE_PARENT';
    END IF;
  ELSIF NEW.parent_sha256 IS DISTINCT FROM latest_event_sha256 THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_PARENT_MISMATCH';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_parent_chain ON twin.provenance_event;
CREATE TRIGGER provenance_event_parent_chain
BEFORE INSERT ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_parent_chain();

CREATE OR REPLACE VIEW twin.v_freeboard_deficit AS
SELECT id, fips, external_id, lag_m, bfe_m, freeboard_m,
       CASE WHEN freeboard_m IS NULL THEN 'UNKNOWN'
            WHEN freeboard_m < 0 THEN 'BELOW_BFE'
            WHEN freeboard_m < 0.3048 THEN 'LOW_FREEBOARD'
            ELSE 'OK' END AS freeboard_class,
       height_source, lod, scenario_id, certification_status
FROM twin.structure;

CREATE OR REPLACE VIEW twin.v_county_structure_counts AS
SELECT c.fips, c.name, c.state, count(s.id) AS structure_count,
       count(s.id) FILTER (WHERE s.freeboard_m < 0) AS below_bfe_count,
       count(s.id) FILTER (WHERE s.certification_status = 'CERTIFIED') AS certified_structure_count
FROM twin.county c
LEFT JOIN twin.structure s ON s.fips = c.fips
GROUP BY c.fips, c.name, c.state;

COMMIT;
),
  ADD CONSTRAINT dataset_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT dataset_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

DROP VIEW IF EXISTS twin.v_freeboard_deficit;
DROP VIEW IF EXISTS twin.v_county_structure_counts;
DROP INDEX IF EXISTS idx_structure_freeboard_neg;

ALTER TABLE twin.structure
  ADD COLUMN IF NOT EXISTS horizontal_crs_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS vertical_datum text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_datum_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS geoid_model text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_reference_evidence_sha256 char(64),
  ADD COLUMN IF NOT EXISTS certification_status text NOT NULL DEFAULT 'UNVERIFIED',
  ADD COLUMN IF NOT EXISTS pe_signed boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS pe_signer text,
  ADD COLUMN IF NOT EXISTS pe_signed_at timestamptz;

ALTER TABLE twin.structure
  ALTER COLUMN vertical_datum SET DEFAULT 'UNKNOWN',
  ALTER COLUMN geoid_model SET DEFAULT 'UNKNOWN';

ALTER TABLE twin.structure
  DROP COLUMN IF EXISTS freeboard_m;

ALTER TABLE twin.structure
  ADD COLUMN freeboard_m double precision GENERATED ALWAYS AS (
    CASE
      WHEN lag_m IS NOT NULL
       AND bfe_m IS NOT NULL
       AND vertical_datum = 'NAVD88'
       AND geoid_model = 'GEOID18'
       AND vertical_datum_verified
      THEN lag_m - bfe_m
    END
  ) STORED;

ALTER TABLE twin.structure
  DROP CONSTRAINT IF EXISTS structure_vertical_datum_check,
  DROP CONSTRAINT IF EXISTS structure_geoid_model_check,
  DROP CONSTRAINT IF EXISTS structure_vertical_evidence_hash,
  DROP CONSTRAINT IF EXISTS structure_pe_signoff_gate,
  DROP CONSTRAINT IF EXISTS structure_certification_gate;

ALTER TABLE twin.structure
  ADD CONSTRAINT structure_vertical_datum_check
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  ADD CONSTRAINT structure_geoid_model_check
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  ADD CONSTRAINT structure_vertical_evidence_hash
    CHECK (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT structure_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT structure_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

CREATE INDEX IF NOT EXISTS idx_structure_freeboard_neg
  ON twin.structure (freeboard_m)
  WHERE freeboard_m IS NOT NULL AND freeboard_m < 0;

ALTER TABLE twin.provenance_event
  ADD COLUMN IF NOT EXISTS ledger_sequence bigint GENERATED ALWAYS AS IDENTITY,
  ADD COLUMN IF NOT EXISTS event_sha256 char(64),
  ADD COLUMN IF NOT EXISTS merkle_root_sha256 char(64);

ALTER TABLE twin.provenance_event
  DROP CONSTRAINT IF EXISTS provenance_event_event_sha256_check,
  DROP CONSTRAINT IF EXISTS provenance_event_merkle_root_sha256_check;

ALTER TABLE twin.provenance_event
  ADD CONSTRAINT provenance_event_event_sha256_check
    CHECK (event_sha256 IS NULL OR event_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT provenance_event_merkle_root_sha256_check
    CHECK (merkle_root_sha256 IS NULL OR merkle_root_sha256 ~ '^[0-9a-f]{64}$');

CREATE UNIQUE INDEX IF NOT EXISTS idx_provenance_event_hash_unique
  ON twin.provenance_event (event_sha256)
  WHERE event_sha256 IS NOT NULL;

CREATE OR REPLACE FUNCTION twin.enforce_provenance_append_only()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'PROVENANCE_LEDGER_APPEND_ONLY: % is not permitted', TG_OP;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_no_mutation ON twin.provenance_event;
CREATE TRIGGER provenance_event_no_mutation
BEFORE UPDATE OR DELETE ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_append_only();

CREATE OR REPLACE FUNCTION twin.enforce_provenance_parent_chain()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  latest_event_sha256 char(64);
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(20261130, 1);

  IF NEW.event_sha256 IS NULL OR NEW.merkle_root_sha256 IS NULL THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_EVENT_AND_MERKLE_HASHES_REQUIRED';
  END IF;

  IF EXISTS (
    SELECT 1
      FROM twin.provenance_event
     WHERE event_sha256 IS NULL OR merkle_root_sha256 IS NULL
  ) THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_LEGACY_EVENTS_REQUIRE_RECONCILIATION';
  END IF;

  SELECT event_sha256
    INTO latest_event_sha256
    FROM twin.provenance_event
   ORDER BY ledger_sequence DESC
   LIMIT 1;

  IF latest_event_sha256 IS NULL THEN
    IF NEW.parent_sha256 IS NOT NULL THEN
      RAISE EXCEPTION 'PROVENANCE_LEDGER_ROOT_EVENT_MUST_NOT_HAVE_PARENT';
    END IF;
  ELSIF NEW.parent_sha256 IS DISTINCT FROM latest_event_sha256 THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_PARENT_MISMATCH';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_parent_chain ON twin.provenance_event;
CREATE TRIGGER provenance_event_parent_chain
BEFORE INSERT ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_parent_chain();

CREATE OR REPLACE VIEW twin.v_freeboard_deficit AS
SELECT id, fips, external_id, lag_m, bfe_m, freeboard_m,
       CASE WHEN freeboard_m IS NULL THEN 'UNKNOWN'
            WHEN freeboard_m < 0 THEN 'BELOW_BFE'
            WHEN freeboard_m < 0.3048 THEN 'LOW_FREEBOARD'
            ELSE 'OK' END AS freeboard_class,
       height_source, lod, scenario_id, certification_status
FROM twin.structure;

CREATE OR REPLACE VIEW twin.v_county_structure_counts AS
SELECT c.fips, c.name, c.state, count(s.id) AS structure_count,
       count(s.id) FILTER (WHERE s.freeboard_m < 0) AS below_bfe_count,
       count(s.id) FILTER (WHERE s.certification_status = 'CERTIFIED') AS certified_structure_count
FROM twin.county c
LEFT JOIN twin.structure s ON s.fips = c.fips
GROUP BY c.fips, c.name, c.state;

COMMIT;
),
  ADD CONSTRAINT structure_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT structure_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

CREATE INDEX IF NOT EXISTS idx_structure_freeboard_neg
  ON twin.structure (freeboard_m)
  WHERE freeboard_m IS NOT NULL AND freeboard_m < 0;

ALTER TABLE twin.provenance_event
  ADD COLUMN IF NOT EXISTS ledger_sequence bigint GENERATED ALWAYS AS IDENTITY,
  ADD COLUMN IF NOT EXISTS event_sha256 char(64),
  ADD COLUMN IF NOT EXISTS merkle_root_sha256 char(64);

ALTER TABLE twin.provenance_event
  DROP CONSTRAINT IF EXISTS provenance_event_event_sha256_check,
  DROP CONSTRAINT IF EXISTS provenance_event_merkle_root_sha256_check;

ALTER TABLE twin.provenance_event
  ADD CONSTRAINT provenance_event_event_sha256_check
    CHECK (event_sha256 IS NULL OR event_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT provenance_event_merkle_root_sha256_check
    CHECK (merkle_root_sha256 IS NULL OR merkle_root_sha256 ~ '^[0-9a-f]{64}$');

CREATE UNIQUE INDEX IF NOT EXISTS idx_provenance_event_hash_unique
  ON twin.provenance_event (event_sha256)
  WHERE event_sha256 IS NOT NULL;

CREATE OR REPLACE FUNCTION twin.enforce_provenance_append_only()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'PROVENANCE_LEDGER_APPEND_ONLY: % is not permitted', TG_OP;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_no_mutation ON twin.provenance_event;
CREATE TRIGGER provenance_event_no_mutation
BEFORE UPDATE OR DELETE ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_append_only();

CREATE OR REPLACE FUNCTION twin.enforce_provenance_parent_chain()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  latest_event_sha256 char(64);
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(20261130, 1);

  IF NEW.event_sha256 IS NULL OR NEW.merkle_root_sha256 IS NULL THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_EVENT_AND_MERKLE_HASHES_REQUIRED';
  END IF;

  IF EXISTS (
    SELECT 1
      FROM twin.provenance_event
     WHERE event_sha256 IS NULL OR merkle_root_sha256 IS NULL
  ) THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_LEGACY_EVENTS_REQUIRE_RECONCILIATION';
  END IF;

  SELECT event_sha256
    INTO latest_event_sha256
    FROM twin.provenance_event
   ORDER BY ledger_sequence DESC
   LIMIT 1;

  IF latest_event_sha256 IS NULL THEN
    IF NEW.parent_sha256 IS NOT NULL THEN
      RAISE EXCEPTION 'PROVENANCE_LEDGER_ROOT_EVENT_MUST_NOT_HAVE_PARENT';
    END IF;
  ELSIF NEW.parent_sha256 IS DISTINCT FROM latest_event_sha256 THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_PARENT_MISMATCH';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_parent_chain ON twin.provenance_event;
CREATE TRIGGER provenance_event_parent_chain
BEFORE INSERT ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_parent_chain();

CREATE OR REPLACE VIEW twin.v_freeboard_deficit AS
SELECT id, fips, external_id, lag_m, bfe_m, freeboard_m,
       CASE WHEN freeboard_m IS NULL THEN 'UNKNOWN'
            WHEN freeboard_m < 0 THEN 'BELOW_BFE'
            WHEN freeboard_m < 0.3048 THEN 'LOW_FREEBOARD'
            ELSE 'OK' END AS freeboard_class,
       height_source, lod, scenario_id, certification_status
FROM twin.structure;

CREATE OR REPLACE VIEW twin.v_county_structure_counts AS
SELECT c.fips, c.name, c.state, count(s.id) AS structure_count,
       count(s.id) FILTER (WHERE s.freeboard_m < 0) AS below_bfe_count,
       count(s.id) FILTER (WHERE s.certification_status = 'CERTIFIED') AS certified_structure_count
FROM twin.county c
LEFT JOIN twin.structure s ON s.fips = c.fips
GROUP BY c.fips, c.name, c.state;

COMMIT;
),
  ADD CONSTRAINT dataset_vertical_grid_hash
    CHECK (vertical_grid_sha256 IS NULL OR vertical_grid_sha256 ~ '^[0-9a-f]{64}
  ADD CONSTRAINT dataset_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT dataset_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

DROP VIEW IF EXISTS twin.v_freeboard_deficit;
DROP VIEW IF EXISTS twin.v_county_structure_counts;
DROP INDEX IF EXISTS idx_structure_freeboard_neg;

ALTER TABLE twin.structure
  ADD COLUMN IF NOT EXISTS horizontal_crs_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS vertical_datum text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_datum_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS geoid_model text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_reference_evidence_sha256 char(64),
  ADD COLUMN IF NOT EXISTS certification_status text NOT NULL DEFAULT 'UNVERIFIED',
  ADD COLUMN IF NOT EXISTS pe_signed boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS pe_signer text,
  ADD COLUMN IF NOT EXISTS pe_signed_at timestamptz;

ALTER TABLE twin.structure
  ALTER COLUMN vertical_datum SET DEFAULT 'UNKNOWN',
  ALTER COLUMN geoid_model SET DEFAULT 'UNKNOWN';

ALTER TABLE twin.structure
  DROP COLUMN IF EXISTS freeboard_m;

ALTER TABLE twin.structure
  ADD COLUMN freeboard_m double precision GENERATED ALWAYS AS (
    CASE
      WHEN lag_m IS NOT NULL
       AND bfe_m IS NOT NULL
       AND vertical_datum = 'NAVD88'
       AND geoid_model = 'GEOID18'
       AND vertical_datum_verified
      THEN lag_m - bfe_m
    END
  ) STORED;

ALTER TABLE twin.structure
  DROP CONSTRAINT IF EXISTS structure_vertical_datum_check,
  DROP CONSTRAINT IF EXISTS structure_geoid_model_check,
  DROP CONSTRAINT IF EXISTS structure_vertical_evidence_hash,
  DROP CONSTRAINT IF EXISTS structure_pe_signoff_gate,
  DROP CONSTRAINT IF EXISTS structure_certification_gate;

ALTER TABLE twin.structure
  ADD CONSTRAINT structure_vertical_datum_check
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  ADD CONSTRAINT structure_geoid_model_check
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  ADD CONSTRAINT structure_vertical_evidence_hash
    CHECK (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT structure_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT structure_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

CREATE INDEX IF NOT EXISTS idx_structure_freeboard_neg
  ON twin.structure (freeboard_m)
  WHERE freeboard_m IS NOT NULL AND freeboard_m < 0;

ALTER TABLE twin.provenance_event
  ADD COLUMN IF NOT EXISTS ledger_sequence bigint GENERATED ALWAYS AS IDENTITY,
  ADD COLUMN IF NOT EXISTS event_sha256 char(64),
  ADD COLUMN IF NOT EXISTS merkle_root_sha256 char(64);

ALTER TABLE twin.provenance_event
  DROP CONSTRAINT IF EXISTS provenance_event_event_sha256_check,
  DROP CONSTRAINT IF EXISTS provenance_event_merkle_root_sha256_check;

ALTER TABLE twin.provenance_event
  ADD CONSTRAINT provenance_event_event_sha256_check
    CHECK (event_sha256 IS NULL OR event_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT provenance_event_merkle_root_sha256_check
    CHECK (merkle_root_sha256 IS NULL OR merkle_root_sha256 ~ '^[0-9a-f]{64}$');

CREATE UNIQUE INDEX IF NOT EXISTS idx_provenance_event_hash_unique
  ON twin.provenance_event (event_sha256)
  WHERE event_sha256 IS NOT NULL;

CREATE OR REPLACE FUNCTION twin.enforce_provenance_append_only()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'PROVENANCE_LEDGER_APPEND_ONLY: % is not permitted', TG_OP;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_no_mutation ON twin.provenance_event;
CREATE TRIGGER provenance_event_no_mutation
BEFORE UPDATE OR DELETE ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_append_only();

CREATE OR REPLACE FUNCTION twin.enforce_provenance_parent_chain()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  latest_event_sha256 char(64);
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(20261130, 1);

  IF NEW.event_sha256 IS NULL OR NEW.merkle_root_sha256 IS NULL THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_EVENT_AND_MERKLE_HASHES_REQUIRED';
  END IF;

  IF EXISTS (
    SELECT 1
      FROM twin.provenance_event
     WHERE event_sha256 IS NULL OR merkle_root_sha256 IS NULL
  ) THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_LEGACY_EVENTS_REQUIRE_RECONCILIATION';
  END IF;

  SELECT event_sha256
    INTO latest_event_sha256
    FROM twin.provenance_event
   ORDER BY ledger_sequence DESC
   LIMIT 1;

  IF latest_event_sha256 IS NULL THEN
    IF NEW.parent_sha256 IS NOT NULL THEN
      RAISE EXCEPTION 'PROVENANCE_LEDGER_ROOT_EVENT_MUST_NOT_HAVE_PARENT';
    END IF;
  ELSIF NEW.parent_sha256 IS DISTINCT FROM latest_event_sha256 THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_PARENT_MISMATCH';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_parent_chain ON twin.provenance_event;
CREATE TRIGGER provenance_event_parent_chain
BEFORE INSERT ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_parent_chain();

CREATE OR REPLACE VIEW twin.v_freeboard_deficit AS
SELECT id, fips, external_id, lag_m, bfe_m, freeboard_m,
       CASE WHEN freeboard_m IS NULL THEN 'UNKNOWN'
            WHEN freeboard_m < 0 THEN 'BELOW_BFE'
            WHEN freeboard_m < 0.3048 THEN 'LOW_FREEBOARD'
            ELSE 'OK' END AS freeboard_class,
       height_source, lod, scenario_id, certification_status
FROM twin.structure;

CREATE OR REPLACE VIEW twin.v_county_structure_counts AS
SELECT c.fips, c.name, c.state, count(s.id) AS structure_count,
       count(s.id) FILTER (WHERE s.freeboard_m < 0) AS below_bfe_count,
       count(s.id) FILTER (WHERE s.certification_status = 'CERTIFIED') AS certified_structure_count
FROM twin.county c
LEFT JOIN twin.structure s ON s.fips = c.fips
GROUP BY c.fips, c.name, c.state;

COMMIT;
),
  ADD CONSTRAINT dataset_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT dataset_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        epsg = 26916
        AND horizontal_crs_verified
        AND vertical_datum_verified
        AND vertical_datum = 'NAVD88'
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

DROP VIEW IF EXISTS twin.v_freeboard_deficit;
DROP VIEW IF EXISTS twin.v_county_structure_counts;
DROP INDEX IF EXISTS idx_structure_freeboard_neg;

ALTER TABLE twin.structure
  ADD COLUMN IF NOT EXISTS horizontal_crs_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS vertical_datum text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_datum_verified boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS geoid_model text NOT NULL DEFAULT 'UNKNOWN',
  ADD COLUMN IF NOT EXISTS vertical_reference_evidence_sha256 char(64),
  ADD COLUMN IF NOT EXISTS certification_status text NOT NULL DEFAULT 'UNVERIFIED',
  ADD COLUMN IF NOT EXISTS pe_signed boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS pe_signer text,
  ADD COLUMN IF NOT EXISTS pe_signed_at timestamptz;

ALTER TABLE twin.structure
  ALTER COLUMN vertical_datum SET DEFAULT 'UNKNOWN',
  ALTER COLUMN geoid_model SET DEFAULT 'UNKNOWN';

ALTER TABLE twin.structure
  DROP COLUMN IF EXISTS freeboard_m;

ALTER TABLE twin.structure
  ADD COLUMN freeboard_m double precision GENERATED ALWAYS AS (
    CASE
      WHEN lag_m IS NOT NULL
       AND bfe_m IS NOT NULL
       AND vertical_datum = 'NAVD88'
       AND geoid_model = 'GEOID18'
       AND vertical_datum_verified
      THEN lag_m - bfe_m
    END
  ) STORED;

ALTER TABLE twin.structure
  DROP CONSTRAINT IF EXISTS structure_vertical_datum_check,
  DROP CONSTRAINT IF EXISTS structure_geoid_model_check,
  DROP CONSTRAINT IF EXISTS structure_vertical_evidence_hash,
  DROP CONSTRAINT IF EXISTS structure_pe_signoff_gate,
  DROP CONSTRAINT IF EXISTS structure_certification_gate;

ALTER TABLE twin.structure
  ADD CONSTRAINT structure_vertical_datum_check
    CHECK (vertical_datum IN ('NAVD88','ELLIPSOIDAL','UNKNOWN')),
  ADD CONSTRAINT structure_geoid_model_check
    CHECK (geoid_model IN ('GEOID18','GEOID12B','GEOID12A','GEOID96','UNKNOWN')),
  ADD CONSTRAINT structure_vertical_evidence_hash
    CHECK (vertical_reference_evidence_sha256 IS NULL OR vertical_reference_evidence_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT structure_pe_signoff_gate
    CHECK (
      NOT pe_signed OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signer IS NOT NULL
        AND length(btrim(pe_signer)) > 0
        AND pe_signed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT structure_certification_gate
    CHECK (
      certification_status <> 'CERTIFIED' OR (
        horizontal_crs_verified
        AND vertical_datum = 'NAVD88'
        AND vertical_datum_verified
        AND geoid_model = 'GEOID18'
        AND vertical_reference_evidence_sha256 IS NOT NULL
        AND provenance_sha256 IS NOT NULL
        AND pe_signed
        AND pe_signer IS NOT NULL
        AND pe_signed_at IS NOT NULL
      )
    );

CREATE INDEX IF NOT EXISTS idx_structure_freeboard_neg
  ON twin.structure (freeboard_m)
  WHERE freeboard_m IS NOT NULL AND freeboard_m < 0;

ALTER TABLE twin.provenance_event
  ADD COLUMN IF NOT EXISTS ledger_sequence bigint GENERATED ALWAYS AS IDENTITY,
  ADD COLUMN IF NOT EXISTS event_sha256 char(64),
  ADD COLUMN IF NOT EXISTS merkle_root_sha256 char(64);

ALTER TABLE twin.provenance_event
  DROP CONSTRAINT IF EXISTS provenance_event_event_sha256_check,
  DROP CONSTRAINT IF EXISTS provenance_event_merkle_root_sha256_check;

ALTER TABLE twin.provenance_event
  ADD CONSTRAINT provenance_event_event_sha256_check
    CHECK (event_sha256 IS NULL OR event_sha256 ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT provenance_event_merkle_root_sha256_check
    CHECK (merkle_root_sha256 IS NULL OR merkle_root_sha256 ~ '^[0-9a-f]{64}$');

CREATE UNIQUE INDEX IF NOT EXISTS idx_provenance_event_hash_unique
  ON twin.provenance_event (event_sha256)
  WHERE event_sha256 IS NOT NULL;

CREATE OR REPLACE FUNCTION twin.enforce_provenance_append_only()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'PROVENANCE_LEDGER_APPEND_ONLY: % is not permitted', TG_OP;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_no_mutation ON twin.provenance_event;
CREATE TRIGGER provenance_event_no_mutation
BEFORE UPDATE OR DELETE ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_append_only();

CREATE OR REPLACE FUNCTION twin.enforce_provenance_parent_chain()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  latest_event_sha256 char(64);
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(20261130, 1);

  IF NEW.event_sha256 IS NULL OR NEW.merkle_root_sha256 IS NULL THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_EVENT_AND_MERKLE_HASHES_REQUIRED';
  END IF;

  IF EXISTS (
    SELECT 1
      FROM twin.provenance_event
     WHERE event_sha256 IS NULL OR merkle_root_sha256 IS NULL
  ) THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_LEGACY_EVENTS_REQUIRE_RECONCILIATION';
  END IF;

  SELECT event_sha256
    INTO latest_event_sha256
    FROM twin.provenance_event
   ORDER BY ledger_sequence DESC
   LIMIT 1;

  IF latest_event_sha256 IS NULL THEN
    IF NEW.parent_sha256 IS NOT NULL THEN
      RAISE EXCEPTION 'PROVENANCE_LEDGER_ROOT_EVENT_MUST_NOT_HAVE_PARENT';
    END IF;
  ELSIF NEW.parent_sha256 IS DISTINCT FROM latest_event_sha256 THEN
    RAISE EXCEPTION 'PROVENANCE_LEDGER_PARENT_MISMATCH';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS provenance_event_parent_chain ON twin.provenance_event;
CREATE TRIGGER provenance_event_parent_chain
BEFORE INSERT ON twin.provenance_event
FOR EACH ROW EXECUTE FUNCTION twin.enforce_provenance_parent_chain();

CREATE OR REPLACE VIEW twin.v_freeboard_deficit AS
SELECT id, fips, external_id, lag_m, bfe_m, freeboard_m,
       CASE WHEN freeboard_m IS NULL THEN 'UNKNOWN'
            WHEN freeboard_m < 0 THEN 'BELOW_BFE'
            WHEN freeboard_m < 0.3048 THEN 'LOW_FREEBOARD'
            ELSE 'OK' END AS freeboard_class,
       height_source, lod, scenario_id, certification_status
FROM twin.structure;

CREATE OR REPLACE VIEW twin.v_county_structure_counts AS
SELECT c.fips, c.name, c.state, count(s.id) AS structure_count,
       count(s.id) FILTER (WHERE s.freeboard_m < 0) AS below_bfe_count,
       count(s.id) FILTER (WHERE s.certification_status = 'CERTIFIED') AS certified_structure_count
FROM twin.county c
LEFT JOIN twin.structure s ON s.fips = c.fips
GROUP BY c.fips, c.name, c.state;

COMMIT;
