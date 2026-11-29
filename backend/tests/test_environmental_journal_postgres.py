"""PostgreSQL integration for the append-only H3 journal migration.

Uses a disposable database only when TSM_TEST_POSTGRES_DSN is explicitly set.
No existing database or schema is dropped or modified.
"""
from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path

import h3
import psycopg2
from psycopg2 import sql
import pytest

from scripts.run_migrations import run
from backend.api.v1.environmental_journal import PostgresEnvironmentalJournal


@pytest.fixture
def journal_db(tmp_path: Path):
    dsn = os.environ.get("TSM_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("TSM_TEST_POSTGRES_DSN is not configured")
    admin = psycopg2.connect(dsn)
    admin.autocommit = True
    name = "tsm_environmental_journal_" + uuid.uuid4().hex
    with admin.cursor() as cursor:
        cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    connection = psycopg2.connect(dsn, dbname=name)
    try:
        migrations = tmp_path / "migrations"
        migrations.mkdir()
        source_dir = Path(__file__).resolve().parents[2] / "database" / "migrations"
        for migration_name in (
            "20261128_environmental_cell_journal.sql",
            "20261129_environmental_journal_role_boundary.sql",
            "20261130_environmental_journal_h3_cell_validation.sql",
        ):
            source = source_dir / migration_name
            shutil.copyfile(source, migrations / source.name)
        run(connection, migrations, applier="environmental-journal-test")
        yield connection
    finally:
        connection.close()
        with admin.cursor() as cursor:
            cursor.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
        admin.close()


def test_writer_role_cannot_append_non_h3_cell_index(journal_db):
    """The database writer capability must reject mode-0 IDs even when hex-shaped."""
    with journal_db.cursor() as cursor:
        cursor.execute("SET ROLE tsm_environmental_journal_writer")
        with pytest.raises(
            psycopg2.Error,
            match="environmental_cell_journal_cell_id_h3_valid",
        ):
            cursor.execute(
                """SELECT appended_record_id
                   FROM tsm.append_environmental_cell_journal(
                     %s,%s,%s::timestamptz,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s
                   )""",
                (
                    "invalid-h3-mode-zero", "000000000000000",
                    "2026-11-29T17:00:00Z", "environment", "derived",
                    None, None, "not-applicable", None, "restricted",
                    "{}", "a" * 64, "test-operator",
                ),
            )
    journal_db.rollback()


def test_pentagon_deleted_subsequence_uses_first_nonzero_digit(journal_db):
    """A zero prefix is allowed; K-axis as the first nonzero digit is not."""
    candidates = (
        child
        for pentagon in h3.get_pentagons(0)
        for child in h3.cell_to_children(pentagon, 2)
    )
    cell = next(
        (
            candidate
            for candidate in candidates
            if ((int(candidate, 16) >> 42) & 0b111) == 0
            and ((int(candidate, 16) >> 39) & 0b111) == 2
        ),
        None,
    )
    assert cell is not None, "H3 fixture must contain a pentagon descendant with leading digits 0,2"
    index = int(cell, 16)
    invalid_index = (index & ~(0b111 << 39)) | (1 << 39)
    invalid_cell = f"{invalid_index:015x}"
    assert h3.is_valid_cell(cell)
    assert not h3.is_valid_cell(invalid_cell)

    with journal_db.cursor() as cursor:
        cursor.execute(
            "SELECT tsm.is_valid_h3_cell_id(%s), tsm.is_valid_h3_cell_id(%s)",
            (cell, invalid_cell),
        )
        result = cursor.fetchone()
        cursor.execute(
            """
            WITH raw AS (SELECT decode('0' || %s, 'hex') AS bytes),
            value AS (
              SELECT sum(pg_catalog.get_byte(bytes, i)::numeric *
                         pg_catalog.power(256::numeric, 7 - i)) AS n
              FROM raw CROSS JOIN generate_series(0, 7) AS i
            )
            SELECT
              mod(floor(n / power(2::numeric, 59)), 16)::integer,
              mod(floor(n / power(2::numeric, 56)), 8)::integer,
              mod(floor(n / power(2::numeric, 52)), 16)::integer,
              mod(floor(n / power(2::numeric, 45)), 128)::integer,
              array_agg(mod(floor(n / power(2::numeric, 3 * (15 - i))), 8)::integer ORDER BY i)
            FROM value CROSS JOIN generate_series(1, 15) AS i
            GROUP BY n
            """,
            (cell,),
        )
        fields = cursor.fetchone()
        assert result == (True, False), (
            f"cell={cell} base={h3.get_base_cell_number(cell)} "
            f"resolution={h3.get_resolution(cell)} pentagon={h3.is_pentagon(cell)} "
            f"digits={[(int(cell, 16) >> shift) & 0b111 for shift in (42, 39)]} "
            f"SQL={result} fields={fields} notices={journal_db.notices[-15:]}"
        )


def test_postgres_journal_rejects_update_and_delete(journal_db):
    cell = h3.latlng_to_cell(38.15, -87.89, 9)
    with journal_db.cursor() as cursor:
        cursor.execute(
            """INSERT INTO tsm.environmental_cell_journal
            (record_id, cell_id, recorded_at, kind, evidence_class, source_uri,
             source_sha256, source_hash_verification, source_license, visibility, values_json, payload_sha256, recorded_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s)""",
            (
                "integration-record-1", cell, "2026-11-28T18:00:00Z", "environment",
                "observed", "https://agency.example/observation", "a" * 64,
                "operator-declared-not-fetched", "test-license", "public", '{"stage_ft": 1.25}', "b" * 64, "test-operator",
            ),
        )
    journal_db.commit()

    with journal_db.cursor() as cursor:
        with pytest.raises(psycopg2.Error, match="ENVIRONMENTAL_CELL_JOURNAL_APPEND_ONLY"):
            cursor.execute(
                "UPDATE tsm.environmental_cell_journal SET visibility='restricted' WHERE record_id=%s",
                ("integration-record-1",),
            )
    journal_db.rollback()

    with journal_db.cursor() as cursor:
        with pytest.raises(psycopg2.Error, match="ENVIRONMENTAL_CELL_JOURNAL_APPEND_ONLY"):
            cursor.execute(
                "DELETE FROM tsm.environmental_cell_journal WHERE record_id=%s",
                ("integration-record-1",),
            )
    journal_db.rollback()

    with journal_db.cursor() as cursor:
        with pytest.raises(psycopg2.Error, match="ENVIRONMENTAL_CELL_JOURNAL_APPEND_ONLY"):
            cursor.execute("TRUNCATE TABLE tsm.environmental_cell_journal")
    journal_db.rollback()

    with journal_db.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM tsm.environmental_cell_journal WHERE record_id=%s", ("integration-record-1",))
        assert cursor.fetchone()[0] == 1
        cursor.execute("SELECT to_regclass('tsm.environmental_cell_journal_cell_time_idx')")
        assert cursor.fetchone()[0] is not None



@pytest.mark.parametrize(
    "private_key",
    ["dateOfBirth", "ssn", "socialSecurityNumber", "medicalRecordNumber", "location", "coordinates", "parcelId", "licensePlate", "clientIp", "lat", "lon", "lng", "long", "easting", "northing", "geom", "geometry", "wkt", "geojson", "latwgs84", "lonwgs84", "lngwgs84", "longwgs84", "latdeg", "londeg", "lngdeg", "longdeg", "latdecimal", "londecimal", "lngdecimal", "longdecimal"],
)
def test_append_function_rejects_additional_private_aliases(journal_db, private_key):
    cell = h3.latlng_to_cell(38.15, -87.89, 9)
    values = json.dumps({private_key: "must-not-be-public"})
    with journal_db.cursor() as cursor:
        with pytest.raises(psycopg2.Error, match="ENVIRONMENTAL_JOURNAL_PUBLIC_PRIVATE_FIELD"):
            cursor.execute(
                """SELECT appended_record_id
                   FROM tsm.append_environmental_cell_journal(
                     %s,%s,%s::timestamptz,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s
                   )""",
                (
                    "private-alias-" + private_key, cell, "2026-11-28T20:00:00Z",
                    "environment", "observed", "https://agency.example/observation",
                    "e" * 64, "operator-declared-not-fetched", "test-license",
                    "public", values, "f" * 64, "test-operator",
                ),
            )
    journal_db.rollback()


def test_append_function_accepts_environmental_terms_not_personal_aliases(journal_db):
    cell = h3.latlng_to_cell(38.15, -87.89, 9)
    values = json.dumps({
        "surfaceTemperatureC": 12.5,
        "bankfullStageFt": 14.2,
        "minorFloodStage": 17.0,
        "vehicleCount": 3,
        "residentCount": 120,
        "caseType": "screening",
    })
    with journal_db.cursor() as cursor:
        cursor.execute(
            """SELECT appended_record_id
               FROM tsm.append_environmental_cell_journal(
                 %s,%s,%s::timestamptz,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s
               )""",
            (
                "environmental-terms-record", cell, "2026-11-28T21:00:00Z",
                "environment", "derived", "https://agency.example/observation",
                None, "not-applicable", "test-license", "public", values,
                "f" * 64, "test-operator",
            ),
        )
        assert cursor.fetchone()[0] == "environmental-terms-record"
    journal_db.rollback()


def test_reader_is_limited_to_public_view_and_writer_uses_append_function(journal_db):
    with journal_db.cursor() as cursor:
        cursor.execute(
            """
            SELECT
              has_table_privilege('tsm_environmental_journal_reader', 'tsm.environmental_cell_journal', 'SELECT'),
              has_table_privilege('tsm_environmental_journal_reader', 'tsm.environmental_cell_journal_public', 'SELECT'),
              has_table_privilege('tsm_environmental_journal_writer', 'tsm.environmental_cell_journal', 'SELECT'),
              has_table_privilege('tsm_environmental_journal_writer', 'tsm.environmental_cell_journal', 'INSERT'),
              has_function_privilege(
                'tsm_environmental_journal_writer',
                p.oid,
                'EXECUTE'
              ),
              has_table_privilege('tsm_environmental_journal_append_owner', 'tsm.environmental_cell_journal', 'INSERT'),
              has_column_privilege('tsm_environmental_journal_append_owner', 'tsm.environmental_cell_journal', 'record_id', 'SELECT'),
              has_column_privilege('tsm_environmental_journal_append_owner', 'tsm.environmental_cell_journal', 'values_json', 'SELECT'),
              has_schema_privilege('tsm_environmental_journal_append_owner', 'tsm', 'CREATE')
            FROM pg_catalog.pg_proc AS p
            JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
            WHERE n.nspname = 'tsm'
              AND p.proname = 'append_environmental_cell_journal'
            """
        )
        privileges = cursor.fetchone()
    assert privileges == (False, True, False, False, True, True, True, False, False)

    cell = h3.latlng_to_cell(38.15, -87.89, 9)
    with journal_db.cursor() as cursor:
        for record_id, visibility in (
            ("role-public-record", "public"),
            ("role-restricted-record", "restricted"),
        ):
            cursor.execute(
                """INSERT INTO tsm.environmental_cell_journal
                (record_id, cell_id, recorded_at, kind, evidence_class, source_uri,
                 source_sha256, source_hash_verification, source_license, visibility,
                 values_json, payload_sha256, recorded_by)
                VALUES (%s,%s,%s::timestamptz,'environment','observed',
                        'https://agency.example/observation',%s,
                        'operator-declared-not-fetched','test-license',%s,
                        '{"stage_ft":1.25}'::jsonb,%s,'test-operator')""",
                (record_id, cell, "2026-11-28T18:00:00Z", "a" * 64, visibility, "b" * 64),
            )
    journal_db.commit()

    with journal_db.cursor() as cursor:
        cursor.execute("SET ROLE tsm_environmental_journal_reader")
        cursor.execute(
            """SELECT record_id FROM tsm.environmental_cell_journal_public
               WHERE record_id IN ('role-public-record','role-restricted-record')
               ORDER BY record_id"""
        )
        assert [row[0] for row in cursor.fetchall()] == ["role-public-record"]
        with pytest.raises(psycopg2.errors.InsufficientPrivilege):
            cursor.execute("SELECT record_id FROM tsm.environmental_cell_journal")
    journal_db.rollback()

    with journal_db.cursor() as cursor:
        cursor.execute("SET ROLE tsm_environmental_journal_writer")
        cursor.execute(
            """SELECT appended_record_id, appended_ingested_at
               FROM tsm.append_environmental_cell_journal(
                 %s,%s,%s::timestamptz,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s
               )""",
            (
                "role-function-record", cell, "2026-11-28T19:00:00Z",
                "environment", "observed", "https://agency.example/observation",
                "c" * 64, "operator-declared-not-fetched", "test-license",
                "public", '{"stage_ft":1.5}', "d" * 64, "test-operator",
            ),
        )
        row = cursor.fetchone()
        assert row is not None and row[0] == "role-function-record"
        cursor.execute("RESET ROLE")
    journal_db.commit()

    with journal_db.cursor() as cursor:
        cursor.execute("SET ROLE tsm_environmental_journal_writer")
        with pytest.raises(psycopg2.Error, match="ENVIRONMENTAL_JOURNAL_PUBLIC_PRIVATE_FIELD"):
            cursor.execute(
                """SELECT appended_record_id
                   FROM tsm.append_environmental_cell_journal(
                     %s,%s,%s::timestamptz,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s
                   )""",
                (
                    "role-private-field-record", cell, "2026-11-28T20:00:00Z",
                    "environment", "observed", "https://agency.example/observation",
                    "e" * 64, "operator-declared-not-fetched", "test-license",
                    "public", '{"note":"must not be published"}', "f" * 64, "test-operator",
                ),
            )
    journal_db.rollback()



def test_preexisting_journal_group_membership_fails_closed(journal_db):
    """Reader/writer/definer groups must not inherit parent privileges; membership remains prohibited."""
    migration_path = (
        Path(__file__).resolve().parents[2]
        / "database" / "migrations"
        / "20261129_environmental_journal_role_boundary.sql"
    )
    migration_sql = migration_path.read_text(encoding="utf-8")

    for group_role, inherited_privilege in (
        ("tsm_environmental_journal_reader", "SELECT"),
        ("tsm_environmental_journal_writer", "INSERT"),
        ("tsm_environmental_journal_append_owner", "DELETE"),
    ):
        parent_role = "tsm_journal_parent_" + uuid.uuid4().hex
        created = False
        try:
            with journal_db.cursor() as cursor:
                cursor.execute(
                    sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(parent_role))
                )
                created = True
                cursor.execute(
                    sql.SQL("GRANT {} ON TABLE tsm.environmental_cell_journal TO {}").format(
                        sql.SQL(inherited_privilege), sql.Identifier(parent_role)
                    )
                )
                cursor.execute(
                    sql.SQL("GRANT {} TO {}").format(
                        sql.Identifier(parent_role), sql.Identifier(group_role)
                    )
                )
            journal_db.commit()

            with journal_db.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_catalog.has_table_privilege(%s, 'tsm.environmental_cell_journal', %s)",
                    (group_role, inherited_privilege),
                )
                # NOINHERIT prevents a later parent-role grant from leaking into this group.
                assert cursor.fetchone()[0] is False

            with journal_db.cursor() as cursor:
                with pytest.raises(
                    psycopg2.Error,
                    match="ENVIRONMENTAL_JOURNAL_GROUP_ROLE_HAS_INHERITED_MEMBERSHIP",
                ):
                    cursor.execute(migration_sql)
            journal_db.rollback()
        finally:
            journal_db.rollback()
            if created:
                with journal_db.cursor() as cursor:
                    cursor.execute(
                        sql.SQL("REVOKE {} FROM {}").format(
                            sql.Identifier(parent_role), sql.Identifier(group_role)
                        )
                    )
                    cursor.execute(
                        sql.SQL("REVOKE ALL PRIVILEGES ON TABLE tsm.environmental_cell_journal FROM {}").format(
                            sql.Identifier(parent_role)
                        )
                    )
                    cursor.execute(
                        sql.SQL("DROP ROLE {}").format(sql.Identifier(parent_role))
                    )
                journal_db.commit()


