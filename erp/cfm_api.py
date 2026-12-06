"""Classic style screens (v7): read-only data for static/cfm.js.

Nothing in this file writes to the books. New entries, edits and deletes still go through the
old, tested routes (/api/cashbook/entry, /api/vouchers/..., /api/journal/<id>/void,
/api/invoices/<id>/void), so approvals, the lock date and every business check stay as before.

server.py calls install(globals()) once (added by apply_v7.py).
"""
import datetime as dt
import os

from erp.db import ErpError

_G = {}
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # folder that holds server.py
MANUAL_TYPES = ("JV", "RV", "PV", "EV", "OB", "CB", "CR", "CP")       # entries a person typed in
CASH_WHERE = "a.is_group=0 AND a.type='asset' AND (a.code='1100' OR a.code GLOB '12[0-9][0-9]')"


# ---------------------------------------------------------------- helpers
def _db():
    return _G["DB"]          # read at call time: server.py swaps DB while it tries an entry


def _rs(p):
    return round((p or 0) / 100, 2)


def _qn(m):
    return round((m or 0) / 1000, 3)


def _q(ctx, k, default=None):
    v = (ctx["q"].get(k) or [None])[0]
    return default if v in (None, "") else v


def _today():
    return dt.date.today().isoformat()


def _date(s, default):
    try:
        return dt.date.fromisoformat(str(s)[:10]).isoformat()
    except (TypeError, ValueError):
        return default


def _days(a, b):
    """Days from date a to date b (b - a)."""
    try:
        return (dt.date.fromisoformat(str(b)[:10]) - dt.date.fromisoformat(str(a)[:10])).days
    except (TypeError, ValueError):
        return 0


def _cols(db, table):
    return {r[1] for r in db.execute("PRAGMA table_info(%s)" % table)}


def _accounts(db):
    return {r["id"]: dict(r) for r in db.execute("SELECT id, code, name, type, parent_id, is_group, party_id FROM account")}


def _head(accs, aid):
    """Head used to group accounts, like the Classic heads.
    An account inside a sub-group (Bank Accounts, Customers, Suppliers, Inventory...) -> that sub-group.
    An account straight under a main group (Assets, Expenses...) -> the main group."""
    a = accs.get(aid)
    if not a:
        return None
    p = accs.get(a["parent_id"])
    if not p:
        return a if a["is_group"] else None
    return p


def _source(j, inv_no=None):
    if inv_no or (j.get("ref_type") or "") or (j.get("vtype") or "") not in MANUAL_TYPES:
        return "AUTO"
    return "MANUAL"


def _status(j):
    if j.get("voided"):
        return "Voided"
    if j.get("reversal_of") or (j.get("vtype") or "") == "VOID":
        return "Reversal"
    return "Confirmed"


def _can_change(j, inv_no=None):
    return (not j.get("voided") and not j.get("reversal_of") and (j.get("vtype") or "") in MANUAL_TYPES
            and not (j.get("ref_type") or "") and not inv_no)


def _in(ids):
    return ",".join("?" * len(ids))


# ---------------------------------------------------------------- static files
def ui_file(ctx):
    name = ctx["m"].group(1)
    ctx["ctype"] = ("text/css" if name.endswith(".css") else "application/javascript") + "; charset=utf-8"
    with open(os.path.join(HERE, "static", name), "rb") as f:
        return f.read()


