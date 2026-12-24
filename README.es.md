# Deterministic Agentic Engineering Protocol (DAEP)

**Una metodología de ingeniería de principio a fin para construir software con agentes de IA. Hace que la deriva de la arquitectura, la degradación del contexto y la deuda técnica silenciosa sean más difíciles de introducir y más fáciles de detectar.**

[English](README.md) · [Guía completa](docs/DAEP.es.md) · [Léelo en 5 minutos](docs/daep-in-5-minutes.es.md) ([PDF](docs/daep-in-5-minutes.es.pdf))

---

Programar con agentes de IA suele torcerse cuando el código crece. Los agentes pierden el contexto, inventan abstracciones, acoplan capas que no deberían tocarse y escriben pruebas superficiales solo para que pasen.

**DAEP sustituye los prompts improvisados por un proceso de ingeniería definido y comprobaciones deterministas.** Combina un **ciclo de vida de 7 fases**, de la visión de producto y la arquitectura formal al reinicio aislado del contexto, con **4 capas técnicas que lo hacen cumplir**: contexto en disco, subagentes con roles aislados, hooks del ciclo de vida y controles de calidad automáticos.

El modelo sigue siendo probabilístico. Las comprobaciones que lo rodean son deterministas: el mismo código recibe el mismo veredicto. **Una tarea está terminada cuando una persona ha aprobado el spec, las pruebas han fallado primero, y los tipos, los límites de la arquitectura, las pruebas y la cobertura pasan el gate, no cuando lo dice el agente.** Lo que esto no cubre está en [Límites](#límites).

> **Nuevo en la 1.2:** un subagente no puede hacer commit, la CI falla si cambia una prueba existente sin motivo escrito, y un hook que se cae o se queda sin tiempo bloquea. [Changelog](CHANGELOG.md)

### Qué te da este repositorio

Una implementación de referencia completa para **Python y Claude Code**, con una [tabla de equivalencias](#adaptarlo-a-otros-stacks-typescript-go-rust-y-cursorcodex) para TypeScript, Go, Rust, Cursor y Codex:

- **Instalador de una sola orden** ([`install.py`](install.py)). Añade el protocolo entero a un proyecto Python que ya existe sin sobrescribir ningún fichero. Los errores de tipos que ya tienes quedan anotados como deuda conocida, así que puedes adoptarlo en código heredado.
- **Subagentes con roles aislados.** QA y contratos, implementación y revisión adversarial, cada uno en su propia ventana de contexto. Ningún agente corrige su propio examen.
- **Una entrega sellada: RED → sello → GREEN.** QA no puede terminar hasta que sus pruebas fallen. Entonces se sellan en el índice de git, y el implementador no puede terminar si alguna ha cambiado.
- **Hooks del ciclo de vida y un único gate.** Bloquean por estilo (`ruff`), tipado estricto (`mypy --strict`), límites entre capas (`import-linter`), pruebas que fallan y cobertura por debajo del 90 % en cualquier fichero cambiado.
- **Pruebas pensadas para encontrar errores.** El rol de QA trabaja con escenarios BDD (`pytest-bdd`), TDD y pruebas basadas en propiedades (`Hypothesis`). `mutmut` comprueba, cuando se lo pides, que esas pruebas detectan el código roto.
- **Un roadmap que alimenta al agente.** Cada sesión empieza con la fase actual ya convertida en `tasks.md` y la siguiente tarea en pantalla.
- **Dos funcionalidades terminadas para leer**, del spec al código: [`001-example-feature`](specs/001-example-feature/spec.md) y [`002-coupons`](specs/002-coupons/spec.md), que construyeron los tres subagentes a partir de su spec.

### Probado con fallos inyectados a propósito

- **Qué rompimos.** En una copia del ejemplo de los cupones borramos las pruebas de un criterio de aceptación. En otra metimos un error de lógica, aceptar cupones caducados en pedidos grandes, y quitamos la prueba que lo detectaría. El gate estaba en verde en las dos.
- **Qué pasó.** El revisor rechazó las dos y señaló el hueco exacto, con un caso que fallaba. QA escribió las pruebas que faltaban, el hook volvió a sellarlas, el implementador corrigió el error y la segunda revisión aprobó.
- **Quién ayudó.** Nadie, desde la primera revisión hasta el cierre.
- **Qué demuestra.** Que el ciclo funciona con dos fallos en una funcionalidad pequeña, no una tasa de detección. El ejemplo terminado está en [`specs/002-coupons`](specs/002-coupons/spec.md).

## Empezar

Necesitas [uv](https://docs.astral.sh/uv/), git y [Claude Code](https://code.claude.com/docs). En Windows, también Git Bash, que viene con Git.

**En un proyecto que ya tienes** (un repositorio git con `pyproject.toml`):

```bash
uv run https://raw.githubusercontent.com/yago061/deterministic-agentic-engineering-protocol/main/install.py
```

**Para actualizar**, ejecuta la misma orden: sustituye el gate, los hooks y la guía, y conserva tus ficheros. Cambios en [CHANGELOG.md](https://github.com/yago061/deterministic-agentic-engineering-protocol/blob/main/CHANGELOG.md).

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

## El día a día

Hablas con Claude Code como siempre. El protocolo decide quién hace cada cosa y qué tiene que cumplirse antes de seguir.

**Una funcionalidad nueva, de principio a fin**

| Tú | Qué pasa |
| --- | --- |
| *«¿Qué toca ahora?»* | Claude responde con el roadmap: la fase, la siguiente tarea y si su spec está aprobado |
| *«Redacta el spec de los cupones»* | Escribe `specs/002-coupons/spec.md` y se para |
| Lo lees. *«Un cupón todavía vale el día que caduca. Cambia eso y queda aprobado»* | Corrige el spec y escribe `**Status:** approved (fecha)` |
| *«Implementa T1»* | QA escribe pruebas que fallan, el implementador hace que pasen y el revisor intenta rechazar el resultado |
| Lees el diff, haces commit y ejecutas `/clear` | La siguiente tarea empieza con el contexto limpio |

Tu tiempo se va en dos momentos: **leer el spec** y **leer el diff**.

**Qué ves cuando preguntas qué toca**

```text
Current roadmap phase: Phase 2 — Coupons.
- Tasks: specs/002-coupons/tasks.md (2 open).
- Next: T1 · `Coupon` contract with its code, percentage and expiry date.
- specs/002-coupons/spec.md: missing. Draft it from specs/_template/ and ask for approval before any code.
```

**Otros días**

| Situación | Qué haces |
| --- | --- |
| **Un error**: «un cupón del 100 % falla» | *«Añade el caso al spec de cupones y una tarea para arreglarlo.»* Lo apruebas, y después *«Implementa T2»*. QA reproduce el error con una prueba que falla antes de que nadie toque el código |
| **Has cambiado de idea** sobre una regla | Cambia primero el spec y vuelve a aprobarlo. El código y las pruebas siguen al spec, no al chat |
| **Una errata, un comentario, un documento** | Pídelo sin más. Sin spec ni subagentes; el gate sigue comprobando cualquier fichero Python que cambies |
| **La tarea es demasiado grande** | *«Parte T3 en tareas que quepan en una sesión»* |
| **El revisor rechaza el trabajo** | Nada: los bloqueos vuelven al implementador o a QA. Tras tres vueltas, se para y te pregunta |
| **El agente dice que una prueba está mal** | Decide quién tiene razón leyendo el spec. Si está mal la prueba, *«Devuélvela a QA»* |
| **Has editado una prueba sellada o la configuración de pruebas** | `uv run python scripts/gate.py seal "motivo"` |
| **Quieres comprobarlo a mano** | `uv run python scripts/gate.py gate` |

## El ciclo de 7 fases

Las fases 1 a 4 deciden qué construir y dentro de qué límites. Las fases 5 a 7 se repiten en cada tarea.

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

| Fase | Produces | Avanzas cuando | Quién lo hace cumplir |
| --- | --- | --- | --- |
| 1. Visión | `docs/01-vision.md`, menos de 100 líneas | los objetivos se pueden medir | tú |
| 2. Lógica visual | `docs/02-flows.md`, en Mermaid | cada flujo muestra qué pasa si falla | tú |
| 3. Arquitectura | `docs/03-architecture.md` y reglas de capas | las capas están escritas como reglas de importación | import-linter, desde ese momento |
| 4. Planificación | `roadmap/plan.md` y `specs/NNN-feature/` | **una persona** aprueba el spec | un hook: sin spec aprobado no hay pruebas |
| 5. Implementación | contratos, pruebas y código | primero RED, después GREEN | hooks: RED, sello y gate |
| 6. Checkpoints | nada: los ejecutan los hooks | el gate está en verde | `gate.py`, y la CI al final |
| 7. Contexto limpio | `progress.md`, 5 líneas como máximo | ejecutas `/clear` | tú |

## Las 4 capas que lo hacen cumplir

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
| El agente cambia la prueba, una fixture o la configuración de pytest para que pase | Están selladas; cambiarlas pide una persona y un motivo escrito |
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
  002-coupons/           otra, construida por los tres subagentes
src/shop/, tests/        el código y las pruebas de las dos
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
- **El sello tiene límites.** Una prueba nueva que use `global` o `setattr`, o que cambie `os.environ` o `sys.modules`, pide tu aprobación, y `pytest-randomly` baraja el orden para sacar a la luz el estado que quede. Lo que una prueba nueva haga de forma más sutil lo revisa el `adversarial-reviewer`. Un commit hecho dentro de un script solo lo detecta `gate.py history` en la CI. [Tabla completa](docs/DAEP.md#what-can-still-get-past).
- **Un hook insiste una vez y después te avisa**, para que un problema que el agente no sabe resolver no acabe en un bucle. Un sello roto vuelve a salir en el gate del revisor y al final del turno. La CI tiene la última palabra en todo menos en el sello, que solo existe en tu máquina.
- **Cuesta más tokens y tiempo** que pedir el código directamente. Para una errata, no lo uses.

## Adaptarlo a otros stacks (TypeScript, Go, Rust y Cursor/Codex)

DAEP es una metodología, no una librería de Python. Las siete fases, los tres roles y el paso RED → sello → GREEN son iguales en cualquier lenguaje. Este repositorio los trae listos para **Python + Claude Code**; en lo demás, cambias las herramientas.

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
