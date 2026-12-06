"""Gas station: fuel tanks, pumps, shifts with meter readings, fuel deliveries, tank dips and wet-stock reconciliation.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

How it fits the books
- Each fuel grade (Regular, Premium, Diesel ...) is a normal item (category Fuel, unit gal or L). Its stock lives in a
  warehouse (the forecourt), so fuel shows in the inventory report, the trial balance and the profit like any item.
- A tank holds one grade. A pump draws from one tank.
- Shift: opening meter readings come from the last closing readings. Closing the shift turns (closing - opening - pump test)
  into one cash sales invoice per warehouse at the price of that shift: stock goes down, sales and cost of goods are posted.
- Delivery: a purchase invoice from the supplier into the tank's warehouse (stock up, supplier owed).
- Dip: the fuel measured in a tank. Reconciliation per tank and day: opening + deliveries - meter sales = book;
  dip - book = variance (gain or loss), also as a % of sales, so leaks, theft and meter faults show at once."""
import datetime as dt
from decimal import Decimal

from .db import ErpError, audit, rs, to_milli, to_paisa, setting
from . import inventory as I

_G = {}

SCHEMA = """
CREATE TABLE IF NOT EXISTS fuel_tank(id INTEGER PRIMARY KEY, name TEXT NOT NULL, item_id INT NOT NULL, godown_id INT NOT NULL,
  capacity REAL DEFAULT 0, opening_qty REAL DEFAULT 0, opening_date TEXT, active INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS fuel_pump(id INTEGER PRIMARY KEY, name TEXT NOT NULL, tank_id INT NOT NULL, last_reading REAL DEFAULT 0, active INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS fuel_shift(id INTEGER PRIMARY KEY, sdate TEXT NOT NULL, name TEXT, status TEXT DEFAULT 'open',
  opened_by TEXT, opened_at TEXT DEFAULT CURRENT_TIMESTAMP, closed_by TEXT, closed_at TEXT, cash_counted REAL, note TEXT);
CREATE TABLE IF NOT EXISTS fuel_meter(id INTEGER PRIMARY KEY, shift_id INT NOT NULL, pump_id INT NOT NULL, open_reading REAL NOT NULL,
  close_reading REAL, test_qty REAL DEFAULT 0, price REAL NOT NULL);
CREATE TABLE IF NOT EXISTS fuel_shift_invoice(shift_id INT NOT NULL, invoice_id INT NOT NULL);
CREATE TABLE IF NOT EXISTS fuel_dip(id INTEGER PRIMARY KEY, ddate TEXT NOT NULL, tank_id INT NOT NULL, qty REAL NOT NULL, water REAL DEFAULT 0,
  note TEXT, created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS fuel_grade(item_id INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS fuel_delivery(id INTEGER PRIMARY KEY, ddate TEXT NOT NULL, tank_id INT NOT NULL, supplier_id INT NOT NULL,
  qty REAL NOT NULL, cost REAL NOT NULL, invoice_id INT, created_by TEXT);
"""


def ensure(db):
    db.executescript(SCHEMA)


def _d(s):
    try:
        return dt.date.fromisoformat(str(s)[:10]).isoformat()
    except ValueError:
        raise ErpError("Date is not right: %s" % s)


def _num(x, what, minimum=0.0):
    try:
        v = float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        raise ErpError("%s must be a number" % what)
    if v < minimum:
        raise ErpError("%s cannot be below %s" % (what, minimum))
    return v


def _tank(db, tid):
    t = db.execute("SELECT * FROM fuel_tank WHERE id=?", (int(tid),)).fetchone()
    if not t:
        raise ErpError("Tank not found")
    return t


