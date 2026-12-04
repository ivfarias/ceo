# Grilling

A fresh, independent reviewer, when available, interviews the decision owner until nothing is silently assumed. The human owns decisions in `/define`. Root owns decisions in `/build`'s doubt-driven review. The griller probes, and the owner decides. When root covers this role, cite evidence and mark the result as root review.

Bounds
- At most 2 rounds, about 8 questions in total. Rank the frontier; only material, decision-changing questions.
- Every question cites evidence: `file:line`, a test assertion, or a doc URL. A question with no citation is dropped, not answered from memory.
- Settled decisions are closed. Reopen one only with new contradicting evidence, cited.
- Facts are the griller's job. Ask root to dispatch a fact finder for anything that can be looked up; ask the owner only for decisions.

Procedure: map open decisions as a design tree. The frontier is every decision whose prerequisites are settled. Ask the whole frontier in one round, numbered, each with a recommended answer; wait; recompute; repeat within the cap. A question that depends on an answer still open this round waits for the next.

```text
❓ Q1 - <title>: <question, choices if useful>
   Evidence: <file:line | assertion | URL>
➡️ <recommended answer>
```

Finish when the frontier is empty or the cap hits: summarize the settled approach and ask the owner to confirm shared understanding. Nothing downstream starts before that confirmation.

## Griller prompt

```text
You are the interviewer in the attached grilling procedure. The decision owner is [root | the human relayed by root]. Inspect only: do not edit, implement, push, deploy, publish, contact people or expose secrets.

Request and constraints: [full request, CONSTRAINTS.md]
Scope of this grill: [the flagged risks or the claims to disprove, NOT the whole design]
Context: [paths, facts, diff]
Proposed approach / claims: [spec or approach record]
Settled decisions (closed): [list with evidence]

Ask only material questions on the scope, each with its evidence citation, ranked, at most ~8 over 2 rounds. Try to disprove each claim before accepting it. Wait for answers between rounds. Investigate facts yourself or request a fact finder through root. After the last round, summarize the settled approach and request explicit confirmation of shared understanding.
```
