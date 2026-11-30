"""Static and schema tests for the TSM source/fabric/pipeline catalog."""
from __future__ import annotations

import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = ROOT / "data/registries/tsm-data-fabric-pipeline-registry-v1.json"
SCHEMA_PATH = ROOT / "data/schemas/tsm-data-fabric-pipeline-registry-v1.schema.json"
MIGRATION_PATH = ROOT / "database/migrations/101_tsm_data_fabric_pipeline_catalog.sql"
IMPORTER_PATH = ROOT / "scripts/catalog/import_data_fabric_pipeline_registry.py"


def load_registry():
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.Draft202012Validator(schema).validate(registry)
    return registry


def escape_like_literal(value: str) -> str:
    """Match the PostgreSQL catalog function's literal wildcard escaping."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def test_registry_matches_its_json_schema_and_inventory_counts():
    registry = load_registry()
    assert registry["scope"]["workflow_inventory_count"] == len(registry["workflow_inventory"])
    assert registry["scope"]["entrypoint_inventory_count"] == len(registry["entrypoint_inventory"])
    assert registry["scope"]["source_record_count"] == len(registry["source_records"])
    assert registry["scope"]["workflow_execution_status"] == "NOT_ASSERTED"


def test_source_and_fabric_references_are_resolvable():
    registry = load_registry()
    source_ids = {row["source_id"] for row in registry["source_records"]}
    assert len(source_ids) == len(registry["source_records"])
    for fabric in registry["fabrics"]:
        assert set(fabric["source_ids"]).issubset(source_ids)
        assert fabric["required_controls"]


def test_workflow_and_entrypoint_inventory_is_unique_and_not_misrepresented_as_run():
    registry = load_registry()
    workflows = registry["workflow_inventory"]
    entrypoints = registry["entrypoint_inventory"]
    assert len({row["workflow_path"] for row in workflows}) == len(workflows)
    assert len({row["path"] for row in entrypoints}) == len(entrypoints)
    assert all(row["review_status"] == "NOT_REVIEWED" for row in workflows + entrypoints)
    assert all(row["execution_status"] == "NOT_ASSERTED" for row in workflows + entrypoints)
    assert all(not row["source_ids"] for row in workflows + entrypoints)


def test_like_wildcards_are_escaped_when_searching_literal_source_names():
    assert escape_like_literal("USGS 3DEP") == "USGS 3DEP"
    assert escape_like_literal("100% DEM") == r"100\% DEM"
    assert escape_like_literal("road_name") == r"road\_name"
    assert escape_like_literal(r"C:\data\tiles") == r"C:\\data\\tiles"


def test_migration_exposes_only_bounded_literal_search_modes():
    sql = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "tsm_catalog.escape_like_literal" in sql
    assert "tsm_catalog.search_sources" in sql
    assert "('exact','prefix','contains')" in sql
    assert "ILIKE" in sql
    assert "BEFORE UPDATE OR DELETE" in sql
    assert "BEFORE TRUNCATE" in sql
    assert "REVOKE ALL ON SCHEMA tsm_catalog FROM PUBLIC" in sql


def test_importer_requires_explicit_dsn_and_never_overwrites_records():
    source = IMPORTER_PATH.read_text(encoding="utf-8")
    assert 'os.environ.get("TSM_POSTGRES_DSN", "").strip()' in source
    assert "ON CONFLICT (source_id,version) DO NOTHING" in source
    assert "immutable catalog conflict" in source
    assert "jsonschema.Draft202012Validator" in source
    assert "requests" not in source
    assert "urllib" not in source
