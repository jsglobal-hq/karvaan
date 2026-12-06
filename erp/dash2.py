"""v17u: dashboard figures that add up (02-11-2026, Manesh: "profit, expenses sahi nahi lag rahe").
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

What was wrong before:
- "This month" began on the 1st. The new books began on 31-10-2026, and the old period's salary and markup (booked on 31-10)
  were closed into Capital by a voucher saved on 01-11, so November showed Rs 9.1 lakh of expenses coming back as profit.
- "Expenses this month" had the cost of goods sold inside it, and income - expenses was not the profit shown next to it
  (only the profit card left out the sales whose purchase bill is not entered yet).
- "Customers owe us" had the old and new bad debts and the partners' account inside it.
- The online site took about 40 seconds for the dashboard (one query for every sale without purchase), and the screen asked
  for it three times.

Now:
- This month = from the 1st; the first month of the new books (November 2026) starts on the books' first day, 31-10-2026
  (setting books_start).
- Sale, cost of goods sold, gross profit, expenses (kharcha, without the cost of goods) and net profit, today and this month:
  sale - cost = gross profit, gross profit + other income - expenses = net profit.
- Profit counts every sale at its booked cost. The part on goods sold before their purchase bill (cost taken at the purchase
  price; final when the purchase bill is saved) is shown with it: "confirmed" + "waiting for the purchase bill".
- Customers owe us = the customers' group (1300), less the advances some customers have given; bad debts (old / new) on
  their own; partners not in it. We owe suppliers = the suppliers' group (2100) less advances; vehicles on their own.
- Stock value with a note while the opening stock (stock audit) is not posted.
- One pass with totals in SQL, kept for 30 seconds so the parts of the screen share it.
- v17v: a counter sale booked with NO cost (sold before any purchase / opening of the item, e.g. ATTA MAKE AND BAKE 40 KG and
  FINE at the counter on 31-10 and 01-11) is not counted as 100% profit any more: on the dashboard its cost is taken at the
  item's purchase price (last purchase, else the stock audit's purchase price), or at its sale price (no profit) when the item
  has no price at all. The books are not changed; the purchase / opening entry puts the real cost."""
import datetime as dt
import threading
import time
from decimal import Decimal, ROUND_HALF_UP

from .db import rs, setting

_G = {}
BOOKS_START = "2026-10-31"
COGS = ("5100", "5800")                     # cost of goods sold, stock adjustment / variance
SALES = ("4100",)
TTL = 30
_CACHE = {}
_LOCK = threading.Lock()


def _db():
    return _G["g"]["DB"]


