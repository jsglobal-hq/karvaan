"""v14l: Stock TP analysis - every item's stock on hand with its purchase price (the books' average cost of that stock), trade price (TP),
retail and wholesale counter prices; stock value, TP value, retail / wholesale sale value, the expected profit and margin of each.
Worked out on every request from the stock moves and the item prices, so it follows every sale, purchase, return, transfer and price change.

TP: the item's own trade price (the company's TP, set here or from Excel); while an item has none, the net rate of its last purchase bill
is shown (marked "bill"). Search by barcode (scan or type) or name; the report goes out as Excel; an Excel with Trade price / Retail price /
Wholesale price columns comes back in: items found by ERP ID, then barcode, then exact name - never a new or second item; Check first, then Save.
The purchase price is never set from Excel: it is what the stock cost (opening stock, purchase bills).
v14n: the Items screen gets "Edit" on every item: name, brand, company, unit, category, weight per unit, packing, reorder level.
Unit and weight cannot change once the item has stock entries (its stock and costs are counted in that unit); the same name + brand +
unit + weight cannot be on two items. Every change is in the activity log; the item goes to the shop server as usual.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import io
import re
from decimal import Decimal, ROUND_HALF_UP

from .db import ErpError, audit, to_paisa, to_milli, rs, qn

_G = {}
KINDS = {"tp": "trade_price", "retail": "sale_price", "wholesale": "wholesale_price"}
NAMES = {"tp": "Trade price (TP)", "retail": "Retail price", "wholesale": "Wholesale price"}


def _db():
    return _G["g"]["DB"]


def ensure(db):
    if not any(c[1] == "trade_price" for c in db.execute("PRAGMA table_info(item)")):
        db.execute("ALTER TABLE item ADD COLUMN trade_price INT DEFAULT 0")
        db.commit()


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def _label(it):
    t = (it["name"] + " " + (it["brand"] or "")).strip()
    return t + (" %s kg" % it["weight_kg"] if it["weight_kg"] else "")


def _book(db):
    try:
        from .counters import Book
        return Book(db)
    except Exception:
        return None


def _g(row, k):
    try:
        v = row[k]
    except (IndexError, KeyError):
        return 0
    return v or 0


def _money(v):
    s = str(v if v is not None else "").replace(",", "").replace("Rs", "").replace("rs", "").strip()
    if not s:
        return None
    try:
        f = float(s)
    except ValueError:
        return -1
    return to_paisa(round(f, 2)) if f > 0 else -1


def _last_bill_tp(db):
    """item id -> net rate per unit (paisa) of its last purchase bill."""
    out = {}
    for iid, cost, net, q in db.execute("SELECT l.item_id, l.cost, l.net, l.qty FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                                        "WHERE i.doc_type='PI' AND i.status='posted' AND l.qty>0 ORDER BY i.doc_date, i.id, l.id"):
        v = cost or net
        if v and q:
            out[iid] = int((Decimal(v) * 1000 / Decimal(q)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return out


def _pct(p, s):
    return round(p * 100.0 / s, 1) if s else None


def analysis(db, godown_id=None, all_items=False, q="", barcode=""):
    g = int(godown_id) if godown_id else None
    st = {r[0]: (r[1] or 0, r[2] or 0) for r in db.execute("SELECT item_id, SUM(qty), SUM(value) FROM stock_move" + (" WHERE godown_id=?" if g else "") +
                                                          " GROUP BY item_id", (g,) if g else ())}
    bill = _last_bill_tp(db)
    bk = _book(db)
    q, barcode = _norm(q), str(barcode or "").strip()
    rows = []
    T = {k: 0 for k in ("qty", "sv", "tv", "rv", "wv", "rp", "wp", "rv_p", "wv_p")}
    C = {"no_tp": 0, "no_retail": 0, "no_wholesale": 0, "negative": 0, "tp_bill": 0}
    for it in db.execute("SELECT * FROM item WHERE active=1 ORDER BY name, brand, weight_kg"):
        qty, val = st.get(it["id"], (0, 0))
        if not all_items and qty == 0 and val == 0:
            continue
        lab = _label(it)
        bc = it["barcode"] or ""
        if barcode and bc != barcode:
            continue
        if q and q not in _norm(lab + " " + bc):
            continue
        full = bk is not None and bk.full50(it) > 0
        if full:
            r_, w_ = bk.price(it, "retail")["price"], bk.price(it, "wholesale")["price"]
        else:
            r_, w_ = _g(it, "sale_price"), _g(it, "wholesale_price")
        tp, src = _g(it, "trade_price"), "item"
        if not tp and bill.get(it["id"]):
            tp, src = bill[it["id"]], "bill"
        avg = (val * 1000 // qty) if qty > 0 else 0
        tv = tp * qty // 1000
        rv = r_ * qty // 1000
        wv = w_ * qty // 1000
        rp = rv - val if r_ else None
        wp = wv - val if w_ else None
        T["qty"] += qty
        T["sv"] += val
        T["tv"] += tv
        T["rv"] += rv
        T["wv"] += wv
        if rp is not None:
            T["rp"] += rp
            T["rv_p"] += rv
        if wp is not None:
            T["wp"] += wp
            T["wv_p"] += wv
        C["no_tp"] += 0 if tp else 1
        C["tp_bill"] += 1 if tp and src == "bill" else 0
        C["no_retail"] += 0 if r_ else 1
        C["no_wholesale"] += 0 if w_ else 1
        C["negative"] += 1 if qty < 0 else 0
        rows.append({"item_id": it["id"], "item": lab, "barcode": bc, "unit": it["unit"], "qty": qn(qty), "purchase": rs(avg) if avg else None,
                     "tp": rs(tp) if tp else None, "tp_src": src if tp else "", "retail": rs(r_) if r_ else None, "wholesale": rs(w_) if w_ else None,
                     "by_full": full, "stock_value": rs(val), "tp_value": rs(tv), "retail_value": rs(rv), "wholesale_value": rs(wv),
                     "retail_profit": rs(rp) if rp is not None else None, "retail_margin": _pct(rp, rv) if rp is not None else None,
                     "wholesale_profit": rs(wp) if wp is not None else None, "wholesale_margin": _pct(wp, wv) if wp is not None else None})
    gn = db.execute("SELECT name FROM godown WHERE id=?", (g,)).fetchone() if g else None
    return {"godown": gn[0] if gn else "All godowns", "godown_id": g, "all": bool(all_items), "at": dt.datetime.now().isoformat(timespec="seconds"),
            "rows": rows, "totals": {"items": len(rows), "qty": qn(T["qty"]), "stock_value": rs(T["sv"]), "tp_value": rs(T["tv"]),
                                     "retail_value": rs(T["rv"]), "wholesale_value": rs(T["wv"]), "retail_profit": rs(T["rp"]),
                                     "retail_margin": _pct(T["rp"], T["rv_p"]), "wholesale_profit": rs(T["wp"]), "wholesale_margin": _pct(T["wp"], T["wv_p"]),
                                     **C}}


# ---------------------------------------------------------------- prices
def _put(db, user, it, kind, new, note):
    col = KINDS[kind]
    old = _g(it, col)
    if new == old:
        return False
    db.execute("UPDATE item SET %s=? WHERE id=?" % col, (new, it["id"]))
    try:
        db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note,counter) VALUES(?,?,?,?,?,?)", (it["id"], old, new, user, note, kind))
    except Exception:
        db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note) VALUES(?,?,?,?,?)", (it["id"], old, new, user, note + " " + kind))
    return True


def set_price(db, user, b):
    kind = b.get("kind")
    if kind not in KINDS:
        raise ErpError("Choose TP, retail or wholesale")
    it = db.execute("SELECT * FROM item WHERE id=? AND active=1", (int(b.get("item_id") or 0),)).fetchone()
    if not it:
        raise ErpError("Item not found")
    bk = _book(db)
    if kind != "tp" and bk is not None and bk.full50(it) > 0:
        raise ErpError("%s is priced from the atta full rate and the daily cut (Counter rates)" % _label(it))
    v = _money(b.get("value"))
    if kind == "tp" and v is None:
        v = 0                                                # TP cleared: the last purchase bill's rate shows again
    if v is None or v < 0:
        raise ErpError("%s must be a number above zero" % NAMES[kind])
    if _put(db, user, it, kind, v, "stock TP analysis"):
        audit(db, user, "stocktp.price", "%s %s: %s -> %s" % (_label(it), kind, rs(_g(it, KINDS[kind])), rs(v)))
    db.commit()
    return {"ok": True, "kind": kind, "value": rs(v)}


# ---------------------------------------------------------------- Excel out
HEAD = ["Sr", "ERP ID", "Item name", "Barcode", "Unit", "Stock qty", "Purchase price", "Trade price (TP)", "TP from", "Retail price", "Wholesale price",
        "Stock value", "TP value", "Retail value", "Wholesale value", "Retail profit", "Retail margin %", "Wholesale profit", "Wholesale margin %"]


def report_xlsx(db, godown_id=None, all_items=False, q="", barcode=""):
    R = analysis(db, godown_id, all_items, q, barcode)
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Stock TP analysis"
    ws.append([_company_name() + " - STOCK TP ANALYSIS"])
    ws.append(["Godown", R["godown"], "", "Made", R["at"].replace("T", " ")[:16]])
    ws.append(["Purchase price = the stock's average cost (opening / purchase bills). TP 'bill' = not the item's own TP, but the rate of the last purchase bill."])
    ws.append(["To bring the prices back: change Trade price / Retail price / Wholesale price and upload this same file in 'Prices from Excel'. Do not change the ERP ID."])
    ws.append([])
    ws.append(HEAD)
    hr = ws.max_row
    for c in ws[hr]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3A5F")
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    for i, x in enumerate(R["rows"], 1):
        ws.append([i, x["item_id"], x["item"], x["barcode"], x["unit"], x["qty"], x["purchase"], x["tp"], x["tp_src"], x["retail"], x["wholesale"],
                   x["stock_value"], x["tp_value"], x["retail_value"], x["wholesale_value"], x["retail_profit"], x["retail_margin"],
                   x["wholesale_profit"], x["wholesale_margin"]])
    T = R["totals"]
    ws.append([])
    ws.append(["", "", "TOTAL: %d items" % T["items"], "", "", T["qty"], "", "", "", "", "", T["stock_value"], T["tp_value"], T["retail_value"],
               T["wholesale_value"], T["retail_profit"], T["retail_margin"], T["wholesale_profit"], T["wholesale_margin"]])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    ws["A1"].font = Font(bold=True, size=14)
    for col, wd in zip("ABCDEFGHIJKLMNOPQRS", (6, 10, 42, 16, 8, 10, 11, 11, 7, 11, 11, 13, 13, 13, 13, 13, 9, 13, 9)):
        ws.column_dimensions[col].width = wd
    for row in ws.iter_rows(min_row=hr + 1, max_row=ws.max_row):
        for c in row[6:19]:
            if c.column not in (9, 17, 19):
                c.number_format = "#,##0.00"
    ws.freeze_panes = ws.cell(hr + 1, 4)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


# ---------------------------------------------------------------- Excel in
ICOLS = [("tp from", "tp_src"), ("erp id", "item_id"), ("item id", "item_id"), ("barcode", "barcode"), ("bar code", "barcode"), ("item code", "barcode"),
         ("item name", "name"), ("item", "name"), ("name", "name"), ("trade price*", "tp"), ("tp", "tp"), ("t p", "tp"), ("tp price*", "tp"),
         ("trade*", "tp"), ("retail price*", "retail"), ("retail*", "retail"), ("sale price*", "retail"), ("sale rate*", "retail"), ("s price*", "retail"),
         ("wholesale price*", "wholesale"), ("wholesale*", "wholesale"), ("purchase price*", "purchase"), ("purchase*", "purchase"), ("cost*", "purchase")]


def import_prices(db, user, filename, data, dry=True):
    from . import opening as OP
    t = OP._table(OP.sheets(filename, data), ICOLS, ("tp", "retail", "wholesale"), (), prefer=("stock tp analysis",))
    if not t or not any(f in t[2] for f in ("item_id", "barcode", "name")):
        raise ErpError("No heading row found. The sheet needs Barcode or Item name, and Trade price / Retail price (Sale price) / Wholesale price.")
    sheet, head, cm, rows = t

    def col(r, f):
        j = cm.get(f)
        return r[j] if j is not None and j < len(r) else ""

    items = {r["id"]: r for r in db.execute("SELECT * FROM item WHERE active=1")}
    by_bc, by_name = {}, {}
    for it in items.values():
        if it["barcode"]:
            by_bc.setdefault(str(it["barcode"]).strip(), []).append(it["id"])
        for k in {_norm(it["name"]), _norm(_label(it))}:
            by_name.setdefault(k, []).append(it["id"])
    bk = _book(db)
    bill = _last_bill_tp(db) if "tp_src" in cm else {}
    found = {"id": 0, "barcode": 0, "name": 0}
    unmatched, ambiguous, errs, warns, twice = [], [], [], [], 0
    want = {}                                                        # item id -> {kind: paisa}
    for n, r in enumerate(rows, start=head + 1):
        name = " ".join(str(col(r, "name") or "").split())
        bc = str(col(r, "barcode") or "").strip()
        if bc.lower() in ("none", "nan"):
            bc = ""
        raw_id = str(col(r, "item_id") or "").strip()
        if not (name or bc or raw_id):
            continue
        iid, how = None, ""
        if raw_id:
            try:
                k = int(float(raw_id))
                if k in items:
                    iid, how = k, "id"
            except ValueError:
                pass
        if iid is None and bc:
            ids = by_bc.get(bc, [])
            if len(ids) > 1 and name:
                ids = [i for i in ids if _norm(name) in (_norm(items[i]["name"]), _norm(_label(items[i])))] or ids
            if len(ids) == 1:
                iid, how = ids[0], "barcode"
            elif len(ids) > 1:
                ambiguous.append("Row %d: barcode %s is on %d items (%s)" % (n, bc, len(ids), ", ".join(_label(items[i]) for i in ids[:3])))
                continue
        if iid is None and name:
            ids = by_name.get(_norm(name), [])
            if len(ids) == 1:
                iid, how = ids[0], "name"
            elif len(ids) > 1:
                ambiguous.append("Row %d: %s - %d items have this name" % (n, name, len(ids)))
                continue
        if iid is None:
            if name.upper().startswith("TOTAL"):
                continue
            unmatched.append("Row %d: %s %s" % (n, name or "-", bc))
            continue
        vals = {}
        for k in ("tp", "retail", "wholesale"):
            if k not in cm:
                continue
            v = col(r, k)
            if str(v or "").strip().lower() in ("", "-", "atta rate"):
                continue
            m = _money(v)
            if m is None:
                continue
            if m < 0:
                errs.append("Row %d %s: %s '%s' must be a number above zero" % (n, name or bc, NAMES[k], v))
                continue
            vals[k] = m
        if "tp" in vals and str(col(r, "tp_src") or "").strip().lower() == "bill" and abs(vals["tp"] - bill.get(iid, -99)) <= 1:
            del vals["tp"]                                           # the report's own TP from the last bill, sent back untouched: not the item's TP
        if not vals:
            continue
        found[how] += 1
        if iid in want:
            twice += 1
        want.setdefault(iid, {}).update(vals)
    ch = {"tp": [], "retail": [], "wholesale": []}
    full_skip = []
    for iid, vals in want.items():
        it = items[iid]
        full = bk is not None and bk.full50(it) > 0
        for k, v in vals.items():
            if k != "tp" and full:
                full_skip.append(_label(it))
                continue
            if v != _g(it, KINDS[k]):
                ch[k].append((it, v))
        sale = [vals.get("retail") or _g(it, "sale_price"), vals.get("wholesale") or _g(it, "wholesale_price")]
        tp = vals.get("tp") or _g(it, "trade_price")
        if tp and any(0 < s < tp for s in sale):
            warns.append("%s: sale price below TP %s" % (_label(it), format(rs(tp), ",.2f")))
    out = {"ok": not errs, "dry": bool(dry), "sheet": sheet, "items": len(want), "found_by_id": found["id"], "found_by_barcode": found["barcode"],
           "found_by_name": found["name"], "tp": len(ch["tp"]), "retail": len(ch["retail"]), "wholesale": len(ch["wholesale"]),
           "unmatched": len(unmatched), "unmatched_list": unmatched[:40], "ambiguous": len(ambiguous), "ambiguous_list": ambiguous[:20],
           "twice": twice, "atta_skipped": len(set(full_skip)), "purchase_ignored": "purchase" in cm,
           "errors": errs[:30], "more_errors": max(0, len(errs) - 30), "warnings": warns[:20], "more_warnings": max(0, len(warns) - 20),
           "samples": ["%s: %s %s -> %s" % (_label(it), NAMES[k], format(rs(_g(it, KINDS[k])), ",.2f"), format(rs(v), ",.2f"))
                       for k in ("tp", "retail", "wholesale") for it, v in ch[k][:6]]}
    if errs or dry:
        return out
    for k in ("tp", "retail", "wholesale"):
        for it, v in ch[k]:
            _put(db, user, it, k, v, "stock TP Excel")
    audit(db, user, "stocktp.import", "%s: TP %d, retail %d, wholesale %d" % (filename, out["tp"], out["retail"], out["wholesale"]))
    db.commit()
    return out


# ---------------------------------------------------------------- v14n: edit an item
CATS = ("Goods", "Bardana", "Material")


def edit_item(db, user, iid, b):
    it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
    if not it:
        raise ErpError("Item not found")
    from . import ext11 as X
    name = " ".join(str(b.get("name", it["name"]) or "").split())
    brand = " ".join(str(b.get("brand", it["brand"]) or "").split())
    if not name:
        raise ErpError("Item name is required")
    if len(name) > 150 or len(brand) > 60:
        raise ErpError("Name or brand is too long")
    unit = str(b.get("unit", it["unit"]) or "").strip()
    if unit != it["unit"] and unit not in X.UNITS:
        raise ErpError("Unit must be one of: " + ", ".join(X.UNITS))
    cat = str(b.get("category", it["category"]) or "Goods").strip().capitalize()
    if cat not in CATS:
        raise ErpError("Category must be Goods, Bardana or Material")
    try:
        w = float(str(b.get("weight_kg", it["weight_kg"] or 0) or 0).replace(",", ""))
    except ValueError:
        raise ErpError("Weight per unit must be a number (kg)")
    if w < 0:
        raise ErpError("Weight cannot be negative")
    w = int(w) if w == int(w) else round(w, 3)
    if (unit, w) != (it["unit"], it["weight_kg"] or 0) and db.execute("SELECT 1 FROM stock_move WHERE item_id=? LIMIT 1", (iid,)).fetchone():
        raise ErpError("%s already has stock entries, so its unit and weight cannot change (stock is counted in %s)" % (it["name"], it["unit"]))
    if db.execute("SELECT 1 FROM item WHERE id<>? AND lower(name)=lower(?) AND lower(brand)=lower(?) AND unit=? AND weight_kg=?", (iid, name, brand, unit, w)).fetchone():
        raise ErpError("Another item already has this name, brand, unit and weight")
    try:
        ro = to_milli(float(str(b.get("reorder_level", "") or 0).replace(",", ""))) if "reorder_level" in b else it["reorder_level"]
    except ValueError:
        raise ErpError("Reorder level must be a number")
    old = {"name": it["name"], "brand": it["brand"] or "", "unit": it["unit"], "weight_kg": it["weight_kg"] or 0, "category": it["category"]}
    new = {"name": name, "brand": brand, "unit": unit, "weight_kg": w, "category": cat}
    try:
        db.execute("UPDATE item SET name=?, brand=?, category=?, reorder_level=? WHERE id=?", (name, brand, cat, ro, iid))
        row = {"item_id": iid, "unit": unit, "weight_kg": w}
        if "company_id" in b:
            row["company_id"] = b.get("company_id") or 0
        if "packing" in b:
            row["packing"] = b.get("packing") or ""
        X.set_items(db, user, [row])                         # company, packing, unit, weight (and it saves)
    except Exception:
        db.rollback()
        raise
    ch = ["%s: %s -> %s" % (k, old[k], new[k]) for k in old if str(old[k]) != str(new[k])]
    audit(db, user, "item.edit", "%s %s" % (iid, "; ".join(ch) or "company / packing / reorder"))
    db.commit()
    r = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
    return {"ok": True, "id": iid, "name": r["name"], "brand": r["brand"] or "", "unit": r["unit"], "weight_kg": r["weight_kg"] or 0,
            "category": r["category"], "packing": _g(r, "packing") or "", "company_id": _g(r, "company_id") or None, "reorder_level": qn(r["reorder_level"] or 0),
            "label": _label(r) + " (%s)" % r["unit"], "changed": ch}


# ---------------------------------------------------------------- API
def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) and v else v) or ""


def _can(ctx, p):
    from . import auth
    return auth.can(ctx["user"], p)


def _args(ctx):
    return _q(ctx, "godown_id") or None, _q(ctx, "all") == "1", _q(ctx, "q"), _q(ctx, "barcode")


def api_report(ctx):
    r = analysis(_db(), *_args(ctx))
    r["can_edit"] = _can(ctx, "import")
    return r


def api_xlsx(ctx):
    ctx["ctype"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return report_xlsx(_db(), *_args(ctx))


def api_price(ctx):
    if not _can(ctx, "import"):
        raise ErpError("Only the owner or manager can change prices here")
    return set_price(_db(), ctx["user"]["username"], ctx.get("body") or {})


def api_import(ctx):
    if not _can(ctx, "import"):
        raise ErpError("Only the owner or manager can put prices in from Excel")
    if not ctx.get("raw"):
        raise ErpError("Choose the Excel file first")
    h = ctx.get("headers")
    fn = (h.get("X-Filename") if h is not None and hasattr(h, "get") else None) or "file.xlsx"
    return import_prices(_db(), ctx["user"]["username"], fn, ctx["raw"], _q(ctx, "dry") == "1")


def api_item_edit(ctx):
    return edit_item(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), ctx.get("body") or {})


def install(g):
    if g.get("_v14l_stocktp"):
        return
    _G["g"] = g
    ensure(g["DB"])
    try:
        from . import scope as SC
        m = SC.JOBS.get("store", {}).get("menu")
        if m is not None and not any(x[1] == "stocktp" for x in m):
            m.append(SC._m("stk", "stocktp"))
    except Exception:
        pass
    r = g["route"]
    r("GET", "/api/stocktp", "stock")(api_report)
    r("GET", "/api/stocktp/report\\.xlsx", "stock")(api_xlsx)
    r("POST", "/api/stocktp/price", "stock")(api_price)
    r("POST", "/api/stocktp/import", "stock")(api_import)
    r("POST", "/api/items/(\\d+)/edit", "master")(api_item_edit)
    from .counters import ui_file
    r("GET", "/ui/(stocktp\\.js)")(ui_file)
    try:
        from . import jsguard as JG
        if not getattr(JG.page, "_v14l", False):
            orig = JG.page

            def page(headers):
                out = orig(headers)
                if isinstance(out, bytes) and b"/ui/sync.js" in out and b"/ui/stocktp.js" not in out:
                    out = out.replace(b"</body>", b'<script src="/ui/stocktp.js?v=1.1"></script></body>', 1)
                return out
            page._v14l = True
            JG.page = page
    except Exception:
        pass
    g["_v14l_stocktp"] = True


def _company_name():
    """The company name from Settings, in capitals, for report headings (Karvaan when none is set)."""
    try:
        from .db import setting as _s
        import sys as _sys
        _srv = _sys.modules.get("server") or _sys.modules.get("__main__")
        _db = getattr(_srv, "DB", None)
        return ((_s(_db, "company", "") if _db is not None else "") or "Karvaan").upper()
    except Exception:
        return "KARVAAN"
