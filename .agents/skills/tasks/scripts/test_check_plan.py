#!/usr/bin/env python3
"""Tests for check_plan.py.

    python3 -m unittest discover -s .agents/skills/tasks/scripts -p 'test_*.py' -v
"""
import tempfile
import unittest
from pathlib import Path

import check_plan

GOOD = """# Plan — x
Spec: spec.md
Approved: Example Reviewer 2026-10-17

## T1 First
depends on: —
files: create a.py
acceptance: `python3 -m unittest a` fails first, then passes

## T2 Second
depends on: T1 (uses its output)
files: modify a.py
acceptance:
- the new test fails first, then passes
"""


def problems(text, approved=False):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "plan.md"
        p.write_text(text)
        return check_plan.check(p, approved=approved)


class CheckPlanTest(unittest.TestCase):
    def test_good_plan_has_no_problems(self):
        self.assertEqual(problems(GOOD, approved=True), [])

    def test_missing_field_names_task_and_line(self):
        out = problems(GOOD.replace("depends on: T1 (uses its output)\n", ""))
        self.assertEqual(len(out), 1)
        self.assertIn("T2", out[0])
        self.assertIn("depends on:", out[0])
        self.assertRegex(out[0], r"^plan\.md:\d+: ")

    def test_files_optional(self):
        self.assertEqual(problems(GOOD.replace("files: modify a.py\n", "")), [])

    def test_acceptance_without_command_or_test(self):
        out = problems(GOOD.replace("`python3 -m unittest a` fails first, then passes", "it works"))
        self.assertTrue(any("T1" in p and "command or test" in p for p in out), out)

    def test_human_gate_task_may_name_an_observation(self):
        text = GOOD.replace("`python3 -m unittest a` fails first, then passes",
                            "one comment posted on the issue\ngate: human")
        self.assertEqual(problems(text), [])

    def test_empty_acceptance(self):
        out = problems(GOOD.replace("acceptance:\n- the new test fails first, then passes\n", "acceptance:\n"))
        self.assertTrue(any("T2" in p and "acceptance" in p for p in out), out)

    def test_duplicate_id(self):
        out = problems(GOOD.replace("## T2 Second", "## T1 Second"))
        self.assertTrue(any("repeats" in p for p in out), out)

    def test_unknown_dependency(self):
        out = problems(GOOD.replace("T1 (uses its output)", "T9"))
        self.assertTrue(any("T9" in p and "unknown" in p for p in out), out)

    def test_cycle(self):
        out = problems(GOOD.replace("depends on: —", "depends on: T2"))
        self.assertTrue(any("cycle" in p for p in out), out)

    def test_h3_headings_dash_and_capitalized_fields(self):
        text = GOOD.replace("## T1 First", "### T1 — First").replace("## T2 Second", "### T2 — Second") \
                   .replace("depends on:", "Depends on:").replace("acceptance:", "Acceptance:")
        self.assertEqual(problems(text, approved=True), [])

    def test_no_tasks(self):
        self.assertTrue(problems("# Plan — x\nApproved: (pending)\n"))

    def test_approved_flag(self):
        pending = GOOD.replace("Approved: Example Reviewer 2026-10-17", "Approved: (pending)")
        self.assertEqual(problems(pending), [])
        self.assertTrue(any("Approved" in p for p in problems(pending, approved=True)))
        self.assertTrue(problems(GOOD.replace("Approved: Example Reviewer 2026-10-17\n", ""), approved=True))

    def test_fenced_approved_example_does_not_approve(self):
        text = GOOD.replace("Approved: Example Reviewer 2026-10-17", "```\nApproved: Example Reviewer 2026-10-01\n```\nApproved: (pending)")
        self.assertTrue(any("pending" in p for p in problems(text, approved=True)))

    def test_fields_inside_code_fence_are_ignored(self):
        fenced = GOOD.replace("acceptance: `python3 -m unittest a` fails first, then passes",
                              "```\nacceptance: `x`\n```")
        out = problems(fenced)
        self.assertTrue(any("T1" in p and "acceptance" in p for p in out), out)

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "plan.md"
            p.write_text(GOOD)
            self.assertEqual(check_plan.main([str(p), "--approved"]), 0)
            p.write_text(GOOD.replace("depends on: —\n", ""))
            self.assertEqual(check_plan.main([str(p)]), 1)


if __name__ == "__main__":
    unittest.main()
