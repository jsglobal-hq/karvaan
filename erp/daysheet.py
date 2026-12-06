"""v15o: Daily sheet - the whole day's work on one page, for the owner and for the accountant who posts it in the manual books.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

For a day (or a few days):
1. Counter sales: per counter user - bills, sale, returns, net, how it was paid (cash, card / bank, udhaar), the drawer and its
   closing; and the counter's posting in short (one line per account, not one per bill).
2. Sale bills and purchase bills (not counter), with party and amount.
3. Cash book (Cash in Hand): opening, every entry in / out, closing; and Cash at Counter in short.
4. Bank / wallet book: every entry on the bank accounts.
5. Receipts, payments, expenses, journal vouchers and other entries, each with its accounts.
6. Account totals of the day: debit and credit of every account; total debit = total credit.
An entry made and reversed (voided / deleted) inside the same days is left out; a reversal of an older entry is shown."""
import datetime as dt

from .db import ErpError, rs

_G = {}
SECTIONS = (("RV", "Receipts (RV)"), ("PV", "Payments (PV)"), ("EV", "Expenses (EV)"), ("JV", "Journal vouchers (JV)"))


def _db():
    return _G["DB"]


def _d(s, name):
    try:
        return dt.date.fromisoformat(str(s)[:10]).isoformat()
    except Exception:
        raise ErpError("Choose a proper %s date" % name)


