#!/usr/bin/env python3
"""List worktrees and stray worktree dirs in buckets; advice, never removal.

    python3 .agents/skills/_shared/scripts/worktree_audit.py [--repo .] [--base origin/main]

Buckets: `remove-safe` (clean, and its HEAD is already in --base), `keep`
(uncommitted changes or commits not in --base), `stray` (a dir under
.claude/worktrees/ or .worktrees/ that git does not know as a worktree, or a
registered worktree whose dir is gone).
The main checkout is never listed. Removing anything is the reader's call.
"""
import argparse
import subprocess
import sys
from pathlib import Path

DIRS = (".claude/worktrees", ".worktrees")


def _git(cwd, *a):
    r = subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout


def _worktrees(repo):
    _, out = _git(repo, "worktree", "list", "--porcelain")
    paths = [Path(l[9:]).resolve() for l in out.splitlines() if l.startswith("worktree ")]
    return paths[1:]  # the first entry is the main checkout


def audit(repo, base="origin/main"):
    repo = Path(repo).resolve()
    rows = []
    known = _worktrees(repo)
    for wt in known:
        if not wt.is_dir():
            rows.append({"path": str(wt), "bucket": "stray",
                         "why": "registered but missing; `git worktree prune` clears it"})
            continue
        code, dirty = _git(wt, "status", "--porcelain")
        merged = _git(wt, "merge-base", "--is-ancestor", "HEAD", base)[0] == 0
        why = ("`git status` failed" if code else "uncommitted changes" if dirty.strip()
               else "" if merged else f"commits not in {base}")
        rows.append({"path": str(wt), "bucket": "keep" if why else "remove-safe",
                     "why": why or f"clean, HEAD in {base}"})
    for d in DIRS:
        for p in sorted((repo / d).glob("*")) if (repo / d).is_dir() else []:
            if p.is_dir() and p.resolve() not in known:
                rows.append({"path": str(p), "bucket": "stray", "why": "not a registered worktree"})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--base", default="origin/main")
    a = ap.parse_args(argv)
    for r in audit(a.repo, a.base):
        print(f"{r['bucket']}\t{r['path']}\t{r['why']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
