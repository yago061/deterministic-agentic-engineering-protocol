#!/usr/bin/env bash
# PreToolUse and SubagentStop: agent-gate.sh <hook-agent-edit|hook-agent-stop>
# They live in settings.json, not in the agents' frontmatter: Claude Code skips frontmatter hooks,
# without a word, in a folder you have not trusted yet.
# The logic lives in scripts/ and has tests. No jq needed.
cd "$CLAUDE_PROJECT_DIR" || exit 1
unset VIRTUAL_ENV  # another checkout's environment would make uv warn on every edit
export PYTHONUTF8=1
exec uv run --no-sync python scripts/gate.py "$1"
