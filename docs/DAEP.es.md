# The Deterministic Agentic Engineering Protocol: guía completa

Cómo funciona el protocolo, por qué existe cada pieza y cómo ponerlo en cualquier proyecto.

1. [La idea](#la-idea)
2. [Las siete fases](#las-siete-fases)
3. [Las cuatro capas](#las-cuatro-capas)
4. [Una tarea, de principio a fin](#una-tarea-de-principio-a-fin)
5. [Ponerlo en tu proyecto](#ponerlo-en-tu-proyecto)
6. [Ajustes](#ajustes)
7. [Cuando algo bloquea](#cuando-algo-bloquea)
8. [Límites](#límites)
9. [Otros stacks](#otros-stacks)

## La idea

Un agente de programación falla de formas previsibles. Empieza antes de que el problema esté claro. Llena su contexto hasta olvidar la primera instrucción. Escribe pruebas que confirman lo que el código ya hace. Y dice que ha terminado cuando no es así.

Pedirle cuidado ayuda un poco y no garantiza nada. DAEP saca cada una de esas reglas del prompt y la convierte en algo que se ejecuta:

- **Una instrucción** se puede olvidar. *«No toques las pruebas.»*
- **Un gate** no. *Las pruebas se comparan con su versión sellada, y cualquier diferencia devuelve código de salida 2.*

«Determinista» se refiere a los gates, no al modelo. El agente puede escribir algo distinto cada vez; el mismo código recibe siempre el mismo veredicto.

## Las siete fases

Hazlas en orden. No empieces una hasta que la anterior esté aceptada.

### 1. Visión · `docs/01-vision.md`

El problema, quién lo tiene, objetivos que se puedan medir y lo que el producto no es. **Menos de 100 líneas**, porque se lee en cada sesión: cada línea de más se paga cada vez.

*Está lista cuando* alguien ajeno al proyecto puede decir qué contaría como éxito.

### 2. Lógica visual · `docs/02-flows.md`

Flujos de usuario y estados en diagramas Mermaid. Un diagrama deja ver los huecos: un estado del que nadie puede salir o una rama sin respuesta para el fallo. Además gasta menos tokens que el texto al que sustituye.

*Está lista cuando* cada flujo muestra qué pasa si algo va mal.

### 3. Arquitectura · `docs/03-architecture.md`

Módulos, capas y decisiones, cada una con su motivo. Las reglas de capas se escriben también en `pyproject.toml`, donde las hace cumplir import-linter:

```toml
[[tool.importlinter.contracts]]
name = "layers"
type = "layers"
layers = ["(shop.infrastructure)", "(shop.application)", "(shop.domain)"]
```

Si el dominio importa la base de datos, el gate se pone rojo. El documento explica la regla; la herramienta la aplica.

*Está lista cuando* cada regla que puede comprobar una herramienta la comprueba una herramienta.

### 4. Planificación · `roadmap/plan.md` y `specs/NNN-feature/`

El roadmap lleva las tareas dentro, como casillas, para que haya una lista y no dos:

```markdown
### Fase 2 — Cupones

**Objetivo:** que un cliente aplique un cupón a un pedido.

- [ ] Contrato `Coupon` con su código, porcentaje y fecha de caducidad.
- [ ] `issue_invoice` acepta un cupón válido y rechaza uno caducado.

**Cierre**
- Un cupón que caducó ayer se rechaza; uno que caduca hoy, no.
```

Al empezar una sesión, y después de cada `/clear`, un hook busca la fase actual, crea su `specs/002-cupones/tasks.md` si no existe y le dice al agente qué toca. Nunca sobrescribe un `tasks.md` que hayas editado ni empieza a trabajar por su cuenta.

Cada funcionalidad tiene tres ficheros:

| Fichero | Contiene |
| --- | --- |
| `spec.md` | problema, comportamiento, lo que queda fuera, criterios de aceptación, contratos y casos límite |
| `tasks.md` | tareas que caben en una sesión, con menos del 40 % de la ventana de contexto |
| `progress.md` | cinco líneas como máximo: hecho, decidido y siguiente |

**Una persona aprueba el spec** dejando la línea `**Estado:** aprobado (fecha)` (o `**Status:** approved (date)`). Hasta entonces, el agente de QA no puede crear ni una prueba.

*Está lista cuando* cada criterio de aceptación se podría convertir en una prueba sin preguntar nada.

### 5. Implementación · una tarea por vuelta

1. **Contratos.** Entradas, salidas y errores como modelos Pydantic en `schemas.py`.
2. **BDD.** Un escenario Gherkin por criterio de aceptación, en `tests/features/`.
3. **TDD.** Pruebas unitarias y de propiedades para los límites, en `tests/unit/`.
4. **RED.** Se ejecutan y fallan, porque la lógica no existe.
5. **GREEN.** El código mínimo para que pasen.

El RED importa porque una prueba que nunca ha fallado no demuestra nada: puede estar comprobando otra cosa.

### 6. Checkpoints · automáticos

| Momento | Se ejecuta | Si falla |
| --- | --- | --- |
| Después de cada edición | ruff, mypy y las pruebas de ese fichero | el error vuelve directo al agente |
| Al acabar un subagente | RED para QA; sello y gate para el implementador | todavía no puede entregar |
| Al acabar el turno | el gate completo sobre lo que cambió | vuelve una vez al agente y después te avisa |
| En cada pull request | gate y suite completa en tu CI | la comprobación se pone roja |

Las **pruebas de mutación** se lanzan a mano en los módulos que importan. Rompen tu código a propósito y miran si alguna prueba se entera. Mientras hacíamos el ejemplo de este repositorio, todas las pruebas estaban en verde y la cobertura cumplía, y sobrevivieron dos mutantes: nadie había probado un pedido de *exactamente* 100 €. La cobertura dice que una línea se ejecutó. La mutación dice que alguien se daría cuenta si estuviera mal.

### 7. Contexto limpio

Al terminar una tarea: márcala en `tasks.md`, actualiza `progress.md`, haz commit y ejecuta `/clear`. La sesión siguiente lee `CLAUDE.md`, `progress.md` y los ficheros que necesita, y nada más.

Funciona porque todo lo importante está en disco. Si al borrar la conversación se pierde algo importante, estaba en el sitio equivocado.

## Las cuatro capas

Las fases dicen *qué* ocurre. Las capas son *cómo* se consigue que ocurra.

### Capa 1 · Contexto

Mantiene pequeña y relevante la memoria de trabajo del agente.

- `CLAUDE.md`: las reglas y dónde está cada cosa. Corto.
- `specs/NNN-feature/`: la funcionalidad actual.
- `/clear` entre tareas.
- Los subagentes reciben una ruta y el identificador de la tarea, no un resumen. Leen los ficheros ellos mismos.

### Capa 2 · Roles

Tres subagentes, cada uno con su propia ventana de contexto, para que quien escribe el código no sea quien decide qué significa «correcto».

| Agente | Hace | No puede |
| --- | --- | --- |
| `spec-qa-architect` | contratos y pruebas que fallan | trabajar sin un spec aprobado ni terminar con pruebas que pasan |
| `python-implementer` | código hasta que las pruebas pasan | cambiar pruebas, contratos ni el spec |
| `adversarial-reviewer` | busca motivos para rechazar | editar ficheros |

El agente principal orquesta: delega, devuelve los bloqueos y cierra la tarea. Tras tres vueltas sin aprobación, para y te pregunta.

### Capa 3 · Intercepción

Hooks que Claude Code ejecuta tanto si el modelo se acuerda como si no. Están en `.claude/settings.json`.

| Evento | Script | Para qué |
| --- | --- | --- |
| `SessionStart` | `session-tasks.sh` | decir qué tarea toca |
| `PreToolUse` | `agent-gate.sh hook-agent-edit` | rechazar una edición que no es de ese rol |
| `PostToolUse` | `post-edit-check.sh` | comprobar el fichero recién editado |
| `SubagentStop` | `agent-gate.sh hook-agent-stop` | comprobar la entrega |
| `Stop` | `stop-quality-gate.sh` | comprobar el turno |

Un hook que termina con **código de salida 2** bloquea, y lo que escribió en stderr le llega al agente. Ese es todo el mecanismo. Al agente no se le dice «algo ha fallado», sino qué fichero, qué línea y por qué.

Los `.sh` tienen unas pocas líneas. La lógica está en Python para poder probarla.

### Capa 4 · Verificación

`scripts/gate.py` da el veredicto.

| Comprobación | Herramienta | Mira |
| --- | --- | --- |
| Estilo | ruff | los ficheros cambiados |
| Tipos | mypy `--strict` | todo el código; solo bloquean los errores nuevos |
| Capas | import-linter | todo el código |
| Comportamiento | pytest | las pruebas relacionadas con lo cambiado; la CI, todas |
| Cobertura | diff-cover | las líneas cambiadas de **cada** fichero, 90 % |
| Pruebas honestas | el sello | pruebas, contratos y la configuración que las ejecuta |

**Cobertura por fichero.** Una media engaña: un módulo nuevo sin ninguna prueba puede esconderse dentro de un 94 % total.

**El sello.** Cuando QA termina y sus pruebas fallan como deben, el hook anota en la carpeta de git un hash de cada fichero protegido: `tests/`, `schemas.py`, los ficheros de prueba, `conftest.py`, la configuración de las herramientas (`pyproject.toml` salvo `project.dependencies`), `scripts/gate.py`, `gate/` y los ficheros del protocolo en `.claude/`. Compara lo que hay en disco, así que `git add` o `.gitignore` no esconden un cambio. Las pruebas nuevas se sellan solas; cambiar algo que existía, tocar la configuración o añadir una prueba que use `global` o `setattr`, o que cambie `os.environ` o `sys.modules`, pide una persona y un motivo. La tabla de límites está en [DAEP.md](DAEP.md#what-can-still-get-past).

**Después de una revisión.** El revisor puede pedirle a QA una prueba que falta. Para entonces el código ya existe, así que una buena prueba puede pasar a la primera. El hook lo acepta solo mientras siga abierta la misma tarea y esta ya tuviera su RED. La tarea siguiente necesita el suyo.

**Para aceptar un cambio**, ejecuta `uv run python scripts/gate.py seal "motivo"`. El motivo queda en `specs/test-changes.md`. Si lo lanza el agente principal, Claude Code te pregunta antes; a un subagente se le deniega. Un subagente tampoco puede hacer commit ni mover `HEAD`, el commit del agente principal te pregunta si hay algo sin aceptar, y la CI lo comprueba con `gate.py history <base>` ([paso a copiar](DAEP.md#checking-the-history-in-ci)). Un hook que falla o se queda sin tiempo bloquea.

## Una tarea, de principio a fin

```mermaid
sequenceDiagram
    actor P as Persona
    participant O as Agente principal
    participant Q as spec-qa-architect
    participant I as python-implementer
    participant R as adversarial-reviewer
    participant G as Gate

    P->>O: Implementa T1
    O->>Q: ruta del spec y tarea
    Q->>G: quiere terminar
    G-->>Q: bloqueado, tus pruebas ya pasan
    Q->>G: quiere terminar, ahora las pruebas fallan
    G->>G: sella pruebas y contratos
    O->>I: ruta del spec y tarea
    I->>G: quiere terminar
    G-->>I: bloqueado, has cambiado una prueba sellada
    I->>G: sello intacto, gate en verde
    O->>R: revisa
    R-->>O: aprobado, o bloqueos numerados
    O->>P: tarea marcada, progreso actualizado
    P->>P: commit y /clear
```

Los dos bloqueos del diagrama son reales: los provocamos en sesiones de Claude Code para comprobar que los hooks se disparan.

## Ponerlo en tu proyecto

### Un proyecto Python que ya existe

Tiene que ser un repositorio git con `pyproject.toml`.

```bash
uv run https://raw.githubusercontent.com/yago061/deterministic-agentic-engineering-protocol/main/install.py
```

**Para actualizar**, ejecuta la misma orden: sustituye el gate, los hooks y la guía, y conserva tus ficheros. Cambios en [CHANGELOG.md](https://github.com/yago061/deterministic-agentic-engineering-protocol/blob/main/CHANGELOG.md).

Qué hace el instalador:

1. Copia los agentes, los hooks, los scripts, la plantilla de spec y los esqueletos de documentos que no tengas.
2. Añade el protocolo a tu `CLAUDE.md` y sus hooks a tu `.claude/settings.json`, junto a los tuyos.
3. Añade a `pyproject.toml` los ajustes de herramientas que falten. Detecta tu paquete y si usas `src/`.
4. Instala las herramientas de desarrollo con `uv add --dev` y anota como conocidos los errores de tipos de hoy. Con `--no-deps` se salta este paso.
5. Lista lo que no ha tocado porque ya lo tenías.

Si ya te fallan algunas pruebas, anótalas también:

```bash
uv run python scripts/gate.py baseline --tests
```

La deuda se guarda en `gate/`. Lo conocido no bloquea; lo nuevo, sí. Cuando arregles algo, repite la orden y la lista encoge. No la uses nunca para colar un error nuevo: es la única forma de engañar al gate, y se ve en el diff de `gate/`.

El instalador no toca tu CI. Añádele estos dos pasos, para que la última palabra no dependa del ordenador de nadie:

```yaml
- run: uv run python scripts/gate.py gate   # necesita todo el historial: fetch-depth: 0
- run: uv run pytest
```

Haz commit y abre Claude Code. No hace falta escribir specs de lo que ya existe: empieza por el próximo cambio.

### Un proyecto nuevo

Usa la [plantilla](https://github.com/yago061/deterministic-agentic-engineering-protocol), clona tu copia y ejecuta:

```bash
uv run install.py --start mi_paquete
uv sync
```

### A mano, o en otro lenguaje

El orden que antes da resultado:

1. **Una orden que lo compruebe todo** y devuelva un código de salida. Sin ella no hay nada que automatizar.
2. **Los dos hooks básicos**: después de editar y al acabar el turno.
3. **La plantilla de spec** y la regla de que la aprueba una persona.
4. **Los tres roles**, con la comprobación del RED y el sello.
5. **El hook del roadmap.**

Cada paso funciona sin los siguientes.

## Ajustes

En `pyproject.toml`:

```toml
[tool.daep]
source_roots = ["src"]  # carpetas que contienen tus paquetes; "." si no hay src/
coverage_min = 90       # tanto por ciento, para cada fichero cambiado
```

- **Contratos** son los ficheros llamados `schemas.py`, y cuenta como prueba todo lo que hay en `tests/`. Es lo que protege el sello.
- **Modelos.** Cada agente tiene una línea `model:`. Usamos el más capaz para QA y revisión, donde un error sale más caro, y uno más rápido para implementar, donde las pruebas lo corrigen.
- **Roadmap.** Los títulos pueden ser `Fase`, `Día`, `Semana`, `Hito` o `Sprint`, con un número. En inglés también funciona.

## Cuando algo bloquea

| Mensaje | Qué hacer |
| --- | --- |
| the tests already pass | La prueba comprueba algo que ya existe. Prueba lo que falta. |
| the tests do not even run | Es un error de import o de sintaxis, no un RED. Deja las firmas con `raise NotImplementedError`. |
| sealed tests, contracts or configuration were changed | `git restore <fichero>`. Si la prueba está mal de verdad, vuelve a QA. Para aceptar el cambio, `gate.py seal "motivo"`. |
| tests or contracts are not sealed | QA terminó sin un RED válido. Pide otra vez a QA. |
| changed files without any test | Escribe la prueba. El gate busca las que importan el módulo o llevan su nombre. |
| el turno acabó entre RED y GREEN | Es normal: las pruebas fallan a propósito. Sigue con el implementador. |
| los hooks no hacen nada | Acepta el aviso de confianza de la carpeta en Claude Code y mira `/hooks`. En Windows, comprueba que Git Bash está instalado. |

## Límites

- **Verde no significa correcto.** Significa que el código hace lo que piden las pruebas. Un spec equivocado da un código equivocado y muy bien probado.
- **La aprobación es texto.** Los subagentes no pueden editar `spec.md` con sus herramientas de edición, pero nada firma esa línea. Revísala en el diff.
- **La terminal no se intercepta.** El sello detecta lo que el implementador cambie desde ella, incluido un `git add`. No frena a un agente que vuelva a sellar con `gate.py seal` o que haga un commit; sus instrucciones prohíben las dos cosas. El revisor también tiene terminal, para lanzar las comprobaciones.
- **El gate final insiste una vez.** Después te avisa, para que un problema que el agente no sabe resolver no acabe en un bucle.
- **Las pruebas relacionadas son las directas**: las que importan el módulo o llevan su nombre. La CI ejecuta la suite completa.
- **Cuesta más.** Tres agentes y varias rondas de pruebas por tarea. Úsalo en cambios de comportamiento, no en erratas.

## Otros stacks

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
