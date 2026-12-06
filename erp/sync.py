"""v14a: the shop server and the online site keep one set of books.

- Both computers take entries. A new row gets an id that only this computer gives (db.Conn) and documents made on the shop
  server have their own number series (SI-S00001, JV-S00001 ...), so the entries of the two computers never clash.
- Every change of a business table is noted by a trigger in sync_log (which row, when, in which save).
- The shop server sends its changes to the online site and takes the online site's changes in one request every second
  (POST /api/sync/exchange). Without internet both keep working; the changes go across by themselves when it comes back.
  Rows saved together (a bill, its lines, its voucher) always go across together.
- The same row changed on both before they met: the later change stays on both, and it is noted in Tools > Shop server sync.
- Two rows that must differ (two parties with one name, one barcode on two items): the newer gets "(shop)" or "(online)"
  after its name on both computers and it is noted in the list, to be merged by hand.
- While the two are not connected, an entry of the other computer cannot be voided and an approval made on the other computer
  cannot be decided (it could be done on both).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import base64
import json
import os
import re
import secrets
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

from . import db as D
from .db import ErpError, audit

_G = {}
MOD, FLOOR = D.ID_MOD, D.ID_FLOOR
SITE_R = {"O": 1, "S": 2}
WHERE = {"O": "online site", "S": "shop server"}
SHORT = {"O": "online", "S": "shop"}
LOCAL = {"session", "live_stamp", "draft", "user_activity", "user_minute", "work_seen", "pw_reset",
         "sync_local", "sync_log", "sync_conflict"}           # each computer's own: never sent
PROTO = 2                                                   # the exchange format; both computers must run the same
#                                                             v15f3: 2 = the stock audit and mobile settings go across too
TRIG_V = "4"
BATCH = int(os.environ.get("ERP_SYNC_BATCH", "1500"))      # changes per request (a save is never split)
EVERY = 1.0                                                 # seconds between exchanges
DOWN_AFTER = int(os.environ.get("ERP_SYNC_DOWN", "30"))     # seconds without an exchange: "not connected"
SEEN_EVERY = 5
ST = {"ok_at": 0.0, "err": "", "err_at": 0.0, "thread": None, "skew": 0.0, "seen_w": 0.0, "scan": 0.0, "prune": 0.0,
      "sent": 0, "got": 0, "rtt": 0.0, "started": 0.0, "fails": 0}

APPLY_OFF = "(SELECT v FROM sync_local WHERE k='applying')='0'"
TS = "strftime('%Y-%m-%d %H:%M:%f','now',(SELECT v FROM sync_local WHERE k='skew'))"
TXN = "(SELECT CAST(v AS INTEGER) FROM sync_local WHERE k='txn')"
PAIRED = "(SELECT v FROM sync_local WHERE k='key') IS NOT NULL"
DOWN = "COALESCE((SELECT CAST(v AS INTEGER) FROM sync_local WHERE k='peer_seen'),0) < CAST(strftime('%%s','now') AS INTEGER) - %d" % DOWN_AFTER


def _db():
    return _G["g"]["DB"]


def _lock():
    return _G["g"]["LOCK"]


# ---------------------------------------------------------------- this computer's own notes
def ensure(db):
    db.execute("CREATE TABLE IF NOT EXISTS sync_local(k TEXT PRIMARY KEY, v TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS sync_log(seq INTEGER PRIMARY KEY AUTOINCREMENT, tbl TEXT, k1, k2, k3, ts TEXT, txn INT)")
    db.execute("CREATE INDEX IF NOT EXISTS ix_sync_log_k ON sync_log(tbl, k1)")
    db.execute("CREATE TABLE IF NOT EXISTS sync_conflict(id INTEGER PRIMARY KEY, ts TEXT DEFAULT CURRENT_TIMESTAMP, tbl TEXT, k TEXT, "
               "kind TEXT, detail TEXT, seen INT DEFAULT 0)")
    for k, v in (("site", "O"), ("txn", "1"), ("applying", "0"), ("skew", "+0 seconds"), ("peer_seen", "0"), ("pushed", "0"),
                 ("pulled", "0"), ("peer_pulled", "0"), ("peer_pushed", "0")):
        db.execute("INSERT OR IGNORE INTO sync_local(k, v) VALUES(?, ?)", (k, v))
    db.execute("UPDATE sync_local SET v='0' WHERE k='applying' AND v<>'0'")          # stopped in the middle of taking changes
    for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'live_d_sync_%'").fetchall():
        db.execute('DROP TRIGGER IF EXISTS "%s"' % n)
    db.commit()


def get(db, k, default=None):
    r = db.execute("SELECT v FROM sync_local WHERE k=?", (k,)).fetchone()
    return r[0] if r and r[0] is not None else default


def setv(db, k, v):
    db.execute("INSERT OR REPLACE INTO sync_local(k, v) VALUES(?, ?)", (k, None if v is None else str(v)))


def site(db):
    return get(db, "site", "O") or "O"


def paired(db):
    return bool(get(db, "key"))


def is_down(db):
    if not paired(db):
        return True
    return int(get(db, "peer_seen", "0") or 0) < time.time() - DOWN_AFTER


def other_site(row_id, here):
    """The computer that made a row (None: made before the shop server started, or here)."""
    try:
        i = int(row_id)
    except (TypeError, ValueError):
        return None
    if i < FLOOR:
        return None
    s = {1: "O", 2: "S"}.get(i % MOD)
    return s if s and s != here else None


# ---------------------------------------------------------------- tables
_META = {}


def meta(db, t, fresh=False):
    m = None if fresh else _META.get(t)
    if m is None:
        cols = db.execute('PRAGMA table_info("%s")' % t).fetchall()
        if not cols:
            _META.pop(t, None)
            return None
        pkc = sorted([c for c in cols if c[5]], key=lambda c: c[5])
        pk = [c[1] for c in pkc]
        uniq = []
        for il in db.execute('PRAGMA index_list("%s")' % t).fetchall():
            if il[2] and il[3] != "pk":
                u = [r[2] for r in db.execute('PRAGMA index_info("%s")' % il[1]).fetchall()]
                if u and all(u):
                    uniq.append(u)
        m = {"cols": [c[1] for c in cols], "colset": {c[1] for c in cols}, "pk": pk, "uniq": uniq,
             "idt": len(pkc) == 1 and pk[0].lower() == "id" and (pkc[0][2] or "").upper() == "INTEGER"}
        _META[t] = m
    return m


def tables(db):
    out = []
    for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
        if t in LOCAL or not re.fullmatch(r"[A-Za-z0-9_]+", t):
            continue
        m = meta(db, t, fresh=True)
        if not m or not m["pk"] or len(m["pk"]) > 3:
            continue
        out.append(t)
    return out


def triggers(db, force=False):
    """Every business table notes its changes. The triggers carry this computer's id mark, so they are made again when it changes."""
    here = site(db)
    r = SITE_R.get(here, 1)
    other = "S" if here == "O" else "O"
    ver = TRIG_V + here
    have = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'sync_%'").fetchall()}
    if force or get(db, "trig_v") != ver:
        for n in have:
            db.execute('DROP TRIGGER IF EXISTS "%s"' % n)
        have = set()
        setv(db, "trig_v", ver)
    made = 0
    for t in tables(db):
        m = meta(db, t)
        pk = m["pk"]

        def keys(p):
            return ", ".join(["%s.\"%s\"" % (p, c) for c in pk] + ["NULL"] * (3 - len(pk)))
        log = "INSERT INTO sync_log(tbl,k1,k2,k3,ts,txn) VALUES('%s', %s, %s, %s)"
        want = {
            "sync_i_" + t: "CREATE TRIGGER IF NOT EXISTS sync_i_%s AFTER INSERT ON \"%s\" WHEN %s BEGIN %s; END"
                           % (t, t, APPLY_OFF, log % (t, keys("NEW"), TS, TXN)),
            "sync_u_" + t: "CREATE TRIGGER IF NOT EXISTS sync_u_%s AFTER UPDATE ON \"%s\" WHEN %s BEGIN %s; "
                           "INSERT INTO sync_log(tbl,k1,k2,k3,ts,txn) SELECT '%s', %s, %s, %s WHERE NOT (%s); END"
                           % (t, t, APPLY_OFF, log % (t, keys("NEW"), TS, TXN), t, keys("OLD"), TS, TXN,
                              " AND ".join("OLD.\"%s\" IS NEW.\"%s\"" % (c, c) for c in pk)),
            "sync_d_" + t: "CREATE TRIGGER IF NOT EXISTS sync_d_%s AFTER DELETE ON \"%s\" WHEN %s BEGIN %s; END"
                           % (t, t, APPLY_OFF, log % (t, keys("OLD"), TS, TXN)),
        }
        if m["idt"]:                                     # a row that did not get this computer's id: stop, never clash later
            want["sync_g_" + t] = ("CREATE TRIGGER IF NOT EXISTS sync_g_%s BEFORE INSERT ON \"%s\" WHEN %s AND (NEW.id < %d OR NEW.id %% %d <> %d) "
                                   "BEGIN SELECT RAISE(ABORT, 'SYNC_ID %s'); END" % (t, t, APPLY_OFF, FLOOR, MOD, r, t))
        for n, sql in want.items():
            if n not in have:
                db.execute(sql)
                made += 1
    owner = {                                            # not connected: the other computer's entries stay as they are
        "sync_o_journal": "CREATE TRIGGER IF NOT EXISTS sync_o_journal BEFORE UPDATE OF voided ON journal WHEN %s AND NEW.voided<>0 "
                          "AND COALESCE(OLD.voided,0)=0 AND OLD.id >= %d AND OLD.id %% %d = %d AND %s AND %s "
                          "BEGIN SELECT RAISE(ABORT, 'SYNC_OWNER %s'); END" % (APPLY_OFF, FLOOR, MOD, SITE_R[other], PAIRED, DOWN, SHORT[other]),
        "sync_o_invoice": "CREATE TRIGGER IF NOT EXISTS sync_o_invoice BEFORE UPDATE OF status ON invoice WHEN %s AND NEW.status='void' "
                          "AND COALESCE(OLD.status,'')<>'void' AND OLD.id >= %d AND OLD.id %% %d = %d AND %s AND %s "
                          "BEGIN SELECT RAISE(ABORT, 'SYNC_OWNER %s'); END" % (APPLY_OFF, FLOOR, MOD, SITE_R[other], PAIRED, DOWN, SHORT[other]),
    }
    for n, sql in owner.items():
        if n not in have and D_has(db, n.split("_o_")[1]):
            db.execute(sql)
            made += 1
    db.commit()
    ST["scan"] = time.time()
    return made


