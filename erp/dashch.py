"""v18j: dashboard - where the gross profit came from: mill direct trips, the counter (POS) and sale bills, each apart.

Manesh, 20-11-2026: "ye jo daily profit aur gross profit btata hai dashboard pe ispe detail mein btaye mill trip ka alg krke
counter pos ka alg aur direct sale bill ka alg teeno ki detail".

- The same books as the dashboard's gross profit (sales 4100 less cost of goods 5100 / 5800 in the journal), split by the bill
  each entry belongs to:
    Mill direct trip  = the sale bills of mill trips (and their returns)
    Counter (POS)     = counter bills and counter returns
    Sale bills        = every other sale bill and sale return (godown / office)
    Other cost entries = what belongs to no single bill: stock adjustments, the cost settled later for goods sold before their
                        purchase bill, and the dashboard's estimated cost of goods booked with no cost.
  So the four rows add up to the dashboard's sale, cost and gross profit.
- Each row: bills, sale, cost, gross profit, margin, and the part of the sale still waiting for its purchase bill.
- GET /api/dashboard/channels (today and this month, as on the dashboard); /ui/dashch.js draws it under today's figures.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import os
import threading
import time

from .db import rs

_G = {}
SALES = ("4100",)
COGS = ("5100", "5800")
LABEL = {"trip": "Mill direct trip", "pos": "Counter (POS)", "bill": "Sale bills (godown / office)", "adj": "Other cost entries"}
ORDER = ("trip", "pos", "bill", "adj")
_CACHE, _LOCK, TTL = {}, threading.Lock(), 30


def _kind(row):
    """trip / pos / bill for a sale bill or return (row: kind_note, doc_type, ref kind_note)."""
    kn, rk = str(row["kind_note"] or ""), str(row["ref_kind"] or "")
    if kn.startswith("Trip") or rk.startswith("Trip"):
        return "trip"
    if kn in ("POS", "POSR") or rk == "POS":
        return "pos"
    return "bill" if row["doc_type"] in ("SI", "SR") else "adj"


def split(db, frm, to):
    acc = {r[0]: r[1] for r in db.execute("SELECT id, code FROM account WHERE code IN (%s)" % ",".join("?" * len(SALES + COGS)), SALES + COGS)}
    INV = ("SELECT i.id, i.journal_id, i.doc_type, i.kind_note, r.kind_note ref_kind FROM invoice i LEFT JOIN invoice r ON r.id=i.ref_invoice_id ")
    by_j = {r["journal_id"]: r for r in db.execute(INV + "WHERE i.doc_date>=? AND i.doc_date<=? AND i.journal_id IS NOT NULL", (frm, to))}
    by_id = {}

    def inv_j(jid):
        if jid not in by_j:
            by_j[jid] = db.execute(INV + "WHERE i.journal_id=?", (jid,)).fetchone()
        return by_j[jid]

    def inv_id(iid):
        if iid not in by_id:
            by_id[iid] = db.execute(INV + "WHERE i.id=?", (iid,)).fetchone()
        return by_id[iid]

    out = {k: {"key": k, "label": LABEL[k], "bills": 0, "sale": 0, "cost": 0, "waiting_sale": 0} for k in ORDER}
    held_jv, settle_jv = 0, {}
    if acc:
        q = ("SELECT j.id, j.reversal_of, j.ref_type, j.ref_id, l.account_id, SUM(l.debit) d, SUM(l.credit) c FROM journal_line l JOIN journal j ON j.id=l.journal_id "
             "WHERE l.account_id IN (%s) AND j.vdate>=? AND j.vdate<=? GROUP BY j.id, l.account_id" % ",".join("?" * len(acc)))
        for r in db.execute(q, list(acc) + [frm, to]).fetchall():
            code, d, c = acc[r["account_id"]], r["d"] or 0, r["c"] or 0
            rt = str(r["ref_type"] or "")
            if rt == "unrealised" and code not in SALES:          # cost held at the sale value: split below by its bills
                held_jv += d - c
                continue
            if rt == "short_sale" and code not in SALES:          # cost settled later for goods sold before their purchase bill
                settle_jv[r["id"]] = settle_jv.get(r["id"], 0) + d - c
                continue
            row = inv_j(r["reversal_of"] or r["id"])
            if row is None and rt == "invoice" and r["ref_id"]:
                row = inv_id(r["ref_id"])
            k = _kind(row) if row is not None else ("trip" if "trip" in rt.lower() else "adj")
            if code in SALES:
                out[k]["sale"] += c - d
            else:
                out[k]["cost"] += d - c
    for jid, amt in settle_jv.items():                       # each settlement to the bill it belongs to
        given = 0
        for r in db.execute("SELECT st.diff, i.doc_type, i.kind_note, rr.kind_note ref_kind FROM short_settle st JOIN short_sale s ON s.id=st.short_id "
                            "JOIN invoice i ON i.id=s.invoice_id LEFT JOIN invoice rr ON rr.id=i.ref_invoice_id WHERE st.journal_id=?", (jid,)):
            out[_kind(r)]["cost"] += r["diff"] or 0
            given += r["diff"] or 0
        out["adj"]["cost"] += amt - given
    held = 0
    for r in db.execute("SELECT m.doc_id, COALESCE(SUM(m.value),0) v FROM stock_move m WHERE m.doc_type='UNREAL' AND m.mdate>=? AND m.mdate<=? "
                        "GROUP BY m.doc_id", (frm, to)):
        row = inv_id(r["doc_id"])
        k = _kind(row) if row is not None else "adj"
        out[k]["cost"] -= r["v"]
        held -= r["v"]
    out["adj"]["cost"] += held_jv - held
    for r in db.execute("SELECT i.doc_type, i.kind_note, NULL ref_kind, COUNT(*) n FROM invoice i WHERE i.doc_type='SI' AND i.status='posted' "
                        "AND i.doc_date>=? AND i.doc_date<=? GROUP BY i.kind_note", (frm, to)):
        out[_kind(r)]["bills"] += r["n"]
    try:                                                     # the dashboard's "waiting for the purchase bill" and estimated cost
        from . import dash2 as D2
        w = D2.waiting(db, frm, to)
        out["adj"]["cost"] += w["extra"]
        for r in db.execute("SELECT s.qty, s.qty_open, s.net, COALESCE(b.back,0) back, i.doc_type, i.kind_note, NULL ref_kind FROM short_sale s "
                            "JOIN invoice i ON i.id=s.invoice_id LEFT JOIN (SELECT r.ref_invoice_id rid, l.item_id iid, SUM(l.qty) back FROM invoice_line l "
                            "JOIN invoice r ON r.id=l.invoice_id WHERE r.status='posted' AND r.ref_invoice_id IS NOT NULL GROUP BY r.ref_invoice_id, l.item_id) b "
                            "ON b.rid=s.invoice_id AND b.iid=s.item_id "
                            "WHERE s.status='open' AND i.status='posted' AND i.doc_date>=? AND i.doc_date<=?", (frm, to)):
            e = max(0, min(r["qty_open"], r["qty"] - (r["back"] or 0)))     # as the dashboard: less what came back
            if e > 0:
                out[_kind(r)]["waiting_sale"] += D2._part(r["net"], e, r["qty"])
        for r in db.execute("SELECT l.net, i.doc_type, i.kind_note, NULL ref_kind FROM mill_pickup m JOIN invoice i ON i.id=m.invoice_id "
                            "JOIN invoice_line l ON l.invoice_id=i.id WHERE m.status='pending' AND i.status='posted' AND i.doc_date>=? AND i.doc_date<=?",
                            (frm, to)):
            out[_kind(r)]["waiting_sale"] += r["net"] or 0               # mill pickups waiting for the mill rate
    except Exception:
        pass
    rows, tot = [], {"key": "total", "label": "Total", "bills": 0, "sale": 0, "cost": 0, "waiting_sale": 0}
    for k in ORDER:
        x = out[k]
        if k == "adj" and not x["sale"] and not x["cost"]:
            continue
        for f in ("bills", "sale", "cost", "waiting_sale"):
            tot[f] += x[f]
        rows.append(x)
    for x in rows + [tot]:
        x["profit"] = x["sale"] - x["cost"]
        x["margin"] = round(100.0 * x["profit"] / x["sale"], 2) if x["sale"] > 0 else None
        for f in ("sale", "cost", "profit", "waiting_sale"):
            x[f] = rs(x[f])
    return {"from": frm, "to": to, "rows": rows, "total": tot}


def both(db, today):
    from . import dash2 as D2
    with _LOCK:
        hit = _CACHE.get(today)
        if hit and time.time() - hit[0] < TTL:
            return hit[1]
    mf = D2.month_from(db, today)                         # the same month as the dashboard (the books' first day in November)
    res = {"today": split(db, today, today), "month": split(db, mf, today)}
    with _LOCK:
        _CACHE.clear()
        _CACHE[today] = (time.time(), res)
    return res


def api(ctx):
    g = _G["g"]
    day = g["today"]() if callable(g.get("today")) else dt.date.today().isoformat()
    day = day.isoformat() if hasattr(day, "isoformat") else str(day)
    return both(g["DB"], day)


def ui(ctx):
    ctx["ctype"] = "application/javascript; charset=utf-8"
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "dashch.js"), "rb") as f:
        return f.read()


def _page_wrap(orig):
    def page(headers):
        out = orig(headers)
        if isinstance(out, bytes) and b"/ui/live.js" in out and b"/ui/dashch.js" not in out:
            out = out.replace(b"</body>", b'<script src="/ui/dashch.js?v=1.1"></script></body>', 1)
        return out
    page._v18j = True
    return page


def install(g):
    if g.get("_v18j_dashch"):
        return
    g["_v18j_dashch"] = True
    _G["g"] = g
    g["route"]("GET", r"/api/dashboard/channels", "reports")(api)
    g["route"]("GET", r"/ui/(dashch\.js)")(ui)
    from . import jsguard as JG
    if not getattr(JG.page, "_v18j", False):
        JG.page = _page_wrap(JG.page)
