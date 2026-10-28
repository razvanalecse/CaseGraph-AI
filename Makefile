PY=.venv/bin/python
NODE_PATH_BIN=$(HOME)/.local/node/bin

.PHONY: data test bench app dev ui

data:            ## generate and validate the synthetic dataset
	$(PY) -m casegen.build --out data && $(PY) -m casegen.validate data

test:
	.venv/bin/pytest -q

bench:           ## all benchmarks without LLM (free)
	for s in dev val; do $(PY) -m casegraph.bench.findings data/synthetic/$$s --out reports/bench_$$s.json; $(PY) -m casegraph.bench.actions data/synthetic/$$s --out reports/actions_$$s.json; done
	$(PY) -m casegraph.bench.findings data/heldout/test --out reports/bench_test.json
	$(PY) -m casegraph.bench.actions data/heldout/test --out reports/actions_test.json

bench-real:      ## benchmark on annotated real cases (data/real), no LLM
	$(PY) -m casegraph.bench.findings data/real --out reports/bench_real.json
	$(PY) -m casegraph.bench.extraction data/real

ui:              ## build the React frontend
	cd frontend && PATH=$(NODE_PATH_BIN):$$PATH npm run build

app: ui          ## serve API + built UI on http://localhost:8000
	.venv/bin/uvicorn casegraph.api:app --port 8000

dev:             ## API with reload; run `npm run dev` in frontend/ for the UI on :5173
	.venv/bin/uvicorn casegraph.api:app --reload --port 8000
