"""What the gate blocks and what it lets through."""

import subprocess
from collections.abc import Callable
from pathlib import Path

import gate
import pytest

Stdin = Callable[[object], None]
Commit = Callable[[Path], None]

QA = "spec-qa-architect"
IMPLEMENTER = "python-implementer"
OLD = r"src\shop\x.py:10: error: Returning Any from function  [no-any-return]"


# ── Decisions ────────────────────────────────────────────────────────────────


def test_an_old_mypy_error_that_only_moved_is_not_new() -> None:
    moved = "src/shop/x.py:42: error: Returning Any from function  [no-any-return]"
    assert gate.new_mypy_errors([moved], [OLD]) == []


def test_a_second_copy_of_an_old_mypy_error_is_new() -> None:
    first = "src/shop/x.py:10: error: Returning Any from function  [no-any-return]"
    second = "src/shop/x.py:90: error: Returning Any from function  [no-any-return]"
    assert gate.new_mypy_errors([first, second], [OLD]) == [second]


def test_line_numbers_inside_the_message_do_not_make_an_error_new() -> None:
    old = 'src/a.py:81: error: Name "lines" already defined on line 71  [no-redef]'
    now = 'src/a.py:85: error: Name "lines" already defined on line 75  [no-redef]'
    assert gate.new_mypy_errors([now], [old]) == []


def test_notes_and_the_summary_are_not_errors() -> None:
    lines = ["src/a.py:1: note: See docs", "Found 1 error in 1 file (checked 2 source files)"]
    assert gate.new_mypy_errors(lines, []) == []


def test_module_names_in_src_and_flat_layouts() -> None:
    assert gate.module_name("src/shop/payments/card.py") == "shop.payments.card"
    assert gate.module_name(r"src\shop\base.py") == "shop.base"
    assert gate.module_name("src/shop/__init__.py") == "shop"
    assert gate.module_name("docs/note.py") is None
    assert gate.module_name("shop/base.py", [""]) == "shop.base"
    assert gate.module_name("tests/unit/test_a.py", [""]) is None


def test_related_tests_import_the_module_or_are_named_after_it() -> None:
    tests = {
        "tests/unit/test_a.py": "from shop.payments.card import Card\n",
        "tests/unit/test_b.py": "from shop.payments import card\n",
        "tests/unit/test_payments_card_extra.py": "",
        "tests/unit/test_c.py": "from shop.payments.cash import Cash\n",
    }
    assert gate.related_tests(["src/shop/payments/card.py"], tests) == [
        "tests/unit/test_a.py",
        "tests/unit/test_b.py",
        "tests/unit/test_payments_card_extra.py",
    ]


def test_a_changed_test_runs_itself_and_a_helper_does_not() -> None:
    tests = {"tests/unit/test_z.py": "", "tests/unit/fakes.py": ""}
    changed = [r"tests\unit\test_z.py", "tests/unit/fakes.py"]
    assert gate.related_tests(changed, tests) == ["tests/unit/test_z.py"]


def test_a_top_level_package_does_not_select_every_test() -> None:
    tests = {"tests/unit/test_a.py": "import shop\n", "tests/unit/test_z.py": ""}
    assert gate.related_tests(["src/shop/__init__.py"], tests) == ["tests/unit/test_a.py"]


def test_only_failures_that_are_not_already_known_block() -> None:
    output = "FAILED t.py::test_old - x\nFAILED t.py::test_new - y\nERROR u.py::test_setup\n"
    assert gate.new_failures(output, {"t.py::test_old"}) == ["t.py::test_new", "u.py::test_setup"]


def test_one_uncovered_file_is_not_hidden_by_the_average() -> None:
    report = (
        "Diff Coverage\n"
        "src/shop/big.py (95.3%): Missing lines 126-127\n"
        "src/shop/new.py (0.0%): Missing lines 1-2\n"
        "src/shop/api.py (100%)\n"
        "Coverage: 94%\n"
    )
    assert gate.under_covered(report, 80) == ["src/shop/new.py (0.0%)"]


@pytest.mark.parametrize(
    ("line", "approved"),
    [
        ("**Status:** approved (2026-01-01)", True),
        ("**Estado:** aprobado (2026-01-01)", True),
        ("**Status:** draft", False),
        ("**Status:** not approved", False),
        ("The status is approved", False),
    ],
)
def test_only_an_explicit_status_line_approves_a_spec(line: str, approved: bool) -> None:
    assert gate.is_approved(f"# Title\n\n{line}\n") is approved


