#!/usr/bin/env python3
"""Tests for onboard.py — T2: evidence collectors and --check; T3: interview and
apply; T4: drift lint and environment report.

    python3 -m unittest discover -s .agents/skills/onboarding/scripts -p 'test_*.py' -v
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import onboard
from onboard import models

# The repo containing this script. The task text says parents[3], but the
# scripts/ dir adds a level: parents[3] is .agents/, parents[4] is the root.
REPO = Path(__file__).resolve().parents[4]


def _sh(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _git_init(repo):
    _sh(repo, "init", "-q")
    _sh(repo, "config", "user.email", "t@example.com")
    _sh(repo, "config", "user.name", "t")


def _snapshot(root):
    """SHA-256 over every path (and file content) under root, in order."""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        h.update(str(p.relative_to(root)).encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


def _snapshot_tree(root):
    """Like _snapshot, but records symlinks by target (not followed content)."""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        h.update(str(p.relative_to(root)).encode())
        if p.is_symlink():
            h.update(b"link:" + os.readlink(p).encode())
        elif p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


class CheckTests(unittest.TestCase):
    def test_bare_repo_all_missing_exit1_no_writes(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            before = _snapshot(repo)
            findings = onboard.check(repo)
            self.assertEqual([f["name"] for f in findings], [n for n, _ in onboard.REQUIRED])
            self.assertEqual([f["status"] for f in findings], ["missing"] * len(onboard.REQUIRED))
            for f in findings:
                self.assertTrue(f["fix"].strip(), f"empty fix for {f['name']}")
            with contextlib.redirect_stdout(io.StringIO()) as out, \
                    mock.patch.object(onboard, "environment_report", return_value=[]):
                code = onboard.main(["--check", str(repo)])
            self.assertEqual(code, 1)
            self.assertIn("MISSING constraints-md", out.getvalue())
            self.assertEqual(_snapshot(repo), before, "--check wrote into TARGET")

    def test_check_never_runs_detected_commands(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(onboard, "environment_report", return_value=[]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            repo = Path(td)
            (repo / "package.json").write_text(json.dumps({"scripts": {"test": "touch ran.txt"}}))
            onboard.main(["--check", str(repo)])
            self.assertFalse((repo / "ran.txt").exists(), "--check ran the detected test command")
        self.assertIn("test: unverified `touch ran.txt`", out.getvalue())  # the operator reads what apply would run

    def test_this_repo_is_fully_onboarded(self):
        if not (REPO / ".agents/skills/define").is_dir():
            self.skipTest("source repo has no .agents/skills/define")
        findings = onboard.check(REPO)
        self.assertEqual([f["name"] for f in findings if f["status"] != "ok"], [])
        ev = onboard.collect_evidence(REPO, run=False)
        for spec in ev["commands"].values():
            self.assertTrue(spec is None or spec["status"] == "unverified")
        self.assertIsNotNone(ev["source_commit"])
        self.assertTrue(all(d["dir"] != ".git" for d in ev["tree"]))


class DetectRunTests(unittest.TestCase):
    def test_package_json_detection_then_run(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            scripts = {"test": "node --test", "lint": "eslint ."}
            (repo / "package.json").write_text(json.dumps({"scripts": scripts}))
            (repo / "package-lock.json").write_text("{}")
            cmds = onboard.detect_commands(repo)
            self.assertEqual(cmds["install"],
                             {"cmd": "npm ci", "evidence": "package.json + package-lock.json"})
            self.assertEqual(cmds["test"],
                             {"cmd": "node --test", "evidence": "package.json#scripts.test"})
            self.assertEqual(cmds["lint"],
                             {"cmd": "eslint .", "evidence": "package.json#scripts.lint"})
            self.assertIsNone(cmds["build"])
            idle = onboard.run_commands(repo, cmds, run=False)
            for key in ("install", "test", "lint"):
                self.assertEqual(idle[key]["status"], "unverified")
                self.assertNotIn("exit", idle[key])
            for test_script, status, exit_ in (("true", "ok", 0), ("false", "fail", 1)):
                (repo / "package.json").write_text(
                    json.dumps({"scripts": {**scripts, "test": test_script}}))
                ran = onboard.run_commands(repo, onboard.detect_commands(repo), timeout=30)
                self.assertEqual(ran["test"]["status"], status)
                self.assertEqual(ran["test"]["exit"], exit_)
                self.assertIsInstance(ran["test"]["seconds"], float)
                self.assertEqual(ran["install"]["status"], "unverified")  # never executed

    def test_workflow_ci_detection(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            wf = repo / ".github" / "workflows" / "ci.yaml"
            wf.parent.mkdir(parents=True)
            wf.write_text("jobs:\n  ci:\n    steps:\n      - run: npm test\n")
            self.assertEqual(onboard.detect_commands(repo)["test"],
                             {"cmd": "npm test", "evidence": "workflows/ci.yaml"})
            wf.write_text("jobs:\n  ci:\n    steps:\n      - run: |\n          npm ci\n          npm test\n")
            self.assertEqual(onboard.detect_commands(repo)["test"]["cmd"], "npm test")  # block scalar

    def test_makefile_detection(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "Makefile").write_text("test:\n\tpytest -q\n\nlint:\n\truff check .\n")
            cmds = onboard.detect_commands(repo)
            self.assertEqual(cmds["test"], {"cmd": "make test", "evidence": "Makefile"})
            self.assertEqual(cmds["lint"], {"cmd": "make lint", "evidence": "Makefile"})
            self.assertIsNone(cmds["build"])

    def test_pyproject_repo(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "pyproject.toml").write_text("[tool.ruff]\nline-length = 100\n")
            (repo / "tests").mkdir()
            (repo / "tests" / "test_x.py").write_text("def test_x():\n    assert 1\n")
            cmds = onboard.detect_commands(repo)
            self.assertEqual(cmds["test"], {"cmd": "python3 -m pytest", "evidence": "tests/"})
            self.assertEqual(cmds["lint"],
                             {"cmd": "ruff check .", "evidence": "pyproject.toml#tool.ruff"})
            ev = onboard.collect_evidence(repo, run=False)
            self.assertEqual(ev["tests_dir"], "tests")
            self.assertEqual(ev["test_pattern"], "test_*.py")
            self.assertIn("pyproject.toml", ev["lint_configs"])
            self.assertIn({"dir": "tests", "files": 1}, ev["tree"])


class EvidenceTests(unittest.TestCase):
    def test_commit_size_median_and_source_commit(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _git_init(repo)
            for name, lines in (("a.txt", 3), ("b.txt", 5), ("c.txt", 10)):
                (repo / name).write_text("\n" * lines)
                _sh(repo, "add", "-A")
                _sh(repo, "commit", "-qm", f"add {name}")
            ev = onboard.collect_evidence(repo, run=False)
            self.assertEqual(ev["commit_size_median"], 5)
            self.assertEqual(ev["source_commit"],
                             subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo,
                                            capture_output=True, text=True,
                                            check=True).stdout.strip())

    def test_repo_name_comes_from_origin_not_the_checkout_dir(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo-six-skills"  # a worktree dir named after its branch
            repo.mkdir()
            _git_init(repo)
            _sh(repo, "remote", "add", "origin", "git@github.com:Org/repo.git")
            self.assertEqual(onboard.collect_evidence(repo, run=False)["repo"], "repo")

    def test_non_git_dir_median_none(self):
        with tempfile.TemporaryDirectory() as td:
            ev = onboard.collect_evidence(Path(td), run=False)
            self.assertIsNone(ev["commit_size_median"])
            self.assertIsNone(ev["source_commit"])


def _onboarded(testcase, answers):
    """A temp repo freshly onboarded from REPO with the given answers."""
    td = tempfile.TemporaryDirectory()
    testcase.addCleanup(td.cleanup)
    repo = Path(td.name)
    with contextlib.redirect_stdout(io.StringIO()):
        onboard.apply(repo, REPO, answers=answers, run=False)
    return repo


def _fake_run(discover=(0, "")):
    """subprocess.run stand-in: jev discover exits per tuple."""
    def run(cmd, **_):
        if cmd[:1] == ["python3"] and "unittest" in cmd:
            return subprocess.CompletedProcess(cmd, discover[0], stderr=discover[1])
        return subprocess.CompletedProcess(cmd, 0)
    return run


class DriftTests(unittest.TestCase):
    """T4: CONSTRAINTS.md gates and 'enforced by' paths that no longer run."""

    def test_gate_command_drift_then_ok(self):
        repo = _onboarded(self, {"gate_test": "nonexistent-tool test"})
        cm = repo / "CONSTRAINTS.md"
        self.assertIn("| tests | `nonexistent-tool test` |", cm.read_text())
        gates = [f for f in onboard.check(repo) if f["name"].startswith("gate:")]
        self.assertEqual([(f["name"], f["status"]) for f in gates],
                         [("gate:tests", "drift")])
        self.assertIn("nonexistent-tool", gates[0]["fix"])
        cm.write_text(cm.read_text().replace(
            "nonexistent-tool test", "python3 nosuchdir/run_tests.py"))
        self.assertEqual(next(f["status"] for f in onboard.check(repo)
                              if f["name"] == "gate:tests"), "drift")  # path arg missing
        cm.write_text(cm.read_text().replace(
            "python3 nosuchdir/run_tests.py",
            "python3 -m unittest discover -s .agents/skills/onboarding/scripts -p 'test_*.py'"))
        self.assertEqual(next(f["status"] for f in onboard.check(repo)
                              if f["name"] == "gate:tests"), "ok")

    def test_check_exit_1_on_drift(self):
        repo = _onboarded(self, {"gate_test": "nonexistent-tool test"})
        with mock.patch.object(onboard.subprocess, "run",
                               return_value=subprocess.CompletedProcess([], 0)), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(onboard.main(["--check", str(repo)]), 1)
        self.assertIn("DRIFT gate:tests", out.getvalue())
        self.assertIn("ENV OK jev-tests", out.getvalue())  # printed, never gates

    def test_enforced_by_missing_path_is_drift(self):
        repo = _onboarded(self, {})
        self.assertEqual([f for f in onboard.check(repo) if f["status"] == "drift"], [],
                         "template /build and /ship skill names must not read as paths")
        cm = repo / "CONSTRAINTS.md"
        cm.write_text(cm.read_text()
                      + "- Commits are signed — enforced by: scripts/missing.sh.\n")
        drift = [f for f in onboard.check(repo) if f["status"] == "drift"]
        self.assertEqual([f["name"] for f in drift], ["enforced-by:scripts/missing.sh"])
        self.assertIn("scripts/missing.sh", drift[0]["fix"])


class EnvReportTests(unittest.TestCase):
    """T4: environment_report — pi, auth, typesafe key, jev tests; never gates."""
    KEY = "TYPESAFE_API_KEY"

    def test_onboard_and_check_without_optional_tools(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.dict(os.environ, {self.KEY: ""}), \
                mock.patch.object(onboard.shutil, "which", return_value=None), \
                contextlib.redirect_stdout(io.StringIO()):
            repo = Path(td)
            self.assertEqual(onboard.main(["--yes", "--no-run", str(repo)]), 0)
            before = _snapshot_tree(repo)
            real_run = subprocess.run

            def local_only(cmd, **kwargs):
                self.assertIn(cmd[0], ("git", "python3"), cmd)
                return real_run(cmd, **kwargs)

            with mock.patch.object(onboard.subprocess, "run", side_effect=local_only), \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(onboard.main(["--check", "--json", str(repo)]), 0)
            report = {item["name"]: item for item in json.loads(output.getvalue())["environment"]}
            self.assertEqual(report["pi"]["status"], "optional")
            self.assertEqual(report["muse"]["status"], "optional")
            self.assertEqual(report["opencode"]["status"], "optional")
            self.assertEqual(report["jev"]["status"], "optional")
            self.assertEqual(report["workflow-models"]["detail"], "current session")
            self.assertFalse((repo / ".agents/workflow-models.local.json").exists())
            check = repo / ".agents/skills/onboarding/scripts/onboard.py"
            subprocess.run([sys.executable, str(check), "--check"], cwd=repo,
                           check=True, capture_output=True)
            self.assertEqual(_snapshot_tree(repo), before)

    def test_profile_opt_in_is_local_idempotent_and_used_by_the_installed_resolver(self):
        with tempfile.TemporaryDirectory() as td, contextlib.redirect_stdout(io.StringIO()):
            root = Path(td)
            repo = root / "repo"
            repo.mkdir()
            _git_init(repo)
            profile = root / "choices.json"
            routine = {"harness": "pi", "provider": "custom", "model": "one-model", "level": "low"}
            deep = {**routine, "level": "high"}
            choices = {"routine": [routine], "deep": [deep]}
            profile.write_text(json.dumps(choices))
            bin_dir = root / "bin"
            bin_dir.mkdir()
            worker = bin_dir / "pi"
            worker.write_text("#!/bin/sh\nexit 99\n")
            worker.chmod(0o755)
            args = ["--yes", "--no-run", "--model-profile", str(profile), str(repo)]
            self.assertEqual(onboard.main(args), 0)
            local = repo / ".agents/workflow-models.local.json"
            self.assertEqual(json.loads(local.read_text()), choices)
            _sh(repo, "check-ignore", str(local))
            before = _snapshot_tree(repo)
            self.assertEqual(onboard.main(args), 0)
            self.assertEqual(_snapshot_tree(repo), before)
            profile.unlink()
            self.assertEqual(onboard.main(["--yes", "--no-run", str(repo)]), 0)
            self.assertEqual(json.loads(local.read_text()), choices)
            script = repo / ".agents/skills/_shared/scripts/models.py"

            def resolve(tier, path):
                output = subprocess.check_output(
                    [sys.executable, "-B", str(script), "--workflow", tier], cwd=repo,
                    env={**os.environ, "PATH": str(path)}, text=True)
                return json.loads(output)["routes"]

            self.assertEqual(resolve("routine", bin_dir), [routine, {"harness": "current"}])
            self.assertEqual(resolve("deep", bin_dir), [deep, {"harness": "current"}])
            self.assertEqual(resolve("standard", bin_dir), [{"harness": "current"}])
            self.assertEqual(resolve("routine", root), [{"harness": "current"}])

    def test_older_install_cannot_report_a_profile_it_will_ignore(self):
        repo = _onboarded(self, {})
        runner = repo / ".agents/skills/_shared/runner.md"
        runner.write_text("# Old runner with fixed routes\n")
        with tempfile.TemporaryDirectory() as td, contextlib.redirect_stderr(io.StringIO()) as output:
            profile = Path(td) / "choices.json"
            profile.write_text("{}")
            before = _snapshot_tree(repo)
            with self.assertRaises(SystemExit) as caught:
                onboard.main(["--yes", "--no-run", "--model-profile", str(profile), str(repo)])
            self.assertEqual(caught.exception.code, 2)
            self.assertIn("update the installed workflow skills", output.getvalue())
            self.assertEqual(_snapshot_tree(repo), before)

    def test_invalid_profile_does_not_modify_repo(self):
        with tempfile.TemporaryDirectory() as td, contextlib.redirect_stderr(io.StringIO()):
            root = Path(td)
            repo = root / "repo"
            repo.mkdir()
            profile = root / "choices.json"
            profile.write_text('{"routine": [{"harness": "pi; run-something"}]}')
            before = _snapshot_tree(repo)
            with self.assertRaises(SystemExit) as caught:
                onboard.main(["--yes", "--no-run", "--model-profile", str(profile), str(repo)])
            self.assertEqual(caught.exception.code, 2)
            self.assertEqual(_snapshot_tree(repo), before)

    def test_typesafe_key_resolved_at_repo_and_never_printed(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / ".env").write_text("TYPESAFE_API_KEY=t4-dotenv-secret\n")
            (Path(td) / ".agents").mkdir()
            (Path(td) / ".agents/workflow-models.local.json").write_text('{"services":["jev"]}')
            env = dict(os.environ)
            env.pop(self.KEY, None)
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(onboard.shutil, "which", return_value="/fake/bin/pi"), \
                    mock.patch.object(onboard.subprocess, "run", side_effect=_fake_run()):
                report = onboard.environment_report(Path(td))
            key = next(e for e in report if e["name"] == "jev")
            self.assertEqual(key["status"], "ok")
            self.assertNotIn("t4-dotenv-secret", json.dumps(report))

    def test_jev_tests_fix_is_last_stderr_line(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.dict(os.environ, {self.KEY: "k"}), \
                mock.patch.object(onboard.shutil, "which", return_value="/fake/bin/pi"), \
                mock.patch.object(onboard.subprocess, "run",
                                  side_effect=_fake_run(discover=(1, "Traceback\nFAILED (failures=1)\n"))):
            report = onboard.environment_report(Path(td))
        jev = next(e for e in report if e["name"] == "jev-tests")
        self.assertEqual((jev["status"], jev["detail"]), ("fix", "FAILED (failures=1)"))

    def test_env_report_writes_no_bytecode_into_target(self):
        repo = _onboarded(self, {})  # carries _shared/jev tests, copied without __pycache__
        real, seen = subprocess.run, []
        def run(cmd, **kw):  # the Jev tests really run in the target
            seen.append(cmd)
            return real(cmd, **kw)
        before = _snapshot_tree(repo)
        with mock.patch.object(onboard.subprocess, "run", side_effect=run), \
                mock.patch.object(onboard.shutil, "which", return_value="/usr/bin/pi"):
            report = onboard.environment_report(repo)
        self.assertEqual(next(e["status"] for e in report if e["name"] == "jev-tests"), "ok")
        self.assertEqual(_snapshot_tree(repo), before, "environment report wrote into the target")
        self.assertIn("-B", seen[0])  # this Mac caches bytecode elsewhere; the flag is the boundary


        repo = _onboarded(self, {})
        with mock.patch.object(onboard.shutil, "which", return_value=None), \
                mock.patch.object(onboard.subprocess, "run", side_effect=_fake_run()), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(onboard.main(["--check", str(repo)]), 0)
        self.assertIn("ENV OPTIONAL pi", out.getvalue())

    def test_main_prints_env_lines_after_check(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(onboard.shutil, "which", return_value=None), \
                mock.patch.object(onboard.subprocess, "run", side_effect=_fake_run()), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = onboard.main(["--check", str(td)])
        self.assertEqual(code, 1)  # from missing REQUIRED items, not the env FIX lines
        self.assertIn("ENV OPTIONAL pi", out.getvalue())
        self.assertIn("ENV OK jev-tests", out.getvalue())


class InterviewTests(unittest.TestCase):
    @staticmethod
    def _evidence():
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "package.json").write_text(
                json.dumps({"scripts": {"test": "node --test", "lint": "eslint ."}}))
            (repo / "package-lock.json").write_text("{}")
            (repo / "tests").mkdir()
            (repo / "tests" / "test_a.py").write_text("")
            return onboard.collect_evidence(repo, run=False)

    def test_eight_question_ids_fixed(self):
        self.assertEqual([q["id"] for q in onboard._questionnaire(self._evidence())],
                         [q[0] for q in onboard.QUESTIONS])
        self.assertEqual([q[0] for q in onboard.QUESTIONS],
                         ["must_tests", "gate_test", "gate_build", "gate_lint", "commit_size",
                          "dependencies", "pr_authorization", "never"])
        for q in onboard._questionnaire(self._evidence()):
            self.assertTrue(q["text"].strip() and q["recommended"].strip() and q["evidence"].strip())

    def test_answers_given_never_asks(self):
        got = onboard.interview(self._evidence(), answers={"must_tests": "no"},
                                ask=lambda *_: self.fail("asked"))
        self.assertEqual(got["must_tests"], "no")
        self.assertEqual(got["gate_test"], "node --test")   # missing id -> recommendation
        self.assertEqual(got["gate_build"], "none")

    def test_empty_answer_accepts_every_recommendation(self):
        ev = self._evidence()
        got = onboard.interview(ev, ask=lambda *_: "")
        recs = {q["id"]: q["recommended"] for q in onboard._questionnaire(ev)}
        self.assertEqual(got, recs)

    def test_reject_drops_the_principle_from_the_render(self):
        ev = self._evidence()
        got = onboard.interview(ev, answers={"must_tests": "reject"})
        self.assertNotIn("must_tests", got)
        text = onboard.render_constraints(ev, got)
        self.assertNotIn("Every behavior change ships a test", text)
        yes = onboard.render_constraints(ev, onboard.interview(ev, answers={}))
        self.assertIn("Every behavior change ships a test", yes)


class RenderTests(unittest.TestCase):
    def test_package_repo_constitution(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "package.json").write_text(
                json.dumps({"scripts": {"test": "node --test", "lint": "eslint ."}}))
            (repo / "tests").mkdir()
            (repo / "tests" / "test_a.py").write_text("")
            ev = onboard.collect_evidence(repo, run=False)
            text = onboard.render_constraints(ev, onboard.interview(ev, answers={}))
            self.assertIn("| tests | `node --test` |", text)
            self.assertIn("| lint | `eslint .` |", text)
            self.assertNotIn("| build |", text)  # answer was the `none` recommendation
            ask = next(l for l in text.splitlines() if l.startswith("- Ask first:"))
            self.assertIn("open a PR", ask)
            always = next(l for l in text.splitlines() if l.startswith("- Always do:"))
            self.assertNotIn("open a PR", always)
            self.assertNotIn("<!--", text)
            self.assertFalse([l for l in text.splitlines() if l.strip() == "-"])
            self.assertIn(repo.name, text.splitlines()[0])  # <repo> filled from evidence

    def test_empty_section_heading_is_dropped(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            ev = onboard.collect_evidence(repo, run=False)
            text = onboard.render_constraints(ev, onboard.interview(ev, answers={}))
            self.assertNotIn("### SHOULD", text)  # nothing earned it
            self.assertIn("## Principles\n\n### MUST", text)  # the parent heading stays
            self.assertNotIn("\n\n\n", text)

    def test_tests_line_only_when_the_root_holds_tests(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "pkg").mkdir()
            (repo / "pkg" / "test_a.py").write_text("")
            ev = onboard.collect_evidence(repo, run=False)
            self.assertNotIn("repo root", onboard.render_constraints(ev, onboard.interview(ev, answers={})))
            (repo / "test_b.py").write_text("")
            ev = onboard.collect_evidence(repo, run=False)
            self.assertIn("- Tests in the repo root follow `test_*.py`.",
                          onboard.render_constraints(ev, onboard.interview(ev, answers={})))

    def test_pr_authorization_yes_moves_open_a_pr(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "package.json").write_text(json.dumps({"scripts": {"test": "node --test"}}))
            ev = onboard.collect_evidence(repo, run=False)
            ans = onboard.interview(ev, answers={})
            ans["pr_authorization"] = "yes"
            text = onboard.render_constraints(ev, ans)
            always = next(l for l in text.splitlines() if l.startswith("- Always do:"))
            self.assertIn("open a PR", always)
            ask = next(l for l in text.splitlines() if l.startswith("- Ask first:"))
            self.assertNotIn("open a PR", ask)


class ApplyTests(unittest.TestCase):
    def test_bare_repo_apply_then_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            with contextlib.redirect_stdout(io.StringIO()):
                code = onboard.main(["--yes", "--no-run", str(repo)])
            self.assertEqual(code, 0)
            self.assertEqual([f["status"] for f in onboard.check(repo)],
                             ["ok"] * len(onboard.REQUIRED))
            self.assertTrue((repo / ".claude/skills").is_symlink())
            self.assertEqual(os.readlink(repo / ".claude/skills"), "../.agents/skills")
            self.assertTrue((repo / "CLAUDE.md").is_symlink())
            self.assertEqual(os.readlink(repo / "CLAUDE.md"), "AGENTS.md")
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True,
                                  text=True, check=True).stdout.strip()
            self.assertIn(head, (repo / ".agents/skills/PROVENANCE.md").read_text())
            snap = _snapshot_tree(repo)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(onboard.apply(repo, REPO, answers={}, run=False), [])
            self.assertEqual(_snapshot_tree(repo), snap, "second apply changed a file")

    def test_apply_installs_verify_and_reflect_and_a_draft_profile(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            self.assertIn("verify-profile", [f["name"] for f in onboard.check(repo)])
            with contextlib.redirect_stdout(io.StringIO()):
                onboard.main(["--yes", "--no-run", str(repo)])
            for skill in ("verify", "reflect"):
                self.assertTrue((repo / f".agents/skills/{skill}/SKILL.md").is_file(), skill)
            profile = (repo / ".agents/verify/README.md").read_text()
            self.assertIn("Status: draft", profile)
            for section in ("## Launch", "## Doctor", "## Drive", "## Evidence", "## Cleanup", "## Boundaries"):
                self.assertIn(section, profile)
            (repo / ".agents/verify/README.md").write_text("filled by root\n")
            with contextlib.redirect_stdout(io.StringIO()):
                onboard.apply(repo, REPO, answers={}, run=False)
            self.assertEqual((repo / ".agents/verify/README.md").read_text(), "filled by root\n")

    def test_apply_installs_council(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            with contextlib.redirect_stdout(io.StringIO()):
                onboard.main(["--yes", "--no-run", str(repo)])
            self.assertTrue((repo / ".agents/skills/council/SKILL.md").is_file())

    def test_existing_install_gets_missing_dependency_files_without_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            with contextlib.redirect_stdout(io.StringIO()):
                onboard.main(["--yes", "--no-run", str(repo)])
            ledger = repo / ".agents/skills/ship/scripts/ledger.py"
            ledger.unlink()  # an install made before ledger.py existed
            (repo / ".agents/skills/ship/SKILL.md").write_text("customized\n")
            self.assertIn("file:.agents/skills/ship/scripts/ledger.py",
                          [f["name"] for f in onboard.check(repo) if f["status"] == "missing"])
            with contextlib.redirect_stdout(io.StringIO()):
                onboard.apply(repo, REPO, answers={}, run=False)
            self.assertTrue(ledger.is_file())
            self.assertEqual((repo / ".agents/skills/ship/SKILL.md").read_text(), "customized\n")

    def test_answers_file_overrides_recommendation(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "package.json").write_text(json.dumps({"scripts": {"test": "node --test"}}))
            af = repo / "answers.json"
            af.write_text(json.dumps({"pr_authorization": "yes", "gate_test": "reject"}))
            with contextlib.redirect_stdout(io.StringIO()):
                code = onboard.main(["--answers", str(af), "--no-run", str(repo)])
            self.assertEqual(code, 0)
            text = (repo / "CONSTRAINTS.md").read_text()
            self.assertIn("open a PR", next(l for l in text.splitlines() if l.startswith("- Always do:")))
            self.assertIn("commit per task; open a PR.", text)
            self.assertNotIn("| tests |", text)  # rejected gate drops its row

    def test_existing_different_agents_md_left_alone_with_finding(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "AGENTS.md").write_text("# house rules\n\nours, not doctrine\n")
            before = (repo / "AGENTS.md").read_text()
            created = onboard.apply(repo, REPO, answers={}, run=False)
            self.assertEqual((repo / "AGENTS.md").read_text(), before)
            self.assertTrue(any(c.startswith("agents-md: differs from doctrine")
                                and "ask first" in c for c in created))

    def test_piped_gate_command_survives_the_table(self):
        # a pipe inside a gate command must not split the Markdown row: the lint
        # would then validate only the part before the pipe
        repo = _onboarded(self, {"gate_test": "python3 -m unittest | tee missing/dir/out.log"})
        row = next(l for l in (repo / "CONSTRAINTS.md").read_text().splitlines() if l.startswith("| tests |"))
        self.assertIn("python3 -m unittest \\| tee missing/dir/out.log", row)
        gate = next(f for f in onboard.check(repo) if f["name"] == "gate:tests")
        self.assertEqual(gate["status"], "drift")  # the whole command is linted, not the prefix
        self.assertIn("missing/dir/out.log", gate["fix"])

    def test_no_run_does_not_execute_repo_scripts(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            sync = repo / "agents/ops/sync-agents.sh"
            sync.parent.mkdir(parents=True)
            sync.write_text("#!/bin/sh\ntouch synced.flag\n")
            onboard.apply(repo, REPO, answers={}, run=False)
            self.assertFalse((repo / "synced.flag").exists())
            self.assertTrue((repo / ".claude/skills").is_symlink())

    def test_existing_claude_skills_are_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            existing = repo / ".claude/skills/existing.md"
            existing.parent.mkdir(parents=True)
            existing.write_text("local skills\n")
            onboard.apply(repo, REPO, answers={}, run=False)
            self.assertEqual(existing.read_text(), "local skills\n")
            self.assertFalse(existing.parent.is_symlink())


class SetupTests(unittest.TestCase):
    """--setup provisions pi and the OpenCode Console routes; --probe-routes reports each route."""

    OK = json.dumps({"type": "message_end", "message": {
        "role": "assistant", "stopReason": "stop", "content": [{"type": "text", "text": "OK"}]}})

    def run_main(self, args, answers, which="/usr/bin/pi"):
        """onboard.main with a stubbed subprocess.run; (exit code, commands, stdout)."""
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            if cmd[0] == "node":
                return subprocess.CompletedProcess(cmd, 0, stdout=answers.get("node", "v22.1.0\n"))
            if cmd[:2] == ["pi", "-p"]:
                model = cmd[cmd.index("--model") + 1]
                bad = model in answers.get("bad", ())
                return subprocess.CompletedProcess(cmd, 1, stdout="" if bad else self.OK,
                                                   stderr=f"No API key found for {model}." if bad else "")
            return subprocess.CompletedProcess(cmd, 0)

        with mock.patch.object(onboard.subprocess, "run", side_effect=run), \
                mock.patch.object(onboard.shutil, "which", return_value=which), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = onboard.main(args)
        return code, calls, out.getvalue()

    def test_setup_order_preset_and_probe(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            code, calls, out = self.run_main(["--setup", str(repo)], {}, which=None)
            self.assertEqual(code, 0, out)
            steps = [c[:4] for c in calls if c[:2] != ["pi", "-p"]]
            self.assertEqual(steps, [["node", "--version"],
                                     ["npm", "install", "-g", "@earendil-works/pi-coding-agent"],
                                     ["npx", "-y", "@opencode/console", "setup"],
                                     ["pi", "update", "--models"]])
            saved = json.loads((repo / models.LOCAL_WORKFLOW_PROFILE).read_text())
            preset = json.loads((onboard.PRESETS / "opencode-console.json").read_text())
            self.assertEqual(saved, preset)
            self.assertIn("ROUTE OK opencode-go/muse-ember-1.1-free", out)
            self.assertNotIn("auth login", out)

    def test_setup_keeps_a_saved_profile(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            path = repo / models.LOCAL_WORKFLOW_PROFILE
            path.parent.mkdir(parents=True)
            path.write_text('{"routine": [{"harness": "pi", "provider": "p", "model": "mine"}]}')
            code, _, out = self.run_main(["--setup", str(repo)], {})
            self.assertEqual(code, 0, out)
            self.assertIn('"mine"', path.read_text())
            self.assertIn("ROUTE OK p/mine", out)

    def test_old_node_stops_before_anything_else(self):
        with tempfile.TemporaryDirectory() as td:
            code, calls, out = self.run_main(["--setup", td], {"node": "v20.11.0\n"})
            self.assertEqual(code, 1)
            self.assertEqual(calls, [["node", "--version"]])
            self.assertIn("FIX install Node.js 22 or later", out)

    def test_probe_routes_reports_and_fails_a_tier_with_no_live_route(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            path = repo / models.LOCAL_WORKFLOW_PROFILE
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({
                "routine": [{"harness": "pi", "provider": "p", "model": "good"}],
                "deep": [{"harness": "pi", "provider": "p", "model": "bad"}]}))
            code, _, out = self.run_main(["--probe-routes", str(repo)], {"bad": ("bad",)})
            self.assertEqual(code, 1)
            self.assertIn("ROUTE OK p/good", out)
            self.assertIn("ROUTE FAIL p/bad No API key found for bad.", out)
            self.assertIn("NO ROUTE deep", out)


class InstallScriptTests(unittest.TestCase):
    SCRIPT = Path(onboard.__file__).resolve().parent / "install.sh"

    def run_script(self, cwd, *args):
        """install.sh with WORKFLOW_SOURCE set and python3 recorded; (result, recorded calls)."""
        bin_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, bin_dir)
        log = bin_dir / "python.log"
        (bin_dir / "python3").write_text(f'#!/bin/sh\necho "$@" >> {log}\n')
        (bin_dir / "python3").chmod(0o755)
        env = {**os.environ, "WORKFLOW_SOURCE": str(REPO), "PATH": f"{bin_dir}:{os.environ['PATH']}"}
        run = subprocess.run(["bash", str(self.SCRIPT), *args], cwd=cwd, env=env,
                             capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return run, (log.read_text().splitlines() if log.exists() else [])

    def test_installs_into_the_git_root_and_setup_is_opt_in(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td)
            (target / "sub").mkdir()
            subprocess.run(["git", "init", "-q", str(target)], check=True)
            real = str(target.resolve())
            onboard_cmd = f"{REPO}/.agents/skills/onboarding/scripts/onboard.py --source {REPO} {real}"
            run, calls = self.run_script(target / "sub")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(calls, [onboard_cmd])
            run, calls = self.run_script(target / "sub", "--setup")
            self.assertEqual(calls, [onboard_cmd,
                                     f"{real}/.agents/skills/onboarding/scripts/onboard.py --setup {real}"])

    def test_outside_a_repository_prints_the_fix(self):
        with tempfile.TemporaryDirectory() as td:
            run, calls = self.run_script(td)
            self.assertEqual(run.returncode, 1)
            self.assertIn("FIX run this inside the git repository", run.stdout)
            self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
