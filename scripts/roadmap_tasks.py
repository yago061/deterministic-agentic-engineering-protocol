"""Tasks come out of the roadmap.

    python scripts/roadmap_tasks.py next          # what comes next
    python scripts/roadmap_tasks.py sync [N]      # create specs/NNN-title/tasks.md if missing
    python scripts/roadmap_tasks.py hook-session  # SessionStart: the same, as context

Every `### Phase N - Title` in roadmap/*.md (also day, week, milestone or sprint) with
checkboxes (`[ ]` open, `[~]` started, `[x]` done) produces its `tasks.md` exactly once. From
then on the file belongs to whoever does the work and is never overwritten.
"""

import json
import re
import shutil
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_PROGRESS_CHARS = 1500
BLOCKS_ON_FAILURE = (2, 1, 295)  # the first Claude Code with `onFailure: "block"`

UNITS = "phase|day|week|milestone|sprint|fase|día|dia|semana|hito"
_PHASE = re.compile(rf"^###\s+(.*?\b(?:{UNITS})\s+(\d+)\b.*)$", re.IGNORECASE)
_TASK = re.compile(r"^\s*- \[([ xX~])\]\s+(.*)$")
_GOAL = re.compile(r"^\*\*(?:Goal|Objetivo):\*\*\s*(.*)$")
_CLOSING = re.compile(r"^\*\*(?:Done when|Cierre)")
_OPEN = re.compile(r"^- \[ \] (.*)$", re.MULTILINE)
_APPROVED = re.compile(r"^\*\*(?:Status:\*\*\s*approved|Estado:\*\*\s*aprobado)\b", re.MULTILINE)


@dataclass(frozen=True)
class Task:
    state: str  # " " open, "~" started, "x" done
    text: str


@dataclass(frozen=True)
class Phase:
    number: int
    title: str
    goal: str
    closing: tuple[str, ...]
    tasks: tuple[Task, ...]

    @property
    def pending(self) -> list[Task]:
        return [task for task in self.tasks if task.state != "x"]

    @property
    def started(self) -> bool:
        return any(task.state != " " for task in self.tasks)


def _parse_phase(number: int, title: str, body: list[str]) -> Phase:
    tasks: list[Task] = []
    closing: list[str] = []
    goal = ""
    in_closing = False
    for line in body:
        if line.startswith("**"):
            in_closing = _CLOSING.match(line) is not None
            if match := _GOAL.match(line):
                goal = match.group(1).strip()
        elif match := _TASK.match(line):
            tasks.append(Task(match.group(1).lower(), match.group(2).strip()))
        elif in_closing and line.startswith("- "):
            closing.append(line[2:].strip())
    return Phase(number, title, goal, tuple(closing), tuple(tasks))


def parse_phases(plan: str) -> list[Phase]:
    phases: list[Phase] = []
    heading: tuple[int, str] | None = None
    body: list[str] = []
    for line in [*plan.splitlines(), "# end"]:
        if re.match(r"^#{1,3}\s", line):
            if heading:
                phases.append(_parse_phase(*heading, body))
            match = _PHASE.match(line)
            heading = (int(match.group(2)), match.group(1).strip()) if match else None
            body = []
        else:
            body.append(line)
    return phases


def current_phase(phases: list[Phase]) -> Phase | None:
    """The last phase that was started, if it has work left; otherwise the next one that does.

    Loose checkboxes in earlier phases do not count: they are reported separately.
    """
    last = max((i for i, phase in enumerate(phases) if phase.started), default=0)
    return next((phase for phase in phases[last:] if phase.pending), None)


def render_tasks(phase: Phase) -> str:
    lines = [
        f"# Tasks · {phase.title}",
        "",
        "Generated from `roadmap/`. From here on, edit it by hand: split whatever does not fit in",
        "one session (under 40% of the context window) and tick what is done.",
        "",
    ]
    if phase.goal:
        lines += [f"**Goal:** {phase.goal}", ""]
    for number, task in enumerate(phase.pending, start=1):
        started = " *(started)*" if task.state == "~" else ""
        lines.append(f"- [ ] **T{number}** · {task.text}{started}")
    if phase.closing:
        lines += ["", "**Done when**", "", *(f"- {item}" for item in phase.closing)]
    return "\n".join(lines) + "\n"


