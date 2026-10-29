"""Cases: upload, investigation, coordinator agent, documents and evidence, what-if, reviews, copilot, reports."""
from __future__ import annotations

import json
import os
import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import pymupdf
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel

from casegraph import forensics, security, store, workflow
from casegraph.config import ROOT
from casegraph.counterfactual import Scenario, run_counterfactual
from casegraph.graph import build_graph, to_json
from casegraph.llm import LLMClient
from casegraph.models import CaseResult
from casegraph.pipeline import Options, run_case
from casegraph.routes.back_office import efficiency
from casegraph.extract.incremental import DOCUMENT_READ_CACHE
from casegraph.routes.common import _case, _client, _extractions, _require_anonymization

router = APIRouter()


@router.get("/api/status")
def status():
    from casegraph.llm import spent_usd
    c = LLMClient()
    blocked = c.mode == "off" or spent_usd() >= float(os.environ.get("CASEGRAPH_BUDGET_USD", "1.50"))
    return {"llm_mode": c.mode, "model": c.model, "api_key_present": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "llm_blocked": blocked, **store.stats()}


@router.get("/api/cases")
def cases():
    return store.list_cases()


@router.post("/api/cases")
async def create_case(request: Request, files: list[UploadFile] = File(...), case_date: str = Form(None),
                      anonymize: bool = Form(True), names: str = Form(""), description: str = Form(None),
                      client: str = Form(None), assign_to_me: bool = Form(False)):
    from casegraph.intake import pdf_problem
    _require_anonymization(request, anonymize)
    payload = []
    for f in files:
        data = await f.read()
        problem = pdf_problem(data)
        if problem:                                # every file is checked before anything is stored
            raise HTTPException(400, f"{f.filename}: {problem}")
        payload.append((f.filename, data))
    cid, summary = store.create_upload_case(payload, date.fromisoformat(case_date) if case_date else date.today(),
                                            anonymize, [n.strip() for n in names.split(",") if n.strip()], description)
    if client:
        try:
            workflow.link_client(cid, client.strip(), request.state.user["username"])
            summary["client"] = client.strip()
        except ValueError as e:
            summary["client_error"] = str(e)
    if assign_to_me:
        summary["assign_to_me"] = True
    return {"case_id": cid, "anonymization": summary}


SAMPLES = {
    "complet": ("Dosar complet și coerent", "data/synthetic/dev/s01-00-m/docs", None),
    "probleme": ("Extras lipsă și fluturașul altei persoane", "data/synthetic/dev/s01-01-m/docs", "data/synthetic/dev/s02-00-m/docs/04_payslip.pdf"),
    "falsificat": ("Adeverință și fluturaș editate sub casetă albă", "data/synthetic/forensics/f01-00-m/docs", None),
}


@router.get("/api/cases/overview")
def cases_overview():
    """Every case with what an operator needs to triage it: verdict, open questions, integrity and
    network signals, portal link, assignee and SLA."""
    from casegraph import case_network
    rows = store.list_cases()
    with store.connect() as con:
        latest = {r["case_id"]: json.loads(r["result_json"]) for r in con.execute(
            """SELECT r.case_id, r.result_json FROM results r WHERE r.system='B3' AND r.created_at =
               (SELECT MAX(created_at) FROM results WHERE case_id=r.case_id AND system='B3')""")}
        workflow.init()
        clients = {r["case_id"]: r["username"] for r in con.execute("SELECT case_id, username FROM client_cases")}
        open_req = {r["case_id"]: r["n"] for r in con.execute("SELECT case_id, COUNT(*) n FROM doc_requests WHERE status='open' GROUP BY case_id")}
    queue = {q["case_id"]: q for q in security.queue()}
    linked = {}
    for g in case_network.network()["groups"]:
        for m in g["members"]:
            linked.setdefault(m["case_id"], []).append(g["kind"])
    out = []
    for c in rows:
        r = latest.get(c["case_id"])
        q = queue.get(c["case_id"], {})
        out.append({"case_id": c["case_id"], "description": c["description"], "family": c["family"], "split": c["split"],
                    "source": c["source"], "routing": r["routing"] if r else None, "last_run": c.get("last_run"),
                    "open": sum(f["status"] in workflow.OPEN for f in r["findings"]) if r else None,
                    "explained": sum(f["status"] == "explained" for f in r["findings"]) if r else None,
                    "forensics": (r or {}).get("report", {}).get("forensics", {}).get("level"),
                    "linked": sorted(set(linked.get(c["case_id"], []))), "client": clients.get(c["case_id"]),
                    "open_requests": open_req.get(c["case_id"], 0), "assignee": q.get("assignee"), "due_at": q.get("due_at"),
                    "overdue": q.get("overdue", False), "documents": len(r["documents"]) if r else None,
                    "next_action": next((a["question_ro"] for a in (r or {}).get("actions", []) if a.get("customer_contact")), None)})
    return out


@router.get("/api/ask")
def ask_portfolio(q: str = ""):
    """A question about the portfolio in plain Romanian, answered from the extracted data (no paid AI)."""
    from casegraph import nlq
    if not q.strip():
        return {"examples": nlq.EXAMPLES}
    with store.connect() as con:
        latest = {r["case_id"]: json.loads(r["result_json"]) for r in con.execute(
            """SELECT r.case_id, r.result_json FROM results r WHERE r.system='B3' AND r.created_at =
               (SELECT MAX(created_at) FROM results WHERE case_id=r.case_id AND system='B3')""")}
    t0 = time.perf_counter()
    out = nlq.answer(q[:300], nlq.index(cases_overview(), latest))
    out["ms"] = round((time.perf_counter() - t0) * 1000, 1)
    out["examples"] = nlq.EXAMPLES
    return out


