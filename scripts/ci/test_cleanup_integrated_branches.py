"""Unit tests for the branch cleanup proof and fail-closed policy."""

from __future__ import annotations

import unittest

from cleanup_integrated_branches import (
    Branch,
    branch_is_reserved,
    collect_open_pull_request_refs,
    deletion_decision,
)


class BranchCleanupPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.default_branch = "main"
        self.branch = Branch(name="feature/finished-work", sha="a" * 40, protected=False)
        self.integrated = {"status": "ahead", "ahead_by": 12, "behind_by": 0}
        self.current_sha = self.branch.sha

    def test_ancestor_branch_is_eligible(self) -> None:
        eligible, reason = deletion_decision(
            self.branch, self.default_branch, set(), self.integrated, self.current_sha
        )
        self.assertTrue(eligible)
        self.assertIn("ancestor", reason)

    def test_identical_branch_is_eligible(self) -> None:
        eligible, _ = deletion_decision(
            self.branch,
            self.default_branch,
            set(),
            {"status": "identical", "ahead_by": 0, "behind_by": 0},
            self.current_sha,
        )
        self.assertTrue(eligible)

    def test_branch_with_unique_commits_is_not_eligible(self) -> None:
        eligible, reason = deletion_decision(
            self.branch,
            self.default_branch,
            set(),
            {"status": "diverged", "ahead_by": 3, "behind_by": 2},
            self.current_sha,
        )
        self.assertFalse(eligible)
        self.assertIn("ancestor", reason)

    def test_open_pull_request_head_is_preserved(self) -> None:
        eligible, reason = deletion_decision(
            self.branch, self.default_branch, {"feature/finished-work"}, self.integrated, self.current_sha
        )
        self.assertFalse(eligible)
        self.assertIn("open pull request", reason)

    def test_open_pull_request_base_is_preserved(self) -> None:
        pull_requests = [
            {"head": {"ref": "feature/new-work"}, "base": {"ref": "feature/finished-work"}}
        ]
        refs = collect_open_pull_request_refs(pull_requests)
        eligible, reason = deletion_decision(
            self.branch, self.default_branch, refs, self.integrated, self.current_sha
        )
        self.assertFalse(eligible)
        self.assertIn("open pull request", reason)

    def test_protected_branch_is_preserved(self) -> None:
        protected = Branch(name=self.branch.name, sha=self.branch.sha, protected=True)
        eligible, reason = deletion_decision(
            protected, self.default_branch, set(), self.integrated, self.current_sha
        )
        self.assertFalse(eligible)
        self.assertIn("protection", reason)

    def test_default_and_long_lived_branches_are_reserved(self) -> None:
        self.assertTrue(branch_is_reserved("main", "main"))
        self.assertTrue(branch_is_reserved("master", "main"))
        self.assertTrue(branch_is_reserved("develop", "main"))
        self.assertTrue(branch_is_reserved("release/2026.12", "main"))
        self.assertTrue(branch_is_reserved("hotfix/urgent", "main"))
        self.assertFalse(branch_is_reserved("feature/finished-work", "main"))

    def test_moved_branch_is_preserved(self) -> None:
        eligible, reason = deletion_decision(
            self.branch, self.default_branch, set(), self.integrated, "b" * 40
        )
        self.assertFalse(eligible)
        self.assertIn("changed", reason)

    def test_missing_comparison_evidence_fails_closed(self) -> None:
        eligible, reason = deletion_decision(
            self.branch, self.default_branch, set(), None, self.current_sha
        )
        self.assertFalse(eligible)
        self.assertIn("unavailable", reason)

    def test_nonzero_behind_count_fails_closed(self) -> None:
        eligible, reason = deletion_decision(
            self.branch,
            self.default_branch,
            set(),
            {"status": "ahead", "ahead_by": 12, "behind_by": 1},
            self.current_sha,
        )
        self.assertFalse(eligible)
        self.assertIn("absent", reason)


if __name__ == "__main__":
    unittest.main()
