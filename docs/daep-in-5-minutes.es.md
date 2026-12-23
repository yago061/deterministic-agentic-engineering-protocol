# Tu agente dice que ha terminado. ¿Seguro?

### The Deterministic Agentic Engineering Protocol, en 5 minutos

Le pides una funcionalidad a un agente. Escribe el código. Escribe las pruebas. Todo en verde.

Luego miras de cerca. Las pruebas comprueban lo que el código hacía por casualidad. Una se «ajustó» para que pasara. Y el caso que le importa a tu cliente no está.

El agente no te ha mentido. **Nadie estaba comprobando nada.**

---

## La idea en una línea

> No le pidas al agente que siga las reglas. Haz imposible terminar sin seguirlas.

Una instrucción en un prompt se puede olvidar. Un script que devuelve un error, no.

El modelo nunca será determinista. **Los controles que lo rodean, sí.**

---

## 7 fases

**1 · Visión.** El problema y los objetivos, en menos de 100 líneas.

**2 · Flujos.** Diagramas en vez de textos largos. Los huecos se ven al momento.

**3 · Arquitectura.** Capas, y una herramienta que las hace cumplir.

**4 · Spec.** Qué hace, qué no hace y cómo lo sabremos. *Lo aprueba una persona.*

**5 · Construir.** Una tarea cada vez. Primero las pruebas, fallando. Después el código.

**6 · Controles.** Estilo, tipos, capas, pruebas y cobertura. Automáticos.

**7 · Limpiar.** Apunta lo importante en 5 líneas. Borra el contexto. Siguiente tarea.

---

## 4 capas que lo hacen cumplir

**Contexto.** Lo importante vive en ficheros, no en el chat. Cada tarea empieza de cero.

**Roles.** Tres agentes. Uno escribe las pruebas, otro el código y otro intenta rechazarlo. Nadie corrige su propio examen.

**Intercepción.** Unos hooks se ejecutan antes de editar, después y cuando el agente quiere terminar.

**Verificación.** Una sola orden da el veredicto. Si falla, el agente recibe el error y vuelve al trabajo.

Las dos primeras hacen menos probable el error. Las dos últimas paran el que ocurre de todos modos.

---

## El truco: un sello

Es la parte que más cambia.

1. El agente de QA escribe las pruebas. **No puede terminar hasta que fallen.** Una prueba que nunca ha fallado no demuestra nada.
2. Las pruebas se sellan en git.
3. El implementador escribe código hasta que pasan.
4. **Si ha tocado una sola prueba, no puede terminar.** Da igual cómo lo haya hecho.

Cambiar el examen deja de ser una forma de aprobarlo.

---

## Dos cosas que aprendimos al hacerlo

**Una media esconde cosas.** Un 94 % de cobertura parecía estupendo. Dentro había un módulo sin ninguna prueba. Ahora cada fichero cambiado tiene que llegar al 90 % por sí solo.

**El verde no basta.** Un ejemplo hacía un 10 % de descuento desde 100 €. Todas las pruebas en verde y la cobertura cumplida. Entonces rompimos el código a propósito y dos de los cambios pasaron desapercibidos: nadie había probado un pedido de *exactamente* 100 €.

---

## Lo que no hace

No hace más listo al modelo. No arregla un mal spec: tendrás algo equivocado y muy bien probado. Y cuesta más tiempo y tokens que pedir el código sin más.

Para una errata, no lo uses. Para código que tendrás que mantener, compensa.

---

## Pruébalo

En un proyecto Python con Claude Code:

```bash
uv run https://raw.githubusercontent.com/yago061/deterministic-agentic-engineering-protocol/main/install.py
```

Nunca sobrescribe tus ficheros, y los errores de tipos que ya tienes no te bloquean.

¿Otro lenguaje? ¿Cursor o Codex? El método es el mismo y la guía trae la tabla de equivalencias.

**github.com/yago061/deterministic-agentic-engineering-protocol**

Gratis y de código abierto, con licencia MIT.
