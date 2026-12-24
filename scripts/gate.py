"""The DAEP gate: ruff, mypy --strict, import-linter, tests and coverage in one command.

    python scripts/gate.py check <file>       # after an edit: ruff, mypy and that file's tests
    python scripts/gate.py gate               # before you call it done: everything since main
    python scripts/gate.py baseline [--tests] # record the debt the project already has
    python scripts/gate.py history <base>     # CI: no existing test changed without a reason
    python scripts/gate.py seal ["<reason>"]  # a person accepts a change to existing tests

Hooks (they read Claude Code's JSON from stdin; exit code 2 blocks):

    hook-edit              after every edit: fix, format and check the file
    hook-shell             before a shell command: `gate.py seal` asks the person, and a subagent
                           may not run it. A commit asks when something needs a person, and a
                           subagent may not move HEAD
    hook-stop              when the turn ends: the gate, on uncommitted work
    hook-agent-edit        before a subagent edits: QA needs an approved spec; the implementer
                           may not touch tests, contracts or the spec
    hook-agent-stop        when a subagent ends: QA must leave RED, and its tests and contracts
                           are sealed; the implementer needs the seal intact and the gate green

The seal: a hash of every test, contract and test setting, as the QA agent leaves
them, kept in the git folder.
Until the next commit, any difference between the files on disk and that record is tampering,
whatever git says about them. What is only added is sealed with no questions; changing or
deleting something that was committed or sealed needs a reason, written in `specs/test-changes.md`.

A hook that crashes, or is about to run out of time, blocks and says why.

Only NEW problems block: known mypy errors and failing tests live in `gate/`. "A file's tests"
are the ones that import it or are named after it; CI runs the full suite.

Settings, in pyproject.toml:

    [tool.daep]
    source_roots = ["src"]  # folders that contain your packages; "." for a flat layout
    coverage_min = 90       # percent, for each changed file
"""

import ast
import builtins
import codecs
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import threading
import tokenize
import tomllib
from collections import Counter
from collections.abc import Iterable, Iterator
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
QA_AGENT = "spec-qa-architect"
IMPLEMENTER_AGENT = "python-implementer"
OWN_FILES = {"scripts/gate.py", "scripts/roadmap_tasks.py"}
CHANGES = "specs/test-changes.md"
# Outside `tests/`, these do not count; neither do virtual environments and other git checkouts.
OUTSIDE_FOLDERS = {".git", "node_modules", "build", "dist", "mutants"}
# What decides how the tests run, wherever it is; and the gate's own files, from the root.
CONFIG_NAMES = {"pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "tox.ini"} | {
    "setup.cfg",
    ".coveragerc",
    "mypy.ini",
    ".mypy.ini",
    "ruff.toml",
    ".ruff.toml",
    ".importlinter",
}
CONFIG_PATHS = ("pyproject.toml", "scripts/gate.py", "gate/", ".claude/settings.json") + (
    ".claude/hooks/",
    ".claude/agents/",
)
SHARED_STATE = {"os.environ", "sys.modules"}
# Git commands that move HEAD, and so end the seal.
MOVERS = {"am", "commit", "commit-tree", "merge", "rebase", "cherry-pick", "revert", "pull"} | {
    "reset",
    "checkout",
    "switch",
    "update-ref",
}
# Words that may stand before the program that runs.
PREFIXES = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "&", "."} | {
    "env",
    "command",
    "sudo",
    "time",
    "timeout",
    "nohup",
    "exec",
    "nice",
    "xargs",
}
SHELLS = {"bash", "sh", "zsh", "pwsh", "powershell", "cmd"}
NEEDS_COMMIT = ("gate", "seal", "history", "hook-stop", "hook-agent-stop")
# How each hook appears in `settings.json`, which says how long it may take.
HOOK_COMMANDS = {
    "hook-agent-edit": "agent-gate.sh hook-agent-edit",
    "hook-shell": "agent-gate.sh hook-shell",
    "hook-agent-stop": "agent-gate.sh hook-agent-stop",
    "hook-edit": "post-edit-check.sh",
    "hook-stop": "stop-quality-gate.sh",
}
CODE_SUFFIXES = {".py", ".pyw", ".pyc", ".pyo", ".pyd", ".so"}
SCENARIO = r"^[ \t]*(?:Scenario(?: Outline| Template)?|Example):[ \t]*(.*?)[ \t]*$"
STEPS = {"given", "when", "then", "step"}
# What reaches the module's names from an expression, and methods that change their object.
REACHES = {"globals", "locals", "vars", "setattr", "delattr", "getattr", "exec", "eval"} | {
    "compile",
    "__import__",
    "__builtins__",
    "__dict__",
    "__globals__",
}
MUTATORS = {"update", "clear", "pop", "popitem", "append", "extend", "insert", "remove"} | {
    "setdefault",
    "add",
    "discard",
    "sort",
    "reverse",
}
# Names that change how the other tests run just by being there.
PYTEST_HOOKS = (
    r"__.*|pytestmark|pytest_.*|(setup|teardown)(_module|_function)?|(setUp|tearDown)Module"
)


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
    name = PurePosixPath(path).name
    return name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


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
    return "tests" in posix.parts[:-1] or posix.name == "schemas.py" or _is_test(posix.name)


