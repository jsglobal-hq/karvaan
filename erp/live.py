"""v13b: the screens stay up to date without a refresh.
A small counter goes up whenever an item, a barcode, a company or a party (vendor / customer) is added or changed (database
triggers, so every way of changing them counts). The screen asks GET /api/live every few seconds (a tiny request) and fetches the
items / parties list again only when the counter moved. Other tabs of the same browser are told at once.
v13i: one more counter, "data", goes up on every entry anywhere in the books, stock, orders, approvals... (all the business
tables, not the log-in / activity / draft tables), so the open list and report screens update within a second.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import re as _re0
import time as _time

_G = {}
WATCH = (("items", "item", ("INSERT", "UPDATE", "DELETE")),
         ("items", "item_barcode", ("INSERT", "UPDATE", "DELETE")),
         ("items", "company", ("INSERT", "UPDATE", "DELETE")),
         ("parties", "party", ("INSERT", "UPDATE", "DELETE")))


def _has(db, t):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone())


# v13i: tables that change by themselves (log-in, activity, half-made drafts, logs): they do not move the "data" counter
NOT_DATA = {"live_stamp", "session", "audit", "user_activity", "user_minute", "draft", "work_seen", "pw_reset",
            "sync_local", "sync_log", "sync_conflict"}         # v14a: the shop server sync's own tables
_SCAN = {"t": 0.0}


def data_triggers(db):
    """Every business table moves the "data" counter when a row is added, changed or removed. Only missing triggers are made."""
    have = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'live_d_%'")}
    made = 0
    for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
        if t in NOT_DATA or not _re0.fullmatch(r"[A-Za-z0-9_]+", t):
            continue
        for ev in ("INSERT", "UPDATE", "DELETE"):
            name = "live_d_%s_%s" % (t, ev.lower())
            if name in have:
                continue
            db.execute("CREATE TRIGGER IF NOT EXISTS %s AFTER %s ON %s BEGIN UPDATE live_stamp SET n=n+1 WHERE k='data'; END" % (name, ev, t))
            made += 1
    if made:
        db.commit()
    _SCAN["t"] = _time.time()
    return made


def ensure(db):
    db.execute("CREATE TABLE IF NOT EXISTS live_stamp(k TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0)")
    for k in ("items", "parties", "data"):
        db.execute("INSERT OR IGNORE INTO live_stamp(k, n) VALUES(?, 0)", (k,))
    for k, t, evs in WATCH:
        if not _has(db, t):
            continue
        for ev in evs:
            db.execute("CREATE TRIGGER IF NOT EXISTS live_%s_%s AFTER %s ON %s BEGIN UPDATE live_stamp SET n=n+1 WHERE k='%s'; END"
                       % (t, ev.lower(), ev, t, k))
    db.commit()


def stamps(db):
    return {r[0]: r[1] for r in db.execute("SELECT k, n FROM live_stamp")}


def api_live(ctx):
    db = _G["DB"]
    if _time.time() - _SCAN["t"] > 120:                 # tables made later (a new module): give them their triggers too
        _SCAN["t"] = _time.time()
        try:
            data_triggers(db)
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass
    return stamps(db)


# ---------------------------------------------------------------- drafts (adhi entries)
"""A half-made entry is kept on the screen (the browser) every few seconds and here on the server every few seconds more,
so it survives a lost connection, a power cut, a closed tab or another computer. Each user sees only his own drafts.
A draft is removed when its entry is saved (or when he deletes it). Nothing in a draft touches the books or the stock."""
import datetime as _dt
import json as _json
import re as _re
from .db import ErpError

MAX_DRAFTS = 60
MAX_STATE = 400_000


def ensure_drafts(db):
    db.execute("CREATE TABLE IF NOT EXISTS draft(username TEXT NOT NULL, did TEXT NOT NULL, screen TEXT, arg TEXT, label TEXT, summary TEXT, "
               "held INT DEFAULT 0, state TEXT, updated_at TEXT, PRIMARY KEY(username, did))")
    db.commit()


def _now():
    return _dt.datetime.now().isoformat(timespec="seconds")


def api_drafts(ctx):
    rows = _G["DB"].execute("SELECT * FROM draft WHERE username=? ORDER BY updated_at DESC", (ctx["user"]["username"],)).fetchall()
    out = []
    for r in rows:
        try:
            st = _json.loads(r["state"] or "null")
        except ValueError:
            st = None
        out.append({"did": r["did"], "s": r["screen"], "a": r["arg"], "label": r["label"], "sum": r["summary"], "held": r["held"],
                    "t": r["updated_at"], "state": st})
    return out


def api_draft_save(ctx):
    db, u, b = _G["DB"], ctx["user"]["username"], ctx.get("body") or {}
    did = str(b.get("did") or "")
    if not _re.fullmatch(r"[A-Za-z0-9_-]{6,40}", did):
        raise ErpError("Bad draft")
    state = _json.dumps(b.get("state"), separators=(",", ":"))
    if len(state) > MAX_STATE:
        raise ErpError("This draft is too big to keep")
    have = db.execute("SELECT 1 FROM draft WHERE username=? AND did=?", (u, did)).fetchone()
    if not have and db.execute("SELECT COUNT(*) FROM draft WHERE username=?", (u,)).fetchone()[0] >= MAX_DRAFTS:
        db.execute("DELETE FROM draft WHERE username=? AND did IN (SELECT did FROM draft WHERE username=? ORDER BY updated_at LIMIT 1)", (u, u))
    db.execute("INSERT INTO draft(username,did,screen,arg,label,summary,held,state,updated_at) VALUES(?,?,?,?,?,?,?,?,?) "
               "ON CONFLICT(username,did) DO UPDATE SET screen=excluded.screen, arg=excluded.arg, label=excluded.label, summary=excluded.summary, "
               "held=excluded.held, state=excluded.state, updated_at=excluded.updated_at",
               (u, did, str(b.get("s") or "")[:30], str(b.get("a") or "")[:40], str(b.get("label") or "")[:120], str(b.get("sum") or "")[:300],
                1 if b.get("held") else 0, state, _now()))
    db.commit()
    return {"ok": True, "t": _now()}


def api_draft_delete(ctx):
    db, u, b = _G["DB"], ctx["user"]["username"], ctx.get("body") or {}
    ids = b.get("dids") or ([b.get("did")] if b.get("did") else [])
    for did in ids[:100]:
        db.execute("DELETE FROM draft WHERE username=? AND did=?", (u, str(did)))
    db.commit()
    return {"ok": True}


def install(g):
    if g.get("_v13b_live"):
        return
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    ensure_drafts(g["DB"])
    try:
        data_triggers(g["DB"])
    except Exception:                                     # busy at start-up: done on the first /api/live instead
        try:
            g["DB"].rollback()
        except Exception:
            pass
    _SCAN["t"] = 0.0                                      # the first /api/live looks again, after every module made its tables
    g["route"]("GET", "/api/live", "any")(api_live)
    g["route"]("GET", "/api/drafts", "any")(api_drafts)
    g["route"]("POST", "/api/drafts", "any")(api_draft_save)
    g["route"]("POST", "/api/drafts/delete", "any")(api_draft_delete)
    from .counters import ui_file
    g["route"]("GET", "/ui/(live\\.js|draft\\.js|finder2\\.js)")(ui_file)
    try:                                                  # asking for the counter is not "working" (the user activity list)
        from . import ext13 as X13
        X13.POLL.add("/api/live")
    except Exception:
        pass
    g["_v13b_live"] = True
