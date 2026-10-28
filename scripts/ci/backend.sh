#!/usr/bin/env bash
# What CI runs for the backend, from a clean checkout (macOS: the data generators use the system fonts Arial, Times
# New Roman, Verdana and Georgia, and OCR uses Apple Vision). Locally, on a fresh clone:
#   PYTHON=python3.12 bash scripts/ci/backend.sh
set -euo pipefail
"${PYTHON:-python}" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -e ".[dev]"
# The held-out set and the forged copies are not in git (they stay unseen during development): the seeded generators
# rebuild them, byte for byte the same cases as on the developer's machine.
.venv/bin/python -m casegen.build --out data
.venv/bin/python -m casegen.forged_case --out data
.venv/bin/python -m casegen.network --out data
.venv/bin/python -m casegen.refinancing --out data
.venv/bin/python -m casegen.property_case --out data
.venv/bin/python -m casegen.coborrower_case --out data
.venv/bin/python -m casegen.tamper --out data/forensics
.venv/bin/python -m casegen.validate data
# the rebuilt held-out set must be the frozen one, file for file (its fingerprint is recorded in reports/)
fingerprint=$(find data/heldout -type f | sort | xargs shasum | shasum | cut -d' ' -f1)
test "$fingerprint" = "$(cut -d' ' -f1 reports/heldout_D_frozen.sha)" || { echo "held-out set differs from the frozen one"; exit 1; }
make external kleister                                         # public datasets: bank statements, Kleister reports
make lint PY=.venv/bin/python
.venv/bin/python scripts/verify.py                               # tests + free benchmarks against the recorded reports
