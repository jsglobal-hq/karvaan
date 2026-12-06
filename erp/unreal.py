"""v17pw14: profit of goods sold before their purchase bill stays unrealised (Manesh, 07-11-2026: "jiski purchase nahi dali hui
uska profit nahi banana hai, jab tak purchase nahi hoti wo unrealised rahega").
A line sold without stock (an open sale-without-stock record) carries a cost equal to its sale value, so it shows no profit. When
its purchase bill (or an item merge / opening fix) settles it, the true cost replaces it and the profit shows on that day (the
settlement already books the difference). Each such line: its bill line cost, its stock line, the record's cost and the bill's
voucher (Cost of goods sold / Godown stock) move by the same amount, so stock and books keep agreeing. It runs after counter /
godown bills, approvals and when the dashboard opens; it changes only what is not yet at the sale value, so running it again
does nothing.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import functools
import sys
import traceback

from .db import ErpError, audit, rs, setting

_G = {}


def _gap(db):
    return db.execute("SELECT COALESCE(SUM(value),0) FROM stock_move").fetchone()[0] - db.execute(
        "SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN account a ON a.id=l.account_id WHERE a.code='1410'").fetchone()[0]


def sweep(db, user="system", dry=False):
    from . import acct as A
    from . import inventory as I
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='short_sale'").fetchone():
        return {"lines": 0, "difference": 0, "skipped": 0}
    rows = db.execute("SELECT s.*, i.number, i.doc_date, i.godown_id igd, l.item_id litem FROM short_sale s JOIN invoice i ON i.id=s.invoice_id "
                      "JOIN invoice_line l ON l.id=s.line_id WHERE s.status='open' AND i.status='posted' AND i.doc_type='SI' AND s.qty_open=s.qty "
                      "AND COALESCE(s.cost,0)<>COALESCE(s.net,0)").fetchall()
    if not rows:
        return {"lines": 0, "difference": 0, "skipped": 0}
    n = tot = skipped = 0
    bills, per_date = set(), {}
    db.execute("SAVEPOINT v17pw14")
    try:
        g0 = _gap(db)
        for s in rows:
            if not db.execute("SELECT 1 FROM stock_move WHERE doc_type='SI' AND doc_id=? AND item_id=?", (s["invoice_id"], s["litem"])).fetchone():
                skipped += 1                                  # the bill moved no stock itself (made from a chalan): left as it is
                continue
            d = (s["net"] or 0) - (s["cost"] or 0)
            db.execute("UPDATE invoice_line SET cost=cost+? WHERE id=?", (d, s["line_id"]))
            I._move(db, s["item_id"], s["godown_id"] or s["igd"] or 1, 0, -d, s["doc_date"], "UNREAL", s["invoice_id"],
                    "%s sold before purchase: cost held at sale value" % s["number"])
            db.execute("UPDATE short_sale SET cost=? WHERE id=?", (s["net"] or 0, s["id"]))
            per_date[s["doc_date"]] = per_date.get(s["doc_date"], 0) + d
            n += 1
            tot += d
            bills.add(s["number"])
        vnos = []
        for day in sorted(per_date):
            x = per_date[day]
            if not x:
                continue
            ls = ([{"account": "5100", "debit": rs(x)}, {"account": "1410", "credit": rs(x)}] if x > 0
                  else [{"account": "1410", "debit": rs(-x)}, {"account": "5100", "credit": rs(-x)}])
            j = A.post(db, user, day, "JV", "Goods sold before their purchase bill: cost held at the sale value, profit counted when the bill comes",
                       ls, ref_type="unrealised", ref_id=None, commit=False)
            vnos.append((db.execute("SELECT vno FROM journal WHERE id=?", (j,)).fetchone() or [""])[0])
        if _gap(db) != g0:
            raise ErpError("Stock and books would not agree; nothing changed")
        if dry or not n:
            db.execute("ROLLBACK TO v17pw14")
            db.execute("RELEASE v17pw14")
        else:
            db.execute("RELEASE v17pw14")
            audit(db, user, "short_sale.unrealised", "%d lines on %d bills sold before purchase: cost = sale value (change Rs %s, %s)" % (
                n, len(bills), format(rs(tot), ",.2f"), ", ".join(vnos)))
            db.commit()
    except Exception:
        try:
            db.execute("ROLLBACK TO v17pw14")
            db.execute("RELEASE v17pw14")
        except Exception:
            pass
        db.rollback()
        raise
    return {"lines": n, "bills": len(bills), "cost_change": rs(tot), "skipped": skipped, "dry": bool(dry), "vouchers": vnos}


def _held(db, inv_id):
    return db.execute("SELECT item_id, godown_id, COALESCE(SUM(value),0) v FROM stock_move WHERE doc_type='UNREAL' AND doc_id=? "
                      "GROUP BY item_id, godown_id HAVING COALESCE(SUM(value),0)<>0", (inv_id,)).fetchall()


def undo_held(db, user, inv_id, why="void"):
    """v17px9: a bill that is voided - or put right with bill edit, which voids the old version and posts it again - takes back the cost
    it held at the sale value. Before this the void left that cost in Cost of goods sold (and out of the stock value): the day's profit
    dropped by it, and the bill posted again held it a second time (Manesh, 09-11-2026: "ye loss kyun arrha hai aaj")."""
    from . import acct as A
    from . import inventory as I
    inv = db.execute("SELECT id, number, doc_date FROM invoice WHERE id=?", (int(inv_id),)).fetchone()
    rows = _held(db, inv["id"]) if inv is not None else []
    if not rows:
        return 0
    tot = sum(r["v"] for r in rows)                  # below zero: the stock value was taken down by the cost held
    lock = setting(db, "lock_date") or ""
    day = inv["doc_date"] if inv["doc_date"] > lock else dt.date.today().isoformat()
    db.execute("SAVEPOINT v17px9")
    try:
        g0 = _gap(db)
        for r in rows:
            I._move(db, r["item_id"], r["godown_id"], 0, -r["v"], day, "UNREAL", inv["id"], "%s %s: held cost taken back" % (inv["number"], why))
        if tot:
            ls = ([{"account": "1410", "debit": rs(-tot)}, {"account": "5100", "credit": rs(-tot)}] if tot < 0
                  else [{"account": "5100", "debit": rs(tot)}, {"account": "1410", "credit": rs(tot)}])
            A.post(db, user, day, "JV", "%s %s: cost held at the sale value taken back (the bill is no more)" % (inv["number"], why), ls,
                   ref_type="unrealised", ref_id=inv["id"], commit=False)
        if _gap(db) != g0:
            raise ErpError("Stock and books would not agree; nothing changed")
        db.execute("RELEASE v17px9")
    except Exception:
        try:
            db.execute("ROLLBACK TO v17px9")
            db.execute("RELEASE v17px9")
        except Exception:
            pass
        raise
    audit(db, user, "short_sale.unrealised_back", "%s %s: Rs %s held cost taken back" % (inv["number"], why, format(rs(-tot), ",.2f")))
    return tot


def _void_wrap(orig):
    @functools.wraps(orig)
    def void_invoice(db, user, invoice_id):
        inv = db.execute("SELECT id, doc_type, status FROM invoice WHERE id=?", (int(invoice_id),)).fetchone()
        res = orig(db, user, invoice_id)
        if inv is not None and inv["doc_type"] == "SI" and inv["status"] == "posted":
            try:
                why = "edit (purana roop)" if type(db).__name__ == "_NC" else "void"      # bill edit voids the old version inside
                if undo_held(db, user, inv["id"], why):
                    db.commit()
            except Exception:
                sys.stderr.write("v17px9 held cost on void: " + traceback.format_exc())
        return res
    void_invoice._v17px9 = True
    return void_invoice


def fix_voided(db, user, dry=False):
    """v17px9: the bills voided before this fix: their held cost is taken back once (running it again finds nothing)."""
    out, tot = [], 0
    for (iid,) in db.execute("SELECT DISTINCT m.doc_id FROM stock_move m JOIN invoice i ON i.id=m.doc_id WHERE m.doc_type='UNREAL' "
                             "AND i.status='void' ORDER BY m.doc_id").fetchall():
        rows = _held(db, iid)
        if not rows:
            continue
        inv = db.execute("SELECT number, doc_date FROM invoice WHERE id=?", (iid,)).fetchone()
        v = sum(r["v"] for r in rows)
        out.append({"bill": inv["number"], "date": inv["doc_date"], "cost_back": rs(-v)})
        tot += v
        if not dry:
            undo_held(db, user, iid, "void")
    if not dry and out:
        db.commit()
    return {"bills": out, "total": rs(-tot), "dry": bool(dry)}


def api_voidfix(ctx):
    u = ctx.get("user") or {}
    if not any(p in ("owner", "admin") for p in str(u.get("role") or "").split("+")):
        raise ErpError("Yeh sirf admin kar sakta hai")
    return fix_voided(_G["g"]["DB"], u.get("username"), bool((ctx.get("body") or {}).get("dry")))


def _run(ctx):
    try:
        db = _G["g"]["DB"]
        if setting(db, "unreal_auto", "") != "1":              # on after the admin's first run (POST /api/unreal/sweep)
            return
        u = (ctx.get("user") or {}).get("username") or "system"
        sweep(db, u)
    except Exception:
        sys.stderr.write("v17pw14 unrealised: " + traceback.format_exc())


def _after(fn, before=False):
    @functools.wraps(fn)
    def wrapped(ctx):
        if before:                                  # a report: put it right first, then show it
            _run(ctx)
            return fn(ctx)
        res = fn(ctx)
        _run(ctx)
        return res
    wrapped._v17pw14 = True
    return wrapped


def api_sweep(ctx):
    u = ctx.get("user") or {}
    if not any(p in ("owner", "admin") for p in str(u.get("role") or "").split("+")):
        raise ErpError("Yeh sirf admin kar sakta hai")
    from .db import set_setting
    db = _G["g"]["DB"]
    dry = bool((ctx.get("body") or {}).get("dry"))
    res = sweep(db, u.get("username"), dry)
    if not dry:
        set_setting(db, "unreal_auto", "1")
        db.commit()
    return res


def install(g):
    if g.get("_v17pw14_unreal"):
        return
    g["_v17pw14_unreal"] = True
    _G["g"] = g
    g["route"]("POST", "/api/unreal/sweep", "import")(api_sweep)
    g["route"]("POST", "/api/unreal/void-fix", "import")(api_voidfix)
    try:
        from . import inventory as I
        if not getattr(I.void_invoice, "_v17px9", False):
            I.void_invoice = _void_wrap(I.void_invoice)
    except Exception:
        sys.stderr.write("v17px9 void link: " + traceback.format_exc())
    R = g.get("ROUTES") or []
    for i, rt in enumerate(R):
        try:
            pat = rt[1].pattern if hasattr(rt[1], "pattern") else ""
        except Exception:
            continue
        if not isinstance(rt, tuple) or getattr(rt[3], "_v17pw14", False):
            continue
        if (rt[0] == "POST" and any(w in pat for w in ("/sale$", "/api/invoices$", "/receive$", "/approv", "/mill-bill", "/post$"))) or \
                (rt[0] == "GET" and pat in ("^/api/dashboard$", "^/api/profit/items$")):
            R[i] = (rt[0], rt[1], rt[2], _after(rt[3], rt[0] == "GET")) + tuple(rt[4:])