# ---------------------------------------------------------------- vouchers
def _journal_rows(db, where, args):
    jcols = _cols(db, "journal")
    extra = ", j.approved_by" if "approved_by" in jcols else ""
    js = [dict(r) for r in db.execute(
        "SELECT j.id, j.vno, j.vdate, j.vtype, j.narration, j.ref_type, j.ref_id, j.voided, j.reversal_of, j.created_by"
        + extra + " FROM journal j WHERE " + where + " ORDER BY j.vdate DESC, j.id DESC", args)]
    if not js:
        return []
    accs = _accounts(db)
    cities = {r["id"]: r["city"] for r in db.execute("SELECT id, city FROM party")}
    inv = {}
    for r in db.execute("SELECT id, journal_id, number, doc_type FROM invoice WHERE journal_id IS NOT NULL"):
        inv[r["journal_id"]] = dict(r)
    lines = {}
    ids = [j["id"] for j in js]
    for k in range(0, len(ids), 400):
        chunk = ids[k:k + 400]
        for r in db.execute("SELECT id, journal_id, account_id, debit, credit, memo FROM journal_line WHERE journal_id IN (" + _in(chunk) + ") ORDER BY id", chunk):
            a = accs.get(r["account_id"]) or {}
            h = _head(accs, r["account_id"]) or {}
            lines.setdefault(r["journal_id"], []).append({
                "line_id": r["id"], "account_id": r["account_id"], "code": a.get("code", ""), "name": a.get("name", "?"),
                "party_id": a.get("party_id"), "city": cities.get(a.get("party_id")) or "",
                "head_code": h.get("code", ""), "head": h.get("name", ""),
                "debit": _rs(r["debit"]), "credit": _rs(r["credit"]), "memo": r["memo"] or ""})
    out = []
    for j in js:
        iv = inv.get(j["id"])
        ln = lines.get(j["id"], [])
        out.append({"id": j["id"], "vno": j["vno"], "date": j["vdate"], "type": j["vtype"] or "", "narration": j["narration"] or "",
                    "voided": bool(j["voided"]), "reversal_of": j["reversal_of"], "by": j["created_by"] or "",
                    "approved_by": j.get("approved_by") or "", "invoice": iv["number"] if iv else "", "invoice_id": iv["id"] if iv else None,
                    "source": _source(j, iv and iv["number"]), "status": _status(j), "can_change": _can_change(j, iv and iv["number"]),
                    "total": round(sum(x["debit"] for x in ln), 2), "lines": ln})
    return out


def vouchers(ctx):
    db = _db()
    f = _date(_q(ctx, "from"), _today()[:8] + "01")
    t = _date(_q(ctx, "to"), _today())
    where, args = "j.vdate BETWEEN ? AND ?", [f, t]
    types = [x.strip().upper() for x in (_q(ctx, "type") or "").split(",") if x.strip()]
    if types:
        where += " AND j.vtype IN (" + _in(types) + ")"
        args += types
    return _journal_rows(db, where, args)


def journal_one(ctx):
    db = _db()
    rows = _journal_rows(db, "j.id=?", [int(ctx["m"].group(1))])
    if not rows:
        raise ErpError("This voucher was not found")
    j = rows[0]
    try:
        j["allocations"] = [{"bill_line_id": r["bill_line_id"], "amount": _rs(r["amount"])}
                            for r in db.execute("SELECT bill_line_id, amount FROM allocation WHERE journal_id=?", (j["id"],))]
    except Exception:
        j["allocations"] = []
    return j