# ---------------------------------------------------------------- setup
def create_tank(db, user, name, item_id, capacity=0, opening_qty=0, unit_cost=0, date=None, godown_id=None):
    name = (name or "").strip()
    if not name:
        raise ErpError("Write the tank name")
    it = I._item(db, int(item_id))
    gid = int(godown_id or setting(db, "pos_godown", "1") or 1)
    I._godown(db, gid)
    date = _d(date or dt.date.today().isoformat())
    cap, oq = _num(capacity or 0, "Capacity"), _num(opening_qty or 0, "Opening fuel")
    db.execute("INSERT OR IGNORE INTO fuel_grade(item_id) VALUES(?)", (it["id"],))
    tid = db.execute("INSERT INTO fuel_tank(name,item_id,godown_id,capacity,opening_qty,opening_date) VALUES(?,?,?,?,?,?)",
                     (name, it["id"], gid, cap, oq, date)).lastrowid
    if oq > 0:
        if _num(unit_cost or 0, "Cost per unit") <= 0:
            raise ErpError("Write the cost per unit of the fuel already in the tank")
        I.opening_stock(db, user, date, gid, it["id"], oq, unit_cost, commit=False)
    audit(db, user, "fuel.tank", "%s (%s)" % (name, it["name"]))
    db.commit()
    return tid


def create_pump(db, user, name, tank_id, reading=0):
    name = (name or "").strip()
    if not name:
        raise ErpError("Write the pump name or number")
    _tank(db, tank_id)
    pid = db.execute("INSERT INTO fuel_pump(name,tank_id,last_reading) VALUES(?,?,?)", (name, int(tank_id), _num(reading or 0, "Meter reading"))).lastrowid
    audit(db, user, "fuel.pump", name)
    db.commit()
    return pid


def create_grade(db, user, name, unit="gal", price=0):
    """A fuel grade is a normal item (so it shows in inventory, sales and profit)."""
    unit = (unit or "gal").strip() or "gal"
    if _num(price or 0, "Price") <= 0:
        raise ErpError("Write the selling price per %s" % unit)
    iid = I.create_item(db, user, (name or "").strip(), "", unit, 0, price, 0, "", False, "Goods")
    db.execute("INSERT OR IGNORE INTO fuel_grade(item_id) VALUES(?)", (iid,))
    db.commit()
    return iid


def set_price(db, user, item_id, price):
    it = I._item(db, int(item_id))
    p = _num(price, "Price")
    if p <= 0:
        raise ErpError("The price must be above zero")
    I.update_item(db, user, it["id"], sale_price=p)             # keeps the price history
    db.execute("UPDATE fuel_meter SET price=? WHERE shift_id IN (SELECT id FROM fuel_shift WHERE status='open') "
               "AND pump_id IN (SELECT p.id FROM fuel_pump p JOIN fuel_tank t ON t.id=p.tank_id WHERE t.item_id=?)", (p, it["id"]))
    audit(db, user, "fuel.price", "%s %s" % (it["name"], p))
    db.commit()
    return p


# ---------------------------------------------------------------- shifts
def open_shift(db, user, date=None, name=""):
    if db.execute("SELECT 1 FROM fuel_shift WHERE status='open'").fetchone():
        raise ErpError("A shift is already open. Close it first.")
    pumps = db.execute("SELECT p.*, t.item_id FROM fuel_pump p JOIN fuel_tank t ON t.id=p.tank_id WHERE p.active=1 AND t.active=1").fetchall()
    if not pumps:
        raise ErpError("Add the tanks and pumps first (Fuel > Tanks, pumps and prices)")
    date = _d(date or dt.date.today().isoformat())
    sid = db.execute("INSERT INTO fuel_shift(sdate,name,opened_by) VALUES(?,?,?)", (date, (name or "").strip() or "Shift", user)).lastrowid
    for p in pumps:
        price = rs(I._item(db, p["item_id"])["sale_price"])
        db.execute("INSERT INTO fuel_meter(shift_id,pump_id,open_reading,price) VALUES(?,?,?,?)", (sid, p["id"], p["last_reading"], price))
    audit(db, user, "fuel.shift.open", "#%d %s" % (sid, date))
    db.commit()
    return sid


