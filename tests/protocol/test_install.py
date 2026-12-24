"""The protocol goes into an existing project without overwriting anything."""

import json
import shutil
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

import install

ROOT = Path(__file__).resolve().parents[2]
Commit = Callable[[Path], None]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


@pytest.fixture
def project(tmp_path: Path, commit: Commit) -> Path:
    root = tmp_path / "library"
    (root / "src" / "library").mkdir(parents=True)
    (root / "src" / "library" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pyproject.toml").write_text(
        '[project]\nname = "library"\nversion = "1"\n\n[tool.ruff]\nline-length = 79\n',
        encoding="utf-8",
    )
    commit(root)
    return root


def test_an_existing_project_gets_the_whole_protocol(project: Path) -> None:
    install.install(ROOT, project)
    for name in (
        ".claude/agents/python-implementer.md",
        ".claude/hooks/agent-gate.sh",
        "scripts/gate.py",
        "specs/_template/spec.md",
        "docs/DAEP.md",
        "docs/01-vision.md",
        "roadmap/plan.md",
        "tests/features",
        "tests/unit",
    ):
        assert (project / name).exists(), name
    assert "spec-qa-architect" in _read(project / "CLAUDE.md")
    assert not (project / "tests" / "protocol").exists()
    assert not (project / "src" / "shop").exists()


def test_the_settings_name_the_package_and_respect_what_was_there(project: Path) -> None:
    notes = install.install(ROOT, project)
    tool = tomllib.loads(_read(project / "pyproject.toml"))["tool"]
    assert tool["ruff"] == {"line-length": 79}
    assert tool["importlinter"]["root_packages"] == ["library"]
    assert tool["daep"]["source_roots"] == ["src"] and tool["mypy"]["strict"] is True
    assert any("[tool.ruff]" in note for note in notes)


def test_a_flat_layout_is_detected(project: Path) -> None:
    shutil.move(project / "src" / "library", project / "library")
    (project / "src").rmdir()
    install.install(ROOT, project)
    tool = tomllib.loads(_read(project / "pyproject.toml"))["tool"]
    assert tool["daep"]["source_roots"] == ["."] and tool["mypy"]["files"] == ["library"]
    assert tool["mutmut"]["source_paths"] == ["library/"]


def test_your_files_are_kept_and_reported(project: Path) -> None:
    (project / "Makefile").write_text("all:\n", encoding="utf-8")
    (project / "CLAUDE.md").write_text("# Mine\n", encoding="utf-8")
    notes = install.install(ROOT, project)
    assert _read(project / "Makefile") == "all:\n"
    assert any("Makefile" in note for note in notes)
    text = _read(project / "CLAUDE.md")
    assert text.startswith("# Mine\n") and "spec-qa-architect" in text


def test_your_hooks_stay_next_to_the_new_ones(project: Path) -> None:
    mine = {"matcher": "Bash", "hooks": [{"type": "command", "command": "mine"}]}
    settings = {"model": "opus", "hooks": {"PostToolUse": [mine]}}
    (project / ".claude").mkdir()
    (project / ".claude" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    install.install(ROOT, project)
    merged = json.loads(_read(project / ".claude" / "settings.json"))
    assert merged["model"] == "opus" and merged["hooks"]["PostToolUse"][0] == mine
    assert len(merged["hooks"]["PostToolUse"]) == 2
    assert {"SessionStart", "PreToolUse", "SubagentStop", "Stop"} < set(merged["hooks"])


def test_installing_twice_changes_nothing(project: Path) -> None:
    def snapshot() -> dict[str, bytes]:
        files = (p for p in project.rglob("*") if p.is_file() and ".git" not in p.parts)
        return {str(p): p.read_bytes() for p in files}

    install.install(ROOT, project)
    before = snapshot()
    install.install(ROOT, project)
    assert snapshot() == before


@pytest.mark.parametrize("missing", [".git", "pyproject.toml"])
def test_it_stops_before_writing_if_the_project_is_not_ready(project: Path, missing: str) -> None:
    (project / missing).rename(project.parent / "moved")
    with pytest.raises(SystemExit):
        install.main([str(project), "--no-deps"])
    assert not (project / ".claude").exists()


def test_the_template_becomes_a_new_project(tmp_path: Path) -> None:
    root = tmp_path / "copy"
    ignore = shutil.ignore_patterns(".git", ".venv", "mutants", "__pycache__", ".*_cache", "*.zip")
    shutil.copytree(ROOT, root, ignore=ignore)
    install.start(root, "library")
    left = {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}
    assert "src/library/__init__.py" in left and "docs/DAEP.md" in left
    assert not {name for name in left if "shop" in name or name.startswith("templates/")}
    assert not left & {"install.py", "LICENSE"}
    examples = {name for name in left if name.startswith(("specs/", "tests/"))}
    assert {n for n in examples if "/_template/" not in n and not n.endswith("/.gitkeep")} == set()
    for name in ("pyproject.toml", "CLAUDE.md", "README.md", "roadmap/plan.md"):
        text = _read(root / name).lower()
        assert "shop" not in text and "@@" not in text, name


@pytest.mark.parametrize("name", ["My-Package", "Upper", "1st", "class"])
def test_an_invalid_package_name_is_refused(name: str) -> None:
    with pytest.raises(SystemExit):
        install.main(["--start", name])


def test_a_project_without_commits_is_refused(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    with pytest.raises(SystemExit, match="commit"):
        install.main([str(tmp_path), "--no-deps"])
    assert not (tmp_path / ".claude").exists()


def test_running_it_again_replaces_the_old_gate_and_keeps_your_files(project: Path) -> None:
    install.install(ROOT, project)
    gate = project / "scripts" / "gate.py"
    gate.write_text('"""The DAEP gate: an older one."""\n', encoding="utf-8")
    agent = project / ".claude" / "agents" / "python-implementer.md"
    agent.write_text("mine\n", encoding="utf-8")
    install.install(ROOT, project)
    assert _read(gate) == _read(ROOT / "scripts" / "gate.py")
    assert _read(agent) == "mine\n"


def test_a_gate_that_is_not_ours_is_kept(project: Path) -> None:
    (project / "scripts").mkdir()
    (project / "scripts" / "gate.py").write_text("print('mine')\n", encoding="utf-8")
    notes = install.install(ROOT, project)
    assert _read(project / "scripts" / "gate.py") == "print('mine')\n"
    assert any("gate.py" in note for note in notes)