def test_public_journal_keyset_cursor_preserves_equal_timestamp_rows(journal_db):
    """Equal timestamps must page by (recorded_at, record_id) without gaps."""
    cell = h3.latlng_to_cell(38.15, -87.89, 9)
    with journal_db.cursor() as cursor:
        for suffix in ("a", "b", "c"):
            cursor.execute(
                """INSERT INTO tsm.environmental_cell_journal
                (record_id, cell_id, recorded_at, kind, evidence_class, source_uri,
                 source_sha256, source_hash_verification, source_license, visibility,
                 values_json, payload_sha256, recorded_by)
                VALUES (%s,%s,%s::timestamptz,'environment','observed',
                        'https://agency.example/observation',%s,
                        'operator-declared-not-fetched','test-license','public',
                        '{}'::jsonb,%s,'test-operator')""",
                ("pagination-" + suffix, cell, "2026-11-28T18:00:00Z", "a" * 64, "b" * 64),
            )
    journal_db.commit()

    read_dsn = psycopg2.extensions.make_dsn(
        os.environ["TSM_TEST_POSTGRES_DSN"],
        dbname=journal_db.info.dbname,
    )
    store = PostgresEnvironmentalJournal(read_dsn=read_dsn, write_dsn="")
    first_page = store.read_public(None, None, None, 2)
    assert [row["recordId"] for row in first_page] == ["pagination-c", "pagination-b"]

    last = first_page[-1]
    second_page = store.read_public(None, last["recordedAt"], last["recordId"], 2)
    assert [row["recordId"] for row in second_page] == ["pagination-a"]
    assert not ({row["recordId"] for row in first_page} & {row["recordId"] for row in second_page})

