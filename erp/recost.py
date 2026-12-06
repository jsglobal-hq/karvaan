"""v15x: counter bills sold without stock get the item's purchase price as their cost.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

Before v15x a counter sale without stock took the cost of the last stock that came in of any kind - also a customer's return,
which comes back at the sale price (bill without number) or at an old price. Later sales then showed a loss while the counter's
check (purchase price) had let them through. inventory.last_cost now takes only stock bought in, then the audit price.

recost(): the counter bills already saved (sold without stock, and their returns) whose cost is not the item's purchase price
(last purchase / opening, else the stock audit's purchase price) get that price. Like the purchase that settles a sale without
stock (ext13.settle_purchase): the bill line's cost and its sale-without-stock record are changed, the stock value is moved by
a zero-qty stock entry, and one journal voucher today puts the difference between Cost of Goods Sold (5100) and Stock (1410).
Nothing is deleted. Lines with no cost at all (cost 0) are left as they are unless asked (with_zero)."""
from decimal import Decimal, ROUND_HALF_UP

from .db import ErpError, rs, qn, audit

_G = {}
IN_TYPES = ("PI", "TRIP", "GRN", "OPEN")


def _db():
    return _G["DB"]


def purchase_unit(db, iid):
    """(paisa per unit as Decimal, where it came from)."""
    r = db.execute("SELECT qty, value FROM stock_move WHERE item_id=? AND qty>0 AND value>0 AND doc_type IN (%s) ORDER BY mdate DESC, id DESC LIMIT 1"
                   % ",".join("?" * len(IN_TYPES)), (iid,) + IN_TYPES).fetchone()
    if r and r[0]:
        return Decimal(r[1]) * 1000 / Decimal(r[0]), "purchase"
    try:
        from .auditlock import audit_price
        p = audit_price(db, iid)
    except Exception:
        p = 0
    return (Decimal(p), "audit") if p else (Decimal(0), "")


