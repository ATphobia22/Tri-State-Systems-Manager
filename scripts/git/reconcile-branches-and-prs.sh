#!/usr/bin/env bash
# Reconcile Tri-State-Systems-Manager remote PRs and branches with local reconciled main.
# Review before executing against origin; requires authenticated `git` and `gh` CLI.
set -euo pipefail

echo "=== 1. Push reconciled local main ==="
echo "git push origin main"

echo ""
echo "=== 2. Merge remaining Dependabot security/dependency PRs (after CI green) ==="
for pr in 793 794 795 797 800 802 813 814; do
  echo "gh pr merge $pr --squash --delete-branch"
done

echo ""
echo "=== 3. Close PRs already reconciled into local main ==="
for pr in 752 759 761 789 790 798 829; do
  echo "gh pr close $pr --comment 'Reconciled and merged into main.'"
done

echo ""
echo "=== 4. Delete superseded/stale remote branches ==="
STALE_BRANCHES=(
  "chore/refresh-npm-lock-security-20261202"
  "chore/track-seven-dod-gates-20261129"
  "chore/tsm-npm-lock-refresh-20261202"
  "docs/engineering-knowledge-certification-framework-20261130"
  "feat/auto-3d-cesium-ion-production-20261210"
  "feat/global-h3-environmental-journal-20261128"
  "feat/h3-environmental-journal-persistence-20261128"
  "feat/independent-roofer-review-acceptance-20261126"
  "feat/unified-viewer-switcher-20261128"
  "fix/forecast-runner-regression-contract-20261127"
  "fix/h3-journal-db-cell-validation-20261129"
  "fix/hydraulic-runner-no-false-ready-20261129"
  "fix/hydraulic-runner-no-false-ready-mainline-20261130"
  "fix/maplibre-style-readiness-20261130"
  "fix/pin-citydb-runtime-images-20261130"
  "fix/pin-citydb-runtime-images-verified-20261130"
  "fix/real-sse-tileset-validation-20261129"
  "fix/reconcile-806-building-3dtiles-20261210"
  "fix/restore-building-3d-tiles-workflow-20261129"
  "fix/security-oidc-loopback-host-validation-20261130"
  "fix/source-recovery-artifact-id-verification-20261210"
  "fix/tsm-core-ci-reconciliation-20261130"
  "fix/tsm-core-ci-reconciliation-verified-20261130"
  "reconcile/persistence-desktop-main-20261129"
)
for b in "${STALE_BRANCHES[@]}"; do
  echo "git push origin --delete $b"
done
