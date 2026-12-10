#!/usr/bin/env python3
"""Onboard a repo onto the six skills: evidence, --check, apply.

    onboard.py [--check] [--source DIR] [--no-run] [--json] [--answers FILE] [--yes] [--model-profile FILE] [TARGET]
    onboard.py --setup | --probe-routes [TARGET]

--check never writes into TARGET: it lists every missing REQUIRED item (exit 1
when any) plus the evidence the interview will cite (commands, tree, tests,
commit sizes). Without --check it interviews (unless --answers/--yes), applies
the missing items idempotently, then prints the --check-style findings.
--source is the repo the skills install from, defaulting to the repo
containing this script.
"""
import argparse
import json
import os
import re
import runpy
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared" / "scripts"))
# --check must also stay read-only on the first invocation in an installed checkout.
sys.dont_write_bytecode = True
import models  # noqa: E402 — _shared sits beside the skills, not on sys.path

_SKILL_ITEMS = [(f"skills/{s}", f".agents/skills/{s}")
               for s in ("_shared", "define", "tasks", "build", "test", "inspect", "ship", "verify",
                         "reflect", "onboarding", "council")]
# Files that newer skills depend on inside dirs an older install already has:
# apply() copies each one that is missing and never overwrites the rest.
_DEP_FILES = [f".agents/skills/{f}" for f in (
    "_shared/writing.md", "_shared/verify-profile.template.md", "_shared/runner.md",
    "_shared/scripts/check_prose.py", "_shared/scripts/models.py",
    "_shared/scripts/worktree_audit.py", "tasks/scripts/check_plan.py", "ship/scripts/ledger.py")]
REQUIRED = _SKILL_ITEMS + [(f"file:{rel}", rel) for rel in _DEP_FILES] + [
    ("claude-skills-link", ".claude/skills"),
    ("agents-md", "AGENTS.md"),
    ("claude-md-link", "CLAUDE.md"),
    ("constraints-md", "CONSTRAINTS.md"),
    ("work-dirs", "work/queued"),
    ("work-readme", "work/README.md"),
    ("gitignore-rules", ".gitignore"),
    ("verify-profile", ".agents/verify/README.md"),
]

FIXES = {name: f"install {rel} from source via onboard.py apply"
         for name, rel in _SKILL_ITEMS + [(f"file:{r}", r) for r in _DEP_FILES]}
FIXES.update({
    "claude-skills-link": "run onboard.py apply to link .claude/skills to ../.agents/skills",
    "agents-md": "create AGENTS.md from the doctrine template via onboard.py apply",
    "verify-profile": "run onboard.py apply for a draft .agents/verify/README.md, then fill it from the repo's evidence and run /verify once",
    "claude-md-link": "symlink CLAUDE.md to AGENTS.md via onboard.py apply",
    "constraints-md": "create CONSTRAINTS.md via onboard.py apply",
    "work-dirs": "create work/{queued,active,done} via onboard.py apply",
    "work-readme": "create work/README.md via onboard.py apply",
    "gitignore-rules": "append the two work/**/evidence rules to .gitignore via onboard.py apply",
})

TEST_PATTERNS = ("test_*.py", "*.test.mjs", "*.test.js", "*_test.go")
LOCKFILES = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock", "uv.lock", "requirements.txt")
CI_TEST_MARKERS = ("pytest", "unittest", "npm test", "node --test")
_TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "_shared"
GITIGNORE_COMMENT = "# work items: keep gate outputs, drop raw agent streams and pi sessions"
GITIGNORE_RULES = ("work/**/evidence/*.jsonl", "work/**/evidence/sessions/")
JEV_TESTS_CMD = ["python3", "-B", "-m", "unittest", "discover",
                 "-s", ".agents/skills/_shared/jev", "-p", "test_*.py"]

