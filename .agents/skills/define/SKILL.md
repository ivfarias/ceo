---
name: define
description: Use when starting a new feature, project, or change before any plan exists, or when the user says /define, "spec this", "let's define", or asks what to build. Interviews first, then writes the spec and the repo's quality bar.
---

# /define — interview first, then write the spec

Owner: root (this session). Human decides; root asks and writes. No code, no plan.

```
interview ──► fact finders ──► spec-risk gate ──┬─ clean ──────────────────┐
 (human)      (routine, ∥)            (optional Jev) └─ flag ──► griller ─┴──► spec.md + CONSTRAINTS.md ──► handoff
```

| Node | Owner | Input | Output | Verify | Stop |
| --- | --- | --- | --- | --- | --- |
| interview | root ↔ human | request | settled decisions | frontier empty | human unavailable: write `status: blocked` with the open frontier |
| fact finders | routine read-only worker or root | one fact each | cited evidence | `file:line` or URL per fact | two failed lookups on one fact: record "unknown", move on |
| spec-risk gate | `jev_gate.py` | ≤8 (proposal, evidence) pairs | clean / flag / escalate | out file written | Jev disabled or unavailable: root checks risks against evidence |
| griller | fresh read-only reviewer per [runner.md](../_shared/runner.md), or root | pairs whose verdict is flag or escalate | settled or reopened decisions | ≤2 rounds | round cap: root decides, records uncertainty |

## Steps

1. **Interview** with the [grilling procedure](../_shared/grilling.md), owner = human. Rounds cover, in dependency order: goal and the measurable outcome; users; acceptance criteria as commands or observable behavior; stack and the libraries already present; boundaries as three lists, **always do / ask first / never do**. Facts are never asked of the human. Each question carries a recommended answer. "Looks fine" settles nothing; a decision is settled when the human picks or states it.
2. **Facts.** For every frontier question that needs the environment, use the routine tier in [runner.md](../_shared/runner.md). When delegating, keep briefs read-only and use one fact per dispatch. Library capabilities go through [context7.md](../_shared/context7.md) before anything custom enters the spec.
3. **Spec-risk gate.** Root prepares at most 8 pairs in 2 minutes: each proposal in the draft against an existing test, contract, or simpler alternative, as `{"id", "state": {"goal", "proposal", "evidence"}}`, saved under the item's `evidence/` folder (`mkdir -p` it first). If the workflow profile enables Jev, run:

   ```bash
   python3 .agents/skills/_shared/jev/jev_gate.py --gate .agents/skills/define/jev/spec-risk.json \
     --items work/queued/<item>/evidence/spec-risk-items.json --out work/queued/<item>/evidence/spec-risk.json
   ```

   A clean result skips the griller. When Jev is disabled or unavailable, root checks the pairs against the cited evidence and escalates only unresolved material risks. Review flagged or escalated risks with the [griller prompt](../_shared/grilling.md#griller-prompt) on the pairs whose verdict is flag or escalate, nothing else; root answers, and relays to the human any decision that is the human's. Never run the gate and a full grill on the same decisions.
4. **Write** `work/queued/<YYYY-MM-DD>-<name>/spec.md` with these headings: Goal, Users, Acceptance criteria, Stack, Boundaries (always / ask first / never), Commands (install, test, build, lint, run), Structure, Style, Tests, Settled decisions (with evidence), Open questions. Write `CONSTRAINTS.md` at the repo root when it is missing, and update it when the quality bar changed: the commands that must pass, test pyramid 80/15/5 unit/integration/e2e, about 100 lines per commit, source-cited framework choices, and the three boundary lists (always do / ask first / never do). The always-do list is the standing authorization `/ship` reads; `/ship` enforces the rest.
5. **Handoff** per [handoff.md](../_shared/handoff.md): `next: /tasks`.

## Rules

- State assumptions in the spec; an unstated assumption is an open question.
- A simpler approach that meets the goal goes in the spec as the recommendation, with the rejected one and why.
- Nothing in this skill pushes, deploys, publishes, or contacts anyone.
