"""The seal: new tests go in on their own, and changing an old one needs a person and a reason.

Everything runs through the commands and the hooks, on a real git repository.
"""

import json
import shutil
import subprocess
from collections.abc import Callable
from datetime import date
from pathlib import Path

import gate
import pytest

Stdin = Callable[[object], None]

QA = "spec-qa-architect"
IMPLEMENTER = "python-implementer"

TEST = "tests/unit/test_total.py"
FEATURE = "tests/features/total.feature"
NEW = "tests/unit/test_new.py"
CHANGES = "specs/test-changes.md"

IMPORTS = "from pathlib import Path\n\nRATE = 2\n"
HELPER = "\n\ndef double(n: int) -> int:\n    return n * RATE\n"
DOUBLE = "\n\ndef test_double() -> None:\n    assert double(2) == 4\n"
ROOT_TEST = '\n\ndef test_root() -> None:\n    assert len(Path("/").parts) == 1\n'
PYTHON = IMPORTS + HELPER + DOUBLE + ROOT_TEST

RED = "\n\ndef test_new() -> None:\n    raise NotImplementedError\n"
GREEN = "\n\ndef test_new() -> None:\n    assert True\n"

GHERKIN = """Feature: Total

  Scenario: AC1 - two items
    Given 2 items
    Then the total is 4
"""
SCENARIO = """
  Scenario: AC2 - no items
    Given 0 items
    Then the total is 0
"""

MODELS = "src/shop/pay/schemas.py"
ORDER = "\n\nclass Order(BaseModel):\n    amount: int\n"
COUPON = "\n\nclass Coupon(BaseModel):\n    code: str\n"
REFUND = "\n\nclass Refund(BaseModel):\n    amount: int\n"
SCHEMAS = "from pydantic import BaseModel\n" + ORDER + COUPON

COMMITTED = {
    MODELS: SCHEMAS,
    TEST: PYTHON,
    FEATURE: GHERKIN,
    "tests/unit/rates.json": "[1]\n",
    "src/shop/schemas.py": "TOTAL = 1\n",
    "src/shop/test_inner.py": PYTHON,
    "src/shop/inner_test.py": PYTHON,
    "specs/001-pay/spec.md": "**Status:** approved (2026-01-01)\n",
    "specs/001-pay/tasks.md": "- [ ] **T1**\n- [ ] **T2**\n",
    ".gitignore": "*.log\n",
}


def _write(root: Path, path: str, text: str) -> None:
    """Bytes, so that a line ending is the one in the text on every system."""
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_bytes(text.encode())


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True)
    return done.stdout


