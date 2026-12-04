# _shared — procedures the six workflow skills link to

Not a skill (no SKILL.md). `/define`, `/tasks`, `/build`, `/test`, `/inspect` and `/ship` link here by relative path so each rule lives once.

| File | What |
| --- | --- |
| [handoff.md](handoff.md) | The envelope every skill appends to `work/<state>/<item>/handoff.md`; the next skill starts from it, not from chat |
| [runner.md](runner.md) | Model tiers and supported effort, optional runners, current-session review and execution |
| [grilling.md](grilling.md) | Bounded design-tree interview; the griller prompt is at the end |
| [worker-prompt.md](worker-prompt.md) | Payload for an implementation worker |
| [task-graphs.md](task-graphs.md) | Nodes, real edges, one writer per file, loop caps, human gate placement |
| [agents-md.template.md](agents-md.template.md) | Doctrine `/onboarding` installs as `AGENTS.md` (identical to this repo's) |
| [constraints.template.md](constraints.template.md) | Constitution skeleton `/onboarding` fills from evidence and the interview |
| [context7.md](context7.md) | Current-docs lookup before building what a library may already provide |
| [writing.md](writing.md) | Numbered writing rules (W1-W10) for handoffs, reports, records, commits and briefs |
| [scripts/](scripts/) | `check_prose.py` (over-compressed prose, W2) and `worktree_audit.py` (read-only worktree buckets) |
| [jev/](jev/) | `jev_client.py` (pinned `jev-1.13.0`, key from arg, env or nearest `.env`) and `jev_gate.py`, the one gate runner; each skill ships its questions as JSON |

Run the tests with `python3 -m unittest discover -s .agents/skills/_shared/jev -p 'test_*.py'` and `python3 -m unittest discover -s .agents/skills/_shared/scripts -p 'test_*.py'`.
