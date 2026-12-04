"""seat_check: a /council seat log passes only with a finished reply and no tool call."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import seat_check  # noqa: E402


def pi_reply(text="PICK: A · CONFIDENCE: low", stop="stop"):
    return {"type": "message_end", "message": {"role": "assistant", "stopReason": stop, "content": [
        {"type": "thinking", "thinking": "..."}, {"type": "text", "text": text}]}}


def pi_end(will_retry=False):
    return {"type": "agent_end", "willRetry": will_retry}


def pi_seat(*events):
    """A pi log that ends the way a finished run does."""
    return lines(*events, pi_reply(), pi_end(), {"type": "agent_settled"})


def muse_event(payload_type, **payload):
    return {"id": "x", "payload_type": payload_type, "payload": payload}


def muse_task(kind, step="proposed"):
    return muse_event(f"task.lifecycle.{step}", event={"kind": step, "task_kind": kind})


def muse_reply(text="PICK: B · CONFIDENCE: high", terminal="completed"):
    return muse_event("run.terminal.completed", terminal=terminal, text=text)


def lines(*events):
    return [json.dumps(e) for e in events]


PI_USER = {"type": "message_end", "message": {"role": "user", "content": [
    {"type": "text", "text": 'the case quotes {"type":"tool_execution_start"} and tool.result'}]}}


class TestCheck(unittest.TestCase):
    def test_pi_reply_without_tools_passes(self):
        self.assertEqual(seat_check.check(pi_seat({"type": "agent_start"}, PI_USER)), [])

    def test_pi_tool_call_fails(self):
        log = pi_seat(PI_USER, {"type": "tool_execution_start", "toolName": "read",
                                "args": {"path": "/abs/outside/prior.md"}})
        self.assertTrue(seat_check.check(log))

    def test_muse_reply_without_tools_passes(self):
        log = lines(muse_task("model.meta.response"), muse_task("reminder.agent.goal-reminder"),
                    muse_event("run.lifecycle.started", prompt="case text names tool.read_file"),
                    muse_reply())
        self.assertEqual(seat_check.check(log), [])

    def test_muse_tool_task_fails_even_without_a_result(self):
        for kind in ("tool.read_file", "tool.search", "tool.bash", "agent.delegate"):
            with self.subTest(kind=kind):
                self.assertTrue(seat_check.check(lines(muse_task(kind), muse_reply())))

    def test_muse_tool_result_fails(self):
        log = lines(muse_event("tool.result", text="Read text file `../prior.md`."), muse_reply())
        self.assertTrue(seat_check.check(log))

    def test_log_without_a_finished_reply_fails(self):
        for log in ([], lines({"type": "agent_start"}), lines(PI_USER),
                    lines(pi_reply(text="  ")), lines(muse_task("model.meta.response")),
                    lines(muse_reply(terminal="failed")), lines(muse_reply(text=""))):
            with self.subTest(log=log):
                self.assertTrue(seat_check.check(log))

    def test_pi_run_that_did_not_end_in_a_successful_reply_fails(self):
        cut, retry = pi_reply(stop="error"), pi_end(will_retry=True)
        for name, log in {
            "partial reply": lines(cut, pi_end()),
            "reply, then a failed one": lines(pi_reply(), cut, pi_end()),
            "reply, then a tool turn": lines(pi_reply(), pi_reply(stop="toolUse"), pi_end()),
            "retry pending": lines(pi_reply(), retry),
            "ended, then retry pending": lines(pi_reply(), pi_end(), retry),
            "never ended": lines(pi_reply()),
            "no stop reason": lines(pi_reply(stop=None), pi_end()),
        }.items():
            with self.subTest(name):
                self.assertEqual(seat_check.check(log), ["no finished reply"])

    def test_pi_retry_that_ends_in_a_successful_reply_passes(self):
        log = lines(pi_reply(stop="error"), pi_end(will_retry=True), pi_reply(), pi_end())
        self.assertEqual(seat_check.check(log), [])

    def test_muse_run_whose_last_terminal_event_is_not_completed_fails(self):
        failed = muse_event("run.terminal.failed", terminal="failed", text="boom")
        self.assertEqual(seat_check.check(lines(muse_reply(), failed)), ["no finished reply"])

    def test_line_that_is_not_json_fails(self):
        self.assertTrue(seat_check.check(["not json"] + pi_seat()))


class TestMain(unittest.TestCase):
    def run_main(self, *logs):
        with tempfile.TemporaryDirectory() as td:
            paths = []
            for i, log in enumerate(logs):
                p = Path(td) / f"seat{i}.jsonl"
                p.write_text("\n".join(log) + "\n")
                paths.append(str(p))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                return seat_check.main(paths), out.getvalue()

    def test_exit_zero_only_when_every_log_passes(self):
        good, bad = pi_seat(), lines(muse_task("tool.read_file"), muse_reply())
        self.assertEqual(self.run_main(good, lines(muse_reply()))[0], 0)
        code, out = self.run_main(good, bad)
        self.assertEqual(code, 1)
        self.assertIn("seat1.jsonl", out)
        self.assertIn("tool.read_file", out)

    def test_no_log_is_an_error(self):
        self.assertEqual(self.run_main()[0], 1)


if __name__ == "__main__":
    unittest.main()