def D_has(db, t):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone())


# ---------------------------------------------------------------- what goes across
def _val_out(v):
    if isinstance(v, (bytes, memoryview)):
        return {"$b": base64.b64encode(bytes(v)).decode()}
    return v


def _val_in(v):
    if isinstance(v, dict) and "$b" in v:
        return base64.b64decode(v["$b"])
    return v


def _row(db, t, m, key):
    w = " AND ".join('"%s"=?' % c for c in m["pk"])
    r = db.execute('SELECT * FROM "%s" WHERE %s' % (t, w), list(key)).fetchone()
    if r is None:
        return None
    return {k: _val_out(r[k]) for k in r.keys()}


def collect(db, after, limit=BATCH):
    """The changes after log number `after`: [[table, key, time, row or None (removed)]], the last log number, more waiting?"""
    q = "SELECT seq, tbl, k1, k2, k3, ts, txn FROM sync_log WHERE seq>? ORDER BY seq"
    ents = db.execute(q + " LIMIT ?", (after, limit)).fetchall()
    if len(ents) >= limit:                               # never split a save
        ents = list(ents) + list(db.execute("SELECT seq, tbl, k1, k2, k3, ts, txn FROM sync_log WHERE seq>? AND txn=? ORDER BY seq",
                                            (ents[-1][0], ents[-1][6])).fetchall())
    if not ents:
        return [], after, False
    upto = ents[-1][0]
    more = bool(db.execute("SELECT 1 FROM sync_log WHERE seq>? LIMIT 1", (upto,)).fetchone())
    last = {}
    for e in ents:
        k = (e[1], e[2], e[3], e[4])
        last.pop(k, None)
        last[k] = e
    rows = []
    for (t, k1, k2, k3), e in last.items():
        m = meta(db, t)
        if not m:
            continue
        key = [k1, k2, k3][:len(m["pk"])]
        rows.append([t, key, e[5], _row(db, t, m, key)])
    return rows, upto, more


