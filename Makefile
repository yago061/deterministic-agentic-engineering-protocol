# Without make (Windows): uv run --no-sync python scripts/gate.py gate
PY = uv run --no-sync python

.PHONY: next check gate seal baseline bdd mutation

next:  ## what the roadmap says comes next; another phase: make next N=3
	$(PY) scripts/roadmap_tasks.py $(if $(N),sync $(N),next)

check:  ## after an edit: make check F=path/to/file.py
	$(PY) scripts/gate.py check $(F)

gate:  ## before you call anything done
	$(PY) scripts/gate.py gate

seal:  ## a person accepts a change: make seal R="why"
	$(PY) scripts/gate.py seal "$(R)"

baseline:  ## record the debt the project already has
	$(PY) scripts/gate.py baseline --tests

bdd:
	$(PY) -m pytest tests/step_defs -q

mutation:  ## slow, by hand, one module at a time: make mutation M='package.module.*'
	uv run --no-sync mutmut run $(M)
