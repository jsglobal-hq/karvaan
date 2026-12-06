"""v17pw6: sales made without stock whose goods are now in the stock (they came by an item merge or an opening fix, not by a
new purchase bill, so nothing settled them) take their cost from that stock (Manesh, 04-11-2026: the 16 bags of ATTA BEGUM
40 kg sold on SI-000213 and SI-000227 at no cost, merged into ATTA MAKE AND BAKE 40 kg).
Only for an item whose stock is not below zero now. The cost per unit is the stock's value with the cost already booked on
these sales, over the stock with their quantity (so the value the merge left in the stock without its bags goes to the cost of
goods sold). The difference is booked on each sale's date (Dr Cost of goods sold / Cr Godown stock), the bill lines get the
cost, and the sales leave "Goods sold before their purchase bill". Admin / owner only; dry = show what would happen.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
from decimal import Decimal

from .db import ErpError, audit, rs, qn

_G = {}


def clear(db, user, item_ids, dry=False):
    from . import acct as A
    from . import ext13 as X
    from . import opfix as F
    ids = [int(i) for i in (item_ids or [])]
    if not ids:
        raise ErpError("Choose the items")
    out, total = [], 0
    db.execute("SAVEPOINT v17pw6")
    try:
        last_move = db.execute("SELECT COALESCE(MAX(id),0) FROM stock_move").fetchone()[0]
        for iid in ids:
            it = db.execute("SELECT id, name, brand, unit, weight_kg FROM item WHERE id=?", (iid,)).fetchone()
            if not it:
                raise ErpError("Item %s not found" % iid)
            Q, V = db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move WHERE item_id=?", (iid,)).fetchone()
            rows = db.execute("SELECT s.*, i.number FROM short_sale s JOIN invoice i ON i.id=s.invoice_id WHERE s.item_id=? AND s.status='open' "
                              "AND i.status='posted'", (iid,)).fetchall()
            q_open = given = 0
            gd = {}
            for r in rows:
                e = X._eff(db, r)
                if e > 0:
                    q_open += e
                    given += X._part(r["cost"], e, r["qty"])
                    gd[r["godown_id"] or 1] = gd.get(r["godown_id"] or 1, 0) + e
            label = ("%s %s" % (it["name"], it["brand"] or "")).strip()
            if not q_open:
                out.append({"item_id": iid, "item": label, "skipped": "nothing open"})
                continue
            if Q < 0:
                out.append({"item_id": iid, "item": label, "skipped": "stock is still below zero (%s): enter its purchase" % qn(Q)})
                continue
            unit = Decimal(V + given) / Decimal(Q + q_open)
            if unit <= 0:
                out.append({"item_id": iid, "item": label, "skipped": "the stock has no value"})
                continue
            gid = max(gd, key=gd.get)
            per_date, tally = {}, {"lines": 0, "qty": 0, "cost": 0, "diff": 0, "items": 0}
            F._settle(db, user, iid, gid, q_open, unit, 0, label, per_date, tally)
            vnos = []
            for d in sorted(per_date):
                x = per_date[d]["diff"]
                if not x:
                    continue
                lines = ([{"account": "5100", "debit": rs(x)}, {"account": "1410", "credit": rs(x)}] if x > 0
                         else [{"account": "1410", "debit": rs(-x)}, {"account": "5100", "credit": rs(-x)}])
                j = A.post(db, user, d, "JV", "Cost of %s sold before its stock came in (item merge / opening): now from the stock" % label, lines,
                           ref_type="short_sale", ref_id=iid, commit=False)
                ids_ = ",".join(str(int(k)) for k in per_date[d]["ids"])
                db.execute("UPDATE short_settle SET journal_id=?, pi_id=? WHERE id IN (%s)" % ids_, (j, -j))
                db.execute("UPDATE stock_move SET doc_id=? WHERE id>? AND item_id=? AND doc_type='SHORT' AND doc_id=0 AND mdate=?", (j, last_move, iid, d))
                vnos.append((db.execute("SELECT vno FROM journal WHERE id=?", (j,)).fetchone() or [""])[0])
            Q2, V2 = db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move WHERE item_id=?", (iid,)).fetchone()
            total += tally["diff"]
            out.append({"item_id": iid, "item": label, "qty": qn(tally["qty"]), "lines": tally["lines"], "cost_booked_before": rs(given),
                        "cost_now": rs(tally["cost"]), "difference": rs(tally["diff"]), "unit_cost": round(float(unit) * 1000 / 100, 2),
                        "avg_cost_before": round(V * 1000 / Q / 100, 2) if Q else None, "avg_cost_now": round(V2 * 1000 / Q2 / 100, 2) if Q2 else None,
                        "vouchers": vnos})
        if dry:
            db.execute("ROLLBACK TO v17pw6")
            db.execute("RELEASE v17pw6")
        else:
            db.execute("RELEASE v17pw6")
            audit(db, user, "short_sale.clear", "; ".join("%s: %s at cost Rs %s" % (o["item"], o.get("qty"), format(o.get("cost_now") or 0, ",.2f"))
                                                          for o in out if "skipped" not in o) or "nothing")
            db.commit()
    except Exception:
        try:
            db.execute("ROLLBACK TO v17pw6")
            db.execute("RELEASE v17pw6")
        except Exception:
            pass
        db.rollback()
        raise
    return {"ok": True, "dry": bool(dry), "items": out, "difference": rs(total)}


def api_clear(ctx):
    u = ctx.get("user") or {}
    if not any(p in ("owner", "admin") for p in str(u.get("role") or "").split("+")):
        raise ErpError("Yeh sirf admin kar sakta hai")
    b = ctx.get("body") or {}
    return clear(_G["g"]["DB"], u.get("username"), b.get("item_ids"), bool(b.get("dry")))


def install(g):
    if g.get("_v17pw6_shortclear"):
        return
    g["_v17pw6_shortclear"] = True
    _G["g"] = g
    g["route"]("POST", "/api/invedit/short-clear", "import")(api_clear)