def is_config_path(path: str) -> bool:
    """What could turn a failing test green without touching it. No subagent changes it."""
    posix = PurePosixPath(_posix(path))
    if posix.name == "conftest.py":
        return "tests" not in posix.parts[:-1]
    return posix.name in CONFIG_NAMES or posix.as_posix().startswith(CONFIG_PATHS)


def _names(tree: ast.AST) -> set[str]:
    """Every identifier the code binds or uses."""
    found = (
        getattr(node, field, None)
        for node in ast.walk(tree)
        for field in ("id", "arg", "name", "asname")
    )
    return {name.partition(".")[0] for name in found if isinstance(name, str)}


def _origins(statements: Iterable[ast.AST]) -> dict[str, str]:
    """Where each imported name comes from: `bdd` may stand for `pytest_bdd`."""
    origins: dict[str, str] = {}
    for node in statements:
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.partition(".")[0]
                origins[alias.asname or top] = alias.name if alias.asname else top
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            for alias in node.names:
                origins[alias.asname or alias.name] = f"{module}.{alias.name}"
    return origins


def _dotted(node: ast.AST, origins: dict[str, str]) -> str:
    """The full name behind `a.b.c`, following the imports; empty for anything else."""
    if isinstance(node, ast.Name):
        return origins.get(node.id, node.id)
    if isinstance(node, ast.Attribute) and (base := _dotted(node.value, origins)):
        return f"{base}.{node.attr}"
    return ""


def _is_step(dotted: str) -> bool:
    return dotted.startswith("pytest_bdd.") and dotted.rpartition(".")[2] in STEPS


def defines_steps(code: str) -> bool:
    """Does the file itself decorate one of its functions as a pytest-bdd step?"""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    origins: dict[str, str] = {}
    for statement in tree.body:
        if isinstance(statement, ast.Import | ast.ImportFrom):
            origins.update(_origins([statement]))
        elif isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef):
            for decorator in statement.decorator_list:
                called = decorator.func if isinstance(decorator, ast.Call) else decorator
                if _is_step(_dotted(called, origins)):
                    return True
            origins.pop(statement.name, None)
        else:  # a name assigned again no longer means what was imported
            for node in ast.walk(statement):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                    origins.pop(node.id, None)
    return False


def _at_definition(node: ast.AST) -> Iterator[ast.AST]:
    """What runs when the code is defined: everything except the bodies of functions."""
    yield node
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        returns = [node.returns] if node.returns else []
        children: Iterable[ast.AST] = [*node.decorator_list, node.args, *returns]
    else:
        children = ast.iter_child_nodes(node)
    for child in children:
        yield from _at_definition(child)


def _written_annotations(node: ast.AST) -> Iterator[ast.AST]:
    """Annotations written as text are evaluated too, by Pydantic among others."""
    if isinstance(node, ast.arg | ast.AnnAssign):
        annotation = node.annotation
    elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        annotation = node.returns
    else:
        return
    for part in ast.walk(annotation) if annotation else ():
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            try:
                parsed = ast.parse(part.value, mode="eval")
            except (SyntaxError, ValueError):
                continue  # plain text, which nothing can evaluate
            yield from ast.walk(parsed)


def _changes_module(statement: ast.stmt, origins: dict[str, str]) -> bool:
    """Could defining this bind a name of the module or change something that is already there?"""
    nodes = list(_at_definition(statement))
    # A function of the new class that is called while the class is built runs its body too.
    own = {
        node.name
        for node in nodes
        if node is not statement and isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    }
    calls = [node.func for node in nodes if isinstance(node, ast.Call)]
    calls += [
        decorator
        for node in nodes
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
        for decorator in node.decorator_list
    ]
    if any(isinstance(called, ast.Name) and called.id in own for called in calls):
        return True
    if any(
        isinstance(called, ast.Attribute)
        and (called.attr in MUTATORS or called.attr.startswith("__"))
        for called in calls
    ):
        return True
    written = [part for node in nodes for part in _written_annotations(node)]
    for node in nodes + written:
        if isinstance(node, ast.NamedExpr | ast.Global | ast.Import | ast.ImportFrom):
            return True
        if isinstance(node, ast.Attribute | ast.Subscript) and not isinstance(node.ctx, ast.Load):
            return True
        if isinstance(node, ast.Name | ast.Attribute):
            dotted = _dotted(node, origins)
            name = node.id if isinstance(node, ast.Name) else node.attr
            if dotted.startswith("builtins.") or (
                name in REACHES and (name.startswith("__") or dotted == name)
            ):
                return True
    return False


