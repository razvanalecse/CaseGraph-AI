"""Intake preview, privacy, credit preparation, learning from corrections, automations, efficiency, monitoring, AI Act pack."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from casegraph import security, store, workflow
from casegraph.config import ROOT
from casegraph.llm import LLMClient
from casegraph.extract.incremental import DOCUMENT_READ_CACHE
from casegraph.routes.common import _case

router = APIRouter()


@router.post("/api/intake/preview")
async def intake_preview(files: list[UploadFile] = File(...)):
    """Classify and check a set of PDFs before creating a case; nothing is stored."""
    from casegraph import intake
    if len(files) > 20:
        raise HTTPException(400, "cel mult 20 de fișiere")
    payload = []
    for f in files:
        data = await f.read()
        problem = intake.pdf_problem(data)
        if problem:
            raise HTTPException(400, f"{f.filename}: {problem}")
        payload.append((f.filename or "document.pdf", data))
    return intake.preview(payload)


@router.get("/api/forensics/benchmark")
def forensics_benchmark():
    p = ROOT / "reports" / "forensics.json"
    if not p.exists():
        raise HTTPException(404, "run python -m casegraph.bench.forensics first")
    d = json.loads(p.read_text())
    d.pop("examples", None)
    return d


class EraseRequest(BaseModel):
    reason: str


@router.post("/api/cases/{case_id}/erase")
def case_erase(case_id: str, req: EraseRequest, request: Request):
    """GDPR art. 17: delete every stored trace of the case and return the erasure certificate."""
    from casegraph import privacy
    _case(case_id)
    try:
        cert = privacy.erase_case(case_id, request.state.user["username"], req.reason)
    except ValueError as e:
        raise HTTPException(400, str(e))
    DOCUMENT_READ_CACHE.discard_case(case_id)
    return cert


@router.get("/api/privacy")
def privacy_overview():
    from casegraph import privacy
    return {"retention_days": privacy.retention_days(), "expired": privacy.expired(), "erasures": privacy.erasures()}


@router.post("/api/privacy/purge")
def privacy_purge(request: Request, dry_run: bool = True):
    from casegraph import privacy
    return privacy.purge(request.state.user["username"], dry_run)


@router.get("/api/privacy/certificates/{cert_id}.pdf")
def privacy_certificate(cert_id: str):
    from casegraph import privacy
    cert = next((c for c in privacy.erasures(500) if c["certificate_id"] == cert_id), None)
    if not cert:
        raise HTTPException(404, "certificat inexistent")
    return Response(privacy.certificate_pdf(cert), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{cert_id}.pdf"'})


@router.get("/api/cases/{case_id}/adjacent")
def case_adjacent(case_id: str, amount: float | None = None, months: int = 60, rate: float = 9.5, currency: str = "RON",
                  first_home: bool = False):
    """Cash flow, eligibility, sanctions screening and ANAF employer check for one case (no paid AI)."""
    from casegraph import adjacent
    _case(case_id)
    try:
        return adjacent.analyse(case_id, amount, max(6, min(months, 360)), max(0.0, min(rate, 40.0)), currency, first_home)
    except KeyError:
        raise HTTPException(404, "analizează întâi dosarul")


@router.get("/api/cases/{case_id}/credit-form")
def credit_form_view(case_id: str, amount: float = 50000, months: int = 60, rate: float = 9.5):
    """The bank's credit application, prefilled from the verified case (value, source and status per field)."""
    from casegraph import credit_form
    _case(case_id)
    try:
        return credit_form.build(case_id, max(0.0, amount), max(6, min(months, 360)), max(0.0, min(rate, 40.0)))
    except KeyError:
        raise HTTPException(404, "analizează întâi dosarul")