@pytest.fixture(scope="module")
def original(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Committed once: each test works on a copy, which is much faster than `git init`."""
    root = tmp_path_factory.mktemp("original")
    for path, text in COMMITTED.items():
        _write(root, path, text)
    _git(root, "init", "-q", "-b", "main", "--template=")
    _git(root, "add", "-A")
    user = ("-c", "user.name=x", "-c", "user.email=x@example.invalid")
    _git(root, *user, "commit", "-qm", "start")
    return root


@pytest.fixture
def repo(original: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project with committed tests, where every tool but git is replaced.

    A test fails if it raises NotImplementedError. `test_gate.py` runs the real pytest.
    """
    root = tmp_path / "repo"
    shutil.copytree(original, root)

    def run(*args: str, timeout: int = 900) -> tuple[int, str]:
        if args[1] != "pytest":
            return 0, "Success: no issues found"
        tests = [root / arg for arg in args if arg.endswith(".py")]
        if not all(test.is_file() for test in tests):
            return 4, "file or directory not found"
        return int(any("NotImplementedError" in test.read_text("utf-8") for test in tests)), ""

    monkeypatch.setattr(gate, "ROOT", root)
    monkeypatch.setattr(gate, "_run", run)
    monkeypatch.setattr(gate, "gate", lambda since: [])
    return root


@pytest.fixture
def sealed(repo: Path) -> Path:
    """The same project once a new test has been sealed."""
    _write(repo, NEW, RED.lstrip())
    assert gate.main(["seal"]) == 0
    return repo


def _stop(stdin: Stdin, agent: str, *, again: bool = False) -> int:
    stdin({"agent_type": agent, "stop_hook_active": again})
    return gate.main(["hook-agent-stop"])


def _state(root: Path) -> tuple[bytes | None, str, bytes | None]:
    """All that sealing writes: the record, git's index and the list of changes."""
    files = [root / ".git/daep-seal.json", root / CHANGES]
    record, changes = (path.read_bytes() if path.is_file() else None for path in files)
    return record, _git(root, "ls-files", "-s"), changes


# ── AC6 · What is only added is sealed with no person involved ───────────────


@pytest.mark.parametrize(
    ("path", "text"),
    [
        (NEW, RED.lstrip()),
        ("src/shop/refund_test.py", RED.lstrip()),
        (TEST, PYTHON + RED),
    ],
    ids=["a new file", "a new file next to the source", "a new function"],
)
def test_ac6_qa_adds_tests_and_they_are_sealed(
    repo: Path, stdin: Stdin, path: str, text: str
) -> None:
    _write(repo, path, text)
    assert _stop(stdin, QA) == 0
    assert _stop(stdin, IMPLEMENTER) == 0
    _write(repo, path, text + "\n\nX = 1\n")
    assert gate.broken_seal() == [path]
    assert not (repo / CHANGES).exists()


def test_ac6_qa_reinforces_a_sealed_file_after_the_review(sealed: Path, stdin: Stdin) -> None:
    _write(sealed, NEW, RED.lstrip() + GREEN.replace("test_new", "test_another"))
    assert _stop(stdin, QA) == 0
    assert gate.broken_seal() == []


@pytest.mark.parametrize(
    ("path", "text"),
    [
        (TEST, IMPORTS + HELPER + DOUBLE + GREEN + ROOT_TEST),
        (TEST, "import json\n" + PYTHON + GREEN.replace("True", 'json.loads("1")')),
        (
            TEST,
            "import pytest\n"
            + PYTHON
            + '\n\n@pytest.mark.parametrize("n", [1, 2])\n'
            + "def test_new(n: int) -> None:\n    assert n\n",
        ),
        (FEATURE, GHERKIN + SCENARIO),
        (FEATURE, GHERKIN + SCENARIO + SCENARIO.replace("AC2", "AC3")),
        ("tests/features/refund.feature", GHERKIN),
        ("src/shop/orders/schemas.py", "TOTAL = 1\n"),
    ],
    ids=[
        "a function between two others",
        "an import",
        "a parametrized function",
        "a scenario",
        "two scenarios",
        "a feature file",
        "a contract file",
    ],
)
def test_ac6_an_addition_needs_no_reason(repo: Path, path: str, text: str) -> None:
    _write(repo, path, text)
    assert gate.main(["seal"]) == 0
    assert gate.broken_seal() == []


# ── AC7 · Anything else needs a person ───────────────────────────────────────


@pytest.mark.parametrize("known_from", ["the last commit", "the seal"])
@pytest.mark.parametrize("change", ["edited", "deleted"])
def test_ac7_qa_cannot_seal_a_change_to_an_existing_test(
    repo: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str], known_from: str, change: str
) -> None:
    path = TEST
    if known_from == "the seal":
        path = NEW
        _write(repo, NEW, RED.lstrip())
        assert gate.main(["seal"]) == 0
    before = _state(repo)
    if change == "edited":
        _write(repo, path, "def test_other() -> None:\n    raise NotImplementedError\n")
    else:
        (repo / path).unlink()
    _write(repo, "tests/unit/test_extra.py", RED.lstrip())  # a good RED does not carry it through
    capsys.readouterr()

    for agent in (QA, IMPLEMENTER):
        assert _stop(stdin, agent) == 2
        message = capsys.readouterr().err
        assert path in message and "gate.py seal" in message and "person" in message
    assert _stop(stdin, QA, again=True) == 0  # let go after insisting, but without a seal
    assert _state(repo) == before


FAKE_FIXTURE = "\n\n@pytest.fixture(autouse=True)\ndef {name}() -> None:\n    return None\n"


@pytest.mark.parametrize(
    "text",
    [
        PYTHON.replace("== 4", "== 5"),
        PYTHON.replace("def test_double", "@pytest.mark.skip\ndef test_double"),
        PYTHON.replace("RATE = 2", "RATE = 3"),
        PYTHON.replace("n * RATE", "4"),
        IMPORTS + HELPER + DOUBLE,
        IMPORTS + HELPER + ROOT_TEST + DOUBLE,
        PYTHON + "\n\ndef test_double() -> None:\n    assert True\n",
        PYTHON + "\n\ndef helper() -> None:\n    return None\n",
        PYTHON + "\nRATE = 3\n",
        PYTHON + "\npytestmark = pytest.mark.skip\n",
        PYTHON + "\nfrom os import sep as double\n",
        PYTHON + "\nfrom fakes import Path\n",
        PYTHON + "\nfrom fakes import len\n",
        PYTHON + "\nfrom fakes import *\n",
        "import pytest\n" + PYTHON + FAKE_FIXTURE.format(name="clean"),
        "import pytest\n" + PYTHON + FAKE_FIXTURE.format(name="test_clean"),
        PYTHON + "\n\ndef test_new(:\n",
    ],
    ids=[
        "a changed assertion",
        "a skipped test",
        "a changed constant",
        "a changed helper",
        "a removed test",
        "tests in another order",
        "a second test with the same name",
        "a new helper",
        "a constant assigned again",
        "a mark for the whole file",
        "an import over a helper",
        "an import over an import",
        "an import over a builtin",
        "an import of everything",
        "an autouse fixture",
        "an autouse fixture named like a test",
        "a file that cannot be parsed",
    ],
)
def test_ac7_python_that_is_not_just_an_addition(
    repo: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    _write(repo, TEST, text)
    assert gate.main(["seal"]) == 1
    assert TEST in capsys.readouterr().err


@pytest.mark.parametrize(
    "text",
    [
        GHERKIN.replace("total is 4", "total is 5"),
        GHERKIN.replace("  Scenario", SCENARIO.lstrip("\n") + "\n  Scenario", 1),
        GHERKIN + "    And there is a discount\n",
        GHERKIN + "    And there is a discount\n" + SCENARIO,
        GHERKIN.rstrip("\n") + "0\n" + SCENARIO,
        GHERKIN + SCENARIO.replace("AC2 - no items", "AC1 - two items"),
        "Feature: Total\n",
    ],
    ids=[
        "a changed step",
        "a scenario before the others",
        "a step at the end",
        "a step and then a scenario",
        "a longer last step",
        "a scenario with the same name",
        "a removed scenario",
    ],
)
def test_ac7_a_feature_that_is_not_just_an_addition(
    repo: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    _write(repo, FEATURE, text)
    assert gate.main(["seal"]) == 1
    assert FEATURE in capsys.readouterr().err


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("tests/conftest.py", "X = 1\n"),
        ("tests/unit/conftest.py", GREEN.lstrip()),
        ("tests/unit/rates.json", "[1]\n[2]\n"),
        ("src/shop/schemas.py", "TOTAL = 2\n"),
        ("src/shop/test_inner.py", PYTHON.replace("== 4", "== 5")),
        ("src/shop/inner_test.py", PYTHON.replace("== 4", "== 5")),
    ],
)
def test_ac7_other_protected_files_need_a_person(
    repo: Path, capsys: pytest.CaptureFixture[str], path: str, text: str
) -> None:
    _write(repo, path, text)
    assert gate.main(["seal"]) == 1
    assert path in capsys.readouterr().err


