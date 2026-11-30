#!/usr/bin/env python3
"""Validate and append the TSM authority register to PostgreSQL.

Requires TSM_POSTGRES_DSN. Existing records are never overwritten: a key/version
collision with different canonical content fails closed. The database migration
must be applied first with scripts/run_migrations.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import Json

NAMESPACE = uuid.UUID("6f56b0c2-01b0-4e74-bce9-cb87a8e2b96e")
REQUIRED = {"id", "authority", "title", "edition", "url", "applicability", "limitations", "review_status", "checked"}


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def validate_register(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or payload.get("schema_version") != "1.0.0":
        raise ValueError("authority register must be an object with schema_version 1.0.0")
    rows = payload.get("sources")
    if not isinstance(rows, list) or not rows:
        raise ValueError("authority register must contain a non-empty sources array")
    seen: set[str] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or not REQUIRED.issubset(row):
            raise ValueError(f"sources[{index}] is missing required fields")
        if row["id"] in seen:
            raise ValueError(f"duplicate source id: {row['id']}")
        seen.add(row["id"])
        if not str(row["url"]).startswith("https://"):
            raise ValueError(f"sources[{index}] URL must use HTTPS")
        if not row["authority"] or not row["title"] or not row["edition"]:
            raise ValueError(f"sources[{index}] authority/title/edition must be non-empty")
        if not isinstance(row["limitations"], list):
            raise ValueError(f"sources[{index}] limitations must be an array")
        if not isinstance(row["checked"], str) or len(row["checked"]) != 10:
            raise ValueError(f"sources[{index}] checked must be an ISO date")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--register", type=Path, default=Path("data/engineering/knowledge/authority-register-v1.json"))
    args = parser.parse_args()
    dsn = os.environ.get("TSM_POSTGRES_DSN", "").strip()
    if not dsn:
        raise SystemExit("ERROR: TSM_POSTGRES_DSN is required; no default DSN is configured")
    raw = args.register.read_bytes()
    payload = json.loads(raw)
    rows = validate_register(payload)
    snapshot_hash = sha256(raw)
    inserted = 0
    with psycopg2.connect(dsn) as connection:
        with connection.cursor() as cursor:
            for row in rows:
                version = 1
                source_id = uuid.uuid5(NAMESPACE, f"{row['id']}:{row['edition']}:{version}")
                record_hash = sha256(canonical_bytes(row))
                cursor.execute(
                    """
                    INSERT INTO tsm_knowledge.engineering_knowledge_sources (
                        source_id, source_key, version, authority, title, canonical_uri,
                        edition_or_revision, source_classification, applicability,
                        limitations, review_status, source_content_sha256,
                        register_record_sha256, checked_at
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (source_key, version) DO NOTHING
                    RETURNING source_id
                    """,
                    (
                        str(source_id), row["id"], version, row["authority"], row["title"],
                        row["url"], row["edition"], row.get("classification", "unspecified"),
                        row["applicability"], Json(row["limitations"]), row["review_status"],
                        row.get("content_sha256"), record_hash, row["checked"]
                    ),
                )
                inserted_id = cursor.fetchone()
                if inserted_id:
                    inserted += 1
                    continue
                cursor.execute(
                    """SELECT source_id, register_record_sha256
                       FROM tsm_knowledge.engineering_knowledge_sources
                       WHERE source_key=%s AND version=%s""",
                    (row["id"], version),
                )
                existing = cursor.fetchone()
                if not existing or str(existing[0]) != str(source_id) or existing[1].strip() != record_hash:
                    raise ValueError(f"immutable source conflict for {row['id']} version {version}")
    print(json.dumps({"status": "APPENDED_OR_ALREADY_IDENTICAL", "source_count": len(rows),
                      "inserted": inserted, "register_sha256": snapshot_hash}, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