@router.get("/api/cases/{case_id}/credit-form.pdf")
def credit_form_pdf(case_id: str, amount: float = 50000, months: int = 60, rate: float = 9.5):
    from casegraph import credit_form
    form = credit_form_view(case_id, amount, months, rate)
    return Response(credit_form.pdf(form), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="fisa_credit_{case_id}.pdf"'})


@router.get("/api/cases/{case_id}/credit-form/core.json")
def credit_form_core(case_id: str, amount: float = 50000, months: int = 60, rate: float = 9.5):
    from casegraph import credit_form
    return Response(json.dumps(credit_form.core_banking_json(credit_form_view(case_id, amount, months, rate)), ensure_ascii=False, indent=1),
                    media_type="application/json", headers={"Content-Disposition": f'attachment; filename="fisa_credit_{case_id}.json"'})


class CorrectionRequest(BaseModel):
    doc_id: str
    key: str
    value: str


@router.post("/api/cases/{case_id}/corrections")
def case_correction(case_id: str, req: CorrectionRequest, request: Request):
    """The analyst corrects a value; the system keeps it and, when possible, learns how to read it next time."""
    from casegraph import learning
    c = _case(case_id)
    path = Path(c["docs_dir"]) / f"{Path(req.doc_id).name}.pdf"
    if not path.exists():
        raise HTTPException(404, "document not found")
    user = (getattr(request.state, "user", None) or {}).get("username", "operator")
    out = learning.correct(case_id, path, req.doc_id, req.key, req.value[:200], user)
    DOCUMENT_READ_CACHE.discard_case(case_id)
    return out


@router.get("/api/learning")
def learning_view():
    from casegraph import learning
    return learning.overview()


@router.delete("/api/learning/{rule_id}")
def learning_forget(rule_id: int, request: Request):
    from casegraph import learning
    learning.forget(rule_id, (getattr(request.state, "user", None) or {}).get("username", "admin"))
    DOCUMENT_READ_CACHE.clear()
    return {"ok": True}


@router.get("/api/sanctions/search")
def sanctions_search(q: str):
    from casegraph import adjacent
    if len(q.strip()) < 4:
        raise HTTPException(400, "minim 4 caractere")
    return adjacent.screen([q.strip()], threshold=0.8)


@router.get("/api/automations")
def automations_overview():
    from casegraph import automations
    automations.INBOX.mkdir(parents=True, exist_ok=True)
    s = security.get_settings()
    return {"runs": automations.runs(40), "inbox": sorted(p.name for p in automations.INBOX.glob("*.eml")),
            "enabled": int(s["automations.enabled"]["value"] or 0), "daily_hour": int(s["automations.daily_hour"]["value"] or 7)}


@router.post("/api/automations/recheck")
def automations_recheck(request: Request, apply: bool = False):
    from casegraph import automations
    return automations.recheck(request.state.user["username"], apply=apply)


@router.post("/api/automations/email/demo")
def automations_email_demo():
    from casegraph import automations
    return {"created": automations.demo_emails()}


@router.post("/api/automations/email/upload")
async def automations_email_upload(file: UploadFile = File(...)):
    from casegraph import automations
    data = await file.read()
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(400, "e-mail prea mare")
    automations.INBOX.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", file.filename or "mesaj.eml")
    (automations.INBOX / (name if name.endswith(".eml") else name + ".eml")).write_bytes(data)
    return {"ok": True}


@router.post("/api/automations/email/run")
def automations_email_run(request: Request, apply: bool = True):
    from casegraph import automations
    return automations.run_inbox(request.state.user["username"], apply=apply)


@router.get("/api/automations/report")
def automations_report(request: Request, day: str | None = None):
    from casegraph import automations
    return automations.daily_report(date.fromisoformat(day) if day else None, request.state.user["username"], send=False)


@router.post("/api/automations/report/send")
def automations_report_send(request: Request, day: str | None = None):
    from casegraph import automations
    return automations.daily_report(date.fromisoformat(day) if day else None, request.state.user["username"], send=True)


@router.get("/api/automations/report.pdf")
def automations_report_pdf(request: Request, day: str | None = None):
    from casegraph import automations
    rep = automations.daily_report(date.fromisoformat(day) if day else None, request.state.user["username"], send=False)
    return Response(automations.report_pdf(rep), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="raport_{rep["date"]}.pdf"'})


@router.get("/api/efficiency")
def efficiency():
    """Repetitive document work done by the system, counted from stored activity (not estimated):
    per task the volume handled, how much of it was fully automatic, and what still needed a person."""
    from casegraph.llm import spent_usd
    with store.connect() as con:
        latest = [json.loads(r["result_json"]) for r in con.execute(
            """SELECT result_json FROM results r WHERE r.system='B3' AND r.created_at =
               (SELECT MAX(created_at) FROM results WHERE case_id=r.case_id AND system='B3')""")]
        def scalar(sql, *a):
            try:
                return con.execute(sql, a).fetchone()[0] or 0
            except Exception:
                return 0
        runs = scalar("SELECT COUNT(*) FROM results")
        requests_n = scalar("SELECT COUNT(*) FROM doc_requests")
        received = scalar("SELECT COUNT(*) FROM doc_requests WHERE status='received'")
        bot_answers = scalar("SELECT COUNT(*) FROM portal_chat WHERE role='assistant'")
        handover = scalar("SELECT COUNT(*) FROM audit WHERE action='client_contact_request'")
        human_msgs = scalar("SELECT COUNT(*) FROM portal_chat WHERE role IN ('operator','client_direct')")
        reviews = scalar("SELECT COUNT(*) FROM reviews")
        batches = scalar("SELECT COUNT(*) FROM batch_runs")
        auto = [json.loads(r["result"] or "{}") | {"name": r["name"]} for r in con.execute(
            "SELECT name, result FROM automation_runs WHERE applied=1")] if scalar(
            "SELECT COUNT(*) FROM sqlite_master WHERE name='automation_runs'") else []
        jobs = scalar("SELECT COUNT(*) FROM jobs WHERE status='done'")
    cases = len(latest)
    docs = sum(len(r["documents"]) for r in latest)
    claims = sum(len(r["claims"]) for r in latest)
    txs = sum(len(r["transactions"]) for r in latest)
    findings = sum(len(r["findings"]) for r in latest)
    explained = sum(f["status"] == "explained" for r in latest for f in r["findings"])
    open_q = sum(f["status"] in workflow.OPEN for r in latest for f in r["findings"])
    clear = sum(r["routing"] == "clear" for r in latest)
    human = sum(r["routing"] == "human_review" for r in latest)
    evidence = sum(r["routing"] == "request_evidence" for r in latest)
    forensic = sum(1 for r in latest if r.get("report", {}).get("forensics"))
    edited = sum(r.get("report", {}).get("forensics", {}).get("level") == "high" for r in latest)
    drafted = sum(1 for r in latest for a in r.get("actions", []) if a.get("customer_contact"))
    tasks = [
        {"id": "classify", "task": "Sortarea și identificarea documentelor", "unit": "documente", "volume": docs, "minutes": 0.2,
         "auto": docs, "how": "Clasificare automată pe tip, cu detectarea dublurilor și a documentelor lipsă"},
        {"id": "extract", "task": "Copierea datelor din PDF (nume, CNP, sume, date)", "unit": "câmpuri", "volume": claims + txs, "minutes": 0.05,
         "auto": claims + txs, "how": "Extragere cu poziția exactă în pagină; cifre de control pentru CNP, CUI și IBAN"},
        {"id": "verify", "task": "Verificări încrucișate între documente", "unit": "verificări", "volume": findings, "minutes": 0.2,
         "auto": findings - open_q, "how": "15 reguli pe fiecare dosar; omul vede doar ce rămâne deschis"},
        {"id": "explain", "task": "Investigarea alarmelor false", "unit": "discrepanțe", "volume": explained, "minutes": 2,
         "auto": explained, "how": "Investigatorul găsește explicația (tranșe, plată decalată, brut/net) și o dovedește"},
        {"id": "forensic", "task": "Verificarea autenticității PDF-urilor", "unit": "dosare", "volume": forensic, "minutes": 1,
         "auto": forensic, "how": f"Casete albe, texte suprapuse, fonturi străine; dosare cu documente editate găsite: {edited}"},
        {"id": "request", "task": "Redactarea cererilor către client", "unit": "cereri", "volume": max(drafted, requests_n), "minutes": 1,
         "auto": max(drafted, requests_n), "how": "Planificatorul alege documentul care lămurește cel mai mult și scrie cererea"},
        {"id": "chase", "task": "Urmărirea documentelor de la client", "unit": "documente primite", "volume": received, "minutes": 1,
         "auto": received, "how": "Portal, notificări și reanaliză automată la primire"},
        {"id": "support", "task": "Întrebări repetitive ale clienților", "unit": "răspunsuri", "volume": bot_answers, "minutes": 1,
         "auto": max(bot_answers - handover, 0), "how": f"Asistentul din portal; discuții predate unui analist: {handover}"},
        {"id": "cashflow", "task": "Analiza extrasului: rate existente, chirie, plăți de risc", "unit": "dosare", "volume": cases,
         "minutes": 1, "auto": cases, "how": "Analistul de cash-flow citește toate tranzacțiile și găsește ratele la alte bănci și IFN"},
        {"id": "dsti", "task": "Calculul venitului eligibil și al gradului de îndatorare", "unit": "dosare", "volume": cases,
         "minutes": 0.5, "auto": cases, "how": "Calculatorul aplică limitele BNR pe venitul verificat și ratele găsite"},
        {"id": "sanctions", "task": "Verificarea pe lista de sancțiuni UE", "unit": "dosare", "volume": cases, "minutes": 0.5,
         "auto": cases, "how": "Solicitantul și angajatorul comparați cu cele ~30.800 de nume de pe lista oficială"},
        {"id": "anaf", "task": "Verificarea angajatorului pe site-ul ANAF", "unit": "dosare", "volume": cases, "minutes": 0.5,
         "auto": cases, "how": "Serviciul public ANAF: firmă existentă, activă, plătitoare de TVA, nume identic"},
        {"id": "email", "task": "Îndosarierea e-mailurilor cu documente", "unit": "e-mailuri",
         "volume": sum(len(a.get("emails", [])) for a in auto if a["name"] == "email"), "minutes": 1,
         "auto": sum(1 for a in auto if a["name"] == "email" for e in a.get("emails", []) if e.get("case_id")),
         "how": "Atașamentele merg în dosarul potrivit după ID, CNP sau IBAN; restul, la alocare manuală"},
        {"id": "recheck", "task": "Reverificarea dosarelor deschise (documente expirate, clienți care nu răspund)", "unit": "dosare verificate",
         "volume": sum(a.get("checked", 0) for a in auto if a["name"] == "recheck"), "minutes": 0.5,
         "auto": sum(a.get("checked", 0) for a in auto if a["name"] == "recheck"),
         "how": "Agentul de reverificare redactează cererea nouă și trimite memento-ul"},
        {"id": "report", "task": "Raportul zilnic pentru șef", "unit": "rapoarte",
         "volume": sum(1 for a in auto if a["name"] == "daily_report"), "minutes": 10,
         "auto": sum(1 for a in auto if a["name"] == "daily_report"), "how": "Generat și trimis automat, cu PDF și webhook"},
        {"id": "network", "task": "Căutarea dosarului în restul portofoliului (conturi, persoane, documente)", "unit": "dosare",
         "volume": cases, "minutes": 0.5, "auto": cases,
         "how": f"Fiecare dosar comparat cu toate celelalte ({cases * (cases - 1) // 2} perechi), la fiecare analiză"},
    ]
    return {"cases": cases, "runs": runs, "batches": batches, "jobs": jobs,
            "routing": {"clear": clear, "request_evidence": evidence, "human_review": human},
            "human": {"cases_for_review": human, "open_questions": open_q, "reviews_done": reviews, "messages": human_msgs},
            "ai_cost": {"spent_usd": round(spent_usd(), 2), "llm_mode": LLMClient().mode},
            "tasks": tasks}


@router.get("/api/monitoring")
def monitoring_report():
    from casegraph import monitoring
    return monitoring.report()


@router.get("/api/compliance")
def compliance_pack():
    from casegraph import compliance
    return compliance.pack()


@router.get("/api/adoption")
def adoption_view():
    from casegraph import adoption
    return adoption.build()
