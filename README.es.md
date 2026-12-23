# The Deterministic Agentic Protocol (DAP)

**Tu agente de programación no siempre escribirá el código correcto. DAP se encarga de que el incorrecto no pase.**

[English](README.md) · [Guía completa](docs/DAP.es.md) · [Léelo en 5 minutos](docs/dap-in-5-minutes.es.md) ([PDF](docs/dap-in-5-minutes.es.pdf))

DAP es una forma de trabajar con agentes de programación: siete fases, de la idea al contexto limpio, y cuatro capas técnicas que las ejecutan. El agente propone. Unos scripts con código de salida deciden si puede seguir.

El modelo no es determinista, y nada de esto lo cambia. Lo determinista es el gate: el mismo código recibe siempre la misma respuesta.

Este repositorio es una implementación que funciona para **Python y Claude Code**: tres subagentes, los hooks, el gate y un ejemplo terminado.

## Empezar

Necesitas [uv](https://docs.astral.sh/uv/), git y [Claude Code](https://code.claude.com/docs). En Windows, también Git Bash, que viene con Git.

**En un proyecto que ya tienes** (un repositorio git con `pyproject.toml`):

```bash
uv run https://raw.githubusercontent.com/yago061/deterministic-agentic-protocol/main/install.py
```

Solo añade. Nunca sobrescribe un fichero tuyo: si alguno choca, lo conserva y te lo lista para que lo fusiones. Los errores de tipos que ya tienes quedan anotados como deuda conocida y no te bloquean.

**En un proyecto nuevo:** pulsa **Use this template**, clona tu copia y ejecuta:

```bash
uv run install.py --start mi_paquete
uv sync
```

Eso quita el ejemplo y deja un proyecto vacío con el protocolo puesto.

**Después**, en ambos casos:

1. Escribe `docs/01-vision.md` y apunta tus tareas como casillas en `roadmap/plan.md`.
2. Abre Claude Code en la carpeta. Te dice qué tarea toca.
3. Pide: *«Redacta el spec de esta fase»*. Léelo y apruébalo.
4. Pide: *«Implementa T1»*.

## Las siete fases

```mermaid
flowchart LR
    V[1 · Visión] --> F[2 · Flujos] --> A[3 · Arquitectura] --> S[4 · Plan y spec]
    S -->|lo aprueba una persona| Q

    subgraph loop [5 · Una tarea cada vez]
        direction LR
        Q[QA escribe contratos<br/>y pruebas que fallan] -->|RED, sellado| I[El implementador<br/>escribe el código]
        I -->|GREEN, sello intacto| R[El revisor<br/>intenta romperlo]
        R -->|bloqueos| I
    end

    R -->|aprobado| C[7 · Anotar y limpiar]
    C -->|siguiente tarea| Q
    G{{6 · Gates automáticos}} -.-> loop
```

| Fase | Produces | Avanzas cuando |
| --- | --- | --- |
| 1. Visión | `docs/01-vision.md`, menos de 100 líneas | los objetivos se pueden medir |
| 2. Lógica visual | `docs/02-flows.md`, en Mermaid | cada flujo muestra qué pasa si falla |
| 3. Arquitectura | `docs/03-architecture.md` y reglas de capas | import-linter vigila las capas |
| 4. Planificación | `roadmap/plan.md` y `specs/NNN-feature/` | **una persona** aprueba el spec |
| 5. Implementación | contratos, pruebas y código | primero RED, después GREEN |
| 6. Checkpoints | nada: los ejecutan los hooks | el gate está en verde |
| 7. Contexto limpio | `progress.md`, 5 líneas como máximo | ejecutas `/clear` |

## Las cuatro capas

```mermaid
flowchart TB
    L1["<b>1 · Contexto</b><br/>spec, tareas y progreso en disco · /clear entre tareas"]
    L2["<b>2 · Roles</b><br/>tres subagentes, cada uno con su contexto y sus límites"]
    L3["<b>3 · Intercepción</b><br/>hooks antes de editar, después y cuando un agente quiere terminar"]
    L4["<b>4 · Verificación</b><br/>ruff · mypy --strict · import-linter · pytest · cobertura · el sello"]
    L1 --> L2 --> L3 --> L4
    L4 -->|"código 2: vuelve y arréglalo"| L2
```

Las capas 1 y 2 hacen menos probable el error. Las capas 3 y 4 lo paran cuando ocurre de todos modos.

| Qué sale mal | Qué lo para |
| --- | --- |
| Código antes de acordar qué se construye | QA no puede crear una prueba sin un spec aprobado |
| Pruebas escritas para que encajen con el código | QA no puede terminar si sus pruebas no fallan |
| El agente cambia la prueba para que pase | Pruebas y contratos se sellan en el índice de git; cualquier cambio bloquea |
| Un error de tipos o un import prohibido entre capas | El hook de edición y el gate |
| Un fichero sin pruebas escondido tras una buena media | La cobertura se exige a cada fichero cambiado, no al total |
| «¡Hecho!» con pruebas en rojo | El agente no puede cerrar el turno sin enterarse |

## Qué incluye

```text
.claude/
  agents/        spec-qa-architect · python-implementer · adversarial-reviewer
  hooks/         cuatro scripts pequeños que llaman al gate
  settings.json  qué hook se ejecuta y cuándo
scripts/
  gate.py            estilo, tipos, capas, pruebas, cobertura, RED y el sello
  roadmap_tasks.py   convierte la fase actual del roadmap en tasks.md
specs/
  _template/             spec, tareas y progreso para copiar
  001-example-feature/   una funcionalidad terminada, del spec al código
src/shop/, tests/        el código y las pruebas de esa funcionalidad
templates/               lo que el instalador pone en tu proyecto
CLAUDE.md · Makefile · pyproject.toml
```

Empieza por [`specs/001-example-feature/spec.md`](specs/001-example-feature/spec.md) y síguelo hasta [`tests/features/`](tests/features/volume_discount.feature) y [`src/shop/domain/invoicing.py`](src/shop/domain/invoicing.py). Los ficheros del repositorio están en inglés; el roadmap y la aprobación también funcionan en español (`Fase`, `**Estado:** aprobado`).

## Comandos

| Para | Ejecuta | Con make |
| --- | --- | --- |
| Saber qué toca | `uv run python scripts/roadmap_tasks.py next` | `make next` |
| Comprobar un fichero | `uv run python scripts/gate.py check <fichero>` | `make check F=<fichero>` |
| Comprobar todo | `uv run python scripts/gate.py gate` | `make gate` |
| Anotar la deuda que ya hay | `uv run python scripts/gate.py baseline --tests` | `make baseline` |
| Probar tus pruebas | `uv run mutmut run "paquete.modulo.*"` | `make mutation M='paquete.modulo.*'` |

## Límites

- **No demuestra que el código sea correcto.** Demuestra que hace lo que piden las pruebas. Por eso una persona aprueba el spec y existen las pruebas de mutación.
- **La aprobación es una línea en un fichero.** Los subagentes no pueden escribirla con sus herramientas de edición, pero no hay una firma detrás. Lee el diff.
- **El implementador tiene una terminal.** Si cambia una prueba desde ella, rompe el sello; pero un agente empeñado en hacer trampa podría ejecutar `git add` y mover el sello. Sus instrucciones lo prohíben, y el revisor y tu diff son la última barrera.
- **El gate final insiste una vez por turno.** Si el agente no puede arreglarlo, te avisa en lugar de entrar en bucle. La última palabra la tiene la CI.
- **Cuesta más tokens y tiempo** que pedir el código directamente. Para una errata, no lo uses.

## Adaptarlo a otros stacks (TypeScript, Go, Rust y Cursor/Codex)

DAP es un método, no una librería de Python. Las siete fases, los tres roles y el paso RED → sello → GREEN son iguales en cualquier lenguaje. Este repositorio los trae listos para **Python + Claude Code**; en lo demás, cambias las herramientas.

| Comprobación | Python (incluido) | TypeScript | Go | Rust |
| --- | --- | --- | --- | --- |
| Contratos | Pydantic | Zod | structs + validator | tipos + serde |
| Estilo | ruff | ESLint + Prettier | golangci-lint + gofmt | clippy + rustfmt |
| Tipos | mypy `--strict` | `tsc --noEmit`, `strict` | compilador | compilador |
| Escenarios (BDD) | pytest-bdd | cucumber-js | godog | cucumber-rs |
| Pruebas unitarias | pytest | Vitest | `go test` | `cargo test` |
| Pruebas de propiedades | Hypothesis | fast-check | rapid | proptest |
| Capas | import-linter | dependency-cruiser | depguard | un crate por capa |
| Cobertura | pytest-cov + diff-cover | cobertura de Vitest | `go test -cover` | cargo-llvm-cov |
| Mutación | mutmut | Stryker | gremlins | cargo-mutants |

| Pieza | Claude Code (incluido) | Cursor | Codex |
| --- | --- | --- | --- |
| Instrucciones | `CLAUDE.md` | `AGENTS.md` | `AGENTS.md` |
| Subagentes | `.claude/agents/*.md` | `.cursor/agents/*.md` | `.codex/agents/*.toml` |
| Hooks | `.claude/settings.json` | `.cursor/hooks.json` | `.codex/hooks.json` |
| Antes de editar | `PreToolUse`, código 2 | `preToolUse`, código 2 | `PreToolUse`, código 2 |
| Después de editar | `PostToolUse` | `postToolUse` | `PostToolUse` |
| Al acabar un rol | `SubagentStop`, código 2 | `subagentStop`, `followup_message` | `SubagentStop`, código 2 |
| Al acabar el turno | `Stop`, código 2 | `stop`, `followup_message` | `Stop`, código 2 |

Las columnas de Cursor y Codex salen de su documentación (diciembre de 2026), no de una adaptación que hayamos probado. Además, cada herramienta envía a sus hooks un JSON distinto, así que `scripts/gate.py` necesita un pequeño adaptador. Se aceptan contribuciones.

## Licencia

[MIT](LICENSE). Úsalo, cámbialo y publícalo.