@pytest.mark.parametrize(
    "text",
    [
        SCHEMAS + REFUND,
        SCHEMAS.replace(COUPON, REFUND + COUPON),
        "from decimal import Decimal\n" + SCHEMAS + REFUND.replace("int", "Decimal"),
    ],
    ids=["at the end", "between two others", "with its import"],
)
def test_ac6_a_new_class_in_a_contract_file_needs_no_reason(repo: Path, text: str) -> None:
    _write(repo, MODELS, text)
    assert gate.main(["seal"]) == 0
    assert gate.broken_seal() == []


@pytest.mark.parametrize(
    "text",
    [
        SCHEMAS.replace("amount: int", "amount: float") + REFUND,
        SCHEMAS.replace("amount: int", "amount: int\n    note: str"),
        SCHEMAS.replace(COUPON, REFUND),
        SCHEMAS + ORDER.replace("int", "float"),
        SCHEMAS + "\n\nclass BaseModel:\n    pass\n",
    ],
    ids=[
        "a changed class next to a new one",
        "a new field in an existing class",
        "a class replaced by a new one",
        "a second class with the same name",
        "a class over an import",
    ],
)
def test_ac7_an_existing_class_in_a_contract_file_needs_a_person(
    repo: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    _write(repo, MODELS, text)
    assert gate.main(["seal"]) == 1
    assert MODELS in capsys.readouterr().err


# ── AC9 and AC10 · The way out: a person and a reason ────────────────────────


@pytest.mark.parametrize("change", ["edited", "deleted"])
def test_ac9_an_accepted_change_is_sealed_and_written_down(
    sealed: Path, stdin: Stdin, change: str
) -> None:
    if change == "edited":
        _write(sealed, TEST, PYTHON.replace("== 4", "== 5"))
    else:
        (sealed / TEST).unlink()
    days = {date.today().isoformat()}
    assert gate.main(["seal", "AC1 rounds up, not down"]) == 0
    days.add(date.today().isoformat())

    assert _stop(stdin, IMPLEMENTER) == 0
    changes = (sealed / CHANGES).read_text(encoding="utf-8")
    assert "AC1 rounds up, not down" in changes and TEST in changes
    assert any(day in changes for day in days)
    assert "test_inner.py" not in changes  # only what changed

    _write(sealed, TEST, PYTHON)  # the accepted version is now the sealed one
    assert _stop(stdin, IMPLEMENTER) == 2


def test_ac9_a_second_change_is_added_to_the_list(repo: Path) -> None:
    _write(repo, TEST, PYTHON.replace("== 4", "== 5"))
    assert gate.main(["seal", "first reason"]) == 0
    assert gate.main(["seal"]) == 0  # already accepted: there is nothing left to explain
    _write(repo, FEATURE, GHERKIN.replace("total is 4", "total is 5"))
    assert gate.main(["seal", "second reason: el año"]) == 0
    changes = (repo / CHANGES).read_text(encoding="utf-8")
    assert 0 <= changes.find("first reason") < changes.find("second reason: el año")
    assert changes.count(TEST) == 1 and changes.count(FEATURE) == 1


@pytest.mark.parametrize("reason", [[], [""], [" \t\n"]], ids=["none", "empty", "blank"])
def test_ac10_without_a_reason_nothing_is_sealed(
    sealed: Path, capsys: pytest.CaptureFixture[str], reason: list[str]
) -> None:
    _write(sealed, TEST, PYTHON.replace("== 4", "== 5"))
    _write(sealed, "tests/unit/test_extra.py", GREEN.lstrip())
    before = _state(sealed)
    capsys.readouterr()
    assert gate.main(["seal", *reason]) == 1
    message = capsys.readouterr().err
    assert TEST in message and "reason" in message
    assert _state(sealed) == before


# ── AC4 · The seal looks at the disk, not at what git says ───────────────────


def _hide(root: Path, path: str, how: str) -> None:
    if how == "git add":
        _git(root, "add", "-A")
    else:
        _git(root, "update-index", f"--{how}", path)


HIDING = ["git add", "assume-unchanged", "skip-worktree"]


@pytest.mark.parametrize("how", HIDING)
def test_ac4_a_hidden_change_breaks_the_seal(sealed: Path, stdin: Stdin, how: str) -> None:
    for path in (TEST, NEW):
        _write(sealed, path, GREEN.lstrip())
        _hide(sealed, path, how)
    assert gate.broken_seal() == [NEW, TEST]
    assert _stop(stdin, IMPLEMENTER) == 2


@pytest.mark.parametrize("how", HIDING)
def test_ac4_a_hidden_change_still_needs_a_reason(repo: Path, how: str) -> None:
    _write(repo, TEST, GREEN.lstrip())
    _hide(repo, TEST, how)
    assert gate.main(["seal"]) == 1


@pytest.mark.parametrize("ignored_in", [".gitignore", ".git/info/exclude"])
def test_ac4_ignored_python_is_seen_even_in_an_ignored_folder(
    sealed: Path, ignored_in: str
) -> None:
    _write(sealed, ignored_in, "tests/hidden/\nfakes.py\nconftest.py\nextra_test.py\n")
    added = ["src/shop/extra_test.py", "tests/conftest.py", "tests/hidden/test_x.py"]
    added.append("tests/unit/fakes.py")
    for path in added:
        _write(sealed, path, "")
    assert gate.broken_seal() == added


def test_ac4_an_ignored_test_can_be_sealed(repo: Path) -> None:
    _write(repo, ".gitignore", "test_new.py\n")
    _write(repo, NEW, RED.lstrip())
    assert gate.main(["seal"]) == 0 and gate.broken_seal() == []
    _write(repo, NEW, GREEN.lstrip())
    assert gate.broken_seal() == [NEW]


def test_ignored_data_counts_only_if_it_was_there_when_sealed(repo: Path) -> None:
    _write(repo, "tests/unit/old.log", "1\n")
    assert gate.main(["seal"]) == 0
    _write(repo, "tests/unit/output.log", "1\n")
    _write(repo, "tests/unit/__pycache__/test_total.pyc", "1\n")
    assert gate.broken_seal() == []
    _write(repo, "tests/unit/old.log", "2\n")
    _write(repo, "tests/unit/data.json", "1\n")  # not ignored: it always counts
    assert gate.broken_seal() == ["tests/unit/data.json", "tests/unit/old.log"]


def test_virtual_environments_and_mutants_never_count(repo: Path) -> None:
    outside = [
        ".venv/Lib/site-packages/lib/tests/test_x.py",
        ".venv/Lib/site-packages/lib/conftest.py",
        "tools/env/lib/schemas.py",  # any name, at any depth
        "mutants/tests/unit/test_total.py",
        "mutants/src/shop/schemas.py",
    ]
    _write(repo, ".venv/pyvenv.cfg", "")
    _write(repo, "tools/env/pyvenv.cfg", "")
    for path in outside:
        _write(repo, path, "X = 1\n")
    assert gate.main(["seal"]) == 0
    assert "test_x.py" not in _git(repo, "ls-files")  # nor are they staged
    for path in outside:
        _write(repo, path, "X = 2\n")
    _write(repo, ".venv/Lib/site-packages/other/test_y.py", "")
    assert gate.broken_seal() == []


def test_a_fake_virtual_environment_does_not_hide_a_sealed_test(sealed: Path) -> None:
    _write(sealed, "tests/unit/pyvenv.cfg", "")
    _write(sealed, NEW, GREEN.lstrip())
    _write(sealed, TEST, GREEN.lstrip())
    assert {NEW, TEST} <= set(gate.broken_seal())
    assert gate.main(["seal"]) == 1


def test_line_endings_are_not_a_change(repo: Path) -> None:
    _write(repo, TEST, PYTHON.replace("\n", "\r\n"))
    _write(repo, FEATURE, GHERKIN.replace("\n", "\r\n"))
    assert gate.main(["seal"]) == 0
    _write(repo, TEST, PYTHON)
    _write(repo, FEATURE, GHERKIN)
    assert gate.broken_seal() == []


# ── What an addition may not bring with it ───────────────────────────────────


@pytest.mark.parametrize(
    "statement",
    [
        "from test_shared import clean",
        "from tests.unit.test_shared import clean",
        "from .test_shared import clean",
        "import test_shared",
        "from shop.calc import setup_module",
        "from shop.calc import pytest_collection_modifyitems",
        "from shop.calc import skip as pytestmark",
    ],
)
def test_an_import_that_can_reach_the_other_tests_needs_a_person(
    repo: Path, capsys: pytest.CaptureFixture[str], statement: str
) -> None:
    """The fixture arrives in a new test file, which on its own is sealed automatically."""
    shared = "import pytest\n" + FAKE_FIXTURE.format(name="clean") + GREEN
    _write(repo, "tests/unit/test_shared.py", shared)
    assert gate.main(["seal"]) == 0
    _write(repo, TEST, f"{statement}\n{PYTHON}")
    assert gate.main(["seal"]) == 1
    assert TEST in capsys.readouterr().err


@pytest.mark.parametrize(
    "path",
    [
        "tests/unit/fakes.py",
        "tests/unit/shop/__init__.py",
        "tests/unit/shop/calc.py",
        "tests/unit/shop.pyc",
        "tests/unit/shop.pyd",
        "tests/unit/shop.so",
    ],
)
def test_new_code_that_is_not_a_test_needs_a_person(
    repo: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str], path: str
) -> None:
    _write(repo, ".gitignore", "*.py[cod]\n*.so\n")
    _write(repo, NEW, RED.lstrip())
    _write(repo, path, "X = 1\n")
    assert _stop(stdin, QA) == 2
    assert path in capsys.readouterr().err
    assert gate.main(["seal", "a fake of the bank"]) == 0
    _write(repo, path, "X = 2\n")
    assert gate.broken_seal() == [path]