def next_task(tasks_md: str) -> str | None:
    match = _OPEN.search(tasks_md)
    return match.group(1).replace("*", "") if match else None


def _phases(root: Path) -> list[Phase]:
    plans = sorted((root / "roadmap").glob("*.md"))
    return [phase for plan in plans for phase in parse_phases(plan.read_text(encoding="utf-8"))]


def _folder_name(root: Path, phase: Phase) -> str:
    """`001-title-of-the-phase`, or the folder that already has that number."""
    prefix = f"{phase.number:03d}-"
    existing = sorted(path.name for path in (root / "specs").glob(f"{prefix}*"))
    if existing:
        return existing[0]
    title = re.split(r"\s[—–:-]\s", phase.title, maxsplit=1)[-1]
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    return prefix + ("-".join(re.findall(r"[a-z0-9]+", ascii_title)[:6]) or "phase")


def sync(root: Path, number: int | None = None) -> Path | None:
    phases = _phases(root)
    if number is None:
        found = current_phase(phases)
    else:
        found = next((phase for phase in phases if phase.number == number), None)
    if found is None:
        return None
    path = root / "specs" / _folder_name(root, found) / "tasks.md"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_tasks(found), encoding="utf-8", newline="\n")
    return path


def _spec_status(folder: Path) -> str:
    spec = folder / "spec.md"
    if not spec.is_file():
        return "missing. Draft it from specs/_template/ and ask for approval before any code"
    if _APPROVED.search(spec.read_text(encoding="utf-8")):
        return "approved"
    return "not approved. Ask for approval before any code"


def session_context(root: Path) -> str:
    phases = _phases(root)
    phase = current_phase(phases)
    path = sync(root)
    if phase is None or path is None:
        return ""
    folder = path.parent
    tasks = path.read_text(encoding="utf-8")
    name = folder.relative_to(root).as_posix()
    following = next_task(tasks) or "none left: run the closing check and tick the roadmap"
    lines = [
        f"Current roadmap phase: {phase.title}.",
        f"- Tasks: {name}/tasks.md ({len(_OPEN.findall(tasks))} open).",
        f"- Next: {following[:400]}",
        f"- {name}/spec.md: {_spec_status(folder)}.",
    ]
    progress = folder / "progress.md"
    if progress.is_file():
        lines.append(f"- Progress: {progress.read_text(encoding='utf-8')[:MAX_PROGRESS_CHARS]}")
    behind = [f"{p.number} ({len(p.pending)})" for p in phases[: phases.index(phase)] if p.pending]
    if behind:
        lines.append(f"- Open checkboxes in earlier phases: {', '.join(behind)}.")
    lines.append("This is information. Start that task only if the user asks for it.")
    return "\n".join(lines)


def old_claude_code(version: str) -> str:
    """A warning when this Claude Code ignores `onFailure`; empty otherwise."""
    match = re.match(r"(\d+)\.(\d+)\.(\d+)", version)
    if not match or tuple(map(int, match.groups())) >= BLOCKS_ON_FAILURE:
        return ""
    needed = ".".join(map(str, BLOCKS_ON_FAILURE))
    return (
        f"DAEP: Claude Code {match[0]} lets an action through when a hook fails to start or "
        f"times out. Update to {needed} or later."
    )


def _claude_version() -> str:
    program = shutil.which("claude")
    if not program:
        return ""
    try:
        done = subprocess.run(
            [program, "--version"], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip()


def main(argv: list[str]) -> int:
    command = argv[0] if argv else "next"
    if command == "hook-session":
        context = session_context(ROOT)
        answer: dict[str, object] = {}
        if context:
            output = {"hookEventName": "SessionStart", "additionalContext": context}
            answer["hookSpecificOutput"] = output
        if warning := old_claude_code(_claude_version()):
            answer["systemMessage"] = warning
        if answer:
            print(json.dumps(answer))
        return 0
    if command == "next":
        print(session_context(ROOT) or "The roadmap has no open phases.")
        return 0
    if command == "sync" and len(argv) <= 2:
        path = sync(ROOT, int(argv[1]) if len(argv) == 2 else None)
        print(path.relative_to(ROOT).as_posix() if path else "No such phase in the roadmap.")
        return 0 if path else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
