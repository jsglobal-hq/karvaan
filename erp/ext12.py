"""v11c: counter POS with a quantity after every scan and a discount on each item (Disc % and flat Rs); sale return at the counter
(find the bill by its number or scan the barcode; cash back or exchange for other goods); the counter cash drawer (opening cash,
cash taken out by the owner, closing in two minutes) and the owner's counter cash report. Rates and the cost floor stay exactly as
in erp/counters.py: nobody at the counter can change a rate, and no line or bill may go below purchase + transport cost.
v11e: counter sales and returns go to their own account "Cash at Counter", not to Cash in Hand / the cash book. Opening cash
comes from Cash in Hand, cash taken out by the owner goes to Cash in Hand, and closing the counter moves the counted cash to
Cash in Hand (short / over goes to "Counter Cash Short / Over").
v11g: mill pickup - the customer pays at the counter but lifts the goods at the mill . The sale does not
touch the shop's stock; the accountant later enters the mill's purchase rate (Purchase > Mill pickups), which goes to supervision and
then books the purchase from that mill (the goods go straight from the mill to the customer, so the shop's stock stays the same).
v11h: udhaar at the counter - a walk-in customer takes goods now and pays later. F3 at the counter: find the customer (or add a new
one with name and phone), put the bill on his udhaar (cash now can be 0 or part), and later receive his cash against his bills.
The udhaar list shows who owes how much and since when. Udhaar received counts in the counter cash; udhaar given does not.
v11i: cash book without deleted vouchers - a deleted (voided) voucher and its reversing entry cancel each other, so both are left out
of the cash book list, its totals and its day totals.
v11j: the same everywhere - ledgers (account / party statement), head statement, day book, journal voucher list, item ledger,
invoice lists and the old cash book. Deleted entries are listed only in Supervision > Deleted entries."""
import datetime as dt
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING
from html import escape as _e
from .db import ErpError, to_paisa, to_milli, rs, qn, setting, audit, local_ts, site_tag
from . import inventory as I
from . import auth
from . import counters as C
from . import acct as A
from . import bills as BL

_G = None
DENOMS = [5000, 1000, 500, 100, 50, 20, 10, 5, 2, 1]
# v11t: other ways a counter customer can pay; each goes to its own bank / wallet account (Counter cash report lets the owner change the list)
PAY_DEFAULT = (("Easypaisa", "1215"), ("JazzCash", "1215"), ("Bank transfer - Bank 1", "1218"), ("Bank transfer - Bank 2", "1211"),
               ("Bank transfer - Bank 3", "1214"), ("Bank transfer - Bank 4", "1216"), ("Card machine", "1218"))


def pay_methods(db):
    """v11t: the counter's other payment methods: [{key, label, account, account_name}]. Cash is key '0' and is not listed."""
    try:
        rows = json.loads(setting(db, "pos_pay_methods", "") or "[]")
    except Exception:
        rows = []
    out = []
    for r in rows if isinstance(rows, list) else []:
        lab = str((r or {}).get("label") or "").strip()[:40]
        a = db.execute("SELECT code, name FROM account WHERE code=? AND is_group=0 AND type='asset'", (str((r or {}).get("account") or ""),)).fetchone()
        if lab and a:
            out.append({"key": str(len(out) + 1), "label": lab, "account": a[0], "account_name": a[1]})
    return out


def _db():
    return _G["DB"]


def _q(ctx, k, default=None):
    v = (ctx["q"].get(k) or [None])[0]
    return default if v in (None, "") else v