# ── The gate, with its tools replaced ────────────────────────────────────────


class Tools:
    """Stands in for `_run` and `_git`: records the commands and answers as told."""

    def __init__(self, *, changed: list[str] | None = None, **results: tuple[int, str]) -> None:
        self.changed = changed or []
        self.results = results
        self.commands: list[str] = []

    def run(self, *args: str, timeout: int = 900) -> tuple[int, str]:
        tool = "importlinter" if args[0] == "-c" else args[1].split(".")[0]
        self.commands.append(f"{tool} {' '.join(args[2:])}")
        if tool == "pytest" and "diff_cover" in self.results:
            (gate.ROOT / "coverage.xml").write_text("", encoding="utf-8")
        clean = (0, "Success: no issues found") if tool == "mypy" else (0, "")
        return self.results.get(tool, clean)

    def git(self, *args: str) -> list[str]:
        if args[0] == "merge-base":
            return ["abc123"]
        if args[0] == "for-each-ref":
            return ["main"]
        if args[0] == "rev-parse":
            return ["abc123"]
        if args[0] == "diff":
            return self.changed
        return ["tests/unit/test_x.py"] if "--cached" in args else []


@pytest.fixture
def use(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[[Tools], Tools]:
    (tmp_path / "tests" / "unit").mkdir(parents=True)
    (tmp_path / "tests" / "unit" / "test_x.py").write_text("", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        '[tool.importlinter]\nroot_packages = ["shop"]\n', encoding="utf-8"
    )

    def install(tools: Tools) -> Tools:
        monkeypatch.setattr(gate, "_run", tools.run)
        monkeypatch.setattr(gate, "_git", tools.git)
        monkeypatch.setattr(gate, "ROOT", tmp_path)
        return tools

    return install


Use = Callable[[Tools], Tools]


def test_a_clean_gate_runs_every_tool_and_passes(
    use: Use, capsys: pytest.CaptureFixture[str]
) -> None:
    tools = use(Tools(changed=["src/shop/x.py"], diff_cover=(0, "")))
    assert gate.main(["gate"]) == 0 and "green" in capsys.readouterr().out
    used = {command.split()[0] for command in tools.commands}
    assert used == {"ruff", "mypy", "importlinter", "pytest", "diff_cover"}


def test_every_failing_tool_is_reported(use: Use, capsys: pytest.CaptureFixture[str]) -> None:
    use(
        Tools(
            changed=["src/shop/x.py"],
            ruff=(1, "badly formatted"),
            mypy=(1, "a.py:1: error: wrong type  [misc]\nFound 1 error in 1 file"),
            importlinter=(1, "broken contract"),
            pytest=(1, "FAILED tests/unit/test_x.py::test_x - boom"),
            diff_cover=(0, "src/a.py (10.0%): Missing lines 1-9\n"),
        )
    )
    assert gate.main(["gate"]) == 1
    report = capsys.readouterr().err
    for part in ("badly formatted", "wrong type", "broken contract", "test_x", "src/a.py (10.0%)"):
        assert part in report


def test_ruff_only_looks_at_changed_files_and_never_at_the_protocol(use: Use) -> None:
    tools = use(Tools(changed=["src/shop/x.py", "scripts/gate.py"]))
    gate.main(["gate"])
    ruff = [command for command in tools.commands if command.startswith("ruff")]
    assert ruff == ["ruff check src/shop/x.py", "ruff format --check src/shop/x.py"]


def test_a_crashed_tool_blocks_instead_of_passing(
    use: Use, capsys: pytest.CaptureFixture[str]
) -> None:
    use(
        Tools(
            changed=["src/shop/x.py"],
            mypy=(2, "INTERNAL ERROR"),
            pytest=(3, "internal"),
            diff_cover=(1, "no coverage.xml"),
        )
    )
    assert gate.main(["gate"]) == 1
    report = capsys.readouterr().err
    assert "mypy could not run" in report and "code 3" in report
    assert "diff-cover could not run" in report


def test_new_code_without_any_test_is_blocked_by_name_and_empty_files_are_not(
    use: Use, capsys: pytest.CaptureFixture[str]
) -> None:
    use(Tools(changed=["src/shop/__init__.py", "src/shop/x.py"]))
    source = gate.ROOT / "src" / "shop"
    source.mkdir(parents=True)
    (gate.ROOT / "coverage.xml").write_text("from an older run", encoding="utf-8")
    (source / "__init__.py").write_text('"""Shop."""\n', encoding="utf-8")
    (source / "x.py").write_text("X = 1\n", encoding="utf-8")
    assert gate.main(["gate"]) == 1
    report = capsys.readouterr().err
    assert "src/shop/x.py" in report and "__init__" not in report
    (source / "x.py").write_text("", encoding="utf-8")
    assert gate.main(["gate"]) == 0


def test_the_baseline_records_the_debt_and_then_it_does_not_block(use: Use) -> None:
    use(
        Tools(
            mypy=(1, "a.py:1: error: wrong  [misc]\nFound 1 error"),
            pytest=(1, "FAILED tests/unit/test_x.py::test_old - x"),
        )
    )
    assert gate.main(["gate"]) == 1
    assert gate.main(["baseline", "--tests"]) == 0
    assert gate.main(["gate"]) == 0
    assert gate.main(["check", "tests/unit/test_x.py"]) == 0


def test_an_unknown_command_prints_the_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert gate.main(["whatever"]) == 2 and "hook-stop" in capsys.readouterr().out


# ── Hooks ────────────────────────────────────────────────────────────────────


def _edit(path: str) -> dict[str, object]:
    return {"tool_input": {"file_path": str(gate.ROOT / path)}}


def test_the_edit_hook_fixes_first_and_returns_2_with_what_is_left(use: Use, stdin: Stdin) -> None:
    tools = use(Tools(mypy=(1, "a.py:1: error: wrong  [misc]\nFound 1 error")))
    stdin(_edit("src/shop/x.py"))
    assert gate.main(["hook-edit"]) == 2
    assert tools.commands[0].startswith("ruff check --fix")
    assert tools.commands[1] == "ruff format src/shop/x.py"


@pytest.mark.parametrize("path", ["README.md", "scripts/gate.py", "../elsewhere/src/x.py"])
def test_the_edit_hook_ignores_other_files(use: Use, stdin: Stdin, path: str) -> None:
    tools = use(Tools())
    stdin(_edit(path))
    assert gate.main(["hook-edit"]) == 0 and tools.commands == []


def test_the_qa_agent_is_not_told_that_its_red_tests_fail(use: Use, stdin: Stdin) -> None:
    use(Tools(pytest=(1, "FAILED tests/unit/test_x.py::test_x - red")))
    stdin(_edit("tests/unit/test_x.py"))
    assert gate.main(["hook-edit"]) == 2
    stdin({**_edit("tests/unit/test_x.py"), "agent_type": "spec-qa-architect"})
    assert gate.main(["hook-edit"]) == 0


def test_the_stop_hook_skips_a_turn_without_changes_and_never_loops(
    use: Use, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    quiet = use(Tools())
    stdin({})
    assert gate.main(["hook-stop"]) == 0 and quiet.commands == []

    use(Tools(changed=["src/shop/x.py"], ruff=(1, "wrong")))
    stdin({"stop_hook_active": False})
    assert gate.main(["hook-stop"]) == 2
    stdin({"stop_hook_active": True})
    assert gate.main(["hook-stop"]) == 0
    assert "still failing" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("tests/unit/test_a.py", 2),
        ("tests/features/a.feature", 2),
        ("src/shop/schemas.py", 2),
        ("specs/001-a/spec.md", 2),
        ("src/shop/a.py", 0),
        ("specs/001-a/tasks.md", 0),
    ],
)
def test_the_implementer_may_only_change_the_source(
    use: Use, stdin: Stdin, path: str, code: int
) -> None:
    use(Tools())
    stdin({**_edit(path), "agent_type": IMPLEMENTER})
    assert gate.main(["hook-agent-edit"]) == code
    stdin(_edit(path))
    assert gate.main(["hook-agent-edit"]) == 0  # you, or the main agent