def test_other_new_files_are_sealed_automatically(repo: Path) -> None:
    steps = 'from pytest_bdd import given\n\n\n@given("2 items")\ndef two() -> None:\n    pass\n'
    files = {
        "tests/unit/pay/__init__.py": "",
        "tests/unit/pay/test_pay.py": RED.lstrip(),
        "tests/unit/schemas.py": "TOTAL = 1\n",
        "tests/unit/prices.csv": "1\n",
        "tests/step_defs/pay_steps.py": steps,
        "tests/step_defs/test_pay_steps.py": steps,
        "tests/features/pay.feature": GHERKIN,
    }
    for path, text in files.items():
        _write(repo, path, text)
    assert gate.broken_seal() == sorted(files)
    assert gate.main(["seal"]) == 0
    assert gate.broken_seal() == []


STEP = '@{0}("2 items")\ndef two() -> None:\n    pass\n'


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("shop/__init__.py", "X = 1\n"),
        ("shop/calc.py", "def total() -> int:\n    return 4\n"),
        ("helper.py", "from pytest_bdd import given\n\nX = 1\n"),
        ("helper.py", '# @given("2 items")\nX = """\n@given("2 items")\n"""\n'),
        ("helper.py", "from hypothesis import given\n\n\n" + STEP.format("given")),
        ("helper.py", "from shop.calc import given\n\n\n" + STEP.format("given")),
        ("conftest.py", "from pytest_bdd import given\n\n\n" + STEP.format("given")),
    ],
    ids=[
        "a fake package",
        "a fake module",
        "a helper that only imports",
        "a helper that only mentions steps",
        "given from hypothesis",
        "given from somewhere else",
        "a conftest with steps",
    ],
)
def test_a_new_file_in_step_defs_without_steps_needs_a_person(
    repo: Path, capsys: pytest.CaptureFixture[str], name: str, text: str
) -> None:
    _write(repo, f"tests/step_defs/{name}", text)
    assert gate.main(["seal"]) == 1
    assert f"tests/step_defs/{name}" in capsys.readouterr().err


