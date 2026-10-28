"""Integration with the bank's systems: API keys for machine clients and signed webhooks.

API keys: `cg_` + 40 random characters, shown once, stored as SHA-256. A key acts with the role it
was created with and is audited as "api:<name>".

Webhooks: on each event, a JSON POST to every active endpoint subscribed to it, with
  X-CaseGraph-Event, X-CaseGraph-Delivery, X-CaseGraph-Timestamp and
  X-CaseGraph-Signature: sha256=HMAC(secret, timestamp + "." + body).
Failed deliveries are retried twice (1 s, 4 s). Every attempt is logged.

The built-in inbox (/api/hooks/inbox/<hook_id>) verifies the signature like a receiving system would,
so the whole path can be demonstrated without an external server.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
import urllib.request
import uuid
from datetime import datetime

from casegraph import security, store

EVENTS = {"case.analyzed": "Dosar analizat", "case.routing_changed": "Verdict schimbat",
          "document.received": "Document primit", "request.created": "Cerere către client",
          "report.daily": "Raportul zilei", "ping": "Test"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS api_keys (key_id TEXT PRIMARY KEY, name TEXT, prefix TEXT, key_hash TEXT, role TEXT,
  created_by TEXT, created_at TEXT, last_used TEXT, revoked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS webhooks (hook_id TEXT PRIMARY KEY, url TEXT, secret TEXT, events TEXT, active INTEGER DEFAULT 1,
  created_by TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS deliveries (id INTEGER PRIMARY KEY AUTOINCREMENT, delivery_id TEXT, hook_id TEXT, event TEXT,
  attempt INTEGER, status INTEGER, ok INTEGER, error TEXT, duration_ms REAL, at TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS inbox (id INTEGER PRIMARY KEY AUTOINCREMENT, hook_id TEXT, event TEXT, delivery_id TEXT,
  signature_ok INTEGER, body TEXT, received_at TEXT);
"""


def init() -> None:
    with store.connect() as con:
        con.executescript(SCHEMA)


def _now() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


# ------------------------------------------------------------------ API keys

def create_key(name: str, role: str, by: str) -> dict:
    init()
    if role not in ("operator", "supervisor"):
        raise ValueError("cheile de API pot avea rol operator sau supervizor")
    if not name.strip():
        raise ValueError("numele cheii e obligatoriu")
    raw = "cg_" + secrets.token_urlsafe(30)
    key_id = uuid.uuid4().hex[:10]
    with store.connect() as con:
        con.execute("INSERT INTO api_keys VALUES (?,?,?,?,?,?,?,NULL,0)",
                    (key_id, name.strip()[:60], raw[:7], hashlib.sha256(raw.encode()).hexdigest(), role, by, _now()))
    return {"key_id": key_id, "name": name, "role": role, "key": raw}     # the only time the key is shown


def user_for_key(raw: str | None) -> dict | None:
    if not raw or not raw.startswith("cg_"):
        return None
    init()
    with store.connect() as con:
        r = con.execute("SELECT * FROM api_keys WHERE key_hash=? AND revoked=0", (hashlib.sha256(raw.encode()).hexdigest(),)).fetchone()
        if not r:
            return None
        con.execute("UPDATE api_keys SET last_used=? WHERE key_id=?", (_now(), r["key_id"]))
    return {"username": f"api:{r['name']}", "name": r["name"], "role": r["role"]}


def list_keys() -> list[dict]:
    init()
    with store.connect() as con:
        return [dict(r) for r in con.execute("SELECT key_id, name, prefix, role, created_by, created_at, last_used, revoked FROM api_keys ORDER BY created_at DESC")]


def revoke_key(key_id: str) -> None:
    with store.connect() as con:
        con.execute("UPDATE api_keys SET revoked=1 WHERE key_id=?", (key_id,))


# ------------------------------------------------------------------ webhooks

def create_hook(url: str, events: list[str], by: str, base_url: str | None = None) -> dict:
    init()
    hook_id = uuid.uuid4().hex[:10]
    if url == "inbox":                               # built-in receiver for demonstrations
        url = f"{(base_url or 'http://localhost:8000').rstrip('/')}/api/hooks/inbox/{hook_id}"
    if not url.startswith(("http://", "https://")):
        raise ValueError("adresa trebuie să înceapă cu http:// sau https://")
    bad = [e for e in events if e not in EVENTS]
    if bad or not events:
        raise ValueError("evenimente necunoscute: " + ", ".join(bad) if bad else "alege cel puțin un eveniment")
    secret = "whsec_" + secrets.token_urlsafe(24)
    with store.connect() as con:
        con.execute("INSERT INTO webhooks VALUES (?,?,?,?,1,?,?)", (hook_id, url, secret, json.dumps(events), by, _now()))
    return {"hook_id": hook_id, "url": url, "events": events, "secret": secret}