@router.get("/api/clients")
def client_accounts():
    """Client accounts an operator can link a case to (names only, no credentials)."""
    return [{"username": u["username"], "name": u["name"]} for u in security.list_users() if u["role"] == "client" and u["active"]]


@router.post("/api/intake/pile")
async def intake_pile(request: Request, files: list[UploadFile] = File(...), apply: bool = Form(False), anonymize: bool = Form(True)):
    """A mixed pile (ZIP or loose PDFs) sorted per applicant; with apply, every group becomes an analysed case."""
    from casegraph import bulk
    if apply:
        _require_anonymization(request, anonymize)
    t0 = time.perf_counter()
    raw = [(f.filename or "fisier", await f.read()) for f in files]
    rejected: list[dict] = []
    pdfs = bulk.unpack(raw, rejected)
    if not pdfs:
        why = "; ".join(f"{r['file']}: {r['reason']}" for r in rejected[:5])
        raise HTTPException(400, "nu am găsit niciun PDF utilizabil (acceptăm PDF-uri sau o arhivă ZIP cu PDF-uri)" + (f". {why}" if why else ""))
    docs = bulk.read_pile(pdfs)
    groups, loose = bulk.group(docs)
    out = {"files": len(pdfs), "groups": bulk.strip(groups), "loose": loose, "rejected": rejected, "read_ms": round((time.perf_counter() - t0) * 1000),
           "types": dict(Counter(d["doc_type"] for d in docs))}
    if apply:
        user = request.state.user["username"] if getattr(request.state, "user", None) else "operator"
        out["cases"] = bulk.file_cases(pdfs, groups, user, anonymize)
        out["total_ms"] = round((time.perf_counter() - t0) * 1000)
    return out


