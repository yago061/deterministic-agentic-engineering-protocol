#!/usr/bin/env bash
# PostToolUse: ruff (fixes and formats), mypy and the tests of the edited file.
# Exit code 2 hands the error back to Claude, which fixes it before moving on.
# The logic lives in scripts/ and has tests. No jq needed.
cd "$CLAUDE_PROJECT_DIR" || exit 1
unset VIRTUAL_ENV  # another checkout's environment would make uv warn on every edit
export PYTHONUTF8=1
exec uv run --no-sync python scripts/gate.py hook-edit
