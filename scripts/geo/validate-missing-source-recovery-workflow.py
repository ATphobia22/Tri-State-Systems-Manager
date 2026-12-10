from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_PATH = ROOT / ".github" / "workflows" / "missing-source-recovery.yml"


def validate_recovery_workflow() -> None:
    source = WORKFLOW_PATH.read_text(encoding="utf-8")
    contracts = {
        "actions read permission": r"(?m)^permissions:\s*\n\s+actions:\s*read\s*\n\s+contents:\s*read\s*$",
        "upload step identity": r"(?m)^\s+id:\s*upload-recovery-artifact\s*$",
        "immutable artifact ID output": r"(?m)^\s+artifact-ids:\s*\$\{\{\s*steps\.upload-recovery-artifact\.outputs\.artifact-id\s*\}\}\s*$",
        "GitHub token for artifact lookup": r"(?m)^\s+github-token:\s*\$\{\{\s*github\.token\s*\}\}\s*$",
        "explicit artifact repository": r"(?m)^\s+repository:\s*\$\{\{\s*github\.repository\s*\}\}\s*$",
        "explicit source run ID": r"(?m)^\s+run-id:\s*\$\{\{\s*github\.run_id\s*\}\}\s*$",
    }
    missing = [name for name, pattern in contracts.items() if re.search(pattern, source) is None]
    if missing:
        raise SystemExit("Missing source-recovery workflow contracts: " + ", ".join(missing))
    print("Missing-source recovery workflow artifact contract: PASS")


if __name__ == "__main__":
    validate_recovery_workflow()
