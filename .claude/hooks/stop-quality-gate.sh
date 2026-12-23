#!/usr/bin/env bash
# Stop: a turn cannot end with changes that break style, types, layers, tests or coverage.
# Blocks once per turn (`stop_hook_active`), so it can never loop.
# The logic lives in scripts/ and has tests. No jq needed.
cd "$CLAUDE_PROJECT_DIR" || exit 1
unset VIRTUAL_ENV  # another checkout's environment would make uv warn on every edit
export PYTHONUTF8=1
exec uv run --no-sync python scripts/gate.py hook-stop
