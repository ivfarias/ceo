"""jev_gate: one (state, questions) item per entity, banded verdicts, dead Jev escalates."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import jev_gate  # noqa: E402

GATE = {
    "questions": {
        "risk": {"type": "noul", "instructions": "Is `test` at risk from `proposal`?"},
        "relation": {"type": "choice", "instructions": "How does `source` relate to `finding`?",
                      "criteria": {"supports": "s", "contradicts": "c", "says_nothing": "n"}},
    },
    "policy": {"flag_choices": {"relation": ["supports"]}},
}


def transport_with(answers_by_state):
    """Fake transport keyed by the request's state (items run on threads, so call order is not stable)."""
    calls = []

    def transport(url, headers, body, timeout):
        request = json.loads(body)
        calls.append(request)
        answers = answers_by_state[json.dumps(request["state"], sort_keys=True)]
        body = {"model": "jev-1.13.0", "usage": {"input_tokens": 1, "output_tokens": 1}}
        if answers is not None:
            body["answers"] = answers
        return 200, json.dumps(body)
    transport.calls = calls
    return transport


def noul(p):
    return {"type": "noul", "noul": p}


def choice(label, confidence):
    return {"type": "choice", "choice": label, "confidence": confidence}


class DecideTest(unittest.TestCase):
    def test_noul_bands(self):
        policy = jev_gate.policy_of(GATE)
        self.assertEqual(jev_gate.decide({"risk": noul(0.1)}, policy)[0], "clean")
        self.assertEqual(jev_gate.decide({"risk": noul(0.9)}, policy)[0], "flag")
        self.assertEqual(jev_gate.decide({"risk": noul(0.5)}, policy)[0], "escalate")
        self.assertEqual(jev_gate.decide({"risk": noul(0.35)}, policy)[0], "escalate")
        self.assertEqual(jev_gate.decide({"risk": noul(0.65)}, policy)[0], "escalate")

    def test_choice_label_and_confidence(self):
        policy = jev_gate.policy_of(GATE)
        self.assertEqual(jev_gate.decide({"relation": choice("supports", 0.95)}, policy)[0], "flag")
        self.assertEqual(jev_gate.decide({"relation": choice("says_nothing", 0.95)}, policy)[0], "clean")
        self.assertEqual(jev_gate.decide({"relation": choice("supports", 0.5)}, policy)[0], "escalate")

    def test_malformed_or_empty_answers_escalate(self):
        policy = jev_gate.policy_of(GATE)
        self.assertEqual(jev_gate.decide({}, policy)[0], "escalate")
        self.assertEqual(jev_gate.decide({"risk": {"type": "noul"}}, policy)[0], "escalate")
        self.assertEqual(jev_gate.decide({"risk": {"noul": 0.9}}, policy)[0], "escalate")
        self.assertEqual(jev_gate.decide({"relation": {"type": "choice", "confidence": 0.99}}, policy)[0], "escalate")
        self.assertEqual(jev_gate.decide({"relation": choice("maybe", 0.99)}, policy)[0], "escalate")

    def test_declared_questions_must_all_answer_with_their_type(self):
        policy = jev_gate.policy_of(GATE)
        # partial response: a declared question is missing -> escalate, even if the present one is clean
        self.assertEqual(jev_gate.decide({"risk": noul(0.1)}, policy, expected=GATE["questions"])[0], "escalate")
        # type swapped against the declaration -> escalate
        self.assertEqual(jev_gate.decide({"risk": choice("supports", 0.99), "relation": noul(0.1)}, policy,
                                         expected=GATE["questions"])[0], "escalate")
        # unexpected extra id -> escalate
        full = {"risk": noul(0.1), "relation": choice("says_nothing", 0.99)}
        self.assertEqual(jev_gate.decide(full, policy, expected=GATE["questions"])[0], "clean")
        self.assertEqual(jev_gate.decide({**full, "bonus": noul(0.1)}, policy, expected=GATE["questions"])[0], "escalate")

    def test_run_gate_passes_declared_questions(self):
        items = [{"id": "a", "state": "s1"}]
        transport = transport_with({'"s1"': {"risk": noul(0.1)}})  # relation missing
        out = jev_gate.run_gate(GATE, items, api_key="k", transport=transport)
        self.assertEqual(out["items"][0]["verdict"], "escalate")
        self.assertIn("missing", " ".join(out["items"][0]["reason"]))

    def test_choice_confidence_gate_is_inclusive(self):
        policy = jev_gate.policy_of(GATE)
        self.assertEqual(jev_gate.decide({"relation": choice("supports", 0.8)}, policy)[0], "flag")
        self.assertEqual(jev_gate.decide({"relation": choice("supports", 0.79)}, policy)[0], "escalate")

    def test_flag_beats_escalate_beats_clean(self):
        policy = jev_gate.policy_of(GATE)
        verdict, _ = jev_gate.decide({"risk": noul(0.9), "relation": choice("supports", 0.5)}, policy)
        self.assertEqual(verdict, "flag")
        verdict, _ = jev_gate.decide({"risk": noul(0.1), "relation": choice("supports", 0.5)}, policy)
        self.assertEqual(verdict, "escalate")