# The constitution interview: exactly 8, ids fixed; recommendations come from evidence.
QUESTIONS = (("must_tests", "Does every behavior change ship a test that failed before it?"),
             ("gate_test", "Which command is the tests gate?"),
             ("gate_build", "Which command is the build gate?"),
             ("gate_lint", "Which command is the lint gate?"),
             ("commit_size", "Maximum changed lines per commit?"),
             ("dependencies", "Dependency policy?"),
             ("pr_authorization", "May the agent open pull requests without asking?"),
             ("never", "What must the agent never do here?"))


def _run_lines(text):
    """Command strings from a workflow's run: lines (inline or block scalar)."""
    out, block = [], None
    for line in text.splitlines():
        if block is not None:
            if line.strip() and len(line) - len(line.lstrip()) > block:
                out.append(line.strip())
                continue
            block = None
        m = re.match(r"\s*(?:-\s*)?run:\s*(.*)$", line)
        if m:
            rest = m.group(1).strip().strip("'\"")
            if rest and rest.lstrip("|>-") == "":
                block = len(line) - len(line.lstrip())
            elif rest:
                out.append(rest)
    return out


def detect_commands(repo):
    """install/test/build/lint for this repo; each {"cmd", "evidence"} or None.

    First source wins, per key: package.json scripts, pyproject.toml, Makefile targets, workflows run: lines; stdlib unittest is the test fallback.
    """
    cmds = {k: None for k in ("install", "test", "build", "lint")}
    repo = Path(repo)
    try:
        pkg = json.loads((repo / "package.json").read_text())
    except (OSError, ValueError):
        pkg = None
    if isinstance(pkg, dict):
        scripts = pkg.get("scripts") or {}
        for key in ("test", "build", "lint"):
            if scripts.get(key):
                cmds[key] = {"cmd": str(scripts[key]), "evidence": f"package.json#scripts.{key}"}
        lock = (repo / "package-lock.json").exists()
        cmds["install"] = {"cmd": "npm ci" if lock else "npm install",
                           "evidence": "package.json + package-lock.json" if lock else "package.json scripts"}
    pp = repo / "pyproject.toml"
    if pp.is_file():
        text = pp.read_text()
        if cmds["test"] is None and ("[tool.pytest" in text or (repo / "tests").is_dir()):
            cmds["test"] = {"cmd": "python3 -m pytest",
                            "evidence": "pyproject.toml#tool.pytest" if "[tool.pytest" in text else "tests/"}
        if cmds["lint"] is None and "[tool.ruff" in text:
            cmds["lint"] = {"cmd": "ruff check .", "evidence": "pyproject.toml#tool.ruff"}
    mk = repo / "Makefile"
    if mk.is_file():
        targets = {l.split(":", 1)[0].strip() for l in mk.read_text().splitlines()
                   if ":" in l and not l[:1].isspace()}
        for key in ("test", "build", "lint"):
            if cmds[key] is None and key in targets:
                cmds[key] = {"cmd": f"make {key}", "evidence": "Makefile"}
    for wf in sorted((repo / ".github" / "workflows").glob("*.y*ml")):
        if cmds["test"] is not None:
            break
        try:
            lines = _run_lines(wf.read_text())
        except OSError:
            continue
        for cmd in lines:
            if any(marker in cmd for marker in CI_TEST_MARKERS):
                cmds["test"] = {"cmd": cmd, "evidence": f"workflows/{wf.name}"}
                break
    tests_dir = repo / "tests"
    if cmds["test"] is None and (tests_dir.is_dir() or next(iter(repo.glob("test_*.py")), None)):
        where = "tests" if tests_dir.is_dir() else "."
        cmds["test"] = {"cmd": f"python3 -m unittest discover -s {where} -p 'test_*.py'",
                        "evidence": "tests/" if where == "tests" else "test_*.py files"}
    return cmds


