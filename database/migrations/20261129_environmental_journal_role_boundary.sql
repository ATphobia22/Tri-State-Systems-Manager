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
    'tsm_environmental_journal_writer',
    'tsm_environmental_journal_append_owner'
  ] LOOP
    IF NOT EXISTS (
      SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = role_name
    ) THEN
      EXECUTE pg_catalog.format(
        'CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOINHERIT NOBYPASSRLS',
        role_name
      );
    END IF;

    EXECUTE pg_catalog.format('ALTER ROLE %I NOINHERIT', role_name);

    SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
           rolreplication, rolinherit, rolbypassrls
      INTO role_state
      FROM pg_catalog.pg_roles
      WHERE rolname = role_name;

    IF role_state.rolcanlogin
       OR role_state.rolsuper
       OR role_state.rolcreatedb
       OR role_state.rolcreaterole
       OR role_state.rolreplication
       OR role_state.rolinherit
       OR role_state.rolbypassrls THEN
      RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_GROUP_ROLE_HAS_ELEVATED_ATTRIBUTES: %', role_name;
    END IF;

    -- A group role must never inherit privileges from a parent role. Application
    -- login roles may be members of these groups; the direction must not reverse.
    IF EXISTS (
      SELECT 1
      FROM pg_catalog.pg_auth_members AS membership
      WHERE membership.member = (
        SELECT oid
        FROM pg_catalog.pg_roles
        WHERE rolname = role_name
      )
    ) THEN
      RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_GROUP_ROLE_HAS_INHERITED_MEMBERSHIP: %', role_name;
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
RETURNS TABLE (appended_record_id text, appended_ingested_at timestamptz)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, tsm
AS $function$
DECLARE
  item record;
  normalized_key text;
  source_uri_authority text;
  source_uri_query text;
  source_uri_pair text;
  source_uri_key text;
  normalized_uri_key text;
  source_uri_port text;
BEGIN
  -- Enforce the same URI boundary inside the SECURITY DEFINER capability.
  -- The HTTP API is not the only possible caller of this database function.
  IF p_source_uri IS NOT NULL THEN
    IF p_source_uri <> pg_catalog.btrim(p_source_uri)
       OR pg_catalog.char_length(p_source_uri) NOT BETWEEN 1 AND 2048
       OR p_source_uri ~ '[[:space:]#]' THEN
      RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_SOURCE_URI_INVALID';
    END IF;

    IF p_source_uri LIKE 'https://%' THEN
      source_uri_authority := pg_catalog.split_part(
        pg_catalog.split_part(pg_catalog.substr(p_source_uri, 9), '/', 1),
        '?',
        1
      );
      IF source_uri_authority = ''
         OR pg_catalog.strpos(source_uri_authority, '@') > 0
         OR source_uri_authority !~ '^([A-Za-z0-9.-]+|\\[[0-9A-Fa-f:.]+\\])(:[0-9]{1,5})? IS NULL OR pg_catalog.jsonb_typeof(p_values_json) <> 'object' THEN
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
      IF normalized_key = ANY (ARRAY['account','child','face','minor','owner','resident','vehicle','lat', 'lon', 'lng', 'long', 'easting', 'northing', 'geom', 'geometry', 'wkt', 'geojson', 'latwgs84', 'lonwgs84', 'lngwgs84', 'longwgs84', 'latdeg', 'londeg', 'lngdeg', 'longdeg', 'latdecimal', 'londecimal', 'lngdecimal', 'longdecimal'])
         OR normalized_key ~
        '(accountid|accountnumber|accounttoken|address|bankaccount|bankcard|bankrouting|birth|casefile|caseid|casenumber|childcontact|childid|childname|clientip|comment|contact|coordinate|coordinates|credential|device|diagnosis|dob|email|facialimage|facialrecognition|geolocation|gps|healthrecord|household|image|incidentaddress|incidentcontact|incidentreport|ipaddress|ipaddr|ipv4|ipv6|latitude|licenseplate|location|longitude|medical|minorcontact|minorid|minorname|name|note|owneraddress|ownercontact|ownerid|ownername|parceladdress|parcelcontact|parcelid|parcelnumber|parcelowner|passport|password|patient|payment|person|phone|photo|postal|propertyaddress|propertycontact|propertyid|propertyowner|remoteip|reporter|residentaddress|residentcontact|residentname|secret|session|socialsecurity|sourceip|ssn|street|taxid|token|user|vehicleid|vehicleowner|vehicleplate|vin|zipcode)' THEN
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

