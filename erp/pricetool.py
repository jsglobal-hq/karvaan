"""v17pp: Update Product Price for any items - all items with stock, one vendor's items, a brand, a category, one barcode or name,
or the items of one purchase bill. Side by side: stock, purchase cost (stock cost or last purchase, + transport: the lowest price the
counters allow), last purchase rate (date, vendor), trade price (TP), M.R.P., retail and wholesale price, with the profit (Rs and %)
of each. New prices are made in bulk on the screen (from cost / TP / last purchase / M.R.P. / today's price, plus or less a value or
a %, rounded) or typed, and saved together:
- retail and wholesale go through the counter rate rules (counters.api_rates_set): never below purchase + transport, not for goods
  priced from the atta full rate, kept in the price history; a user who cannot approve sends the change for approval (route).
- TP and M.R.P. are the item's own figures (TP clears to 0 = the last purchase bill's rate shows again), also in the price history.
All in one entry: if one retail / wholesale price is refused, nothing is saved.
v17pq: Product Price Inquiry (Alt+F9 anywhere): barcode or name -> rates, M.R.P., stock; cost / last purchase / profit for buyers only.
v17pr: purchase bill helpers: the vendor's items (F2), Update Net TP after saving, import products from Excel.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
from decimal import Decimal, ROUND_HALF_UP

from .db import ErpError, audit, rs, qn, to_paisa, local_ts

_G = {}
LIMIT = 800


def _db():
    return _G["g"]["DB"]


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) and v else v) or ""


def _g(row, k):
    try:
        return row[k] or 0
    except (IndexError, KeyError):
        return 0


def _cols(db):
    return {r[1] for r in db.execute("PRAGMA table_info(item)")}


def _label(it):
    t = (it["name"] + " " + (it["brand"] or "")).strip()
    return t + (" %s kg" % qn(it["weight_kg"]) if it["weight_kg"] else "")


def _in(ids):
    return ",".join(str(int(i)) for i in ids)


def items(db, q="", barcode="", vendor_id=None, brand="", company_id=None, category="", stock_only=False, invoice_id=None, limit=LIMIT):
    from . import counters as C
    cols = _cols(db)
    where, args = ["it.active=1"], []
    if invoice_id:
        where.append("it.id IN (SELECT item_id FROM invoice_line WHERE invoice_id=?)")
        args.append(int(invoice_id))
    if vendor_id:
        where.append("it.id IN (SELECT l.item_id FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                     "WHERE i.doc_type='PI' AND i.status='posted' AND i.party_id=?)")
        args.append(int(vendor_id))
    bc = str(barcode or "").strip()
    if bc:
        extra = ""
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='item_barcode'").fetchone():
            extra = " OR it.id IN (SELECT item_id FROM item_barcode WHERE barcode=?)"
            args_bc = [bc, bc]
        else:
            args_bc = [bc]
        where.append("(it.barcode=?" + extra + ")")
        args += args_bc
    for w in str(q or "").lower().split()[:6]:
        where.append("(lower(it.name || ' ' || COALESCE(it.brand,'') || ' ' || COALESCE(it.barcode,'')) LIKE ?)")
        args.append("%" + w + "%")
    if brand:
        where.append("lower(COALESCE(it.brand,''))=lower(?)")
        args.append(str(brand).strip())
    if company_id and "company_id" in cols:
        where.append("it.company_id=?")
        args.append(int(company_id))
    if category:
        where.append("it.category=?")
        args.append(category)
    st = {r[0]: (r[1] or 0, r[2] or 0) for r in db.execute("SELECT item_id, SUM(qty), SUM(value) FROM stock_move GROUP BY item_id")}
    if stock_only and not (invoice_id or bc):
        live = [i for i, (q_, v_) in st.items() if q_ != 0]
        if not live:
            return {"rows": [], "count": 0, "more": False}
        where.append("it.id IN (%s)" % _in(live))
    rows = db.execute("SELECT it.* FROM item it WHERE " + " AND ".join(where) + " ORDER BY it.name, it.brand, it.weight_kg LIMIT ?",
                      args + [int(limit) + 1]).fetchall()
    more = len(rows) > limit
    rows = rows[:limit]
    ids = [r["id"] for r in rows]
    last, changed = {}, {}
    if ids:
        for r in db.execute("SELECT l.item_id, l.cost, l.net, l.qty, i.doc_date, p.name FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                            "LEFT JOIN party p ON p.id=i.party_id WHERE i.doc_type='PI' AND i.status='posted' AND l.qty>0 AND l.item_id IN (%s) "
                            "ORDER BY i.doc_date, i.id, l.id" % _in(ids)):
            v = r[1] or r[2]
            if v and r[3]:
                last[r[0]] = (int((Decimal(v) * 1000 / Decimal(r[3])).quantize(Decimal("1"), rounding=ROUND_HALF_UP)), r[4], r[5] or "")
        for r in db.execute("SELECT item_id, MAX(ts) FROM price_history WHERE item_id IN (%s) GROUP BY item_id" % _in(ids)):
            changed[r[0]] = local_ts(r[1]) if r[1] else ""
    bk = C.Book(db)
    try:
        bk.preload()
    except Exception:
        pass
    out = []
    for it in rows:
        qty, val = st.get(it["id"], (0, 0))
        full = bk.full50(it) > 0
        if full:
            r_, w_ = bk.price(it, "retail")["price"], bk.price(it, "wholesale")["price"]
        else:
            r_, w_ = _g(it, "sale_price"), _g(it, "wholesale_price")
        try:
            fl = bk.floor(it)
        except Exception:
            fl = 0
        lt = last.get(it["id"])
        out.append({"item_id": it["id"], "barcode": it["barcode"] or "", "item": _label(it), "unit": it["unit"], "brand": it["brand"] or "",
                    "category": _g(it, "category") or "", "stock": qn(qty), "avg": rs(val * 1000 // qty) if qty > 0 and val > 0 else 0,
                    "cost": rs(fl), "transport": rs(_g(it, "transport_cost")), "last_tp": rs(lt[0]) if lt else 0, "last_date": lt[1] if lt else "",
                    "last_vendor": lt[2] if lt else "", "tp": rs(_g(it, "trade_price")), "mrp": rs(_g(it, "mrp")),
                    "retail": rs(r_), "wholesale": rs(w_), "by_full": full, "changed": changed.get(it["id"], "")})
    return {"rows": out, "count": len(out), "more": more}


def _money(v, what, lab, allow_zero=False):
    try:
        f = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        raise ErpError("%s of %s is not a number" % (what, lab))
    if f < 0 or (f == 0 and not allow_zero):
        raise ErpError("%s of %s must be above zero" % (what, lab))
    return to_paisa(round(f, 2))


def update(db, user, b):
    from . import counters as C
    cols = _cols(db)
    note = (str(b.get("note") or "").strip() or "Update Product Price")[:80]
    rw, own, warns = [], [], []
    for c in b.get("changes") or []:
        it = db.execute("SELECT * FROM item WHERE id=?", (int(c.get("item_id") or 0),)).fetchone()
        if not it:
            raise ErpError("Item not found")
        lab = _label(it)
        x = {"item_id": it["id"]}
        for k, col in (("retail", "sale_price"), ("wholesale", "wholesale_price")):
            if c.get(k) not in (None, ""):
                if _money(c.get(k), k.title() + " price", lab) != _g(it, col):
                    x[k] = c.get(k)
        if len(x) > 1:
            rw.append(x)
        for k, col in (("tp", "trade_price"), ("mrp", "mrp")):
            if c.get(k) in (None, "") or col not in cols:
                continue
            new = _money(c.get(k), "TP" if k == "tp" else "M.R.P.", lab, allow_zero=True)
            if new != _g(it, col):
                own.append((it, k, col, new))
    if not rw and not own:
        raise ErpError("No price was changed")
    n = 0
    for it, k, col, new in own:
        old = _g(it, col)
        db.execute("UPDATE item SET %s=? WHERE id=?" % col, (new, it["id"]))
        try:
            db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note,counter) VALUES(?,?,?,?,?,?)", (it["id"], old, new, user, note, k))
        except Exception:
            db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note) VALUES(?,?,?,?,?)", (it["id"], old, new, user, note + " " + k))
        n += 1
    if own:
        audit(db, user, "prices.tp_mrp", "%d TP / M.R.P. changes %s" % (len(own), note))
    if rw:                                                   # commits everything, or rolls everything back and says why
        r = C.api_rates_set({"user": {"username": user}, "body": {"changes": rw, "note": note}})
        n += r.get("changed", 0)
        warns = r.get("warnings") or []
    else:
        db.commit()
    return {"ok": True, "changed": n, "warnings": warns}


def _find_items(db, code):
    """One item by its barcode (also an old / extra barcode), else up to 25 items by name words."""
    code = str(code or "").strip()
    if not code:
        return None, []
    it = db.execute("SELECT * FROM item WHERE barcode=? AND active=1", (code,)).fetchone()
    if not it and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='item_barcode'").fetchone():
        it = db.execute("SELECT it.* FROM item_barcode b JOIN item it ON it.id=b.item_id WHERE b.barcode=? AND b.active=1 AND it.active=1",
                        (code,)).fetchone()
    if it:
        return it, []
    where, args = ["active=1"], []
    for w in code.lower().split()[:6]:
        where.append("(lower(name || ' ' || COALESCE(brand,'') || ' ' || COALESCE(barcode,'')) LIKE ?)")
        args.append("%" + w + "%")
    rows = db.execute("SELECT * FROM item WHERE " + " AND ".join(where) + " ORDER BY name, brand, weight_kg LIMIT 26", args).fetchall()
    if len(rows) == 1:
        return rows[0], []
    return None, rows[:25]


def inquiry(db, user, code="", item_id=None, see_cost=False):
    """Product Price Inquiry: scan a barcode (or type a name) -> name, sale rates, M.R.P., stock; cost and profit only for buyers."""
    from . import counters as C
    if item_id:
        it, many = db.execute("SELECT * FROM item WHERE id=?", (int(item_id),)).fetchone(), []
    else:
        it, many = _find_items(db, code)
    bk = C.Book(db)
    if not it:
        if not many:
            raise ErpError("Koi item nahi mila: %s" % (str(code or "").strip() or "-"))
        out = []
        for r in many:
            q = db.execute("SELECT COALESCE(SUM(qty),0) FROM stock_move WHERE item_id=?", (r["id"],)).fetchone()[0]
            out.append({"item_id": r["id"], "item": _label(r), "barcode": r["barcode"] or "", "retail": rs(bk.price(r, "retail")["price"]),
                        "stock": qn(q), "unit": r["unit"]})
        return {"many": out}
    q, v = db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move WHERE item_id=?", (it["id"],)).fetchone()
    rp, wp = bk.price(it, "retail"), bk.price(it, "wholesale")
    codes = []
    try:
        codes = [r[0] for r in db.execute("SELECT barcode FROM item_barcode WHERE item_id=? AND active=1 ORDER BY id DESC", (it["id"],))]
    except Exception:
        pass
    ls = db.execute("SELECT i.doc_date FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE l.item_id=? AND i.doc_type='SI' "
                    "AND i.status='posted' ORDER BY i.doc_date DESC, i.id DESC LIMIT 1", (it["id"],)).fetchone()
    out = {"item_id": it["id"], "item": _label(it), "barcode": it["barcode"] or "", "other_barcodes": [c for c in codes if c != it["barcode"]],
           "unit": it["unit"], "brand": it["brand"] or "", "category": _g(it, "category") or "", "retail": rs(rp["price"]),
           "wholesale": rs(wp["price"]), "by_full": bool(rp.get("by_full")), "mrp": rs(_g(it, "mrp")), "stock": qn(q),
           "last_sale": ls[0] if ls else "", "counter": C.counter_of(db, user), "see_cost": bool(see_cost)}
    if see_cost:
        r = db.execute("SELECT l.cost, l.net, l.qty, i.doc_date, p.name FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id LEFT JOIN party p "
                       "ON p.id=i.party_id WHERE l.item_id=? AND i.doc_type='PI' AND i.status='posted' AND l.qty>0 ORDER BY i.doc_date DESC, i.id DESC, "
                       "l.id DESC LIMIT 1", (it["id"],)).fetchone()
        try:
            fl = bk.floor(it)
        except Exception:
            fl = 0
        lt = int((Decimal(r[0] or r[1]) * 1000 / Decimal(r[2])).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if r and (r[0] or r[1]) and r[2] else 0
        out.update({"cost": rs(fl), "avg": rs(v * 1000 // q) if q > 0 and v > 0 else 0, "transport": rs(_g(it, "transport_cost")),
                    "last_tp": rs(lt), "last_date": r[3] if r else "", "last_vendor": (r[4] or "") if r else "", "tp": rs(_g(it, "trade_price"))})
    return out


# ---------------------------------------------------------------- v17pr: the market-style purchase screen (pifast.js)
def vendor_items(db, party_id, limit=600):
    """F2 on the purchase bill: every item bought from this vendor before, with the last cost price and date."""
    pid = int(party_id or 0)
    if not pid:
        raise ErpError("Pehle vendor chunein")
    rows = db.execute("SELECT l.item_id, l.rate, l.cost, l.net, l.qty, i.doc_date, i.number FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                      "WHERE i.doc_type='PI' AND i.status='posted' AND i.party_id=? AND l.qty>0 ORDER BY i.doc_date, i.id, l.id", (pid,)).fetchall()
    last, times = {}, {}
    for r in rows:
        last[r[0]] = r
        times[r[0]] = times.get(r[0], 0) + 1
    if not last:
        return {"rows": []}
    st = {r[0]: r[1] or 0 for r in db.execute("SELECT item_id, SUM(qty) FROM stock_move WHERE item_id IN (%s) GROUP BY item_id" % _in(last))}
    out = []
    for it in db.execute("SELECT * FROM item WHERE active=1 AND id IN (%s) ORDER BY name, brand, weight_kg" % _in(last)).fetchall():
        r = last[it["id"]]
        v = r[2] or r[3]
        ntp = int((Decimal(v) * 1000 / Decimal(r[4])).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if v and r[4] else 0
        out.append({"item_id": it["id"], "barcode": it["barcode"] or "", "item": _label(it), "unit": it["unit"], "cost_price": rs(r[1] or 0),
                    "net_tp": rs(ntp), "date": r[5], "number": r[6], "times": times[it["id"]], "stock": qn(st.get(it["id"], 0)),
                    "sale": rs(_g(it, "sale_price"))})
    return {"rows": out[:limit]}


def net_tp(db, user, invoice_id):
    """'Update Net TP' on the purchase bill: an item that has its own TP gets this bill's net rate as its TP
    (an item without its own TP already shows the last bill's rate)."""
    inv = db.execute("SELECT * FROM invoice WHERE id=?", (int(invoice_id or 0),)).fetchone()
    if not inv or inv["doc_type"] != "PI" or inv["status"] != "posted":
        raise ErpError("Purchase bill nahi mila")
    if "trade_price" not in _cols(db):
        return {"ok": True, "changed": 0, "items": []}
    per = {}
    for r in db.execute("SELECT item_id, cost, net, qty FROM invoice_line WHERE invoice_id=? AND qty>0 ORDER BY id", (inv["id"],)):
        v = r[1] or r[2]
        if v and r[3]:
            per[r[0]] = int((Decimal(v) * 1000 / Decimal(r[3])).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    note = ("Net TP " + (inv["number"] or ""))[:80]
    done = []
    for iid, ntp in per.items():
        it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
        old = _g(it, "trade_price") if it else 0
        if not it or not old or ntp <= 0 or abs(old - ntp) < 1:
            continue
        db.execute("UPDATE item SET trade_price=? WHERE id=?", (ntp, iid))
        try:
            db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note,counter) VALUES(?,?,?,?,?,?)", (iid, old, ntp, user, note, "tp"))
        except Exception:
            db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note) VALUES(?,?,?,?,?)", (iid, old, ntp, user, note + " tp"))
        done.append({"item": _label(it), "old": rs(old), "new": rs(ntp)})
    if done:
        audit(db, user, "prices.net_tp", "%d TP from %s" % (len(done), inv["number"]))
    db.commit()
    return {"ok": True, "changed": len(done), "items": done}


