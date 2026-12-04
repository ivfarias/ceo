---
name: build
description: Use when an approved plan exists in work/queued and should be implemented, or when the user says /build, /build auto, "implement the plan", or "start building". Runs every task test-first in dependency order with one commit per task. `auto` runs without pausing between tasks.
---

# /build [auto] — every task, test-first, in dependency order

Owner: root integrates and verifies; a selected worker or root implements. Precondition: `plan.md` carries an `Approved:` line. On a first build (the item is still in `work/queued/`), `python3 .agents/skills/tasks/scripts/check_plan.py --approved <item>/plan.md` must also exit 0; a rework round in `work/active/` checks only the `Approved:` line, so plans written before the checker keep moving. Otherwise stop with `next: /tasks` and the lines it printed.

```
queued → active ──► for each ready task (∥ when independent):
                      RED ──► GREEN ──► CHECK ──► spec-compliance gate ──┬─ clean ──► COMMIT ──► tick todo ─┐
                                                        (optional Jev)            └─ flag ──► spec reviewer ─────────┘
                    doubt-driven review after every serious decision claim ──► handoff
```

| Node | Owner | Verify | Stop (2 attempts, then escalate) |
| --- | --- | --- | --- |
| RED | worker | test fails for the expected reason, not an error | passes immediately: the test checks existing behavior; rewrite it, twice at most, then `status: blocked` |
| GREEN | worker | minimum code; the one test passes | cannot pass after 2 tries: `status: blocked`, name the failing assertion |
| CHECK | root | the task's own tests plus the targeted selection for the files it touched; the full test, build and lint chain from CONSTRAINTS.md runs once per item, at `/inspect` readiness, and again in CI | a targeted test breaks: two fixes, then stop |
| spec-compliance gate | `jev_gate.py` | out file per task | flag or escalate: route the flagged questions to a reviewer. The implementer fixes them and rechecks once. |
| COMMIT | root | one commit per task, about 100 lines | diff exceeds it: split the task in todo.md |
| doubt-driven review | fresh read-only reviewer per [runner.md](../_shared/runner.md), or root | each decision claim attacked with evidence, within grilling.md's 2-round cap | claim falls: reconcile, record, re-run affected tasks |

## Steps

1. First build: `git mv work/queued/<item> work/active/<item>`; `mkdir -p work/active/<item>/evidence`; write `todo.md` as a `- [ ]` checklist of the plan's tasks in dependency order with their criteria (`- [x]` when done; `/ship` greps it). Rework, when `/test`, `/inspect` or `/ship` sent the item back and it is already in `work/active/`: no move; append the findings as new `- [ ]` tasks to the existing `todo.md`, each with its failing test or finding as the criterion, and continue the loop from there.
2. For each ready task, select the tier per [runner.md](../_shared/runner.md) and use the [worker prompt](../_shared/worker-prompt.md). Run the brief in the current session when no worker is available. When a new library or API question appears during the task, the implementer runs the procedure in [context7.md](../_shared/context7.md) before writing custom behavior. Independent tasks run in parallel only when their file ownership is disjoint; one writer per file. Trivial one-line tasks root does itself, with the test, and skips the gate below.
3. Accept a worker's result only after root re-runs the worker's test selection (never the full suite per task), reads the diff, and compacts what is longer than needed. Check each deliverable against the diff and test results. If Jev is enabled, run the gate on `{"task": <the brief's deliverables: what to create or modify and the acceptance criteria; never its process rules, its VERIFY list, or the whole spec>, "diff": <diff>}` where diff is `git diff` plus the contents of `git ls-files --others --exclude-standard` for the task's files:

   ```bash
   python3 .agents/skills/_shared/jev/jev_gate.py --gate .agents/skills/build/jev/spec-compliance.json \
     --items work/active/<item>/evidence/T<n>-spec-items.json --out work/active/<item>/evidence/T<n>-spec.json
   ```

4. Commit with a message naming the task; tick it in `todo.md`. Without `auto`, pause here and ask the human for feedback; with `auto`, continue to the next ready task.
5. **Doubt-driven review.** After any decision a worker or root made beyond the plan's text (a data model, a dependency, a shortcut), route the claim to a fresh read-only reviewer with the [griller prompt](../_shared/grilling.md#griller-prompt), owner = root, scope = that claim, bounded by grilling.md's caps. If no reviewer is available, root tests the claim against the evidence and records the self-review. Reconcile before the next task that depends on it.
6. Handoff per [handoff.md](../_shared/handoff.md): `next: /test`.

## Always stop and ask the human

A test that will not pass after two attempts, a broken build, an ambiguous spec line, and any task marked `gate: human`: auth, migrations, payments, deploys, secrets, deletions. Write `status: blocked` with the one question, then stop.

## Rules

- Tests are written before production code; a test that passes on first run proves nothing. AGENTS.md section 7 governs.
- Thin vertical slices: implement, test, verify, commit. No scaffolding for later tasks.
- The full chain runs once locally, at `/inspect` readiness, and once in CI, not per task and not again in `/test`: a five-minute suite run per task is what made the seat port take 88 minutes for six tasks (2026-10-07).
- Workers never see credentials; briefs forbid push, deploy, publish, contact, `git stash`.
