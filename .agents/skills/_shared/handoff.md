# Handoff envelope

Every skill ends by appending this block to `work/<state>/<item>/handoff.md` and stops. The next skill reads the folder, not the conversation, so each phase starts with fresh context: one work item per session, and each phase starts in a fresh session or after a compact at the boundary. Context replayed per turn is the main token cost, so a session carries one item and ends when its phase hands off.

Evidence under `evidence/` is the files the steps name: briefs, worker JSONL and their `sessions/` state, gate items and out files. Any other artifact there needs a line in the item's `spec.md` that asks for it.

```markdown
## <skill> — <YYYY-MM-DD HH:MM>
status: done | blocked | failed
summary: <one line, what is true now>
artifacts: <paths written or changed, one per line>
jev: <gate name>: <clean|flag|escalate|skipped: why> (<n> items, <ms>)   ← one line per gate; skipped means the gate did not run
next: /<skill> | human: <what only the human can decide>
```

**Pickup.** The next session starts from this file and the folder. The prior trail is authoritative input: do not re-derive what it settled, and do not run a "verify from scratch" pass over finished phases. Do check its claims on the real artifacts (the commit exists, the test file exists, the ledger row names the head) before building on them, then name the resume point and continue.

**Standing orders.** `work/<state>/<item>/standing.md` holds the human's directives for the item as numbered lines. When root catches itself restating an instruction the human gave, it appends a line before acting. Every worker brief carries the file verbatim ([worker-prompt.md](worker-prompt.md)).

Rules:
- `status: blocked` names the single question that stops the work; nothing else is pending.
- `summary` states facts, not confidence. A test that did not run is "not run", never "should pass".
- Prose follows [writing.md](writing.md): whole sentences, evidence in the same sentence. `python3 .agents/skills/_shared/scripts/check_prose.py <file>` flags compressed tokens.
- Every stop condition in a skill carries a recovery contract: root-cause hint, safe retry, explicit stop. Two attempts on the same blocker, then escalate; never a third identical repair.