def _changes_shared_state(function: ast.AST, origins: dict[str, str]) -> bool:
    """The obvious cases only; the reviewer reads the rest. `monkeypatch` undoes its changes."""
    for node in ast.walk(function):
        if isinstance(node, ast.Global):
            return True
        if isinstance(node, ast.Call):
            called = _dotted(node.func, origins)
            owner, _, method = called.rpartition(".")
            if called in ("setattr", "builtins.setattr"):
                return True
            if owner in SHARED_STATE and method in MUTATORS:
                return True
        if isinstance(node, ast.Attribute | ast.Subscript) and not isinstance(node.ctx, ast.Load):
            changed = node.value if isinstance(node, ast.Subscript) else node
            if _dotted(changed, origins) in SHARED_STATE:
                return True
    return False


def _new_tests_are_clean(code: str) -> bool:
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return True  # it does not run, and the RED check says so
    origins = _origins(ast.walk(tree))
    return not any(
        isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and node.name.startswith("test_")
        and _changes_shared_state(node, origins)
        for node in ast.walk(tree)
    )


def _is_step_or_fixture(function: ast.stmt, origins: dict[str, str]) -> bool:
    if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
        return False
    names = (
        _dotted(node, origins)
        for decorator in function.decorator_list
        for node in ast.walk(decorator)
    )
    return any(
        _is_step(name) or name.rpartition(".")[2] in ("fixture", "yield_fixture") for name in names
    )


def modules_under_tests(paths: Iterable[str]) -> set[str]:
    """Every name by which the code under `tests/` could be imported."""
    modules: set[str] = set()
    for path in map(PurePosixPath, paths):
        if "tests" in path.parts[:-1] and path.suffix.lower() in CODE_SUFFIXES:
            parts = [*path.parts[:-1], path.name.partition(".")[0]]
            parts = parts[:-1] if parts[-1] == "__init__" else parts
            modules.update(".".join(parts[start:]) for start in range(len(parts)))
    return modules


def _from_tests(statement: ast.Import | ast.ImportFrom, path: str, under_tests: set[str]) -> bool:
    if isinstance(statement, ast.Import):
        wanted = [alias.name for alias in statement.names]
    else:
        module = statement.module.split(".") if statement.module else []
        if statement.level:  # relative to the folder of the file
            module = [*PurePosixPath(path).parts[: -statement.level], *module]
            if "tests" in module:
                return True
        wanted = [".".join(module)]
        wanted += [".".join([*module, alias.name]) for alias in statement.names]
    return any(name.split(".")[0] == "tests" or name in under_tests for name in wanted)


def _added_names(
    statement: ast.stmt,
    origins: dict[str, str],
    path: str,
    under_tests: set[str],
) -> list[str] | None:
    """What a statement binds, if it is one that may be added without asking."""
    if isinstance(statement, ast.Import | ast.ImportFrom):
        names = [alias.asname or alias.name.partition(".")[0] for alias in statement.names]
        risky = any(name == "*" or re.fullmatch(PYTEST_HOOKS, name) for name in names)
        return None if risky or _from_tests(statement, path, under_tests) else names
    if not isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return None
    if isinstance(statement, ast.ClassDef):  # only contracts grow by classes
        allowed = PurePosixPath(path).name == "schemas.py"
    else:
        allowed = (
            statement.name.startswith("test_")
            and not _is_step_or_fixture(statement, origins)
            and not _changes_shared_state(statement, origins)
        )
    return [statement.name] if allowed and not _changes_module(statement, origins) else None


def _gained(old: ast.stmt, new: ast.stmt) -> list[ast.stmt] | None:
    """If `new` still is `old`, what it adds to it: nothing, or more names in an import."""
    if ast.dump(old) == ast.dump(new):
        return []
    if isinstance(old, ast.Import) and isinstance(new, ast.Import):
        head: tuple[str | None, int] = (None, 0)
    elif (
        isinstance(old, ast.ImportFrom)
        and isinstance(new, ast.ImportFrom)
        and (old.module, old.level) == (new.module, new.level)
    ):
        head = (old.module, old.level)
    else:
        return None
    before = {ast.dump(alias) for alias in old.names}
    if not before <= {ast.dump(alias) for alias in new.names}:
        return None
    more = [alias for alias in new.names if ast.dump(alias) not in before]
    if isinstance(new, ast.Import):
        return [ast.Import(names=more)]
    return [ast.ImportFrom(module=head[0], names=more, level=head[1])]


def adds_python(before: str, after: str, path: str, under_tests: set[str]) -> bool:
    """Is every old statement still there, in order, with only new tests and imports around?"""
    try:
        old, new = (ast.parse(code.removeprefix("\ufeff")) for code in (before, after))
    except (SyntaxError, ValueError):
        return False  # a file that cannot be parsed needs a person
    origins = _origins(ast.walk(new))
    taken = _names(old) | set(dir(builtins))
    matched = 0
    added: list[ast.stmt] = []
    for statement in new.body:
        gained = _gained(old.body[matched], statement) if matched < len(old.body) else None
        if gained is None:
            added.append(statement)
        else:
            matched += 1
            added += gained
    for statement in added:
        names = _added_names(statement, origins, path, under_tests)
        if names is None or taken.intersection(names):
            return False
        taken.update(names)
    return matched == len(old.body)


