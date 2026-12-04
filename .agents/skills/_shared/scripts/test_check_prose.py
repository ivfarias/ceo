#!/usr/bin/env python3
"""Tests for check_prose.py.

    python3 -m unittest discover -s .agents/skills/_shared/scripts -p 'test_*.py' -v
"""
import tempfile
import unittest
from pathlib import Path

import check_prose


def problems(text):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "handoff.md"
        p.write_text(text)
        return check_prose.check(p)


class CheckProseTest(unittest.TestCase):
    def test_real_over_compressed_line_is_flagged(self):
        line = "Read current-head reviews5552565840(285/635dc16) and5552546114(288/77cd75a), merged0735201.\n"
        out = problems(line)
        self.assertTrue(any("reviews5552565840" in p for p in out), out)
        self.assertTrue(any("and5552546114" in p for p in out), out)
        self.assertTrue(any("merged0735201" in p for p in out), out)

    def test_preposition_glued_to_digit(self):
        out = problems("Latest review at22:15:52Z matches head.\n")
        self.assertTrue(any("at22" in p for p in out), out)
        self.assertRegex(out[0], r"^handoff\.md:1: ")

    def test_normal_tokens_pass(self):
        text = ("Model example-1 at high; D-001 and T12 hold; sha256 pins it; utf8 and v2 too; "
                "PR #288 merged at 22:15Z; base64 and ipv4 are fine; 1720 tests pass.\n")
        self.assertEqual(problems(text), [])

    def test_code_is_ignored(self):
        self.assertEqual(problems("Run `reviews5552565840` now.\n```\nat22:15\n```\n"), [])

    def test_urls_and_hashes_are_ignored(self):
        self.assertEqual(problems("See https://example.com/run12345678, abc1234def and commit ada5334.\n"), [])

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.md"
            p.write_text("fine text\n")
            self.assertEqual(check_prose.main([str(p)]), 0)
            p.write_text("commit at22:15\n")
            self.assertEqual(check_prose.main([str(p)]), 1)


if __name__ == "__main__":
    unittest.main()