def run_commands(repo, commands, timeout=120, run=True):
    """Run each detected command once in repo, recording exit/seconds/status.

    install is never executed; run=False records unverified, never fakes.
    """
    out = {}
    for key, spec in commands.items():
        if spec is None:
            continue
        if key == "install" or not run:
            result = {"status": "unverified"}
        else:
            # ponytail: shell=True on detected commands — the repo's own scripts, same
            # trust as running `npm test` by hand; --check prints them first so the operator
            # reads what apply will run. Timeout kills the shell, not its grandchildren.
            started = time.monotonic()
            try:
                p = subprocess.run(spec["cmd"], shell=True, cwd=repo,
                                   timeout=timeout, capture_output=True)
                result = {"exit": p.returncode, "seconds": round(time.monotonic() - started, 3),
                          "status": "ok" if p.returncode == 0 else "fail"}
            except subprocess.TimeoutExpired:
                result = {"exit": None, "seconds": timeout, "status": "timeout"}
        out[key] = {**spec, **result}
    return out


def _git(repo, *args):
    try:
        p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=30)
        return p.stdout if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _repo_name(repo):
    """The origin remote's basename (a worktree dir is named after its branch), else the dir."""
    url = (_git(repo, "remote", "get-url", "origin") or "").strip()
    return url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git") if url else repo.name


def _commit_sizes(repo):
    log = _git(repo, "log", "--shortstat", "-n", "50") or ""
    return [sum(int(n) for n, _ in re.findall(r"(\d+) (insertions?|deletions?)", line))
            for line in log.splitlines() if "insertion" in line or "deletion" in line]


def _tree(repo):
    # ponytail: file count is one level deep — enough to spot src/tests layout
    return [{"dir": p.name, "files": sum(1 for c in p.iterdir() if c.is_file())}
            for p in sorted(Path(repo).iterdir()) if p.is_dir() and not p.name.startswith(".")]


def _lint_configs(repo):
    repo = Path(repo)
    found = [p.name for pat in (".eslintrc*", "eslint.config.*", ".prettierrc*")
             for p in sorted(repo.glob(pat))]
    found += [n for n in ("ruff.toml", ".flake8") if (repo / n).is_file()]
    pp = repo / "pyproject.toml"
    if pp.is_file() and "[tool.ruff" in pp.read_text():
        found.append("pyproject.toml")
    return sorted(found)


def collect_evidence(repo, run=True):
    """Everything the interview cites; never writes into repo."""
    repo = Path(repo)
    # ponytail: rglob walks the whole tree — fine for source repos, slow on vendored ones
    pattern = next((p for p in TEST_PATTERNS if next(iter(repo.rglob(p)), None)), None)
    sizes = _commit_sizes(repo)
    head = _git(repo, "rev-parse", "HEAD")
    return {
        "repo": _repo_name(repo),
        "commands": run_commands(repo, detect_commands(repo), run=run),
        "tree": _tree(repo),
        "tests_dir": next((d for d in ("tests", "test", "spec") if (repo / d).is_dir()), None),
        "test_pattern": pattern,
        "tests_root": bool(pattern and next(iter(repo.glob(pattern)), None)),
        "lint_configs": _lint_configs(repo),
        "lockfiles": [n for n in LOCKFILES if (repo / n).exists()],
        "commit_size_median": statistics.median(sizes) if sizes else None,
        "source_commit": (head or "").strip() or None,
        "workflows": (repo / ".github" / "workflows").is_dir(),
        "secret_paths": [n for n in (".env", "secrets") if (repo / n).exists()],
    }


def _item_ok(repo, name, rel):
    if name == "work-dirs":
        return all((repo / f"work/{d}").is_dir() for d in ("queued", "active", "done"))
    if name == "gitignore-rules":
        gi = repo / rel
        text = gi.read_text() if gi.is_file() else ""
        return "work/**/evidence/*.jsonl" in text and "work/**/evidence/sessions/" in text
    return (repo / rel).exists()


def _pathlike(tok):
    """A token naming a path (an internal `/`); `/build`, `/ship` are skill names."""
    tok = tok.strip("`'\"").rstrip(".,")
    return tok if not tok.startswith("-") and "/" in tok.lstrip("/") \
        and re.fullmatch(r"[/\w.@+-]+", tok) else None


