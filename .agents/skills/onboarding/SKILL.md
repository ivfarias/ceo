---
name: onboarding
description: Use when a repository should adopt the six-skill workflow, when CONSTRAINTS.md or work/ is missing, when the user says /onboarding, "set up the skills here", "onboard this repo", or when /ship's readiness check reports drift. Installs the skills, the doctrine and the constitution from evidence; idempotent.
---

# /onboarding — make a repo ready for the six skills

Owner: root; the human answers the constitution interview. Two documents, two natures: `AGENTS.md` is doctrine (how the agent behaves; the four principles after multica-ai/andrej-karpathy-skills, extended), `CONSTRAINTS.md` is the constitution (what this repo demands; every principle names its enforcement).

```
collect evidence ──► --check (what is missing / drifted) ──► interview (≤8 Q, evidence-cited) ──► apply ──► verify profile ──► environment report ──► handoff
 (commands run once,      exit 1 = findings                 (human; --answers for headless)   idempotent   (root fills,      (never writes)      next: /define
  tree, conventions)                                                                                         /verify once)
```

| Node | Owner | Verify | Stop |
| --- | --- | --- | --- |
| evidence | `onboard.py` | commands detected from package.json, pyproject, Makefile, CI; each run once with its exit recorded (`--no-run` skips) | a command needs network or secrets: recorded `unverified`, never faked |
| --check | `onboard.py --check` | lists every missing item, every gate whose command no longer runs, and the detected commands apply would run; runs none of them; writes nothing. It checks PATH and runs the local Jev unit tests with `-B` | — |
| interview | human | each answer accepted, amended or rejected | human unavailable: `status: blocked` with the questions |
| apply | `onboard.py` | second run changes no file | existing `AGENTS.md` differs from the doctrine: show the diff, `ask first`, stop |
| verify profile | root | `.agents/verify/README.md` filled from evidence; one `features/<feature>.md` per user-facing feature; `/verify` ran once | a surface needs credentials the container lacks: its doctor is recorded as not run and `Status:` stays `draft` |
| environment | `onboard.py` | lists detected optional tools and the current profile | missing tools leave the current session available |

## Steps

1. From the target repo's root: `python3 .agents/skills/onboarding/scripts/onboard.py --check` (or `<source>/.agents/skills/onboarding/scripts/onboard.py --source <source> --check <target>` when the skills are not installed yet). Read the report.
2. `python3 .../onboard.py` runs the interview and applies. Headless: `--answers answers.json` (review it first: its text becomes the constitution). Each question cites the evidence behind its recommended answer; the human's answers become `CONSTRAINTS.md`. Writes, when missing: `.agents/skills/{_shared,define,tasks,build,test,inspect,ship,verify,reflect,onboarding,council}` with `PROVENANCE.md` (source commit); `.claude/skills` as a symlink to `.agents/skills`; `AGENTS.md` from [agents-md.template.md](../_shared/agents-md.template.md); `CONSTRAINTS.md` from [constraints.template.md](../_shared/constraints.template.md) plus evidence and answers; `CLAUDE.md` symlink; `work/{queued,active,done}` and `work/README.md`; Git ignore rules for raw workflow evidence and the local model profile; a draft `.agents/verify/README.md` from [verify-profile.template.md](../_shared/verify-profile.template.md).
3. **Tailor `/verify`.** The skill stays generic; the profile makes it this repo's. Interview the repo, not the user: find each runtime surface (launch configs such as `.claude/launch.json`, servers, CLIs, dispatchable CI workflows, deploy scripts) and fill Launch, Doctor, Drive, Evidence, Cleanup and Boundaries with exact commands and `file:line` evidence. Every command that writes to an external system (ads accounts, CMS, Slack, deploys, GitHub writes, paid APIs) goes under Boundaries as ask first or never. Write one `features/<feature>.md` per user-facing feature with its four sections. Then run `/verify doctor` and one feature end to end; set `Status: executed <date> <sha>` only when every section ran. A profile that was never executed is a draft.
4. **Offer model setup.** In an interactive session, ask once whether the user wants to use any lower-cost models they already have. Show the CLI names detected on PATH. Ask which host or CLI, exact provider and model identifiers, and supported effort settings they want to use. A detected command confirms installation only. The user's account or the host's model picker confirms access. Use the current session by default, including headless installs. Apply choices only when the user opts in. See [model and effort tiers](../_shared/runner.md#choose-the-model-and-effort). A user with an OpenCode Go subscription can run `onboard.py --setup` instead: it checks Node.js 22, installs pi when missing, runs the OpenCode Console sign-in in the user's browser, saves the [opencode-console preset](presets/opencode-console.json) when no profile exists, and probes every route. `onboard.py --probe-routes` repeats the probe; a tier whose routes all fail exits 1.
5. Commit, then handoff per [handoff.md](../_shared/handoff.md): `next: /define`.

## Save model choices

Pass the user's choices as JSON with `--model-profile <file>` alongside the usual install options. This saves `.agents/workflow-models.local.json`, which Git ignores. Keep credentials in the CLI or host's existing login. Running onboarding without `--model-profile` preserves a saved profile. An empty JSON object selects the current session for every tier. If onboarding reports an older installed workflow, update the installed skills from the current source before saving model choices.

This example uses one model at two supported effort levels. Replace the illustrative route values with the identifiers from the user's setup. Use `"harness": "native"` for the host's own delegation feature. Each tier accepts an ordered list of approved routes. Omit unsupported settings. An omitted or empty tier uses the current session by default. Add a `"council"` list to choose separate seat models, or let council use the configured deep routes.

```json
{
  "routine": [{"harness": "pi", "provider": "your-provider", "model": "your-model", "level": "low"}],
  "deep": [{"harness": "pi", "provider": "your-provider", "model": "your-model", "level": "high"}]
}
```

To use Jev, add `"services": ["jev"]` if the user has access. Check the saved routes with `python3 -B .agents/skills/_shared/scripts/models.py --workflow routine`. The command reads the profile and checks PATH without sending a model request.

## Rules

- Evidence before opinion: nothing in `CONSTRAINTS.md` is a template line the repo did not earn; a gate without a command is a wish, not a gate.
- Never replace an existing `AGENTS.md`; the diff is the human's decision.
- `/ship` readiness runs `--check`; drift is a NO-GO until fixed or the constitution is amended.