# ---------------------------------------------------------------- cash book
def cashbook(ctx):
    db = _db()
    f = _date(_q(ctx, "from"), _today()[:8] + "01")
    t = _date(_q(ctx, "to"), _today())
    book = _q(ctx, "account", "all")
    cash = [dict(r) for r in db.execute("SELECT a.id, a.code, a.name FROM account a WHERE " + CASH_WHERE + " ORDER BY a.code")]
    if book != "all":
        cash = [c for c in cash if c["code"] == book]
    ids = [c["id"] for c in cash]
    title = "Cash and all banks" if book == "all" else (cash[0]["name"] if cash else book)
    empty = {"title": title, "book": book, "books": [{"code": c["code"], "name": c["name"]} for c in cash],
             "opening": 0, "closing": 0, "total_receipts": 0, "total_payments": 0, "rows": [], "days": []}
    if not ids:
        return empty
    op = db.execute("SELECT COALESCE(SUM(jl.debit-jl.credit),0) FROM journal_line jl JOIN journal j ON j.id=jl.journal_id "
                    "WHERE jl.account_id IN (" + _in(ids) + ") AND j.vdate<?", ids + [f]).fetchone()[0]
    jrows = [dict(r) for r in db.execute(
        "SELECT j.id, j.vno, j.vdate, j.vtype, j.narration, j.ref_type, j.voided, j.reversal_of, j.created_by, "
        "SUM(CASE WHEN jl.account_id IN (" + _in(ids) + ") THEN jl.debit ELSE 0 END) rec, "
        "SUM(CASE WHEN jl.account_id IN (" + _in(ids) + ") THEN jl.credit ELSE 0 END) pay, "
        "SUM(CASE WHEN jl.account_id IN (" + _in(ids) + ") THEN 1 ELSE 0 END) n "
        "FROM journal j JOIN journal_line jl ON jl.journal_id=j.id WHERE j.vdate BETWEEN ? AND ? "
        "GROUP BY j.id ORDER BY j.vdate, j.id", ids + ids + ids + [f, t])]
    jrows = [j for j in jrows if j["n"]]
    accs = _accounts(db)
    parties = {r["id"]: dict(r) for r in db.execute("SELECT id, name, city, kind FROM party")}
    inv = {r["journal_id"]: dict(r) for r in db.execute("SELECT journal_id, id, number, party_id FROM invoice WHERE journal_id IS NOT NULL")}
    other = {}
    jids = [j["id"] for j in jrows]
    for k in range(0, len(jids), 400):
        chunk = jids[k:k + 400]
        for r in db.execute("SELECT journal_id, account_id, debit, credit, memo FROM journal_line WHERE journal_id IN (" + _in(chunk) + ")", chunk):
            if r["account_id"] not in ids:
                other.setdefault(r["journal_id"], []).append(dict(r))
    bal, rows, days = op, [], {}
    for j in jrows:
        bal += j["rec"] - j["pay"]
        iv = inv.get(j["id"])
        ol = other.get(j["id"], [])
        party = None
        pl = [x for x in ol if (accs.get(x["account_id"]) or {}).get("party_id")]
        if len({x["account_id"] for x in pl}) == 1:
            party = accs[pl[0]["account_id"]]
        elif not pl and len({x["account_id"] for x in ol}) == 1:
            party = accs.get(ol[0]["account_id"])
        if party:
            h = _head(accs, party["id"]) or {}
            p = parties.get(party.get("party_id")) or {}
            pinfo = {"name": party["name"], "code": party["code"], "account_id": party["id"], "party_id": party.get("party_id"),
                     "head": h.get("name", ""), "city": p.get("city") or "", "multiple": False}
        elif not ol:
            pinfo = {"name": "Cash / bank transfer", "code": "", "account_id": None, "party_id": None, "head": "", "city": "", "multiple": False}
        elif iv and not iv["party_id"]:
            pinfo = {"name": "Walk-in customer", "code": "", "account_id": None, "party_id": None, "head": "", "city": "", "multiple": False}
        else:
            names = []
            for x in ol:
                n = (accs.get(x["account_id"]) or {}).get("name", "?")
                if n not in names:
                    names.append(n)
            pinfo = {"name": "Multiple", "code": "", "account_id": None, "party_id": None, "head": "", "city": "",
                     "multiple": True, "names": names}
        memo = next((x["memo"] for x in ol if x.get("memo")), "")
        rec, pay = _rs(j["rec"]), _rs(j["pay"])
        typ = "Contra" if rec and pay and rec == pay else ("Receipt" if rec >= pay else "Payment")
        rows.append({"journal_id": j["id"], "vno": j["vno"], "date": j["vdate"], "type": typ, "vtype": j["vtype"] or "",
                     "party": pinfo, "narration": j["narration"] or memo, "receipt": rec, "payment": pay, "balance": _rs(bal),
                     "invoice": iv["number"] if iv else "", "invoice_id": iv["id"] if iv else None,
                     "source": _source(j, iv and iv["number"]), "status": _status(j), "voided": bool(j["voided"]),
                     "can_change": _can_change(j, iv and iv["number"]), "by": j["created_by"] or ""})
        d = days.setdefault(j["vdate"], {"date": j["vdate"], "receipts": 0, "payments": 0, "closing": 0})
        d["receipts"] = round(d["receipts"] + rec, 2)
        d["payments"] = round(d["payments"] + pay, 2)
        d["closing"] = _rs(bal)
    empty.update({"opening": _rs(op), "closing": _rs(bal), "rows": rows, "days": list(days.values()),
                  "total_receipts": round(sum(r["receipt"] for r in rows), 2), "total_payments": round(sum(r["payment"] for r in rows), 2)})
    return empty


# ---------------------------------------------------------------- invoices and registers
def _types(ctx, default):
    return [x.strip().upper() for x in (_q(ctx, "type") or default).split(",") if x.strip()]


