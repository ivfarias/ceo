# CONSTRAINTS.md — <repo> constitution

The quality bar every spec, plan and change must meet. Amend by editing this file (and saying why in the commit); never by violating it. `/define` proposes amendments when a spec collides; `/ship` refuses GO on a violated gate; `onboard.py --check` reports a gate whose enforcement no longer runs.

## Principles

### MUST
<!-- one per line: principle — rationale — enforced by: <command | grep | Jev question> -->
- Every behavior change ships a test that failed before it — a passing-first test proves nothing — enforced by: `/build` RED step and `/ship` test-engineer.
-

### SHOULD
<!-- violate only with a written reason in the handoff -->
-

## Quality gates
<!-- commands that must pass; the whole chain runs at /inspect readiness and in CI; /build runs each task's targeted selection -->
| gate | command | enforced by |
| --- | --- | --- |
| tests | `<detected test command>` | `/inspect` readiness, `/ship` readiness, CI |
| build | `<detected build command or none>` | `/inspect` readiness, CI |
| lint | `<detected lint command or none>` | `/inspect` readiness, CI |

## Project standards
<!-- from the repo's own evidence: structure, test layout, naming, commit size -->
- Commits: about 100 changed lines, one task each.
- Tests live in `<detected>`; named `<detected pattern>`.
-

## Technical constraints
<!-- required / forbidden technologies; dependency policy with evidence (lockfile, pins) -->
-

## Boundaries
<!-- the standing authorization /ship reads; outward actions default to ask first -->
- Always do: run the gates above; write inside this repo; commit per task.
- Ask first: push, open a PR, deploy, delete data, contact people, add a dependency.
- Never: expose secrets; `git stash`; edit files outside the task's ownership.