def _gate_drift(repo, cmd):
    """Why a gate command can no longer run here; None when it still can."""
    try:
        toks = shlex.split(cmd)
    except ValueError:
        toks = cmd.split()
    first = toks[0].strip("`'\"") if toks else ""
    # python3 -m X counts as present whenever python3 itself does
    if not first or not ((repo / first).exists() if _pathlike(first) else shutil.which(first)):
        return f"`{first}` is not runnable here"
    bad = next((p for p in map(_pathlike, toks[1:]) if p and not (repo / p).exists()), None)
    return f"`{bad}` does not exist under the repo" if bad else None


def _drift_findings(repo):
    """gate:*/enforced-by:* findings from CONSTRAINTS.md; [] without the file."""
    cm = repo / "CONSTRAINTS.md"
    if not cm.is_file():
        return []
    out, section = [], ""
    for line in cm.read_text().splitlines():
        s = line.strip()
        if s.startswith("#"):
            section = s
        elif section.startswith("## Quality gates") and s.startswith("|"):
            cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]
            if len(cells) > 2 and cells[1] not in ("", "gate", "---") and cells[2].strip("` "):
                why = _gate_drift(repo, cells[2].strip("` "))
                out.append({"name": f"gate:{cells[1]}", "status": "drift" if why else "ok",
                            "fix": f"gate '{cells[1]}' no longer runs: {why} — fix CONSTRAINTS.md"
                                   if why else ""})
        elif "enforced by:" in s:
            for tok in s.split("enforced by:", 1)[1].split():
                p = _pathlike(tok)
                if p and not (repo / p).exists():
                    out.append({"name": f"enforced-by:{p}", "status": "drift",
                                "fix": f"'enforced by' names {p}, which does not exist —"
                                       f" fix CONSTRAINTS.md"})
    return out


def check(repo):
    """One {name, status, fix} per REQUIRED item, then CONSTRAINTS.md drift."""
    repo = Path(repo)
    findings = [{"name": n, "status": "ok" if _item_ok(repo, n, r) else "missing", "fix": FIXES[n]}
                for n, r in REQUIRED]
    return findings + _drift_findings(repo)


def _questionnaire(ev):
    """QUESTIONS with each recommended answer and its one-line evidence citation."""
    def gate(key):
        spec = (ev.get("commands") or {}).get(key)
        return (spec["cmd"], spec["evidence"]) if spec else ("none", "no evidence found")
    med, locks = ev.get("commit_size_median"), ev.get("lockfiles") or []
    secrets = ev.get("secret_paths") or []
    never = "expose secrets; git stash; deploy; delete data"
    if secrets:
        never += "; touch " + ", ".join(secrets)
    if ev.get("tests_dir"):
        tests_ev = f"{ev['tests_dir']}/ with {ev.get('test_pattern') or 'test'} files"
    else:
        tests_ev = (f"{ev['test_pattern']} in repo root" if ev.get("tests_root")
                    else f"{ev['test_pattern']} files in the tree") if ev.get("test_pattern") else "no tests found"
    size = 100 if med is None or med <= 120 else int(med + 25) // 50 * 50
    dep = f"ask first before adding one; pin via {locks[0]}" if locks else "ask first before adding one"
    wf = ".github/workflows " + ("present" if ev.get("workflows") else "absent")
    recs = {"must_tests": ("yes", tests_ev), "gate_test": gate("test"), "gate_build": gate("build"),
            "gate_lint": gate("lint"),
            "commit_size": (str(size), f"median commit {med:g} lines" if med is not None else "no commit history"),
            "dependencies": (dep, f"{locks[0]} present" if locks else "no lockfile found"),
            "pr_authorization": ("no (ask first)", wf),
            "never": (never, "; ".join(f"{s} present" for s in secrets) if secrets
                      else "no .env or secrets/ found")}
    return [dict(id=i, text=t, recommended=recs[i][0], evidence=recs[i][1]) for i, t in QUESTIONS]