@pytest.mark.parametrize(
    "source_uri",
    [
        "https://agency.example/observations?api_key=secret",
        "https://user:secret@agency.example/observations",
        "https://agency.example/observations?%61pi_key=secret",
        "javascript:alert(1)",
    ],
)
def test_writer_function_rejects_credential_bearing_or_unsafe_source_uris(journal_db, source_uri):
    """The SQL capability must enforce the URI boundary even when the API is bypassed."""
    cell = h3.latlng_to_cell(38.15, -87.89, 9)
    with journal_db.cursor() as cursor:
        cursor.execute("SET ROLE tsm_environmental_journal_writer")
        with pytest.raises(
            psycopg2.Error,
            match="ENVIRONMENTAL_JOURNAL_SOURCE_URI_INVALID",
        ):
            cursor.execute(
                """SELECT appended_record_id
                   FROM tsm.append_environmental_cell_journal(
                     %s,%s,%s::timestamptz,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s
                   )""",
                (
                    "unsafe-source-uri-" + str(abs(hash(source_uri))),
                    cell,
                    "2026-11-29T12:00:00Z",
                    "environment",
                    "observed",
                    source_uri,
                    "a" * 64,
                    "operator-declared-not-fetched",
                    None,
                    "restricted",
                    "{}",
                    "b" * 64,
                    "test-operator",
                ),
            )
    journal_db.rollback()



