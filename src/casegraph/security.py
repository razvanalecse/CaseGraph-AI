"""Users, roles, sessions, a tamper-evident audit trail and admin settings.

Roles (cumulative; "client" is separate and only reaches the portal):
  client      own cases in the portal: see requests, upload documents
  operator    investigate, review findings (accept / request evidence), upload, annotate
  supervisor  + override decisions, reset cases, assign work, read the audit trail
  admin       + change settings, manage users

Passwords: PBKDF2-HMAC-SHA256, 200k iterations, per-user salt. Sessions: random
tokens with an 12-hour lifetime. Audit: each entry stores the SHA-256 of the
previous entry, so editing or deleting a row breaks the chain (`verify_chain`).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta

from casegraph import store

ROLES = {"client": 0, "operator": 1, "supervisor": 2, "admin": 3}
SESSION_HOURS = 12

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, name TEXT, role TEXT, salt TEXT, pw_hash TEXT, created_at TEXT, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, username TEXT, expires_at TEXT);
CREATE TABLE IF NOT EXISTS audit (seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, username TEXT, action TEXT, case_id TEXT, detail TEXT, prev_hash TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT, updated_by TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS assignments (case_id TEXT PRIMARY KEY, assignee TEXT, due_at TEXT, priority TEXT, updated_at TEXT);
"""


def init() -> None:
    with store.connect() as con:
        con.executescript(SCHEMA)
        cols = {r[1] for r in con.execute("PRAGMA table_info(users)")}
        for col, typ in (("totp_secret", "TEXT"), ("totp_enabled", "INTEGER DEFAULT 0"), ("totp_last", "INTEGER DEFAULT 0")):
            if col not in cols:
                con.execute(f"ALTER TABLE users ADD COLUMN {col} {typ}")


# ------------------------------------------------------------------ two-factor authentication (RFC 6238 TOTP)

def _totp(secret_b32: str, counter: int) -> str:
    import base64
    import struct
    key = base64.b32decode(secret_b32 + "=" * (-len(secret_b32) % 8))
    h = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    return f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def _check_totp(username: str, secret: str, code: str, last: int) -> bool:
    """Valid in the current 30-second step or one step either side; a code is accepted only once."""
    import time as _t
    code = (code or "").replace(" ", "")
    now = int(_t.time()) // 30
    for c in (now - 1, now, now + 1):
        if c > (last or 0) and hmac.compare_digest(_totp(secret, c), code):
            with store.connect() as con:
                con.execute("UPDATE users SET totp_last=? WHERE username=?", (c, username))
            return True
    return False


def setup_2fa(username: str) -> dict:
    import base64
    init()
    secret = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
    with store.connect() as con:
        con.execute("UPDATE users SET totp_secret=?, totp_enabled=0 WHERE username=?", (secret, username))
    return {"secret": secret, "uri": f"otpauth://totp/CaseGraph:{username}?secret={secret}&issuer=CaseGraph&digits=6&period=30"}


def enable_2fa(username: str, code: str) -> bool:
    init()
    with store.connect() as con:
        r = con.execute("SELECT totp_secret, totp_last FROM users WHERE username=?", (username,)).fetchone()
    if not r or not r["totp_secret"] or not _check_totp(username, r["totp_secret"], code, r["totp_last"]):
        return False
    with store.connect() as con:
        con.execute("UPDATE users SET totp_enabled=1 WHERE username=?", (username,))
    return True


def disable_2fa(username: str, code: str) -> bool:
    init()
    with store.connect() as con:
        r = con.execute("SELECT totp_secret, totp_last, totp_enabled FROM users WHERE username=?", (username,)).fetchone()
    if not r or not r["totp_enabled"] or not _check_totp(username, r["totp_secret"], code, r["totp_last"]):
        return False
    with store.connect() as con:
        con.execute("UPDATE users SET totp_enabled=0, totp_secret=NULL WHERE username=?", (username,))
    return True


def has_2fa(username: str) -> bool:
    init()
    with store.connect() as con:
        r = con.execute("SELECT totp_enabled FROM users WHERE username=?", (username,)).fetchone()
    return bool(r and r["totp_enabled"])


