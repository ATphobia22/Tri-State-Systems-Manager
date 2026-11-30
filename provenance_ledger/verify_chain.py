#!/usr/bin/env python3
import argparse, hashlib, json, sys
from pathlib import Path

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", type=Path, default=Path("data/provenance/events.jsonl"))
    ap.add_argument("--rehash-files", action="store_true")
    args = ap.parse_args()
    if not args.log.is_file():
        print("PROVENANCE_CHAIN_EMPTY"); return 0
    errors = n = 0
    for line in args.log.read_text(encoding="utf-8").splitlines():
        if not line.strip(): continue
        ev = json.loads(line); n += 1
        if len(ev.get("sha256", "")) != 64:
            errors += 1; continue
        if args.rehash_files and "path" in ev:
            p = Path(ev["path"])
            if p.is_file() and sha256_file(p) != ev["sha256"]:
                errors += 1
    if errors:
        print(f"fail-closed: {errors} errors", file=sys.stderr); return 1
    print(f"PROVENANCE_CHAIN_OK events={n}"); return 0

if __name__ == "__main__":
    raise SystemExit(main())