def close_shift(db, user, shift_id, readings, cash_counted=None, note=""):
    """readings: [{'pump_id', 'close_reading', 'test_qty'}] - every pump of the shift."""
    sh = db.execute("SELECT * FROM fuel_shift WHERE id=?", (int(shift_id),)).fetchone()
    if not sh or sh["status"] != "open":
        raise ErpError("This shift is not open")
    given = {int(r["pump_id"]): r for r in (readings or [])}
    meters = db.execute("SELECT m.*, p.name pump, p.tank_id, t.item_id, t.godown_id FROM fuel_meter m JOIN fuel_pump p ON p.id=m.pump_id "
                        "JOIN fuel_tank t ON t.id=p.tank_id WHERE m.shift_id=?", (sh["id"],)).fetchall()
    per_godown = {}
    try:
        for m in meters:
            r = given.get(m["pump_id"])
            if r is None or str(r.get("close_reading", "")).strip() == "":
                raise ErpError("Write the closing meter reading of %s" % m["pump"])
            close = _num(r["close_reading"], "Closing reading of %s" % m["pump"])
            test = _num(r.get("test_qty") or 0, "Pump test of %s" % m["pump"])
            if close < m["open_reading"]:
                raise ErpError("%s: the closing reading %s is below the opening reading %s" % (m["pump"], close, m["open_reading"]))
            sold = round(close - m["open_reading"] - test, 3)
            if sold < 0:
                raise ErpError("%s: the pump test is more than the fuel pumped" % m["pump"])
            db.execute("UPDATE fuel_meter SET close_reading=?, test_qty=? WHERE id=?", (close, test, m["id"]))
            db.execute("UPDATE fuel_pump SET last_reading=? WHERE id=?", (close, m["pump_id"]))
            if sold > 0:
                key = (m["item_id"], m["price"])
                per_godown.setdefault(m["godown_id"], {}).setdefault(key, 0.0)
                per_godown[m["godown_id"]][key] = round(per_godown[m["godown_id"]][key] + sold, 3)
        total_all = 0
        for gid, grades in per_godown.items():
            lines = [{"item_id": iid, "qty": q, "rate": price} for (iid, price), q in grades.items()]
            total = sum(int((Decimal(to_milli(l["qty"])) * to_paisa(l["rate"]) / 1000).quantize(Decimal("1"))) for l in lines)
            inv = I.create_invoice(db, user, "SI", sh["sdate"], gid, lines, party_id=None, paid=rs(total), cash_account="1100",
                                   narration="Fuel sales, %s shift %s" % (sh["name"] or "", sh["sdate"]), commit=False)
            db.execute("UPDATE invoice SET kind_note='FUEL' WHERE id=?", (inv["id"],))
            db.execute("INSERT INTO fuel_shift_invoice(shift_id,invoice_id) VALUES(?,?)", (sh["id"], inv["id"]))
            total_all += total
        cc = None if cash_counted in (None, "") else _num(cash_counted, "Cash counted")
        db.execute("UPDATE fuel_shift SET status='closed', closed_by=?, closed_at=CURRENT_TIMESTAMP, cash_counted=?, note=? WHERE id=?",
                   (user, cc, (note or "").strip(), sh["id"]))
        audit(db, user, "fuel.shift.close", "#%d sales %s" % (sh["id"], rs(total_all)))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return shift(db, sh["id"])


def shift(db, sid):
    sh = db.execute("SELECT * FROM fuel_shift WHERE id=?", (int(sid),)).fetchone()
    if not sh:
        raise ErpError("Shift not found")
    rows = []
    for m in db.execute("SELECT m.*, p.name pump, t.name tank, it.name grade FROM fuel_meter m JOIN fuel_pump p ON p.id=m.pump_id "
                        "JOIN fuel_tank t ON t.id=p.tank_id JOIN item it ON it.id=t.item_id WHERE m.shift_id=? ORDER BY p.name", (sh["id"],)):
        sold = None if m["close_reading"] is None else round(m["close_reading"] - m["open_reading"] - (m["test_qty"] or 0), 3)
        rows.append({"pump_id": m["pump_id"], "pump": m["pump"], "tank": m["tank"], "grade": m["grade"], "open": m["open_reading"],
                     "close": m["close_reading"], "test": m["test_qty"] or 0, "price": m["price"], "sold": sold,
                     "amount": None if sold is None else round(sold * m["price"], 2)})
    inv = [r[0] for r in db.execute("SELECT i.number FROM fuel_shift_invoice s JOIN invoice i ON i.id=s.invoice_id WHERE s.shift_id=?", (sh["id"],))]
    total = round(sum(r["amount"] or 0 for r in rows), 2)
    return {"id": sh["id"], "date": sh["sdate"], "name": sh["name"], "status": sh["status"], "opened_by": sh["opened_by"], "closed_by": sh["closed_by"],
            "cash_counted": sh["cash_counted"], "total": total, "short": None if sh["cash_counted"] is None else round(sh["cash_counted"] - total, 2),
            "meters": rows, "invoices": inv, "note": sh["note"] or ""}


