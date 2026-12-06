"""v12h: customer rating (who pays on time and who has to be chased) and the credit days of each item on a sale bill.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

Rating: every sale bill (or part of a bill, when its items have different credit days) is followed until it is paid.
Receipts pay the bills they were put against; the rest pays the oldest bills first, on the day the money came.
Each rupee is scored by how late it was paid after its due date (a bill still unpaid after its due date counts as late
until today). Bounced cheques take points off. The score (0-100) gives a grade A-E that is easy to read:
  A Excellent - pays on time            -> give goods on credit
  B Good      - sometimes a few days late
  C Slow      - pays late, has to be reminded
  D Poor      - very late
  E Risky     - does not pay for long / cheques bounce -> cash only
  N New       - not enough bills yet to judge"""
import datetime as dt

from .db import ErpError, rs, setting
from . import auth

_G = {}
_CACHE = {}
WINDOW_DAYS = 365

GRADES = [  # (lowest score, grade, label, meaning, advice, stars)
    (85, "A", "Excellent", "Pays on time", "Give goods on credit.", 5),
    (70, "B", "Good", "Pays, sometimes a few days late", "Give goods; keep an eye on the due date.", 4),
    (50, "C", "Slow", "Pays late; has to be reminded again and again", "Give a small amount and fewer credit days.", 3),
    (30, "D", "Poor", "Very late payments", "Cash first: old dues must be cleared before new goods.", 2),
    (0, "E", "Risky", "Does not pay for a long time or cheques bounce", "Do not give on credit. Cash only.", 1),
]
NEW = ("N", "New", "Not enough bills yet to judge", "Give a small amount on credit and watch how he pays.", 0)


def _db():
    return _G["DB"]


def _late_score(days):
    if days <= 0:
        return 100
    if days <= 3:
        return 90
    if days <= 7:
        return 75
    if days <= 15:
        return 55
    if days <= 30:
        return 35
    if days <= 60:
        return 15
    return 0


def _d(s):
    return dt.date.fromisoformat(str(s)[:10])


def _ver(db):
    r = db.execute("SELECT (SELECT COALESCE(MAX(id),0) FROM journal), (SELECT COALESCE(MAX(id),0) FROM allocation), (SELECT COUNT(*) FROM party), "
                   "(SELECT COALESCE(MAX(id),0) FROM journal WHERE voided=1), (SELECT COUNT(*) FROM pdc WHERE status='bounced')").fetchone()
    return (dt.date.today().isoformat(),) + tuple(r)


def history(db, p, today=None):
    """Bills (or bill parts) of a customer with how and when each was paid: [{date, due, amount, paid:[(amount, date)], returned, open}]."""
    today = today or dt.date.today()
    rows = db.execute("SELECT l.id, l.journal_id, l.debit, l.credit, l.due_date, j.vdate, j.vno, j.vtype, j.ref_type, j.ref_id, i.number inv_no "
                      "FROM journal_line l JOIN journal j ON j.id=l.journal_id LEFT JOIN invoice i ON i.journal_id=j.id "
                      "WHERE l.account_id=? AND j.voided=0 AND j.reversal_of IS NULL AND j.vdate<=? ORDER BY j.vdate, j.id, l.id",
                      (p["account_id"], today.isoformat())).fetchall()
    bills, by_line, credits = [], {}, {}
    for l in rows:
        if l["debit"]:
            due = l["due_date"] or (_d(l["vdate"]) + dt.timedelta(days=p["credit_days"] or 0)).isoformat()
            b = {"line_id": l["id"], "jid": l["journal_id"], "no": l["inv_no"] or l["vno"], "vtype": l["vtype"], "date": l["vdate"], "due": due,
                 "amount": l["debit"], "open": l["debit"], "paid": [], "returned": 0}
            bills.append(b); by_line[l["id"]] = b
        if l["credit"]:
            c = credits.setdefault(l["journal_id"], {"jid": l["journal_id"], "date": l["vdate"], "amt": 0, "vtype": l["vtype"], "ref_type": l["ref_type"],
                                                     "ref_id": l["ref_id"]})
            c["amt"] += l["credit"]

    def pay(b, c, want=None, kind="paid", when=None):
        v = min(b["open"], c["amt"], want if want is not None else b["open"])
        if v <= 0:
            return
        b["open"] -= v; c["amt"] -= v
        if kind == "returned":
            b["returned"] += v
        else:
            b["paid"].append((v, when or c["date"]))

    by_j = {}
    for b in bills:
        by_j.setdefault(b["jid"], []).append(b)
    if credits and by_line:                                    # 1. receipts put against chosen bills
        ph = ",".join("?" * len(credits))
        for a in db.execute(f"SELECT journal_id, bill_line_id, amount FROM allocation WHERE journal_id IN ({ph}) ORDER BY id", list(credits)).fetchall():
            b = by_line.get(a["bill_line_id"])
            if b and _d(credits[a["journal_id"]]["date"]) >= _d(b["date"]):
                pay(b, credits[a["journal_id"]], a["amount"])
    for jid, c in credits.items():                             # 2. paid on the bill itself
        for b in sorted(by_j.get(jid, []), key=lambda x: (x["due"], x["line_id"])):
            pay(b, c, when=b["date"])
    for jid, c in credits.items():                             # 3. goods returned against the bill (not a payment)
        if c["amt"] and c["ref_type"] == "invoice" and c["vtype"] in ("SR",):
            r = db.execute("SELECT o.journal_id FROM invoice i JOIN invoice o ON o.id=i.ref_invoice_id WHERE i.id=?", (c["ref_id"],)).fetchone()
            for b in sorted(by_j.get(r[0] if r else 0, []), key=lambda x: (x["due"], x["line_id"])):
                pay(b, c, kind="returned")
    # 4. the rest of the money pays the oldest bills first, on the day it came (money paid in advance pays later bills on their day)
    events = [(b["date"], 0, b["line_id"], "b", b) for b in bills] + [(c["date"], 1, c["jid"], "c", c) for c in credits.values() if c["amt"] > 0]
    events.sort(key=lambda e: (e[0], e[1], e[2]))
    open_list, adv = [], 0
    for date, _o, _i, kind, x in events:
        if kind == "b":
            if x["open"] > 0:
                open_list.append(x)
                if adv > 0:
                    v = min(adv, x["open"]); x["open"] -= v; adv -= v; x["paid"].append((v, x["date"]))
        else:
            ret = x["vtype"] == "SR"
            for b in sorted([b for b in open_list if b["open"] > 0], key=lambda b: (b["due"], b["date"], b["line_id"])):
                if x["amt"] <= 0:
                    break
                pay(b, x, kind="returned" if ret else "paid")
            if x["amt"] > 0:
                adv += x["amt"]; x["amt"] = 0
    return bills, adv