def invoices(ctx):
    db = _db()
    f = _date(_q(ctx, "from"), _today()[:8] + "01")
    t = _date(_q(ctx, "to"), _today())
    types = _types(ctx, "SI")
    where, args = "i.doc_date BETWEEN ? AND ? AND i.doc_type IN (" + _in(types) + ")", [f, t] + types
    if _q(ctx, "party_id"):
        where += " AND i.party_id=?"
        args.append(int(_q(ctx, "party_id")))
    icols = _cols(db, "invoice")
    cd = "i.credit_days" if "credit_days" in icols else "NULL"
    rows = [dict(r) for r in db.execute(
        "SELECT i.id, i.doc_type, i.number, i.doc_date, i.party_id, i.due_date, i.subtotal, i.discount, i.total, i.paid, i.status, "
        "i.narration, i.created_by, i.journal_id, " + cd + " credit_days, p.name party, p.city, g.name godown "
        "FROM invoice i LEFT JOIN party p ON p.id=i.party_id LEFT JOIN godown g ON g.id=i.godown_id WHERE " + where +
        " ORDER BY i.doc_date DESC, i.id DESC", args)]
    agg = {}
    ids = [r["id"] for r in rows]
    for k in range(0, len(ids), 400):
        chunk = ids[k:k + 400]
        for r in db.execute("SELECT l.invoice_id, l.qty, it.name, it.brand, it.weight_kg, it.unit FROM invoice_line l "
                            "LEFT JOIN item it ON it.id=l.item_id WHERE l.invoice_id IN (" + _in(chunk) + ") ORDER BY l.id", chunk):
            a = agg.setdefault(r["invoice_id"], {"n": 0, "qty": 0.0, "kg": 0.0, "items": []})
            q = _qn(r["qty"])
            a["n"] += 1
            a["qty"] += q
            a["kg"] += q * (r["weight_kg"] or 0)
            nm = ((r["name"] or "?") + " " + (r["brand"] or "")).strip() + (" %s kg" % r["weight_kg"] if r["weight_kg"] else "")
            if nm not in a["items"]:
                a["items"].append(nm)
    out = []
    for r in rows:
        a = agg.get(r["id"], {"n": 0, "qty": 0, "kg": 0, "items": []})
        cdays = r["credit_days"]
        if cdays is None and r["due_date"]:
            cdays = _days(r["doc_date"], r["due_date"])
        out.append({"id": r["id"], "type": r["doc_type"], "number": r["number"], "date": r["doc_date"], "party_id": r["party_id"],
                    "party": r["party"] or ("Walk-in customer" if r["doc_type"] in ("SI", "SR") else ""), "city": r["city"] or "",
                    "godown": r["godown"] or "", "due_date": r["due_date"] or "", "credit_days": cdays or 0,
                    "subtotal": _rs(r["subtotal"]), "discount": _rs(r["discount"]), "total": _rs(r["total"]), "paid": _rs(r["paid"]),
                    "status": r["status"] or "posted", "narration": r["narration"] or "", "by": r["created_by"] or "",
                    "lines": a["n"], "qty": round(a["qty"], 3), "kg": round(a["kg"], 3), "items": a["items"]})
    return out


def invoice_lines(ctx):
    db = _db()
    f = _date(_q(ctx, "from"), _today()[:8] + "01")
    t = _date(_q(ctx, "to"), _today())
    types = _types(ctx, "SI")
    where, args = "i.doc_date BETWEEN ? AND ? AND i.doc_type IN (" + _in(types) + ")", [f, t] + types
    ids = [int(x) for x in (_q(ctx, "ids") or "").split(",") if x.strip().isdigit()][:600]
    if ids:                                         # v12t: the lines of these bills (party statement, Detailed)
        where, args = "i.id IN (" + ",".join("?" * len(ids)) + ")", list(ids)
    for k, col in (("party_id", "i.party_id"), ("item_id", "l.item_id")):
        if _q(ctx, k):
            where += " AND " + col + "=?"
            args.append(int(_q(ctx, k)))
    if _q(ctx, "number"):
        where += " AND i.number LIKE ?"
        args.append("%" + _q(ctx, "number") + "%")
    if _q(ctx, "brand"):
        where += " AND it.brand=?"
        args.append(_q(ctx, "brand"))
    out = []
    for r in db.execute(
            "SELECT i.id invoice_id, i.doc_type, i.number, i.doc_date, i.status, i.party_id, p.name party, p.city, l.item_id, "
            "it.name item, it.brand, it.unit, it.weight_kg, it.category, l.qty, l.rate, l.amount "
            "FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id LEFT JOIN party p ON p.id=i.party_id LEFT JOIN item it ON it.id=l.item_id "
            "WHERE " + where + " ORDER BY i.doc_date DESC, i.id DESC, l.id", args):
        q = _qn(r["qty"])
        out.append({"invoice_id": r["invoice_id"], "type": r["doc_type"], "number": r["number"], "date": r["doc_date"],
                    "status": r["status"] or "posted", "party_id": r["party_id"],
                    "party": r["party"] or ("Walk-in customer" if r["doc_type"] in ("SI", "SR") else ""), "city": r["city"] or "",
                    "item_id": r["item_id"], "item": r["item"] or "?", "brand": r["brand"] or "", "unit": r["unit"] or "",
                    "category": r["category"] or "", "weight_kg": r["weight_kg"] or 0, "qty": q,
                    "kg": round(q * (r["weight_kg"] or 0), 3), "rate": _rs(r["rate"]), "amount": _rs(r["amount"])})
    return out


