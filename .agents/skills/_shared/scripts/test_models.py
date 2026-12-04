#!/usr/bin/env python3
"""Test the public model selector through its command line."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("models.py").resolve()


class WorkflowRoutesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.profile = self.repo / ".agents/workflow-models.local.json"
        self.profile.parent.mkdir()

    def run_selector(self, *args, **kwargs):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *args],
            cwd=self.repo, capture_output=True, text=True, **kwargs,
        )

    def resolve(self, tier):
        return json.loads(self.run_selector("--workflow", tier, check=True).stdout)["routes"]

    def test_validation_needs_only_the_local_profile(self):
        self.profile.write_text('{"services": ["jev"]}')
        unrelated = self.repo / "unrelated.json"
        unrelated.write_text("not a profile")
        result = self.run_selector(env={**os.environ, "MODELS_JSON": str(unrelated)}, check=True)
        self.assertIn("workflow model profile is valid", result.stdout)

    def test_council_inherits_deep_routes_and_accepts_an_override(self):
        first = {"harness": "native", "model": "first-family", "level": "high"}
        second = {"harness": "native", "model": "second-family", "level": "medium"}
        current = {"harness": "current"}
        for profile, expected in (
            ({}, [current]),
            ({"deep": [first, second]}, [first, second, current]),
            ({"deep": [first], "council": [second]}, [second, current]),
            ({"deep": [first], "council": []}, [current]),
        ):
            with self.subTest(profile=profile):
                self.profile.write_text(json.dumps(profile))
                self.assertEqual(self.resolve("council"), expected)

    def test_invalid_profile_falls_back_and_disables_optional_services(self):
        self.profile.write_text('{"services": ["jev"], "routine": [{}]}')
        result = self.run_selector("--workflow", "routine", check=True)
        self.assertEqual(json.loads(result.stdout), {"routes": [{"harness": "current"}], "services": []})
        self.assertIn("Using the current session", result.stderr)
