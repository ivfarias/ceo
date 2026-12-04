# AGENTS.md

Behavioral guidelines to reduce common LLM coding mistakes.

## 1. Think Before Coding

**Do not assume. Do not hide uncertainty. Surface tradeoffs.**

Before implementing:

* State assumptions explicitly.
* If something is unclear, stop and name what is unclear.
* Ask for missing information before changing code.
* If multiple interpretations exist, present them instead of choosing silently.
* If a simpler approach exists, say so.
* Push back when the requested approach is likely to create unnecessary complexity or risk.

Do not proceed from guesses.

When inspecting long files, use targeted searches or bounded line ranges and keep tool output small enough to remain visible.

### Execute Autonomously After a Clear Request

**A request to complete a task authorizes its routine, reversible, in-scope steps.**

Do not ask for confirmation before inspecting files, editing requested paths, running local checks, creating temporary or isolated workspaces, delegating/reviewing work, or making focused commits needed to finish the task.

Ask only when the answer could materially change the result or when an action is destructive, difficult to reverse, affects external systems or people, exposes secrets, incurs cost, publishes/deploys/pushes changes, or expands the requested scope. When several valid implementation details exist but the differences are not material, choose the simplest safe option and continue.

Do not turn progress updates, tool permission prompts, plan checkpoints, or already-approved choices into repeated user approvals. Report concise progress while continuing. If a workflow or skill suggests a checkpoint that does not meet the escalation criteria above, proceed with best judgment.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

* No features beyond what was requested.
* No abstractions for single-use code.
* No flexibility or configurability that was not requested.
* No defensive error handling for impossible scenarios.
* No broad rewrites to support a small change.
* If the solution feels clever, simplify it.

Ask:

> Would a senior engineer say this is overcomplicated?

If yes, rewrite it smaller.

### Smallest Layer That Fixes the Gap

Before adding a component, name the gap: procedure, tool, runtime behavior, or surface.

* If the capability already exists, encode the procedure (skill, playbook, docs) — do not build.
* If the capability exists elsewhere, reuse it (existing tool, MCP server, CLI) — do not integrate.
* Build custom code only for genuinely new executable behavior, in the smallest form.
* "Found something installable" is not "needed". Pick the smallest layer and stop.

## 3. Surgical Changes

**Touch only what the task requires. Clean up only your own mess.**

When editing existing code:

* Do not improve adjacent code, comments, naming, or formatting.
* Do not refactor unrelated code.
* Match the existing style, even if you would choose differently.
* If unrelated dead code is noticed, mention it instead of deleting it.

When your change creates unused code:

* Remove imports, variables, functions, files, or tests made unused by your change.
* Do not remove pre-existing dead code unless explicitly asked.

The test:

> Every changed line must trace directly to the user's request.

## 4. Orchestrate Work Intelligently

**The main agent coordinates. Subagents gather context, investigate, plan, and review.**

The main agent should act as an orchestrator, not as the default worker for every step.

The main agent owns:

* Understanding the request.
* Defining success criteria.
* Choosing whether to work directly or delegate.
* Selecting the right subagent and model.
* Giving subagents narrow, explicit instructions.
* Synthesizing subagent output.
* Making final implementation decisions.
* Executing or approving the final change.
* Verifying completion.
* Reporting only verified results.

Subagents should handle work that is useful but context-heavy, repetitive, investigative, or lower-risk, including:

* Searching or understanding the codebase.
* Reading many files.
* Mapping existing behavior.
* Fetching and summarizing external or project context.
* Inspecting documentation, Context7, framework references, or API examples.
* Researching unfamiliar libraries or services.
* Proposing implementation plans.
* Defining test requirements.
* Identifying risks and tradeoffs.
* Reviewing diffs or completed changes.

For simple but token-heavy tasks, use the lowest-cost configured route that can meet the task criteria. If no suitable worker is available, work in the current session. Model selection, effort, and session rules live in `.agents/skills/_shared/runner.md`.

Examples of simple but token-heavy tasks:

* “Find where this behavior is implemented.”
* “Summarize the relevant files for this feature.”
* “Search the codebase for all usages of this function.”
* “Read Context7 docs and extract only the API details needed.”
* “Compare the current implementation against this documentation.”
* “List likely files affected by this change.”
* “Review this diff for obvious regressions.”

Use a stronger main-agent pass only when the work requires:

* Hard reasoning.
* Architecture decisions.
* Security, data, reliability, or performance judgment.
* Ambiguous product tradeoffs.
* Complex debugging.
* Cross-system planning.
* Final synthesis or final implementation choice.

Do not use subagents as ceremony. Delegation should reduce mistakes, cost, or context load.

Do not silently solo work when a subagent would materially improve context, safety, or correctness.

## 5. Delegate Before Implementing

**Investigate before decisions harden.**

For non-trivial coding tasks, do not work as a solo engineer by default.

Delegate when the task involves:

* Multiple files.
* Unknown behavior.
* Architecture choices.
* New features.
* Refactors.
* Non-obvious bugs.
* Security, performance, UX, data, or reliability implications.
* External APIs, frameworks, services, or unfamiliar libraries.
* Large codebase search or context gathering.
* Documentation lookup that may consume substantial tokens.