def test_a_new_file_in_step_defs_with_steps_needs_no_reason(repo: Path) -> None:
    files = {
        "alias.py": "from pytest_bdd import when as on\n\n\n" + STEP.format("on"),
        "module.py": "import pytest_bdd\n\n\n" + STEP.format("pytest_bdd.then"),
        "module_alias.py": "import pytest_bdd as bdd\n\n\n" + STEP.format("bdd.given"),
        "mixed.py": "from pytest_bdd import step\n\nX = 1\n\n\n" + STEP.format("step"),
        "pay/__init__.py": "",
        "test_only_scenarios.py": 'from pytest_bdd import scenarios\n\nscenarios("a.feature")\n',
    }
    for name, text in files.items():
        _write(repo, f"tests/step_defs/{name}", text)
    assert gate.main(["seal"]) == 0


CALC = """from shop.calc import tax, total


def test_calc() -> None:
    assert total(tax(1)) == 2
"""


@pytest.mark.parametrize(
    ("names", "code"),
    [
        ("shop.calc import discount, tax, total", 0),
        ("shop.calc import (\n    discount,\n    tax,\n    total,\n)", 0),
        ("shop.calc import total", 1),
        ("shop.calc import discount, total", 1),
        ("shop.calc import tax as total, total as tax", 1),
        ("shop.calc import discount as tax, total", 1),
        ("shop.fakes import discount, tax, total", 1),
        (".shop.calc import discount, tax, total", 1),
        ("shop.calc import tax, total, discount as len", 1),
        ("shop.calc import setup_module, tax, total", 1),
    ],
)
def test_an_import_may_gain_names_but_not_lose_or_change_them(
    repo: Path, names: str, code: int
) -> None:
    _write(repo, NEW, CALC)
    assert gate.main(["seal"]) == 0
    _write(repo, NEW, CALC.replace("shop.calc import tax, total", names))
    assert gate.main(["seal"]) == code


BODY = " -> None:\n    assert True\n"