# ---------------------------------------------------------------- heads and statements
def heads(ctx):
    db = _db()
    rows = [dict(r) for r in db.execute("SELECT id, code, name, type, parent_id FROM account WHERE is_group=1 ORDER BY code")]
    return [{"code": r["code"], "name": r["name"], "type": r["type"], "top": r["parent_id"] is None} for r in rows]


def head_statement(ctx):
    db = _db()
    code = _q(ctx, "head")
    if not code:
        raise ErpError("Choose a head")
    f = _date(_q(ctx, "from"), _today()[:8] + "01")
    t = _date(_q(ctx, "to"), _today())
    if code.upper() == "ALL":
        head, seed, sargs = {"id": 0, "code": "ALL", "name": "All heads", "type": ""}, "SELECT id FROM account WHERE parent_id IS NULL", ()
    else:
        head = db.execute("SELECT id, code, name, type FROM account WHERE code=?", (code,)).fetchone()
        if not head:
            raise ErpError("This head was not found")
        seed, sargs = "SELECT id FROM account WHERE code=?", (code,)
    accs = _accounts(db)
    rows = [dict(r) for r in db.execute(
        "WITH RECURSIVE t(id) AS (" + seed + " UNION ALL SELECT a.id FROM account a JOIN t ON a.parent_id=t.id) "
        "SELECT a.id, a.code, a.name, a.type, a.party_id, p.city, p.phone, p.kind, "
        "COALESCE(SUM(CASE WHEN j.vdate < ? THEN jl.debit-jl.credit END),0) opening, "
        "COALESCE(SUM(CASE WHEN j.vdate >= ? THEN jl.debit END),0) dr, "
        "COALESCE(SUM(CASE WHEN j.vdate >= ? THEN jl.credit END),0) cr "
        "FROM account a JOIN t ON t.id=a.id LEFT JOIN party p ON p.id=a.party_id "
        "LEFT JOIN journal_line jl ON jl.account_id=a.id LEFT JOIN journal j ON j.id=jl.journal_id AND j.vdate<=? "
        "WHERE a.is_group=0 GROUP BY a.id ORDER BY a.code", tuple(sargs) + (f, f, f, t))]
    out, tot = [], {"opening": 0, "debit": 0, "credit": 0, "closing": 0}
    for r in rows:
        o, d, c = r["opening"], r["dr"], r["cr"]
        cl = o + d - c
        if not (o or d or c) and _q(ctx, "zero") != "1":
            continue
        h = _head(accs, r["id"]) or {}
        out.append({"account_id": r["id"], "code": r["code"], "name": r["name"], "party_id": r["party_id"], "city": r["city"] or "",
                    "phone": r["phone"] or "", "kind": r["kind"] or "", "head_code": h.get("code", ""), "head": h.get("name", ""),
                    "opening": _rs(o), "debit": _rs(d), "credit": _rs(c), "closing": _rs(cl)})
        for k, v in (("opening", o), ("debit", d), ("credit", c), ("closing", cl)):
            tot[k] += v
    return {"head": dict(head) if not isinstance(head, dict) else head, "from": f, "to": t, "rows": out, "totals": {k: _rs(v) for k, v in tot.items()}}