# ---------------------------------------------------------------- deliveries and dips
def delivery(db, user, date, tank_id, supplier_id, qty, cost, note=""):
    t = _tank(db, tank_id)
    q, c = _num(qty, "Quantity"), _num(cost, "Cost per unit")
    if q <= 0 or c <= 0:
        raise ErpError("Quantity and cost must be above zero")
    date = _d(date)
    if t["capacity"] and tank_book(db, t["id"]) + q > t["capacity"] * 1.02:
        raise ErpError("Tank %s holds %s; with this delivery the book stock would be over its capacity" % (t["name"], t["capacity"]))
    try:
        inv = I.create_invoice(db, user, "PI", date, t["godown_id"], [{"item_id": t["item_id"], "qty": q, "rate": c}], party_id=int(supplier_id),
                               narration=("Fuel delivery to %s %s" % (t["name"], note or "")).strip(), commit=False)
        did = db.execute("INSERT INTO fuel_delivery(ddate,tank_id,supplier_id,qty,cost,invoice_id,created_by) VALUES(?,?,?,?,?,?,?)",
                         (date, t["id"], int(supplier_id), q, c, inv["id"], user)).lastrowid
        audit(db, user, "fuel.delivery", "%s %s" % (t["name"], q))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"id": did, "invoice": inv["number"]}


def dip(db, user, date, tank_id, qty, water=0, note=""):
    t = _tank(db, tank_id)
    q = _num(qty, "Fuel in the tank")
    if t["capacity"] and q > t["capacity"] * 1.05:
        raise ErpError("Tank %s holds only %s" % (t["name"], t["capacity"]))
    did = db.execute("INSERT INTO fuel_dip(ddate,tank_id,qty,water,note,created_by) VALUES(?,?,?,?,?,?)",
                     (_d(date), t["id"], q, _num(water or 0, "Water"), (note or "").strip(), user)).lastrowid
    db.commit()
    return did


# ---------------------------------------------------------------- figures
def _sold(db, tank_id, frm, to):
    r = db.execute("SELECT COALESCE(SUM(m.close_reading - m.open_reading - COALESCE(m.test_qty,0)),0) FROM fuel_meter m "
                   "JOIN fuel_shift s ON s.id=m.shift_id JOIN fuel_pump p ON p.id=m.pump_id "
                   "WHERE p.tank_id=? AND s.status='closed' AND s.sdate BETWEEN ? AND ?", (tank_id, frm, to)).fetchone()[0]
    return round(r or 0, 3)


def _delivered(db, tank_id, frm, to):
    r = db.execute("SELECT COALESCE(SUM(qty),0) FROM fuel_delivery WHERE tank_id=? AND ddate BETWEEN ? AND ?", (tank_id, frm, to)).fetchone()[0]
    return round(r or 0, 3)


def tank_book(db, tank_id, upto=None):
    """Book fuel in a tank: opening + deliveries - meter sales (up to a date, all when none)."""
    t = _tank(db, tank_id)
    upto = upto or "9999-12-31"
    start = t["opening_date"] or "0000-01-01"
    return round((t["opening_qty"] or 0) + _delivered(db, t["id"], start, upto) - _sold(db, t["id"], start, upto), 3)