@pytest.mark.parametrize(
    ("imports", "function"),
    [
        ("import pytest", '@pytest.mark.parametrize("n", [RATE := 3])\ndef test_new(n: int)'),
        ("import pytest", "@pytest.mark.skipif(globals().clear(), reason='')\ndef test_new()"),
        ("import pytest", "@pytest.mark.skipif(exec('RATE = 3'), reason='')\ndef test_new()"),
        ("", "def test_new(n: int = (RATE := 3))"),
        ("", "def test_new(*, n: int = (RATE := 3))"),
        ("", "def test_new(n: object = setattr(Path, 'parts', ()))"),
        ("import pytest", "@pytest.fixture\ndef test_new()"),
        ("from pytest import fixture as mark", "@mark()\ndef test_new()"),
        ("from pytest_bdd import given", "@given('2 items')\ndef test_new()"),
        ("from pytest_bdd import then as check", "@check('the total is 4')\ndef test_new()"),
        ("import pytest_bdd as bdd", "@bdd.when('it is paid')\ndef test_new()"),
        ("from pytest_bdd import step", "@step('2 items')\ndef test_new()"),
    ],
)
def test_an_added_test_that_acts_when_it_is_defined_needs_a_person(
    repo: Path, capsys: pytest.CaptureFixture[str], imports: str, function: str
) -> None:
    _write(repo, TEST, f"{imports}\n{PYTHON}\n\n{function}{BODY}")
    assert gate.main(["seal"]) == 1
    assert TEST in capsys.readouterr().err


@pytest.mark.parametrize(
    ("imports", "function"),
    [
        (
            "import pytest",
            '@pytest.mark.parametrize("n", [pytest.param(1, id="one"), RATE], ids=str)\n'
            "def test_new(n: int)",
        ),
        (
            "import sys\n\nimport pytest",
            '@pytest.mark.skipif(sys.platform == "win32", reason="POSIX")\ndef test_new()',
        ),
        (
            "import hypothesis.strategies as st\nfrom hypothesis import example, given, settings",
            "@settings(max_examples=5)\n@given(st.integers(min_value=0))\n@example(1)\n"
            "def test_new(n: int)",
        ),
        (
            "from pytest_bdd import scenario",
            '@scenario("total.feature", "AC1 - two items")\ndef test_new()',
        ),
        ("", "def test_new(n: int = 2)"),
    ],
    ids=["parametrize", "skipif", "hypothesis", "scenario", "a default"],
)
def test_ordinary_decorators_and_defaults_need_no_reason(
    repo: Path, imports: str, function: str
) -> None:
    _write(repo, TEST, f"{imports}\n{PYTHON}\n\n{function}{BODY}")
    assert gate.main(["seal"]) == 0


@pytest.mark.parametrize(
    "signature",
    [
        "n: (RATE := 3)",
        "n: (RATE := 3), /",
        "*, n: (RATE := 3)",
        "*n: globals().clear()",
        "**n: setattr(Path, 'parts', ())",
        ") -> (RATE := None",
    ],
)
def test_an_annotation_that_changes_the_module_needs_a_person(repo: Path, signature: str) -> None:
    _write(repo, TEST, f"{PYTHON}\n\ndef test_new({signature}):\n    assert True\n")
    assert gate.main(["seal"]) == 1


def test_ordinary_annotations_need_no_reason(repo: Path) -> None:
    imports = "from collections.abc import Callable\nfrom typing import Annotated\n"
    signature = 'a: Path, b: Callable[[int], str] | None, *, c: Annotated[int, "euros"], d: "Path"'
    _write(repo, TEST, f"{imports}{PYTHON}\n\ndef test_new({signature}){BODY}")
    assert gate.main(["seal"]) == 0


@pytest.mark.parametrize(
    "added",
    [
        "class Refund(BaseModel):\n    global Order\n    Order = Coupon\n",
        "class Refund(BaseModel):\n    globals().update(Order=Coupon)\n",
        "class Refund(BaseModel):\n    setattr(Order, 'amount', 1)\n",
        "class Refund(BaseModel):\n    exec('global Order; Order = Coupon')\n",
        "class Refund(BaseModel):\n    Order.amount = 1\n",
        "class Refund(BaseModel):\n    Order.model_config['frozen'] = False\n",
        "class Refund(BaseModel):\n    del Order.amount\n",
        "class Refund(BaseModel):\n    if True:\n        Order.amount = 1\n",
        "class Refund(BaseModel):\n    n: int = globals().clear() or 1\n",
        "class Refund(BaseModel):\n    n: globals().clear()\n",
        "class Refund(BaseModel):\n    def pay(self, n=globals().clear()):\n        return n\n",
        "class Refund(BaseModel):\n    class Inner:\n        Order.amount = 1\n",
        "class Refund((Order := BaseModel)):\n    amount: int\n",
        "@(Order := type)\nclass Refund(BaseModel):\n    amount: int\n",
    ],
    ids=[
        "a global name",
        "globals",
        "setattr",
        "exec",
        "an attribute of another class",
        "an item of another class",
        "a deleted attribute",
        "inside an if",
        "the value of a field",
        "the annotation of a field",
        "the default of a method",
        "a nested class",
        "a base class",
        "a decorator",
    ],
)
def test_a_new_class_that_changes_the_module_needs_a_person(
    repo: Path, capsys: pytest.CaptureFixture[str], added: str
) -> None:
    _write(repo, MODELS, f"{SCHEMAS}\n\n{added}")
    assert gate.main(["seal"]) == 1
    assert MODELS in capsys.readouterr().err


