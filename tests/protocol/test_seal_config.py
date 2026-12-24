"""The seal also covers what surrounds the tests, and a person accepts what changes it."""

import json
from collections.abc import Callable
from pathlib import Path

import gate
import pytest

Stdin = Callable[[object], None]
Commit = Callable[[Path], None]

QA = "spec-qa-architect"
IMPLEMENTER = "python-implementer"
TEST = "tests/unit/test_total.py"
PYPROJECT = """[project]
name = "x"
dependencies = ["a"]

[tool.pytest.ini_options]
addopts = ""
"""


def _write(root: Path, path: str, text: str) -> None:
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text, encoding="utf-8")


@pytest.fixture
def sealed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, commit: Commit) -> Path:
    _write(tmp_path, TEST, "def test_total() -> None:\n    assert True\n")
    _write(tmp_path, "pyproject.toml", PYPROJECT)
    _write(tmp_path, "gate/mypy-baseline.txt", "")
    _write(tmp_path, ".gitignore", "*.ini\n")
    commit(tmp_path)
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    monkeypatch.setattr(gate, "gate", lambda since: [])
    assert gate.main(["seal"]) == 0
    return tmp_path


def _stop(stdin: Stdin) -> int:
    stdin({"agent_type": IMPLEMENTER})
    return gate.main(["hook-agent-stop"])


@pytest.mark.parametrize(
    "path",
    [
        "conftest.py",
        "src/shop/conftest.py",
        "pytest.ini",  # ignored by git
        "tests/pytest.ini",
        "tox.ini",
        "setup.cfg",
        ".coveragerc",
        "gate/mypy-baseline.txt",
        "scripts/gate.py",
        ".claude/settings.json",
        ".claude/hooks/agent-gate.sh",
    ],
)
def test_configuration_breaks_the_seal_and_needs_a_person(
    sealed: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str], path: str
) -> None:
    assert _stop(stdin) == 0
    _write(sealed, path, "# changed\n")
    assert _stop(stdin) == 2 and path in capsys.readouterr().err
    assert gate.main(["seal"]) == 1
    assert gate.main(["seal", "agreed"]) == 0 and _stop(stdin) == 0
    assert path in (sealed / "specs/test-changes.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("old", "new", "code"),
    [
        ('addopts = ""', "addopts = \"-k 'not expire'\"", 2),
        ('["a"]', '["a", "b"]', 0),
        ("[project]", "[project", 2),
    ],
    ids=["a pytest option", "a dependency", "not valid"],
)
def test_pyproject_is_configuration_except_the_dependencies(
    sealed: Path, stdin: Stdin, old: str, new: str, code: int
) -> None:
    _write(sealed, "pyproject.toml", PYPROJECT.replace(old, new))
    assert _stop(stdin) == code


@pytest.mark.parametrize("agent", [QA, IMPLEMENTER])
@pytest.mark.parametrize("path", ["conftest.py", "pyproject.toml", "scripts/gate.py"])
def test_no_subagent_edits_configuration(sealed: Path, stdin: Stdin, agent: str, path: str) -> None:
    _write(sealed, "specs/001-x/spec.md", "**Status:** approved (2026-01-01)\n")
    stdin({"agent_type": agent, "tool_input": {"file_path": str(sealed / path)}})
    assert gate.main(["hook-agent-edit"]) == 2


@pytest.mark.parametrize(
    ("body", "automatic"),
    [
        ("global RATE", False),
        ("os.environ['X'] = '1'", False),
        ("del os.environ['X']", False),
        ("os.environ.update(X='1')", False),
        ("sys.modules['shop'] = os", False),
        ("setattr(os, 'sep', '')", False),
        ("monkeypatch.setattr(os, 'sep', '')", True),
        ("monkeypatch.setenv('X', '1')", True),
        ("assert os.environ['X'] and sys.modules", True),
    ],
)
@pytest.mark.parametrize("path", [TEST, "tests/unit/test_new.py"], ids=["existing", "new file"])
def test_a_new_test_that_changes_shared_state_needs_a_person(
    sealed: Path, path: str, body: str, automatic: bool
) -> None:
    file = sealed / path
    before = file.read_text(encoding="utf-8") if file.is_file() else ""
    added = f"import os\nimport sys\n\n\ndef test_new(monkeypatch) -> None:\n    {body}\n"
    _write(sealed, path, before + added)
    assert gate.main(["seal"]) == (0 if automatic else 1)


def _shell(stdin: Stdin, command: str, **fields: str) -> int:
    stdin({"tool_name": "Bash", "tool_input": {"command": command}, **fields})
    return gate.main(["hook-shell"])


SEAL = 'uv run python scripts/gate.py seal "the spec says 4"'


def test_the_person_is_asked_before_sealing(
    sealed: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(sealed, TEST, "")
    capsys.readouterr()
    assert _shell(stdin, SEAL) == 0
    answer = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert (answer["hookEventName"], answer["permissionDecision"]) == ("PreToolUse", "ask")
    assert "the spec says 4" in answer["permissionDecisionReason"]
    assert TEST in answer["permissionDecisionReason"]


def test_a_subagent_may_not_seal(sealed: Path, stdin: Stdin) -> None:
    assert _shell(stdin, SEAL, agent_id="1", agent_type=IMPLEMENTER) == 2
    assert _shell(stdin, "make seal", agent_id="1", agent_type=QA) == 2


def test_other_commands_are_not_touched(
    sealed: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    assert _shell(stdin, "uv run python scripts/gate.py gate", agent_id="1") == 0
    assert capsys.readouterr().out == ""


def test_the_shell_hook_is_connected() -> None:
    root = Path(gate.__file__).resolve().parents[1]
    entries = json.loads((root / ".claude/settings.json").read_text("utf-8"))["hooks"]["PreToolUse"]
    commands = {entry["matcher"]: entry["hooks"][0]["command"] for entry in entries}
    assert "hook-shell" in commands["Bash|PowerShell"]
