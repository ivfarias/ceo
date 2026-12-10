#!/usr/bin/env python3
"""Validate or resolve the user's local workflow model profile."""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

LOCAL_WORKFLOW_PROFILE = Path(".agents/workflow-models.local.json")
WORKFLOW_TIERS = ("routine", "standard", "deep", "council")
WORKFLOW_SERVICES = ("jev",)
ROUTE_FIELDS = {"harness", "provider", "model", "level", "family"}
PROBE_TIMEOUT = 120
ROUTE_TOKEN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./:@+-]*")
HARNESS_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


def read_workflow_profile(path):
    """Read route choices. The profile contains identifiers, never commands."""
    profile = json.loads(Path(path).read_text(encoding="utf-8"))
    keys = {*WORKFLOW_TIERS, "services"}
    if not isinstance(profile, dict) or profile.keys() - keys:
        raise ValueError(f"expected a profile with only these fields: {', '.join(sorted(keys))}")
    services = profile.get("services", [])
    if not isinstance(services, list) or any(service not in WORKFLOW_SERVICES for service in services):
        raise ValueError("services must be a list of supported service names (jev)")
    for tier in WORKFLOW_TIERS:
        choices = profile.get(tier, [])
        if not isinstance(choices, list):
            raise ValueError(f"{tier} must be a list of routes")
        for choice in choices:
            if (not isinstance(choice, dict) or choice.keys() - set(ROUTE_FIELDS)
                    or not isinstance(choice.get("harness"), str)
                    or not HARNESS_NAME.fullmatch(choice["harness"])):
                raise ValueError(f"{tier} requires a harness name and valid route fields")
            if any(not isinstance(value, str) or not ROUTE_TOKEN.fullmatch(value)
                   for value in choice.values()):
                raise ValueError(f"{tier} route fields must be identifiers")
    return profile


def workflow_profile(repo):
    """Read the user's local choices. A fresh checkout uses the current session."""
    try:
        return read_workflow_profile(Path(repo) / LOCAL_WORKFLOW_PROFILE)
    except FileNotFoundError:
        return {}


def workflow_routes(tier, profile):
    """Return available candidates in order. Availability never proves auth."""
    if tier == "council" and tier not in profile and "deep" in profile:
        tier = "deep"
    choices = profile.get(tier, [])
    candidates = [r for r in choices if r["harness"] == "native" or shutil.which(r["harness"])]
    return [*candidates, {"harness": "current"}]


def pi_result(stdout):
    """(text, stop_reason, error, tool_calls) from the last assistant message of pi --mode json."""
    text, stop_reason, error, tool_calls = "", None, None, 0
    for line in (stdout or "").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        message = event.get("message") or {}
        if event.get("type") != "message_end" or message.get("role") != "assistant":
            continue
        items = [c for c in message.get("content") or [] if isinstance(c, dict)]
        tool_calls += sum(1 for c in items if c.get("type") == "toolCall")
        text = "".join(c.get("text") or "" for c in items if c.get("type") == "text")
        stop_reason, error = message.get("stopReason"), message.get("errorMessage")
    return text.strip(), stop_reason, error, tool_calls


def probe(route, run=subprocess.run):
    """Why a pi route failed its liveness call, or None when it answered.

    It passes on the reply text and the stop reason, never on the exit code.
    Other harnesses have no portable probe, so they pass.
    """
    if route["harness"] != "pi":
        return None
    cmd = ["pi", "-p", "--mode", "json", "--no-session", "--no-tools", "--no-context-files"]
    for flag, field in (("--provider", "provider"), ("--model", "model"), ("--thinking", "level")):
        if route.get(field):
            cmd += [flag, route[field]]
    try:
        done = run([*cmd, "Reply OK"], stdin=subprocess.DEVNULL, capture_output=True,
                   text=True, timeout=PROBE_TIMEOUT)
    except subprocess.TimeoutExpired:
        return "timeout"
    except OSError as exc:
        return f"pi not runnable: {exc.strerror or exc}"
    text, stop_reason, error, _ = pi_result(done.stdout)
    if text and stop_reason != "error":
        return None
    stderr = [line.strip() for line in (done.stderr or "").splitlines() if line.strip()]
    return error or (stderr[0] if stderr else "no reply")


def probed_routes(routes, run=subprocess.run):
    """(live routes in order, skipped routes with their reasons)."""
    live, skipped = [], []
    for route in routes:
        reason = probe(route, run)
        if reason is None:
            live.append(route)
        else:
            skipped.append({"route": route, "reason": reason})
    return live, skipped


def council_seats(routes, size=3):
    """The first live route of each family, in ranked order, up to size seats."""
    seats, families = [], set()
    for route in routes:
        family = route.get("family") or route.get("model") or route["harness"]
        if route["harness"] != "current" and family not in families:
            seats.append(route)
            families.add(family)
    return seats[:size]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", choices=WORKFLOW_TIERS, help="resolve one workflow tier")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="checkout that owns the profile")
    parser.add_argument("--probe", action="store_true",
                        help="send one liveness call per pi route and drop the routes that fail")
    args = parser.parse_args(argv)
    try:
        profile = workflow_profile(args.repo)
    except (OSError, ValueError) as exc:
        if not args.workflow:
            parser.error(str(exc))
        print(f"Workflow profile unavailable: {exc}. Using the current session.", file=sys.stderr)
        profile = {}
    if args.workflow:
        out = {"routes": workflow_routes(args.workflow, profile),
               "services": sorted(set(profile.get("services", [])))}
        if args.probe:
            out["routes"], out["skipped"] = probed_routes(out["routes"])
            if args.workflow == "council":
                out["seats"] = council_seats(out["routes"])
        print(json.dumps(out))
    else:
        print("The workflow model profile is valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
