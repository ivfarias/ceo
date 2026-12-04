#!/usr/bin/env python3
"""Check that each /council seat log holds a finished reply and no tool call.

Usage: seat_check.py <seat.jsonl>...
Exit 0 when every log passes; exit 1 and one line per reason otherwise.
Reads the pi (`--mode json`) and muse (`exec --json`) event streams.
"""
import json
import sys

# muse runs every step as a task; a seat may run only these kinds.
MUSE_TASKS = ("model.meta.response", "reminder.agent.")


def _pi_finished(reply, end):
    """pi: the last assistant message stopped cleanly with text, and the run ended with no retry."""
    return (reply is not None and reply.get("stopReason") == "stop"
            and any(part.get("type") == "text" and part.get("text", "").strip()
                    for part in reply.get("content") or [])
            and end is not None and not end.get("willRetry"))


def _muse_finished(kind, payload):
    """muse: the last terminal event is a completed run with text."""
    return (kind == "run.terminal.completed" and payload.get("terminal") == "completed"
            and bool((payload.get("text") or "").strip()))


def check(lines):
    """Return the reasons a seat log fails; an empty list means it passes.

    A reply counts only as the log's final state, never as one event among others.
    """
    reasons = []
    pi_reply = pi_end = None
    muse_terminal = ("", {})
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            reasons.append(f"line {number}: not JSON")
            continue
        kind = event.get("type") or event.get("payload_type") or ""
        payload = event.get("payload") or {}
        task = (payload.get("event") or {}).get("task_kind")
        if "tool" in kind:
            reasons.append(f"line {number}: tool event {kind}")
        elif task and not task.startswith(MUSE_TASKS):
            reasons.append(f"line {number}: task {task}")
        elif kind == "message_end" and (event.get("message") or {}).get("role") == "assistant":
            pi_reply = event["message"]
        elif kind == "agent_end":
            pi_end = event
        elif kind.startswith("run.terminal."):
            muse_terminal = (kind, payload)
    if not (_pi_finished(pi_reply, pi_end) or _muse_finished(*muse_terminal)):
        reasons.append("no finished reply")
    return reasons


def main(paths):
    if not paths:
        print("usage: seat_check.py <seat.jsonl>...")
        return 1
    failed = False
    for path in paths:
        with open(path, errors="replace") as log:
            for reason in check(log):
                failed = True
                print(f"{path}: {reason}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
