"""v15w: counter (POS) profit, item by item, and the profit that is not real.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

- Profit detail (POS menu): for a day or a period, a counter and a cashier - each item sold at the counters with its qty, sale,
  cost, profit and margin, after the counter returns. Items are marked:
    no cost  - sold while the ERP has no purchase cost for it (cost 0): the whole sale would show as profit, so it is kept out of
               the profit and shown apart until its purchase / opening stock is entered;
    loss     - its profit is below zero (the bills sold below cost are counted too);
    return   - only returned in these days (its sale was before);
    high     - margin above 30%: usually a wrong purchase price (per piece / per carton) - check it;
    low      - margin under 2%.
  An item opens to its bills (bill no, time, cashier, qty, rate, cost, profit), so a wrong line is found at once.
- Counter summary: "Profit on these bills" counts only the lines with a cost; the sale without a cost is shown apart."""
import datetime as dt

from .db import ErpError, rs, qn

_G = {}
HIGH, LOW = 30.0, 2.0
COUNTERS = {"retail": "Retail counter", "wholesale": "Wholesale counter"}


def _db():
    return _G["DB"]


def _date(s, default=None):
    s = str(s or "").strip()[:10]
    if not s:
        return default
    try:
        return dt.date.fromisoformat(s).isoformat()
    except ValueError:
        raise ErpError("Date must be like 2026-11-01")


def _lines(db, frm, to, counter=None, user=None, item_id=None):
    w, a = ["i.kind_note IN ('POS','POSR')", "i.status='posted'", "i.doc_type IN ('SI','SR')", "i.doc_date BETWEEN ? AND ?"], [frm, to]
    if counter:
        w.append("COALESCE(i.counter,'retail')=?")
        a.append(counter)
    if user:
        w.append("i.created_by=?")
        a.append(user)
    if item_id:
        w.append("l.item_id=?")
        a.append(int(item_id))
    return db.execute(
        "SELECT l.id lid, l.item_id, l.qty, l.net, COALESCE(l.cost,0) cost, l.rate, i.id inv_id, i.number, i.doc_type, i.doc_date, "
        "COALESCE(i.created_at,'') created_at, COALESCE(i.created_by,'') created_by, COALESCE(i.counter,'retail') counter, "
        "it.name, COALESCE(it.brand,'') brand, it.weight_kg, it.unit FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
        "JOIN item it ON it.id=l.item_id WHERE " + " AND ".join(w) + " ORDER BY i.created_at, l.id", a).fetchall()


def _label(r):
    return (("%s %s" % (r["name"], r["brand"])).strip() + (" %g kg" % r["weight_kg"] if r["weight_kg"] else ""))


def _status(x):
    if x["sale"] < 0:
        return "return"
    if x["sale_known"] == 0 and x["sale_nocost"]:
        return "nocost"
    if x["profit"] < 0:
        return "loss"
    if x["sale_nocost"]:
        return "nocost"
    if x["margin"] is not None and x["margin"] > HIGH:
        return "high"
    if x["margin"] is not None and x["margin"] < LOW:
        return "low"
    return "ok"