class RunGateTest(unittest.TestCase):
    def test_one_call_per_item_and_overall_verdict(self):
        items = [{"id": "a", "state": {"proposal": "p", "test": "t"}},
                 {"id": "b", "state": {"proposal": "p2", "test": "t2"}}]
        transport = transport_with({json.dumps(items[0]["state"], sort_keys=True): {"risk": noul(0.1)},
                                    json.dumps(items[1]["state"], sort_keys=True): {"risk": noul(0.9)}})
        gate = {"questions": {"risk": GATE["questions"]["risk"]}}
        out = jev_gate.run_gate(gate, items, api_key="k", transport=transport)
        self.assertEqual(len(transport.calls), 2)
        self.assertEqual({json.dumps(c["state"], sort_keys=True) for c in transport.calls},
                         {json.dumps(i["state"], sort_keys=True) for i in items})
        self.assertEqual(transport.calls[0]["model"], "jev-1.13.0")
        self.assertEqual([i["verdict"] for i in out["items"]], ["clean", "flag"])
        self.assertEqual(out["verdict"], "flag")
        self.assertEqual(out["jev"], "ok")

    def test_response_without_answers_escalates_that_item(self):
        transport = transport_with({'"s1"': {"risk": noul(0.1)}, '"s2"': None})
        gate = {"questions": {"risk": GATE["questions"]["risk"]}}
        items = [{"id": "a", "state": "s1"}, {"id": "b", "state": "s2"}]
        out = jev_gate.run_gate(gate, items, api_key="k", transport=transport)
        self.assertEqual([i["verdict"] for i in out["items"]], ["clean", "escalate"])
        self.assertEqual(out["jev"], "degraded")
        self.assertIn("no answers", out["error"])

    def test_dead_jev_escalates_every_item(self):
        def transport(url, headers, body, timeout):
            return 500, "boom"
        gate = {"questions": {"risk": GATE["questions"]["risk"]}}
        out = jev_gate.run_gate(gate, [{"id": "a", "state": "s"}], api_key="k", transport=transport)
        self.assertEqual(out["jev"], "dead")
        self.assertEqual(out["verdict"], "escalate")
        self.assertEqual(out["items"][0]["verdict"], "escalate")

    def test_missing_key_is_dead_not_crash(self):
        gate = {"questions": {"risk": GATE["questions"]["risk"]}}
        out = jev_gate.run_gate(gate, [{"id": "a", "state": "s"}], api_key=None, transport=None)
        self.assertEqual((out["jev"], out["verdict"]), ("dead", "escalate"))

    def test_no_items_is_clean_without_calls(self):
        transport = transport_with({})
        out = jev_gate.run_gate(GATE, [], api_key="k", transport=transport)
        self.assertEqual((out["verdict"], len(transport.calls)), ("clean", 0))


