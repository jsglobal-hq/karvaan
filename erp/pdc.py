"""Post dated cheques (v11u). A cheque is only a memo until it is realised (cleared); the ledger is not touched before that.
It shows under the party's statement and under our bank's statement as "not yet realised", outside the balance.
Realising posts a normal receipt (cheque received: Dr our bank, Cr party) or payment (cheque issued: Dr party, Cr our bank).
An issued cheque keeps the bank account it is drawn on, so realising uses that bank, and the dashboard warns
when a bank does not hold enough money for the cheques coming due. Party balances and aging stay honest.
v13g: a cheque can be made against the party's bills - tick the purchase invoices / bills it pays; the amount comes from
their unpaid amounts and the date from their due dates (no mistake in the amount). A bill already covered by another cheque
not yet realised shows that, so it is not paid twice. Realising the cheque settles exactly those bills."""
import datetime as dt
from .db import ErpError, to_paisa, rs, audit
from . import acct
from .acct import _date

KINDS = ("received", "issued")
OPEN = ("pending", "deposited")
WORD = {"pending": "waiting", "deposited": "deposited", "cleared": "realised", "bounced": "bounced", "cancelled": "cancelled"}


def ensure(db):
    """v11u: the bank account column (issued: our bank it is drawn on; received: our bank / cash it goes into)."""
    if "bank_account" not in [r[1] for r in db.execute("PRAGMA table_info(pdc)")]:
        db.execute("ALTER TABLE pdc ADD COLUMN bank_account TEXT DEFAULT ''")
        db.commit()
    # v13g: the bills a cheque pays (bill_line_id = the bill's line in the party's account, as in Receipt / payment)
    db.executescript("""
CREATE TABLE IF NOT EXISTS pdc_bill(id INTEGER PRIMARY KEY, pdc_id INT NOT NULL, bill_line_id INT NOT NULL, amount INT NOT NULL,
  label TEXT DEFAULT '', bill_date TEXT DEFAULT '', due_date TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_pdc_bill_pdc ON pdc_bill(pdc_id);
CREATE INDEX IF NOT EXISTS ix_pdc_bill_line ON pdc_bill(bill_line_id);
""")
    db.commit()


def _dir(kind):
    return "in" if kind == "received" else "out"


def _bills_fit(db, kind, party):
    """Bills can be chosen when the cheque settles them: a cheque we got from a customer, a cheque we gave a supplier / vehicle."""
    from . import bills as BL
    return (BL._side(party["kind"]) == "debit") == (kind == "received")


def reserved(db, party_id, skip_pdc=None):
    """How much of each bill is already covered by cheques not yet realised: {bill_line_id: (paisa, [cheque numbers])}."""
    out = {}
    q = ("SELECT b.bill_line_id, b.amount, c.cheque_no FROM pdc_bill b JOIN pdc c ON c.id=b.pdc_id "
         "WHERE c.party_id=? AND c.status IN ('pending','deposited')" + (" AND c.id<>?" if skip_pdc else ""))
    for r in db.execute(q, [party_id] + ([skip_pdc] if skip_pdc else [])):
        x = out.setdefault(r["bill_line_id"], [0, []])
        x[0] += r["amount"]; x[1].append(r["cheque_no"])
    return out


def bills_for(db, party_id, kind):
    """v13g: the party's unpaid bills for the cheque screen, with what other cheques already cover."""
    from . import bills as BL
    p = db.execute("SELECT * FROM party WHERE id=?", (int(party_id),)).fetchone()
    if not p: raise ErpError("Choose a party")
    if kind not in KINDS: raise ErpError("Kind must be received or issued")
    if not _bills_fit(db, kind, p):
        return {"party": p["name"], "fits": False, "bills": [], "total_open": 0}
    ob = BL.open_bills(db, p["id"])
    res = reserved(db, p["id"])
    out = []
    for b in ob["bills"]:
        r = res.get(b["bill_line_id"], [0, []])
        free = max(to_paisa(b["open"]) - r[0], 0)
        out.append({**b, "cheque_amount": rs(r[0]), "cheques": r[1], "free": rs(free)})
    return {"party": p["name"], "fits": True, "bills": out, "total_open": ob["total_open"], "advance": ob["advance"]}


