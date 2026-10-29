PY=.venv/bin/python
NODE_PATH_BIN=$(HOME)/.local/node/bin

.PHONY: data kleister external test lint bench app dev ui verify verify-full setup demo

data:            ## generate and validate the synthetic dataset
	$(PY) -m casegen.build --out data && $(PY) -m casegen.validate data

kleister:        ## public Kleister dataset (PDFs download on demand, checked by SHA-256) + Charity Commission register
	test -d data/external/kleister || (git clone -q https://github.com/applicaai/kleister-charity data/external/kleister \
	  && git -C data/external/kleister checkout -q 2309f4861cc49864ac653a7fa108efc2144400b3)
	mkdir -p data/external/charity_register
	test -f data/external/charity_register/publicextract.charity.txt || (curl -fL -o data/external/charity_register/register.zip https://ccewuksprdoneregsadata1.blob.core.windows.net/data/txt/publicextract.charity.zip && unzip -o -d data/external/charity_register data/external/charity_register/register.zip)
	test -f data/external/charity_register/publicextract.charity_other_names.txt || (curl -fL -o data/external/charity_register/other.zip https://ccewuksprdoneregsadata1.blob.core.windows.net/data/txt/publicextract.charity_other_names.zip && unzip -o -d data/external/charity_register data/external/charity_register/other.zip)

external:        ## public bank statements (MIT, for the forensics false-alarm check), pinned to one commit
	test -d data/external/bankstatemently || (git clone -q https://github.com/bankstatemently/bank-statement-parsing-benchmark data/external/bankstatemently \
	  && git -C data/external/bankstatemently checkout -q 2d8d31d68dcedbf9028b87f6c7df286f53a6c7de)

test:
	.venv/bin/pytest -q

lint:            ## undefined names, unused imports and variables
	$(PY) -m pyflakes src tests scripts

verify:          ## tests + free benchmarks re-run and compared with the recorded reports -> reports/verify/VERIFY.md
	$(PY) scripts/verify.py

verify-full:     ## same, plus forensics on 440 real Kleister reports (several minutes)
	$(PY) scripts/verify.py --full

bench:           ## all benchmarks without LLM (free)
	for s in dev val; do $(PY) -m casegraph.bench.findings data/synthetic/$$s --out reports/bench_$$s.json; $(PY) -m casegraph.bench.actions data/synthetic/$$s --out reports/actions_$$s.json; done
	$(PY) -m casegraph.bench.findings data/heldout/test --out reports/bench_test.json
	$(PY) -m casegraph.bench.actions data/heldout/test --out reports/actions_test.json

bench-real:      ## benchmark on annotated real cases (data/real), no LLM
	$(PY) -m casegraph.bench.findings data/real --out reports/bench_real.json
	$(PY) -m casegraph.bench.extraction data/real

PYTHON ?= $(shell command -v python3.12 || command -v python3.11 || command -v python3.13 || command -v python3)

setup:           ## first time on a new machine: Python environment and frontend packages (Python 3.11+, Node 20+)
	@$(PYTHON) -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "CaseGraph needs Python 3.11 or newer (found " + sys.version.split()[0] + "): install it from python.org, or use Docker: docker compose up --build")'
	@PATH=$(NODE_PATH_BIN):$$PATH node -e 'process.exit(+process.versions.node.split(".")[0] >= 20 ? 0 : 1)' 2>/dev/null || { echo "CaseGraph needs Node.js 20 or newer for the UI: install it from nodejs.org, or use Docker: docker compose up --build"; exit 1; }
	test -x $(PY) || $(PYTHON) -m venv .venv
	$(PY) -m pip install -q -e ".[dev]"
	cd frontend && PATH=$(NODE_PATH_BIN):$$PATH npm ci --silent

demo: setup ui   ## everything for the jury demo in one command: install, build the UI, serve on http://localhost:8000
	CASEGRAPH_LLM_MODE=$${CASEGRAPH_LLM_MODE:-off} .venv/bin/uvicorn casegraph.api:app --port $${CASEGRAPH_PORT:-8000}

ui:              ## build the React frontend
	cd frontend && PATH=$(NODE_PATH_BIN):$$PATH npm run build

app: ui          ## serve API + built UI on http://localhost:8000
	.venv/bin/uvicorn casegraph.api:app --port 8000

dev:             ## API with reload; run `npm run dev` in frontend/ for the UI on :5173
	.venv/bin/uvicorn casegraph.api:app --reload --port 8000
