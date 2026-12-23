# Your coding agent says it's done. Is it?

### The Deterministic Agentic Engineering Protocol, in 5 minutes

You ask an agent for a feature. It writes the code. It writes the tests. Everything is green.

Then you look closer. The tests check whatever the code happened to do. One of them was "adjusted" so it would pass. And the case your customer cares about is not there.

The agent did not lie to you. **Nobody was checking.**

---

## The idea in one line

> Don't ask the agent to follow the rules. Make it impossible to finish without following them.

An instruction in a prompt can be forgotten. A script that returns an error cannot.

The model will never be deterministic. **The gates around it can be.**

---

## 7 phases

**1 · Vision.** The problem and the goals, in under 100 lines.

**2 · Flows.** Diagrams, not essays. Gaps show up at once.

**3 · Architecture.** Layers, with a tool that enforces them.

**4 · Spec.** What it does, what it doesn't, how we'll know. *A person approves it.*

**5 · Build.** One task at a time. First the tests, failing. Then the code.

**6 · Gates.** Style, types, layers, tests and coverage. Automatic.

**7 · Clear.** Write down what matters in 5 lines. Wipe the context. Next task.

---

## 4 layers that make it happen

**Context.** What matters lives in files, not in the chat. Every task starts clean.

**Roles.** Three agents. One writes the tests, one writes the code, one tries to reject it. Nobody marks their own homework.

**Interception.** Hooks run before an edit, after it, and when the agent wants to finish.

**Verification.** One command gives the verdict. If it fails, the agent gets the error and goes back to work.

The first two make mistakes less likely. The last two stop the ones that happen anyway.

---

## The trick: a seal

This is the part that changes most.

1. The QA agent writes the tests. **It can't finish until they fail.** A test that has never failed proves nothing.
2. The tests are sealed in git.
3. The implementer writes code until they pass.
4. **If it touched a single test, it can't finish.** However it did it.

Changing the exam is no longer a way to pass it.

---

## Two things we learned building it

**An average hides things.** 94% coverage looked great. Inside was a module with no tests at all. Now every changed file has to reach 90% by itself.

**Green is not enough.** An example gave 10% off from €100. All tests green, coverage met. Then we broke the code on purpose, and two of the changes went unnoticed: nobody had tested an order of *exactly* €100.

---

## What it doesn't do

It doesn't make the model smarter. It doesn't fix a bad spec: you'll get the wrong thing, very well tested. And it costs more time and tokens than just asking for the code.

For a typo, skip it. For code you'll have to maintain, it pays.

---

## Try it

In a Python project with Claude Code:

```bash
uv run https://raw.githubusercontent.com/yago061/deterministic-agentic-engineering-protocol/main/install.py
```

It never overwrites your files, and the type errors you already have don't block you.

Another language? Cursor or Codex? The method is the same and the guide has the table of equivalents.

**github.com/yago061/deterministic-agentic-engineering-protocol**

Free and open source, MIT license.