def _dmy(s):
    s = str(s or "")
    return s[8:10] + "-" + s[5:7] + "-" + s[:4] if len(s) >= 10 else s


def _bank_group(db):
    r = db.execute("SELECT id FROM account WHERE code='1200'").fetchone()
    return r[0] if r else None


def bank_accounts(db, cash=False):
    """Our bank accounts (inside the Bank Accounts group 1200). cash=True adds cash in hand for received cheques."""
    g = _bank_group(db)
    rows = db.execute("SELECT code, name FROM account WHERE parent_id=? AND is_group=0 AND active=1 ORDER BY code", (g,)).fetchall() if g else []
    out = [{"code": r["code"], "name": r["name"]} for r in rows]
    if cash:
        c = db.execute("SELECT code, name FROM account WHERE code='1100' AND active=1").fetchone()
        if c: out.insert(0, {"code": c["code"], "name": c["name"]})
    return out


def _bank(db, code, cash=False):
    code = str(code or "").strip()
    ok = {b["code"]: b for b in bank_accounts(db, cash)}
    if code not in ok:
        raise ErpError("Choose one of our bank accounts" + (" (or cash in hand)" if cash else ""))
    return ok[code]


def _acc_name(db, code):
    r = db.execute("SELECT name FROM account WHERE code=?", (code,)).fetchone() if code else None
    return r[0] if r else ""


def _check_bills(db, kind, p, a, bills):
    """v13g: the chosen bills must be this party's unpaid bills, not already covered by another open cheque, and add up to
    no more than the cheque. Returns rows to save."""
    if not bills: return []
    from . import bills as BL
    if not _bills_fit(db, kind, p):
        raise ErpError("Bills can be chosen only for a cheque from a customer or a cheque to a supplier / vehicle")
    ob = {b["line_id"]: b for b in BL.open_items(db, p)[0]}
    res = reserved(db, p["id"])
    rows, seen, tot = [], set(), 0
    for x in bills:
        lid = int((x or {}).get("bill_line_id") or 0); amt = to_paisa((x or {}).get("amount"))
        if amt <= 0: continue
        b = ob.get(lid)
        if not b: raise ErpError("A chosen bill is not an unpaid bill of " + p["name"])
        if lid in seen: raise ErpError("The same bill is chosen twice")
        seen.add(lid)
        lab = b["invoice"] or b["vno"]
        free = b["open"] - res.get(lid, [0])[0]
        if amt > free:
            raise ErpError(f"{lab}: only Rs {rs(max(free, 0)):,.2f} is left unpaid" + (f" (Rs {rs(res[lid][0]):,.2f} is already on cheque {', '.join(res[lid][1])})" if lid in res else ""))
        rows.append((lid, amt, lab, b["date"], b["due_date"])); tot += amt
    if tot > a:
        raise ErpError(f"The bills add up to Rs {rs(tot):,.2f}, more than the cheque (Rs {rs(a):,.2f})")
    return rows


