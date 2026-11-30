#!/usr/bin/env python3
import argparse, hashlib, json
from datetime import datetime, timezone
from pathlib import Path

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+", type=Path)
    ap.add_argument("--actor", default="system")
    ap.add_argument("--event-type", default="ingest")
    ap.add_argument("--log", type=Path, default=Path("data/provenance/events.jsonl"))
    args = ap.parse_args()
    args.log.parent.mkdir(parents=True, exist_ok=True)
    for p in args.paths:
        digest = sha256_file(p)
        event = {"event_type": args.event_type, "path": str(p), "sha256": digest,
                 "bytes": p.stat().st_size, "actor": args.actor,
                 "ts": datetime.now(timezone.utc).isoformat(), "pe_signed": False}
        with args.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, sort_keys=True) + "\n")
        print(f"{digest}  {p}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