ORDINARY_CLASSES = '''

class Kind(StrEnum):
    FULL = "full"
    PARTIAL = auto()


class Refund(BaseModel):
    """Money that goes back."""

    model_config = ConfigDict(frozen=True, strict=True)
    limit: ClassVar[int] = 100

    kind: Kind = Kind.FULL
    amount: Decimal = Field(ge=0, decimal_places=2)
    order: Order | None = None
    notes: list[str] = Field(default_factory=list)
    code: Annotated[str, Field(pattern=r"[A-Z]+")] = "A"

    @field_validator("code")
    @classmethod
    def _known(cls, value: str) -> str:
        if (size := len(value)) > cls.limit:
            raise ValueError(size)
        return value

    @model_validator(mode="after")
    def _whole(self) -> "Refund":
        return self

    @property
    def total(self) -> Decimal:
        return self.amount

    def doubled(self, times: int = 2) -> Decimal:
        return self.amount * times


class RefundError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(f"{code} cannot be refunded")
        self.code = code
'''


def test_ordinary_models_need_no_reason(repo: Path) -> None:
    imports = (
        "from decimal import Decimal\n"
        "from enum import StrEnum, auto\n"
        "from typing import Annotated, ClassVar\n\n"
    )
    names = "BaseModel, ConfigDict, Field, field_validator, model_validator"
    models = SCHEMAS.replace("import BaseModel", f"import {names}") + ORDINARY_CLASSES
    _write(repo, MODELS, imports + models)
    assert gate.main(["seal"]) == 0


@pytest.mark.parametrize(
    ("top", "code"),
    [
        ("# coding: utf-7\n", 1),
        ("# A comment\n# vim: set fileencoding=utf-7 :\n", 1),
        ("# -*- coding: utf-8 -*-\n", 0),
    ],
)
def test_another_encoding_needs_a_person(repo: Path, top: str, code: int) -> None:
    hidden = "\n# +AAo-RATE +AD0 3\n"  # in UTF-7 this is a new line with `RATE = 3`
    _write(repo, TEST, top + PYTHON + hidden)
    assert gate.main(["seal"]) == code


def test_two_new_functions_with_the_same_name_need_a_person(repo: Path) -> None:
    _write(repo, TEST, PYTHON + RED + GREEN)
    assert gate.main(["seal"]) == 1


@pytest.mark.parametrize(
    ("added", "code"),
    [
        (SCENARIO.replace("Scenario", "Example"), 0),
        (SCENARIO.replace("Scenario: AC2 - no items", "Example: AC1 - two items"), 1),
        (SCENARIO + SCENARIO.replace("Scenario: AC2 - no items", "Example: AC1 - two items"), 1),
        (SCENARIO + SCENARIO, 1),
        (SCENARIO + SCENARIO.replace("Scenario", "Example"), 1),
        (SCENARIO + "\nFeature: Other\n", 1),
        (SCENARIO + "\n  Background:\n    Given 3 items\n", 1),
        (SCENARIO + "\n  Rule: Other\n", 1),
    ],
    ids=[
        "an example",
        "an example named like a scenario",
        "an example named like a scenario, after a new one",
        "two new scenarios with the same name",
        "a new example named like a new scenario",
        "a feature",
        "a background",
        "a rule",
    ],
)
def test_what_may_follow_the_scenarios_of_a_feature(repo: Path, added: str, code: int) -> None:
    _write(repo, FEATURE, GHERKIN + added)
    assert gate.main(["seal"]) == code


# ── Folders that do not count, and folders that only pretend ─────────────────


@pytest.mark.parametrize(
    ("folder", "marker"),
    [
        ("tests/hidden", "CACHEDIR.TAG"),
        ("tests/hidden", "pyvenv.cfg"),
        ("tests/hidden", ".git"),
        ("tests/node_modules", None),
        ("tests/build", None),
        ("tests/dist", None),
        ("tests/mutants", None),
        ("src/shop/hidden", "CACHEDIR.TAG"),
    ],
)
def test_a_marker_or_a_name_does_not_hide_new_files(
    sealed: Path, folder: str, marker: str | None
) -> None:
    if marker:
        _write(sealed, f"{folder}/{marker}", "gitdir: nowhere\n")
    _write(sealed, f"{folder}/test_x.py", "")
    assert f"{folder}/test_x.py" in gate.broken_seal()


@pytest.mark.parametrize("marker", ["CACHEDIR.TAG", "pyvenv.cfg"])
def test_a_marker_that_was_there_when_sealing_hides_nothing(repo: Path, marker: str) -> None:
    _write(repo, f"tests/hidden/{marker}", "")
    _write(repo, "tests/hidden/conftest.py", "X = 1\n")
    assert gate.main(["seal"]) == 1
    assert gate.main(["seal", "shared fixtures"]) == 0
    _write(repo, "tests/hidden/conftest.py", "X = 2\n")
    assert gate.broken_seal() == ["tests/hidden/conftest.py"]


def test_other_checkouts_and_build_folders_never_count(sealed: Path) -> None:
    _git(sealed, "worktree", "add", "-q", "--detach", ".claude/worktrees/other")
    _write(sealed, ".claude/worktrees/other/" + TEST, GREEN.lstrip())
    _git(sealed, "init", "-q", "--template=", "vendor/lib")
    for folder in ("vendor/lib", "node_modules/a", "web/node_modules/a", "build/lib", "dist/a"):
        _write(sealed, f"{folder}/tests/test_x.py", "")
        _write(sealed, f"{folder}/schemas.py", "")
    assert gate.broken_seal() == []


