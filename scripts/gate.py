"""The DAEP gate: ruff, mypy --strict, import-linter, tests and coverage in one command.

    python scripts/gate.py check <file>       # after an edit: ruff, mypy and that file's tests
    python scripts/gate.py gate               # before you call it done: everything since main
    python scripts/gate.py baseline [--tests] # record the debt the project already has
    python scripts/gate.py seal               # a person accepts their own change to sealed tests

Hooks (they read Claude Code's JSON from stdin; exit code 2 blocks):

    hook-edit              after every edit: fix, format and check the file
    hook-stop              when the turn ends: the gate, on uncommitted work
    hook-agent-edit        before a subagent edits: QA needs an approved spec; the implementer
                           may not touch tests, contracts or the spec
    hook-agent-stop        when a subagent ends: QA must leave RED, and its tests and contracts
                           are sealed; the implementer needs the seal intact and the gate green

The seal: what the QA agent leaves behind is staged, and git's index entries are recorded in the
git folder. Until the next commit, any difference between the files, the index and that record is
tampering, no matter which tool did it, `git add` included.

Only NEW problems block: known mypy errors and failing tests live in `gate/`. "A file's tests"
are the ones that import it or are named after it; CI runs the full suite.

Settings, in pyproject.toml:

    [tool.daep]
    source_roots = ["src"]  # folders that contain your packages; "." for a flat layout
    coverage_min = 90       # percent, for each changed file
"""

import ast
import json
import os
import re
import subprocess
import sys
import tomllib
from collections import Counter
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
QA_AGENT = "spec-qa-architect"
IMPLEMENTER_AGENT = "python-implementer"
OWN_FILES = {"scripts/gate.py", "scripts/roadmap_tasks.py"}


def _pyproject() -> dict[str, Any]:
    path = ROOT / "pyproject.toml"
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _settings() -> dict[str, Any]:
    settings: dict[str, Any] = _pyproject().get("tool", {}).get("daep", {})
    return settings


def source_roots() -> list[str]:
    """`src/`, or an empty string for a flat layout."""
    roots = [str(root).strip("/") for root in _settings().get("source_roots", ["src"])]
    return ["" if root in ("", ".") else f"{root}/" for root in roots]


def coverage_min() -> int:
    return int(_settings().get("coverage_min", 90))


# ── Decisions (no side effects) ──────────────────────────────────────────────


def _posix(path: str) -> str:
    return path.replace("\\", "/")


def _mypy_key(line: str) -> str | None:
    match = re.match(r"^(.*?):\d+(?::\d+)?: error: (.*)$", line)
    if match is None:
        return None
    message = re.sub(r"on line \d+", "on line ?", match.group(2))
    return f"{_posix(match.group(1))}: {message}"


def new_mypy_errors(current: Iterable[str], baseline: Iterable[str]) -> list[str]:
    """Errors in `current` beyond the baseline. Line numbers are ignored: code moves."""
    allowed = Counter(key for line in baseline if (key := _mypy_key(line)))
    fresh: list[str] = []
    for line in current:
        key = _mypy_key(line)
        if key is None:
            continue
        if allowed[key]:
            allowed[key] -= 1
        else:
            fresh.append(line)
    return fresh


def new_failures(output: str, known: set[str]) -> list[str]:
    found = re.findall(r"^(?:FAILED|ERROR) (\S+)", output, flags=re.MULTILINE)
    return [_posix(test) for test in found if _posix(test) not in known]


def under_covered(report: str, minimum: int) -> list[str]:
    """Files below the minimum in diff-cover's report. An average would hide them."""
    rows = re.findall(r"^(\S+) \((\d+(?:\.\d+)?)%\)", report, flags=re.MULTILINE)
    return [f"{_posix(path)} ({float(pct)}%)" for path, pct in rows if float(pct) < minimum]


def _is_test(path: str) -> bool:
    return PurePosixPath(path).name.startswith("test_") and path.endswith(".py")


def module_name(path: str, roots: Iterable[str] = ("src/",)) -> str | None:
    posix = _posix(path)
    for root in roots:
        if posix.startswith(root) and posix.endswith(".py"):
            parts = PurePosixPath(posix[len(root) : -3]).parts
            if "tests" in parts or parts[0] == "scripts":
                return None
            return ".".join(part for part in parts if part != "__init__") or None
    return None


def related_tests(
    changed: Iterable[str], tests: dict[str, str], roots: Iterable[str] = ("src/",)
) -> list[str]:
    """Changed tests, plus the ones that import a changed module or are named after it."""
    selected: set[str] = set()
    for path in map(_posix, changed):
        if _is_test(path) and path in tests:
            selected.add(path)
        module = module_name(path, roots)
        if module is None:
            continue
        package, _, name = module.rpartition(".")
        imports = re.compile(
            rf"\b{re.escape(module)}\b|from {re.escape(package)} import [^\n]*\b{name}\b"
        )
        named_after = "_".join(module.split(".")[1:])
        for test, source in tests.items():
            same_name = named_after and PurePosixPath(test).stem.startswith(f"test_{named_after}")
            if _is_test(test) and (imports.search(source) or same_name):
                selected.add(test)
    return sorted(selected)


