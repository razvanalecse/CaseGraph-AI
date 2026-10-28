"""Document checklist per product, stage and participant; the consolidated request to the client."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from casegraph import requirements, store, workflow
from casegraph.routes.common import _case

router = APIRouter()


def _evaluate(case_id: str) -> dict:
    c = _case(case_id)
    r = store.latest_result(case_id)
    if not r:
        raise HTTPException(400, "investighează întâi dosarul")
    ev = requirements.evaluate(case_id, r, date.fromisoformat(c["case_date"]))
    return ev | {"request_text": requirements.consolidated_request(ev)}


@router.get("/api/cases/{case_id}/checklist")
def checklist(case_id: str):
    return _evaluate(case_id)


class Participant(BaseModel):
    cnp: str
    name: str = ""
    role: str
    income: str


class ProfileRequest(BaseModel):
    product: str
    stage: str
    participants: list[Participant]


@router.put("/api/cases/{case_id}/checklist/profile")
def checklist_profile(case_id: str, req: ProfileRequest, request: Request):
    _case(case_id)
    try:
        requirements.save_profile(case_id, req.model_dump(), request.state.user["username"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    return _evaluate(case_id)


class ConfirmRequest(BaseModel):
    req_id: str
    participant: str
    note: str = ""
    undo: bool = False


@router.post("/api/cases/{case_id}/checklist/confirm")
def checklist_confirm(case_id: str, req: ConfirmRequest, request: Request):
    _case(case_id)
    if req.req_id not in {r["id"] for r in requirements.rules()["requirements"]}:
        raise HTTPException(404, "cerință necunoscută")
    requirements.confirm(case_id, req.req_id, req.participant, request.state.user["username"], req.note, req.undo)
    return _evaluate(case_id)


@router.post("/api/cases/{case_id}/checklist/request")
def checklist_request(case_id: str, request: Request):
    ev = _evaluate(case_id)
    if not ev["request_text"]:
        raise HTTPException(400, "nu lipsește nimic de cerut")
    req = workflow.create_request(case_id, "checklist", ev["request_text"], [], request.state.user["username"])
    return {"request": req, "checklist": ev}