# ------------------------------------------------------------------ users and sessions

def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()


def create_user(username: str, password: str, role: str, name: str = "") -> None:
    if role not in ROLES:
        raise ValueError("unknown role")
    if len(password) < 4:
        raise ValueError("password too short")
    salt = secrets.token_hex(16)
    init()
    with store.connect() as con:
        con.execute("INSERT OR REPLACE INTO users (username, name, role, salt, pw_hash, created_at, active) VALUES (?,?,?,?,?,?,1)",
                    (username, name or username, role, salt, _hash(password, salt), datetime.now().isoformat(timespec="seconds")))


def seed_demo_users() -> list[str]:
    """Local demo accounts (password from CASEGRAPH_DEMO_PASSWORD, default "demo").
    Disable with CASEGRAPH_DEMO_USERS=0 and create real users before any pilot."""
    if os.environ.get("CASEGRAPH_DEMO_USERS", "1") != "1":
        return []
    init()
    pw = os.environ.get("CASEGRAPH_DEMO_PASSWORD", "demo")
    made = []
    with store.connect() as con:
        existing = {r[0] for r in con.execute("SELECT username FROM users")}
    with store.connect() as con:                     # older installs named the demo client generically
        con.execute("UPDATE users SET name='Cristina Țăranu' WHERE username='client' AND name='Client demo'")
    for u, role, name in (("operator", "operator", "Ana Operator"), ("supervizor", "supervisor", "Mihai Supervizor"),
                          ("admin", "admin", "Administrator"), ("client", "client", "Cristina Țăranu"),
                          ("andrei", "operator", "Andrei Pop"), ("ioana", "operator", "Ioana Marin")):
        if u not in existing:
            create_user(u, pw, role, name)
            made.append(u)
    return made


def _tok(token: str) -> str:
    """Sessions are stored by SHA-256 of the token, so a copy of the database cannot be replayed as a login."""
    return hashlib.sha256(token.encode()).hexdigest()


MAX_FAILED, LOCK_MINUTES = 5, 15


def locked_out(username: str) -> bool:
    """Too many wrong passwords for this user in the last LOCK_MINUTES (counted from the audit trail)."""
    since = (datetime.now() - timedelta(minutes=LOCK_MINUTES)).isoformat(timespec="microseconds")
    init()
    with store.connect() as con:
        last_ok = con.execute("SELECT MAX(at) FROM audit WHERE username=? AND action='login'", (username,)).fetchone()[0] or ""
        n = con.execute("SELECT COUNT(*) FROM audit WHERE username=? AND action='login_failed' AND at>? AND at>?",
                        (username, since, last_ok)).fetchone()[0]
    return n >= MAX_FAILED


def login(username: str, password: str, code: str | None = None) -> dict | None:
    init()
    with store.connect() as con:
        row = con.execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
        if not row or not hmac.compare_digest(_hash(password, row["salt"]), row["pw_hash"]):
            return None
    if row["totp_enabled"]:
        if not code:
            return {"need_2fa": True}
        if not _check_totp(username, row["totp_secret"], code, row["totp_last"]):
            return None
    with store.connect() as con:
        token = secrets.token_urlsafe(32)
        con.execute("INSERT INTO sessions VALUES (?,?,?)",
                    (_tok(token), username, (datetime.now() + timedelta(hours=SESSION_HOURS)).isoformat(timespec="seconds")))
    return {"token": token, "username": username, "name": row["name"], "role": row["role"]}


def user_for_token(token: str | None) -> dict | None:
    if not token:
        return None
    with store.connect() as con:
        con.executescript(SCHEMA)
        row = con.execute("""SELECT u.username, u.name, u.role, s.expires_at FROM sessions s JOIN users u ON u.username=s.username
                             WHERE s.token=? AND u.active=1""", (_tok(token),)).fetchone()
    if not row or row["expires_at"] < datetime.now().isoformat(timespec="seconds"):
        return None
    return {"username": row["username"], "name": row["name"], "role": row["role"]}


def logout(token: str) -> None:
    with store.connect() as con:
        con.execute("DELETE FROM sessions WHERE token=?", (_tok(token),))


