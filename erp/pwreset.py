"""v12: login page support for Karvaan.

- Forgot password: the user asks on the login page, the owner (or manager, for staff below a manager)
  gives a 6-digit reset code, the user sets a new password with that code.
- Any new password (reset code, change my password, owner reset) logs the user out on every device.
- Log out of all devices: for yourself, or the owner for any user.
"""
import hashlib
import os
import re
import secrets
import sqlite3

from .db import ErpError, audit, local_ts
from . import auth

_G = None
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # the erp folder (has static/)
CODE_MINUTES = 30            # a reset code works for this long
MAX_TRIES = 5                # wrong codes before the code stops working
RANK = {"owner": 4, "admin": 4, "manager": 3}
DONE_MSG = "Password changed. You are now logged out on all devices. Log in with your new password."


def _db():
    return _G["DB"]


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS pw_reset(id INTEGER PRIMARY KEY, username TEXT, status TEXT DEFAULT 'requested', note TEXT DEFAULT '',
  requested_at TEXT DEFAULT CURRENT_TIMESTAMP, code_hash TEXT DEFAULT '', issued_by TEXT DEFAULT '', issued_at TEXT, expires TEXT,
  tries INT DEFAULT 0, used_at TEXT, ip TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_pwr_user ON pw_reset(username, status);
""")
    db.commit()


# ---------------------------------------------------------------- helpers
def _name(v):
    return (v or "").strip().lower()[:60]


def _now(db):
    return db.execute("SELECT datetime('now')").fetchone()[0]


def _hdr(ctx, k):
    h = ctx.get("headers")
    try:
        return (h.get(k) or "") if h is not None else ""
    except Exception:
        return ""


def _ip(ctx):
    return (_hdr(ctx, "X-Real-IP") or _hdr(ctx, "X-Forwarded-For").split(",")[0]).strip()[:60]


def _recent(db, actions, username, minutes):
    marks = ",".join("?" * len(actions))
    return db.execute(f"SELECT COUNT(*) FROM audit WHERE action IN ({marks}) AND username=? AND ts >= datetime('now', ?)",
                      (*actions, username, f"-{int(minutes)} minutes")).fetchone()[0]


def _skey(tok):                       # same key the "who is using the ERP" list uses
    return hashlib.sha256(str(tok).encode()).hexdigest()[:20] if tok else ""


def logout_everywhere(db, username, keep=None):
    """Delete every login of this user (all computers, laptops and phones). keep = one token to keep."""
    name = _name(username)
    u = db.execute("SELECT id FROM user WHERE username=?", (name,)).fetchone()
    if not u:
        return 0
    if keep:
        n = db.execute("SELECT COUNT(*) FROM session WHERE user_id=? AND token<>?", (u["id"], keep)).fetchone()[0]
        db.execute("DELETE FROM session WHERE user_id=? AND token<>?", (u["id"], keep))
    else:
        n = db.execute("SELECT COUNT(*) FROM session WHERE user_id=?", (u["id"],)).fetchone()[0]
        db.execute("DELETE FROM session WHERE user_id=?", (u["id"],))
    try:
        if keep:
            db.execute("DELETE FROM user_activity WHERE username=? AND skey<>?", (name, _skey(keep)))
        else:
            db.execute("DELETE FROM user_activity WHERE username=?", (name,))
    except sqlite3.Error:
        pass
    return n


def _devices(db, username):
    return db.execute("SELECT COUNT(*) FROM session s JOIN user u ON u.id=s.user_id WHERE u.username=?", (_name(username),)).fetchone()[0]


def _set_password(db, actor, username, password):
    """auth.set_password (v12 logs out every device); also safe if auth.py is an older copy."""
    auth.set_password(db, actor, username, password)
    logout_everywhere(db, username)
    db.commit()


def _can_manage(actor, target_role):
    if auth.can(actor, "users"):                      # owner / admin: any user
        return True
    return auth.can(actor, "approve") and RANK.get(target_role or "", 1) < 3   # manager: staff below a manager


def _check_new(b, pw):
    if len(pw) < 6:
        raise ErpError("New password must be at least 6 characters")
    if b.get("confirm") is not None and b.get("confirm") != pw:
        raise ErpError("The two new passwords do not match")


# ---------------------------------------------------------------- login page (no login needed)
def api_forgot(ctx):
    db, b = _db(), ctx["body"]
    name = _name(b.get("username"))
    if not name:
        raise ErpError("Enter your username")
    if db.execute("SELECT COUNT(*) FROM audit WHERE action LIKE 'password.forgot%' AND ts >= datetime('now','-10 minutes')").fetchone()[0] >= 30:
        raise ErpError("Too many requests right now. Try again in 10 minutes.")
    if _recent(db, ("password.forgot", "password.forgot.unknown"), name, 60) >= 3:
        raise ErpError("A request for this user was already sent. Wait one hour, or ask the owner for a reset code.")
    u = db.execute("SELECT id, active FROM user WHERE username=?", (name,)).fetchone()
    if u and u["active"]:
        db.execute("UPDATE pw_reset SET status='replaced' WHERE username=? AND status='requested'", (name,))
        db.execute("INSERT INTO pw_reset(username, status, note, ip) VALUES(?, 'requested', ?, ?)",
                   (name, str(b.get("note") or "")[:120], _ip(ctx)))
        audit(db, name, "password.forgot", "reset code asked on the login page")
    else:
        audit(db, name, "password.forgot.unknown", "")
    db.commit()
    return {"ok": True, "minutes": CODE_MINUTES,
            "message": "Request sent. If this username is in the ERP, the owner can now see it. Ask the owner for your 6-digit reset code."}


def api_reset(ctx):
    db, b = _db(), ctx["body"]
    name = _name(b.get("username"))
    code = re.sub(r"\D", "", str(b.get("code") or ""))
    pw = b.get("password") or ""
    if not name:
        raise ErpError("Enter your username")
    if len(code) != 6:
        raise ErpError("Enter the 6-digit reset code")
    _check_new(b, pw)
    if _recent(db, ("password.reset.fail",), name, 15) >= 10:
        raise ErpError("Too many wrong tries. Wait 15 minutes and try again.")
    r = db.execute("SELECT * FROM pw_reset WHERE username=? AND status='issued' ORDER BY id DESC LIMIT 1", (name,)).fetchone()
    if not r or not r["expires"] or r["expires"] < _now(db) or (r["tries"] or 0) >= MAX_TRIES:
        if r:
            db.execute("UPDATE pw_reset SET status='expired' WHERE id=?", (r["id"],))
        audit(db, name, "password.reset.fail", "no valid code")
        db.commit()
        raise ErpError("This reset code is not valid or has expired. Ask the owner for a new code.")
    if not auth._check(code, r["code_hash"]):
        tries = (r["tries"] or 0) + 1
        db.execute("UPDATE pw_reset SET tries=?, status=? WHERE id=?", (tries, "expired" if tries >= MAX_TRIES else "issued", r["id"]))
        audit(db, name, "password.reset.fail", "wrong code")
        db.commit()
        left = MAX_TRIES - tries
        raise ErpError(f"Wrong reset code. {left} tries left." if left > 0 else "Wrong reset code. This code no longer works, ask the owner for a new one.")
    u = db.execute("SELECT active FROM user WHERE username=?", (name,)).fetchone()
    if not u or not u["active"]:
        raise ErpError("This user is disabled. Ask the owner.")
    n = _devices(db, name)
    _set_password(db, name, name, pw)
    db.execute("UPDATE pw_reset SET status='used', used_at=datetime('now') WHERE id=?", (r["id"],))
    audit(db, name, "password.reset", f"new password with reset code; logged out on {n} device(s)")
    db.commit()
    ctx["cookie"] = ""
    return {"ok": True, "devices": n, "username": name, "message": DONE_MSG}


# ---------------------------------------------------------------- logged in
def api_change(ctx):
    db, b, me = _db(), ctx["body"], ctx["user"]
    cur, pw = b.get("current") or "", b.get("password") or ""
    if _recent(db, ("password.change.fail",), me["username"], 15) >= 5:
        raise ErpError("Too many wrong tries. Wait 15 minutes and try again.")
    row = db.execute("SELECT pw FROM user WHERE username=?", (me["username"],)).fetchone()
    if not row or not auth._check(cur, row["pw"]):
        audit(db, me["username"], "password.change.fail", "")
        db.commit()
        raise ErpError("Current password is wrong")
    _check_new(b, pw)
    if pw == cur:
        raise ErpError("New password must be different from the current password")
    n = _devices(db, me["username"])
    _set_password(db, me["username"], me["username"], pw)
    audit(db, me["username"], "password.change", f"logged out on {n} device(s)")
    db.commit()
    ctx["cookie"] = ""
    return {"ok": True, "devices": n, "message": DONE_MSG}


def api_logout_all(ctx):
    db, me = _db(), ctx["user"]
    n = logout_everywhere(db, me["username"])
    audit(db, me["username"], "logout.all", f"{n} device(s)")
    db.commit()
    ctx["cookie"] = ""
    return {"ok": True, "devices": n}


def api_user_logout_all(ctx):
    db, me = _db(), ctx["user"]
    name = _name(ctx["m"].group(1))
    if not db.execute("SELECT 1 FROM user WHERE username=?", (name,)).fetchone():
        raise ErpError("User not found")
    n = logout_everywhere(db, name)
    audit(db, me["username"], "logout.all", f"{name}: {n} device(s)")
    db.commit()
    if name == me["username"]:
        ctx["cookie"] = ""
    return {"ok": True, "devices": n, "username": name}


def api_requests(ctx):
    db, me = _db(), ctx["user"]
    now = _now(db)
    rows = db.execute(
        "SELECT r.*, u.role, u.full_name FROM pw_reset r LEFT JOIN user u ON u.username=r.username "
        "WHERE r.id IN (SELECT MAX(id) FROM pw_reset WHERE status<>'replaced' GROUP BY username) "
        "AND (r.status IN ('requested','issued') OR r.requested_at >= datetime('now','-7 days')) ORDER BY r.id DESC LIMIT 60").fetchall()
    out = []
    for r in rows:
        if not _can_manage(me, r["role"]):
            continue
        st = r["status"]
        if st == "issued" and (not r["expires"] or r["expires"] < now):
            st = "expired"
        out.append({"id": r["id"], "username": r["username"], "full_name": r["full_name"] or "", "role": r["role"] or "",
                    "status": st, "requested_at": local_ts(r["requested_at"]), "issued_by": r["issued_by"] or "",
                    "issued_at": local_ts(r["issued_at"]), "expires": local_ts(r["expires"]), "used_at": local_ts(r["used_at"]),
                    "note": r["note"] or "", "devices": _devices(db, r["username"])})
    waiting = sum(1 for o in out if o["status"] == "requested")
    if (ctx.get("q") or {}).get("count"):
        return {"waiting": waiting}
    return {"waiting": waiting, "rows": out, "minutes": CODE_MINUTES}


def api_issue(ctx):
    db, me = _db(), ctx["user"]
    name = _name(ctx["body"].get("username"))
    u = db.execute("SELECT username, role, active FROM user WHERE username=?", (name,)).fetchone()
    if not u:
        raise ErpError("User not found")
    if not u["active"]:
        raise ErpError("This user is disabled. Enable the user first.")
    if name == me["username"]:
        raise ErpError("For your own password use Change my password")
    if not _can_manage(me, u["role"]):
        raise ErpError("Only the owner can give a reset code to this user")
    code = f"{secrets.randbelow(10 ** 6):06d}"
    row = db.execute("SELECT id FROM pw_reset WHERE username=? AND status='requested' ORDER BY id DESC LIMIT 1", (name,)).fetchone()
    keep = row["id"] if row else 0
    db.execute("UPDATE pw_reset SET status='replaced' WHERE username=? AND status IN ('requested','issued') AND id<>?", (name, keep))
    if row:
        db.execute("UPDATE pw_reset SET status='issued', code_hash=?, issued_by=?, issued_at=datetime('now'), expires=datetime('now', ?), tries=0 WHERE id=?",
                   (auth._hash(code), me["username"], f"+{CODE_MINUTES} minutes", keep))
    else:
        db.execute("INSERT INTO pw_reset(username, status, note, code_hash, issued_by, issued_at, expires) "
                   "VALUES(?, 'issued', 'given by the owner', ?, ?, datetime('now'), datetime('now', ?))",
                   (name, auth._hash(code), me["username"], f"+{CODE_MINUTES} minutes"))
    audit(db, me["username"], "password.code", f"reset code given to {name}")
    db.commit()
    return {"ok": True, "username": name, "code": code, "minutes": CODE_MINUTES}


def api_cancel(ctx):
    db, me = _db(), ctx["user"]
    name = _name(ctx["body"].get("username"))
    u = db.execute("SELECT role FROM user WHERE username=?", (name,)).fetchone()
    if u and not _can_manage(me, u["role"]):
        raise ErpError("Only the owner can do this for this user")
    db.execute("UPDATE pw_reset SET status='cancelled' WHERE username=? AND status IN ('requested','issued')", (name,))
    audit(db, me["username"], "password.code.cancel", name)
    db.commit()
    return {"ok": True}


def ui_file(ctx):
    ctx["ctype"] = "application/javascript; charset=utf-8"
    with open(os.path.join(HERE, "static", ctx["m"].group(1)), "rb") as f:
        return f.read()


def install(g):
    """Register the routes on the running server (g = server.py globals)."""
    global _G
    if g.get("_v12_login_installed"):
        return
    _G = g
    ensure(g["DB"])
    route = g["route"]
    route("GET", "/ui/(login\\.js)")(ui_file)
    route("POST", "/api/password/forgot")(api_forgot)
    route("POST", "/api/password/reset")(api_reset)
    route("POST", "/api/password/change", "any")(api_change)
    route("POST", "/api/logout-all", "any")(api_logout_all)
    route("POST", "/api/users/([^/]+)/logout-all", "users")(api_user_logout_all)
    route("GET", "/api/password/requests", "approve")(api_requests)
    route("POST", "/api/password/issue", "approve")(api_issue)
    route("POST", "/api/password/cancel", "approve")(api_cancel)
    g["_v12_login_installed"] = True