def conflict(db, t, key, kind, detail):
    db.execute("INSERT INTO sync_conflict(tbl, k, kind, detail) VALUES(?,?,?,?)",
               (t, json.dumps([k for k in key if k is not None], default=str), kind, detail[:500]))


def _label(t, r):
    if not r:
        return t
    for c in ("number", "vno", "name", "username", "barcode", "code", "k"):
        if r.get(c):
            return "%s %s" % (t, r[c])
    return "%s %s" % (t, r.get("id", ""))


def _mark(db, t, col, value, row_id):
    s = SHORT.get({1: "O", 2: "S"}.get(int(row_id) % MOD) if isinstance(row_id, int) and row_id >= FLOOR else "", "2")
    base = "%s (%s)" % (value, s)
    v, n = base, 2
    while db.execute('SELECT 1 FROM "%s" WHERE "%s"=?' % (t, col), (v,)).fetchone():
        v = "%s %d" % (base, n)
        n += 1
    return v


class _Skip(Exception):
    pass


def apply(db, rows, unsent_after, origin):
    """Take the other computer's changes (inside the caller's save). unsent_after: this computer's own changes after this log
    number have not reached the other one yet (the same row changed on both: the later change stays)."""
    out = {"applied": 0, "kept": 0, "dup": 0}
    if not rows:
        return out
    here = site(db)
    todo = {}
    for i, x in enumerate(rows):
        todo[(x[0], json.dumps(list(x[1]), default=str))] = i
    done = set()
    touch = []
    setv(db, "applying", "1")
    try:
        for i in range(len(rows)):
            _apply_one(db, rows, i, todo, done, touch, unsent_after, origin, here, out)
    finally:
        setv(db, "applying", "0")
    for t, pkc, pkv, col in touch:                       # renamed rows go back to the other computer as well
        db.execute('UPDATE "%s" SET "%s"="%s" WHERE %s' % (t, col, col, " AND ".join('"%s"=?' % c for c in pkc)), list(pkv))
    return out