-- The SECURITY DEFINER function is owned by a dedicated NOLOGIN role.
-- It can insert and read only the two columns required by INSERT ... RETURNING.
GRANT USAGE, CREATE ON SCHEMA tsm TO tsm_environmental_journal_append_owner;
GRANT INSERT ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;
GRANT SELECT (record_id, ingested_at) ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;

-- PostgreSQL requires the new owner to be a member of the target role and to
-- have CREATE on the containing schema during ownership transfer.
GRANT tsm_environmental_journal_append_owner TO CURRENT_USER;
ALTER FUNCTION tsm.append_environmental_cell_journal(
  text, text, timestamptz, text, text, text, text, text, text, text, jsonb, text, text
) OWNER TO tsm_environmental_journal_append_owner;
REVOKE tsm_environmental_journal_append_owner FROM CURRENT_USER;
REVOKE CREATE ON SCHEMA tsm FROM tsm_environmental_journal_append_owner;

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
 THEN
        RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_SOURCE_URI_INVALID';
      END IF;

      IF source_uri_authority ~ ':[0-9]+ IS NULL OR pg_catalog.jsonb_typeof(p_values_json) <> 'object' THEN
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
      IF normalized_key = ANY (ARRAY['account','child','face','minor','owner','resident','vehicle','lat', 'lon', 'lng', 'long', 'easting', 'northing', 'geom', 'geometry', 'wkt', 'geojson', 'latwgs84', 'lonwgs84', 'lngwgs84', 'longwgs84', 'latdeg', 'londeg', 'lngdeg', 'longdeg', 'latdecimal', 'londecimal', 'lngdecimal', 'longdecimal'])
         OR normalized_key ~
        '(accountid|accountnumber|accounttoken|address|bankaccount|bankcard|bankrouting|birth|casefile|caseid|casenumber|childcontact|childid|childname|clientip|comment|contact|coordinate|coordinates|credential|device|diagnosis|dob|email|facialimage|facialrecognition|geolocation|gps|healthrecord|household|image|incidentaddress|incidentcontact|incidentreport|ipaddress|ipaddr|ipv4|ipv6|latitude|licenseplate|location|longitude|medical|minorcontact|minorid|minorname|name|note|owneraddress|ownercontact|ownerid|ownername|parceladdress|parcelcontact|parcelid|parcelnumber|parcelowner|passport|password|patient|payment|person|phone|photo|postal|propertyaddress|propertycontact|propertyid|propertyowner|remoteip|reporter|residentaddress|residentcontact|residentname|secret|session|socialsecurity|sourceip|ssn|street|taxid|token|user|vehicleid|vehicleowner|vehicleplate|vin|zipcode)' THEN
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

-- The SECURITY DEFINER function is owned by a dedicated NOLOGIN role.
-- It can insert and read only the two columns required by INSERT ... RETURNING.
GRANT USAGE, CREATE ON SCHEMA tsm TO tsm_environmental_journal_append_owner;
GRANT INSERT ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;
GRANT SELECT (record_id, ingested_at) ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;