def list_users() -> list[dict]:
    with store.connect() as con:
        con.executescript(SCHEMA)
        return [dict(r) for r in con.execute("SELECT username, name, role, active, created_at FROM users ORDER BY role DESC, username")]


def allowed(user: dict | None, role: str) -> bool:
    return bool(user) and ROLES[user["role"]] >= ROLES[role]


# ------------------------------------------------------------------ audit trail (hash chain)

def _entry_hash(prev: str, at: str, username: str, action: str, case_id: str, detail: str) -> str:
    return hashlib.sha256("|".join([prev, at, username, action, case_id or "", detail]).encode()).hexdigest()


def audit(username: str, action: str, case_id: str | None = None, detail: dict | None = None) -> None:
    init()
    at = datetime.now().isoformat(timespec="microseconds")
    d = json.dumps(detail or {}, ensure_ascii=False, sort_keys=True)
    with store.connect() as con:
        con.executescript(SCHEMA)
        last = con.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        prev = last["hash"] if last else "genesis"
        con.execute("INSERT INTO audit (at, username, action, case_id, detail, prev_hash, hash) VALUES (?,?,?,?,?,?,?)",
                    (at, username, action, case_id, d, prev, _entry_hash(prev, at, username, action, case_id, d)))


def audit_log(limit: int = 300, case_id: str | None = None) -> list[dict]:
    init()
    with store.connect() as con:
        q = "SELECT * FROM audit" + (" WHERE case_id=?" if case_id else "") + " ORDER BY seq DESC LIMIT ?"
        rows = con.execute(q, ((case_id, limit) if case_id else (limit,))).fetchall()
    return [dict(r) | {"detail": json.loads(r["detail"] or "{}")} for r in rows]


def verify_chain() -> dict:
    init()
    with store.connect() as con:
        rows = con.execute("SELECT * FROM audit ORDER BY seq").fetchall()
    prev = "genesis"
    for r in rows:
        expected = _entry_hash(prev, r["at"], r["username"], r["action"], r["case_id"], r["detail"])
        if r["prev_hash"] != prev or r["hash"] != expected:
            return {"ok": False, "entries": len(rows), "broken_at": r["seq"]}
        prev = r["hash"]
    return {"ok": True, "entries": len(rows), "head": prev[:16]}


# ------------------------------------------------------------------ settings (override config/default.yaml)

EDITABLE = {
    "tolerances.declared_vs_payslip_ron": (float, 0, 100, "Toleranță salariu declarat vs fluturaș (lei)"),
    "tolerances.gross_to_net_ron": (float, 0, 100, "Toleranță calcul brut → net (lei)"),
    "tolerances.received_rel": (float, 0, 0.2, "Toleranță relativă salariu încasat"),
    "tolerances.certificate_max_age_days": (int, 1, 365, "Vechime maximă adeverință (zile)"),
    "pay_window.end_day": (int, 1, 28, "Ultima zi de plată a salariului în luna următoare"),
    "pay_window.extended_days": (int, 0, 60, "Zile căutate după fereastră (plată decalată)"),
    "sla.human_review_hours": (int, 1, 720, "SLA revizuire umană (ore)"),
    "sla.request_evidence_hours": (int, 1, 720, "SLA așteptare documente (ore)"),
    "llm.budget_usd": (float, 0, 1000, "Plafon total cost LLM (USD)"),
    "retention.days": (int, 0, 3650, "Retenție dosare încărcate (zile; 0 = fără ștergere automată)"),
    "automations.enabled": (int, 0, 1, "Automatizări zilnice pornite (1) sau oprite (0)"),
    "automations.daily_hour": (int, 0, 23, "Ora la care rulează automatizările zilnice"),
}
DEFAULTS = {"sla.human_review_hours": 24, "sla.request_evidence_hours": 72, "retention.days": 0,
            "automations.enabled": 0, "automations.daily_hour": 7}