def is_utf8(data: bytes, *, python: bool) -> bool:
    """A Python file may declare another encoding, and then it does not say what it seems to."""
    try:
        data.decode("utf-8")
        if not python:
            return True
        lines = io.BytesIO(data.replace(b"\r", b"\n")).readline
        return codecs.lookup(tokenize.detect_encoding(lines)[0]).name.startswith("utf-8")
    except (SyntaxError, UnicodeDecodeError, LookupError):
        return False


def is_automatic(path: str, data: bytes) -> bool:
    """May this new file be sealed without a person? Other code could replace what is checked."""
    file = PurePosixPath(path)
    if file.name == "conftest.py" or is_config_path(path):
        return False
    if _is_test(path):
        return _new_tests_are_clean(_text(data))
    if file.suffix.lower() not in CODE_SUFFIXES or file.name == "schemas.py":
        return True
    if file.name == "__init__.py" and not data.strip():
        return True
    return (
        "step_defs" in file.parts
        and file.suffix == ".py"
        and is_utf8(data, python=True)
        and defines_steps(data.decode("utf-8-sig"))
    )


def appends_scenarios(before: str, after: str) -> bool:
    """Is the only difference one or more new scenarios at the end of the feature?"""
    added = after.removeprefix(before)
    if not after.startswith(before) or not (before.endswith("\n") or added.startswith("\n")):
        return False
    lines = [line.strip() for line in added.splitlines()]
    lines = [line for line in lines if line and not line.startswith("#")]
    opening = next((line for line in lines if not line.startswith("@")), "")
    if not re.match(SCENARIO, opening):
        return False
    if any(line.startswith(("Feature:", "Background:", "Rule:")) for line in lines):
        return False
    names = re.findall(SCENARIO, added, flags=re.MULTILINE)
    old = set(re.findall(SCENARIO, before, flags=re.MULTILINE))
    return len(set(names)) == len(names) and not old.intersection(names)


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


_step = "starting"  # what a hook was doing, if it runs out of time


def _run(*args: str, timeout: int = 900) -> tuple[int, str]:
    global _step
    _step = " ".join(args)[:200]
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
    """False in a new repository. Any other failure of git is an error, not an empty history."""
    _git("rev-parse", "--git-dir")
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


CONFIG_REASON = "Only a person changes the configuration of the tests and the gate. Report it."


def guard_qa(path: str) -> str | None:
    if is_config_path(path):
        return CONFIG_REASON
    if is_spec_path(path):
        return "A person approves the spec. If it has to change, stop and report it."
    if not _active_spec():
        return "There is no approved spec with open tasks in specs/. Stop and report it."
    return None


def guard_implementer(path: str) -> str | None:
    if is_config_path(path):
        return CONFIG_REASON
    if is_sealed_path(path) or is_spec_path(path):
        return (
            "The implementer does not touch tests, contracts or the spec: change the source code, "
            "and if a test is wrong, stop and report it."
        )
    return None


def _git_bytes(*args: str, stdin: bytes = b"") -> bytes:
    done = subprocess.run(["git", *args], cwd=ROOT, input=stdin, capture_output=True, check=True)
    return done.stdout


def _is_protected(path: str) -> bool:
    kept = "__pycache__" not in PurePosixPath(path).parts
    return kept and (is_sealed_path(path) or is_config_path(path))


def _normalised(data: bytes) -> bytes:
    """LF and CRLF are the same content, except in binary files."""
    return data if b"\0" in data else data.replace(b"\r\n", b"\n")


def _text(data: bytes) -> str:
    return data.decode("utf-8", errors="surrogateescape")


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _committed(ref: str = "HEAD") -> dict[str, bytes]:
    """The protected files of a commit, the last one by default."""
    blobs: dict[str, bytes] = {}
    for entry in _git_bytes("ls-tree", "-r", "-z", ref).split(b"\0"):
        info, _, name = entry.partition(b"\t")
        path = _text(name)
        if path and info.split()[1] == b"blob" and _is_protected(path):
            blobs[path] = info.split()[2]
    asked = b"".join(blob + b"\n" for blob in blobs.values())
    answer = io.BytesIO(_git_bytes("cat-file", "--batch", stdin=asked))
    files: dict[str, bytes] = {}
    for path in blobs:
        size = int(answer.readline().split()[2])
        files[path] = _normalised(answer.read(size))
        answer.read(1)  # the newline after each blob
    return files


def _is_excluded(folder: Path) -> bool:
    """A closed list, and only outside `tests/`: nothing in there is left out."""
    if "tests" in folder.relative_to(ROOT).parts:
        return False
    return (
        folder.name in OUTSIDE_FOLDERS
        or (folder / "pyvenv.cfg").is_file()  # a virtual environment
        or (folder / ".git").exists()  # another checkout, worktrees included
    )


