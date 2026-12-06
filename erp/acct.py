"""Accounting engine: accounts, parties, balanced journal posting, vouchers, void, period lock."""
import datetime as dt
from .db import ErpError, to_paisa, rs, audit, setting, set_setting, PARTY_PARENT, TYPES, seq_no

def _date(s):
    try: return dt.date.fromisoformat(s).isoformat()
    except Exception: raise ErpError("Date must look like 2026-10-21")

def account(db, ref):
    r = db.execute("SELECT * FROM account WHERE id=?" if isinstance(ref, int) else "SELECT * FROM account WHERE code=?", (ref,)).fetchone()
    if not r: raise ErpError(f"Account not found: {ref}")
    return r

def create_account(db, user, code, name, typ, parent_code=None, is_group=0):
    if typ not in TYPES: raise ErpError("Type must be asset, liability, equity, income or expense")
    if not code or not name: raise ErpError("Code and name are required")
    if db.execute("SELECT 1 FROM account WHERE code=?", (code,)).fetchone(): raise ErpError("Account code already exists")
    pid = None
    if parent_code:
        p = account(db, parent_code)
        if not p["is_group"]: raise ErpError("Parent must be a group account")
        if p["type"] != typ: raise ErpError("Account type must match the parent type")
        pid = p["id"]
    cur = db.execute("INSERT INTO account(code,name,type,parent_id,is_group) VALUES(?,?,?,?,?)", (code, name, typ, pid, int(bool(is_group))))
    audit(db, user, "account.create", f"{code} {name}")
    db.commit()
    return cur.lastrowid

def create_party(db, user, name, kind, phone="", city="", credit_days=0, credit_limit=0):
    name = (name or "").strip()
    if not name: raise ErpError("Party name is required")
    if kind not in PARTY_PARENT: raise ErpError("Kind must be customer, supplier or transporter")
    if db.execute("SELECT 1 FROM party WHERE lower(name)=lower(?)", (name,)).fetchone(): raise ErpError("A party with this name already exists")
    parent = account(db, PARTY_PARENT[kind])
    code = seq_no(db, "account", "code", parent["code"], 4, "parent_id=?", (parent["id"],))
    aid = db.execute("INSERT INTO account(code,name,type,parent_id,is_group) VALUES(?,?,?,?,0)", (code, name, parent["type"], parent["id"])).lastrowid
    pid = db.execute("INSERT INTO party(name,kind,phone,city,credit_days,credit_limit,account_id) VALUES(?,?,?,?,?,?,?)",
                     (name, kind, phone, city, int(credit_days or 0), to_paisa(credit_limit), aid)).lastrowid
    db.execute("UPDATE account SET party_id=? WHERE id=?", (pid, aid))
    audit(db, user, "party.create", f"{kind} {name}")
    db.commit()
    return pid

def locked_credit(db, party_id):
    """A party whose credit days are locked gets its own credit days on every bill. None when not locked."""
    try:
        r = db.execute("SELECT credit_days, lock_credit FROM party WHERE id=?", (party_id,)).fetchone()
    except Exception:
        return None
    return int(r["credit_days"] or 0) if r and r["lock_credit"] else None

def set_party_credit(db, user, party_id, credit_days, lock):
    """Admin sets a party's credit days and whether every bill must use them."""
    p = db.execute("SELECT name FROM party WHERE id=?", (int(party_id),)).fetchone()
    if not p: raise ErpError("Party not found")
    cd = int(credit_days or 0)
    if cd < 0 or cd > 365: raise ErpError("Credit days must be between 0 and 365")
    db.execute("UPDATE party SET credit_days=?, lock_credit=? WHERE id=?", (cd, 1 if lock else 0, int(party_id)))
    audit(db, user, "party.credit", f"{p['name']}: {cd} days" + (", locked" if lock else ""))
    db.commit()

def party_account_id(db, party_id):
    r = db.execute("SELECT account_id FROM party WHERE id=?", (party_id,)).fetchone()
    if not r: raise ErpError("Party not found")
    return r[0]

def check_open(db, vdate):
    lock = setting(db, "lock_date")
    if lock and vdate <= lock: raise ErpError(f"Books are locked up to {lock}. Entries on or before this date are not allowed.")

