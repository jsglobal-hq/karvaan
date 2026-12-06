"""v12e: user security on the dashboard (owner / admin only, the "users" right).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

- Lock a user: the user is signed out at once on every device and cannot log in until unlocked.
- Unlock a user.
- Sign a user out of every device (the user can log in again).
- Emergency lock: every other user is locked in one step; "unlock all" brings back exactly those users.
Every action goes in the audit log with the reason typed by the owner."""
import datetime as dt
import json
import time
from urllib.parse import unquote

from .db import ErpError, audit, local_ts, setting
from . import auth

_G = {}
EMERGENCY_KEY = "emergency_locked"
ONLINE_SECONDS = 180


def _db():
    return _G["DB"]


def _name(s):
    return unquote(s or "").strip().lower()


def _user(db, name):
    u = db.execute("SELECT * FROM user WHERE username=?", (_name(name),)).fetchone()
    if not u:
        raise ErpError("User not found")
    return u


def _signout(db, username):
    """Delete every login (session) of the user: all computers, laptops and phones."""
    n = db.execute("SELECT COUNT(*) FROM session WHERE user_id IN (SELECT id FROM user WHERE username=?)", (username,)).fetchone()[0]
    db.execute("DELETE FROM session WHERE user_id IN (SELECT id FROM user WHERE username=?)", (username,))
    try:
        db.execute("DELETE FROM user_activity WHERE username=?", (username,))
    except Exception:
        pass
    return n


def _emergency(db):
    try:
        return [x for x in json.loads(setting(db, EMERGENCY_KEY, "[]") or "[]") if isinstance(x, str)]
    except Exception:
        return []


def _lock(db, me, u, reason):
    if u["username"] == me:
        raise ErpError("You cannot lock yourself")
    db.execute("UPDATE user SET active=0 WHERE id=?", (u["id"],))
    n = _signout(db, u["username"])
    audit(db, me, "security.lock", "%s: %s" % (u["username"], (reason or "").strip() or "no reason given"))
    return n


def lock(db, me, name, reason=""):
    u = _user(db, name)
    try:
        n = _lock(db, me, u, reason); db.commit()
    except Exception:
        db.rollback(); raise
    return {"ok": True, "user": u["username"], "devices": n}


def unlock(db, me, name):
    u = _user(db, name)
    db.execute("UPDATE user SET active=1 WHERE id=?", (u["id"],))
    left = [x for x in _emergency(db) if x != u["username"]]
    db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES(?,?)", (EMERGENCY_KEY, json.dumps(left)))
    audit(db, me, "security.unlock", u["username"]); db.commit()
    return {"ok": True, "user": u["username"]}


def signout(db, me, name):
    u = _user(db, name)
    n = _signout(db, u["username"])
    audit(db, me, "security.signout", "%s (%d devices)" % (u["username"], n)); db.commit()
    return {"ok": True, "user": u["username"], "devices": n}


def lock_all(db, me, reason=""):
    """Emergency: lock every active user except the one doing it."""
    users = db.execute("SELECT * FROM user WHERE active=1 AND username<>?", (me,)).fetchall()
    done = _emergency(db)
    devices = 0
    try:
        for u in users:
            devices += _lock(db, me, u, "EMERGENCY " + ((reason or "").strip() or "lock of all users"))
            if u["username"] not in done:
                done.append(u["username"])
        db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES(?,?)", (EMERGENCY_KEY, json.dumps(done)))
        audit(db, me, "security.lock_all", "%d users locked, %d devices signed out: %s" % (len(users), devices, (reason or "").strip() or "no reason given"))
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"ok": True, "locked": [u["username"] for u in users], "devices": devices}


def unlock_all(db, me):
    """Unlock exactly the users the emergency lock locked (users locked one by one stay locked)."""
    names = _emergency(db)
    for n in names:
        db.execute("UPDATE user SET active=1 WHERE username=?", (n,))
    db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES(?,?)", (EMERGENCY_KEY, "[]"))
    audit(db, me, "security.unlock_all", ", ".join(names) or "nobody")
    db.commit()
    return {"ok": True, "unlocked": names}


def users(db, me):
    now = time.time()
    seen = {}
    try:
        for r in db.execute("SELECT username, MAX(last_seen), SUM(CASE WHEN last_seen>=? THEN 1 ELSE 0 END) FROM user_activity GROUP BY username",
                            (now - ONLINE_SECONDS,)):
            seen[r[0]] = (r[1] or 0, r[2] or 0)
    except Exception:
        pass
    utc_now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).isoformat()
    sess = {r[0]: r[1] for r in db.execute("SELECT u.username, COUNT(*) FROM session s JOIN user u ON u.id=s.user_id WHERE s.expires>? GROUP BY u.username",
                                           (utc_now,))}
    why = {}
    for r in db.execute("SELECT ts, username, detail FROM audit WHERE action='security.lock' ORDER BY id DESC LIMIT 500"):
        who, _, reason = (r["detail"] or "").partition(": ")
        if who and who not in why:
            why[who] = {"reason": reason, "by": r["username"], "at": local_ts(r["ts"])}
    emerg = set(_emergency(db))
    out = []
    for u in db.execute("SELECT username, role, full_name, active FROM user ORDER BY active DESC, username"):
        ls, on = seen.get(u["username"], (0, 0))
        row = {"username": u["username"], "role": u["role"], "full_name": u["full_name"] or "", "active": bool(u["active"]),
               "me": u["username"] == me, "online": int(on), "logged_in": int(sess.get(u["username"], 0)),
               "last_seen": int(now - ls) if ls else None, "emergency": u["username"] in emerg}
        if not u["active"] and u["username"] in why:
            row["locked"] = why[u["username"]]
        out.append(row)
    return {"users": out, "emergency": sorted(emerg), "locked": sum(1 for x in out if not x["active"])}


def _login_wrap(orig):
    def login(db, username, password, *a, **k):
        try:
            return orig(db, username, password, *a, **k)
        except ErpError:
            r = db.execute("SELECT pw FROM user WHERE username=? AND active=0", (_name(username),)).fetchone()
            if r and password and auth._check(password, r["pw"]):
                raise ErpError("This user is locked by the owner. Ask the owner to unlock it.")
            raise
    login._v12e = True
    return login


def install(g):
    if g.get("_v12e_installed"):
        return
    _G["DB"] = g["DB"]
    route = g["route"]
    if not getattr(auth.login, "_v12e", False):
        auth.login = _login_wrap(auth.login)
    route("GET", "/api/security/users", "users")(lambda ctx: users(_db(), ctx["user"]["username"]))
    route("POST", "/api/security/lock-all", "users")(lambda ctx: lock_all(_db(), ctx["user"]["username"], (ctx["body"] or {}).get("reason", "")))
    route("POST", "/api/security/unlock-all", "users")(lambda ctx: unlock_all(_db(), ctx["user"]["username"]))
    route("POST", "/api/security/lock/([^/]+)", "users")(lambda ctx: lock(_db(), ctx["user"]["username"], ctx["m"].group(1), (ctx["body"] or {}).get("reason", "")))
    route("POST", "/api/security/unlock/([^/]+)", "users")(lambda ctx: unlock(_db(), ctx["user"]["username"], ctx["m"].group(1)))
    route("POST", "/api/security/signout/([^/]+)", "users")(lambda ctx: signout(_db(), ctx["user"]["username"], ctx["m"].group(1)))
    g["_v12e_installed"] = True
