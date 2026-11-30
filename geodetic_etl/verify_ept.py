#!/usr/bin/env python3
import argparse, json, sys, urllib.error, urllib.request
from pathlib import Path
BASE = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public"

def head_ept(project: str, timeout: float = 15.0):
    url = f"{BASE}/{project}/ept.json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=timeout) as resp:
            return int(resp.status), len(resp.read())
    except urllib.error.HTTPError as e:
        return int(e.code), None
    except Exception:
        return 0, None

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=Path("data/counties/tri_state_counties.json"))
    args = ap.parse_args()
    data = json.loads(args.manifest.read_text(encoding="utf-8"))
    failed = 0
    for county in data["counties"]:
        projects = county.get("ept_projects") or []
        if not projects:
            print(f"UNAVAILABLE  {county['fips']} {county['name']}")
            continue
        for proj in projects:
            name = proj["name"] if isinstance(proj, dict) else proj
            code, nbytes = head_ept(name)
            ok = code == 200
            print(f"{'OK' if ok else 'FAIL'} {code}  {county['fips']}  {name}  bytes={nbytes}")
            if not ok:
                failed += 1
    if failed:
        print(f"fail-closed: {failed} EPT failures", file=sys.stderr)
        return 1
    print("ALL_EPT_LIVE_PASS")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
