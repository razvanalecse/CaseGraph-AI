"""FastAPI backend.

    .venv/bin/uvicorn casegraph.api:app --reload --port 8000
"""
from __future__ import annotations

import hashlib
from collections import Counter
import json
import math
import queue
import threading
import os
import re
import secrets
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

import pymupdf
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from casegraph import forensics, integrations, security, store, workflow
from casegraph.config import ROOT
from casegraph.counterfactual import Scenario, run_counterfactual
from casegraph.extract.pdf_parser import extract_case
from casegraph.graph import build_graph, to_json
from casegraph.llm import LLMClient, load_env
from casegraph.models import CaseResult
from casegraph.pipeline import Options, run_case

load_env()
app = FastAPI(title="CaseGraph AI", version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])
MAX_UPLOAD = 15 * 1024 * 1024
_extraction_cache: dict[str, tuple[tuple, list]] = {}
DEMO_CLIENT_CASE = os.environ.get("CASEGRAPH_DEMO_CLIENT_CASE", "s03-01-t")


AUTH_ON = os.environ.get("CASEGRAPH_AUTH", "1") == "1"
PUBLIC = {("POST", "/api/auth/login"), ("GET", "/api/auth/me"), ("GET", "/api/health"), ("GET", "/api/public/proof")}
# minimum role per (method, path pattern); everything else under /api needs any logged-in user
ROLE_RULES = [
    ("DELETE", "/api/learning/", "supervisor"), ("POST", "/api/demo/reset", "admin"), ("POST", "/reset", "supervisor"), ("POST", "/api/queue/assign", "supervisor"), ("POST", "/api/queue/auto-assign", "supervisor"), ("GET", "/api/audit", "supervisor"), ("GET", "/api/compliance", "supervisor"), ("POST", "/api/automations/recheck", "supervisor"),
    ("POST", "/api/automations/report/send", "supervisor"), ("GET", "/api/monitoring", "supervisor"),
    ("PUT", "/api/settings", "admin"), ("GET", "/api/integrations", "admin"), ("POST", "/api/integrations", "admin"),
    ("POST", "/erase", "admin"), ("GET", "/api/privacy", "admin"), ("POST", "/api/privacy", "admin"), ("GET", "/api/users", "admin"), ("POST", "/api/users", "admin"),
]


CLIENT_PATHS = ("/api/portal", "/api/auth", "/api/notifications")


def _token(request: Request) -> str | None:
    h = request.headers.get("authorization", "")
    return h[7:] if h.lower().startswith("bearer ") else request.cookies.get("cg_token")


@app.middleware("http")
async def auth_and_audit(request: Request, call_next):
    path, method = request.url.path, request.method
    request.state.user = {"username": "system", "name": "system", "role": "admin"}
    if path.startswith("/api") and AUTH_ON and (method, path) not in PUBLIC and not path.startswith("/api/hooks/inbox/"):
        api_key = request.headers.get("x-api-key")
        user = integrations.user_for_key(api_key) if api_key else security.user_for_token(_token(request))
        if not user:
            return JSONResponse({"detail": "autentificare necesară"}, status_code=401)
        if user["role"] == "client" and not path.startswith(CLIENT_PATHS):
            return JSONResponse({"detail": "contul de client are acces doar la portal"}, status_code=403)
        if method in ("POST", "PUT", "DELETE") and not request.headers.get("authorization") and not api_key and \
                request.headers.get("x-csrf-token", "") != request.cookies.get("cg_csrf", "-"):
            return JSONResponse({"detail": "token CSRF lipsă sau invalid; reîncarcă pagina"}, status_code=403)
        need = next((r for m, frag, r in ROLE_RULES if m == method and frag in path), None)
        if need and not security.allowed(user, need):
            return JSONResponse({"detail": f"rolul {user['role']} nu permite această acțiune ({need} necesar)"}, status_code=403)
        request.state.user = user
    response = await call_next(request)
    if path.startswith("/api") and method in ("POST", "PUT", "DELETE") and path != "/api/auth/login" \
            and not path.startswith("/api/hooks/inbox/") and response.status_code < 400:
        m = re.search(r"/(?:cases|live)/([^/]+)", path)
        case_id = m.group(1) if m else None
        action = "/".join(x for x in path.split("/")[2:] if x != case_id) or path
        security.audit(request.state.user["username"], f"{method} {action}", case_id, {"status": response.status_code})
    return response


@app.on_event("startup")
def _startup():
    from casegraph import learning
    learning.init(); learning.ENABLED = os.environ.get("CASEGRAPH_LEARNING", "1") != "0"
    if learning.ENABLED:
        try:
            learning.seed_demo()
        except Exception:
            pass                                       # demo material only; the app runs without it
    store.register_dataset(include_heldout=os.environ.get("CASEGRAPH_SHOW_HELDOUT") == "1")
    security.init()
    security.seed_demo_users()
    security.apply_settings()
    security.backfill_queue()
    workflow.init()
    integrations.init()
    from casegraph import automations
    automations.init()
    automations.start_scheduler()
    from casegraph import privacy
    privacy.init()
    if privacy.retention_days() > 0:
        privacy.purge("system", dry_run=False)          # storage limitation: expired uploads go at startup
    if _on_save not in store.ON_SAVE:
        store.ON_SAVE.append(_on_save)
    if os.environ.get("CASEGRAPH_DEMO_USERS", "1") == "1" and not workflow.client_of(DEMO_CLIENT_CASE):
        try:
            workflow.link_client(DEMO_CLIENT_CASE, "client", "system")
        except (ValueError, KeyError):
            pass


def _on_save(case_id, run_id, result_json, routing, previous):
    r = json.loads(result_json)
    integrations.case_analyzed(case_id, routing, run_id, sum(f["status"] in workflow.OPEN for f in r["findings"]),
                               previous, r.get("report", {}).get("forensics", {}).get("level"))


class LoginRequest(BaseModel):
    username: str
    password: str
    code: str | None = None


@app.post("/api/auth/login")
def auth_login(req: LoginRequest):
    if security.locked_out(req.username):
        security.audit(req.username, "login_blocked")
        raise HTTPException(429, f"prea multe încercări greșite; reîncearcă peste {security.LOCK_MINUTES} minute")
    s = security.login(req.username, req.password, req.code)
    if s and s.get("need_2fa"):
        return JSONResponse({"detail": "Introdu codul din aplicația de autentificare.", "need_2fa": True}, status_code=401)
    if not s:
        security.audit(req.username, "login_failed")
        raise HTTPException(401, "utilizator, parolă sau cod greșit")
    security.audit(req.username, "login")
    resp = JSONResponse(s)
    resp.set_cookie("cg_token", s["token"], httponly=True, samesite="strict", max_age=security.SESSION_HOURS * 3600)
    # double-submit CSRF token: readable by the page, echoed in X-CSRF-Token on every change
    resp.set_cookie("cg_csrf", secrets.token_urlsafe(24), httponly=False, samesite="strict", max_age=security.SESSION_HOURS * 3600)
    return resp


@app.get("/api/auth/me")
def auth_me(request: Request):
    if not AUTH_ON:
        return {"username": "local", "name": "Utilizator local", "role": "admin", "auth": False}
    u = security.user_for_token(_token(request))
    if not u:
        raise HTTPException(401, "neautentificat")
    return u | {"auth": True, "totp": security.has_2fa(u["username"])}


class CodeRequest(BaseModel):
    code: str


@app.post("/api/auth/2fa/setup")
def twofa_setup(request: Request):
    return security.setup_2fa(request.state.user["username"])


@app.post("/api/auth/2fa/enable")
def twofa_enable(req: CodeRequest, request: Request):
    if not security.enable_2fa(request.state.user["username"], req.code):
        raise HTTPException(400, "cod invalid; verifică ora telefonului și încearcă din nou")
    return {"totp": True}


@app.post("/api/auth/2fa/disable")
def twofa_disable(req: CodeRequest, request: Request):
    if not security.disable_2fa(request.state.user["username"], req.code):
        raise HTTPException(400, "cod invalid")
    return {"totp": False}


@app.post("/api/auth/logout")
def auth_logout(request: Request):
    t = _token(request)
    if t:
        security.logout(t)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("cg_token")
    resp.delete_cookie("cg_csrf")
    return resp


@app.get("/api/health")
def health():
    return {"ok": True, "version": app.version}


@app.get("/api/audit")
def audit_trail(case_id: str | None = None, limit: int = 300):
    return {"chain": security.verify_chain(), "entries": security.audit_log(limit, case_id)}


@app.get("/api/settings")
def settings_get():
    return security.get_settings()


class SettingRequest(BaseModel):
    key: str
    value: float


