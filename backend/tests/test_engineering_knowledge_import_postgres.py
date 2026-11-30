"""Real PostgreSQL integration test for the TSM engineering knowledge registry."""
from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

import psycopg2
from psycopg2 import errors

ROOT = Path(__file__).resolve().parents[2]
DSN = os.environ.get("TSM_POSTGRES_DSN", "").strip()


def test_authority_register_import_is_idempotent_and_append_only():
    if not DSN:
        raise unittest.SkipTest("TSM_POSTGRES_DSN is not configured; PostgreSQL integration is exercised by the dedicated migration workflow")
    register = json.loads((ROOT / "data/engineering/knowledge/authority-register-v1.json").read_text())
    expected_sources = len(register["sources"])
    record = json.loads((ROOT / "data/engineering/knowledge/records/TSM-ENG-GOV-001-v1.json").read_text())
    expected_links = len(record["sources"])

    with psycopg2.connect(DSN) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM tsm_knowledge.engineering_knowledge_sources")
            assert cursor.fetchone()[0] == expected_sources
            cursor.execute("SELECT count(*) FROM tsm_knowledge.engineering_knowledge_records")
            assert cursor.fetchone()[0] == 1
            cursor.execute("SELECT count(*) FROM tsm_knowledge.engineering_knowledge_source_links")
            assert cursor.fetchone()[0] == expected_links
            cursor.execute(
                """SELECT lifecycle_status, evidence_class, length(record_sha256),
                          length(source_snapshot_sha256)
                   FROM tsm_knowledge.engineering_knowledge_records
                   WHERE record_key=%s AND version=%s""",
                (record["record_id"], record["version"]),
            )
            row = cursor.fetchone()
            assert row == ("draft", "derived", 64, 64)

            cursor.execute("SAVEPOINT immutable_update")
            try:
                cursor.execute(
                    "UPDATE tsm_knowledge.engineering_knowledge_sources SET title='tampered' WHERE source_key=%s",
                    (register["sources"][0]["id"],),
                )
                raise AssertionError("source UPDATE unexpectedly succeeded")
            except errors.RaiseException:
                cursor.execute("ROLLBACK TO SAVEPOINT immutable_update")
            cursor.execute("RELEASE SAVEPOINT immutable_update")

            cursor.execute("SAVEPOINT immutable_delete")
            try:
                cursor.execute(
                    "DELETE FROM tsm_knowledge.engineering_knowledge_records WHERE record_key=%s",
                    (record["record_id"],),
                )
                raise AssertionError("record DELETE unexpectedly succeeded")
            except errors.RaiseException:
                cursor.execute("ROLLBACK TO SAVEPOINT immutable_delete")
            cursor.execute("RELEASE SAVEPOINT immutable_delete")

            cursor.execute("SELECT count(*) FROM tsm_knowledge.engineering_knowledge_records")
            assert cursor.fetchone()[0] == 1


if __name__ == "__main__":
    test_authority_register_import_is_idempotent_and_append_only()
    print("engineering knowledge PostgreSQL integration: PASS")
