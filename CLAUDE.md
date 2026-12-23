# Shop (example project)

Issues invoices for a small shop. It is the worked example of **The Deterministic Agentic Engineering Protocol**. Vision: `docs/01-vision.md`.

## The protocol (DAEP)

Full guide: `docs/DAEP.md`. It applies to every change of behaviour; a typo or a document does not need it.

1. **No code without an approved spec.** If `specs/<feature>/spec.md` is missing, draft it from `specs/_template/` and ask for approval. Only a person approves: write `**Status:** approved (date)` only when the user says so explicitly.
2. **One task per loop**, taken from `specs/<feature>/tasks.md`. If it does not fit in 40% of the context window, split it.
3. **Never work around a block.** No regenerated `gate/`, no `type: ignore`, no relaxed test, no `gate.py seal` to make something pass. That command is for people.

### Delegation

When the user asks you to implement a task, you are the **orchestrator** and write no code yourself. You are authorised to delegate to these three subagents:

1. **`spec-qa-architect`**: contracts and tests in RED. When it ends, a hook requires them to fail and seals them.
2. **`python-implementer`**: source code until GREEN. When it ends, a hook requires the seal intact and the gate green.
3. **`adversarial-reviewer`**: `APPROVED` or blockers, which go back to the implementer (or to QA, if a test is wrong or missing). Then the reviewer looks again. After three rounds, stop and ask.
4. **Close**: tick the task in `tasks.md`, update `progress.md` (5 lines at most: done, decided, next) and ask the user to commit and run `/clear`. The commit ends the seal, so do not start another task before it. When the phase is finished, tick its checkboxes in the roadmap.

Give each subagent only the path of the spec and the task id. It reads the rest from the files.

### Commands

| To | Run | With make |
| --- | --- | --- |
| Know what is next | `uv run --no-sync python scripts/roadmap_tasks.py next` | `make next` |
| Check one file | `uv run --no-sync python scripts/gate.py check <file>` | `make check F=<file>` |
| Check everything | `uv run --no-sync python scripts/gate.py gate` | `make gate` |

## Layout

- `src/shop/`: `domain/` (rules and `schemas.py`), `application/`, `infrastructure/`. Layers in `docs/03-architecture.md`
- `roadmap/plan.md`: phases and tasks · `specs/NNN-.../`: spec, tasks and progress
- `tests/unit/`, `tests/features/` (Gherkin), `tests/step_defs/`
- `tests/protocol/`, `install.py`, `templates/`: the protocol's own tooling, not part of the shop
