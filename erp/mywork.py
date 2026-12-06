"""v12g: My work - every user's pending work in one place, number badges in the menu, and notifications.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

For each user the server counts the work waiting for that user, by the user's rights: entries to approve, rejected entries
to correct, mill pickups waiting for the mill rate, draft trips, open chalans and GRNs, cheques due, overdue bills,
counter credit to collect, closing of the counter, tasks given by the owner and so on. Each kind has a count, the lines
behind it and the screen where the work is done.

Notifications: when a count goes up the user gets a notification (also when the user was away: it shows at the next log in),
the maker hears when an entry is approved or rejected, and the owner / manager can send a note or a task to one user,
to every user of a role, or to everyone. A task stays in the user's work until the user presses Done."""
import datetime as dt
import os
import time as _time
import hashlib
import json

from .db import ErpError, local_ts, rs, qn, setting
from . import auth, approvals as AP

_G = {}
_CACHE = {}
AREAS = ["Tasks given to you", "Supervision", "My entries", "Purchase", "Mill trips", "Sales", "Accounts", "Counter", "Stock"]
NO_NOTICE = {"tasks"}                      # these tell the user by themselves
DISMISS = {"rejected", "audit_high"}       # lines the user can hide after dealing with them
ROLE_SKIP = {"purchaser": {"millpu", "trips", "chalans", "pdc", "pdc_soon"},      # these IDs cannot make those entries
             "accounts": {"grn", "trips", "chalans", "millpu"}}