def _part(amount, part, whole):
    return int((Decimal(amount or 0) * part / whole).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if whole else 0


def books_start(db):
    v = (setting(db, "books_start", "") or "").strip()
    try:
        return dt.date.fromisoformat(v).isoformat()
    except ValueError:
        return BOOKS_START


def month_from(db, today):
    """The 1st of this month; the month the books started in the month before it starts on the books' first day."""
    first = today[:8] + "01"
    prev_first = (dt.date.fromisoformat(first) - dt.timedelta(days=1)).isoformat()[:8] + "01"
    bs = books_start(db)
    return bs if prev_first <= bs < first else first


# ---------------------------------------------------------------- profit and loss of a window
def _pl(db, frm, to):
    s = {"sales": 0, "other_income": 0, "cogs": 0, "expenses": 0}
    lines = []
    for r in db.execute("SELECT a.code, a.name, a.type, SUM(l.debit) d, SUM(l.credit) c FROM journal_line l JOIN journal j ON j.id=l.journal_id "
                        "JOIN account a ON a.id=l.account_id WHERE a.type IN ('income','expense') AND j.vdate BETWEEN ? AND ? GROUP BY a.id",
                        (frm, to)).fetchall():
        d, c = r["d"] or 0, r["c"] or 0
        if r["type"] == "income":
            v = c - d
            s["sales" if r["code"] in SALES else "other_income"] += v
        else:
            v = d - c
            s["cogs" if r["code"] in COGS else "expenses"] += v
            if r["code"] not in COGS and v:
                lines.append({"code": r["code"], "name": r["name"], "amount": rs(v)})
    s["gross"] = s["sales"] - s["cogs"]
    s["net"] = s["gross"] + s["other_income"] - s["expenses"]
    lines.sort(key=lambda x: -abs(x["amount"]))
    return s, lines


def waiting(db, frm=None, to=None):
    """Sales made before their purchase bill (and mill pickups waiting for the mill rate): sale, booked cost, lines, bills.
    The same figures as ext13.unpurchased, worked out in three queries. v17v: lines booked with no cost get an estimated cost
    ("extra": the item's purchase price, else the sale itself, so they show no profit)."""
    w, a = "", []
    if frm:
        w += " AND i.doc_date>=?"; a.append(frm)
    if to:
        w += " AND i.doc_date<=?"; a.append(to)
    sale = cost = n = extra = est = nocost = 0
    bills, by_item, unit = set(), {}, {}
    try:
        from .recost import purchase_unit
    except Exception:
        purchase_unit = None

    def estimate(iid, qty, net):
        nonlocal est, nocost
        if iid not in unit:
            try:
                unit[iid] = purchase_unit(db, iid)[0] if purchase_unit else Decimal(0)
            except Exception:
                unit[iid] = Decimal(0)
        u = unit[iid]
        if u:
            c = int((u * qty / 1000).quantize(Decimal("1"), rounding=ROUND_HALF_UP)); est += c
        else:
            c = net; nocost += net
        by_item[iid] = by_item.get(iid, 0) + net
        return c

    try:
        q = ("SELECT s.invoice_id, s.item_id, s.qty, s.qty_open, s.net, s.cost, COALESCE(b.back,0) back FROM short_sale s JOIN invoice i ON i.id=s.invoice_id "
             "LEFT JOIN (SELECT r.ref_invoice_id rid, l.item_id iid, SUM(l.qty) back FROM invoice_line l JOIN invoice r ON r.id=l.invoice_id "
             "WHERE r.status='posted' AND r.ref_invoice_id IS NOT NULL GROUP BY r.ref_invoice_id, l.item_id) b ON b.rid=s.invoice_id AND b.iid=s.item_id "
             "WHERE s.status='open' AND i.status='posted'" + w)
        for r in db.execute(q, a).fetchall():
            e = max(0, min(r["qty_open"], r["qty"] - (r["back"] or 0)))
            if e <= 0:
                continue
            ls, lc = _part(r["net"], e, r["qty"]), _part(r["cost"], e, r["qty"])
            sale += ls; cost += lc; n += 1; bills.add(r["invoice_id"])
            if not lc and ls > 0:
                extra += estimate(r["item_id"], e, ls)
    except Exception:
        pass
    try:
        for r in db.execute("SELECT i.id, l.item_id, l.qty, l.net, l.cost FROM mill_pickup m JOIN invoice i ON i.id=m.invoice_id JOIN invoice_line l ON l.invoice_id=i.id "
                            "WHERE m.status='pending' AND i.status='posted'" + w, a).fetchall():
            sale += r["net"] or 0; cost += r["cost"] or 0; n += 1; bills.add(r["id"])
            if not r["cost"] and (r["net"] or 0) > 0:                  # the mill rate is not entered yet: no profit counted
                extra += r["net"]; nocost += r["net"]; by_item[r["item_id"]] = by_item.get(r["item_id"], 0) + r["net"]
    except Exception:
        pass
    items = []
    for iid, v in sorted(by_item.items(), key=lambda x: -x[1])[:4]:
        it = db.execute("SELECT name, brand, weight_kg, unit FROM item WHERE id=?", (iid,)).fetchone()
        if it:
            nm = " ".join(x for x in (it["name"], it["brand"] or "", ("%s KG" % it["weight_kg"]) if it["weight_kg"] else "") if x)
            items.append({"item": nm, "sale": rs(v)})
    return {"sale": sale, "cost": cost, "profit": sale - cost - extra, "count": n, "bills": len(bills),
            "extra": extra, "est": est, "nocost": nocost, "items": items}


def _money(s, wt):
    cost = s["cogs"] + wt["extra"]                                  # v17v: no-cost sales at an estimated cost
    gross = s["sales"] - cost
    net = gross + s["other_income"] - s["expenses"]
    return {"sale": rs(s["sales"]), "cost": rs(cost), "gross_profit": rs(gross), "other_income": rs(s["other_income"]),
            "expenses": rs(s["expenses"]), "net_profit": rs(net), "waiting_sale": rs(wt["sale"]), "waiting_profit": rs(wt["profit"]),
            "confirmed_profit": rs(net - wt["profit"]), "confirmed_gross": rs(gross - wt["profit"]),
            "waiting_lines": wt["count"], "waiting_bills": wt["bills"],
            "books_cost": rs(s["cogs"]), "est_cost": rs(wt["extra"]), "est_at_price": rs(wt["est"]), "est_no_price": rs(wt["nocost"]),
            "est_items": wt["items"]}


# ---------------------------------------------------------------- balances by group
def _group_balances(db, to):
    """Every party account's balance with the code of its group: {group code: (debit side total, credit side total)}."""
    out = {}
    for r in db.execute("SELECT g.code gc, a.id, COALESCE(SUM(l.debit-l.credit),0) b FROM account a JOIN account g ON g.id=a.parent_id "
                        "LEFT JOIN journal_line l ON l.account_id=a.id LEFT JOIN journal j ON j.id=l.journal_id AND j.vdate<=? "
                        "WHERE a.party_id IS NOT NULL AND (l.id IS NULL OR j.id IS NOT NULL) GROUP BY a.id", (to,)).fetchall():
        dr, cr = out.get(r["gc"], (0, 0))
        b = r["b"] or 0
        out[r["gc"]] = (dr + max(b, 0), cr + max(-b, 0))
    return out


def _bad_debt_groups(db):
    return [r[0] for r in db.execute("SELECT code FROM account WHERE is_group=1 AND type='asset' AND upper(name) LIKE '%BAD DEBT%'")]


def _bal(db, code, to):
    a = db.execute("SELECT id, is_group FROM account WHERE code=?", (code,)).fetchone()
    if not a:
        return 0
    ids = [a["id"]] if not a["is_group"] else [r[0] for r in db.execute("SELECT id FROM account WHERE parent_id=?", (a["id"],))]
    if not ids:
        return 0
    return db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id IN (%s) AND j.vdate<=?"
                      % ",".join("?" * len(ids)), (*ids, to)).fetchone()[0]


