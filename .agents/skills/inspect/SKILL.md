---
name: inspect
description: Use before merging, after /test, or when the user says /inspect, "review this", "review the diff", or "code review". Fresh-context review on correctness, readability, architecture, ponytail, security and performance; every finding gets file:line and a fix.
---

# /inspect — review before merge

Owner: root triages; a fresh read-only reviewer reads when available. Record a verdict and findings with `file:line` evidence. Review affected areas again after a fix.

```
snapshot (diff + untracked + repo) ──► reviewer (read-only) ──► findings ──► evidence gate (optional Jev) ──┬─ stands ──► fix via /build loop ──► re-inspect changed areas
                                                                                                             └─ demoted ──► note
```

| Node | Owner | Verify | Stop |
| --- | --- | --- | --- |
| snapshot | root | `git diff` + `git ls-files --others --exclude-standard` contents, canonical paths, no credentials | — |
| reviewer | read-only route per [runner.md](../_shared/runner.md), or root self-review | every finding has `file:line`, severity, and a concrete fix | a finding without `file:line` is a note, not a finding |
| evidence gate | `jev_gate.py` | code confirms the cited lines exist, then Jev judges support | Jev disabled or unavailable: root checks the evidence for each finding |
| fix + re-inspect | `/build` loop, new reviewer session | changed areas re-read | same blocker survives 2 rounds: stop, diagnose, escalate |

## Steps

1. Readiness: run the full test, build and lint chain from CONSTRAINTS.md once on the branch head; a red chain goes back to `/build` as a task before any reviewer reads. Then build the snapshot (a temp dir with the diff, the untracked files, and the source they touch, at their repo-relative paths). The reviewer runs in it with the read-only tool allowlist from [runner.md](../_shared/runner.md).
2. Select a reviewer using the standard or deep tier per [runner.md](../_shared/runner.md). If no read-only reviewer is available, root uses this brief to review the snapshot and labels the report self-review. Use this brief plus `CONSTRAINTS.md`, the spec, and the ponytail rules inlined (workers cannot load plugins):

   ```text
   Review the diff against the repository, not in isolation. Axes: correctness; readability; architecture; ponytail (what to delete: reinvented stdlib, unneeded dependency, speculative abstraction, dead flexibility); security (OWASP top 10: injection, auth, secrets, SSRF, deserialization, access control); performance (N+1, unbounded loads, repeated work). Check that the change does not contradict other files that state the same contract. Output: an overview line "approval recommended" or "changes recommended", then findings as
   - [Critical|Important|Suggestion] path:line — what is wrong — the fix
   Critical: wrong behavior, data loss, security. Important: will bite within a sprint. Suggestion: everything else. Do not report style you cannot cite a rule for.
   ```

3. For each Critical or Important with a citation, verify the cited lines and resolve the finding against the source. If Jev is enabled, run the gate on `{"finding": <text>, "source": <cited lines>}`:

   ```bash
   python3 .agents/skills/_shared/jev/jev_gate.py --gate .agents/skills/inspect/jev/finding-evidence.json \
     --items work/active/<item>/evidence/inspect-<round>-items.json --out work/active/<item>/evidence/inspect-<round>.json
   ```

   `flag` keeps the finding; `clean` with `contradicts` drops it with the gate's reason, `clean` with `says_nothing` demotes it to a Suggestion; `escalate` means root reads the code. The gate never clears a finding Jev could not judge.
4. Write `work/active/<item>/inspect.md`: overview verdict, counts, findings by severity. Fix Critical and Important through the `/build` task loop (test first); one-line fixes root may apply directly with a test. Re-inspect changed areas with a new snapshot and a fresh reviewer session when available. Two rounds; a survivor after that is escalated with the diagnosis.
5. Handoff per [handoff.md](../_shared/handoff.md): `next: /ship` when no Critical or Important remain.

## Rules

- Findings are a list for the human when they are out of scope; only what is broken today and serves the plan gets fixed here.
- Reviewer findings are about half real; root checks each against the code before any fix.
