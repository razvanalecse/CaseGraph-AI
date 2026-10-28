"""Login, two-factor, logout, settings, users and the audit trail."""
from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from casegraph import security
from casegraph.routes import common
from casegraph.routes.common import _token

router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str
    code: str | None = None


@router.post("/api/auth/login")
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


@router.get("/api/auth/me")
def auth_me(request: Request):
    if not common.AUTH_ON:
        return {"username": "local", "name": "Utilizator local", "role": "admin", "auth": False}
    u = security.user_for_token(_token(request))
    if not u:
        raise HTTPException(401, "neautentificat")
    return u | {"auth": True, "totp": security.has_2fa(u["username"])}


class CodeRequest(BaseModel):
    code: str


@router.post("/api/auth/2fa/setup")
def twofa_setup(request: Request):
    return security.setup_2fa(request.state.user["username"])


@router.post("/api/auth/2fa/enable")
def twofa_enable(req: CodeRequest, request: Request):
    if not security.enable_2fa(request.state.user["username"], req.code):
        raise HTTPException(400, "cod invalid; verifică ora telefonului și încearcă din nou")
    return {"totp": True}


@router.post("/api/auth/2fa/disable")
def twofa_disable(req: CodeRequest, request: Request):
    if not security.disable_2fa(request.state.user["username"], req.code):
        raise HTTPException(400, "cod invalid")
    return {"totp": False}


@router.post("/api/auth/logout")
def auth_logout(request: Request):
    t = _token(request)
    if t:
        security.logout(t)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("cg_token")
    resp.delete_cookie("cg_csrf")
    return resp


@router.get("/api/health")
def health(request: Request):
    return {"ok": True, "version": request.app.version}


@router.get("/api/audit")
def audit_trail(case_id: str | None = None, limit: int = 300):
    return {"chain": security.verify_chain(), "entries": security.audit_log(limit, case_id)}


@router.get("/api/settings")
def settings_get():
    return security.get_settings()


class SettingRequest(BaseModel):
    key: str
    value: float


@router.put("/api/settings")
def settings_put(req: SettingRequest, request: Request):
    try:
        security.set_setting(req.key, req.value, request.state.user["username"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    return security.get_settings()


@router.get("/api/users")
def users_get():
    return security.list_users()


class UserRequest(BaseModel):
    username: str
    password: str
    role: str
    name: str = ""


@router.post("/api/users")
def users_post(req: UserRequest):
    try:
        security.create_user(req.username, req.password, req.role, req.name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return security.list_users()
