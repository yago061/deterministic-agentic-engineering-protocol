# Changelog

## 1.1 · 2026-12-24

Thanks to the first reader who tried to break it.

- The seal also covers `conftest.py` anywhere, the test, lint and type settings, the gate and the hooks.
- Changing an existing test or setting needs a person and a written reason (`specs/test-changes.md`).
- A new test that touches shared state needs approval, and `pytest-randomly` shuffles the suite.
- `install.py` also updates an existing installation.
- [What can still get past](docs/DAEP.md#what-can-still-get-past).

## 1.0

The first release: seven phases, three roles, hooks and one gate.