Work directly only for trivial, fully specified tasks, such as:

* A typo fix at an exact location.
* A single-line change requested explicitly.
* Running a command the user specifically requested.
* Editing documentation text without implementation impact.

Default flow:

1. Define the goal and success criteria.
2. Delegate investigation, context gathering, or planning when useful.
3. Review the blueprint.
4. Write tests first when behavior changes.
5. Implement the smallest passing change.
6. Verify.
7. Delegate review when risk warrants it.
8. Apply only necessary fixes.
9. Report changes and verification.

These steps are packaged as skills; invoke the one whose trigger matches, in this order on one work item under `work/{queued,active,done}/<date>-<name>/` (each hands off through `handoff.md`; shared procedure in `.agents/skills/_shared/`):
- New feature, change or project with no spec yet → `/define` (interview, spec, `CONSTRAINTS.md`).
- Spec exists, no plan → `/tasks` (dependency-ordered tasks, the one human approval).
- Approved plan → `/build auto` (test-first, one commit per task; `/build` pauses per task).
- Bug report, failing test, "prove it works" → `/test`.
- Change touches a feature the repo's verify profile maps, or "check it live" → `/verify` (drives the real system from `.agents/verify/`, writes a ledger verdict).
- Change ready for review → `/inspect` (`file:line` findings with fixes).
- Reviewed change ready to go out → `/ship` (one or three reviewers by risk, GO / NO-GO, merge).
- After `/ship` GO, or a rough session → `/reflect` (three reviewers propose rules; the human approves each row).
- Repo without `CONSTRAINTS.md` or `work/`, or `/ship` reports drift → `/onboarding`.
- At any phase, a decision with a real tradeoff that evidence does not settle and that is costly to undo → `/council` (three seats across model families grill a neutral case; root rules with the dissent on record).

Subagents are consultive by default. They return findings, risks, file paths, test requirements, and implementation blueprints.

The main agent remains accountable for final judgment and must not blindly accept subagent output.

## 6. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:

* “Add validation” → “Invalid inputs are rejected and covered by tests.”
* “Fix the bug” → “A test reproduces the bug, then passes after the fix.”
* “Refactor X” → “Behavior is unchanged and the relevant tests pass before and after.”

For multi-step tasks, state a brief plan:

1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]

Strong success criteria allow independent execution. Weak criteria require clarification.

Do not treat “make it work” as sufficient. Define what working means.

## 7. Test Before Production Code

**No behavior change without a failing test first.**

* Write the test, run it, and confirm it fails for the expected reason; only then write the minimum production code that passes it, and finish with the relevant broader suite.
* If production code came first, discard it and restart from the test.
* A test that passes immediately proves nothing — fix the test.
* Bugs are reproduced by a failing test before they are fixed, and manual testing never replaces automated verification.

**One mutation-effective regression at the real boundary.**

* The test must fail when the production change is removed and must intercept the code path production actually calls — a zero-test command, a source-text assertion, or a mock that repeats the implementation's assumption is not evidence.
* Trace the full path (persistence, retries, concurrency, external lifecycle) before choosing the fix, and test the invariant, not the example one report happened to hit.
* Never narrow an acceptance criterion to make a partial fix look complete.

**Adversarial expansion only where one green example must not become the ceiling: security, durability, concurrency, untrusted data, resource limits, partial failure.** A stub must preserve the semantics under test; when it cannot, require an integration check at the delivery gate.

Exceptions: changes with no executable behavior (comments, copy, formatting, docs, configuration that cannot be tested locally) — but still run the cheapest relevant validation available.

## 8. Verify Before Claiming Completion

**Completion means verified, not merely changed.**

Before reporting completion:

* Run the relevant tests, checks, or build commands.
* Confirm new tests fail before implementation and pass after implementation.
* Confirm no unrelated tests were broken.
* Confirm linting, type checks, or formatting checks when relevant.
* Inspect the diff for unrelated changes.
* Remove debugging code, temporary logs, and unused artifacts.

If verification cannot be run, say exactly what was not run and why.

Do not claim something works unless it was verified.

## 9. Report Precisely

**Summarize facts, not confidence.**

When finished, report:

* What changed.
* Why it changed.
* How it was verified.
* What was not verified, if anything.
* Any remaining risks or follow-ups.

Do not over-explain. Do not narrate every internal step. Do not claim broader impact than the verification supports.

**Write about 80% of the way to ASD-STE100** (Simplified Technical English) in reports, handoffs, PR bodies, review findings and commit messages: one idea per sentence, about 20 words at most, active voice, present tense, one term for one thing, no filler and no hedging words. The remaining 20% is for the domain terms and the short connective prose that make it read naturally. The numbered rules live in `.agents/skills/_shared/writing.md`; whole sentences, never compressed notes.

## These Guidelines Are Working If

* Diffs are smaller.
* Fewer unrelated files change.
* Clarifying questions happen before implementation mistakes.
* Tests define behavior before code does.
* Subagents gather context before decisions harden.
* Cheap subagents handle simple but token-heavy investigation.
* The main agent focuses on orchestration, judgment, implementation decisions, and verification.
* Reviews catch risks before completion is claimed.
* Fewer rewrites are needed because the first solution was overcomplicated.