def create(db, user, kind, party_id, cheque_no, bank, amount, cheque_date, received_date=None, note="", bank_account=None, bills=None):
    if kind not in KINDS: raise ErpError("Kind must be received or issued")
    p = db.execute("SELECT * FROM party WHERE id=?", (party_id,)).fetchone()
    if not p: raise ErpError("Choose a party")
    no = (cheque_no or "").strip()
    if not no: raise ErpError("Cheque number is required")
    a = to_paisa(amount)
    if a <= 0: raise ErpError("Amount must be above zero")
    cd = _date(cheque_date); rd = _date(received_date or dt.date.today().isoformat())
    bank = (bank or "").strip(); ba = ""
    if kind == "issued":
        if not bank_account: raise ErpError("Choose our bank account this cheque is drawn on")
        b = _bank(db, bank_account); ba = b["code"]; bank = bank or b["name"]
        dup = db.execute("SELECT 1 FROM pdc WHERE kind='issued' AND lower(cheque_no)=lower(?) AND (bank_account=? OR lower(bank)=lower(?)) "
                         "AND status IN ('pending','deposited','cleared')", (no, ba, bank)).fetchone()
    else:
        if bank_account: ba = _bank(db, bank_account, True)["code"]
        dup = db.execute("SELECT 1 FROM pdc WHERE kind='received' AND lower(cheque_no)=lower(?) AND lower(bank)=lower(?) "
                         "AND status IN ('pending','deposited','cleared')", (no, bank)).fetchone()
    if dup: raise ErpError("A cheque with this number and bank is already recorded")
    brows = _check_bills(db, kind, p, a, bills)
    try:
        cur = db.execute("INSERT INTO pdc(kind,party_id,cheque_no,bank,amount,cheque_date,received_date,note,created_by,bank_account) VALUES(?,?,?,?,?,?,?,?,?,?)",
                         (kind, party_id, no, bank, a, cd, rd, note or "", user, ba))
        for lid, amt, lab, bd, due in brows:
            db.execute("INSERT INTO pdc_bill(pdc_id, bill_line_id, amount, label, bill_date, due_date) VALUES(?,?,?,?,?,?)", (cur.lastrowid, lid, amt, lab, bd, due))
        audit(db, user, "pdc.create", f"{kind} {no} {rs(a):,.2f} {p['name']}" + (" for " + ", ".join(r[2] for r in brows) if brows else "")); db.commit()
    except Exception:
        db.rollback(); raise
    return cur.lastrowid


def _allocations(db, c):
    """v13g: the bills this cheque pays, as allocations for the receipt / payment (capped at what is still unpaid now)."""
    rows = db.execute("SELECT * FROM pdc_bill WHERE pdc_id=? ORDER BY id", (c["id"],)).fetchall()
    if not rows: return None
    from . import bills as BL
    p = db.execute("SELECT * FROM party WHERE id=?", (c["party_id"],)).fetchone()
    if not p or not _bills_fit(db, c["kind"], p): return None
    ob = {b["line_id"]: b for b in BL.open_items(db, p)[0]}
    out, left = [], c["amount"]
    for r in rows:
        b = ob.get(r["bill_line_id"])
        v = min(r["amount"], b["open"] if b else 0, left)
        if v > 0:
            out.append({"bill_line_id": r["bill_line_id"], "amount": rs(v)}); left -= v
    return out or None


def _get(db, pid):
    r = db.execute("SELECT c.*, p.name pn FROM pdc c LEFT JOIN party p ON p.id=c.party_id WHERE c.id=?", (pid,)).fetchone()
    if not r: raise ErpError("Cheque not found")
    return r


def label(db, pid):
    """Short text for the Supervision list: cheque no, party, amount."""
    try:
        c = _get(db, pid)
        return f" {c['cheque_no']} {c['pn'] or ''} Rs {rs(c['amount']):,.0f}"
    except Exception:
        return ""


def deposit(db, user, pid, bank_account=None):
    c = _get(db, pid)
    if c["kind"] != "received" or c["status"] != "pending": raise ErpError("Only a waiting received cheque can be marked as deposited")
    ba = _bank(db, bank_account, True)["code"] if bank_account else (c["bank_account"] or "")
    db.execute("UPDATE pdc SET status='deposited', bank_account=? WHERE id=?", (ba, pid))
    audit(db, user, "pdc.deposit", c["cheque_no"]); db.commit()


