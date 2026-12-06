"""Reports: ledger, trial balance, profit and loss, balance sheet, aging, day book, dashboard."""
import datetime as dt
from .db import ErpError, rs, DEBIT_NORMAL
from .acct import account, _date

def _sum_by_account(db, frm=None, to=None):
    q, a = "SELECT l.account_id, SUM(l.debit) d, SUM(l.credit) c FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE 1=1", []
    if frm: q += " AND j.vdate>=?"; a.append(frm)
    if to: q += " AND j.vdate<=?"; a.append(to)
    return {r["account_id"]: (r["d"] or 0, r["c"] or 0) for r in db.execute(q + " GROUP BY l.account_id", a)}

def ledger(db, account_id, frm=None, to=None):
    acc = account(db, int(account_id))
    frm = _date(frm) if frm else None; to = _date(to) if to else None
    opening = 0
    if frm:
        r = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND j.vdate<?", (acc["id"], frm)).fetchone()
        opening = r[0]
    q = "SELECT l.*, j.vdate, j.vno, j.vtype, j.narration, j.voided FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=?"
    a = [acc["id"]]
    if frm: q += " AND j.vdate>=?"; a.append(frm)
    if to: q += " AND j.vdate<=?"; a.append(to)
    bal, rows, td, tc = opening, [], 0, 0
    for r in db.execute(q + " ORDER BY j.vdate, j.id, l.id", a):
        bal += r["debit"] - r["credit"]; td += r["debit"]; tc += r["credit"]
        rows.append({"date": r["vdate"], "vno": r["vno"], "vtype": r["vtype"], "narration": ((r["narration"] + " (" + r["memo"] + ")") if r["narration"] and r["memo"] else (r["narration"] or r["memo"])),
                     "debit": rs(r["debit"]), "credit": rs(r["credit"]), "balance": rs(bal), "voided": bool(r["voided"]), "journal_id": r["journal_id"]})
    return {"account": {"id": acc["id"], "code": acc["code"], "name": acc["name"], "type": acc["type"]},
            "opening": rs(opening), "rows": rows, "total_debit": rs(td), "total_credit": rs(tc), "closing": rs(bal),
            "note": "Balance is shown as debit minus credit. Positive = Dr, negative = Cr."}

def _rolled(db, sums, detail=False):
    """Account rows with balances. Party accounts are rolled into their control group unless detail."""
    accs = {r["id"]: r for r in db.execute("SELECT * FROM account")}
    out = {}
    for aid, (d, c) in sums.items():
        a = accs[aid]
        if a["party_id"] and not detail and a["parent_id"]: a = accs[a["parent_id"]]
        k = a["id"]
        o = out.setdefault(k, {"code": a["code"], "name": a["name"], "type": a["type"], "d": 0, "c": 0})
        o["d"] += d; o["c"] += c
    return sorted(out.values(), key=lambda x: x["code"])

def trial_balance(db, to=None, detail=False):
    to = _date(to) if to else None
    rows, td, tc = [], 0, 0
    for o in _rolled(db, _sum_by_account(db, None, to), detail):
        net = o["d"] - o["c"]
        if net == 0: continue
        d, c = (net, 0) if net > 0 else (0, -net)
        td += d; tc += c
        rows.append({"code": o["code"], "name": o["name"], "type": o["type"], "debit": rs(d), "credit": rs(c)})
    return {"as_of": to, "rows": rows, "total_debit": rs(td), "total_credit": rs(tc), "balanced": td == tc}

def profit_loss(db, frm, to):
    frm, to = _date(frm), _date(to)
    inc, exp, ti, te = [], [], 0, 0
    for o in _rolled(db, _sum_by_account(db, frm, to), True):
        if o["type"] == "income":
            v = o["c"] - o["d"]; ti += v; inc.append({"code": o["code"], "name": o["name"], "amount": rs(v)})
        elif o["type"] == "expense":
            v = o["d"] - o["c"]; te += v; exp.append({"code": o["code"], "name": o["name"], "amount": rs(v)})
    return {"from": frm, "to": to, "income": inc, "expenses": exp, "total_income": rs(ti), "total_expenses": rs(te), "net_profit": rs(ti - te)}

def balance_sheet(db, as_of):
    as_of = _date(as_of)
    A, L, E, ta, tl, te, earn = [], [], [], 0, 0, 0, 0
    for o in _rolled(db, _sum_by_account(db, None, as_of), False):
        net = o["d"] - o["c"]
        if o["type"] == "asset": ta += net; A.append({"code": o["code"], "name": o["name"], "amount": rs(net)})
        elif o["type"] == "liability": tl -= net; L.append({"code": o["code"], "name": o["name"], "amount": rs(-net)})
        elif o["type"] == "equity": te -= net; E.append({"code": o["code"], "name": o["name"], "amount": rs(-net)})
        elif o["type"] == "income": earn -= net
        elif o["type"] == "expense": earn -= net
    E.append({"code": "", "name": "Profit to date (not yet closed)", "amount": rs(earn)}); te += earn
    return {"as_of": as_of, "assets": A, "liabilities": L, "equity": E, "total_assets": rs(ta), "total_liabilities": rs(tl),
            "total_equity": rs(te), "balanced": ta == tl + te}

