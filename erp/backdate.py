"""v12r: no back date and no future date. Every entry is saved on the day it is made (today).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

When the date typed on an entry screen is another day (the date on the paper bill), the entry is still saved on today's date
and that date is kept as the bill date: it is written on the entry ("Bill date 21-10-2026, 3 days old, entered 24-10-2026"),
and the entry is listed in Supervision > Late entries (old bill date). The credit days of a sale / purchase bill still count
from the bill date, so the due date stays as on the paper bill. A cheque keeps its own cheque date.
An entry made by a user who cannot approve is saved on the day it was made, also when it is approved later.
The owner can switch this off for a while in Settings (Back date) - e.g. to enter old opening figures - and on again."""
import datetime as dt
import json
import os
import re

from .db import ErpError, audit, setting

_G = {}

# path, the date in the body, the text box the bill date is written into (None: only listed)
RULES = [
    (r"/api/vouchers/(receipt|payment|expense|journal)", "date", "narration"),
    (r"/api/cashbook/entry", "date", "narration"),
    (r"/api/invoices", "date", "narration"),
    (r"/api/returns/vendor", "date", "narration"),
    (r"/api/chalans", "date", "note"),
    (r"/api/contracts", "date", "note"),
    (r"/api/stock/transfer", "date", "note"),
    (r"/api/stock/adjust", "date", "reason"),
    (r"/api/grns", "date", "note"),
    (r"/api/po", "date", "note"),
    (r"/api/po/\d+/grn", "date", "note"),
    (r"/api/pdc", "received_date", "note"),
    (r"/api/pdc/\d+/(clear|bounce)", "date", None),
    (r"/api/trips", "date", None),
    (r"/api/trips/\d+/purchase", "date", None),
    (r"/api/freight", "date", "note"),
    (r"/api/transport/pay", "date", "narration"),
    (r"/api/payroll/advance", "date", "note"),
    (r"/api/payroll/pay", "date", "note"),
    (r"/api/payroll/wages", "date", "note"),
    (r"/api/oil/tins", "date", "note"),
]
_RX = [(re.compile("^" + p + "$"), k, t) for p, k, t in RULES]


def _db():
    return _G["DB"]


def _today():
    return dt.date.today().isoformat()


