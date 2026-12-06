"""v17pw12: the cost of a line sold without stock, put right before its purchase bill comes (Manesh, 07-11-2026: SI-000131
TAPAL DANE DAR ELACHI is a Rs 50 box; the stock count list had Rs 550 a piece, so 120 pieces took a cost of Rs 66,000
instead of Rs 5,500).
The line's cost, its stock line, the sale-without-stock record (so its purchase bill later settles from the right figure)
and the bill's voucher (Cost of goods sold / Godown stock) move to qty x the unit cost given. With list=true the stock count
list's purchase price of the item is put right too, so the next sale without stock (and the counter's purchase price) takes
it. Admin / owner only; dry = show what would change; the activity log keeps the old figures.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
from decimal import Decimal, ROUND_HALF_UP

from .db import ErpError, audit, rs, qn, to_paisa

_G = {}


def _adj(db, jid, code, side, delta):
    r = db.execute("SELECT l.id, l." + side + " FROM journal_line l JOIN account a ON a.id=l.account_id WHERE l.journal_id=? AND a.code=? AND l."
                   + side + ">0 ORDER BY l." + side + " DESC LIMIT 1", (jid, code)).fetchone()
    if not r or r[1] + delta < 0:
        raise ErpError("The bill's voucher has no %s line to change; put it right by hand" % code)
    db.execute("UPDATE journal_line SET " + side + "=" + side + "+? WHERE id=?", (delta, r[0]))


def _gap(db):
    return db.execute("SELECT COALESCE(SUM(value),0) FROM stock_move").fetchone()[0] - db.execute(
        "SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN account a ON a.id=l.account_id WHERE a.code='1410'").fetchone()[0]


def fix(db, user, number, item_id, unit_cost=None, set_list=False, dry=False, total_cost=None):
    inv = db.execute("SELECT * FROM invoice WHERE number=? AND doc_type='SI' AND status='posted'", (str(number or "").strip(),)).fetchone()
    if not inv:
        raise ErpError("Posted sale bill %s not found" % number)
    iid = int(item_id or 0)
    it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
    if not it:
        raise ErpError("Item not found")
    lines = db.execute("SELECT * FROM invoice_line WHERE invoice_id=? AND item_id=?", (inv["id"], iid)).fetchall()
    if len(lines) != 1:
        raise ErpError("%s has %d lines of %s; put it right by hand" % (inv["number"], len(lines), it["name"]))
    ln = lines[0]
    if str(total_cost if total_cost is not None else "").strip() != "":
        new = to_paisa(total_cost)
        unit = int((Decimal(new) * 1000 / Decimal(ln["qty"])).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if ln["qty"] else 0
    else:
        unit = to_paisa(unit_cost)
        new = int((Decimal(unit) * Decimal(ln["qty"]) / 1000).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if unit <= 0 or new <= 0:
        raise ErpError("Type the purchase cost (of one %s, or of the whole line)" % it["unit"])
    ss = db.execute("SELECT * FROM short_sale WHERE line_id=? AND item_id=?", (ln["id"], iid)).fetchone()
    if not ss or ss["status"] != "open" or ss["qty_open"] != ss["qty"]:
        raise ErpError("This line is not an open sale without stock (or part of it is settled); put it right by hand")
    mv = db.execute("SELECT * FROM stock_move WHERE doc_type='SI' AND doc_id=? AND item_id=? AND qty=? AND value=?",
                    (inv["id"], iid, -ln["qty"], -ln["cost"])).fetchall()
    if len(mv) != 1:
        raise ErpError("The stock line of this sale does not match; put it right by hand")
    d = new - ln["cost"]
    old_list = db.execute("SELECT id, purchase FROM audit_item WHERE item_id=? AND purchase>0", (iid,)).fetchall() if set_list else []
    db.execute("SAVEPOINT v17pw12")
    try:
        g0 = _gap(db)
        if d:
            db.execute("UPDATE invoice_line SET cost=? WHERE id=?", (new, ln["id"]))
            db.execute("UPDATE stock_move SET value=? WHERE id=?", (-new, mv[0]["id"]))
            db.execute("UPDATE short_sale SET cost=? WHERE id=?", (int(ss["cost"]) + d, ss["id"]))
            _adj(db, inv["journal_id"], "5100", "debit", d)
            _adj(db, inv["journal_id"], "1410", "credit", d)
        for r in old_list:
            db.execute("UPDATE audit_item SET purchase=? WHERE id=?", (unit, r["id"]))
        if _gap(db) != g0:
            raise ErpError("Stock and books would not agree; nothing changed")
        res = {"ok": True, "dry": bool(dry), "bill": inv["number"], "item": it["name"], "qty": qn(ln["qty"]), "cost_was": rs(ln["cost"]),
               "cost_now": rs(new), "difference": rs(d), "sale": rs(ln["net"]), "profit_now": rs(ln["net"] - new),
               "list_price_was": [rs(r["purchase"]) for r in old_list], "list_price_now": rs(unit) if old_list else None}
        if dry:
            db.execute("ROLLBACK TO v17pw12")
            db.execute("RELEASE v17pw12")
        else:
            db.execute("RELEASE v17pw12")
            audit(db, user, "invoice.short_cost_fix", "%s %s: cost %s -> %s (Rs %s a %s)%s" % (
                inv["number"], it["name"], format(rs(ln["cost"]), ",.2f"), format(rs(new), ",.2f"), format(rs(unit), ",.2f"), it["unit"],
                "; stock count list price %s -> %s" % ("/".join(format(rs(r["purchase"]), ",.2f") for r in old_list), format(rs(unit), ",.2f")) if old_list else ""))
            db.commit()
        return res
    except Exception:
        try:
            db.execute("ROLLBACK TO v17pw12")
            db.execute("RELEASE v17pw12")
        except Exception:
            pass
        db.rollback()
        raise


def api_fix(ctx):
    u = ctx.get("user") or {}
    if not any(p in ("owner", "admin") for p in str(u.get("role") or "").split("+")):
        raise ErpError("Yeh sirf admin kar sakta hai")
    b = ctx.get("body") or {}
    return fix(_G["g"]["DB"], u.get("username"), b.get("number"), b.get("item_id"), b.get("unit_cost"), bool(b.get("list")), bool(b.get("dry")),
               b.get("total_cost"))


def install(g):
    if g.get("_v17pw12_costfix"):
        return
    g["_v17pw12_costfix"] = True
    _G["g"] = g
    g["route"]("POST", "/api/invedit/short-cost-fix", "import")(api_fix)
