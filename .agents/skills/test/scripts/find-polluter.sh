#!/usr/bin/env bash
# Linear scan to find which test creates unwanted files/state.
# Usage: [TEST_CMD='npm test'] ./find-polluter.sh <file_or_dir_to_check> <test_pattern>
# Example: TEST_CMD='pytest' ./find-polluter.sh 'tmp/leftover.lock' '*_test.py'
#
# The pattern is matched with `find -path`, which compares the whole
# ./-prefixed path — lead with `*` (`*/src/*.test.ts`), not `src/**`.

set -e

if [ $# -ne 2 ]; then
  echo "Usage: [TEST_CMD='npm test'] $0 <file_to_check> <test_pattern>"
  echo "Example: TEST_CMD='pytest' $0 'tmp/leftover.lock' '*_test.py'"
  exit 1
fi

POLLUTION_CHECK="$1"
TEST_PATTERN="$2"
TEST_CMD="${TEST_CMD:-npm test}"

# A baseline that is already dirty cannot attribute pollution to any test.
# Exiting 0 here was the bug: the example once was `.git`, which exists in
# every repo this would run in; the example is now a path absent until a test creates it.
if [ -e "$POLLUTION_CHECK" ]; then
  echo "❌ '$POLLUTION_CHECK' already exists before any test ran."
  echo "   Remove it (or check a path that does not yet exist) and re-run."
  exit 2
fi

echo "🔍 Searching for test that creates: $POLLUTION_CHECK"
echo "Test pattern: $TEST_PATTERN   Test command: $TEST_CMD"
echo ""

TEST_FILES=$(find . -path "$TEST_PATTERN" | sort)
if [ -z "$TEST_FILES" ]; then
  echo "❌ No file matched '$TEST_PATTERN'. Patterns are matched against the"
  echo "   full ./-prefixed path — try leading with '*'."
  exit 2
fi
TOTAL=$(printf '%s\n' "$TEST_FILES" | wc -l | tr -d ' ')

echo "Found $TOTAL test files"
echo ""

COUNT=0
printf '%s\n' "$TEST_FILES" | while IFS= read -r TEST_FILE; do
  COUNT=$((COUNT + 1))
  echo "[$COUNT/$TOTAL] Testing: $TEST_FILE"

  $TEST_CMD "$TEST_FILE" > /dev/null 2>&1 || true

  # Check if pollution appeared
  if [ -e "$POLLUTION_CHECK" ]; then
    echo ""
    echo "🎯 FOUND POLLUTER!"
    echo "   Test: $TEST_FILE"
    echo "   Created: $POLLUTION_CHECK"
    echo ""
    echo "Pollution details:"
    ls -la "$POLLUTION_CHECK"
    echo ""
    echo "To investigate:"
    echo "  $TEST_CMD $TEST_FILE    # Run just this test"
    echo "  cat $TEST_FILE          # Review test code"
    exit 1
  fi
done || exit 1

echo ""
echo "✅ No polluter found - all tests clean!"
exit 0
