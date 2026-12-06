"""v17lb: the search box shows each item's live stock and its last purchase rate, even when the stock is zero.
The last purchase is the newest posted purchase bill line of that item (any vendor), the same one the Stock report uses.
Users whose job does not see purchase costs (godown, counter only) get nothing back; order takers see it (owner, 10-11-2026).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
from decimal import Decimal, ROUND_HALF_UP

from .db import rs, qn

_G = {}
COLS = ["item_id", "qty", "last_rate", "last_tp", "last_date", "last_vendor", "avg_cost"]
OPEN_JOBS = {"sales"}  # jobs that see the last purchase rate even without other purchase screens


def may_see(user):
    """True when this user may see purchase rates (same jobs that already read purchase bills or purchase item info)."""
    try:
        from . import scope as SC
    except Exception:
        return True
    js = SC.jobs_of((user or {}).get("role"))
    if js is None:
        return True
    if any(p in OPEN_JOBS for p in str((user or {}).get("role") or "").split("+")):
        return True
    if SC.no_money(js):
        return False
    return bool(SC.allowed(js, "GET", "/api/purchase/item-info", None) or SC.allowed(js, "GET", "/api/invoices", None))


def lastbuy(db):
    stock = {}
    for iid, sq, sv in db.execute("SELECT item_id, SUM(qty), SUM(value) FROM stock_move GROUP BY item_id"):
        stock[iid] = (sq or 0, sv or 0)
    lastp = {}
    q = ("SELECT l.item_id, l.rate, l.cost, l.net, l.qty, i.doc_date, p.name FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
         "LEFT JOIN party p ON p.id=i.party_id WHERE i.doc_type='PI' AND i.status='posted' AND l.qty>0 "
         "ORDER BY i.doc_date DESC, i.id DESC, l.id DESC")
    for r in db.execute(q):
        if r[0] not in lastp:
            lastp[r[0]] = r
    rows = []
    for iid in set(stock) | set(lastp):
        sq, sv = stock.get(iid, (0, 0))
        lp = lastp.get(iid)
        tp = 0
        if lp and lp[4]:
            tp = int((Decimal(lp[2] or lp[3] or 0) * 1000 / Decimal(lp[4])).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        rows.append([iid, qn(sq), rs(lp[1]) if lp else 0, rs(tp), (lp[5] or "") if lp else "", (lp[6] or "") if lp else "",
                     rs(sv * 1000 // sq) if sq > 0 else 0])
    return rows


def api_lastbuy(ctx):
    if not may_see(ctx.get("user")):
        return {"cols": COLS, "rows": [], "hidden": True}
    return {"cols": COLS, "rows": lastbuy(_G["DB"])}


def install(g):
    if g.get("_v17lb_lastbuy"):
        return
    g["_v17lb_lastbuy"] = True
    _G["DB"] = g["DB"]
    g["route"]("GET", "/api/lastbuy", "view")(api_lastbuy)