def overview(db):
    tanks = []
    for t in db.execute("SELECT t.*, it.name grade, it.unit, it.sale_price FROM fuel_tank t JOIN item it ON it.id=t.item_id WHERE t.active=1 ORDER BY t.name"):
        book = tank_book(db, t["id"])
        d = db.execute("SELECT ddate, qty FROM fuel_dip WHERE tank_id=? ORDER BY ddate DESC, id DESC LIMIT 1", (t["id"],)).fetchone()
        tanks.append({"id": t["id"], "name": t["name"], "grade": t["grade"], "item_id": t["item_id"], "unit": t["unit"], "capacity": t["capacity"],
                      "book": book, "pct": round(100.0 * book / t["capacity"], 1) if t["capacity"] else None,
                      "price": rs(t["sale_price"]), "last_dip": dict(d) if d else None})
    pumps = [dict(r) for r in db.execute("SELECT p.id, p.name, p.tank_id, p.last_reading, t.name tank FROM fuel_pump p JOIN fuel_tank t ON t.id=p.tank_id "
                                         "WHERE p.active=1 ORDER BY p.name")]
    op = db.execute("SELECT id FROM fuel_shift WHERE status='open' ORDER BY id DESC LIMIT 1").fetchone()
    recent = [shift(db, r[0]) for r in db.execute("SELECT id FROM fuel_shift WHERE status='closed' ORDER BY id DESC LIMIT 10")]
    for r in recent:
        r.pop("meters", None)
    grades = [{"id": r["id"], "name": r["name"], "unit": r["unit"], "price": rs(r["sale_price"])} for r in
              db.execute("SELECT * FROM item WHERE active=1 AND (id IN (SELECT item_id FROM fuel_tank) OR id IN (SELECT item_id FROM fuel_grade)) ORDER BY name")]
    deliveries = [dict(r) for r in db.execute("SELECT d.id, d.ddate, d.qty, d.cost, t.name tank, p.name supplier, i.number invoice FROM fuel_delivery d "
                                              "JOIN fuel_tank t ON t.id=d.tank_id LEFT JOIN party p ON p.id=d.supplier_id LEFT JOIN invoice i ON i.id=d.invoice_id "
                                              "ORDER BY d.ddate DESC, d.id DESC LIMIT 15")]
    dips = [dict(r) for r in db.execute("SELECT d.id, d.ddate, d.qty, d.water, d.note, t.name tank FROM fuel_dip d JOIN fuel_tank t ON t.id=d.tank_id "
                                        "ORDER BY d.ddate DESC, d.id DESC LIMIT 15")]
    return {"tanks": tanks, "pumps": pumps, "open_shift": shift(db, op[0]) if op else None, "recent": recent, "grades": grades,
            "deliveries": deliveries, "dips": dips}


def reconciliation(db, frm, to, tank_id=None):
    frm, to = _d(frm), _d(to)
    out = []
    q = "SELECT t.*, it.name grade, it.unit FROM fuel_tank t JOIN item it ON it.id=t.item_id WHERE t.active=1" + (" AND t.id=?" if tank_id else "") + " ORDER BY t.name"
    for t in db.execute(q, (int(tank_id),) if tank_id else ()):
        day = dt.date.fromisoformat(frm)
        end = dt.date.fromisoformat(to)
        cum_var = cum_sales = 0.0
        rows = []
        while day <= end:
            ds = day.isoformat()
            prev = (day - dt.timedelta(days=1)).isoformat()
            pd = db.execute("SELECT qty FROM fuel_dip WHERE tank_id=? AND ddate<=? ORDER BY ddate DESC, id DESC LIMIT 1", (t["id"], prev)).fetchone()
            opening = pd[0] if pd else tank_book(db, t["id"], prev)
            deliv, sold = _delivered(db, t["id"], ds, ds), _sold(db, t["id"], ds, ds)
            book = round(opening + deliv - sold, 3)
            dd = db.execute("SELECT qty FROM fuel_dip WHERE tank_id=? AND ddate=? ORDER BY id DESC LIMIT 1", (t["id"], ds)).fetchone()
            var = None if not dd else round(dd[0] - book, 3)
            if var is not None:
                cum_var += var
                cum_sales += sold
            if deliv or sold or dd:
                rows.append({"date": ds, "opening": opening, "delivered": deliv, "sold": sold, "book": book, "dip": dd[0] if dd else None,
                             "variance": var, "pct": None if var is None or not sold else round(100.0 * var / sold, 2)})
            day += dt.timedelta(days=1)
        out.append({"tank": t["name"], "grade": t["grade"], "unit": t["unit"], "rows": rows, "variance": round(cum_var, 3),
                    "pct": round(100.0 * cum_var / cum_sales, 2) if cum_sales else None})
    return out


