#!/usr/bin/env bash
# Install the CEO workflow into the current git repository.
#
#   bash <(curl -fsSL https://raw.githubusercontent.com/ivfarias/ceo/main/.agents/skills/onboarding/scripts/install.sh)
#
# It keeps a copy of the workflow in ~/.cache/ceo-workflow and runs onboarding.
# Add --setup to also install pi, sign in to OpenCode Console and probe the model routes.
# WORKFLOW_SOURCE=<checkout> uses an existing checkout and skips the clone.
set -euo pipefail

target=$(git rev-parse --show-toplevel 2>/dev/null) || {
  echo "FIX run this inside the git repository that should get the workflow"; exit 1; }
source_dir=${WORKFLOW_SOURCE:-$HOME/.cache/ceo-workflow}

if [[ -z ${WORKFLOW_SOURCE:-} ]]; then
  if [[ -d $source_dir/.git ]]; then
    git -C "$source_dir" pull -q --ff-only
  else
    git clone -q --depth 1 https://github.com/ivfarias/ceo.git "$source_dir"
  fi
fi

python3 "$source_dir/.agents/skills/onboarding/scripts/onboard.py" --source "$source_dir" "$target" \
  || echo "NOTE onboarding listed items to finish above"
if [[ ${1:-} == --setup ]]; then
  python3 "$target/.agents/skills/onboarding/scripts/onboard.py" --setup "$target"
fi
