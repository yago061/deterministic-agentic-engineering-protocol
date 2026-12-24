# An approval you can trust (DAEP 1.2)

**Status:** approved (2026-12-24)

## Problem

Since 1.1, changing an existing test or setting needs a person. Three things still let that guarantee disappear without anyone deciding it:

1. **A commit ends the seal.** The seal is compared with the last commit, so an agent that edits a test and runs `git commit` leaves nothing to detect.
2. **The seal is local.** CI runs the tests but never asks whether an existing test changed, or why.
3. **A hook that fails lets the action through.** Claude Code treats a crash (any exit code but 0 or 2) or a timeout as a non-blocking error. A crash in `gate.py` or a slow test run is then the same as a pass.

A fourth is unverified: the approval dialog has tests but nobody has watched it in a real session.

## Terms

- **Protected file:** what the seal covers in 1.1 (tests, contracts, settings, gate, hooks).
- **Needs a person:** the rule `_needs_person` applies in 1.1. 1.2 adds no second definition.
- **Gate hooks:** `hook-agent-edit`, `hook-shell`, `hook-edit`, `hook-agent-stop`, `hook-stop`. The session hook that prints the next task is not one.

## What it does

### 1. Commits made by agents are held

`hook-shell` recognises commands that move `HEAD` and therefore end the seal.

| Who | Seal | Command | Result |
| --- | --- | --- | --- |
| Subagent | any | creates a commit or moves `HEAD` | denied |
| Main agent | intact, or there is no seal and nothing needs a person | `git commit` | no output, no question |
| Main agent | something needs a person | `git commit` | asked; the reason lists the files |
| Main agent | record unreadable | `git commit` | asked; the reason says so |
| Person, with `!` or in their own terminal | any | any | not intercepted |

- Commands covered: `git commit`, `git commit-tree`, `git merge`, `git rebase`, `git cherry-pick`, `git revert`, `git pull`, `git reset`, `git checkout <ref>`, `git switch`, `git update-ref` (see question 1).
- Recognised with global options (`git -C x commit`, `git -c a=b commit`), a path to the executable, `git.exe`, and inside `a && b`, `a; b` and `a | b`.
- Not matched: `git log --grep commit`, `git show HEAD`, `echo "git commit"`, `git commit-graph`.
- An alias defined in git config is resolved once with `git config --get alias.<name>`.

### 2. CI checks the history

New command `gate.py history <base>`: compares `<base>` with `HEAD`, using only committed content.

- Fails when a protected file that needs a person has no **new** line naming it in `specs/test-changes.md`, under a new `## <date>` heading with a non-empty reason.
- "New" means added between `<base>` and `HEAD`. An older entry for the same file does not count.
- Also fails when lines of `specs/test-changes.md` that existed in `<base>` were removed or edited.
- Looks at the net difference: a test changed and then restored within the range passes (see question 2).
- Prints each file, and the command that would have recorded it.
- The workflow runs it on every push and pull request, before the tests. Base: the pull request's base, or the commit the branch pointed to before the push.
- `install.py` does not write CI files. The documents show the step to copy (see question 3).

### 3. Gate hooks fail closed

| Failure | `PreToolUse` hooks | `PostToolUse`, `Stop`, `SubagentStop` |
| --- | --- | --- |
| Unexpected exception | exit 2, with the exception type and message | the same |
| Takes too long | `"onFailure": "block"` in `settings.json` | `gate.py` stops itself first and exits 2 |
| Script missing or cannot start | `"onFailure": "block"` | cannot be fixed by the hook; documented |

- Deadline: each command gets a total budget, 90% of the `timeout` in `settings.json`. Every subprocess receives what is left of it.
- On running out, the message names the step that was running.
- `onFailure` needs Claude Code 2.1.295 or later. Older versions ignore it; the documents say so (see question 4).
- A `Stop` or `SubagentStop` hook still blocks once per turn and then warns, so it cannot loop.
- The installer must **update** our existing entries in `settings.json`. Today `_merge_settings` compares whole entries, so changing one would add a duplicate. Entries are matched by their `gate.py` command; other people's entries are never touched.

### 4. The dialog is verified