@router.get("/api/intake/pile/demo.zip")
def intake_pile_demo():
    from casegraph import bulk
    return Response(bulk.demo_pile(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="teanc_demo_30_documente.zip"'})


@router.get("/api/intake/samples")
def intake_samples():
    out = []
    for key, (label, folder, extra) in SAMPLES.items():
        files = sorted(p.name for p in (ROOT / folder).glob("*.pdf"))
        if key == "probleme":
            files = [f for f in files if "statement" not in f] + ["alt_04_payslip.pdf"]
        out.append({"key": key, "label": label, "files": files})
    return out


@router.get("/api/intake/samples/{key}/{name}")
def intake_sample_file(key: str, name: str):
    if key not in SAMPLES:
        raise HTTPException(404, "set inexistent")
    label, folder, extra = SAMPLES[key]
    path = ROOT / extra if name.startswith("alt_") and extra else ROOT / folder / Path(name).name
    if not path.exists():
        raise HTTPException(404, "fișier inexistent")
    return FileResponse(path, media_type="application/pdf", filename=name)


class InvestigateRequest(BaseModel):
    system: str = "B3"
    use_llm: bool = False
    engine: str | None = None


@router.post("/api/cases/{case_id}/investigate")
def investigate(case_id: str, req: InvestigateRequest = InvestigateRequest()):
    c = _case(case_id)
    docs = Path(c["docs_dir"])
    t0 = time.perf_counter()
    if req.system == "B3":
        from casegraph.analysis import run_analysis
        engine = req.engine or ("claude" if req.use_llm else "rules" if "use_llm" in req.model_fields_set else None)
        if engine not in (None, "rules", "local", "claude"):
            raise HTTPException(400, "engine must be local, rules or claude")
        if engine == "claude":
            _client(True, case_id)  # enforce the existing HTTP privacy gate
        res = run_analysis(c, engine=engine)
    else:
        res = run_case(case_id, docs, date.fromisoformat(c["case_date"]), Options(system=req.system),
                       extractions=_extractions(case_id, docs))
    ms = (time.perf_counter() - t0) * 1000
    if req.system == "B3":
        forensics.apply_to_result(res, docs)
        store.save_result(case_id, req.system, res.model_dump_json(), res.routing, ms)
        security.assign_on_result(case_id, res.routing)
    return {"duration_ms": round(ms, 1), "result": json.loads(res.model_dump_json())}


@router.get("/api/cases/{case_id}/investigate/stream")
def investigate_stream(case_id: str, use_llm: bool = False, engine: str | None = None):
    """Server-sent events: every agent event as it happens, then the saved result."""
    import queue
    import threading

    c = _case(case_id)
    docs = Path(c["docs_dir"])
    engine = engine or ("claude" if use_llm else None)
    if engine not in (None, "rules", "local", "claude"):
        raise HTTPException(400, "engine must be local, rules or claude")
    if engine == "claude":
        _client(True, case_id)
    q: queue.Queue = queue.Queue()

    def work():
        try:
            t0 = time.perf_counter()
            from casegraph.analysis import run_analysis
            # The normal streaming path uses the configured (local by default) coordinator.
            res = run_analysis(c, engine=engine, emit=lambda e: q.put(("event", e)))
            forensics.apply_to_result(res, docs)
            ms = (time.perf_counter() - t0) * 1000
            store.save_result(case_id, "B3", res.model_dump_json(), res.routing, ms)
            security.assign_on_result(case_id, res.routing)
            q.put(("event", {"t": 0, "agent": "intake", "kind": "done", "text": "Coordinated case analysis completed", "data": {"routing": res.routing}}))
            q.put(("done", {"routing": res.routing, "duration_ms": round(ms, 1), "llm": res.llm}))
        except Exception as e:  # surfaced to the client, never swallowed
            q.put(("error", {"message": str(e)}))

    threading.Thread(target=work, daemon=True).start()

    def gen():
        while True:
            kind, payload = q.get()
            yield f"event: {kind}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"
            if kind in ("done", "error"):
                break

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


class CoordinateRequest(BaseModel):
    policy: str = "rules"          # rules | llm (Claude) | local (a free open model through Ollama)
    use_llm: bool = False          # the AI reader (and the llm policy) need it
    apply: bool = False            # send the drafted requests to the client portal


@router.get("/api/cases/{case_id}/coordinate/recorded")
def coordinate_recorded(case_id: str):
    """The recorded run with Claude choosing the steps (scripts/record_coordinator_ai.py); 404 when not recorded."""
    from casegraph.coordinator import TOOLS
    p = ROOT / "reports" / "coordinator_ai.json"
    rec = json.loads(p.read_text()) if p.exists() else {"cases": {}}
    row = rec["cases"].get(case_id)
    if not row:
        raise HTTPException(404, "nu există o rulare înregistrată cu Claude pentru acest dosar")
    steps = [s | {"label": TOOLS[s["tool"]].ro if s["tool"] in TOOLS else s["tool"]} for s in row["steps"]]
    return row | {"steps": steps, "model": rec.get("model"), "recorded_on": "2026-10-28", "current": rec.get("format") == "tool_use"}


def _coordinate_client(case_id: str, req: CoordinateRequest):
    if req.policy not in ("rules", "llm", "local"):
        raise HTTPException(400, "policy trebuie să fie rules, llm sau local")
    if req.policy == "local":                  # the model runs on this machine: no document leaves it, no cost
        from casegraph.llm import LLMClient
        return LLMClient(mode="local")
    return _client(req.use_llm or req.policy == "llm", case_id)


def _coordinate_run(case_id: str, req: CoordinateRequest, client, emit=None) -> dict:
    from casegraph.coordinator import coordinate
    c = _case(case_id)
    out = coordinate(case_id, Path(c["docs_dir"]), date.fromisoformat(c["case_date"]), case=c,
                     policy="llm" if client and req.policy != "rules" else "rules", client=client, apply=req.apply,
                     ai_reader=True, specialists=True, emit=emit)
    out["engine"] = client.model if client and req.policy != "rules" else None
    out.pop("_result", None)
    return json.loads(json.dumps(out, ensure_ascii=False, default=str))


@router.post("/api/cases/{case_id}/coordinate")
def coordinate_case(case_id: str, req: CoordinateRequest = CoordinateRequest()):
    """The coordinator agent, in one request: the tools it chose, why, what each found, and the tools it skipped.
    For a model that takes tens of seconds, the UI uses the job below instead."""
    _case(case_id)
    return _coordinate_run(case_id, req, _coordinate_client(case_id, req))


# Coordinator runs as background jobs: the POST returns at once, the steps stream as they happen (SSE), and a
# dropped connection can reattach to the same job. Kept in memory: a run is a view, its effects are in the database.
COORD_JOBS: dict[str, dict] = {}
COORD_LOCK = threading.Condition()
MAX_COORD_JOBS = 50


@router.post("/api/cases/{case_id}/coordinate/jobs")
def coordinate_job(case_id: str, req: CoordinateRequest = CoordinateRequest()):
    import uuid
    _case(case_id)
    client = _coordinate_client(case_id, req)                # refusals (privacy, policy) come back now, as HTTP errors
    job_id = uuid.uuid4().hex[:12]
    job = {"job_id": job_id, "case_id": case_id, "policy": req.policy, "steps": [], "status": "running",
           "out": None, "error": None, "started": time.time()}
    with COORD_LOCK:
        COORD_JOBS[job_id] = job
        for old in sorted(COORD_JOBS.values(), key=lambda j: j["started"])[:-MAX_COORD_JOBS]:
            COORD_JOBS.pop(old["job_id"], None)

    def step(st):
        with COORD_LOCK:
            job["steps"].append(json.loads(json.dumps(st, ensure_ascii=False, default=str)))
            COORD_LOCK.notify_all()

    def work():
        try:
            out = _coordinate_run(case_id, req, client, emit=step)
            with COORD_LOCK:
                job["out"], job["status"] = out, "done"
                COORD_LOCK.notify_all()
        except Exception as e:                                   # surfaced to the client, never swallowed
            with COORD_LOCK:
                job["error"], job["status"] = f"{type(e).__name__}: {str(e)[:300]}", "error"
                COORD_LOCK.notify_all()

    threading.Thread(target=work, daemon=True).start()
    return {"job_id": job_id, "status": "running"}


@router.get("/api/coordinate/jobs/{job_id}/stream")
def coordinate_job_stream(job_id: str):
    """step events as they happen (from the first one, so a reconnect replays them), then done or error."""
    if job_id not in COORD_JOBS:
        raise HTTPException(404, "job necunoscut sau expirat")

    def gen():
        sent = 0
        while True:
            with COORD_LOCK:
                job = COORD_JOBS.get(job_id)
                if job is None:
                    yield f"event: error\ndata: {json.dumps({'message': 'job expirat'})}\n\n"
                    return
                while sent == len(job["steps"]) and job["status"] == "running":
                    if not COORD_LOCK.wait(timeout=15):
                        break
                new, status = job["steps"][sent:], job["status"]
                sent += len(new)
            for st in new:
                yield f"event: step\ndata: {json.dumps(st, ensure_ascii=False)}\n\n"
            if not new and status == "running":
                yield ": keep-alive\n\n"                       # proxies drop silent connections
            if status == "done":
                yield f"event: done\ndata: {json.dumps(job['out'], ensure_ascii=False)}\n\n"
                return
            if status == "error":
                yield f"event: error\ndata: {json.dumps({'message': job['error']}, ensure_ascii=False)}\n\n"
                return

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


AGENTS = [
    {"id": "coordinate", "name": "Coordinator Agent", "ro": "Agent coordonator", "kind": "agent",
     "role": "Un agent Claude cu tool use nativ: lucrează dosarul într-o singură conversație, cheamă câte o unealtă, citește rezultatul și alege următorul pas, cu motivul lui.",
     "guardrails": ["Codul verifică precondiția fiecărei unelte; o cerere nepermisă se întoarce la agent ca eroare", "Traseul final îl calculează codul, nu agentul", "Fără răspuns de la AI, regulile termină rularea"],
     "llm_agent": "coordinator"},
    {"id": "intake", "name": "Intake and Routing", "ro": "Primire și rutare", "kind": "tool",
     "role": "Primește dosarul, verifică fișierele, pornește fluxul și decide traseul final.",
     "guardrails": ["Doar PDF, maximum 15 MB și 30 de pagini", "Nicio decizie de credit; doar rutare către operator"]},
    {"id": "extract", "name": "Document Reader Agent", "ro": "Agent de citire documente", "kind": "agent",
     "role": "Clasifică documentele și extrage valorile cu proveniență (pagină, poziție). LLM doar pentru ce parserul nu poate citi sigur.",
     "guardrails": ["Valoarea LLM trebuie să apară pe rândul citat (grounding)", "Valori ambigue sau neplauzibile sunt aruncate, nu ghicite", "Textul documentului e tratat ca date nesigure"],
     "llm_agent": "extraction"},
    {"id": "resolve", "name": "Identity Matching", "ro": "Potrivire de identitate", "kind": "tool",
     "role": "Leagă persoana și angajatorul între documente: întâi CNP, CUI, IBAN; numele doar ca indiciu.",
     "guardrails": ["Numele singur nu stabilește identitatea", "Un CUI diferit învinge orice asemănare de nume"]},
    {"id": "verify", "name": "Cross-document Rules", "ro": "Reguli între documente", "kind": "tool",
     "role": "Rulează cele 15 verificări (CNP, angajator, salariu, brut→net, încasări, valabilitate, solduri).",
     "guardrails": ["Aritmetică exactă în Decimal", "Lipsa unei dovezi nu e tratată drept contradicție"]},
    {"id": "investigate", "name": "Investigator Agent", "ro": "Agent investigator", "kind": "agent",
     "role": "Testează explicații alternative (tranșe, plată decalată, brut/net, curs, mărire). LLM-ul atribuie plătitori pe care potrivirea de nume îi ratează.",
     "guardrails": ["Statutul îl decide un test numeric, nu plauzibilitatea", "Poate cita doar tranzacții existente"],
     "llm_agent": "investigator"},
    {"id": "criticize", "name": "Evidence Critic Agent", "ro": "Agent critic de dovezi", "kind": "agent",
     "role": "Contestă explicațiile: citări inexistente, unități amestecate, dovezi contrare omise.",
     "guardrails": ["Obiecțiile fără dovezi existente sunt aruncate", "O obiecție validă blochează închiderea cazului"],
     "llm_agent": "critic"},
    {"id": "plan", "name": "Request Planner", "ro": "Planificator de cereri", "kind": "tool",
     "role": "Alege documentul care reduce cel mai mult incertitudinea per minut de efort (câștig informațional / cost).",
     "guardrails": ["Nu contactează clientul; doar propune", "Clasament auditabil, cu costuri explicite"]},
    {"id": "report", "name": "Report Writer Agent", "ro": "Agent de raportare", "kind": "agent",
     "role": "Scrie rezumatul pentru operator, în română și engleză, separând faptele de ipoteze.",
     "guardrails": ["Fiecare citare trebuie să existe, altfel se folosește șablonul", "Nu recomandă aprobarea sau respingerea"],
     "llm_agent": "reporter"},
    {"id": "cashflow", "name": "Cash-flow Analysis", "ro": "Analiză de cash-flow", "kind": "tool",
     "role": "Citește tot extrasul: salariul pe luni și stabilitatea lui, ratele la alte bănci și IFN, chiria, pariurile, creditele rapide, popririle.",
     "guardrails": ["Doar tranzacții existente în extras", "Semnalează, nu judecă: decizia rămâne la analist"]},
    {"id": "eligibility", "name": "Affordability Calculator", "ro": "Calculator de îndatorare", "kind": "tool",
     "role": "Venitul eligibil (minimul dintre fluturaș și încasări) și gradul de îndatorare față de limitele BNR, pentru suma cerută.",
     "guardrails": ["Venitul prudent, nu cel declarat", "Calcul orientativ; nu aprobă creditul"]},
    {"id": "sanctions", "name": "EU Sanctions Check", "ro": "Verificare sancțiuni UE", "kind": "tool",
     "role": "Compară solicitantul și angajatorul cu lista consolidată UE a sancțiunilor financiare (~30.800 de nume).",
     "guardrails": ["Potrivirea e un indiciu, confirmat de conformitate", "Lista oficială, descărcată, fără servicii terțe"]},
    {"id": "anaf", "name": "ANAF Employer Check", "ro": "Verificare angajator ANAF", "kind": "tool",
     "role": "Caută CUI-ul angajatorului în registrul public ANAF: existență, stare fiscală, TVA, denumire oficială.",
     "guardrails": ["Serviciu public gratuit, rezultat păstrat 24 de ore", "Un CUI negăsit e semnalat, nu respins automat"]},
]


@router.post("/api/demo/reset")
def demo_reset():
    from casegraph import demo
    return demo.reset()


@router.get("/api/public/proof")
def public_proof():
    """Aggregate measured results for the sign-in screen: no case data, only benchmark totals."""
    from casegraph import model_card
    c = model_card.build()
    rr = c["evaluation"].get("real_reports") or {}
    pick = lambda k: (rr.get(k) or {}).get("accuracy")
    return {"ai_accuracy": pick("ai"), "ai_reports": (rr.get("ai") or {}).get("reports"), "free_accuracy": pick("free"),
            "proved_precision": ((rr.get("free") or {}).get("proved") or {}).get("precision"),
            "usd_per_report": c["cost"].get("usd_per_report_live"),
            "status_accuracy": (c["evaluation"].get("synthetic") or {}).get("status_accuracy")}


def _executive(monthly: int, rate: float, fx: float, ai_share: float) -> dict:
    from casegraph import executive, learning, model_card
    return executive.build(efficiency(), model_card.build(), learning.overview(), max(1, monthly), max(1.0, rate), max(0.1, fx), max(0.0, min(ai_share, 1.0)))


@router.get("/api/executive")
def executive_view(monthly: int = 2000, rate: float = 60, fx: float = 4.6, ai_share: float = 0.5):
    """One-page summary for management: impact, trust, what is automated, next step."""
    return _executive(monthly, rate, fx, ai_share)


@router.get("/api/executive.pdf")
def executive_pdf(monthly: int = 2000, rate: float = 60, fx: float = 4.6, ai_share: float = 0.5):
    from casegraph import executive
    return Response(executive.pdf(_executive(monthly, rate, fx, ai_share)), media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="raport_conducere_casegraph.pdf"'})


@router.get("/api/model-card")
def model_card_view():
    from casegraph import model_card
    return model_card.build()


@router.get("/api/agents/scenarios")
def adaptive_scenarios():
    report = _report("adaptive_scenarios.json")
    if not report:
        raise HTTPException(404, "Run scripts/eval_adaptive_scenarios.py first")
    return report


@router.get("/api/agents/eval")
def agents_eval():
    """The coordinator's engines compared on the same cases (scripts/eval_agents.py): rules and each local model."""
    r = _report("agent_eval.json")
    if not r:
        raise HTTPException(404, "evaluarea agenților nu a rulat încă")
    keep = ("case", "route", "reference", "steps", "rejected", "claims", "claim_examples", "skipped_vs_rules", "extra_vs_rules", "seconds")
    return r | {"engines": {k: e | {"per_case": [{f: c.get(f) for f in keep} for c in e.get("per_case", [])]} for k, e in r["engines"].items()}}


@router.get("/api/agents")
def agents_info():
    from casegraph.llm import LEDGER
    ledger = json.loads(LEDGER.read_text()) if LEDGER.exists() else {}
    by = ledger.get("by_agent", {})
    execution = {}
    stats = {a["id"]: {"events": 0, "cases": 0} for a in AGENTS}
    extra = {"llm_fields": 0, "hyp_llm": 0, "objections_llm": 0, "objections_code": 0, "hyp_supported": 0,
             "hyp_refuted": 0, "hyp_unresolved": 0, "dropped": 0, "actions": 0}
    with store.connect() as con:
        rows = con.execute("""SELECT result_json FROM results r WHERE run_id = (
            SELECT run_id FROM results WHERE case_id=r.case_id ORDER BY created_at DESC LIMIT 1)""").fetchall()
    for (rj,) in rows:
        seen = set()
        for e in json.loads(rj).get("events", []):
            stats.setdefault(e["agent"], {"events": 0, "cases": 0})["events"] += 1
            seen.add(e["agent"])
            d = e.get("data", {})
            if e["kind"] == "document":
                extra["llm_fields"] += d.get("llm_fields", 0)
                extra["dropped"] += len(d.get("dropped", {}))
            if e["kind"] == "hypothesis":
                extra["hyp_llm"] += bool(d.get("llm"))
                extra[f"hyp_{d.get('status')}"] = extra.get(f"hyp_{d.get('status')}", 0) + 1
            if e["kind"] == "objection":
                extra["objections_llm" if d.get("source") == "llm_critic" else "objections_code"] += 1
            if e["kind"] == "action":
                extra["actions"] += 1
        orchestration = json.loads(rj).get("report", {}).get("orchestration", {})
        activity = list(orchestration.get("assistant_activity", []))
        if orchestration.get("agent"):
            usage = json.loads(rj).get("llm", {})
            activity.append({"assistant": "coordinate", "model_calls": usage.get("coordinator_live_calls", 0),
                             "replayed_calls": usage.get("coordinator_replayed_calls", 0), "mode": usage.get("mode")})
        for event in activity:
            component = {"extraction": "extract", "investigator": "investigate", "critic": "criticize", "reporter": "report"}.get(event["assistant"], event["assistant"])
            total = execution.setdefault(component, {"model_calls": 0, "replayed_calls": 0, "runs": 0})
            total["model_calls"] += event.get("model_calls", 0)
            total["replayed_calls"] += event.get("replayed_calls", 0)
            total["runs"] += 1
        for a in seen:
            stats[a]["cases"] += 1
    # time per stage and the latest concrete actions of each agent, from the stored analyses
    timing: dict[str, list] = {}
    recent: dict[str, list] = {}
    with store.connect() as con:
        latest = con.execute("""SELECT case_id, created_at, result_json FROM results r WHERE run_id = (
            SELECT run_id FROM results WHERE case_id=r.case_id ORDER BY created_at DESC LIMIT 1) ORDER BY created_at DESC""").fetchall()
    for row in latest:
        res = json.loads(row["result_json"])
        for l in res.get("log", []):
            timing.setdefault(l["stage"], []).append(l["duration_ms"])
        for e in res.get("events", []):
            if e["kind"] in ("start", "done") or len(recent.setdefault(e["agent"], [])) >= 6:
                continue
            recent[e["agent"]].append({"case_id": row["case_id"], "at": row["created_at"], "kind": e["kind"], "text": e["text"]})
    avg = {k: round(sum(v) / len(v), 3) for k, v in timing.items() if v}
    # measured contribution, from the benchmark reports (held-out synthetic set and real reports)
    bt = (_report("bench_test.json") or {}).get("systems", {})
    m = lambda k, f: (bt.get(k, {}).get("metrics", {}) or {}).get(f)
    # same 30 unseen reports with and without the reading agent (latest version first)
    k_set = next((n for n in ("kleister_heldout9", "kleister_heldout7d", "kleister_heldout7c", "kleister_heldout7b", "kleister_heldout7") if _report(f"{n}_llm.json")), "kleister_heldout7")
    k_llm = (_report(f"{k_set}_llm.json") or {}).get("total", {})
    k_r = (_report(f"{k_set}_rules.json") or {}).get("total", {})
    kr_c, kr_t = k_r.get("correct", 0), k_r.get("total", 0)
    k_free = (_report("kleister_heldout8d_rules.json") or _report("kleister_heldout8c_rules.json") or _report("kleister_heldout8b_rules.json") or _report("kleister_heldout8_rules.json") or {}).get("total", {})
    impact = {
        "verify": {"text": "Comparația simplă a câmpurilor, fără agenți", "with": m("B3", "status_accuracy"), "without": m("B0", "status_accuracy"),
                   "fp_with": m("B3", "false_positive_rate"), "fp_without": m("B0", "false_positive_rate")},
        "resolve": {"text": "Identitate stabilită doar după nume, fără CNP/CUI/IBAN", "with": m("B3", "status_accuracy"), "without": m("A2_name_only", "status_accuracy"),
                    "fp_with": m("B3", "false_positive_rate"), "fp_without": m("A2_name_only", "false_positive_rate")},
        "investigate": {"text": "Fără investigator și critic", "with": m("B3", "status_accuracy"), "without": m("A3_no_investigation", "status_accuracy"),
                        "fp_with": m("B3", "false_positive_rate"), "fp_without": m("A3_no_investigation", "false_positive_rate"),
                        "cleared_with": m("B3", "cases_cleared"), "cleared_without": m("A3_no_investigation", "cases_cleared")},
        "extract": {"text": "Rapoarte financiare reale (aceleași rapoarte nevăzute): doar reguli gratuite, fără agentul de citire", "real": True,
                    "with": (k_llm["correct"] / k_llm["total"]) if k_llm.get("total") else None, "without": (kr_c / kr_t) if kr_t else None,
                    "free_heldout": (k_free["correct"] / k_free["total"]) if k_free.get("total") else None,
                    "free_heldout_n": k_free.get("total")},
    }
    from casegraph.llm import spent_usd
    budget = float(os.environ.get("CASEGRAPH_BUDGET_USD", "1.50"))
    mode = LLMClient().mode
    from casegraph.analysis import default_engine
    return {"analysis_engine": default_engine(), "agents": [{**a, "stats": stats.get(a["id"], {}), "llm": by.get(a.get("llm_agent", ""), None),
                        "execution": execution.get(a["id"], {}), "avg_ms": avg.get(a["id"]), "recent": recent.get(a["id"], []), "impact": impact.get(a["id"])} for a in AGENTS],
            "totals": extra, "ledger": {k: v for k, v in ledger.items() if k != "by_agent"},
            "budget_usd": budget, "llm_mode": mode, "llm_blocked": mode == "off" or spent_usd() >= budget,
            "total_ms": round(sum(avg.values()), 2)}


def _report(name: str) -> dict | None:
    p = ROOT / "reports" / name
    try:
        return json.loads(p.read_text()) if p.exists() else None
    except json.JSONDecodeError:
        return None


@router.get("/api/dashboard/me")
def dashboard_me(request: Request):
    """The start of a working day for the logged-in user: own tasks, what changed, what needs attention."""
    u = request.state.user
    me = u["username"]
    q = security.queue()
    mine = [x for x in q if x["assignee"] == me]
    unassigned = [x for x in q if not x["assignee"]]
    overdue = [x for x in q if x["overdue"]]
    soon = [x for x in q if not x["overdue"] and x["due_at"] <= (datetime.now() + timedelta(hours=8)).isoformat(timespec="minutes")]
    workflow.init()
    with store.connect() as con:
        waiting = con.execute("SELECT COUNT(*) FROM doc_requests WHERE status='open'").fetchone()[0]
        received = [dict(r) for r in con.execute("""SELECT case_id, fulfilled_doc, fulfilled_at FROM doc_requests
            WHERE status='received' ORDER BY fulfilled_at DESC LIMIT 6""")]
        act = [dict(r) for r in con.execute("""SELECT at, username, action, case_id FROM audit
            WHERE action NOT IN ('login','login_failed','login_blocked') AND action NOT LIKE 'POST auth/%'
              AND action NOT LIKE 'POST intake%' AND action NOT LIKE 'POST notifications%' ORDER BY seq DESC LIMIT 12""")]
    alerts = []
    if security.allowed(u, "supervisor"):
        from casegraph import monitoring
        alerts = [a for a in monitoring.report()["alerts"] if a["level"] != "info"]
    hour = datetime.now().hour
    greet = "Bună dimineața" if hour < 12 else "Bună ziua" if hour < 18 else "Bună seara"
    return {"greeting": f"{greet}, {u['name'].split()[0]}", "role": u["role"],
            "mine": mine[:8], "counts": {"mine": len(mine), "unassigned": len(unassigned), "overdue": len(overdue),
                                         "due_soon": len(soon), "waiting_client": waiting, "queue": len(q)},
            "received": received, "activity": act, "alerts": alerts,
            "next": (overdue or soon or mine or unassigned or [None])[0]}


@router.get("/api/portfolio")
def portfolio():
    """Aggregates over the latest run of every case, for the executive dashboard."""
    from collections import Counter
    matrix: dict[str, Counter] = {}
    routing, actions, flows = Counter(), Counter(), Counter()
    durations, hyp_kinds = [], Counter()
    forensic = Counter()
    with store.connect() as con:
        rows = con.execute("""SELECT r.case_id, r.result_json, r.duration_ms, c.family FROM results r JOIN cases c ON c.case_id=r.case_id
            WHERE run_id = (SELECT run_id FROM results WHERE case_id=r.case_id ORDER BY created_at DESC LIMIT 1)""").fetchall()
    for cid, rj, ms, fam in rows:
        r = json.loads(rj)
        routing[r["routing"]] += 1
        durations.append(ms or 0)
        forensic[r.get("report", {}).get("forensics", {}).get("level", "unchecked")] += 1
        for f in r["findings"]:
            matrix.setdefault(f["rule_id"], Counter())[f["status"]] += 1
            for h in f["hypotheses"]:
                if h["status"] == "supported" and f["status"] == "explained":
                    hyp_kinds[h["kind"]] += 1
        for a in r.get("actions", [])[:1]:
            actions[a["kind"]] += 1
        first = (r.get("actions") or [{}])[0].get("kind")
        flows[(r["routing"], first or "—")] += 1
    return {"cases": len(rows), "routing": routing, "matrix": {k: dict(v) for k, v in sorted(matrix.items())},
            "top_actions": actions, "explanations": hyp_kinds,
            "flows": [{"routing": k[0], "action": k[1], "n": v} for k, v in flows.items()],
            "avg_ms": round(sum(durations) / len(durations), 1) if durations else None,
            "forensics": dict(forensic)}


@router.get("/api/cases/{case_id}")
def case_detail(case_id: str):
    c = _case(case_id)
    extra = []
    if c.get("extra_dir") and Path(c["extra_dir"]).exists():
        extra = [p.name for p in sorted(Path(c["extra_dir"]).glob("*.pdf"))]
    rr = workflow.run_result(case_id)
    return {"case": c, "result": store.latest_result(case_id), "reviews": store.reviews(case_id),
            "documents": [p.name for p in sorted(Path(c["docs_dir"]).glob("*.pdf"))], "extra_documents": extra,
            "run_id": rr[0] if rr else None, "client": workflow.client_of(case_id),
            "requests": workflow.requests(case_id), "job": workflow.last_job(case_id),
            "data_status": __import__("casegraph.privacy", fromlist=["x"]).data_status(c)}


@router.get("/api/cases/{case_id}/compare")
def compare(case_id: str):
    """Same case through B0, B2 and B3 (no LLM) for the side-by-side view."""
    c = _case(case_id)
    docs = Path(c["docs_dir"])
    exs = _extractions(case_id, docs)
    out = {}
    for s in ("B0", "B2", "B3"):
        r = run_case(case_id, docs, date.fromisoformat(c["case_date"]), Options(system=s), extractions=exs)
        out[s] = {"routing": r.routing, "findings": {f.rule_id: f.status.value for f in r.findings}}
    return out


@router.get("/api/cases/{case_id}/graph")
def graph(case_id: str):
    r = store.latest_result(case_id)
    if not r:
        raise HTTPException(404, "investigate the case first")
    return to_json(build_graph(CaseResult.model_validate(r)))


@router.post("/api/cases/{case_id}/documents")
async def add_document(case_id: str, file: UploadFile = File(None), extra_name: str = Form(None)):
    c = _case(case_id)
    if extra_name:
        src = Path(c["extra_dir"] or "") / Path(extra_name).name
        if not src.exists():
            raise HTTPException(404, "extra document not found")
        name, data = src.name, src.read_bytes()
    elif file is not None:
        from casegraph.intake import pdf_problem
        data = await file.read()
        problem = pdf_problem(data)
        if problem:
            raise HTTPException(400, f"Fișierul {problem}.")
        name = file.filename
    else:
        raise HTTPException(400, "file or extra_name required")
    doc_id = store.add_document(case_id, name, data)
    return {"doc_id": doc_id}


@router.post("/api/cases/{case_id}/reset")
def reset(case_id: str):
    _case(case_id)
    store.reset_case(case_id)
    workflow.reset(case_id)
    DOCUMENT_READ_CACHE.discard_case(case_id)
    return {"ok": True}


def _verified_doc(case_id: str, c: dict, doc_id: str, run: str | None) -> Path:
    """The file behind a piece of evidence, refused (409) if it changed after the analysis that cites it."""
    path = Path(c["docs_dir"]) / f"{Path(doc_id).name}.pdf"
    if not path.exists():
        raise HTTPException(404, "document not found")
    chk = workflow.check_document(case_id, Path(doc_id).name, path, run)
    if chk["status"] == "modified":
        raise HTTPException(409, "Documentul a fost modificat după analiza care îl citează. Reanalizează dosarul.")
    return path


@router.get("/api/cases/{case_id}/documents/{doc_id}/integrity")
def doc_integrity(case_id: str, doc_id: str, run: str | None = None):
    c = _case(case_id)
    path = Path(c["docs_dir"]) / f"{Path(doc_id).name}.pdf"
    if not path.exists():
        raise HTTPException(404, "document not found")
    return workflow.check_document(case_id, Path(doc_id).name, path, run)


@router.get("/api/cases/{case_id}/documents/{doc_id}/page/{page}.png")
def page_png(case_id: str, doc_id: str, page: int, dpi: int = 110, run: str | None = None):
    c = _case(case_id)
    path = _verified_doc(case_id, c, doc_id, run)
    with pymupdf.open(path) as doc:
        if not 1 <= page <= doc.page_count:
            raise HTTPException(404, "page not found")
        png = doc[page - 1].get_pixmap(dpi=min(max(dpi, 50), 200)).tobytes("png")
    return Response(png, media_type="image/png")


@router.get("/api/cases/{case_id}/documents/{doc_id}/crop.png")
def crop_png(case_id: str, doc_id: str, page: int, x0: float, y0: float, x1: float, y1: float, pad: float = 28, run: str | None = None):
    """A region of a page around a piece of evidence, with the evidence itself highlighted."""
    c = _case(case_id)
    path = _verified_doc(case_id, c, doc_id, run)
    with pymupdf.open(path) as doc:
        if not 1 <= page <= doc.page_count:
            raise HTTPException(404, "page not found")
        pg = doc[page - 1]
        hit = pymupdf.Rect(x0, y0, x1, y1)
        clip = pymupdf.Rect(max(0, x0 - pad * 3), max(0, y0 - pad), min(pg.rect.width, x1 + pad * 3), min(pg.rect.height, y1 + pad))
        shape = pg.new_shape()
        shape.draw_rect(hit + (-2, -1.5, 2, 1.5))
        shape.finish(color=(0.36, 0.42, 1), fill=(0.36, 0.42, 1), fill_opacity=0.16, width=1.2)
        shape.commit()
        png = pg.get_pixmap(dpi=150, clip=clip).tobytes("png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/api/cases/{case_id}/documents/{doc_id}/meta")
def doc_meta(case_id: str, doc_id: str, run: str | None = None):
    c = _case(case_id)
    path = _verified_doc(case_id, c, doc_id, run)
    with pymupdf.open(path) as doc:
        return {"pages": [{"width": p.rect.width, "height": p.rect.height} for p in doc]}


@router.post("/api/cases/{case_id}/counterfactual")
def counterfactual(case_id: str, scenario: Scenario):
    c = _case(case_id)
    base = store.latest_result(case_id)
    if not base:
        raise HTTPException(400, "investigate the case first")
    docs = Path(c["docs_dir"])
    res = run_counterfactual(case_id, docs, date.fromisoformat(c["case_date"]), CaseResult.model_validate(base),
                             _extractions(case_id, docs), scenario)
    return json.loads(res.model_dump_json())


class ReviewRequest(BaseModel):
    finding_id: str
    decision: str          # accept | override | request_evidence
    note: str = ""
    operator: str = "operator"


@router.post("/api/cases/{case_id}/reviews")
def review(case_id: str, req: ReviewRequest, request: Request):
    _case(case_id)
    if req.decision not in ("accept", "override", "request_evidence"):
        raise HTTPException(400, "invalid decision")
    user = request.state.user
    if req.decision == "override" and not security.allowed(user, "supervisor"):
        raise HTTPException(403, "contestarea unei constatări necesită rolul de supervizor")
    return store.add_review(case_id, req.finding_id, req.decision, req.note, user["username"])


class AskRequest(BaseModel):
    question: str
    use_llm: bool = False


@router.post("/api/cases/{case_id}/ask")
def ask(case_id: str, req: AskRequest):
    from casegraph.services import ask_copilot
    _case(case_id)
    r = store.latest_result(case_id)
    if not r:
        raise HTTPException(400, "investigate the case first")
    if not req.question.strip() or len(req.question) > 800:
        raise HTTPException(400, "question must be 1-800 characters")
    return ask_copilot(CaseResult.model_validate(r), req.question, _client(req.use_llm, case_id))


@router.get("/api/cases/{case_id}/letter")
def letter(case_id: str):
    from casegraph.services import request_letter
    _case(case_id)
    r = store.latest_result(case_id)
    if not r:
        raise HTTPException(400, "investigate the case first")
    res = CaseResult.model_validate(r)
    person = next((e.names[0] for e in res.entities if e.kind == "person" and e.names), None)
    return request_letter(res, case_id, person.title() if person else None)


@router.get("/api/cases/{case_id}/audit.pdf")
def audit(case_id: str, request: Request):
    from casegraph.services import audit_pdf
    c = _case(case_id)
    r = store.latest_result(case_id)
    if not r:
        raise HTTPException(400, "investigate the case first")
    user = getattr(request.state, "user", None) or {}
    q = next((x for x in security.queue() if x["case_id"] == case_id), None)
    last = security.audit_log(1, case_id)
    extra = {"assignee": (q or {}).get("assignee"), "generated_by": user.get("name") or user.get("username"),
             "audit_hash": last[0]["hash"] if last else None}
    pdf = audit_pdf(CaseResult.model_validate(r), c, store.reviews(case_id), extra)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="audit_{case_id}.pdf"'})


@router.get("/api/cases/{case_id}/evidence.pdf")
def evidence(case_id: str):
    """The evidence dossier: every number links to the crop of the original document it was read from."""
    from casegraph.evidence_pack import DocumentChanged, evidence_pdf
    c = _case(case_id)
    r = store.latest_result(case_id)
    if not r:
        raise HTTPException(400, "investighează întâi dosarul")
    try:
        pdf = evidence_pdf(CaseResult.model_validate(r), c)
    except DocumentChanged as e:
        raise HTTPException(409, str(e))
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="dovezi_{case_id}.pdf"'})


class TruthRequest(BaseModel):
    claims: list[dict]          # {doc_file, doc_type, key, value, currency?, basis?}
    findings: list[dict]        # {rule_id, status, acceptable_hypotheses, required_evidence}
    transactions: list[dict] = []
    annotator: str = "operator"


@router.post("/api/cases/{case_id}/truth")
def save_truth(case_id: str, req: TruthRequest):
    _case(case_id)
    from casegraph.models import RULE_IDS
    if sorted(f["rule_id"] for f in req.findings) != RULE_IDS:
        raise HTTPException(400, f"annotate all {len(RULE_IDS)} checks")
    out = store.save_truth(case_id, req.claims, req.findings, req.transactions, req.annotator)
    return {"saved_to": str(out.relative_to(ROOT)) if out.is_relative_to(ROOT) else str(out)}


@router.get("/api/cases/{case_id}/truth")
def get_truth(case_id: str):
    _case(case_id)
    return store.load_truth(case_id) or {}