def _apply_one(db, rows, i, todo, done, touch, unsent_after, origin, here, out, depth=0):
    if i in done:
        return
    done.add(i)
    t, key, ts, r = rows[i]
    if t in LOCAL:
        return
    m = meta(db, t)
    if not m:
        conflict(db, t, key, "missing", "This computer has no table %s. Update the program on both computers." % t)
        return
    key = list(key)[:len(m["pk"])]
    k3 = (key + [None, None, None])[:3]
    loc = db.execute("SELECT MAX(ts) FROM sync_log WHERE seq>? AND tbl=? AND k1 IS ? AND k2 IS ? AND k3 IS ?",
                     (unsent_after, t, k3[0], k3[1], k3[2])).fetchone()[0]
    if loc and ts and loc > ts:                          # changed here later: this computer's change stays (it goes across next)
        out["kept"] += 1
        if r is not None or _row(db, t, m, key) is not None:
            conflict(db, t, key, "both", "%s was changed on both computers; the later change (%s) is kept." % (_label(t, r), WHERE[here]))
        return
    if loc:
        conflict(db, t, key, "both", "%s was changed on both computers; the later change (%s) is kept." % (_label(t, r), WHERE[origin]))
    w = " AND ".join('"%s"=?' % c for c in m["pk"])
    if r is None:
        db.execute('DELETE FROM "%s" WHERE %s' % (t, w), key)
        out["applied"] += 1
        return
    if any(c not in m["colset"] for c in r):
        m = meta(db, t, fresh=True)
    cols = [c for c in r if c in m["colset"]]
    vals = [_val_in(r[c]) for c in cols]
    for _ in range(6):
        try:
            sets = [c for c in cols if c not in m["pk"]]
            n = 0
            if sets:
                n = db.execute('UPDATE "%s" SET %s WHERE %s' % (t, ", ".join('"%s"=?' % c for c in sets), w),
                               [vals[cols.index(c)] for c in sets] + key).rowcount
            elif db.execute('SELECT 1 FROM "%s" WHERE %s' % (t, w), key).fetchone():
                n = 1
            if not n:
                db.execute('INSERT INTO "%s"(%s) VALUES(%s)' % (t, ", ".join('"%s"' % c for c in cols), ", ".join("?" * len(cols))), vals)
            out["applied"] += 1
            return
        except sqlite3.IntegrityError:
            try:
                if not _dup_fix(db, rows, t, m, key, cols, vals, origin, todo, done, touch, unsent_after, here, out, depth):
                    raise
            except _Skip:
                return
    raise ErpError("Could not take %s from the %s" % (_label(t, r), WHERE[origin]))


def _dup_fix(db, rows, t, m, key, cols, vals, origin, todo, done, touch, unsent_after, here, out, depth):
    """The row breaks a "must be different" rule (party name, barcode...). Returns True when fixed (try again)."""
    rv = dict(zip(cols, vals))
    pkw = " AND ".join('"%s"=?' % c for c in m["pk"])
    for u in m["uniq"]:
        if any(c not in rv for c in u):
            continue
        hit = db.execute('SELECT %s FROM "%s" WHERE %s AND NOT (%s)' % (", ".join('"%s"' % c for c in m["pk"]), t,
                                                                          " AND ".join('"%s" IS ?' % c for c in u), pkw),
                         [rv[c] for c in u] + key).fetchone()
        if not hit:
            continue
        theirs = list(hit)
        j = todo.get((t, json.dumps(theirs, default=str)))
        if j is not None and j not in done and depth < 20:   # that row changes in this same lot: take its change first
            _apply_one(db, rows, j, todo, done, touch, unsent_after, origin, here, out, depth + 1)
            return True
        mine_id = key[0] if m["idt"] else None
        their_id = theirs[0] if m["idt"] else None
        col = next((c for c in u if isinstance(rv[c], str)), None)
        out["dup"] += 1
        if col:
            if mine_id is not None and their_id is not None and mine_id < their_id:
                old = db.execute('SELECT "%s" FROM "%s" WHERE id=?' % (col, t), (their_id,)).fetchone()[0]
                nv = _mark(db, t, col, old, their_id)
                db.execute('UPDATE "%s" SET "%s"=? WHERE id=?' % (t, col), (nv, their_id))
                touch.append((t, ["id"], [their_id], col))
                conflict(db, t, [their_id], "duplicate", "%s '%s' was made on both computers. The newer one is now '%s'. Merge them if they are the same."
                         % (t, old, nv))
            else:
                old = rv[col]
                nv = _mark(db, t, col, old, mine_id if mine_id is not None else 0)
                vals[cols.index(col)] = nv
                touch.append((t, list(m["pk"]), list(key), col))
                conflict(db, t, key, "duplicate", "%s '%s' was made on both computers. The newer one is now '%s'. Merge them if they are the same."
                         % (t, old, nv))
            return True
        if mine_id is not None and their_id is not None and mine_id < their_id:     # one number twice (one driver fare per bill): the older row stays
            db.execute('DELETE FROM "%s" WHERE id=?' % t, (their_id,))
            conflict(db, t, [their_id], "duplicate", "%s: one %s was made on both computers. The older one is kept, %s %s is removed. Check it."
                     % (t, "/".join(u), t, their_id))
            return True
        conflict(db, t, key, "duplicate", "%s: one %s was made on both computers. The older one is kept, %s %s is not taken. Check it."
                 % (t, "/".join(u), t, key[0] if key else ""))
        raise _Skip()
    return False