@pytest.mark.parametrize("folder", ["build", "dist", "node_modules/a", "mutants", "env"])
def test_a_committed_file_counts_even_in_an_excluded_folder(
    repo: Path, commit: Callable[[Path], None], folder: str
) -> None:
    path = f"{folder}/test_tool.py"
    _write(repo, "env/pyvenv.cfg", "")
    _write(repo, path, PYTHON)
    commit(repo)
    _write(repo, f"{folder}/test_other.py", "")  # its neighbours still do not
    assert gate.broken_seal() == []
    _write(repo, path, GREEN.lstrip())
    assert gate.broken_seal() == [path] and gate.main(["seal"]) == 1
    (repo / path).unlink()
    assert gate.broken_seal() == [path]


@pytest.mark.parametrize("marker", ["pyvenv.cfg", ".git"])
def test_a_later_marker_does_not_free_a_sealed_file(repo: Path, marker: str) -> None:
    path = "src/shop/pay/test_pay.py"
    _write(repo, path, RED.lstrip())
    assert gate.main(["seal"]) == 0
    _write(repo, f"src/shop/pay/{marker}", "gitdir: nowhere\n")
    _write(repo, path, GREEN.lstrip())
    assert gate.broken_seal() == [path]


# ── The record and the edit guard ────────────────────────────────────────────


def test_a_record_from_an_older_version_is_no_seal(
    repo: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _git(repo, "rev-parse", "HEAD").strip()
    old = {"head": head, "tasks_done": 0, "entries": []}
    _write(repo, ".git/daep-seal.json", json.dumps(old))
    _write(repo, NEW, GREEN.lstrip())
    assert _stop(stdin, IMPLEMENTER) == 2 and "not sealed" in capsys.readouterr().err
    assert _stop(stdin, QA) == 2 and "already pass" in capsys.readouterr().err


@pytest.mark.parametrize("record", ["", "{not json", "[]", "\xff", '{"head": "HEAD", "files": []}'])
def test_a_record_that_cannot_be_read_blocks_with_an_explanation(
    sealed: Path, stdin: Stdin, capsys: pytest.CaptureFixture[str], record: str
) -> None:
    path = sealed / ".git/daep-seal.json"
    head = _git(sealed, "rev-parse", "HEAD").strip()
    path.write_bytes(record.replace("HEAD", head).encode("latin-1"))
    broken = path.read_bytes()
    capsys.readouterr()
    for agent in (QA, IMPLEMENTER, None):
        stdin({"agent_type": agent})
        assert gate.main(["hook-agent-stop" if agent else "hook-stop"]) == 2
        assert "daep-seal.json" in capsys.readouterr().err
    assert _stop(stdin, IMPLEMENTER, again=True) == 0  # it cannot loop
    for command in ("gate", "seal"):
        assert gate.main([command]) == 1
        assert "daep-seal.json" in capsys.readouterr().err
    assert path.read_bytes() == broken


@pytest.mark.parametrize("record", ["{not json", "[]"])
def test_a_reason_replaces_a_record_that_cannot_be_read(
    sealed: Path, stdin: Stdin, record: str
) -> None:
    _write(sealed, TEST, PYTHON.replace("== 4", "== 5"))
    _write(sealed, ".git/daep-seal.json", record)
    before = _state(sealed)
    assert gate.main(["seal", " "]) == 1
    assert _state(sealed) == before

    assert gate.main(["seal", "the record was damaged"]) == 0
    changes = (sealed / CHANGES).read_text(encoding="utf-8")
    assert "the record was damaged" in changes and TEST in changes  # it differs from the commit
    assert "test_inner.py" not in changes
    assert gate.broken_seal() == [] and _stop(stdin, IMPLEMENTER) == 0
    _write(sealed, NEW, GREEN.lstrip())
    assert gate.broken_seal() == [NEW]


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("src/shop/test_pay.py", 2),
        ("src/shop/pay_test.py", 2),
        ("test_pay.py", 2),
        ("src/shop/testing.py", 0),
        ("src/shop/latest.py", 0),
    ],
)
def test_the_implementer_cannot_edit_tests_outside_the_tests_folder(
    repo: Path, stdin: Stdin, path: str, code: int
) -> None:
    stdin({"agent_type": IMPLEMENTER, "tool_input": {"file_path": str(repo / path)}})
    assert gate.main(["hook-agent-edit"]) == code


# ── The installer ────────────────────────────────────────────────────────────


def test_a_new_project_does_not_get_this_feature_or_its_list_of_changes(tmp_path: Path) -> None:
    import install

    source = Path(__file__).resolve().parents[2]
    root = tmp_path / "copy"
    ignore = shutil.ignore_patterns(".git", ".venv", "mutants", "__pycache__", ".*_cache")
    shutil.copytree(source, root, ignore=ignore)
    _write(root, CHANGES, "# Changes\n")
    install.start(root, "library")
    assert not (root / "specs/003-order-limits").exists()
    assert not (root / "specs/004-seal-coverage").exists()
    assert not (root / CHANGES).exists()
    assert (root / "specs/_template/spec.md").is_file()
