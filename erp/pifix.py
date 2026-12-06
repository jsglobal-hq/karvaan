"""v17pw10: take a GST put on a purchase bill line by mistake off the bill, and keep the bill and its number (Manesh, 04-11-2026:
"PI-14 ko edit karo, void nahi" - MAIDA MAKE AND BAKE 50 kg on PI-000014 got the purchase screen's 18% GST, Rs 28,620).
The line, the bill total, its voucher (stock and the supplier), the stock value of the line, the cost given to the sales made
before the bill (its sale-without-stock settlement and that voucher) and the cost of the sales made after it (each at the
average cost as it would have been; one voucher per day for the difference) are put right. Nothing is voided or deleted, the
activity log keeps the old figures. Admin / owner only; dry = show what would change.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
from decimal import Decimal, ROUND_HALF_UP

from .db import ErpError, audit, rs, qn

_G = {}


def _adj_line(db, jid, code, side, delta):
    """Move the amount of the voucher's line on account `code` (debit / credit side) by delta paisa."""
    if not delta:
        return
    r = db.execute("SELECT l.id, l." + side + " FROM journal_line l JOIN account a ON a.id=l.account_id WHERE l.journal_id=? AND a.code=? "
                   "AND l." + side + ">0 ORDER BY l." + side + " DESC LIMIT 1", (jid, code)).fetchone()
    if not r or r[1] + delta < 0:
        raise ErpError("Voucher line %s not found" % code)
    db.execute("UPDATE journal_line SET " + side + "=" + side + "+? WHERE id=?", (delta, r[0]))


def _adj_party(db, jid, party_acc, delta):
    r = db.execute("SELECT id, credit FROM journal_line WHERE journal_id=? AND account_id=? AND credit>0 ORDER BY credit DESC LIMIT 1",
                   (jid, party_acc)).fetchone()
    if not r or r[1] + delta < 0:
        raise ErpError("The supplier's line of the voucher is not found")
    db.execute("UPDATE journal_line SET credit=credit+? WHERE id=?", (delta, r[0]))


def _avg(moves, pid):
    """Cost of each sale made after the bill (move id -> cost), from the average of the item's entries in date order."""
    Q = V = 0
    seen, out = False, {}
    for m in moves:
        if seen and m["qty"] < 0 and m["doc_type"] == "SI" and Q > 0:
            c = int((Decimal(V) * Decimal(-m["qty"]) / Decimal(Q)).quantize(Decimal("1")))
            out[m["id"]] = c
            Q += m["qty"]
            V -= c
            continue
        if m["id"] == pid:
            seen = True
        Q += m["qty"]
        V += m["value"]
    return out


def _replay(db, iid, pid, snap):
    moves = [dict(m) for m in db.execute("SELECT * FROM stock_move WHERE item_id=? ORDER BY mdate, id", (iid,)).fetchall()]
    before = _avg(snap, pid)
    now = _avg(moves, pid)
    seen, others = False, []
    for m in moves:
        if seen and m["doc_type"] not in ("SI", "SHORT", "FRT"):
            others.append("%s %s %s" % (m["mdate"], m["doc_type"], qn(m["qty"])))
        if m["id"] == pid:
            seen = True
    return {k: (before[k], now.get(k, before[k])) for k in before}, others


