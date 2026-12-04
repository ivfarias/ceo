---
name: verify
description: Use after /test when a change touches a feature the repo's verify profile maps, before /ship GO needs a live verdict, or when the user says /verify, /doctor, "check it live", "run the real thing", or "does it work end to end". Drives the real system from the repo's profile, saves evidence, writes a ledger verdict.
---

# /verify — drive the real system, keep the evidence

Owner: root. The skill is the same in every repo; what to launch, check and drive lives in the repo's profile (`.agents/verify/README.md` and `.agents/verify/features/*.md`), which `/onboarding` writes and tailors. `/verify doctor` runs only the doctor step.

```
profile ──► doctor ──► launch ──► drive (features the diff touches) ──► evidence ──► cleanup ──► ledger verdict ──► handoff
 (missing:   (read-only;   (ready =      (real user path,          (evidence/      (no         (live-verified
 /onboarding) fail = stop)  usable)       never weakened)            verify/)        residue)     or failed)
```

| Node | Owner | Verify | Stop |
| --- | --- | --- | --- |
| profile | root | `.agents/verify/README.md` exists; `Status:` read | missing: `next: /onboarding` |
| doctor | root | each surface's read-only check passes | fails: `status: blocked` with the check and its output; never drive a sick instance |
| launch | root | the profile's ready check passes, not just "process started" | not ready after two tries: `status: blocked` |
| drive | root | each sub-feature in scope shows the observable result its map names | a path needs an action the profile's Boundaries list: ask first, or record it as not run |
| evidence | root | files under `<item dir>/evidence/verify/` | — |
| cleanup | root | every process started is gone; scratch removed; evidence still there | — |
| verdict | `ledger.py` | one row on the head sha | — |

## Steps

`<item dir>` is the item's one folder wherever it is now (`ls -d work/*/<item>`): `work/active/` before a merge, `work/done/` after it. Evidence, the verdict and the handoff all go there, never into a second folder.


1. Read the profile and `git diff --name-only <base>...HEAD`. Pick the feature maps whose `paths:` line matches a changed file; skip sub-features marked `(post-merge)` before a merge and run only those after it; with no item, the user names the feature. A feature with no map is reported as not covered, never as verified.
2. **Doctor.** Run the read-only check of each surface the selected sub-features use, and no other: a local run does not need the VM doctor of a post-merge feature. Fail: stop with the output.
3. **Launch** what the features need, from a clean state, and wait for the ready check.
4. **Drive.** For each sub-feature in scope, run the exact step in its map and compare the observed result with the one the map names. Rules:
   - Never weaken the journey to make it pass: no skipped step, no mocked dependency, no looser check. A changed journey is a change to the map, made in this item and named in the handoff.
   - A skipped entry point is not verified through another path. Record it as not run, with the reason.
   - An action the Boundaries section marks "ask first" runs only after a recorded human yes; "never" does not run.
   - A dry run is verified by observing what it skipped, not by its exit code.
   - Doctor again after anything surprising.
5. **Evidence.** Save outputs, responses, screenshots and logs under `<item dir>/evidence/verify/`, one file per sub-feature where possible. Name each file in the handoff.
6. **Cleanup.** Stop what you started; remove scratch. The evidence stays.
7. **Verdict.** `python3 .agents/skills/ship/scripts/ledger.py add <item dir> <live-verified|failed> evidence/verify/ verify`: `live-verified` only when every sub-feature in scope showed its result; anything not run makes it `failed` or, when the block is a human decision, `blocked`.
8. **Profile status.** The first time every section ran on this repo, set `Status: executed <date> <sha>`. When the app no longer matches a map, decide which it is: map drift (fix the map in this item) or a product regression (`next: /test` with the failing sub-feature).
9. Handoff per [handoff.md](../_shared/handoff.md): `next: /inspect` when live-verified (`next: /ship` when `/ship` step 6 called it; after a merge, `next: —` or the follow-up item), `next: /test` on a regression, `next: human` on a boundary question.

## Rules

- Proof is the real user path and its side effects. A unit test, a type check or green CI is a different verdict on the ladder, not this one.
- Read-only unless the profile says otherwise and a human said yes for this run. Never read or print secrets; name the variable that is missing.
- One run per head commit: a later code commit voids the verdict (`ledger.py`), so run `/verify` after the last code change that touches the feature.
