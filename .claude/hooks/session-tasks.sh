#!/usr/bin/env bash
# SessionStart (also after /clear): creates the phase's tasks from the roadmap and says what is next.
# The logic lives in scripts/ and has tests. No jq needed.
cd "$CLAUDE_PROJECT_DIR" || exit 1
unset VIRTUAL_ENV  # another checkout's environment would make uv warn on every edit
export PYTHONUTF8=1
exec uv run --no-sync python scripts/roadmap_tasks.py hook-session