def clear(db, user, pid, date, bank_account=None):
    """Realise the cheque: post the receipt / payment through our bank account."""
    c = _get(db, pid)
    if c["status"] not in OPEN: raise ErpError(f"This cheque is already {WORD.get(c['status'], c['status'])}")
    d = _date(date)
    if d < c["cheque_date"]: raise ErpError(f"This cheque is dated {_dmy(c['cheque_date'])}. It cannot be realised before its date.")
    if d > dt.date.today().isoformat(): raise ErpError("The realised date cannot be after today")
    rec = c["kind"] == "received"
    code = (bank_account or c["bank_account"] or "1210") if rec else (c["bank_account"] or bank_account or "1210")
    b = _bank(db, code, rec)
    note = (f"Cheque {c['cheque_no']}" + (f" ({c['bank']})" if c["bank"] else "") + (" received from " if rec else " paid to ")
            + (c["pn"] or "party") + f", dated {_dmy(c['cheque_date'])}")
    f = acct.receipt if rec else acct.payment
    al = _allocations(db, c)                                         # v13g: settles the bills the cheque was made for
    if al:
        note += " for " + ", ".join(r["label"] for r in db.execute("SELECT label FROM pdc_bill WHERE pdc_id=? ORDER BY id", (c["id"],)))
    jid = f(db, user, d, c["party_id"], rs(c["amount"]), b["code"], note, allocations=al)
    db.execute("UPDATE pdc SET status='cleared', cleared_date=?, journal_id=?, bank_account=? WHERE id=?", (d, jid, b["code"], pid))
    audit(db, user, "pdc.clear", c["cheque_no"]); db.commit(); return jid


def bounce(db, user, pid, date, bank_charge=0, bank_account=None):
    c = _get(db, pid)
    if c["status"] not in OPEN: raise ErpError(f"This cheque is already {WORD.get(c['status'], c['status'])}. If it was realised by mistake, void its voucher first.")
    d = _date(date); ch = to_paisa(bank_charge); jid = None
    if ch > 0:
        code = bank_account or c["bank_account"]
        if not code: raise ErpError("Choose the bank account that was charged")
        code = _bank(db, code, c["kind"] == "received")["code"]
        jid = acct.post(db, user, d, "JV", f"Bounced cheque {c['cheque_no']} ({c['pn'] or ''}): bank charges",
                        [{"account": "5900", "debit": rs(ch)}, {"account": code, "credit": rs(ch)}])
    db.execute("UPDATE pdc SET status='bounced', cleared_date=?, journal_id=? WHERE id=?", (d, jid, pid))
    audit(db, user, "pdc.bounce", c["cheque_no"]); db.commit()


def cancel(db, user, pid):
    c = _get(db, pid)
    if c["status"] != "pending": raise ErpError("Only a waiting cheque can be cancelled")
    db.execute("UPDATE pdc SET status='cancelled' WHERE id=?", (pid,)); audit(db, user, "pdc.cancel", c["cheque_no"]); db.commit()


def _bills_of(db, ids):
    out = {}
    if not ids: return out
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        for r in db.execute("SELECT * FROM pdc_bill WHERE pdc_id IN (%s) ORDER BY id" % ",".join("?" * len(part)), part):
            out.setdefault(r["pdc_id"], []).append({"bill": r["label"], "amount": rs(r["amount"]), "date": r["bill_date"], "due_date": r["due_date"]})
    return out


def _row(r, td, names):
    days = (dt.date.fromisoformat(r["cheque_date"]) - td).days
    flag = "" if r["status"] not in OPEN else ("overdue" if days < 0 else "due_today" if days == 0 else "due_soon" if days <= 7 else "")
    ba = r["bank_account"] or ""
    return {"id": r["id"], "kind": r["kind"], "party_id": r["party_id"], "party": r["pn"], "party_kind": r["pk"], "cheque_no": r["cheque_no"],
            "bank": r["bank"], "bank_account": ba, "bank_account_name": names.get(ba, ""), "amount": rs(r["amount"]),
            "cheque_date": r["cheque_date"], "received_date": r["received_date"], "status": r["status"], "days": days, "flag": flag,
            "note": r["note"], "cleared_date": r["cleared_date"], "journal_id": r["journal_id"], "by": r["created_by"]}


