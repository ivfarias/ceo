# Dev Workflow

A development process for AI coding agents. It takes a change from a spec through implementation, tests, review, and release. Each phase records its decisions and evidence in the repository so the next session can pick up the work.

The workflow starts with the coding session you already use. Extra models, command line runners, and Jev are optional.

## Install in a repository

Use Git and Python 3.9 or later in a shell. On Windows, run these commands in WSL.

```bash
git clone https://github.com/ivfarias/ceo.git ~/dev-workflow
cd /path/to/your-repo
python3 ~/dev-workflow/.agents/skills/onboarding/scripts/onboard.py --no-run
```

Onboarding copies the skills, reports the project commands it detects, and asks you to confirm the project's quality gates and permissions. It creates `CONSTRAINTS.md` and the work folders. The optional `--yes` flag accepts the suggested answers for an unattended install. Run the same command with `--check` to see what's missing or out of date.

Open the target repository in your coding agent and start with `/define`. If the agent does not show slash commands, ask it to follow `.agents/skills/define/SKILL.md`. Use the same pattern for the other phases.

## Development steps

| Skill | What it does |
| --- | --- |
| [`/define`](.agents/skills/define/SKILL.md) | Agree on the goal, constraints, and acceptance criteria. |
| [`/tasks`](.agents/skills/tasks/SKILL.md) | Turn the spec into a plan and get approval. |
| [`/build`](.agents/skills/build/SKILL.md) | Implement tasks in order and start each behavior change with a failing test. |
| [`/test`](.agents/skills/test/SKILL.md) | Reproduce failures and verify fixes. |
| [`/inspect`](.agents/skills/inspect/SKILL.md) | Review the diff against the spec and project rules. |
| [`/ship`](.agents/skills/ship/SKILL.md) | Check release readiness and follow the project's publishing permissions. |

Use [`/council`](.agents/skills/council/SKILL.md) for hard decisions with real tradeoffs. It checks the evidence and records how many independent reviewers and model families took part. [`/verify`](.agents/skills/verify/SKILL.md) exercises a real feature using your repository's verification profile. [`/reflect`](.agents/skills/reflect/SKILL.md) records lessons after the work.

## Optional model setup

Use a lower-cost model and lower effort for routine work. Use moderate effort for normal coding. Reserve higher effort for complex, risky, or unresolved work. A single model can fill every tier.

If you want to use other models, [save a local profile](.agents/skills/onboarding/SKILL.md#save-model-choices) with the models and effort levels you already have access to. Onboarding detects available runners without sending a model request. When an approved route is unavailable, the workflow can continue in the current session.

## Check this distribution

Run `python3 -B scripts/check.py` from this repository. The check runs the offline workflow tests and verifies the repository scaffold.