class CliTest(unittest.TestCase):
    """main() wires files, exit codes and --shadow; run_gate is patched so no key lookup or network happens."""

    def run_cli(self, verdict, extra=()):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            gate_path = Path(tmp, "gate.json"); gate_path.write_text(json.dumps(GATE))
            items_path = Path(tmp, "items.json"); items_path.write_text(json.dumps([{"id": "a", "state": "s"}]))
            out_path = Path(tmp, "evidence", "nested", "out.json")  # parent does not exist yet
            fake = {"verdict": verdict, "jev": "ok", "items": [], "usage": None, "wall_ms": 1}
            with patch.object(jev_gate, "run_gate", return_value=dict(fake)) as rg, \
                 patch.object(jev_gate.jev, "resolve_key", return_value="k"):
                code = jev_gate.main(["--gate", str(gate_path), "--items", str(items_path),
                                      "--out", str(out_path), *extra])
                self.assertEqual(rg.call_args.kwargs["api_key"], "k")
            return code, json.loads(out_path.read_text())

    def test_exit_codes_follow_the_verdict(self):
        for verdict, expected in (("clean", 0), ("flag", 3), ("escalate", 5)):
            code, out = self.run_cli(verdict)
            self.assertEqual((code, out["verdict"], out["gate"]), (expected, verdict, "gate"))

    def test_shadow_never_fails(self):
        code, out = self.run_cli("escalate", extra=["--shadow"])
        self.assertEqual((code, out["shadow"]), (0, True))

    def test_missing_key_reaches_run_gate_as_none(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(jev_gate.jev, "resolve_key", return_value=None):
            Path(tmp, "g.json").write_text(json.dumps(GATE)); Path(tmp, "i.json").write_text("[]")
            code = jev_gate.main(["--gate", str(Path(tmp, "g.json")), "--items", str(Path(tmp, "i.json")),
                                  "--out", str(Path(tmp, "o.json"))])
            self.assertEqual(code, 0)  # no items: clean without a call


class KeyFileTest(unittest.TestCase):
    """--key-file sits under --key and the environment, above the .env walk; run_gate patched so no live key is needed."""

    CLEAN = {"verdict": "clean", "jev": "ok", "items": [], "usage": None, "wall_ms": 1}

    def run_cli(self, key_file, env):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            gate_path = Path(tmp, "g.json"); gate_path.write_text(json.dumps(GATE))
            items_path = Path(tmp, "i.json"); items_path.write_text(json.dumps([{"id": "a", "state": "s"}]))
            out_path = Path(tmp, "o.json")
            with patch.dict(os.environ, env, clear=True), \
                 patch.object(jev_gate, "run_gate", return_value=dict(self.CLEAN)) as rg:
                code = jev_gate.main(["--gate", str(gate_path), "--items", str(items_path),
                                      "--out", str(out_path), "--key-file", str(key_file)])
            return code, rg

    def test_env_beats_key_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            key_file = Path(tmp, "seat.env")
            key_file.write_text("TYPESAFE_API_KEY=tsk-file-not-used\n")
            code, rg = self.run_cli(key_file, {"TYPESAFE_API_KEY": "tsk-env"})
            self.assertEqual(code, 0)
            self.assertEqual(rg.call_args.kwargs["api_key"], "tsk-env")

    def test_key_file_used_when_env_unset(self):
        with tempfile.TemporaryDirectory() as tmp:
            key_file = Path(tmp, "seat.env")
            key_file.write_text("TYPESAFE_API_KEY=tsk-file\n")
            code, rg = self.run_cli(key_file, {})
            self.assertEqual(code, 0)
            self.assertEqual(rg.call_args.kwargs["api_key"], "tsk-file")

    def test_missing_key_file_exits_2_naming_the_path_never_the_key(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp, "missing.env")
            gate_path = Path(tmp, "g.json"); gate_path.write_text(json.dumps(GATE))
            items_path = Path(tmp, "i.json"); items_path.write_text("[]")
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch.dict(os.environ, {}, clear=True), \
                 patch.object(jev_gate, "run_gate") as rg, \
                 contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as raised:
                    jev_gate.main(["--gate", str(gate_path), "--items", str(items_path),
                                   "--out", str(Path(tmp, "o.json")), "--key-file", str(missing)])
            self.assertEqual(raised.exception.code, 2)
            lines = stderr.getvalue().splitlines()  # exactly one line, naming the path
            self.assertEqual(len(lines), 1)
            self.assertIn(str(missing), lines[0])
            rg.assert_not_called()  # exits before any network call

    def test_unusable_key_file_exits_2_without_printing_its_contents(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp, "other.env")  # exists, holds no TYPESAFE_API_KEY
            bad.write_text("OTHER_KEY=tsk-fake-NEVER-PRINT\n")
            gate_path = Path(tmp, "g.json"); gate_path.write_text(json.dumps(GATE))
            items_path = Path(tmp, "i.json"); items_path.write_text("[]")
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch.dict(os.environ, {}, clear=True), \
                 patch.object(jev_gate, "run_gate") as rg, \
                 contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as raised:
                    jev_gate.main(["--gate", str(gate_path), "--items", str(items_path),
                                   "--out", str(Path(tmp, "o.json")), "--key-file", str(bad)])
            self.assertEqual(raised.exception.code, 2)
            out = stdout.getvalue() + stderr.getvalue()
            self.assertIn(str(bad), out)
            self.assertNotIn("tsk-fake-NEVER-PRINT", out)  # the file's contents never reach a stream
            rg.assert_not_called()


if __name__ == "__main__":
    unittest.main()
