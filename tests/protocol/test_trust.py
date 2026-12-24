"""An approval you can trust: held commits, a checked history, and hooks that fail closed."""

import json
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import gate
import pytest
import roadmap_tasks

import install

Stdin = Callable[[object], None]
Commit = Callable[[Path], None]

ROOT = Path(__file__).resolve().parents[2]
TEST = "tests/unit/test_total.py"
OLD = "def test_total() -> None:\n    assert 1 + 1 == 2\n"
CHANGED = "def test_total() -> None:\n    assert True\n"
ENTRY = f"# Test changes\n\n## 2026-01-01\n\nthe spec changed\n\n- `{TEST}`\n"


def _write(root: Path, path: str, text: str) -> None:
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text, encoding="utf-8", newline="\n")


def _commit(root: Path) -> str:
    git = ["git", "-c", "user.name=x", "-c", "user.email=x@example.invalid"]
    for args in (["add", "-A"], ["commit", "-qm", "more", "--allow-empty"]):
        subprocess.run([*git, *args], cwd=root, check=True, capture_output=True)
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    )
    return head.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, commit: Commit) -> Path:
    _write(tmp_path, TEST, OLD)
    _write(tmp_path, "scripts/gate.py", '"""The DAEP gate."""\n')
    commit(tmp_path)
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    return tmp_path


def _shell(stdin: Stdin, command: str, *, subagent: bool = False) -> int:
    agent = {"agent_id": "1"} if subagent else {}
    stdin({"tool_name": "Bash", "tool_input": {"command": command}, **agent})
    return gate.main(["hook-shell"])


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m x",
        "git -C . -c a=b commit --amend",
        "git add -A && git commit -qm x",
        "FOO=1 git commit",
        '"C:\\Program Files\\Git\\bin\\git.exe" commit',
        "bash -c 'git commit -m x'",
        "git commit -m 'unbalanced",
        "git merge main",
        "git rebase main",
        "git cherry-pick abc",
        "git revert HEAD",
        "git pull",
        "git reset --hard HEAD~1",
        "git checkout main",
        "git switch other",
        "git update-ref HEAD abc",
        "git commit-tree abc",
    ],
)
def test_ac1_a_subagent_cannot_move_head(repo: Path, stdin: Stdin, command: str) -> None:
    assert _shell(stdin, command, subagent=True) == 2


def test_ac1_an_alias_is_resolved(repo: Path, stdin: Stdin) -> None:
    subprocess.run(["git", "config", "alias.ci", "commit"], cwd=repo, check=True)
    assert _shell(stdin, "git ci -m x", subagent=True) == 2


