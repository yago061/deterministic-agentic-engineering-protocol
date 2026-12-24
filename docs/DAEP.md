# The Deterministic Agentic Engineering Protocol: full guide

How the protocol works, why each piece exists and how to put it in any project.

1. [The idea](#the-idea)
2. [The seven phases](#the-seven-phases)
3. [The four layers](#the-four-layers)
4. [One task, start to finish](#one-task-start-to-finish)
5. [Put it in your project](#put-it-in-your-project)
6. [Settings](#settings)
7. [When something blocks](#when-something-blocks)
8. [Limits](#limits)
9. [Other stacks](#other-stacks)

## The idea

A coding agent fails in ways you can predict. It starts before the problem is clear. It fills its context until it forgets the first instruction. It writes tests that confirm whatever the code already does. And it says it has finished when it has not.

Asking it to be careful helps a little and guarantees nothing. DAEP moves each of those rules out of the prompt and into something that runs:

- **An instruction** can be forgotten. *"Do not touch the tests."*
- **A gate** cannot. *The tests are compared with their sealed version, and any difference returns exit code 2.*

"Deterministic" refers to the gates, not to the model. The agent can write something different every time; the same code always gets the same verdict.

## The seven phases

Do them in order. Do not start one until the one before is accepted.

### 1. Vision · `docs/01-vision.md`

The problem, who has it, measurable goals, and what the product is not. **Under 100 lines**, because it is read in every session: every extra line is paid for each time.

*Ready when* someone outside the project can say what would count as success.

### 2. Visual logic · `docs/02-flows.md`

User flows and states as Mermaid diagrams. A diagram makes gaps visible: a state nobody can leave, or a branch with no answer for the failure case. It also takes fewer tokens than the prose it replaces.

*Ready when* every flow shows what happens when it goes wrong.

### 3. Architecture · `docs/03-architecture.md`

Modules, layers and decisions, each with its reason. The layer rules are also written in `pyproject.toml`, where import-linter enforces them:

```toml
[[tool.importlinter.contracts]]
name = "layers"
type = "layers"
layers = ["(shop.infrastructure)", "(shop.application)", "(shop.domain)"]
```

If the domain imports the database, the gate turns red. The document explains the rule; the tool applies it.

*Ready when* each rule that can be checked by a tool is checked by one.

### 4. Planning · `roadmap/plan.md` and `specs/NNN-feature/`

The roadmap holds the tasks as checkboxes, so there is one list and not two:

```markdown
### Phase 2 — Coupons

**Goal:** let a customer apply a coupon to an order.

- [ ] `Coupon` contract with its code, percentage and expiry date.
- [ ] `issue_invoice` accepts a valid coupon and rejects an expired one.

**Done when**
- A coupon that expired yesterday is rejected; one that expires today is not.
```

When a session starts, and after every `/clear`, a hook finds the current phase, creates its `specs/002-coupons/tasks.md` if there is none, and tells the agent what is next. It never overwrites a `tasks.md` you have edited, and it does not start work on its own.

Each feature has three files:

| File | Contains |
| --- | --- |
| `spec.md` | problem, behaviour, what is out, acceptance criteria, contracts, edge cases |
| `tasks.md` | tasks that fit in one session, under 40% of the context window |
| `progress.md` | five lines at most: done, decided, next |

**A person approves the spec** by leaving the line `**Status:** approved (date)`. Until then, the QA agent cannot create a single test.

*Ready when* every acceptance criterion could be turned into a test without asking anything.

### 5. Implementation · one task per loop

1. **Contracts.** Inputs, outputs and errors as Pydantic models in `schemas.py`.
2. **BDD.** One Gherkin scenario per acceptance criterion, in `tests/features/`.
3. **TDD.** Unit and property tests for the edges, in `tests/unit/`.
4. **RED.** They run and fail, because the logic does not exist.
5. **GREEN.** The least code that makes them pass.

RED matters because a test that has never failed proves nothing: it may be checking the wrong thing.

### 6. Checkpoints · automatic

| Moment | Runs | If it fails |
| --- | --- | --- |
| After every edit | ruff, mypy and that file's tests | the error goes straight back to the agent |
| When a subagent ends | RED for QA; seal and gate for the implementer | it cannot hand over yet |
| When the turn ends | the whole gate on what changed | it is sent back once, then you are warned |
| On every pull request | gate and full suite in your CI | the check goes red |

**Mutation testing** is run by hand on the modules that matter. It breaks your code on purpose and checks that some test notices. While we built the example in this repository, every test was green and coverage was met, and two mutants survived: nobody had tested an order of *exactly* €100. Coverage says a line ran. Mutation says somebody would notice if it were wrong.

### 7. Clean context

When a task is finished: tick it in `tasks.md`, update `progress.md`, commit, and run `/clear`. The next session reads `CLAUDE.md`, `progress.md` and the files it needs, and nothing else.

This works because everything that matters is on disk. If clearing the conversation loses something important, it was in the wrong place.

## The four layers

The phases say *what* happens. The layers are *how* it is made to happen.

### Layer 1 · Context

Keeps the agent's working memory small and relevant.

- `CLAUDE.md`: the rules and where things are. Short.
- `specs/NNN-feature/`: the current feature.
- `/clear` between tasks.
- The subagents get a path and a task id, not a retelling. They read the files themselves.

### Layer 2 · Roles

Three subagents, each with its own context window, so the one who writes the code is not the one who decides what "correct" means.

| Agent | Does | May not |
| --- | --- | --- |
| `spec-qa-architect` | contracts and failing tests | work without an approved spec, or finish with passing tests |
| `python-implementer` | code until the tests pass | change tests, contracts or the spec |
| `adversarial-reviewer` | looks for reasons to reject | edit files |

The main agent orchestrates: it delegates, passes blockers back and closes the task. After three rounds without approval it stops and asks you.

### Layer 3 · Interception

Hooks that Claude Code runs whether the model remembers them or not. They are in `.claude/settings.json`.

| Event | Script | Purpose |
| --- | --- | --- |
| `SessionStart` | `session-tasks.sh` | say which task is next |
| `PreToolUse` | `agent-gate.sh hook-agent-edit` | refuse an edit that is not that role's |
| `PostToolUse` | `post-edit-check.sh` | check the file just edited |
| `SubagentStop` | `agent-gate.sh hook-agent-stop` | check the handover |
| `Stop` | `stop-quality-gate.sh` | check the turn |

A hook that ends with **exit code 2** blocks, and what it wrote to stderr goes to the agent as feedback. That is the whole mechanism. The agent is not told "something failed" but which file, which line and why.

The `.sh` files are a few lines long. The logic is in Python so that it can be tested.

### Layer 4 · Verification

`scripts/gate.py` gives the verdict.

| Check | Tool | Looks at |
| --- | --- | --- |
| Style | ruff | changed files |
| Types | mypy `--strict` | all the source; only new errors block |
| Layers | import-linter | all the source |
| Behaviour | pytest | tests related to what changed; CI runs them all |
| Coverage | diff-cover | the changed lines of **each** file, 90% |
| Tests are honest | the seal | tests, contracts and the settings that run them |

**Coverage per file.** An average lies: a new module with no tests at all can hide inside a 94% total.

**The seal.** When QA finishes and its tests fail as they should, the hook records a hash of every protected file in the git folder. That is the agreed version until the next commit. It compares what is on disk, so `git add`, `.gitignore` or `assume-unchanged` do not hide a change.

Protected: everything under `tests/`, `schemas.py`, test files anywhere, `conftest.py`, the pytest, ruff, mypy, coverage and import-linter settings (`pyproject.toml` except `project.dependencies`), `scripts/gate.py`, `gate/` and the protocol's files in `.claude/`. No subagent may edit the configuration.

**What needs a person.** New tests are sealed on their own. Changing or deleting something that existed, changing any setting, or adding a test that uses `global`, `setattr`, or changes `os.environ` or `sys.modules`, needs a person and a reason.

**After a review.** The reviewer may ask QA for a missing test. By then the code exists, so a good test can pass at once. The hook accepts that only while the same task is open and already had its RED. The next task needs a RED of its own.

**To accept a change**, run `uv run python scripts/gate.py seal "why"`. The reason and the files are written to `specs/test-changes.md`, so they show up in your diff. When the main agent runs it, Claude Code asks you first; a subagent is refused.

## One task, start to finish

```mermaid
sequenceDiagram
    actor P as Person
    participant O as Main agent
    participant Q as spec-qa-architect
    participant I as python-implementer
    participant R as adversarial-reviewer
    participant G as Gate

    P->>O: Implement T1
    O->>Q: spec path and task id
    Q->>G: wants to finish
    G-->>Q: blocked, your tests already pass
    Q->>G: wants to finish, tests now fail
    G->>G: seal tests and contracts
    O->>I: spec path and task id
    I->>G: wants to finish
    G-->>I: blocked, a sealed test was changed
    I->>G: seal intact, gate green
    O->>R: review
    R-->>O: approved, or numbered blockers
    O->>P: task ticked, progress updated
    P->>P: commit and /clear
```

Both blocks in the diagram are real: we provoked them in Claude Code sessions to check that the hooks fire.

## Put it in your project

### An existing Python project

It has to be a git repository with a `pyproject.toml`.

```bash
uv run https://raw.githubusercontent.com/yago061/deterministic-agentic-engineering-protocol/main/install.py
```

**To update**, run the same command: it replaces the gate, the hooks and the guide, and keeps your files. See the [changelog](https://github.com/yago061/deterministic-agentic-engineering-protocol/blob/main/CHANGELOG.md).

What the installer does:

1. Copies the agents, hooks, scripts, spec template and document skeletons that you do not have.
2. Adds the protocol to your `CLAUDE.md` and its hooks to your `.claude/settings.json`, next to yours.
3. Adds to `pyproject.toml` the tool settings that are missing. It detects your package and whether you use `src/`.
4. Installs the development tools with `uv add --dev` and records today's type errors as known. Skip this step with `--no-deps`.
5. Lists what it did not touch because you already had it.

If some of your tests already fail, record them too:

```bash
uv run python scripts/gate.py baseline --tests
```

The debt is stored in `gate/`. Known problems do not block; new ones do. When you fix some, run the command again and the list shrinks. Never run it to get a new error through: that is the one way to cheat the gate, and the diff of `gate/` shows it.

The installer does not touch your CI. Add these two steps to it, so that the last word does not depend on anyone's machine:

```yaml
- run: uv run python scripts/gate.py gate   # needs the full history: fetch-depth: 0
- run: uv run pytest
```

Commit, and open Claude Code. You do not need to write specs for what already exists: start with the next change.

### A new project

Use the [template](https://github.com/yago061/deterministic-agentic-engineering-protocol), clone your copy, and run:

```bash
uv run install.py --start my_package
uv sync
```

### By hand, or in another language

The order that gives value soonest:

1. **One command that checks everything** and returns an exit code. Without it there is nothing to automate.
2. **The two basic hooks**: after an edit and at the end of the turn.
3. **The spec template** and the rule that a person approves it.
4. **The three roles**, with the RED check and the seal.
5. **The roadmap hook.**

Each step works without the ones after it.

## Settings

In `pyproject.toml`:

```toml
[tool.daep]
source_roots = ["src"]  # folders that contain your packages; "." if there is no src/
coverage_min = 90       # percent, for each changed file
```

- **Contracts** are the files called `schemas.py`, and anything under `tests/` counts as a test.
- **Models.** Each agent has a `model:` line. We use the strongest for QA and review, where a mistake costs most, and a faster one to implement, where the tests correct it.
- **Roadmap.** Headings can be `Phase`, `Day`, `Week`, `Milestone` or `Sprint`, with a number. Spanish works too.

## When something blocks

| Message | Do this |
| --- | --- |
| the tests already pass | The test checks something that exists. Test what is missing. |
| the tests do not even run | It is an import or syntax error, not a RED. Leave the signatures with `raise NotImplementedError`. |
| sealed tests, contracts or configuration were changed | `git restore <file>`. If the test really is wrong, that goes back to QA. To accept the change, `gate.py seal "why"`. |
| tests or contracts are not sealed | QA ended without a valid RED. Ask for QA again. |
| changed files without any test | Write the test. The gate looks for tests that import the module or are named after it. |
| the turn ended between RED and GREEN | Expected: the tests fail on purpose. Continue with the implementer. |
| hooks do nothing | Accept the workspace trust prompt in Claude Code and look at `/hooks`. On Windows, check that Git Bash is installed. |

## Limits

- **Green does not mean correct.** It means the code does what the tests ask. A wrong spec gives you wrong code, well tested.
- **The approval is text.** The subagents cannot edit `spec.md` with their edit tools, but nothing signs that line. Review it in the diff.
- **The limits of the seal** are in the table below.
- **The final gate insists once.** Then it warns you, so that a problem the agent cannot solve does not become an endless loop.
- **Related tests are the direct ones**: those that import the module or carry its name. CI runs the full suite.
- **It costs more.** Three agents and several test runs per task. Use it for changes of behaviour, not for typos.

### What can still get past

| Way around | What covers it | Still open |
| --- | --- | --- |
| A new test leaves state behind for the others | It needs a person if it uses `global` or `setattr`, or changes `os.environ` or `sys.modules`. `pytest-randomly` runs tests in a random order, which tends to expose the rest | Anything indirect or dynamic. The `adversarial-reviewer` reads the body of new tests |
| A fake module in `step_defs/` that also defines one real step | The reviewer | Sealed on its own |
| A commit ends the seal | A subagent may not commit or move `HEAD`; the main agent's commit asks you when something needs accepting; CI checks the history | A commit inside a script, until CI sees it |
| A script that calls `gate.py seal` out of sight | The hook only reads the command line | Not blocked |
| Source code that behaves differently under pytest | The reviewer and the diff | Not detected |
| A dependency that ships a pytest plugin | Your review of `project.dependencies` | Not protected |
| One command that edits a test and then commits | CI history | Nothing is asked locally: the check runs before the edit |
| A weakened test staged, then restored on disk | CI history | The commit hook reads the disk, not the index |
| `git symbolic-ref` or `git stash branch` | CI history | Not held |
| A change to `gate.py` or the workflow in the same pull request | Your review | CI runs the branch's own copy |
| A run that times out leaves pytest behind | Nothing | Only the gate process is stopped |
| The seal only exists on your machine | `gate.py history` in CI | An agent can write a plausible reason; nothing signs it |
| A hook crashes or times out | It blocks and says why. `PreToolUse` hooks also set `onFailure: "block"` (Claude Code 2.1.295+) | A missing `uv` or script on the other hooks |
| A hook insists once, then lets go | It warns you, and the gate runs again at the end of the turn | By design |
| `bypassPermissions` or an `allow` rule | Not tried yet in a real session | The question may not appear |

### Checking the history in CI

The seal ends at a commit. This step fails when a test or setting that already existed changed and `specs/test-changes.md` gained no entry for it. It needs `fetch-depth: 0` in the checkout, and runs on pushes and pull requests:

```yaml
      - name: history
        run: uv run --no-sync python scripts/gate.py history ${{ github.event.pull_request.base.sha || github.event.before }}
```

### Updating from 1.0 or 1.1

Run the installer again, the same command as the first time. It replaces the gate, the hooks and this guide, updates its own entries in `.claude/settings.json`, and keeps your other files and hooks. Review with `git diff` and commit. If the CI step is new to you, copy it from above: the installer does not add it.

## Other stacks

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
