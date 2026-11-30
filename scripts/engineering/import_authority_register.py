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


def validate_knowledge_record(record: Any, registered_source_keys: set[str]) -> None:
    required = {"record_id", "title", "version", "discipline", "classification", "status",
                "claim_or_method", "applicability", "sources", "limitations", "validation", "review"}
    if not isinstance(record, dict) or not required.issubset(record):
        raise ValueError("knowledge record is missing required fields")
    if not str(record["record_id"]).startswith("TSM-"):
        raise ValueError("knowledge record ID must use the TSM namespace")
    if not isinstance(record["version"], str) or len(record["version"].split(".")) != 3:
        raise ValueError("knowledge record version must be semantic X.Y.Z")
    if record["classification"] not in {"law_regulation", "adopted_code", "agency_specification",
        "agency_guidance", "consensus_standard", "peer_reviewed_research",
        "software_documentation", "internal_policy", "derived_method"}:
        raise ValueError("knowledge record classification is unsupported")
    if record["status"] not in {"research", "draft", "technically_checked",
        "pe_review_pending", "authorized_issue", "superseded", "rejected"}:
        raise ValueError("knowledge record lifecycle status is unsupported")
    if not isinstance(record["sources"], list) or not record["sources"]:
        raise ValueError("knowledge record must cite at least one registered source")
    for source in record["sources"]:
        key = source.get("source_key") if isinstance(source, dict) else None
        if key not in registered_source_keys:
            raise ValueError(f"knowledge record references unknown source key {key!r}")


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
    record_path = Path("data/engineering/knowledge/records/TSM-ENG-GOV-001-v1.json")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    validate_knowledge_record(record, {row["id"] for row in rows})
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
            record_key = record["record_id"]
            record_version = int(record["version"].split(".")[0])
            record_id = uuid.uuid5(NAMESPACE, f"{record_key}:{record_version}")
            record_hash = sha256(canonical_bytes(record))
            cursor.execute(
                """
                INSERT INTO tsm_knowledge.engineering_knowledge_records (
                    record_id, record_key, version, title, discipline, classification,
                    lifecycle_status, evidence_class, record_body, record_sha256,
                    source_snapshot_sha256
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (record_key, version) DO NOTHING
                RETURNING record_id
                """,
                (str(record_id), record_key, record_version, record["title"],
                 record["discipline"], record["classification"], record["status"],
                 "derived", Json(record), record_hash, snapshot_hash),
            )
            inserted_record = cursor.fetchone()
            if not inserted_record:
                cursor.execute(
                    """SELECT record_id, record_sha256, source_snapshot_sha256
                       FROM tsm_knowledge.engineering_knowledge_records
                       WHERE record_key=%s AND version=%s""",
                    (record_key, record_version),
                )
                existing_record = cursor.fetchone()
                if (not existing_record or str(existing_record[0]) != str(record_id)
                    or existing_record[1].strip() != record_hash
                    or existing_record[2].strip() != snapshot_hash):
                    raise ValueError(f"immutable knowledge record conflict for {record_key} version {record_version}")
            for source in record["sources"]:
                cursor.execute(
                    """SELECT source_id FROM tsm_knowledge.engineering_knowledge_sources
                       WHERE source_key=%s AND version=1""",
                    (source["source_key"],),
                )
                linked = cursor.fetchone()
                if not linked:
                    raise ValueError(f"knowledge record references unregistered source {source['source_key']}")
                cursor.execute(
                    """INSERT INTO tsm_knowledge.engineering_knowledge_source_links
                       (record_id, source_id, relationship)
                       VALUES (%s,%s,'supports') ON CONFLICT DO NOTHING""",
                    (str(record_id), str(linked[0])),
                )
    print(json.dumps({"status": "APPENDED_OR_ALREADY_IDENTICAL", "source_count": len(rows),
                      "source_inserted": inserted, "knowledge_record": record_key,
                      "knowledge_record_sha256": record_hash, "register_sha256": snapshot_hash}, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