def _db():
    return _G["DB"]


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS notice(id INTEGER PRIMARY KEY, msg_id INT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, to_user TEXT, from_user TEXT DEFAULT '',
  kind TEXT DEFAULT 'note', title TEXT DEFAULT '', body TEXT DEFAULT '', link TEXT DEFAULT '', task INT DEFAULT 0, due TEXT DEFAULT '',
  read_at TEXT DEFAULT '', done_at TEXT DEFAULT '', done_note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_notice_to ON notice(to_user, id);
CREATE INDEX IF NOT EXISTS ix_notice_msg ON notice(msg_id);
CREATE TABLE IF NOT EXISTS work_seen(username TEXT, key TEXT, n INT DEFAULT 0, PRIMARY KEY(username, key));
CREATE TABLE IF NOT EXISTS work_done(username TEXT, key TEXT, ref TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(username, key, ref));
""")
    try:
        db.execute("DELETE FROM notice WHERE kind IN ('work','approval','done') AND created_at < datetime('now','-60 days')")
    except Exception:
        pass
    db.commit()


# ---------------------------------------------------------------- small helpers
def _today():
    return dt.date.today().isoformat()


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _has(db, table, col=None):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
        return False
    return col is None or col in {r[1] for r in db.execute('PRAGMA table_info("%s")' % table)}


def _perms(user):
    return auth.ROLES.get((user or {}).get("role"), set())


def _dmy(s):
    s = str(s or "")
    return s[8:10] + "-" + s[5:7] + "-" + s[:4] if len(s) >= 10 and s[4] == "-" else s


def _hidden(db, user, key):
    return {r[0] for r in db.execute("SELECT ref FROM work_done WHERE username=? AND key=?", (user, key))}


def _ver(db):
    """Changes whenever an entry, a payment allocation, a party or an item is added (and on a new day)."""
    r = db.execute("SELECT (SELECT COALESCE(MAX(id),0) FROM journal), (SELECT COALESCE(MAX(id),0) FROM allocation), "
                   "(SELECT COUNT(*) FROM party), (SELECT COALESCE(MAX(id),0) FROM item), (SELECT COALESCE(MAX(id),0) FROM invoice)").fetchone()
    return (_today(),) + tuple(r)


MIN_AGE = int(os.environ.get("ERP_WORK_CACHE", "90"))   # v15d: seconds a heavy list is kept even when new entries come in


def _cached(db, name, fn):
    """A heavy list (overdue bills, smart audit, credit ...) is made again when the books change, but at most once in
    MIN_AGE seconds: with the shop server sending entries every second it was made again on every look (4-10 seconds each)."""
    v = _ver(db)
    c = _CACHE.get(name)
    now = _time.time()
    if c and (c[0] == v or (c[0][0] == v[0] and now - c[2] < MIN_AGE)):
        return c[1]
    val = fn()
    _CACHE[name] = (v, val, now)
    return val


def _item(key, area, label, hint, rows, go, n=None, soft=False, badge=None, amount=None):
    return {"key": key, "area": area, "label": label, "hint": hint, "n": len(rows) if n is None else n, "rows": rows[:40],
            "go": go, "soft": bool(soft), "badge": badge if badge is not None else go, "amount": amount, "dismiss": key in DISMISS}


# ---------------------------------------------------------------- the kinds of work
def w_tasks(db, u, P):
    rows = db.execute("SELECT * FROM notice WHERE to_user=? AND task=1 AND done_at='' ORDER BY CASE WHEN due='' THEN 1 ELSE 0 END, due, id",
                      (u["username"],)).fetchall()
    td = _today()
    out = [{"ref": str(r["id"]), "id": r["id"], "title": r["title"], "sub": r["body"] or "", "by": r["from_user"], "when": local_ts(r["created_at"])[:16],
            "due": r["due"] or "", "late": bool(r["due"] and r["due"] < td), "go": _link(r["link"]), "task": 1} for r in rows]
    return _item("tasks", "Tasks given to you", "Tasks given to you", "Do the work, then press Done. The one who gave it sees that it is done.",
                 out, ["mywork", ""], badge=None)


def w_approvals(db, u, P):
    if "approve" not in P:
        return None
    own_ok = u["role"] in ("owner", "admin")
    q = "SELECT * FROM pending WHERE status='pending'" + ("" if own_ok else " AND created_by<>?") + " ORDER BY id"
    rows = db.execute(q, () if own_ok else (u["username"],)).fetchall()
    out = [{"ref": r["number"], "title": "%s  %s" % (r["number"], r["label"] or ""), "sub": (r["summary"] or "")[:220], "by": r["created_by"],
            "when": local_ts(r["created_at"])[:16], "amount": rs(r["amount"]), "warn": r["last_error"] or ""} for r in rows]
    return _item("approvals", "Supervision", "Entries waiting for your approval", "Approve or reject them. Nothing goes into the books or the stock before you approve.",
                 out, ["approvals", "pending"])


def w_pwreq(db, u, P):
    if "approve" not in P:
        return None
    try:
        from . import pwreset
        r = pwreset.api_requests({"user": u, "q": {}})
    except Exception:
        return None
    out = [{"ref": x["username"], "title": (x.get("full_name") or x["username"]) + " (" + x["username"] + ")", "sub": "Forgot the password. Give a reset code.",
            "when": (x.get("requested_at") or "")[:16]} for x in r.get("rows", []) if x.get("status") == "requested"]
    return _item("pwreq", "Supervision", "Password reset requests", "Give each one a 6-digit code to set a new password.", out, ["fn", "seResetDesk"],
                 badge=["users", ""] if "users" in P else None)


def w_rejected(db, u, P):
    if not ({"post", "grn"} & P):
        return None
    since = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    hide = _hidden(db, u["username"], "rejected")
    rows = db.execute("SELECT * FROM pending WHERE created_by=? AND status='rejected' AND decided_at>=? ORDER BY id DESC", (u["username"], since)).fetchall()
    out = [{"ref": r["number"], "title": "%s  %s" % (r["number"], r["label"] or ""), "sub": (r["summary"] or "")[:200],
            "warn": "Rejected by %s: %s" % (r["decided_by"] or "", r["note"] or ""), "when": (r["decided_at"] or "").replace("T", " ")[:16],
            "amount": rs(r["amount"])} for r in rows if r["number"] not in hide]
    return _item("rejected", "My entries", "Your entries that were rejected", "Read the reason, enter the entry again correctly, then press Hide.",
                 out, ["myentries", ""])


def w_waiting(db, u, P):
    if not ({"post", "grn"} & P) or "approve" in P:
        return None
    rows = db.execute("SELECT * FROM pending WHERE created_by=? AND status='pending' ORDER BY id", (u["username"],)).fetchall()
    out = [{"ref": r["number"], "title": "%s  %s" % (r["number"], r["label"] or ""), "sub": (r["summary"] or "")[:200],
            "when": local_ts(r["created_at"])[:16], "amount": rs(r["amount"])} for r in rows]
    return _item("waiting", "My entries", "Your entries waiting for approval", "Nothing to do: the manager or owner will approve them.",
                 out, ["myentries", ""], soft=True, badge=None)


def w_millpu(db, u, P):
    if "post" not in P or not _has(db, "mill_pickup"):
        return None
    rows = db.execute("SELECT m.id, m.created_by, i.number, i.doc_date, i.total, p.name mill FROM mill_pickup m JOIN invoice i ON i.id=m.invoice_id "
                      "LEFT JOIN party p ON p.id=m.mill_id WHERE m.status='pending' AND i.status='posted' ORDER BY m.id").fetchall()
    out = [{"ref": str(r["id"]), "title": "%s  %s" % (r["number"], r["mill"] or ""), "sub": "Counter bill of " + _dmy(r["doc_date"]) + ": enter the mill purchase rate",
            "by": r["created_by"], "amount": rs(r["total"])} for r in rows]
    return _item("millpu", "Purchase", "Mill pickups waiting for the mill rate", "Customers lifted atta from the mill. Enter the mill's purchase rate for each bill.",
                 out, ["millpu", ""])


def w_grn(db, u, P):
    if "post" not in P or not _has(db, "grn"):
        return None
    po = _has(db, "grn", "po_id") and _has(db, "purchase_order")
    rows = db.execute("SELECT r.*, p.name pn, (SELECT COALESCE(SUM(value),0) FROM grn_line WHERE grn_id=r.id) v" +
                      (", (SELECT number FROM purchase_order WHERE id=r.po_id) pon" if po else "") +
                      " FROM grn r JOIN party p ON p.id=r.party_id WHERE r.status='open' ORDER BY r.gdate, r.id").fetchall()
    out = [{"ref": r["number"], "title": "%s  %s" % (r["number"], r["pn"]), "sub": "Goods received " + _dmy(r["gdate"]) + (" on " + r["pon"] if po and r["pon"] else "") +
            ": make the purchase bill", "by": r["created_by"], "amount": rs(r["v"])} for r in rows]
    return _item("grn", "Purchase", "Goods received without a purchase bill", "Make the purchase invoice for each GRN with the real rate.", out, ["grnlist", "open"], badge=None)


def w_unpurchased(db, u, P):
    if "purchase" not in P or not _has(db, "short_sale"):
        return None
    try:
        from . import ext13
        rows = _cached(db, "unpurchased", lambda: ext13.unpurchased(db))
    except Exception:
        return None
    bills = {}
    for r in rows:
        if r.get("kind") != "No stock":
            continue
        b = bills.setdefault(r["bill"], {"ref": r["bill"], "title": "%s  %s" % (r["bill"], _dmy(r["date"])), "items": [], "by": r.get("by", ""), "amount": 0})
        b["items"].append("%s x %s" % (r["item"], r["qty"])); b["amount"] = round(b["amount"] + (r.get("sale") or 0), 2)
    out = []
    for b in bills.values():
        b["sub"] = "Sold with no stock: " + "; ".join(b.pop("items")[:4]) + ". Enter the purchase bill of these goods."
        out.append(b)
    return _item("unpurchased", "Purchase", "Goods sold before their purchase bill", "The goods were sold but their purchase is not entered yet. Enter the purchase invoice.",
                 out, ["unpurchased", ""] if "reports" in P else ["doc", "PI"])


def w_po_late(db, u, P):
    if not ({"purchase", "grn"} & P) or not _has(db, "purchase_order"):
        return None
    try:
        from . import ext11
    except Exception:
        return None
    td = _today()
    late, coming = [], []
    for p in db.execute("SELECT o.*, v.name vn FROM purchase_order o JOIN party v ON v.id=o.party_id WHERE o.status='open' ORDER BY o.odate, o.id").fetchall():
        st = ext11.po_status(db, p)
        if st not in ("Pending", "Partially Received"):
            continue
        row = {"ref": p["number"], "title": "%s  %s" % (p["number"], p["vn"]), "sub": st + (", to come by " + _dmy(p["deliver_by"]) if p["deliver_by"] else ""),
               "by": p["created_by"], "when": _dmy(p["odate"])}
        (late if p["deliver_by"] and p["deliver_by"] < td else coming).append(row)
    out = []
    if "purchase" in P:
        out.append(_item("po_late", "Purchase", "Purchase orders late (goods not received by the date)", "Call the vendor, or close the order if the goods will not come.",
                         late, ["polist", ""]))
    if "grn" in P:
        out.append(_item("po_coming", "Stock", "Goods still to come on purchase orders", "When the vehicle arrives, receive the goods against the P.O.",
                         late + coming, ["polist", "receive"], soft=True, badge=None))
    return out


def w_reorder(db, u, P):
    if "purchase" not in P:
        return None
    rows = db.execute("SELECT it.id, it.name, it.brand, it.weight_kg, it.unit, it.reorder_level, COALESCE(SUM(m.qty),0) q FROM item it "
                      "LEFT JOIN stock_move m ON m.item_id=it.id WHERE it.active=1 AND it.reorder_level>0 GROUP BY it.id HAVING q<=it.reorder_level ORDER BY it.name").fetchall()
    out = [{"ref": str(r["id"]), "title": ("%s %s" % (r["name"], r["brand"] or "")).strip() + (" %s kg" % r["weight_kg"] if r["weight_kg"] else ""),
            "sub": "In stock %s %s, order when it reaches %s" % (qn(r["q"]), r["unit"] or "", qn(r["reorder_level"]))} for r in rows]
    return _item("reorder", "Stock", "Items at or below the reorder level", "Order these items from the vendor.", out, ["stock", ""])


def w_trips(db, u, P):
    if "post" not in P or not _has(db, "trip"):
        return None
    allt = "approve" in P
    rows = db.execute("SELECT t.*, v.name vn, m.name mn, (SELECT COUNT(*) FROM trip_line WHERE trip_id=t.id) nl FROM trip t LEFT JOIN party v ON v.id=t.vehicle_id "
                      "LEFT JOIN party m ON m.id=t.mill_id WHERE t.status='draft'" + ("" if allt else " AND t.created_by=?") + " ORDER BY t.tdate, t.id",
                      () if allt else (u["username"],)).fetchall()
    out = [{"ref": r["number"], "title": "%s  %s" % (r["number"], _dmy(r["tdate"])), "go": ["trip", str(r["id"])], "by": r["created_by"],
            "sub": "%s, %s" % (r["mn"] or "no mill", r["vn"] or "no vehicle") + ("" if r["nl"] else " - empty draft: post it or delete it")} for r in rows]
    return _item("trips", "Mill trips", "Mill trips not posted (drafts)", "Finish and post each trip, or delete a draft that is not needed.", out, ["trips", ""])


def w_chalans(db, u, P):
    if "post" not in P:
        return None
    rows = db.execute("SELECT c.*, p.name pn FROM chalan c JOIN party p ON p.id=c.party_id WHERE c.status='open' ORDER BY c.cdate, c.id").fetchall()
    out = [{"ref": r["number"], "title": "%s  %s" % (r["number"], r["pn"]), "sub": "Goods delivered " + _dmy(r["cdate"]) + ": make the sale bill", "by": r["created_by"]}
           for r in rows]
    return _item("chalans", "Sales", "Delivery chalans without a sale bill", "Make the sale invoice for each chalan.", out, ["chlist", ""])


def w_pdc(db, u, P):
    if "post" not in P or not _has(db, "pdc"):
        return None
    try:
        from . import pdc as PDC
        rows = PDC.listing(db, _today(), "open")
    except Exception:
        return None
    now, soon = [], []
    for r in rows:
        line = {"ref": str(r["id"]), "title": "Cheque %s %s %s" % (r["cheque_no"], "from" if r["kind"] == "received" else "to", r["party"]),
                "sub": ("Overdue since " if r["days"] < 0 else "Due today " if r["days"] == 0 else "Due on ") + _dmy(r["cheque_date"]) +
                       (", %s" % r["bank"] if r["bank"] else "") + (" - deposit it / mark realised" if r["kind"] == "received" else " - keep the money in the bank"),
                "amount": r["amount"], "warn": "late" if r["days"] < 0 else ""}
        if r["days"] <= 0:
            now.append(line)
        elif r["days"] <= 7:
            soon.append(line)
    return [_item("pdc", "Accounts", "Cheques due today or overdue", "Deposit received cheques and mark them realised or bounced.", now, ["pdc", ""]),
            _item("pdc_soon", "Accounts", "Cheques due in the next 7 days", "Get ready for these cheques.", soon, ["pdc", ""], soft=True, badge=None)]


def _overdue(db, kind):
    from . import bills as B
    td = dt.date.today()
    out = []
    for p in db.execute("SELECT * FROM party WHERE kind=? AND active=1 AND account_id IS NOT NULL ORDER BY name", (kind,)).fetchall():
        bl, adv = B.open_items(db, p)
        due = [b for b in bl if b["open"] > 0 and dt.date.fromisoformat(b["due_date"]) <= td - dt.timedelta(days=(1 if kind == "customer" else 0))]
        if not due:
            continue
        late = max((td - dt.date.fromisoformat(b["due_date"])).days for b in due)
        out.append({"ref": str(p["id"]), "title": p["name"] + (" (" + p["phone"] + ")" if p["phone"] else ""), "amount": rs(sum(b["open"] for b in due)),
                    "sub": "%d bill%s %s, oldest %s" % (len(due), "" if len(due) == 1 else "s", "past the credit days" if kind == "customer" else "due",
                                                        ("%d days late" % late) if late else "due today")})
    out.sort(key=lambda x: -x["amount"])
    return out


def _sup_all(db):
    """v17px13: every supplier we owe, with the part due now and the next due date (Manesh, 10-11-2026: a regular supplier
    account did not show, only the bills already due did)."""
    from . import bills as B
    td = dt.date.today()
    out = []
    for p in db.execute("SELECT * FROM party WHERE kind='supplier' AND active=1 AND account_id IS NOT NULL ORDER BY name").fetchall():
        bl, adv = B.open_items(db, p)
        tot = sum(b["open"] for b in bl) - adv
        if tot <= 0:
            continue
        due = sum(b["open"] for b in bl if b["open"] > 0 and dt.date.fromisoformat(b["due_date"]) <= td)
        nxt = min((b["due_date"] for b in bl if b["open"] > 0 and dt.date.fromisoformat(b["due_date"]) > td), default=None)
        sub = ("Due now Rs %s" % format(rs(min(due, tot)), ",.0f")) if due > 0 else "Nothing due yet"
        if nxt:
            sub += " · %s due %s" % ("next" if due > 0 else "first", _dmy(nxt))
        out.append({"ref": str(p["id"]), "title": p["name"] + (" (" + p["phone"] + ")" if p["phone"] else ""), "amount": rs(tot), "sub": sub})
    out.sort(key=lambda x: -x["amount"])
    return out


def w_aging(db, u, P):
    if "reports" not in P:
        return None
    cust = _cached(db, "od_customer", lambda: _overdue(db, "customer"))
    sup = _cached(db, "od_supplier", lambda: _overdue(db, "supplier"))
    out = [_item("sale_overdue", "Accounts", "Customers with bills past the credit days", "Call them and collect the payment.", cust, ["aging", "customer"],
                 amount=round(sum(x["amount"] for x in cust), 2)),
           _item("pay_due", "Accounts", "Supplier bills due today or overdue", "Plan the payment of these bills.", sup, ["aging", "supplier"],
                 amount=round(sum(x["amount"] for x in sup), 2))]
    try:
        allsup = _cached(db, "sup_all", lambda: _sup_all(db))
        out.append(_item("sup_all", "Accounts", "Supplier balances (all: due and not yet due)",
                         "The full balance we owe each supplier. The list above shows only the bills already due.", allsup, ["aging", "supplier"],
                         soft=True, amount=round(sum(x["amount"] for x in allsup), 2)))
    except Exception:
        pass
    return out


def _udhaar(db):
    from . import ext12 as X
    days = int(setting(db, "pos_credit_days", "2") or 0)
    out = []
    td = dt.date.today()
    for i in X.counter_customer_ids(db):
        p = db.execute("SELECT * FROM party WHERE id=? AND active=1", (i,)).fetchone()
        if not p:
            continue
        c = X._cust(db, p, td)
        lim = c["credit_days"] or days
        if c["owes"] > 0 and c["days"] > lim:
            out.append({"ref": str(p["id"]), "title": c["name"] + (" (" + c["phone"] + ")" if c["phone"] else ""), "amount": c["owes"],
                        "sub": "On credit since %s (%d days), should pay within %d days" % (_dmy(c["oldest"]), c["days"], lim)})
    out.sort(key=lambda x: -x["amount"])
    return out


def w_udhaar(db, u, P):
    if "pos" not in P or not _has(db, "pos_customer"):
        return None
    try:
        rows = _cached(db, "udhaar", lambda: _udhaar(db))
    except Exception:
        return None
    return _item("udhaar", "Counter", "Counter credit to collect (late)", "Collect the cash from these customers (POS: F3 Credit).", rows,
                 ["posudhaar", ""] if "reports" in P else ["pos", ""], amount=round(sum(x["amount"] for x in rows), 2))


def w_close(db, u, P):
    if "pos" not in P or not _has(db, "counter_cash"):
        return None
    try:
        from . import ext12 as X
        s = X.cash_summary(db, u["username"], _today())
    except Exception:
        return None
    if not (s.get("expected") or 0) > 0:
        return None
    late = dt.datetime.now().hour >= int(setting(db, "work_close_hour", "20") or 20)
    row = {"ref": _today(), "title": "Cash in your drawer now", "sub": "At the end of the day count the notes and close the counter (POS: F6 counter cash).",
           "amount": s["expected"]}
    return _item("close", "Counter", "Close today's counter", "Count the cash and close the counter before you go home.", [row], ["pos", ""],
                 soft=not late, badge=["pos", ""] if late else None)


def w_audit(db, u, P):
    if "audit" not in P:
        return None
    try:
        from . import smartaudit as SA
        frm = (dt.date.today() - dt.timedelta(days=6)).isoformat()
        res = _cached(db, "audit7", lambda: SA.run(db, frm, _today()))
    except Exception:
        return None
    hide = _hidden(db, u["username"], "audit_high")
    out = []
    for f in res.get("findings", []):
        if f.get("level") != "high":
            continue
        ref = hashlib.sha1((f["check"] + "|" + (f.get("ref") or "") + "|" + f["detail"]).encode()).hexdigest()[:16]
        if ref in hide:
            continue
        out.append({"ref": ref, "title": f["check"], "sub": f["detail"], "by": f.get("by") or "", "when": _dmy(f.get("date"))})
    return _item("audit_high", "Supervision", "Smart audit: serious warnings (last 7 days)", "Check each one. If it is fine, press Hide.", out, ["smartaudit", ""])


SOURCES = [w_tasks, w_approvals, w_pwreq, w_rejected, w_waiting, w_millpu, w_grn, w_unpurchased, w_po_late, w_trips, w_chalans, w_pdc, w_aging,
           w_udhaar, w_close, w_reorder, w_audit]


def compute(db, user):
    P = _perms(user)
    skip = ROLE_SKIP.get(user.get("role"), set())
    items = []
    for fn in SOURCES:
        try:
            r = fn(db, user, P)
        except Exception as e:                         # one kind failing never hides the rest
            import sys
            sys.stderr.write("v12g %s failed: %r\n" % (fn.__name__, e))
            continue
        for it in (r if isinstance(r, list) else [r]):
            if it and it["n"] and it["key"] not in skip:
                items.append(it)
    items.sort(key=lambda it: (it["soft"], AREAS.index(it["area"]) if it["area"] in AREAS else 99))
    return items


def _badges(items):
    out = {}
    for it in items:
        if it["soft"] or not it.get("badge") or it["badge"][0] in ("fn", "mywork"):
            continue
        k = it["badge"][0] + "_" + (it["badge"][1] or "")
        out[k] = out.get(k, 0) + it["n"]
    return out


def _link(s):
    if not s:
        return None
    if isinstance(s, (list, tuple)):
        v = [str(x or "")[:40] for x in s[:2]]
        return v if v and v[0] else None
    try:
        v = json.loads(s)
        return v if isinstance(v, list) and v else None
    except Exception:
        a, _, b = str(s).partition("|")
        return [a, b] if a else None


def notify(db, to_user, kind, title, body="", link=None, from_user="", task=0, due="", msg_id=None):
    cur = db.execute("INSERT INTO notice(msg_id,to_user,from_user,kind,title,body,link,task,due) VALUES(?,?,?,?,?,?,?,?,?)",
                     (msg_id, to_user, from_user or "", kind, (title or "")[:160], (body or "")[:1200], json.dumps(link) if link else "", 1 if task else 0, due or ""))
    return cur.lastrowid


def _diff(db, user, items):
    """A notification for every kind of work whose count went up since the user last looked (also while the user was away)."""
    name = user["username"]
    seen = {r[0]: r[1] for r in db.execute("SELECT key, n FROM work_seen WHERE username=?", (name,))}
    first = not seen
    now = {it["key"]: it for it in items if not it["soft"]}
    changed = False
    for k, it in now.items():
        old = seen.get(k, 0)
        if not first and k not in NO_NOTICE and it["n"] > old:
            more = it["n"] - old
            notify(db, name, "work", it["label"], "%d new. %d now in your work." % (more, it["n"]) if it["n"] != more else "%d waiting for you." % it["n"],
                   it["go"])
        if seen.get(k) != it["n"]:
            db.execute("INSERT OR REPLACE INTO work_seen(username,key,n) VALUES(?,?,?)", (name, k, it["n"])); changed = True
    for k, n in seen.items():
        if k not in now and k != "_init" and n:
            db.execute("UPDATE work_seen SET n=0 WHERE username=? AND key=?", (name, k)); changed = True
    if first:
        db.execute("INSERT OR REPLACE INTO work_seen(username,key,n) VALUES(?,?,1)", (name, "_init")); changed = True
    if changed:
        db.commit()


def _notice_row(r):
    return {"id": r["id"], "when": local_ts(r["created_at"])[:16], "from": r["from_user"] or "", "kind": r["kind"], "title": r["title"], "body": r["body"] or "",
            "go": _link(r["link"]), "task": bool(r["task"]), "due": r["due"] or "", "done_at": r["done_at"] or "", "done_note": r["done_note"] or "",
            "read": bool(r["read_at"])}


def _public(it, rows=True):
    d = {k: it[k] for k in ("key", "area", "label", "hint", "n", "go", "soft", "amount", "dismiss")}
    if rows:
        d["rows"] = it["rows"]
    return d


# ---------------------------------------------------------------- API
def api_summary(ctx):
    db, u = _db(), ctx["user"]
    items = compute(db, u)
    _diff(db, u, items)
    try:
        since = int(_q(ctx, "since") or 0)
    except ValueError:
        since = 0
    unread = db.execute("SELECT COUNT(*) FROM notice WHERE to_user=? AND read_at=''", (u["username"],)).fetchone()[0]
    last = db.execute("SELECT COALESCE(MAX(id),0) FROM notice WHERE to_user=?", (u["username"],)).fetchone()[0]
    new = []
    if since:
        new = [_notice_row(r) for r in db.execute("SELECT * FROM notice WHERE to_user=? AND id>? ORDER BY id DESC LIMIT 5", (u["username"], since))]
    recent = [_notice_row(r) for r in db.execute("SELECT * FROM notice WHERE to_user=? ORDER BY id DESC LIMIT 8", (u["username"],))]
    hard = [it for it in items if not it["soft"]]
    return {"total": sum(it["n"] for it in hard), "items": [_public(it, False) for it in items], "badges": _badges(items),
            "unread": unread, "last_id": last, "new": new, "recent": recent, "at": dt.datetime.now().strftime("%H:%M")}


def api_work(ctx):
    db, u = _db(), ctx["user"]
    items = compute(db, u)
    hard = [it for it in items if not it["soft"]]
    return {"user": u["username"], "role": u["role"], "total": sum(it["n"] for it in hard), "items": [_public(it) for it in items],
            "areas": AREAS, "badges": _badges(items), "now": dt.datetime.now().strftime("%d-%m-%Y %H:%M")}


def api_dismiss(ctx):
    db, u, b = _db(), ctx["user"], ctx["body"] or {}
    key, ref = str(b.get("key") or ""), str(b.get("ref") or "")[:80]
    if key not in DISMISS or not ref:
        raise ErpError("This line cannot be hidden")
    db.execute("INSERT OR REPLACE INTO work_done(username,key,ref) VALUES(?,?,?)", (u["username"], key, ref)); db.commit()
    return {"ok": True}


def api_notices(ctx):
    db, u = _db(), ctx["user"]
    rows = db.execute("SELECT * FROM notice WHERE to_user=? ORDER BY id DESC LIMIT 150", (u["username"],)).fetchall()
    return {"rows": [_notice_row(r) for r in rows], "unread": sum(1 for r in rows if not r["read_at"])}


def api_read(ctx):
    db, u, b = _db(), ctx["user"], ctx["body"] or {}
    if b.get("all"):
        db.execute("UPDATE notice SET read_at=? WHERE to_user=? AND read_at=''", (_now(), u["username"]))
    else:
        ids = [int(x) for x in (b.get("ids") or []) if str(x).isdigit()][:200]
        for i in ids:
            db.execute("UPDATE notice SET read_at=? WHERE id=? AND to_user=? AND read_at=''", (_now(), i, u["username"]))
    db.commit()
    return {"ok": True, "unread": db.execute("SELECT COUNT(*) FROM notice WHERE to_user=? AND read_at=''", (u["username"],)).fetchone()[0]}


def _recipients(db, me, to):
    to = str(to or "").strip()
    users = db.execute("SELECT username, role, full_name FROM user WHERE active=1 ORDER BY username").fetchall()
    if to == "all":
        return [r["username"] for r in users if r["username"] != me], "Everyone"
    if to.startswith("role:"):
        role = to[5:]
        return [r["username"] for r in users if r["role"] == role and r["username"] != me], "Every " + role
    if to.startswith("user:"):
        name = to[5:].strip().lower()
        if not any(r["username"] == name for r in users):
            raise ErpError("This user is not found or is locked")
        return [name], name
    raise ErpError("Choose who gets it")


def api_send(ctx):
    db, u, b = _db(), ctx["user"], ctx["body"] or {}
    title = str(b.get("title") or "").strip()
    if not title:
        raise ErpError("Write what has to be done")
    if len(title) > 150:
        raise ErpError("Keep the title short (150 letters); write the rest in the details")
    body = str(b.get("body") or "").strip()[:1200]
    due = str(b.get("due") or "").strip()[:10]
    if due:
        try:
            dt.date.fromisoformat(due)
        except ValueError:
            raise ErpError("Choose a valid date")
    link = _link(b.get("link") or "")
    names, desc = _recipients(db, u["username"], b.get("to"))
    if not names:
        raise ErpError("Nobody to send to")
    task = 1 if b.get("task") else 0
    mid = None
    for n in names:
        i = notify(db, n, "task" if task else "note", title, body, link, u["username"], task, due, mid)
        if mid is None:
            mid = i
            db.execute("UPDATE notice SET msg_id=? WHERE id=?", (mid, i))
    from .db import audit
    audit(db, u["username"], "notice.send", "%s to %s: %s" % ("task" if task else "note", desc, title[:80]))
    db.commit()
    return {"ok": True, "sent": len(names), "to": names, "msg_id": mid}


def api_done(ctx):
    db, u, b = _db(), ctx["user"], ctx["body"] or {}
    r = db.execute("SELECT * FROM notice WHERE id=? AND to_user=?", (int(ctx["m"].group(1)), u["username"])).fetchone()
    if not r or not r["task"]:
        raise ErpError("Task not found")
    if r["done_at"]:
        raise ErpError("This task is already done")
    note = str(b.get("note") or "").strip()[:300]
    db.execute("UPDATE notice SET done_at=?, done_note=?, read_at=CASE WHEN read_at='' THEN ? ELSE read_at END WHERE id=?", (_now(), note, _now(), r["id"]))
    if r["from_user"] and r["from_user"] != u["username"]:
        notify(db, r["from_user"], "done", "%s finished: %s" % (u["username"], r["title"]), note or "Marked as done.", ["mywork", "send"], u["username"])
    db.commit()
    return {"ok": True}


def api_sent(ctx):
    db, u = _db(), ctx["user"]
    rows = db.execute("SELECT * FROM notice WHERE from_user=? AND kind IN ('note','task') AND msg_id IN "
                      "(SELECT DISTINCT msg_id FROM notice WHERE from_user=? AND kind IN ('note','task') ORDER BY msg_id DESC LIMIT 40) ORDER BY msg_id DESC, to_user",
                      (u["username"], u["username"])).fetchall()
    msgs = {}
    for r in rows:
        m = msgs.get(r["msg_id"])
        if not m:
            m = msgs[r["msg_id"]] = {"msg_id": r["msg_id"], "when": local_ts(r["created_at"])[:16], "title": r["title"], "body": r["body"] or "",
                                     "task": bool(r["task"]), "due": r["due"] or "", "go": _link(r["link"]), "to": []}
        m["to"].append({"user": r["to_user"], "read": bool(r["read_at"]), "done_at": (r["done_at"] or "")[:16], "done_note": r["done_note"] or ""})
    out = sorted(msgs.values(), key=lambda m: -(m["msg_id"] or 0))
    return {"rows": out}


def api_team(ctx):
    db = _db()
    out = []
    for r in db.execute("SELECT username, role, full_name FROM user WHERE active=1 ORDER BY username").fetchall():
        u = {"username": r["username"], "role": r["role"], "full_name": r["full_name"] or ""}
        items = compute(db, u)
        hard = [it for it in items if not it["soft"]]
        out.append({"user": u["username"], "role": u["role"], "full_name": u["full_name"], "total": sum(it["n"] for it in hard),
                    "items": [{"label": it["label"], "n": it["n"], "area": it["area"]} for it in hard],
                    "open_tasks": db.execute("SELECT COUNT(*) FROM notice WHERE to_user=? AND task=1 AND done_at=''", (u["username"],)).fetchone()[0],
                    "unread": db.execute("SELECT COUNT(*) FROM notice WHERE to_user=? AND read_at=''", (u["username"],)).fetchone()[0]})
    out.sort(key=lambda x: (-x["total"], x["user"]))
    return {"rows": out, "now": dt.datetime.now().strftime("%d-%m-%Y %H:%M")}


def api_people(ctx):
    db = _db()
    users = [{"username": r["username"], "role": r["role"], "full_name": r["full_name"] or ""}
             for r in db.execute("SELECT username, role, full_name FROM user WHERE active=1 ORDER BY username")]
    return {"users": users, "roles": sorted({u["role"] for u in users})}


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


# ---------------------------------------------------------------- the maker hears about approve / reject
def _mark_wrap(orig):
    def mark(db, pid, status, by, note="", result=None):
        r = orig(db, pid, status, by, note, result)
        try:
            if status in ("approved", "rejected"):
                p = AP.get(db, pid)
                if p["created_by"] and p["created_by"] != by:
                    if status == "approved":
                        notify(db, p["created_by"], "approval", "Approved: %s %s" % (p["number"], p["label"] or ""),
                               "%s approved it. It is now posted." % by, ["myentries", ""], by)
                    else:
                        notify(db, p["created_by"], "approval", "Rejected: %s %s" % (p["number"], p["label"] or ""),
                               "%s rejected it: %s. Enter it again correctly." % (by, note or "no reason given"), ["myentries", ""], by)
                    db.commit()
        except Exception:
            pass
        return r
    mark._v12g = True
    return mark


def install(g):
    if g.get("_v12g_installed"):
        return
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    if not getattr(AP.mark, "_v12g", False):
        AP.mark = _mark_wrap(AP.mark)
    route = g["route"]
    route("GET", "/api/work/summary", "any")(api_summary)
    route("GET", "/api/work", "any")(api_work)
    route("POST", "/api/work/dismiss", "any")(api_dismiss)
    route("GET", "/api/work/team", "users")(api_team)
    route("GET", "/api/notices", "any")(api_notices)
    route("POST", "/api/notices/read", "any")(api_read)
    route("POST", "/api/notices/send", "approve")(api_send)
    route("GET", "/api/notices/sent", "approve")(api_sent)
    route("GET", "/api/notices/people", "approve")(api_people)
    route("POST", "/api/notices/(\\d+)/done", "any")(api_done)
    g["_v12g_installed"] = True