def _stock(db):
    v = db.execute("SELECT COALESCE(SUM(value),0) FROM stock_move").fetchone()[0]
    neg = db.execute("SELECT COUNT(*), COALESCE(SUM(v),0) FROM (SELECT SUM(qty) q, SUM(value) v FROM stock_move GROUP BY item_id HAVING SUM(qty)<0)").fetchone()
    opening = db.execute("SELECT COUNT(DISTINCT item_id) FROM stock_move WHERE doc_type='OPEN'").fetchone()[0]
    audit_open = 0
    try:
        audit_open = db.execute("SELECT COUNT(*) FROM audit_session WHERE status='open'").fetchone()[0]
    except Exception:
        pass
    note = ""
    if neg[0]:
        note = ("%d items show less than zero in the books (sold before their opening stock or purchase was entered)%s."
                % (neg[0], "; the stock audit is not posted as opening stock yet" if audit_open else ""))
    return {"stock_value": rs(v), "stock_minus_items": neg[0], "stock_minus_value": rs(neg[1]), "stock_opening_items": opening,
            "stock_audit_open": bool(audit_open), "stock_note": note}


# ---------------------------------------------------------------- the dashboard
def dashboard(db, today):
    from . import reports as R
    today = R._date(today)
    mf = month_from(db, today)
    sm, mlines = _pl(db, mf, today)
    st, tlines = _pl(db, today, today)
    wm, wt = waiting(db, mf, today), waiting(db, today, today)
    month, day = _money(sm, wm), _money(st, wt)

    g = _group_balances(db, today)
    cdr, ccr = g.get("1300", (0, 0))
    bad = sum(g.get(c, (0, 0))[0] - g.get(c, (0, 0))[1] for c in _bad_debt_groups(db))
    sdr, scr = g.get("2100", (0, 0))
    vdr, vcr = g.get("2150", (0, 0))

    cust = R.aging(db, today, "customer")
    cust_ok = {r[0] for r in db.execute("SELECT p.id FROM party p JOIN account a ON a.id=p.account_id JOIN account g ON g.id=a.parent_id WHERE g.code='1300'")}
    rows = [r for r in cust["rows"] if r["party_id"] in cust_ok]
    tf = R.today_figures(db, today)

    out = {
        # the keys the screens and the mobile owner page already use (now right)
        "cash": rs(_bal(db, "1100", today)), "bank": rs(_bal(db, "1200", today)),
        "receivable": rs(cdr - ccr), "payable": rs(scr - sdr),
        "month_income": rs(sm["sales"] + sm["other_income"]), "month_expenses": month["expenses"], "month_profit": month["net_profit"],
        "today_sales": day["sale"], "today_cost": day["cost"], "today_profit": day["gross_profit"],
        "today_bills": tf["today_bills"], "today_pos_bills": tf["today_pos_bills"], "today_pos_sales": tf["today_pos_sales"],
        "pending_approvals": tf["pending_approvals"],
        "overdue_customers": [r for r in rows if r["d1_30"] + r["d31_60"] + r["d61_90"] + r["d90_plus"] > 0][:5],
        "top_debtors": sorted(rows, key=lambda r: -r["total"])[:5],
        # v17u: the full picture
        "v": "17v", "month_from": mf, "month_to": today, "books_start": books_start(db),
        "month": month, "today": day, "month_expense_lines": mlines[:8], "today_expense_lines": tlines[:8],
        "receivable_open": rs(cdr), "receivable_advance": rs(ccr), "bad_debts": rs(bad),
        "payable_open": rs(scr), "payable_advance": rs(sdr), "vehicles_payable": rs(vcr - vdr),
    }
    out.update(_stock(db))
    return out