def _next_vno(db, vtype):
    return seq_no(db, "journal", "vno", vtype, 6, "vtype=?", (vtype,))      # v14a: shop server series JV-S00001

def post(db, user, vdate, vtype, narration, lines, ref_type=None, ref_id=None, commit=True, reversal_of=None):
    """lines: [{'account_id' or 'account' (code) or 'party_id', 'debit': rupees, 'credit': rupees, 'due_date', 'memo'}]
    Rule: total debit must equal total credit. Returns journal id."""
    vdate = _date(vdate); check_open(db, vdate)
    if len(lines) < 2: raise ErpError("An entry needs at least two lines")
    rows, td, tc = [], 0, 0
    for l in lines:
        if l.get("party_id"): acc = account(db, party_account_id(db, int(l["party_id"])))
        elif l.get("account_id"): acc = account(db, int(l["account_id"]))
        elif l.get("account"): acc = account(db, l["account"])
        else: raise ErpError("Every line needs an account")
        if acc["is_group"]: raise ErpError(f"{acc['name']} is a group. Choose an account inside it.")
        if not acc["active"]: raise ErpError(f"{acc['name']} is inactive")
        d, c = to_paisa(l.get("debit")), to_paisa(l.get("credit"))
        if d < 0 or c < 0: raise ErpError("Amounts cannot be negative")
        if (d > 0) == (c > 0): raise ErpError("Each line must have either a debit or a credit amount")
        due = l.get("due_date") or None
        if due: due = _date(due)
        rows.append((acc["id"], d, c, due, l.get("memo") or "")); td += d; tc += c
    if td != tc: raise ErpError(f"Entry is not balanced: debit {rs(td):,.2f}, credit {rs(tc):,.2f}")
    if vtype != "VOID" and not reversal_of: _check_cash(db, rows)
    try:
        jid = db.execute("INSERT INTO journal(vno,vdate,vtype,narration,ref_type,ref_id,created_by,reversal_of) VALUES(?,?,?,?,?,?,?,?)",
                         (_next_vno(db, vtype), vdate, vtype, narration or "", ref_type, ref_id, user, reversal_of)).lastrowid
        for r in rows:
            db.execute("INSERT INTO journal_line(journal_id,account_id,debit,credit,due_date,memo) VALUES(?,?,?,?,?,?)", (jid, *r))
        audit(db, user, "journal.post", f"{vtype} {vdate} {rs(td):,.2f}")
        if commit: db.commit()
    except Exception:
        db.rollback(); raise
    return jid

def _check_cash(db, rows):
    """Cash in hand cannot go below zero (unless the admin allows it in Settings). Banks may go into overdraft."""
    if setting(db, "allow_negative_cash", "0") == "1": return
    cash = db.execute("SELECT id FROM account WHERE code='1100'").fetchone()
    if not cash: return
    out = sum(c - d for aid, d, c, _, _ in rows if aid == cash[0])
    if out <= 0: return
    bal = db.execute("SELECT COALESCE(SUM(debit-credit),0) FROM journal_line WHERE account_id=?", (cash[0],)).fetchone()[0]
    if bal - out < 0:
        raise ErpError(f"Not enough cash in hand. Cash in hand is {rs(bal):,.2f} but this entry pays out {rs(out):,.2f}. "
                       "Enter the opening cash or the money received first, or pay from the bank.")

def _settle(db, user, kind, vdate, party_id, amount, cash_account, narration, allocations, direction):
    from . import bills
    lines = ([{"account": cash_account, "debit": amount}, {"party_id": party_id, "credit": amount}] if direction == "in"
             else [{"party_id": party_id, "debit": amount}, {"account": cash_account, "credit": amount}])
    jid = post(db, user, vdate, kind, narration or ("Receipt" if direction == "in" else "Payment"), lines, commit=False)
    try:
        bills.allocate(db, user, jid, party_id, allocations, direction)
        db.commit()
    except Exception:
        db.rollback(); raise
    return jid

def receipt(db, user, vdate, party_id, amount, cash_account, narration="", mode_note="", allocations=None):
    """Money received from a party: Dr cash/bank, Cr party. allocations: [{'bill_line_id', 'amount'}] = which bills it pays."""
    if to_paisa(amount) <= 0: raise ErpError("Amount must be above zero")
    return _settle(db, user, "RV", vdate, party_id, amount, cash_account, narration, allocations, "in")