def _content(file: Path) -> bytes:
    # For a link git keeps the target, not what it points to.
    data = os.fsencode(os.readlink(file)) if file.is_symlink() else file.read_bytes()
    return _normalised(data)


def _on_disk(known: Iterable[str]) -> dict[str, bytes]:
    """The protected files as they are now, whatever git says about them."""
    files: dict[str, bytes] = {}
    skipped: list[str] = []
    for folder, subfolders, names in os.walk(ROOT):
        here = Path(folder)
        relative = here.relative_to(ROOT)
        links = [name for name in subfolders if (here / name).is_symlink()]
        excluded = [name for name in subfolders if _is_excluded(here / name)]
        skipped += [(relative / name).as_posix() + "/" for name in excluded]
        subfolders[:] = [name for name in subfolders if name not in links + excluded]
        for name in names + links:
            path = (relative / name).as_posix()
            if _is_protected(path):
                files[path] = _content(here / name)
    # What was committed or sealed still counts inside a folder that was skipped.
    for path in known:
        file = ROOT / path
        if path.startswith(tuple(skipped)) and (file.is_file() or file.is_symlink()):
            files[path] = _content(file)
    return files


def _fingerprint(path: str, data: bytes) -> str:
    """A hash of the content. In `pyproject.toml`, the dependencies of the project may change."""
    if path == "pyproject.toml":
        try:
            settings = tomllib.loads(data.decode("utf-8"))
        except ValueError:
            return _digest(data)
        settings.get("project", {}).pop("dependencies", None)
        data = json.dumps(settings, sort_keys=True, default=str).encode()
    return _digest(data)


def _snapshot(files: dict[str, bytes]) -> dict[str, Any]:
    """A hash per file, and the text of those where an addition can be told from a change."""
    return {
        "files": {path: _fingerprint(path, data) for path, data in files.items()},
        "texts": {
            path: _text(data) for path, data in files.items() if path.endswith((".py", ".feature"))
        },
    }


def _seal_file() -> Path:
    return ROOT / _git("rev-parse", "--git-path", "daep-seal.json")[0]


class SealError(Exception):
    """The seal record is there, but it cannot be read."""


def _is_record(record: object) -> bool:
    return (
        isinstance(record, dict)
        and isinstance(record.get("head"), str)
        and isinstance(record.get("tasks_done"), int)
        and all(
            isinstance(record.get(key), dict)
            and all(isinstance(value, str) for value in record[key].values())
            for key in ("files", "texts")
        )
    )


def _seal_record() -> dict[str, Any] | None:
    """What was sealed since the last commit, if anything. A record without hashes is none."""
    path = _seal_file()
    if not path.exists():
        return None
    unreadable = (
        f"the seal record cannot be read: {path}\nStop and report it. A person replaces it with "
        '`gate.py seal "<reason>"`, which compares with the last commit.'
    )
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SealError(unreadable) from error
    if isinstance(record, dict) and "head" in record and "files" not in record:
        return None
    if not _is_record(record):
        raise SealError(unreadable)
    current: dict[str, Any] = record
    return current if current["head"] == _git("rev-parse", "HEAD")[0] else None


def _compare(record: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, bytes], list[str]]:
    """The seal (or else the last commit), the files on disk and the paths that differ."""
    sealed = record or _snapshot(_committed())
    before: dict[str, str] = sealed["files"]
    disk = _on_disk(before)
    listed = _git_bytes("ls-files", "-z", "--others", "--ignored", "--exclude-standard")
    # Ignored data that appears later is the output of a test run; ignored code always counts.
    output = {
        path
        for path in set(_text(listed).split("\0")) - before.keys()
        if PurePosixPath(path).suffix.lower() not in CODE_SUFFIXES and not is_config_path(path)
    }
    now = {path: _fingerprint(path, data) for path, data in disk.items()}
    paths = (before.keys() | now.keys()) - output
    return sealed, disk, sorted(path for path in paths if before.get(path) != now.get(path))


def _needs_person(sealed: dict[str, Any], disk: dict[str, bytes], changed: list[str]) -> list[str]:
    """The differences that are more than an addition."""
    under_tests = modules_under_tests(disk)

    def only_adds(path: str) -> bool:
        if path not in sealed["files"]:
            return not (ROOT / path).is_symlink() and is_automatic(path, disk[path])
        before = sealed["texts"].get(path)
        python = path.endswith(".py")
        if path not in disk or before is None or PurePosixPath(path).name == "conftest.py":
            return False
        if is_config_path(path) or not is_utf8(disk[path], python=python):
            return False
        after = _text(disk[path])
        if python:
            return adds_python(before, after, path, under_tests)
        return appends_scenarios(before, after)

    return [path for path in changed if not only_adds(path)]