def api_vendor_items(ctx):
    return vendor_items(_db(), _q(ctx, "party_id"))


def api_net_tp(ctx):
    b = ctx.get("body") or {}
    return net_tp(_db(), ctx["user"]["username"], b.get("invoice_id"))


def api_sheet(ctx):
    """Import products into the purchase bill: the rows of an Excel (.xlsx) or CSV file (nothing is saved)."""
    from .ext11 import read_sheet
    rows = read_sheet(ctx.get("raw") or b"")
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if len(rows) > 1001:
        raise ErpError("File mein 1000 se zyada lines hain")
    return {"rows": rows}


def _scope_add():
    """Price inquiry for every job; the purchaser's own screens."""
    from . import scope as SC
    for p in (r"/api/pricetool/inquiry",):
        if p not in SC.COMMON_GET:
            SC.COMMON_GET.append(p)
    pj = SC.JOBS.get("purchaser")
    if pj is not None:
        for p in (r"/api/pricetool/vendor-items",):
            if p not in pj.setdefault("get", []):
                pj["get"].append(p)
    add = {"purchaser": [("pur", "pricetool"), ("pur", "priceinq")], "store": [("stk", "priceinq")], "staff": [("sal", "priceinq"), ("pos", "priceinq")],
           "cashier": [("pos", "priceinq")], "sales": [("sal", "priceinq")]}
    for job, ms in add.items():
        j = SC.JOBS.get(job)
        if not j or not isinstance(j.get("menu"), list):
            continue
        for g_, s_ in ms:
            if not any(m[0] == g_ and m[1] == s_ for m in j["menu"]):
                j["menu"].append([g_, s_, "", 1])