def payment(db, user, vdate, party_id, amount, cash_account, narration="", allocations=None):
    """Money paid to a party: Dr party, Cr cash/bank."""
    if to_paisa(amount) <= 0: raise ErpError("Amount must be above zero")
    return _settle(db, user, "PV", vdate, party_id, amount, cash_account, narration, allocations, "out")

def expense(db, user, vdate, expense_account, amount, cash_account, narration=""):
    if to_paisa(amount) <= 0: raise ErpError("Amount must be above zero")
    return post(db, user, vdate, "EV", narration or "Expense", [
        {"account": expense_account, "debit": amount}, {"account": cash_account, "credit": amount}])

def void(db, user, journal_id, vdate=None):
    """Never delete. A reversing entry is posted, both stay visible for audit."""
    j = db.execute("SELECT * FROM journal WHERE id=?", (journal_id,)).fetchone()
    if not j: raise ErpError("Entry not found")
    if j["voided"]: raise ErpError("Entry is already voided")
    if j["reversal_of"]: raise ErpError("A reversing entry cannot be voided")
    check_open(db, j["vdate"])
    lines = db.execute("SELECT * FROM journal_line WHERE journal_id=?", (journal_id,)).fetchall()
    rev = [{"account_id": l["account_id"], "debit": rs(l["credit"]), "credit": rs(l["debit"]), "due_date": l["due_date"]} for l in lines]
    rid = post(db, user, vdate or j["vdate"], "VOID", f"Void of {j['vno']}", rev, commit=False, reversal_of=journal_id)
    db.execute("UPDATE journal SET voided=1 WHERE id=?", (journal_id,))
    audit(db, user, "journal.void", j["vno"])
    db.commit()
    return rid

def set_lock_date(db, user, d):
    d = _date(d) if d else ""
    set_setting(db, "lock_date", d); audit(db, user, "lock", d); db.commit()

def opening_balance(db, user, vdate, account_ref, amount, side, memo="Opening balance", commit=True):
    """Posts one opening line against Opening Balance Equity. side = 'Dr' or 'Cr'. party refs: {'party_id': n}."""
    amt = abs(float(amount))
    if amt == 0: return None
    if side not in ("Dr", "Cr"): raise ErpError("Side must be Dr or Cr")
    line = dict(account_ref) if isinstance(account_ref, dict) else {"account": account_ref}
    line["debit" if side == "Dr" else "credit"] = amt; line["memo"] = memo
    off = {"account": "3300", "credit" if side == "Dr" else "debit": amt, "memo": memo}
    return post(db, user, vdate, "OB", memo, [line, off], commit=commit)

def cash_entry(db, user, vdate, direction, amount, cash_account, party_id=None, account_id=None, narration="", allocations=None):
    """Cash book entry. direction 'in' = money received, 'out' = money paid.
    The other side is a party (customer, supplier, vehicle) or an account (expense, income, capital, loan...)."""
    if direction not in ("in", "out"): raise ErpError("Choose cash in or cash out")
    if to_paisa(amount) <= 0: raise ErpError("Amount must be above zero")
    cash = account(db, cash_account)
    if cash["is_group"] or cash["type"] != "asset": raise ErpError("Choose the cash or bank book")
    if party_id:
        return (receipt if direction == "in" else payment)(db, user, vdate, int(party_id), amount, cash_account, narration, allocations=allocations)
    if not account_id: raise ErpError("Choose who the money is from or for")
    other = account(db, int(account_id))
    if other["id"] == cash["id"]: raise ErpError("The other side cannot be the same cash book")
    if other["party_id"]: return (receipt if direction == "in" else payment)(db, user, vdate, other["party_id"], amount, cash_account, narration, allocations=allocations)
    if direction == "in":
        return post(db, user, vdate, "RV", narration or "Cash received", [{"account": cash_account, "debit": amount}, {"account_id": other["id"], "credit": amount}])
    return post(db, user, vdate, "PV", narration or "Cash paid", [{"account_id": other["id"], "debit": amount}, {"account": cash_account, "credit": amount}])