-- PostgreSQL requires the new owner to be a member of the target role and to
-- have CREATE on the containing schema during ownership transfer.
GRANT tsm_environmental_journal_append_owner TO CURRENT_USER;
ALTER FUNCTION tsm.append_environmental_cell_journal(
  text, text, timestamptz, text, text, text, text, text, text, text, jsonb, text, text
) OWNER TO tsm_environmental_journal_append_owner;
REVOKE tsm_environmental_journal_append_owner FROM CURRENT_USER;
REVOKE CREATE ON SCHEMA tsm FROM tsm_environmental_journal_append_owner;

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
 THEN
        source_uri_port := pg_catalog.regexp_replace(source_uri_authority, '^.*:([0-9]+) IS NULL OR pg_catalog.jsonb_typeof(p_values_json) <> 'object' THEN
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
      IF normalized_key = ANY (ARRAY['account','child','face','minor','owner','resident','vehicle','lat', 'lon', 'lng', 'long', 'easting', 'northing', 'geom', 'geometry', 'wkt', 'geojson', 'latwgs84', 'lonwgs84', 'lngwgs84', 'longwgs84', 'latdeg', 'londeg', 'lngdeg', 'longdeg', 'latdecimal', 'londecimal', 'lngdecimal', 'longdecimal'])
         OR normalized_key ~
        '(accountid|accountnumber|accounttoken|address|bankaccount|bankcard|bankrouting|birth|casefile|caseid|casenumber|childcontact|childid|childname|clientip|comment|contact|coordinate|coordinates|credential|device|diagnosis|dob|email|facialimage|facialrecognition|geolocation|gps|healthrecord|household|image|incidentaddress|incidentcontact|incidentreport|ipaddress|ipaddr|ipv4|ipv6|latitude|licenseplate|location|longitude|medical|minorcontact|minorid|minorname|name|note|owneraddress|ownercontact|ownerid|ownername|parceladdress|parcelcontact|parcelid|parcelnumber|parcelowner|passport|password|patient|payment|person|phone|photo|postal|propertyaddress|propertycontact|propertyid|propertyowner|remoteip|reporter|residentaddress|residentcontact|residentname|secret|session|socialsecurity|sourceip|ssn|street|taxid|token|user|vehicleid|vehicleowner|vehicleplate|vin|zipcode)' THEN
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

-- The SECURITY DEFINER function is owned by a dedicated NOLOGIN role.
-- It can insert and read only the two columns required by INSERT ... RETURNING.
GRANT USAGE, CREATE ON SCHEMA tsm TO tsm_environmental_journal_append_owner;
GRANT INSERT ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;
GRANT SELECT (record_id, ingested_at) ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;

-- PostgreSQL requires the new owner to be a member of the target role and to
-- have CREATE on the containing schema during ownership transfer.
GRANT tsm_environmental_journal_append_owner TO CURRENT_USER;
ALTER FUNCTION tsm.append_environmental_cell_journal(
  text, text, timestamptz, text, text, text, text, text, text, text, jsonb, text, text
) OWNER TO tsm_environmental_journal_append_owner;
REVOKE tsm_environmental_journal_append_owner FROM CURRENT_USER;
REVOKE CREATE ON SCHEMA tsm FROM tsm_environmental_journal_append_owner;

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
, '\\1');
        IF source_uri_port::integer NOT BETWEEN 0 AND 65535 THEN
          RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_SOURCE_URI_INVALID';
        END IF;
      END IF;

      IF pg_catalog.strpos(p_source_uri, '?') > 0 THEN
        source_uri_query := pg_catalog.split_part(
          pg_catalog.substr(p_source_uri, pg_catalog.strpos(p_source_uri, '?') + 1),
          '#',
          1
        );
        FOREACH source_uri_pair IN ARRAY pg_catalog.string_to_array(source_uri_query, '&')
        LOOP
          source_uri_key := pg_catalog.split_part(source_uri_pair, '=', 1);
          -- Fail closed on encoded parameter names; the API decodes these
          -- before checking, while PostgreSQL has no built-in URL decoder.
          IF source_uri_key ~ '%' THEN
            RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_SOURCE_URI_INVALID';
          END IF;
          normalized_uri_key := pg_catalog.lower(
            pg_catalog.regexp_replace(source_uri_key, '[^a-zA-Z0-9]+', '', 'g')
          );
          IF normalized_uri_key = ANY (ARRAY[
            'accesstoken', 'apikey', 'auth', 'authorization', 'clientsecret',
            'credential', 'key', 'password', 'passwd', 'secret', 'signature',
            'sig', 'token', 'xamzcredential', 'xamzsecuritytoken',
            'xamzsignature', 'xgoogcredential', 'xgoogsignature'
          ])
          OR normalized_uri_key ~ '(accesstoken|apikey|clientsecret|credential|password|signature|securitytoken) IS NULL OR pg_catalog.jsonb_typeof(p_values_json) <> 'object' THEN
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
      IF normalized_key = ANY (ARRAY['account','child','face','minor','owner','resident','vehicle','lat', 'lon', 'lng', 'long', 'easting', 'northing', 'geom', 'geometry', 'wkt', 'geojson', 'latwgs84', 'lonwgs84', 'lngwgs84', 'longwgs84', 'latdeg', 'londeg', 'lngdeg', 'longdeg', 'latdecimal', 'londecimal', 'lngdecimal', 'longdecimal'])
         OR normalized_key ~
        '(accountid|accountnumber|accounttoken|address|bankaccount|bankcard|bankrouting|birth|casefile|caseid|casenumber|childcontact|childid|childname|clientip|comment|contact|coordinate|coordinates|credential|device|diagnosis|dob|email|facialimage|facialrecognition|geolocation|gps|healthrecord|household|image|incidentaddress|incidentcontact|incidentreport|ipaddress|ipaddr|ipv4|ipv6|latitude|licenseplate|location|longitude|medical|minorcontact|minorid|minorname|name|note|owneraddress|ownercontact|ownerid|ownername|parceladdress|parcelcontact|parcelid|parcelnumber|parcelowner|passport|password|patient|payment|person|phone|photo|postal|propertyaddress|propertycontact|propertyid|propertyowner|remoteip|reporter|residentaddress|residentcontact|residentname|secret|session|socialsecurity|sourceip|ssn|street|taxid|token|user|vehicleid|vehicleowner|vehicleplate|vin|zipcode)' THEN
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

