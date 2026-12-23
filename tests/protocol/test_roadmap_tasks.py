"""Which phase is current, and which `tasks.md` comes out of it."""

import json
from pathlib import Path

import pytest
import roadmap_tasks as rt

PLAN = """\
### How we work
- [ ] This belongs to no phase.

### Phase 1 — Skeleton
- [x] Done.
- [ ] Forgotten.

### Phase 2 — Catalogue
- [x] Products.

### Phase 3 — Checkout & Payments

**Goal:** let a customer pay.

- [~] Card payments.
- [ ] Refunds.

**Done when**
- A refund shows up in the ledger.

### Closing week (phase 4) — Release
- [ ] Retrospective.

## Another section
- [ ] This belongs to no phase either.
"""


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "roadmap").mkdir()
    (tmp_path / "roadmap" / "plan.md").write_text(PLAN, encoding="utf-8")
    monkeypatch.setattr(rt, "ROOT", tmp_path)
    return tmp_path


def test_phases_are_read_with_their_own_tasks_only() -> None:
    phases = rt.parse_phases(PLAN)
    assert [phase.number for phase in phases] == [1, 2, 3, 4]
    assert [task.text for task in phases[2].tasks] == ["Card payments.", "Refunds."]
    assert [task.text for task in phases[3].tasks] == ["Retrospective."]


def test_a_spanish_roadmap_works_too() -> None:
    plan = (
        "### Día 7 — Copias\n**Objetivo:** no perder nada.\n"
        "- [ ] Copia.\n**Cierre**\n- Se restaura.\n"
    )
    (phase,) = rt.parse_phases(plan)
    assert (phase.number, phase.goal, phase.closing) == (7, "no perder nada.", ("Se restaura.",))


def test_the_current_phase_is_the_last_started_one_if_it_has_work_left() -> None:
    current = rt.current_phase(rt.parse_phases(PLAN))
    assert current is not None and current.number == 3


def test_when_the_last_started_phase_is_finished_the_next_one_is_current() -> None:
    done = PLAN.replace("[~] Card", "[x] Card").replace("[ ] Refunds", "[x] Refunds")
    current = rt.current_phase(rt.parse_phases(done))
    assert current is not None and current.number == 4


def test_a_finished_roadmap_has_no_current_phase() -> None:
    done = PLAN.replace("[ ]", "[x]").replace("[~]", "[x]")
    assert rt.current_phase(rt.parse_phases(done)) is None


def test_the_generated_tasks_carry_the_goal_and_the_closing_check() -> None:
    text = rt.render_tasks(rt.parse_phases(PLAN)[2])
    assert "let a customer pay" in text and "shows up in the ledger" in text
    assert rt.next_task(text) == "T1 · Card payments. (started)"
    assert rt.next_task(text.replace("- [ ]", "- [x]")) is None


def test_sync_creates_the_tasks_once_and_never_overwrites_them(root: Path) -> None:
    path = rt.sync(root)
    assert path == root / "specs" / "003-checkout-payments" / "tasks.md"
    path.write_text("- [ ] **T1** · split by hand\n", encoding="utf-8")
    assert rt.sync(root) == path
    assert path.read_text(encoding="utf-8") == "- [ ] **T1** · split by hand\n"


def test_a_renamed_phase_keeps_its_folder(root: Path) -> None:
    (root / "specs" / "003-old-name").mkdir(parents=True)
    path = rt.sync(root)
    assert path is not None and path.parent.name == "003-old-name"


def test_the_session_hook_says_what_is_next_and_asks_for_the_spec(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert rt.main(["hook-session"]) == 0
    output = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert output["hookEventName"] == "SessionStart"
    context = output["additionalContext"]
    for part in ("Phase 3", "T1", "spec.md: missing", "earlier phases: 1 (1)", "only if the user"):
        assert part in context


def test_the_context_tells_a_draft_from_an_approved_spec(root: Path) -> None:
    folder = root / "specs" / "003-checkout-payments"
    folder.mkdir(parents=True)
    (folder / "progress.md").write_text("Next: T1.\n", encoding="utf-8")
    (folder / "spec.md").write_text("**Status:** draft\n", encoding="utf-8")
    assert "not approved" in rt.session_context(root) and "Next: T1" in rt.session_context(root)
    (folder / "spec.md").write_text("**Status:** approved (2026-01-01)\n", encoding="utf-8")
    assert "spec.md: approved." in rt.session_context(root)


def test_without_a_roadmap_the_hook_stays_silent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(rt, "ROOT", tmp_path)
    assert rt.main(["hook-session"]) == 0 and capsys.readouterr().out == ""


@pytest.mark.parametrize(
    ("argv", "code", "text"),
    [
        (["next"], 0, "Phase 3"),
        (["sync", "4"], 0, "specs/004-release/tasks.md"),
        (["sync", "99"], 1, "No such phase"),
        (["whatever"], 2, "roadmap"),
    ],
)
def test_the_command_line(
    root: Path, capsys: pytest.CaptureFixture[str], argv: list[str], code: int, text: str
) -> None:
    assert rt.main(argv) == code and text in capsys.readouterr().out
