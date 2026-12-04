# Project constraints

This repository distributes a development workflow. Its tools use the Python standard library. Core workflow checks run locally without a model account.

## Quality gates

| gate | command | enforced by |
| --- | --- | --- |
| tests | `python3 -B scripts/check.py` | Local review and GitHub Actions |

A behavior change needs a regression test. Run the test once before the fix and again after the fix.

## Boundaries

- Always do local checks and keep changes within the approved work item.
- Ask first before pushing, opening a pull request, publishing, adding a dependency, or using a paid service.
- Keep credentials and local model profiles out of commits.
