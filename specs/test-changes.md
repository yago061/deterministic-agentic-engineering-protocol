# Test changes

## 2026-12-24

Spec 004: rewriting a sealed test now needs a person, so the tests that allowed it changed

- `tests/protocol/test_gate.py`

## 2026-12-24

DAEP v1.1: the seal covers test settings, and the dialog, pytest-randomly and the shared-state rule are added

- `.claude/agents/adversarial-reviewer.md`
- `.claude/agents/python-implementer.md`
- `.claude/agents/spec-qa-architect.md`
- `.claude/hooks/agent-gate.sh`
- `.claude/hooks/post-edit-check.sh`
- `.claude/hooks/session-tasks.sh`
- `.claude/hooks/stop-quality-gate.sh`
- `.claude/settings.json`
- `pyproject.toml`
- `scripts/gate.py`

## 2026-12-24

DAEP 1.2: agent commits are held, CI checks the history, and hooks fail closed

- `.claude/settings.json`
- `scripts/gate.py`
