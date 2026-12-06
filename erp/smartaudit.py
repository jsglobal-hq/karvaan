"""Smart audit: automatic checks over the books that catch the usual mistakes and misuse.
Each finding has a level (high / medium / low), the check name, plain-words detail and the voucher or bill to open."""
import datetime as dt, difflib, re
import difflib as _dl                  # v18x7: always the real difflib (speed.py swaps the name 'difflib' above)
from collections import Counter
from .db import rs, qn, setting
from . import inventory as I, reports as R


def _f(out, level, check, detail, date="", ref="", jid=None, inv=None, by=""):
    out.append({"level": level, "check": check, "detail": detail, "date": date or "", "ref": ref or "", "journal_id": jid, "invoice_id": inv, "by": by or ""})


_NUM = re.compile(r"\d+")
_ALIKE = {}


def _alike_pairs(names):
    """v18x7 (Manesh 29-11-2026, "smart audit ko tez karna ... krdo"): the look-alike names check took ~10 of the audit's 12
    seconds (16,000 item and party names, 640,000 comparisons on every run, and the audit runs for My work, the Smart audit
    screen and the bot). Same answer as before (speed.py v11d rules: names whose numbers differ are never look-alikes, then
    difflib's two quick bounds, then its full ratio above 0.92), but each name is cleaned once, the cheap tests come first,
    and the answer for the same list of names is kept: it is worked out again only when a name is added or changed.
    Gives the (i, j) places of the look-alike pairs, in the same order as before."""
    key = tuple(names)
    hit = _ALIKE.get(key)
    if hit is not None:
        return hit
    norm = [re.sub(r"[^a-z0-9]", "", (n or "").lower()) for n in key]
    nums = [_NUM.findall(a) for a in norm]
    cnt = {}
    pairs = []
    n_ = len(norm)
    for i in range(n_):
        a = norm[i]
        if not a:
            continue
        la = len(a)
        for j in range(i + 1, min(i + 40, n_)):
            b = norm[j]
            if not b:
                continue
            if a == b:
                pairs.append((i, j))
                continue
            if la <= 4 or nums[i] != nums[j]:
                continue
            lb = len(b)
            if 2.0 * min(la, lb) / (la + lb) <= 0.92:                  # difflib real_quick_ratio
                continue
            ca = cnt.get(i)
            if ca is None:
                ca = cnt[i] = Counter(a)
            cb = cnt.get(j)
            if cb is None:
                cb = cnt[j] = Counter(b)
            if 2.0 * sum((ca & cb).values()) / (la + lb) <= 0.92:      # difflib quick_ratio
                continue
            if _dl.SequenceMatcher(None, a, b).ratio() > 0.92:
                pairs.append((i, j))
    if len(_ALIKE) >= 4:
        _ALIKE.clear()
    _ALIKE[key] = pairs
    return pairs