def _dmy(s):
    s = str(s or "")
    return s[8:10] + "-" + s[5:7] + "-" + s[:4] if re.match(r"^\d{4}-\d{2}-\d{2}$", s) else s


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS late_entry(id INTEGER PRIMARY KEY, created_at TEXT, username TEXT, label TEXT, path TEXT, ref TEXT DEFAULT '',
  bill_date TEXT, saved_date TEXT, days INT, pending TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_late_entry ON late_entry(saved_date);
""")
    db.commit()


def is_on(db):
    if os.environ.get("ERP_TEST_BACKDATE") == "1" and setting(db, "backdate_block", "") == "":
        return False                                     # old tests use dates of their own
    return setting(db, "backdate_block", "1") != "0"


def rule(path):
    for rx, k, t in _RX:
        if rx.match(path):
            return k, t
    return None


def _norm(v):
    s = str(v or "").strip()
    if not s:
        return ""
    try:
        return dt.date.fromisoformat(s[:10]).isoformat()
    except ValueError:
        m = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$", s)
        if m:
            try:
                return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
            except ValueError:
                pass
    raise ErpError("Bill date: type a date like 21-10-2026")


def note_text(bill, saved):
    d = (dt.date.fromisoformat(saved) - dt.date.fromisoformat(bill)).days
    age = ("%d day%s old" % (d, "" if d == 1 else "s")) if d > 0 else ("%d day%s ahead" % (-d, "" if d == -1 else "s"))
    return "Bill date %s (%s), entered %s" % (_dmy(bill), age, _dmy(saved))


def fix(ctx, method, path):
    """Before an entry is saved (or sent for approval): the date becomes today, the typed date is kept as the bill date.
    Returns (bill_date, saved_date) when the date was changed, else None."""
    if method != "POST":
        return None
    r = rule(path)
    b = ctx.get("body")
    if not r or not isinstance(b, dict):
        return None
    db = _db()
    if not is_on(db):
        return None
    key, txt = r
    td = _today()
    given = _norm(b.get(key))
    if b.get("bill_date"):                               # already done (an entry approved later keeps the day it was made)
        return None
    if not given or given == td:
        return None
    b["bill_date"] = given
    b[key] = td
    if txt:
        t = note_text(given, td)
        old = str(b.get(txt) or "").strip()
        b[txt] = (old + " | " if old else "") + t
    ctx["_late"] = (given, td)
    return given, td


NAMES = [(r"/api/trips", "Mill trip"), (r"/api/trips/\d+/purchase", "Mill trip purchase"), (r"/api/pdc", "Cheque (PDC)"),
         (r"/api/pdc/\d+/clear", "Cheque cleared"), (r"/api/pdc/\d+/bounce", "Cheque bounced"), (r"/api/po", "Purchase order"),
         (r"/api/po/\d+/grn", "GRN against purchase order"), (r"/api/grns", "GRN (goods received)")]


def _name(path, label):
    for p, n in NAMES:
        if re.match("^" + p + "$", path):
            return n
    return label or path


def _ref(db, path, res):
    """Number of the saved entry: bill / voucher number, else the record id."""
    if not isinstance(res, dict):
        return ""
    ref = str(res.get("number") or res.get("vno") or "")
    if not ref and res.get("id") and re.match(r"^/api/(vouchers|cashbook|transport/pay|payroll/(advance|pay))", path):
        v = db.execute("SELECT vno FROM journal WHERE id=?", (res["id"],)).fetchone()
        ref = v[0] if v else ""
    if not ref and res.get("id") and re.match(r"^/api/trips$", path):
        v = db.execute("SELECT number FROM trip WHERE id=?", (res["id"],)).fetchone()
        ref = v[0] if v and v[0] else ""
    if not ref and res.get("id") and re.match(r"^/api/pdc$", path):
        v = db.execute("SELECT cheque_no FROM pdc WHERE id=?", (res["id"],)).fetchone()
        ref = ("Cheque " + v[0]) if v and v[0] else ""
    if not ref and res.get("id"):
        ref = "#%s" % res["id"]
    return ref


def record(ctx, path, label, res):
    """After the entry is saved or sent for approval: list it in Late entries."""
    lt = ctx.get("_late")
    if not lt:
        return
    db = _db()
    pend = str(res.get("number") or "") if isinstance(res, dict) and res.get("pending") else ""
    ref = _ref(db, path, res)
    if callable(label):
        try:
            label = label(ctx)
        except Exception:
            label = ""
    label = _name(path, label)
    given, td = lt
    days = (dt.date.fromisoformat(td) - dt.date.fromisoformat(given)).days
    try:
        db.execute("INSERT INTO late_entry(created_at,username,label,path,ref,bill_date,saved_date,days,pending) VALUES(?,?,?,?,?,?,?,?,?)",
                   (dt.datetime.now().strftime("%Y-%m-%d %H:%M"), (ctx.get("user") or {}).get("username", ""), str(label or path)[:80], path, ref[:40],
                    given, td, days, pend))
        db.commit()
    except Exception as x:
        import sys
        sys.stderr.write("v12r late entry not listed: %r\n" % (x,))


# ---------------------------------------------------------------- API
def api_conf(ctx):
    return {"on": is_on(_db())}


def api_conf_save(ctx):
    db = _db()
    on = bool((ctx.get("body") or {}).get("on"))
    db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('backdate_block',?)", ("1" if on else "0",))
    audit(db, ctx["user"]["username"], "settings.backdate", "no back date: " + ("on" if on else "OFF"))
    db.commit()
    return {"on": on}


def api_list(ctx):
    db = _db()
    q = ctx.get("q") or {}
    g = lambda k, d: ((q.get(k) or [d])[0] or d)
    frm, to = g("from", _today()[:8] + "01"), g("to", _today())
    out = []
    for r in db.execute("SELECT l.*, p.status pst, p.result pres FROM late_entry l LEFT JOIN pending p ON p.number=l.pending AND l.pending<>'' "
                        "WHERE l.saved_date BETWEEN ? AND ? ORDER BY l.id DESC LIMIT 500", (frm, to)):
        ref = r["ref"]
        st = ""
        if r["pending"]:
            st = {"pending": "waiting for approval", "approved": "approved", "rejected": "rejected", "cancelled": "cancelled"}.get(r["pst"] or "", r["pst"] or "")
            try:
                rr = json.loads(r["pres"] or "{}")
                got = _ref(db, r["path"], rr) if isinstance(rr, dict) else ""
                if got:
                    ref = "%s (%s)" % (got, r["pending"])
            except Exception:
                pass
        out.append({"when": r["created_at"], "by": r["username"], "entry": r["label"], "ref": ref, "bill_date": r["bill_date"], "saved": r["saved_date"],
                    "days": r["days"], "status": st})
    return {"from": frm, "to": to, "rows": out, "on": is_on(db)}


def install(g):
    if g.get("_v12r_installed"):
        return
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    route = g["route"]
    from .counters import ui_file
    route("GET", "/ui/(backdate\\.js|saved\\.js)")(ui_file)                 # v12s: saved.js (the Saved box after a bill) is served here too
    route("GET", "/api/backdate/conf", "any")(api_conf)
    route("POST", "/api/backdate/conf", "users")(api_conf_save)
    route("GET", "/api/backdate/late", "audit")(api_list)
    g["_v12r_installed"] = True
