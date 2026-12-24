# Tasks · Phase 4 — Seal coverage

**Goal:** a green gate cannot come from changing what surrounds the tests, and a wrong test has a clean way out.

The tests live in `tests/protocol/`, not in Gherkin: this is the protocol's own tooling. There is no `schemas.py` either; `scripts/gate.py` only uses the standard library.

Protecting the configuration comes last on purpose. Once it works, no subagent can edit `scripts/gate.py`.

- [x] **T1** · Changing an existing test needs a person and a reason, and the seal compares content on disk · covers AC4 (for tests), AC6, AC7, AC9, AC10
  - Includes `test_*.py` and `*_test.py` outside `tests/`, line endings and ignored files. Configuration files are T3.
  - `install.py` leaves `specs/003-order-limits`, `specs/004-seal-coverage` and `specs/test-changes.md` out of a new project.
- [x] **T2** · The main agent's `gate.py seal` asks the person, and a subagent's is denied · covers AC8, AC11
  - A new `PreToolUse` entry in `.claude/settings.json`. Do not edit the existing one: the installer would duplicate it.
- [x] **T3** · The seal and the edit guard protect the configuration, and the documents say so · covers AC1, AC2, AC3, AC4 (for configuration), AC5
  - Connect the edit guard in the last edit of `scripts/gate.py`: from then on it blocks the implementer.

**Done when**

- The two attacks that were green, a root `conftest.py` and `-k` in `pyproject.toml`, end with exit code 2.
- The approval dialog has been seen in a real session, and refusing it seals nothing.

Closed in one final pass requested by the user. Open limits: `docs/DAEP.md`.