# ---------------------------------------------------------------- online site: what the shop server calls
def _key_ok(db, ctx):
    k = get(db, "key")
    given = (ctx["headers"].get("X-Sync-Key") or "").strip()
    if not k or not given or not secrets.compare_digest(k, given):
        raise ErpError("This shop server is not connected to this site. Set it up again (Tools > Shop server sync).")


def api_exchange(ctx):
    db = _db()
    _key_ok(db, ctx)
    if site(db) != "O":
        raise ErpError("Only the online site takes a shop server")
    b = ctx["body"] or {}
    if int(b.get("v") or 0) != PROTO:
        raise ErpError("The shop server runs another version of the program. Update it.")
    pulled = int(b.get("pulled") or 0)
    push = b.get("push") or {}
    upto = int(push.get("upto") or 0)
    try:
        res = apply(db, push.get("rows") or [], pulled, "S")
        if pulled != int(get(db, "peer_pulled", "0") or 0):
            setv(db, "peer_pulled", pulled)
        if upto > int(get(db, "peer_pushed", "0") or 0):
            setv(db, "peer_pushed", upto)
        if int(get(db, "peer_seen", "0") or 0) < time.time() - SEEN_EVERY:
            setv(db, "peer_seen", int(time.time()))
        db.commit()
    except Exception:
        db.rollback()
        raise
    if time.time() - ST["scan"] > 120:
        try:
            triggers(db)
        except Exception:
            db.rollback()
    if time.time() - ST["prune"] > 600:
        prune(db)
    rows, out_upto, more = collect(db, pulled)
    return {"ok": True, "acked": upto, "rows": rows, "upto": out_upto, "more": more, "now": int(time.time() * 1000),
            "applied": res["applied"], "kept": res["kept"], "dup": res["dup"]}


def snapshot_bytes(db):
    """A full copy for a new shop server: the books as they are now and the online log number they include."""
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
    tmp.close()
    try:
        dst = sqlite3.connect(tmp.name)
        db.backup(dst)
        seq = dst.execute("SELECT COALESCE(MAX(seq),0) FROM sync_log").fetchone()[0]
        try:
            s2 = dst.execute("SELECT seq FROM sqlite_sequence WHERE name='sync_log'").fetchone()
            if s2 and s2[0]:
                seq = max(seq, s2[0])
        except sqlite3.Error:
            pass
        for (n,) in dst.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'sync_%'").fetchall():
            dst.execute('DROP TRIGGER IF EXISTS "%s"' % n)
        for t in ("sync_log", "sync_conflict", "session", "draft", "user_activity", "user_minute", "work_seen", "pw_reset"):
            if dst.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
                dst.execute('DELETE FROM "%s"' % t)
        dst.execute("DELETE FROM sync_local")
        dst.execute("INSERT INTO sync_local(k, v) VALUES('snap_seq', ?)", (str(seq),))
        try:
            dst.execute("DELETE FROM sqlite_sequence WHERE name='sync_log'")
        except sqlite3.Error:
            pass
        dst.commit()
        dst.execute("VACUUM")
        dst.close()
        with open(tmp.name, "rb") as f:
            return f.read(), seq
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


