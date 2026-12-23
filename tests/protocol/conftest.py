"""Tests of the protocol's own tooling. A project created from the template does not keep them."""

import io
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]


@pytest.fixture
def stdin(monkeypatch: pytest.MonkeyPatch) -> Callable[[object], None]:
    def feed(payload: object) -> None:
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    return feed


@pytest.fixture
def commit() -> Callable[[Path], None]:
    def run(root: Path) -> None:
        git = ["git", "-c", "user.name=x", "-c", "user.email=x@example.invalid"]
        for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "start"]):
            subprocess.run([*git, *args], cwd=root, check=True, capture_output=True)

    return run
