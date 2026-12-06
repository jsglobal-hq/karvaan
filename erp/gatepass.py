"""v12l: vendor gatepass number on purchase invoices and mill trips, and the vehicle number on returns.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

- Purchase invoice and mill direct trip: the gatepass number the vendor / mill gives with the goods. It is kept on the
  bill (the trip's purchase bill gets the trip's number when the trip is posted), printed, and listed on
  Purchase > Gatepass register, where the numbers can be tallied: search a number, see bills with no gatepass,
  and the same gatepass used twice for one vendor. The number can be filled in or corrected later too (it does not
  change any amount).
- Sale return, sale return sent to the vendor and purchase return: the vehicle number that brought / took the goods.
Nothing here changes an amount, the stock or the books."""
import re
import sys

from .db import ErpError, rs, audit

_G = {}                    # the server's globals: DB is read at call time (an entry waiting for approval is tried on a no-save copy)


def _db():
    return _G["DB"]


def _has(db, table, col=None):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
        return False
    return col is None or col in {r[1] for r in db.execute('PRAGMA table_info("%s")' % table)}


def ensure(db):
    for t, c in (("invoice", "gatepass"), ("invoice", "vehicle_no"), ("trip", "gatepass")):
        if _has(db, t) and not _has(db, t, c):
            db.execute('ALTER TABLE "%s" ADD COLUMN %s TEXT' % (t, c))
    db.commit()


def clean(v, what="Gatepass number"):
    v = re.sub(r"\s+", " ", str(v or "")).strip()
    if len(v) > 40:
        raise ErpError(what + " is too long (40 letters at most)")
    return v


def _key(v):
    return re.sub(r"[^0-9A-Z]", "", (v or "").upper())


def same_gatepass(db, party_id, gatepass, skip_invoice=None, skip_trip=None):
    """Other purchase bills / draft mill trips of this vendor that already carry this gatepass number."""
    k = _key(gatepass)
    if not k or not party_id:
        return []
    out = []
    for r in db.execute("SELECT id, number, doc_date, gatepass, trip_id FROM invoice WHERE doc_type='PI' AND status='posted' AND party_id=? "
                        "AND gatepass IS NOT NULL AND gatepass<>''", (int(party_id),)):
        if _key(r["gatepass"]) == k and r["id"] != skip_invoice and not (skip_trip and r["trip_id"] == skip_trip):
            out.append("%s (%s)" % (r["number"], r["doc_date"]))
    if _has(db, "trip", "gatepass"):              # a posted trip is counted by its purchase bill above
        for r in db.execute("SELECT id, number, tdate, gatepass FROM trip WHERE mill_id=? AND status='draft' AND gatepass IS NOT NULL AND gatepass<>''",
                            (int(party_id),)):
            if _key(r["gatepass"]) == k and r["id"] != skip_trip:
                out.append("trip %s (%s)" % (r["number"], r["tdate"]))
    return sorted(set(out))


def _warn(db, party_id, gp, **skip):
    s = same_gatepass(db, party_id, gp, **skip)
    return ("Gatepass %s of this vendor is already on %s. Check it is not entered twice." % (gp, ", ".join(s[:4]))) if s else ""


# ---------------------------------------------------------------- wrappers of the existing entries
def _inv_wrap(fn):
    def w(ctx):
        b = ctx.get("body") or {}
        t = b.get("type")
        gp = clean(b.get("gatepass")) if t == "PI" else ""
        vn = clean(b.get("vehicle_no"), "Vehicle number") if t in ("SR", "PR") else ""
        res = fn(ctx)
        if (gp or vn) and isinstance(res, dict) and res.get("id") and not res.get("pending"):
            db = _db()
            if gp:
                msg = _warn(db, b.get("party_id"), gp, skip_invoice=res["id"])
                db.execute("UPDATE invoice SET gatepass=? WHERE id=?", (gp, res["id"]))
                if msg:
                    res["warnings"] = list(res.get("warnings") or []) + [msg]
            if vn:
                db.execute("UPDATE invoice SET vehicle_no=? WHERE id=?", (vn, res["id"]))
            db.commit()
        return res
    w._v12l = True
    return w


def _vr_wrap(fn):
    def w(ctx):
        b = ctx.get("body") or {}
        vn = clean(b.get("vehicle_no"), "Vehicle number")
        res = fn(ctx)
        if vn and isinstance(res, dict) and not res.get("pending"):
            db = _db()
            for k in ("sale_return", "purchase_return"):
                x = res.get(k)
                if isinstance(x, dict) and x.get("id"):
                    db.execute("UPDATE invoice SET vehicle_no=? WHERE id=?", (vn, x["id"]))
            db.commit()
        return res
    w._v12l = True
    return w