def _grade(score):
    for low, g, label, meaning, advice, stars in GRADES:
        if score >= low:
            return g, label, meaning, advice, stars
    return GRADES[-1][1:]


def rate(db, p, today=None):
    today = today or dt.date.today()
    since = today - dt.timedelta(days=WINDOW_DAYS)
    bills, adv = history(db, p, today)
    w = sc = 0
    on_time = late_amt = 0
    late_days_w = 0
    worst = 0
    counted = set()
    overdue_amt = 0
    oldest_due = None
    last_pay = None
    for b in bills:
        for v, when in b["paid"]:
            if last_pay is None or when > last_pay:
                last_pay = when
        if b["open"] > 0 and _d(b["due"]) < today:
            overdue_amt += b["open"]
            if oldest_due is None or b["due"] < oldest_due:
                oldest_due = b["due"]
        recent = _d(b["date"]) >= since
        if not recent and not (b["open"] > 0 and _d(b["due"]) < today):
            continue
        due = _d(b["due"])
        pieces = list(b["paid"]) if recent else []
        if b["open"] > 0 and due < today:
            pieces.append((b["open"], today.isoformat()))
        for v, when in pieces:
            late = (_d(when) - due).days
            w += v; sc += v * _late_score(late); counted.add(b["line_id"])
            if late <= 3:                                  # a day or three after the due date still counts as on time
                on_time += v
            if late > 0:
                late_amt += v; late_days_w += v * late; worst = max(worst, late)
    bounced = [r for r in db.execute("SELECT cheque_no, amount, cleared_date FROM pdc WHERE party_id=? AND kind='received' AND status='bounced' "
                                      "AND COALESCE(cleared_date, cheque_date)>=?", (p["id"], since.isoformat()))]
    balance = sum(b["open"] for b in bills) - adv
    over_limit = bool(p["credit_limit"] and balance > p["credit_limit"])
    if len(counted) < 2 or w <= 0:
        g, label, meaning, advice, stars = NEW
        score = None
        if bounced:
            g, label, meaning, advice, stars = _grade(20)
            score = 20
    else:
        score = sc / w
        score -= min(36, 12 * len(bounced))
        if oldest_due and (today - _d(oldest_due)).days > 60:
            score -= 10
        if over_limit:
            score -= 5
        score = max(0, min(100, int(round(score))))
        g, label, meaning, advice, stars = _grade(score)
    od_days = (today - _d(oldest_due)).days if oldest_due else 0
    if overdue_amt > 0 and od_days > 0 and g in ("A", "B", "N"):
        advice = advice.rstrip(".") + "; collect the overdue Rs %s first." % format(rs(overdue_amt), ",.0f")
    return {"party_id": p["id"], "name": p["name"], "phone": p["phone"] or "", "grade": g, "label": label, "meaning": meaning, "advice": advice,
            "stars": stars, "score": score, "bills": len(counted),
            "on_time_pct": int(round(on_time * 100 / w)) if w else None,
            "avg_late": round(late_days_w / late_amt, 1) if late_amt else 0, "worst_late": worst,
            "overdue": rs(overdue_amt), "overdue_days": od_days, "bounced": len(bounced), "balance": rs(balance),
            "credit_days": p["credit_days"] or 0, "credit_limit": rs(p["credit_limit"] or 0), "over_limit": over_limit,
            "last_payment": last_pay or ""}