With a person watching, for each of `default`, `acceptEdits`, `plan`, `auto`, `bypassPermissions`, and `default` with an `allow` rule matching the command: does the question appear, does it show the reason and files, and does refusing leave the record unchanged. The results become a table in `docs/DAEP.md`, with the Claude Code version.

### 5. Updating from 1.0 and 1.1

A section in the documents: the command, what is replaced, what is kept, and that the first seal afterwards asks the person once.

## What it does not do

- Stop a commit made inside a script, a Makefile target or a Python call. CI catches it.
- Prove who wrote an entry in `specs/test-changes.md`: an agent can write a plausible one. Signed approvals are 2.0.
- Protect a repository that does not add the CI step, or allows pushes that skip it.
- Protect against `git push --force` rewriting the base.
- Add anything to the seal's list of protected files.

## Acceptance criteria

Commits:

- **AC1** · Given a subagent, when it runs any covered command from Bash or PowerShell, then it is denied and told why.
- **AC2** · Given an intact seal, when the main agent runs `git commit`, then there is no output and no question.
- **AC3** · Given a change that needs a person, when the main agent runs `git commit`, then the answer is `ask` and names the file.
- **AC4** · Given a command that only mentions a commit, when anyone runs it, then there is no output.

History:

- **AC5** · Given a range where an existing test changed with no entry, when `history` runs, then it exits 1 and names the file.
- **AC6** · Given the same range with a new entry naming the file and a reason, then it exits 0.
- **AC7** · Given a range that only adds tests, then it exits 0 with no entry.
- **AC8** · Given an old entry for the file and a new change, then it exits 1.
- **AC9** · Given a range that edits or removes earlier entries, then it exits 1.

Failing closed:

- **AC10** · Given any gate hook that raises an unexpected error, then it exits 2 and says which.
- **AC11** · Given a step that outlasts the budget, then the hook exits 2 before Claude Code's timeout and names the step.
- **AC12** · Given an installation of 1.1, when the installer runs, then each of our hooks appears once, with its new settings, and the person's own hooks are unchanged.

Dialog:

- **AC13** · Given a session in each mode listed, when the main agent runs `gate.py seal "<reason>"`, then the observed behaviour is written in the table. Manual.

## Contracts

`gate.py history <base>`

| Exit | Meaning | Output |
| --- | --- | --- |
| 0 | nothing unrecorded | `HISTORY: clean` |
| 1 | unrecorded changes, edited entries, or the base cannot be resolved | one line per file or problem, on stderr |
| 2 | wrong usage | the help |

`hook-shell`, on stdin `{"tool_name", "tool_input": {"command"}, "agent_id"?}`:

| Case | Exit | Stdout |
| --- | --- | --- |
| nothing to say | 0 | empty |
| ask | 0 | `hookSpecificOutput` with `permissionDecision: "ask"` and the reason |
| deny | 2 | empty; the reason is on stderr |

## Edge cases and failures

- Base of all zeros (first push of a branch), or a base missing from a shallow clone: use the merge base with the main branch; if there is none, exit 1 and ask for `fetch-depth: 0`.
- A renamed test is a deletion plus an addition, so the old path needs an entry.
- A deleted protected file needs an entry.
- A repository with no `specs/test-changes.md` in `<base>` or `HEAD` passes only if nothing needs a person.
- `pyproject.toml` changes that only touch `project.dependencies` need no entry.
- LF and CRLF are the same content, in both `history` and the seal.
- The range that introduces DAEP into a project (no `scripts/gate.py` in `<base>`) passes.
- A commit in a repository without any commit: nothing to protect, no question.
- A command too long or with unbalanced quotes: treat a match on the plain text as a commit.
- An exception inside the handling of an exception still exits 2.

## Decided

The user accepted these on 2026-12-24:

1. Subagents are denied every command that moves `HEAD`; the main agent is asked only on `git commit`.
2. `history` checks the net difference of the range.
3. The installer does not add CI files.
4. Older Claude Code: one warning at session start.
5. A main-agent commit with something to accept is asked, not denied.
6. Configuration changed by a person also needs a written reason.
7. Hook timeouts are read from `settings.json`.
8. macOS is not required to close 1.2.

## Open questions

- Do the hooks and the dialog behave the same on macOS? To be tried on the user's MacBook. It does not block 1.2.