def _today():
    return dt.date.today().isoformat()


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _pct(v, what="Disc %"):
    p = int((Decimal(str(v or 0)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if p < 0 or p > 10000:
        raise ErpError(f"{what} must be between 0 and 100")
    return p


def _of(amount, hundredths):
    return int((Decimal(amount) * hundredths / 10000).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if hundredths else 0


def _share(total, part, whole):
    return int((Decimal(total) * part / whole).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if whole else 0


_ACC = {}
ACCOUNTS = (("pos_cash_account", "Cash at Counter", "asset", "1100", "1000", 1105),
            ("pos_short_account", "Counter Cash Short / Over", "expense", "5900", "5000", 5905))


def counter_accounts(db):
    """(Cash at Counter code, Counter Cash Short / Over code). Made once in the chart of accounts; the codes are kept in settings."""
    hit = _ACC.get(id(db))
    if hit:
        return hit
    out = []
    for key, name, typ, near, parent, start in ACCOUNTS:
        code = setting(db, key, "")
        if not (code and db.execute("SELECT 1 FROM account WHERE code=? AND is_group=0", (code,)).fetchone()):
            r = db.execute("SELECT code FROM account WHERE name=? AND type=? AND is_group=0", (name, typ)).fetchone()
            if r:
                code = r[0]
            else:
                p = db.execute("SELECT p.code FROM account a JOIN account p ON p.id=a.parent_id WHERE a.code=? AND p.is_group=1 AND p.type=?", (near, typ)).fetchone()
                pcode = p[0] if p else (parent if db.execute("SELECT 1 FROM account WHERE code=? AND is_group=1 AND type=?", (parent, typ)).fetchone() else None)
                code = next(str(c) for c in range(start, start + 90) if not db.execute("SELECT 1 FROM account WHERE code=?", (str(c),)).fetchone())
                A.create_account(db, "system", code, name, typ, pcode)
            db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES(?,?)", (key, code))
            db.commit()
        out.append(code)
    _ACC[id(db)] = (out[0], out[1])
    return out[0], out[1]


def ensure(db):
    cols = {r[1] for r in db.execute("PRAGMA table_info(invoice_line)")}
    for c in ("list_rate INT DEFAULT 0", "ldisc_pct INT DEFAULT 0", "ldisc_flat INT DEFAULT 0", "ldisc INT DEFAULT 0"):
        if c.split()[0] not in cols:
            db.execute("ALTER TABLE invoice_line ADD COLUMN " + c)
    db.executescript("""
CREATE TABLE IF NOT EXISTS counter_cash(id INTEGER PRIMARY KEY, cdate TEXT, username TEXT, counter TEXT, kind TEXT, amount INT DEFAULT 0,
  expected INT DEFAULT 0, note TEXT DEFAULT '', taken_by TEXT DEFAULT '', denoms TEXT DEFAULT '', by_user TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_ccash ON counter_cash(cdate, username);
CREATE TABLE IF NOT EXISTS pos_exchange(sr_id INT PRIMARY KEY, si_id INT, ts TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS mill_pickup(id INTEGER PRIMARY KEY, invoice_id INT UNIQUE, mill_id INT, status TEXT DEFAULT 'pending', pi_id INT,
  created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, billed_by TEXT DEFAULT '', billed_at TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS pos_receipt(id INTEGER PRIMARY KEY, rdate TEXT, username TEXT, counter TEXT, party_id INT, amount INT DEFAULT 0,
  journal_id INT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_posrcpt ON pos_receipt(rdate, username);
CREATE TABLE IF NOT EXISTS pos_customer(party_id INTEGER PRIMARY KEY, created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
""")
    ccols = {r[1] for r in db.execute("PRAGMA table_info(counter_cash)")}
    if "journal_id" not in ccols:
        db.execute("ALTER TABLE counter_cash ADD COLUMN journal_id INT")
    if "acct" not in ccols:                               # v13c: cash paid out of the drawer - the expense account or party it went to
        db.execute("ALTER TABLE counter_cash ADD COLUMN acct TEXT DEFAULT ''")
    icols = {r[1] for r in db.execute("PRAGMA table_info(invoice)")}
    for c in ("pay_method TEXT DEFAULT ''", "pay_ref TEXT DEFAULT ''"):      # v11t: how a counter bill was paid
        if c.split()[0] not in icols:
            db.execute("ALTER TABLE invoice ADD COLUMN " + c)
    if not setting(db, "pos_pay_methods", ""):
        rows = [{"label": l, "account": a} for l, a in PAY_DEFAULT if db.execute("SELECT 1 FROM account WHERE code=? AND is_group=0", (a,)).fetchone()]
        db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('pos_pay_methods',?)", (json.dumps(rows),))
    db.commit()
    _ACC.pop(id(db), None)
    counter_accounts(db)


def migrate_pos_cash(db):
    """POS bills saved before v11e went to Cash in Hand. Bills of a cashier's day that is not closed yet are moved to Cash at Counter
    (only the cash line of each bill changes account; amounts stay the same). Returns (bills moved, net amount in paisa)."""
    cash = counter_accounts(db)[0]
    ch = db.execute("SELECT id FROM account WHERE code='1100'").fetchone()
    ca = db.execute("SELECT id FROM account WHERE code=?", (cash,)).fetchone()
    if not ch or not ca:
        return 0, 0
    n = amt = 0
    for inv in db.execute("SELECT * FROM invoice WHERE kind_note IN ('POS','POSR') AND status='posted' AND cash_account='1100' AND journal_id IS NOT NULL").fetchall():
        if db.execute("SELECT 1 FROM counter_cash WHERE kind='close' AND cdate=? AND username=?", (inv["doc_date"], inv["created_by"])).fetchone():
            continue
        k = db.execute("UPDATE journal_line SET account_id=? WHERE journal_id=? AND account_id=?", (ca[0], inv["journal_id"], ch[0])).rowcount
        if k:
            db.execute("UPDATE invoice SET cash_account=? WHERE id=?", (cash, inv["id"]))
            n += 1; amt += inv["total"] if inv["doc_type"] == "SI" else -inv["total"]
    db.commit()
    return n, amt


# ---------------- who may give a discount ----------------
POLICIES = {"all": "Every counter user (never below cost)", "wholesale": "Only on the wholesale counter", "managers": "Only the owner / manager"}


def may_discount(db, user, counter):
    if auth.can(user, "approve"):
        return True
    pol = setting(db, "pos_discount", "all")
    if pol == "managers":
        return False
    if pol == "wholesale":
        return counter == "wholesale"
    return True


CREDIT_POLICIES = {"all": "Every counter user", "wholesale": "Only on the wholesale counter", "managers": "Only the owner / manager",
                   "off": "Nobody (no udhaar at the counter)"}


def may_credit(db, user, counter):
    pol = setting(db, "pos_credit", "all")
    if pol == "off":
        return False
    if auth.can(user, "approve"):
        return True
    if pol == "managers":
        return False
    if pol == "wholesale":
        return counter == "wholesale"
    return True


def _no_credit(db, user, counter):
    if not may_credit(db, user, counter):
        raise ErpError("You cannot give udhaar at this counter. Ask the owner / manager.")


# ---------------- udhaar customers ----------------
def _digits(s):
    return re.sub(r"\D", "", str(s or ""))


def _owes(db, party):
    """What the customer owes now (paisa), his advance, and the date of his oldest unpaid bill."""
    bills, adv = BL.open_items(db, party)
    op = [b for b in bills if b["open"] > 0]
    return sum(b["open"] for b in op), adv, (op[0]["date"] if op else None)


def _cust(db, p, today=None):
    due, adv, oldest = _owes(db, p)
    today = today or dt.date.today()
    return {"id": p["id"], "name": p["name"], "phone": p["phone"] or "", "owes": rs(due), "advance": rs(adv), "oldest": oldest or "",
            "days": (today - dt.date.fromisoformat(oldest)).days if oldest else 0, "limit": rs(p["credit_limit"] or 0),
            "credit_days": p["credit_days"] or 0}


def counter_customer_ids(db):
    return ({r[0] for r in db.execute("SELECT DISTINCT party_id FROM invoice WHERE kind_note='POS' AND party_id IS NOT NULL")} |
            {r[0] for r in db.execute("SELECT party_id FROM pos_customer")})


def customers(db, q="", limit=40):
    """Search by name or phone; with nothing typed: the counter's udhaar customers, the most owing first."""
    q = (q or "").strip()
    if q:
        dg = _digits(q)
        rows = db.execute("SELECT * FROM party WHERE kind='customer' AND active=1 AND (upper(name) LIKE ? OR (?<>'' AND "
                          "replace(replace(replace(COALESCE(phone,''),'-',''),' ',''),'+','') LIKE ?)) ORDER BY name LIMIT ?",
                          (f"%{q.upper()}%", dg if len(dg) >= 3 else "", f"%{dg}%", int(limit))).fetchall()
        return [_cust(db, p) for p in rows]
    ids = counter_customer_ids(db)
    rows = [db.execute("SELECT * FROM party WHERE id=? AND active=1", (i,)).fetchone() for i in ids]
    out = [_cust(db, p) for p in rows if p]
    out.sort(key=lambda x: (-x["owes"], x["name"]))
    return out[:200]


def add_customer(db, user, counter, name, phone):
    c = C.pick_counter(db, user, counter)
    _no_credit(db, user, c)
    name = " ".join(str(name or "").split()).upper()
    if len(name) < 3:
        raise ErpError("Type the customer's name")
    dg = _digits(phone)
    if len(dg) < 10:
        raise ErpError("Type the customer's mobile number (e.g. 0300-1234567)")
    for p in db.execute("SELECT id, name, phone FROM party WHERE kind='customer' AND phone IS NOT NULL AND phone<>''").fetchall():
        if _digits(p["phone"])[-10:] == dg[-10:]:
            raise ErpError(f"This number is already saved for {p['name']}. Choose him from the list.")
    if db.execute("SELECT 1 FROM party WHERE lower(name)=lower(?)", (name,)).fetchone():
        raise ErpError(f"A party named {name} already exists. Add the area or shop to the name, e.g. {name} MAIN MARKET.")
    ph = dg[:4] + "-" + dg[4:] if len(dg) == 11 and dg.startswith("0") else dg
    limit = to_paisa(setting(db, "pos_credit_limit", "0") or 0)
    pid = A.create_party(db, user["username"], name, "customer", ph, "", int(setting(db, "pos_credit_days", "2") or 0), rs(limit))
    db.execute("INSERT OR IGNORE INTO pos_customer(party_id, created_by) VALUES(?,?)", (pid, user["username"]))
    audit(db, user["username"], "pos.customer", f"{name} {ph}")
    db.commit()
    return _cust(db, db.execute("SELECT * FROM party WHERE id=?", (pid,)).fetchone())


def customer(db, pid):
    p = I._party(db, int(pid), ("customer",))
    ob = BL.open_bills(db, p["id"])
    out = _cust(db, p)
    out["bills"] = [{"bill_line_id": b["bill_line_id"], "bill": b["invoice"] or b["vno"], "date": b["date"], "due_date": b["due_date"],
                     "amount": b["amount"], "open": b["open"], "days_late": b["days_late"]} for b in ob["bills"]]
    out["receipts"] = [{"id": r["id"], "date": r["rdate"], "amount": rs(r["amount"]), "by": r["username"]} for r in
                       db.execute("SELECT r.* FROM pos_receipt r JOIN journal j ON j.id=r.journal_id WHERE r.party_id=? AND j.voided=0 ORDER BY r.id DESC LIMIT 5", (p["id"],))]
    return out


def receive(db, user, counter, party_id, amount, allocations=None):
    """Udhaar paid back at the counter: Dr Cash at Counter, Cr the customer, against the bills chosen (oldest first if none chosen)."""
    c = C.pick_counter(db, user, counter)
    p = I._party(db, int(party_id), ("customer",))
    amt = to_paisa(amount)
    if amt <= 0:
        raise ErpError("Type the cash received")
    bills, adv = BL.open_items(db, p)
    op = [b for b in bills if b["open"] > 0]
    due = sum(b["open"] for b in op)
    if due <= 0:
        raise ErpError(f"{p['name']} owes nothing now")
    if amt > due:
        raise ErpError(f"{p['name']} owes only Rs {rs(due):,.0f}")
    alloc = [{"bill_line_id": int(a.get("bill_line_id") or 0), "amount": to_paisa(a.get("amount"))} for a in (allocations or []) if to_paisa(a.get("amount")) > 0]
    if not alloc:
        left = amt
        for b in op:
            if left <= 0:
                break
            v = min(b["open"], left); alloc.append({"bill_line_id": b["line_id"], "amount": v}); left -= v
    if sum(a["amount"] for a in alloc) != amt:
        raise ErpError("The amounts put against the bills must add up to the cash received")
    cash = counter_accounts(db)[0]
    try:
        rid = db.execute("INSERT INTO pos_receipt(rdate, username, counter, party_id, amount) VALUES(?,?,?,?,?)", (_today(), user["username"], c, p["id"], amt)).lastrowid
        jid = A.receipt(db, user["username"], _today(), p["id"], rs(amt), cash, f"Udhaar received at the {C.COUNTERS[c].lower()} from {p['name']}",
                        allocations=[{"bill_line_id": a["bill_line_id"], "amount": rs(a["amount"])} for a in alloc])
        db.execute("UPDATE pos_receipt SET journal_id=? WHERE id=?", (jid, rid))
        audit(db, user["username"], "pos.udhaar_received", f"{p['name']} Rs {rs(amt):,.2f}")
        db.commit()
    except Exception:
        db.rollback(); raise
    left = _owes(db, p)[0]
    return {"id": rid, "customer": p["name"], "amount": rs(amt), "owes": rs(left)}


def udhaar_list(db, everyone=False):
    """Who owes how much: the counter's udhaar customers (or every customer), the most owing first."""
    if everyone:
        rows = db.execute("SELECT * FROM party WHERE kind='customer' AND active=1").fetchall()
    else:
        rows = [r for r in (db.execute("SELECT * FROM party WHERE id=? AND active=1", (i,)).fetchone() for i in counter_customer_ids(db)) if r]
    today = dt.date.today()
    out = [x for x in (_cust(db, p, today) for p in rows) if x["owes"] > 0 or (not everyone)]
    for x in out:
        lr = db.execute("SELECT MAX(rdate) FROM pos_receipt WHERE party_id=?", (x["id"],)).fetchone()[0]
        x["last_paid"] = lr or ""
    out.sort(key=lambda x: (-x["owes"], x["name"]))
    return {"rows": out, "total": round(sum(x["owes"] for x in out), 2), "count": len([x for x in out if x["owes"] > 0]), "everyone": bool(everyone)}


# ---------------- sale with a discount on each item ----------------
def price_lines(db, counter, lines, allow_disc):
    bk = C.Book(db)
    out = []
    for l in lines or []:
        it = C._item_by(db, l.get("barcode"), l.get("item_id"))
        lab = I._label(it)
        q = to_milli(l.get("qty") or 0)
        if q <= 0:
            raise ErpError(f"Quantity of {lab} must be above zero")
        pr, fl = C._checked(bk, it, counter)
        price = pr["price"]
        amt = C._amt(q, price)
        dp = _pct(l.get("disc_pct"), f"Disc % of {lab}")
        flat = to_paisa(l.get("disc_flat") or 0)
        if flat < 0:
            raise ErpError(f"Flat discount of {lab} cannot be below zero")
        disc = _of(amt, dp) + flat
        if disc and not allow_disc:
            raise ErpError("You cannot give a discount at this counter. Ask the owner / manager.")
        if disc and disc >= amt:
            raise ErpError(f"Discount on {lab} cannot be the whole amount")
        least = C._amt_up(q, fl)
        if disc and amt - disc < least:
            raise ErpError(f"Discount on {lab} is too high: it would sell below purchase + transport cost (lowest Rs {rs(least):,.2f} for this line)")
        out.append({"it": it, "q": q, "price": price, "amt": amt, "dp": dp, "flat": flat, "disc": disc, "net": amt - disc, "least": least})
    if not out:
        raise ErpError("The bill is empty")
    return out


def _fix_lines(db, inv_id, rows, extra):
    """Each line keeps its own discount; the bill discount (extra) is shared over the lines. The total stays the bill total."""
    ids = [r[0] for r in db.execute("SELECT id FROM invoice_line WHERE invoice_id=? ORDER BY id", (inv_id,))]
    if len(ids) != len(rows):
        return
    whole = sum(r["net"] for r in rows)
    shares = [_share(extra, r["net"], whole) for r in rows]
    if shares:
        big = max(range(len(rows)), key=lambda i: rows[i]["net"])
        shares[big] += extra - sum(shares)
    for lid, r, s in zip(ids, rows, shares):
        db.execute("UPDATE invoice_line SET net=?, list_rate=?, ldisc_pct=?, ldisc_flat=?, ldisc=? WHERE id=?",
                   (r["net"] - s, r["price"], r["dp"], r["flat"], r["disc"], lid))


def mills(db):
    """Vendors the customer can lift goods from (suppliers); the default is set in settings, else the first one."""
    rows = [{"id": r[0], "name": r[1]} for r in db.execute("SELECT id, name FROM party WHERE kind='supplier' AND active=1 ORDER BY name")]
    d = setting(db, "pos_default_mill", "")
    if not (d and any(str(r["id"]) == str(d) for r in rows)):
        d = rows[0]["id"] if rows else ""
    return rows, (int(d) if str(d).isdigit() else None)


def _sale_no_stock(db, username, rows, disc, total, cash_code, narration):
    """Counter bill whose goods are lifted at the mill: sale and cash are booked, the shop's stock is not touched (cost comes later)."""
    date = A._date(_today()); A.check_open(db, date)
    g = I._godown(db, C.pos_godown(db))
    sub = sum(r["amt"] for r in rows)
    num = I._number(db, "SI")
    iid = db.execute("INSERT INTO invoice(doc_type,number,doc_date,party_id,godown_id,due_date,subtotal,discount,total,paid,cash_account,narration,created_by,credit_days) "
                     "VALUES('SI',?,?,NULL,?,?,?,?,?,?,?,?,?,0)", (num, date, g["id"], date, sub, disc, total, total, cash_code, narration, username)).lastrowid
    for r in rows:
        db.execute("INSERT INTO invoice_line(invoice_id,item_id,qty,rate,amount,net,cost) VALUES(?,?,?,?,?,?,0)", (iid, r["it"]["id"], r["q"], r["price"], r["amt"], r["amt"]))
    jid = A.post(db, username, date, "SI", f"Sale invoice {narration}", [{"account": cash_code, "debit": rs(total)}, {"account": "4100", "credit": rs(total)}],
                 ref_type="invoice", ref_id=iid, commit=False)
    db.execute("UPDATE invoice SET journal_id=? WHERE id=?", (jid, iid))
    audit(db, username, "invoice.create", f"{num} {rs(total):,.2f} mill pickup")
    return {"id": iid, "number": num, "total": rs(total), "warnings": []}


def sale(db, user, counter, lines, bill_disc=0, cash=None, return_id=None, mill_id=None, party_id=None, pay_method=None, pay_ref=""):
    c = C.pick_counter(db, user, counter)
    mill = cust = None
    if party_id not in (None, "", 0, "0"):
        _no_credit(db, user, c)
        cust = I._party(db, int(party_id), ("customer",))
        if mill_id not in (None, "", 0, "0"):
            raise ErpError("A mill pickup bill must be paid in cash. It cannot go on udhaar.")
        if return_id:
            raise ErpError("An udhaar bill cannot be an exchange. Give the cash back for the return, then make the udhaar bill.")
    if mill_id not in (None, "", 0, "0"):
        mill = I._party(db, int(mill_id), ("supplier",))
        if return_id:
            raise ErpError("A mill pickup bill cannot be an exchange. Give the cash back for the return, then make the mill pickup bill.")
    allow = may_discount(db, user, c)
    rows = price_lines(db, c, lines, allow)
    sub = sum(r["amt"] for r in rows); ldisc = sum(r["disc"] for r in rows); after = sub - ldisc
    bd = to_paisa(bill_disc or 0)
    if bd < 0:
        raise ErpError("Discount cannot be below zero")
    if bd and not allow:
        raise ErpError("You cannot give a discount at this counter. Ask the owner / manager.")
    if bd and bd >= after:
        raise ErpError("Discount cannot be the whole bill")
    total = after - bd
    least = sum(r["least"] for r in rows)
    if (ldisc or bd) and total < least:
        why = "Discount is too high: the bill would go below purchase + transport cost."
        if auth.can(user, "approve"):
            why += f" The most discount on this bill is Rs {rs(max(sub - least, 0)):,.0f}."
        raise ErpError(why)
    credit, sr = 0, None
    if return_id:
        sr = db.execute("SELECT * FROM invoice WHERE id=? AND doc_type='SR' AND kind_note='POSR' AND status='posted'", (int(return_id),)).fetchone()
        if not sr:
            raise ErpError("That return was not found")
        if db.execute("SELECT 1 FROM pos_exchange WHERE sr_id=?", (sr["id"],)).fetchone():
            raise ErpError(f"Return {sr['number']} is already used in an exchange")
        if sr["created_by"] != user["username"] and not auth.can(user, "approve"):
            raise ErpError("This return was made by another user")
        credit = sr["total"]
    due = total - credit
    pm, ref = None, (pay_ref or "").strip()[:40]
    if pay_method not in (None, "", "0", 0, "cash"):                 # v11t: Easypaisa / JazzCash / bank transfer / card
        pm = next((m for m in pay_methods(db) if m["key"] == str(pay_method)), None)
        if not pm:
            raise ErpError("This payment method is not set up. Choose Cash, or set it in Counter cash report.")
        if sr:
            raise ErpError("An exchange is settled in cash only")
    acc = pm["account"] if pm else counter_accounts(db)[0]
    paid_by = (f" - paid by {pm['label']}" + (f" ref {ref}" if ref else "")) if pm else ""
    if cust:
        cash_p = 0 if cash in (None, "") else to_paisa(cash)
        if cash_p < 0:
            raise ErpError("Cash cannot be below zero")
        paid = min(cash_p, total)
    else:
        cash_p = max(due, 0) if (cash in (None, "") or pm) else to_paisa(cash)
        if due > 0 and cash_p < due:
            raise ErpError(f"Cash received {rs(cash_p):,.0f} is less than the amount due {rs(due):,.0f}")
        paid = total
    inv = [{"item_id": r["it"]["id"], "qty": qn(r["q"]), "rate": rs(r["price"])} for r in rows]
    try:
        if mill:
            res = _sale_no_stock(db, user["username"], rows, ldisc + bd, total, acc, C.COUNTERS[c] + " - mill pickup from " + mill["name"] + paid_by)
        else:
            res = I.create_invoice(db, user["username"], "SI", _today(), C.pos_godown(db), inv, party_id=cust["id"] if cust else None, paid=rs(paid),
                                   cash_account=acc, discount=rs(ldisc + bd),
                                   narration=C.COUNTERS[c] + (f" (exchange for {sr['number']})" if sr else "") + (f" - udhaar of {cust['name']}" if cust else "") + paid_by,
                                   allow_short=C.allow_short(db), commit=False)
        _fix_lines(db, res["id"], rows, bd)
        db.execute("UPDATE invoice SET kind_note='POS', counter=?, created_at=? WHERE id=?", (c, _now(), res["id"]))
        if pm:
            db.execute("UPDATE invoice SET pay_method=?, pay_ref=? WHERE id=?", (pm["label"], ref, res["id"]))
        if sr:
            db.execute("INSERT INTO pos_exchange(sr_id, si_id) VALUES(?,?)", (sr["id"], res["id"]))
        if mill:
            db.execute("INSERT INTO mill_pickup(invoice_id, mill_id, created_by) VALUES(?,?,?)", (res["id"], mill["id"], user["username"]))
        db.commit()
    except Exception:
        db.rollback(); raise
    change = (cash_p - paid) if cust else (cash_p - due if due > 0 else -due)
    out = {**res, "counter": c, "subtotal": rs(sub), "line_discount": rs(ldisc), "discount": rs(bd), "total": rs(total), "credit": rs(credit),
           "return_number": sr["number"] if sr else "", "due": rs(due), "cash": rs(cash_p), "change": rs(change), "mill": mill["name"] if mill else "", "pay_method": pm["label"] if pm else "Cash"}
    if cust:
        out.update(customer=cust["name"], paid=rs(paid), udhaar=rs(total - paid), owes=rs(_owes(db, cust)[0]))
    return out


# ---------------- mill pickup: the accountant enters the mill's purchase rate ----------------
def _mill_pickup(db, invoice_id):
    return db.execute("SELECT * FROM mill_pickup WHERE invoice_id=?", (invoice_id,)).fetchone()


def mill_pickups(db, status="pending", limit=200):
    out = []
    q = "SELECT m.*, i.number, i.doc_date, i.total, i.status ist, i.counter, p.name mill FROM mill_pickup m JOIN invoice i ON i.id=m.invoice_id LEFT JOIN party p ON p.id=m.mill_id "
    q += "WHERE m.status=? " + ("AND i.status='posted' " if status == "pending" else "") + "ORDER BY m.id " + ("ASC" if status == "pending" else "DESC") + " LIMIT ?"
    for m in db.execute(q, (status, int(limit))).fetchall():
        lines = [{"line_id": l["id"], "item_id": l["item_id"], "item": I._label(l) + f" ({l['unit']})", "qty": qn(l["qty"]), "rate": rs(l["list_rate"] or l["rate"]),
                  "net": rs(l["net"]), "cost": rs(l["cost"])}
                 for l in db.execute("SELECT l.*, it.name, it.brand, it.weight_kg, it.unit FROM invoice_line l JOIN item it ON it.id=l.item_id WHERE l.invoice_id=? ORDER BY l.id",
                                     (m["invoice_id"],))]
        pi = db.execute("SELECT number, total FROM invoice WHERE id=?", (m["pi_id"],)).fetchone() if m["pi_id"] else None
        out.append({"id": m["id"], "invoice_id": m["invoice_id"], "bill": m["number"], "date": m["doc_date"], "counter": C.COUNTERS.get(m["counter"] or "", m["counter"] or ""),
                    "by": m["created_by"], "mill_id": m["mill_id"], "mill": m["mill"] or "", "sale_total": rs(m["total"]), "lines": lines, "status": m["status"],
                    "pi": pi[0] if pi else "", "pi_total": rs(pi[1]) if pi else 0, "billed_by": m["billed_by"], "billed_at": m["billed_at"]})
    return out


def mill_bill(db, user, pid, rates, mill_id=None, vendor_inv="", credit_days=None):
    """Book the purchase from the mill for one mill pickup bill: purchase invoice from the mill (rates typed by the accountant), and the same
    goods go out to the customer at that cost, so the shop's stock stays the same and the bill's profit becomes right."""
    m = db.execute("SELECT * FROM mill_pickup WHERE id=?", (int(pid),)).fetchone()
    if not m:
        raise ErpError("Mill pickup not found")
    if m["status"] != "pending":
        raise ErpError("The purchase for this mill pickup is already entered")
    inv = db.execute("SELECT * FROM invoice WHERE id=?", (m["invoice_id"],)).fetchone()
    if not inv or inv["status"] != "posted":
        raise ErpError("This counter bill is cancelled")
    mill = I._party(db, int(mill_id or m["mill_id"]), ("supplier",))
    lines = db.execute("SELECT l.*, it.name, it.brand, it.weight_kg FROM invoice_line l JOIN item it ON it.id=l.item_id WHERE l.invoice_id=? ORDER BY l.id", (inv["id"],)).fetchall()
    rates = {str(k): v for k, v in (rates or {}).items()}
    pil = []
    for l in lines:
        r = rates.get(str(l["id"]))
        if to_paisa(r or 0) <= 0:
            raise ErpError(f"Enter the mill's purchase rate of {I._label(l)}")
        pil.append({"item_id": l["item_id"], "qty": qn(l["qty"]), "rate": r})
    day = _today()
    try:
        res = I.create_invoice(db, user, "PI", day, inv["godown_id"], pil, party_id=mill["id"], paid=0,
                               narration=f"Mill pickup: goods lifted at the mill by the customer of counter bill {inv['number']}", credit_days=credit_days, commit=False)
        db.execute("UPDATE invoice SET kind_note='MILLPU', vendor_inv=? WHERE id=?", ((vendor_inv or "").strip()[:60], res["id"]))
        total = 0
        for l, p in zip(lines, db.execute("SELECT * FROM invoice_line WHERE invoice_id=? ORDER BY id", (res["id"],)).fetchall()):
            v = p["cost"] or p["net"]
            I._move(db, p["item_id"], inv["godown_id"], -p["qty"], -v, day, "MPU", res["id"], "Mill pickup: from the mill straight to the customer of " + inv["number"])
            db.execute("UPDATE invoice_line SET cost=? WHERE id=?", (v, l["id"]))
            total += v
        A.post(db, user, day, "JV", f"Mill pickup {inv['number']}: goods from {mill['name']} went straight to the customer",
               [{"account": "5100", "debit": rs(total)}, {"account": "1410", "credit": rs(total)}], ref_type="mill_pickup", ref_id=m["id"], commit=False)
        db.execute("UPDATE mill_pickup SET status='billed', pi_id=?, mill_id=?, billed_by=?, billed_at=? WHERE id=?", (res["id"], mill["id"], user, _now(), m["id"]))
        audit(db, user, "pos.mill_pickup", f"{inv['number']} -> {res['number']} {mill['name']} Rs {rs(total):,.2f}")
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"id": res["id"], "number": res["number"], "total": res["total"], "bill": inv["number"], "mill": mill["name"]}


def _mill_undo(db, user, m, pi):
    """Before the mill's purchase invoice is voided: the goods that went straight to the customer are put back on that invoice (so voiding it
    leaves the shop's stock as it was), the cost entry is reversed, and the counter bill waits for its mill rate again. No commit here."""
    for mv in db.execute("SELECT * FROM stock_move WHERE doc_type='MPU' AND doc_id=?", (pi["id"],)).fetchall():
        I._move(db, mv["item_id"], mv["godown_id"], -mv["qty"], -mv["value"], pi["doc_date"], "VOID", pi["id"], "void mill pickup " + pi["number"])
    for j in db.execute("SELECT * FROM journal WHERE ref_type='mill_pickup' AND ref_id=? AND voided=0 AND reversal_of IS NULL", (m["id"],)).fetchall():
        amt = db.execute("SELECT COALESCE(SUM(debit),0) FROM journal_line WHERE journal_id=?", (j["id"],)).fetchone()[0]
        if amt:
            rid = A.post(db, user, j["vdate"], "VOID", f"Void of {j['vno']}", [{"account": "1410", "debit": rs(amt)}, {"account": "5100", "credit": rs(amt)}],
                         ref_type="mill_pickup", ref_id=m["id"], commit=False, reversal_of=j["id"])
            db.execute("UPDATE journal SET reversal_of=? WHERE id=?", (j["id"], rid))
        db.execute("UPDATE journal SET voided=1 WHERE id=?", (j["id"],))
    db.execute("UPDATE invoice_line SET cost=0 WHERE invoice_id=?", (m["invoice_id"],))
    db.execute("UPDATE mill_pickup SET status='pending', pi_id=NULL, billed_by='', billed_at='' WHERE id=?", (m["id"],))
    audit(db, user, "pos.mill_pickup", f"{pi['number']} voided: the counter bill waits for its mill rate again")


def _closed_after(db, inv):
    """v11v: a counter bill (or counter return) whose cash was already counted at the counter closing cannot be deleted:
    the money is in Cash in Hand now, and the drawer of that day would go wrong."""
    if (inv["kind_note"] or "") not in ("POS", "POSR") or not inv["paid"] or inv["cash_account"] != counter_accounts(db)[0]:
        return
    made = ((inv["created_at"] if "created_at" in inv.keys() else "") or "")[:19]
    for c in db.execute("SELECT ts FROM counter_cash WHERE kind='close' AND cdate=? AND username=? ORDER BY id", (inv["doc_date"], inv["created_by"])).fetchall():
        t = local_ts(c["ts"]) or ""
        if not made or t >= made:
            raise ErpError(f"{inv['number']} was counted when {inv['created_by']}'s counter was closed at {t[11:16]}, so it cannot be deleted now. "
                           + ("Make a sale return at the counter (POS sale return) so the refund comes out of the drawer." if inv["doc_type"] == "SI"
                              else "Make the sale again at the counter."))


def _void_guard(orig):
    """Voiding a mill pickup bill or its purchase from the mill keeps the shop's stock right."""
    def void_invoice(db, user, invoice_id):
        inv = db.execute("SELECT * FROM invoice WHERE id=?", (int(invoice_id),)).fetchone()
        m = None
        if inv is not None and inv["status"] == "posted":
            _closed_after(db, inv)
            if inv["doc_type"] == "SI":
                b = db.execute("SELECT m.status, p.number FROM mill_pickup m LEFT JOIN invoice p ON p.id=m.pi_id WHERE m.invoice_id=?", (inv["id"],)).fetchone()
                if b and b["status"] == "billed":
                    raise ErpError(f"{inv['number']} is a mill pickup bill and its purchase from the mill ({b['number']}) is entered. Void {b['number']} first.")
            elif inv["doc_type"] == "PI":
                m = db.execute("SELECT * FROM mill_pickup WHERE pi_id=? AND status='billed'", (inv["id"],)).fetchone()
        if m is None:
            return orig(db, user, invoice_id)
        try:
            _mill_undo(db, user, m, inv)
            return orig(db, user, invoice_id)
        except Exception:
            db.rollback(); raise
    void_invoice._v11g = True
    return void_invoice


# ---------------- sale return at the counter ----------------
def _num_forms(prefix, s, tag):
    """v14a: a typed bill number in full: 12 -> SI-000012 and SI-S00012 (the shop server's series first on the shop server); S12 -> SI-S00012."""
    s = str(s or "").strip().upper()
    if s.isdigit():
        a, b = f"{prefix}-{int(s):06d}", f"{prefix}-S{int(s):05d}"
        return [b, a] if tag else [a, b]
    if s[:1] == "S" and s[1:].isdigit():
        return [f"{prefix}-S{int(s[1:]):05d}"]
    return []


def _bill(db, s):
    s = str(s or "").strip().upper()
    if not s:
        raise ErpError("Type the bill number")
    cands = [s] + _num_forms("SI", s, site_tag(db))          # v14a: 12 -> SI-000012 / SI-S00012 (shop server series)
    for n in cands:
        r = db.execute("SELECT * FROM invoice WHERE number=? AND doc_type='SI'", (n,)).fetchone()
        if r:
            break
    else:
        r = db.execute("SELECT * FROM invoice WHERE id=? AND doc_type='SI'", (int(s),)).fetchone() if s.isdigit() else None
    if not r:
        raise ErpError(f"Bill {s} not found")
    if r["status"] != "posted":
        raise ErpError(f"Bill {r['number']} is cancelled")
    if r["party_id"] and r["kind_note"] != "POS":
        raise ErpError(f"Bill {r['number']} is a customer's credit bill. Make its return from Sales > Sale return.")
    if _mill_pickup(db, r["id"]):
        raise ErpError(f"Bill {r['number']} was a mill pickup (the goods came from the mill). It cannot be returned at the counter; ask the owner.")
    return r


def _bill_items(db, inv):
    """Per item on the bill: sold qty, money actually paid (after the discounts), list rate, and what is already returned."""
    items = {}
    for l in db.execute("SELECT l.*, it.name, it.brand, it.weight_kg, it.unit, it.barcode FROM invoice_line l JOIN item it ON it.id=l.item_id "
                        "WHERE l.invoice_id=? ORDER BY l.id", (inv["id"],)):
        x = items.setdefault(l["item_id"], {"item_id": l["item_id"], "item": I._label(l) + f" ({l['unit']})", "barcode": l["barcode"] or "",
                                            "unit": l["unit"], "q": 0, "paid": 0, "rate": l["list_rate"] or l["rate"], "disc": 0})
        x["q"] += l["qty"]; x["paid"] += l["net"]; x["disc"] += (l["amount"] - l["net"])
    for iid, x in items.items():
        x["back"] = I._returned(db, inv["id"], iid)
    return items


def bill_for_return(db, number):
    inv = _bill(db, number)
    items = _bill_items(db, inv)
    cu = db.execute("SELECT name FROM party WHERE id=?", (inv["party_id"],)).fetchone() if inv["party_id"] else None
    return {"id": inv["id"], "number": inv["number"], "date": inv["doc_date"], "counter": inv["counter"] if "counter" in inv.keys() else "",
            "total": rs(inv["total"]), "by": inv["created_by"], "customer": cu[0] if cu else "",
            "lines": [{"item_id": x["item_id"], "item": x["item"], "barcode": x["barcode"], "unit": x["unit"], "sold": qn(x["q"]), "returned": qn(x["back"]),
                       "can_return": qn(max(x["q"] - x["back"], 0)), "rate": rs(_paid_unit(x["paid"], x["q"])), "list_rate": rs(x["rate"]), "disc": rs(x["disc"]),
                       "paid_rate": round(x["paid"] / 100 * 1000 / x["q"], 2) if x["q"] else 0} for x in items.values()]}


def _paid_unit(paid, qty):
    """v17qf: the price paid for one unit (paisa), rounded up so that the return of the whole quantity gives back exactly what was paid."""
    return int((Decimal(paid) * 1000 / qty).to_integral_value(rounding=ROUND_CEILING)) if qty else 0


def last_sale(db, item_id):
    return db.execute("SELECT l.*, i.number, i.doc_date FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE i.doc_type='SI' AND i.kind_note='POS' "
                      "AND i.status='posted' AND l.item_id=? AND l.qty>0 ORDER BY i.id DESC, l.id DESC LIMIT 1", (int(item_id),)).fetchone()


def item_for_return(db, user, counter, barcode=None, item_id=None, bill_id=None):
    c = C.pick_counter(db, user, counter)
    it = C._item_by(db, barcode, item_id)
    out = {"item_id": it["id"], "item": I._label(it) + f" ({it['unit']})", "barcode": it["barcode"] or "", "unit": it["unit"]}
    if bill_id:
        inv = db.execute("SELECT * FROM invoice WHERE id=?", (int(bill_id),)).fetchone()
        x = _bill_items(db, inv).get(it["id"]) if inv else None
        if not x:
            raise ErpError(f"{I._label(it)} is not on bill {inv['number'] if inv else ''}")
        out.update(rate=rs(_paid_unit(x["paid"], x["q"])), list_rate=rs(x["rate"]), paid_rate=round(x["paid"] / 100 * 1000 / x["q"], 2), sold=qn(x["q"]), returned=qn(x["back"]),
                   can_return=qn(max(x["q"] - x["back"], 0)), source="bill " + inv["number"])
        return out
    ls = last_sale(db, it["id"])
    if ls:
        out.update(rate=rs(_paid_unit(ls["net"], ls["qty"])), list_rate=rs(ls["list_rate"] or ls["rate"]), paid_rate=round(ls["net"] / 100 * 1000 / ls["qty"], 2),
                   source=f"last sale {ls['number']} ({ls['doc_date']})")
    else:
        pr = C.Book(db).price(it, c)
        out.update(rate=rs(pr["price"]), paid_rate=rs(pr["price"]), source="today's rate (never sold at the counter)")
    return out


def _hand_rate(user, line, lab):
    """06-11-2026: at the counter return (F4) the owner, admin or manager may type the rate by hand (any rate, 0 or more).
    Everyone else gets the rate the goods were sold at, as before."""
    v = (line or {}).get("rate")
    if v is None or str(v).strip() == "":
        return None
    parts = re.split(r"[+,\s]+", str((user or {}).get("role") or "").lower())
    if not any(p in ("owner", "admin", "manager") for p in parts):
        return None
    try:
        p = to_paisa(v)
    except Exception:
        raise ErpError(f"{lab}: return rate is not a number")
    if p < 0:
        raise ErpError(f"{lab}: return rate cannot be below zero")
    return p


def make_return(db, user, counter, lines, bill_id=None, mode="cash"):
    c = C.pick_counter(db, user, counter)
    inv = items = None
    if bill_id:
        inv = db.execute("SELECT * FROM invoice WHERE id=? AND doc_type='SI' AND status='posted'", (int(bill_id),)).fetchone()
        if not inv:
            raise ErpError("Bill not found")
        if _mill_pickup(db, inv["id"]):
            raise ErpError(f"Bill {inv['number']} was a mill pickup. It cannot be returned at the counter.")
        if inv["party_id"] and inv["kind_note"] != "POS":
            raise ErpError(f"Bill {inv['number']} is a customer's credit bill. Make its return from Sales > Sale return.")
        items = _bill_items(db, inv)
    bk, rows = C.Book(db), []
    by_hand = []
    for l in lines or []:
        it = C._item_by(db, l.get("barcode"), l.get("item_id"))
        lab = I._label(it)
        q = to_milli(l.get("qty") or 0)
        if q <= 0:
            continue
        if inv is not None:
            x = items.get(it["id"])
            if not x:
                raise ErpError(f"{lab} is not on bill {inv['number']}")
            if x["back"] + q > x["q"]:
                raise ErpError(f"{lab}: only {qn(x['q'] - x['back']):g} can still be returned on {inv['number']} (sold {qn(x['q']):g})")
            x["back"] += q
            rate, refund = _paid_unit(x["paid"], x["q"]), _share(x["paid"], q, x["q"])      # v17qf: at the price it was sold at
        else:
            ls = last_sale(db, it["id"])
            if ls:
                rate, refund = _paid_unit(ls["net"], ls["qty"]), _share(ls["net"], q, ls["qty"])     # v17qf
            else:
                rate = bk.price(it, c)["price"]; refund = C._amt(q, rate)
        hand = _hand_rate(user, l, lab)          # 06-11-2026: owner / admin / manager may type the return rate by hand
        if hand is not None and hand != rate:
            rate, refund = hand, C._amt(q, hand)
            by_hand.append(f"{lab} @ {rs(hand):,.2f}")
        amt = C._amt(q, rate)
        refund = min(refund, amt)
        rows.append({"it": it, "q": q, "price": rate, "amt": amt, "net": refund, "dp": 0, "flat": amt - refund, "disc": amt - refund})
    if not rows:
        raise ErpError("Enter the quantity coming back")
    sub = sum(r["amt"] for r in rows); total = sum(r["net"] for r in rows)
    cust = I._party(db, inv["party_id"], ("customer",)) if inv is not None and inv["party_id"] else None
    if cust:
        mode = "udhaar"          # the return of an udhaar bill is taken off what the customer owes; no cash goes out
    res = I.create_invoice(db, user["username"], "SR", _today(), C.pos_godown(db),
                           [{"item_id": r["it"]["id"], "qty": qn(r["q"]), "rate": rs(r["price"])} for r in rows], party_id=cust["id"] if cust else None,
                           paid=0 if cust else rs(total), cash_account=counter_accounts(db)[0], discount=rs(sub - total),
                           narration="Counter return" + (f" of {inv['number']}" if inv else "") + (f" - taken off the udhaar of {cust['name']}" if cust else ""),
                           ref_invoice_id=inv["id"] if inv else None, commit=False)
    try:
        _fix_lines(db, res["id"], rows, 0)
        db.execute("UPDATE invoice SET kind_note='POSR', counter=?, created_at=? WHERE id=?", (c, _now(), res["id"]))
        audit(db, user["username"], "pos.return", f"{res['number']} Rs {rs(total):,.2f}" + (f" of {inv['number']}" if inv else "") + (" exchange" if mode == "exchange" else "")
              + (f" udhaar of {cust['name']}" if cust else "") + (" | rate by hand: " + "; ".join(by_hand) if by_hand else ""))
        db.commit()
    except Exception:
        db.rollback(); raise
    out = {**res, "total": rs(total), "mode": mode if mode in ("exchange", "udhaar") else "cash", "bill": inv["number"] if inv else ""}
    if cust:
        ow = _owes(db, cust)
        out.update(customer=cust["name"], owes=rs(ow[0]), advance=rs(ow[1]))
    return out


# ---------------- counter cash drawer ----------------
def cash_summary(db, username, day=None):
    day = day or _today()
    cash = counter_accounts(db)[0]
    # paid = the cash taken on the bill itself (the whole bill for a walk-in customer, the part paid now for an udhaar bill)
    ns, sales, nu, given = db.execute("SELECT COUNT(*), COALESCE(SUM(paid),0), COALESCE(SUM(CASE WHEN party_id IS NOT NULL THEN 1 ELSE 0 END),0), "
                                      "COALESCE(SUM(total-paid),0) FROM invoice WHERE kind_note='POS' AND doc_type='SI' AND status='posted' "
                                      "AND doc_date=? AND created_by=? AND cash_account=?", (day, username, cash)).fetchone()
    nr, rets = db.execute("SELECT COUNT(*), COALESCE(SUM(paid),0) FROM invoice WHERE kind_note='POSR' AND doc_type='SR' AND status='posted' "
                          "AND doc_date=? AND created_by=? AND cash_account=? AND paid>0", (day, username, cash)).fetchone()
    nrc, recv = db.execute("SELECT COUNT(*), COALESCE(SUM(r.amount),0) FROM pos_receipt r JOIN journal j ON j.id=r.journal_id "
                           "WHERE r.rdate=? AND r.username=? AND j.voided=0", (day, username)).fetchone()
    nonc = [{"method": r[0] or "Other", "bills": r[1], "amount": rs(r[2])} for r in db.execute(       # v11t: paid by Easypaisa / bank / card: not in the drawer
        "SELECT pay_method, COUNT(*), COALESCE(SUM(paid),0) FROM invoice WHERE kind_note='POS' AND doc_type='SI' AND status='posted' "
        "AND doc_date=? AND created_by=? AND cash_account<>? AND paid>0 GROUP BY pay_method ORDER BY pay_method", (day, username, cash))]
    entries = db.execute("SELECT * FROM counter_cash WHERE cdate=? AND username=? ORDER BY id", (day, username)).fetchall()
    opening = sum(e["amount"] for e in entries if e["kind"] == "open")
    pickups = sum(e["amount"] for e in entries if e["kind"] == "pickup")
    paid = sum(e["amount"] for e in entries if e["kind"] == "paid")      # v13c: cash paid out of the drawer (expense, supplier, vehicle)
    close = [e for e in entries if e["kind"] == "close"]
    moved = sum(e["expected"] for e in close)              # at every closing the whole drawer is moved out of Cash at Counter
    expected = opening + sales + recv - rets - pickups - paid - moved
    last = close[-1] if close else None
    after = [e for e in entries if not last or e["id"] > last["id"]]
    return {"date": day, "user": username, "account": cash, "opening": rs(opening), "opened": any(e["kind"] == "open" for e in after),
            "bills": ns, "sales": rs(sales), "non_cash": nonc, "returns_count": nr, "returns": rs(rets), "taken_out": rs(pickups), "paid_out": rs(paid),
            "udhaar_bills": nu, "udhaar_given": rs(given), "received_count": nrc, "received": rs(recv),
            "moved": rs(sum(e["amount"] for e in close)), "short_over": rs(sum(e["amount"] - e["expected"] for e in close)), "expected": rs(expected),
            "closed": bool(last), "counted": rs(last["amount"]) if last else None, "close_expected": rs(last["expected"]) if last else None,
            "difference": rs(last["amount"] - last["expected"]) if last else None, "close_id": last["id"] if last else None,
            "entries": [{"id": e["id"], "time": (local_ts(e["ts"]) or "")[11:16], "kind": e["kind"], "amount": rs(e["amount"]), "taken_by": e["taken_by"] or "",
                         "note": e["note"] or "", "by": e["by_user"] or "", "expected": rs(e["expected"]), "acct": C._g(e, "acct", "") or ""} for e in entries]}


def pay_to_options(db):
    """v13c: where cash paid out of the drawer can go: expense accounts, and suppliers / vehicles (a payment against their account)."""
    _, short = counter_accounts(db)
    acc = [{"v": "a" + r["code"], "t": r["name"], "g": "Expenses"} for r in db.execute(
        "SELECT code, name FROM account WHERE type='expense' AND is_group=0 AND active=1 AND code NOT IN ('5100', ?) AND party_id IS NULL ORDER BY name", (short,))]
    par = [{"v": "p%d" % r["id"], "t": r["name"], "g": "Suppliers / mills" if r["kind"] == "supplier" else "Vehicles"} for r in db.execute(
        "SELECT id, name, kind FROM party WHERE kind IN ('supplier', 'transporter') AND active=1 ORDER BY kind DESC, name")]
    return acc + par


def _post(db, user, net, narration, ref_id):
    lines = []
    for code, amt in net:
        if amt > 0:
            lines.append({"account": code, "debit": rs(amt)})
        elif amt < 0:
            lines.append({"account": code, "credit": rs(-amt)})
    if len(lines) < 2:
        return None
    return A.post(db, user, _today(), "JV", narration, lines, ref_type="counter_cash", ref_id=ref_id, commit=False)


def cash_entry(db, user, kind, amount=0, note="", taken_by="", denoms=None, username=None, counter="", acct="", force=False):
    who = user["username"]
    if username and username != who:
        if not auth.can(user, "approve"):
            raise ErpError("You can enter cash only for your own counter")
        who = username
    if kind not in ("open", "pickup", "close", "paid"):
        raise ErpError("Unknown cash entry")
    day = _today()
    if kind == "close" and denoms:
        amt = 0
        for d, n in (denoms or {}).items():
            n = int(n or 0)
            if n < 0:
                raise ErpError("Note counts cannot be below zero")
            amt += int(d) * 100 * n
    else:
        amt = to_paisa(amount)
    if amt < 0:
        raise ErpError("Amount cannot be below zero")
    if kind == "open" and amt <= 0:
        raise ErpError("Type the opening cash")
    if kind == "pickup":
        if amt <= 0:
            raise ErpError("Type the cash taken out")
        if not (taken_by or "").strip():
            raise ErpError("Who took the cash? Type the name")
    pay_line = None                                        # v13c: cash paid out of the drawer: an expense, or a payment to a supplier / vehicle
    if kind == "paid":
        if amt <= 0:
            raise ErpError("Type the cash paid out")
        a = str(acct or "").strip()
        if a[:1] == "p" and a[1:].isdigit():
            p = db.execute("SELECT id, name, kind FROM party WHERE id=? AND active=1", (int(a[1:]),)).fetchone()
            if not p or p["kind"] not in ("supplier", "transporter"):
                raise ErpError("Choose the supplier or vehicle the cash was paid to")
            pay_line, acct_name = {"party_id": p["id"]}, p["name"]
        elif a[:1] == "a" and a[1:]:
            r = db.execute("SELECT code, name FROM account WHERE code=? AND type='expense' AND is_group=0 AND active=1", (a[1:],)).fetchone()
            if not r:
                raise ErpError("Choose the expense the cash was paid for")
            pay_line, acct_name = {"account": r["code"]}, r["name"]
        else:
            raise ErpError("Paid to whom? Choose the expense, supplier or vehicle")
        if not (taken_by or "").strip():
            taken_by = acct_name
    s = cash_summary(db, who, day)
    exp = to_paisa(s["expected"])
    warning = ""
    if kind in ("pickup", "paid") and amt > exp:
        # v13d: not refused any more - the drawer often holds cash the counter did not book (udhaar received in the cash book, the
        # owner's float). The figure goes below zero and the difference shows at the closing; the screen asks once before saving.
        if not force:
            raise ErpError(f"CONFIRM:By the books the drawer holds Rs {rs(exp):,.0f}, but Rs {rs(amt):,.0f} is going out.")
        warning = f"By the books the drawer held Rs {rs(exp):,.0f}; it is now Rs {rs(exp - amt):,.0f} (the difference will show at the closing)."
    if kind == "close" and s["closed"] and not s["opened"] and exp == 0 and not [e for e in s["entries"] if e["id"] > s["close_id"]]:
        raise ErpError("The counter was already closed (at %s) and nothing has happened since, so it is not closed again." % next(
            (e["time"] for e in s["entries"] if e["id"] == s["close_id"]), ""))      # v13d: a second click on Close does not move the cash twice
    cash, short = counter_accounts(db)
    note = (note or "").strip()[:200]; tb = (taken_by or "").strip()[:60]
    try:
        cid = db.execute("INSERT INTO counter_cash(cdate,username,counter,kind,amount,expected,note,taken_by,denoms,by_user,acct) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                         (day, who, counter or "", kind, amt, exp, note, tb, json.dumps(denoms) if denoms else "", user["username"], str(acct or "")[:20] if kind == "paid" else "")).lastrowid
        if kind == "open":
            net, narr = [(cash, amt), ("1100", -amt)], f"Opening cash given to the counter ({who})"
        elif kind == "pickup":
            net, narr = [("1100", amt), (cash, -amt)], f"Cash taken from the counter ({who}) by {tb}" + (f" - {note}" if note else "")
        elif kind == "paid":
            net, narr = None, f"Paid from the counter ({who}) to {tb}" + (f" - {note}" if note else "")
        else:
            diff = amt - exp
            net = [("1100", amt), (cash, -exp), (short, -diff)]
            narr = f"Counter closed ({who}): counted cash moved to cash in hand" + (f", short Rs {rs(-diff):,.2f}" if diff < 0 else f", over Rs {rs(diff):,.2f}" if diff > 0 else "")
        if kind == "paid":
            jid = A.post(db, user["username"], day, "PV", narr, [dict(pay_line, debit=rs(amt)), {"account": cash, "credit": rs(amt)}],
                         ref_type="counter_cash", ref_id=cid, commit=False)
        else:
            jid = _post(db, user["username"], net, narr, cid)
        if jid:
            db.execute("UPDATE counter_cash SET journal_id=? WHERE id=?", (jid, cid))
        audit(db, user["username"], "pos.cash." + kind, f"{who} Rs {rs(amt):,.0f}" + (f" to {tb}" if kind == "paid" else ""))
        db.commit()
    except ErpError as e:
        db.rollback()
        if kind == "open" and "Not enough cash in hand" in str(e):
            bal = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN account a ON a.id=l.account_id WHERE a.code='1100'").fetchone()[0]
            raise ErpError(f"Cash in Hand in the books is only Rs {rs(bal):,.0f}, so Rs {rs(amt):,.0f} cannot be given to the counter. "
                           "Ask the owner to enter the opening balance of Cash in Hand first, or leave the opening cash empty.")
        raise
    except Exception:
        db.rollback(); raise
    out = cash_summary(db, who, day)
    out["saved_id"] = cid
    if warning:
        out["warning"] = warning
    return out


def cash_report(db, day=None):
    day = day or _today()
    users = sorted({r[0] for r in db.execute("SELECT created_by FROM invoice WHERE kind_note IN ('POS','POSR') AND doc_date=? AND status='posted'", (day,))} |
                   {r[0] for r in db.execute("SELECT username FROM counter_cash WHERE cdate=?", (day,))})
    users = sorted(set(users) | {r[0] for r in db.execute("SELECT username FROM pos_receipt WHERE rdate=?", (day,))})
    rows = [cash_summary(db, u, day) for u in users if u]
    tot = {k: round(sum(r[k] for r in rows), 2) for k in ("opening", "sales", "returns", "taken_out", "paid_out", "moved", "expected", "received", "udhaar_given")}
    tot["difference"] = round(sum(r["difference"] or 0 for r in rows), 2)
    cash = counter_accounts(db)[0]
    return {"date": day, "rows": rows, "total": tot, "policy": setting(db, "pos_discount", "all"), "policies": POLICIES,
            "credit_policy": setting(db, "pos_credit", "all"), "credit_policies": CREDIT_POLICIES,
            "credit_days": int(setting(db, "pos_credit_days", "2") or 0), "credit_limit": rs(to_paisa(setting(db, "pos_credit_limit", "0") or 0)),
            "account": cash, "balance": rs(_balance(db, cash)), "pay_methods": pay_methods(db)}


def _balance(db, code):
    return db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN account a ON a.id=l.account_id WHERE a.code=?", (code,)).fetchone()[0]


def counter_balance(db):
    cash = counter_accounts(db)[0]
    rep = cash_report(db)
    return {"account": cash, "balance": rs(_balance(db, cash)), "cashiers": [{"user": r["user"], "expected": r["expected"]} for r in rep["rows"]]}


# ---------------- printing (80 mm slip, same look as the counter receipt) ----------------
def _head(db, title):
    if setting(db, "pos_company", ""):
        co, ad, ph = (setting(db, k, "") for k in ("pos_company", "pos_address", "pos_phone"))
    else:
        co, ad, ph = setting(db, "company", "My Company"), setting(db, "address", ""), setting(db, "phone", "")
    h = [f"<!doctype html><html><head><meta charset='utf-8'><title>{_e(title)}</title><style>{C.RECEIPT_CSS}</style></head><body><h1>{_e(co or '')}</h1>"]
    if ad:
        h.append(f"<div class='c'>{_e(ad)}</div>")
    if ph:
        h.append(f"<div class='c'>Ph # {_e(ph)}</div>")
    return h


def _end(ctx, h):
    if _q(ctx, "print") == "1":
        h.append("<script>window.onload=function(){window.print()};window.onafterprint=function(){window.close()}</script>")
    ctx["ctype"] = "text/html; charset=utf-8"
    return ("".join(h) + "</body></html>").encode()


def print_slip(ctx):
    db = _db()
    inv = db.execute("SELECT * FROM invoice WHERE id=?", (int(ctx["m"].group(1)),)).fetchone()
    if not inv or inv["kind_note"] not in ("POS", "POSR"):
        raise KeyError
    ret = inv["doc_type"] == "SR"
    pmeth = C._g(inv, "pay_method", "") or ""
    ctr = C._g(inv, "counter", "") or "retail"
    ca = str(C._g(inv, "created_at", "") or "")
    ls = db.execute("SELECT l.qty lq, l.rate lr, l.amount la, l.net ln, COALESCE(l.ldisc,0) ld, COALESCE(l.ldisc_pct,0) lp, it.* FROM invoice_line l "
                    "JOIN item it ON it.id=l.item_id WHERE l.invoice_id=? ORDER BY l.id", (inv["id"],)).fetchall()
    h = _head(db, ("Return " if ret else "Receipt ") + (inv["number"] or ""))
    mp = None if ret else _mill_pickup(db, inv["id"])
    mill = db.execute("SELECT name FROM party WHERE id=?", (mp["mill_id"],)).fetchone()[0] if mp else ""
    if mp:
        h.append(f"<div class='band'>MILL PICKUP</div><div class='c b' style='font-size:14px'>Collect from: {_e(mill)}</div>"
                 "<div class='c'>These goods are not given from the shop.</div>")
    cu = db.execute("SELECT * FROM party WHERE id=?", (inv["party_id"],)).fetchone() if inv["party_id"] else None
    if cu:
        h.append(f"<div class='band'>{'UDHAAR RETURN' if ret else 'UDHAAR BILL'}</div><div class='c b' style='font-size:14px'>{_e(cu['name'])}</div>"
                 + (f"<div class='c'>Ph # {_e(cu['phone'])}</div>" if cu["phone"] else ""))
    when = _e(C._rdate(inv["doc_date"])) + (f"&nbsp;&nbsp;{_e(ca[11:19])}" if len(ca) >= 19 else "")
    h.append(f"<div class='band'>{'Sale Return' if ret else 'Sale Receipt'}</div><table>"
             f"<tr><td>{'Return' if ret else 'Bill'} No:</td><td class='r b'>{_e(inv['number'] or '')}</td></tr>"
             f"<tr><td>Date &amp; Time:</td><td class='r'>{when}</td></tr>")
    if ret and inv["ref_invoice_id"]:
        o = db.execute("SELECT number FROM invoice WHERE id=?", (inv["ref_invoice_id"],)).fetchone()
        if o:
            h.append(f"<tr><td>Against bill:</td><td class='r'>{_e(o[0])}</td></tr>")
    h.append("</table><table style='margin-top:4px'><tr class='hd1'><th colspan='4'>Barcode &nbsp; Description</th></tr>"
             "<tr class='hd'><th>Qty</th><th class='r'>Price</th><th class='r'>Disc</th><th class='r'>Total</th></tr>")
    tq = 0
    item_disc = 0
    for l in ls:
        tq += l["lq"] or 0
        d = l["ld"] if not ret else (l["la"] - l["ln"])
        item_disc += d
        bc = _e(l["barcode"] or "")
        dtxt = (f"{l['lp'] / 100:g}%" if l["lp"] and not ret else "") + ((" " if l["lp"] and not ret else "") + C._money(d) if d else "")
        h.append(f"<tr class='ln'><td colspan='4'>{bc + ' ' if bc else ''}<b>{_e(C._lab(l))}</b></td></tr>"
                 f"<tr><td>{C._qty(l['lq'])} {_e(l['unit'] or '')}</td><td class='r'>{C._money(l['lr'])}</td><td class='r'>{_e(dtxt) or '-'}</td>"
                 f"<td class='r'>{C._money(l['la'] - d)}</td></tr>")
    bill_disc = inv["discount"] - item_disc if not ret else 0
    h.append("</table><div class='dash'></div>"
             f"<table><tr><td>Qty: <b>{C._qty(tq)}</b></td><td class='r'>No Of Items: <b>{len(ls)}</b></td></tr></table>"
             "<div class='dash'></div><table class='tot'>"
             f"<tr><td>Gross Total:</td><td class='r'>{C._money(inv['subtotal'])}</td></tr>")
    if item_disc:
        h.append(f"<tr><td>Item discount:</td><td class='r'>- {C._money(item_disc)}</td></tr>")
    if bill_disc > 0:
        h.append(f"<tr><td>Bill discount:</td><td class='r'>- {C._money(bill_disc)}</td></tr>")
    h.append(f"<tr class='net'><td>{'Taken off udhaar' if ret and cu else 'Refund' if ret else 'Net Total'}:</td><td class='r'>Rs {C._money(inv['total'])}</td></tr>")
    if cu and not ret:
        h.append(f"<tr><td>{'Paid now (' + _e(pmeth) + ')' if pmeth else 'Cash paid now'}:</td><td class='r'>{C._money(inv['paid'])}</td></tr>"
                 f"<tr class='net'><td>Udhaar on this bill:</td><td class='r'>Rs {C._money(inv['total'] - inv['paid'])}</td></tr>")
    if cu:
        h.append(f"<tr><td>Total udhaar now:</td><td class='r b'>Rs {C._money(_owes(db, cu)[0])}</td></tr>")
    if not ret and not cu:
        ex = db.execute("SELECT i.number, i.total FROM pos_exchange x JOIN invoice i ON i.id=x.sr_id WHERE x.si_id=?", (inv["id"],)).fetchone()
        due = inv["total"] - (ex[1] if ex else 0)
        if ex:
            h.append(f"<tr><td>Less return {_e(ex[0])}:</td><td class='r'>- {C._money(ex[1])}</td></tr>"
                     f"<tr class='net'><td>{'Cash Due' if due >= 0 else 'Cash Back'}:</td><td class='r'>Rs {C._money(abs(due))}</td></tr>")
        if pmeth:                                              # v11t: paid by Easypaisa / JazzCash / bank transfer / card
            h.append(f"<tr><td>Paid by:</td><td class='r b'>{_e(pmeth)}</td></tr>" + (f"<tr><td>Ref:</td><td class='r'>{_e(C._g(inv, 'pay_ref', '') or '')}</td></tr>" if C._g(inv, "pay_ref", "") else ""))
        cash = None if pmeth else _q(ctx, "cash")
        if cash and due > 0:
            try:
                cp = to_paisa(cash)
                h.append(f"<tr><td>Cash Received:</td><td class='r'>{C._money(cp)}</td></tr><tr><td>Cash Back:</td><td class='r'>{C._money(cp - due)}</td></tr>")
            except Exception:
                pass
    h.append("</table><div class='dash'></div>"
             f"<table><tr><td>User: <b>{_e(inv['created_by'] or '')}</b></td><td class='r'>Counter: <b>{_e(C.COUNTERS.get(ctr, ctr))}</b></td></tr></table>"
             "<div class='c b' style='margin-top:8px'>THANK YOU</div><div class='c'>Have A Nice Day</div>")
    terms = [t.strip() for t in (setting(db, "receipt_terms", C.DEFAULT_TERMS) or "").splitlines() if t.strip()]
    if terms and not ret:
        h.append("<div class='c b' style='margin-top:6px;text-decoration:underline'>Terms And Conditions</div><ul class='terms'>")
        h.extend(f"<li>* {_e(t)}</li>" for t in terms)
        h.append("</ul>")
    if cu and not ret:
        h.append("<div style='margin-top:26px' class='c'>______________________</div><div class='c'>Customer signature</div>")
    if mp:   # second slip for the mill: what to load
        h.append("<div style='border-top:2px dashed #000;margin:14px 0 6px'></div><div class='band'>MILL COPY - LOAD THESE GOODS</div>"
                 f"<table><tr><td>Mill:</td><td class='r b'>{_e(mill)}</td></tr><tr><td>Counter bill:</td><td class='r b'>{_e(inv['number'] or '')}</td></tr>"
                 f"<tr><td>Date &amp; Time:</td><td class='r'>{when}</td></tr></table><table style='margin-top:4px'><tr class='hd'><th>Item</th><th class='r'>Qty</th></tr>"
                 + "".join(f"<tr><td>{_e(C._lab(l))}</td><td class='r b'>{C._qty(l['lq'])} {_e(l['unit'] or '')}</td></tr>" for l in ls)
                 + "</table><div class='c' style='margin-top:6px'>Paid at the counter.</div>"
                 "<div style='margin-top:26px' class='c'>______________ &nbsp; ______________</div><div class='c'>Loaded by &nbsp;&nbsp;&nbsp;&nbsp;&nbsp; Received by</div>")
    return _end(ctx, h)


def print_close(ctx):
    db = _db()
    e = db.execute("SELECT * FROM counter_cash WHERE id=? AND kind='close'", (int(ctx["m"].group(1)),)).fetchone()
    if not e:
        raise KeyError
    s = cash_summary(db, e["username"], e["cdate"])
    h = _head(db, "Counter closing")
    h.append(f"<div class='band'>Counter Closing</div><table><tr><td>Cashier:</td><td class='r b'>{_e(e['username'])}</td></tr>"
             f"<tr><td>Date &amp; Time:</td><td class='r'>{_e(C._rdate(e['cdate']))} {_e((local_ts(e['ts']) or '')[11:16])}</td></tr></table><div class='dash'></div><table class='tot'>"
             f"<tr><td>Opening cash</td><td class='r'>{s['opening']:,.2f}</td></tr><tr><td>Cash sales ({s['bills']} bills)</td><td class='r'>{s['sales']:,.2f}</td></tr>"
             + (f"<tr><td>Udhaar received ({s['received_count']})</td><td class='r'>{s['received']:,.2f}</td></tr>" if s["received_count"] else "") +
             f"<tr><td>Returns paid ({s['returns_count']})</td><td class='r'>- {s['returns']:,.2f}</td></tr><tr><td>Cash taken out</td><td class='r'>- {s['taken_out']:,.2f}</td></tr>"
             + (f"<tr><td>Paid out of the drawer</td><td class='r'>- {s['paid_out']:,.2f}</td></tr>" if s.get("paid_out") else "") +
             f"<tr class='net'><td>Should be</td><td class='r'>{rs(e['expected']):,.2f}</td></tr><tr class='net'><td>Counted</td><td class='r'>{rs(e['amount']):,.2f}</td></tr>"
             f"<tr class='net'><td>{'Short' if e['amount'] < e['expected'] else 'Over' if e['amount'] > e['expected'] else 'Difference'}</td>"
             f"<td class='r'>{rs(abs(e['amount'] - e['expected'])):,.2f}</td></tr></table>")
    if s["udhaar_bills"]:
        h.append(f"<div class='dash'></div><table><tr><td>Udhaar given ({s['udhaar_bills']} bills, not cash)</td><td class='r'>{s['udhaar_given']:,.2f}</td></tr></table>")
    jv = db.execute("SELECT vno FROM journal WHERE id=?", (e["journal_id"],)).fetchone() if C._g(e, "journal_id", None) else None
    h.append(f"<div class='dash'></div><table><tr><td>Moved to Cash in Hand</td><td class='r b'>{rs(e['amount']):,.2f}</td></tr>"
             + (f"<tr><td>Voucher</td><td class='r'>{_e(jv[0])}</td></tr>" if jv else "") + "</table>")
    if e["denoms"]:
        try:
            dn = json.loads(e["denoms"])
            h.append("<div class='dash'></div><table>" + "".join(f"<tr><td>{int(d):,} x {int(n)}</td><td class='r'>{int(d) * int(n):,}</td></tr>"
                                                                for d, n in sorted(dn.items(), key=lambda x: -int(x[0])) if int(n or 0)) + "</table>")
        except Exception:
            pass
    pk = [x for x in s["entries"] if x["kind"] == "pickup"]
    if pk:
        h.append("<div class='dash'></div><b>Cash taken out</b><table>" + "".join(
            f"<tr><td>{_e(x['time'])} {_e(x['taken_by'])}</td><td class='r'>{x['amount']:,.2f}</td></tr>" for x in pk) + "</table>")
    pd = [x for x in s["entries"] if x["kind"] == "paid"]
    if pd:
        h.append("<div class='dash'></div><b>Paid out of the drawer</b><table>" + "".join(
            f"<tr><td>{_e(x['time'])} {_e(x['taken_by'])}{(' - ' + _e(x['note'])) if x['note'] else ''}</td><td class='r'>{x['amount']:,.2f}</td></tr>" for x in pd) + "</table>")
    h.append("<div style='margin-top:30px' class='c'>______________ &nbsp; ______________</div><div class='c'>Cashier &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; Owner</div>")
    return _end(ctx, h)


def print_receipt(ctx):
    db = _db()
    r = db.execute("SELECT r.*, p.name, p.phone, j.vno FROM pos_receipt r JOIN party p ON p.id=r.party_id LEFT JOIN journal j ON j.id=r.journal_id WHERE r.id=?",
                   (int(ctx["m"].group(1)),)).fetchone()
    if not r:
        raise KeyError
    h = _head(db, "Udhaar received")
    h.append(f"<div class='band'>UDHAAR RECEIVED</div><div class='c b' style='font-size:14px'>{_e(r['name'])}</div>"
             + (f"<div class='c'>Ph # {_e(r['phone'])}</div>" if r["phone"] else "") +
             f"<table><tr><td>Receipt No:</td><td class='r b'>{_e(r['vno'] or r['id'])}</td></tr>"
             f"<tr><td>Date &amp; Time:</td><td class='r'>{_e(C._rdate(r['rdate']))} {_e((local_ts(r['created_at']) or '')[11:16])}</td></tr></table><div class='dash'></div>")
    al = BL.allocations_of(db, r["journal_id"]) if r["journal_id"] else []
    if al:
        h.append("<table><tr class='hd'><th>Bill</th><th class='r'>Paid</th></tr>" +
                 "".join(f"<tr><td>{_e(a['invoice'] or a['vno'])}</td><td class='r'>{a['amount']:,.2f}</td></tr>" for a in al) + "</table><div class='dash'></div>")
    p = db.execute("SELECT * FROM party WHERE id=?", (r["party_id"],)).fetchone()
    h.append(f"<table class='tot'><tr class='net'><td>Cash received:</td><td class='r'>Rs {C._money(r['amount'])}</td></tr>"
             f"<tr><td>Udhaar left now:</td><td class='r b'>Rs {C._money(_owes(db, p)[0])}</td></tr></table><div class='dash'></div>"
             f"<table><tr><td>User: <b>{_e(r['username'] or '')}</b></td><td class='r'>Counter: <b>{_e(C.COUNTERS.get(r['counter'] or '', r['counter'] or ''))}</b></td></tr></table>"
             "<div class='c b' style='margin-top:8px'>THANK YOU</div>")
    return _end(ctx, h)


# ---------------- cash book: deleted vouchers are left out ----------------
def hide_deleted(res):
    """A deleted (voided) voucher and its reversing entry cancel each other: both go out of the cash book list, the totals and the
    day totals. The closing balance does not change (they add up to zero); the running balance on the other lines is corrected."""
    rows = res.get("rows") or []
    out, gone = [], 0.0
    for r in rows:
        net = round((r.get("receipt") or 0) - (r.get("payment") or 0), 2)
        if r.get("voided") or r.get("status") == "Reversal":
            gone = round(gone + net, 2)
            continue
        if gone and isinstance(r.get("balance"), (int, float)):
            r = dict(r, balance=round(r["balance"] - gone, 2))
        out.append(r)
    days = {}
    for d in res.get("days") or []:
        days[d.get("date")] = dict(d, receipts=0, payments=0)
    for r in out:
        d = days.get(r.get("date"))
        if d is not None:
            d["receipts"] = round(d["receipts"] + (r.get("receipt") or 0), 2)
            d["payments"] = round(d["payments"] + (r.get("payment") or 0), 2)
    return dict(res, rows=out, days=[d for d in days.values() if d["receipts"] or d["payments"]],
                total_receipts=round(sum(r.get("receipt") or 0 for r in out), 2), total_payments=round(sum(r.get("payment") or 0 for r in out), 2),
                deleted_left_out=len(rows) - len(out))


def _is_del(r):
    """A deleted (voided) voucher or bill, or the reversing entry made when it was deleted."""
    return bool(r.get("voided")) or bool(r.get("reversal_of")) or r.get("status") in ("Reversal", "void") or \
        str(r.get("vtype") or r.get("type") or "").upper() == "VOID"


def _sign(rows, opening, a, b):
    """+1 when the running balance goes up with column a (debit / receipt), -1 when it goes down."""
    prev = opening or 0
    for r in rows:
        d = (r.get(a) or 0) - (r.get(b) or 0)
        if d and isinstance(r.get("balance"), (int, float)):
            return -1 if abs((r["balance"] - prev) + d) < 0.01 and abs((r["balance"] - prev) - d) >= 0.01 else 1
        if isinstance(r.get("balance"), (int, float)):
            prev = r["balance"]
    return 1


def _strip(rows, a, b, opening=0):
    """Rows without deleted entries; the running balance of the rows after them is corrected."""
    sg = _sign(rows, opening, a, b)
    out, gone, ga, gb = [], 0.0, 0.0, 0.0
    for r in rows:
        if _is_del(r):
            gone += sg * ((r.get(a) or 0) - (r.get(b) or 0)); ga += r.get(a) or 0; gb += r.get(b) or 0
            continue
        if gone and isinstance(r.get("balance"), (int, float)):
            r = dict(r, balance=round(r["balance"] - gone, 2))
        out.append(r)
    return out, round(ga, 2), round(gb, 2)


def _cashbook_wrap(fn):
    def w(ctx):
        res = fn(ctx)
        if isinstance(res, dict) and "rows" in res and _q(ctx, "deleted") != "1":
            res = hide_deleted(res)
        return res
    w._v11i = True
    return w


def _ledger_like(a, b, ta, tb, days=False):
    """Ledger / old cash book: deleted rows out, the running balance and the totals corrected (closing balance unchanged)."""
    def wrap(fn):
        def w(ctx):
            res = fn(ctx)
            if not (isinstance(res, dict) and isinstance(res.get("rows"), list)) or _q(ctx, "deleted") == "1":
                return res
            rows, ga, gb = _strip(res["rows"], a, b, res.get("opening") or 0)
            if len(rows) == len(res["rows"]):
                return res
            out = dict(res, rows=rows)
            for k, v in ((ta, ga), (tb, gb)):
                if isinstance(out.get(k), (int, float)):
                    out[k] = round(out[k] - v, 2)
            if days and isinstance(out.get("days"), list):
                dd = []
                for d in out["days"]:
                    rs_ = [r for r in rows if r.get("date") == d.get("date")]
                    if rs_:
                        dd.append(dict(d, **{"receipts": round(sum(r.get(a) or 0 for r in rs_), 2), "payments": round(sum(r.get(b) or 0 for r in rs_), 2)}))
                out["days"] = dd
            return out
        w._v11j = True
        return w
    return wrap


def _list_wrap(fn):
    """Day book, journal voucher list and invoice lists: deleted entries out (?deleted=only lists just the deleted vouchers / bills)."""
    def w(ctx):
        res = fn(ctx)
        d = _q(ctx, "deleted")
        if d == "1":
            return res
        if isinstance(res, list):
            if d == "only":
                return [r for r in res if isinstance(r, dict) and (r.get("voided") or r.get("status") == "void")]
            return [r for r in res if not (isinstance(r, dict) and _is_del(r))]
        if isinstance(res, dict) and isinstance(res.get("rows"), list):
            return dict(res, rows=[r for r in res["rows"] if not (isinstance(r, dict) and _is_del(r))])
        return res
    w._v11j = True
    return w


def _head_wrap(fn):
    """Head statement: the debit / credit of the period without deleted entries (they add up to zero, so balances stay)."""
    def w(ctx):
        res = fn(ctx)
        if not (isinstance(res, dict) and isinstance(res.get("rows"), list)) or _q(ctx, "deleted") == "1":
            return res
        f, t = res.get("from"), res.get("to")
        if not (f and t):
            return res
        db = _db()
        gone = {r[0]: (r[1] or 0, r[2] or 0) for r in db.execute(
            "SELECT jl.account_id, SUM(jl.debit), SUM(jl.credit) FROM journal_line jl JOIN journal j ON j.id=jl.journal_id "
            "WHERE j.vdate BETWEEN ? AND ? AND (j.voided=1 OR j.reversal_of IS NOT NULL OR j.vtype='VOID') GROUP BY jl.account_id", (f, t))}
        if not gone:
            return res
        rows, sd, sc = [], 0.0, 0.0
        for r in res["rows"]:
            g = gone.get(r.get("account_id"))
            if g and isinstance(r.get("debit"), (int, float)):
                r = dict(r, debit=round(r["debit"] - rs(g[0]), 2), credit=round(r["credit"] - rs(g[1]), 2)); sd += rs(g[0]); sc += rs(g[1])
            rows.append(r)
        out = dict(res, rows=rows)
        tot = res.get("totals")
        if isinstance(tot, dict) and isinstance(tot.get("debit"), (int, float)):
            out["totals"] = dict(tot, debit=round(tot["debit"] - sd, 2), credit=round(tot["credit"] - sc, 2))
        return out
    w._v11j = True
    return w


def _stock_wrap(fn):
    """Item ledger: the stock moves of a deleted bill / cancelled GRN and their VOID moves out; the running balance redone."""
    def w(ctx):
        res = fn(ctx)
        if not (isinstance(res, dict) and isinstance(res.get("rows"), list)) or _q(ctx, "deleted") == "1":
            return res
        rows = res["rows"]
        if not any(str(r.get("doc") or "").upper() == "VOID" for r in rows):
            return res
        drop = set()
        for i, v in enumerate(rows):
            if str(v.get("doc") or "").upper() != "VOID":
                continue
            drop.add(i)
            for j in range(i - 1, -1, -1):
                o = rows[j]
                if j in drop or str(o.get("doc") or "").upper() == "VOID":
                    continue
                if (o.get("date") == v.get("date") and o.get("godown") == v.get("godown") and abs((o.get("in") or 0) - (v.get("out") or 0)) < 0.0005
                        and abs((o.get("out") or 0) - (v.get("in") or 0)) < 0.0005 and abs((o.get("value") or 0) + (v.get("value") or 0)) < 0.01):
                    drop.add(j); break
        bal, out = res.get("opening") or 0, []
        for i, r in enumerate(rows):
            if i in drop:
                continue
            bal = round(bal + (r.get("in") or 0) - (r.get("out") or 0), 3)
            out.append(dict(r, balance=bal) if "balance" in r else r)
        if isinstance(res.get("closing"), (int, float)) and abs(bal - res["closing"]) > 0.0005:
            return res                                    # could not pair every move: show the ledger as it was
        return dict(res, rows=out)
    w._v11j = True
    return w


WRAPS = (("GET", "/api/cfm/cashbook", _cashbook_wrap, "_v11i"),
         ("GET", "/api/cashbook", _ledger_like("receipt", "payment", "total_receipts", "total_payments", days=True), "_v11j"),
         ("GET", "/api/ledger", _ledger_like("debit", "credit", "total_debit", "total_credit"), "_v11j"),
         ("GET", "/api/daybook", _list_wrap, "_v11j"),
         ("GET", "/api/cfm/vouchers", _list_wrap, "_v11j"),
         ("GET", "/api/cfm/invoices", _list_wrap, "_v11j"),
         ("GET", "/api/cfm/invoice-lines", _list_wrap, "_v11j"),
         ("GET", "/api/invoices", _list_wrap, "_v11j"),
         ("GET", "/api/cfm/head-statement", _head_wrap, "_v11j"),
         ("GET", "/api/stock/ledger", _stock_wrap, "_v11j"))


def _wrap_cashbook(g):
    """Leave deleted entries out of every list and report (see WRAPS)."""
    R = g.get("ROUTES") or []
    for i, rt in enumerate(R):
        if not (isinstance(rt, tuple) and len(rt) >= 4 and hasattr(rt[1], "pattern")):
            continue
        path = rt[1].pattern.lstrip("^").rstrip("$")
        for mt, p, wrapper, mark in WRAPS:
            if rt[0] == mt and path == p and not getattr(rt[3], mark, False):
                R[i] = (rt[0], rt[1], rt[2], wrapper(rt[3])) + tuple(rt[4:])
                break


# ---------------- web entries ----------------
def api_info(ctx):
    db, u = _db(), ctx["user"]
    out = C.api_info(ctx)
    out["can_discount"] = may_discount(db, u, out["counter"])
    out["cash"] = cash_summary(db, u["username"])
    out["denoms"] = DENOMS
    out["mills"], out["default_mill"] = mills(db)
    out["can_credit"] = may_credit(db, u, out["counter"])
    out["pay_methods"] = [{"key": m["key"], "label": m["label"]} for m in pay_methods(db)]      # v11t
    return out


def api_sale(ctx):
    b = ctx["body"] or {}
    return sale(_db(), ctx["user"], b.get("counter"), b.get("lines") or [], b.get("discount") or 0, b.get("cash"), b.get("return_id"), b.get("mill_id"),
                b.get("party_id"), b.get("pay_method"), b.get("pay_ref") or "")


def api_customers(ctx):
    return customers(_db(), _q(ctx, "q", ""))


def api_customer_add(ctx):
    b = ctx["body"] or {}
    return add_customer(_db(), ctx["user"], b.get("counter"), b.get("name"), b.get("phone"))


def api_customer(ctx):
    return customer(_db(), int(ctx["m"].group(1)))


def api_receive(ctx):
    b = ctx["body"] or {}
    return receive(_db(), ctx["user"], b.get("counter"), b.get("party_id"), b.get("amount"), b.get("allocations"))


def api_udhaar(ctx):
    return udhaar_list(_db(), _q(ctx, "all") == "1")


def api_mill_list(ctx):
    db = _db()
    return {"pending": mill_pickups(db, "pending"), "billed": mill_pickups(db, "billed", 60), "mills": mills(db)[0]}


def api_mill_bill(ctx):
    b = ctx["body"] or {}
    return mill_bill(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), b.get("rates") or {}, b.get("mill_id"), b.get("vendor_inv", ""), b.get("credit_days"))


def _mill_label(ctx):
    try:
        m = _db().execute("SELECT i.number FROM mill_pickup m JOIN invoice i ON i.id=m.invoice_id WHERE m.id=?", (int(ctx["m"].group(1)),)).fetchone()
        return "Mill pickup purchase for counter bill " + (m[0] if m else "")
    except Exception:
        return "Mill pickup purchase"


def api_bill(ctx):
    return bill_for_return(_db(), _q(ctx, "number"))


# ---------------------------------------------------------------- v13j: the counter's bill history ("My bills")
def pos_bills(db, user, day=None, q="", who=None):
    """The counter bills and returns of one day, newest first. A cashier sees only his own; the owner / admin / manager /
    accountant see every counter (and can pick one cashier). q = a bill number (any day) or an amount (that day)."""
    day = str(day or _today())
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ErpError("That is not a date. Use the date box.")
    all_ = auth.can(user, "reports")
    mine = None if all_ else user["username"]
    if all_ and who:
        mine = str(who)
    base = ("SELECT i.*, p.name AS cust FROM invoice i LEFT JOIN party p ON p.id=i.party_id "
            "WHERE i.kind_note IN ('POS','POSR') AND i.doc_type IN ('SI','SR')")
    args = []
    if mine:
        base += " AND i.created_by=?"; args.append(mine)
    rows = db.execute(base + " AND i.doc_date=? ORDER BY i.id DESC LIMIT 1000", args + [day]).fetchall()
    q = str(q or "").strip().upper()
    if q:
        forms = _num_forms("SI", q, site_tag(db)) if len(q) <= 6 else []
        num = forms[0] if forms else q
        amt = None
        try:
            amt = to_paisa(q.replace(",", ""))
        except Exception:
            amt = None
        hit = [r for r in rows if r["number"] == q or r["number"] == num or q in r["number"] or (amt is not None and r["total"] == amt)]
        if not any(r["number"] in (q, num) for r in hit):          # a bill number of another day
            more = ((forms + _num_forms("SR", q, site_tag(db))) if len(q) <= 6 else [])
            more = (more + [q] * 5)[:5]
            other = db.execute(base + " AND i.number IN (?,?,?,?,?,?)", args + [q] + more).fetchall()
            hit = list(other) + [r for r in hit if r["id"] not in {o["id"] for o in other}]
        rows = hit
    ids = [r["id"] for r in rows]
    cnt, back, mill = {}, {}, set()
    if ids:
        ph = ",".join("?" * len(ids))
        for r in db.execute(f"SELECT invoice_id, COUNT(*), COALESCE(SUM(qty),0) FROM invoice_line WHERE invoice_id IN ({ph}) GROUP BY invoice_id", ids):
            cnt[r[0]] = (r[1], r[2])
        for r in db.execute(f"SELECT ref_invoice_id, COALESCE(SUM(total),0) FROM invoice WHERE kind_note='POSR' AND status='posted' AND ref_invoice_id IN ({ph}) "
                            "GROUP BY ref_invoice_id", ids):
            back[r[0]] = r[1]
        mill = {r[0] for r in db.execute(f"SELECT invoice_id FROM mill_pickup WHERE invoice_id IN ({ph})", ids)}
    out = []
    for r in rows:
        ret = r["kind_note"] == "POSR"
        kind = "Return" if ret else "Mill pickup" if r["id"] in mill else "Udhaar" if r["party_id"] else "Sale"
        paid_by = (r["pay_method"] or "Cash") if not r["party_id"] else ("Udhaar" + (f" (paid now Rs {rs(r['paid']):,.0f})" if r["paid"] else ""))
        if ret:
            paid_by = "Taken off udhaar" if r["party_id"] else "Cash back"
        made = str(r["created_at"] or "")
        out.append({"id": r["id"], "number": r["number"], "date": r["doc_date"], "time": made[11:16], "kind": kind, "counter": r["counter"] or "",
                    "cashier": r["created_by"] or "", "customer": r["cust"] or "", "lines": (cnt.get(r["id"]) or (0, 0))[0],
                    "qty": qn((cnt.get(r["id"]) or (0, 0))[1]), "total": rs(r["total"]), "discount": rs(r["discount"] or 0), "paid_by": paid_by,
                    "ref": r["pay_ref"] or "", "returned": rs(back.get(r["id"], 0)), "deleted": r["status"] != "posted",
                    "can_return": (not ret) and r["status"] == "posted" and r["id"] not in mill and back.get(r["id"], 0) < r["total"]})
    live = [x for x in out if not x["deleted"]]
    tot = {"bills": sum(1 for x in live if x["kind"] != "Return"), "sales": round(sum(x["total"] for x in live if x["kind"] != "Return"), 2),
           "returns": round(sum(x["total"] for x in live if x["kind"] == "Return"), 2)}
    tot["net"] = round(tot["sales"] - tot["returns"], 2)
    users = [r[0] for r in db.execute("SELECT DISTINCT created_by FROM invoice WHERE kind_note IN ('POS','POSR') AND created_by<>'' ORDER BY created_by")] if all_ else []
    return {"date": day, "rows": out, "total": tot, "all": all_, "who": mine or "", "cashiers": users}


def api_bills(ctx):
    return pos_bills(_db(), ctx["user"], _q(ctx, "date"), _q(ctx, "q", ""), _q(ctx, "user"))


def api_item_return(ctx):
    return item_for_return(_db(), ctx["user"], _q(ctx, "counter"), _q(ctx, "barcode"), _q(ctx, "item_id"), _q(ctx, "bill_id"))


def api_return(ctx):
    b = ctx["body"] or {}
    return make_return(_db(), ctx["user"], b.get("counter"), b.get("lines") or [], b.get("bill_id"), b.get("mode") or "cash")


def api_cash(ctx):
    u = ctx["user"]
    who = _q(ctx, "user") if auth.can(u, "approve") else None
    db = _db()
    out = cash_summary(db, who or u["username"], _q(ctx, "date"))
    out["pay_to"] = pay_to_options(db)                     # v13c: for "cash paid out of the drawer"
    return out


def api_cash_set(ctx):
    b = ctx["body"] or {}
    return cash_entry(_db(), ctx["user"], b.get("kind"), b.get("amount") or 0, b.get("note", ""), b.get("taken_by", ""), b.get("denoms"),
                      b.get("username"), b.get("counter", ""), b.get("acct", ""), bool(b.get("force")))


def api_cash_report(ctx):
    return cash_report(_db(), _q(ctx, "date"))


def api_counter_balance(ctx):
    return counter_balance(_db())


def api_policy(ctx):
    db, b = _db(), ctx["body"] or {}
    out = {}
    if "pos_discount" in b:
        p = b.get("pos_discount")
        if p not in POLICIES:
            raise ErpError("Choose who may give a discount")
        db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('pos_discount',?)", (p,)); out["pos_discount"] = p
    if "pos_credit" in b:
        p = b.get("pos_credit")
        if p not in CREDIT_POLICIES:
            raise ErpError("Choose who may give udhaar")
        db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('pos_credit',?)", (p,)); out["pos_credit"] = p
    if "pos_credit_days" in b:
        d = int(b.get("pos_credit_days") or 0)
        if d < 0 or d > 365:
            raise ErpError("Udhaar days must be between 0 and 365")
        db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('pos_credit_days',?)", (str(d),)); out["pos_credit_days"] = d
    if "pos_credit_limit" in b:
        lim = to_paisa(b.get("pos_credit_limit") or 0)
        if lim < 0:
            raise ErpError("The udhaar limit cannot be below zero")
        db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('pos_credit_limit',?)", (str(rs(lim)),)); out["pos_credit_limit"] = rs(lim)
    if "pay_methods" in b:                                           # v11t: Easypaisa / JazzCash / bank transfer / card and their accounts
        rows = []
        for r in b.get("pay_methods") or []:
            lab = str((r or {}).get("label") or "").strip()[:40]
            code = str((r or {}).get("account") or "").strip()
            if not lab and not code:
                continue
            if not lab:
                raise ErpError("Give every payment method a name")
            if not db.execute("SELECT 1 FROM account WHERE code=? AND is_group=0 AND type='asset'", (code,)).fetchone():
                raise ErpError(f"Choose a bank / wallet account for {lab}")
            rows.append({"label": lab, "account": code})
        db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('pos_pay_methods',?)", (json.dumps(rows),)); out["pay_methods"] = rows
    if not out:
        raise ErpError("Nothing to save")
    audit(db, ctx["user"]["username"], "pos.policy", json.dumps(out)); db.commit()
    return out


def install(g):
    global _G
    if g.get("_v11c_installed"):
        return
    _G = g
    ensure(g["DB"])
    route = g["route"]
    if not getattr(I.void_invoice, "_v11g", False):
        I.void_invoice = _void_guard(I.void_invoice)
    _wrap_cashbook(g)
    from erp.counters import ui_file
    route("GET", "/ui/(pos2\\.js)")(ui_file)
    route("GET", "/api/pos2/info", "pos")(api_info)
    route("POST", "/api/pos2/sale", "pos")(api_sale)
    route("GET", "/api/pos2/bill", "pos")(api_bill)
    route("GET", "/api/pos2/bills", "pos")(api_bills)             # v13j: the counter's bill history
    route("GET", "/api/pos2/item-return", "pos")(api_item_return)
    route("POST", "/api/pos2/return", "pos")(api_return)
    route("GET", "/api/pos2/cash", "pos")(api_cash)
    route("POST", "/api/pos2/cash", "pos")(api_cash_set)
    route("GET", "/api/pos2/cash-report", "reports")(api_cash_report)
    route("GET", "/api/pos2/counter-balance", "reports")(api_counter_balance)
    route("POST", "/api/pos2/policy", "users")(api_policy)
    route("GET", "/api/pos2/mill-pickups", "post")(api_mill_list)
    route("POST", "/api/pos2/mill-bill/(\\d+)", "post", approve=True, label=_mill_label)(api_mill_bill)
    route("GET", "/api/pos2/customers", "pos")(api_customers)
    route("POST", "/api/pos2/customer", "pos")(api_customer_add)
    route("GET", "/api/pos2/customer/(\\d+)", "pos")(api_customer)
    route("POST", "/api/pos2/receive", "pos")(api_receive)
    route("GET", "/api/pos2/udhaar", "reports")(api_udhaar)
    route("GET", "/print/pos2-recv/(\\d+)", "pos")(print_receipt)
    route("GET", "/print/pos2/(\\d+)", "pos")(print_slip)
    route("GET", "/print/pos2-close/(\\d+)", "pos")(print_close)
    try:                                   # v11k: admin dashboard and genuine profit (erp/ext13.py)
        from erp import ext13
        ext13.install(g)
    except Exception:
        import traceback
        sys.stderr.write("v11k not loaded: " + traceback.format_exc())
    g["_v11c_installed"] = True
