"""Private operator metadata probe; never include in anonymous web bundles."""
from __future__ import annotations

import json
import os
import re
import sys
from urllib.request import HTTPRedirectHandler, Request, build_opener

GITHUB_URL = "https://api.github.com/repos/ATphobia22/Tri-State-Systems-Manager/commits/main"
DRIVE_URL_PREFIX = "https://www.googleapis.com/drive/v3/files/"
DRIVE_QUERY = "?fields=id,mimeType&supportsAllDrives=true"
FOLDER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{10,128}$")
MAX_BYTES = 2 * 1024 * 1024


class GatewayError(RuntimeError):
    """Raised when a provider response cannot be trusted."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise GatewayError("Provider redirects are forbidden")


def approved_endpoint(url: str) -> bool:
    if url == GITHUB_URL:
        return True
    if not url.startswith(DRIVE_URL_PREFIX):
        return False
    suffix = url[len(DRIVE_URL_PREFIX):]
    folder_id, separator, query = suffix.partition("?")
    return (
        separator == "?"
        and FOLDER_ID_PATTERN.fullmatch(folder_id) is not None
        and f"?{query}" == DRIVE_QUERY
    )


def read_json(url: str, token: str) -> dict[str, object]:
    if not approved_endpoint(url):
        raise GatewayError("Endpoint is not approved")
    try:
        request = Request(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "User-Agent": "TSM-managed-gateway/1",
            },
        )
        with build_opener(NoRedirect()).open(request, timeout=20) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise GatewayError("Provider response exceeds limit")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise GatewayError("Unexpected provider response")
        return value
    except GatewayError:
        raise
    except Exception:
        raise GatewayError("Provider request failed or response invalid") from None


def snapshot() -> dict[str, object]:
    github_token = os.environ.get("TSM_GITHUB_TOKEN")
    drive_token = os.environ.get("TSM_DRIVE_TOKEN")
    folder_id = os.environ.get("TSM_DRIVE_FOLDER_ID")
    if not github_token or not drive_token or not folder_id:
        raise GatewayError("GitHub token, Drive token and folder ID are required")
    if FOLDER_ID_PATTERN.fullmatch(folder_id) is None:
        raise GatewayError("Drive folder ID has an invalid format")

    commit = read_json(GITHUB_URL, github_token)
    main_sha = commit.get("sha")
    if not isinstance(main_sha, str) or re.fullmatch(r"[0-9a-f]{40}", main_sha) is None:
        raise GatewayError("Invalid GitHub commit identity")

    folder_url = f"{DRIVE_URL_PREFIX}{folder_id}{DRIVE_QUERY}"
    folder = read_json(folder_url, drive_token)
    if (
        folder.get("id") != folder_id
        or folder.get("mimeType") != "application/vnd.google-apps.folder"
    ):
        raise GatewayError("Drive folder identity mismatch")

    return {
        "main_sha": main_sha,
        "folder_verified": True,
        "mode": "metadata-read-only",
    }


if __name__ == "__main__":
    try:
        print(json.dumps(snapshot(), sort_keys=True))
    except GatewayError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        raise SystemExit(2) from None