def interview(evidence, answers=None, ask=input):
    """Resolve the 8 answers. '' accepts the recommendation, 'reject' drops it.

    With `answers` (id -> string) given, never asks: missing ids accept the
    recommendation. Otherwise prints each numbered question with its
    recommendation and evidence, then reads ask().
    """
    out, qs = {}, _questionnaire(evidence)
    for n, q in enumerate(qs, 1):
        if answers is None:
            print(f"[{n}/{len(qs)}] {q['id']}: {q['text']}")
            print(f"    recommended: {q['recommended']}")
            print(f"    evidence: {q['evidence']}")
            raw = ask("answer (empty = accept, 'reject' = drop): ") or ""
        else:
            raw = answers.get(q["id"], "")
        raw = str(raw).strip()
        if raw.lower() != "reject":
            out[q["id"]] = raw or q["recommended"]
    return out


def render_constraints(evidence, answers):
    """CONSTRAINTS.md text: the _shared template filled from evidence + answers.

    Comment lines and empty placeholder bullets never survive; rejected or
    `none` answers drop their principle, row or bullet.
    """
    ev, ans, out, section = evidence, answers or {}, [], ""
    for line in (_TEMPLATE_DIR / "constraints.template.md").read_text().splitlines():
        s = line.strip()
        if s.startswith("<!--"):
            continue
        if line.startswith("#"):
            section = s
            out.append(line.replace("<repo>", str(ev.get("repo") or "this repo")))
        elif s == "-":  # placeholder bullet: inject what the section earned, else drop
            if section.startswith("## Project standards") and ev.get("lint_configs"):
                out.append(f"- Lint configs: {', '.join(ev['lint_configs'])}.")
            elif section.startswith("## Technical constraints") and ans.get("dependencies"):
                out.append(f"- Dependencies: {ans['dependencies']}.")
        elif section.startswith("### MUST") and s.startswith("- "):
            if ans.get("must_tests") == "yes":
                out.append(line)
        elif section.startswith("## Quality gates") and s.startswith("|"):
            cells = [c.strip() for c in s.split("|")]
            cmd = ans.get({"tests": "gate_test", "build": "gate_build", "lint": "gate_lint"}.get(cells[1], ""))
            if cells[1] not in ("tests", "build", "lint"):
                out.append(line)  # header or separator row
            elif cmd and cmd != "none":
                esc = cmd.replace("|", "\\|")  # a pipe would split the table row
                out.append(f"| {cells[1]} | `{esc}` | {cells[3]} |")
        elif section.startswith("## Project standards") and s.startswith("- Commits:"):
            out.append(f"- Commits: about {ans.get('commit_size', '100')} changed lines, one task each.")
        elif section.startswith("## Project standards") and s.startswith("- Tests live in"):
            d, pat = ev.get("tests_dir"), ev.get("test_pattern")
            if d:
                out.append(f"- Tests live in `{d}`" + (f"; named `{pat}`" if pat else "") + ".")
            elif pat and ev.get("tests_root"):
                out.append(f"- Tests in the repo root follow `{pat}`.")
        elif section.startswith("## Boundaries") and s.startswith("- Always do:"):
            out.append(line.rstrip(".") + "; open a PR." if ans.get("pr_authorization") == "yes" else line)
        elif section.startswith("## Boundaries") and s.startswith("- Ask first:"):
            out.append(line.replace("open a PR, ", "") if ans.get("pr_authorization") == "yes" else line)
        elif section.startswith("## Boundaries") and s.startswith("- Never:"):
            if ans.get("never"):
                out.append(f"- Never: {ans['never']}.")
        else:
            out.append(line)
    # a heading that earned no body (e.g. SHOULD with no principle) goes too
    body = [l for l in out if l.strip()]
    level = lambda l: len(l) - len(l.lstrip("#")) if l.startswith("#") else 99
    dead = {l for i, l in enumerate(body) if i and l.startswith("#")
            and (i + 1 == len(body) or level(body[i + 1]) <= level(l))}
    text = "\n".join(l for l in out if l not in dead)
    return re.sub(r"\n{3,}", "\n\n", text).strip("\n") + "\n"