# ---------------------------------------------------------------- routes
def ui_file(ctx):
    import os
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "fuel.js")
    ctx["ctype"] = "application/javascript; charset=utf-8"
    with open(p, "rb") as f:
        return f.read()


def install(g):
    if g.get("_fuel_routes"):
        return
    g["_fuel_routes"] = True
    db = _G["DB"] = g["DB"]
    ensure(db)
    route, q1 = g["route"], g["q1"]
    U = lambda ctx: ctx["user"]["username"]
    B = lambda ctx: ctx["body"] or {}

    route("GET", "/ui/fuel\\.js")(ui_file)
    route("GET", "/api/fuel", "view")(lambda ctx: overview(_G["DB"]))
    route("GET", "/api/fuel/shifts/(\\d+)", "view")(lambda ctx: shift(_G["DB"], int(ctx["m"].group(1))))
    route("POST", "/api/fuel/tanks", "master")(lambda ctx: {"id": create_tank(_G["DB"], U(ctx), B(ctx).get("name"), B(ctx).get("item_id"),
                                                                                  B(ctx).get("capacity"), B(ctx).get("opening_qty"), B(ctx).get("unit_cost"),
                                                                                  B(ctx).get("date"), B(ctx).get("godown_id"))})
    route("POST", "/api/fuel/pumps", "master")(lambda ctx: {"id": create_pump(_G["DB"], U(ctx), B(ctx).get("name"), B(ctx).get("tank_id"), B(ctx).get("reading"))})
    route("POST", "/api/fuel/grades", "master")(lambda ctx: {"id": create_grade(_G["DB"], U(ctx), B(ctx).get("name"), B(ctx).get("unit"), B(ctx).get("price"))})
    route("POST", "/api/fuel/price", "rates")(lambda ctx: {"price": set_price(_G["DB"], U(ctx), B(ctx).get("item_id"), B(ctx).get("price"))})
    route("POST", "/api/fuel/shifts/open", "post")(lambda ctx: {"id": open_shift(_G["DB"], U(ctx), B(ctx).get("date"), B(ctx).get("name"))})
    route("POST", "/api/fuel/shifts/(\\d+)/close", "post")(lambda ctx: close_shift(_G["DB"], U(ctx), int(ctx["m"].group(1)), B(ctx).get("readings"),
                                                                                   B(ctx).get("cash_counted"), B(ctx).get("note")))
    route("POST", "/api/fuel/deliveries", "post")(lambda ctx: delivery(_G["DB"], U(ctx), B(ctx).get("date"), B(ctx).get("tank_id"), B(ctx).get("supplier_id"),
                                                                       B(ctx).get("qty"), B(ctx).get("cost"), B(ctx).get("note")))
    route("POST", "/api/fuel/dips", "post")(lambda ctx: {"id": dip(_G["DB"], U(ctx), B(ctx).get("date"), B(ctx).get("tank_id"), B(ctx).get("qty"),
                                                                    B(ctx).get("water"), B(ctx).get("note"))})
    route("GET", "/api/fuel/recon", "reports")(lambda ctx: reconciliation(_G["DB"], q1(ctx["q"], "from", dt.date.today().replace(day=1).isoformat()),
                                                                          q1(ctx["q"], "to", dt.date.today().isoformat()), q1(ctx["q"], "tank")))