def listing(db, today, status=None, kind=None, frm=None, to=None, party_id=None):
    q, a = "SELECT c.*, p.name pn, p.kind pk FROM pdc c JOIN party p ON p.id=c.party_id WHERE 1=1", []
    if status == "open": q += " AND c.status IN ('pending','deposited')"
    elif status: q += " AND c.status=?"; a.append(status)
    if kind: q += " AND c.kind=?"; a.append(kind)
    if frm: q += " AND c.cheque_date>=?"; a.append(frm)
    if to: q += " AND c.cheque_date<=?"; a.append(to)
    if party_id: q += " AND c.party_id=?"; a.append(int(party_id))
    td = dt.date.fromisoformat(today)
    names = {r["code"]: r["name"] for r in db.execute("SELECT code, name FROM account WHERE party_id IS NULL")}
    out = [_row(r, td, names) for r in db.execute(q + " ORDER BY c.cheque_date, c.id", a)]
    bl = _bills_of(db, [x["id"] for x in out])                     # v13g: which bills each cheque pays
    for x in out:
        x["bills"] = bl.get(x["id"], [])
    return out


def summary(db, today, days_ahead=7):
    rows = listing(db, today, "open")
    s = {"received_open": 0, "issued_open": 0, "due_week_received": 0, "due_week_issued": 0, "overdue_count": 0,
         "received_count": 0, "issued_count": 0, "due_today_count": 0}
    for r in rows:
        s[r["kind"] + "_open"] += r["amount"]; s[r["kind"] + "_count"] += 1
        if r["days"] <= days_ahead: s["due_week_" + r["kind"]] += r["amount"]
        if r["days"] < 0: s["overdue_count"] += 1
        if r["days"] == 0: s["due_today_count"] += 1
    soon = [r for r in rows if r["days"] <= days_ahead]
    need = {}
    for r in soon:
        if r["kind"] == "issued" and r["bank_account"]:
            need[r["bank_account"]] = need.get(r["bank_account"], 0) + to_paisa(r["amount"])
    cover = []
    for code, amt in sorted(need.items()):
        acc = db.execute("SELECT id, name FROM account WHERE code=?", (code,)).fetchone()
        if not acc: continue
        bal = db.execute("SELECT COALESCE(SUM(debit-credit),0) FROM journal_line WHERE account_id=?", (acc[0],)).fetchone()[0]
        cover.append({"code": code, "name": acc[1], "balance": rs(bal), "due": rs(amt), "short": rs(max(0, amt - bal))})
    out = {k: (round(v, 2) if not k.endswith("_count") else v) for k, v in s.items()}
    out.update({"due_soon": soon[:10], "issued_due": [r for r in soon if r["kind"] == "issued"][:50],
                "received_due": [r for r in soon if r["kind"] == "received"][:50], "bank_cover": cover, "days_ahead": days_ahead})
    return out


def ledger_memo(db, account_id, today):
    """Open cheques for a statement, shown under it and kept out of its balance.
    A party's account: every open cheque of that party. Our bank (or cash) account: issued cheques drawn on it and
    received cheques going into it. debit / credit = how this account will move when the cheque is realised."""
    a = db.execute("SELECT * FROM account WHERE id=?", (int(account_id),)).fetchone()
    if not a: return []
    if a["party_id"]: w, args = "c.party_id=?", [a["party_id"]]
    else: w, args = "c.bank_account=?", [a["code"]]
    td = dt.date.fromisoformat(today)
    names = {r["code"]: r["name"] for r in db.execute("SELECT code, name FROM account WHERE party_id IS NULL")}
    out = []
    for r in db.execute("SELECT c.*, p.name pn, p.kind pk FROM pdc c JOIN party p ON p.id=c.party_id WHERE c.status IN ('pending','deposited') AND "
                        + w + " ORDER BY c.cheque_date, c.id", args):
        x = _row(r, td, names); rec = x["kind"] == "received"; amt = x["amount"]
        if a["party_id"]: x["debit"], x["credit"] = (0, amt) if rec else (amt, 0)
        else: x["debit"], x["credit"] = (amt, 0) if rec else (0, amt)
        out.append(x)
    bl = _bills_of(db, [x["id"] for x in out])                     # v13g
    for x in out:
        x["bills"] = bl.get(x["id"], [])
    return out


def pending_by_party(db):
    return {r["party_id"]: rs(r["s"]) for r in db.execute("SELECT party_id, SUM(amount) s FROM pdc WHERE status IN ('pending','deposited') AND kind='received' GROUP BY party_id")}