def apply(repo, source, answers=None, run=True, ask=input):
    """Install every missing REQUIRED item, idempotently; never overwrites.

    Returns the names it created plus finding strings (e.g. the agents-md
    ask-first finding). Existing skill dirs are left alone: upgrading them is
    out of scope.
    """
    repo, source = Path(repo), Path(source)
    created = []
    # evidence before any install writes: the constitution must cite the repo as it was
    ev = None if (repo / "CONSTRAINTS.md").exists() else collect_evidence(repo, run=run)
    for name, rel in _SKILL_ITEMS:
        if not (repo / rel).exists():
            shutil.copytree(source / rel, repo / rel, ignore=shutil.ignore_patterns("__pycache__"))
            created.append(name)
    for rel in _DEP_FILES:
        if not (repo / rel).exists():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / rel, repo / rel)
            created.append(f"file:{rel}")
    if any(n.startswith("skills/") for n in created):
        commit = (_git(source, "rev-parse", "HEAD") or "unknown\n").strip()
        (repo / ".agents/skills/PROVENANCE.md").write_text(
            f"# PROVENANCE\n\nSource commit: {commit}\n")
    if not os.path.lexists(repo / ".claude/skills"):
        (repo / ".claude").mkdir(exist_ok=True)
        os.symlink("../.agents/skills", repo / ".claude/skills")
        created.append("claude-skills-link")
    tmpl = (_TEMPLATE_DIR / "agents-md.template.md").read_text()
    if not (repo / "AGENTS.md").exists():
        (repo / "AGENTS.md").write_text(tmpl)
        created.append("agents-md")
    elif (repo / "AGENTS.md").read_text() != tmpl:
        created.append("agents-md: differs from doctrine, ask first")
    if not os.path.lexists(repo / "CLAUDE.md"):
        os.symlink("AGENTS.md", repo / "CLAUDE.md")
        created.append("claude-md-link")
    if ev is not None:
        (repo / "CONSTRAINTS.md").write_text(render_constraints(ev, interview(ev, answers, ask)))
        created.append("constraints-md")
    made = [d for d in ("queued", "active", "done") if not (repo / "work" / d).is_dir()]
    for d in made:
        w = repo / "work" / d
        w.mkdir(parents=True)
        (w / ".gitkeep").write_text("")
    if made:
        created.append("work-dirs")
    readme, src_readme = repo / "work/README.md", source / "work/README.md"
    if not readme.exists() and src_readme.is_file():
        keep = [p for p in src_readme.read_text().split("\n\n") if not p.startswith("Legacy items")]
        readme.parent.mkdir(parents=True, exist_ok=True)
        readme.write_text("\n\n".join(keep).rstrip("\n") + "\n")
        created.append("work-readme")
    profile = repo / ".agents/verify/README.md"
    if not profile.exists():
        profile.parent.mkdir(parents=True, exist_ok=True)
        profile.write_text((_TEMPLATE_DIR / "verify-profile.template.md").read_text()
                           .replace("<repo>", _repo_name(repo)))
        created.append("verify-profile")
    gi = repo / ".gitignore"
    text = gi.read_text() if gi.is_file() else ""
    missing = [r for r in GITIGNORE_RULES if r not in text]
    local_profile = f"/{models.LOCAL_WORKFLOW_PROFILE}"
    if local_profile not in text.splitlines():
        missing.append(local_profile)
    if missing:
        text += "" if not text or text.endswith("\n") else "\n"
        if GITIGNORE_COMMENT not in text:
            text += GITIGNORE_COMMENT + "\n"
        gi.write_text(text + "\n".join(missing) + "\n")
        created.append("gitignore-rules")
    return created


def _jev_key():
    """resolve_key() from the vendored jev client, imported by path."""
    return runpy.run_path(str(_TEMPLATE_DIR / "jev" / "jev_client.py"))["resolve_key"]()


def _env(name, ok, fix):
    """One environment finding: ok, or fix with the detail."""
    return {"name": name, "status": "ok" if ok else "fix", "detail": "" if ok else fix}


