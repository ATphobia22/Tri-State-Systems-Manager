"""PostgreSQL integration for the append-only H3 journal migration.

Uses a disposable database only when TSM_TEST_POSTGRES_DSN is explicitly set.
No existing database or schema is dropped or modified.
"""
from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path

import h3
import psycopg2
from psycopg2 import sql
import pytest

from scripts.run_migrations import run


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
        source = Path(__file__).resolve().parents[2] / "database" / "migrations" / "20261128_environmental_cell_journal.sql"
        shutil.copyfile(source, migrations / source.name)
        run(connection, migrations, applier="environmental-journal-test")
        yield connection
    finally:
        connection.close()
        with admin.cursor() as cursor:
            cursor.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
        admin.close()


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
