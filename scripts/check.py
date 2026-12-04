#!/usr/bin/env python3
"""Check the distribution and run its offline workflow tests."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEST_DIRS = (
    "_shared/jev",
    "_shared/scripts",
    "council/scripts",
    "onboarding/scripts",
    "ship/scripts",
    "tasks/scripts",
)


def main():
    skills = ROOT / ".agents/skills"
    commands = [
        [sys.executable, "-B", str(skills / "onboarding/scripts/onboard.py"), "--check"],
        *(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s",
             str(skills / folder), "-p", "test_*.py"]
            for folder in TEST_DIRS
        ),
    ]
    for command in commands:
        result = subprocess.run(command, cwd=ROOT, check=False)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
