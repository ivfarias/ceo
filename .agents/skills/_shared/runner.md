# Worker and reviewer routing

Root owns decisions, integration, verification and the final call. The workflow starts with the current coding session. Separate workers and reviewer services are optional choices.

## Choose the model and effort

| Task | Tier | Start here |
| --- | --- | --- |
| Bounded fact finding, mechanical edits, locating tests | `routine` | Lowest-cost model the user has chosen and the lowest supported effort that fits |
| Scoped implementation, debugging with a known reproduction, ordinary review | `standard` | A coding-capable model with moderate supported effort |
| Complex diagnosis, consequential design, a blocker that survives a targeted retry | `deep` | A stronger available model or a higher supported effort on the same model |

Use the lowest-cost tier that can meet the acceptance criteria. Run deterministic checks before escalating. Move up only for concrete uncertainty, risk, or a failed targeted attempt. Ask a configured higher tier to inspect the unresolved question with the evidence already collected. If a model exposes no effort setting, use its default. A single model can fill several tiers.

From the checkout that owns the preferences, run the resolver once for each tier you need:

```bash
python3 -B .agents/skills/_shared/scripts/models.py --workflow routine
```

Use `--repo <checkout>` from worktrees or review snapshots that lack the profile. The output lists selected routes in order and any optional services the user enabled. Each external route is a candidate whose executable was found on PATH. Account access and model support come from the user's confirmed setup. Treat routes shipped by a repo as examples until the user opts in. For a configured route, an auth or model error during dispatch goes to the next same-tier candidate. Never infer an effort flag from the tier name or start a paid probe during onboarding.

A `native` route uses the current host's delegation feature with its selected model and level, when supported. A `current` route runs the scoped brief in this session, with the same acceptance criteria, test discipline, and review evidence. If a reviewer route is unavailable, use fresh read-only native review when the host provides it within the user's approved setup. Otherwise review the diff against its evidence in the current session and label the result self-review. If the repo requires independent review, that gate still needs an independent reviewer.

Jev is an optional service. If disabled or unavailable, check the original evidence and keep any unresolved finding visible. Report the actual source of the review and whether an independent pass ran. Use a different model family for a second opinion when the user has enabled one.

Without a local profile at `.agents/workflow-models.local.json`, the resolver uses the current session.

Add `--probe` to send one short liveness call to each pi route before work starts. A route passes when it replies with text and does not stop on an error; the exit code does not decide. The output drops failed routes and lists each one under `skipped` with pi's reason. For `council`, `seats` holds the first live route of each `family`, up to three. Use the first live route in order. When every route fails, report the reasons and use the current session. Use only the routes in the profile: never add a provider the user did not choose, and never ask the user to paste a provider key. A missing route is a setup step for the user (`onboard.py --setup` or their CLI's own login).

## Optional CLI recipes

| Harness | How to start |
| --- | --- |
| pi | `pi -p --mode json --no-approve --session-dir <item>/evidence/sessions --session-id <node> --provider <provider> --model <model> --thinking <level> "<brief>" </dev/null`. For read-only jobs, add `--tools read,grep,find,ls` and run from the snapshot. |
| Muse CLI | `muse exec --json --model <model> --reasoning-effort <level> --approval-mode never --no-foreign-personal-context --workspace <dir> --prompt-file <brief> </dev/null`. For read-only jobs, add `--disable-write`. |
| OpenCode | `opencode run "<brief>" --dir <worktree> --model <provider/model> --variant <level> --format json`. For review, select a read-only agent that this installation already provides, or use a different route. |
| Another confirmed CLI | Use its documented noninteractive invocation and pass the selected model and supported level. Use a route that can enforce read-only scope for review. |

Omit flags for fields the user left unspecified. Keep each worker on its task and preserve session state using the selected harness's documented resume support. Keep concurrent workers on distinct files or worktrees. Review snapshots contain the relevant diff, untracked changes, plan, and source at their repository-relative paths. Keep credentials and permission to take external actions with root. Record the actual model, effort, and any available usage in the handoff.

Session rules
- Always `</dev/null`: pi prepends piped stdin to the prompt, and an open stdin stalls the run.
- One `--session-id` per node, unique among concurrent workers, under the item's `evidence/sessions/`. Resume by repeating the same `--session-id`, `--session-dir`, model and thinking level with the next prompt. `--no-session` only for one-shot probes.
- `--no-approve` keeps project-local pi files untrusted. AGENTS.md discovery stays on for workers; gates run in a snapshot and see only what it holds.
- Read the result from the JSONL: the last `message_end` whose message has `role: assistant` carries `content` (text and tool calls), `stopReason` (`stop`, or `error` with `errorMessage`), and `usage.cost.total`. `agent_end.willRetry` true means pi is still retrying. Do not trust the exit code alone.
- Launch as a background Bash task and never end the turn while a worker is running: the turn ends only after the worker's report is read. In a non-interactive session (`claude -p`, CI) there is no later wake-up, so run the worker in the foreground with a timeout instead.
- Every brief says: work in increments of at most 150 lines per step (a step is one worker edit; a task stays about 100 changed lines in total) and think briefly per step.
- Concurrent workers get non-overlapping file ownership. One writer per file.
- Briefs state the scope positively (the task's files; outward actions and secrets stay with root; `git stash` and unrelated changes stay out of the diff; root declares completion). pi runs tools without prompts, so the brief and the tool allowlist are the only guards.
- Gates (griller, reviewer) get an isolated snapshot with the plan, the full diff plus untracked files (`git ls-files --others --exclude-standard`), the source they need, and no credentials. Never use an implementer's self-review as a gate.
- Record each worker's `usage.cost.total` and wall time in the handoff.

Muse CLI rules
- Always `</dev/null`, and keep stderr in its own file: muse writes notices there (workspace root, effort fallback, untrusted workspace), never the answer.
- `--workspace <dir>` roots the tools: the worktree for an implementer, the snapshot for a gate. The workspace stays untrusted (no `--trust-workspace`), so muse loads no repo skills or rules: every Muse prompt names `AGENTS.md` and the item's files and tells the worker to read them first.
- `--no-foreign-personal-context` keeps root's personal Claude skills out of the worker. `--approval-mode never` stops headless prompts; the default sandbox stays on (no `--yolo`), so the brief, `--disable-write` for read-only roles and the sandbox are the guards.
- Read the result from the JSONL: the event whose `payload_type` is `run.terminal.completed` carries `payload.text` (the final answer); a `run.terminal.*` other than `completed` is a failed run with `payload.reason`. Token counts ride in the `run_usage` payload's `models` list. Do not trust the exit code alone.
- One fresh session per node (muse exec starts one per call). A follow-up round is a new call whose brief carries the previous answer; `--session-id <uuid>` only names the session log.

Known worker failure modes: code about 30% longer than needed, skipped input validation the spec did not spell out, a failing test repaired by loosening the assertion. Root compacts, re-runs the worker's test selection, and mutation-checks before accepting.
