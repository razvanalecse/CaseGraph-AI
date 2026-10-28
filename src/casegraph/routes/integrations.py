"""API keys, signed webhooks and the built-in webhook receiver."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from casegraph import integrations

router = APIRouter()


class KeyRequest(BaseModel):
    name: str
    role: str = "operator"


class HookRequest(BaseModel):
    url: str
    events: list[str]


@router.get("/api/integrations/overview")
def integrations_overview():
    return {"keys": integrations.list_keys(), "webhooks": integrations.list_hooks(), "events": integrations.EVENTS,
            "deliveries": integrations.deliveries(40), "inbox": integrations.inbox(20)}


@router.post("/api/integrations/keys")
def integrations_key_create(req: KeyRequest, request: Request):
    try:
        return integrations.create_key(req.name, req.role, request.state.user["username"])
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/api/integrations/keys/{key_id}/revoke")
def integrations_key_revoke(key_id: str):
    integrations.revoke_key(key_id)
    return {"ok": True}


@router.post("/api/integrations/webhooks")
def integrations_hook_create(req: HookRequest, request: Request):
    try:
        return integrations.create_hook(req.url, req.events, request.state.user["username"], str(request.base_url))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/api/integrations/webhooks/{hook_id}/test")
def integrations_hook_test(hook_id: str):
    n = integrations.emit("ping", {"message": "Test CaseGraph", "case_id": None}, only_hook=hook_id)
    return {"sent": n}


@router.post("/api/integrations/webhooks/{hook_id}/active")
def integrations_hook_active(hook_id: str, active: bool = True):
    integrations.set_active(hook_id, active)
    return {"ok": True}


@router.post("/api/hooks/inbox/{hook_id}")
async def hooks_inbox(hook_id: str, request: Request):
    """Built-in receiving endpoint: verifies the signature exactly like the bank's system would."""
    ok = integrations.receive(hook_id, {k.lower(): v for k, v in request.headers.items()}, await request.body())
    if not ok:
        raise HTTPException(401, "semnătură invalidă")
    return {"received": True}
