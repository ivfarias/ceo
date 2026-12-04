#!/usr/bin/env python3
"""Flag over-compressed prose (writing.md W2); exit 1 with one line per hit.

    python3 .agents/skills/_shared/scripts/check_prose.py <file.md> [...]

Catches a word glued to a long number (`reviews5552565840`, `merged0735201`)
and a short function word glued to a digit (`at22:15`). Code spans, fenced
blocks and URLs are skipped. Everything else in writing.md is judgment.
"""
import re
import sys
from pathlib import Path

GLUED = [
    (re.compile(r"\b[a-z]{3,}\d{4,}(?![a-z\d])"), "word glued to a number"),
    (re.compile(r"\b(?:at|on|in|of|to|by|for|from|and|or|is|was|per)\d+"), "word glued to a digit"),
]
SKIP = re.compile(r"`[^`]*`|https?://\S+")


def check(path):
    path = Path(path)
    out, fence = [], False
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        text = SKIP.sub(" ", line)
        for rx, why in GLUED:
            for m in rx.finditer(text):
                if re.fullmatch(r"[0-9a-f]{7,40}", m.group(0)):
                    continue  # a short commit sha, not glued words
                out.append(f"{path.name}:{n}: {why}: `{m.group(0)}` (writing.md W2: put the space back)")
    return out


def main(argv=None):
    paths = sys.argv[1:] if argv is None else argv
    problems = [p for f in paths for p in check(f)]
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
