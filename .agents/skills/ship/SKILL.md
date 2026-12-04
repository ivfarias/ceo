---
name: ship
description: Use when an item has passed /inspect and should go out, or when the user says /ship, "ready to merge?", "go/no-go", or "open the PR". Reviewers scaled to risk (one or three), one merged report, one decision.
---

# /ship — reviewers scaled to risk, one decision

Owner: root merges and decides; opening or pushing a PR is allowed only when `CONSTRAINTS.md`'s always-do list names it, otherwise the human does it.

```
readiness check (code) ──► code-reviewer ─┐
                           security-auditor ├──► merged report ──► merge-blocker gate (optional Jev, shadow) ──► draft PR ──► CI ──► GO / NO-GO ──► merge (always-do) ──► active → done
                           test-engineer  ─┘   (one reviewer for a low-risk diff)
```

| Node | Owner | Verify | Stop |
| --- | --- | --- | --- |
| readiness | shell, below | all files present, todo all ticked, inspect.md has no open Critical/Important | any check fails: `next:` the skill that owns it |
| reviewers | read-only routes per [runner.md](../_shared/runner.md); count by risk, below | each returns findings with `file:line` on its own axis | unavailable reviewers: cover their questions and record who reviewed |
| merged report | root | quality, security, performance, accessibility, infra, docs: each a line with evidence | — |
| merge-blocker gate | `jev_gate.py --shadow` | log written next to the report | shadow mode provides advisory findings |
| draft PR | root, when `CONSTRAINTS.md`'s always-do list names it; else the human | CI runs on pull requests here, not on branch pushes, so the PR exists before the CI gate | not authorized: `next: human` with the ready branch and the report |
| decision | root, then human on NO-GO | GO only with CI green on the draft, a ledger verdict on the PR head, both suites where the repo has them, no blocking finding and no path the constitution reserves for a human; bot reviews are advisory | — |

## Steps

1. Readiness, from the repo root:

   ```bash
   I=work/active/<item>; test -f CONSTRAINTS.md && test -f $I/spec.md && test -f $I/plan.md && grep -q '^Approved: [^(]' $I/plan.md \
     && test -f $I/todo.md && ! grep -q '^- \[ \]' $I/todo.md && test -f $I/inspect.md && ! grep -qE '^- \[(Critical|Important)\]' $I/inspect.md \
     && python3 .agents/skills/onboarding/scripts/onboard.py --check >/dev/null \
     && echo READY || echo NOT-READY
   ```

2. Pick the reviewer count from the diff. **Low risk** (only docs, skill text, configuration or tests change): one fresh read-only reviewer with the three questions below in one brief. **Runtime risk** (runtime code, a seat, credentials, infra, a dependency or CI change; one runtime-risk file makes the whole diff runtime risk, and so does a path the constitution reserves for a human): three fresh read-only reviewers in parallel when available. Dispatch per [runner.md](../_shared/runner.md), on a snapshot built as in `/inspect` step 1, each with a different question:
   - **code-reviewer**: correctness, readability, architecture against the spec and CONSTRAINTS.md; docs updated for what changed.
   - **security-auditor**: OWASP top 10, secrets in diff or history, dependency changes, permission or infra changes.
   - **test-engineer**: every behavior change has a test that failed first (check the commits), pyramid 80/15/5, mutation spot-check of two tests, accessibility checks where UI changed.
   If a route is unavailable, root covers its questions and labels that pass self-review. Apply any independent-review requirement in `CONSTRAINTS.md`.
3. Merge into `work/active/<item>/ship.md`: one line per axis (quality, security, performance, accessibility, infra, docs) with verdict and evidence; findings that block, in the `/inspect` format. Run `python3 .agents/skills/_shared/scripts/check_prose.py work/active/<item>/ship.md` and rewrite every line it prints ([writing.md](../_shared/writing.md) W2). Earlier handoff blocks stay as written; the file is append-only.
4. If Jev is enabled, run the blocker gate in shadow on each finding with `{"finding", "constraints": <CONSTRAINTS.md>}` (`--items evidence/ship-blockers-items.json --out evidence/ship-blockers.json --shadow`); name the out file in the report. It informs, it does not decide.
5. **Verdict, draft PR, then CI.** When no blocking finding remains and tests and build are green locally, record the verdict on the head commit: `python3 .agents/skills/ship/scripts/ledger.py add work/active/<item> test-verified ship.md <reviewer roles>` (`failed` instead when a finding blocks or a local check is red). A verdict covers only the sha it names; commits that change only records (`work/`, STATUS.md, DECISIONS.md, docs/decisions-log.md) carry it, so committing ship.md and the ledger does not void it. Then open the PR as a draft with the report summary in the body, if `CONSTRAINTS.md`'s always-do list covers it; otherwise `next: human` with the ready branch. Wait for its checks.
6. **GO / NO-GO.** GO when CI is green on the draft, no blocking finding remains, and `python3 .agents/skills/ship/scripts/ledger.py check work/active/<item> --sha <PR head>` exits 0. A code commit after the verdict voids it; review the new head first.
   - **Live verdict.** When the diff touches a `paths:` line of a feature map in `.agents/verify/features/` and that map has sub-features not marked `(post-merge)`, the check takes `--min live-verified`; run `/verify` on the head first. Sub-features marked `(post-merge)` (they need the deployed system) run through `/verify` after the merge, and a failure there opens a follow-up item. When a doctor cannot run here (missing credentials or host), GO takes `test-verified` only with a recorded human yes, quoted in ship.md.
   - **On GO:** `git mv work/active/<item> work/done/<item>` and commit it on the branch (records only, so the verdict carries), then push. The push makes a new head: wait for CI on it and rerun `ledger.py check work/done/<item> --sha <new head>` before going on. Then mark the PR ready for review, and merge it when `CONSTRAINTS.md`'s always-do list names merge and the diff touches no path the constitution reserves for a human (else `next: human` with the PR).
   - **Signals.** Among external signals GO waits for CI only; a blocking finding still blocks. A bot review (Copilot) is advisory: read it once after merge, and a real finding becomes a task in a follow-up PR.
   - **NO-GO:** the draft stays, `next: /build` with the blocking findings as tasks, or `next: human` when the block is a decision.
7. **Worktrees.** After GO, run `python3 .agents/skills/_shared/scripts/worktree_audit.py` and list its rows in the handoff. Remove nothing yet: a clean, merged worktree can still hold ignored evidence (`work/**/evidence/*.jsonl`, `sessions/`) that `/reflect` reads. `/reflect` removes this item's own worktree when it finishes; other rows stay, because another session may own them.
8. Handoff per [handoff.md](../_shared/handoff.md): `next: /reflect` on GO.

## Rules

- **CI red.** A suspected flake gets one fresh re-run, at most once per PR. A second failure the same way was never a flake: read the logs and fix it, or `next: /test`. A failure outside the diff points at a stale base; check with `git merge-base --is-ancestor origin/main HEAD` before touching code. Never skip, disable or loosen a test to get green; never change code only to quiet a bot.

- Push, PR, merge and deploy are human-gated edges unless `CONSTRAINTS.md`'s always-do list names them; the gate sits immediately before the action.
- A report never claims a fix its merged head lacks; post-open fixes go in a follow-up.
- One `/ship` round per PR: GO or NO-GO, then stop. Another round needs new commits from `/build` or a recorded human decision.