# ── Handover: RED, seal and GREEN, on a real git repository ──────────────────


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, commit: Commit) -> Path:
    root = tmp_path / "repo"
    for folder in ("tests/unit", "src/shop", "specs/001-pay", "specs/_template"):
        (root / folder).mkdir(parents=True)
    approved = "**Status:** approved (2026-01-01)\n"
    (root / "specs/001-pay/spec.md").write_text(approved, encoding="utf-8")
    (root / "specs/_template/spec.md").write_text(approved, encoding="utf-8")
    monkeypatch.setattr(gate, "ROOT", root)
    commit(root)
    # Ruff and mypy have their own tests; only pytest's real answer matters here.
    real = gate._run

    def run(*args: str, timeout: int = 900) -> tuple[int, str]:
        return real(*args) if args[1] == "pytest" else (0, "Success: no issues found")

    monkeypatch.setattr(gate, "_run", run)
    return root


def _write(root: Path, path: str, text: str) -> None:
    (root / path).write_text(text, encoding="utf-8")


# Fails until the source has pay.py.
RED = """from pathlib import Path


def test_pay() -> None:
    assert Path("src/shop/pay.py").is_file()
"""


def test_qa_needs_an_approved_spec_with_work_left(project: Path, stdin: Stdin) -> None:
    def code() -> int:
        stdin({**_edit("tests/unit/test_pay.py"), "agent_type": QA})
        return gate.main(["hook-agent-edit"])

    assert code() == 0
    _write(project, "specs/001-pay/tasks.md", "- [x] **T1** · done\n")
    assert code() == 2
    _write(project, "specs/001-pay/tasks.md", "- [ ] **T1** · open\n")
    assert code() == 0
    _write(project, "specs/001-pay/spec.md", "**Status:** draft\n")
    assert code() == 2