-- The SECURITY DEFINER function is owned by a dedicated NOLOGIN role.
-- It can insert and read only the two columns required by INSERT ... RETURNING.
GRANT USAGE, CREATE ON SCHEMA tsm TO tsm_environmental_journal_append_owner;
GRANT INSERT ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;
GRANT SELECT (record_id, ingested_at) ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;

-- PostgreSQL requires the new owner to be a member of the target role and to
-- have CREATE on the containing schema during ownership transfer.
GRANT tsm_environmental_journal_append_owner TO CURRENT_USER;
ALTER FUNCTION tsm.append_environmental_cell_journal(
  text, text, timestamptz, text, text, text, text, text, text, text, jsonb, text, text
) OWNER TO tsm_environmental_journal_append_owner;
REVOKE tsm_environmental_journal_append_owner FROM CURRENT_USER;
REVOKE CREATE ON SCHEMA tsm FROM tsm_environmental_journal_append_owner;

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
 THEN
            RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_SOURCE_URI_INVALID';
          END IF;
        END LOOP;
      END IF;
    ELSIF p_source_uri ~ '^urn:.+ IS NULL OR pg_catalog.jsonb_typeof(p_values_json) <> 'object' THEN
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
      IF normalized_key = ANY (ARRAY['account','child','face','minor','owner','resident','vehicle','lat', 'lon', 'lng', 'long', 'easting', 'northing', 'geom', 'geometry', 'wkt', 'geojson', 'latwgs84', 'lonwgs84', 'lngwgs84', 'longwgs84', 'latdeg', 'londeg', 'lngdeg', 'longdeg', 'latdecimal', 'londecimal', 'lngdecimal', 'longdecimal'])
         OR normalized_key ~
        '(accountid|accountnumber|accounttoken|address|bankaccount|bankcard|bankrouting|birth|casefile|caseid|casenumber|childcontact|childid|childname|clientip|comment|contact|coordinate|coordinates|credential|device|diagnosis|dob|email|facialimage|facialrecognition|geolocation|gps|healthrecord|household|image|incidentaddress|incidentcontact|incidentreport|ipaddress|ipaddr|ipv4|ipv6|latitude|licenseplate|location|longitude|medical|minorcontact|minorid|minorname|name|note|owneraddress|ownercontact|ownerid|ownername|parceladdress|parcelcontact|parcelid|parcelnumber|parcelowner|passport|password|patient|payment|person|phone|photo|postal|propertyaddress|propertycontact|propertyid|propertyowner|remoteip|reporter|residentaddress|residentcontact|residentname|secret|session|socialsecurity|sourceip|ssn|street|taxid|token|user|vehicleid|vehicleowner|vehicleplate|vin|zipcode)' THEN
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

