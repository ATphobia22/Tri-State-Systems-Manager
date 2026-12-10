#!/usr/bin/env bash
# Safe remote branch cleanup for Tri-State-Systems-Manager.
# Requires an authenticated GitHub CLI session (gh auth login or GH_TOKEN).
# Default behavior is a dry run. Pass --apply only after reviewing the candidates.
set -euo pipefail

REPO="${REPO:-ATphobia22/Tri-State-Systems-Manager}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_PATH="${SCRIPT_DIR}/cleanup_integrated_branches.py"

if ! command -v gh >/dev/null 2>&1; then
  echo "GitHub CLI (gh) is required." >&2
  exit 2
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required." >&2
  exit 2
fi

echo "=== TSM remote branch cleanup: ${REPO} ==="
echo "Local branches are not modified."
python3 "${SCRIPT_PATH}" --repository "${REPO}" "$@"
