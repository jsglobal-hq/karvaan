"""v17pw13: item-wise profit (Manesh, 07-11-2026: "gross profit dashboard pe ... select karne se pura data aa jaye, jo item zyada
kamai de raha hai wo top pe aaye, qty value percentage running sab, aur konsi cheezein sirf paisa band kar rahi hain").
GET /api/profit/items?from=&to=&kind=all|pos|bill|trip : for every item sold in the period (sale bills less returns, posted):
qty, sale, cost, profit, margin, share of the profit and running share (best first, class A = the items that make the first 80%
of the profit, B = the next 15%, C = the rest), plus its stock now (qty, value, days of stock at this period's selling speed,
earning per Rs 100 of stock) and the items with stock that did not sell at all. Lines sold before their purchase bill are kept
apart as waiting (their profit is not counted until the purchase bill comes - same as the dashboard), and lines with no cost at
all are counted at no profit.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
from decimal import Decimal

from .db import ErpError, rs, qn

_G = {}


def _cols(db, t):
    try:
        return {r[1] for r in db.execute("PRAGMA table_info(%s)" % t)}
    except Exception:
        return set()


def _label(db, it):
    try:
        from . import inventory as I
        return I._label(it)
    except Exception:
        return ("%s %s" % (it["name"], it["brand"] or "")).strip()


def _d(s, default):
    s = str(s or "").strip()[:10]
    try:
        return dt.date.fromisoformat(s).isoformat()
    except ValueError:
        return default


def items(db, d1, d2, kind="all"):
    ic = _cols(db, "invoice")
    trip = "i.trip_id" if "trip_id" in ic else "NULL"
    kn = "i.kind_note" if "kind_note" in ic else "''"
    rows = db.execute("SELECT l.id lid, l.item_id, l.qty, l.net, l.cost, i.doc_type, " + kn + " kn, " + trip + " trip "
                      "FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE i.status='posted' AND i.doc_type IN ('SI','SR') "
                      "AND i.doc_date BETWEEN ? AND ? AND l.item_id IS NOT NULL", (d1, d2)).fetchall()
    wait = {}
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='short_sale'").fetchone():
        for s in db.execute("SELECT line_id, qty, qty_open FROM short_sale WHERE status='open'").fetchall():
            if s["qty"]:
                wait[s["line_id"]] = Decimal(s["qty_open"] or 0) / Decimal(s["qty"])
    per = {}
    tot = {"sale": 0, "cost": 0, "wait_sale": 0, "wait_profit": 0, "nocost_sale": 0, "lines": 0}
    for r in rows:
        k = "trip" if r["trip"] else ("pos" if (r["kn"] or "") == "POS" else "bill")
        if kind in ("pos", "bill", "trip") and k != kind:
            continue
        sg = -1 if r["doc_type"] == "SR" else 1
        q, net, cost = (r["qty"] or 0) * sg, (r["net"] or 0) * sg, (r["cost"] or 0) * sg
        p = per.setdefault(r["item_id"], {"qty": 0, "sale": 0, "cost": 0, "wq": 0, "ws": 0, "wp": 0, "ns": 0, "bills": 0})
        p["qty"] += q
        p["sale"] += net
        p["cost"] += cost
        p["bills"] += 1
        f = wait.get(r["lid"]) if sg > 0 else None
        if f:
            p["wq"] += int(Decimal(q) * f)
            p["ws"] += int(Decimal(net) * f)
            p["wp"] += int(Decimal(net - cost) * f)
        elif sg > 0 and not cost and net > 0:
            p["ns"] += net
        tot["sale"] += net
        tot["cost"] += cost
        tot["lines"] += 1
    stock = {r[0]: (r[1], r[2]) for r in db.execute("SELECT item_id, COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move GROUP BY item_id")}
    days = max((dt.date.fromisoformat(d2) - dt.date.fromisoformat(d1)).days + 1, 1)
    out = []
    for iid, p in per.items():
        it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
        if not it:
            continue
        gross = p["sale"] - p["cost"]
        conf = gross - p["wp"] - p["ns"]                      # waiting lines and no-cost lines are not counted as earned yet
        sq, sv = stock.get(iid, (0, 0))
        speed = Decimal(p["qty"]) / days if p["qty"] > 0 else Decimal(0)
        out.append({"id": iid, "item": _label(db, it), "unit": it["unit"], "qty": qn(p["qty"]), "sale": rs(p["sale"]), "cost": rs(p["cost"]),
                    "profit": rs(conf), "gross_books": rs(gross), "margin": round(conf * 100.0 / p["sale"], 2) if p["sale"] else None,
                    "waiting_qty": qn(p["wq"]), "waiting_sale": rs(p["ws"]), "waiting_profit": rs(p["wp"]), "nocost_sale": rs(p["ns"]),
                    "stock_qty": qn(sq), "stock_value": rs(sv), "days_stock": (round(float(Decimal(sq) / speed), 1) if speed > 0 and sq > 0 else None),
                    "per100": (round(conf * 100.0 / sv, 2) if sv > 0 else None), "lines": p["bills"], "_c": conf})
        tot["wait_sale"] += p["ws"]
        tot["wait_profit"] += p["wp"]
        tot["nocost_sale"] += p["ns"]
    out.sort(key=lambda x: -x["_c"])
    total_conf = sum(x["_c"] for x in out)
    pos_total = sum(x["_c"] for x in out if x["_c"] > 0)
    run = 0
    for i, x in enumerate(out):
        x["rank"] = i + 1
        x["share"] = round(x["_c"] * 100.0 / pos_total, 2) if pos_total and x["_c"] > 0 else 0
        if x["_c"] > 0:
            run += x["_c"]
        x["running"] = round(run * 100.0 / pos_total, 2) if pos_total else 0
        x["cls"] = "A" if x["_c"] > 0 and (x["running"] <= 80 or x["running"] - x["share"] < 80) else (
            "B" if x["_c"] > 0 and (x["running"] <= 95 or x["running"] - x["share"] < 95) else "C")
        del x["_c"]
    idle = []
    for iid, (sq, sv) in stock.items():
        if iid in per or sq <= 0 or sv <= 0:
            continue
        it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
        if not it or not it["active"]:
            continue
        last = db.execute("SELECT MAX(i.doc_date) FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE l.item_id=? AND i.doc_type='SI' "
                          "AND i.status='posted'", (iid,)).fetchone()[0]
        idle.append({"id": iid, "item": _label(db, it), "unit": it["unit"], "stock_qty": qn(sq), "stock_value": rs(sv), "last_sale": last or ""})
    idle.sort(key=lambda x: -x["stock_value"])
    sv_all = sum(v for q, v in stock.values() if v > 0)
    gross_all = tot["sale"] - tot["cost"]
    a = [x for x in out if x["cls"] == "A"]
    return {"from": d1, "to": d2, "kind": kind, "days": days, "items": out, "idle": idle,
            "total": {"sale": rs(tot["sale"]), "cost": rs(tot["cost"]), "gross_books": rs(gross_all), "waiting_sale": rs(tot["wait_sale"]),
                      "waiting_profit": rs(tot["wait_profit"]), "nocost_sale": rs(tot["nocost_sale"]),
                      "profit": rs(total_conf), "margin": round(total_conf * 100.0 / tot["sale"], 2) if tot["sale"] else None,
                      "items_sold": len(out), "a_items": len(a), "a_share_sale": round(sum(x["sale"] for x in a) * 100.0 / rs(tot["sale"]), 1) if tot["sale"] else 0,
                      "loss_items": sum(1 for x in out if x["profit"] < 0), "stock_value": rs(sv_all),
                      "idle_items": len(idle), "idle_value": round(sum(x["stock_value"] for x in idle), 2), "lines": tot["lines"]}}


def api_items(ctx):
    q = ctx.get("q") or {}
    g = lambda k: (q.get(k) or [""])[0] if isinstance(q.get(k), list) else (q.get(k) or "")
    try:
        from .db import today as _t
        td = _t()
    except Exception:
        td = (dt.datetime.utcnow() + dt.timedelta(hours=5)).date().isoformat()
    d2 = _d(g("to"), td)
    d1 = _d(g("from"), d2[:8] + "01")
    if d1 > d2:
        raise ErpError("From date is after To date")
    k = str(g("kind") or "all").lower()
    return items(_G["g"]["DB"], d1, d2, k if k in ("all", "pos", "bill", "trip") else "all")


def install(g):
    if g.get("_v17pw13_profitview"):
        return
    g["_v17pw13_profitview"] = True
    _G["g"] = g
    g["route"]("GET", "/api/profit/items", "reports")(api_items)
    from .counters import ui_file
    g["route"]("GET", "/ui/(profitview\\.js)")(ui_file)