def api_inquiry(ctx):
    from . import auth
    u = ctx["user"]
    see = auth.can(u, "purchase") or auth.can(u, "approve")
    return inquiry(_db(), u["username"], _q(ctx, "code"), _q(ctx, "item_id") or None, see)


def api_items(ctx):
    return items(_db(), _q(ctx, "q"), _q(ctx, "barcode"), _q(ctx, "vendor_id") or None, _q(ctx, "brand"), _q(ctx, "company_id") or None,
                 _q(ctx, "category"), _q(ctx, "stock") == "1", _q(ctx, "invoice_id") or None)


def api_update(ctx):
    return update(_db(), ctx["user"]["username"], ctx.get("body") or {})


def install(g):
    if g.get("_v17pp"):
        return
    g["_v17pp"] = True
    _G["g"] = g
    r = g["route"]
    r("GET", "/api/pricetool/items", "purchase")(api_items)
    r("GET", "/api/pricetool/inquiry", "any")(api_inquiry)
    r("POST", "/api/pricetool/update", "purchase", approve=True,
      label=lambda c: "Product prices: %d items" % len((c.get("body") or {}).get("changes") or []))(api_update)
    r("GET", "/api/pricetool/vendor-items", "post")(api_vendor_items)
    r("POST", "/api/pricetool/net-tp", "post")(api_net_tp)
    r("POST", "/api/pricetool/sheet", "post")(api_sheet)
    from .counters import ui_file
    r("GET", "/ui/(pricetool\\.js)")(ui_file)
    r("GET", "/ui/(pifast\\.js)")(ui_file)
    try:
        from . import ext11 as X                              # the purchaser may set the prices of what he bought
        for p in (r"/api/pricetool/update", r"/api/pricetool/items", r"/api/pricetool/inquiry", r"/api/pricetool/vendor-items",
                  r"/api/pricetool/net-tp", r"/api/pricetool/sheet"):
            if p not in X.PURCHASER_OK:
                X.PURCHASER_OK.append(p)
    except Exception:
        pass
    try:
        _scope_add()
    except Exception:
        import sys as _s, traceback as _tb
        _s.stderr.write("v17pr pricetool scope: " + _tb.format_exc())
