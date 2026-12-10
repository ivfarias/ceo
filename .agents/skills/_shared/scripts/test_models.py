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


FAKE_PI = """#!/bin/sh
echo "$@" >> "$PI_CALLS"
for arg in "$@"; do model_next=$take; take=; [ "$arg" = --model ] && take=1; [ -n "$model_next" ] && model=$arg; done
case $model in
  *bad*) echo "No API key found for $model." >&2 ;;
  *halt*) echo '{"type":"message_end","message":{"role":"assistant","stopReason":"error","errorMessage":"quota exceeded","content":[{"type":"text","text":"partial"}]}}' ;;
  *) echo '{"type":"message_end","message":{"role":"assistant","stopReason":"stop","content":[{"type":"text","text":"OK"}]}}' ;;
esac
"""


class ProbeTest(unittest.TestCase):
    """--probe sends one liveness call per pi route and drops the routes that fail."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.profile = self.repo / ".agents/workflow-models.local.json"
        self.profile.parent.mkdir()
        bin_dir = self.repo / "bin"
        bin_dir.mkdir()
        (bin_dir / "pi").write_text(FAKE_PI)
        (bin_dir / "pi").chmod(0o755)
        self.calls = self.repo / "pi-calls.txt"
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "PI_CALLS": str(self.calls)}

    def select(self, *args):
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], cwd=self.repo,
                                capture_output=True, text=True, env=self.env, check=True)
        return json.loads(result.stdout)

    @staticmethod
    def pi(model, family=None):
        route = {"harness": "pi", "provider": "p", "model": model, "level": "high"}
        return {**route, "family": family} if family else route

    def test_probe_drops_failed_routes_with_the_reason(self):
        native = {"harness": "native", "model": "host"}
        self.profile.write_text(json.dumps({"routine": [self.pi("bad-one"), self.pi("good"), native]}))
        out = self.select("--workflow", "routine", "--probe")
        self.assertEqual(out["routes"], [self.pi("good"), native, {"harness": "current"}])
        self.assertEqual(out["skipped"], [{"route": self.pi("bad-one"),
                                           "reason": "No API key found for bad-one."}])
        self.assertEqual(len(self.calls.read_text().splitlines()), 2)

    def test_a_reply_that_stops_on_error_fails(self):
        self.profile.write_text(json.dumps({"routine": [self.pi("halt")]}))
        out = self.select("--workflow", "routine", "--probe")
        self.assertEqual(out["skipped"], [{"route": self.pi("halt"), "reason": "quota exceeded"}])

    def test_without_probe_no_model_request_is_sent(self):
        self.profile.write_text(json.dumps({"routine": [self.pi("good")]}))
        out = self.select("--workflow", "routine")
        self.assertNotIn("skipped", out)
        self.assertFalse(self.calls.exists())

    def test_council_seats_take_one_live_route_per_family(self):
        native = {"harness": "native", "model": "host", "family": "client"}
        council = [self.pi("glm-bad", "glm"), self.pi("glm-good", "glm"), self.pi("glm-alt", "glm"),
                   self.pi("m4", "minimax"), native, self.pi("ds", "deepseek")]
        self.profile.write_text(json.dumps({"council": council}))
        seats = self.select("--workflow", "council", "--probe")["seats"]
        self.assertEqual(seats, [self.pi("glm-good", "glm"), self.pi("m4", "minimax"), native])
        self.profile.write_text(json.dumps({"council": council[:4] + council[5:]}))
        seats = self.select("--workflow", "council", "--probe")["seats"]
        self.assertEqual(seats, [self.pi("glm-good", "glm"), self.pi("m4", "minimax"),
                                 self.pi("ds", "deepseek")])

