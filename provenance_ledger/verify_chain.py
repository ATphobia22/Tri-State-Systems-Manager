#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from provenance_ledger.merkle_ledger import MerkleProvenanceLedger


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify TSM Merkle provenance ledger integrity.")
    parser.add_argument(
        "--ledger",
        type=Path,
        default=Path("provenance_ledger/tsm_merkle_ledger.jsonl"),
        help="Path to append-only JSONL Merkle ledger.",
    )
    parser.add_argument("--log", type=Path, default=None, help="Legacy event log path.")
    parser.add_argument("--rehash-files", action="store_true")
    args = parser.parse_args()

    if args.log is not None:
        if not args.log.is_file():
            print("PROVENANCE_CHAIN_EMPTY")
            return 0
        errors = n = 0
        for line in args.log.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            ev = json.loads(line)
            n += 1
            if len(ev.get("sha256", "")) != 64:
                errors += 1
                continue
            if args.rehash_files and "path" in ev:
                p = Path(ev["path"])
                if p.is_file() and sha256_file(p) != ev["sha256"]:
                    errors += 1
        if errors:
            print(f"fail-closed: {errors} errors", file=sys.stderr)
            return 1
        print(f"PROVENANCE_CHAIN_OK events={n}")
        return 0

    ledger = MerkleProvenanceLedger(args.ledger)
    ok, message = ledger.verify_integrity()
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