def all_ratings(db):
    v = _ver(db)
    c = _CACHE.get("all")
    if c and c[0] == v:
        return c[1]
    out = []
    for p in db.execute("SELECT * FROM party WHERE kind='customer' AND active=1 AND account_id IS NOT NULL ORDER BY name").fetchall():
        try:
            out.append(rate(db, p))
        except Exception as e:
            import sys
            sys.stderr.write("v12h rating %s failed: %r\n" % (p["name"], e))
    _CACHE["all"] = (v, out)
    return out


def detail(db, pid):
    p = db.execute("SELECT * FROM party WHERE id=? AND kind='customer'", (int(pid),)).fetchone()
    if not p:
        raise ErpError("Customer not found")
    today = dt.date.today()
    r = rate(db, p, today)
    bills, adv = history(db, p, today)
    rows = []
    for b in sorted(bills, key=lambda x: (x["date"], x["line_id"]), reverse=True)[:40]:
        paid_on = max((w for v, w in b["paid"]), default="")
        due = _d(b["due"])
        if b["open"] > 0:
            late = (today - due).days
            status = "Not due yet" if late < 0 else "Unpaid, %d days late" % late if late > 0 else "Due today"
        elif b["paid"]:
            late = (_d(paid_on) - due).days
            status = "Paid on time" if late <= 0 else "Paid %d days late" % late
        else:
            late, status = 0, "Goods returned"
        rows.append({"no": b["no"], "date": b["date"], "due": b["due"], "amount": rs(b["amount"]), "open": rs(b["open"]), "paid_on": paid_on,
                     "returned": rs(b["returned"]), "late": max(late, 0), "status": status})
    r["history"] = rows
    r["advance"] = rs(adv)
    return r


def item_days(db, party_id, doc_type="SI"):
    """Last credit days used for each item on sale bills (v12i: or purchase bills): this party's first, then any party's."""
    out, mine = {}, {}
    q = ("SELECT l.item_id, l.credit_days, i.party_id FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
         "WHERE i.doc_type=? AND i.status='posted' AND l.credit_days IS NOT NULL ORDER BY i.doc_date, i.id")
    for r in db.execute(q, ("PI" if doc_type == "PI" else "SI",)):
        out[r["item_id"]] = r["credit_days"]
        if party_id and str(r["party_id"]) == str(party_id):
            mine[r["item_id"]] = r["credit_days"]
    out.update(mine)
    return {str(k): v for k, v in out.items()}


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def _may(ctx):
    if not (auth.can(ctx["user"], "view") or auth.can(ctx["user"], "pos")):
        raise ErpError("You do not have permission for this")


def api_all(ctx):
    _may(ctx)
    rows = all_ratings(_db())
    count = {}
    for r in rows:
        count[r["grade"]] = count.get(r["grade"], 0) + 1
    return {"rows": rows, "count": count, "grades": [{"grade": g[1], "label": g[2], "meaning": g[3], "advice": g[4], "stars": g[5]} for g in GRADES] +
            [{"grade": NEW[0], "label": NEW[1], "meaning": NEW[2], "advice": NEW[3], "stars": 0}]}


def api_one(ctx):
    _may(ctx)
    return detail(_db(), int(ctx["m"].group(1)))


def api_item_days(ctx):
    return item_days(_db(), _q(ctx, "party_id"))


def api_pur_item_days(ctx):
    return item_days(_db(), _q(ctx, "party_id"), "PI")


def install(g):
    if g.get("_v12h_installed"):
        return
    _G["DB"] = g["DB"]
    route = g["route"]
    route("GET", "/api/ratings", "any")(api_all)
    route("GET", "/api/ratings/(\\d+)", "any")(api_one)
    route("GET", "/api/sale/item-days", "view")(api_item_days)
    route("GET", "/api/purchase/item-days", "post")(api_pur_item_days)       # v12i: credit days of each item on a purchase bill
    g["_v12h_installed"] = True
