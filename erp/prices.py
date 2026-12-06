"""v13b: Update Product Price.
Saving a purchase invoice does not change any sale price any more. After saving, the "Update Product Price" page opens with the
items of that bill: the new cost (net TP), the last TP, the M.R.P. and today's retail / wholesale prices. The new prices can be
made from the cost (TP + margin %) or typed, and are saved only when "Update prices" is pressed. The same page opens for any
purchase invoice from the purchase list. A user who cannot approve sends the new prices for approval, like any rate change.
Prices stay above purchase + transport cost (the counter rate rules); goods priced from the full rate and the daily cut are left alone.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
from .db import ErpError, rs, qn
from . import inventory as I

_G = {}


def _db():
    return _G["DB"]


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def _g(row, k):
    try:
        return row[k] or 0
    except (IndexError, KeyError):
        return 0


def now_prices(db, ids):
    """Today's prices of these items: retail (sale price), wholesale, M.R.P., lowest allowed price, priced by the full rate?"""
    from . import counters as C
    bk = C.Book(db)
    out = {}
    for iid in ids:
        it = db.execute("SELECT * FROM item WHERE id=?", (int(iid),)).fetchone()
        if not it:
            continue
        full = bk.full50(it) > 0
        lt, ld = I.last_tp(db, it["id"], ("9999-12-31", 1 << 62))
        out[it["id"]] = {"item_id": it["id"], "item": I._label(it), "unit": it["unit"], "retail": rs(it["sale_price"] or 0), "wholesale": rs(_g(it, "wholesale_price")),
                         "mrp": rs(_g(it, "mrp")), "floor": rs(bk.floor(it)), "by_full": full, "last_tp": rs(lt or 0), "last_date": ld or "",
                         "stock": qn(I.on_hand(db, it["id"]))}
    return out


def api_items(ctx):
    ids = [int(x) for x in _q(ctx, "ids").split(",") if x.strip().isdigit()][:300]
    p = now_prices(_db(), ids)
    return [p[i] for i in ids if i in p]


def api_bill(ctx):
    db = _db()
    v = I.get_invoice(db, int(ctx["m"].group(1)))
    if v["type"] != "PI":
        raise ErpError("Prices are updated from a purchase invoice")
    ids = []
    for l in v["lines"]:
        if l["item_id"] not in ids:
            ids.append(l["item_id"])
    cur = now_prices(db, ids)
    seen, lines = {}, []
    for l in v["lines"]:
        if l["item_id"] in seen:                          # the same item twice on the bill: one line, quantities added
            x = seen[l["item_id"]]
            x["qty"] = round(x["qty"] + l["qty"], 3); x["_cost"] += l["cost"]
            x["ntp"] = round(x["_cost"] / x["qty"], 2) if x["qty"] else 0
            continue
        x = dict(cur.get(l["item_id"], {}), item_id=l["item_id"], qty=l["qty"], _cost=l["cost"],
                 ntp=round(l["cost"] / l["qty"], 2) if l["qty"] else 0, bill_sale=l.get("sale_price") or 0, bill_mrp=l.get("mrp") or 0,
                 bill_last_tp=l.get("last_tp") or 0, bill_last_date=l.get("last_date") or "")
        seen[l["item_id"]] = x
        lines.append(x)
    for x in lines:
        x.pop("_cost", None)
    return {"id": v["id"], "number": v["number"], "date": v["date"], "party": v["party"], "status": v["status"], "total": v["total"], "lines": lines}


def api_update(ctx):
    """The new prices: through the counter rate rules (above cost + transport, not for full-rate goods), kept in the price history."""
    from . import counters as C
    b = ctx.get("body") or {}
    src = str(b.get("source") or "").strip()[:40]
    ch = []
    for c in b.get("changes") or []:
        x = {"item_id": c.get("item_id")}
        for k in ("retail", "wholesale"):
            if c.get(k) not in (None, ""):
                x[k] = c.get(k)
        if len(x) > 1:
            ch.append(x)
    if not ch:
        raise ErpError("No price was changed")
    ctx2 = dict(ctx, body={"changes": ch, "note": ("Purchase " + src) if src else "Update Product Price"})
    return C.api_rates_set(ctx2)


def install(g):
    if g.get("_v13b_prices"):
        return
    _G["DB"] = g["DB"]
    r = g["route"]
    r("GET", "/api/prices/items", "purchase")(api_items)
    r("GET", "/api/prices/bill/(\\d+)", "purchase")(api_bill)
    r("POST", "/api/prices/update", "purchase", approve=True,
      label=lambda c: "Sale prices" + ((" from " + str((c.get("body") or {}).get("source"))) if (c.get("body") or {}).get("source") else "")
      + ": %d items" % len((c.get("body") or {}).get("changes") or []))(api_update)
    from .counters import ui_file
    r("GET", "/ui/(prices\\.js)")(ui_file)
    try:
        from . import ext11 as X                          # the purchaser may set the prices of what he bought
        for p in (r"/api/prices/update",):
            if p not in X.PURCHASER_OK:
                X.PURCHASER_OK.append(p)
    except Exception:
        pass
    g["_v13b_prices"] = True
