"""v12m: loose oil (by kg) in storage tanks, and empty tins / gallons (iron kanastar, plastic gallon).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

- Oil items (Olein, Canola, POD, Sarso ...) are kept in kg. A storage tank is a godown with a capacity in litres, so the stock
  of every tank is exact; litres are shown as kg / kg-per-litre (0.92).
- Tins / gallons are items too (stock = the tins we own, value at average cost). Their own ledger keeps how many of OUR tins
  are with each customer or vendor:
    sale bill:      sold with the oil (charged, a line on the bill), exchanged (he gave his empty), given on loan (he brings the
                    empty back later), our empties back, lost (not returned, charged on the bill);
    purchase bill:  our empties came back filled, bought his tins with the oil (a line on the bill), exchanged (we gave our empties
                    and took his filled ones), our empties left with the vendor now;
    tin entry:      empties given to / taken back from a party outside a bill (with a fare when a vehicle carries them).
- Fare of a purchase: Rs 1 a kg of oil + Rs 2 for each tin / gallon carried (going or coming). It goes either to the vehicle
  (the vehicle fare list, as before) or onto the vendor's bill; with oil on the bill it goes into the oil cost.
"""
import re
import sys
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

from .db import ErpError, rs, audit, setting, set_setting, seq_no
from . import acct
from .acct import _date
from . import inventory as I

_G = {}                    # the server's globals: DB is read at call time (an entry waiting for approval is tried on a no-save copy)
X11 = None                 # erp.ext11 (vehicle fares, user ID guard), set at install


def _db():
    return _G["DB"]


