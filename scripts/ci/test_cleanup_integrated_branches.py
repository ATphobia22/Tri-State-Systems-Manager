"""Unit tests for ancestry and merged-PR-proven branch cleanup policy."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from cleanup_integrated_branches import (
    Branch,
    branch_is_reserved,
    collect_merged_default_branch_heads,
    collect_open_pull_request_refs,
    comparison_proves_no_unique_work,
    deletion_decision,
    run_cleanup,
)


class BranchCleanupPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = "ATphobia22/Tri-State-Systems-Manager"
        self.default_branch = "main"
        self.branch = Branch(name="feature/finished-work", sha="a" * 40, protected=False)
        self.integrated = {"status": "ahead", "ahead_by": 12, "behind_by": 0}
        self.diverged = {"status": "diverged", "ahead_by": 3, "behind_by": 2}
        self.current_sha = self.branch.sha

    def decide(self, **overrides):
        values = {
            "branch": self.branch,
            "default_branch": self.default_branch,
            "open_pull_request_refs": set(),
            "comparison": self.integrated,
            "current_sha": self.current_sha,
            "merged_pr_commit_is_on_default": False,
        }
        values.update(overrides)
        return deletion_decision(**values)

    def test_ancestor_branch_is_eligible(self) -> None:
        eligible, reason = self.decide()
        self.assertTrue(eligible)
        self.assertIn("ancestor", reason)

    def test_identical_branch_is_eligible(self) -> None:
        eligible, _ = self.decide(comparison={"status": "identical", "ahead_by": 0, "behind_by": 0})
        self.assertTrue(eligible)

    def test_branch_with_unique_commits_is_not_eligible(self) -> None:
        eligible, reason = self.decide(comparison=self.diverged)
        self.assertFalse(eligible)
        self.assertIn("not proven", reason)

    def test_identical_tree_is_eligible_even_when_commit_history_diverged(self) -> None:
        eligible, reason = self.decide(
            comparison={
                "status": "diverged",
                "ahead_by": 1,
                "behind_by": 5,
                "files": [],
            }
        )
        self.assertTrue(eligible)
        self.assertIn("no unique file changes", reason)

    def test_no_unique_work_requires_explicit_empty_file_diff(self) -> None:
        self.assertTrue(comparison_proves_no_unique_work({"files": []}))
        self.assertFalse(comparison_proves_no_unique_work({"files": [{"filename": "app.py"}]}))
        self.assertFalse(comparison_proves_no_unique_work(None))
        self.assertFalse(comparison_proves_no_unique_work({}))

    def test_squash_merged_pr_head_is_eligible_when_merge_commit_is_on_main(self) -> None:
        eligible, reason = self.decide(
            comparison=self.diverged,
            merged_pr_commit_is_on_default=True,
        )
        self.assertTrue(eligible)
        self.assertIn("merged PR", reason)

    def test_merged_pr_evidence_without_main_ancestry_is_not_eligible(self) -> None:
        eligible, _ = self.decide(
            comparison=self.diverged,
            merged_pr_commit_is_on_default=False,
        )
        self.assertFalse(eligible)

    def test_open_pull_request_head_is_preserved(self) -> None:
        eligible, reason = self.decide(open_pull_request_refs={"feature/finished-work"})
        self.assertFalse(eligible)
        self.assertIn("open pull request", reason)

    def test_open_pull_request_base_is_preserved(self) -> None:
        pull_requests = [
            {"head": {"ref": "feature/new-work"}, "base": {"ref": "feature/finished-work"}}
        ]
        refs = collect_open_pull_request_refs(pull_requests)
        eligible, reason = self.decide(open_pull_request_refs=refs)
        self.assertFalse(eligible)
        self.assertIn("open pull request", reason)

    def test_protected_branch_is_preserved(self) -> None:
        protected = Branch(name=self.branch.name, sha=self.branch.sha, protected=True)
        eligible, reason = self.decide(branch=protected)
        self.assertFalse(eligible)
        self.assertIn("protection", reason)

    def test_default_and_long_lived_branches_are_reserved(self) -> None:
        self.assertTrue(branch_is_reserved("main", "main"))
        self.assertTrue(branch_is_reserved("master", "main"))
        self.assertTrue(branch_is_reserved("develop", "main"))
        self.assertTrue(branch_is_reserved("release", "main"))
        self.assertTrue(branch_is_reserved("release/2026.12", "main"))
        self.assertTrue(branch_is_reserved("hotfix", "main"))
        self.assertTrue(branch_is_reserved("hotfix/urgent", "main"))
        self.assertFalse(branch_is_reserved("feature/finished-work", "main"))

    def test_moved_branch_is_preserved_even_with_merged_pr_evidence(self) -> None:
        eligible, reason = self.decide(
            current_sha="b" * 40,
            comparison=self.diverged,
            merged_pr_commit_is_on_default=True,
        )
        self.assertFalse(eligible)
        self.assertIn("changed", reason)

    def test_missing_comparison_evidence_fails_closed(self) -> None:
        eligible, reason = self.decide(comparison=None)
        self.assertFalse(eligible)
        self.assertIn("unavailable", reason)

    def test_nonzero_behind_count_fails_closed(self) -> None:
        eligible, reason = self.decide(
            comparison={"status": "ahead", "ahead_by": 12, "behind_by": 1}
        )
        self.assertFalse(eligible)
        self.assertIn("not proven", reason)

    def test_closed_squash_merged_pr_to_default_creates_exact_head_evidence(self) -> None:
        pull_requests = [
            {
                "merged_at": "2026-12-10T12:00:00Z",
                "merge_commit_sha": "c" * 40,
                "head": {
                    "ref": "feature/finished-work",
                    "sha": self.branch.sha,
                    "repo": {"full_name": self.repository},
                },
                "base": {
                    "ref": "main",
                    "repo": {"full_name": self.repository},
                },
            }
        ]
        evidence = collect_merged_default_branch_heads(
            pull_requests, self.repository, self.default_branch
        )
        self.assertEqual(
            evidence,
            {("feature/finished-work", self.branch.sha): "c" * 40},
        )

    def test_unmerged_pull_request_does_not_create_evidence(self) -> None:
        pull_requests = [
            {
                "merged_at": None,
                "merge_commit_sha": "c" * 40,
                "head": {
                    "ref": "feature/finished-work",
                    "sha": self.branch.sha,
                    "repo": {"full_name": self.repository},
                },
                "base": {"ref": "main", "repo": {"full_name": self.repository}},
            }
        ]
        self.assertEqual(
            collect_merged_default_branch_heads(pull_requests, self.repository, self.default_branch),
            {},
        )

    def test_stacked_pr_merged_into_feature_branch_creates_candidate_evidence(self) -> None:
        pull_requests = [
            {
                "merged_at": "2026-12-10T12:00:00Z",
                "merge_commit_sha": "c" * 40,
                "head": {
                    "ref": "feature/finished-work",
                    "sha": self.branch.sha,
                    "repo": {"full_name": self.repository},
                },
                "base": {
                    "ref": "feature/engineering-base",
                    "repo": {"full_name": self.repository},
                },
            }
        ]
        self.assertEqual(
            collect_merged_default_branch_heads(pull_requests, self.repository, self.default_branch),
            {("feature/finished-work", self.branch.sha): "c" * 40},
        )

    @patch("cleanup_integrated_branches.delete_branch")
    @patch("cleanup_integrated_branches.compare_branch_to_default")
    @patch("cleanup_integrated_branches.get_current_branch_sha")
    @patch("cleanup_integrated_branches.get_merged_default_branch_heads")
    @patch("cleanup_integrated_branches.get_open_pull_request_refs")
    @patch("cleanup_integrated_branches.run_gh_pages")
    @patch("cleanup_integrated_branches.get_default_branch")
    def test_default_branch_rewrite_between_checks_prevents_deletion(
        self,
        get_default_branch_mock,
        run_gh_pages_mock,
        get_open_refs_mock,
        get_merged_heads_mock,
        get_current_sha_mock,
        compare_mock,
        delete_branch_mock,
    ) -> None:
        branch_sha = "a" * 40
        get_default_branch_mock.side_effect = [
            ("main", "1" * 40),
            ("main", "2" * 40),
        ]
        run_gh_pages_mock.return_value = [
            {"name": "feature/finished-work", "commit": {"sha": branch_sha}, "protected": False}
        ]
        get_open_refs_mock.side_effect = [set(), set()]
        get_merged_heads_mock.side_effect = [{}, {}]
        get_current_sha_mock.side_effect = [branch_sha, branch_sha]
        compare_mock.side_effect = [
            {"status": "ahead", "ahead_by": 3, "behind_by": 0},
            {"status": "diverged", "ahead_by": 2, "behind_by": 1},
        ]

        result = run_cleanup(self.repository, apply=True)

        self.assertEqual(result, 0)
        delete_branch_mock.assert_not_called()
        self.assertEqual(compare_mock.call_count, 2)
        self.assertEqual(compare_mock.call_args_list[1].args[2], "2" * 40)

    def test_pull_request_from_fork_does_not_create_evidence(self) -> None:
        pull_requests = [
            {
                "merged_at": "2026-12-10T12:00:00Z",
                "merge_commit_sha": "c" * 40,
                "head": {
                    "ref": "feature/finished-work",
                    "sha": self.branch.sha,
                    "repo": {"full_name": "contributor/Tri-State-Systems-Manager"},
                },
                "base": {"ref": "main", "repo": {"full_name": self.repository}},
            }
        ]
        self.assertEqual(
            collect_merged_default_branch_heads(pull_requests, self.repository, self.default_branch),
            {},
        )


if __name__ == "__main__":
    unittest.main()
