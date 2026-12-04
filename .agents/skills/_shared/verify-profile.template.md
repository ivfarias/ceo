# Verify profile — <repo>

Status: draft
<!-- `draft` until /verify has run every section below once on this repo; then `executed <YYYY-MM-DD> <sha>`. A profile that was never executed is a draft, however complete it reads. -->

How `/verify` drives this repo's real system. `/onboarding` writes this file; root fills it from the repo's evidence (launch configs, CLIs, CI workflows, READMEs), not from an interview. One file per user-facing feature goes in `features/` (see the end of this file).

## Launch
<!-- The commands that start each runtime surface from a clean state (empty scratch dir, no leftover process). "Ready" means usable, not "process started": name the check that proves it. -->

## Doctor
<!-- One read-only check per surface: is this instance worth driving? Credentials present (names only), service reachable, build fresh. Run it first, and again after anything surprising. A failing doctor stops the run with the reason. -->

## Drive
<!-- How to exercise the real user path: exact commands, URLs or tools, with stable handles (ids, flags, selectors). Feature-level steps live in features/<feature>.md. -->

## Evidence
<!-- What to capture and where: <item dir>/evidence/verify/ (`ls -d work/*/<item>`) (output files, HTTP responses, screenshots, logs). Evidence must survive cleanup. Never write evidence into tracked output dirs. -->

## Cleanup
<!-- Kill what you started, remove scratch dirs. Leave no residue: a second run starts from the same clean state. -->

## Boundaries
<!-- Read-only by default. List every command or action that writes to an external system (ads, CMS, Slack, deploys, GitHub writes, paid APIs) as "ask first" or "never". /verify refuses them without a recorded human yes. -->

<!--
features/<feature>.md, one per feature: a `paths:` line (globs of the files that change the feature; /ship and /verify match the diff against it), then exactly these four sections:
## Sub-features      short ids (F1, F2) for the paths inside the feature; mark `(post-merge)` the ones that need the deployed system
## How to get to it  the user's route to it
## Driving it        per sub-feature: the exact command or action, and the observable result that proves it
## Gotchas           what has fooled a run before
-->