def trial_balance(ctx):
    db = _db()
    t = _date(_q(ctx, "to"), _today())
    accs = _accounts(db)
    parties = {r["id"]: dict(r) for r in db.execute("SELECT id, city, kind FROM party")}
    bal = {r[0]: r[1] for r in db.execute(
        "SELECT jl.account_id, SUM(jl.debit-jl.credit) FROM journal_line jl JOIN journal j ON j.id=jl.journal_id "
        "WHERE j.vdate<=? GROUP BY jl.account_id", (t,))}
    groups = {}
    for aid, a in sorted(accs.items(), key=lambda x: x[1]["code"]):
        if a["is_group"]:
            continue
        b = bal.get(aid, 0) or 0
        if not b and _q(ctx, "zero") != "1":
            continue
        h = _head(accs, aid) or a
        g = groups.setdefault(h["code"], {"code": h["code"], "name": h["name"], "type": h.get("type") or a["type"],
                                          "debit": 0, "credit": 0, "rows": []})
        p = parties.get(a["party_id"]) or {}
        g["rows"].append({"account_id": aid, "code": a["code"], "name": a["name"], "party_id": a["party_id"], "city": p.get("city") or "",
                          "debit": _rs(b) if b > 0 else 0, "credit": _rs(-b) if b < 0 else 0})
        if b > 0:
            g["debit"] += b
        else:
            g["credit"] -= b
    out = sorted(groups.values(), key=lambda g: g["code"])
    td = sum(g["debit"] for g in out)
    tc = sum(g["credit"] for g in out)
    for g in out:
        g["debit"], g["credit"] = _rs(g["debit"]), _rs(g["credit"])
    return {"to": t, "groups": out, "total_debit": _rs(td), "total_credit": _rs(tc), "difference": _rs(td - tc), "balanced": td == tc}


# ---------------------------------------------------------------- aging (bill by bill, like "Balance Sheet for Recovery")
def _party_bills(db, p, to):
    """Open bills of one party on date `to`. Payments go first to the bills they were put against
    (allocation), the rest pays the oldest bills. Totals always agree with the party ledger."""
    side = 1 if p["kind"] == "customer" else -1
    if p["kind"] not in ("customer", "supplier", "transporter"):
        b = db.execute("SELECT COALESCE(SUM(jl.debit-jl.credit),0) FROM journal_line jl JOIN journal j ON j.id=jl.journal_id "
                       "WHERE jl.account_id=? AND j.vdate<=?", (p["account_id"], to)).fetchone()[0]
        side = 1 if b >= 0 else -1
    icols = _cols(db, "invoice")
    cd = "i.credit_days" if "credit_days" in icols else "NULL"
    rows = db.execute(
        "SELECT jl.id lid, jl.debit, jl.credit, jl.due_date, j.id jid, j.vno, j.vdate, j.vtype, j.voided, j.reversal_of, "
        "i.number inv_no, " + cd + " inv_cd "
        "FROM journal_line jl JOIN journal j ON j.id=jl.journal_id LEFT JOIN invoice i ON i.journal_id=j.id "
        "WHERE jl.account_id=? AND j.vdate<=? ORDER BY j.vdate, j.id, jl.id", (p["account_id"], to)).fetchall()
    ledger = sum(side * (r["debit"] - r["credit"]) for r in rows)
    per_j = {}
    for r in rows:
        if r["voided"] or r["reversal_of"] or (r["vtype"] or "") == "VOID":
            continue
        e = per_j.setdefault(r["jid"], {"jid": r["jid"], "net": 0, "best": None, "vno": r["vno"], "date": r["vdate"],
                                          "vtype": r["vtype"] or "", "inv_no": r["inv_no"], "inv_cd": r["inv_cd"], "pos": []})
        s = side * (r["debit"] - r["credit"])
        e["net"] += s
        if s > 0:
            e["pos"].append({"s": s, "lid": r["lid"], "due": r["due_date"]})
        if s > 0 and (e["best"] is None or s > e["best"]["s"]):
            e["best"] = {"s": s, "lid": r["lid"], "due": r["due_date"]}
    bills, pays = [], []
    for e in per_j.values():
        dues = {p_["due"] for p_ in e["pos"]}
        if e["net"] > 0 and len(dues) > 1:            # v12h: one sale bill in parts with different due dates: each part is its own bill
            paid = sum(p_["s"] for p_ in e["pos"]) - e["net"]
            for p_ in sorted(e["pos"], key=lambda x: (x["due"] or "", x["lid"])):
                v = min(paid, p_["s"]); paid -= v
                if p_["s"] - v > 0:
                    due = p_["due"] or e["date"]
                    bills.append({"lid": p_["lid"], "jid": e["jid"], "date": e["date"], "due": due,
                                  "number": e["inv_no"] or e["vno"], "vno": e["vno"], "credit_days": max(0, _days(e["date"], due)),
                                  "amount": p_["s"] - v, "open": p_["s"] - v})
        elif e["net"] > 0:
            due = (e["best"] or {}).get("due") or e["date"]
            bills.append({"lid": (e["best"] or {}).get("lid"), "jid": e["jid"], "date": e["date"], "due": due,
                          "number": e["inv_no"] or ("OPENING" if e["vtype"] == "OB" else e["vno"]), "vno": e["vno"],
                          "credit_days": e["inv_cd"] if e["inv_cd"] is not None else max(0, _days(e["date"], due)),
                          "amount": e["net"], "open": e["net"]})
        elif e["net"] < 0:
            pays.append({"jid": e["jid"], "left": -e["net"]})
    by_lid = {b["lid"]: b for b in bills if b["lid"]}
    by_jid = {x["jid"]: x for x in pays}
    if pays and by_lid:
        try:
            jids = list(by_jid)
            for k in range(0, len(jids), 400):
                chunk = jids[k:k + 400]
                for a in db.execute("SELECT journal_id, bill_line_id, amount FROM allocation WHERE journal_id IN (" + _in(chunk) + ") ORDER BY id", chunk):
                    b, x = by_lid.get(a["bill_line_id"]), by_jid.get(a["journal_id"])
                    if b and x:
                        n = min(a["amount"] or 0, b["open"], x["left"])
                        if n > 0:
                            b["open"] -= n
                            x["left"] -= n
        except Exception:
            pass
    pool = sum(x["left"] for x in pays)
    for b in sorted(bills, key=lambda b: (b["date"], b["jid"], b["due"] or "")):
        n = min(b["open"], pool)
        b["open"] -= n
        pool -= n
    open_bills = [b for b in bills if b["open"] > 0]
    diff = ledger - (sum(b["open"] for b in open_bills) - pool)
    return side, open_bills, pool, diff


