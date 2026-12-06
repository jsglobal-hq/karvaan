"""v12x: delete a user (only the admin).
The user is signed out on every device and taken off the user list. Everything the user entered stays in the books under the
same name, and the activity log keeps the history. A user who still has entries waiting for approval cannot be deleted
(approve or reject them first). The name of a deleted user who had worked in the ERP is not given to a new user, so the old
entries never look like the new user's.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
from urllib.parse import unquote

from .db import ErpError, audit
from . import auth

_G = {}
QUIET = ("login", "login.fail", "logout")          # these alone do not count as work in the ERP


def _db():
    return _G["DB"]


def _now():
    return dt.datetime.now().isoformat(timespec="minutes")


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS user_deleted(id INTEGER PRIMARY KEY, username TEXT, role TEXT, full_name TEXT DEFAULT '',
  deleted_at TEXT, deleted_by TEXT, reason TEXT DEFAULT '', worked INT DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_udel_name ON user_deleted(username);
""")
    db.commit()


def worked(db, name):
    q = "SELECT COUNT(*) FROM audit WHERE username=? AND action NOT IN (%s)" % ",".join("?" * len(QUIET))
    return db.execute(q, (name,) + QUIET).fetchone()[0]


def delete(db, actor, name, reason=""):
    name = (name or "").strip().lower()
    a = db.execute("SELECT role FROM user WHERE username=?", (actor,)).fetchone()
    if not a or a["role"] != "admin":
        raise ErpError("Only the admin can delete a user")
    if name == actor:
        raise ErpError("You cannot delete your own user")
    u = db.execute("SELECT * FROM user WHERE username=?", (name,)).fetchone()
    if not u:
        raise ErpError("User not found")
    n = db.execute("SELECT COUNT(*) FROM pending WHERE status='pending' AND created_by=?", (name,)).fetchone()[0]
    if n:
        raise ErpError(f"{name} has {n} entr{'y' if n == 1 else 'ies'} waiting for approval. Approve or reject them first, then delete the user.")
    w = worked(db, name)
    try:
        auth.logout_everywhere(db, name)
        db.execute("DELETE FROM session WHERE user_id=?", (u["id"],))
        db.execute("DELETE FROM user WHERE id=?", (u["id"],))
        db.execute("INSERT INTO user_deleted(username, role, full_name, deleted_at, deleted_by, reason, worked) VALUES(?,?,?,?,?,?,?)",
                   (name, u["role"], u["full_name"] or "", _now(), actor, str(reason or "").strip()[:200], 1 if w else 0))
        audit(db, actor, "user.delete", f"{name} ({u['role']}){' ' + str(reason).strip()[:200] if reason else ''}")
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"ok": True, "username": name}


def _create_wrap(orig):
    def create_user(db, actor, username, password, role, full_name=""):
        name = (username or "").strip().lower()
        try:
            d = db.execute("SELECT deleted_at FROM user_deleted WHERE username=? AND worked=1 ORDER BY id DESC LIMIT 1", (name,)).fetchone()
        except Exception:
            d = None
        if d:
            raise ErpError(f"The user name {name} belonged to a user deleted on {d[0][:10]}. Choose another name, so the old entries of {name} stay apart.")
        return orig(db, actor, username, password, role, full_name)
    create_user._v12x = True
    return create_user


# ---------------------------------------------------------------- routes
def api_delete(ctx):
    return delete(_db(), ctx["user"]["username"], unquote(ctx["m"].group(1)), (ctx.get("body") or {}).get("reason", ""))


def api_deleted(ctx):
    if ctx["user"]["role"] != "admin":
        raise ErpError("Only the admin sees the deleted users")
    return [dict(r) for r in _db().execute("SELECT username, role, full_name, deleted_at, deleted_by, reason FROM user_deleted ORDER BY id DESC LIMIT 200")]


def install(g):
    if g.get("_v12x_userdel"):
        return
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    if not getattr(auth.create_user, "_v12x", False):
        auth.create_user = _create_wrap(auth.create_user)
    route = g["route"]
    route("POST", "/api/users/([^/]+)/delete", "users")(api_delete)
    route("GET", "/api/users-deleted", "users")(api_deleted)
    from .counters import ui_file
    route("GET", "/ui/(userdel\\.js)")(ui_file)
    g["_v12x_userdel"] = True
