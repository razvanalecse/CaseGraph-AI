"""Helpers shared by the route modules: case lookup, extraction cache, AI client with the privacy gate, uploads."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from fastapi import HTTPException, Request

from casegraph import integrations, security, store, workflow
from casegraph.extract.pdf_parser import extract_case
from casegraph.llm import LLMClient

AUTH_ON = os.environ.get("CASEGRAPH_AUTH", "1") == "1"      # casegraph.api refreshes it on (re)load


MAX_UPLOAD = 15 * 1024 * 1024
_extraction_cache: dict[str, tuple[tuple, list]] = {}
DEMO_CLIENT_CASE = os.environ.get("CASEGRAPH_DEMO_CLIENT_CASE", "s03-01-t")


def _token(request: Request) -> str | None:
    h = request.headers.get("authorization", "")
    return h[7:] if h.lower().startswith("bearer ") else request.cookies.get("cg_token")


def _own_case(case_id: str, request: Request) -> dict:
    u = request.state.user
    if u["role"] == "client" and case_id not in workflow.client_cases(u["username"]):
        raise HTTPException(404, "dosar inexistent")        # same answer as a missing case: no enumeration
    return _case(case_id)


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
