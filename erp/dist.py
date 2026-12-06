"""Distribution: delivery routes with ordered customer stops, a daily route sheet (orders, open delivery notes, balances,
collections), and van sales (load a van, sell from it, unload what is left).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

How it fits the books
- A van is a normal warehouse ("Van - <route>"). Loading and unloading are stock transfers, so the van's stock is always known.
- A van sale is a normal sales invoice from the van warehouse (cash or on account).
- A collection on the route is a normal receipt from the customer into cash, with the route in its memo."""
import datetime as dt
import os

from .db import ErpError, audit, rs, qn, to_paisa
from . import inventory as I
from . import acct

_G = {}
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

SCHEMA = """
CREATE TABLE IF NOT EXISTS dist_route(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, days TEXT DEFAULT '', salesman TEXT DEFAULT '',
  vehicle TEXT DEFAULT '', van_godown_id INT, active INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS dist_stop(id INTEGER PRIMARY KEY, route_id INT NOT NULL, party_id INT NOT NULL, seq INT DEFAULT 0, UNIQUE(route_id, party_id));
CREATE TABLE IF NOT EXISTS dist_visit(id INTEGER PRIMARY KEY, route_id INT NOT NULL, vdate TEXT NOT NULL, party_id INT NOT NULL, status TEXT DEFAULT 'visited',
  collected REAL DEFAULT 0, journal_id INT, invoice_id INT, note TEXT DEFAULT '', created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS dist_load(id INTEGER PRIMARY KEY, route_id INT NOT NULL, ldate TEXT NOT NULL, kind TEXT NOT NULL, stock_doc_id INT,
  note TEXT DEFAULT '', created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""
STATUS = {"visited": "Visited", "order": "Took an order", "sale": "Van sale", "no_order": "No order", "closed": "Shop closed", "skipped": "Skipped"}


def ensure(db):
    db.executescript(SCHEMA)


def _d(s):
    try:
        return dt.date.fromisoformat(str(s or dt.date.today().isoformat())[:10]).isoformat()
    except ValueError:
        raise ErpError("Date is not right: %s" % s)


def _route(db, rid):
    r = db.execute("SELECT * FROM dist_route WHERE id=?", (int(rid),)).fetchone()
    if not r:
        raise ErpError("Route not found")
    return r


def _days(days):
    if isinstance(days, str):
        days = [x.strip() for x in days.replace(";", ",").split(",")]
    out = [d[:3].capitalize() for d in (days or []) if d and d[:3].capitalize() in DAYS]
    return ",".join(sorted(set(out), key=DAYS.index))


# ---------------------------------------------------------------- routes
def save_route(db, user, b):
    name = (b.get("name") or "").strip()
    if not name:
        raise ErpError("Write the route name")
    rid = b.get("id")
    days, salesman, vehicle = _days(b.get("days")), (b.get("salesman") or "").strip(), (b.get("vehicle") or "").strip()
    try:
        if rid:
            _route(db, rid)
            db.execute("UPDATE dist_route SET name=?, days=?, salesman=?, vehicle=?, active=? WHERE id=?",
                       (name, days, salesman, vehicle, 0 if b.get("active") in (0, False, "0") else 1, int(rid)))
        else:
            if db.execute("SELECT 1 FROM dist_route WHERE lower(name)=lower(?)", (name,)).fetchone():
                raise ErpError("A route with this name already exists")
            rid = db.execute("INSERT INTO dist_route(name,days,salesman,vehicle) VALUES(?,?,?,?)", (name, days, salesman, vehicle)).lastrowid
        if "stops" in b:
            ids = []
            for x in (b.get("stops") or []):
                pid = int(x)
                if not db.execute("SELECT 1 FROM party WHERE id=?", (pid,)).fetchone():
                    raise ErpError("Customer not found")
                if pid not in ids:
                    ids.append(pid)
            db.execute("DELETE FROM dist_stop WHERE route_id=?", (int(rid),))
            for i, pid in enumerate(ids):
                db.execute("INSERT INTO dist_stop(route_id,party_id,seq) VALUES(?,?,?)", (int(rid), pid, i + 1))
        audit(db, user, "route.save", name)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return int(rid)


def van(db, user, rid):
    """The van warehouse of a route (made the first time it is needed)."""
    r = _route(db, rid)
    if r["van_godown_id"] and db.execute("SELECT 1 FROM godown WHERE id=? AND active=1", (r["van_godown_id"],)).fetchone():
        return r["van_godown_id"]
    name = "Van - " + r["name"]
    g = db.execute("SELECT id FROM godown WHERE lower(name)=lower(?)", (name,)).fetchone()
    gid = g[0] if g else I.create_godown(db, user, name)
    db.execute("UPDATE dist_route SET van_godown_id=? WHERE id=?", (gid, r["id"]))
    db.commit()
    return gid


def routes(db):
    out = []
    for r in db.execute("SELECT * FROM dist_route ORDER BY active DESC, name"):
        stops = [dict(x) for x in db.execute("SELECT s.party_id id, p.name, p.city, p.phone FROM dist_stop s JOIN party p ON p.id=s.party_id "
                                             "WHERE s.route_id=? ORDER BY s.seq", (r["id"],))]
        out.append({"id": r["id"], "name": r["name"], "days": r["days"], "salesman": r["salesman"], "vehicle": r["vehicle"], "active": r["active"],
                    "van_godown_id": r["van_godown_id"], "stops": stops})
    return out


# ---------------------------------------------------------------- route sheet
def sheet(db, rid, date=None):
    r = _route(db, rid)
    date = _d(date)
    stops = []
    tot = {"balance": 0.0, "orders": 0.0, "collected": 0.0, "sales": 0.0}
    for s in db.execute("SELECT s.seq, p.* FROM dist_stop s JOIN party p ON p.id=s.party_id WHERE s.route_id=? ORDER BY s.seq", (r["id"],)):
        bal = rs(I._balance(db, s))
        orders = db.execute("SELECT number FROM sorder WHERE party_id=? AND status='open' ORDER BY id", (s["id"],)).fetchall() if _has(db, "sorder") else []
        notes = [x["number"] for x in db.execute("SELECT number FROM chalan WHERE party_id=? AND status='open' ORDER BY id", (s["id"],))]
        v = db.execute("SELECT * FROM dist_visit WHERE route_id=? AND vdate=? AND party_id=? ORDER BY id DESC", (r["id"], date, s["id"])).fetchall()
        collected = round(sum(x["collected"] or 0 for x in v), 2)
        sales = round(sum(rs(x[0]) for x in db.execute("SELECT i.total FROM dist_visit dv JOIN invoice i ON i.id=dv.invoice_id WHERE dv.route_id=? AND dv.vdate=? AND dv.party_id=? "
                                                     "AND i.status='posted'", (r["id"], date, s["id"]))), 2)
        stops.append({"seq": s["seq"], "party_id": s["id"], "name": s["name"], "city": s["city"], "phone": s["phone"], "balance": bal,
                      "orders": [o[0] for o in orders], "notes": notes, "status": STATUS.get(v[0]["status"], v[0]["status"]) if v else "",
                      "collected": collected, "sales": sales, "note": v[0]["note"] if v else ""})
        tot["balance"] += bal
        tot["collected"] += collected
        tot["sales"] += sales
    done = sum(1 for s in stops if s["status"])
    return {"route": {"id": r["id"], "name": r["name"], "days": r["days"], "salesman": r["salesman"], "vehicle": r["vehicle"], "van_godown_id": r["van_godown_id"]},
            "date": date, "stops": stops, "visited": done, "total": {k: round(v, 2) for k, v in tot.items()}}


def _has(db, table):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def visit(db, user, rid, b):
    r = _route(db, rid)
    date, pid = _d(b.get("date")), int(b.get("party_id") or 0)
    if not db.execute("SELECT 1 FROM dist_stop WHERE route_id=? AND party_id=?", (r["id"], pid)).fetchone():
        raise ErpError("This customer is not on the route")
    status = b.get("status") or "visited"
    if status not in STATUS:
        raise ErpError("Unknown visit result")
    amt = float(str(b.get("collected") or 0).replace(",", "") or 0)
    if amt < 0:
        raise ErpError("Collection cannot be negative")
    jid = None
    if amt > 0:
        jid = acct.receipt(db, user, date, pid, amt, b.get("cash_account") or "1100", "Collection on route %s" % r["name"], b.get("mode") or "")
    vid = db.execute("INSERT INTO dist_visit(route_id,vdate,party_id,status,collected,journal_id,note,created_by) VALUES(?,?,?,?,?,?,?,?)",
                     (r["id"], date, pid, status, amt, jid, (b.get("note") or "").strip(), user)).lastrowid
    db.commit()
    vno = db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()[0] if jid else None
    return {"id": vid, "receipt": vno}


# ---------------------------------------------------------------- van stock and sales
def van_stock(db, rid):
    r = _route(db, rid)
    gid = r["van_godown_id"]
    rows = []
    if gid:
        for it in db.execute("SELECT * FROM item WHERE active=1 ORDER BY name, brand, weight_kg"):
            q = I.on_hand(db, it["id"], gid)
            if q:
                rows.append({"item_id": it["id"], "item": I._label(it), "unit": it["unit"], "qty": qn(q), "price": rs(it["sale_price"])})
    loads = [dict(x) for x in db.execute("SELECT ldate, kind, note, created_by FROM dist_load WHERE route_id=? ORDER BY id DESC LIMIT 20", (r["id"],))]
    return {"route": r["name"], "godown_id": gid, "rows": rows, "loads": loads,
            "value": round(sum(x["qty"] * x["price"] for x in rows), 2)}


def load(db, user, rid, b, kind="load"):
    r = _route(db, rid)
    gid = van(db, user, r["id"])
    base = int(b.get("godown_id") or 1)
    lines = [{"item_id": int(l["item_id"]), "qty": l["qty"]} for l in (b.get("lines") or []) if l.get("item_id") and str(l.get("qty") or "").strip() not in ("", "0")]
    if kind == "unload" and b.get("all"):
        lines = [{"item_id": x["item_id"], "qty": x["qty"]} for x in van_stock(db, r["id"])["rows"] if x["qty"] > 0]
    if not lines:
        raise ErpError("Nothing to %s" % kind)
    date = _d(b.get("date"))
    note = "%s van %s" % ("Load" if kind == "load" else "Unload", r["name"])
    did = I.transfer(db, user, date, base, gid, lines, note) if kind == "load" else I.transfer(db, user, date, gid, base, lines, note)
    db.execute("INSERT INTO dist_load(route_id,ldate,kind,stock_doc_id,note,created_by) VALUES(?,?,?,?,?,?)", (r["id"], date, kind, did, note, user))
    db.commit()
    return van_stock(db, r["id"])


def van_sale(db, user, rid, b):
    r = _route(db, rid)
    if not r["van_godown_id"]:
        raise ErpError("Load the van first")
    pid = int(b.get("party_id") or 0) or None
    lines = []
    for l in (b.get("lines") or []):
        if not l.get("item_id") or str(l.get("qty") or "").strip() in ("", "0"):
            continue
        it = I._item(db, int(l["item_id"]))
        lines.append({"item_id": it["id"], "qty": l["qty"], "rate": l.get("rate") or rs(it["sale_price"])})
    if not lines:
        raise ErpError("Add at least one item")
    g = I._godown(db, r["van_godown_id"])
    for l in lines:                                    # a van can only sell what is on it
        I._need_stock(db, I._item(db, l["item_id"]), g, I.qty_of(I._item(db, l["item_id"]), l))
    date = _d(b.get("date"))
    try:
        if pid:
            paid = float(str(b.get("paid") or 0).replace(",", "") or 0)
        else:
            from decimal import Decimal
            paid = rs(sum(int((Decimal(I.qty_of(I._item(db, l["item_id"]), l)) * to_paisa(l["rate"]) / 1000).quantize(Decimal("1"))) for l in lines))
        inv = I.create_invoice(db, user, "SI", date, r["van_godown_id"], lines, party_id=pid, paid=paid,
                               narration="Van sale, route %s" % r["name"], commit=False)
        if pid:
            db.execute("INSERT INTO dist_visit(route_id,vdate,party_id,status,collected,invoice_id,created_by) VALUES(?,?,?,?,?,?,?)",
                       (r["id"], date, pid, "sale", paid, inv["id"], user))
        db.commit()
    except Exception:
        db.rollback()
        raise
    total = db.execute("SELECT total FROM invoice WHERE id=?", (inv["id"],)).fetchone()[0]
    return {"invoice": inv["number"], "id": inv["id"], "total": rs(total), "paid": paid}


def summary(db, frm, to):
    frm, to = _d(frm), _d(to)
    out = []
    for r in db.execute("SELECT * FROM dist_route WHERE active=1 ORDER BY name"):
        v = db.execute("SELECT COUNT(DISTINCT vdate||'-'||party_id), COALESCE(SUM(collected),0) FROM dist_visit WHERE route_id=? AND vdate BETWEEN ? AND ? "
                       "", (r["id"], frm, to)).fetchone()
        sales = 0
        if r["van_godown_id"]:
            sales = db.execute("SELECT COALESCE(SUM(total),0) FROM invoice WHERE doc_type='SI' AND status='posted' AND godown_id=? AND doc_date BETWEEN ? AND ?",
                               (r["van_godown_id"], frm, to)).fetchone()[0]
        stops = db.execute("SELECT COUNT(*) FROM dist_stop WHERE route_id=?", (r["id"],)).fetchone()[0]
        out.append({"route": r["name"], "salesman": r["salesman"], "stops": stops, "visits": v[0], "collected": round(v[1], 2), "van_sales": rs(sales)})
    return {"from": frm, "to": to, "rows": out}


# ---------------------------------------------------------------- routes (HTTP)
def ui_file(ctx):
    ctx["ctype"] = "application/javascript; charset=utf-8"
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "dist.js"), "rb") as f:
        return f.read()


def install(g):
    if g.get("_dist_routes"):
        return
    g["_dist_routes"] = True
    db = _G["DB"] = g["DB"]
    ensure(db)
    route, q1 = g["route"], g["q1"]
    U = lambda ctx: ctx["user"]["username"]
    B = lambda ctx: ctx["body"] or {}
    D = lambda: _G["DB"]
    route("GET", "/ui/dist\\.js")(ui_file)
    route("GET", "/api/dist/routes", "view")(lambda ctx: routes(D()))
    route("POST", "/api/dist/routes", "master")(lambda ctx: {"id": save_route(D(), U(ctx), B(ctx))})
    route("GET", "/api/dist/routes/(\\d+)/sheet", "view")(lambda ctx: sheet(D(), int(ctx["m"].group(1)), q1(ctx["q"], "date")))
    route("POST", "/api/dist/routes/(\\d+)/visit", "post")(lambda ctx: visit(D(), U(ctx), int(ctx["m"].group(1)), B(ctx)))
    route("GET", "/api/dist/routes/(\\d+)/van", "view")(lambda ctx: van_stock(D(), int(ctx["m"].group(1))))
    route("POST", "/api/dist/routes/(\\d+)/load", "stock")(lambda ctx: load(D(), U(ctx), int(ctx["m"].group(1)), B(ctx), "load"))
    route("POST", "/api/dist/routes/(\\d+)/unload", "stock")(lambda ctx: load(D(), U(ctx), int(ctx["m"].group(1)), B(ctx), "unload"))
    route("POST", "/api/dist/routes/(\\d+)/sale", "post")(lambda ctx: van_sale(D(), U(ctx), int(ctx["m"].group(1)), B(ctx)))
    route("GET", "/api/dist/summary", "reports")(lambda ctx: summary(D(), q1(ctx["q"], "from", dt.date.today().replace(day=1).isoformat()),
                                                                     q1(ctx["q"], "to", dt.date.today().isoformat())))
