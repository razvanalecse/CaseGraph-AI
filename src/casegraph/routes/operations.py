"""Work queue, staff and the case network (shared IBANs, CUIs, reused documents)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from casegraph import security

router = APIRouter()


@router.get("/api/network")
def case_network():
    from casegraph import case_network as cn
    return cn.network()


class NetworkReview(BaseModel):
    status: str
    note: str = ""


@router.post("/api/network/{group_id}/review")
def case_network_review(group_id: str, req: NetworkReview, request: Request):
    from casegraph import case_network as cn
    try:
        return cn.review(group_id, req.status, req.note, request.state.user["username"])
    except KeyError:
        raise HTTPException(404, "legătură inexistentă")
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/api/queue")
def work_queue():
    return security.queue()


class AssignRequest(BaseModel):
    case_id: str
    assignee: str | None = None


class ClaimRequest(BaseModel):
    case_id: str | None = None


@router.post("/api/queue/claim")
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


@router.post("/api/queue/release")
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


@router.get("/api/staff")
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


@router.post("/api/queue/auto-assign")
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


@router.post("/api/queue/assign")
def queue_assign(req: AssignRequest):
    security.assign(req.case_id, req.assignee)
    return security.queue()
