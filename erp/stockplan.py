"""v12j: auto order sheet (what to order, and how much, from the sale of the last 4 weeks) and expiry dates of stock.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

Order sheet
  For every item the sale of each of the last 4 weeks is counted (sale bills, counter bills and open delivery chalans, less
  sale returns; mill direct trips and mill pickups are left out because those goods never come into our godown).
  Expected sale for a week = (4 x this week + 3 x last week + 2 x the week before + 1 x the oldest week) / 10, so the
  latest weeks count the most and a rising or falling sale shows at once.
  Days of stock left = stock now / expected sale per day.
  Order quantity = expected sale for the weeks to cover + the days until the goods arrive, less the stock now and less what
  is already ordered on open purchase orders (rounded up to whole bags / pieces).
  The lines are grouped by the vendor the item was last bought from, so the demand can go to that company at once.

Expiry
  The purchase invoice can carry an expiry date for each item. The stock left of an item is taken from its latest
  purchases first (the oldest goods are sold first), so for each purchase we know how much of it is still in the godown
  and when it expires. Goods that expire within the alert days (30 by default) or have already expired are shown on
  Stock > Expiring stock, in My work, with a notification, and next to the item on the sale screens."""
import datetime as dt
import math
import sys

from .db import ErpError, rs, qn, setting, audit
from . import inventory as I

_G = {}
WEIGHTS = (1, 2, 3, 4)                     # oldest week ... this week


def _db():
    return _G["DB"]


def _has(db, table, col=None):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
        return False
    return col is None or col in {r[1] for r in db.execute('PRAGMA table_info("%s")' % table)}


def _today():
    return dt.date.today()


def _dmy(s):
    s = str(s or "")
    return s[8:10] + "-" + s[5:7] + "-" + s[:4] if len(s) >= 10 and s[4] == "-" else s


def _int(v, lo, hi, default):
    try:
        v = int(float(v))
    except (TypeError, ValueError, OverflowError):
        return default
    return max(lo, min(hi, v))


def ensure(db):
    if _has(db, "invoice_line") and not _has(db, "invoice_line", "expiry"):
        db.execute("ALTER TABLE invoice_line ADD COLUMN expiry TEXT")
        db.commit()


def settings(db):
    return {"lead_days": _int(setting(db, "order_lead_days", "2"), 0, 60, 2), "cover_weeks": _int(setting(db, "order_cover_weeks", "1"), 1, 8, 1),
            "expiry_days": _int(setting(db, "expiry_alert_days", "30"), 1, 365, 30)}


def save_settings(db, user, b):
    cur = settings(db)
    vals = {"order_lead_days": _int(b.get("lead_days"), 0, 60, cur["lead_days"]), "order_cover_weeks": _int(b.get("cover_weeks"), 1, 8, cur["cover_weeks"]),
            "expiry_alert_days": _int(b.get("expiry_days"), 1, 365, cur["expiry_days"])}
    for k, v in vals.items():
        db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES(?,?)", (k, str(v)))
    audit(db, user, "stockplan.settings", ", ".join("%s=%s" % kv for kv in vals.items()))
    db.commit()
    return settings(db)


# ---------------------------------------------------------------- sale of the last 4 weeks
def _weeks(today):
    out = []
    for k in range(3, -1, -1):                     # oldest first
        to = today - dt.timedelta(days=7 * k)
        frm = to - dt.timedelta(days=6)
        out.append((frm.isoformat(), to.isoformat()))
    return out


