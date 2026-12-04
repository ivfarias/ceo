#!/usr/bin/env python3
"""Validate or resolve the user's local workflow model profile."""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

LOCAL_WORKFLOW_PROFILE = Path(".agents/workflow-models.local.json")
WORKFLOW_TIERS = ("routine", "standard", "deep", "council")
WORKFLOW_SERVICES = ("jev",)
ROUTE_FIELDS = {"harness", "provider", "model", "level"}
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", choices=WORKFLOW_TIERS, help="resolve one workflow tier")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="checkout that owns the profile")
    args = parser.parse_args(argv)
    try:
        profile = workflow_profile(args.repo)
    except (OSError, ValueError) as exc:
        if not args.workflow:
            parser.error(str(exc))
        print(f"Workflow profile unavailable: {exc}. Using the current session.", file=sys.stderr)
        profile = {}
    if args.workflow:
        print(json.dumps({
            "routes": workflow_routes(args.workflow, profile),
            "services": sorted(set(profile.get("services", []))),
        }))
    else:
        print("The workflow model profile is valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