def is_sealed_path(path: str) -> bool:
    """Tests and contracts: what the QA agent writes and the implementer may not touch."""
    posix = PurePosixPath(_posix(path))
    return "tests" in posix.parts[:-1] or posix.name == "schemas.py"


def is_spec_path(path: str) -> bool:
    posix = PurePosixPath(_posix(path))
    return posix.name == "spec.md" and "specs" in posix.parts


def is_approved(spec: str) -> bool:
    pattern = r"^\*\*(?:Status:\*\*\s*approved|Estado:\*\*\s*aprobado)\b"
    return re.search(pattern, spec, flags=re.MULTILINE) is not None


def target(payload: dict[str, Any], root: Path) -> str:
    """The file being edited, relative to the project; empty if it is not in this project."""
    raw = payload.get("tool_input", {}).get("file_path")
    if not isinstance(raw, str):
        return ""
    try:
        return Path(raw).resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return ""


def stop_exit_code(*, failed: bool, already_blocked: bool) -> int:
    """2 keeps the agent working. The second time it lets go, so it can never loop."""
    return 2 if failed and not already_blocked else 0


# ── Tools ────────────────────────────────────────────────────────────────────


def _run(*args: str, timeout: int = 900) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        check=False,
        env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return done.returncode, done.stdout + done.stderr