def weekly_sale(db, today=None):
    """{item_id: [w1, w2, w3, w4]} quantity sold (milli units) in each of the last 4 weeks, oldest first."""
    today = today or _today()
    wk = _weeks(today)
    frm, to = wk[0][0], wk[-1][1]
    skip = ""
    if _has(db, "invoice", "trip_id"):
        skip += " AND i.trip_id IS NULL"
    if _has(db, "mill_pickup"):
        skip += " AND i.id NOT IN (SELECT invoice_id FROM mill_pickup WHERE invoice_id IS NOT NULL)"
    rows = db.execute("SELECT l.item_id, i.doc_date d, l.qty q FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                      "WHERE i.doc_type='SI' AND i.status='posted' AND i.doc_date BETWEEN ? AND ?" + skip, (frm, to)).fetchall()
    rows += db.execute("SELECT l.item_id, i.doc_date d, -l.qty q FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                       "WHERE i.doc_type='SR' AND i.status='posted' AND i.doc_date BETWEEN ? AND ?" + skip, (frm, to)).fetchall()
    if _has(db, "chalan"):                          # goods delivered on a chalan that is not billed yet
        rows += db.execute("SELECT cl.item_id, c.cdate d, cl.qty q FROM chalan_line cl JOIN chalan c ON c.id=cl.chalan_id "
                           "WHERE c.status='open' AND c.cdate BETWEEN ? AND ?", (frm, to)).fetchall()
    out = {}
    for r in rows:
        d = r["d"] or ""
        for i, (a, b) in enumerate(wk):
            if a <= d <= b:
                out.setdefault(r["item_id"], [0, 0, 0, 0])[i] += r["q"] or 0
                break
    return out


def _on_hand(db):
    return {r[0]: r[1] for r in db.execute("SELECT item_id, COALESCE(SUM(qty),0) FROM stock_move GROUP BY item_id")}


def _on_order(db):
    """Quantity still to come on open purchase orders: {item_id: milli}."""
    out = {}
    if not _has(db, "purchase_order"):
        return out
    try:
        from . import ext11
    except Exception:
        return out
    for p in db.execute("SELECT * FROM purchase_order WHERE status='open'").fetchall():
        ordered = {r[0]: r[1] for r in db.execute("SELECT item_id, SUM(qty) FROM po_line WHERE po_id=? GROUP BY item_id", (p["id"],))}
        rec = ext11.received(db, p["id"])
        if ext11.po_status(db, p, ordered, rec) not in ("Pending", "Partially Received"):
            continue
        for iid, q in ordered.items():
            left = q - rec.get(iid, 0)
            if left > 0:
                out[iid] = out.get(iid, 0) + left
    return out


def _last_vendor(db):
    """{item_id: (party_id, name, cost price paisa, date)} the vendor the item was bought from last."""
    out = {}
    for r in db.execute("SELECT l.item_id, i.party_id, p.name, l.rate, i.doc_date FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                        "JOIN party p ON p.id=i.party_id WHERE i.doc_type='PI' AND i.status='posted' AND l.qty>0 ORDER BY i.doc_date, i.id, l.id"):
        out[r[0]] = (r[1], r[2], r[3], r[4])
    return out


def _ceil_units(q):
    return int(math.ceil(q / 1000.0 - 1e-9)) * 1000 if q > 0 else 0


def order_sheet(db, lead_days=None, cover_weeks=None, show_all=False, today=None):
    st = settings(db)
    lead = _int(lead_days, 0, 60, st["lead_days"]) if lead_days not in (None, "") else st["lead_days"]
    cover = _int(cover_weeks, 1, 8, st["cover_weeks"]) if cover_weeks not in (None, "") else st["cover_weeks"]
    today = today or _today()
    wk = _weeks(today)
    sale = weekly_sale(db, today)
    oh, oo, lv = _on_hand(db), _on_order(db), _last_vendor(db)
    comp = {}
    if _has(db, "company") and _has(db, "item", "company_id"):
        comp = {r[0]: r[1] for r in db.execute("SELECT it.id, c.name FROM item it JOIN company c ON c.id=it.company_id")}
    lines = []
    for it in db.execute("SELECT * FROM item WHERE active=1 ORDER BY name, brand, weight_kg").fetchall():
        iid = it["id"]
        w = sale.get(iid, [0, 0, 0, 0])
        stock, on_order, rl = oh.get(iid, 0), oo.get(iid, 0), it["reorder_level"] or 0
        weekly = sum(a * b for a, b in zip(WEIGHTS, w)) / float(sum(WEIGHTS))
        if weekly <= 0 and not (rl and stock + on_order <= rl):
            if not show_all or not any(w):
                continue
        daily = weekly / 7.0
        days_left = (stock / daily) if daily > 0 else None
        need = weekly * cover + daily * lead - stock - on_order
        if rl and stock + on_order < rl:
            need = max(need, rl - stock - on_order)
        qty = _ceil_units(need)
        if stock <= 0 and weekly > 0:
            status, rank = "Out of stock", 0
        elif days_left is not None and days_left <= lead + 2:
            status, rank = "Order now", 1
        elif days_left is not None and days_left <= 7 * cover + lead:
            status, rank = "Order this week", 2
        elif rl and stock + on_order <= rl:
            status, rank = "At reorder level", 2
        else:
            status, rank = "Enough stock", 3
        if rank < 3 and qty <= 0:                  # already covered by the goods on order
            status, rank = ("Covered by P.O." if on_order > 0 else "Enough stock"), 3
        old, new = w[0] + w[1], w[2] + w[3]
        trend = "Rising" if new > old * 1.15 and new - old >= 1000 else "Falling" if new < old * 0.85 and old - new >= 1000 else "Steady"
        if rank == 3 and not show_all:
            continue
        v = lv.get(iid)
        rate = v[2] if v else 0
        lines.append({"item_id": iid, "item": I._label(it) if hasattr(I, "_label") else it["name"], "unit": it["unit"] or "", "company": comp.get(iid, ""),
                      "weeks": [qn(x) for x in w], "weekly": qn(int(round(weekly))), "daily": round(daily / 1000.0, 2),
                      "stock": qn(stock), "on_order": qn(on_order), "days_left": None if days_left is None else round(days_left, 1),
                      "status": status, "rank": rank, "trend": trend, "qty": qn(qty), "rate": rs(rate), "amount": rs(int(round(qty * rate / 1000.0))),
                      "vendor_id": v[0] if v else None, "vendor": v[1] if v else "", "last_bought": v[3] if v else "", "reorder_level": qn(rl)})
    groups = {}
    for l in lines:
        g = groups.setdefault(l["vendor_id"] or 0, {"vendor_id": l["vendor_id"], "vendor": l["vendor"] or "Vendor not known (never bought)", "lines": []})
        g["lines"].append(l)
    out = []
    for g in groups.values():
        g["lines"].sort(key=lambda l: (l["rank"], l["days_left"] if l["days_left"] is not None else 9e9, l["item"]))
        g["need"] = sum(1 for l in g["lines"] if l["rank"] < 3)
        g["amount"] = round(sum(l["amount"] for l in g["lines"] if l["rank"] < 3), 2)
        out.append(g)
    out.sort(key=lambda g: (g["vendor_id"] is None, -g["need"], g["vendor"]))
    return {"today": today.isoformat(), "lead_days": lead, "cover_weeks": cover, "show_all": bool(show_all),
            "weeks": [{"from": a, "to": b, "label": _dmy(a)[:5] + " to " + _dmy(b)[:5]} for a, b in wk],
            "groups": out, "count": {"out": sum(1 for l in lines if l["rank"] == 0), "now": sum(1 for l in lines if l["rank"] == 1),
                                     "week": sum(1 for l in lines if l["rank"] == 2)},
            "settings": settings(db)}


# ---------------------------------------------------------------- expiry
def _expiry_of_lines(db):
    """{(invoice_id, item_id): [expiry of each line, in line order]} for posted purchase invoices."""
    out = {}
    if not _has(db, "invoice_line", "expiry"):
        return out
    for r in db.execute("SELECT l.invoice_id, l.item_id, l.expiry, l.qty, l.cost, l.net FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                        "WHERE i.doc_type='PI' AND i.status='posted' ORDER BY l.id"):
        out.setdefault((r[0], r[1]), []).append((r[2] or "", r[3] or 0, r[4] or r[5] or 0))
    return out


def batches(db, today=None):
    """Stock left of each purchase that has an expiry date: the stock of an item is taken from its latest purchases first."""
    today = today or _today()
    lines = _expiry_of_lines(db)
    items_with_exp = {k[1] for k, v in lines.items() if any(x[0] for x in v)}
    if not items_with_exp:
        return []
    oh = _on_hand(db)
    inv = {r[0]: r for r in db.execute("SELECT i.id, i.number, i.doc_date, i.status, p.name FROM invoice i LEFT JOIN party p ON p.id=i.party_id WHERE i.doc_type='PI'")}
    out = []
    for iid in items_with_exp:
        left = oh.get(iid, 0)
        if left <= 0:
            continue
        it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
        if not it:
            continue
        moves = db.execute("SELECT id, qty, doc_type, doc_id, mdate FROM stock_move WHERE item_id=? AND qty>0 AND doc_type NOT IN ('TR','VOID') "
                           "ORDER BY mdate, id", (iid,)).fetchall()
        seen = {}
        tagged = []
        for m in moves:                            # the n-th move of an invoice for this item belongs to its n-th line
            exp = ""; cost = 0
            if m["doc_type"] == "PI":
                k = (m["doc_id"], iid); n = seen.get(k, 0); seen[k] = n + 1
                info = inv.get(m["doc_id"])
                if not info or info[3] != "posted":
                    continue
                ls = lines.get(k) or []
                if n < len(ls):
                    exp, q0, c0 = ls[n]
                    cost = c0 * 1000 // q0 if q0 else 0
            tagged.append((m, exp, cost))
        for m, exp, cost in reversed(tagged):     # newest first: the stock now is the latest goods
            if left <= 0:
                break
            take = min(m["qty"], left); left -= take
            if not exp:
                continue
            info = inv.get(m["doc_id"])
            d = (dt.date.fromisoformat(exp) - today).days
            out.append({"item_id": iid, "item": I._label(it) if hasattr(I, "_label") else it["name"], "unit": it["unit"] or "", "expiry": exp,
                        "days_left": d, "qty": qn(take), "value": rs(int(round(take * cost / 1000.0))), "bill": info[1] if info else "",
                        "bill_id": m["doc_id"], "bill_date": info[2] if info else m["mdate"], "vendor": info[4] if info else "",
                        "status": "Expired" if d < 0 else "Expires today" if d == 0 else "Expires in %d day%s" % (d, "" if d == 1 else "s")})
    out.sort(key=lambda b: (b["expiry"], b["item"]))
    return out


def expiring(db, days=None, show_all=False, today=None):
    st = settings(db)
    days = _int(days, 1, 365, st["expiry_days"]) if days not in (None, "") else st["expiry_days"]
    rows = batches(db, today)
    if not show_all:
        rows = [b for b in rows if b["days_left"] <= days]
    by_item = {}
    for b in rows:
        if b["days_left"] <= days:
            x = by_item.setdefault(str(b["item_id"]), {"qty": 0, "expiry": b["expiry"], "days_left": b["days_left"]})
            x["qty"] = round(x["qty"] + b["qty"], 3)
            if b["expiry"] < x["expiry"]:
                x["expiry"], x["days_left"] = b["expiry"], b["days_left"]
    return {"days": days, "show_all": bool(show_all), "rows": rows, "by_item": by_item,
            "count": {"expired": sum(1 for b in rows if b["days_left"] < 0), "soon": sum(1 for b in rows if 0 <= b["days_left"] <= days)},
            "value": round(sum(b["value"] for b in rows if b["days_left"] <= days), 2), "settings": st}


def check_expiry(db, doc_type, date, lines, grn_ids=None):
    """Checks the expiry dates typed on a purchase bill. Returns [expiry or ''] in line order."""
    out = []
    for l in lines or []:
        e = (l.get("expiry") or "").strip() if isinstance(l.get("expiry"), str) else ""
        if not e:
            out.append(""); continue
        if doc_type != "PI" or grn_ids:
            raise ErpError("An expiry date can be given only on a purchase invoice")
        try:
            d = dt.date.fromisoformat(e[:10])
        except ValueError:
            raise ErpError("Expiry date %r is not a date (use the date box)" % e)
        if date and d < dt.date.fromisoformat(str(date)[:10]):
            it = db.execute("SELECT name FROM item WHERE id=?", (int(l.get("item_id") or 0),)).fetchone()
            raise ErpError("Expiry date of %s (%s) is before the bill date" % (it[0] if it else "an item", _dmy(d.isoformat())))
        out.append(d.isoformat())
    return out


# ---------------------------------------------------------------- My work
def w_order(db, u, P):
    if "purchase" not in P:
        return None
    from . import mywork as MW
    sh = MW._cached(db, "ordersheet", lambda: order_sheet(db))
    now, week = [], []
    for g in sh["groups"]:
        for l in g["lines"]:
            if l["rank"] > 2:
                continue
            row = {"ref": str(l["item_id"]), "title": l["item"], "go": ["ordersheet", ""],
                   "sub": "%s. Stock %s %s%s, sells about %s a week. Order %s%s" % (
                       l["status"], l["stock"], l["unit"], (" (%s days left)" % l["days_left"]) if l["days_left"] is not None and l["stock"] > 0 else "",
                       l["weekly"], l["qty"], (" from " + l["vendor"]) if l["vendor"] else "")}
            (now if l["rank"] <= 1 else week).append(row)
    return [MW._item("order_now", "Purchase", "Items running out: order now", "These will finish before new goods can arrive. See the auto order sheet and make the P.O.",
                     now, ["ordersheet", ""]),
            MW._item("order_week", "Purchase", "Items to order this week", "By the sale of the last 4 weeks these will finish within the week.", week,
                     ["ordersheet", ""], soft=True, badge=None)]


def w_expiry(db, u, P):
    if not ({"view", "pos", "purchase", "grn"} & P):
        return None
    from . import mywork as MW
    ex = MW._cached(db, "expiry", lambda: expiring(db))
    rows = [{"ref": "%s|%s|%s" % (b["item_id"], b["bill_id"], b["expiry"]), "title": b["item"],
             "sub": "%s %s %s on %s (%s), bought on %s" % (b["qty"], b["unit"], "expired" if b["days_left"] < 0 else "expire", _dmy(b["expiry"]),
                                                          "%d days ago" % -b["days_left"] if b["days_left"] < 0 else "today" if b["days_left"] == 0 else "in %d days" % b["days_left"],
                                                          b["bill"] or _dmy(b["bill_date"])),
             "warn": "late" if b["days_left"] < 0 else ""} for b in ex["rows"] if b["days_left"] <= ex["days"]]
    return MW._item("expiry", "Stock", "Stock expiring soon (sell it first)", "Sell these goods first, or return them to the vendor before they expire.",
                    rows, ["expiry", ""])


# ---------------------------------------------------------------- routes
def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def _user(ctx):
    return (ctx.get("user") or {}).get("username", "")


def api_sheet(ctx):
    return order_sheet(_db(), _q(ctx, "lead"), _q(ctx, "weeks"), _q(ctx, "all") == "1")


def api_expiry(ctx):
    return expiring(_db(), _q(ctx, "days"), _q(ctx, "all") == "1")


def api_settings(ctx):
    return save_settings(_db(), _user(ctx), ctx.get("body") or {})


def install(g):
    if g.get("_v12j_installed"):
        return
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    route = g["route"]
    route("GET", "/api/ordersheet", "view")(api_sheet)
    route("GET", "/api/expiry", "any")(api_expiry)
    route("POST", "/api/stockplan/settings", "master")(api_settings)
    from .counters import ui_file
    route("GET", "/ui/(stockplan\\.js)")(ui_file)
    _orig = I.create_invoice

    def create_invoice(db, user, doc_type, *a, **k):
        """Purchase invoice: keeps the expiry date of each item (one per line)."""
        date = a[0] if len(a) > 0 else k.get("date")
        lines = a[2] if len(a) > 2 else k.get("lines")
        exp = check_expiry(db, doc_type, date, lines, k.get("grn_ids")) if doc_type == "PI" else []
        res = _orig(db, user, doc_type, *a, **k)
        if any(exp) and isinstance(res, dict) and res.get("id"):
            ids = [r[0] for r in db.execute("SELECT id FROM invoice_line WHERE invoice_id=? ORDER BY id", (res["id"],))]
            if len(ids) == len(exp):
                for lid, e in zip(ids, exp):
                    if e:
                        db.execute("UPDATE invoice_line SET expiry=? WHERE id=?", (e, lid))
                if k.get("commit", True):
                    db.commit()
        return res
    create_invoice._v12j = True
    I.create_invoice = create_invoice
    _orig_get = I.get_invoice

    def get_invoice(db, iid):
        v = _orig_get(db, iid)
        try:
            if v.get("type") == "PI" and _has(db, "invoice_line", "expiry"):
                ex = [r[0] for r in db.execute("SELECT expiry FROM invoice_line WHERE invoice_id=? ORDER BY id", (iid,))]
                if len(ex) == len(v.get("lines") or []):
                    for l, e in zip(v["lines"], ex):
                        l["expiry"] = e or ""
        except Exception:
            pass
        return v
    I.get_invoice = get_invoice
    try:
        from . import mywork as MW
        if w_order not in MW.SOURCES:
            MW.SOURCES.insert(MW.SOURCES.index(MW.w_reorder) if MW.w_reorder in MW.SOURCES else len(MW.SOURCES), w_order)
            MW.SOURCES.append(w_expiry)
    except Exception:
        sys.stderr.write("v12j: my work sources not added\n")
    g["_v12j_installed"] = True
