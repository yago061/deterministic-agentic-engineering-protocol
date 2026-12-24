# Tasks · DAEP 1.2

Tests live in `tests/protocol/`. `scripts/gate.py` is protected: subagents cannot edit it, so the main agent writes it and a person seals.

The spec has open questions. Answer them before approving.

- [x] **T1** · Agent commits are held · covers AC1 to AC4
- [x] **T2** · `gate.py history` and its CI step · covers AC5 to AC9
- [x] **T3** · Gate hooks fail closed, and the installer updates its own entries · covers AC10 to AC12
  - `onFailure: "block"` covers `PreToolUse` only (Claude Code 2.1.295+). `Stop` and `SubagentStop` need the deadline inside `gate.py`.
- [ ] **T4** · Try the dialog with the user, update the documents, changelog and version · covers AC13

**Done when**

- An agent that edits a test and commits is stopped locally or in CI.
