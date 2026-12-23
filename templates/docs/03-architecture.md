# Architecture

## Modules

| Layer | Module | Responsibility | May import |
| --- | --- | --- | --- |
| Infrastructure | `<package>.infrastructure` | Database, network | application, domain |
| Application | `<package>.application` | Use cases | domain |
| Domain | `<package>.domain` | Business rules and contracts | nothing in the project |

import-linter enforces these boundaries (`[tool.importlinter]` in `pyproject.toml`).

## Decisions

| ADR | Decision | Why | Status |
| --- | --- | --- | --- |
