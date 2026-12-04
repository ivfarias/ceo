#!/usr/bin/env python3
"""Verdicts keyed by commit: a new sha voids every earlier verdict.

    python3 .agents/skills/ship/scripts/ledger.py add <item> <verdict> <evidence> <reviewer> [--sha S]
    python3 .agents/skills/ship/scripts/ledger.py check <item> [--sha S] [--min V]

Rows go to <item>/ledger.tsv (ts, sha, verdict, evidence, reviewer). `check`
prints the best verdict recorded for that sha and exits 0 when it
reaches --min (default test-verified); a `failed` or `blocked` row on the sha
wins over any pass. Otherwise it prints NOT-VERIFIED and exits 1. The sha
defaults to `git rev-parse HEAD`. CI green is an input to a verdict, not one.
Verdicts carry to a descendant sha when the commits between change only
record paths (work/, STATUS.md, DECISIONS.md, docs/decisions-log.md): writing
ship.md and this ledger must not void the verdict it records. All carried
rows count together: a stop on any of them still wins.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

COLUMNS = ("ts", "sha", "verdict", "evidence", "reviewer")
LADDER = ("type-check-only", "test-verified", "live-verified")  # weakest first
STOPS = ("failed", "blocked")
RECORDS = ("work/", "STATUS.md", "DECISIONS.md", "docs/decisions-log.md")


def _head(repo):
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True,
                          capture_output=True, text=True).stdout.strip()


def _flat(s):
    return " ".join(str(s).split())


def add(item, verdict, evidence, reviewer, sha):
    path = Path(item) / "ledger.tsv"
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a") as f:
        if new:
            f.write("\t".join(COLUMNS) + "\n")
        row = (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), sha, verdict, evidence, reviewer)
        f.write("\t".join(map(_flat, row)) + "\n")


def _records_only(repo, old, new):
    """True when old is an ancestor of new and only RECORDS paths differ."""
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, capture_output=True).returncode
    excludes = [f":(exclude){p}" for p in RECORDS]
    return git("merge-base", "--is-ancestor", old, new) == 0 \
        and git("diff", "--quiet", old, new, "--", ".", *excludes) == 0


def _shas(item):
    path = Path(item) / "ledger.tsv"
    rows = path.read_text().splitlines()[1:] if path.exists() else []
    return list(dict.fromkeys(r.split("\t")[1] for r in reversed(rows) if "\t" in r))


def best(item, shas):
    """The verdict that stands for shas: a stop if any, else the highest pass, else None."""
    path = Path(item) / "ledger.tsv"
    rows = [l.split("\t") for l in path.read_text().splitlines()[1:]] if path.exists() else []
    verdicts = [r[2] for r in rows if len(r) == len(COLUMNS) and r[1] in shas]
    stop = next((v for v in verdicts if v in STOPS), None)
    passes = [v for v in verdicts if v in LADDER]
    return stop or (max(passes, key=LADDER.index) if passes else None)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("item")
    a.add_argument("verdict", choices=LADDER + STOPS)
    a.add_argument("evidence")
    a.add_argument("reviewer")
    c = sub.add_parser("check")
    c.add_argument("item")
    c.add_argument("--min", default="test-verified", choices=LADDER)
    for p in (a, c):
        p.add_argument("--sha")
        p.add_argument("--repo", default=".")
    args = ap.parse_args(argv)
    sha = args.sha or _head(args.repo)
    if args.cmd == "add":
        add(args.item, args.verdict, args.evidence, args.reviewer, sha)
        return 0
    carried = [s for s in _shas(args.item) if s != sha and _records_only(args.repo, s, sha)]
    v = best(args.item, {sha, *carried})
    if v in LADDER and LADDER.index(v) >= LADDER.index(args.min):
        print(f"{v} {sha}" + (f" (with {len(carried)} earlier sha(s): records only since)" if carried else ""))
        return 0
    print(f"NOT-VERIFIED {sha}" + (f" ({v})" if v else ""))
    return 1


if __name__ == "__main__":
    sys.exit(main())