DEFAULTS = {"oil.kg_per_l": "0.92", "oil.fare_kg": "100", "oil.fare_tin": "200"}     # fares in paisa
STANDARD_OIL = ("OLEIN OIL", "CANOLA OIL", "POD OIL", "SARSO OIL")
STANDARD_TIN = ("EMPTY KANASTAR (IRON TIN)", "EMPTY GALLON (PLASTIC)")
SIGN = {"given": 1, "back": -1, "lost": -1}
KIND_TEXT = {"given": "given (ours with them)", "back": "empties back", "lost": "lost, charged", "sold": "sold with the oil",
             "bought": "bought with the oil", "exchange": "exchanged"}


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS oil_item(item_id INTEGER PRIMARY KEY, kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS oil_tank(godown_id INTEGER PRIMARY KEY, capacity_l INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS tin_entry(id INTEGER PRIMARY KEY, number TEXT UNIQUE, edate TEXT, party_id INT, note TEXT DEFAULT '', fare INT DEFAULT 0,
  fare_to TEXT DEFAULT '', vehicle_id INT, status TEXT DEFAULT 'posted', created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS tin_move(id INTEGER PRIMARY KEY, mdate TEXT, party_id INT, item_id INT, kind TEXT, qty INT, rate INT DEFAULT 0,
  invoice_id INT, entry_id INT, status TEXT DEFAULT 'posted', note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_tin_move_p ON tin_move(party_id, item_id);
CREATE INDEX IF NOT EXISTS ix_tin_move_i ON tin_move(invoice_id);
CREATE INDEX IF NOT EXISTS ix_tin_move_e ON tin_move(entry_id);
""")
    cols = {r[1] for r in db.execute("PRAGMA table_info(freight)")}
    for c in ("invoice_id", "tin_entry_id"):
        if cols and c not in cols:
            db.execute("ALTER TABLE freight ADD COLUMN %s INT" % c)
    db.commit()


# ---------------------------------------------------------------- small helpers
def _conf(db, k):
    v = setting(db, k, "")
    return v if v not in (None, "") else DEFAULTS[k]


def kg_per_l(db):
    try:
        return Decimal(_conf(db, "oil.kg_per_l"))
    except InvalidOperation:
        return Decimal(DEFAULTS["oil.kg_per_l"])


def _paisa_conf(db, k):
    try:
        return int(Decimal(_conf(db, k)))
    except InvalidOperation:
        return int(DEFAULTS[k])


def _num(v, what):
    if v in (None, ""):
        return Decimal(0)
    try:
        d = Decimal(str(v).strip())
    except (InvalidOperation, ValueError):
        raise ErpError(what + " must be a number")
    if not d.is_finite():
        raise ErpError(what + " must be a number")
    return d


def _whole(v, what):
    d = _num(v, what)
    if d < 0 or d != d.to_integral_value():
        raise ErpError(what + " must be a whole number (0 or more)")
    if d > 1000000:
        raise ErpError(what + " is too big")
    return int(d)


def _money(v, what):
    d = _num(v, what)
    if d < 0:
        raise ErpError(what + " cannot be negative")
    if d > Decimal("1000000000"):
        raise ErpError(what + " is too big")
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _id(v, what):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        raise ErpError("Choose the " + what)


def kind_of(db, item_id):
    r = db.execute("SELECT kind FROM oil_item WHERE item_id=?", (int(item_id),)).fetchone()
    return r[0] if r else None


def items(db, kind):
    return db.execute("SELECT it.* FROM oil_item o JOIN item it ON it.id=o.item_id WHERE o.kind=? ORDER BY it.name, it.brand", (kind,)).fetchall()


def kg_factor(it):
    """Kg in one unit of the item (loose oil in kg: 1)."""
    if it["weight_kg"]:
        return Decimal(it["weight_kg"])
    return Decimal(1) if (it["unit"] or "").strip().lower() in ("kg", "kgs", "kilo") else Decimal(0)


def _tin(db, iid):
    it = I._item(db, _id(iid, "tin / gallon"))
    if kind_of(db, it["id"]) != "tin":
        raise ErpError(f"{I._label(it)} is not set as a tin / gallon (Stock > Oil setup)")
    return it


def balances(db, party_id, as_of=None):
    """{item_id: number of OUR tins with this party} (negative: their tins with us)."""
    q = ("SELECT item_id, COALESCE(SUM(CASE kind WHEN 'given' THEN qty WHEN 'back' THEN -qty WHEN 'lost' THEN -qty ELSE 0 END),0) "
         "FROM tin_move WHERE status='posted' AND party_id=?")
    a = [int(party_id)]
    if as_of:
        q += " AND mdate<=?"; a.append(as_of)
    return {r[0]: r[1] for r in db.execute(q + " GROUP BY item_id", a)}


def in_godowns(db, item_id):
    """Tins of this kind physically with us: the ones we own, less ours with parties, plus theirs with us."""
    own = I.on_hand(db, item_id)
    own = own // 1000 if own >= 0 else -((-own) // 1000)
    r = db.execute("SELECT COALESCE(SUM(CASE kind WHEN 'given' THEN qty WHEN 'back' THEN -qty WHEN 'lost' THEN -qty ELSE 0 END),0) FROM tin_move "
                   "WHERE status='posted' AND item_id=?", (item_id,)).fetchone()[0]
    return own - r


def _short_warnings(db, item_ids):
    out = []
    for iid in dict.fromkeys(item_ids):
        n = in_godowns(db, iid)
        if n < 0:
            it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
            out.append(f"Our godowns now show {n} {I._label(it)}: more of our tins are out than we own. Enter the tins we own (purchase or stock adjustment).")
    return out


def _void_check(db, col, ref_id):
    """Voiding tins given out (on loan / sent to a vendor) is not allowed once they have come back."""
    for r in db.execute("SELECT party_id, item_id, SUM(CASE kind WHEN 'given' THEN qty WHEN 'back' THEN -qty WHEN 'lost' THEN -qty ELSE 0 END) "
                        f"FROM tin_move WHERE status='posted' AND {col}=? GROUP BY party_id, item_id", (ref_id,)).fetchall():
        if r[0] and r[2] > 0:
            now = balances(db, r[0]).get(r[1], 0)
            if now - r[2] < 0:
                it = db.execute("SELECT * FROM item WHERE id=?", (r[1],)).fetchone()
                p = db.execute("SELECT name FROM party WHERE id=?", (r[0],)).fetchone()
                raise ErpError(f"Cannot void: {r[2]} {I._label(it)} went to {p[0] if p else 'the party'} with it, and only {now} are still with them "
                               "(the rest came back). Void the later tin entries / bills first.")


def _number(db):
    return seq_no(db, "tin_entry", "number", "TN", 6)


def _oil_kg_of_lines(db, lines):
    """Kg (Decimal) of oil on bill lines as typed (item_id + qty / bags / kg)."""
    kg = Decimal(0)
    for l in lines or []:
        if not isinstance(l, dict) or not l.get("item_id"):
            continue
        try:
            iid = int(l["item_id"])
        except (TypeError, ValueError):
            continue
        if kind_of(db, iid) != "oil":
            continue
        it = I._item(db, iid)
        kg += Decimal(I.qty_of(it, l)) / 1000 * kg_factor(it)
    return kg


def _post_fare(db, user, date, amount, credit_party, route, invoice=None, entry_id=None, kg_milli=0, vehicle_id=None, vendor_id=None, due_date=None):
    """amount in paisa. With oil on the purchase bill the fare goes into the oil cost (stock), otherwise it is freight expense.
    Kept in the freight list (so it is voided with its bill or tin entry)."""
    oil_lines = []
    if invoice is not None:
        oil_lines = db.execute("SELECT l.item_id, l.qty FROM invoice_line l JOIN oil_item o ON o.item_id=l.item_id AND o.kind='oil' "
                               "WHERE l.invoice_id=? AND l.qty>0 ORDER BY l.id", (invoice["id"],)).fetchall()
    tq = sum(r[1] for r in oil_lines)
    stock = tq > 0
    dr = {"account": "1410" if stock else "5200", "debit": rs(amount), "memo": route}
    cr = {"party_id": credit_party, "credit": rs(amount), "memo": route}
    if due_date:
        cr["due_date"] = due_date
    jid = acct.post(db, user, date, "FRT", "Freight " + route, [dr, cr], ref_type="freight", commit=False)
    fid = db.execute("INSERT INTO freight(fdate,vehicle_id,route,kg,amount,charge_to,party_id,journal_id,note,created_by,invoice_id,tin_entry_id) "
                     "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                     (date, vehicle_id, route, int(kg_milli or 0), amount, "stock" if stock else "expense", vendor_id, jid,
                      "vendor bill fare" if vendor_id else "tins / gallons fare", user, invoice["id"] if invoice is not None else None, entry_id)).lastrowid
    db.execute("UPDATE journal SET ref_id=? WHERE id=?", (fid, jid))
    if stock:
        left = amount
        for i, (iid, q) in enumerate(oil_lines):
            a = left if i == len(oil_lines) - 1 else int(Decimal(amount) * q / tq)
            left -= a
            if a:
                I._move(db, iid, invoice["godown_id"], 0, a, date, "FRT", fid, "Freight " + route)
    return fid


def _tank_warning(db, godown_id):
    t = db.execute("SELECT t.capacity_l, g.name FROM oil_tank t JOIN godown g ON g.id=t.godown_id WHERE t.godown_id=?", (godown_id,)).fetchone()
    if not t or not t[0]:
        return None
    kg = Decimal(0)
    for it in items(db, "oil"):
        kg += Decimal(I.on_hand(db, it["id"], godown_id)) / 1000 * kg_factor(it)
    litres = kg / kg_per_l(db)
    if litres > t[0]:
        return f"{t[1]} now holds {litres:,.0f} litres of oil, more than its capacity of {t[0]:,} litres. Check the tank and the bill."
    return None


# ---------------------------------------------------------------- tins / gallons on a sale or purchase bill
def plan(db, t, b, d):
    """Checks the tins box of a bill before it is saved. Returns the bill lines to add (tins sold / bought), the tin moves and the fare."""
    if not isinstance(d, dict):
        raise ErpError("Tins / gallons: wrong data")
    rows = d.get("rows") or []
    if not isinstance(rows, list):
        raise ErpError("Tins / gallons: wrong data")
    party = None
    if b.get("party_id") not in (None, ""):
        party = db.execute("SELECT * FROM party WHERE id=?", (_id(b.get("party_id"), "party"),)).fetchone()
    bal = balances(db, party["id"]) if party else {}
    extra, moves, seen = [], [], set()
    moved_extra, moved_all = {}, 0
    for r in rows:
        if not isinstance(r, dict):
            continue
        it = _tin(db, r.get("item_id"))
        nm = I._label(it)
        if it["id"] in seen:
            raise ErpError(f"{nm} is twice in the tins / gallons box")
        seen.add(it["id"])
        have = bal.get(it["id"], 0)
        if t == "SI":
            sold = _whole(r.get("sold"), f"{nm}: sold with the oil")
            exch = _whole(r.get("exchange"), f"{nm}: exchanged")
            loan = _whole(r.get("loan"), f"{nm}: given on loan")
            back = _whole(r.get("back"), f"{nm}: our empties back")
            lost = _whole(r.get("lost"), f"{nm}: lost (charged)")
            if not (sold or exch or loan or back or lost):
                continue
            if (loan or back or lost) and not party:
                raise ErpError(f"{nm}: tins given on loan, taken back or charged as lost need a customer (not a walk-in)")
            if back + lost > have + loan:
                raise ErpError(f"{party['name']} has only {have} of our {nm}, so {back + lost} cannot come back / be charged as lost")
            rate = 0
            if sold or lost:
                rate = _money(r.get("rate"), f"Rate of {nm}")
                if rate <= 0:
                    raise ErpError(f"Enter the rate of {nm} (tins sold with the oil or charged as lost)")
                extra.append({"item_id": it["id"], "qty": sold + lost, "rate": rs(rate)})
            for k, q in (("sold", sold), ("exchange", exch), ("given", loan), ("back", back), ("lost", lost)):
                if q:
                    moves.append((it["id"], k, q, rate if k in ("sold", "lost") else 0))
        else:
            back = _whole(r.get("back"), f"{nm}: our empties came back filled")
            bought = _whole(r.get("bought"), f"{nm}: bought with the oil")
            exch = _whole(r.get("exchange"), f"{nm}: exchanged")
            sent = _whole(r.get("sent"), f"{nm}: our empties left with the vendor")
            if not (back or bought or exch or sent):
                continue
            if back > have:
                raise ErpError(f"{party['name'] if party else 'The vendor'} has only {have} of our {nm}, so {back} cannot come back. "
                               "Enter the empties sent to them first (Stock > Tin / gallon entry).")
            rate = 0
            if bought:
                rate = _money(r.get("rate"), f"Rate of {nm}")
                if rate <= 0:
                    raise ErpError(f"Enter the rate of {nm} bought with the oil")
                extra.append({"item_id": it["id"], "qty": bought, "rate": rs(rate)})
            for k, q in (("back", back), ("bought", bought), ("exchange", exch), ("given", sent)):
                if q:
                    moves.append((it["id"], k, q, rate if k == "bought" else 0))
            moved_extra[it["id"]] = back + 2 * exch + sent
            moved_all += back + bought + 2 * exch + sent
    fare = None
    if t == "PI":
        if extra and b.get("grn_ids"):
            raise ErpError("Tins bought with the oil cannot be added to a bill made from GRNs. Put them on the GRN.")
        to = (d.get("fare_to") or "none").strip()
        if to not in ("vehicle", "vendor", "none"):
            raise ErpError("Fare must be for the vehicle, on the vendor's bill, or none")
        vid = b.get("vehicle_id") or None
        if to == "vehicle":
            if not vid:
                raise ErpError("Choose the vehicle (fare to shop) above, or choose another fare option in the tins / gallons box")
            v = X11._vehicle(db, vid)
            amt, missing = 0, []
            for iid, n in moved_extra.items():
                if not n:
                    continue
                fr = X11.fare_rate(db, v["id"], iid, "in")
                if fr <= 0:
                    missing.append(I._label(I._item(db, iid)))
                amt += fr * n
            if missing:
                raise ErpError(f"No fare to the shop is set for {v['name']}: " + ", ".join(missing) + ". Set it in Transport > Vehicle fares (or Stock > Oil setup).")
            fare = {"to": "vehicle", "vehicle": v["id"], "amount": amt, "kg_milli": 0}
        elif to == "vendor":
            if vid:
                raise ErpError("The fare goes either to the vehicle or on the vendor's bill, not both. Set 'Vehicle (fare to shop)' to 'No vehicle'.")
            kg = _oil_kg_of_lines(db, b.get("lines"))
            if d.get("fare_amount") not in (None, ""):
                amt = _money(d.get("fare_amount"), "Fare amount")
            else:
                rk = _money(d.get("fare_kg"), "Fare per kg") if d.get("fare_kg") not in (None, "") else _paisa_conf(db, "oil.fare_kg")
                rt = _money(d.get("fare_tin"), "Fare per tin / gallon") if d.get("fare_tin") not in (None, "") else _paisa_conf(db, "oil.fare_tin")
                amt = int((kg * rk + moved_all * rt).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            fare = {"to": "vendor", "amount": amt, "kg_milli": int((kg * 1000).quantize(Decimal("1"), rounding=ROUND_HALF_UP))}
    return {"extra": extra, "moves": moves, "fare": fare}


def apply(db, user, res, p):
    """After the bill is saved: the tin ledger and the fare. Returns notes / warnings."""
    inv = db.execute("SELECT * FROM invoice WHERE id=?", (res["id"],)).fetchone()
    notes, warns = [], []
    for iid, k, q, rate in p["moves"]:
        db.execute("INSERT INTO tin_move(mdate,party_id,item_id,kind,qty,rate,invoice_id,note) VALUES(?,?,?,?,?,?,?,?)",
                   (inv["doc_date"], inv["party_id"], iid, k, q, rate, inv["id"], inv["number"]))
    f = p["fare"]
    if f and f["amount"] > 0:
        if f["to"] == "vehicle":
            _post_fare(db, user, inv["doc_date"], f["amount"], f["vehicle"], f"Purchase {inv['number']} tins / gallons", invoice=inv, vehicle_id=f["vehicle"])
            res["fare"] = round((res.get("fare") or 0) + rs(f["amount"]), 2)
        else:
            _post_fare(db, user, inv["doc_date"], f["amount"], inv["party_id"], f"Fare on vendor bill {inv['number']}", invoice=inv,
                       kg_milli=f["kg_milli"], vendor_id=inv["party_id"], due_date=inv["due_date"])
            notes.append(f"Fare Rs {rs(f['amount']):,.2f} added to the vendor's account (on his bill) and to the oil cost")
    if inv["doc_type"] == "PI":
        w = _tank_warning(db, inv["godown_id"])
        if w:
            warns.append(w)
    warns += _short_warnings(db, [m[0] for m in p["moves"] if m[1] == "given"])
    if p["moves"]:
        notes.append(tin_note(db, inv["id"]))
    return notes, warns


def tin_note(db, invoice_id):
    parts = {}
    for r in db.execute("SELECT m.item_id, m.kind, SUM(m.qty) FROM tin_move m WHERE m.invoice_id=? AND m.status<>'void' GROUP BY m.item_id, m.kind ORDER BY m.item_id",
                        (invoice_id,)):
        parts.setdefault(r[0], []).append(f"{r[2]} {KIND_TEXT.get(r[1], r[1])}")
    out = []
    for iid, ps in parts.items():
        it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
        out.append(f"{I._label(it) if it else iid}: " + ", ".join(ps))
    return "; ".join(out)


# ---------------------------------------------------------------- tin entry (empties given / taken back outside a bill)
def tin_entry(db, user, b):
    date = _date(b.get("date"))
    acct.check_open(db, date)
    pid = _id(b.get("party_id"), "customer or vendor")
    party = db.execute("SELECT * FROM party WHERE id=? AND kind IN ('customer','supplier')", (pid,)).fetchone()
    if not party:
        raise ErpError("Choose the customer or vendor")
    rows = b.get("rows") or []
    if not isinstance(rows, list):
        raise ErpError("Tins / gallons: wrong data")
    bal = balances(db, party["id"])
    lines, seen, moved = [], set(), 0
    for r in rows:
        if not isinstance(r, dict):
            continue
        it = _tin(db, r.get("item_id"))
        nm = I._label(it)
        if it["id"] in seen:
            raise ErpError(f"{nm} is twice on this entry")
        seen.add(it["id"])
        given = _whole(r.get("given"), f"{nm}: given to them")
        back = _whole(r.get("back"), f"{nm}: back from them")
        if not (given or back):
            continue
        if back > bal.get(it["id"], 0) + given:
            raise ErpError(f"{party['name']} has only {bal.get(it['id'], 0)} of our {nm}, so {back} cannot come back")
        lines.append((it, given, back)); moved += given + back
    if not lines:
        raise ErpError("Enter the number of tins / gallons given or taken back")
    to = (b.get("fare_to") or "none").strip()
    if to not in ("vehicle", "vendor", "none"):
        raise ErpError("Fare must be for the vehicle, on the vendor's bill, or none")
    amt, vid = 0, None
    if to == "vehicle":
        v = X11._vehicle(db, b.get("vehicle_id"))
        vid = v["id"]
        if b.get("fare_rate") not in (None, ""):
            amt = _money(b.get("fare_rate"), "Fare per tin / gallon") * moved
        else:
            missing = []
            for it, g_, b_ in lines:
                fr = X11.fare_rate(db, vid, it["id"], "in")
                if fr <= 0:
                    missing.append(I._label(it))
                amt += fr * (g_ + b_)
            if missing:
                raise ErpError(f"No fare is set for {v['name']}: " + ", ".join(missing) + ". Set it in Transport > Vehicle fares, or type the fare per tin.")
    elif to == "vendor":
        if party["kind"] != "supplier":
            raise ErpError("Only a vendor can put the fare on his bill")
        rate = _money(b.get("fare_rate"), "Fare per tin / gallon") if b.get("fare_rate") not in (None, "") else _paisa_conf(db, "oil.fare_tin")
        amt = rate * moved
    if to != "none" and b.get("fare_amount") not in (None, ""):
        amt = _money(b.get("fare_amount"), "Fare amount")
    note = str(b.get("note") or "").strip()[:200]
    try:
        num = _number(db)
        eid = db.execute("INSERT INTO tin_entry(number,edate,party_id,note,fare,fare_to,vehicle_id,created_by) VALUES(?,?,?,?,?,?,?,?)",
                         (num, date, party["id"], note, amt, to, vid, user)).lastrowid
        for it, g_, b_ in lines:
            for k, q in (("given", g_), ("back", b_)):
                if q:
                    db.execute("INSERT INTO tin_move(mdate,party_id,item_id,kind,qty,entry_id,note) VALUES(?,?,?,?,?,?,?)", (date, party["id"], it["id"], k, q, eid, num + (" " + note if note else "")))
        if amt > 0:
            route = f"Tins / gallons {num} {party['name']}"
            _post_fare(db, user, date, amt, vid if to == "vehicle" else party["id"], route, entry_id=eid, vehicle_id=vid,
                       vendor_id=party["id"] if to == "vendor" else None)
        audit(db, user, "tins.entry", f"{num} {party['name']}")
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"id": eid, "number": num, "fare": rs(amt), "balance": _bal_text(db, party["id"]),
            "warnings": _short_warnings(db, [it["id"] for it, g_, b_ in lines if g_])}


def void_entry(db, user, eid):
    e = db.execute("SELECT * FROM tin_entry WHERE id=?", (int(eid),)).fetchone()
    if not e:
        raise ErpError("Tin entry not found")
    if e["status"] == "void":
        raise ErpError("This entry is already voided")
    acct.check_open(db, e["edate"])
    _void_check(db, "entry_id", e["id"])
    X11.void_fares(db, user, "tin_entry_id", e["id"])
    try:
        db.execute("UPDATE tin_move SET status='void' WHERE entry_id=?", (e["id"],))
        db.execute("UPDATE tin_entry SET status='void' WHERE id=?", (e["id"],))
        audit(db, user, "tins.void", e["number"])
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"ok": True}


def _bal_text(db, party_id):
    out = []
    for iid, n in balances(db, party_id).items():
        if n:
            it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
            out.append(f"{I._label(it)}: {n}" if n > 0 else f"{I._label(it)}: their {-n} with us")
    return ", ".join(out) or "none"


# ---------------------------------------------------------------- reports
def _cat(doc_type, note):
    if doc_type == "VOID":
        m = re.match(r"void ([A-Z]+)-", note or "")
        doc_type = m.group(1) if m else ""
    if doc_type in ("TR",):
        return "tr"
    if doc_type in ("PI", "GRN", "TRIP", "PR"):
        return "bought"
    if doc_type in ("SI", "DC", "MPU", "SR"):
        return "sold"
    return "other"


def oil_stock(db, frm, to):
    frm, to = _date(frm), _date(to)
    kpl = kg_per_l(db)

    def kg(q, f):
        return float((Decimal(q) / 1000 * f).quantize(Decimal("0.001")))
    oils, rows = items(db, "oil"), []
    tot = {"opening": 0, "bought": 0, "sold": 0, "other": 0, "closing": 0, "value": 0}
    for it in oils:
        f = kg_factor(it)
        op = db.execute("SELECT COALESCE(SUM(qty),0) FROM stock_move WHERE item_id=? AND mdate<?", (it["id"], frm)).fetchone()[0]
        per = {"bought": 0, "sold": 0, "other": 0, "tr": 0}
        for r in db.execute("SELECT doc_type, CASE WHEN doc_type='VOID' THEN substr(note,1,12) ELSE '' END, SUM(qty) FROM stock_move "
                            "WHERE item_id=? AND mdate BETWEEN ? AND ? GROUP BY 1, 2", (it["id"], frm, to)):
            per[_cat(r[0], r[1])] += r[2]
        cl, val = db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move WHERE item_id=? AND mdate<=?", (it["id"], to)).fetchone()
        row = {"item_id": it["id"], "label": I._label(it), "opening": kg(op, f), "bought": kg(per["bought"], f), "sold": kg(-per["sold"], f),
               "other": kg(per["other"] + per["tr"], f), "closing": kg(cl, f), "value": rs(val)}
        row["litres"] = round(row["closing"] / float(kpl), 1) if kpl else 0
        row["avg_kg"] = round(row["value"] / row["closing"], 2) if row["closing"] > 0 else 0
        rows.append(row)
        for k in tot:
            tot[k] += row[k]
    tot = {k: round(v, 3) for k, v in tot.items()}
    tot["litres"] = round(tot["closing"] / float(kpl), 1) if kpl else 0
    # where the oil is: every tank (godown with a capacity) and any other godown holding oil
    caps = {r[0]: r[1] for r in db.execute("SELECT godown_id, capacity_l FROM oil_tank")}
    oil_ids = [it["id"] for it in oils]
    by_g = {}
    if oil_ids:
        for r in db.execute("SELECT m.godown_id, m.item_id, SUM(m.qty) FROM stock_move m WHERE m.mdate<=? AND m.item_id IN (%s) GROUP BY m.godown_id, m.item_id"
                            % ",".join("?" * len(oil_ids)), [to] + oil_ids):
            if r[2]:
                by_g.setdefault(r[0], []).append((r[1], r[2]))
    places = []
    fac = {it["id"]: kg_factor(it) for it in oils}
    lab = {it["id"]: I._label(it) for it in oils}
    for g in db.execute("SELECT * FROM godown ORDER BY name").fetchall():
        if g["id"] not in caps and g["id"] not in by_g:
            continue
        oil = [{"item_id": iid, "label": lab[iid], "kg": kg(q, fac[iid])} for iid, q in by_g.get(g["id"], [])]
        k = round(sum(x["kg"] for x in oil), 3)
        lit = round(k / float(kpl), 1) if kpl else 0
        cap = caps.get(g["id"]) or 0
        places.append({"godown_id": g["id"], "name": g["name"], "tank": g["id"] in caps, "capacity_l": cap, "oil": oil, "kg": k, "litres": lit,
                       "full_pct": round(lit * 100 / cap, 1) if cap else None, "free_l": round(cap - lit, 1) if cap else None})
    places.sort(key=lambda x: (not x["tank"], x["name"]))
    # tins / gallons: ours in total, with parties, in our godowns
    tins = []
    for it in items(db, "tin"):
        own, val = db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move WHERE item_id=? AND mdate<=?", (it["id"], to)).fetchone()
        own = own // 1000 if own >= 0 else -((-own) // 1000)
        withp = theirs = 0
        for r in db.execute("SELECT party_id, SUM(CASE kind WHEN 'given' THEN qty WHEN 'back' THEN -qty WHEN 'lost' THEN -qty ELSE 0 END) FROM tin_move "
                            "WHERE status='posted' AND item_id=? AND mdate<=? GROUP BY party_id", (it["id"], to)):
            if r[1] > 0:
                withp += r[1]
            elif r[1] < 0:
                theirs += -r[1]
        mv = {k: 0 for k in KIND_TEXT}
        for r in db.execute("SELECT kind, SUM(qty) FROM tin_move WHERE status='posted' AND item_id=? AND mdate BETWEEN ? AND ? GROUP BY kind", (it["id"], frm, to)):
            mv[r[0]] = r[1]
        tins.append({"item_id": it["id"], "label": I._label(it), "owned": own, "with_parties": withp, "theirs_with_us": theirs,
                     "in_godowns": own - withp + theirs, "rate": rs(it["sale_price"]), "value": rs(val),
                     "avg": round(rs(val) / own, 2) if own > 0 else 0, "period": mv})
    return {"from": frm, "to": to, "kg_per_l": float(kpl), "oil": rows, "totals": tot, "places": places, "tins": tins,
            "note": "Kg of oil; litres = kg / %s. A tank is a godown with a capacity (Stock > Oil setup)." % kpl}


def tin_balances(db, party_id=None, as_of=None):
    tins = [{"item_id": it["id"], "label": I._label(it)} for it in items(db, "tin")]
    q = ("SELECT m.party_id, m.item_id, SUM(CASE m.kind WHEN 'given' THEN m.qty WHEN 'back' THEN -m.qty WHEN 'lost' THEN -m.qty ELSE 0 END) b "
         "FROM tin_move m WHERE m.status='posted'")
    a = []
    if as_of:
        q += " AND m.mdate<=?"; a.append(_date(as_of))
    per = {}
    for r in db.execute(q + " GROUP BY m.party_id, m.item_id", a):
        if r[2] and r[0]:
            per.setdefault(r[0], {})[r[1]] = r[2]
    rows = []
    for pid, bal in per.items():
        p = db.execute("SELECT * FROM party WHERE id=?", (pid,)).fetchone()
        if not p:
            continue
        rows.append({"party_id": pid, "party": p["name"], "kind": p["kind"], "phone": p["phone"] or "", "tins": {str(k): v for k, v in bal.items()},
                     "total": sum(v for v in bal.values() if v > 0)})
    rows.sort(key=lambda x: (-x["total"], x["party"]))
    out = {"tins": tins, "rows": rows}
    if party_id not in (None, ""):
        pid = _id(party_id, "party")
        p = db.execute("SELECT * FROM party WHERE id=?", (pid,)).fetchone()
        if not p:
            raise ErpError("Party not found")
        hist, run = [], {}
        for r in db.execute("SELECT m.*, i.number inv_no, i.doc_type, e.number e_no FROM tin_move m LEFT JOIN invoice i ON i.id=m.invoice_id "
                            "LEFT JOIN tin_entry e ON e.id=m.entry_id WHERE m.party_id=? AND m.status='posted' ORDER BY m.mdate, m.id", (pid,)):
            run[r["item_id"]] = run.get(r["item_id"], 0) + SIGN.get(r["kind"], 0) * r["qty"]
            hist.append({"date": r["mdate"], "doc": r["inv_no"] or r["e_no"] or "", "invoice_id": r["invoice_id"], "entry_id": r["entry_id"],
                         "item_id": r["item_id"], "kind": r["kind"], "what": KIND_TEXT.get(r["kind"], r["kind"]), "qty": r["qty"],
                         "rate": rs(r["rate"]), "balance": run[r["item_id"]]})
        out["party"] = {"id": p["id"], "name": p["name"], "kind": p["kind"], "balance": balances(db, pid)}
        out["history"] = hist
    return out


def entries(db, frm, to):
    frm, to = _date(frm), _date(to)
    out = []
    for e in db.execute("SELECT e.*, p.name pn, v.name vn FROM tin_entry e JOIN party p ON p.id=e.party_id LEFT JOIN party v ON v.id=e.vehicle_id "
                        "WHERE e.edate BETWEEN ? AND ? ORDER BY e.edate DESC, e.id DESC", (frm, to)).fetchall():
        mv = db.execute("SELECT m.kind, m.qty, it.name, it.brand, it.unit, it.weight_kg FROM tin_move m JOIN item it ON it.id=m.item_id WHERE m.entry_id=? ORDER BY m.id",
                        (e["id"],)).fetchall()
        out.append({"id": e["id"], "number": e["number"], "date": e["edate"], "party": e["pn"], "party_id": e["party_id"], "status": e["status"],
                    "what": "; ".join(f"{r['qty']} {r['name']} {KIND_TEXT.get(r['kind'], r['kind'])}" for r in mv),
                    "fare": rs(e["fare"]), "fare_to": e["fare_to"], "vehicle": e["vn"] or "", "note": e["note"], "by": e["created_by"]})
    return out


# ---------------------------------------------------------------- setup
def conf(db):
    tins = []
    for it in items(db, "tin"):
        q = I.on_hand(db, it["id"])
        tins.append({"id": it["id"], "label": I._label(it), "rate": rs(it["sale_price"]), "cost": rs(I.cost_of(db, it["id"], 1000)) if q > 0 else 0})
    return {"oil": [{"id": it["id"], "label": I._label(it), "unit": it["unit"], "kg": float(kg_factor(it))} for it in items(db, "oil")],
            "tins": tins, "kg_per_l": float(kg_per_l(db)), "fare_kg": rs(_paisa_conf(db, "oil.fare_kg")), "fare_tin": rs(_paisa_conf(db, "oil.fare_tin")),
            "tanks": [{"godown_id": r[0], "name": r[1], "capacity_l": r[2]} for r in
                      db.execute("SELECT t.godown_id, g.name, t.capacity_l FROM oil_tank t JOIN godown g ON g.id=t.godown_id ORDER BY g.name")]}


def setup_get(db):
    out = conf(db)
    marks = {r[0]: r[1] for r in db.execute("SELECT item_id, kind FROM oil_item")}
    out["items"] = [{"id": it["id"], "label": I._label(it), "unit": it["unit"], "weight_kg": it["weight_kg"], "category": it["category"],
                     "kind": marks.get(it["id"], ""), "rate": rs(it["sale_price"])}
                    for it in db.execute("SELECT * FROM item WHERE active=1 OR id IN (SELECT item_id FROM oil_item) ORDER BY name, brand").fetchall()]
    caps = {r[0]: r[1] for r in db.execute("SELECT godown_id, capacity_l FROM oil_tank")}
    out["godowns"] = [{"id": g["id"], "name": g["name"], "capacity_l": caps.get(g["id"], 0)} for g in db.execute("SELECT * FROM godown WHERE active=1 ORDER BY name")]
    return out


def _tin_fares(db, user):
    """Rs 2 (the setup rate) for each tin / gallon carried, for every vehicle, unless a rate is already set."""
    r = _paisa_conf(db, "oil.fare_tin")
    for it in items(db, "tin"):
        for d in ("in", "out"):
            if not db.execute("SELECT 1 FROM vehicle_fare WHERE vehicle_id=0 AND item_id=? AND dir=?", (it["id"], d)).fetchone():
                db.execute("INSERT INTO vehicle_fare(vehicle_id,item_id,dir,rate,updated_by) VALUES(0,?,?,?,?)", (it["id"], d, r, user))


def setup_save(db, user, b):
    oil_ids = [_id(x, "oil item") for x in (b.get("oil_items") or [])]
    tin_ids = [_id(x, "tin / gallon") for x in (b.get("tin_items") or [])]
    if set(oil_ids) & set(tin_ids):
        raise ErpError("An item cannot be both oil and a tin / gallon")
    for iid in oil_ids:
        it = I._item(db, iid)
        if kg_factor(it) <= 0:
            raise ErpError(f"{I._label(it)} has no weight in kg. Oil is kept in kg: use an item with unit kg (or set its bag weight).")
    for iid in tin_ids:
        I._item(db, iid)
    kpl = _num(b.get("kg_per_l"), "Kg per litre") if b.get("kg_per_l") not in (None, "") else kg_per_l(db)
    if not (Decimal("0.5") <= kpl <= Decimal("1.5")):
        raise ErpError("Kg per litre must be between 0.5 and 1.5 (oil is about 0.92)")
    fk = _money(b.get("fare_kg"), "Fare per kg") if b.get("fare_kg") not in (None, "") else _paisa_conf(db, "oil.fare_kg")
    ft = _money(b.get("fare_tin"), "Fare per tin / gallon") if b.get("fare_tin") not in (None, "") else _paisa_conf(db, "oil.fare_tin")
    tanks = []
    for t in b.get("tanks") or []:
        if not isinstance(t, dict):
            continue
        gid = _id(t.get("godown_id"), "godown")
        cap = _whole(t.get("capacity_l"), "Tank capacity (litres)")
        if not db.execute("SELECT 1 FROM godown WHERE id=?", (gid,)).fetchone():
            raise ErpError("Godown not found")
        if cap:
            tanks.append((gid, cap))
    new = b.get("new_tank") or {}
    rates = b.get("tin_rates") or {}
    try:
        if isinstance(new, dict) and str(new.get("name") or "").strip():
            cap = _whole(new.get("capacity_l"), "Capacity of the new tank (litres)")
            if cap <= 0:
                raise ErpError("Enter the capacity of the new tank in litres")
            name = str(new["name"]).strip()
            if db.execute("SELECT 1 FROM godown WHERE lower(name)=lower(?)", (name,)).fetchone():
                raise ErpError("A godown with this name already exists")
            gid = db.execute("INSERT INTO godown(name) VALUES(?)", (name,)).lastrowid
            tanks.append((gid, cap))
        db.execute("DELETE FROM oil_item")
        db.executemany("INSERT INTO oil_item(item_id,kind) VALUES(?,'oil')", [(i,) for i in dict.fromkeys(oil_ids)])
        db.executemany("INSERT INTO oil_item(item_id,kind) VALUES(?,'tin')", [(i,) for i in dict.fromkeys(tin_ids)])
        db.execute("DELETE FROM oil_tank")
        db.executemany("INSERT OR REPLACE INTO oil_tank(godown_id,capacity_l) VALUES(?,?)", tanks)
        for k, v in (("oil.kg_per_l", str(kpl)), ("oil.fare_kg", str(fk)), ("oil.fare_tin", str(ft))):
            db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES(?,?)", (k, v))
        if isinstance(rates, dict):
            for k, v in rates.items():
                iid = _id(k, "tin / gallon")
                if iid not in tin_ids or v in (None, ""):
                    continue
                newp = _money(v, "Rate of a tin / gallon")
                old = I._item(db, iid)["sale_price"]
                if newp != old:
                    db.execute("UPDATE item SET sale_price=? WHERE id=?", (newp, iid))
                    db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note) VALUES(?,?,?,?,?)", (iid, old, newp, user, "Oil setup"))
        _tin_fares(db, user)
        audit(db, user, "oil.setup", f"{len(oil_ids)} oil, {len(tin_ids)} tins, {len(tanks)} tanks")
        db.commit()
    except Exception:
        db.rollback(); raise
    return setup_get(db)


def standard(db, user):
    """Makes the usual items if they are missing: Olein, Canola, POD, Sarso (loose, kg) and the iron tin and plastic gallon."""
    made = []
    try:
        for names, kind in ((STANDARD_OIL, "oil"), (STANDARD_TIN, "tin")):
            for n in names:
                same = db.execute("SELECT * FROM item WHERE lower(name)=lower(?) AND brand='' ORDER BY id", (n,)).fetchall()
                if kind == "oil":
                    use = [x for x in same if kg_factor(x) > 0]
                    if not use and same:            # a packed item of the same name (e.g. unit piece): the loose oil gets its own item
                        n = n + " LOOSE"
                        use = [x for x in db.execute("SELECT * FROM item WHERE lower(name)=lower(?) AND brand='' ORDER BY id", (n,)).fetchall() if kg_factor(x) > 0]
                    same = use
                if same:
                    iid = same[0]["id"]
                else:
                    if kind == "oil":
                        iid = I.create_item(db, user, n, unit="kg", weight_kg=0, category="Goods", commit=False)
                    else:
                        iid = I.create_item(db, user, n, unit="piece", weight_kg=0, category="Material", commit=False)
                    made.append(n)
                other = kind_of(db, iid)
                if other and other != kind:
                    raise ErpError(f"{n} is already set as {other}")
                db.execute("INSERT OR REPLACE INTO oil_item(item_id,kind) VALUES(?,?)", (iid, kind))
        _tin_fares(db, user)
        audit(db, user, "oil.standard", ", ".join(made) or "none new")
        db.commit()
    except Exception:
        db.rollback(); raise
    out = setup_get(db)
    out["made"] = made
    return out


# ---------------------------------------------------------------- server glue
def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def _user(ctx):
    return (ctx.get("user") or {}).get("username", "")


def _inv_wrap(fn):
    def w(ctx):
        b = ctx.get("body") or {}
        d = b.get("tins")
        t = b.get("type")
        if not d or t not in ("SI", "PI"):
            return fn(ctx)
        p = plan(_db(), t, b, d)
        ctx2 = dict(ctx)
        ctx2["body"] = dict(b, lines=list(b.get("lines") or []) + p["extra"])     # the bill itself is never changed (it may wait for approval)
        res = fn(ctx2)
        if isinstance(res, dict) and res.get("id") and not res.get("pending"):
            db = _db()
            try:
                notes, warns = apply(db, _user(ctx), res, p)
                db.commit()
            except Exception as e:
                db.rollback()
                notes, warns = [], ["The bill is saved, but its tins / gallons part was not: " + str(e) + ". Enter it in Stock > Tin / gallon entry."]
            if warns:
                res["warnings"] = list(res.get("warnings") or []) + warns
            if notes:
                res["tins"] = ". ".join(n for n in notes if n)
        return res
    w._v12m = True
    return w


def plan_pos(db, b, d):
    """Tins box of a counter (POS) bill. Tins sold / lost are bill lines at the counter rate (the counter adds them); here they are only
    checked, and the exchange / loan / empties back are kept against the udhaar customer."""
    if not isinstance(d, dict) or not isinstance(d.get("rows") or [], list):
        raise ErpError("Tins / gallons: wrong data")
    if b.get("mill_id") not in (None, "", 0, "0"):
        raise ErpError("Tins / gallons cannot go on a mill pickup bill")
    party = None
    if b.get("party_id") not in (None, "", 0, "0"):
        party = db.execute("SELECT * FROM party WHERE id=?", (_id(b.get("party_id"), "customer"),)).fetchone()
    bal = balances(db, party["id"]) if party else {}
    on_bill = {}
    for l in b.get("lines") or []:
        if isinstance(l, dict) and l.get("item_id") not in (None, ""):
            try:
                on_bill[int(l["item_id"])] = on_bill.get(int(l["item_id"]), Decimal(0)) + _num(l.get("qty"), "Quantity")
            except (TypeError, ValueError):
                pass
    moves, seen = [], set()
    for r in d.get("rows") or []:
        if not isinstance(r, dict):
            continue
        it = _tin(db, r.get("item_id"))
        nm = I._label(it)
        if it["id"] in seen:
            raise ErpError(f"{nm} is twice in the tins / gallons box")
        seen.add(it["id"])
        sold = _whole(r.get("sold"), f"{nm}: sold with the oil")
        exch = _whole(r.get("exchange"), f"{nm}: exchanged")
        loan = _whole(r.get("loan"), f"{nm}: given on loan")
        back = _whole(r.get("back"), f"{nm}: our empties back")
        lost = _whole(r.get("lost"), f"{nm}: lost (charged)")
        if not (sold or exch or loan or back or lost):
            continue
        if (loan or back or lost) and not party:
            raise ErpError(f"{nm}: tins on loan, empties back or lost need an udhaar customer (F3)")
        have = bal.get(it["id"], 0)
        if back + lost > have + loan:
            raise ErpError(f"{party['name']} has only {have} of our {nm}, so {back + lost} cannot come back / be charged as lost")
        if on_bill.get(it["id"], 0) < sold + lost:
            raise ErpError(f"{nm}: {sold + lost} tins sold / lost must be lines on the bill")
        for k, q in (("sold", sold), ("exchange", exch), ("given", loan), ("back", back), ("lost", lost)):
            if q:
                moves.append((it["id"], k, q, 0))
    return {"extra": [], "moves": moves, "fare": None}


def _pos_wrap(fn):
    def w(ctx):
        b = ctx.get("body") or {}
        d = b.get("tins")
        if not d:
            return fn(ctx)
        p = plan_pos(_db(), b, d)
        res = fn(ctx)
        if isinstance(res, dict) and res.get("id") and not res.get("pending") and p["moves"]:
            db = _db()
            try:
                inv = db.execute("SELECT * FROM invoice WHERE id=?", (res["id"],)).fetchone()
                for iid, k, q, rate in p["moves"]:
                    if k in ("sold", "lost"):
                        rate = db.execute("SELECT COALESCE(MAX(rate),0) FROM invoice_line WHERE invoice_id=? AND item_id=?", (inv["id"], iid)).fetchone()[0]
                    db.execute("INSERT INTO tin_move(mdate,party_id,item_id,kind,qty,rate,invoice_id,note) VALUES(?,?,?,?,?,?,?,?)",
                               (inv["doc_date"], inv["party_id"], iid, k, q, rate, inv["id"], inv["number"]))
                db.commit()
                res["tins"] = tin_note(db, inv["id"])
                w_ = _short_warnings(db, [m[0] for m in p["moves"] if m[1] == "given"])
                if w_:
                    res["warnings"] = list(res.get("warnings") or []) + w_
            except Exception as e:
                db.rollback()
                res["warnings"] = list(res.get("warnings") or []) + ["The bill is saved, but its tins / gallons part was not: " + str(e)]
        return res
    w._v12m = True
    return w


def _get_wrap(orig):
    def get_invoice(db, iid):
        v = orig(db, iid)
        try:
            n = tin_note(db, iid)
            f = db.execute("SELECT COALESCE(SUM(amount),0) FROM freight WHERE invoice_id=? AND status='posted' AND note='vendor bill fare'", (iid,)).fetchone()[0]
            if f:
                n = (n + "; " if n else "") + f"Fare on the vendor's bill Rs {rs(f):,.2f}"
            v["tins_note"] = n
            for l in v.get("lines") or []:              # loose oil in kg (no bag weight): its weight is its quantity
                if not l.get("kg") and kind_of(db, l["item_id"]) == "oil":
                    l["kg"] = round(float(Decimal(str(l["qty"])) * kg_factor(I._item(db, l["item_id"]))), 3)
        except Exception:
            pass
        return v
    get_invoice._v12m = True
    return get_invoice


def _void_wrap(orig):
    def void_invoice(db, user, invoice_id):
        _void_check(db, "invoice_id", int(invoice_id))
        orig(db, user, invoice_id)
        db.execute("UPDATE tin_move SET status='void' WHERE invoice_id=?", (int(invoice_id),))
        db.commit()
    void_invoice._v12m = True
    return void_invoice


def api_conf(ctx):
    return conf(_db())


def api_setup_get(ctx):
    return setup_get(_db())


def api_setup_save(ctx):
    return setup_save(_db(), _user(ctx), ctx.get("body") or {})


def api_standard(ctx):
    return standard(_db(), _user(ctx))


def api_stock(ctx):
    return oil_stock(_db(), _q(ctx, "from"), _q(ctx, "to"))


def api_tins(ctx):
    return tin_balances(_db(), _q(ctx, "party_id"), _q(ctx, "as_of") or None)


def api_entries(ctx):
    return entries(_db(), _q(ctx, "from"), _q(ctx, "to"))


def api_entry(ctx):
    return tin_entry(_db(), _user(ctx), ctx.get("body") or {})


def api_void(ctx):
    return void_entry(_db(), _user(ctx), int(ctx["m"].group(1)))


def _patch_kg_fare():
    """Loose oil kept in kg (no bag weight) pays the vehicle kg fare too (Rs 50 per 50 kg = Rs 1 a kg)."""
    orig = X11.kg_fare
    if getattr(orig, "_v12m", False):
        return

    def kg_fare(db, vehicle_id, item_id, d):
        a = orig(db, vehicle_id, item_id, d)
        if a or kind_of(db, item_id) != "oil":
            return a
        it = I._item(db, int(item_id))
        f = kg_factor(it)
        r50 = X11.kg_rate50(db, vehicle_id, d) if f > 0 else None
        return int((Decimal(r50) * f / 50).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if r50 else 0
    kg_fare._v12m = True
    X11.kg_fare = kg_fare


def _wrap(g, method, pattern, make):
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if mt == method and rx.pattern == "^" + pattern + "$":
            R[i] = (mt, rx, perm, make(fn), appr, lab)
            return True
    sys.stderr.write("v12m: route not found %s %s\n" % (method, pattern))
    return False


def install(g):
    if g.get("_v12m_installed"):
        return
    global _G, X11
    _G = g
    from . import ext11 as _x
    X11 = _x
    ensure(g["DB"])
    _patch_kg_fare()
    for p in (r"/api/oil/tins",):
        if p not in X11.PURCHASER_OK:
            X11.PURCHASER_OK.append(p)
    if r"/api/oil/.*" not in X11.ACCOUNTS_NO:
        X11.ACCOUNTS_NO.append(r"/api/oil/.*")
    _wrap(g, "POST", "/api/invoices", _inv_wrap)
    _wrap(g, "POST", "/api/pos2/sale", _pos_wrap)
    if not getattr(I.get_invoice, "_v12m", False):
        I.get_invoice = _get_wrap(I.get_invoice)
    if not getattr(I.void_invoice, "_v12m", False):
        I.void_invoice = _void_wrap(I.void_invoice)
    route, gd = g["route"], X11._guarded
    from .counters import ui_file
    route("GET", "/ui/(oil\\.js)")(ui_file)
    route("GET", "/api/oil/conf", "any")(api_conf)          # the counter (cashier) needs it for the tins box
    route("GET", "/api/oil/setup", "users")(api_setup_get)
    route("POST", "/api/oil/setup", "users")(gd(api_setup_save))
    route("POST", "/api/oil/standard", "users")(gd(api_standard))
    route("GET", "/api/oil/stock", "view")(api_stock)
    route("GET", "/api/oil/tins", "any")(api_tins)
    route("GET", "/api/oil/tin-entries", "view")(api_entries)
    route("POST", "/api/oil/tins", "post", approve=True, label="Tin / gallon entry")(gd(api_entry))
    route("POST", "/api/oil/tins/(\\d+)/void", "void", approve=True, label="Void tin / gallon entry")(gd(api_void))
    g["_v12m_installed"] = True