def get_settings() -> dict:
    from casegraph.config import load_config
    cfg = load_config()
    out = {}
    for key, (typ, lo, hi, label) in EDITABLE.items():
        a, b = key.split(".")
        val = cfg.get(a, {}).get(b, DEFAULTS.get(key))
        if key == "llm.budget_usd":
            from casegraph.llm import spent_usd
            val = float(os.environ.get("CASEGRAPH_BUDGET_USD", "1.50"))
            label = f"{label} · cheltuit până acum ${spent_usd():.2f}"
        out[key] = {"value": val, "label": label, "min": lo, "max": hi, "type": typ.__name__}
    init()
    with store.connect() as con:
        for r in con.execute("SELECT key, value, updated_by, updated_at FROM settings"):
            if r["key"] in out:
                out[r["key"]].update(value=json.loads(r["value"]), updated_by=r["updated_by"], updated_at=r["updated_at"])
    return out


def set_setting(key: str, value, username: str) -> None:
    if key not in EDITABLE:
        raise ValueError("setting not editable")
    typ, lo, hi, _ = EDITABLE[key]
    v = typ(value)
    if not lo <= v <= hi:
        raise ValueError(f"value must be between {lo} and {hi}")
    with store.connect() as con:
        con.executescript(SCHEMA)
        con.execute("INSERT OR REPLACE INTO settings VALUES (?,?,?,?)",
                    (key, json.dumps(v), username, datetime.now().isoformat(timespec="seconds")))
    apply_settings()


def apply_settings() -> None:
    """Push stored overrides into the live configuration used by rules and the LLM guard."""
    from casegraph.config import load_config
    cfg = load_config()
    init()
    with store.connect() as con:
        for r in con.execute("SELECT key, value FROM settings"):
            a, b = r["key"].split(".")
            v = json.loads(r["value"])
            if r["key"] == "llm.budget_usd":
                os.environ["CASEGRAPH_BUDGET_USD"] = str(v)
            else:
                cfg.setdefault(a, {})[b] = v


# ------------------------------------------------------------------ work queue and SLA

def assign_on_result(case_id: str, routing: str) -> None:
    """Open cases get a due date from the SLA of their routing; cleared cases leave the queue."""
    s = get_settings()
    hours = {"human_review": s["sla.human_review_hours"]["value"],
             "request_evidence": s["sla.request_evidence_hours"]["value"]}.get(routing)
    with store.connect() as con:
        con.executescript(SCHEMA)
        cur = con.execute("SELECT assignee, due_at FROM assignments WHERE case_id=?", (case_id,)).fetchone()
        if hours is None:
            con.execute("DELETE FROM assignments WHERE case_id=?", (case_id,))
            return
        due = cur["due_at"] if cur else (datetime.now() + timedelta(hours=hours)).isoformat(timespec="minutes")
        prio = "ridicată" if routing == "human_review" else "normală"
        con.execute("INSERT OR REPLACE INTO assignments VALUES (?,?,?,?,?)",
                    (case_id, cur["assignee"] if cur else None, due, prio, datetime.now().isoformat(timespec="seconds")))


def assign(case_id: str, assignee: str | None) -> None:
    with store.connect() as con:
        con.executescript(SCHEMA)
        con.execute("UPDATE assignments SET assignee=?, updated_at=? WHERE case_id=?",
                    (assignee, datetime.now().isoformat(timespec="seconds"), case_id))


def queue() -> list[dict]:
    init()
    now = datetime.now().isoformat(timespec="minutes")
    with store.connect() as con:
        rows = con.execute("""SELECT a.*, c.description, r.routing FROM assignments a JOIN cases c ON c.case_id=a.case_id
            LEFT JOIN results r ON r.run_id=(SELECT run_id FROM results WHERE case_id=a.case_id ORDER BY created_at DESC LIMIT 1)
            ORDER BY a.due_at""").fetchall()
    return [dict(r) | {"overdue": r["due_at"] < now} for r in rows]


def backfill_queue() -> int:
    """Put cases investigated before the queue existed into it (latest result per case)."""
    init()
    with store.connect() as con:
        rows = con.execute("""SELECT r.case_id, r.routing FROM results r
            WHERE r.created_at=(SELECT MAX(created_at) FROM results WHERE case_id=r.case_id)
            AND r.case_id NOT IN (SELECT case_id FROM assignments)""").fetchall()
    for r in rows:
        assign_on_result(r["case_id"], r["routing"])
    return len(rows)
