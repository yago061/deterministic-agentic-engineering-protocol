# /// script
# requires-python = ">=3.12"
# ///
"""Adds the Deterministic Agentic Engineering Protocol to a Python project.

    uv run install.py [FOLDER]          # an existing project (default: the current folder)
    uv run install.py --start PACKAGE   # this checkout of the template becomes your project

It only adds: a file that already exists is kept and reported, so you can merge it by hand.
Run it again to update: the protocol's own code (gate, hooks and guide) is replaced.
"""

import argparse
import io
import json
import keyword
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

REPO = "https://github.com/yago061/deterministic-agentic-engineering-protocol"
EXAMPLE = "shop"
DEV_TOOLS = (
    "diff-cover",
    "hypothesis",
    "import-linter",
    "mutmut",
    "mypy",
    "pytest",
    "pytest-bdd",
    "pytest-cov",
    "pytest-randomly",
    "ruff",
)
# The protocol's own code: an update replaces it. Everything else is yours once installed.
UPDATED = ("scripts", ".claude/hooks", "docs/DAEP.md")
COPIED = (".claude/agents", ".claude/hooks", "scripts", "specs/_template", "docs/DAEP.md")
ONLY_IN_THE_TEMPLATE = (
    "CLAUDE.md",
    "CHANGELOG.md",
    "LICENSE",
    "README.md",
    "README.es.md",
    "ROADMAP.md",
    "docs/01-vision.md",
    "docs/02-flows.md",
    "docs/03-architecture.md",
    "docs/DAEP.es.md",
    "docs/daep-in-5-minutes.md",
    "docs/daep-in-5-minutes.es.md",
    "docs/daep-in-5-minutes.pdf",
    "docs/daep-in-5-minutes.es.pdf",
    "install.py",
    "roadmap/plan.md",
    f"src/{EXAMPLE}",
    "specs/001-example-feature",
    "specs/002-coupons",
    "specs/003-order-limits",
    "specs/004-seal-coverage",
    "specs/005-trusted-approval",
    "specs/test-changes.md",
    "templates",
    "tests/features/coupons.feature",
    "tests/features/volume_discount.feature",
    "tests/protocol",
    "tests/step_defs/test_coupons.py",
    "tests/step_defs/test_volume_discount.py",
    "tests/unit/test_domain_coupons.py",
    "tests/unit/test_domain_invoicing.py",
)
IGNORED = (
    "__pycache__/",
    ".venv/",
    ".hypothesis/",
    "coverage.xml",
    ".coverage",
    ".coverage.*",
    "mutants/",
    ".claude/settings.local.json",
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _is_installed(project: Path) -> bool:
    """Is our gate there? Somebody else's `scripts/gate.py` is never replaced."""
    gate = project / "scripts" / "gate.py"
    return gate.is_file() and _read(gate).startswith('"""The DAEP gate')


def _copy(source: Path, target: Path, notes: list[str], *, replace: bool = False) -> None:
    """Copies a file or a folder. What is already there stays, unless `replace`."""
    if source.is_dir():
        for child in sorted(source.iterdir()):
            if child.name != "__pycache__":
                _copy(child, target / child.name, notes, replace=replace)
    elif replace or not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    elif _read(source) != _read(target):
        notes.append(f"{target.name}: yours was kept. Compare it with {source.name} in {REPO}")


def _add_lines(path: Path, lines: tuple[str, ...]) -> None:
    current = _read(path) if path.is_file() else ""
    missing = [line for line in lines if line not in current.splitlines()]
    if missing:
        separator = "\n" if current and not current.endswith("\n") else ""
        _write(path, current + separator + "\n".join(missing) + "\n")


def _merge_settings(source: Path, target: Path) -> None:
    """Adds our hooks to `settings.json` next to the ones you have."""
    settings: dict[str, Any] = json.loads(_read(target)) if target.is_file() else {}
    hooks = settings.setdefault("hooks", {})
    for event, entries in json.loads(_read(source))["hooks"].items():
        present = hooks.setdefault(event, [])
        for entry in entries:
            for hook in entry["hooks"]:
                # Our hook, maybe from an older version or under a matcher the person changed.
                same = [
                    (old["hooks"], position)
                    for old in present
                    for position, other in enumerate(old["hooks"])
                    if other.get("command") == hook["command"]
                ]
                if not same:
                    present.append({**entry, "hooks": [hook]})
                    continue
                first, position = same[0]
                first[position] = hook
                for extra, at in reversed(same[1:]):
                    del extra[at]
        present[:] = [old for old in present if old["hooks"]]
    _write(target, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")


def _layout(project: Path) -> tuple[str, str]:
    """The source folder ("src" or ".") and the main package."""
    root = "src" if (project / "src").is_dir() else "."
    skipped = {"tests", "docs", "scripts", "specs", "roadmap"}
    packages = sorted(
        path.name
        for path in (project / root).iterdir()
        if path.is_dir() and path.name not in skipped and any(path.glob("*.py"))
    )
    fallback = re.sub(r"\W", "_", project.resolve().name.lower())
    return root, packages[0] if packages else fallback


def _add_tool_settings(source: Path, project: Path, notes: list[str]) -> None:
    root, package = _layout(project)
    template = _read(source).replace("@@PACKAGE@@", package)
    if root == ".":
        template = (
            template.replace('source_roots = ["src"]', 'source_roots = ["."]')
            .replace('files = ["src"]', f'files = ["{package}"]')
            .replace('mypy_path = ["src"]', 'mypy_path = ["."]')
            .replace('source_paths = ["src/"]', f'source_paths = ["{package}/"]')
        )
    path = project / "pyproject.toml"
    current = _read(path)
    present = tomllib.loads(current).get("tool", {})
    added: list[str] = []
    for block in re.split(r"\n(?=\[)", template.strip()):
        match = re.search(r"^\[+tool\.(\w+)", block, flags=re.MULTILINE)
        name = match.group(1) if match else ""
        if name not in present:
            added.append(block.strip())
        elif f"[tool.{name}]" not in " ".join(notes) and block.strip() not in current:
            notes.append(
                f"pyproject.toml: your [tool.{name}] was kept. Compare it with "
                f"{REPO}/blob/main/templates/pyproject.toml"
            )
    if added:
        text = current.rstrip() + "\n\n" + "\n\n".join(added) + "\n"
        tomllib.loads(text)  # never leave a broken file behind
        _write(path, text)


def install(source: Path, project: Path) -> list[str]:
    """Adds the protocol from `source` to `project`. Returns what is left to do by hand."""
    notes: list[str] = []
    templates = source / "templates"
    update = _is_installed(project)
    for name in COPIED:
        _copy(source / name, project / name, notes, replace=update and name in UPDATED)
    _copy(source / "Makefile", project / "Makefile", notes)
    for name in ("01-vision.md", "02-flows.md", "03-architecture.md"):
        if not (project / "docs" / name).exists():
            _copy(templates / "docs" / name, project / "docs" / name, notes)
    if not any((project / "roadmap").glob("*.md")):
        _copy(templates / "roadmap", project / "roadmap", notes)

    claude = project / "CLAUDE.md"
    text = _read(claude) if claude.is_file() else _read(templates / "CLAUDE.md")
    if "## The protocol (DAEP)" not in text:
        _write(claude, text.rstrip() + "\n\n" + _read(templates / "protocol.md"))

    for folder in ("features", "step_defs", "unit"):
        path = project / "tests" / folder
        path.mkdir(parents=True, exist_ok=True)
        if not any(path.iterdir()):
            (path / ".gitkeep").touch()
    _merge_settings(source / ".claude/settings.json", project / ".claude/settings.json")
    _add_lines(project / ".gitignore", IGNORED)
    _add_lines(project / ".gitattributes", ("*.sh text eol=lf",))
    _add_tool_settings(templates / "pyproject.toml", project, notes)
    return notes


def start(root: Path, package: str) -> None:
    """Turns a checkout of the template into an empty project called `package`."""
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "template"
        ignore = shutil.ignore_patterns(".git", ".venv", "mutants", "__pycache__", ".*_cache")
        shutil.copytree(root, source, ignore=ignore)
        for name in ONLY_IN_THE_TEMPLATE:
            path = root / name
            shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
        _write(root / "src" / package / "__init__.py", "")
        _write(root / "src" / package / "py.typed", "")
        _write(root / "README.md", f"# {package}\n")
        pyproject = re.sub(rf"\b{EXAMPLE}\b", package, _read(root / "pyproject.toml"))
        pyproject = re.sub(r'(?m)^description = ".*"$', 'description = ""', pyproject)
        _write(root / "pyproject.toml", pyproject)
        install(source, root)


def _download() -> Path:
    with urllib.request.urlopen(f"{REPO}/archive/refs/heads/main.zip") as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    folder = Path(tempfile.mkdtemp(prefix="daep-"))
    archive.extractall(folder)
    return next(folder.iterdir())


def _dependencies(project: Path, *, update: bool) -> None:
    def uv(*args: str) -> None:
        env = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
        subprocess.run(["uv", *args], cwd=project, env=env, check=True)

    uv("add", "--quiet", "--dev", *DEV_TOOLS)
    declared = tomllib.loads(_read(project / "pyproject.toml")).get("project", {})
    if not any(re.match(r"pydantic\b(?!-)", d) for d in declared.get("dependencies", [])):
        uv("add", "--quiet", "pydantic")
    if not update:  # an update never records new debt as known
        uv("run", "--no-sync", "python", "scripts/gate.py", "baseline")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("folder", nargs="?", default=".", help="the project")
    parser.add_argument("--start", metavar="PACKAGE", help="turn this template into your project")
    parser.add_argument("--no-deps", action="store_true", help="do not run uv")
    options = parser.parse_args(argv)
    here = Path(__file__).resolve().parent

    if options.start:
        name: str = options.start
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or keyword.iskeyword(name):
            sys.exit(f"'{name}' is not a valid package name: use lowercase, digits and _.")
        dirty = subprocess.run(
            ["git", "status", "--porcelain"], cwd=here, capture_output=True, text=True, check=True
        )
        if dirty.stdout.strip():
            sys.exit("There are uncommitted changes. Commit them first, so you can undo this.")
        start(here, name)
        print("Done. Next: uv sync, fill in docs/01-vision.md and roadmap/plan.md, and commit.")
        return 0

    project = Path(options.folder).resolve()
    if not (project / ".git").exists():
        sys.exit(
            "This is not a git repository. Run `git init` and commit first: DAEP relies on it."
        )
    head = ["git", "rev-parse", "--verify", "-q", "HEAD"]
    if subprocess.run(head, cwd=project, capture_output=True).returncode != 0:
        sys.exit("This repository has no commits. Make the first commit, then install.")
    if not (project / "pyproject.toml").is_file():
        sys.exit("There is no pyproject.toml. Run `uv init` first.")
    if not options.no_deps and shutil.which("uv") is None:
        sys.exit("uv is not installed: https://docs.astral.sh/uv/")

    update = _is_installed(project)
    notes = install(here if (here / "templates").is_dir() else _download(), project)
    if not options.no_deps:
        _dependencies(project, update=update)
    print("\nDAEP updated." if update else "\nDAEP installed.")
    for note in notes:
        print(f"  - {note}")
    if update:
        print("Next: review with git diff and commit.")
        return 0
    print(
        "Next:\n"
        "  1. If some tests already fail: uv run python scripts/gate.py baseline --tests\n"
        "  2. Fill in docs/01-vision.md, docs/03-architecture.md and roadmap/plan.md\n"
        "  3. Review with git diff, commit, and open Claude Code in this folder"
    )
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    raise SystemExit(main(sys.argv[1:]))