def _tasks_done() -> int:
    tasks = ROOT.glob("specs/[!_]*/tasks.md")
    return sum(path.read_text(encoding="utf-8").count("- [x]") for path in tasks)


def _not_staged() -> set[str]:
    changed = _git("diff", "--name-only") + _git("ls-files", "--others", "--exclude-standard")
    return {path for path in changed if _is_protected(path)}


def broken_seal() -> list[str]:
    """Tests and contracts that are no longer as they were sealed or committed."""
    return _compare(_seal_record())[2]


def _write_down(reason: str, paths: list[str]) -> None:
    path = ROOT / CHANGES
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.is_file() else "# Test changes\n"
    files = "".join(f"- `{changed}`\n" for changed in paths)
    text += f"\n## {date.today().isoformat()}\n\n{reason}\n\n{files}"
    path.write_text(text, encoding="utf-8")


def seal(reason: str = "") -> list[str]:
    """Seals tests and contracts. Without the reason it needs, returns why and does nothing."""
    try:
        record = _seal_record()
    except SealError:
        if not reason:
            raise
        record = None  # a person replaces it: compare with the last commit
    sealed, disk, changed = _compare(record)
    pending = _needs_person(sealed, disk, changed)
    if pending and not reason:
        return pending
    if pending:
        _write_down(reason, pending)
    # Staged too, so that `git diff` only shows what comes after the seal.
    paths = sorted(path for path in _not_staged() if path in disk or not (ROOT / path).exists())
    if paths:
        _git("add", "-A", "--", *paths)
    head = _git("rev-parse", "HEAD")[0]
    record = {"head": head, "tasks_done": _tasks_done(), **_snapshot(disk)}
    _seal_file().write_text(json.dumps(record), encoding="utf-8")
    return []


def _resolve(ref: str) -> str | None:
    try:
        return _git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}")[0]
    except subprocess.CalledProcessError:
        return None


def _at(ref: str, path: str) -> str:
    """A file as it was committed; empty if it was not there."""
    try:
        return _text(_normalised(_git_bytes("show", f"{ref}:{path}")))
    except subprocess.CalledProcessError:
        return ""


def _entries(text: str) -> Counter[str]:
    """The blocks of the list of changes, one per `## date` heading."""
    blocks = re.split(r"(?m)^(?=## \d{4}-\d{2}-\d{2}[ \t]*$)", text)
    return Counter(block.strip() for block in blocks if block.startswith("## "))


def _recorded(entry: str) -> list[str]:
    """The files an entry names, if it also gives a reason."""
    lines = [line.strip() for line in entry.splitlines()[1:] if line.strip()]
    files = [match[1] for line in lines if (match := re.fullmatch(r"- `(.+)`", line))]
    return files if len(lines) > len(files) else []


def history_problems(base: str) -> list[str]:
    """What changed between `base` and HEAD that needed a person and has no written reason."""
    start = _resolve(base)
    if start is None:  # the first push of a branch, or a clone without the base
        fork = _base()
        start = _resolve(fork) if fork != "HEAD" else None
        if start is None or start == _resolve("HEAD"):
            return [f"cannot tell what {base} was. Clone the whole history (`fetch-depth: 0`)."]
    if not _at(start, "scripts/gate.py"):
        return []  # this range installs the protocol
    before, after = _committed(start), _committed()
    sealed = _snapshot(before)
    now = {path: _fingerprint(path, data) for path, data in after.items()}
    paths = sealed["files"].keys() | now.keys()
    changed = sorted(path for path in paths if sealed["files"].get(path) != now.get(path))
    old, new = _entries(_at(start, CHANGES)), _entries(_at("HEAD", CHANGES))
    later = iter(_at("HEAD", CHANGES).splitlines())
    kept = all(line in later for line in _at(start, CHANGES).splitlines() if line.strip())
    problems = [] if kept else [f"{CHANGES}: earlier lines were removed or edited."]
    written = {path for entry in new - old for path in _recorded(entry)}
    problems += [
        f'{path}: changed with no new entry. `gate.py seal "<reason>"` writes it.'
        for path in _needs_person(sealed, after, changed)
        if path not in written
    ]
    return problems


def seal_problems() -> list[str]:
    touched = broken_seal() if _seal_record() else []
    if not touched:
        return []
    return [
        "sealed tests, contracts or configuration were changed. Undo it with "
        "`git restore <file>`, or delete the "
        "files you created. If they were staged, or a person changed them, stop and report it: "
        'only a person runs `gate.py seal "<reason>"`.\n' + "\n".join(touched)
    ]


def _reinforcing() -> bool:
    """The task already had its RED and is still open: QA is back because of the review."""
    record = _seal_record()
    return record is not None and record["tasks_done"] == _tasks_done()