MAIN_HEAD = {"customer": "1300", "supplier": "2100", "transporter": "2150"}


def aging(ctx):
    """v15t: every party with its head (the account group it sits in: Customers, OLD BAD DEBTS, NEW BAD DEBTS ...). head=<group id>
    gives one head only; the answer carries each head's totals, the heads in recovery order (the main head of the kind last)."""
    db = _db()
    to = _date(_q(ctx, "to"), _today())
    kind = _q(ctx, "kind", "customer")
    over = _q(ctx, "overdue") == "1"
    want = _q(ctx, "head")
    want = int(want) if want and str(want).isdigit() else None
    grp = {r["id"]: dict(r) for r in db.execute("SELECT id, code, name, parent_id FROM account WHERE is_group=1")}
    sql, args = ("SELECT p.id, p.name, p.kind, p.phone, p.city, p.credit_days, p.account_id, a.parent_id AS head_id FROM party p "
                 "LEFT JOIN account a ON a.id=p.account_id WHERE p.active=1 AND p.account_id IS NOT NULL"), []
    if kind != "all":
        sql += " AND p.kind=?"
        args.append(kind)
    if _q(ctx, "party_id"):
        sql += " AND p.id=?"
        args.append(int(_q(ctx, "party_id")))

    def under(hid, top):                      # is group hid the head "top" or inside it
        seen = 0
        while hid and seen < 20:
            if hid == top:
                return True
            hid = (grp.get(hid) or {}).get("parent_id")
            seen += 1
        return False
    out = []
    H = {}
    T = {"balance": 0, "due": 0, "count": 0, "advance": 0}
    B = {"not_due": 0, "d1_30": 0, "d31_60": 0, "d61_90": 0, "d90_plus": 0}
    for p in db.execute(sql + " ORDER BY p.name", args).fetchall():
        p = dict(p)
        hd = grp.get(p["head_id"]) or {"id": 0, "code": "", "name": "(no head)"}
        mine = want is None or under(p["head_id"], want)
        side, bills, adv, diff = _party_bills(db, p, to)
        rows, open_sum, due_sum = [], 0, 0
        pb = {"not_due": 0, "d1_30": 0, "d31_60": 0, "d61_90": 0, "d90_plus": 0}
        for b in bills:
            late = _days(b["due"], to)
            if over and late <= 0:
                continue
            due_amt = b["open"] if late > 0 else 0
            rows.append({"number": b["number"], "vno": b["vno"], "journal_id": b["jid"], "date": b["date"], "due_date": b["due"],
                         "credit_days": b["credit_days"], "days_age": _days(b["date"], to), "days_late": max(0, late),
                         "balance": _rs(b["open"]), "due": _rs(due_amt)})
            open_sum += b["open"]
            due_sum += due_amt
            key = "not_due" if late <= 0 else "d1_30" if late <= 30 else "d31_60" if late <= 60 else "d61_90" if late <= 90 else "d90_plus"
            pb[key] += b["open"]
        if over:
            adv, diff = 0, 0
        if not rows and not adv and abs(diff) < 1:
            continue
        bal = open_sum - adv + diff
        h = H.setdefault(hd["id"], {"id": hd["id"], "code": hd["code"], "name": hd["name"], "parties": 0, "balance": 0, "due": 0, "count": 0})
        h["parties"] += 1; h["balance"] += bal; h["due"] += due_sum; h["count"] += len(rows)
        if not mine:
            continue
        for k, v in pb.items():
            B[k] += v
        out.append({"party_id": p["id"], "name": p["name"], "kind": p["kind"], "phone": p["phone"] or "", "city": p["city"] or "",
                    "credit_days": p["credit_days"] or 0, "side": "receivable" if side > 0 else "payable",
                    "head_id": hd["id"], "head": hd["name"], "head_code": hd["code"],
                    "bills": rows, "advance": _rs(adv), "ledger_diff": _rs(diff) if abs(diff) >= 1 else 0,
                    "balance": _rs(bal), "due": _rs(due_sum), "count": len(rows)})
        T["balance"] += bal
        T["due"] += due_sum
        T["count"] += len(rows)
        T["advance"] += adv
    main = MAIN_HEAD.get(kind, "")
    order = lambda h: (h["code"] == main, h["code"] or "~", h["name"])      # recovery order: bad debts first, the main head last
    heads = [dict(h, balance=_rs(h["balance"]), due=_rs(h["due"])) for h in sorted(H.values(), key=order)]
    rank = {h["id"]: i for i, h in enumerate(heads)}
    out.sort(key=lambda x: (rank.get(x["head_id"], 99), x["name"].lower()))
    return {"to": to, "kind": kind, "overdue_only": over, "head": want or 0, "heads": heads, "parties": out,
            "totals": {"balance": _rs(T["balance"]), "due": _rs(T["due"]), "count": T["count"], "advance": _rs(T["advance"])},
            "buckets": {k: _rs(v) for k, v in B.items()}}