def _trip_out(fn):
    """Every answer that gives back a trip also gives its gatepass number."""
    def w(ctx):
        res = fn(ctx)
        try:
            if isinstance(res, dict) and res.get("id") and "blocks" in res:
                r = _db().execute("SELECT gatepass FROM trip WHERE id=?", (int(res["id"]),)).fetchone()
                res["gatepass"] = (r[0] if r else "") or ""
            elif isinstance(res, list):
                gp = {r[0]: r[1] or "" for r in _db().execute("SELECT id, gatepass FROM trip")}
                for x in res:
                    if isinstance(x, dict) and "id" in x:
                        x["gatepass"] = gp.get(x["id"], "")
        except Exception:
            pass
        return res
    w._v12l = True
    return w


def _trip_post(fn):
    def w(ctx):
        res = fn(ctx)
        if isinstance(res, dict) and not res.get("pending"):
            db = _db(); tid = int(ctx["m"].group(1))
            r = db.execute("SELECT gatepass FROM trip WHERE id=?", (tid,)).fetchone()
            if r and r[0]:
                db.execute("UPDATE invoice SET gatepass=? WHERE trip_id=? AND doc_type='PI'", (r[0], tid)); db.commit()
        return res
    w._v12l = True
    return w


def _get_wrap(orig):
    def get_invoice(db, iid):
        v = orig(db, iid)
        try:
            r = db.execute("SELECT gatepass, vehicle_no FROM invoice WHERE id=?", (iid,)).fetchone()
            v["gatepass"], v["vehicle_no"] = (r[0] or "", r[1] or "") if r else ("", "")
        except Exception:
            pass
        return v
    get_invoice._v12l = True
    return get_invoice


# ---------------------------------------------------------------- set later, check, register
def set_gatepass(db, user, b):
    gp = clean(b.get("gatepass"))
    if b.get("trip_id"):
        t = db.execute("SELECT * FROM trip WHERE id=?", (int(b["trip_id"]),)).fetchone()
        if not t:
            raise ErpError("Trip not found")
        if t["status"] == "void":
            raise ErpError("This trip is void")
        msg = _warn(db, t["mill_id"], gp, skip_trip=t["id"])
        db.execute("UPDATE trip SET gatepass=? WHERE id=?", (gp, t["id"]))
        db.execute("UPDATE invoice SET gatepass=? WHERE trip_id=? AND doc_type='PI'", (gp, t["id"]))
        what = "trip " + t["number"]
    elif b.get("invoice_id"):
        i = db.execute("SELECT * FROM invoice WHERE id=?", (int(b["invoice_id"]),)).fetchone()
        if not i or i["doc_type"] != "PI":
            raise ErpError("Purchase invoice not found")
        msg = _warn(db, i["party_id"], gp, skip_invoice=i["id"], skip_trip=i["trip_id"] if "trip_id" in i.keys() else None)
        db.execute("UPDATE invoice SET gatepass=? WHERE id=?", (gp, i["id"]))
        if "trip_id" in i.keys() and i["trip_id"]:
            db.execute("UPDATE trip SET gatepass=? WHERE id=?", (gp, i["trip_id"]))
        what = i["number"]
    else:
        raise ErpError("Choose the bill or the trip")
    audit(db, user, "gatepass", "%s: %s" % (what, gp or "(removed)"))
    db.commit()
    return {"ok": True, "gatepass": gp, "warning": msg}


def check(db, party_id, gatepass, invoice_id=None, trip_id=None):
    gp = clean(gatepass)
    return {"gatepass": gp, "warning": _warn(db, party_id, gp, skip_invoice=int(invoice_id) if invoice_id else None, skip_trip=int(trip_id) if trip_id else None) if gp else ""}