def api_snapshot(ctx):
    db = _db()
    _key_ok(db, ctx)
    data, seq = snapshot_bytes(db)
    audit(db, "shop-server", "sync.snapshot", "full copy for the shop server (log %s, %d KB)" % (seq, len(data) // 1024))
    db.commit()
    ctx["ctype"] = "application/octet-stream"
    return data


def _site_url(ctx):
    h = ctx["headers"].get("Host") or "localhost:8000"
    return ("https://" if os.environ.get("ERP_SECURE_COOKIE") == "1" else "http://") + h


def api_key(ctx):
    """Admin, online site: the key the shop server uses (made once; 'new' makes another and the old shop server stops)."""
    db = _db()
    if site(db) != "O":
        raise ErpError("The key is made on the online site")
    b = ctx.get("body") or {}
    k = get(db, "key")
    if not k or b.get("new"):
        k = secrets.token_urlsafe(32)
        setv(db, "key", k)
        audit(db, ctx["user"]["username"], "sync.key", "new shop server key" if b.get("new") else "shop server key made")
        db.commit()
    else:
        audit(db, ctx["user"]["username"], "sync.key", "shop server key downloaded")
        db.commit()
    return {"url": _site_url(ctx), "key": k, "file": "sam_shop_key.txt"}


def prune(db):
    """Old notes that both computers already have."""
    ST["prune"] = time.time()
    try:
        if site(db) == "O":
            if paired(db):
                db.execute("DELETE FROM sync_log WHERE seq<=? AND ts < strftime('%Y-%m-%d %H:%M:%f','now','-2 days')", (int(get(db, "peer_pulled", "0") or 0),))
                db.execute("DELETE FROM sync_log WHERE ts < strftime('%Y-%m-%d %H:%M:%f','now','-40 days')")
            else:
                db.execute("DELETE FROM sync_log WHERE ts < strftime('%Y-%m-%d %H:%M:%f','now','-1 days')")
        else:
            db.execute("DELETE FROM sync_log WHERE seq<=? AND ts < strftime('%Y-%m-%d %H:%M:%f','now','-1 days')", (int(get(db, "pushed", "0") or 0),))
        db.execute("DELETE FROM sync_conflict WHERE seen=1 AND ts < datetime('now','-60 days')")
        db.commit()
    except Exception:
        db.rollback()


# ---------------------------------------------------------------- shop server: set up (SHOP_SETUP.bat)
def make_shop_db(path, url, key, say=print):
    """Copy the books from the online site into `path` and make it the shop server's database. The old file is kept in data/old."""
    say("Copying the books from %s ..." % url)
    t0 = time.time()
    data = _http(url.rstrip("/") + "/api/sync/snapshot", key=key, raw=True, timeout=600)
    say("  received %.1f MB in %.0f seconds" % (len(data) / 1048576.0, time.time() - t0))
    new = path + ".new"
    for s in ("", "-wal", "-shm", "-journal"):
        if os.path.exists(new + s):
            os.remove(new + s)
    with open(new, "wb") as f:
        f.write(data)
    c = sqlite3.connect(new)
    try:
        ok = c.execute("PRAGMA quick_check").fetchone()[0]
        if ok != "ok":
            raise RuntimeError("the copy is damaged (%s). Run the setup again." % ok)
        r = c.execute("SELECT v FROM sync_local WHERE k='snap_seq'").fetchone()
        if not r:
            raise RuntimeError("the online site sent no log number. Update the online site first.")
        n_items = c.execute("SELECT COUNT(*) FROM item").fetchone()[0]
        n_bills = c.execute("SELECT COUNT(*) FROM invoice").fetchone()[0]
        c.execute("DELETE FROM sync_local")
        for k, v in (("site", "S"), ("key", key), ("url", url.rstrip("/")), ("pulled", r[0]), ("pushed", "0"), ("txn", "1"),
                     ("applying", "0"), ("skew", "+0 seconds"), ("peer_seen", str(int(time.time()))), ("setup_at", time.strftime("%Y-%m-%d %H:%M:%S"))):
            c.execute("INSERT INTO sync_local(k, v) VALUES(?, ?)", (k, v))
        c.commit()
    finally:
        c.close()
    if os.path.exists(path):
        old = os.path.join(os.path.dirname(path), "old")
        os.makedirs(old, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        for s in ("", "-wal", "-shm"):
            if os.path.exists(path + s):
                os.replace(path + s, os.path.join(old, "erp_%s.db%s" % (stamp, s)))
    os.replace(new, path)
    say("  %d items and %d bills copied. This computer is now the shop server." % (n_items, n_bills))
    return {"items": n_items, "bills": n_bills, "seq": int(r[0])}


# ---------------------------------------------------------------- shop server: talk to the online site
def _http(url, body=None, key=None, timeout=25, raw=False):
    data = json.dumps(body, default=str).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "Karvaan-shop-server/1")
    if key:
        req.add_header("X-Sync-Key", key)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error")
        except Exception:
            msg = None
        raise RuntimeError(msg or "online site answered %s" % e.code)
    return b if raw else json.loads(b)


def exchange_once():
    db, lock = _db(), _lock()
    with lock:
        url, key = get(db, "url"), get(db, "key")
        if not url or not key:
            raise RuntimeError("not set up")
        pushed, pulled = int(get(db, "pushed", "0") or 0), int(get(db, "pulled", "0") or 0)
        rows, upto, more_out = collect(db, pushed)
    t0 = time.time()
    res = _http(url.rstrip("/") + "/api/sync/exchange", {"v": PROTO, "site": "S", "pulled": pulled,
                                                         "push": {"upto": upto, "rows": rows}}, key)
    t1 = time.time()
    if not res.get("ok"):
        raise RuntimeError(res.get("error") or "online site did not take the changes")
    with lock:
        try:
            acked = int(res.get("acked") or 0)
            if acked > int(get(db, "pushed", "0") or 0):
                setv(db, "pushed", acked)
            got = apply(db, res.get("rows") or [], max(acked, pushed), "O")
            if int(res.get("upto") or 0) > pulled:
                setv(db, "pulled", int(res["upto"]))
            skew = (res.get("now") or t1 * 1000) / 1000.0 - (t0 + t1) / 2
            if abs(skew - ST["skew"]) > 1.5:
                setv(db, "skew", "%+.3f seconds" % skew)
                ST["skew"] = skew
            if time.time() - ST["seen_w"] > SEEN_EVERY or ST["fails"]:
                setv(db, "peer_seen", int(time.time()))
                ST["seen_w"] = time.time()
            db.commit()
        except Exception:
            db.rollback()
            raise
    ST.update(ok_at=time.time(), err="", fails=0, rtt=t1 - t0)
    ST["sent"] += len(rows)
    ST["got"] += got["applied"]
    return bool(more_out or res.get("more"))


def _loop():
    ST["started"] = time.time()
    while True:
        wait = EVERY
        try:
            if exchange_once():
                wait = 0.05
            if time.time() - ST["scan"] > 120:
                with _lock():
                    triggers(_db())
            if time.time() - ST["prune"] > 600:
                with _lock():
                    prune(_db())
        except Exception as e:
            ST["fails"] += 1
            ST["err"] = str(e)[:300] or e.__class__.__name__
            ST["err_at"] = time.time()
            wait = min(10.0, 1.0 + ST["fails"])
        time.sleep(wait)


def start_thread():
    if ST["thread"] and ST["thread"].is_alive():
        return
    th = threading.Thread(target=_loop, name="shop-sync", daemon=True)
    ST["thread"] = th
    th.start()


# ---------------------------------------------------------------- status for the screens
def state(db, user=None):
    here = site(db)
    p = paired(db)
    now = time.time()
    if here == "S":
        ok_at = ST["ok_at"] or float(get(db, "peer_seen", "0") or 0)
        waiting = db.execute("SELECT COUNT(*) FROM sync_log WHERE seq>?", (int(get(db, "pushed", "0") or 0),)).fetchone()[0]
        up = bool(p and ST["ok_at"] and now - ST["ok_at"] < DOWN_AFTER and ST["fails"] < 3)
    else:
        ok_at = float(get(db, "peer_seen", "0") or 0)
        waiting = db.execute("SELECT COUNT(*) FROM sync_log WHERE seq>?", (int(get(db, "peer_pulled", "0") or 0),)).fetchone()[0] if p else 0
        up = bool(p and now - ok_at < DOWN_AFTER)
    out = {"site": here, "paired": p, "up": up, "ago": int(now - ok_at) if ok_at else None, "waiting": waiting,
           "err": ST["err"] if here == "S" and not up else "", "now": int(now)}
    if user and D_can(user, "users"):
        out["conflicts"] = db.execute("SELECT COUNT(*) FROM sync_conflict WHERE seen=0").fetchone()[0]
        if here == "S":
            out.update(url=get(db, "url"), rtt=round(ST["rtt"], 2), sent=ST["sent"], got=ST["got"])
    return out


def D_can(user, perm):
    try:
        from . import auth
        return auth.can(user, perm)
    except Exception:
        return False


def api_state(ctx):
    return state(_db(), ctx.get("user"))


def api_conflicts(ctx):
    db = _db()
    rows = db.execute("SELECT * FROM sync_conflict ORDER BY id DESC LIMIT 300").fetchall()
    return [{"id": r["id"], "ts": D.local_ts(r["ts"]), "table": r["tbl"], "key": r["k"], "kind": r["kind"], "detail": r["detail"],
             "seen": r["seen"]} for r in rows]


def api_conflicts_seen(ctx):
    db = _db()
    db.execute("UPDATE sync_conflict SET seen=1 WHERE seen=0")
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- v15f3: tables that were each computer's own now go across
def share(db, tables, flag):
    """The tables go across like every business table from now on. On the online site their rows made before this version are
    sent to the shop server once (flag in sync_local: done once, even with several web workers starting together)."""
    for t in tables:
        LOCAL.discard(t)
    lk = (_G.get("g") or {}).get("LOCK")
    if lk is not None:
        lk.acquire()
    try:
        if not D_has(db, "sync_local"):
            return 0
        triggers(db)
        if site(db) != "O":
            return 0
        db.execute("INSERT OR IGNORE INTO sync_local(k, v) VALUES(?, '0')", (flag,))
        if db.execute("UPDATE sync_local SET v='1' WHERE k=? AND v='0'", (flag,)).rowcount != 1:
            db.commit()
            return 0
        n = 0
        if paired(db):                                   # not paired: a new shop server gets everything in its first copy
            ts = db.execute("SELECT " + TS).fetchone()[0]
            base = int(get(db, "txn", "1") or 1)
            for t in tables:
                m = meta(db, t, fresh=True)
                if not m or not m["pk"] or len(m["pk"]) > 3:
                    continue
                for r in db.execute('SELECT %s FROM "%s"' % (", ".join('"%s"' % c for c in m["pk"]), t)).fetchall():
                    k = list(r) + [None] * (3 - len(r))
                    db.execute("INSERT INTO sync_log(tbl, k1, k2, k3, ts, txn) VALUES(?,?,?,?,?,?)",
                               (t, k[0], k[1], k[2], ts, base + n // 300))
                    n += 1
            setv(db, "txn", base + n // 300 + 1)
            audit(db, "system", "sync.share", "%s: %d rows sent to the shop server" % (", ".join(tables), n))
        db.commit()
        return n
    except Exception as e:
        try:
            db.rollback()
        except Exception:
            pass
        sys.stderr.write("v15f3 sync.share %s: %s\n" % (flag, e))
        return 0
    finally:
        if lk is not None:
            lk.release()


def connected_or_stop(db, what):
    """An action that must never happen on both computers (posting an audit): only while the two are connected."""
    if D_has(db, "sync_local") and paired(db) and is_down(db):
        raise ErpError("The shop server and the online site are not connected now. %s only when they are connected (the green "
                       "mark at the bottom), so it is never done on both." % what)


# ---------------------------------------------------------------- guards
def _approval_guard(fn):
    def run(ctx):
        db = _db()
        try:
            pid = int(ctx["m"].group(1))
        except Exception:
            pid = None
        o = other_site(pid, site(db)) if pid else None
        if o and paired(db) and is_down(db):
            raise ErpError("This approval was sent from the %s. While the shop server and the online site are not connected it can be "
                           "decided only there (so it is never done twice). Try again when they are connected." % WHERE[o])
        return fn(ctx)
    run._v14a = True
    return run


def uninstall(db):
    """Emergency switch (a file named SYNC_OFF next to this file): no notes, no shop server ids; the books stay as they are."""
    for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'sync_%'").fetchall():
        db.execute('DROP TRIGGER IF EXISTS "%s"' % n)
    try:
        db.execute("UPDATE sync_local SET v='off' WHERE k='trig_v'")
    except sqlite3.Error:
        pass
    db.commit()
    db._site_r, db._site_tag = 0, ""


def install(g):
    if g.get("_v14a_sync"):
        return
    _G["g"] = g
    db = g["DB"]
    if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "SYNC_OFF")):
        uninstall(db)
        g["_v14a_sync"] = True
        sys.stderr.write("v14a: shop server sync is switched off (erp/SYNC_OFF)\n")
        return
    ensure(db)
    D.site_load(db)
    triggers(db)
    prune(db)
    route = g["route"]
    route("POST", "/api/sync/exchange")(api_exchange)
    route("GET", "/api/sync/snapshot")(api_snapshot)
    route("POST", "/api/sync/key", "users")(api_key)
    route("GET", "/api/sync/state", "any")(api_state)
    route("GET", "/api/sync/conflicts", "users")(api_conflicts)
    route("POST", "/api/sync/conflicts/seen", "users")(api_conflicts_seen)
    try:
        from .counters import ui_file
        route("GET", "/ui/(sync\\.js)")(ui_file)
    except Exception:
        pass
    try:                                                 # asking for the mark is not "working" (user activity list)
        from . import ext13 as _x13
        _x13.POLL.add("/api/sync/state")
    except Exception:
        pass
    R = g["ROUTES"]
    for i, rt in enumerate(R):
        if rt[0] == "POST" and rt[1].pattern.startswith(r"^/api/approvals/(\d+)/") and not getattr(rt[3], "_v14a", False):
            R[i] = (rt[0], rt[1], rt[2], _approval_guard(rt[3])) + tuple(rt[4:])
    try:
        from . import ext11 as _x11
        _fs = _x11.fresh_start

        def fresh_start(db_):
            if paired(db_):
                raise ErpError("The shop server is connected to this site. A fresh start would empty both. Not allowed.")
            return _fs(db_)
        _x11.fresh_start = fresh_start
    except Exception:
        pass
    g["_v14a_sync"] = True
    if site(db) == "S" and paired(db) and os.environ.get("ERP_SYNC_THREAD", "1") == "1":
        start_thread()