BUCKETS = ("not_due", "d1_30", "d31_60", "d61_90", "d90_plus")

def _bucket(days):
    return "not_due" if days <= 0 else "d1_30" if days <= 30 else "d31_60" if days <= 60 else "d61_90" if days <= 90 else "d90_plus"

def aging(db, as_of, kind="customer"):
    """Open bills bucketed by days past due. Receipts and payments settle the bills chosen when they were entered;
    anything not matched to a bill settles the oldest bills first (see bills.py)."""
    from . import bills as B
    as_of = _date(as_of); asd = dt.date.fromisoformat(as_of)
    if kind not in ("customer", "supplier", "transporter"): raise ErpError("Kind must be customer, supplier or transporter")
    rows, tot = [], {b: 0 for b in BUCKETS}; tot.update(total=0, advance=0)
    for p in db.execute("SELECT * FROM party WHERE kind=? AND active=1 ORDER BY name", (kind,)).fetchall():
        bl, adv = B.open_items(db, p, as_of)
        row = {b: 0 for b in BUCKETS}
        for x in bl:
            if x["open"]: row[_bucket((asd - dt.date.fromisoformat(x["due_date"])).days)] += x["open"]
        row["advance"] = adv
        row["total"] = sum(row[b] for b in BUCKETS)
        if row["total"] or row["advance"]:
            rows.append({"party_id": p["id"], "party": p["name"], "phone": p["phone"], "credit_limit": rs(p["credit_limit"]),
                         "over_limit": bool(p["credit_limit"] and row["total"] > p["credit_limit"]), **{k: rs(v) for k, v in row.items()}})
            for k in tot: tot[k] += row[k]
    return {"as_of": as_of, "kind": kind, "rows": rows, "totals": {k: rs(v) for k, v in tot.items()},
            "buckets": ["Not due", "1-30 days", "31-60 days", "61-90 days", "Over 90 days"]}

def daybook(db, frm, to, vtype=None):
    frm, to = _date(frm), _date(to)
    out = []
    for j in db.execute("SELECT * FROM journal WHERE vdate BETWEEN ? AND ?" + (" AND vtype=?" if vtype else "") + " ORDER BY vdate, id", (frm, to, vtype) if vtype else (frm, to)).fetchall():
        ls = db.execute("SELECT a.name, a.code, l.debit, l.credit FROM journal_line l JOIN account a ON a.id=l.account_id WHERE l.journal_id=?", (j["id"],)).fetchall()
        out.append({"id": j["id"], "vno": j["vno"], "date": j["vdate"], "type": j["vtype"], "narration": j["narration"], "voided": bool(j["voided"]),
                    "by": j["created_by"], "approved_by": j["approved_by"] if "approved_by" in j.keys() else None, "amount": rs(sum(l["debit"] for l in ls)),
                    "lines": [{"account": l["name"], "debit": rs(l["debit"]), "credit": rs(l["credit"])} for l in ls]})
    return out

def _bal(db, code, to=None):
    a = account(db, code)
    ids = [a["id"]] if not a["is_group"] else [r[0] for r in db.execute("SELECT id FROM account WHERE parent_id=?", (a["id"],))]
    s = _sum_by_account(db, None, to)
    return sum(s.get(i, (0, 0))[0] - s.get(i, (0, 0))[1] for i in ids)

def dashboard(db, today):
    today = _date(today); month = today[:8] + "01"
    pl = profit_loss(db, month, today)
    cust, sup = aging(db, today, "customer"), aging(db, today, "supplier")
    top = sorted(cust["rows"], key=lambda r: -r["total"])[:5]
    return {"cash": rs(_bal(db, "1100", today)), "bank": rs(_bal(db, "1200", today)), "receivable": cust["totals"]["total"],
            "payable": sup["totals"]["total"], "month_income": pl["total_income"], "month_expenses": pl["total_expenses"],
            "month_profit": pl["net_profit"], "overdue_customers": [r for r in cust["rows"] if r["d1_30"] + r["d31_60"] + r["d61_90"] + r["d90_plus"] > 0][:5],
            "top_debtors": top, **today_figures(db, today)}

def today_figures(db, day):
    """Today's sale (after returns), the profit on it (sale minus cost of the goods), and the stock value."""
    r = db.execute("SELECT COALESCE(SUM(CASE WHEN i.doc_type='SR' THEN -l.net ELSE l.net END),0), COALESCE(SUM(CASE WHEN i.doc_type='SR' THEN -l.cost ELSE l.cost END),0) "
                   "FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE i.status='posted' AND i.doc_type IN ('SI','SR') AND i.doc_date=?", (day,)).fetchone()
    pos = db.execute("SELECT COUNT(*), COALESCE(SUM(total),0) FROM invoice WHERE kind_note='POS' AND status='posted' AND doc_date=?", (day,)).fetchone()
    bills = db.execute("SELECT COUNT(*) FROM invoice WHERE doc_type='SI' AND status='posted' AND doc_date=?", (day,)).fetchone()[0]
    sv = db.execute("SELECT COALESCE(SUM(value),0) FROM stock_move").fetchone()[0]
    pend = db.execute("SELECT COUNT(*) FROM pending WHERE status='pending'").fetchone()[0]
    return {"today_sales": rs(r[0]), "today_cost": rs(r[1]), "today_profit": rs(r[0] - r[1]), "today_bills": bills, "today_pos_bills": pos[0],
            "today_pos_sales": rs(pos[1]), "stock_value": rs(sv), "pending_approvals": pend}

