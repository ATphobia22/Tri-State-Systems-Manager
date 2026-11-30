#!/usr/bin/env python3
"""Validate and append the checked-in TSM source/fabric/pipeline registry.

Requires TSM_POSTGRES_DSN. Apply database/migrations/101_tsm_data_fabric_pipeline_catalog.sql
with the canonical migration runner before importing. This importer is offline:
it never calls source endpoints or upgrades verification/authority states.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

import jsonschema
import psycopg2
from psycopg2.extras import Json

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REGISTRY = ROOT / "data/registries/tsm-data-fabric-pipeline-registry-v1.json"
DEFAULT_SCHEMA = ROOT / "data/schemas/tsm-data-fabric-pipeline-registry-v1.schema.json"


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def read_and_validate(registry_path: Path, schema_path: Path) -> tuple[dict[str, Any], bytes]:
    raw = registry_path.read_bytes()
    payload = json.loads(raw)
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    errors = sorted(jsonschema.Draft202012Validator(schema).iter_errors(payload), key=lambda e: list(e.path))
    if errors:
        rendered = "; ".join(f"{'/'.join(map(str, error.path)) or '$'}: {error.message}" for error in errors[:20])
        raise ValueError(f"registry schema validation failed: {rendered}")
    return payload, raw


def validate_references(payload: dict[str, Any]) -> None:
    source_ids = [row["source_id"] for row in payload["source_records"]]
    if len(source_ids) != len(set(source_ids)):
        raise ValueError("duplicate source_id in source_records")
    sources = set(source_ids)
    fabric_ids = [row["fabric_id"] for row in payload["fabrics"]]
    if len(fabric_ids) != len(set(fabric_ids)):
        raise ValueError("duplicate fabric_id in fabrics")
    for fabric in payload["fabrics"]:
        missing = set(fabric["source_ids"]) - sources
        if missing:
            raise ValueError(f"fabric {fabric['fabric_id']} references unknown sources: {sorted(missing)}")
    workflow_paths = [row["workflow_path"] for row in payload["workflow_inventory"]]
    if len(workflow_paths) != len(set(workflow_paths)):
        raise ValueError("duplicate workflow_path")
    entrypoint_paths = [row["path"] for row in payload["entrypoint_inventory"]]
    if len(entrypoint_paths) != len(set(entrypoint_paths)):
        raise ValueError("duplicate entrypoint path")
    for row in payload["source_records"]:
        uri = row["canonical_uri"]
        if uri is not None and not uri.startswith("https://"):
            raise ValueError(f"source {row['source_id']} has a non-HTTPS canonical URI")
        if row["authority_class"] not in {
            "CONTROLLED_FIELD", "OFFICIAL_GOVERNMENT", "AUTHORITATIVE_SCIENTIFIC",
            "PROJECT_CURATED", "SECONDARY", "DISCOVERY_ONLY", "INFORMATIONAL_ONLY",
        }:
            raise ValueError(f"source {row['source_id']} has an unsupported authority class")
    if payload["scope"]["workflow_inventory_count"] != len(payload["workflow_inventory"]):
        raise ValueError("workflow inventory count does not match its rows")
    if payload["scope"]["entrypoint_inventory_count"] != len(payload["entrypoint_inventory"]):
        raise ValueError("entrypoint inventory count does not match its rows")
    if payload["scope"]["source_record_count"] != len(payload["source_records"]):
        raise ValueError("source record count does not match its rows")


def insert_immutable(cursor: Any, statement: str, params: tuple[Any, ...], select_statement: str,
                     select_params: tuple[Any, ...], expected_hash: str, label: str) -> bool:
    cursor.execute(statement, params)
    inserted = cursor.fetchone()
    if inserted:
        return True
    cursor.execute(select_statement, select_params)
    existing = cursor.fetchone()
    if not existing or str(existing[0]).strip() != expected_hash:
        raise ValueError(f"immutable catalog conflict: {label}")
    return False


def import_registry(payload: dict[str, Any], raw: bytes, dsn: str) -> dict[str, Any]:
    snapshot_hash = sha256(raw)
    inserted = {"sources": 0, "fabrics": 0, "fabric_bindings": 0, "pipelines": 0, "standards": 0}
    with psycopg2.connect(dsn) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """INSERT INTO tsm_catalog.registry_releases
                   (registry_sha256, registry_version, source_count, fabric_count, workflow_count, entrypoint_count)
                   VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (registry_sha256) DO NOTHING
                   RETURNING registry_sha256""",
                (snapshot_hash, payload["version"], len(payload["source_records"]), len(payload["fabrics"]),
                 len(payload["workflow_inventory"]), len(payload["entrypoint_inventory"])),
            )
            release = cursor.fetchone()
            if not release:
                cursor.execute(
                    "SELECT registry_version, source_count, fabric_count, workflow_count, entrypoint_count "
                    "FROM tsm_catalog.registry_releases WHERE registry_sha256=%s",
                    (snapshot_hash,),
                )
                expected = (payload["version"], len(payload["source_records"]), len(payload["fabrics"]),
                            len(payload["workflow_inventory"]), len(payload["entrypoint_inventory"]))
                if cursor.fetchone() != expected:
                    raise ValueError("immutable registry release metadata conflict")

            for row in payload["source_records"]:
                record_hash = sha256(canonical_bytes(row))
                params = (
                    row["source_id"], row["record_version"], row["publisher"], row["title"], row["canonical_uri"],
                    row["authority_class"], row["verification_status"], row["data_domain"],
                    row["access_protocol"], row["query_profile"], row.get("known_parameters", []),
                    row.get("source_registry_ref", ""), Json(row["limitations"]), Json(row),
                    record_hash, snapshot_hash,
                )
                did_insert = insert_immutable(
                    cursor,
                    """INSERT INTO tsm_catalog.source_registry
                       (source_id,version,publisher,title,canonical_uri,authority_class,verification_status,
                        data_domain,access_protocol,query_profile,known_parameters,source_registry_ref,
                        limitations,record_body,record_sha256,registry_snapshot_sha256)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (source_id,version) DO NOTHING RETURNING record_sha256""",
                    params,
                    "SELECT record_sha256 FROM tsm_catalog.source_registry WHERE source_id=%s AND version=%s",
                    (row["source_id"], row["record_version"]), record_hash, f"source {row['source_id']}",
                )
                inserted["sources"] += int(did_insert)

            source_versions = {row["source_id"]: row["record_version"] for row in payload["source_records"]}
            for row in payload["fabrics"]:
                record_hash = sha256(canonical_bytes(row))
                did_insert = insert_immutable(
                    cursor,
                    """INSERT INTO tsm_catalog.data_fabrics
                       (fabric_id,version,domain,title,required_controls,record_body,record_sha256,registry_snapshot_sha256)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (fabric_id,version) DO NOTHING RETURNING record_sha256""",
                    (row["fabric_id"], row["record_version"], row["domain"], row["title"], Json(row["required_controls"]),
                     Json(row), record_hash, snapshot_hash),
                    "SELECT record_sha256 FROM tsm_catalog.data_fabrics WHERE fabric_id=%s AND version=%s",
                    (row["fabric_id"], row["record_version"]), record_hash, f"fabric {row['fabric_id']}",
                )
                inserted["fabrics"] += int(did_insert)
                for source_id in row["source_ids"]:
                    cursor.execute(
                        """INSERT INTO tsm_catalog.fabric_source_bindings
                           (fabric_id,fabric_version,source_id,source_version,relationship)
                           VALUES (%s,%s,%s,%s,'supporting') ON CONFLICT DO NOTHING
                           RETURNING fabric_id""",
                        (row["fabric_id"], row["record_version"], source_id, source_versions[source_id]),
                    )
                    inserted["fabric_bindings"] += int(cursor.fetchone() is not None)

            pipeline_rows = [
                (row, "workflow", row["workflow_path"])
                for row in payload["workflow_inventory"]
            ] + [
                (row, "entrypoint", row["path"])
                for row in payload["entrypoint_inventory"]
            ]
            for row, kind, path_value in pipeline_rows:
                record_hash = sha256(canonical_bytes(row))
                pipeline_id = row["pipeline_id"] if kind == "workflow" else row["entrypoint_id"]
                did_insert = insert_immutable(
                    cursor,
                    """INSERT INTO tsm_catalog.pipeline_definitions
                       (pipeline_id,version,inventory_kind,path,domain,review_status,execution_status,
                        source_ids,contract_refs,notes,record_body,record_sha256,registry_snapshot_sha256)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (pipeline_id,version,inventory_kind) DO NOTHING RETURNING record_sha256""",
                    (pipeline_id, row["record_version"], kind, path_value, row["domain"], row["review_status"],
                     row["execution_status"], row.get("source_ids", []), row.get("contract_refs", []),
                     row.get("notes", ""), Json(row), record_hash, snapshot_hash),
                    "SELECT record_sha256 FROM tsm_catalog.pipeline_definitions "
                    "WHERE pipeline_id=%s AND version=%s AND inventory_kind=%s",
                    (pipeline_id, row["record_version"], kind), record_hash, f"{kind} {path_value}",
                )
                inserted["pipelines"] += int(did_insert)

            for row in payload["standards"]:
                record_hash = sha256(canonical_bytes(row))
                did_insert = insert_immutable(
                    cursor,
                    """INSERT INTO tsm_catalog.standards_registry
                       (standard_id,version,title,edition,lifecycle_status,reference_uri,usage,
                        conformance_claim,record_body,record_sha256,registry_snapshot_sha256)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,'NOT_ASSERTED',%s,%s,%s)
                       ON CONFLICT (standard_id,version) DO NOTHING RETURNING record_sha256""",
                    (row["standard_id"], row["record_version"], row["title"], row["edition"], row["status"],
                     row["reference_uri"], Json(row.get("usage", [])), Json(row), record_hash, snapshot_hash),
                    "SELECT record_sha256 FROM tsm_catalog.standards_registry WHERE standard_id=%s AND version=%s",
                    (row["standard_id"], row["record_version"]), record_hash, f"standard {row['standard_id']}",
                )
                inserted["standards"] += int(did_insert)

    return {
        "status": "APPENDED_OR_IDENTICAL",
        "registry_sha256": snapshot_hash,
        "registry_version": payload["version"],
        "counts": inserted,
        "workflow_execution_status": payload["scope"]["workflow_execution_status"],
        "certification_claim": "NONE",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    args = parser.parse_args()
    dsn = os.environ.get("TSM_POSTGRES_DSN", "").strip()
    if not dsn:
        raise SystemExit("ERROR: TSM_POSTGRES_DSN is required; no default DSN is configured")
    payload, raw = read_and_validate(args.registry, args.schema)
    validate_references(payload)
    print(json.dumps(import_registry(payload, raw, dsn), sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError, jsonschema.SchemaError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