def _git(*args: str) -> list[str]:
    done = subprocess.run(
        ["git", "-c", "core.quotepath=off", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return [line for line in done.stdout.splitlines() if line]


def _has_commits() -> bool:
    try:
        _git("rev-parse", "--verify", "-q", "HEAD")
    except subprocess.CalledProcessError:
        return False
    return True


def _base() -> str:
    """Where the branch started. Without a known main branch, uncommitted work only."""
    names = set(_git("for-each-ref", "--format=%(refname:short)"))
    for name in ("origin/main", "main", "origin/master", "master"):
        if name in names:
            return _git("merge-base", "HEAD", name)[0]
    return "HEAD"


def _changed(since: str) -> list[str]:
    tracked = _git("diff", "--name-only", "--diff-filter=d", since)
    untracked = _git("ls-files", "--others", "--exclude-standard")
    return sorted({p for p in tracked + untracked if p.endswith(".py")} - OWN_FILES)


def _test_sources() -> dict[str, str]:
    files = _git("ls-files", "--cached", "--others", "--exclude-standard", "*.py")
    return {
        path: (ROOT / path).read_text(encoding="utf-8")
        for path in files
        if _is_test(path) and (ROOT / path).is_file()
    }


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []


def _mypy_baseline() -> Path:
    return ROOT / "gate" / "mypy-baseline.txt"


def _failures_baseline() -> Path:
    return ROOT / "gate" / f"known-failures-{sys.platform}.txt"


def _ruff(paths: list[str]) -> list[str]:
    problems: list[str] = []
    for command in (["check"], ["format", "--check"]):
        code, out = _run("-m", "ruff", *command, *paths) if paths else (0, "")
        if code:
            problems.append(f"ruff {command[0]}:\n{out.strip()}")
    return problems


def _mypy() -> list[str]:
    _, out = _run("-m", "mypy")
    if "Success:" not in out and "Found " not in out:
        return [f"mypy could not run:\n{out.strip()}"]
    fresh = new_mypy_errors(out.splitlines(), _lines(_mypy_baseline()))
    return [f"mypy, {len(fresh)} new error(s):\n" + "\n".join(fresh)] if fresh else []


def _layers() -> list[str]:
    if "importlinter" not in _pyproject().get("tool", {}):
        return []
    code, out = _run("-c", "from importlinter.cli import lint_imports_command as m; m()")
    return [f"import-linter:\n{out.strip()}"] if code else []


def _pytest(tests: list[str], *extra: str) -> list[str]:
    if not tests:
        return []
    code, out = _run("-m", "pytest", *tests, "-q", "-p", "no:cacheprovider", *extra)
    if code in (0, 5):  # 5: there was no test to run
        return []
    fresh = new_failures(out, set(_lines(_failures_baseline())))
    if fresh:
        return ["failing tests:\n" + "\n".join(fresh) + "\n" + out[-4000:]]
    if code != 1:
        return [f"pytest exited with code {code}:\n{out[-4000:]}"]
    return []


def _has_code(path: Path) -> bool:
    """False for an empty file or one that only has a docstring."""
    if not path.is_file():
        return False
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return len(tree.body) > (1 if ast.get_docstring(tree) else 0)


def _coverage(changed: list[str], since: str) -> list[str]:
    modules = [path for path in changed if module_name(path, source_roots())]
    if not modules:
        return []
    if not (ROOT / "coverage.xml").is_file():  # no test ran
        untested = [path for path in modules if _has_code(ROOT / path)]
        return ["changed files without any test:\n" + "\n".join(untested)] if untested else []
    code, out = _run(
        "-m",
        "diff_cover.diff_cover_tool",
        "coverage.xml",
        f"--compare-branch={since}",
        "--include-untracked",
    )
    if code:
        return [f"diff-cover could not run:\n{out.strip()}"]
    low = under_covered(out, coverage_min())
    return [f"changed files under {coverage_min()}% coverage:\n" + "\n".join(low)] if low else []


# ── Commands ─────────────────────────────────────────────────────────────────


def autofix(path: str) -> None:
    # F401 is not auto-fixed: it would delete an import added just before the code that uses it.
    _run("-m", "ruff", "check", "--fix", "--quiet", "--unfixable", "F401", path)
    _run("-m", "ruff", "format", path)


def check(path: str, *, with_tests: bool = True) -> list[str]:
    problems = _ruff([path]) + _mypy()
    if with_tests:
        problems += _pytest(related_tests([path], _test_sources(), source_roots()))
    return problems


def gate(since: str) -> list[str]:
    changed = _changed(since)
    sources = _test_sources()
    always = {t for t in sources if t.startswith(("tests/unit/", "tests/step_defs/"))}
    tests = sorted(always | set(related_tests(changed, sources, source_roots())))
    (ROOT / "coverage.xml").unlink(missing_ok=True)  # never judge by an older run
    measured = [f"--cov={root.rstrip('/') or '.'}" for root in source_roots()]
    return [
        *_ruff(changed),
        *_mypy(),
        *_layers(),
        *_pytest(tests, *measured, "--cov-report=xml"),
        *_coverage(changed, since),
    ]


def baseline(with_tests: bool) -> None:
    (ROOT / "gate").mkdir(exist_ok=True)
    _, out = _run("-m", "mypy")
    errors = sorted(_posix(line) for line in out.splitlines() if _mypy_key(line))
    _mypy_baseline().write_text("".join(f"{e}\n" for e in errors), encoding="utf-8")
    print(f"known mypy errors: {len(errors)}")
    if with_tests:
        _, out = _run("-m", "pytest", "-q", "-p", "no:cacheprovider", timeout=7200)
        failing = sorted(new_failures(out, set()))
        _failures_baseline().write_text("".join(f"{t}\n" for t in failing), encoding="utf-8")
        print(f"known failing tests: {len(failing)}")


# ── Handover between agents ──────────────────────────────────────────────────


def _is_active(spec: Path) -> bool:
    tasks = spec.with_name("tasks.md")
    pending = not tasks.is_file() or "- [ ]" in tasks.read_text(encoding="utf-8")
    return pending and is_approved(spec.read_text(encoding="utf-8"))


def _active_spec() -> bool:
    """Is there an approved spec with work left? Folders starting with `_` are templates."""
    return any(_is_active(spec) for spec in ROOT.glob("specs/[!_]*/spec.md"))


def guard_qa(path: str) -> str | None:
    if is_spec_path(path):
        return "A person approves the spec. If it has to change, stop and report it."
    if not _active_spec():
        return "There is no approved spec with open tasks in specs/. Stop and report it."
    return None


def guard_implementer(path: str) -> str | None:
    if is_sealed_path(path) or is_spec_path(path):
        return (
            "The implementer does not touch tests, contracts or the spec: change the source code, "
            "and if a test is wrong, stop and report it."
        )
    return None


def _seal_file() -> Path:
    return ROOT / _git("rev-parse", "--git-path", "daep-seal.json")[0]


def _seal_record() -> dict[str, Any] | None:
    """What was sealed since the last commit, if anything."""
    path = _seal_file()
    if not path.is_file():
        return None
    record: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return record if record["head"] == _git("rev-parse", "HEAD")[0] else None


def _sealed_entries() -> list[str]:
    """`mode blob stage<tab>path` in git's index, for tests and contracts."""
    return [line for line in _git("ls-files", "-s") if is_sealed_path(line.partition("\t")[2])]


def _tasks_done() -> int:
    tasks = ROOT.glob("specs/[!_]*/tasks.md")
    return sum(path.read_text(encoding="utf-8").count("- [x]") for path in tasks)


def _not_staged() -> set[str]:
    changed = _git("diff", "--name-only") + _git("ls-files", "--others", "--exclude-standard")
    return {path for path in changed if is_sealed_path(path)}


def broken_seal() -> list[str]:
    """Tests and contracts that are no longer as the QA agent left them."""
    record = _seal_record()
    moved = set(record["entries"]) ^ set(_sealed_entries()) if record else set()
    return sorted(_not_staged() | {entry.partition("\t")[2] for entry in moved})


def seal() -> None:
    paths = sorted(_not_staged())
    if paths:
        _git("add", "-A", "--", *paths)
    head = _git("rev-parse", "HEAD")[0]
    record = {"head": head, "tasks_done": _tasks_done(), "entries": _sealed_entries()}
    _seal_file().write_text(json.dumps(record), encoding="utf-8")


def seal_problems() -> list[str]:
    touched = broken_seal() if _seal_record() else []
    if not touched:
        return []
    return [
        "sealed tests or contracts were changed. Undo it with `git restore <file>`, or delete the "
        "files you created. If they were staged, or a person changed them, stop and report it: "
        "only a person runs `gate.py seal`.\n" + "\n".join(touched)
    ]


def _reinforcing() -> bool:
    """The task already had its RED and is still open: QA is back because of the review."""
    record = _seal_record()
    return record is not None and record["tasks_done"] == _tasks_done()


def qa_problems() -> list[str]:
    tests = [path for path in _changed("HEAD") if _is_test(path)]
    if not tests:
        return ["there is no new or changed test."]
    problems = _ruff(tests) + _mypy()
    code, out = _run("-m", "pytest", *tests, "-q", "-p", "no:cacheprovider")
    if code == 0 and not _reinforcing():
        problems.append("the tests already pass, so they do not prove anything is missing (RED).")
    elif code not in (0, 1):
        problems.append(f"the tests do not even run (code {code}):\n{out[-3000:]}")
    return problems


def implementer_problems() -> list[str]:
    if _seal_record() is None and (loose := broken_seal()):
        return [
            "these tests or contracts are not sealed, so QA has not handed them over. "
            "Leave them as they are, stop and report it:\n" + "\n".join(loose)
        ]
    return seal_problems() or gate("HEAD")


# ── Entry point ──────────────────────────────────────────────────────────────


def _report(problems: list[str]) -> None:
    print("GATE: " + "\n\n".join(problems), file=sys.stderr)


def _finish(problems: list[str], payload: dict[str, Any]) -> int:
    """End of a turn or of a subagent: block once, then warn the user instead."""
    code = stop_exit_code(
        failed=bool(problems), already_blocked=bool(payload.get("stop_hook_active"))
    )
    if problems and code == 0:
        print(json.dumps({"systemMessage": "GATE still failing: " + problems[0][:300]}))
    elif problems:
        _report(problems)
    return code


def _hook(command: str, payload: dict[str, Any]) -> int:
    path = target(payload, ROOT)
    agent = payload.get("agent_type")
    if command == "hook-agent-edit":
        guard = {QA_AGENT: guard_qa, IMPLEMENTER_AGENT: guard_implementer}.get(str(agent))
        reason = guard(path) if guard else None
        if reason:
            _report([reason])
        return 2 if reason else 0
    if command == "hook-edit":
        ours = (*source_roots(), "tests/")
        if not path.endswith(".py") or not path.startswith(ours) or path in OWN_FILES:
            return 0
        autofix(path)
        # The QA agent leaves tests in RED on purpose.
        problems = check(path, with_tests=agent != QA_AGENT)
        if problems:
            _report(problems)
        return 2 if problems else 0
    if command == "hook-agent-stop":
        if agent == QA_AGENT:
            problems = qa_problems()
            if not problems:
                seal()
            return _finish(problems, payload)
        return _finish(implementer_problems(), payload) if agent == IMPLEMENTER_AGENT else 0
    if command == "hook-stop":
        return _finish(seal_problems() + (gate("HEAD") if _changed("HEAD") else []), payload)
    print(f"Unknown hook: {command}", file=sys.stderr)
    return 1


def main(argv: list[str]) -> int:
    command = argv[0] if argv else "gate"
    if command in ("gate", "hook-stop", "hook-agent-stop") and not _has_commits():
        print("GATE: make your first commit, so there is something to compare.", file=sys.stderr)
        return 1
    if command.startswith("hook-"):
        return _hook(command, json.load(sys.stdin))
    if command == "baseline":
        baseline("--tests" in argv)
        return 0
    if command == "seal":
        seal()
        print("Sealed: tests and contracts as they are now.")
        return 0
    if command == "check" and len(argv) == 2:
        problems = check(_posix(argv[1]))
    elif command == "gate":
        problems = seal_problems() + gate(_base())
    else:
        print(__doc__)
        return 2
    if problems:
        _report(problems)
    else:
        print("GATE: green")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