def qa_problems() -> list[str]:
    if pending := _needs_person(*_compare(_seal_record())):
        return [
            "these tests or settings already existed or need a look, so a person has to accept "
            "the change. Undo "
            'it, or stop and report it: the person runs `gate.py seal "<reason>"`.\n'
            + "\n".join(pending)
        ]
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
            "these tests or contracts are not sealed, so QA has not handed them over. Leave them "
            'as they are, stop and report it: only a person runs `gate.py seal "<reason>"`.\n'
            + "\n".join(loose)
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


def _alias(name: str, inline: dict[str, str]) -> str:
    if name in inline:
        return inline[name]
    try:
        value = _git("config", "--get", f"alias.{name}")
    except subprocess.CalledProcessError:
        return ""
    return value[0] if value else ""


def _known_path(path: str) -> bool:
    """A file or folder of the project, deleted ones included."""
    return (ROOT / path).exists() or bool(_git("ls-files", "--", path))


def _moves_head(subcommand: str, args: list[str]) -> bool:
    if subcommand not in MOVERS:
        return False
    if subcommand not in ("checkout", "reset"):
        return True
    if "--" in args:  # what follows are paths; with none, the dashes change nothing
        if args[args.index("--") + 1 :]:
            return False
        args = args[: args.index("--")]
    if {"-b", "-B", "--orphan", "--detach"} & set(args):
        return True
    targets = [arg for arg in args if not arg.startswith("-")]
    if targets[:1] == ["HEAD"]:  # `reset HEAD file` and `checkout HEAD file` restore
        targets = targets[1:]
    return bool(targets) and not all(_known_path(target) for target in targets)


def _segments(command: str) -> list[list[str]] | None:
    """The words of each simple command; None if a quote is never closed."""
    segments: list[list[str]] = [[]]
    word: str | None = None
    quote = ""
    position = 0

    def end_word() -> None:
        nonlocal word
        if word is not None:
            segments[-1].append(word)
        word = None

    while position < len(command):
        char = command[position]
        position += 1
        if quote:
            if char == quote:
                quote = ""
            elif char == "\\" and quote == '"' and command[position : position + 1] in ('"', "\\"):
                word = f"{word or ''}{command[position]}"
                position += 1
            else:
                word = f"{word or ''}{char}"
        elif char in "\"'":
            quote, word = char, word or ""
        elif char == "\\" and command[position : position + 1] in ("'", '"', " ", ";"):
            word = f"{word or ''}{command[position]}"
            position += 1
        elif char == "#" and word is None:
            position = command.find("\n", position)
            position = len(command) if position < 0 else position
        elif char in ";&|()<>`\n" or (char in "{}" and word is None):
            end_word()
            segments.append([])
        elif char.isspace():
            end_word()
        else:
            word = f"{word or ''}{'/' if char == chr(92) else char}"
    end_word()
    return None if quote else segments


def _without_text(command: str) -> str:
    """Joins continued lines and drops text that is only data: here-documents and here-strings."""
    command = re.sub(r"[\\`]\r?\n", " ", command.replace("\r\n", "\n"))
    command = re.sub(r"@(['\"])\n.*?\n\1@", "''", command, flags=re.DOTALL)

    def drop(match: re.Match[str]) -> str:
        first = match[1]
        fed_to_a_shell = re.search(r"\b(bash|sh|zsh|pwsh|powershell)\b", first)
        return match[0] if fed_to_a_shell else first

    heredoc = r"(?m)^([^\n]*<<-?[ \t]*['\"]?(\w+)['\"]?[^\n]*)\n(?:.*\n)*?[ \t]*\2[ \t]*$"
    return re.sub(heredoc, drop, command)


def git_moves(command: str, depth: int = 0) -> list[str]:
    """The git subcommands in a shell command that would move HEAD."""
    if depth > 3:
        return []
    command = _without_text(command)
    segments = _segments(command)
    if segments is None:  # unbalanced quotes: read it as plain text
        names = "|".join(sorted(MOVERS, key=len, reverse=True))
        return re.findall(rf"\bgit\b[^;&|\n]*?\s({names})(?![-\w])", command)
    found: list[str] = []
    # Inside double quotes the shell still runs `$(...)` and backticks.
    for quoted in re.findall(r'"(?:\\.|[^"\\])*"', command):
        for inner in re.findall(r"(?<!\\)(?:\$\(([^()]*)\)|`([^`]*)`)", quoted):
            found += git_moves("".join(inner), depth + 1)
    for words in segments:
        found += _moves_of(words, depth)
    return found