@app.put("/api/settings")
def settings_put(req: SettingRequest, request: Request):
    try:
        security.set_setting(req.key, req.value, request.state.user["username"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    return security.get_settings()


@app.get("/api/users")
def users_get():
    return security.list_users()


class UserRequest(BaseModel):
    username: str
    password: str
    role: str
    name: str = ""


@app.post("/api/users")
def users_post(req: UserRequest):
    try:
        security.create_user(req.username, req.password, req.role, req.name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return security.list_users()


@app.get("/api/network")
def case_network():
    from casegraph import case_network as cn
    return cn.network()


class NetworkReview(BaseModel):
    status: str
    note: str = ""


@app.post("/api/network/{group_id}/review")
def case_network_review(group_id: str, req: NetworkReview, request: Request):
    from casegraph import case_network as cn
    try:
        return cn.review(group_id, req.status, req.note, request.state.user["username"])
    except KeyError:
        raise HTTPException(404, "legătură inexistentă")
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/queue")
def work_queue():
    return security.queue()


class AssignRequest(BaseModel):
    case_id: str
    assignee: str | None = None


class ClaimRequest(BaseModel):
    case_id: str | None = None


@app.post("/api/queue/claim")
def queue_claim(req: ClaimRequest, request: Request):
    """An operator takes a case for themselves: the one named, or the most urgent unassigned one."""
    me = request.state.user["username"]
    q = security.queue()
    pick = next((x for x in q if x["case_id"] == req.case_id), None) if req.case_id else \
        next((x for x in q if not x["assignee"]), None)
    if not pick:
        raise HTTPException(404, "nu există dosare neasignate")
    if pick["assignee"] and pick["assignee"] != me:
        raise HTTPException(409, f"dosarul e deja preluat de {pick['assignee']}")
    security.assign(pick["case_id"], me)
    return {"case_id": pick["case_id"]}


@app.post("/api/queue/release")
def queue_release(req: ClaimRequest, request: Request):
    """An operator hands a case back to the queue (supervisors can release anyone's)."""
    me = request.state.user
    pick = next((x for x in security.queue() if x["case_id"] == req.case_id), None)
    if not pick:
        raise HTTPException(404, "dosarul nu e în coadă")
    if pick["assignee"] != me["username"] and not security.allowed(me, "supervisor"):
        raise HTTPException(403, "poți elibera doar dosarele tale")
    security.assign(pick["case_id"], None)
    return {"ok": True}


@app.get("/api/staff")
def staff():
    """Analysts who can take cases, with their current load."""
    q = security.queue()
    out = []
    for u in security.list_users():
        if u["role"] in ("operator", "supervisor") and u["active"]:
            mine = [x for x in q if x["assignee"] == u["username"]]
            out.append({"username": u["username"], "name": u["name"], "role": u["role"], "load": len(mine),
                        "overdue": sum(x["overdue"] for x in mine)})
    return out


@app.post("/api/queue/auto-assign")
def queue_auto_assign(request: Request):
    """Distribute unassigned cases to operators, most urgent first, always to the least loaded one."""
    people = [p for p in staff() if p["role"] == "operator"] or staff()
    if not people:
        raise HTTPException(400, "nu există analiști activi")
    load = {p["username"]: p["load"] for p in people}
    done = []
    for x in security.queue():                       # ordered by due date: most urgent first
        if x["assignee"]:
            continue
        who = min(load, key=lambda u: (load[u], u))
        security.assign(x["case_id"], who)
        load[who] += 1
        done.append({"case_id": x["case_id"], "assignee": who})
    security.audit(request.state.user["username"], "queue_auto_assign", None, {"assigned": len(done)})
    return {"assigned": done, "load": load}


@app.post("/api/queue/assign")
def queue_assign(req: AssignRequest):
    security.assign(req.case_id, req.assignee)
    return security.queue()


# ------------------------------------------------------------------ workflow: history, requests, notes, portal, live

class KeyRequest(BaseModel):
    name: str
    role: str = "operator"


class HookRequest(BaseModel):
    url: str
    events: list[str]


@app.get("/api/integrations/overview")
def integrations_overview():
    return {"keys": integrations.list_keys(), "webhooks": integrations.list_hooks(), "events": integrations.EVENTS,
            "deliveries": integrations.deliveries(40), "inbox": integrations.inbox(20)}


@app.post("/api/integrations/keys")
def integrations_key_create(req: KeyRequest, request: Request):
    try:
        return integrations.create_key(req.name, req.role, request.state.user["username"])
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/integrations/keys/{key_id}/revoke")
def integrations_key_revoke(key_id: str):
    integrations.revoke_key(key_id)
    return {"ok": True}


@app.post("/api/integrations/webhooks")
def integrations_hook_create(req: HookRequest, request: Request):
    try:
        return integrations.create_hook(req.url, req.events, request.state.user["username"], str(request.base_url))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/integrations/webhooks/{hook_id}/test")
def integrations_hook_test(hook_id: str):
    n = integrations.emit("ping", {"message": "Test CaseGraph", "case_id": None}, only_hook=hook_id)
    return {"sent": n}


@app.post("/api/integrations/webhooks/{hook_id}/active")
def integrations_hook_active(hook_id: str, active: bool = True):
    integrations.set_active(hook_id, active)
    return {"ok": True}


@app.post("/api/hooks/inbox/{hook_id}")
async def hooks_inbox(hook_id: str, request: Request):
    """Built-in receiving endpoint: verifies the signature exactly like the bank's system would."""
    ok = integrations.receive(hook_id, {k.lower(): v for k, v in request.headers.items()}, await request.body())
    if not ok:
        raise HTTPException(401, "semnătură invalidă")
    return {"received": True}


@app.post("/api/intake/preview")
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


@app.get("/api/forensics/benchmark")
def forensics_benchmark():
    p = ROOT / "reports" / "forensics.json"
    if not p.exists():
        raise HTTPException(404, "run python -m casegraph.bench.forensics first")
    d = json.loads(p.read_text())
    d.pop("examples", None)
    return d


class EraseRequest(BaseModel):
    reason: str


@app.post("/api/cases/{case_id}/erase")
def case_erase(case_id: str, req: EraseRequest, request: Request):
    """GDPR art. 17: delete every stored trace of the case and return the erasure certificate."""
    from casegraph import privacy
    _case(case_id)
    try:
        cert = privacy.erase_case(case_id, request.state.user["username"], req.reason)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _extraction_cache.pop(case_id, None)
    return cert


@app.get("/api/privacy")
def privacy_overview():
    from casegraph import privacy
    return {"retention_days": privacy.retention_days(), "expired": privacy.expired(), "erasures": privacy.erasures()}


@app.post("/api/privacy/purge")
def privacy_purge(request: Request, dry_run: bool = True):
    from casegraph import privacy
    return privacy.purge(request.state.user["username"], dry_run)


@app.get("/api/privacy/certificates/{cert_id}.pdf")
def privacy_certificate(cert_id: str):
    from casegraph import privacy
    cert = next((c for c in privacy.erasures(500) if c["certificate_id"] == cert_id), None)
    if not cert:
        raise HTTPException(404, "certificat inexistent")
    return Response(privacy.certificate_pdf(cert), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{cert_id}.pdf"'})


@app.get("/api/cases/{case_id}/adjacent")
def case_adjacent(case_id: str, amount: float | None = None, months: int = 60, rate: float = 9.5, currency: str = "RON",
                  first_home: bool = False):
    """Cash flow, eligibility, sanctions screening and ANAF employer check for one case (no paid AI)."""
    from casegraph import adjacent
    _case(case_id)
    try:
        return adjacent.analyse(case_id, amount, max(6, min(months, 360)), max(0.0, min(rate, 40.0)), currency, first_home)
    except KeyError:
        raise HTTPException(404, "analizează întâi dosarul")


@app.get("/api/cases/{case_id}/credit-form")
def credit_form_view(case_id: str, amount: float = 50000, months: int = 60, rate: float = 9.5):
    """The bank's credit application, prefilled from the verified case (value, source and status per field)."""
    from casegraph import credit_form
    _case(case_id)
    try:
        return credit_form.build(case_id, max(0.0, amount), max(6, min(months, 360)), max(0.0, min(rate, 40.0)))
    except KeyError:
        raise HTTPException(404, "analizează întâi dosarul")


@app.get("/api/cases/{case_id}/credit-form.pdf")
def credit_form_pdf(case_id: str, amount: float = 50000, months: int = 60, rate: float = 9.5):
    from casegraph import credit_form
    form = credit_form_view(case_id, amount, months, rate)
    return Response(credit_form.pdf(form), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="fisa_credit_{case_id}.pdf"'})


@app.get("/api/cases/{case_id}/credit-form/core.json")
def credit_form_core(case_id: str, amount: float = 50000, months: int = 60, rate: float = 9.5):
    from casegraph import credit_form
    return Response(json.dumps(credit_form.core_banking_json(credit_form_view(case_id, amount, months, rate)), ensure_ascii=False, indent=1),
                    media_type="application/json", headers={"Content-Disposition": f'attachment; filename="fisa_credit_{case_id}.json"'})


class CorrectionRequest(BaseModel):
    doc_id: str
    key: str
    value: str


@app.post("/api/cases/{case_id}/corrections")
def case_correction(case_id: str, req: CorrectionRequest, request: Request):
    """The analyst corrects a value; the system keeps it and, when possible, learns how to read it next time."""
    from casegraph import learning
    c = _case(case_id)
    path = Path(c["docs_dir"]) / f"{Path(req.doc_id).name}.pdf"
    if not path.exists():
        raise HTTPException(404, "document not found")
    user = (getattr(request.state, "user", None) or {}).get("username", "operator")
    out = learning.correct(case_id, path, req.doc_id, req.key, req.value[:200], user)
    _extraction_cache.pop(case_id, None)
    return out


@app.get("/api/learning")
def learning_view():
    from casegraph import learning
    return learning.overview()


@app.delete("/api/learning/{rule_id}")
def learning_forget(rule_id: int, request: Request):
    from casegraph import learning
    learning.forget(rule_id, (getattr(request.state, "user", None) or {}).get("username", "admin"))
    for k in list(_extraction_cache):
        _extraction_cache.pop(k, None)
    return {"ok": True}


@app.get("/api/sanctions/search")
def sanctions_search(q: str):
    from casegraph import adjacent
    if len(q.strip()) < 4:
        raise HTTPException(400, "minim 4 caractere")
    return adjacent.screen([q.strip()], threshold=0.8)


@app.get("/api/automations")
def automations_overview():
    from casegraph import automations
    automations.INBOX.mkdir(parents=True, exist_ok=True)
    s = security.get_settings()
    return {"runs": automations.runs(40), "inbox": sorted(p.name for p in automations.INBOX.glob("*.eml")),
            "enabled": int(s["automations.enabled"]["value"] or 0), "daily_hour": int(s["automations.daily_hour"]["value"] or 7)}


@app.post("/api/automations/recheck")
def automations_recheck(request: Request, apply: bool = False):
    from casegraph import automations
    return automations.recheck(request.state.user["username"], apply=apply)


@app.post("/api/automations/email/demo")
def automations_email_demo():
    from casegraph import automations
    return {"created": automations.demo_emails()}


@app.post("/api/automations/email/upload")
async def automations_email_upload(file: UploadFile = File(...)):
    from casegraph import automations
    data = await file.read()
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(400, "e-mail prea mare")
    automations.INBOX.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", file.filename or "mesaj.eml")
    (automations.INBOX / (name if name.endswith(".eml") else name + ".eml")).write_bytes(data)
    return {"ok": True}


@app.post("/api/automations/email/run")
def automations_email_run(request: Request, apply: bool = True):
    from casegraph import automations
    return automations.run_inbox(request.state.user["username"], apply=apply)


@app.get("/api/automations/report")
def automations_report(request: Request, day: str | None = None):
    from casegraph import automations
    return automations.daily_report(date.fromisoformat(day) if day else None, request.state.user["username"], send=False)


@app.post("/api/automations/report/send")
def automations_report_send(request: Request, day: str | None = None):
    from casegraph import automations
    return automations.daily_report(date.fromisoformat(day) if day else None, request.state.user["username"], send=True)


@app.get("/api/automations/report.pdf")
def automations_report_pdf(request: Request, day: str | None = None):
    from casegraph import automations
    rep = automations.daily_report(date.fromisoformat(day) if day else None, request.state.user["username"], send=False)
    return Response(automations.report_pdf(rep), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="raport_{rep["date"]}.pdf"'})


@app.get("/api/efficiency")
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


@app.get("/api/monitoring")
def monitoring_report():
    from casegraph import monitoring
    return monitoring.report()


@app.get("/api/compliance")
def compliance_pack():
    from casegraph import compliance
    return compliance.pack()


BATCH_CANCEL: set[str] = set()
BATCH_SCHEMA = """CREATE TABLE IF NOT EXISTS batch_runs (batch_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT,
  started_by TEXT, scope TEXT, workers INTEGER, saved INTEGER, cases INTEGER, total_ms REAL, engine_ms REAL,
  counts TEXT, changed TEXT, cancelled INTEGER)"""


def _batch_rows(scope: str, ids: str | None) -> list[dict]:
    rows = [c for c in store.list_cases() if c["source"] != "upload" or scope != "all"]
    if ids:
        want = set(ids.split(","))
        return [c for c in rows if c["case_id"] in want]
    if scope == "new":
        return [c for c in rows if not c.get("routing")]
    if scope.startswith("routing:"):
        return [c for c in rows if c.get("routing") == scope.split(":", 1)[1]]
    if scope.startswith("family:"):
        return [c for c in rows if c.get("family") == scope.split(":", 1)[1]]
    if scope.startswith("source:"):
        return [c for c in rows if c.get("source") == scope.split(":", 1)[1]]
    return rows


POLICY_LOCK = threading.Lock()


@app.get("/api/batch/stream")
def batch_stream(request: Request, save: bool = False, limit: int = 500, scope: str = "all", ids: str | None = None,
                 workers: int = 1, policy_key: str | None = None, policy_value: float | None = None):
    """Run the selected cases through the engine (rules, investigator, critic, planner, forensics; no LLM),
    optionally in parallel, and stream one event per case, including whether its verdict changed since
    the last saved analysis. With save=1 results are stored like normal analyses."""
    from concurrent.futures import ThreadPoolExecutor
    rows = _batch_rows(scope, ids)[:max(1, min(limit, 1000))]
    workers = max(1, min(workers, 8))
    user = request.state.user["username"]
    batch_id = uuid.uuid4().hex[:10]
    q: queue.Queue = queue.Queue()

    def one(c):
        if batch_id in BATCH_CANCEL:
            return None
        t0 = time.perf_counter()
        try:
            prev = store.latest_result(c["case_id"])
            docs = Path(c["docs_dir"])
            res = run_case(c["case_id"], docs, date.fromisoformat(c["case_date"]), Options(system="B3"),
                           extractions=_extractions(c["case_id"], docs))
            forensics.apply_to_result(res, docs)
            ms = (time.perf_counter() - t0) * 1000
            if save:
                store.save_result(c["case_id"], "B3", res.model_dump_json(), res.routing, ms)
                security.assign_on_result(c["case_id"], res.routing)
            before = prev["routing"] if prev else None
            fchanged = [f.rule_id for f in res.findings if prev and next(
                (p["status"] for p in prev["findings"] if p["rule_id"] == f.rule_id), f.status.value) != f.status.value]
            return {"case_id": c["case_id"], "description": c["description"], "routing": res.routing, "before": before,
                    "changed": before is not None and before != res.routing, "findings_changed": fchanged,
                    "open": sum(f.status.value in workflow.OPEN for f in res.findings), "documents": len(res.documents),
                    "forensics": res.report.get("forensics", {}).get("level", "clean"), "ms": round(ms, 1),
                    "action": next((a.question_ro for a in res.actions if a.customer_contact), None)}
        except Exception as e:
            return {"case_id": c["case_id"], "error": str(e)[:200], "ms": round((time.perf_counter() - t0) * 1000, 1)}

    policy = None
    if policy_key:
        if policy_key not in security.EDITABLE or policy_key.startswith(("llm.", "sla.", "retention.")) or policy_value is None:
            raise HTTPException(400, "pragul nu poate fi simulat")
        typ, lo, hi, label = security.EDITABLE[policy_key]
        if not lo <= policy_value <= hi:
            raise HTTPException(400, f"valoarea trebuie să fie între {lo} și {hi}")
        policy = (policy_key, typ(policy_value), label)
        save = False                                   # a simulation never overwrites real analyses

    def work():
        started = datetime.now().isoformat(timespec="seconds")
        t_all = time.perf_counter()
        restore = None
        if policy:                                     # temporary override of one rule threshold, restored below
            POLICY_LOCK.acquire()
            from casegraph.config import load_config
            a, b = policy[0].split(".")
            cfg = load_config()
            restore = (cfg.setdefault(a, {}), b, cfg[a].get(b))
            cfg[a][b] = policy[1]
        tally = {"clear": 0, "request_evidence": 0, "human_review": 0, "forensic_high": 0, "failed": 0}
        changed, engine_ms, n = [], 0.0, 0
        q.put(("start", {"batch_id": batch_id, "n": len(rows), "workers": workers}))
        with ThreadPoolExecutor(workers) as ex:
            for r in ex.map(one, rows):
                if r is None:
                    continue
                n += 1
                engine_ms += r["ms"]
                if "error" in r:
                    tally["failed"] += 1
                else:
                    tally[r["routing"]] += 1
                    tally["forensic_high"] += r["forensics"] == "high"
                    if r["changed"]:
                        changed.append({"case_id": r["case_id"], "before": r["before"], "after": r["routing"]})
                q.put(("case", r | {"i": n - 1, "n": len(rows)}))
        if restore:
            restore[0][restore[1]] = restore[2]
            POLICY_LOCK.release()
        total = (time.perf_counter() - t_all) * 1000
        cancelled = batch_id in BATCH_CANCEL
        BATCH_CANCEL.discard(batch_id)
        with store.connect() as con:
            con.executescript(BATCH_SCHEMA)
            con.execute("INSERT INTO batch_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (batch_id, started, datetime.now().isoformat(timespec="seconds"), user,
                         (ids and "selecție" or scope) + (f" · simulare {policy[0]}={policy[1]}" if policy else ""),
                         workers, int(save), n, round(total), round(engine_ms), json.dumps(tally), json.dumps(changed), int(cancelled)))
        security.audit(user, "batch_run", None, {"batch": batch_id, "cases": n, "saved": save, "workers": workers,
                                                "changed": len(changed), "cancelled": cancelled, **tally})
        q.put(("done", {"batch_id": batch_id, "cases": n, "total_ms": round(total), "engine_ms": round(engine_ms),
                        "changed": changed, "cancelled": cancelled, "workers": workers,
                        "policy": {"key": policy[0], "value": policy[1], "label": policy[2]} if policy else None, **tally}))

    threading.Thread(target=work, daemon=True).start()

    def gen():
        while True:
            kind, payload = q.get()
            yield f"event: {kind}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            if kind == "done":
                break
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.post("/api/batch/{batch_id}/cancel")
def batch_cancel(batch_id: str):
    BATCH_CANCEL.add(batch_id)
    return {"ok": True}


@app.get("/api/batch/history")
def batch_history():
    with store.connect() as con:
        con.executescript(BATCH_SCHEMA)
        return [dict(r) | {"counts": json.loads(r["counts"]), "changed": json.loads(r["changed"])}
                for r in con.execute("SELECT * FROM batch_runs ORDER BY started_at DESC LIMIT 20")]


@app.get("/api/batch/scopes")
def batch_scopes():
    rows = store.list_cases()
    settings = security.get_settings()
    fam = sorted({c["family"] for c in rows if c.get("family")})
    return {"all": len(rows), "new": sum(not c.get("routing") for c in rows),
            "routing": {k: sum(c.get("routing") == k for c in rows) for k in ("clear", "request_evidence", "human_review")},
            "families": {f: sum(c.get("family") == f for c in rows) for f in fam},
            "sources": {k: sum(c["source"] == k for c in rows) for k in ("synthetic", "real", "upload")},
            "policies": {k: v for k, v in settings.items() if not k.startswith(("llm.", "sla.", "retention."))}}


@app.get("/api/cases/{case_id}/forensics")
def case_forensics(case_id: str):
    """Integrity signals for every document of the case. For text recovered from under a covering box,
    say whether that amount appears among the bank statement transactions."""
    c = _case(case_id)
    rep = forensics.analyse_case(Path(c["docs_dir"]))
    rep["signature_demo"] = c.get("family") == "demo_signature"
    res = store.latest_result(case_id)
    txs = res["transactions"] if res else []
    rep["integrity"] = (res or {}).get("report", {}).get("integrity")
    current_hashes = {Path(d['file']).stem: d['sha256'] for d in rep['documents']}
    if res and any(current_hashes.get(d['doc_id']) != d['sha256'] for d in res['documents']):
        rep['integrity'] = None
    rep["integrity_needs_run"] = rep["integrity"] is None
    digits = lambda t: "".join(ch for ch in t if ch.isdigit())
    for d in rep["documents"]:
        d["doc_id"] = Path(d["file"]).stem
        for sig in d["signals"]:
            if sig["kind"] == "covered_text" and digits(sig.get("hidden", "")):
                hd = digits(sig["hidden"])
                hit = next((t for t in txs if digits(f"{float(t['amount']):.2f}") == hd), None)
                sig["statement_match"] = {"amount": hit["amount"], "date": hit["booked_on"], "counterparty": hit["counterparty"]} if hit else None
    return rep


@app.get("/api/cases/{case_id}/runs")
def case_runs(case_id: str):
    _case(case_id)
    return workflow.runs(case_id)


@app.get("/api/cases/{case_id}/diff")
def case_diff(case_id: str, a: str | None = None, b: str | None = None):
    _case(case_id)
    d = workflow.diff_runs(case_id, a, b)
    if d is None:
        raise HTTPException(404, "dosarul nu a fost analizat")
    return d


class DocRequest(BaseModel):
    kind: str = "custom"
    message: str
    rule_ids: list[str] = []


@app.get("/api/cases/{case_id}/requests")
def case_requests(case_id: str):
    _case(case_id)
    return workflow.requests(case_id)


@app.post("/api/cases/{case_id}/requests")
def case_request_create(case_id: str, req: DocRequest, request: Request):
    _case(case_id)
    try:
        out = workflow.create_request(case_id, req.kind, req.message, req.rule_ids, request.state.user["username"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    integrations.emit("request.created", {"case_id": case_id, "req_id": out["req_id"], "kind": req.kind,
                                          "delivered_to_portal": bool(out["delivered_to"])})
    return out


@app.post("/api/cases/{case_id}/requests/{req_id}/cancel")
def case_request_cancel(case_id: str, req_id: str):
    workflow.cancel_request(case_id, req_id)
    return workflow.requests(case_id)


class LinkClient(BaseModel):
    username: str


@app.post("/api/cases/{case_id}/client")
def case_link_client(case_id: str, req: LinkClient, request: Request):
    _case(case_id)
    try:
        workflow.link_client(case_id, req.username, request.state.user["username"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"client": req.username}


class NoteRequest(BaseModel):
    rule_id: str | None = None
    text: str = ""
    flag: str = "note"


@app.get("/api/cases/{case_id}/notes")
def case_notes(case_id: str):
    return workflow.notes(case_id)


@app.post("/api/cases/{case_id}/notes")
def case_note_add(case_id: str, req: NoteRequest, request: Request):
    _case(case_id)
    try:
        workflow.add_note(case_id, req.rule_id, req.text, req.flag, request.state.user["username"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    return workflow.notes(case_id)


@app.get("/api/cases/{case_id}/worksheet.md")
def case_worksheet(case_id: str):
    _case(case_id)
    try:
        md = workflow.worksheet(case_id)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return Response(md, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="fisa_{case_id}.md"'})


@app.post("/api/cases/{case_id}/reanalyze")
def case_reanalyze(case_id: str, request: Request):
    _case(case_id)
    return {"job_id": workflow.start_job(case_id, "cererea analistului", request.state.user["username"])}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    j = workflow.job(job_id)
    if not j:
        raise HTTPException(404, "job not found")
    return j


@app.get("/api/notifications")
def my_notifications(request: Request):
    return workflow.notifications(request.state.user["username"])


@app.post("/api/notifications/read")
def my_notifications_read(request: Request):
    workflow.mark_read(request.state.user["username"])
    return {"ok": True}


def _own_case(case_id: str, request: Request) -> dict:
    u = request.state.user
    if u["role"] == "client" and case_id not in workflow.client_cases(u["username"]):
        raise HTTPException(404, "dosar inexistent")        # same answer as a missing case: no enumeration
    return _case(case_id)


@app.get("/api/portal/cases")
def portal_cases(request: Request):
    return [workflow.client_view(cid) for cid in workflow.client_cases(request.state.user["username"])]


@app.get("/api/portal/cases/{case_id}")
def portal_case(case_id: str, request: Request):
    _own_case(case_id, request)
    return workflow.client_view(case_id)


def _check_pdf(data: bytes, docs_dir: Path) -> None:
    from casegraph.intake import pdf_problem
    problem = pdf_problem(data)
    if problem:
        raise HTTPException(400, f"Fișierul {problem}.")
    sha = hashlib.sha256(data).hexdigest()
    if any(hashlib.sha256(p.read_bytes()).hexdigest() == sha for p in docs_dir.glob("*.pdf")):
        raise HTTPException(409, "Acest document este deja în dosar.")


def _receive_document(case_id: str, name: str, data: bytes, req_id: str | None, by: str, reason: str) -> dict:
    c = _case(case_id)
    _check_pdf(data, Path(c["docs_dir"]))
    doc_id = store.add_document(case_id, name, data)
    _extraction_cache.pop(case_id, None)
    stored = next((p.name for p in Path(_case(case_id)["docs_dir"]).glob("*.pdf") if p.stem == doc_id), name)
    reqs = workflow.fulfil(case_id, req_id, stored)
    security.audit(by, "document_received", case_id, {"file": stored, "requests": reqs, "via": reason})
    workflow.notify_staff(case_id, "document", f"Document nou în dosar: {stored}. Reanaliza a pornit automat.")
    job_id = workflow.start_job(case_id, f"documentul {stored}", by, reqs)
    integrations.emit("document.received", {"case_id": case_id, "file": stored, "via": reason, "requests": reqs, "job_id": job_id})
    return {"doc_id": doc_id, "file": stored, "job_id": job_id, "requests": reqs}


class ChatMessage(BaseModel):
    text: str


@app.get("/api/portal/cases/{case_id}/chat")
def portal_chat_get(case_id: str, request: Request):
    from casegraph import client_assistant as ca
    _own_case(case_id, request)
    u = request.state.user
    return {"greeting": ca.greeting(case_id, u.get("name", "")), "history": ca.history(case_id)}


@app.post("/api/portal/cases/{case_id}/chat")
def portal_chat_post(case_id: str, msg: ChatMessage, request: Request):
    from casegraph import client_assistant as ca
    _own_case(case_id, request)
    if not msg.text.strip():
        raise HTTPException(400, "mesaj gol")
    u = request.state.user
    return ca.answer(case_id, u["username"], u.get("name", ""), msg.text)


@app.get("/api/portal/cases/{case_id}/messages")
def portal_messages(case_id: str, request: Request):
    from casegraph import client_assistant as ca
    _own_case(case_id, request)
    return ca.thread(case_id)


@app.post("/api/portal/cases/{case_id}/messages")
def portal_message_send(case_id: str, msg: ChatMessage, request: Request):
    from casegraph import client_assistant as ca
    _own_case(case_id, request)
    u = request.state.user
    try:
        ca.send_direct(case_id, u["username"], u.get("name", ""), msg.text, from_staff=False)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return ca.thread(case_id)


@app.post("/api/cases/{case_id}/messages")
def case_message_send(case_id: str, msg: ChatMessage, request: Request):
    from casegraph import client_assistant as ca
    _case(case_id)
    u = request.state.user
    if not workflow.client_of(case_id):
        raise HTTPException(400, "dosarul nu are cont de client în portal")
    try:
        ca.send_direct(case_id, u["username"], u.get("name", ""), msg.text, from_staff=True)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return ca.history(case_id)


@app.get("/api/cases/{case_id}/chat")
def case_chat(case_id: str):
    """Analyst view of the client's conversation with the portal assistant."""
    from casegraph import client_assistant as ca
    _case(case_id)
    return ca.history(case_id)


@app.post("/api/portal/cases/{case_id}/upload")
async def portal_upload(case_id: str, request: Request, file: UploadFile = File(...), req_id: str = Form(None)):
    _own_case(case_id, request)
    data = await file.read()
    return _receive_document(case_id, file.filename or "document.pdf", data, req_id, request.state.user["username"], "portal")


@app.get("/api/live/{case_id}")
def live_view(case_id: str):
    """The analyst and client views of one case side by side, for the Live Room."""
    c = _case(case_id)
    rr = workflow.run_result(case_id)
    hist = workflow.runs(case_id)
    first = workflow.run_result(case_id, hist[0]["run_id"])[1] if hist else None
    extra = [p.name for p in sorted(Path(c["extra_dir"]).glob("*.pdf"))] if c.get("extra_dir") and Path(c["extra_dir"]).exists() else []
    return {"case": c, "run_id": rr[0] if rr else None, "result": rr[1] if rr else None, "first": first,
            "runs": hist, "diff": workflow.diff_runs(case_id) if hist else None,
            "client": workflow.client_view(case_id), "client_user": workflow.client_of(case_id),
            "requests": workflow.requests(case_id), "job": workflow.last_job(case_id),
            "audit": security.audit_log(12, case_id), "extra_documents": extra,
            "simulatable": c["source"] == "synthetic" and bool(extra)}


@app.post("/api/live/{case_id}/restart")
def live_restart(case_id: str, request: Request):
    """Demo cases only: back to the generated documents and a fresh first analysis."""
    c = _case(case_id)
    if c["source"] != "synthetic" or not (c.get("extra_dir") and Path(c["extra_dir"]).exists()):
        raise HTTPException(403, "doar dosarele demo pot fi repornite")
    store.reset_case(case_id)
    workflow.reset(case_id)
    _extraction_cache.pop(case_id, None)
    if os.environ.get("CASEGRAPH_DEMO_USERS", "1") == "1" and not workflow.client_of(case_id):
        try:
            workflow.link_client(case_id, "client", request.state.user["username"])
        except ValueError:
            pass
    workflow.start_job(case_id, "pornirea demonstrației", request.state.user["username"], background=False)
    return live_view(case_id)


class SimulateClient(BaseModel):
    extra_name: str
    req_id: str | None = None


@app.post("/api/live/{case_id}/simulate-client")
def live_simulate_client(case_id: str, req: SimulateClient, request: Request):
    """Demo only: deliver a prepared document of a synthetic case as if the client had uploaded it.
    Refused for real or uploaded cases; recorded in the audit trail as a simulation by the analyst."""
    c = _case(case_id)
    if c["source"] != "synthetic":
        raise HTTPException(403, "simularea clientului e permisă doar pe dosare sintetice")
    src = Path(c["extra_dir"] or "") / Path(req.extra_name).name
    if not src.exists():
        raise HTTPException(404, "documentul pregătit nu există")
    return _receive_document(case_id, src.name, src.read_bytes(), req.req_id, request.state.user["username"],
                             "simulare client (demo)")


def _case(case_id: str) -> dict:
    try:
        return store.get_case(case_id)
    except KeyError:
        raise HTTPException(404, f"case {case_id} not found")


def _extractions(case_id: str, docs_dir: Path):
    key = tuple(sorted((p.name, p.stat().st_mtime) for p in docs_dir.glob("*.pdf")))
    hit = _extraction_cache.get(case_id)
    if hit and hit[0] == key:
        return hit[1]
    exs = extract_case(case_id, docs_dir)
    _extraction_cache[case_id] = (key, exs)
    return exs


def _require_anonymization(request: Request, anonymize: bool) -> None:
    """Uploads are anonymised; only an administrator may keep the originals (and those never reach external AI)."""
    user = getattr(request.state, "user", None) or {}
    if not anonymize and AUTH_ON and user.get("role") != "admin":
        raise HTTPException(403, "Doar administratorul poate încărca un dosar fără anonimizare.")


def _client(use_llm: bool, case_id: str | None = None) -> LLMClient | None:
    """The external AI client, only for cases whose documents are anonymised or fictitious."""
    if not use_llm:
        return None
    if case_id:
        from casegraph import privacy
        ok, why = privacy.llm_allowed(_case(case_id))
        if not ok:
            security.audit("system", "llm_blocked_privacy", case_id, {})
            raise HTTPException(403, why)
    return LLMClient()


# ------------------------------------------------------------------ cases

@app.get("/api/status")
def status():
    from casegraph.llm import spent_usd
    c = LLMClient()
    blocked = c.mode == "off" or spent_usd() >= float(os.environ.get("CASEGRAPH_BUDGET_USD", "1.50"))
    return {"llm_mode": c.mode, "model": c.model, "api_key_present": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "llm_blocked": blocked, **store.stats()}


@app.get("/api/cases")
def cases():
    return store.list_cases()


@app.post("/api/cases")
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


@app.get("/api/cases/overview")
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


@app.get("/api/ask")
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


@app.get("/api/clients")
def client_accounts():
    """Client accounts an operator can link a case to (names only, no credentials)."""
    return [{"username": u["username"], "name": u["name"]} for u in security.list_users() if u["role"] == "client" and u["active"]]


@app.post("/api/intake/pile")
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


@app.get("/api/intake/pile/demo.zip")
def intake_pile_demo():
    from casegraph import bulk
    return Response(bulk.demo_pile(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="teanc_demo_30_documente.zip"'})


@app.get("/api/intake/samples")
def intake_samples():
    out = []
    for key, (label, folder, extra) in SAMPLES.items():
        files = sorted(p.name for p in (ROOT / folder).glob("*.pdf"))
        if key == "probleme":
            files = [f for f in files if "statement" not in f] + ["alt_04_payslip.pdf"]
        out.append({"key": key, "label": label, "files": files})
    return out


@app.get("/api/intake/samples/{key}/{name}")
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
    use_llm: bool = True


@app.post("/api/cases/{case_id}/investigate")
def investigate(case_id: str, req: InvestigateRequest = InvestigateRequest()):
    c = _case(case_id)
    docs = Path(c["docs_dir"])
    client = _client(req.use_llm and req.system == "B3", case_id)
    t0 = time.perf_counter()
    exs = None if (client and client.mode != "off") else _extractions(case_id, docs)
    res = run_case(case_id, docs, date.fromisoformat(c["case_date"]), Options(system=req.system),
                   extractions=exs, client=client)
    ms = (time.perf_counter() - t0) * 1000
    if req.system == "B3":
        forensics.apply_to_result(res, docs)
        store.save_result(case_id, req.system, res.model_dump_json(), res.routing, ms)
        security.assign_on_result(case_id, res.routing)
    return {"duration_ms": round(ms, 1), "result": json.loads(res.model_dump_json())}


@app.get("/api/cases/{case_id}/investigate/stream")
def investigate_stream(case_id: str, use_llm: bool = False):
    """Server-sent events: every agent event as it happens, then the saved result."""
    import queue
    import threading

    c = _case(case_id)
    docs = Path(c["docs_dir"])
    client = _client(use_llm, case_id)
    q: queue.Queue = queue.Queue()

    def work():
        try:
            t0 = time.perf_counter()
            exs = None if (client and client.mode != "off") else _extractions(case_id, docs)
            res = run_case(case_id, docs, date.fromisoformat(c["case_date"]), Options(system="B3"),
                           extractions=exs, client=client, emit=lambda e: q.put(("event", e)))
            forensics.apply_to_result(res, docs)
            ms = (time.perf_counter() - t0) * 1000
            store.save_result(case_id, "B3", res.model_dump_json(), res.routing, ms)
            security.assign_on_result(case_id, res.routing)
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
    policy: str = "rules"          # rules | llm
    use_llm: bool = False          # the AI reader (and the llm policy) need it
    apply: bool = False            # send the drafted requests to the client portal


@app.post("/api/cases/{case_id}/coordinate")
def coordinate_case(case_id: str, req: CoordinateRequest = CoordinateRequest()):
    """The coordinator agent: the tools it chose, why, what each found, and the tools it skipped."""
    from casegraph.coordinator import coordinate
    if req.policy not in ("rules", "llm"):
        raise HTTPException(400, "policy trebuie să fie rules sau llm")
    c = _case(case_id)
    client = _client(req.use_llm or req.policy == "llm", case_id)
    out = coordinate(case_id, Path(c["docs_dir"]), date.fromisoformat(c["case_date"]), case=c,
                     policy=req.policy if client else "rules", client=client, apply=req.apply)
    out.pop("_result", None)
    return json.loads(json.dumps(out, ensure_ascii=False, default=str))


AGENTS = [
    {"id": "intake", "name": "Case Dispatcher", "ro": "Dispecer de caz", "kind": "deterministic",
     "role": "Primește dosarul, verifică fișierele, pornește fluxul și decide traseul final.",
     "guardrails": ["Doar PDF, maximum 15 MB și 30 de pagini", "Nicio decizie de credit; doar rutare către operator"]},
    {"id": "extract", "name": "Document Intelligence Agent", "ro": "Agent de citire documente", "kind": "hybrid",
     "role": "Clasifică documentele și extrage valorile cu proveniență (pagină, poziție). LLM doar pentru ce parserul nu poate citi sigur.",
     "guardrails": ["Valoarea LLM trebuie să apară pe rândul citat (grounding)", "Valori ambigue sau neplauzibile sunt aruncate, nu ghicite", "Textul documentului e tratat ca date nesigure"],
     "llm_agent": "extraction"},
    {"id": "resolve", "name": "Entity Resolution Engine", "ro": "Motor de identitate", "kind": "deterministic",
     "role": "Leagă persoana și angajatorul între documente: întâi CNP, CUI, IBAN; numele doar ca indiciu.",
     "guardrails": ["Numele singur nu stabilește identitatea", "Un CUI diferit învinge orice asemănare de nume"]},
    {"id": "verify", "name": "Compliance Rules Engine", "ro": "Motor de reguli", "kind": "deterministic",
     "role": "Rulează cele 14 verificări (CNP, angajator, salariu, brut→net, încasări, valabilitate, solduri).",
     "guardrails": ["Aritmetică exactă în Decimal", "Lipsa unei dovezi nu e tratată drept contradicție"]},
    {"id": "investigate", "name": "Investigator Agent", "ro": "Agent investigator", "kind": "hybrid",
     "role": "Testează explicații alternative (tranșe, plată decalată, brut/net, curs, mărire). LLM-ul atribuie plătitori pe care potrivirea de nume îi ratează.",
     "guardrails": ["Statutul îl decide un test numeric, nu plauzibilitatea", "Poate cita doar tranzacții existente"],
     "llm_agent": "investigator"},
    {"id": "criticize", "name": "Evidence Critic", "ro": "Critic de dovezi", "kind": "hybrid",
     "role": "Contestă explicațiile: citări inexistente, unități amestecate, dovezi contrare omise.",
     "guardrails": ["Obiecțiile fără dovezi existente sunt aruncate", "O obiecție validă blochează închiderea cazului"],
     "llm_agent": "critic"},
    {"id": "plan", "name": "Resolution Planner", "ro": "Planificator de cereri", "kind": "deterministic",
     "role": "Alege documentul care reduce cel mai mult incertitudinea per minut de efort (câștig informațional / cost).",
     "guardrails": ["Nu contactează clientul; doar propune", "Clasament auditabil, cu costuri explicite"]},
    {"id": "report", "name": "Case Reporter", "ro": "Agent de raportare", "kind": "hybrid",
     "role": "Scrie rezumatul pentru operator, în română și engleză, separând faptele de ipoteze.",
     "guardrails": ["Fiecare citare trebuie să existe, altfel se folosește șablonul", "Nu recomandă aprobarea sau respingerea"],
     "llm_agent": "reporter"},
    {"id": "cashflow", "name": "Cash-flow Analyst", "ro": "Analist de cash-flow", "kind": "deterministic",
     "role": "Citește tot extrasul: salariul pe luni și stabilitatea lui, ratele la alte bănci și IFN, chiria, pariurile, creditele rapide, popririle.",
     "guardrails": ["Doar tranzacții existente în extras", "Semnalează, nu judecă: decizia rămâne la analist"]},
    {"id": "eligibility", "name": "Eligibility Calculator", "ro": "Calculator de eligibilitate", "kind": "deterministic",
     "role": "Venitul eligibil (minimul dintre fluturaș și încasări) și gradul de îndatorare față de limitele BNR, pentru suma cerută.",
     "guardrails": ["Venitul prudent, nu cel declarat", "Calcul orientativ; nu aprobă creditul"]},
    {"id": "sanctions", "name": "Sanctions Screening", "ro": "Verificare sancțiuni", "kind": "deterministic",
     "role": "Compară solicitantul și angajatorul cu lista consolidată UE a sancțiunilor financiare (~30.800 de nume).",
     "guardrails": ["Potrivirea e un indiciu, confirmat de conformitate", "Lista oficială, descărcată, fără servicii terțe"]},
    {"id": "anaf", "name": "Employer Registry Check", "ro": "Verificare angajator ANAF", "kind": "deterministic",
     "role": "Caută CUI-ul angajatorului în registrul public ANAF: existență, stare fiscală, TVA, denumire oficială.",
     "guardrails": ["Serviciu public gratuit, rezultat păstrat 24 de ore", "Un CUI negăsit e semnalat, nu respins automat"]},
]


@app.post("/api/demo/reset")
def demo_reset():
    from casegraph import demo
    return demo.reset()


@app.get("/api/public/proof")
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


@app.get("/api/executive")
def executive_view(monthly: int = 2000, rate: float = 60, fx: float = 4.6, ai_share: float = 0.5):
    """One-page summary for management: impact, trust, what is automated, next step."""
    return _executive(monthly, rate, fx, ai_share)


@app.get("/api/executive.pdf")
def executive_pdf(monthly: int = 2000, rate: float = 60, fx: float = 4.6, ai_share: float = 0.5):
    from casegraph import executive
    return Response(executive.pdf(_executive(monthly, rate, fx, ai_share)), media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="raport_conducere_casegraph.pdf"'})


@app.get("/api/model-card")
def model_card_view():
    from casegraph import model_card
    return model_card.build()


@app.get("/api/agents")
def agents_info():
    from casegraph.llm import LEDGER
    ledger = json.loads(LEDGER.read_text()) if LEDGER.exists() else {}
    by = ledger.get("by_agent", {})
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
    return {"agents": [{**a, "stats": stats.get(a["id"], {}), "llm": by.get(a.get("llm_agent", ""), None),
                        "avg_ms": avg.get(a["id"]), "recent": recent.get(a["id"], []), "impact": impact.get(a["id"])} for a in AGENTS],
            "totals": extra, "ledger": {k: v for k, v in ledger.items() if k != "by_agent"},
            "budget_usd": budget, "llm_mode": mode, "llm_blocked": mode == "off" or spent_usd() >= budget,
            "total_ms": round(sum(avg.values()), 2)}


def _report(name: str) -> dict | None:
    p = ROOT / "reports" / name
    try:
        return json.loads(p.read_text()) if p.exists() else None
    except json.JSONDecodeError:
        return None


@app.get("/api/dashboard/me")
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


@app.get("/api/portfolio")
def portfolio():
    """Aggregates over the latest run of every case, for the executive dashboard."""
    from collections import Counter
    matrix: dict[str, Counter] = {}
    routing, actions, families, flows = Counter(), Counter(), {}, Counter()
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


@app.get("/api/cases/{case_id}")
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


@app.get("/api/cases/{case_id}/compare")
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


@app.get("/api/cases/{case_id}/graph")
def graph(case_id: str):
    r = store.latest_result(case_id)
    if not r:
        raise HTTPException(404, "investigate the case first")
    return to_json(build_graph(CaseResult.model_validate(r)))


@app.post("/api/cases/{case_id}/documents")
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


@app.post("/api/cases/{case_id}/reset")
def reset(case_id: str):
    _case(case_id)
    store.reset_case(case_id)
    workflow.reset(case_id)
    _extraction_cache.pop(case_id, None)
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


@app.get("/api/cases/{case_id}/documents/{doc_id}/integrity")
def doc_integrity(case_id: str, doc_id: str, run: str | None = None):
    c = _case(case_id)
    path = Path(c["docs_dir"]) / f"{Path(doc_id).name}.pdf"
    if not path.exists():
        raise HTTPException(404, "document not found")
    return workflow.check_document(case_id, Path(doc_id).name, path, run)


@app.get("/api/cases/{case_id}/documents/{doc_id}/page/{page}.png")
def page_png(case_id: str, doc_id: str, page: int, dpi: int = 110, run: str | None = None):
    c = _case(case_id)
    path = _verified_doc(case_id, c, doc_id, run)
    with pymupdf.open(path) as doc:
        if not 1 <= page <= doc.page_count:
            raise HTTPException(404, "page not found")
        png = doc[page - 1].get_pixmap(dpi=min(max(dpi, 50), 200)).tobytes("png")
    return Response(png, media_type="image/png")


@app.get("/api/cases/{case_id}/documents/{doc_id}/crop.png")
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


@app.get("/api/cases/{case_id}/documents/{doc_id}/meta")
def doc_meta(case_id: str, doc_id: str, run: str | None = None):
    c = _case(case_id)
    path = _verified_doc(case_id, c, doc_id, run)
    with pymupdf.open(path) as doc:
        return {"pages": [{"width": p.rect.width, "height": p.rect.height} for p in doc]}


@app.post("/api/cases/{case_id}/counterfactual")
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


@app.post("/api/cases/{case_id}/reviews")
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


@app.post("/api/cases/{case_id}/ask")
def ask(case_id: str, req: AskRequest):
    from casegraph.services import ask_copilot
    _case(case_id)
    r = store.latest_result(case_id)
    if not r:
        raise HTTPException(400, "investigate the case first")
    if not req.question.strip() or len(req.question) > 800:
        raise HTTPException(400, "question must be 1-800 characters")
    return ask_copilot(CaseResult.model_validate(r), req.question, _client(req.use_llm, case_id))


@app.get("/api/cases/{case_id}/letter")
def letter(case_id: str):
    from casegraph.services import request_letter
    _case(case_id)
    r = store.latest_result(case_id)
    if not r:
        raise HTTPException(400, "investigate the case first")
    res = CaseResult.model_validate(r)
    person = next((e.names[0] for e in res.entities if e.kind == "person" and e.names), None)
    return request_letter(res, case_id, person.title() if person else None)


@app.get("/api/cases/{case_id}/audit.pdf")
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


class TruthRequest(BaseModel):
    claims: list[dict]          # {doc_file, doc_type, key, value, currency?, basis?}
    findings: list[dict]        # {rule_id, status, acceptable_hypotheses, required_evidence}
    transactions: list[dict] = []
    annotator: str = "operator"


@app.post("/api/cases/{case_id}/truth")
def save_truth(case_id: str, req: TruthRequest):
    _case(case_id)
    from casegraph.models import RULE_IDS
    if sorted(f["rule_id"] for f in req.findings) != RULE_IDS:
        raise HTTPException(400, "annotate all 14 checks")
    out = store.save_truth(case_id, req.claims, req.findings, req.transactions, req.annotator)
    return {"saved_to": str(out.relative_to(ROOT)) if out.is_relative_to(ROOT) else str(out)}


@app.get("/api/cases/{case_id}/truth")
def get_truth(case_id: str):
    _case(case_id)
    return store.load_truth(case_id) or {}


# ------------------------------------------------------------------ benchmark

def _clean(o):
    """Replace NaN/inf (undefined metrics, e.g. no cases to reconcile) with null."""
    import math
    if isinstance(o, float):
        return None if math.isnan(o) or math.isinf(o) else o
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    return o


@app.get("/api/benchmark")
def benchmark():
    out = {}
    for p in sorted((ROOT / "reports").glob("*.json")):
        try:
            data = json.loads(p.read_text())
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "systems" in data:
            for s in data["systems"].values():
                s.pop("errors", None)
        out[p.stem] = data
    return _clean(out)


# ------------------------------------------------------------------ data lab

DATASETS = [
    {"id": "dev", "name": "CaseGraph-Synthetic · dezvoltare", "kind": "sintetic", "path": "data/synthetic/dev",
     "bench": "bench_dev", "extraction": "extraction_dev", "license": "propriu (MIT)",
     "desc": "Dosare fictive generate din „adevărul latent”: 22 de scenarii, inclusiv 9 excepții (storno, cont comun, primă, contract încetat...). Template-uri A, B, C."},
    {"id": "val", "name": "CaseGraph-Synthetic · validare", "kind": "sintetic", "path": "data/synthetic/val",
     "bench": "bench_val", "extraction": "extraction_val", "license": "propriu (MIT)",
     "desc": "Variante „gemene” ale scenariilor, folosite pentru reglaj."},
    {"id": "test", "name": "Test nevăzut · template D", "kind": "sintetic held-out", "path": "data/heldout/test",
     "bench": "bench_test", "extraction": "extraction_test", "license": "propriu (MIT)",
     "desc": "Layout pe două coloane, date cu cratimă, titluri diferite, extras cu sold curent. Generat înainte de rescrierea parserului."},
    {"id": "scan_light", "name": "Scanări · calitate bună", "kind": "scanat (imagine)", "path": "data/scanned/test_light",
     "bench": "bench_test_scan_light", "extraction": "extraction_scan_light", "license": "propriu (MIT)",
     "desc": "Setul de test rasterizat la 170 dpi, rotație ≤0,6°, zgomot redus. Citit prin OCR local (Apple Vision) cu îndreptare automată."},
    {"id": "scan_medium", "name": "Scanări · calitate medie", "kind": "scanat (imagine)", "path": "data/scanned/test_medium",
     "bench": "bench_test_scan_medium", "extraction": "extraction_scan_medium", "license": "propriu (MIT)",
     "desc": "150 dpi, rotație ≤1,4°, neclaritate, zgomot și compresie JPEG; ca un document scanat la ghișeu."},
    {"id": "scan_heavy", "name": "Scanări · calitate slabă", "kind": "scanat (imagine)", "path": "data/scanned/test_heavy",
     "bench": "bench_test_scan_heavy", "extraction": "extraction_scan_heavy", "license": "propriu (MIT)",
     "desc": "120 dpi, rotație ≤2,5°, zgomot puternic și JPEG 50; ca o fotografie făcută cu telefonul."},
    {"id": "realforms", "name": "Formular public real (Porsche Leasing)", "kind": "layout real", "path": "data/realforms",
     "bench": "bench_realforms", "extraction": "extraction_realforms", "license": "formular public; valori fictive",
     "desc": "Adeverința de venit publicată de Porsche Leasing România, completată cu valori fictive peste liniile formularului; 6 luni de venit."},
    {"id": "bankstatemently", "name": "Bankstatemently (extern)", "kind": "extern · 4 limbi", "path": "data/external/bankstatemently/datasets",
     "bench": None, "extraction": None, "license": "MIT",
     "desc": "5 extrase publice din Singapore, SUA, Olanda, Hong Kong și Canada (EN/NL/FR). Folosite pentru agentul de extragere."},
    {"id": "kleister", "name": "Kleister-Charity · rapoarte financiare reale", "kind": "real public", "path": "data/external/kleister/pdf",
     "bench": None, "extraction": None, "license": "documente publice (Charity Commission UK)",
     "desc": "Rapoarte anuale reale ale organizațiilor caritabile britanice, multe scanate, 20-70 de pagini. Câmpuri adnotate oficial: număr de înregistrare, dată, venituri, cheltuieli, nume. Dezvoltare pe 30 de rapoarte, test pe 30 complet noi."},
    {"id": "real", "name": "Dosare reale anonimizate", "kind": "real", "path": "data/real",
     "bench": "bench_real", "extraction": "extraction_real", "license": "privat, anonimizat local",
     "desc": "Dosarele încărcate de operator, anonimizate și adnotate în aplicație. Singurul test cu adevărat real."},
]


def _ds_stats(ds: dict) -> dict:
    root = ROOT / ds["path"]
    pdfs = sorted(root.rglob("*.pdf")) if root.exists() else []
    pages = 0
    for p in pdfs[:400]:
        try:
            with pymupdf.open(p) as d:
                pages += d.page_count
        except Exception:
            pass
    cases = [json.loads(m.read_text()) for m in root.rglob("case.json")] if root.exists() else []
    out = {**{k: v for k, v in ds.items() if k not in ("bench", "extraction")},
           "cases": len(cases), "documents": len(pdfs), "pages": pages,
           "families": len({c.get("family") for c in cases}), "available": bool(pdfs),
           "extraction": None, "verdict": None}
    rep = ROOT / "reports"
    if ds.get("bench") and (rep / f"{ds['bench']}.json").exists():
        b = json.loads((rep / f"{ds['bench']}.json").read_text())["systems"]
        out["verdict"] = {k: round(v["metrics"]["status_accuracy"], 4) for k, v in b.items()}
        out["unsupported"] = {k: round(v["metrics"]["unsupported_resolution_rate"], 4) for k, v in b.items()}
    if ds.get("extraction") and (rep / f"{ds['extraction']}.json").exists():
        e = json.loads((rep / f"{ds['extraction']}.json").read_text())
        tot = max(e.get("claims_total", 0), 1)
        out["extraction"] = {"accuracy": round(e.get("claims_correct", 0) / tot, 4), "wrong": e.get("claims_wrong", 0),
                             "missing": e.get("claims_missing", 0), "tx": [e.get("tx_correct", 0), e.get("tx_total", 0)]}
    if ds["id"] == "kleister":
        latest = next((n for n in ("kleister_heldout9", "kleister_heldout7d", "kleister_heldout7c", "kleister_heldout7b", "kleister_heldout7", "kleister_heldout6", "kleister_heldout5", "kleister_heldout3", "kleister_heldout2", "kleister_heldout")
                       if (rep / f"{n}_llm.json").exists()), "kleister_heldout")
        pair = (("rules", f"{latest}_rules.json"), ("agent", f"{latest}_llm.json"))
        out["kleister_runs"] = []
        for n, label in (("kleister_heldout", "v1 · rapoartele 60–90"), ("kleister_heldout2", "v2 · rapoartele 90–120"),
                         ("kleister_heldout3", "v3 · rapoartele 120–150"), ("kleister_heldout5", "v4 · imagini adaptive · 180–210"),
                         ("kleister_heldout6", "v5 · rapoartele 210–240"),
                         ("kleister_heldout7", "v6 · registru + reconciliere · 240–270"),
                         ("kleister_heldout7b", "v7 · tabele financiare citite mai bine · 240–270"),
                         ("kleister_heldout7c", "v8 · date, numere din registru, formulare CC16a · 240–270"),
                         ("kleister_heldout7d", "v9 · model învățat pentru totaluri · 240–270"),
                         ("kleister_heldout9", "v10 · rulare live pe 50 de rapoarte noi · 270–320")):
            if (rep / f"{n}_llm.json").exists():
                t0 = json.loads((rep / f"{n}_llm.json").read_text())["total"]
                out["kleister_runs"].append({"label": label, "accuracy": round(t0["correct"] / max(t0["total"], 1), 4),
                                             "wrong": t0["wrong"], "fields": t0["total"]})
        def wilson(c, n):
            p_, z = c / n, 1.96
            c_ = (p_ + z * z / (2 * n)) / (1 + z * z / n)
            h_ = z * math.sqrt(p_ * (1 - p_) / n + z * z / (4 * n * n)) / (1 + z * z / n)
            return [round(c_ - h_, 3), round(c_ + h_, 3)]
        # free mode (rules only, no paid AI) on 170 reports never used in development
        f8 = next((f for f in ("kleister_heldout8d_rules.json", "kleister_heldout8c_rules.json", "kleister_heldout8b_rules.json", "kleister_heldout8_rules.json") if (rep / f).exists()), None)
        if f8:
            t8 = json.loads((rep / f8).read_text())["total"]
            b8 = json.loads((rep / "kleister_heldout8_rules_noloose.json").read_text())["total"] if (rep / "kleister_heldout8_rules_noloose.json").exists() else None
            out["kleister_free"] = {"total": t8["total"], "accuracy": round(t8["correct"] / t8["total"], 4), "ci95": wilson(t8["correct"], t8["total"]),
                                    "before": round(b8["correct"] / b8["total"], 4) if b8 else None,
                                    "label": "mod gratuit, 170 de rapoarte noi (270–440)"}
        if (rep / "kleister_heldout9_llm.json").exists():
            t9 = json.loads((rep / "kleister_heldout9_llm.json").read_text())["total"]
            out["kleister_pooled"] = {"total": t9["total"], "accuracy": round(t9["correct"] / t9["total"], 4),
                                      "ci95": wilson(t9["correct"], t9["total"]), "label": "versiunea finală, rulare live pe 50 de rapoarte noi (270–320)"}
        f7 = None if (rep / "kleister_heldout9_llm.json").exists() else next((f for f in ("kleister_heldout7d_llm.json", "kleister_heldout7c_llm.json", "kleister_heldout7b_llm.json", "kleister_heldout7_llm.json") if (rep / f).exists()), None)
        if f7:
            t7 = json.loads((rep / f7).read_text())["total"]
            n_, p_ = t7["total"], t7["correct"] / t7["total"]
            z = 1.96                                   # Wilson interval
            c_ = (p_ + z * z / (2 * n_)) / (1 + z * z / n_)
            h_ = z * math.sqrt(p_ * (1 - p_) / n_ + z * z / (4 * n_ * n_)) / (1 + z * z / n_)
            out["kleister_pooled"] = {"total": n_, "accuracy": round(p_, 4), "ci95": [round(c_ - h_, 3), round(c_ + h_, 3)],
                                      "label": "versiunea finală, 30 de rapoarte noi (240–270)"}
        elif "kleister_pooled" not in out and (rep / "kleister_heldout6_llm.json").exists():
            t6 = json.loads((rep / "kleister_heldout6_llm.json").read_text())["total"]
            out["kleister_pooled"] = {"total": t6["total"], "accuracy": round(t6["correct"] / t6["total"], 4),
                                      "ci95": [0.795, 0.907], "label": "versiunea finală, 30 de rapoarte noi"}
        elif "kleister_pooled" not in out and (rep / "kleister_v3_pooled.json").exists():
            out["kleister_pooled"] = json.loads((rep / "kleister_v3_pooled.json").read_text())
        for tag, f in pair:
            if (rep / f).exists():
                t = json.loads((rep / f).read_text())["total"]
                out["extraction"] = out.get("extraction") or {}
                out["extraction"][f"{tag}_accuracy"] = round(t["correct"] / max(t["total"], 1), 4)
                out["extraction"][f"{tag}_wrong"] = t["wrong"]
                out["extraction"]["fields"] = t["total"]
        if out.get("extraction"):
            out["extraction"]["accuracy"] = out["extraction"].get("agent_accuracy")
            out["extraction"]["wrong"] = out["extraction"].get("agent_wrong")
    if ds["id"] == "bankstatemently" and (rep / "external_bankstatemently_agent.json").exists():
        rows = json.loads((rep / "external_bankstatemently_agent.json").read_text())
        out["extraction"] = {"agent_tx": [sum(r["tx_found"] for r in rows), sum(r["tx_expected"] or 0 for r in rows)],
                             "parser_tx": [0, sum(r["tx_expected"] or 0 for r in rows)]}
    return out


@app.get("/api/datasets")
def datasets():
    return _clean([_ds_stats(d) for d in DATASETS])


@app.get("/api/datasets/{ds_id}/thumb.png")
def dataset_thumb(ds_id: str, doc: int = 0):
    ds = next((d for d in DATASETS if d["id"] == ds_id), None)
    if not ds:
        raise HTTPException(404, "unknown dataset")
    pdfs = sorted((ROOT / ds["path"]).rglob("*.pdf"))
    if not pdfs:
        raise HTTPException(404, "no documents")
    prefer = [p for p in pdfs if any(k in p.name for k in ("statement", "adeverinta", "certificate"))] or pdfs
    with pymupdf.open(prefer[min(doc, len(prefer) - 1)]) as d:
        png = d[0].get_pixmap(dpi=48).tobytes("png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})


# ------------------------------------------------------------------ frontend

DIST = ROOT / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        return FileResponse(DIST / "index.html")