def cashbook(db, frm, to, account="all"):
    """Cash book: receipts on the left (debit), payments on the right (credit), running balance, and a closing line for every day.
    account = 'all' (cash + all banks), or one account code like 1100."""
    frm, to = _date(frm), _date(to)
    if account == "all":
        ids = [r["id"] for r in db.execute("SELECT id FROM account WHERE is_group=0 AND type='asset' AND (code='1100' OR code LIKE '12__') ORDER BY code")]
        title = "Cash and bank (all)"
    else:
        a = account_by(db, account); ids = [a["id"]]; title = a["name"]
    ph = ",".join("?" * len(ids))
    opening = db.execute(f"SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id IN ({ph}) AND j.vdate<?", (*ids, frm)).fetchone()[0]
    bal, rows, days, cur = opening, [], [], None
    q = (f"SELECT l.*, j.vdate, j.vno, j.vtype, j.narration, j.voided, a.name an FROM journal_line l JOIN journal j ON j.id=l.journal_id JOIN account a ON a.id=l.account_id "
         f"WHERE l.account_id IN ({ph}) AND j.vdate BETWEEN ? AND ? ORDER BY j.vdate, j.id, l.id")
    for l in db.execute(q, (*ids, frm, to)).fetchall():
        oth = db.execute("SELECT a.name, a.code, a.party_id FROM journal_line x JOIN account a ON a.id=x.account_id WHERE x.journal_id=? AND x.account_id NOT IN (" + ph + ")", (l["journal_id"], *ids)).fetchall()
        others = [r["name"] for r in oth if r["party_id"]]
        if not others:
            others = [r["name"] for r in oth if r["code"] not in ("5100", "1410", "1420", "1430")] or [r["name"] for r in oth]
            if l["vtype"] in ("SI", "SR") and [r for r in oth if r["code"] == "4100"]: others = ["Walk-in customer (cash sale)" if l["vtype"] == "SI" else "Walk-in customer (refund)"]
        if cur and cur["date"] != l["vdate"]: cur["closing"] = rs(bal); days.append(cur); cur = None
        if not cur: cur = {"date": l["vdate"], "opening": rs(bal), "receipts": 0, "payments": 0}
        bal += l["debit"] - l["credit"]; cur["receipts"] += l["debit"]; cur["payments"] += l["credit"]
        rows.append({"date": l["vdate"], "vno": l["vno"], "vtype": l["vtype"], "particulars": ", ".join(sorted(set(others))) or l["an"], "narration": l["narration"],
                     "account": l["an"], "receipt": rs(l["debit"]), "payment": rs(l["credit"]), "balance": rs(bal), "voided": bool(l["voided"]), "journal_id": l["journal_id"]})
    if cur: cur["closing"] = rs(bal); days.append(cur)
    for d in days: d["receipts"], d["payments"] = rs(d["receipts"]), rs(d["payments"])
    return {"title": title, "from": frm, "to": to, "opening": rs(opening), "rows": rows, "days": days, "closing": rs(bal),
            "total_receipts": rs(sum(int(round(r["receipt"] * 100)) for r in rows)), "total_payments": rs(sum(int(round(r["payment"] * 100)) for r in rows))}

def account_by(db, ref):
    return account(db, ref)

def aging_bills(db, as_of, party_id):
    """Bill-wise open items for one party, so you can see exactly which bills are unpaid and how late."""
    from . import bills as B
    as_of = _date(as_of); asd = dt.date.fromisoformat(as_of)
    p = db.execute("SELECT * FROM party WHERE id=?", (int(party_id),)).fetchone()
    if not p: raise ErpError("Party not found")
    bl, adv = B.open_items(db, p, as_of)
    out = []
    for b in bl:
        if b["open"]:
            days = (asd - dt.date.fromisoformat(b["due_date"])).days
            out.append({"vno": b["vno"], "invoice": b["invoice"], "date": b["date"], "due_date": b["due_date"], "narration": b["narration"],
                        "amount": rs(b["amount"]), "open": rs(b["open"]), "days_late": max(days, 0),
                        "bucket": ["Not due", "1-30 days", "31-60 days", "61-90 days", "Over 90 days"][BUCKETS.index(_bucket(days))]})
    return {"party": p["name"], "kind": p["kind"], "as_of": as_of, "bills": out, "advance": rs(adv), "total_open": rs(sum(int(round(b["open"] * 100)) for b in out))}