def sheet(db, frm=None, to=None):
    to = _d(to or dt.date.today().isoformat(), "to")
    frm = _d(frm or to, "from")
    if frm > to:
        frm, to = to, frm
    if (dt.date.fromisoformat(to) - dt.date.fromisoformat(frm)).days > 31:
        raise ErpError("Choose up to 31 days at a time")
    js = db.execute("SELECT * FROM journal WHERE vdate BETWEEN ? AND ? ORDER BY vdate, id", (frm, to)).fetchall()
    ids = {j["id"] for j in js}
    rev = {j["reversal_of"]: j["id"] for j in js if j["reversal_of"]}
    skip = set()
    for j in js:
        if j["voided"] and j["id"] in rev:                 # made and reversed inside these days: nothing to post
            skip.add(j["id"]); skip.add(rev[j["id"]])
    keep = [j for j in js if j["id"] not in skip]
    acc = {r["id"]: r for r in db.execute("SELECT a.id, a.code, a.name, a.type, p.code pcode FROM account a LEFT JOIN account p ON p.id=a.parent_id")}
    lines = {}
    if keep:
        kid = [j["id"] for j in keep]
        for i in range(0, len(kid), 500):
            part = kid[i:i + 500]
            for l in db.execute("SELECT * FROM journal_line WHERE journal_id IN (%s) ORDER BY id" % ",".join("?" * len(part)), part):
                lines.setdefault(l["journal_id"], []).append(l)
    inv_ids = [j["ref_id"] for j in keep if j["ref_type"] == "invoice" and j["ref_id"]]
    inv = {}
    for i in range(0, len(inv_ids), 500):
        part = inv_ids[i:i + 500]
        for r in db.execute("SELECT i.*, p.name pname FROM invoice i LEFT JOIN party p ON p.id=i.party_id WHERE i.id IN (%s)" % ",".join("?" * len(part)), part):
            inv[r["id"]] = r

    def lab(a):
        x = acc.get(a)
        return (x["code"] + " " + x["name"]) if x else "?"

    def nm(a):                                   # v15o2: plain account name for the simple sheet
        x = acc.get(a)
        return x["name"] if x else "?"

    def jrow(j):
        ls = lines.get(j["id"], [])
        return {"vno": j["vno"], "date": j["vdate"], "type": j["vtype"], "narration": j["narration"] or "", "by": j["created_by"] or "",
                "amount": rs(sum(l["debit"] for l in ls)),
                "lines": [{"account": lab(l["account_id"]), "name": nm(l["account_id"]), "debit": rs(l["debit"]), "credit": rs(l["credit"]), "memo": l["memo"] or ""} for l in ls]}

    def kind(j):
        if j["ref_type"] == "invoice" and j["ref_id"] in inv:
            v = inv[j["ref_id"]]
            if (v["kind_note"] or "") in ("POS", "POSR"):
                return "counter"
            return {"SI": "sale", "SR": "sale", "PI": "purchase", "PR": "purchase"}.get(v["doc_type"], "other")
        if j["ref_type"] in ("pos_pay",):
            return "counter"
        if j["ref_type"] == "counter_cash":
            return "counter_cash"
        if j["reversal_of"]:
            return "reversal"
        if j["vtype"] == "OB":
            return "opening"
        return j["vtype"] if j["vtype"] in dict(SECTIONS) else "other"

    groups = {}
    for j in keep:
        groups.setdefault(kind(j), []).append(j)

    # 1. counter: per user from the bills, and the posting in short
    cash_code = None
    try:
        from . import ext12 as X
        cash_code = X.counter_accounts(db)[0]
    except Exception:
        pass
    users = {}
    for v in db.execute("SELECT * FROM invoice WHERE kind_note IN ('POS','POSR') AND status='posted' AND doc_date BETWEEN ? AND ?", (frm, to)):
        u = users.setdefault(v["created_by"] or "", {"bills": 0, "sale": 0, "returns": 0, "returns_n": 0, "udhaar": 0, "card_bank": 0, "counters": set()})
        u["counters"].add((v["counter"] if "counter" in v.keys() else "") or "")
        if v["doc_type"] == "SI":
            u["bills"] += 1; u["sale"] += v["total"]
            if v["party_id"]:
                u["udhaar"] += v["total"] - v["paid"]
            if cash_code and v["cash_account"] and v["cash_account"] != cash_code and v["paid"]:
                u["card_bank"] += v["paid"]
        else:
            u["returns_n"] += 1; u["returns"] += v["total"]
    try:
        for r in db.execute("SELECT i.created_by, SUM(l.debit) FROM journal j JOIN journal_line l ON l.journal_id=j.id JOIN invoice i ON i.id=j.ref_id "
                            "WHERE j.ref_type='pos_pay' AND j.voided=0 AND l.debit>0 AND i.status='posted' AND i.doc_date BETWEEN ? AND ? GROUP BY 1", (frm, to)):
            if (r[0] or "") in users:
                users[r[0] or ""]["card_bank"] += r[1] or 0
    except Exception:
        pass
    crow = []
    for u, x in sorted(users.items()):
        net = x["sale"] - x["returns"]
        cr = {"user": u, "counter": " + ".join(sorted(c for c in x["counters"] if c)), "bills": x["bills"], "sale": rs(x["sale"]), "returns_n": x["returns_n"], "returns": rs(x["returns"]), "net": rs(net),
              "udhaar": rs(x["udhaar"]), "card_bank": rs(x["card_bank"]), "cash": rs(net - x["udhaar"] - x["card_bank"])}
        if frm == to:
            try:
                s = X.cash_summary(db, u, frm)
                closes = [e for e in s.get("entries", []) if e.get("kind") == "close"]
                cr.update(counted=round(sum(e["amount"] for e in closes), 2) if closes else None, short_over=s.get("short_over", 0),
                          not_closed=s.get("expected", 0), taken_out=s.get("taken_out", 0), paid_out=s.get("paid_out", 0))
            except Exception:
                pass
        crow.append(cr)
    ctot = {k: round(sum(r[k] for r in crow), 2) for k in ("bills", "sale", "returns", "net", "udhaar", "card_bank", "cash")}
    post = {}
    for j in groups.get("counter", []):
        for l in lines.get(j["id"], []):
            p = post.setdefault(l["account_id"], [0, 0])
            p[0] += l["debit"]; p[1] += l["credit"]
    cpost = [{"account": lab(a), "debit": rs(d), "credit": rs(c)} for a, (d, c) in sorted(post.items(), key=lambda x: acc.get(x[0], {"code": ""})["code"]) if d or c]

    # 2. sale and purchase bills
    def bills(kind_):
        out = []
        for j in groups.get(kind_, []):
            v = inv[j["ref_id"]]
            r = jrow(j)
            r.update(number=v["number"], doc=v["doc_type"], party=v["pname"] or "", total=rs(v["total"]), paid=rs(v["paid"]))
            out.append(r)
        return out

    # 3 / 4. cash book and bank book
    def opening(code):
        a = next((k for k, x in acc.items() if x["code"] == code), None)
        if not a:
            return None, 0
        return a, db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND j.vdate<?",
                             (a, frm)).fetchone()[0]

    def book(aid, open_bal, short_counter=True):
        for j in keep:                         # v15p4: an opening balance entry is the book's opening, not the day's work
            if kind(j) == "opening":
                open_bal += sum(l["debit"] - l["credit"] for l in lines.get(j["id"], []) if l["account_id"] == aid)
        rows, bal, cin, cout, ctr = [], open_bal, 0, 0, [0, 0, 0]
        if short_counter:                      # the counter bills in one line, first (they come in before the drawer is closed)
            for j in keep:
                if kind(j) == "counter":
                    mine = [l for l in lines.get(j["id"], []) if l["account_id"] == aid]
                    if mine:
                        ctr[0] += sum(l["debit"] for l in mine); ctr[1] += sum(l["credit"] for l in mine); ctr[2] += 1
            if ctr[2]:
                bal += ctr[0] - ctr[1]; cin += ctr[0]; cout += ctr[1]
                rows.append({"date": to if frm == to else "", "vno": "", "narration": "Counter bills paid by card / bank (%d)" % ctr[2] if aid != a_ctr else "Counter bills (%d entries) - in short" % ctr[2],
                             "against": "Counter sale",
                             "in": rs(ctr[0]), "out": rs(ctr[1]), "balance": rs(bal)})
        for j in keep:
            ls = lines.get(j["id"], [])
            mine = [l for l in ls if l["account_id"] == aid]
            if not mine:
                continue
            d = sum(l["debit"] for l in mine); c = sum(l["credit"] for l in mine)
            if short_counter and kind(j) == "counter" or kind(j) == "opening":
                continue
            bal += d - c; cin += d; cout += c
            oth = {}
            for l in ls:
                if l["account_id"] != aid:
                    oth[l["account_id"]] = oth.get(l["account_id"], 0) + l["debit"] - l["credit"]
            if len(oth) <= 1:
                against = ", ".join(nm(a) for a in oth)
            else:                                # a mixed entry: every other account with its amount, so nothing is missed
                against = "; ".join("%s %s %s" % (nm(a), "Dr" if v > 0 else "Cr", format(rs(abs(v)), ",.2f")) for a, v in oth.items() if v)
            rows.append({"date": j["vdate"], "vno": j["vno"], "narration": j["narration"] or "", "against": against[:400],
                         "in": rs(d), "out": rs(c), "balance": rs(bal)})
        return {"opening": rs(open_bal), "in": rs(cin), "out": rs(cout), "closing": rs(bal), "rows": rows}

    a_ctr = next((k for k, x in acc.items() if cash_code and x["code"] == cash_code), None)
    a1100, o1100 = opening("1100")
    cashbook = dict(book(a1100, o1100), account=lab(a1100)) if a1100 else None
    counterbook = None
    if cash_code:
        a1105, o1105 = opening(cash_code)
        if a1105:
            counterbook = dict(book(a1105, o1105), account=lab(a1105))
    banks = []
    for aid, x in sorted(acc.items(), key=lambda kv: kv[1]["code"]):
        if x["pcode"] != "1200":
            continue
        if not any(l["account_id"] == aid for j in keep if kind(j) != "opening" for l in lines.get(j["id"], [])):
            continue                           # v15p4: only the banks that had work in these days
        _, ob = opening(x["code"])
        banks.append(dict(book(aid, ob), account=lab(aid)))

    # 6. account totals (opening balances are not the day's work: left out here, shown as one line)
    tot = {}
    for j in keep:
        if kind(j) == "opening":
            continue
        for l in lines.get(j["id"], []):
            t = tot.setdefault(l["account_id"], [0, 0])
            t[0] += l["debit"]; t[1] += l["credit"]
    atot = [{"account": lab(a), "debit": rs(d), "credit": rs(c)} for a, (d, c) in sorted(tot.items(), key=lambda x: acc.get(x[0], {"code": ""})["code"]) if d or c]
    td, tc = sum(v[0] for v in tot.values()), sum(v[1] for v in tot.values())
    vouchers = [{"key": k, "title": t, "rows": [jrow(j) for j in groups.get(k, [])]} for k, t in SECTIONS]
    vouchers.append({"key": "counter_cash", "title": "Counter cash (closings, cash taken out / paid out of the drawer)", "rows": [jrow(j) for j in groups.get("counter_cash", [])]})
    vouchers.append({"key": "reversal", "title": "Reversals of older entries (deleted / voided)", "rows": [jrow(j) for j in groups.get("reversal", [])]})
    vouchers.append({"key": "other", "title": "Other entries", "rows": [jrow(j) for j in groups.get("other", [])]})
    sales, purchases = bills("sale"), bills("purchase")
    # v15o2: the simple sheet - journal vouchers that touch no cash and no bank (the rest are in the cash / bank book already)
    money = {a1100} | {k for k, x in acc.items() if x["pcode"] == "1200"}
    jvs = [jrow(j) for k in ("JV", "RV", "PV", "EV", "counter_cash", "reversal", "other") for j in groups.get(k, [])
           if not any(l["account_id"] in money for l in lines.get(j["id"], []))]
    jvs.sort(key=lambda r: (r["date"], r["vno"]))
    cudh = [{"number": v["number"], "party": v["pname"] or "", "user": v["created_by"] or "", "total": rs(v["total"]), "paid": rs(v["paid"]),
             "udhaar": rs(v["total"] - v["paid"])}
            for v in db.execute("SELECT i.*, p.name pname FROM invoice i LEFT JOIN party p ON p.id=i.party_id WHERE i.kind_note='POS' AND i.doc_type='SI' "
                                "AND i.status='posted' AND i.party_id IS NOT NULL AND i.doc_date BETWEEN ? AND ? ORDER BY i.id", (frm, to))]
    try:
        crec = [{"date": r[0], "user": r[1] or "", "party": r[2] or "", "amount": rs(r[3])} for r in db.execute(
            "SELECT r.rdate, r.username, p.name, r.amount FROM pos_receipt r JOIN journal j ON j.id=r.journal_id LEFT JOIN party p ON p.id=r.party_id "
            "WHERE j.voided=0 AND r.rdate BETWEEN ? AND ? ORDER BY r.id", (frm, to))]
    except Exception:
        crec = []
    return {"jvs": jvs, "counter_udhaar": cudh, "counter_received": crec,"from": frm, "to": to, "company": "",
            "summary": {"counter_net": ctot["net"], "counter_bills": ctot["bills"], "sales": rs(sum(to_p(r) for r in sales if r["doc"] == "SI")),
                        "sale_returns": rs(sum(to_p(r) for r in sales if r["doc"] == "SR")), "purchases": rs(sum(to_p(r) for r in purchases if r["doc"] == "PI")),
                        "purchase_returns": rs(sum(to_p(r) for r in purchases if r["doc"] == "PR")),
                        "entries": len(keep) - len(groups.get("opening", [])), "left_out": len(skip)},
            "opening": {"count": len(groups.get("opening", [])), "amount": rs(sum(sum(l["debit"] for l in lines.get(j["id"], [])) for j in groups.get("opening", [])))},
            "counter": {"rows": crow, "total": ctot, "posting": cpost},
            "sales": sales, "purchases": purchases, "cashbook": cashbook, "counterbook": counterbook, "banks": banks,
            "vouchers": vouchers, "accounts": atot, "total_debit": rs(td), "total_credit": rs(tc), "balanced": td == tc}


def to_p(r):
    return int(round(r["total"] * 100))


def api_sheet(ctx):
    q = ctx.get("q") or {}

    def g(k):
        v = q.get(k)
        return (v[0] if isinstance(v, list) else v) or ""
    out = sheet(_db(), g("from"), g("to"))
    try:
        from .db import setting
        out["company"] = setting(_db(), "company", "Karvaan")
    except Exception:
        pass
    return out


def install(g):
    if g.get("_v15o_daysheet"):
        return
    g["_v15o_daysheet"] = True
    _G["DB"] = g["DB"]
    g["route"]("GET", "/api/daysheet", "reports")(api_sheet)
    from .counters import ui_file
    g["route"]("GET", "/ui/(daysheet\\.js)")(ui_file)
