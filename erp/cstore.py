"""Convenience store extras: age-restricted items with an ID check at the register (and a log of every check),
promotions (N for a price, mix and match, or percent off, between dates) applied at the register, and customer loyalty points.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

How it fits the books
- A promotion is a line discount on the register bill, so sales are posted net and the cost stays the item cost.
- Loyalty points are earned on sales to a customer account (1 point per currency unit by default). Redeeming points gives the
  customer a credit: Dr Loyalty Rewards (expense), Cr the customer's account."""
import datetime as dt
import os
from decimal import Decimal, ROUND_HALF_UP

from .db import ErpError, audit, rs, to_paisa, setting, set_setting
from . import inventory as I
from . import acct

_G = {}

SCHEMA = """
CREATE TABLE IF NOT EXISTS age_rule(item_id INTEGER PRIMARY KEY, min_age INT NOT NULL);
CREATE TABLE IF NOT EXISTS age_check(id INTEGER PRIMARY KEY, at TEXT DEFAULT CURRENT_TIMESTAMP, username TEXT, item_id INT, min_age INT, result TEXT);
CREATE TABLE IF NOT EXISTS promo(id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, n INT DEFAULT 0, price REAL DEFAULT 0, pct REAL DEFAULT 0,
  dfrom TEXT, dto TEXT, active INT DEFAULT 1, created_by TEXT);
CREATE TABLE IF NOT EXISTS promo_item(promo_id INT NOT NULL, item_id INT NOT NULL, PRIMARY KEY(promo_id, item_id));
CREATE TABLE IF NOT EXISTS loyalty_redeem(id INTEGER PRIMARY KEY, party_id INT NOT NULL, rdate TEXT, points INT, amount REAL, journal_id INT, created_by TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""


def ensure(db):
    db.executescript(SCHEMA)


def _d(s):
    try:
        return dt.date.fromisoformat(str(s or dt.date.today().isoformat())[:10]).isoformat()
    except ValueError:
        raise ErpError("Date is not right: %s" % s)


def _f(x, what):
    try:
        return float(str(x if x not in (None, "") else 0).replace(",", "").replace("%", ""))
    except ValueError:
        raise ErpError("%s must be a number" % what)


def _today(db=None):
    return dt.date.today().isoformat()                   # the process runs in the shop's time zone (pktime / Region setting)


# ---------------------------------------------------------------- age-restricted items
def set_age(db, user, item_id, min_age):
    it = I._item(db, int(item_id))
    a = int(_f(min_age, "Age"))
    if a and not 12 <= a <= 30:
        raise ErpError("The age must be between 12 and 30 (0 removes the rule)")
    if a:
        db.execute("INSERT OR REPLACE INTO age_rule(item_id,min_age) VALUES(?,?)", (it["id"], a))
    else:
        db.execute("DELETE FROM age_rule WHERE item_id=?", (it["id"],))
    audit(db, user, "age.rule", "%s %s" % (it["name"], a))
    db.commit()
    return a


def log_check(db, user, item_id, result):
    it = I._item(db, int(item_id))
    r = db.execute("SELECT min_age FROM age_rule WHERE item_id=?", (it["id"],)).fetchone()
    if result not in ("ok", "refused"):
        raise ErpError("Unknown result")
    db.execute("INSERT INTO age_check(at,username,item_id,min_age,result) VALUES(?,?,?,?,?)",
               (dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), user, it["id"], r[0] if r else 0, result))
    db.commit()
    return True


def age_log(db, frm, to):
    return [dict(r) for r in db.execute("SELECT c.at, c.username, c.min_age, c.result, i.name item FROM age_check c LEFT JOIN item i ON i.id=c.item_id "
                                        "WHERE substr(c.at,1,10) BETWEEN ? AND ? ORDER BY c.id DESC LIMIT 1000", (_d(frm), _d(to)))]


# ---------------------------------------------------------------- promotions
def save_promo(db, user, b):
    name = (b.get("name") or "").strip()
    if not name:
        raise ErpError("Write the promotion name")
    kind = b.get("kind")
    if kind not in ("multi", "pct"):
        raise ErpError("Choose the kind of promotion")
    n, price, pct = int(_f(b.get("n"), "Quantity")), _f(b.get("price"), "Price"), _f(b.get("pct"), "Percent")
    if kind == "multi" and (n < 2 or price <= 0):
        raise ErpError("Write how many (2 or more) and the price for them, e.g. 2 for 5.00")
    if kind == "pct" and not 0 < pct < 100:
        raise ErpError("The percent off must be between 0 and 100")
    items = [int(x) for x in (b.get("items") or []) if str(x).strip()]
    if not items:
        raise ErpError("Choose at least one item")
    dfrom, dto = _d(b.get("from")), _d(b.get("to") or "2099-12-31")
    if dto < dfrom:
        raise ErpError("The end date is before the start date")
    warn = []
    for iid in items:
        it = I._item(db, iid)
        if kind == "multi" and it["sale_price"] and to_paisa(price) >= it["sale_price"] * n:
            warn.append("%s: %d for %s is not cheaper than the normal price" % (it["name"], n, price))
    try:
        pid = b.get("id")
        if pid:
            db.execute("UPDATE promo SET name=?, kind=?, n=?, price=?, pct=?, dfrom=?, dto=?, active=1 WHERE id=?", (name, kind, n, price, pct, dfrom, dto, int(pid)))
            db.execute("DELETE FROM promo_item WHERE promo_id=?", (int(pid),))
        else:
            pid = db.execute("INSERT INTO promo(name,kind,n,price,pct,dfrom,dto,created_by) VALUES(?,?,?,?,?,?,?,?)", (name, kind, n, price, pct, dfrom, dto, user)).lastrowid
        for iid in items:
            db.execute("INSERT OR IGNORE INTO promo_item(promo_id,item_id) VALUES(?,?)", (int(pid), iid))
        audit(db, user, "promo.save", name)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"id": int(pid), "warnings": warn}


def stop_promo(db, user, pid):
    db.execute("UPDATE promo SET active=0 WHERE id=?", (int(pid),))
    audit(db, user, "promo.stop", str(pid))
    db.commit()
    return True


def promos(db, live_only=False, day=None):
    day = day or _today(db)
    q = "SELECT * FROM promo" + (" WHERE active=1 AND dfrom<=? AND dto>=?" if live_only else "") + " ORDER BY active DESC, id DESC"
    out = []
    for p in db.execute(q, (day, day) if live_only else ()):
        its = [dict(r) for r in db.execute("SELECT i.id, i.name, i.sale_price FROM promo_item x JOIN item i ON i.id=x.item_id WHERE x.promo_id=? ORDER BY i.name", (p["id"],))]
        for i in its:
            i["sale_price"] = rs(i["sale_price"])
        live = bool(p["active"]) and p["dfrom"] <= day <= p["dto"]
        out.append({"id": p["id"], "name": p["name"], "kind": p["kind"], "n": p["n"], "price": p["price"], "pct": p["pct"], "from": p["dfrom"], "to": p["dto"],
                    "active": p["active"], "live": live, "items": its,
                    "label": ("%d for %.2f" % (p["n"], p["price"])) if p["kind"] == "multi" else ("%g%% off" % p["pct"])})
    return out


def _round(x):
    return int(Decimal(x).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def promo_discounts(db, rows, day=None):
    """rows: [{'item_id', 'q' (thousandths), 'price' (paisa), 'amt' (paisa)}] in bill order. Returns [(discount paisa, promo name)] per row.
    The same rules are used on the register screen (cstore.js), so the cashier sees the bill the customer pays."""
    out = [(0, "")] * len(rows)
    taken = set()
    for p in promos(db, True, day):
        ids = {i["id"] for i in p["items"]}
        idx = [k for k, r in enumerate(rows) if r["item_id"] in ids and k not in taken]
        if not idx:
            continue
        if p["kind"] == "pct":
            for k in idx:
                d = _round(Decimal(rows[k]["amt"]) * Decimal(str(p["pct"])) / 100)
                out[k] = (min(d, max(rows[k]["amt"] - 1, 0)), p["name"])
                taken.add(k)
        else:
            n, pp = int(p["n"]), to_paisa(p["price"])
            units = {k: int(rows[k]["q"] // 1000) for k in idx}
            left = (sum(units.values()) // n) * n
            for k in idx:
                take = min(units[k], left)
                left -= take
                if take <= 0:
                    continue
                d = _round(Decimal(take * (rows[k]["price"] * n - pp)) / n)
                if d > 0:
                    out[k] = (min(d, max(rows[k]["amt"] - 1, 0)), p["name"])
                    taken.add(k)
    return out


def _wrap_pricing():
    try:
        from . import ext12 as X
    except Exception:
        return
    orig = X.price_lines
    if getattr(orig, "_promo", False):
        return

    def price_lines(db, counter, lines, allow_disc):
        rows = orig(db, counter, lines, allow_disc)
        try:
            ds = promo_discounts(db, [{"item_id": r["it"]["id"], "q": r["q"], "price": r["price"], "amt": r["amt"]} for r in rows])
        except Exception:
            return rows
        for r, (d, name) in zip(rows, ds):
            if d > 0:
                r["disc"] += d
                r["flat"] = (r.get("flat") or 0) + d
                r["net"] -= d
                r["least"] = max(0, (r.get("least") or 0) - d)      # the owner set the promotion: only extra discount is held to the cost floor
                r["promo"] = name
        return rows
    for k, v in vars(orig).items():
        setattr(price_lines, k, v)
    price_lines._promo = True
    X.price_lines = price_lines


# ---------------------------------------------------------------- loyalty
def loyalty_conf(db):
    return {"on": setting(db, "loyalty_on", "0") == "1", "rate": float(setting(db, "loyalty_rate", "1") or 1),
            "value": float(setting(db, "loyalty_value", "0.01") or 0.01), "start": setting(db, "loyalty_start", "") or "2000-01-01",
            "min_redeem": int(float(setting(db, "loyalty_min", "500") or 500))}


def loyalty_save(db, user, b):
    rate, val, mn = _f(b.get("rate"), "Points per currency unit"), _f(b.get("value"), "Value of a point"), _f(b.get("min_redeem"), "Least points to redeem")
    if rate <= 0 or val <= 0:
        raise ErpError("Points per currency unit and the value of a point must be above zero")
    set_setting(db, "loyalty_on", "1" if b.get("on") in (1, True, "1", "on") else "0")
    set_setting(db, "loyalty_rate", str(rate))
    set_setting(db, "loyalty_value", str(val))
    set_setting(db, "loyalty_min", str(int(mn)))
    set_setting(db, "loyalty_start", _d(b.get("start")))
    audit(db, user, "loyalty.settings", "%s pt, %s each" % (rate, val))
    db.commit()
    return loyalty_conf(db)


def loyalty(db, party_id=None):
    c = loyalty_conf(db)
    q = ("SELECT p.id, p.name, p.phone, COALESCE(SUM(CASE WHEN v.doc_type='SI' THEN v.total ELSE -v.total END),0) spent FROM party p "
         "LEFT JOIN invoice v ON v.party_id=p.id AND v.status='posted' AND v.doc_type IN ('SI','SR') AND v.doc_date>=? WHERE p.kind='customer' AND p.active=1" +
         (" AND p.id=?" if party_id else "") + " GROUP BY p.id ORDER BY spent DESC")
    rows = []
    for r in db.execute(q, (c["start"], int(party_id)) if party_id else (c["start"],)):
        earned = int(max(rs(r["spent"]), 0) * c["rate"])
        red = db.execute("SELECT COALESCE(SUM(points),0) FROM loyalty_redeem WHERE party_id=?", (r["id"],)).fetchone()[0]
        bal = earned - red
        rows.append({"party_id": r["id"], "name": r["name"], "phone": r["phone"], "spent": rs(r["spent"]), "earned": earned, "redeemed": red, "balance": bal,
                     "worth": round(bal * c["value"], 2)})
    return {"conf": c, "rows": rows}


def redeem(db, user, party_id, points, date=None):
    c = loyalty_conf(db)
    if not c["on"]:
        raise ErpError("Loyalty points are off. Turn them on first.")
    pts = int(_f(points, "Points"))
    row = (loyalty(db, party_id)["rows"] or [None])[0]
    if not row:
        raise ErpError("Customer not found")
    if pts <= 0 or pts > row["balance"]:
        raise ErpError("%s has %d points" % (row["name"], row["balance"]))
    if pts < c["min_redeem"]:
        raise ErpError("At least %d points can be redeemed at a time" % c["min_redeem"])
    amt = round(pts * c["value"], 2)
    code = None
    r = db.execute("SELECT code FROM account WHERE name='Loyalty Rewards'").fetchone()
    if r:
        code = r[0]
    else:
        k = 5470
        while db.execute("SELECT 1 FROM account WHERE code=?", (str(k),)).fetchone():
            k += 1
        acct.create_account(db, user, str(k), "Loyalty Rewards", "expense", "5000", 0)
        code = str(k)
    date = _d(date)
    try:
        jid = acct.post(db, user, date, "JV", "Loyalty points redeemed by %s: %d points" % (row["name"], pts),
                        [{"account": code, "debit": amt}, {"party_id": int(party_id), "credit": amt}], "loyalty", int(party_id), False)
        db.execute("INSERT INTO loyalty_redeem(party_id,rdate,points,amount,journal_id,created_by) VALUES(?,?,?,?,?,?)", (int(party_id), date, pts, amt, jid, user))
        audit(db, user, "loyalty.redeem", "%s %d" % (row["name"], pts))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"points": pts, "amount": amt, "entry": db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()[0]}


def register_rules(db):
    """What the register screen needs: age rules and live promotions."""
    return {"age": {str(r[0]): r[1] for r in db.execute("SELECT item_id, min_age FROM age_rule")},
            "promos": [{"name": p["name"], "kind": p["kind"], "n": p["n"], "price": p["price"], "pct": p["pct"], "items": [i["id"] for i in p["items"]]}
                       for p in promos(db, True)], "today": _today(db)}


# ---------------------------------------------------------------- HTTP
def ui_file(ctx):
    ctx["ctype"] = "application/javascript; charset=utf-8"
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "cstore.js"), "rb") as f:
        return f.read()


def install(g):
    if g.get("_cstore_routes"):
        return
    g["_cstore_routes"] = True
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    _wrap_pricing()
    route, q1 = g["route"], g["q1"]
    U = lambda ctx: ctx["user"]["username"]
    B = lambda ctx: ctx["body"] or {}
    D = lambda: _G["DB"]
    first = lambda: dt.date.today().replace(day=1).isoformat()
    route("GET", "/ui/cstore\\.js")(ui_file)
    route("GET", "/api/cstore/rules", "any")(lambda ctx: register_rules(D()))
    route("GET", "/api/cstore/age", "view")(lambda ctx: [dict(r) for r in D().execute("SELECT a.item_id, a.min_age, i.name, i.barcode FROM age_rule a JOIN item i ON i.id=a.item_id ORDER BY i.name")])
    route("POST", "/api/cstore/age", "master")(lambda ctx: {"min_age": set_age(D(), U(ctx), B(ctx).get("item_id"), B(ctx).get("min_age"))})
    route("POST", "/api/cstore/agecheck", "any")(lambda ctx: {"ok": log_check(D(), U(ctx), B(ctx).get("item_id"), B(ctx).get("result"))})
    route("GET", "/api/cstore/agelog", "reports")(lambda ctx: age_log(D(), q1(ctx["q"], "from", first()), q1(ctx["q"], "to", dt.date.today().isoformat())))
    route("GET", "/api/cstore/promos", "view")(lambda ctx: promos(D()))
    route("POST", "/api/cstore/promos", "rates")(lambda ctx: save_promo(D(), U(ctx), B(ctx)))
    route("POST", "/api/cstore/promos/(\\d+)/stop", "rates")(lambda ctx: {"ok": stop_promo(D(), U(ctx), int(ctx["m"].group(1)))})
    route("GET", "/api/cstore/loyalty", "reports")(lambda ctx: loyalty(D()))
    route("POST", "/api/cstore/loyalty", "rates")(lambda ctx: loyalty_save(D(), U(ctx), B(ctx)))
    route("POST", "/api/cstore/loyalty/redeem", "post")(lambda ctx: redeem(D(), U(ctx), B(ctx).get("party_id"), B(ctx).get("points"), B(ctx).get("date")))