def register(db, frm=None, to=None, party_id=None, q="", show="all"):
    rows = []
    a = []
    sql = ("SELECT i.id, i.number, i.doc_date d, i.party_id, p.name party, i.total, i.gatepass, i.vendor_inv, i.trip_id, i.status FROM invoice i "
           "LEFT JOIN party p ON p.id=i.party_id WHERE i.doc_type='PI' AND i.status='posted'")
    if frm: sql += " AND i.doc_date>=?"; a.append(frm)
    if to: sql += " AND i.doc_date<=?"; a.append(to)
    if party_id: sql += " AND i.party_id=?"; a.append(int(party_id))
    tn = {}
    if _has(db, "trip"):
        tn = {r[0]: r[1] for r in db.execute("SELECT id, number FROM trip")}
    for r in db.execute(sql + " ORDER BY i.doc_date, i.id", a):
        rows.append({"kind": "Mill trip purchase" if r["trip_id"] else "Purchase invoice", "invoice_id": r["id"], "trip_id": r["trip_id"],
                     "number": r["number"], "trip": tn.get(r["trip_id"], "") if r["trip_id"] else "", "date": r["d"], "party_id": r["party_id"], "party": r["party"] or "",
                     "vendor_inv": r["vendor_inv"] or "", "gatepass": r["gatepass"] or "", "amount": rs(r["total"] or 0)})
    if _has(db, "trip", "gatepass"):                  # trips still in draft (no purchase bill yet)
        ta = []
        tsql = "SELECT t.id, t.number, t.tdate d, t.mill_id, p.name party, t.gatepass FROM trip t LEFT JOIN party p ON p.id=t.mill_id WHERE t.status='draft'"
        if frm: tsql += " AND t.tdate>=?"; ta.append(frm)
        if to: tsql += " AND t.tdate<=?"; ta.append(to)
        if party_id: tsql += " AND t.mill_id=?"; ta.append(int(party_id))
        for r in db.execute(tsql, ta):
            rows.append({"kind": "Mill trip (draft)", "invoice_id": None, "trip_id": r["id"], "number": r["number"], "trip": r["number"], "date": r["d"],
                         "party_id": r["mill_id"], "party": r["party"] or "", "vendor_inv": "", "gatepass": r["gatepass"] or "", "amount": 0})
    seen = {}
    for x in rows:
        k = (x["party_id"], _key(x["gatepass"]))
        if k[1]:
            seen.setdefault(k, []).append(x)
    for x in rows:
        k = (x["party_id"], _key(x["gatepass"]))
        x["twice"] = bool(k[1]) and len(seen.get(k, [])) > 1
        x["missing"] = not x["gatepass"]
    qk = _key(q)
    if qk:
        rows = [x for x in rows if qk in _key(x["gatepass"]) or qk in _key(x["number"]) or qk in _key(x["vendor_inv"]) or qk in _key(x["trip"])]
    if show == "missing":
        rows = [x for x in rows if x["missing"]]
    elif show == "twice":
        rows = [x for x in rows if x["twice"]]
    rows.sort(key=lambda x: (x["date"], x["number"]))
    return {"rows": rows, "count": {"all": len(rows), "missing": sum(1 for x in rows if x["missing"]), "twice": sum(1 for x in rows if x["twice"])}}


# ---------------------------------------------------------------- routes
def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def api_set(ctx):
    return set_gatepass(_db(), (ctx.get("user") or {}).get("username", ""), ctx.get("body") or {})


def api_check(ctx):
    return check(_db(), _q(ctx, "party_id"), _q(ctx, "gatepass"), _q(ctx, "invoice_id"), _q(ctx, "trip_id"))


def api_register(ctx):
    return register(_db(), _q(ctx, "from"), _q(ctx, "to"), _q(ctx, "party_id"), _q(ctx, "q"), _q(ctx, "show") or "all")


def _wrap(g, method, pattern, make):
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if mt == method and rx.pattern == "^" + pattern + "$":
            R[i] = (mt, rx, perm, make(fn), appr, lab)
            return True
    sys.stderr.write("v12l: route not found %s %s\n" % (method, pattern))
    return False


def install(g):
    if g.get("_v12l_installed"):
        return
    global _G
    _G = g
    ensure(g["DB"])
    _wrap(g, "POST", "/api/invoices", _inv_wrap)
    _wrap(g, "POST", "/api/returns/vendor", _vr_wrap)
    for mt, pat in (("GET", "/api/trips/(\\d+)"), ("POST", "/api/trips/(\\d+)/purchase"), ("POST", "/api/trips/(\\d+)/block"),
                    ("POST", "/api/trips/(\\d+)/block/(\\d+)/remove"), ("GET", "/api/trips")):
        _wrap(g, mt, pat, _trip_out)
    _wrap(g, "POST", "/api/trips/(\\d+)/post", lambda fn: _trip_out(_trip_post(fn)))
    from . import inventory as I
    I.get_invoice = _get_wrap(I.get_invoice)
    route = g["route"]
    route("POST", "/api/gatepass", "post")(api_set)
    route("GET", "/api/gatepass/check", "view")(api_check)
    route("GET", "/api/gatepass", "view")(api_register)
    g["_v12l_installed"] = True
