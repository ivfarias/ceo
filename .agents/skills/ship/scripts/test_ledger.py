#!/usr/bin/env python3
"""Tests for ledger.py.

    python3 -m unittest discover -s .agents/skills/ship/scripts -p 'test_*.py' -v
"""
import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

import ledger


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = ledger.main([str(a) for a in argv])
    return code, out.getvalue()


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.item = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_ledger_is_not_verified(self):
        self.assertEqual(run("check", self.item, "--sha", "abc"), (1, "NOT-VERIFIED abc\n"))

    def test_verdict_counts_only_for_its_sha(self):
        run("add", self.item, "test-verified", "ship.md", "ship-reviewer", "--sha", "abc")
        self.assertEqual(run("check", self.item, "--sha", "abc")[0], 0)
        self.assertEqual(run("check", self.item, "--sha", "def"), (1, "NOT-VERIFIED def\n"))

    def test_ladder_and_min(self):
        run("add", self.item, "type-check-only", "ci", "ci", "--sha", "abc")
        self.assertEqual(run("check", self.item, "--sha", "abc")[0], 1)
        self.assertEqual(run("check", self.item, "--sha", "abc", "--min", "type-check-only")[0], 0)
        run("add", self.item, "live-verified", "evidence/verify/", "verify", "--sha", "abc")
        code, out = run("check", self.item, "--sha", "abc", "--min", "live-verified")
        self.assertEqual((code, out.split()[0]), (0, "live-verified"))

    def test_failed_or_blocked_on_the_sha_never_passes(self):
        run("add", self.item, "live-verified", "e", "verify", "--sha", "abc")
        run("add", self.item, "failed", "e2", "ship-reviewer", "--sha", "abc")
        self.assertEqual(run("check", self.item, "--sha", "abc")[0], 1)

    def test_unknown_verdict_rejected(self):
        with self.assertRaises(SystemExit):
            run("add", self.item, "looks-fine", "e", "r", "--sha", "abc")
        self.assertFalse((self.item / "ledger.tsv").exists())

    def test_tabs_and_newlines_in_fields_are_flattened(self):
        run("add", self.item, "test-verified", "a\tb\nc", "r", "--sha", "abc")
        rows = (self.item / "ledger.tsv").read_text().splitlines()
        self.assertEqual(rows[0].split("\t"), list(ledger.COLUMNS))
        self.assertEqual(len(rows[1].split("\t")), len(ledger.COLUMNS))

    def test_default_sha_is_head(self):
        repo = self.item / "repo"
        repo.mkdir()
        for args in (["init", "-q"], ["-c", "user.email=a@b", "-c", "user.name=a",
                                      "commit", "-q", "--allow-empty", "-m", "x"]):
            subprocess.run(["git", *args], cwd=repo, check=True)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True,
                              capture_output=True, text=True).stdout.strip()
        item = repo / "work"
        run("add", item, "test-verified", "e", "r", "--repo", repo)
        self.assertEqual(run("check", item, "--sha", head)[0], 0)

    def test_verdict_carries_over_record_only_commits(self):
        repo = self.item / "repo"
        repo.mkdir()
        git = lambda *a: subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=a", *a],
                                        cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        (repo / "app.py").write_text("x = 1\n")
        git("add", "."); git("commit", "-qm", "code")
        item = repo / "work/active/i"
        run("add", item, "test-verified", "ship.md", "r", "--repo", repo)
        (repo / "DECISIONS.md").write_text("d\n")
        git("add", "."); git("commit", "-qm", "records")  # ledger.tsv and DECISIONS.md only
        self.assertEqual(run("check", item, "--repo", repo)[0], 0)
        (repo / "app.py").write_text("x = 2\n")
        git("commit", "-qam", "code again")
        self.assertEqual(run("check", item, "--repo", repo)[0], 1)

    def test_carry_over_unions_every_records_only_sha(self):
        repo = self.item / "repo"
        repo.mkdir()
        git = lambda *a: subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=a", *a],
                                        cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        (repo / "app.py").write_text("x = 1\n")
        git("add", "."); git("commit", "-qm", "code")
        item = repo / "work/active/i"
        run("add", item, "live-verified", "evidence/verify/", "verify", "--repo", repo)  # on W
        git("add", "."); git("commit", "-qm", "verify evidence")
        run("add", item, "test-verified", "ship.md", "ship", "--repo", repo)  # on X, records only since W
        git("add", "."); git("commit", "-qm", "ship.md")
        self.assertEqual(run("check", item, "--repo", repo, "--min", "live-verified")[0], 0)
        run("add", item, "failed", "late finding", "ship", "--sha", git("rev-parse", "HEAD~2"), "--repo", repo)
        self.assertEqual(run("check", item, "--repo", repo)[0], 1)  # a stop on a carried sha still wins


if __name__ == "__main__":
    unittest.main()