def profit(db, frm, to, counter=None, user=None):
    """Item-wise counter profit. Money in paisa inside, rupees out. Returns are taken off (qty, sale and cost)."""
    items, T = {}, {"sale": 0, "cost": 0, "sale_known": 0, "sale_nocost": 0, "lines": 0, "lines_nocost": 0, "loss": 0, "bills": set(),
                    "ret_sale": 0, "ret_profit": 0}
    for r in _lines(db, frm, to, counter, user):
        sg = -1 if r["doc_type"] == "SR" else 1
        x = items.setdefault(r["item_id"], {"item_id": r["item_id"], "item": _label(r), "unit": r["unit"] or "", "qty": 0, "qty_known": 0,
                                            "sale": 0, "sale_known": 0, "cost": 0, "sale_nocost": 0, "lines": 0, "loss_lines": 0, "bills": set()})
        q, n, c = sg * (r["qty"] or 0), sg * (r["net"] or 0), sg * (r["cost"] or 0)
        x["qty"] += q
        x["sale"] += n
        x["lines"] += 1
        x["bills"].add(r["inv_id"])
        T["sale"] += n
        T["lines"] += 1
        if sg < 0:
            T["ret_sale"] += n
        T["bills"].add(r["inv_id"])
        if (r["cost"] or 0) > 0:
            x["qty_known"] += q
            x["sale_known"] += n
            x["cost"] += c
            T["sale_known"] += n
            T["cost"] += c
            if r["doc_type"] == "SI" and (r["net"] or 0) < r["cost"]:
                x["loss_lines"] += 1
                T["loss"] += (r["net"] or 0) - r["cost"]
            if sg < 0:
                T["ret_profit"] += n - c
        else:
            x["sale_nocost"] += n
            T["sale_nocost"] += n
            T["lines_nocost"] += 1
    rows = []
    for x in items.values():
        p = x["sale_known"] - x["cost"]
        x["profit"] = p
        x["margin"] = round(p * 100.0 / x["sale_known"], 1) if x["sale_known"] else None
        st = _status(x)
        rows.append({"item_id": x["item_id"], "item": x["item"], "unit": x["unit"], "qty": qn(x["qty"]), "bills": len(x["bills"]),
                     "sale": rs(x["sale"]), "sale_known": rs(x["sale_known"]), "cost": rs(x["cost"]), "profit": rs(p), "margin": x["margin"],
                     "rate": rs(x["sale"] * 1000 // x["qty"]) if x["qty"] else None,
                     "cost_rate": rs(x["cost"] * 1000 // x["qty_known"]) if x["qty_known"] else None,
                     "sale_nocost": rs(x["sale_nocost"]), "loss_lines": x["loss_lines"], "status": st})
    rows.sort(key=lambda r: -r["profit"])
    cnt = {}
    for r in rows:
        cnt[r["status"]] = cnt.get(r["status"], 0) + 1
    pk = T["sale_known"] - T["cost"]
    users = [r[0] for r in db.execute("SELECT DISTINCT created_by FROM invoice WHERE kind_note IN ('POS','POSR') AND status='posted' "
                                      "AND doc_date BETWEEN ? AND ? AND COALESCE(created_by,'')<>'' ORDER BY 1", (frm, to))]
    return {"from": frm, "to": to, "counter": counter or "", "user": user or "", "users": users, "rows": rows, "counts": cnt,
            "high_pct": HIGH, "low_pct": LOW,
            "totals": {"items": len(rows), "bills": len(T["bills"]), "lines": T["lines"], "sale": rs(T["sale"]), "sale_known": rs(T["sale_known"]),
                       "cost": rs(T["cost"]), "profit": rs(pk), "margin": round(pk * 100.0 / T["sale_known"], 1) if T["sale_known"] else None,
                       "sale_nocost": rs(T["sale_nocost"]), "lines_nocost": T["lines_nocost"], "items_nocost": sum(1 for r in rows if r["sale_nocost"]),
                       "loss": rs(T["loss"]), "items_loss": sum(1 for r in rows if r["loss_lines"]), "items_high": cnt.get("high", 0),
                       "ret_sale": rs(T["ret_sale"]), "ret_profit": rs(T["ret_profit"]),
                       "profit_old": rs(T["sale"] - T["cost"])}}


def item_bills(db, item_id, frm, to, counter=None, user=None):
    out = []
    for r in _lines(db, frm, to, counter, user, item_id):
        sg = -1 if r["doc_type"] == "SR" else 1
        known = (r["cost"] or 0) > 0
        out.append({"bill": r["number"], "invoice_id": r["inv_id"], "kind": "Return" if r["doc_type"] == "SR" else "Sale",
                    "date": r["doc_date"], "time": r["created_at"][11:16], "by": r["created_by"], "counter": COUNTERS.get(r["counter"], r["counter"]),
                    "qty": qn(sg * (r["qty"] or 0)), "rate": rs(r["net"] * 1000 // r["qty"]) if r["qty"] else None,
                    "cost_rate": rs(r["cost"] * 1000 // r["qty"]) if known and r["qty"] else None,
                    "sale": rs(sg * (r["net"] or 0)), "cost": rs(sg * r["cost"]) if known else None,
                    "profit": rs(sg * ((r["net"] or 0) - r["cost"])) if known else None,
                    "flag": "nocost" if not known else ("loss" if r["doc_type"] == "SI" and (r["net"] or 0) < r["cost"] else "")})
    return {"item_id": int(item_id), "rows": out}


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    v = (v[0] if isinstance(v, list) and v else v) or ""
    return str(v).strip()


def _range(ctx):
    today = dt.date.today().isoformat()
    frm = _date(_q(ctx, "from"), today)
    to = _date(_q(ctx, "to"), frm if _q(ctx, "from") else today)
    if frm > to:
        frm, to = to, frm
    c = _q(ctx, "counter")
    if c and c not in COUNTERS:
        raise ErpError("Counter must be retail or wholesale")
    return frm, to, c or None, _q(ctx, "user") or None


def api_profit(ctx):
    frm, to, c, u = _range(ctx)
    return profit(_db(), frm, to, c, u)


def api_item(ctx):
    frm, to, c, u = _range(ctx)
    try:
        iid = int(_q(ctx, "item_id"))
    except ValueError:
        raise ErpError("Choose the item")
    return item_bills(_db(), iid, frm, to, c, u)


def _summary_wrap(fn):
    """Counter summary: profit only from lines with a cost; the sale without a cost apart."""
    def w(ctx):
        res = fn(ctx)
        if not (isinstance(res, dict) and "profit" in res and res.get("date")):
            return res
        db = _db()
        a = [res["date"]]
        where = "i.kind_note='POS' AND i.status='posted' AND i.doc_date=?"
        if res.get("mine"):
            where += " AND i.created_by=?"
            a.append(ctx["user"]["username"])
        r = db.execute("SELECT COALESCE(SUM(CASE WHEN COALESCE(l.cost,0)>0 THEN l.net-l.cost ELSE 0 END),0), "
                       "COALESCE(SUM(CASE WHEN COALESCE(l.cost,0)>0 THEN 0 ELSE l.net END),0), "
                       "COUNT(DISTINCT CASE WHEN COALESCE(l.cost,0)>0 THEN NULL ELSE l.item_id END), "
                       "COALESCE(SUM(CASE WHEN COALESCE(l.cost,0)>0 AND l.net<l.cost THEN l.net-l.cost ELSE 0 END),0) "
                       "FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE " + where, a).fetchone()
        res = dict(res)
        res["profit_old"] = res["profit"]
        res["profit"] = rs(r[0])
        res["sale_nocost"] = rs(r[1])
        res["items_nocost"] = r[2]
        res["loss"] = rs(r[3])
        return res
    w._v15w = True
    return w


def install(g):
    if g.get("_v15w_posprofit"):
        return
    g["_v15w_posprofit"] = True
    _G["DB"] = g["DB"]
    g["route"]("GET", "/api/posprofit", "reports")(api_profit)
    g["route"]("GET", "/api/posprofit/item", "reports")(api_item)
    from .counters import ui_file
    g["route"]("GET", "/ui/(posprofit\\.js)")(ui_file)
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if mt == "GET" and rx.pattern == "^/api/counter/summary$" and not getattr(fn, "_v15w", False):
            R[i] = (mt, rx, perm, _summary_wrap(fn), appr, lab)