def _part(v, a, b):
    return int((Decimal(v or 0) * Decimal(a) / Decimal(b)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if b else 0


def plan(db, items=None, with_zero=False, frm=None, to=None):
    w, a = ["i.kind_note IN ('POS','POSR')", "i.status='posted'", "i.doc_type IN ('SI','SR')", "l.qty>0"], []
    if frm:
        w.append("i.doc_date>=?"); a.append(frm)
    if to:
        w.append("i.doc_date<=?"); a.append(to)
    if items:
        w.append("l.item_id IN (%s)" % ",".join("?" * len(items))); a += [int(x) for x in items]
    rows = db.execute("SELECT l.id lid, l.item_id, l.qty, l.net, COALESCE(l.cost,0) cost, i.id inv_id, i.number, i.doc_type, i.ref_invoice_id, i.godown_id, "
                      "it.name, it.brand, it.weight_kg FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id JOIN item it ON it.id=l.item_id WHERE "
                      + " AND ".join(w) + " ORDER BY i.doc_date, i.id, l.id", a).fetchall()
    unit, out = {}, []
    for r in rows:
        if r["item_id"] not in unit:
            unit[r["item_id"]] = purchase_unit(db, r["item_id"])
        p, src = unit[r["item_id"]]
        if not p:
            continue
        if r["doc_type"] == "SI":
            sh = db.execute("SELECT id, qty, cost FROM short_sale WHERE line_id=?", (r["lid"],)).fetchone()
            if not sh:
                continue                                          # sold from stock: its cost is the stock's average
        else:
            sh = None
        if not r["cost"] and not with_zero:
            continue
        new = int((p * r["qty"] / 1000).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if abs(new - r["cost"]) <= 1:
            continue
        out.append({"lid": r["lid"], "item_id": r["item_id"], "item": ("%s %s" % (r["name"], r["brand"] or "")).strip() + (" %g kg" % r["weight_kg"] if r["weight_kg"] else ""),
                    "bill": r["number"], "inv_id": r["inv_id"], "kind": r["doc_type"], "godown_id": r["godown_id"], "qty": r["qty"], "old": r["cost"], "new": new,
                    "diff": new - r["cost"], "unit": p, "src": src, "short_id": sh["id"] if sh else None, "short_qty": sh["qty"] if sh else None})
    return out


def recost(db, user, items=None, with_zero=False, dry=True, day=None):
    import datetime as dt
    from . import inventory as I
    from . import acct as A
    lines = plan(db, items, with_zero)
    cogs = sum(x["diff"] if x["kind"] == "SI" else -x["diff"] for x in lines)
    per = {}
    for x in lines:
        y = per.setdefault(x["item_id"], {"item": x["item"], "lines": 0, "bills": set(), "old_unit": set(), "unit": round(float(x["unit"]) / 100, 2), "src": x["src"], "cogs": 0})
        y["lines"] += 1
        y["bills"].add(x["bill"])
        y["old_unit"].add(rs(x["old"] * 1000 // x["qty"]))
        y["cogs"] += x["diff"] if x["kind"] == "SI" else -x["diff"]
    summary = [{"item": y["item"], "lines": y["lines"], "bills": len(y["bills"]), "was": sorted(y["old_unit"]), "now": y["unit"], "from": y["src"],
                "cogs_change": rs(y["cogs"])} for y in sorted(per.values(), key=lambda v: v["cogs"])]
    res = {"ok": True, "dry": dry, "lines": len(lines), "items": len(per), "bills": len({x["bill"] for x in lines}), "cogs_change": rs(cogs), "rows": summary}
    if dry or not lines:
        return res
    day = day or dt.date.today().isoformat()
    try:
        jid = None
        if cogs:
            jl = ([{"account": "5100", "debit": rs(cogs)}, {"account": "1410", "credit": rs(cogs)}] if cogs > 0
                  else [{"account": "1410", "debit": rs(-cogs)}, {"account": "5100", "credit": rs(-cogs)}])
            jid = A.post(db, user, day, "JV", "Counter bills sold without stock: cost put at the purchase price (%d lines, %d bills, %d items). "
                         "Before, the cost came from a customer's return or an old price." % (len(lines), res["bills"], len(per)), jl,
                         ref_type="recost", ref_id=None, commit=False)
        for x in lines:
            db.execute("UPDATE invoice_line SET cost=? WHERE id=?", (x["new"], x["lid"]))
            if x["kind"] == "SI":
                I._move(db, x["item_id"], x["godown_id"], 0, -x["diff"], day, "RECOST", jid or 0, "cost of %s put at the purchase price" % x["bill"])
                if x["short_id"]:
                    db.execute("UPDATE short_sale SET cost=cost+? WHERE id=?", (_part(x["diff"], x["short_qty"], x["qty"]), x["short_id"]))
            else:
                I._move(db, x["item_id"], x["godown_id"], 0, x["diff"], day, "RECOST", jid or 0, "return %s at the purchase price" % x["bill"])
        audit(db, user, "pos.recost", "%d lines, %d bills, %d items: cost of goods sold %s Rs %s (JV %s)" % (
            len(lines), res["bills"], len(per), "+" if cogs > 0 else "-", format(abs(rs(cogs)), ",.2f"),
            db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()[0] if jid else "-"))
        db.commit()
    except Exception:
        db.rollback()
        raise
    res["journal"] = db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()[0] if jid else ""
    return res


def api_recost(ctx):
    b = ctx.get("body") or {}
    items = [int(x) for x in (b.get("items") or [])] or None
    return recost(_db(), ctx["user"]["username"], items, bool(b.get("with_zero")), b.get("dry", True) is not False)


def install(g):
    if g.get("_v15x_recost"):
        return
    g["_v15x_recost"] = True
    _G["DB"] = g["DB"]
    g["route"]("POST", "/api/pos2/recost", "users")(api_recost)
