# Roadmap

Where DAEP goes after 1.1. It is a plan, not a promise, and the order can change with what people break. Today's gaps are listed in [What can still get past](docs/DAEP.md#what-can-still-get-past).

Each version has to make something harder to fool or cheaper to run, and prove it with a test or a number.

## 1.2 · An approval you can trust

| Change | Why |
| --- | --- |
| Try the approval dialog in every permission mode, `bypassPermissions` and `allow` rules included | It has tests, but it has not been watched in a real session |
| Ask before an agent runs `git commit`, and refuse it to subagents | A commit ends the seal |
| CI fails when an existing test changed with no new entry in `specs/test-changes.md` | The seal only exists on your machine |
| A hook that times out or crashes blocks | A check that fails open is not a check |
| Document how to update from 1.0 | People should not have to guess |

**Done when:** an agent that edits a test and commits is stopped locally or in CI.

## 1.3 · Faster

| Change | Why |
| --- | --- |
| Run the protocol's tests in parallel (`pytest-xdist`) | The seal tests take minutes on a 4-core laptop |
| Ask git for the file list instead of walking the whole tree | A large synthetic project took 11 to 17 s per comparison |
| Keep hashes in the seal record, not the full text of every file | The record grows with the project |
| Skip the end-of-turn gate when nothing changed since it was last green | The same work is done again |
| Split `gate.py` into gate, seal and rules | It is one long file, and hard to review |

**Done when:** timings before and after are published, and no check was removed to get them.

## 1.4 · Tests that are harder to fake

| Change | Why |
| --- | --- |
| Run each new test alone and in several random orders | One random run does not always show leftover state |
| Disable pytest plugin autoload and list the plugins allowed | A dependency can change how tests run |
| Flag source code that looks for pytest (`PYTEST_CURRENT_TEST`, `sys.modules`) | Code can behave well only while tested |
| Every acceptance criterion maps to at least one test | A criterion with no test passes silently |
| Mutation testing on the changed functions, inside the gate | Coverage says a line ran, not that a test would notice |
| Tighten what counts as a step file | A fake module with one real step gets in |

**Done when:** each way around above has a test that reproduces it and then fails to get through.

## 2.0 · Guarantees that do not depend on the agent behaving

| Change | Why |
| --- | --- |
| The implementer works where tests and settings are read-only | Preventing beats detecting |
| QA's tests are committed on their own, and CI runs *those* against the final code | Commits and scripts stop mattering |
| Signed approvals for specs and test changes | Today an approval is a line of text |
| A public fault-injection benchmark: planted bugs, detection rate, tokens and time | "It works" should be a number |
| A second stack (TypeScript) and a second harness | Shows the method is not tied to one tool |

## Angles nobody has attacked yet

- Prompt injection through the spec, the roadmap or test data.
- A wrong spec: everything passes and the product is still wrong.
- The reviewer agent sharing the blind spots of the agents it reviews.
- Monorepos, several packages and several people working at once.
- Behaviour tests cannot see: security, performance, migrations, data loss.

Found another one? Open an issue with the smallest way to reproduce it.