def environment_report(repo):
    """Report optional workflow tools without running a provider probe."""
    repo = Path(repo)
    try:
        profile = models.workflow_profile(repo)
        status = dict(name="workflow-models", status="ok",
                      detail="configured profile" if profile else "current session")
    except (OSError, ValueError) as exc:
        profile = {}
        status = dict(name="workflow-models", status="optional", detail=f"{exc}; using current session")
    out = [status]
    harnesses = {"pi", "muse", "opencode"}
    harnesses.update(route["harness"] for tier in models.WORKFLOW_TIERS
                     for route in profile.get(tier, []) if route["harness"] != "native")
    for name in sorted(harnesses):
        detected = bool(shutil.which(name))
        out.append(dict(name=name, status="detected" if detected else "optional",
                        detail="on PATH; model access unverified" if detected else "absent"))
    if "jev" in profile.get("services", []):
        old = Path.cwd()
        try:
            os.chdir(repo)  # the vendored client searches .env from the cwd up
            key = _jev_key()
        except (OSError, KeyError):
            key = None
        finally:
            os.chdir(old)
        out.append(_env("jev", bool(key), "enabled but unavailable; use local evidence checks"))
    else:
        out.append(dict(name="jev", status="optional", detail="disabled"))
    try:
        r = subprocess.run(JEV_TESTS_CMD, cwd=repo, capture_output=True, text=True, timeout=300)
        err = [l for l in (r.stderr or "").splitlines() if l.strip()]
        ok, detail = r.returncode == 0, (err[-1] if err else f"exit {r.returncode}")
    except (OSError, subprocess.TimeoutExpired) as exc:
        ok, detail = False, str(exc)
    out.append(_env("jev-tests", ok, detail))
    return out


PRESETS = Path(__file__).resolve().parents[1] / "presets"
PI_PACKAGE = "@earendil-works/pi-coding-agent"


def _route_label(route):
    return "/".join(route[k] for k in ("provider", "model") if route.get(k)) or route["harness"]


def probe_routes(repo):
    """Probe each route in the saved profile once; 1 when a configured tier has no live route."""
    profile = models.workflow_profile(repo)
    results, code = {}, 0
    for tier in models.WORKFLOW_TIERS:
        routes = profile.get(tier) or []
        for route in routes:
            key = json.dumps(route, sort_keys=True)
            if key not in results:
                _, skipped = models.probed_routes([route], run=subprocess.run)
                results[key] = skipped[0]["reason"] if skipped else None
                reason = results[key]
                print(f"ROUTE OK {_route_label(route)}" if reason is None
                      else f"ROUTE FAIL {_route_label(route)} {reason}")
        if routes and all(results[json.dumps(r, sort_keys=True)] for r in routes):
            print(f"NO ROUTE {tier} — every route failed; the workflow uses the current session")
            code = 1
    return code


def setup(repo, preset="opencode-console"):
    """Node.js 22, pi, the OpenCode Console sign-in, the preset profile, then the route probe."""
    repo = Path(repo)
    try:
        node = subprocess.run(["node", "--version"], capture_output=True, text=True).stdout
        major = int(node.strip().lstrip("v").split(".")[0])
    except (OSError, ValueError):
        major = 0
    if major < 22:
        print("FIX install Node.js 22 or later, then run onboard.py --setup again")
        return 1
    steps = [] if shutil.which("pi") else [["npm", "install", "-g", PI_PACKAGE]]
    steps += [["npx", "-y", "@opencode/console", "setup", "pi"], ["pi", "update", "--models"]]
    for cmd in steps:
        print(" ".join(cmd))
        try:
            ok = subprocess.run(cmd).returncode == 0
        except OSError:
            ok = False
        if not ok:
            print(f"FIX {' '.join(cmd)} failed; fix it and run onboard.py --setup again")
            return 1
    path = repo / models.LOCAL_WORKFLOW_PROFILE
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text((PRESETS / f"{preset}.json").read_text(encoding="utf-8"), encoding="utf-8")
        print(f"applied {models.LOCAL_WORKFLOW_PROFILE} from the {preset} preset")
    return probe_routes(repo)


