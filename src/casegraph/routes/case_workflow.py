"""Case history, requests to the client, notes, jobs, notifications, the client portal and the Live Room."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from casegraph import forensics, integrations, security, store, workflow
from casegraph.extract.incremental import DOCUMENT_READ_CACHE
from casegraph.routes.common import _case, _own_case, _receive_document

router = APIRouter()


@router.get("/api/cases/{case_id}/forensics")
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


@router.get("/api/cases/{case_id}/runs")
def case_runs(case_id: str):
    _case(case_id)
    return workflow.runs(case_id)


@router.get("/api/cases/{case_id}/diff")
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


@router.get("/api/cases/{case_id}/requests")
def case_requests(case_id: str):
    _case(case_id)
    return workflow.requests(case_id)


@router.post("/api/cases/{case_id}/requests")
def case_request_create(case_id: str, req: DocRequest, request: Request):
    _case(case_id)
    try:
        out = workflow.create_request(case_id, req.kind, req.message, req.rule_ids, request.state.user["username"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    integrations.emit("request.created", {"case_id": case_id, "req_id": out["req_id"], "kind": req.kind,
                                          "delivered_to_portal": bool(out["delivered_to"])})
    return out


@router.post("/api/cases/{case_id}/requests/{req_id}/cancel")
def case_request_cancel(case_id: str, req_id: str):
    workflow.cancel_request(case_id, req_id)
    return workflow.requests(case_id)


class LinkClient(BaseModel):
    username: str


@router.post("/api/cases/{case_id}/client")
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


@router.get("/api/cases/{case_id}/notes")
def case_notes(case_id: str):
    return workflow.notes(case_id)


@router.post("/api/cases/{case_id}/notes")
def case_note_add(case_id: str, req: NoteRequest, request: Request):
    _case(case_id)
    try:
        workflow.add_note(case_id, req.rule_id, req.text, req.flag, request.state.user["username"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    return workflow.notes(case_id)


@router.get("/api/cases/{case_id}/worksheet.md")
def case_worksheet(case_id: str):
    _case(case_id)
    try:
        md = workflow.worksheet(case_id)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return Response(md, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="fisa_{case_id}.md"'})


@router.post("/api/cases/{case_id}/reanalyze")
def case_reanalyze(case_id: str, request: Request):
    _case(case_id)
    return {"job_id": workflow.start_job(case_id, "cererea analistului", request.state.user["username"])}


@router.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    j = workflow.job(job_id)
    if not j:
        raise HTTPException(404, "job not found")
    return j


@router.get("/api/notifications")
def my_notifications(request: Request):
    return workflow.notifications(request.state.user["username"])


@router.post("/api/notifications/read")
def my_notifications_read(request: Request):
    workflow.mark_read(request.state.user["username"])
    return {"ok": True}


@router.get("/api/portal/cases")
def portal_cases(request: Request):
    return [workflow.client_view(cid) for cid in workflow.client_cases(request.state.user["username"])]


@router.get("/api/portal/cases/{case_id}")
def portal_case(case_id: str, request: Request):
    _own_case(case_id, request)
    return workflow.client_view(case_id)


class ChatMessage(BaseModel):
    text: str


@router.get("/api/portal/cases/{case_id}/chat")
def portal_chat_get(case_id: str, request: Request):
    from casegraph import client_assistant as ca
    _own_case(case_id, request)
    u = request.state.user
    return {"greeting": ca.greeting(case_id, u.get("name", "")), "history": ca.history(case_id)}


@router.post("/api/portal/cases/{case_id}/chat")
def portal_chat_post(case_id: str, msg: ChatMessage, request: Request):
    from casegraph import client_assistant as ca
    _own_case(case_id, request)
    if not msg.text.strip():
        raise HTTPException(400, "mesaj gol")
    u = request.state.user
    return ca.answer(case_id, u["username"], u.get("name", ""), msg.text)


@router.get("/api/portal/cases/{case_id}/messages")
def portal_messages(case_id: str, request: Request):
    from casegraph import client_assistant as ca
    _own_case(case_id, request)
    return ca.thread(case_id)


@router.post("/api/portal/cases/{case_id}/messages")
def portal_message_send(case_id: str, msg: ChatMessage, request: Request):
    from casegraph import client_assistant as ca
    _own_case(case_id, request)
    u = request.state.user
    try:
        ca.send_direct(case_id, u["username"], u.get("name", ""), msg.text, from_staff=False)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return ca.thread(case_id)


@router.post("/api/cases/{case_id}/messages")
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


@router.get("/api/cases/{case_id}/chat")
def case_chat(case_id: str):
    """Analyst view of the client's conversation with the portal assistant."""
    from casegraph import client_assistant as ca
    _case(case_id)
    return ca.history(case_id)


@router.post("/api/portal/cases/{case_id}/upload")
async def portal_upload(case_id: str, request: Request, file: UploadFile = File(...), req_id: str = Form(None)):
    _own_case(case_id, request)
    data = await file.read()
    return _receive_document(case_id, file.filename or "document.pdf", data, req_id, request.state.user["username"], "portal")


@router.get("/api/live/{case_id}")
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


@router.post("/api/live/{case_id}/restart")
def live_restart(case_id: str, request: Request):
    """Demo cases only: back to the generated documents and a fresh first analysis."""
    c = _case(case_id)
    if c["source"] != "synthetic" or not (c.get("extra_dir") and Path(c["extra_dir"]).exists()):
        raise HTTPException(403, "doar dosarele demo pot fi repornite")
    store.reset_case(case_id)
    workflow.reset(case_id)
    DOCUMENT_READ_CACHE.discard_case(case_id)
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


@router.post("/api/live/{case_id}/simulate-client")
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
