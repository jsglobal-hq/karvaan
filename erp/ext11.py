"""v11: purchase orders (P.O.) with GRNs made against the order; vehicle fares per product (purchase fare goes into the item cost,
delivery fare on sale bills, returns carry no fare); mill trip freight locked to the transport fare list; purchaser and accounts
user IDs; purchase TP analysis and price / stock inquiry."""
import datetime as dt
import re
import sys
from decimal import Decimal
from html import escape as e
from .db import ErpError, to_paisa, to_milli, rs, qn, audit, setting, seq_no
from . import acct, auth
from . import inventory as I
from . import trip as TP

_G = None


def _db():
    return _G["DB"]


def _q(ctx, k, default=None):
    v = ctx["q"].get(k)
    return v[0] if v else default


def _user(ctx):
    return ctx["user"]["username"]


def _today():
    return dt.date.today().isoformat()


def _of(q_milli, rate):
    return int((Decimal(q_milli) * Decimal(rate) / 1000).quantize(Decimal("1"), rounding="ROUND_HALF_UP"))


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS purchase_order(id INTEGER PRIMARY KEY, number TEXT UNIQUE, odate TEXT, party_id INT, godown_id INT, deliver_by TEXT DEFAULT '',
  note TEXT DEFAULT '', status TEXT DEFAULT 'open', created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, closed_by TEXT DEFAULT '', closed_at TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS po_line(id INTEGER PRIMARY KEY, po_id INT, item_id INT, qty INT, rate INT);
CREATE INDEX IF NOT EXISTS ix_pol_po ON po_line(po_id);
CREATE TABLE IF NOT EXISTS vehicle_fare(vehicle_id INT, item_id INT, dir TEXT, rate INT, updated_by TEXT, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(vehicle_id, item_id, dir));
CREATE TABLE IF NOT EXISTS vehicle_trip_fare(vehicle_id INT PRIMARY KEY, rate50 INT, updated_by TEXT, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS vehicle_kg_fare(vehicle_id INT, dir TEXT, rate50 INT, updated_by TEXT, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(vehicle_id, dir));
""")
    for t, c in (("grn", "po_id INT"), ("freight", "invoice_id INT"), ("freight", "grn_id INT"), ("invoice", "po_id INT")):
        if c.split()[0] not in [r[1] for r in db.execute(f"PRAGMA table_info({t})")]:
            db.execute(f"ALTER TABLE {t} ADD COLUMN {c}")
    if not db.execute("SELECT 1 FROM vehicle_kg_fare LIMIT 1").fetchone():      # v11r: goods sold by weight start at Rs 50 per 50 kg (Rs 1 a kg)
        db.executemany("INSERT INTO vehicle_kg_fare(vehicle_id,dir,rate50,updated_by) VALUES(0,?,5000,'setup')", (("in",), ("out",)))
    db.commit()
    ensure_catalog(db)


# ---------------- user IDs: purchaser and accounts ----------------
PURCHASER_OK = [r"/api/invoices", r"/api/grns", r"/api/grns/\d+/cancel", r"/api/po(/.*)?", r"/api/items", r"/api/items/\d+/barcode",
                r"/api/items/barcodes/auto", r"/api/parties", r"/api/item-company", r"/api/companies(/\d+|/assign)?"]
ACCOUNTS_NO = [r"/api/invoices(/.*)?", r"/api/grns(/.*)?", r"/api/po(/.*)?", r"/api/counter/.*", r"/api/trips(/.*)?", r"/api/chalans(/.*)?",
               r"/api/contracts(/.*)?", r"/api/stock/.*", r"/api/returns/.*", r"/api/items(/.*)?", r"/api/rates", r"/api/fares", r"/api/item-company",
               r"/api/companies(/.*)?", r"/api/v11/.*"]


def roles():
    auth.ALL.add("purchase")
    for r in ("owner", "admin", "manager", "accountant"):
        auth.ROLES[r].add("purchase")
    auth.ROLES["purchaser"] = {"view", "post", "master", "purchase", "grn", "barcode", "stock"}
    auth.ROLES["accounts"] = {"view", "post", "master", "reports"}
    auth.ROLE_TEXT["purchaser"] = "Purchaser: P.O., GRN, purchase invoice and return, new items and vendors, purchase TP, price and stock"
    auth.ROLE_TEXT["accounts"] = "Accounts department: vouchers, ledgers and all accounting reports (no purchase, sale, stock or counter entries)"
    for r in ("purchaser", "accounts"):
        if r not in auth.ROLE_ORDER:
            auth.ROLE_ORDER.insert(auth.ROLE_ORDER.index("store"), r)
    for row in (("purchaser", "purchaser", "Purchaser"), ("accounts", "accounts", "Accounts")):
        if row not in auth.STANDARD:
            auth.STANDARD.append(row)


def guard(path, ctx):
    role = (ctx.get("user") or {}).get("role")
    if role == "purchaser":
        if not any(re.fullmatch(p, path) for p in PURCHASER_OK):
            raise ErpError("The purchaser ID cannot make this entry")
        b = ctx.get("body") or {}
        if path == "/api/invoices" and b.get("type") not in ("PI", "PR"):
            raise ErpError("The purchaser ID can make only purchase invoices and purchase returns")
        if path == "/api/parties" and b.get("kind") != "supplier":
            raise ErpError("The purchaser ID can add only suppliers (vendors)")
    elif role == "accounts":
        if any(re.fullmatch(p, path) for p in ACCOUNTS_NO):
            raise ErpError("The accounts ID cannot make purchase, sale, stock or counter entries")


def _guarded(fn):
    def w(ctx):
        guard(ctx["m"].string, ctx)
        return fn(ctx)
    w.__name__ = getattr(fn, "__name__", "route")
    w._v11 = True
    return w


# ---------------- vehicle fares ----------------
def _vehicle(db, vid):
    v = db.execute("SELECT * FROM party WHERE id=? AND kind='transporter'", (int(vid),)).fetchone() if vid else None
    if not v:
        raise ErpError("Choose a registered vehicle (Transport > Vehicles)")
    return v


def fare_rate(db, vehicle_id, item_id, d):
    """Fare per unit (paisa) of this item for this vehicle; d = 'in' (to our shop, purchase) or 'out' (delivery to a customer).
    The vehicle's own rate, else the rate for all vehicles, else (goods sold by weight) the kg rate, else 0."""
    for vid in (int(vehicle_id), 0):
        r = db.execute("SELECT rate FROM vehicle_fare WHERE vehicle_id=? AND item_id=? AND dir=?", (vid, int(item_id), d)).fetchone()
        if r and r[0] is not None:
            return r[0]
    return kg_fare(db, vehicle_id, item_id, d)      # v11r: no fare of its own: goods sold by weight pay the kg rate


_NAME_KG = re.compile(r"(?<![\d.\-])(\d+(?:\.\d+)?)\s*(?:KG|KGS|KILO)\b", re.I)
_NAME_KG_RANGE = re.compile(r"\d\s*-\s*\d+(?:\.\d+)?\s*(?:KG|KGS|KILO)\b", re.I)


def name_kg(name):
    """v11s: pack weight read from an item name ('FALAK RICE 5KG' -> 5) for the transport fare; 0 when the name gives none,
    or only a range such as a diaper's '( 7-14 KG )'."""
    n = name or ""
    if _NAME_KG_RANGE.search(n):
        return 0
    m = _NAME_KG.search(n)
    return float(m.group(1)) if m else 0


def kg_rate50(db, vehicle_id, d):
    """v11r: Rs per 50 kg (paisa) for goods sold by weight: the vehicle's own rate, else the rate for all vehicles, else None."""
    for vid in (int(vehicle_id or 0), 0):
        r = db.execute("SELECT rate50 FROM vehicle_kg_fare WHERE vehicle_id=? AND dir=?", (vid, d)).fetchone()
        if r and r[0] is not None:
            return r[0]
    return None


def kg_fare(db, vehicle_id, item_id, d):
    """v11r: fare per unit (paisa) of an item sold by weight (bag or kg, weight set) that has no fare of its own: weight x rate per 50 kg / 50."""
    it = db.execute("SELECT weight_kg, name FROM item WHERE id=?", (int(item_id),)).fetchone()
    w = ((it[0] or 0) or name_kg(it[1])) if it else 0           # v11s: a packet with no weight set takes the weight in its name
    r50 = kg_rate50(db, vehicle_id, d) if w > 0 else None
    return int((Decimal(r50) * Decimal(str(w)) / 50).quantize(Decimal("1"), rounding="ROUND_HALF_UP")) if r50 else 0


def trip_rate(db, vehicle_id):
    """Mill trip freight per 50 kg (paisa) for this vehicle, else the rate for all vehicles, else None (not set)."""
    for vid in (int(vehicle_id or 0), 0):
        r = db.execute("SELECT rate50 FROM vehicle_trip_fare WHERE vehicle_id=?", (vid,)).fetchone()
        if r and r[0] is not None:
            return r[0]
    return None


def fare_check(db, vehicle_id, d, lines):
    """Every item on the bill must have a fare for this vehicle. Returns the expected total (paisa)."""
    v = _vehicle(db, vehicle_id)
    total, missing = 0, []
    for l in lines:
        if not l.get("item_id"):
            continue
        it = I._item(db, int(l["item_id"]))
        q = I.qty_of(it, l)
        rate = fare_rate(db, v["id"], it["id"], d)
        if rate <= 0:
            missing.append(I._label(it))
        total += _of(q, rate)
    if missing:
        raise ErpError(("No fare to the shop" if d == "in" else "No delivery fare") + f" is set for {v['name']}: " + ", ".join(missing) +
                       ". Set it in Transport > Vehicle fares.")
    return total


def _post_fare(db, user, date, v, d, route, parts, godown_id, payer_party=None, invoice_id=None, grn_id=None):
    """parts = [(item_id, qty_milli, weight_kg)]. Purchase (in): fare goes into the item cost. Delivery (out): our freight expense,
    or the customer's account when the customer pays. The vehicle's account is credited."""
    amounts, total, kg = [], 0, 0
    for iid, q, w in parts:
        a = _of(q, fare_rate(db, v["id"], iid, d))
        amounts.append((iid, a)); total += a; kg += q * (w or 0)
    if total <= 0:
        return None
    if d == "in":
        dr = {"account": "1410", "debit": rs(total), "memo": route}
        charge = "stock"
    elif payer_party:
        dr = {"party_id": payer_party, "debit": rs(total), "memo": "Delivery charges " + route}
        charge = "party"
    else:
        dr = {"account": "5200", "debit": rs(total), "memo": route}
        charge = "expense"
    try:
        jid = acct.post(db, user, date, "FRT", f"Freight {v['name']} {route}", [dr, {"party_id": v["id"], "credit": rs(total), "memo": route}],
                        ref_type="freight", commit=False)
        fid = db.execute("INSERT INTO freight(fdate,vehicle_id,route,kg,amount,charge_to,party_id,journal_id,note,created_by,invoice_id,grn_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                         (date, v["id"], route, kg, total, charge, payer_party if charge == "party" else None, jid, "vehicle fare list", user, invoice_id, grn_id)).lastrowid
        db.execute("UPDATE journal SET ref_id=? WHERE id=?", (fid, jid))
        if d == "in":
            for iid, a in amounts:
                if a:
                    I._move(db, iid, godown_id, 0, a, date, "FRT", fid, "Freight " + route)
        audit(db, user, "freight.fare", f"{v['name']} {route} {rs(total):,.2f}")
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"id": fid, "amount": rs(total)}


def post_fare_invoice(db, user, inv_id, vehicle_id, payer="us"):
    inv = db.execute("SELECT * FROM invoice WHERE id=?", (inv_id,)).fetchone()
    if not inv or inv["doc_type"] not in ("PI", "SI"):
        return None
    v = _vehicle(db, vehicle_id)
    parts = [(r[0], r[1], r[2]) for r in db.execute("SELECT l.item_id, l.qty, it.weight_kg FROM invoice_line l JOIN item it ON it.id=l.item_id WHERE l.invoice_id=?", (inv_id,))]
    d = "in" if inv["doc_type"] == "PI" else "out"
    route = ("Purchase " if d == "in" else "Delivery ") + inv["number"]
    payer_party = inv["party_id"] if (d == "out" and payer == "customer" and inv["party_id"]) else None
    return _post_fare(db, user, inv["doc_date"], v, d, route, parts, inv["godown_id"], payer_party, invoice_id=inv_id)


def post_fare_grn(db, user, grn_id, vehicle_id):
    g = db.execute("SELECT * FROM grn WHERE id=?", (grn_id,)).fetchone()
    v = _vehicle(db, vehicle_id)
    parts = [(r[0], r[1], r[2]) for r in db.execute("SELECT l.item_id, l.qty, it.weight_kg FROM grn_line l JOIN item it ON it.id=l.item_id WHERE l.grn_id=?", (grn_id,))]
    if not (g["vehicle"] or "").strip():
        db.execute("UPDATE grn SET vehicle=? WHERE id=?", (v["name"], grn_id))
    return _post_fare(db, user, g["gdate"], v, "in", "Purchase " + g["number"], parts, g["godown_id"], grn_id=grn_id)


def void_fares(db, user, col, doc_id):
    for f in db.execute(f"SELECT * FROM freight WHERE {col}=? AND status='posted'", (doc_id,)).fetchall():
        acct.void(db, user, f["journal_id"])
        try:
            for m in db.execute("SELECT * FROM stock_move WHERE doc_type='FRT' AND doc_id=?", (f["id"],)).fetchall():
                I._move(db, m["item_id"], m["godown_id"], 0, -m["value"], f["fdate"], "VOID", f["id"], "void freight " + (f["route"] or ""))
            db.execute("UPDATE freight SET status='void' WHERE id=?", (f["id"],))
            db.commit()
        except Exception:
            db.rollback(); raise


def fares(db, vehicle_id):
    vid = int(vehicle_id or 0)
    if vid:
        _vehicle(db, vid)
    own = {(r[0], r[1]): r[2] for r in db.execute("SELECT item_id, dir, rate FROM vehicle_fare WHERE vehicle_id=?", (vid,))}
    dflt = {(r[0], r[1]): r[2] for r in db.execute("SELECT item_id, dir, rate FROM vehicle_fare WHERE vehicle_id=0")}
    items = []
    for it in db.execute("SELECT * FROM item WHERE active=1 AND category IN ('Goods','Material') ORDER BY name, brand, weight_kg").fetchall():
        row = {"item_id": it["id"], "label": I._label(it), "unit": it["unit"], "barcode": it["barcode"], "kg": it["weight_kg"] or name_kg(it["name"])}
        for d in ("in", "out"):
            row[d] = rs(own[(it["id"], d)]) if (it["id"], d) in own else ""
            row[d + "_all"] = rs(dflt[(it["id"], d)]) if (vid and (it["id"], d) in dflt) else ""
        items.append(row)
    t_own = db.execute("SELECT rate50 FROM vehicle_trip_fare WHERE vehicle_id=?", (vid,)).fetchone()
    t_all = db.execute("SELECT rate50 FROM vehicle_trip_fare WHERE vehicle_id=0").fetchone() if vid else None
    k_own = {r[0]: r[1] for r in db.execute("SELECT dir, rate50 FROM vehicle_kg_fare WHERE vehicle_id=?", (vid,))}
    k_all = {r[0]: r[1] for r in db.execute("SELECT dir, rate50 FROM vehicle_kg_fare WHERE vehicle_id=0")} if vid else {}
    return {"vehicle_id": vid, "trip_rate50": rs(t_own[0]) if t_own else "", "trip_rate50_all": rs(t_all[0]) if t_all else "", "items": items,
            "kg_in50": rs(k_own["in"]) if "in" in k_own else "", "kg_out50": rs(k_own["out"]) if "out" in k_own else "",
            "kg_in50_all": rs(k_all["in"]) if "in" in k_all else "", "kg_out50_all": rs(k_all["out"]) if "out" in k_all else ""}


def set_fares(db, user, vehicle_id, trip_rate50, rates, kg=None):
    vid = int(vehicle_id or 0)
    name = _vehicle(db, vid)["name"] if vid else "all vehicles"
    n = 0
    try:
        if trip_rate50 is not None:
            if trip_rate50 == "":
                db.execute("DELETE FROM vehicle_trip_fare WHERE vehicle_id=?", (vid,))
            else:
                r = to_paisa(trip_rate50)
                if r < 0: raise ErpError("Trip freight cannot be negative")
                db.execute("INSERT OR REPLACE INTO vehicle_trip_fare(vehicle_id,rate50,updated_by,updated_at) VALUES(?,?,?,CURRENT_TIMESTAMP)", (vid, r, user))
            n += 1
        for d, v in (kg or {}).items():                  # v11r: Rs per 50 kg for goods sold by weight
            if v is None or d not in ("in", "out"):
                continue
            if v == "":
                db.execute("DELETE FROM vehicle_kg_fare WHERE vehicle_id=? AND dir=?", (vid, d))
            else:
                r = to_paisa(v)
                if r < 0: raise ErpError("Kg fare cannot be negative")
                db.execute("INSERT OR REPLACE INTO vehicle_kg_fare(vehicle_id,dir,rate50,updated_by,updated_at) VALUES(?,?,?,?,CURRENT_TIMESTAMP)", (vid, d, r, user))
            n += 1
        for c in rates or []:
            it = I._item(db, int(c["item_id"]))
            for d in ("in", "out"):
                if d not in c:
                    continue
                if c[d] in ("", None):
                    db.execute("DELETE FROM vehicle_fare WHERE vehicle_id=? AND item_id=? AND dir=?", (vid, it["id"], d))
                else:
                    r = to_paisa(c[d])
                    if r < 0: raise ErpError(f"Fare of {it['name']} cannot be negative")
                    db.execute("INSERT OR REPLACE INTO vehicle_fare(vehicle_id,item_id,dir,rate,updated_by,updated_at) VALUES(?,?,?,?,?,CURRENT_TIMESTAMP)", (vid, it["id"], d, r, user))
                n += 1
        audit(db, user, "fares.set", f"{name}: {n} rate(s)")
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"changed": n}


# ---------------- mill trip freight comes only from the fare list ----------------
_tp_create, _tp_save = TP.create_trip, TP.save_purchase


def _need_trip_rate(db, vid):
    r = trip_rate(db, vid)
    if r is None:
        name = db.execute("SELECT name FROM party WHERE id=?", (int(vid or 0),)).fetchone()
        raise ErpError(f"Trip freight for {name[0] if name else 'this vehicle'} is not set. Set it in Transport > Vehicle fares.")
    return r


def create_trip(db, user, date, vehicle_id, mill_id, prate_type="Ex mill", freight50=50, godown_id=1, mill_credit_days=None):
    return _tp_create(db, user, date, vehicle_id, mill_id, prate_type, rs(_need_trip_rate(db, vehicle_id)), godown_id, mill_credit_days)


def save_purchase(db, user, tid, lines, date=None, vehicle_id=None, mill_id=None, prate_type=None, freight50=None, mill_credit_days=None):
    t = db.execute("SELECT vehicle_id FROM trip WHERE id=?", (tid,)).fetchone()
    vid = vehicle_id or (t[0] if t else None)
    return _tp_save(db, user, tid, lines, date, vehicle_id, mill_id, prate_type, rs(_need_trip_rate(db, vid)), mill_credit_days)


def sync_trip_freight(db, tid):
    t = db.execute("SELECT status, vehicle_id, freight50 FROM trip WHERE id=?", (tid,)).fetchone()
    if t and t["status"] == "draft":
        r = trip_rate(db, t["vehicle_id"])
        if r is not None and r != t["freight50"]:
            db.execute("UPDATE trip SET freight50=? WHERE id=?", (r, tid)); db.commit()
        changed = False                         # v12p: a full rate whose "Effective from" has come now reaches the draft trip
        for l in db.execute("SELECT l.id, l.full, it.name FROM trip_line l JOIN item it ON it.id=l.item_id WHERE l.trip_id=?", (tid,)).fetchall():
            if TP.is_open(l["name"]):
                continue
            f = TP.full_rate(db, l["name"])
            if f > 0 and f != l["full"]:
                db.execute("UPDATE trip_line SET full=? WHERE id=?", (f, l["id"])); changed = True
        if changed:
            db.execute("UPDATE trip_block SET saved=0 WHERE trip_id=?", (tid,)); db.commit()


# ---------------- purchase orders ----------------
def _po(db, pid):
    p = db.execute("SELECT * FROM purchase_order WHERE id=?", (int(pid),)).fetchone()
    if not p:
        raise ErpError("Purchase order not found")
    return p


def _po_no(db):
    return seq_no(db, "purchase_order", "number", "PO", 6)


def received(db, po_id):
    """Received on the P.O.: purchase invoices made against it (v11f) and older GRNs against it."""
    out = {r[0]: r[1] for r in db.execute("SELECT gl.item_id, SUM(gl.qty) FROM grn_line gl JOIN grn g ON g.id=gl.grn_id "
                                          "WHERE g.po_id=? AND g.status<>'cancelled' GROUP BY gl.item_id", (po_id,))}
    for iid, q in db.execute("SELECT l.item_id, SUM(l.qty) FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                             "WHERE i.po_id=? AND i.doc_type='PI' AND i.status='posted' GROUP BY l.item_id", (po_id,)):
        out[iid] = out.get(iid, 0) + q
    return out


def po_check(db, po_id, party_id, lines):
    """A purchase invoice against a P.O.: same vendor, only items on the order, never more than is still pending."""
    p = _po(db, int(po_id))
    st = po_status(db, p)
    if st in ("Completed", "Cancelled", "Closed"):
        raise ErpError(f"{p['number']} is {st.lower()}. No more goods can be billed on it.")
    if str(p["party_id"]) != str(party_id or ""):
        raise ErpError(f"{p['number']} is for another vendor")
    pend = {r[0]: r[1] for r in db.execute("SELECT item_id, SUM(qty) FROM po_line WHERE po_id=? GROUP BY item_id", (p["id"],))}
    for iid, q in received(db, p["id"]).items():
        if iid in pend:
            pend[iid] -= q
    want = {}
    for l in lines or []:
        if not l.get("item_id"):
            continue
        it = I._item(db, int(l["item_id"]))
        if it["id"] not in pend:
            raise ErpError(f"{I._label(it)} is not on {p['number']}. Remove it, or save it on a separate invoice without the P.O.")
        want[it["id"]] = want.get(it["id"], 0) + I.qty_of(it, l)
    for iid, q in want.items():
        if q > pend[iid]:
            it = I._item(db, iid)
            raise ErpError(f"{I._label(it)}: only {qn(max(pend[iid], 0)):g} is still pending on {p['number']}")
    return p


def po_status(db, p, ordered=None, rec=None):
    ordered = ordered if ordered is not None else {r[0]: r[1] for r in db.execute("SELECT item_id, SUM(qty) FROM po_line WHERE po_id=? GROUP BY item_id", (p["id"],))}
    rec = rec if rec is not None else received(db, p["id"])
    if p["status"] == "cancelled":
        return "Cancelled"
    if ordered and all(rec.get(i, 0) >= q for i, q in ordered.items()):
        return "Completed"
    if p["status"] == "closed":
        return "Closed"
    return "Partially Received" if any(rec.get(i, 0) > 0 for i in ordered) else "Pending"


def create_po(db, user, date, party_id, lines, godown_id=None, deliver_by="", note=""):
    date = acct._date(date or _today())
    p = I._party(db, int(party_id or 0), ("supplier",))
    g = I._godown(db, int(godown_id)) if godown_id else db.execute("SELECT * FROM godown WHERE active=1 ORDER BY id LIMIT 1").fetchone()
    merged = {}
    for l in lines or []:
        if not l.get("item_id"):
            continue
        it = I._item(db, int(l["item_id"])); q = I.qty_of(it, l); rate = to_paisa(l.get("rate"))
        if q <= 0: raise ErpError(f"Quantity of {it['name']} must be above zero")
        if rate <= 0: raise ErpError(f"Enter the agreed cost price of {it['name']}")
        if it["id"] in merged:
            if merged[it["id"]][1] != rate: raise ErpError(f"{it['name']} is on the order twice with different prices")
            merged[it["id"]][0] += q
        else:
            merged[it["id"]] = [q, rate]
    if not merged:
        raise ErpError("Add at least one item with quantity and cost price")
    try:
        pid = db.execute("INSERT INTO purchase_order(number,odate,party_id,godown_id,deliver_by,note,created_by) VALUES(?,?,?,?,?,?,?)",
                         (_po_no(db), date, p["id"], g["id"], (deliver_by or "").strip(), (note or "").strip(), user)).lastrowid
        total = 0
        for iid, (q, rate) in merged.items():
            db.execute("INSERT INTO po_line(po_id,item_id,qty,rate) VALUES(?,?,?,?)", (pid, iid, q, rate)); total += _of(q, rate)
        num = db.execute("SELECT number FROM purchase_order WHERE id=?", (pid,)).fetchone()[0]
        audit(db, user, "po.create", f"{num} {p['name']} {rs(total):,.2f}")
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"id": pid, "number": num, "total": rs(total)}


def get_po(db, pid):
    p = _po(db, pid)
    v = db.execute("SELECT * FROM party WHERE id=?", (p["party_id"],)).fetchone()
    g = db.execute("SELECT name FROM godown WHERE id=?", (p["godown_id"],)).fetchone()
    rec = received(db, p["id"])
    lines, ordered, tot = [], {}, {"qty": 0, "received": 0, "pending": 0, "amount": 0}
    for l in db.execute("SELECT l.*, it.name, it.brand, it.unit, it.weight_kg, it.barcode, it.sale_price FROM po_line l JOIN item it ON it.id=l.item_id WHERE l.po_id=? ORDER BY l.id", (p["id"],)):
        r = min(rec.get(l["item_id"], 0), l["qty"]); ordered[l["item_id"]] = l["qty"]
        amt = _of(l["qty"], l["rate"])
        lines.append({"item_id": l["item_id"], "item": I._label(l), "barcode": l["barcode"], "unit": l["unit"], "qty": qn(l["qty"]), "rate": rs(l["rate"]),
                      "amount": rs(amt), "received": qn(r), "pending": qn(max(l["qty"] - r, 0)), "sale_price": rs(l["sale_price"])})
        tot["qty"] += l["qty"]; tot["received"] += r; tot["pending"] += max(l["qty"] - r, 0); tot["amount"] += amt
    grns = [{"id": r["id"], "number": r["number"], "date": r["gdate"], "status": r["status"], "value": rs(r["v"] or 0)}
            for r in db.execute("SELECT g.*, (SELECT SUM(value) FROM grn_line WHERE grn_id=g.id) v FROM grn g WHERE g.po_id=? ORDER BY g.id", (p["id"],))]
    bills = [{"id": r["id"], "number": r["number"], "date": r["doc_date"], "status": r["status"], "total": rs(r["total"]), "vendor_inv": (r["vendor_inv"] if "vendor_inv" in r.keys() else "") or ""}
             for r in db.execute("SELECT * FROM invoice WHERE po_id=? AND doc_type='PI' ORDER BY id", (p["id"],))]
    return {"id": p["id"], "number": p["number"], "date": p["odate"], "party_id": p["party_id"], "party": v["name"], "phone": v["phone"],
            "ntn": (v["ntn"] if "ntn" in v.keys() else "") or "", "godown_id": p["godown_id"], "godown": g[0] if g else "", "deliver_by": p["deliver_by"],
            "note": p["note"], "by": p["created_by"], "status": po_status(db, p, ordered, rec), "lines": lines,
            "total": {"qty": qn(tot["qty"]), "received": qn(tot["received"]), "pending": qn(tot["pending"]), "amount": rs(tot["amount"])}, "grns": grns, "bills": bills}


def list_pos(db, status=None, party_id=None, frm=None, to=None):
    q, a = "SELECT p.*, v.name vn FROM purchase_order p JOIN party v ON v.id=p.party_id WHERE 1=1", []
    if party_id: q += " AND p.party_id=?"; a.append(int(party_id))
    if frm: q += " AND p.odate>=?"; a.append(frm)
    if to: q += " AND p.odate<=?"; a.append(to)
    out = []
    for p in db.execute(q + " ORDER BY p.odate DESC, p.id DESC LIMIT 500", a).fetchall():
        ordered, rates = {}, {}
        for l in db.execute("SELECT item_id, qty, rate FROM po_line WHERE po_id=?", (p["id"],)):
            ordered[l[0]] = ordered.get(l[0], 0) + l[1]; rates[l[0]] = l[2]
        rec = received(db, p["id"])
        st = po_status(db, p, ordered, rec)
        if status and st != status:
            continue
        oq = sum(ordered.values()); rq = sum(min(rec.get(i, 0), q) for i, q in ordered.items())
        out.append({"id": p["id"], "number": p["number"], "date": p["odate"], "party_id": p["party_id"], "party": p["vn"], "items": len(ordered),
                    "ordered": qn(oq), "received": qn(rq), "pending": qn(oq - rq), "value": rs(sum(_of(q, rates[i]) for i, q in ordered.items())),
                    "status": st, "deliver_by": p["deliver_by"], "by": p["created_by"]})
    return out


def set_po_state(db, user, pid, action):
    p = _po(db, pid)
    st = po_status(db, p)
    if action == "close":
        if st in ("Completed", "Cancelled", "Closed"): raise ErpError(f"{p['number']} is already {st.lower()}")
        db.execute("UPDATE purchase_order SET status='closed', closed_by=?, closed_at=? WHERE id=?", (user, _today(), p["id"]))
    elif action == "cancel":
        if received(db, p["id"]): raise ErpError(f"Goods have already been received on {p['number']}. Close it instead.")
        db.execute("UPDATE purchase_order SET status='cancelled', closed_by=?, closed_at=? WHERE id=?", (user, _today(), p["id"]))
    elif action == "reopen":
        if p["status"] != "closed": raise ErpError("Only a closed order can be opened again")
        db.execute("UPDATE purchase_order SET status='open', closed_by='', closed_at='' WHERE id=?", (p["id"],))
    else:
        raise ErpError("Unknown action")
    audit(db, user, "po." + action, p["number"]); db.commit()
    return {"ok": True, "status": po_status(db, _po(db, pid))}


def grn_from_po(db, user, pid, date, godown_id, lines, vehicle_id=None, vehicle="", driver="", bilty="", note=""):
    p = _po(db, pid)
    st = po_status(db, p)
    if st in ("Completed", "Cancelled", "Closed"):
        raise ErpError(f"{p['number']} is {st.lower()}. No more goods can be received on it.")
    pend = {}
    for l in db.execute("SELECT item_id, SUM(qty), MAX(rate) FROM po_line WHERE po_id=? GROUP BY item_id", (p["id"],)):
        pend[l[0]] = [l[1], 0, l[2]]
    for iid, q in received(db, p["id"]).items():
        if iid in pend: pend[iid][1] = q
    out = []
    for l in lines or []:
        if not l.get("item_id"):
            continue
        it = I._item(db, int(l["item_id"])); q = I.qty_of(it, l)
        if q <= 0:
            continue
        if it["id"] not in pend: raise ErpError(f"{it['name']} is not on {p['number']}")
        o, r, rate = pend[it["id"]]
        if r + q > o: raise ErpError(f"{it['name']}: only {qn(o - r):g} is still pending on {p['number']} (ordered {qn(o):g}, received {qn(r):g})")
        pend[it["id"]][1] = r + q
        out.append({"item_id": it["id"], "qty": qn(q), "rate": rs(rate)})
    if not out:
        raise ErpError("Enter the received quantity of at least one item")
    v = _vehicle(db, vehicle_id) if vehicle_id else None
    if v:
        fare_check(db, v["id"], "in", out)
    res = I.create_grn(db, user, date or _today(), p["party_id"], godown_id or p["godown_id"], out, vehicle or (v["name"] if v else ""), driver or "", bilty or "",
                       ((note or "").strip() + " (P.O. " + p["number"] + ")").strip(), None)
    db.execute("UPDATE grn SET po_id=? WHERE id=?", (p["id"], res["id"])); db.commit()
    if v:
        f = post_fare_grn(db, user, res["id"], v["id"])
        res["fare"] = f["amount"] if f else 0
    res["po"] = p["number"]; res["po_status"] = po_status(db, _po(db, pid))
    return res


def _money(x):
    return f"{x:,.2f}"


def print_po(db, pid, auto=False):
    from .purchase import words
    v = get_po(db, pid)
    co = e(setting(db, "company", "My Company")); ad = e(setting(db, "address", "Karachi")); ph = e(setting(db, "phone", ""))
    rows = "".join(f"<tr><td class='c'>{i}</td><td>{e(l['barcode'] or '')}</td><td>{e(l['item'])}</td><td>{e(l['unit'])}</td><td class='r'>{l['qty']:g}</td>"
                   f"<td class='r'>{_money(l['rate'])}</td><td class='r'>{_money(l['amount'])}</td></tr>" for i, l in enumerate(v["lines"], 1))
    css = ("body{font-family:'Segoe UI',Arial,sans-serif;color:#1b2430;margin:0;font-size:13px}.page{max-width:820px;margin:18px auto;padding:0 16px}"
           ".top{display:flex;justify-content:space-between;border-bottom:2px solid #1F3A5F;padding-bottom:8px;margin-bottom:10px}.co{font-size:20px;font-weight:700;color:#1F3A5F}"
           ".sub{color:#5b6877;font-size:12px}.doc{text-align:right}.doc b{font-size:18px;color:#1F3A5F;display:block}table{border-collapse:collapse;width:100%;margin:8px 0}"
           "th{background:#eef1f5;font-size:11px;padding:6px;border:1px solid #d8dee6;text-align:left}td{padding:6px;border:1px solid #d8dee6}.r{text-align:right}.c{text-align:center}"
           "tr.tot td{font-weight:700;background:#f6f8fa}.meta{display:grid;grid-template-columns:1fr 1fr;gap:4px 16px;margin:6px 0}.meta span{color:#5b6877}"
           ".box{border:1px solid #d8dee6;padding:8px;margin-top:8px}.sig{display:flex;justify-content:space-between;margin-top:56px}"
           ".sig div{border-top:1px solid #333;width:30%;text-align:center;padding-top:4px;font-size:12px}@media print{.noprint{display:none}.page{margin:0 auto}}")
    b = (f"<div class='top'><div><div class='co'>{co}</div><div class='sub'>{ad}{' &middot; ' + ph if ph else ''}</div></div>"
         f"<div class='doc'><b>PURCHASE ORDER</b>{e(v['number'])}<br>Date {e(v['date'])}</div></div>"
         f"<div class='meta'><div><span>Vendor:</span> <b>{e(v['party'])}</b></div><div><span>Status:</span> {e(v['status'])}</div>"
         f"<div><span>Phone:</span> {e(v['phone'] or '')}</div><div><span>Deliver to:</span> {e(v['godown'])}</div>"
         f"<div><span>NTN:</span> {e(v['ntn'])}</div><div><span>Deliver by:</span> {e(v['deliver_by'] or '')}</div></div>"
         f"<table><tr><th>#</th><th>Barcode</th><th>Item</th><th>Unit</th><th class='r'>Qty</th><th class='r'>Cost price</th><th class='r'>Amount</th></tr>{rows}"
         f"<tr class='tot'><td></td><td></td><td>Total</td><td></td><td class='r'>{v['total']['qty']:g}</td><td></td><td class='r'>Rs {_money(v['total']['amount'])}</td></tr></table>"
         f"<div class='box'><span class='sub'>In words:</span> <b>{e(words(v['total']['amount']))}</b></div>"
         + (f"<div class='box'><span class='sub'>Note:</span> {e(v['note'])}</div>" if v["note"] else "") +
         "<div class='box'>Please supply only the items and quantities on this order, at the cost prices above. Quote this P.O. number on your bill and delivery.</div>"
         f"<div class='sig'><div>Prepared by {e(v['by'] or '')}</div><div>Approved by</div><div>Vendor acceptance</div></div>")
    sc = "<script>window.onload=function(){setTimeout(function(){window.print()},300)}</script>" if auto else ""
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>Purchase Order {e(v['number'])}</title><style>{css}</style></head><body><div class='page'>"
            f"<p class='noprint'><button onclick='window.print()'>Print / Save as PDF</button></p>{b}</div>{sc}</body></html>").encode()


