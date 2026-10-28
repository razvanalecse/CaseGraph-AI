"""Every display string the server sends for the demo cases, for the English coverage audit.

    PYTHONPATH=src .venv/bin/python scripts/collect_server_text.py frontend/scripts/server-text.json

Findings, explanations, actions, the coordinator (steps, skipped tools, routing reasons, requests), the document
checklist (labels, reasons, people, alternatives, the consolidated request), loans, the property sheet, the
unexpected-situations page, the adoption page and the agents page. Runs on a temporary database; nothing is written to the app.
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import date
from pathlib import Path

from casegraph import adjacent, store

store.DB_PATH = Path(tempfile.mkdtemp()) / "t.db"
adjacent.anaf_check = lambda cui, name, **k: {"status": "ANAF indisponibil", "error": "offline"}

from casegraph import adoption, requirements, resilience   # noqa: E402
from casegraph.coordinator import coordinate              # noqa: E402

CASES = sorted(p.parent for p in Path("data/synthetic").rglob("case.json") if "signature_demo" not in str(p))
texts: set[str] = set()
add = lambda *xs: texts.update(x.strip() for x in xs if isinstance(x, str) and x.strip())


def walk(obj, keys=None):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if keys is None or k in keys:
                walk(v, None) if not isinstance(v, str) else add(v)
            elif isinstance(v, (dict, list)):
                walk(v, keys)
    elif isinstance(obj, list):
        for v in obj:
            walk(v, keys)
    elif isinstance(obj, str) and keys is None:
        add(obj)


for d in CASES:
    meta = json.loads((d / "case.json").read_text())
    out = coordinate(d.name, d / "docs", date.fromisoformat(meta["case_date"]))
    res = out.pop("_result")
    if res is None:
        continue
    for f in res.findings:
        add(f.summary, f.rule_result.message)
        for h in f.hypotheses:
            add(h.statement)
        for o in f.objections:
            add(getattr(o, "text", None))
    for a in res.actions:
        add(a.question_ro, getattr(a, "label_ro", None), getattr(a, "reason", None))
    add(res.report.get("summary_ro"))
    for s in out["steps"]:
        add(s["label"], s["reason"], s["observation"], s.get("note"))
    for x in out["skipped"]:
        add(x["label"], x["why"])
    if out["final"]:
        add(out["final"]["routing_ro"], *out["final"]["reasons"])
    for r in out["requests"]:
        add(*r["message"].split("\n"))
    ev = requirements.evaluate(d.name, json.loads(res.model_dump_json()), date.fromisoformat(meta["case_date"]))
    for i in ev["items"]:
        add(i["label"], i["reason"], i["who"], *i["alternatives"])
    add(*(requirements.consolidated_request(ev) or "").split("\n"))
    for x in ev["loans"]:
        add(x["title"], *(p["what"] for p in x["problems"]))
    if ev["property"]:
        add(*(p["what"] for p in ev["property"]["problems"]))
    walk(ev["options"])
for s in resilience.SCENARIOS:
    r = resilience.run(s.id)
    add(s.title, s.inject, s.expect, *r["observed"], *(c["label"] for c in r["checks"]))
walk(adoption.build(), {"title", "what", "time", "requirement", "value", "todo", "phase", "do", "measure", "bank_provides", "free_mode"})
from casegraph.routes.cases import AGENTS                    # noqa: E402  the agents page: AI agents and rule-based tools
for x in AGENTS:
    add(x["ro"], x["role"], *x["guardrails"])
from casegraph import coordinator as _co                    # noqa: E402  what the agent's trace can add
add(*(t for _, t in _co.FACTS.values()), *(v.format(fact=_co.FACTS["documents_read"][1]) for v in _co.FACT_TEXT.values()))
add(*(v.format(n=2) for v in _co.AUDIT_TEXT.values()), "a rulat deja", "unealtă necunoscută",
    "mai întâi: " + ", ".join(_co.MUST_BEFORE_FINISH), *(_co.TOOLS[n].purpose for n in _co.TOOLS))
from casegen import latent                                   # noqa: E402
names = sorted({w for group in (latent.FIRST_F, latent.FIRST_M, latent.LAST, latent.CITIES, latent.STREETS, latent.EMPLOYER_CORES)
                for x in group for w in x.replace(".", " ").split() if len(w) > 2})
Path(sys.argv[1]).write_text(json.dumps({"names": names, "strings": sorted(texts)}, ensure_ascii=False, indent=0))
print(f"{len(texts)} server strings from {len(CASES)} cases")
