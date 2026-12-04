# Workflow distribution verification

Status: draft

## Launch

Open a shell at the distribution repository root.

## Doctor

Run `python3 -B .agents/skills/onboarding/scripts/onboard.py --check`. Readiness succeeds when the workflow files, work folders, and project constraints are present.

## Drive

Run `python3 -B scripts/check.py`. The onboarding tests exercise installation into a temporary repository, read-only readiness, and local model choice and fallback.

## Evidence

Record the command, exit code, and test counts in the work item's review.

## Cleanup

The installer tests use temporary directories and remove them at the end of each test.

## Boundaries

Use the local test suite. Model requests and publishing require explicit approval.