-- The SECURITY DEFINER function is owned by a dedicated NOLOGIN role.
-- It can insert and read only the two columns required by INSERT ... RETURNING.
GRANT USAGE, CREATE ON SCHEMA tsm TO tsm_environmental_journal_append_owner;
GRANT INSERT ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;
GRANT SELECT (record_id, ingested_at) ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;

-- PostgreSQL requires the new owner to be a member of the target role and to
-- have CREATE on the containing schema during ownership transfer.
GRANT tsm_environmental_journal_append_owner TO CURRENT_USER;
ALTER FUNCTION tsm.append_environmental_cell_journal(
  text, text, timestamptz, text, text, text, text, text, text, text, jsonb, text, text
) OWNER TO tsm_environmental_journal_append_owner;
REVOKE tsm_environmental_journal_append_owner FROM CURRENT_USER;
REVOKE CREATE ON SCHEMA tsm FROM tsm_environmental_journal_append_owner;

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
 THEN
      NULL;
    ELSE
      RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_SOURCE_URI_INVALID';
    END IF;
  END IF;

  IF p_visibility = 'public'
     AND (p_source_uri IS NULL OR p_source_uri NOT LIKE 'https://%'
          OR p_source_license IS NULL OR pg_catalog.btrim(p_source_license) = '') THEN
    RAISE EXCEPTION 'ENVIRONMENTAL_JOURNAL_PUBLIC_SOURCE_RECEIPT_INVALID';
  END IF;

  IF p_values_json IS NULL OR pg_catalog.jsonb_typeof(p_values_json) <> 'object' THEN IS NULL OR pg_catalog.jsonb_typeof(p_values_json) <> 'object' THEN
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
      IF normalized_key = ANY (ARRAY['account','child','face','minor','owner','resident','vehicle','lat', 'lon', 'lng', 'long', 'easting', 'northing', 'geom', 'geometry', 'wkt', 'geojson', 'latwgs84', 'lonwgs84', 'lngwgs84', 'longwgs84', 'latdeg', 'londeg', 'lngdeg', 'longdeg', 'latdecimal', 'londecimal', 'lngdecimal', 'longdecimal'])
         OR normalized_key ~
        '(accountid|accountnumber|accounttoken|address|bankaccount|bankcard|bankrouting|birth|casefile|caseid|casenumber|childcontact|childid|childname|clientip|comment|contact|coordinate|coordinates|credential|device|diagnosis|dob|email|facialimage|facialrecognition|geolocation|gps|healthrecord|household|image|incidentaddress|incidentcontact|incidentreport|ipaddress|ipaddr|ipv4|ipv6|latitude|licenseplate|location|longitude|medical|minorcontact|minorid|minorname|name|note|owneraddress|ownercontact|ownerid|ownername|parceladdress|parcelcontact|parcelid|parcelnumber|parcelowner|passport|password|patient|payment|person|phone|photo|postal|propertyaddress|propertycontact|propertyid|propertyowner|remoteip|reporter|residentaddress|residentcontact|residentname|secret|session|socialsecurity|sourceip|ssn|street|taxid|token|user|vehicleid|vehicleowner|vehicleplate|vin|zipcode)' THEN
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

-- The SECURITY DEFINER function is owned by a dedicated NOLOGIN role.
-- It can insert and read only the two columns required by INSERT ... RETURNING.
GRANT USAGE, CREATE ON SCHEMA tsm TO tsm_environmental_journal_append_owner;
GRANT INSERT ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;
GRANT SELECT (record_id, ingested_at) ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_append_owner;

-- PostgreSQL requires the new owner to be a member of the target role and to
-- have CREATE on the containing schema during ownership transfer.
GRANT tsm_environmental_journal_append_owner TO CURRENT_USER;
ALTER FUNCTION tsm.append_environmental_cell_journal(
  text, text, timestamptz, text, text, text, text, text, text, text, jsonb, text, text
) OWNER TO tsm_environmental_journal_append_owner;
REVOKE tsm_environmental_journal_append_owner FROM CURRENT_USER;
REVOKE CREATE ON SCHEMA tsm FROM tsm_environmental_journal_append_owner;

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
