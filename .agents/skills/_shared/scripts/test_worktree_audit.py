#!/usr/bin/env python3
"""Tests for worktree_audit.py.

    python3 -m unittest discover -s .agents/skills/_shared/scripts -p 'test_*.py' -v
"""
import subprocess
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import worktree_audit


def git(repo, *a):
    return subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=a", *a], cwd=repo,
                          check=True, capture_output=True, text=True).stdout.strip()


class WorktreeAuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "a.txt").write_text("a\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "base")

    def tearDown(self):
        self.tmp.cleanup()

    def buckets(self):
        return {Path(r["path"]).name: r["bucket"] for r in worktree_audit.audit(self.repo, base="main")}

    def test_buckets(self):
        wt = self.repo / ".claude/worktrees"
        git(self.repo, "worktree", "add", "-q", "-b", "merged", str(wt / "merged"))
        git(self.repo, "worktree", "add", "-q", "-b", "dirty", str(wt / "dirty"))
        (wt / "dirty/b.txt").write_text("b\n")
        git(self.repo, "worktree", "add", "-q", "-b", "ahead", str(wt / "ahead"))
        (wt / "ahead/c.txt").write_text("c\n")
        git(wt / "ahead", "add", ".")
        git(wt / "ahead", "commit", "-qm", "ahead")
        (wt / "agent-empty").mkdir()
        self.assertEqual(self.buckets(), {"merged": "remove-safe", "dirty": "keep",
                                          "ahead": "keep", "agent-empty": "stray"})

    def test_registered_but_missing_dir_is_stray(self):
        gone = self.repo / ".claude/worktrees/gone"
        git(self.repo, "worktree", "add", "-q", "-b", "gone", str(gone))
        subprocess.run(["rm", "-rf", str(gone)], check=True)
        rows = worktree_audit.audit(self.repo, base="main")
        self.assertEqual([(Path(r["path"]).name, r["bucket"]) for r in rows], [("gone", "stray")])
        self.assertIn("prune", rows[0]["why"])

    def test_failed_status_is_keep(self):
        wt = self.repo / ".claude/worktrees/broken"
        git(self.repo, "worktree", "add", "-q", "-b", "broken", str(wt))
        real = worktree_audit._git

        def status_fails(cwd, *a):  # e.g. an unreadable index: exit 128, empty stdout
            return (128, "") if a[0] == "status" else real(cwd, *a)

        with mock.patch.object(worktree_audit, "_git", status_fails):
            self.assertEqual(self.buckets(), {"broken": "keep"})

    def test_main_checkout_is_never_listed(self):
        self.assertEqual(self.buckets(), {})

    def test_audit_never_removes(self):
        (self.repo / ".worktrees/old").mkdir(parents=True)
        worktree_audit.main(["--repo", str(self.repo), "--base", "main"])
        self.assertTrue((self.repo / ".worktrees/old").is_dir())


if __name__ == "__main__":
    unittest.main()