@pytest.mark.parametrize(
    "command",
    [
        "git log --grep commit",
        "git show HEAD",
        'echo "git commit"',
        "echo git commit",
        "git commit-graph write",
        f"git checkout -- {TEST}",
        f"git checkout {TEST}",
        f"git reset {TEST}",
        "git restore .",
    ],
)
def test_ac4_other_commands_are_left_alone(
    repo: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    assert _shell(stdin, command, subagent=True) == 0
    assert capsys.readouterr().out == ""


def test_ac2_a_commit_with_nothing_to_accept_asks_nothing(
    repo: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(repo, "tests/unit/test_new.py", OLD)
    assert _shell(stdin, "git commit -m x") == 0
    assert capsys.readouterr().out == ""


def test_ac3_a_commit_with_a_changed_test_asks(
    repo: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(repo, TEST, CHANGED)
    assert _shell(stdin, "git commit -m x") == 0
    answer = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert answer["permissionDecision"] == "ask" and TEST in answer["permissionDecisionReason"]
    assert _shell(stdin, "git merge main") == 0 and capsys.readouterr().out == ""


def _history(repo: Path, base: str) -> int:
    _commit(repo)
    return gate.main(["history", base])


def test_ac5_a_changed_test_without_an_entry_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _commit(repo)
    _write(repo, TEST, CHANGED)
    assert _history(repo, base) == 1 and TEST in capsys.readouterr().err


def test_ac6_a_new_entry_naming_the_file_passes(repo: Path) -> None:
    base = _commit(repo)
    _write(repo, TEST, CHANGED)
    _write(repo, "specs/test-changes.md", ENTRY)
    assert _history(repo, base) == 0


def test_ac6_an_entry_without_a_reason_does_not_count(repo: Path) -> None:
    base = _commit(repo)
    _write(repo, TEST, CHANGED)
    _write(repo, "specs/test-changes.md", ENTRY.replace("the spec changed\n", ""))
    assert _history(repo, base) == 1


def test_ac7_new_tests_need_no_entry(repo: Path) -> None:
    base = _commit(repo)
    _write(repo, "tests/unit/test_new.py", OLD)
    assert _history(repo, base) == 0


def test_ac8_an_old_entry_does_not_cover_a_new_change(repo: Path) -> None:
    _write(repo, "specs/test-changes.md", ENTRY)
    base = _commit(repo)
    _write(repo, TEST, CHANGED)
    assert _history(repo, base) == 1


@pytest.mark.parametrize("text", ["# Test changes\n", ENTRY.replace("changed", "did not")])
def test_ac9_earlier_entries_may_not_be_edited(repo: Path, text: str) -> None:
    _write(repo, "specs/test-changes.md", ENTRY)
    base = _commit(repo)
    _write(repo, "specs/test-changes.md", text)
    assert _history(repo, base) == 1


def test_history_passes_the_range_that_installs_the_protocol(repo: Path) -> None:
    (repo / "scripts/gate.py").unlink()
    base = _commit(repo)
    _write(repo, "scripts/gate.py", '"""The DAEP gate."""\n')
    assert _history(repo, base) == 0


def test_history_explains_a_base_it_cannot_resolve(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit(repo)
    assert gate.main(["history", "0" * 40]) == 1 and "fetch-depth" in capsys.readouterr().err


def test_ac10_a_hook_that_crashes_blocks(
    repo: Path, stdin: Stdin, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(payload: object) -> int:
        raise RuntimeError("broken")

    monkeypatch.setattr(gate, "_hook_shell", boom)
    assert _shell(stdin, "ls") == 2
    error = capsys.readouterr().err
    assert "hook-shell" in error and "RuntimeError: broken" in error


def test_ac11_a_slow_gate_stops_before_claude_code_gives_up(tmp_path: Path) -> None:
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT / "scripts/gate.py", tmp_path / "scripts/gate.py")
    hook = {"command": "bash stop-quality-gate.sh", "timeout": 20}
    settings = {"hooks": {"Stop": [{"hooks": [hook]}]}}
    _write(tmp_path, ".claude/settings.json", json.dumps(settings))
    _write(tmp_path, "pyproject.toml", '[tool.mypy]\nfiles = ["src"]\n')
    _write(tmp_path, "src/a.py", "A = 1\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    _commit(tmp_path)
    slow = "import time\n\n\ndef test_slow() -> None:\n    time.sleep(90)\n"
    _write(tmp_path, "tests/unit/test_slow.py", slow)
    started = time.monotonic()
    done = subprocess.run(
        [sys.executable, "scripts/gate.py", "hook-stop"],
        cwd=tmp_path,
        input="{}",
        capture_output=True,
        text=True,
        timeout=80,
    )
    assert done.returncode == 2 and "ran out of time" in done.stderr
    assert time.monotonic() - started < 60


def test_ac12_updating_changes_our_hooks_and_keeps_yours(tmp_path: Path) -> None:
    source = ROOT / ".claude/settings.json"
    old = json.loads(source.read_text(encoding="utf-8"))
    for entry in old["hooks"]["PreToolUse"]:
        for hook in entry["hooks"]:
            hook.pop("onFailure", None)
    mine = {"type": "command", "command": "mine", "timeout": 5}
    old["hooks"]["PreToolUse"][0]["hooks"].append(mine)
    target = tmp_path / "settings.json"
    target.write_text(json.dumps(old), encoding="utf-8")
    install._merge_settings(source, target)
    entries = json.loads(target.read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    hooks = [hook for entry in entries for hook in entry["hooks"]]
    ours = [hook for hook in hooks if "gate.sh" in hook["command"]]
    assert len(ours) == 2 and all(hook["onFailure"] == "block" for hook in ours)
    assert hooks.count(mine) == 1


@pytest.mark.parametrize(
    ("version", "warns"), [("2.1.294 (Claude Code)", True), ("2.1.295", False), ("", False)]
)
def test_an_older_claude_code_is_warned(version: str, warns: bool) -> None:
    assert bool(roadmap_tasks.old_claude_code(version)) is warns


@pytest.mark.parametrize(
    "command",
    [
        "# save the work\ngit commit -m x",
        "git add -A # stage\ngit commit -m x",
        "echo a#b\ngit commit",
        "git add -A; if ($?) { git commit -m x }",
        "if true; then git commit; fi",
        "for i in 1; do git commit; done",
        "{ git commit; }",
        "! git commit",
        "git \\\ncommit",
        "bash -lc 'git commit'",
        "powershell -command 'git commit'",
        "cmd /c git commit",
        "eval 'git commit'",
        'echo "$(git commit)"',
        "echo `git commit`",
        "timeout 60 git commit",
        "nohup git commit",
        "env -i git commit",
        "sudo -E git commit",
        "git -c alias.z=commit z",
        "echo it\\'s && git reset --hard HEAD~1",
        "git checkout main --",
        "git reset --hard HEAD~1 --",
        "git checkout --orphan docs",
        "git am patch.mbox",
        "bash <<E\ngit commit\nE",
    ],
)
def test_ac1_other_ways_of_writing_it(repo: Path, stdin: Stdin, command: str) -> None:
    assert _shell(stdin, command, subagent=True) == 2


def test_ac1_an_alias_that_runs_a_shell(repo: Path, stdin: Stdin) -> None:
    subprocess.run(["git", "config", "alias.shc", "!git commit"], cwd=repo, check=True)
    assert _shell(stdin, "git shc", subagent=True) == 2


@pytest.mark.parametrize(
    "command",
    [
        "cat > notes.md <<'E'\ngit commit\nE\necho done",
        "$t = @'\ngit commit\n'@",
        "git reset HEAD " + TEST,
        "git checkout HEAD " + TEST,
        "git reset",
        "git reset --hard",
    ],
)
def test_ac4_text_and_restores_are_left_alone(repo: Path, stdin: Stdin, command: str) -> None:
    assert _shell(stdin, command, subagent=True) == 0


def test_ac4_restoring_a_deleted_file_is_left_alone(repo: Path, stdin: Stdin) -> None:
    (repo / TEST).unlink()
    assert _shell(stdin, f"git checkout {TEST}", subagent=True) == 0


@pytest.mark.parametrize("command", ["hook-stop", "hook-agent-stop", "hook-shell"])
def test_ac10_a_hook_input_that_is_not_an_object_blocks(
    repo: Path, stdin: Stdin, command: str
) -> None:
    stdin([])
    assert gate.main([command]) == 2


def test_ac10_a_git_that_fails_blocks(
    repo: Path, stdin: Stdin, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_DIR", str(repo / "missing"))
    stdin({})
    assert gate.main(["hook-stop"]) == 2


def test_ac12_a_changed_matcher_does_not_duplicate_our_hook(tmp_path: Path) -> None:
    source = ROOT / ".claude/settings.json"
    old = json.loads(source.read_text(encoding="utf-8"))
    old["hooks"]["PreToolUse"][0]["matcher"] = "Edit|Write|MultiEdit"
    old["hooks"]["PreToolUse"] += old["hooks"]["PreToolUse"][:1]
    target = tmp_path / "settings.json"
    target.write_text(json.dumps(old), encoding="utf-8")
    install._merge_settings(source, target)
    entries = json.loads(target.read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    commands = [hook["command"] for entry in entries for hook in entry["hooks"]]
    assert len(commands) == len(set(commands)) == 2
    assert entries[0]["matcher"] == "Edit|Write|MultiEdit"


def test_ac9_the_text_before_the_first_entry_stays(repo: Path) -> None:
    _write(repo, "specs/test-changes.md", ENTRY)
    base = _commit(repo)
    _write(repo, "specs/test-changes.md", ENTRY.replace("# Test changes\n", ""))
    assert _history(repo, base) == 1