# ---------------- purchase TP analysis ----------------
def tp_analysis(db, item_id=None, frm=None, to=None):
    frm = frm or (dt.date.today() - dt.timedelta(days=90)).isoformat(); to = to or _today()
    if item_id:
        it = I._item(db, int(item_id))
        rows = []
        for r in db.execute("SELECT l.qty, l.rate, l.cost, l.net, l.sale_price, i.doc_date, i.number, p.name pn FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                            "JOIN party p ON p.id=i.party_id WHERE i.doc_type='PI' AND i.status='posted' AND l.item_id=? AND l.qty>0 ORDER BY i.doc_date DESC, i.id DESC LIMIT 200", (it["id"],)):
            tp = int((Decimal(r["cost"] or r["net"]) * 1000 / Decimal(r["qty"])).quantize(Decimal("1"), rounding="ROUND_HALF_UP"))
            rows.append({"date": r["doc_date"], "number": r["number"], "vendor": r["pn"], "qty": qn(r["qty"]), "cost_price": rs(r["rate"]), "tp": rs(tp),
                         "sale_price": rs(r["sale_price"] or 0), "_tp": tp, "_q": r["qty"]})
        inp = [x for x in rows if frm <= x["date"] <= to]
        tq = sum(x["_q"] for x in inp)
        avg = int(Decimal(sum(x["_tp"] * x["_q"] for x in inp)) / tq) if tq else 0
        last = rows[0]["_tp"] if rows else 0
        prev = rows[1]["_tp"] if len(rows) > 1 else 0
        stock = I.on_hand(db, it["id"])
        vendors = {}
        for x in rows:
            vendors.setdefault(x["vendor"], {"vendor": x["vendor"], "last_tp": x["tp"], "date": x["date"]})
        for x in rows:
            x.pop("_tp"); x.pop("_q")
        return {"item_id": it["id"], "item": I._label(it), "barcode": it["barcode"], "unit": it["unit"], "sale_price": rs(it["sale_price"]),
                "stock": qn(stock), "last_tp": rs(last), "previous_tp": rs(prev), "change": rs(last - prev) if prev else 0,
                "avg_tp": rs(avg), "min_tp": rs(min((x for x in [int(to_paisa(y["tp"])) for y in inp]), default=0)),
                "max_tp": rs(max((x for x in [int(to_paisa(y["tp"])) for y in inp]), default=0)),
                "margin_pct": round((it["sale_price"] - last) * 100 / last, 2) if last else 0, "from": frm, "to": to,
                "vendors": list(vendors.values()), "rows": rows}
    out = []
    for it in db.execute("SELECT DISTINCT it.* FROM item it JOIN invoice_line l ON l.item_id=it.id JOIN invoice i ON i.id=l.invoice_id "
                         "WHERE i.doc_type='PI' AND i.status='posted' AND i.doc_date BETWEEN ? AND ? ORDER BY it.name, it.brand", (frm, to)).fetchall():
        rs2 = db.execute("SELECT l.qty, l.cost, l.net, i.doc_date, p.name FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id JOIN party p ON p.id=i.party_id "
                         "WHERE i.doc_type='PI' AND i.status='posted' AND l.item_id=? AND l.qty>0 ORDER BY i.doc_date DESC, i.id DESC LIMIT 2", (it["id"],)).fetchall()
        tps = [int((Decimal(r[1] or r[2]) * 1000 / Decimal(r[0])).quantize(Decimal("1"), rounding="ROUND_HALF_UP")) for r in rs2]
        last = tps[0] if tps else 0; prev = tps[1] if len(tps) > 1 else 0
        out.append({"item_id": it["id"], "item": I._label(it), "barcode": it["barcode"], "last_tp": rs(last), "previous_tp": rs(prev) if prev else "",
                    "change_pct": round((last - prev) * 100 / prev, 2) if prev else "", "sale_price": rs(it["sale_price"]),
                    "margin_pct": round((it["sale_price"] - last) * 100 / last, 2) if last else "", "stock": qn(I.on_hand(db, it["id"])),
                    "last_vendor": rs2[0][4] if rs2 else "", "last_date": rs2[0][3] if rs2 else ""})
    return {"from": frm, "to": to, "rows": out}


# ---------------- companies, brands and packing ----------------
SEED_COMPANIES = [("Unilever", []), ("P&G", []), ("City Flour Mills", ["Brand A", "Brand B"])]
UNITS = ("bag", "kg", "piece", "carton", "tin", "packet")
_U, _PG = "Unilever", "P&G"
BRANDS = [  # product name starts with this -> company, brand. Only well-known brands; everything else the user sets.
    (r"SURF\s*EXCEL", _U, "Surf Excel"), (r"RIN", _U, "Rin"), (r"LUX", _U, "Lux"), (r"LIFE\s*B(?:UO|OU)Y", _U, "Lifebuoy"),
    (r"SUN\s*SILK", _U, "Sunsilk"), (r"DOVE", _U, "Dove"), (r"POND'?S", _U, "Pond's"), (r"VASELINE", _U, "Vaseline"),
    (r"CLOSE\s*-?\s*UP", _U, "Close Up"), (r"PEPSODENT", _U, "Pepsodent"), (r"KNORR", _U, "Knorr"), (r"COMFORT", _U, "Comfort"),
    (r"VIM", _U, "Vim"), (r"DOMEX", _U, "Domex"), (r"TRESEMM[EÉ]", _U, "TRESemme"), (r"(?:GLOW|FAIR)\s*(?:&|AND|N)\s*LOVELY", _U, "Glow & Lovely"),
    (r"REXONA", _U, "Rexona"), (r"CLEAR\s+(?:SHAMPOO|MEN|ANTI|COMPLETE|ICE|HAIR|CONDITIONER)", _U, "Clear"), (r"RAFHAN", _U, "Rafhan"),
    (r"SUNLIGHT", _U, "Sunlight"), (r"AXE\s+(?:BODY|DEO|PERFUME|SPRAY)", _U, "Axe"),
    (r"ARIEL", _PG, "Ariel"), (r"TIDE", _PG, "Tide"), (r"PAMPERS", _PG, "Pampers"), (r"SAFE\s*GUARD", _PG, "Safeguard"),
    (r"HEAD\s*(?:&|AND|N)\s*SHOULDERS?|H\s*&\s*S", _PG, "Head & Shoulders"), (r"PANTENE", _PG, "Pantene"), (r"OLAY", _PG, "Olay"),
    (r"GILLETTE?", _PG, "Gillette"), (r"ORAL\s*-?\s*B", _PG, "Oral-B"), (r"DOWNY", _PG, "Downy"), (r"VICKS", _PG, "Vicks"),
    (r"ALWAYS", _PG, "Always"), (r"HERBAL\s*ESSENCES?", _PG, "Herbal Essences"),
]
_BRX = [(re.compile(r"^(?:NEW\s+)?(?:" + p + r")(?![A-Z0-9])"), c, b) for p, c, b in BRANDS]
_PK_UNITS = {"KG": "KG", "KGS": "KG", "GM": "GM", "GMS": "GM", "GRAM": "GM", "GRAMS": "GM", "GRM": "GM", "G": "GM", "ML": "ML", "MLS": "ML",
             "LTR": "LTR", "LTRS": "LTR", "LITRE": "LTR", "LITRES": "LTR", "LITER": "LTR", "LITERS": "LTR", "LT": "LTR", "L": "LTR",
             "'S": "'S", "S": "'S", "PCS": "PCS", "PC": "PCS"}
_PK_U = r"(KGS?|GMS?|GRAMS?|GRM|G|MLS?|LTRS?|LITRES?|LITERS?|LT|L|'S|PCS?)"
_PK_RX = re.compile(r"(?<![A-Z0-9.\-])(\d+(?:\.\d+)?)\s*" + _PK_U + r"(?![A-Z0-9])")
_PK_S = re.compile(r"(?<![A-Z0-9.\-])(\d+)(S)(?![A-Z0-9])")
_PK_RS = re.compile(r"(?<![A-Z])RS\s*[-.]?\s*(\d+)(?![0-9])")
_PK_FULL = re.compile(r"(\d+(?:\.\d+)?)\s*" + _PK_U)


def known_brand(name):
    """(company, brand) for a well-known brand at the start of the product name, else None."""
    s = (name or "").upper().replace("’", "'").replace("`", "'")
    for rx, c, b in _BRX:
        if rx.match(s):
            return c, b
    return None


def _pk(n, u):
    u = _PK_UNITS[u]
    if "." in n:
        n = n.rstrip("0").rstrip(".")
    return n + "'S" if u == "'S" else n + " " + u


def suggest_packing(name, unit="", weight_kg=0):
    """Packing read from the product name: 'SURF EXCEL 500GM' -> '500 GM', 'DIAPERS 50'S' -> "50'S", 'SHAMPOO RS-10' -> 'RS-10';
    a bag with a weight and no size in the name -> '50 KG'."""
    s = (name or "").upper().replace("’", "'").replace("`", "'")
    m = _PK_RX.search(s) or _PK_S.search(s)
    if m:
        return _pk(m.group(1), m.group(2))
    m = _PK_RS.search(s)
    if m:
        return "RS-" + m.group(1)
    if (unit or "").lower() == "bag" and weight_kg:
        return f"{float(weight_kg):g} KG"
    return ""


def norm_packing(s):
    s = " ".join(str(s or "").upper().replace("`", "'").split())[:30]
    m = _PK_FULL.fullmatch(s)
    return _pk(m.group(1), m.group(2)) if m else s


def _clean(s, n=80):
    return " ".join(str(s or "").split())[:n]


def ensure_catalog(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS company(id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, active INT DEFAULT 1, created_by TEXT DEFAULT '',
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS company_brand(company_id INT, brand TEXT COLLATE NOCASE, PRIMARY KEY(company_id, brand));
""")
    cols = [r[1] for r in db.execute("PRAGMA table_info(item)")]
    for c in ("company_id INT", "packing TEXT DEFAULT ''", "rep_brand TEXT DEFAULT ''"):
        if c.split()[0] not in cols:
            db.execute("ALTER TABLE item ADD COLUMN " + c)
    if "packing" not in cols:   # first time: read the packing from the names of the items already there
        for it in db.execute("SELECT id, name, unit, weight_kg FROM item").fetchall():
            p = suggest_packing(it["name"], it["unit"], it["weight_kg"])
            if p:
                db.execute("UPDATE item SET packing=? WHERE id=?", (p, it["id"]))
    if not setting(db, "companies_seeded", "") and not db.execute("SELECT 1 FROM company").fetchone():
        for name, brands in SEED_COMPANIES:
            cid = db.execute("INSERT INTO company(name,created_by) VALUES(?,?)", (name, "system")).lastrowid
            for b in brands:
                db.execute("INSERT OR IGNORE INTO company_brand(company_id,brand) VALUES(?,?)", (cid, b))
                db.execute("UPDATE item SET company_id=?, rep_brand=? WHERE company_id IS NULL AND LOWER(TRIM(brand))=LOWER(?) AND category='Goods'", (cid, b, b))
        db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('companies_seeded','1')")
    db.commit()


def _company(db, cid):
    c = db.execute("SELECT * FROM company WHERE id=?", (int(cid or 0),)).fetchone()
    if not c:
        raise ErpError("Company not found")
    return c


def _brand_canon(db, cid, brand):
    brand = _clean(brand, 60)
    if not (cid and brand):
        return brand
    r = db.execute("SELECT brand FROM company_brand WHERE company_id=? AND brand=?", (cid, brand)).fetchone()
    if r:
        return r[0]
    db.execute("INSERT INTO company_brand(company_id,brand) VALUES(?,?)", (cid, brand))
    return brand


def companies(db):
    out = []
    for c in db.execute("SELECT * FROM company ORDER BY active DESC, name").fetchall():
        out.append({"id": c["id"], "name": c["name"], "active": c["active"],
                    "brands": [r[0] for r in db.execute("SELECT brand FROM company_brand WHERE company_id=? ORDER BY brand", (c["id"],))],
                    "items": db.execute("SELECT COUNT(*) FROM item WHERE company_id=? AND active=1", (c["id"],)).fetchone()[0]})
    none = db.execute("SELECT COUNT(*) FROM item WHERE active=1 AND category='Goods' AND (company_id IS NULL OR company_id=0)").fetchone()[0]
    return {"companies": out, "no_company": none}


def add_company(db, user, name, brands=None):
    name = _clean(name)
    if not name:
        raise ErpError("Enter the company name")
    if db.execute("SELECT 1 FROM company WHERE name=?", (name,)).fetchone():
        raise ErpError(f"{name} is already in the list")
    try:
        cid = db.execute("INSERT INTO company(name,created_by) VALUES(?,?)", (name, user)).lastrowid
        for b in brands or []:
            if _clean(b):
                _brand_canon(db, cid, b)
        audit(db, user, "company.add", name); db.commit()
    except Exception:
        db.rollback(); raise
    return {"id": cid, "name": name}


def update_company(db, user, cid, name=None, active=None, add_brand=None, remove_brand=None):
    c = _company(db, cid)
    try:
        if name is not None:
            n = _clean(name)
            if not n: raise ErpError("Enter the company name")
            if db.execute("SELECT 1 FROM company WHERE name=? AND id<>?", (n, c["id"])).fetchone(): raise ErpError(f"{n} is already in the list")
            db.execute("UPDATE company SET name=? WHERE id=?", (n, c["id"]))
        if active is not None:
            db.execute("UPDATE company SET active=? WHERE id=?", (1 if active else 0, c["id"]))
        if add_brand and _clean(add_brand):
            _brand_canon(db, c["id"], add_brand)
        if remove_brand:
            db.execute("DELETE FROM company_brand WHERE company_id=? AND brand=?", (c["id"], _clean(remove_brand, 60)))
        audit(db, user, "company.edit", c["name"]); db.commit()
    except Exception:
        db.rollback(); raise
    return {"ok": True}


def set_items(db, user, rows):
    """Company, brand (for reports), packing, and unit / weight (only while the item has no stock entries) of one or more items.
    A field left out of a row is not changed."""
    n = 0
    try:
        for r in rows or []:
            it = I._item(db, int(r.get("item_id") or 0))
            cid = it["company_id"]
            if "company_id" in r:
                cid = int(r["company_id"] or 0) or None
                if cid and cid != it["company_id"] and not _company(db, cid)["active"]:
                    raise ErpError("That company is closed")
            rb = _clean(r["brand"], 60) if "brand" in r else (it["rep_brand"] or "")
            pk = norm_packing(r["packing"]) if "packing" in r else (it["packing"] or "")
            unit, w = it["unit"], it["weight_kg"] or 0
            if "unit" in r and (r["unit"] or "") != unit:
                if r["unit"] not in UNITS: raise ErpError("Unit must be one of: " + ", ".join(UNITS))
                unit = r["unit"]
            if "weight_kg" in r and r["weight_kg"] not in (None, ""):
                w = float(r["weight_kg"])
                if w < 0: raise ErpError("Weight cannot be negative")
                w = int(w) if w == int(w) else w
            if (unit, w) != (it["unit"], it["weight_kg"] or 0) and db.execute("SELECT 1 FROM stock_move WHERE item_id=? LIMIT 1", (it["id"],)).fetchone():
                raise ErpError(f"{it['name']} already has stock entries, so its unit and weight cannot change")
            if cid and (rb or it["brand"]):
                found = db.execute("SELECT brand FROM company_brand WHERE company_id=? AND brand=?", (cid, rb or it["brand"])).fetchone()
                rb = found[0] if found else (_brand_canon(db, cid, rb) if rb else "")
            if (cid, rb, pk, unit, w) != (it["company_id"], it["rep_brand"] or "", it["packing"] or "", it["unit"], it["weight_kg"] or 0):
                db.execute("UPDATE item SET company_id=?, rep_brand=?, packing=?, unit=?, weight_kg=? WHERE id=?", (cid, rb, pk, unit, w, it["id"]))
                n += 1
        if n:
            audit(db, user, "item.company", f"{n} item(s)")
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"changed": n}


def assign_groups(db, user, groups):
    """v12n: put groups of products that have no company yet under a company, making the company when it is new.
    groups = [{company: name, brand: optional brand for reports, item_ids: [...]}]. Products that already have a company are left as they are."""
    if not isinstance(groups, list) or not groups:
        raise ErpError("Tick a group and type its company first")
    if len(groups) > 2000:
        raise ErpError("Too many groups at once")
    made, changed, skipped, used = [], 0, 0, set()
    try:
        for g in groups:
            if not isinstance(g, dict):
                raise ErpError("Wrong data")
            name = _clean(g.get("company"))
            ids = g.get("item_ids") or []
            if not isinstance(ids, list):
                raise ErpError("Wrong data")
            try:
                ids = sorted({int(x) for x in ids})
            except (TypeError, ValueError):
                raise ErpError("Wrong data")
            if not ids:
                continue
            if not name:
                raise ErpError("Type the company for every ticked group")
            c = db.execute("SELECT * FROM company WHERE name=?", (name,)).fetchone()
            if c and not c["active"]:
                raise ErpError(f"{c['name']} is closed. Open it again first (Companies and products).")
            if c:
                cid = c["id"]
            else:
                cid = db.execute("INSERT INTO company(name,created_by) VALUES(?,?)", (name, user)).lastrowid
                made.append(name)
            used.add(cid)
            rb = _brand_canon(db, cid, g.get("brand")) if _clean(g.get("brand"), 60) else ""
            for k in range(0, len(ids), 400):
                part = ids[k:k + 400]
                q = ",".join("?" * len(part))
                n = db.execute(f"UPDATE item SET company_id=?, rep_brand=CASE WHEN ?<>'' THEN ? ELSE rep_brand END "
                               f"WHERE id IN ({q}) AND (company_id IS NULL OR company_id=0)", [cid, rb, rb] + part).rowcount
                changed += n
                skipped += len(part) - n
        if changed or made:
            audit(db, user, "company.assign", f"{changed} item(s) under {len(used)} company(ies)" + (f"; new: {', '.join(made)}" if made else ""))
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"changed": changed, "skipped": skipped, "made": made, "companies": len(used)}


def item_brand(it):
    return (it["rep_brand"] or it["brand"] or "").strip()


def items_version(db):
    """Changes whenever anything in the items list changes (names, prices, barcodes, company, stock).
    v15d: read from the items counter (moved by every change of an item, barcode or company) and a sum of the stock moves,
    not by reading all 16,000 items on every screen (that took up to a second each time)."""
    import hashlib
    s = db.execute("SELECT COUNT(*), COALESCE(MAX(id),0), COALESCE(SUM(qty),0), COALESCE(SUM(qty * (item_id % 997 + 1)),0) FROM stock_move").fetchone()
    try:
        n = db.execute("SELECT n FROM live_stamp WHERE k='items'").fetchone()
        trig = db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name IN ('live_item_insert','live_item_update','live_item_delete',"
                          "'live_company_update')").fetchone()[0]
    except Exception:
        n, trig = None, 0
    if n is not None and trig == 4:
        i = db.execute("SELECT COUNT(*), COALESCE(MAX(id),0) FROM item").fetchone()
        return hashlib.md5(repr(("v15d", n[0], tuple(i), tuple(s))).encode()).hexdigest()
    h = hashlib.md5()
    for r in db.execute("SELECT * FROM item ORDER BY id"):
        h.update(repr(tuple(r)).encode())
    s = db.execute("SELECT COUNT(*), COALESCE(MAX(id),0), COALESCE(SUM(qty),0) FROM stock_move").fetchone()
    h.update(repr(tuple(s)).encode())
    return h.hexdigest()


def import_items(db, user, rows):
    """Bulk add products: rows of [name, barcode, unit, weight_kg, packing, company, brand on the label, brand for reports, category].
    A row whose barcode (or name + brand + unit + weight) is already there is skipped, so the same file can be sent again."""
    comp = {r[1].lower(): r[0] for r in db.execute("SELECT id, name FROM company")}
    have_bc = {r[0] for r in db.execute("SELECT barcode FROM item WHERE COALESCE(barcode,'')<>''")}
    have = {(r[0].lower(), (r[1] or "").lower(), r[2], float(r[3] or 0)) for r in db.execute("SELECT name, brand, unit, weight_kg FROM item")}
    added = skipped = 0
    try:
        for row in rows or []:
            name, bc, unit, w, pk, cname, brand, rb, cat = (list(row) + [None] * 9)[:9]
            name = _clean(name, 120); bc = str(bc or "").strip()[:40]; brand = _clean(brand, 60); rb = _clean(rb, 60)
            if not name:
                continue
            unit = unit if unit in UNITS else "piece"
            w = float(w or 0); w = int(w) if w == int(w) else w
            cat = cat if cat in ("Goods", "Bardana", "Material") else "Goods"
            key = (name.lower(), brand.lower(), unit, float(w))
            if (bc and bc in have_bc) or (not bc and key in have):
                skipped += 1; continue
            cid = comp.get((cname or "").lower()) if cname else None
            if cname and not cid:
                raise ErpError(f"Company {cname} is not in the list")
            if cid and (rb or brand):
                rb = _brand_canon(db, cid, rb or brand)
            db.execute("INSERT INTO item(name,brand,unit,weight_kg,sale_price,reorder_level,barcode,active,category,company_id,packing,rep_brand) "
                       "VALUES(?,?,?,?,0,0,?,1,?,?,?,?)", (name, brand, unit, w, bc, cat, cid, norm_packing(pk) if pk else suggest_packing(name, unit, w), rb))
            if bc: have_bc.add(bc)
            have.add(key); added += 1
        audit(db, user, "item.import", f"{added} added, {skipped} already there")
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"added": added, "skipped": skipped}


# ---------------- import product / vendor / customer (ledger) lists from Excel ----------------
def read_sheet(data):
    """Rows (lists of text) of the first sheet of an .xlsx file, or of a CSV file. Needs no extra library."""
    import io
    if not data:
        raise ErpError("Choose a file first")
    if data[:2] != b"PK":
        import csv
        txt = data.decode("utf-8-sig", errors="replace")
        return [[c.strip() for c in r] for r in csv.reader(io.StringIO(txt))]
    import zipfile
    import xml.etree.ElementTree as ET
    M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ErpError("This is not an Excel (.xlsx) or CSV file")
    names = z.namelist()
    shared = []
    if "xl/sharedStrings.xml" in names:
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(M + "si"):
            shared.append("".join(t.text or "" for t in si.iter(M + "t")))
    sheet = "xl/worksheets/sheet1.xml"
    try:
        R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        rid = ET.fromstring(z.read("xl/workbook.xml")).find(M + "sheets").find(M + "sheet").get(R)
        for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")):
            if r.get("Id") == rid:
                t = r.get("Target")
                sheet = t[1:] if t.startswith("/") else "xl/" + t
    except Exception:
        pass
    if sheet not in names:
        sheet = sorted(n for n in names if n.startswith("xl/worksheets/sheet"))[0]
    rows = []
    for row in ET.fromstring(z.read(sheet)).iter(M + "row"):
        vals = {}
        for c in row.findall(M + "c"):
            col = 0
            for ch in c.get("r") or "":
                if ch.isalpha():
                    col = col * 26 + ord(ch.upper()) - 64
            t, v = c.get("t"), c.find(M + "v")
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter(M + "t"))
            elif v is not None and v.text is not None:
                val = v.text
                if t not in ("str", "b", "e"):
                    try:
                        f = float(val)
                        if f == int(f) and abs(f) < 1e16:
                            val = str(int(f))
                    except ValueError:
                        pass
            else:
                val = ""
            vals[col - 1 if col else len(vals)] = val.strip()
        if vals:
            rows.append([vals.get(i, "") for i in range(max(vals) + 1)])
    return rows


def _header(rows, *need):
    for n, r in enumerate(rows[:10]):
        h = [str(x or "").strip().upper().replace(" ", "_") for x in r]
        if any(x in h for x in need):
            return n, h
    raise ErpError("The first row must have the column names (" + " or ".join(need) + ")")


def _ci(h, *names):
    for n in names:
        if n in h:
            return h.index(n)
    return None


def _cell(r, i):
    return str(r[i]).strip() if i is not None and i < len(r) and r[i] is not None else ""


_FLOUR = re.compile(r"\b(ATTA|AATA|ATA|MAIDA|MAIDHA|SUJI|SOOJI|CHOKER|CHOKAR|BAJRA|FLOUR)\b")
_LOOSE = re.compile(r"\b(RICE|SUGAR|WHEAT|DAAL|DAL|DALL|CHANA|CHANNA|BESAN|MASOOR|MOONG|MASH|LOBIA|LOBIYA|RAJMA|DHANIA|AJWAIN|KALONJI|SAUNF|ZEERA|ZIRA|"
                    r"JEERA|MIRCH|HALDI|METHI|ANJEER|BADAM|KISHMISH|CHUWARA|KHOPRA|KOPRA|PISTA|AKHROT|SABUDANA)\b")
_NOT_LOOSE = re.compile(r"BISCUIT|PAPAD|PLATE|DISH|SPOON|STRAINER|INCH|SPEAKER|CANDY|TOF+EE|BALLS?\b|DELIGHT|PACK|\bBOX|GIFT|PHAKKI|H/R|\bROLL?\b|"
                        r"SLICE|COOKIE|CHOCO|NOODLE|SAUCE|MASALA|^(?:LU|PF|PEEK|H\.P|HOME PRIDE|DL)\b")
_KG = re.compile(r"(?<![A-Z0-9.\-])(\d+(?:\.\d+)?)\s*KGS?(?![A-Z0-9])")


def unit_guess(name):
    """bag + weight for flour bags of 10 kg and more (and anything of 20 kg and more), kg for loose goods with no size, else piece."""
    s = (name or "").upper()
    m = _KG.search(s)
    if m:
        kg = float(m.group(1)); kg = int(kg) if kg == int(kg) else kg
        return ("bag", kg) if (kg >= 10 and _FLOUR.search(s)) or kg >= 20 else ("piece", 0)
    if not suggest_packing(name) and _LOOSE.search(s) and not _NOT_LOOSE.search(s):
        return "kg", 1
    return "piece", 0


def plan_products(rows):
    hn, h = _header(rows, "ITEM_FULL_NAME", "NAME", "ITEM_NAME", "PRODUCT")
    ni = _ci(h, "ITEM_FULL_NAME", "NAME", "ITEM_NAME", "PRODUCT"); ci = _ci(h, "ITEM_CODE", "BARCODE", "CODE")
    bi = _ci(h, "ITEM_BRAND", "BRAND"); pi = _ci(h, "SALE_PRICE", "RETAIL_PRICE_P", "PRICE")
    out, notes, seen_bc, seen_nm, twice = [], [], {}, {}, 0
    for r in rows[hn + 1:]:
        name = _clean(_cell(r, ni), 120); bc = _cell(r, ci).rstrip(".").strip()[:40]
        if not name:
            continue
        k = name.upper()
        if k in seen_nm:
            j = out[seen_nm[k]]
            if bc and not j[1] and bc not in seen_bc:
                j[1] = bc; seen_bc[bc] = name
            elif bc and bc != j[1]:
                notes.append(f"{name}: in the list twice. Barcode {bc} not used (kept {j[1] or 'none'})")
            else:
                twice += 1
            continue
        if bc and bc in seen_bc:
            notes.append(f"{name}: barcode {bc} already belongs to {seen_bc[bc]}, so this one is added without a barcode"); bc = ""
        unit, w = unit_guess(name)
        kb = known_brand(name)
        try:
            price = float(_cell(r, pi) or 0)
        except ValueError:
            price = 0
        out.append([name, bc, unit, w, "", kb[0] if kb else None, _clean(_cell(r, bi), 60), kb[1] if kb else "", "Goods", price])
        seen_nm[k] = len(out) - 1
        if bc:
            seen_bc[bc] = name
    return out, notes, twice


def _route_call(ctx, method, path, body):
    """Run one of the ERP's own entries (e.g. new party, new account) so it is saved exactly as from its screen."""
    for mt, rx, perm, fn, appr, lab in _G["ROUTES"]:
        m = rx.match(path)
        if mt == method and m:
            c2 = dict(ctx); c2.update(m=m, body=body, q={}, raw=b"")
            return fn(c2)
    raise ErpError("Entry not found: " + path)


LEDGER_GROUPS = {"CURRENT ASSETS": "none", "CASH AT BANK": "bank", "BANK": "bank", "BANKS": "bank", "CASH IN HAND": "none", "BAD DEBITS": "baddebt",
                 "BAD DEBTS": "baddebt", "LOAN ACCOUNT": "loan", "LOANS": "loan", "RECEIVABLE": "customer", "RECEIVABLES": "customer", "CUSTOMERS": "customer",
                 "FIX ASSETS": "asset", "FIXED ASSETS": "asset", "STAF SALARY ACCOUNT": "staff", "STAFF SALARY ACCOUNT": "staff", "STAFF": "staff",
                 "EXPENSES": "expense", "EXPENSE": "expense", "TRANSPORTER EXPENCES": "transport", "TRANSPORTER EXPENSES": "transport", "TRANSPORT": "transport",
                 "PAIDUP CAPITAL": "capital", "PAID UP CAPITAL": "capital", "CAPITAL": "capital", "VENDORS": "supplier", "SUPPLIERS": "supplier", "PAYABLE": "supplier"}
EXISTING_ACC = {"BANK CHARGES": "5900", "RENT SHOP": "5400", "CASH IN HAND": "1100"}
ACC_RANGES = {"bank": ("1200", "asset", 1211, 1299), "loan": ("1000", "asset", 1501, 1549), "asset": ("1000", "asset", 1601, 1699),
              "staff": (None, "liability", 0, 0), "expense": ("5000", "expense", 5701, 5799), "capital": ("3000", "equity", 3101, 3199)}
GROUP_TEXT = {"customer": "customers", "baddebt": "customers (bad debts)", "supplier": "vendors", "vehicle": "vehicles", "bank": "bank accounts",
              "loan": "loan accounts", "asset": "fixed asset accounts", "staff": "staff salary accounts", "expense": "expense accounts", "capital": "capital accounts"}


def _phone(p):
    p = re.sub(r"[^0-9+]", "", str(p or ""))
    return "0" + p if len(p) == 10 and p.startswith("3") else p


def plan_parties(rows, default="customer"):
    """[(group, name, phone, city)] from a vendor list, a customer list, or a whole ledger list with group rows (RECEIVABLE, CASH AT BANK ...)."""
    hn, h = _header(rows, "NAME")
    ni = _ci(h, "NAME"); pi = _ci(h, "PHONE_NUMBER", "MOBILE_PHONE", "PHONE", "MOBILE"); ci = _ci(h, "CITY")
    data = [r for r in rows[hn + 1:]]
    out, grp, seen = [], default, set()
    for i, r in enumerate(data):
        name = _clean(_cell(r, ni))
        if not name or name.upper() == "DUMMY":
            continue
        key = name.upper()
        if key in LEDGER_GROUPS:
            grp = default if LEDGER_GROUPS[key] == "none" else LEDGER_GROUPS[key]
            if key == "CASH IN HAND":
                grp = "none"
            continue
        if grp == "none":
            continue
        g = grp
        if g == "transport":
            g = "vehicle" if re.match(r"(GADI|GAADI|VEHICLE|TRUCK|MAZDA|SHEHZORE)\b", key) else "expense"
        if (g, key) in seen:
            continue
        seen.add((g, key))
        out.append((g, name, _phone(_cell(r, pi)), _clean(_cell(r, ci), 40)))
    return out


def import_parties(db, ctx, plan, dry=False):
    have_p = {r[0].upper() for r in db.execute("SELECT name FROM party")}
    have_a = {r[0].upper(): r[1] for r in db.execute("SELECT name, code FROM account WHERE party_id IS NULL")}
    used = {r[0] for r in db.execute("SELECT code FROM account")}
    res = {"added": {}, "already": 0, "existing_accounts": [], "errors": []}
    staff_group = None
    for g, name, phone, city in plan:
        key = name.upper()
        try:
            if g in ("customer", "baddebt", "supplier", "vehicle"):
                if key in have_p:
                    res["already"] += 1; continue
                if not dry:
                    _route_call(ctx, "POST", "/api/parties", {"name": name, "kind": {"supplier": "supplier", "vehicle": "transporter"}.get(g, "customer"),
                                                               "phone": phone, "city": "BAD DEBTS" if g == "baddebt" else city, "credit_days": 0, "credit_limit": 0,
                                                               "opening_balance": 0, "side": "", "opening_date": _today()})
                have_p.add(key)
            else:
                if key in EXISTING_ACC:
                    res["existing_accounts"].append(f"{name} -> already in the chart of accounts ({EXISTING_ACC[key]})"); continue
                if key in have_a:
                    res["already"] += 1; continue
                if g == "staff":
                    if not staff_group:
                        r0 = db.execute("SELECT code FROM account WHERE is_group=1 AND name='Staff Salary Accounts'").fetchone()
                        if r0:
                            staff_group = r0[0]
                        else:
                            staff_group = next(str(c) for c in range(2400, 2900, 100) if str(c) not in used)
                            used.add(staff_group)
                            if not dry:
                                _route_call(ctx, "POST", "/api/accounts", {"code": staff_group, "name": "Staff Salary Accounts", "type": "liability",
                                                                           "parent_code": "2000", "is_group": 1})
                    parent, typ, lo, hi = staff_group, "liability", int(staff_group) + 1, int(staff_group) + 99
                else:
                    parent, typ, lo, hi = ACC_RANGES[g]
                code = next((str(c) for c in range(lo, hi + 1) if str(c) not in used), None)
                if not code:
                    raise ErpError("no free account code")
                used.add(code)
                if not dry:
                    _route_call(ctx, "POST", "/api/accounts", {"code": code, "name": name, "type": typ, "parent_code": parent, "is_group": 0})
                have_a[key] = code
            res["added"][GROUP_TEXT[g]] = res["added"].get(GROUP_TEXT[g], 0) + 1
        except Exception as ex:
            res["errors"].append(f"{name}: {ex}")
    return res


def api_import_list(ctx):
    kind = ctx["m"].group(1)
    dry = _q(ctx, "dry") == "1"
    db = _db()
    rows = read_sheet(ctx.get("raw") or b"")
    if kind == "products":
        out, notes, twice = plan_products(rows)
        units = {}
        for r in out:
            units[r[2]] = units.get(r[2], 0) + 1
        comp = {}
        for r in out:
            if r[5]:
                comp[r[5]] = comp.get(r[5], 0) + 1
        have_bc = {r[0] for r in db.execute("SELECT barcode FROM item WHERE COALESCE(barcode,'')<>''")}
        res = {"kind": kind, "dry": dry, "rows": len(out), "twice": twice, "notes": notes[:300], "notes_count": len(notes), "units": units, "companies": comp,
               "with_barcode": sum(1 for r in out if r[1]), "already": sum(1 for r in out if r[1] and r[1] in have_bc),
               "with_packing": sum(1 for r in out if suggest_packing(r[0], r[2], r[3]))}
        if not dry:
            res.update(import_items(db, _user(ctx), out))
        return res
    plan = plan_parties(rows, "supplier" if kind == "vendors" else "customer")
    res = import_parties(db, ctx, plan, dry)
    res.update(kind=kind, dry=dry, rows=len(plan))
    if not dry:
        audit(db, _user(ctx), "import." + kind, f"{sum(res['added'].values())} added"); db.commit()
    return res


# ---------------- purchase report and sale report (date, party, company, brand, packing) ----------------
SIDES = {"purchase": (("PI", "PB"), ("PR",)), "sale": (("SI", "MS"), ("SR",))}
GROUPS = ("bill", "line", "item", "party", "company", "brand", "packing", "date", "month")


def report(db, side="purchase", frm=None, to=None, party_id=None, company_id=None, brand=None, packing=None, item_id=None, category=None,
           show="in", group="bill"):
    if side not in SIDES:
        raise ErpError("Unknown report")
    ins, backs = SIDES[side]
    show = show if show in ("in", "back", "net") else "in"
    group = group if group in GROUPS else "bill"
    types = ins if show == "in" else backs if show == "back" else ins + backs
    to = acct._date(to or _today()); frm = acct._date(frm or to[:8] + "01")
    q = ("SELECT i.id inv, i.doc_type, i.number, i.doc_date, i.party_id, p.name party, COALESCE(i.pi_v,0) pi_v, COALESCE(i.vendor_inv,'') vinv, "
         "l.id lid, l.item_id, l.qty, l.rate, COALESCE(l.amount,0) amount, COALESCE(l.net,0) net, COALESCE(l.gross,0) gross, COALESCE(l.disc,0) disc, "
         "COALESCE(l.spd,0) spd, COALESCE(l.gst,0) gst, COALESCE(l.fed,0) fed, COALESCE(l.adv_tax,0) adv, it.name, it.brand, COALESCE(it.rep_brand,'') rep_brand, "
         "it.unit, COALESCE(it.weight_kg,0) weight_kg, COALESCE(it.packing,'') packing, it.company_id, c.name company, it.barcode "
         "FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id JOIN item it ON it.id=l.item_id LEFT JOIN party p ON p.id=i.party_id "
         "LEFT JOIN company c ON c.id=it.company_id WHERE i.status='posted' AND i.doc_type IN (%s) AND i.doc_date BETWEEN ? AND ?" % ",".join("?" * len(types)))
    a = list(types) + [frm, to]
    if party_id:
        q += " AND i.party_id=?"; a.append(int(party_id))
    if company_id == "none":
        q += " AND (it.company_id IS NULL OR it.company_id=0)"
    elif company_id:
        q += " AND it.company_id=?"; a.append(int(company_id))
    if packing == "none":
        q += " AND COALESCE(it.packing,'')=''"
    elif packing:
        q += " AND it.packing=?"; a.append(norm_packing(packing))
    if item_id:
        q += " AND l.item_id=?"; a.append(int(item_id))
    if category:
        q += " AND it.category=?"; a.append(category)
    bf = (brand or "").strip().lower()
    walk = "Walk-in / counter" if side == "sale" else "-"
    agg, order = {}, []
    tot = {"bills": set(), "lines": 0, "qty": 0, "kg": 0, "gross": 0, "disc": 0, "tax": 0, "adv": 0, "net": 0}
    for r in db.execute(q + " ORDER BY i.doc_date, i.id, l.id", a):
        br = item_brand(r)
        if bf and (br.lower() != bf if bf != "none" else br):
            continue
        sg = -1 if (show == "net" and r["doc_type"] in backs) else 1
        gross = r["gross"] if (r["pi_v"] and r["gross"]) else r["amount"]
        v = {"qty": sg * r["qty"], "kg": sg * r["qty"] * r["weight_kg"], "gross": sg * gross, "disc": sg * (r["disc"] + r["spd"] + r["amount"] - r["net"]),
             "tax": sg * (r["gst"] + r["fed"]), "adv": sg * r["adv"], "net": sg * (r["net"] + r["adv"])}
        doc = ("Return" if r["doc_type"] in backs else ("Purchase" if side == "purchase" else "Sale"))
        item = I._label(r) + f" ({r['unit']})"
        if group == "line":
            k = r["lid"]; head = {"date": r["doc_date"], "number": r["number"], "doc": doc, "party": r["party"] or walk, "vendor_inv": r["vinv"], "item": item,
                                  "barcode": r["barcode"] or "", "company": r["company"] or "", "brand": br, "packing": r["packing"], "rate": rs(r["rate"])}
        elif group == "bill":
            k = r["inv"]; head = {"date": r["doc_date"], "number": r["number"], "doc": doc, "party": r["party"] or walk, "vendor_inv": r["vinv"]}
        elif group == "item":
            k = r["item_id"]; head = {"item": item, "barcode": r["barcode"] or "", "company": r["company"] or "", "brand": br, "packing": r["packing"]}
        elif group == "party":
            k = r["party_id"] or 0; head = {"party": r["party"] or walk}
        elif group == "company":
            k = r["company_id"] or 0; head = {"company": r["company"] or "(No company)"}
        elif group == "brand":
            k = (r["company"] or "", br.lower()); head = {"brand": br or "(No brand)", "company": r["company"] or ""}
        elif group == "packing":
            k = r["packing"]; head = {"packing": r["packing"] or "(Not set)"}
        elif group == "date":
            k = r["doc_date"]; head = {"date": r["doc_date"]}
        else:
            k = r["doc_date"][:7]; head = {"month": r["doc_date"][:7]}
        if k not in agg:
            agg[k] = dict(head, _bills=set(), lines=0, qty=0, kg=0, gross=0, disc=0, tax=0, adv=0, net=0); order.append(k)
        g = agg[k]; g["_bills"].add(r["inv"]); g["lines"] += 1; tot["bills"].add(r["inv"]); tot["lines"] += 1
        for f, x in v.items():
            g[f] += x; tot[f] += x
    rows = []
    for k in order:
        g = agg[k]
        out = {f: g[f] for f in g if not f.startswith("_") and f not in ("qty", "kg", "gross", "disc", "tax", "adv", "net")}
        out.update({"bills": len(g["_bills"]), "qty": qn(g["qty"]), "kg": round(g["kg"] / 1000, 3), "gross": rs(g["gross"]), "disc": rs(g["disc"]),
                    "tax": rs(g["tax"]), "adv": rs(g["adv"]), "net": rs(g["net"])})
        if group == "item":
            out["avg_rate"] = round(g["gross"] / 100 * 1000 / g["qty"], 2) if g["qty"] else 0
            out["avg_net"] = round(g["net"] / 100 * 1000 / g["qty"], 2) if g["qty"] else 0
        rows.append(out)
    if group in ("item", "party", "company", "brand", "packing"):
        rows.sort(key=lambda x: -x["net"])
    total = {"bills": len(tot["bills"]), "lines": tot["lines"], "qty": qn(tot["qty"]), "kg": round(tot["kg"] / 1000, 3), "gross": rs(tot["gross"]),
             "disc": rs(tot["disc"]), "tax": rs(tot["tax"]), "adv": rs(tot["adv"]), "net": rs(tot["net"])}
    return {"side": side, "show": show, "group": group, "from": frm, "to": to, "rows": rows, "total": total}


# ---------------- fresh start (used once by apply_v11b.py; not a web page) ----------------
FS_KEEP = {"setting", "settings", "godown", "company", "company_brand", "account", "sqlite_sequence", "sqlite_stat1",
           "sync_local", "sync_log", "sync_conflict"}
FS_KEEP_WORDS = ("user", "session", "token", "login", "role", "perm")
FS_NAMED = {"party", "item", "invoice", "invoice_line", "journal", "audit", "grn", "grn_line", "chalan", "chalan_line", "contract", "contract_line",
            "trip", "trip_line", "freight", "price_history", "purchase_order", "po_line", "vehicle_fare", "vehicle_trip_fare", "pdc", "stock_move"}
FS_WORDS = ("approv", "pending", "queue", "audit", "journal", "voucher", "pos_", "counter_sale", "cash_close", "closing")
FS_REF = {"item_id", "party_id", "journal_id", "invoice_id", "trip_id", "grn_id", "chalan_id", "contract_id", "doc_id", "vehicle_id", "mill_id",
          "customer_id", "supplier_id", "vendor_id", "po_id", "voucher_id", "pdc_id", "ref_id"}


def fresh_plan(db):
    plan = []
    for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
        n = t.lower()
        cols = {r[1].lower() for r in db.execute(f'PRAGMA table_info("{t}")')}
        cnt = db.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        if n in FS_KEEP or any(w in n for w in FS_KEEP_WORDS):
            act = "keep"
        elif n in FS_NAMED or any(w in n for w in FS_WORDS) or (cols & FS_REF):
            act = "empty"
        else:
            act = "keep (check)"
        plan.append((t, cnt, act))
    return plan


def fresh_start(db):
    """Delete every bill, voucher, stock entry, trip, item, customer, vendor and vehicle. Logins, settings, godowns and the
    chart of accounts (without the party accounts) stay."""
    plan = fresh_plan(db)
    done = []
    try:
        for t, cnt, act in plan:
            if act == "empty":
                db.execute(f'DELETE FROM "{t}"'); done.append(t)
        db.execute("DELETE FROM account WHERE party_id IS NOT NULL")
        db.execute("DELETE FROM godown WHERE active=0")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='sqlite_sequence'").fetchone():
            db.executemany("DELETE FROM sqlite_sequence WHERE name=?", [(t,) for t in done])
        db.commit()
    except Exception:
        db.rollback(); raise
    return plan


# ---------------- routes ----------------
def _wrap(method, pattern, make):
    R = _G["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if mt == method and rx.pattern == "^" + pattern + "$":
            R[i] = (mt, rx, perm, make(fn), appr, lab)
            return True
    sys.stderr.write("v11: route not found %s %s\n" % (method, pattern))
    return False


def _inv_wrap(fn):
    def w(ctx):
        b = ctx["body"] or {}
        t = b.get("type"); vid = b.get("vehicle_id")
        po = b.get("po_id") if t == "PI" and not b.get("grn_ids") else None
        if po:
            po_check(_db(), po, b.get("party_id"), b.get("lines") or [])
        use = bool(vid) and t in ("PI", "SI") and not b.get("grn_ids") and not b.get("chalan_ids")
        if use:
            fare_check(_db(), int(vid), "in" if t == "PI" else "out", b.get("lines") or [])
        res = fn(ctx)
        if po and isinstance(res, dict) and res.get("id") and not res.get("pending"):
            db = _db()
            db.execute("UPDATE invoice SET po_id=? WHERE id=?", (int(po), res["id"]))
            db.commit()
            p = _po(db, int(po))
            res["po"] = p["number"]; res["po_status"] = po_status(db, p)
        if use and isinstance(res, dict) and res.get("id") and not res.get("pending"):
            f = post_fare_invoice(_db(), _user(ctx), res["id"], int(vid), b.get("fare_payer") or "us")
            res["fare"] = f["amount"] if f else 0
        return res
    return w


def _grn_wrap(fn):
    def w(ctx):
        b = ctx["body"] or {}
        vid = b.get("vehicle_id")
        if vid:
            fare_check(_db(), int(vid), "in", b.get("lines") or [])
        res = fn(ctx)
        if vid and isinstance(res, dict) and res.get("id") and not res.get("pending"):
            f = post_fare_grn(_db(), _user(ctx), res["id"], int(vid))
            res["fare"] = f["amount"] if f else 0
        return res
    return w


def _trip_sync_wrap(fn):
    def w(ctx):
        sync_trip_freight(_db(), int(ctx["m"].group(1)))
        return fn(ctx)
    return w


def api_po_list(ctx):
    return list_pos(_db(), _q(ctx, "status"), _q(ctx, "party_id"), _q(ctx, "from"), _q(ctx, "to"))


def api_po_get(ctx):
    return get_po(_db(), int(ctx["m"].group(1)))


def api_po_new(ctx):
    b = ctx["body"]
    return create_po(_db(), _user(ctx), b.get("date"), b.get("party_id"), b.get("lines") or [], b.get("godown_id"), b.get("deliver_by", ""), b.get("note", ""))


def api_po_state(ctx):
    return set_po_state(_db(), _user(ctx), int(ctx["m"].group(1)), ctx["m"].group(2))


def api_po_grn(ctx):
    b = ctx["body"]
    return grn_from_po(_db(), _user(ctx), int(ctx["m"].group(1)), b.get("date"), b.get("godown_id"), b.get("lines") or [], b.get("vehicle_id") or None,
                       b.get("vehicle", ""), b.get("driver", ""), b.get("bilty", ""), b.get("note", ""))


def print_po_route(ctx):
    ctx["ctype"] = "text/html; charset=utf-8"
    return print_po(_db(), int(ctx["m"].group(1)), _q(ctx, "print") == "1")


def api_fares(ctx):
    return fares(_db(), _q(ctx, "vehicle_id", 0))


def api_fares_set(ctx):
    b = ctx["body"]
    return set_fares(_db(), _user(ctx), b.get("vehicle_id") or 0, b.get("trip_rate50"), b.get("rates") or [], {"in": b.get("kg_in50"), "out": b.get("kg_out50")})


def api_trip_fare(ctx):
    r = trip_rate(_db(), _q(ctx, "vehicle_id", 0))
    return {"rate50": rs(r) if r is not None else None}


def api_tp(ctx):
    return tp_analysis(_db(), _q(ctx, "item_id"), _q(ctx, "from"), _q(ctx, "to"))


def _wrap_path(method, path, make):
    """Wrap the route that answers this exact path (the first match, as the server picks it)."""
    R = _G["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if mt == method and rx.match(path):
            R[i] = (mt, rx, perm, make(fn), appr, lab)
            return True
    sys.stderr.write("v11: route not found %s %s\n" % (method, path))
    return False


_ICACHE = {}


def _items_get_wrap(fn):
    def w(ctx):
        db = _db()
        plain = not any(ctx["q"].values()) if ctx.get("q") else True
        ver = items_version(db) if plain else None
        if plain and _ICACHE.get("v") == ver:
            return _ICACHE["data"]
        res = fn(ctx)
        if isinstance(res, list):
            info = {r[0]: r[1:] for r in db.execute("SELECT it.id, it.company_id, COALESCE(c.name,''), COALESCE(it.packing,''), COALESCE(it.rep_brand,''), "
                                                     "COALESCE(it.brand,'') FROM item it LEFT JOIN company c ON c.id=it.company_id")}
            for x in res:
                if isinstance(x, dict) and x.get("id") in info:
                    cid, cn, pk, rb, b = info[x["id"]]
                    x["company_id"] = cid; x["company"] = cn; x["packing"] = pk; x["rbrand"] = (rb or b).strip()
            if plain:
                _ICACHE.clear(); _ICACHE.update(v=ver, data=res)
        return res
    return w


def _items_new_wrap(fn):
    def w(ctx):
        b = ctx["body"] or {}
        db = _db()
        cid = int(b.get("company_id") or 0) or None
        if cid and not _company(db, cid)["active"]:
            raise ErpError("That company is closed")
        before = db.execute("SELECT COALESCE(MAX(id),0) FROM item").fetchone()[0]
        res = fn(ctx)
        if isinstance(res, dict) and res.get("pending"):
            return res
        iid = res.get("id") if isinstance(res, dict) else None
        if not iid or iid <= before:
            r = db.execute("SELECT id FROM item WHERE id>? ORDER BY id DESC LIMIT 1", (before,)).fetchone()
            iid = r[0] if r else None
        if iid:
            it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
            pk = b.get("packing")
            set_items(db, _user(ctx), [{"item_id": iid, "company_id": cid, "brand": b.get("rep_brand") or b.get("brand") or "",
                                        "packing": pk if pk not in (None, "") else suggest_packing(it["name"], it["unit"], it["weight_kg"])}])
        return res
    return w


def api_items_version(ctx):
    return {"v": items_version(_db())}


def api_companies(ctx):
    return companies(_db())


def api_company_new(ctx):
    b = ctx["body"]
    return add_company(_db(), _user(ctx), b.get("name"), b.get("brands") or [])


def api_company_edit(ctx):
    b = ctx["body"]
    return update_company(_db(), _user(ctx), int(ctx["m"].group(1)), b.get("name"), b.get("active"), b.get("add_brand"), b.get("remove_brand"))


def api_item_company(ctx):
    return set_items(_db(), _user(ctx), (ctx["body"] or {}).get("items") or [])


def api_company_assign(ctx):
    return assign_groups(_db(), _user(ctx), (ctx["body"] or {}).get("groups"))


def api_import_items(ctx):
    return import_items(_db(), _user(ctx), (ctx["body"] or {}).get("rows") or [])


def _report(side):
    def w(ctx):
        return report(_db(), side, _q(ctx, "from"), _q(ctx, "to"), _q(ctx, "party_id"), _q(ctx, "company_id"), _q(ctx, "brand"), _q(ctx, "packing"),
                      _q(ctx, "item_id"), _q(ctx, "category"), _q(ctx, "show", "in"), _q(ctx, "group", "bill"))
    return w


def install(g):
    global _G
    if g.get("_v11_installed"):
        return
    _G = g
    ensure(g["DB"])
    roles()
    route = g["route"]
    # wrap existing entries: purchaser / accounts limits on every entry, fares on bills and GRNs, trip freight kept in step
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if mt == "POST" and perm not in (None, "any") and not getattr(fn, "_v11", False):
            R[i] = (mt, rx, perm, _guarded(fn), appr, lab)
    _wrap("POST", "/api/invoices", _inv_wrap)
    _wrap("POST", "/api/grns", _grn_wrap)
    for pat in ("/api/trips/(\\d+)", "/api/trips/(\\d+)/block", "/api/trips/(\\d+)/post"):
        _wrap("GET" if pat == "/api/trips/(\\d+)" else "POST", pat, _trip_sync_wrap)
    TP.create_trip, TP.save_purchase = create_trip, save_purchase
    _orig_void, _orig_cancel = I.void_invoice, I.cancel_grn

    def void_invoice(db, user, invoice_id):
        _orig_void(db, user, invoice_id)
        void_fares(db, user, "invoice_id", invoice_id)

    def cancel_grn(db, user, gid):
        _orig_cancel(db, user, gid)
        void_fares(db, user, "grn_id", gid)
    I.void_invoice, I.cancel_grn = void_invoice, cancel_grn
    # new entries
    from erp.counters import ui_file
    route("GET", "/ui/(v11\\.js)")(ui_file)
    route("GET", "/api/po", "view")(api_po_list)
    route("GET", "/api/po/(\\d+)", "view")(api_po_get)
    route("POST", "/api/po", "purchase")(_guarded(api_po_new))
    route("POST", "/api/po/(\\d+)/(close|cancel|reopen)", "purchase")(_guarded(api_po_state))
    route("POST", "/api/po/(\\d+)/grn", "grn", approve=True, label="GRN against purchase order")(_guarded(api_po_grn))
    route("GET", "/print/po/(\\d+)", "view")(print_po_route)
    route("GET", "/api/fares", "view")(api_fares)
    route("POST", "/api/fares", "rates", approve=True, label="Vehicle fare list")(_guarded(api_fares_set))
    route("GET", "/api/fares/trip", "view")(api_trip_fare)
    route("GET", "/api/purchase/tp", "purchase")(api_tp)
    # companies, brands, packing; purchase / sale report; bulk product import
    _wrap_path("GET", "/api/items", _items_get_wrap)
    _wrap_path("POST", "/api/items", _items_new_wrap)
    route("GET", "/api/items-version", "any")(api_items_version)
    route("GET", "/api/companies", "any")(api_companies)
    route("POST", "/api/companies", "master")(_guarded(api_company_new))
    route("POST", "/api/companies/(\\d+)", "master")(_guarded(api_company_edit))
    route("POST", "/api/item-company", "master")(_guarded(api_item_company))
    route("POST", "/api/companies/assign", "master")(_guarded(api_company_assign))
    route("POST", "/api/v11/import-items", "users")(_guarded(api_import_items))
    route("POST", "/api/v11/import/(products|vendors|ledger)", "users")(_guarded(api_import_list))
    route("GET", "/api/purchase-report", "purchase")(_report("purchase"))
    route("GET", "/api/sale-report", "reports")(_report("sale"))
    g["_v11_installed"] = True