def _moves_of(words: list[str], depth: int) -> list[str]:
    def program(word: str) -> str:
        return word.replace("\\", "/").rpartition("/")[2].lower().removesuffix(".exe")

    while words and "=" in words[0]:
        words = words[1:]
    if words and program(words[0]) in PREFIXES:
        runs = ({"git", "eval"} | SHELLS).__contains__
        words = words[next((i for i, w in enumerate(words) if runs(program(w))), len(words)) :]
    if not words:
        return []
    name, rest = program(words[0]), words[1:]
    if name == "eval":
        return git_moves(" ".join(rest), depth + 1)
    if name in SHELLS:
        for index, flag in enumerate(rest):
            if re.fullmatch(r"(?i)-[a-z]*c|-command|/c", flag):
                return git_moves(" ".join(rest[index + 1 :]), depth + 1)
        return []
    if name != "git":
        return []
    inline: dict[str, str] = {}
    while rest and rest[0].startswith("-"):  # global options, some with a value
        takes = rest[0] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace")
        if rest[0] == "-c" and len(rest) > 1 and rest[1].startswith("alias."):
            key, _, value = rest[1].removeprefix("alias.").partition("=")
            inline[key] = value
        rest = rest[2 if takes else 1 :]
    if not rest:
        return []
    subcommand, args = rest[0], rest[1:]
    if alias := _alias(subcommand, inline):
        if alias.startswith("!"):
            return git_moves(alias[1:], depth + 1)
        subcommand, args = alias.split()[0], alias.split()[1:] + args
    return [subcommand] if _moves_head(subcommand, args) else []


def _pending() -> list[str]:
    """What a person would have to accept now."""
    try:
        return _needs_person(*_compare(_seal_record()))
    except SealError:
        return ["the seal record, which cannot be read"]


def _hook_shell(payload: dict[str, Any]) -> int:
    """Sealing is a person's decision, and a commit ends the seal."""
    command = str(payload.get("tool_input", {}).get("command", ""))
    sealing = bool(re.search(r"gate\.py[\"']?\s+seal\b|\bmake\s+seal\b", command))
    moves = git_moves(command)
    if not sealing and not moves:
        return 0
    if payload.get("agent_id"):
        what = "seals a change to existing tests" if sealing else "commits or moves HEAD"
        _report([f"a subagent never {what}. Stop and report it."])
        return 2
    if sealing:
        question = "Accept these changes to tests or configuration?"
        files = _pending()
    elif "commit" in moves and _has_commits() and (files := _pending()):
        question = "Commit these changes to tests or configuration that nobody has accepted?"
    else:
        return 0
    reason = f"{question}\n{command}\n" + "\n".join(files)
    answer = {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason": reason,
    }
    print(json.dumps({"hookSpecificOutput": answer}))
    return 0


def _hook(command: str, payload: dict[str, Any]) -> int:
    if command == "hook-shell":
        return _hook_shell(payload)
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


def _no_commits() -> int:
    print("GATE: make your first commit, so there is something to compare.", file=sys.stderr)
    return 1


def _budget(command: str) -> float:
    """Seconds a hook gives itself: most of what `settings.json` allows it."""
    allowed = 600.0  # what Claude Code allows when nothing is said
    try:
        settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
        for entries in settings["hooks"].values():
            for entry in entries:
                for hook in entry["hooks"]:
                    if HOOK_COMMANDS.get(command, command) in hook.get("command", ""):
                        allowed = float(hook.get("timeout", allowed))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return allowed * 0.9


def _give_up(command: str, payload: dict[str, Any]) -> None:
    """Claude Code lets the action through when a hook times out, so stop before it does."""
    message = f"{command} ran out of time while running: {_step}"
    code = _finish([message], payload)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


def _guarded(command: str) -> int:
    """A hook that fails must block: any other exit code lets the action through."""
    payload: dict[str, Any] = {}
    watchdog = None
    try:
        received = json.load(sys.stdin)
        if not isinstance(received, dict):
            raise ValueError("the hook input is not an object")
        payload = received
        watchdog = threading.Timer(_budget(command), _give_up, (command, payload))
        watchdog.daemon = True
        watchdog.start()
        if command in NEEDS_COMMIT and not _has_commits():
            return _no_commits()
        return _hook(command, payload)
    except SealError as error:
        return _finish([str(error)], payload)
    except Exception as error:
        return _finish([f"{command} failed: {type(error).__name__}: {error}"], payload)
    finally:
        if watchdog:
            watchdog.cancel()


def _command(argv: list[str]) -> int:
    """What a person, or CI, runs."""
    command = argv[0] if argv else "gate"
    if command == "baseline":
        baseline("--tests" in argv)
        return 0
    if command == "seal":
        if pending := seal(" ".join(" ".join(argv[1:]).split())):
            _report(
                [
                    "nothing was sealed. These changes are more than a new test, so accepting "
                    'them needs a reason: gate.py seal "<reason>"\n' + "\n".join(pending)
                ]
            )
            return 1
        print("Sealed: tests and contracts as they are now.")
        return 0
    if command == "history" and len(argv) == 2:
        if problems := history_problems(argv[1]):
            _report(problems)
            return 1
        print("HISTORY: clean")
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


def main(argv: list[str]) -> int:
    command = argv[0] if argv else "gate"
    if command.startswith("hook-"):
        return _guarded(command)
    if command in NEEDS_COMMIT and not _has_commits():
        return _no_commits()
    try:
        return _command(argv)
    except SealError as error:
        _report([str(error)])
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