def cached(db, today, fresh=False):
    k = today
    with _LOCK:
        hit = _CACHE.get(k)
        if hit and not fresh and time.time() - hit[0] < TTL:
            return dict(hit[1])
    d = dashboard(db, today)
    with _LOCK:
        _CACHE.clear()
        _CACHE[k] = (time.time(), d)
    return dict(d)


def api_dashboard(ctx):
    g = _G["g"]
    db = g["DB"]
    day = g["today"]()
    q = ctx.get("q") or {}
    d = cached(db, day, fresh=bool((q.get("fresh") or [""])[0]))
    try:
        d["pdc"] = g["PDC"].summary(db, day)
    except Exception:
        d["pdc"] = {"received_open": 0, "issued_open": 0, "overdue_count": 0, "due_soon": []}
    try:
        d["low_stock"] = _low_stock(db)
    except Exception:
        d["low_stock"] = []
    return d


def _low_stock(db):
    from . import inventory as I
    out = []
    for r in db.execute("SELECT it.*, COALESCE(SUM(m.qty),0) q FROM item it LEFT JOIN stock_move m ON m.item_id=it.id "
                        "WHERE it.active=1 AND it.reorder_level>0 GROUP BY it.id HAVING COALESCE(SUM(m.qty),0)<=it.reorder_level "
                        "ORDER BY it.name LIMIT 10").fetchall():
        out.append({"item_id": r["id"], "item": I._label(r), "qty": r["q"] / 1000.0, "low": True})
    return out


def install(g):
    if g.get("_v17u_dash"):
        return
    _G["g"] = g
    from . import reports as R
    if not getattr(R.dashboard, "_v17u", False):
        R._dashboard_before_v17u = R.dashboard
        dashboard._v17u = True
        R.dashboard = dashboard                                     # the mobile owner page reads it too
    track = None
    try:
        from . import ext13 as X
        track = getattr(X, "_track", None)
    except Exception:
        pass
    fn = api_dashboard
    if track:
        try:
            fn = track(api_dashboard)
        except Exception:
            fn = api_dashboard
    fn._v11k = True                                                 # ext13 must not take the waiting sales out again
    R_ = g["ROUTES"]
    for i, rt in enumerate(R_):
        if rt[0] == "GET" and rt[1].pattern == "^/api/dashboard$":
            R_[i] = (rt[0], rt[1], rt[2], fn) + tuple(rt[4:])
    g["_v17u_dash"] = True
