# Changelog

## 1.2 · 2026-12-24

- A subagent cannot commit or move `HEAD`; a commit with unaccepted test changes asks you.
- `gate.py history <base>` for CI: no existing test or setting changes without a written reason.
- A gate hook that crashes or runs out of time blocks. `PreToolUse` hooks use `onFailure: "block"` (Claude Code 2.1.295+).
- Updating no longer duplicates hook entries in `.claude/settings.json`.

## 1.1 · 2026-12-24

Thanks to the first reader who tried to break it.

- The seal also covers `conftest.py` anywhere, the test, lint and type settings, the gate and the hooks.
- Changing an existing test or setting needs a person and a written reason (`specs/test-changes.md`).
- A new test that touches shared state needs approval, and `pytest-randomly` shuffles the suite.
- `install.py` also updates an existing installation.
- [What can still get past](docs/DAEP.md#what-can-still-get-past).

## 1.0

The first release: seven phases, three roles, hooks and one gate.