# ---------------------------------------------------------------- health check
def doctor(ctx):
    db = _db()
    n = lambda sql: db.execute(sql).fetchone()[0]
    return {"version": "7.0", "accounts": n("SELECT COUNT(*) FROM account"), "parties": n("SELECT COUNT(*) FROM party"),
            "journals": n("SELECT COUNT(*) FROM journal"), "invoices": n("SELECT COUNT(*) FROM invoice"),
            "ui_files": {k: os.path.exists(os.path.join(HERE, "static", k)) for k in ("cfm.css", "cfm.js")}}


def install(g):
    """Register the routes on the running server (g = server.py globals)."""
    global _G
    if g.get("_cfm_installed"):
        return
    _G = g
    route = g["route"]
    route("GET", "/ui/(cfm\\.css|cfm\\.js)")(ui_file)
    route("GET", "/api/cfm/doctor", "view")(doctor)
    route("GET", "/api/cfm/vouchers", "view")(vouchers)
    route("GET", "/api/cfm/journal/(\\d+)", "view")(journal_one)
    route("GET", "/api/cfm/cashbook", "view")(cashbook)
    route("GET", "/api/cfm/invoices", "view")(invoices)
    route("GET", "/api/cfm/invoice-lines", "view")(invoice_lines)
    route("GET", "/api/cfm/heads", "view")(heads)
    route("GET", "/api/cfm/head-statement", "reports")(head_statement)
    route("GET", "/api/cfm/tb", "reports")(trial_balance)
    route("GET", "/api/cfm/aging", "reports")(aging)
    g["_cfm_installed"] = True
