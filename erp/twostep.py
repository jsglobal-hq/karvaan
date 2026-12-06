"""v12w: two-step approval.
An entry from a user who cannot approve waits first for the accountant's check (first approval), then for the final approval
of the owner / admin / manager. The accountant's own entries are checked by making them, so they wait only for the final approval.
The owner / admin may approve an entry the accountant has not checked yet; the screen asks first and the log says so.
Setting approval_two_step = 0 brings back the one-step approval.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import json

from .db import ErpError, audit, setting, set_setting
from . import auth, approvals as AP

_G = {}


def _db():
    return _G["DB"]


def _now():
    return dt.datetime.now().isoformat(timespec="minutes")


def on(db):
    return setting(db, "approval_two_step", "1") == "1"


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def ensure(db):
    cols = {r[1] for r in db.execute("PRAGMA table_info(pending)")}
    for c in ("checked_by", "checked_at", "check_note"):
        if c not in cols:
            db.execute("ALTER TABLE pending ADD COLUMN %s TEXT DEFAULT ''" % c)
    if not setting(db, "approval_two_step_since", ""):
        # entries already waiting when the two-step approval started keep the old rule (no check needed)
        db.execute("UPDATE pending SET checked_by='-', checked_at=?, check_note='made before the two-step approval' "
                   "WHERE status='pending' AND COALESCE(checked_by,'')=''", (_now(),))
        set_setting(db, "approval_two_step_since", _now())
    db.commit()


def roles():
    auth.ALL.add("check")
    auth.ROLES["accountant"].add("check")
    auth.ROLE_TEXT["accountant"] = ("Accountant: makes all entries (they wait for the owner's approval) and checks the entries "
                                    "of the other users first (first approval)")


def checker(user):
    return auth.can(user, "check")


def stage(r):
    """'check' = waiting for the accountant, 'final' = waiting for the owner / manager, '' = decided."""
    if r["status"] != "pending":
        return ""
    if not on(_db()):
        return "final"
    return "final" if (r["checked_by"] or "") else "check"


def _public_wrap(orig):
    def public(r):
        d = orig(r)
        keys = r.keys()
        d["checked_by"] = (r["checked_by"] or "") if "checked_by" in keys else ""
        d["checked_at"] = (r["checked_at"] or "") if "checked_at" in keys else ""
        d["check_note"] = (r["check_note"] or "") if "check_note" in keys else ""
        d["stage"] = stage(r) if "checked_by" in keys else ("final" if r["status"] == "pending" else "")
        return d
    public._v12w = True
    return public


def _queue_wrap(orig):
    def queue(db, user, method, path, query, body, label, preview):
        num = orig(db, user, method, path, query, body, label, preview)
        try:
            u = db.execute("SELECT role FROM user WHERE username=?", (user,)).fetchone()
            if u and "check" in auth.ROLES.get(u["role"], ()):              # the accountant's own entry: checked by making it
                db.execute("UPDATE pending SET checked_by=?, checked_at=?, check_note='own entry' WHERE number=?", (user, _now(), num))
                db.commit()
        except Exception:
            pass
        return num
    queue._v12w = True
    return queue


# ---------------------------------------------------------------- routes
def api_list(ctx):
    u = ctx["user"]
    mine = _q(ctx, "mine") == "1" or not (auth.can(u, "approve") or checker(u))
    return AP.listing(_db(), _q(ctx, "status") or None, u["username"] if mine else None)


def waiting_for(db, u):
    """Entries this user has to act on now."""
    if auth.can(u, "approve"):
        q = "SELECT COUNT(*) FROM pending WHERE status='pending'"
        a = []
        if on(db):
            q += " AND COALESCE(checked_by,'')<>''"
        if u["role"] not in ("owner", "admin"):
            q += " AND created_by<>?"
            a.append(u["username"])
        return db.execute(q, a).fetchone()[0]
    if checker(u) and on(db):
        return db.execute("SELECT COUNT(*) FROM pending WHERE status='pending' AND COALESCE(checked_by,'')='' AND created_by<>?", (u["username"],)).fetchone()[0]
    return db.execute("SELECT COUNT(*) FROM pending WHERE status='pending' AND created_by=?", (u["username"],)).fetchone()[0]


def api_count(ctx):
    db = _db()
    return {"waiting": waiting_for(db, ctx["user"]), "required": AP.required(db), "two_step": on(db)}


def api_one(ctx):
    db = _db()
    p = AP.get(db, int(ctx["m"].group(1)))
    u = ctx["user"]
    if p["created_by"] != u["username"] and not (auth.can(u, "approve") or checker(u)):
        raise ErpError("Not allowed")
    return {**AP.public(p), "body": json.loads(p["body"] or "{}"), "preview": p["preview"]}


def api_check(ctx):
    db = _db()
    u = ctx["user"]
    pid = int(ctx["m"].group(1))
    p = AP.get(db, pid)
    if p["status"] != "pending":
        raise ErpError(f"{p['number']} is already {p['status']}")
    if p["checked_by"]:
        raise ErpError(f"{p['number']} is already checked by {p['checked_by']}")
    if p["created_by"] == u["username"]:
        raise ErpError("Your own entry is checked when you make it")
    note = str((ctx.get("body") or {}).get("note") or "").strip()[:200]
    db.execute("UPDATE pending SET checked_by=?, checked_at=?, check_note=? WHERE id=?", (u["username"], _now(), note, pid))
    audit(db, u["username"], "approval.checked", f"{p['number']} {note}".strip())
    db.commit()
    return {"ok": True, "number": p["number"]}


def _approve_wrap(orig):
    def approve(ctx):
        db = _db()
        u = ctx["user"]
        pid = int(ctx["m"].group(1))
        p = AP.get(db, pid)
        skip = False
        if on(db) and p["status"] == "pending" and not (p["checked_by"] or ""):
            if u["role"] in ("owner", "admin") and (ctx.get("body") or {}).get("skip_check"):
                skip = True
            else:
                raise ErpError(f"{p['number']} is waiting for the accountant's check (first approval). Approve it after the check."
                               + (" As owner / admin you may also approve it without the check." if u["role"] in ("owner", "admin") else ""))
        res = orig(ctx)
        if skip:
            db.execute("UPDATE pending SET checked_by='-', checked_at=?, check_note=? WHERE id=?",
                       (_now(), "approved without the accountant's check by " + u["username"], pid))
            audit(db, u["username"], "approval.no_check", p["number"])
            db.commit()
        return res
    approve._v12w = True
    return approve


def _reject_wrap(orig):
    def reject(ctx):
        db = _db()
        u = ctx["user"]
        if not auth.can(u, "approve"):
            p = AP.get(db, int(ctx["m"].group(1)))
            if not (checker(u) and on(db) and p["status"] == "pending" and not (p["checked_by"] or "") and p["created_by"] != u["username"]):
                raise ErpError("Not allowed")
        return orig(ctx)
    reject._v12w = True
    return reject


# ---------------------------------------------------------------- My work
def _mywork():
    from . import mywork as MW
    from .db import local_ts, rs

    def w_approvals(db, u, P):
        if "approve" not in P:
            return None
        own_ok = u["role"] in ("owner", "admin")
        q = "SELECT * FROM pending WHERE status='pending'" + ("" if own_ok else " AND created_by<>?")
        rows = db.execute(q + " ORDER BY id", () if own_ok else (u["username"],)).fetchall()
        two = on(db)
        ready = [r for r in rows if not two or (r["checked_by"] or "")]
        wait = [r for r in rows if two and not (r["checked_by"] or "")]

        def line(r):
            ck = r["checked_by"] or ""
            d = {"ref": r["number"], "title": "%s  %s" % (r["number"], r["label"] or ""), "sub": (r["summary"] or "")[:220], "by": r["created_by"],
                    "when": local_ts(r["created_at"])[:16], "amount": rs(r["amount"]), "warn": r["last_error"] or ""}
            if ck and ck != "-" and ck != r["created_by"]:
                d["sub"] = ("Checked by %s. " % ck) + d["sub"]
            return d
        out = [MW._item("approvals", "Supervision", "Entries waiting for your approval",
                        ("Checked by the accountant. " if two else "") + "Approve or reject them. Nothing goes into the books or the stock before you approve.",
                        [line(r) for r in ready], ["approvals", "pending"])]
        if wait:
            out.append(MW._item("approvals_wait", "Supervision", "Entries waiting for the accountant's check",
                                "The accountant checks them first (first approval), then they come to you.", [line(r) for r in wait],
                                ["approvals", "pending"], soft=True, badge=None))
        return out

    def w_check(db, u, P):
        if "check" not in P or "approve" in P or not on(db):
            return None
        rows = db.execute("SELECT * FROM pending WHERE status='pending' AND COALESCE(checked_by,'')='' AND created_by<>? ORDER BY id",
                          (u["username"],)).fetchall()
        out = [{"ref": r["number"], "title": "%s  %s" % (r["number"], r["label"] or ""), "sub": (r["summary"] or "")[:220], "by": r["created_by"],
                "when": local_ts(r["created_at"])[:16], "amount": rs(r["amount"]), "warn": r["last_error"] or ""} for r in rows]
        return MW._item("checks", "Supervision", "Entries to check (first approval)",
                        "Check each entry. If it is right press Check OK: it goes to the owner for the final approval. If wrong, Reject with the reason.",
                        out, ["approvals", "pending"])

    w_approvals._v12w = w_check._v12w = True
    S = MW.SOURCES
    for i, fn in enumerate(S):
        if fn.__name__ == "w_approvals" and not getattr(fn, "_v12w", False):
            S[i] = w_approvals
            S.insert(i + 1, w_check)
            break


def install(g):
    if g.get("_v12w_twostep"):
        return
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    roles()
    if not getattr(AP.public, "_v12w", False):
        AP.public = _public_wrap(AP.public)
    if not getattr(AP.queue, "_v12w", False):
        AP.queue = _queue_wrap(AP.queue)
    R = g["ROUTES"]
    A = "/api/approvals"
    for i, rt in enumerate(R):
        if not (isinstance(rt, tuple) and hasattr(rt[1], "pattern")):
            continue
        key = (rt[0], rt[1].pattern)
        if key == ("GET", "^%s$" % A):
            R[i] = (rt[0], rt[1], "any", api_list) + tuple(rt[4:])
        elif key == ("GET", "^%s/count$" % A):
            R[i] = (rt[0], rt[1], "any", api_count) + tuple(rt[4:])
        elif key == ("GET", "^%s/(\\d+)$" % A):
            R[i] = (rt[0], rt[1], "any", api_one) + tuple(rt[4:])
        elif key == ("POST", "^%s/(\\d+)/approve$" % A) and not getattr(rt[3], "_v12w", False):
            R[i] = (rt[0], rt[1], rt[2], _approve_wrap(rt[3])) + tuple(rt[4:])
        elif key == ("POST", "^%s/(\\d+)/reject$" % A) and not getattr(rt[3], "_v12w", False):
            R[i] = (rt[0], rt[1], "any", _reject_wrap(rt[3])) + tuple(rt[4:])
    g["route"]("POST", A + "/(\\d+)/check", "check")(api_check)
    from .counters import ui_file
    g["route"]("GET", "/ui/(twostep\\.js)")(ui_file)
    try:
        _mywork()
    except Exception:
        import sys, traceback
        sys.stderr.write("v12w my work not changed: " + traceback.format_exc())
    g["_v12w_twostep"] = True