def main(argv=None):
    # the task text says parents[3]; the scripts/ dir adds a level — parents[4] is the repo root
    default_source = str(Path(__file__).resolve().parents[4])
    ap = argparse.ArgumentParser(prog="onboard.py", description="onboard a repo onto the six skills")
    ap.add_argument("--check", action="store_true", help="report missing items + evidence, write nothing")
    ap.add_argument("--source", default=default_source, help="repo the skills are installed from")
    ap.add_argument("--no-run", action="store_true", help="record commands as unverified instead of running")
    ap.add_argument("--json", action="store_true", help="with --check: one JSON object instead of lines")
    ap.add_argument("--answers", metavar="FILE", help="JSON file of interview answers (id -> answer)")
    ap.add_argument("--yes", action="store_true", help="accept every recommendation without asking")
    ap.add_argument("--model-profile", type=Path, metavar="FILE",
                    help="save explicitly chosen local model routes; no credentials")
    ap.add_argument("--setup", action="store_true",
                    help="install pi, sign in to OpenCode Console, save the preset profile, probe routes")
    ap.add_argument("--probe-routes", action="store_true",
                    help="send one liveness call per saved route and report which answer")
    ap.add_argument("target", nargs="?", default=".")
    args = ap.parse_args(argv)
    if args.setup:
        return setup(Path(args.target).resolve())
    if args.probe_routes:
        return probe_routes(Path(args.target).resolve())
    repo, source = Path(args.target).resolve(), Path(args.source).resolve()
    profile = None
    if args.model_profile:
        if args.check:
            ap.error("--model-profile applies choices and cannot be used with --check")
        try:
            profile = models.read_workflow_profile(args.model_profile)
            for name in ("runner.md", "scripts/models.py"):
                installed = repo / ".agents/skills/_shared" / name
                if installed.is_file() and "--workflow" not in installed.read_text(encoding="utf-8"):
                    ap.error("update the installed workflow skills from the current source, then retry")
        except (OSError, ValueError) as exc:
            ap.error(f"invalid model profile: {exc}")
    if not args.check:
        answers = json.loads(Path(args.answers).read_text()) if args.answers else ({} if args.yes else None)
        created = apply(repo, source, answers=answers, run=not args.no_run)
        if profile is not None:
            path = repo / models.LOCAL_WORKFLOW_PROFILE
            content = json.dumps(profile, indent=2) + "\n"
            if not path.is_file() or path.read_text(encoding="utf-8") != content:
                with tempfile.TemporaryDirectory(dir=path.parent) as temp:
                    staged = Path(temp) / path.name
                    staged.write_text(content, encoding="utf-8")
                    staged.replace(path)
                created.append(str(models.LOCAL_WORKFLOW_PROFILE))
        for name, rel in _SKILL_ITEMS:  # present-but-not-copied: an upgrade, out of scope
            if (repo / rel).exists() and name not in created:
                print(f"NOTE {name}: already present (upgrade out of scope, not overwritten)")
        for n in created:
            print(n if n.endswith("ask first") else f"applied {n}")
    findings = check(repo)
    env = environment_report(repo)
    if not args.json:
        for f in findings:
            tag = f["status"].upper()  # MISSING / DRIFT / OK
            print(f"{tag} {f['name']}" + (f" — {f['fix']}" if f["status"] != "ok" else ""))
        for e in env:
            print(f"ENV {e['status'].upper()} {e['name']}" + (f" — {e['detail']}" if e['detail'] else ""))
    if args.check:
        evidence = collect_evidence(repo, run=False)  # --check runs no detected command
        if args.json:
            print(json.dumps({"findings": findings, "evidence": evidence, "environment": env},
                             indent=2))
        else:
            print("evidence:")
            cmds = ", ".join(f"{k}: {v['status']} `{v['cmd']}`" for k, v in evidence["commands"].items())
            print(f"  commands: {cmds or 'none detected'}")
            print(f"  tests_dir: {evidence['tests_dir']}")
            print(f"  test_pattern: {evidence['test_pattern']}")
            print(f"  commit_size_median: {evidence['commit_size_median']}")
    return 1 if any(f["status"] in ("missing", "drift") for f in findings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
