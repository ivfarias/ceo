#!/usr/bin/env python3
"""Check the shape of a /tasks plan.md; exit 1 with one line per problem.

    python3 .agents/skills/tasks/scripts/check_plan.py <plan.md> [--approved]

Every `## <ID> <title>` (or `### <ID> — <title>`) block needs `depends on:` and `acceptance:`; an
acceptance names a command (a backtick span) or a test unless the task carries
`gate: human` (a human observes it); `files:` is optional for tasks that change
no file (a review, a live check); ids are unique;
dependencies name known tasks and form no cycle. `--approved` also requires an
`Approved:` line that is not `(pending)` (what /build needs).
"""
import argparse
import re
import sys
from pathlib import Path

TASK = re.compile(r"^#{2,3}\s+([A-Z]\d+[a-z]?)\b")  # `## T1 title`, `### T1 — title`
FIELD = re.compile(r"^(depends on|files|acceptance|notes|gate):\s*(.*)$", re.I)
REQUIRED = ("depends on", "acceptance")


def _unfenced(lines):
    """(line no, line) outside ``` fences: examples never count as plan text."""
    fence = False
    for n, line in enumerate(lines, 1):
        if line.startswith("```"):
            fence = not fence
        elif not fence:
            yield n, line


def _blocks(lines):
    """[(id, heading line no, {field: (line no, text)})], code fences skipped."""
    blocks, fence, field = [], False, None
    for n, line in enumerate(lines, 1):
        if line.startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        m = TASK.match(line)
        if m:
            blocks.append((m.group(1), n, {}))
            field = None
        elif line.startswith("#"):
            field = None
            if blocks and line.startswith("## "):
                blocks.append((None, n, {}))  # a non-task section ends the task
        elif blocks and blocks[-1][0]:
            f = FIELD.match(line)
            if f:
                field = f.group(1).lower()
                blocks[-1][2][field] = (n, f.group(2))
            elif field and line.strip():
                ln, text = blocks[-1][2][field]
                blocks[-1][2][field] = (ln, f"{text} {line.strip()}".strip())
    return [b for b in blocks if b[0]]


def _cycle(deps):
    state = {}

    def visit(t):
        state[t] = 1
        for d in deps.get(t, ()):
            if state.get(d) == 1 or (d not in state and d in deps and visit(d)):
                return True
        state[t] = 2
        return False

    return next((t for t in deps if t not in state and visit(t)), None)


def check(path, approved=False):
    path = Path(path)
    lines = path.read_text().splitlines()
    out = []

    def bad(n, msg):
        out.append(f"{path.name}:{n}: {msg}")

    if approved:
        appr = next(((n, l) for n, l in _unfenced(lines) if l.startswith("Approved:")), None)
        if not appr:
            bad(1, "no `Approved:` line")
        elif re.match(r"Approved:\s*(\(pending\))?\s*$", appr[1]):
            bad(appr[0], "`Approved:` is still pending")
    blocks = _blocks(lines)
    if not blocks:
        bad(1, "no task blocks (`## T1 <title>`)")
    ids, deps = {}, {}
    for tid, n, fields in blocks:
        if tid in ids:
            bad(n, f"task id {tid} repeats (first at line {ids[tid]})")
            continue
        ids[tid] = n
        for f in REQUIRED:
            if not fields.get(f, (0, ""))[1]:
                bad(fields.get(f, (n,))[0], f"{tid} has no `{f}:`")
        acc = fields.get("acceptance", (n, ""))
        human = fields.get("gate", (0, ""))[1].startswith("human")
        if acc[1] and not human and "`" not in acc[1] and not re.search(r"\btests?\b", acc[1], re.I):
            bad(acc[0], f"{tid} acceptance names no command or test")
        deps[tid] = re.findall(r"\b[A-Z]\d+[a-z]?\b", fields.get("depends on", (0, ""))[1])
    for tid, ds in deps.items():
        for d in ds:
            if d not in ids:
                bad(ids[tid], f"{tid} depends on unknown task {d}")
    c = _cycle({t: [d for d in ds if d in ids] for t, ds in deps.items()})
    if c:
        bad(ids[c], f"dependency cycle through {c}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("plan")
    ap.add_argument("--approved", action="store_true", help="also require a non-pending Approved: line")
    a = ap.parse_args(argv)
    problems = check(a.plan, approved=a.approved)
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
