"""Disposable PostgreSQL integration tests for migration 101 and catalog search."""
from __future__ import annotations

import os
from pathlib import Path

import psycopg2
import pytest

ROOT = Path(__file__).resolve().parents[2]
DSN = os.environ.get("TSM_TEST_POSTGRES_DSN", "").strip()
MIGRATION = ROOT / "database/migrations/101_tsm_data_fabric_pipeline_catalog.sql"


@pytest.fixture(scope="module")
def catalog_connection():
    if not DSN:
        pytest.skip("TSM_TEST_POSTGRES_DSN is not configured; dedicated workflow runs this test with disposable PostgreSQL")
    connection = psycopg2.connect(DSN)
    try:
        with connection.cursor() as cursor:
            cursor.execute(MIGRATION.read_text(encoding="utf-8"))
        connection.commit()
        yield connection
    finally:
        connection.close()


def test_literal_percent_and_underscore_do_not_expand_to_wildcards(catalog_connection):
    with catalog_connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM tsm_catalog.search_sources(%s, %s)", ("%", "contains"))
        percent_matches = cursor.fetchone()[0]
        cursor.execute("SELECT count(*) FROM tsm_catalog.search_sources(%s, %s)", ("_", "contains"))
        underscore_matches = cursor.fetchone()[0]
        cursor.execute("SELECT count(*) FROM tsm_catalog.source_registry")
        total_sources = cursor.fetchone()[0]
    assert percent_matches == 0
    assert 0 < underscore_matches < total_sources


def test_prefix_and_contains_modes_return_expected_sources(catalog_connection):
    with catalog_connection.cursor() as cursor:
        cursor.execute("SELECT source_id FROM tsm_catalog.search_sources(%s, %s)", ("usgs", "prefix"))
        prefix_ids = {row[0] for row in cursor.fetchall()}
        cursor.execute("SELECT source_id FROM tsm_catalog.search_sources(%s, %s)", ("USGS", "contains"))
        contains_ids = {row[0] for row in cursor.fetchall()}
    assert "usgs-tnm-access" in prefix_ids
    assert "usgs-waterdata-apis" in prefix_ids
    assert prefix_ids.issubset(contains_ids)


def test_match_mode_is_allow_listed(catalog_connection):
    with catalog_connection.cursor() as cursor:
        with pytest.raises(psycopg2.Error, match="TSM_CATALOG_MATCH_MODE_INVALID"):
            cursor.execute("SELECT * FROM tsm_catalog.search_sources(%s, %s)", ("usgs", "regex"))
    catalog_connection.rollback()
