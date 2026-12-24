# Seal coverage and test changes

**Status:** approved (2026-12-24)

## Problem
The seal covers `tests/` and `schemas.py`. A `conftest.py` elsewhere or a pytest option can turn a failing suite green without breaking it. And when a sealed test is wrong, QA can change it with no human approval and no written reason.

## What it does
- Protects two groups of files:
  - **Tests:** everything under `tests/`, `schemas.py`, and `test_*.py` or `*_test.py` anywhere.
  - **Configuration:** `conftest.py` outside `tests/`; `pytest.ini`, `.pytest.ini`, `pytest.toml`, `.pytest.toml`, `tox.ini`, `setup.cfg`, `.coveragerc`, `mypy.ini`, `.mypy.ini`, `ruff.toml`, `.ruff.toml`, `.importlinter`; `pyproject.toml` except `project.dependencies`; `scripts/gate.py`, `gate/`, `.claude/settings.json`, `.claude/hooks/`, `.claude/agents/`.
- QA may write tests. No subagent may change configuration.
- New tests are sealed automatically. Changing an existing test, or any configuration, needs a person and a reason.
- `gate.py seal "<reason>"` accepts the change, seals it and appends date, reason and files to `specs/test-changes.md`. Run by the main agent, it always asks the person first. Run by a subagent, it is denied.

## What it does not do
- Stop a commit from ending the seal, or a shell command written to hide the call to `gate.py`.
- Detect source code that behaves differently under test, or a dependency that ships a pytest plugin. The reviewer and the diff cover those.
- Check what the body of an added test does. It could change a global that other tests use; the reviewer looks for that.
- Enforce the record in CI.

## Acceptance criteria
- **AC1** · Given a seal, when a root `conftest.py` is added, then the implementer cannot finish and the file is named.
- **AC2** · Given a seal, when the pytest options in `pyproject.toml` change, then the implementer cannot finish; when only `project.dependencies` changes, it can.
- **AC3** · Given a seal, when any other configuration file is added, changed or deleted, then the implementer cannot finish.
- **AC4** · Given a seal, when a protected file is hidden from git (`.gitignore`, `git add`, `assume-unchanged`), then the change is still detected.
- **AC5** · Given a subagent, when it edits configuration with an edit tool, then the edit is blocked.
- **AC6** · Given an open task, when QA only adds new test files, or new `test_` functions or scenarios to existing ones, then they are sealed with no person involved.
- **AC7** · Given a test that exists in the last commit or the seal, when QA changes or deletes it, then nothing is sealed, and QA and the implementer are told a person must accept it.
- **AC8** · Given that pending change, when the main agent runs `gate.py seal "<reason>"`, then the person is asked and sees the reason and the files. If they refuse, nothing changes.
- **AC9** · Given an accepted change, then the implementer can finish and `specs/test-changes.md` has the date, the reason and the files.
- **AC10** · Given a pending change, when `gate.py seal` has no reason or a blank one, then it fails and seals nothing.
- **AC11** · Given a subagent, when it runs `gate.py seal` from Bash or PowerShell, then it is denied.

## Contracts
- Seal record in the git folder: `head`, `tasks_done`, and a content hash per protected file. An older record without hashes is treated as no seal.
- `gate.py seal ["<reason>"]`: exit 0 sealed, 1 with an explanation. The reason is only optional when nothing existing changed.
- New hook command `hook-shell` (`PreToolUse`, `Bash|PowerShell`): JSON with `permissionDecision` `ask` or `deny`; no output for any other command.

## Edge cases and failures
- LF and CRLF versions of a file are the same content.
- "Only adds" means every existing statement is still there, in order, and each addition is a `test_` function with a new name or an import that rebinds nothing. An import that keeps all its names and gains new ones is also an addition. If the file cannot be parsed, or declares an encoding other than UTF-8, it needs a person.
- An added test needs a person if its decorators or default arguments bind a name or change the module (`:=`, `globals()`, `setattr` and the like), or if it is decorated as a step or a fixture. What its body does is not checked: see "What it does not do".
- Annotations of an added test, and the body of a new class in `schemas.py`, follow the same rule as decorators and default arguments: binding a name of the module or changing it needs a person. The ordinary fields of a model do not.
- An added import needs a person if it brings something from `tests/`, everything (`*`), or a name pytest treats as a hook.
- New files are sealed automatically if they are tests, step definitions, `.feature` files, `schemas.py`, data or an empty `__init__.py`. Any other new `.py` under `tests/`, `conftest.py` included, needs a person: it could change or replace what the tests check.
- A new file in `step_defs/` is a step definition only if its own code defines steps. Otherwise it is any other new `.py` and needs a person.
- In `schemas.py`, a class with a new name is also an addition. Changing or deleting an existing one needs a person.
- In a `.feature` file, only scenarios with a new name appended at the end count as added. `Example:` is a synonym of `Scenario:`.
- Ignored files: code (`.py` and compiled modules), `conftest.py` and configuration always count. Ignored data counts if it existed when sealed, so output created by a test run does not block. `__pycache__` never counts.
- Outside `tests/`, these folders never count: other git checkouts (worktrees included), virtual environments (any folder with a `pyvenv.cfg`), `node_modules/`, `build/`, `dist/` and `mutants/`. A protected file inside them that is committed or sealed still counts. Inside `tests/` there are no excluded folders except `__pycache__`.
- A seal record that cannot be read blocks with an explanation.
- `gate.py seal "<reason>"` replaces a seal record that cannot be read, and compares with the last commit.
- An invalid `pyproject.toml` blocks with an explanation.
- Configuration you had already changed before the task blocks until you commit or accept it.

## Open questions
None.
