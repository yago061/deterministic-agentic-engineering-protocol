# Deterministic Agentic Engineering Protocol (DAEP)

**An end-to-end engineering methodology for building software with AI agents. It makes architectural drift, context rot and silent technical debt harder to introduce and easier to catch.**

[Español](README.es.md) · [Full guide](docs/DAEP.md) · [Read it in 5 minutes](docs/daep-in-5-minutes.md) ([PDF](docs/daep-in-5-minutes.pdf))

---

AI coding workflows tend to break down as a codebase grows. Agents lose context, invent abstractions, couple layers that should not touch, and write superficial tests just to make them pass.

**DAEP replaces ad-hoc prompting with a defined engineering process and deterministic checks.** It combines a **7-phase macro lifecycle**, from product vision and formal architecture to isolated context resets, with **4 technical enforcement layers**: context on disk, role-isolated subagents, lifecycle hooks and automated quality gates.

The LLM remains probabilistic. The checks around it are deterministic: the same code gets the same verdict. **A task is done when a person has approved the spec, the tests have failed first, and types, architecture boundaries, tests and coverage pass the gate, not when the agent says so.** What this does not cover is in [Limits](#limits).

> **New in 1.2:** a subagent cannot commit, CI fails when an existing test changes without a written reason, and a hook that crashes or times out blocks. [Changelog](CHANGELOG.md)

### What this repository gives you

A complete reference implementation for **Python and Claude Code**, with a [map of equivalents](#adapting-to-other-stacks-typescript-go-rust--cursorcodex) for TypeScript, Go, Rust, Cursor and Codex:

- **One-command installer** ([`install.py`](install.py)). Adds the whole protocol to an existing Python project without overwriting a file. The type errors you already have are recorded as known debt, so you can adopt it in a legacy codebase.
- **Role-isolated subagents.** QA and contracts, implementation, and adversarial review, each in its own context window. No agent grades its own homework.
- **A sealed handover: RED → seal → GREEN.** QA cannot finish until its tests fail. They are then sealed in git's index, and the implementer cannot finish if one of them has changed.
- **Lifecycle hooks and one gate.** They block on style (`ruff`), strict typing (`mypy --strict`), layer boundaries (`import-linter`), failing tests, and coverage below 90% in any changed file.
- **Tests that are meant to find bugs.** The QA role works with BDD scenarios (`pytest-bdd`), TDD and property-based tests (`Hypothesis`). `mutmut` checks on demand that those tests notice broken code.
- **A roadmap that feeds the agent.** Each session starts with the current phase already turned into `tasks.md` and the next task on screen.
- **Two finished features to read**, from spec to code: [`001-example-feature`](specs/001-example-feature/spec.md) and [`002-coupons`](specs/002-coupons/spec.md), which the three subagents built from its spec.

### Tested against adversarial fault injection

- **What we broke.** In one copy of the coupons example we deleted the tests of an acceptance criterion. In another we planted a logic bug, expired coupons accepted on large orders, and removed the test that would catch it. The gate was green in both.
- **What happened.** The reviewer rejected both and named the exact gap, with a case that failed. QA wrote the missing tests, the hook sealed them again, the implementer fixed the bug, and the second review approved.
- **Who helped.** Nobody, from the first review to the close.
- **What it proves.** That the loop works on two faults in one small feature, not a detection rate. The finished example is in [`specs/002-coupons`](specs/002-coupons/spec.md).

## Quick start

You need [uv](https://docs.astral.sh/uv/), git and [Claude Code](https://code.claude.com/docs). On Windows, also Git Bash, which comes with Git.

**In a project you already have** (a git repository with a `pyproject.toml`):

```bash
uv run https://raw.githubusercontent.com/yago061/deterministic-agentic-engineering-protocol/main/install.py
```

**To update**, run the same command: it replaces the gate, the hooks and the guide, and keeps your files. See the [changelog](https://github.com/yago061/deterministic-agentic-engineering-protocol/blob/main/CHANGELOG.md).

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

## Day to day

You talk to Claude Code as usual. The protocol decides who does what, and what has to be true before it goes on.

**A new feature, from start to finish**

| You | What happens |
| --- | --- |
| *"What's next?"* | Claude answers from the roadmap: the phase, the next task and whether its spec is approved |
| *"Draft the spec for coupons"* | It writes `specs/002-coupons/spec.md` and stops |
| You read it. *"A coupon is still valid on the day it expires. Change that and it's approved"* | It corrects the spec and writes `**Status:** approved (date)` |
| *"Implement T1"* | QA writes failing tests, the implementer makes them pass, the reviewer tries to reject the result |
| You read the diff, commit and run `/clear` | The next task starts with a clean context |

Your time goes into two moments: **reading the spec** and **reading the diff**.

**What you see when you ask what is next**

```text
Current roadmap phase: Phase 2 — Coupons.
- Tasks: specs/002-coupons/tasks.md (2 open).
- Next: T1 · `Coupon` contract with its code, percentage and expiry date.
- specs/002-coupons/spec.md: missing. Draft it from specs/_template/ and ask for approval before any code.
```

**Other days**

| Situation | What to do |
| --- | --- |
| **A bug**: "a 100% coupon fails" | *"Add the case to the coupons spec and a task to fix it."* Approve it, then *"Implement T2"*. QA reproduces the bug with a failing test before anyone touches the code |
| **You changed your mind** about a rule | Change the spec first and approve it again. Code and tests follow the spec, not the chat |
| **A typo, a comment, a document** | Just ask for it. No spec, no subagents; the gate still checks any Python file you change |
| **The task is too big** | *"Split T3 into tasks that fit in one session"* |
| **The reviewer rejects the work** | Nothing to do: the blockers go back to the implementer or to QA. After three rounds it stops and asks you |
| **The agent says a test is wrong** | Decide who is right by reading the spec. If the test is wrong, *"Send it back to QA"* |
| **You edited a sealed test or a test setting** | `uv run python scripts/gate.py seal "why"` |
| **You want to check by hand** | `uv run python scripts/gate.py gate` |

## The 7-phase lifecycle

Phases 1 to 4 decide what to build and within which limits. Phases 5 to 7 repeat for every task.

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

| Phase | You produce | You move on when | Who holds the line |
| --- | --- | --- | --- |
| 1. Vision | `docs/01-vision.md`, under 100 lines | the goals can be measured | you |
| 2. Visual logic | `docs/02-flows.md`, in Mermaid | every flow shows its failure path | you |
| 3. Architecture | `docs/03-architecture.md` and layer rules | the layers are written as import rules | import-linter, from then on |
| 4. Planning | `roadmap/plan.md` and `specs/NNN-feature/` | **a person** approves the spec | a hook: no approved spec, no tests |
| 5. Implementation | contracts, tests, code | RED first, then GREEN | hooks: RED, seal and gate |
| 6. Checkpoints | nothing: hooks run them | the gate is green | `gate.py`, and CI at the end |
| 7. Clean context | `progress.md`, 5 lines at most | you run `/clear` | you |

## The 4 enforcement layers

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
| The agent edits the test, a fixture or the pytest settings to make it pass | They are sealed; changing them needs a person and a written reason |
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
  002-coupons/           a second one, built by the three subagents
src/shop/, tests/        the code and tests of both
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
- **The seal has limits.** A new test that uses `global` or `setattr`, or changes `os.environ` or `sys.modules`, needs your approval, and `pytest-randomly` shuffles the order to expose leftover state. What a new test does in subtler ways is for the `adversarial-reviewer` to read. A commit inside a script is only caught by `gate.py history` in CI. [Full table](docs/DAEP.md#what-can-still-get-past).
- **A hook insists once, then warns you**, so a problem the agent cannot solve does not become an endless loop. A broken seal shows up again in the reviewer's gate and at the end of the turn. CI has the last word on everything but the seal, which only exists on your machine.
- **It costs more tokens and time** than asking for the code directly. For a typo, skip it.

## Adapting to Other Stacks (TypeScript, Go, Rust & Cursor/Codex)

DAEP is a methodology, not a Python library. The seven phases, the three roles and the RED → seal → GREEN handover stay the same in any language. This repository ships them ready to use for **Python + Claude Code**; elsewhere you swap the tools.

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
