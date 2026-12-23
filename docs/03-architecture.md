# Architecture

## Modules

| Layer | Module | Responsibility | May import | State |
| --- | --- | --- | --- | --- |
| Infrastructure | `shop.infrastructure` | Database, network | application, domain | planned |
| Application | `shop.application` | Use cases | domain | planned |
| Domain | `shop.domain` | Pricing rules and contracts | nothing in the project | built |

import-linter enforces these boundaries (`[tool.importlinter]` in `pyproject.toml`).

## Decisions

| ADR | Decision | Why | Status |
| --- | --- | --- | --- |
| 001 | Amounts are `Decimal`, never `float` | `0.1 + 0.2` is not `0.3` in `float` | Accepted |
| 002 | Half a cent is rounded in favour of the customer | One rule, easy to explain | Accepted |