def list_hooks() -> list[dict]:
    init()
    with store.connect() as con:
        hooks = [dict(r) | {"events": json.loads(r["events"])} for r in con.execute("SELECT * FROM webhooks ORDER BY created_at DESC")]
        for h in hooks:
            h["secret"] = h["secret"][:10] + "…"
            s = con.execute("SELECT COUNT(*) n, SUM(ok) ok FROM deliveries WHERE hook_id=? AND attempt=(SELECT MAX(attempt) FROM deliveries d2 "
                            "WHERE d2.delivery_id=deliveries.delivery_id)", (h["hook_id"],)).fetchone()
            h["delivered"], h["succeeded"] = s["n"] or 0, s["ok"] or 0
    return hooks


def set_active(hook_id: str, active: bool) -> None:
    with store.connect() as con:
        con.execute("UPDATE webhooks SET active=? WHERE hook_id=?", (int(active), hook_id))


def deliveries(limit: int = 50) -> list[dict]:
    init()
    with store.connect() as con:
        return [dict(r) for r in con.execute("SELECT id, delivery_id, hook_id, event, attempt, status, ok, error, duration_ms, at "
                                             "FROM deliveries ORDER BY id DESC LIMIT ?", (limit,))]


def sign(secret: str, ts: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()


def emit(event: str, data: dict, only_hook: str | None = None) -> int:
    """Queue an event for every active, subscribed endpoint. Returns how many endpoints were targeted."""
    init()
    with store.connect() as con:
        hooks = [dict(r) for r in con.execute("SELECT * FROM webhooks WHERE active=1")]
    targets = [h for h in hooks if (only_hook and h["hook_id"] == only_hook) or (not only_hook and event in json.loads(h["events"]))]
    for h in targets:
        threading.Thread(target=_deliver, args=(h, event, data), daemon=True).start()
    return len(targets)


def _deliver(h: dict, event: str, data: dict) -> None:
    delivery_id = uuid.uuid4().hex[:12]
    body = json.dumps({"event": event, "delivery_id": delivery_id, "created_at": _now(), "data": data},
                      ensure_ascii=False, default=str).encode()
    for attempt, wait in enumerate((0, 1, 4), start=1):
        time.sleep(wait)
        ts = str(int(time.time()))
        req = urllib.request.Request(h["url"], data=body, method="POST", headers={
            "Content-Type": "application/json", "User-Agent": "CaseGraph-Webhooks/1",
            "X-CaseGraph-Event": event, "X-CaseGraph-Delivery": delivery_id, "X-CaseGraph-Timestamp": ts,
            "X-CaseGraph-Signature": sign(h["secret"], ts, body)})
        t0, status, err = time.perf_counter(), None, None
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                status = r.status
        except urllib.error.HTTPError as e:
            status, err = e.code, f"HTTP {e.code}"
        except Exception as e:
            err = str(e)[:200]
        ok = status is not None and 200 <= status < 300
        with store.connect() as con:
            con.execute("INSERT INTO deliveries (delivery_id, hook_id, event, attempt, status, ok, error, duration_ms, at, payload) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?)", (delivery_id, h["hook_id"], event, attempt, status, int(ok), err,
                                                         round((time.perf_counter() - t0) * 1000, 1), _now(), body.decode()[:4000]))
        if ok:
            return
    security.audit("system", "webhook_failed", data.get("case_id"), {"hook": h["hook_id"], "event": event, "delivery": delivery_id})


# ------------------------------------------------------------------ built-in inbox (receiving side)

def receive(hook_id: str, headers: dict, body: bytes) -> bool:
    init()
    with store.connect() as con:
        h = con.execute("SELECT secret FROM webhooks WHERE hook_id=?", (hook_id,)).fetchone()
    if not h:
        return False
    ts = headers.get("x-casegraph-timestamp", "")
    fresh = ts.isdigit() and abs(time.time() - int(ts)) < 300          # replay protection: 5 minutes
    ok = fresh and hmac.compare_digest(sign(h["secret"], ts, body), headers.get("x-casegraph-signature", ""))
    with store.connect() as con:
        con.execute("INSERT INTO inbox (hook_id, event, delivery_id, signature_ok, body, received_at) VALUES (?,?,?,?,?,?)",
                    (hook_id, headers.get("x-casegraph-event"), headers.get("x-casegraph-delivery"), int(ok), body.decode()[:4000], _now()))
    return ok


def inbox(limit: int = 30) -> list[dict]:
    init()
    with store.connect() as con:
        return [dict(r) | {"body": json.loads(r["body"] or "{}")} for r in
                con.execute("SELECT * FROM inbox ORDER BY id DESC LIMIT ?", (limit,))]


# ------------------------------------------------------------------ events from the case workflow

def case_analyzed(case_id: str, routing: str, run_id: str | None, open_questions: int, previous_routing: str | None,
                  forensic_level: str | None = None) -> None:
    data = {"case_id": case_id, "routing": routing, "run_id": run_id, "open_questions": open_questions,
            "forensics": forensic_level}
    emit("case.analyzed", data)
    if previous_routing and previous_routing != routing:
        emit("case.routing_changed", data | {"previous_routing": previous_routing})