def fix(db, user, number, item_ids=None, dry=False):
    from . import acct as A
    from . import ext13 as X
    inv = db.execute("SELECT * FROM invoice WHERE number=? AND doc_type='PI' AND status='posted'", (str(number or "").strip(),)).fetchone()
    if not inv:
        raise ErpError("Posted purchase bill %s not found" % number)
    q = "SELECT l.*, it.name FROM invoice_line l JOIN item it ON it.id=l.item_id WHERE l.invoice_id=? AND COALESCE(l.gst,0)>0"
    args = [inv["id"]]
    if item_ids:
        q += " AND l.item_id IN (%s)" % ",".join(str(int(i)) for i in item_ids)
    lines = db.execute(q, args).fetchall()
    if not lines:
        raise ErpError("%s has no line with GST" % inv["number"])
    pacc = db.execute("SELECT account_id FROM party WHERE id=?", (inv["party_id"],)).fetchone()[0]
    g_all = sum(l["gst"] or 0 for l in lines)
    if (inv["paid"] or 0) > inv["total"] - g_all:
        raise ErpError("%s was paid on the bill more than its new total; put it right by hand" % inv["number"])
    al = db.execute("SELECT l.id, l.credit, COALESCE((SELECT SUM(a.amount) FROM allocation a WHERE a.bill_line_id=l.id),0) FROM journal_line l "
                    "WHERE l.journal_id=? AND l.account_id=? AND l.credit>0 ORDER BY l.credit DESC LIMIT 1", (inv["journal_id"], pacc)).fetchone()
    if not al or al[1] - g_all < al[2]:
        raise ErpError("Payments set against %s are more than its new total; put it right by hand" % inv["number"])
    out, total_g, per_date = [], 0, {}
    db.execute("SAVEPOINT v17pw10")
    try:
        before = db.execute("SELECT COALESCE(SUM(value),0) FROM stock_move").fetchone()[0] - \
            db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN account a ON a.id=l.account_id WHERE a.code='1410'").fetchone()[0]
        for l in lines:
            g = l["gst"] or 0
            if (l["gst_incl"] or 0) or (l["gst_mrp"] or 0):
                raise ErpError("%s: GST is inside the rate / on the M.R.P.; put it right by hand" % l["name"])
            if (l["spd"] or 0) or (l["adv_tax"] or 0) or (l["fed"] or 0) or l["net"] != l["amount"]:
                raise ErpError("%s: the line also has a special discount / tax / bill discount; put it right by hand" % l["name"])
            d = g                                              # the GST was added on top: the net and the cost come down by it
            db.execute("UPDATE invoice_line SET gst=0, gst_rate=0, amount=amount-?, net=net-?, cost=cost-? WHERE id=?", (g, g, d, l["id"]))
            total_g += g
            iid = l["item_id"]
            pms = db.execute("SELECT id, qty, value FROM stock_move WHERE doc_type='PI' AND doc_id=? AND item_id=? AND qty>0 ORDER BY id",
                             (inv["id"], iid)).fetchall()
            if len(pms) != 1 or pms[0]["qty"] != l["qty"] or pms[0]["value"] != l["cost"]:
                raise ErpError("Stock line of %s does not match the bill line; put it right by hand" % l["name"])
            pm = pms[0]
            snap = [dict(m) for m in db.execute("SELECT * FROM stock_move WHERE item_id=? ORDER BY mdate, id", (iid,)).fetchall()]
            db.execute("UPDATE stock_move SET value=value-? WHERE id=?", (d, pm["id"]))
            # sales made before the bill that it settled: their cost from the bill's unit cost again (its stock value and transport)
            unit = X._unit_cost(db, inv["id"], iid)[1]
            short_delta, used = 0, set()
            for st in db.execute("SELECT st.*, s.line_id FROM short_settle st JOIN short_sale s ON s.id=st.short_id WHERE st.pi_id=? AND s.item_id=? AND st.voided=0",
                                 (inv["id"], iid)).fetchall():
                true = int((unit * st["qty"]).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                nd = true - st["cost_given"]
                dd = nd - st["diff"]
                if not dd:
                    continue
                db.execute("UPDATE short_settle SET cost_true=?, diff=? WHERE id=?", (true, nd, st["id"]))
                db.execute("UPDATE invoice_line SET cost=cost+? WHERE id=?", (dd, st["line_id"]))
                mv = db.execute("SELECT id FROM stock_move WHERE doc_type='SHORT' AND doc_id=? AND item_id=? AND value=? AND mdate=? %s ORDER BY id LIMIT 1"
                                % ("AND id NOT IN (%s)" % ",".join(map(str, used)) if used else ""), (inv["id"], iid, -st["diff"], st["sdate"])).fetchone()
                if not mv:
                    raise ErpError("Settlement stock line of %s not found" % l["name"])
                db.execute("UPDATE stock_move SET value=? WHERE id=?", (-nd, mv[0]))
                used.add(mv[0])
                if st["journal_id"]:
                    _adj_line(db, st["journal_id"], "5100", "debit", dd)
                    _adj_line(db, st["journal_id"], "1410", "credit", dd)
                short_delta += dd
            # the sales after the bill: cost again at the average. The average is worked out over the item's entries twice, as they were
            # and as they are now, and each sale's cost moves only by the difference (nothing else in its cost is touched)
            new_costs, others = _replay(db, iid, pm["id"], snap)
            sales = []
            for mid, (old_r, new_r) in sorted(new_costs.items()):
                dd = new_r - old_r
                if not dd:
                    continue
                m = db.execute("SELECT * FROM stock_move WHERE id=?", (mid,)).fetchone()
                db.execute("UPDATE stock_move SET value=value-? WHERE id=?", (dd, mid))
                ln = db.execute("SELECT id FROM invoice_line WHERE invoice_id=? AND item_id=? ORDER BY qty DESC LIMIT 1", (m["doc_id"], iid)).fetchone()
                if ln:
                    db.execute("UPDATE invoice_line SET cost=cost+? WHERE id=?", (dd, ln[0]))
                per_date[m["mdate"]] = per_date.get(m["mdate"], 0) + dd
                sales.append((m["mdate"], qn(-m["qty"]), rs(-m["value"]), rs(-m["value"] + dd)))
            out.append({"item": l["name"], "gst_off": rs(g), "unit_cost_now": round(float(unit) * 1000 / 100, 2),
                        "before_bill_sales_cost_change": rs(short_delta), "after_bill_sales": sales,
                        "other_entries_after": others})
        db.execute("UPDATE invoice SET total=total-?, subtotal=subtotal-? WHERE id=?", (total_g, total_g, inv["id"]))
        _adj_line(db, inv["journal_id"], "1410", "debit", -total_g)
        _adj_party(db, inv["journal_id"], pacc, -total_g)
        vnos = []
        for d in sorted(per_date):
            x = per_date[d]
            if not x:
                continue
            ls = ([{"account": "5100", "debit": rs(x)}, {"account": "1410", "credit": rs(x)}] if x > 0
                  else [{"account": "1410", "debit": rs(-x)}, {"account": "5100", "credit": rs(-x)}])
            j = A.post(db, user, d, "JV", "Cost of goods sold after %s: GST taken off the bill (cost again at the right average)" % inv["number"], ls,
                       ref_type="pi_gst_fix", ref_id=inv["id"], commit=False)
            vnos.append((db.execute("SELECT vno FROM journal WHERE id=?", (j,)).fetchone() or [""])[0])
        after = db.execute("SELECT COALESCE(SUM(value),0) FROM stock_move").fetchone()[0] - \
            db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN account a ON a.id=l.account_id WHERE a.code='1410'").fetchone()[0]
        if after != before:
            raise ErpError("Stock and books would not agree (%s); nothing changed" % rs(after - before))
        res = {"ok": True, "dry": bool(dry), "bill": inv["number"], "gst_off": rs(total_g), "total_now": rs(inv["total"] - total_g),
               "lines": out, "vouchers": vnos}
        if dry:
            db.execute("ROLLBACK TO v17pw10")
            db.execute("RELEASE v17pw10")
        else:
            db.execute("RELEASE v17pw10")
            audit(db, user, "invoice.gst_fix", "%s: GST Rs %s taken off (%s), total %s -> %s" % (
                inv["number"], format(rs(total_g), ",.2f"), ", ".join(o["item"] for o in out), format(rs(inv["total"]), ",.2f"), format(rs(inv["total"] - total_g), ",.2f")))
            db.commit()
        return res
    except Exception:
        try:
            db.execute("ROLLBACK TO v17pw10")
            db.execute("RELEASE v17pw10")
        except Exception:
            pass
        db.rollback()
        raise


def api_fix(ctx):
    u = ctx.get("user") or {}
    if not any(p in ("owner", "admin") for p in str(u.get("role") or "").split("+")):
        raise ErpError("Yeh sirf admin kar sakta hai")
    b = ctx.get("body") or {}
    return fix(_G["g"]["DB"], u.get("username"), b.get("number"), b.get("item_ids"), bool(b.get("dry")))


def install(g):
    if g.get("_v17pw10_pifix"):
        return
    g["_v17pw10_pifix"] = True
    _G["g"] = g
    g["route"]("POST", "/api/invedit/pi-gst-fix", "import")(api_fix)