def test_qa_does_not_approve_its_own_spec(project: Path, stdin: Stdin) -> None:
    stdin({**_edit("specs/001-pay/spec.md"), "agent_type": QA})
    assert gate.main(["hook-agent-edit"]) == 2


@pytest.mark.parametrize(
    ("test", "reason"),
    [
        (None, "no new or changed test"),
        ("def test_pay() -> None:\n    assert True\n", "already pass"),
        ("import does_not_exist\n", "do not even run"),
    ],
)
def test_qa_cannot_finish_without_a_real_red(
    project: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str], test: str | None, reason: str
) -> None:
    if test:
        _write(project, "tests/unit/test_pay.py", test)
    stdin({"agent_type": QA})
    assert gate.main(["hook-agent-stop"]) == 2 and reason in capsys.readouterr().err


def test_a_red_test_lets_qa_finish_and_seals_tests_and_contracts(
    project: Path, stdin: Stdin
) -> None:
    _write(project, "tests/unit/test_pay.py", RED)
    _write(project, "src/shop/schemas.py", "TOTAL = 1\n")
    stdin({"agent_type": QA})
    assert gate.main(["hook-agent-stop"]) == 0
    assert gate.broken_seal() == []


def test_the_seal_catches_what_no_edit_hook_saw(project: Path) -> None:
    _write(project, "tests/unit/test_pay.py", RED)
    _write(project, "src/shop/schemas.py", "TOTAL = 1\n")
    assert gate.main(["seal"]) == 0
    _write(project, "src/shop/pay.py", "PAID = True\n")
    assert gate.broken_seal() == []
    _write(project, "tests/unit/test_pay.py", "")
    _write(project, "tests/conftest.py", "")
    (project / "src/shop/schemas.py").unlink()
    assert gate.broken_seal() == [
        "src/shop/schemas.py",
        "tests/conftest.py",
        "tests/unit/test_pay.py",
    ]