def run(db, frm, to):
    _LOCAL = dt.timedelta(seconds=__import__('erp.pktime', fromlist=['x']).offset_now())
    frm, to = R._date(frm), R._date(to)
    out = []
    pname = {r["account_id"]: r["name"] for r in db.execute("SELECT account_id, name FROM party")}

    # 1. the same bill entered twice (same party, same amount, within 3 days)
    inv = db.execute("SELECT i.*, p.name pn FROM invoice i LEFT JOIN party p ON p.id=i.party_id WHERE i.status='posted' AND i.doc_date BETWEEN ? AND ? "
                     "AND (i.kind_note IS NULL OR i.kind_note<>'POS') ORDER BY i.doc_type, i.party_id, i.total, i.doc_date", (frm, to)).fetchall()
    for a, b in zip(inv, inv[1:]):
        if a["doc_type"] == b["doc_type"] and a["party_id"] == b["party_id"] and a["party_id"] and a["total"] == b["total"] \
                and abs((dt.date.fromisoformat(b["doc_date"]) - dt.date.fromisoformat(a["doc_date"])).days) <= 3:
            same = [tuple(r) for r in db.execute("SELECT item_id, qty, rate FROM invoice_line WHERE invoice_id=? ORDER BY item_id, qty", (a["id"],))] == \
                   [tuple(r) for r in db.execute("SELECT item_id, qty, rate FROM invoice_line WHERE invoice_id=? ORDER BY item_id, qty", (b["id"],))]
            _f(out, "high" if same else "medium", "Possible double bill",
               f"{a['number']} and {b['number']}: same party {a['pn']}, same total Rs {rs(a['total']):,.0f}" + (", same items and quantities" if same else "") + f" ({a['doc_date']} / {b['doc_date']})",
               b["doc_date"], b["number"], inv=b["id"], by=b["created_by"])

    # 2. the same receipt / payment entered twice
    pv = db.execute("SELECT j.id, j.vno, j.vdate, j.vtype, j.created_by, l.account_id, l.debit+l.credit amt FROM journal j JOIN journal_line l ON l.journal_id=j.id "
                    "WHERE j.vtype IN ('RV','PV','EV') AND j.voided=0 AND j.vdate BETWEEN ? AND ? AND l.account_id IN (SELECT account_id FROM party UNION SELECT id FROM account WHERE type='expense') "
                    "ORDER BY j.vtype, l.account_id, amt, j.vdate", (frm, to)).fetchall()
    for a, b in zip(pv, pv[1:]):
        if a["vtype"] == b["vtype"] and a["account_id"] == b["account_id"] and a["amt"] == b["amt"] and a["id"] != b["id"] \
                and abs((dt.date.fromisoformat(b["vdate"]) - dt.date.fromisoformat(a["vdate"])).days) <= 2:
            who = pname.get(a["account_id"]) or (db.execute("SELECT name FROM account WHERE id=?", (a["account_id"],)).fetchone() or [""])[0]
            _f(out, "high", "Possible double receipt / payment", f"{a['vno']} and {b['vno']}: {who}, Rs {rs(a['amt']):,.0f} twice ({a['vdate']} / {b['vdate']})",
               b["vdate"], b["vno"], jid=b["id"], by=b["created_by"])

    # 3. sold below cost / rate far from the list price
    for r in db.execute("SELECT i.id, i.number, i.doc_date, i.created_by, l.qty, l.rate, l.net, l.cost, it.name, it.brand, it.weight_kg, it.sale_price FROM invoice_line l "
                        "JOIN invoice i ON i.id=l.invoice_id JOIN item it ON it.id=l.item_id WHERE i.doc_type='SI' AND i.status='posted' AND i.doc_date BETWEEN ? AND ?", (frm, to)):
        lab = I._label(r)
        if r["cost"] and r["net"] < r["cost"]:
            _f(out, "high", "Sold below cost", f"{r['number']} {lab}: sold for Rs {rs(r['net']):,.0f}, cost Rs {rs(r['cost']):,.0f} (loss Rs {rs(r['cost'] - r['net']):,.0f})",
               r["doc_date"], r["number"], inv=r["id"], by=r["created_by"])
        elif r["sale_price"] and r["rate"] and abs(r["rate"] - r["sale_price"]) * 100 > 10 * r["sale_price"]:
            _f(out, "medium", "Rate far from the list price", f"{r['number']} {lab}: rate {rs(r['rate']):,.2f}, list price {rs(r['sale_price']):,.2f}",
               r["doc_date"], r["number"], inv=r["id"], by=r["created_by"])

    # 4. purchase rate jumped compared with the last purchase
    last = {}
    for r in db.execute("SELECT i.id, i.number, i.doc_date, i.created_by, l.item_id, l.rate, it.name, it.brand, it.weight_kg FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                        "JOIN item it ON it.id=l.item_id WHERE i.doc_type='PI' AND i.status='posted' AND i.doc_date<=? ORDER BY i.doc_date, i.id", (to,)):
        p = last.get(r["item_id"])
        if p and r["doc_date"] >= frm and p and abs(r["rate"] - p) * 100 > 10 * p:
            _f(out, "medium", "Purchase rate jumped", f"{r['number']} {I._label(r)}: rate {rs(r['rate']):,.2f}, last time {rs(p):,.2f}", r["doc_date"], r["number"], inv=r["id"], by=r["created_by"])
        last[r["item_id"]] = r["rate"]

    # 5. back-dated entries and entries late at night (night ones grouped per user per day)
    night = {}
    for j in db.execute("SELECT id, vno, vdate, created_at, created_by, vtype FROM journal WHERE vdate BETWEEN ? AND ? AND vtype NOT IN ('OB','VOID')", (frm, to)):
        try:
            made = dt.datetime.fromisoformat(j["created_at"])
        except (TypeError, ValueError):
            continue
        late = (made.date() - dt.date.fromisoformat(j["vdate"])).days
        if late > 3:
            _f(out, "medium", "Back-dated entry", f"{j['vno']} is dated {j['vdate']} but was entered on {made.date()} ({late} days later)", j["vdate"], j["vno"], jid=j["id"], by=j["created_by"])
        h = (made + _LOCAL).hour                                # stored in UTC, shown in the ERP's local time
        if h >= 23 or h < 6:
            k = (j["created_by"], (made + _LOCAL).date().isoformat())
            night.setdefault(k, []).append((j["vno"], f"{h:02d}:{made.minute:02d}", j["id"]))
    for (who, day), js in night.items():
        _f(out, "low", "Entries made at night", f"{who} entered {len(js)} entr{'y' if len(js) == 1 else 'ies'} at night on {day} (Pakistan time {js[0][1]}"
           + (f" to {js[-1][1]}" if len(js) > 1 else "") + "): " + ", ".join(x[0] for x in js[:8]) + (" ..." if len(js) > 8 else ""),
           day, js[0][0], jid=js[0][2], by=who)

    # 6. voids: who reverses a lot
    for r in db.execute("SELECT created_by, COUNT(*) n FROM journal WHERE vtype='VOID' AND vdate BETWEEN ? AND ? GROUP BY created_by HAVING n>=3", (frm, to)):
        _f(out, "medium", "Many voids", f"{r['created_by']} voided {r['n']} entries in this period", by=r["created_by"])

    # 7. big cash payments
    lim = int(setting(db, "audit_cash_limit", "500000") or 500000) * 100
    for r in db.execute("SELECT j.id, j.vno, j.vdate, j.created_by, l.credit FROM journal_line l JOIN journal j ON j.id=l.journal_id JOIN account a ON a.id=l.account_id "
                        "WHERE a.code='1100' AND l.credit>=? AND j.voided=0 AND j.vdate BETWEEN ? AND ?", (lim, frm, to)):
        _f(out, "low", "Big cash payment", f"{r['vno']}: Rs {rs(r['credit']):,.0f} paid in cash", r["vdate"], r["vno"], jid=r["id"], by=r["created_by"])

    # 8. cash in hand below zero on any day
    bal = 0
    for r in db.execute("SELECT j.vdate d, SUM(l.debit-l.credit) s FROM journal_line l JOIN journal j ON j.id=l.journal_id JOIN account a ON a.id=l.account_id WHERE a.code='1100' AND j.vdate<=? GROUP BY j.vdate ORDER BY j.vdate", (to,)):
        bal += r["s"]
        if bal < 0 and r["d"] >= frm:
            _f(out, "high", "Cash in hand below zero", f"On {r['d']} cash in hand was Rs {rs(bal):,.0f}. More cash was paid than there was.", r["d"]); break

    # 9. customers over the credit limit or very late
    ag = R.aging(db, to, "customer")
    for r in ag["rows"]:
        if r["over_limit"]: _f(out, "medium", "Over credit limit", f"{r['party']} owes Rs {r['total']:,.0f}, limit Rs {r['credit_limit']:,.0f}")
        if r["d90_plus"] > 0: _f(out, "medium", "Very late payment", f"{r['party']} has Rs {r['d90_plus']:,.0f} unpaid for more than 90 days past due")

    # 10. stock: negative, and books against stock
    for r in db.execute("SELECT m.item_id, m.godown_id, SUM(m.qty) q, it.name, it.brand, it.weight_kg, g.name gn FROM stock_move m JOIN item it ON it.id=m.item_id JOIN godown g ON g.id=m.godown_id GROUP BY m.item_id, m.godown_id HAVING q<0"):
        _f(out, "high", "Negative stock", f"{I._label(r)} in {r['gn']}: {qn(r['q']):g}")
    st = I.stock_summary(db)
    if abs(st["difference"]) >= 1: _f(out, "high", "Stock does not match the books", f"Stock report Rs {st['total_value']:,.0f}, godown stock account Rs {st['ledger_value']:,.0f}")
    big = int(setting(db, "audit_adjust_limit", "50000") or 50000) * 100
    for r in db.execute("SELECT j.id, j.vno, j.vdate, j.created_by, j.narration, l.debit+l.credit a FROM journal j JOIN journal_line l ON l.journal_id=j.id JOIN account x ON x.id=l.account_id "
                        "WHERE j.vtype='SA' AND x.code='5800' AND j.vdate BETWEEN ? AND ? AND l.debit+l.credit>=?", (frm, to, big)):
        _f(out, "medium", "Big stock adjustment", f"{r['vno']}: Rs {rs(r['a']):,.0f} ({r['narration']})", r["vdate"], r["vno"], jid=r["id"], by=r["created_by"])

    # 11. books must balance, every bill must match its entry
    tb = R.trial_balance(db, to)
    if not tb["balanced"]: _f(out, "high", "Trial balance not balanced", f"Debit {tb['total_debit']:,.2f}, credit {tb['total_credit']:,.2f}")
    # v18x7: one query for the party lines of all these entries (it was two queries for every bill)
    acc_of = {r[0]: r[1] for r in db.execute("SELECT id, account_id FROM party")}
    bills = db.execute("SELECT i.id, i.number, i.doc_date, i.total, i.party_id, i.journal_id FROM invoice i WHERE i.status='posted' AND i.party_id IS NOT NULL AND i.trip_id IS NULL AND i.doc_date BETWEEN ? AND ?", (frm, to)).fetchall()
    mx, jids = {}, sorted({r["journal_id"] for r in bills if r["journal_id"] is not None})
    for k in range(0, len(jids), 400):
        part = jids[k:k + 400]
        for x in db.execute("SELECT journal_id, account_id, MAX(debit), MAX(credit) FROM journal_line WHERE journal_id IN (%s) GROUP BY journal_id, account_id"
                            % ",".join("?" * len(part)), part):
            mx[(x[0], x[1])] = (x[2], x[3])
    for r in bills:
        s = mx.get((r["journal_id"], acc_of.get(r["party_id"])), (None, None))
        if r["total"] not in (s[0], s[1]):
            _f(out, "high", "Bill and entry do not match", f"{r['number']}: bill total Rs {rs(r['total']):,.0f} is not the party amount in its entry", r["doc_date"], r["number"], inv=r["id"])

    # 12. sale prices changed many times in a day, or changed back
    for r in db.execute("SELECT h.item_id, date(h.ts) d, COUNT(*) n, it.name, it.brand, it.weight_kg FROM price_history h JOIN item it ON it.id=h.item_id WHERE date(h.ts) BETWEEN ? AND ? GROUP BY h.item_id, date(h.ts) HAVING n>=2", (frm, to)):
        _f(out, "low", "Price changed many times", f"{I._label(r)}: sale price changed {r['n']} times on {r['d']}", r["d"])

    # 13. maker and approver the same person
    for r in db.execute("SELECT id, vno, vdate, created_by FROM journal WHERE approved_by IS NOT NULL AND approved_by=created_by AND vdate BETWEEN ? AND ?", (frm, to)):
        _f(out, "high", "Entry approved by its own maker", f"{r['vno']} was made and approved by {r['created_by']}", r["vdate"], r["vno"], jid=r["id"], by=r["created_by"])
    np = db.execute("SELECT COUNT(*) FROM pending WHERE status='pending' AND created_at < datetime('now','-2 days')").fetchone()[0]
    if np: _f(out, "low", "Old entries waiting for approval", f"{np} entries have been waiting for more than 2 days")

    # 14. look-alike names: the same party or item entered twice under slightly different names
    def alike(rows, what):                               # v18x7: worked out by _alike_pairs (same answer, much faster)
        rows = list(rows)
        for i, j in _alike_pairs(rows):
            _f(out, "low", f"Look-alike {what} names", f"'{rows[i]}' and '{rows[j]}' may be the same {what}")
    alike(sorted(r[0] for r in db.execute("SELECT name FROM party WHERE active=1")), "party")
    alike(sorted((r[0] + " " + (r[1] or "") + " " + str(r[2])) for r in db.execute("SELECT name, brand, weight_kg FROM item WHERE active=1")), "item")

    order = {"high": 0, "medium": 1, "low": 2}
    out.sort(key=lambda x: (order[x["level"]], x["date"] or "", x["check"]))
    summary = {k: sum(1 for x in out if x["level"] == k) for k in order}
    return {"from": frm, "to": to, "findings": out, "summary": summary}
