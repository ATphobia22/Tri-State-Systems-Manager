"""Static safety contracts for the engineering knowledge database."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


class EngineeringKnowledgeDatabaseContractTests(unittest.TestCase):
    def test_migration_is_append_only_and_revokes_public(self):
        sql = (ROOT / "database/migrations/100_engineering_knowledge_registry.sql").read_text()
        for token in (
            "engineering_knowledge_records", "engineering_knowledge_sources",
            "engineering_knowledge_review_events", "record_sha256",
            "source_snapshot_sha256", "BEFORE UPDATE OR DELETE",
            "REVOKE ALL ON SCHEMA tsm_knowledge FROM PUBLIC",
            "ON DELETE RESTRICT", "pe_authorized_issue",
        ):
            with self.subTest(token=token):
                self.assertIn(token, sql)

    def test_importer_fails_closed_without_dsn_and_never_updates_rows(self):
        source = (ROOT / "scripts/engineering/import_authority_register.py").read_text()
        self.assertIn("TSM_POSTGRES_DSN", source)
        self.assertIn("ON CONFLICT (source_key, version) DO NOTHING", source)
        self.assertNotIn("DO UPDATE SET", source)
        self.assertIn("immutable source conflict", source)
        self.assertIn("engineering_knowledge_records", source)
        self.assertIn("engineering_knowledge_source_links", source)
        self.assertIn("immutable knowledge record conflict", source)
        self.assertIn("validate_knowledge_record", source)

    def test_register_is_machine_readable_and_explicit_about_status(self):
        import json
        register = json.loads((ROOT / "data/engineering/knowledge/authority-register-v1.json").read_text())
        self.assertEqual(register["status"], "INITIAL_RESEARCH_REGISTER_NOT_PROJECT_COMPLIANCE_CERTIFICATION")
        self.assertGreaterEqual(len(register["sources"]), 10)
        self.assertTrue(all(source["url"].startswith("https://") for source in register["sources"]))
        migration = (ROOT / "database/migrations/100_engineering_knowledge_registry.sql").read_text()
        for source in register["sources"]:
            self.assertIn(source["review_status"], migration)
        record = json.loads((ROOT / "data/engineering/knowledge/records/TSM-ENG-GOV-001-v1.json").read_text())
        self.assertEqual(record["status"], "draft")
        self.assertTrue(all(item["source_key"] in {s["id"] for s in register["sources"]} for item in record["sources"]))


if __name__ == "__main__":
    unittest.main()