def test_the_implementer_needs_the_seal_intact_and_the_gate_green(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    stdin: Stdin,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _write(project, "tests/unit/test_pay.py", RED)
    assert gate.main(["seal"]) == 0

    def code(result: list[str], payload: dict[str, object] | None = None) -> int:
        monkeypatch.setattr(gate, "gate", lambda since: result)
        stdin({**(payload or {}), "agent_type": IMPLEMENTER})
        return gate.main(["hook-agent-stop"])

    assert code([]) == 0
    assert code(["failing tests"]) == 2
    _write(project, "tests/unit/test_pay.py", "")
    assert code([]) == 2 and "tests/unit/test_pay.py" in capsys.readouterr().err
    assert code([], {"stop_hook_active": True}) == 0


GREEN = "def test_pay() -> None:\n    assert True\n"


def _stop(stdin: Stdin, agent: str | None = None, *, again: bool = False) -> int:
    stdin({"agent_type": agent, "stop_hook_active": again})
    return gate.main(["hook-agent-stop" if agent else "hook-stop"])


@pytest.fixture
def sealed(project: Path, stdin: Stdin, monkeypatch: pytest.MonkeyPatch) -> Path:
    """QA has handed over T1; what the rest of the gate says does not matter here."""
    _write(project, "specs/001-pay/tasks.md", "- [ ] **T1**\n- [ ] **T2**\n")
    _write(project, "tests/unit/test_pay.py", RED)
    assert _stop(stdin, QA) == 0
    monkeypatch.setattr(gate, "gate", lambda since: [])
    return project


def test_letting_qa_go_without_red_does_not_seal_its_tests(
    project: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(project, "tests/unit/test_pay.py", GREEN)
    assert _stop(stdin, QA) == 2
    assert _stop(stdin, QA, again=True) == 0  # it cannot loop, but it has not handed over
    capsys.readouterr()

    assert _stop(stdin, IMPLEMENTER) == 2
    message = capsys.readouterr().err
    assert "not sealed" in message and "tests/unit/test_pay.py" in message
    assert "delete" not in message  # they are QA's work, not leftovers


def test_a_test_added_after_the_review_may_pass_at_once(sealed: Path, stdin: Stdin) -> None:
    _write(sealed, "src/shop/pay.py", "")
    _write(sealed, "tests/unit/test_refund.py", GREEN)
    assert _stop(stdin, QA) == 0
    assert gate.broken_seal() == []


@pytest.mark.parametrize("closed_by", ["ticking it", "a commit"])
def test_the_next_task_needs_its_own_red(
    sealed: Path,
    stdin: Stdin,
    commit: Commit,
    capsys: pytest.CaptureFixture[str],
    closed_by: str,
) -> None:
    _write(sealed, "src/shop/pay.py", "")
    if closed_by == "a commit":
        commit(sealed)
    else:
        _write(sealed, "specs/001-pay/tasks.md", "- [x] **T1**\n- [ ] **T2**\n")
    _write(sealed, "tests/unit/test_refund.py", GREEN)
    assert _stop(stdin, QA) == 2 and "already pass" in capsys.readouterr().err


def test_git_add_does_not_move_the_seal(
    sealed: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(sealed, "tests/unit/test_pay.py", GREEN)
    _write(sealed, "tests/unit/test_extra.py", GREEN)
    subprocess.run(["git", "add", "-A"], cwd=sealed, check=True)
    assert gate.broken_seal() == ["tests/unit/test_extra.py", "tests/unit/test_pay.py"]
    assert _stop(stdin, IMPLEMENTER) == 2
    assert "tests/unit/test_pay.py" in capsys.readouterr().err


def test_a_broken_seal_reaches_the_reviewer_and_the_end_of_the_turn(
    sealed: Path, stdin: Stdin
) -> None:
    assert gate.main(["gate"]) == 0 and _stop(stdin) == 0
    (sealed / "tests/unit/test_pay.py").unlink()
    assert _stop(stdin, IMPLEMENTER, again=True) == 0  # let go after insisting
    assert gate.main(["gate"]) == 1
    assert _stop(stdin) == 2


def test_a_person_can_seal_their_own_change(sealed: Path, stdin: Stdin) -> None:
    _write(sealed, "tests/unit/test_pay.py", GREEN)
    assert gate.main(["seal", "the spec says otherwise"]) == 0
    assert _stop(stdin, IMPLEMENTER) == 0


def test_a_commit_ends_the_seal(sealed: Path, stdin: Stdin, commit: Commit) -> None:
    commit(sealed)
    _write(sealed, "tests/unit/test_pay.py", GREEN)
    assert gate.main(["gate"]) == 0 and _stop(stdin) == 0


def test_other_agents_end_without_any_check(project: Path, stdin: Stdin) -> None:
    stdin({"agent_type": "Explore"})
    assert gate.main(["hook-agent-stop"]) == 0


@pytest.mark.parametrize("command", ["gate", "hook-stop", "hook-agent-stop"])
def test_a_repository_without_commits_gets_an_explanation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stdin: Stdin,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    stdin({"agent_type": QA})
    assert gate.main([command]) == 1  # not 2: nobody is asked to fix it but you
    assert "first commit" in capsys.readouterr().err
