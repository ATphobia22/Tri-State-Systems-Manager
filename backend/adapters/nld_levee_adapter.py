"""Read-only USACE National Levee Database (NLD2) adapter.

Official public endpoints:
- Data services portal: https://levees.sec.usace.army.mil/data-services/services/
- Developer REST API:   https://levees.sec.usace.army.mil/api-local

Epistemic contract:
- A levee outline in NLD2 is an OBSERVED inventory reference ONLY.
- Presence in NLD2 is NOT proof of certified flood protection, accreditation,
  or FEMA Zone X-PROTECTED status.
"""
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable

NLD_API_BASE = "https://levees.sec.usace.army.mil/api-local"
USER_AGENT = "Tri-State-Systems-Manager/0.3 (+https://github.com/ATphobia22/Tri-State-Systems-Manager)"

ALLOWED_STATES = frozenset({"IN", "IL", "KY"})


def _canonical_sha256(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def normalize_nld_system(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a single NLD2 system record with explicit authority limits."""
    system_id = raw.get("id") or raw.get("systemId") or raw.get("nld_id")
    name = str(raw.get("name") or raw.get("systemName") or "Unnamed levee system").strip()
    state = str(raw.get("state") or raw.get("primaryState") or "").upper().strip() or None
    county = raw.get("county") or raw.get("primaryCounty")
    river = raw.get("riverName") or raw.get("waterway")
    length_miles = raw.get("lengthInMiles") or raw.get("length_miles")
    try:
        length_mi_val = float(length_miles) if length_miles is not None else None
    except (TypeError, ValueError):
        length_mi_val = None

    return {
        "system_id": str(system_id) if system_id is not None else None,
        "name": name,
        "state": state,
        "county": county,
        "waterway": river,
        "length_miles": length_mi_val,
        "risk_status": raw.get("riskStatus") or raw.get("femaAccreditationStatus") or "UNVERIFIED",
        "epistemic_class": "OBSERVED",
        "protection_status": "UNVERIFIED_PROTECTION",
        "source_url": f"{NLD_API_BASE}/systems/{system_id}" if system_id is not None else f"{NLD_API_BASE}/systems/query",
        "authority_note": "Inventory record only; not proof of certified flood protection or FEMA accreditation.",
    }


def _default_fetch_json(url: str, timeout_s: float = 12.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def query_nld_systems(
    state: str = "IN",
    county: str | None = None,
    query_text: str | None = None,
    timeout_s: float = 12.0,
    fetcher: Callable[[str, float], Any] | None = None,
) -> dict[str, Any]:
    """Query public USACE NLD2 levee systems read-only with safe fallback."""
    state_code = state.upper().strip()
    if state_code not in ALLOWED_STATES:
        raise ValueError(f"Unsupported Tri-State code {state_code!r}; expected one of {sorted(ALLOWED_STATES)}")

    params: dict[str, str] = {"state": state_code}
    if county:
        params["county"] = county.strip()
    if query_text:
        params["query"] = query_text.strip()

    url = f"{NLD_API_BASE}/systems/query?{urllib.parse.urlencode(params)}"
    fetch_fn = fetcher or _default_fetch_json
    queried_at = datetime.now(timezone.utc).isoformat()

    try:
        raw_payload = fetch_fn(url, timeout_s)
        items_raw: list[dict[str, Any]]
        if isinstance(raw_payload, list):
            items_raw = [x for x in raw_payload if isinstance(x, dict)]
        elif isinstance(raw_payload, dict) and isinstance(raw_payload.get("items"), list):
            items_raw = [x for x in raw_payload["items"] if isinstance(x, dict)]
        elif isinstance(raw_payload, dict) and isinstance(raw_payload.get("systems"), list):
            items_raw = [x for x in raw_payload["systems"] if isinstance(x, dict)]
        else:
            items_raw = []

        systems = [normalize_nld_system(item) for item in items_raw]
        result = {
            "status": "OK",
            "source_agency": "USACE National Levee Database (NLD2)",
            "source_url": url,
            "queried_at_utc": queried_at,
            "state": state_code,
            "county": county,
            "count": len(systems),
            "systems": systems,
            "epistemic_class": "OBSERVED",
            "human_authority_final": True,
        }
        result["payload_sha256"] = _canonical_sha256(result)
        return result
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        result = {
            "status": "SOURCE_UNAVAILABLE",
            "source_agency": "USACE National Levee Database (NLD2)",
            "source_url": url,
            "queried_at_utc": queried_at,
            "state": state_code,
            "county": county,
            "count": 0,
            "systems": [],
            "error": str(exc),
            "epistemic_class": "UNAVAILABLE",
            "human_authority_final": True,
        }
        result["payload_sha256"] = _canonical_sha256(result)
        return result
