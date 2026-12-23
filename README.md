# The Deterministic Agentic Protocol (DAP)

**Your coding agent will not always write the right code. DAP makes sure the wrong code does not get through.**

[Español](README.es.md) · [Full guide](docs/DAP.md) · [Read it in 5 minutes](docs/dap-in-5-minutes.md) ([PDF](docs/dap-in-5-minutes.pdf))

DAP is a way of working with coding agents: seven phases, from the idea to a clean context, and four technical layers that run them. The agent proposes. Scripts with exit codes decide whether it may go on.

The model is not deterministic, and nothing here changes that. What is deterministic is the gate: the same code always gets the same answer.

This repository is a working implementation for **Python and Claude Code**: three subagents, the hooks, the gate and a finished example.

## Quick start

You need [uv](https://docs.astral.sh/uv/), git and [Claude Code](https://code.claude.com/docs). On Windows, also Git Bash, which comes with Git.

**In a project you already have** (a git repository with a `pyproject.toml`):

```bash
uv run https://raw.githubusercontent.com/yago061/deterministic-agentic-protocol/main/install.py
```

It only adds. A file of yours is never overwritten: if one clashes, it is kept and listed so you can merge it. The type errors you already have are recorded as known debt and do not block you.

**In a new project:** press **Use this template**, clone your copy and run:

```bash
uv run install.py --start my_package
uv sync
```

That removes the example and leaves an empty project under the protocol.

**Then**, in both cases:

1. Write `docs/01-vision.md` and list your tasks as checkboxes in `roadmap/plan.md`.
2. Open Claude Code in the folder. It tells you which task is next.
3. Ask: *"Draft the spec for this phase"*. Read it and approve it.
4. Ask: *"Implement T1"*.

## The seven phases

```mermaid
flowchart LR
    V[1 · Vision] --> F[2 · Flows] --> A[3 · Architecture] --> S[4 · Plan and spec]
    S -->|a person approves| Q

    subgraph loop [5 · One task at a time]
        direction LR
        Q[QA writes contracts<br/>and failing tests] -->|RED, sealed| I[Implementer<br/>writes the code]
        I -->|GREEN, seal intact| R[Reviewer<br/>tries to break it]
        R -->|blockers| I
    end

    R -->|approved| C[7 · Record and clear]
    C -->|next task| Q
    G{{6 · Automatic gates}} -.-> loop
```

| Phase | You produce | You move on when |
| --- | --- | --- |
| 1. Vision | `docs/01-vision.md`, under 100 lines | the goals can be measured |
| 2. Visual logic | `docs/02-flows.md`, in Mermaid | every flow shows its failure path |
| 3. Architecture | `docs/03-architecture.md` and layer rules | import-linter enforces the layers |
| 4. Planning | `roadmap/plan.md` and `specs/NNN-feature/` | **a person** approves the spec |
| 5. Implementation | contracts, tests, code | RED first, then GREEN |
| 6. Checkpoints | nothing: hooks run them | the gate is green |
| 7. Clean context | `progress.md`, 5 lines at most | you run `/clear` |

## The four layers

```mermaid
flowchart TB
    L1["<b>1 · Context</b><br/>specs, tasks and progress on disk · /clear between tasks"]
    L2["<b>2 · Roles</b><br/>three subagents, each with its own context and its own limits"]
    L3["<b>3 · Interception</b><br/>hooks before an edit, after it, and when an agent wants to finish"]
    L4["<b>4 · Verification</b><br/>ruff · mypy --strict · import-linter · pytest · coverage · the seal"]
    L1 --> L2 --> L3 --> L4
    L4 -->|"exit code 2: go back and fix it"| L2
```

Layers 1 and 2 lower the chance of a mistake. Layers 3 and 4 stop it when it happens anyway.

| What goes wrong | What stops it |
| --- | --- |
| Code before anyone agreed what to build | QA cannot create a test without an approved spec |
| Tests written to match the code | QA cannot finish unless its tests fail |
| The agent edits the test to make it pass | Tests and contracts are sealed in git's index; any change blocks |
| A type error or a broken import between layers | The edit hook and the gate |
| An untested file hidden by a good average | Coverage is required of each changed file, not of the total |
| "Done!" with failing tests | The agent cannot end its turn without hearing about it |

## What is in the box

```text
.claude/
  agents/        spec-qa-architect · python-implementer · adversarial-reviewer
  hooks/         four small scripts that call the gate
  settings.json  which hook runs when
scripts/
  gate.py            style, types, layers, tests, coverage, RED and the seal
  roadmap_tasks.py   turns the current roadmap phase into tasks.md
specs/
  _template/             spec, tasks and progress to copy
  001-example-feature/   a finished feature, from spec to code
src/shop/, tests/        the code and tests of that feature
templates/               what the installer puts in your project
CLAUDE.md · Makefile · pyproject.toml
```

Start with [`specs/001-example-feature/spec.md`](specs/001-example-feature/spec.md) and follow it into [`tests/features/`](tests/features/volume_discount.feature) and [`src/shop/domain/invoicing.py`](src/shop/domain/invoicing.py).

## Commands

| To | Run | With make |
| --- | --- | --- |
| Know what is next | `uv run python scripts/roadmap_tasks.py next` | `make next` |
| Check one file | `uv run python scripts/gate.py check <file>` | `make check F=<file>` |
| Check everything | `uv run python scripts/gate.py gate` | `make gate` |
| Record existing debt | `uv run python scripts/gate.py baseline --tests` | `make baseline` |
| Test your tests | `uv run mutmut run "package.module.*"` | `make mutation M='package.module.*'` |

## Limits

- **It does not prove the code is right.** It proves the code does what the tests ask. That is why a person approves the spec and mutation testing exists.
- **The approval is a line in a file.** The subagents cannot write it with their edit tools, but there is no signature behind it. Read the diff.
- **The implementer has a shell.** Editing a test through it breaks the seal, but an agent set on cheating could run `git add` and move the seal. Its instructions forbid it, and the reviewer and your diff are the last line.
- **The final gate insists once per turn.** If the agent cannot fix the problem, it warns you instead of looping forever. CI has the last word.
- **It costs more tokens and time** than asking for the code directly. For a typo, skip it.

## Adapting to Other Stacks (TypeScript, Go, Rust & Cursor/Codex)

DAP is a method, not a Python library. The seven phases, the three roles and the RED → seal → GREEN handover stay the same in any language. This repository ships them ready to use for **Python + Claude Code**; elsewhere you swap the tools.

| Check | Python (included) | TypeScript | Go | Rust |
| --- | --- | --- | --- | --- |
| Contracts | Pydantic | Zod | structs + validator | types + serde |
| Style | ruff | ESLint + Prettier | golangci-lint + gofmt | clippy + rustfmt |
| Types | mypy `--strict` | `tsc --noEmit`, `strict` | compiler | compiler |
| Scenarios (BDD) | pytest-bdd | cucumber-js | godog | cucumber-rs |
| Unit tests | pytest | Vitest | `go test` | `cargo test` |
| Property tests | Hypothesis | fast-check | rapid | proptest |
| Layers | import-linter | dependency-cruiser | depguard | one crate per layer |
| Coverage | pytest-cov + diff-cover | Vitest coverage | `go test -cover` | cargo-llvm-cov |
| Mutation | mutmut | Stryker | gremlins | cargo-mutants |

| Piece | Claude Code (included) | Cursor | Codex |
| --- | --- | --- | --- |
| Instructions | `CLAUDE.md` | `AGENTS.md` | `AGENTS.md` |
| Subagents | `.claude/agents/*.md` | `.cursor/agents/*.md` | `.codex/agents/*.toml` |
| Hooks | `.claude/settings.json` | `.cursor/hooks.json` | `.codex/hooks.json` |
| Before an edit | `PreToolUse`, exit code 2 | `preToolUse`, exit code 2 | `PreToolUse`, exit code 2 |
| After an edit | `PostToolUse` | `postToolUse` | `PostToolUse` |
| When a role ends | `SubagentStop`, exit code 2 | `subagentStop`, `followup_message` | `SubagentStop`, exit code 2 |
| When the turn ends | `Stop`, exit code 2 | `stop`, `followup_message` | `Stop`, exit code 2 |

The Cursor and Codex columns come from their documentation (December 2026), not from a port we have run. Each tool also sends its hooks different JSON, so `scripts/gate.py` needs a small adapter. Contributions are welcome.

## License

[MIT](LICENSE). Use it, change it, ship it.
