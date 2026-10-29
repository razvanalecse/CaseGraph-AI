"""FastAPI backend: the app, authentication and audit middleware, startup, and the route modules.

    .venv/bin/uvicorn casegraph.api:app --reload --port 8000

The routes live in casegraph/routes/, one module per domain (see ARCHITECTURE.md).
"""
from __future__ import annotations

import json
import os
import re

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from casegraph import integrations, security, store, workflow
from casegraph.config import ROOT
from casegraph.llm import load_env
from casegraph.routes import (auth, back_office, batch, case_workflow, cases, common, datalab, integrations as integrations_routes,
                              operations, resilience, checklist)
# re-exported: automations files e-mail attachments through the same path as a portal upload, and tests patch these
from casegraph.routes.common import DEMO_CLIENT_CASE, _client, _receive_document, _require_anonymization, _token

__all__ = ["app", "_client", "_receive_document", "_require_anonymization"]

load_env()
app = FastAPI(title="CaseGraph AI", version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])
AUTH_ON = os.environ.get("CASEGRAPH_AUTH", "1") == "1"
common.AUTH_ON = AUTH_ON                         # read again when this module is reloaded
PUBLIC = {("POST", "/api/auth/login"), ("GET", "/api/auth/me"), ("GET", "/api/health"), ("GET", "/api/public/proof")}
# minimum role per (method, path pattern); everything else under /api needs any logged-in user
ROLE_RULES = [
    ("DELETE", "/api/learning/", "supervisor"), ("POST", "/api/demo/reset", "admin"), ("POST", "/reset", "supervisor"), ("POST", "/api/queue/assign", "supervisor"), ("POST", "/api/queue/auto-assign", "supervisor"), ("GET", "/api/audit", "supervisor"), ("GET", "/api/compliance", "supervisor"), ("POST", "/api/automations/recheck", "supervisor"),
    ("POST", "/api/automations/report/send", "supervisor"), ("GET", "/api/monitoring", "supervisor"),
    ("PUT", "/api/settings", "admin"), ("GET", "/api/integrations", "admin"), ("POST", "/api/integrations", "admin"),
    ("POST", "/erase", "admin"), ("GET", "/api/privacy", "admin"), ("POST", "/api/privacy", "admin"), ("GET", "/api/users", "admin"), ("POST", "/api/users", "admin"),
]


CLIENT_PATHS = ("/api/portal", "/api/auth", "/api/notifications")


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
    if os.environ.get("CASEGRAPH_DEMO_USERS", "1") == "1" and os.environ.get("CASEGRAPH_DEMO_FIRST_RUN", "1") == "1":
        from casegraph import demo
        if demo.needs_first_run():                      # fresh install: prepare the demo once, in the background
            import threading
            threading.Thread(target=demo.reset, name="demo-first-run", daemon=True).start()


def _on_save(case_id, run_id, result_json, routing, previous):
    r = json.loads(result_json)
    integrations.case_analyzed(case_id, routing, run_id, sum(f["status"] in workflow.OPEN for f in r["findings"]),
                               previous, r.get("report", {}).get("forensics", {}).get("level"))


for _r in (auth, operations, integrations_routes, back_office, batch, case_workflow, checklist, cases, datalab, resilience):
    app.include_router(_r.router)                  # registration order kept from the single-file version


DIST = ROOT / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        return FileResponse(DIST / "index.html")