@pytest.mark.parametrize(
    "secret_query_key",
    [
        "api_token",
        "auth_token",
        "refresh_token",
        "id_token",
        "session_token",
        "session_id",
        "aws_access_key_id",
        "aws_secret_access_key",
        "private_key",
        "jwt",
    ],
)
def test_append_function_rejects_extended_credential_query_aliases(journal_db, secret_query_key):
    cell = h3.latlng_to_cell(38.15, -87.89, 9)
    record_id = "credential-query-" + secret_query_key.replace("_", "-")
    source_uri = f"https://agency.example/observation?{secret_query_key}=secret"
    with journal_db.cursor() as cursor:
        with pytest.raises(psycopg2.Error, match="ENVIRONMENTAL_JOURNAL_SOURCE_URI_INVALID"):
            cursor.execute(
                """SELECT appended_record_id
                   FROM tsm.append_environmental_cell_journal(
                     %s,%s,%s::timestamptz,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s
                   )""",
                (
                    record_id, cell, "2026-11-29T12:00:00Z", "environment", "observed",
                    source_uri, "e" * 64, "operator-declared-not-fetched", "test-license",
                    "public", "{}", "f" * 64, "test-operator",
                ),
            )
    journal_db.rollback()


def test_append_function_allows_non_secret_oauth_metadata_query_keys(journal_db):
    cell = h3.latlng_to_cell(38.15, -87.89, 9)
    source_uri = "https://agency.example/observation?token_type=Bearer&expires_in=3600"
    with journal_db.cursor() as cursor:
        cursor.execute(
            """SELECT appended_record_id
               FROM tsm.append_environmental_cell_journal(
                 %s,%s,%s::timestamptz,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s
               )""",
            (
                "non-secret-oauth-metadata-query", cell, "2026-11-29T12:00:00Z",
                "environment", "observed", source_uri, "e" * 64,
                "operator-declared-not-fetched", "test-license", "public", "{}",
                "f" * 64, "test-operator",
            ),
        )
        assert cursor.fetchone()[0] == "non-secret-oauth-metadata-query"
    journal_db.rollback()


def test_append_function_rejects_non_ascii_public_key_confusables(journal_db):
    """The SECURITY DEFINER capability must reject homoglyph key bypasses."""
    cell = h3.latlng_to_cell(38.15, -87.89, 9)
    values_json = json.dumps({"p\u0430ssword": "must-not-be-public"}, ensure_ascii=False)
    with journal_db.cursor() as cursor:
        with pytest.raises(psycopg2.Error, match="ENVIRONMENTAL_JOURNAL_PUBLIC_KEY_NOT_ASCII"):
            cursor.execute(
                """SELECT appended_record_id
                   FROM tsm.append_environmental_cell_journal(
                     %s,%s,%s::timestamptz,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s
                   )""",
                (
                    "public-key-confusable-cyrillic-a", cell, "2026-11-29T12:00:00Z",
                    "environment", "observed", "https://agency.example/observation",
                    "a" * 64, "operator-declared-not-fetched", "test-license", "public",
                    values_json, "b" * 64, "test-operator",
                ),
            )
    journal_db.rollback()
