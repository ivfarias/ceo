---
name: test
description: Use after /build, when a bug is reported, when a test fails, or when the user says /test, "prove it works", "debug this", or "reproduce the bug". Every fix lands behind a test that failed first; browser bugs are checked live.
---

# /test — prove it works

Owner: root; workers for mechanical steps. Fixes here follow the same RED → GREEN discipline; a fix that needs more than one task goes back to `/build` as tasks.

```
reproduce ──► localize ──► reduce ──► failing test (RED) ──► fix (GREEN) ──► guard ──► full suite + build ──► handoff
   │ live for browser bugs                                       │ 2 failed fixes ──► stop, question the architecture
```

| Node | Owner | Verify | Stop |
| --- | --- | --- | --- |
| reproduce | root | the failure happens on command, with the exact error read in full | cannot reproduce: record steps tried, `status: blocked` |
| localize | root or worker | instrument each component boundary once; the breaking boundary is named | multi-component with no boundary evidence: do not guess, instrument |
| reduce | worker | smallest input or test that still fails | — |
| RED | worker | test fails for the expected reason | passes immediately: wrong test |
| GREEN | worker | one change, one variable; the test passes; nothing else changes | 2 failed fixes: stop, write the architecture question for the human |
| guard | root | remove the fix, the test fails; restore, it passes | guard survives the mutation: the test is not proving the fix |

## Steps

1. Read the whole error, reproduce it, and check recent changes (`git log -p` on the touched paths). Compare working against broken: list every difference before forming a hypothesis. Filesystem-state pollution (a test leaves a path behind that a later test trips on): `TEST_CMD='<the repo's test command>' .agents/skills/test/scripts/find-polluter.sh <path that must not exist yet> '<test file pattern>'` runs the tests one by one (a linear scan, not a bisection) and names the first that creates the path. An order-dependent failure is reproduced by running the failing test after each candidate predecessor in isolation and naming the pair; the script cannot attribute it.
2. State the hypothesis as "X is the root cause because Y, evidence `file:line`". Fix the shared path all callers route through, not the symptom in one caller; grep callers first.
3. Write the failing test, show it failing, then the minimum fix. For executable behavior the regression lives at the real boundary: no source-text assertions, no mock that repeats the implementation's assumption.
4. Guard: revert the fix, run the test, confirm it fails; restore. Then the targeted selection for the touched files; the full chain from CONSTRAINTS.md runs at `/inspect` readiness and in CI.
5. **Browser bugs** are checked live, not reasoned about: use the Chrome DevTools MCP when it is installed; otherwise whichever browser tool the session lists (Claude in Chrome for the user's logged-in state, the built-in browser for local servers). No browser tool in the session: say so and reproduce by script. Read the console and network, reproduce on screen, then write the test.
6. Handoff per [handoff.md](../_shared/handoff.md): `next: /verify` when green and the diff touches a feature `.agents/verify/features/` maps, else `next: /inspect`; `next: /build` with the failing test named when a fix needs a real task.

## Rules

- No fix lands without a test that failed before it. "Quick fix now, investigate later" is a stop signal.
- Environmental cause claimed: document it, add the retry or timeout handling, add the log line that would have shown it. Most "no root cause" cases are incomplete investigation.
- Two failed fixes mean the design is wrong somewhere; the third attempt is a human conversation, not a commit.
