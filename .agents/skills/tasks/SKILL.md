---
name: tasks
description: Use when a spec exists in work/queued and needs an implementation plan, or when the user says /tasks, "break it down", "plan the work", or "write the plan". Breaks the spec into small, dependency-ordered tasks with acceptance criteria. Writes no code.
---

# /tasks — break it into small tasks, write no code

Owner: root. The human approves the plan once; that is the only human gate before `/build auto` runs.

```
read spec + CONSTRAINTS ──► task graph ──► plan.md ──► HUMAN APPROVES ──► handoff
                              (DAG)                      (once)
```

| Node | Owner | Verify | Stop |
| --- | --- | --- | --- |
| task graph | root, [task-graphs.md](../_shared/task-graphs.md) | every task has a criterion that is a command or a test; no fake edges | a task cannot get a verifiable criterion: it goes back to `/define` as an open question |
| plan.md | root | `check_plan.py` exits 0; each task ≤ about 100 changed lines, one writer per file | spec contradicts CONSTRAINTS.md: stop, name the line |
| approval | human | `Approved: <name> <date>` line in plan.md | "looks fine" is not a yes; ask for the word |

## Steps

1. Read `work/queued/<item>/spec.md`, `CONSTRAINTS.md`, and the code the spec names. No new interviews; a gap in the spec is a `/define` question, recorded and sent back.
2. Draw the task graph. A task is one job a single worker could own: write the failing test, make it pass, commit. Edges only where a task consumes another's result. Mark tasks that can run side by side. If every task needs the full picture, say so: one worker, sequential.
3. Write `plan.md` next to the spec:

   ```markdown
   # Plan — <item>
   Spec: spec.md · Constraints: ../../../CONSTRAINTS.md
   Approved: (pending)

   ## T1 <imperative title>
   depends on: — | T0
   files: <create / modify path:lines / test>
   acceptance: <command and expected output, or test name and expected failure then pass>
   notes: <settled decision or documentation evidence it relies on>
   ```

   Order by dependencies. Name the framework or library choice per task with its source (Context7 record or official doc URL). Mark tasks that touch auth, migrations, payments, deploys, secrets, or deletions with `gate: human`; `/build` stops before them.
4. Run `python3 .agents/skills/tasks/scripts/check_plan.py work/queued/<item>/plan.md` and fix every line it prints. Then present the plan to the human as a short table: task, criterion, size. Ask for approval. When given, write the `Approved:` line. If changes are asked, revise and ask again; approval is on the final text.
5. Handoff per [handoff.md](../_shared/handoff.md): `next: /build auto` when approved, `next: human` when not.

## Rules

- No code, no scaffolding, no "while we're here" tasks. Every task traces to a spec line.
- Small enough to verify beats small enough to describe: a task whose criterion is "works" is not a task.
