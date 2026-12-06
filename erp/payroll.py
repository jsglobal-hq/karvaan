"""v12o: payroll - staff on a fixed monthly salary, and daily wages (mazdoori) of labourers.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

Monthly staff
- Every employee has his own account in the books (Staff Salary Accounts, 2160-xxxx). Credit = salary we owe him,
  debit = advance he has taken (he owes us).
- Advance to staff:   Dr employee, Cr cash / bank (payment voucher).
- Salary sheet:       once a month: salary + bonus - deduction for each employee.  Dr Salaries and Wages (5300), Cr each employee (JV).
                      The advance he took is cut in full from this salary, because it is in the same account: net to pay = what the
                      account owes him after the salary (it can stay below zero when the advance is bigger than the salary).
- Pay salary:         Dr employee, Cr cash / bank (payment voucher), never more than what we owe him.
No attendance: the salary is fixed; a short month or a fine is typed as a deduction, overtime / Eid money as a bonus.

Daily wages (mazdoori)
- Labourers are paid in cash the same day. One wage entry = one day's work of one or more labourers: day wage (dihari) or by the
  bag / carton (loading, unloading) at the rate of that work. Dr the work's expense account (Daily Wages 5350, Loading and
  Unloading 5600 ...), Cr cash / bank (expense voucher). Nothing stays to pay.
"""
import calendar
import datetime as dt
import re
from decimal import Decimal, InvalidOperation
from html import escape as e

from .db import ErpError, to_paisa, rs, audit, setting, seq_no
from . import acct
from .acct import _date

_G = {}


def _db():
    return _G["DB"]


STAFF_GROUP = ("2160", "Staff Salary Accounts")
SALARY_ACC = ("5300", "Salaries and Wages")
WAGE_ACC = ("5350", "Daily Wages (Mazdoori)")
LOADING_ACC = ("5600", "Loading and Unloading")
WORK_DEFAULT = [("Day wage (dihari)", "day", 0, WAGE_ACC[0]), ("Bag loading / unloading", "bag", 0, LOADING_ACC[0]),
                ("Carton loading / unloading", "carton", 0, LOADING_ACC[0])]
UNITS = ("day", "bag", "carton", "piece", "hour", "trip", "kg")


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS employee(id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT NOT NULL, post TEXT DEFAULT '', phone TEXT DEFAULT '',
  join_date TEXT DEFAULT '', salary INT DEFAULT 0, account_id INT, active INT DEFAULT 1, note TEXT DEFAULT '', created_by TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS pay_run(id INTEGER PRIMARY KEY, month TEXT, pdate TEXT, status TEXT DEFAULT 'posted', journal_id INT, total INT DEFAULT 0,
  note TEXT DEFAULT '', created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, voided_by TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS pay_line(id INTEGER PRIMARY KEY, run_id INT, employee_id INT, salary INT DEFAULT 0, bonus INT DEFAULT 0, deduction INT DEFAULT 0,
  amount INT DEFAULT 0, before_bal INT DEFAULT 0, note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_pay_line_r ON pay_line(run_id);
CREATE TABLE IF NOT EXISTS labourer(id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, phone TEXT DEFAULT '', day_rate INT DEFAULT 0, active INT DEFAULT 1,
  created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS work_type(id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, unit TEXT DEFAULT 'day', rate INT DEFAULT 0,
  account_code TEXT DEFAULT '5350', active INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS wage_entry(id INTEGER PRIMARY KEY, number TEXT UNIQUE, wdate TEXT, cash_account TEXT, total INT DEFAULT 0, note TEXT DEFAULT '',
  journal_id INT, status TEXT DEFAULT 'posted', created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS wage_line(id INTEGER PRIMARY KEY, entry_id INT, labourer_id INT, work_type_id INT, qty INT DEFAULT 0, rate INT DEFAULT 0,
  amount INT DEFAULT 0, note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_wage_line_e ON wage_line(entry_id);
CREATE INDEX IF NOT EXISTS ix_wage_line_l ON wage_line(labourer_id);
""")
    _acc(db, STAFF_GROUP[0], STAFF_GROUP[1], "liability", "2000", 1)
    _acc(db, SALARY_ACC[0], SALARY_ACC[1], "expense", "5000", 0)
    _acc(db, WAGE_ACC[0], WAGE_ACC[1], "expense", "5000", 0)
    _acc(db, LOADING_ACC[0], LOADING_ACC[1], "expense", "5000", 0)
    if not db.execute("SELECT 1 FROM work_type").fetchone():
        db.executemany("INSERT INTO work_type(name,unit,rate,account_code) VALUES(?,?,?,?)", WORK_DEFAULT)
    db.commit()


def _acc(db, code, name, typ, parent, group):
    if db.execute("SELECT 1 FROM account WHERE code=?", (code,)).fetchone():
        return
    p = db.execute("SELECT id FROM account WHERE code=?", (parent,)).fetchone()
    db.execute("INSERT INTO account(code,name,type,parent_id,is_group) VALUES(?,?,?,?,?)", (code, name, typ, p[0] if p else None, group))


# ---------------------------------------------------------------- small helpers
def _clean(s, n=80):
    return " ".join(str(s or "").split())[:n]


def _money(x, what="Amount", allow_zero=True):
    try:
        v = Decimal(str(x if x not in (None, "") else 0).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        raise ErpError(f"{what} must be a number")
    if v < 0:
        raise ErpError(f"{what} cannot be below zero")
    if v > Decimal("100000000"):
        raise ErpError(f"{what} is too big")
    p = to_paisa(v)
    if not allow_zero and p <= 0:
        raise ErpError(f"{what} must be above zero")
    return p


def _qty(x, what="Quantity"):
    try:
        v = Decimal(str(x if x not in (None, "") else 0).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        raise ErpError(f"{what} must be a number")
    if v <= 0:
        raise ErpError(f"{what} must be above zero")
    if v > 100000:
        raise ErpError(f"{what} is too big")
    return int((v * 1000).to_integral_value())          # milli-units (2.5 days = 2500)


def _id(x, what):
    try:
        return int(x)
    except (TypeError, ValueError):
        raise ErpError(f"Choose the {what}")


def _month(s):
    s = str(s or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}", s) or not 1 <= int(s[5:]) <= 12:
        raise ErpError("Month must look like 2026-10")
    return s


def month_name(m):
    return calendar.month_name[int(m[5:])] + " " + m[:4]


def _last_day(m):
    y, mo = int(m[:4]), int(m[5:])
    return dt.date(y, mo, calendar.monthrange(y, mo)[1]).isoformat()


def _today():
    return dt.date.today().isoformat()


def cash_accounts(db):
    """Cash in Hand and the bank accounts (the counter cash is not here: take it out at the counter first)."""
    rows = db.execute("SELECT code, name FROM account WHERE is_group=0 AND active=1 AND type='asset' AND (code='1100' OR code GLOB '12[0-9][0-9]') ORDER BY code").fetchall()
    return [{"code": r["code"], "name": r["name"]} for r in rows]


def _cash(db, code):
    code = str(code or "1100")
    if code not in [c["code"] for c in cash_accounts(db)]:
        raise ErpError("Choose Cash in Hand or a bank to pay from")
    return code


def _emp(db, eid):
    r = db.execute("SELECT * FROM employee WHERE id=?", (_id(eid, "employee"),)).fetchone()
    if not r:
        raise ErpError("Employee not found")
    return r


def balance(db, account_id, upto=None):
    """Credit - debit of the employee's account: above 0 = we owe him, below 0 = advance he took."""
    q = "SELECT COALESCE(SUM(jl.credit-jl.debit),0) FROM journal_line jl JOIN journal j ON j.id=jl.journal_id WHERE jl.account_id=?"
    a = [account_id]
    if upto:
        q += " AND j.vdate<=?"; a.append(upto)
    return db.execute(q, a).fetchone()[0]


def _emp_out(db, r):
    b = balance(db, r["account_id"])
    return {"id": r["id"], "code": r["code"], "name": r["name"], "post": r["post"] or "", "phone": r["phone"] or "", "join_date": r["join_date"] or "",
            "salary": rs(r["salary"]), "active": r["active"], "note": r["note"] or "", "account_id": r["account_id"],
            "balance": rs(b), "owed": rs(max(b, 0)), "advance": rs(max(-b, 0))}


# ---------------------------------------------------------------- employees
def staff(db, all_=False):
    rows = db.execute("SELECT * FROM employee" + ("" if all_ else " WHERE active=1") + " ORDER BY active DESC, name").fetchall()
    out = [_emp_out(db, r) for r in rows]
    act = [x for x in out if x["active"]]
    return {"staff": out, "total_salary": round(sum(x["salary"] for x in act), 2), "total_advance": round(sum(x["advance"] for x in out), 2),
            "total_owed": round(sum(x["owed"] for x in out), 2), "cash_accounts": cash_accounts(db)}


def save_employee(db, user, b):
    name = _clean(b.get("name"), 60).upper()
    if len(name) < 2:
        raise ErpError("Type the employee's name")
    salary = _money(b.get("salary"), "Monthly salary")
    post_ = _clean(b.get("post"), 40)
    phone = _clean(b.get("phone"), 20)
    jd = b.get("join_date") or ""
    if jd:
        jd = _date(jd)
    note = _clean(b.get("note"), 120)
    eid = b.get("id")
    try:
        if eid:
            r = _emp(db, eid)
            if db.execute("SELECT 1 FROM employee WHERE name=? AND id<>?", (name, r["id"])).fetchone():
                raise ErpError(f"{name} is already in the staff list")
            active = 1 if b.get("active", r["active"]) in (1, True, "1", "true") else 0
            if not active and r["active"]:
                bal = balance(db, r["account_id"])
                if bal:
                    raise ErpError(f"{name} still has a balance of Rs {abs(rs(bal)):,.2f} ({'we owe him' if bal > 0 else 'advance'}). Settle it first, then mark him as left.")
            db.execute("UPDATE employee SET name=?, post=?, phone=?, join_date=?, salary=?, active=?, note=? WHERE id=?",
                       (name, post_, phone, jd, salary, active, note, r["id"]))
            db.execute("UPDATE account SET name=? WHERE id=?", (name, r["account_id"]))
            changes = []
            if r["salary"] != salary:
                changes.append(f"salary {rs(r['salary']):,.0f} -> {rs(salary):,.0f}")
            if r["active"] != active:
                changes.append("left" if not active else "back")
            audit(db, user, "staff.edit", f"{r['code']} {name}" + (": " + ", ".join(changes) if changes else ""))
            db.commit()
            return {"id": r["id"], "code": r["code"], "name": name}
        if db.execute("SELECT 1 FROM employee WHERE name=?", (name,)).fetchone():
            raise ErpError(f"{name} is already in the staff list")
        if not salary:
            raise ErpError("Type the monthly salary")
        grp = db.execute("SELECT id, code FROM account WHERE code=?", (STAFF_GROUP[0],)).fetchone()
        code = seq_no(db, "employee", "code", "E", 3)
        acode = seq_no(db, "account", "code", grp["code"], 4, "parent_id=?", (grp["id"],))
        aid = db.execute("INSERT INTO account(code,name,type,parent_id,is_group) VALUES(?,?,?,?,0)", (acode, name, "liability", grp["id"])).lastrowid
        eid = db.execute("INSERT INTO employee(code,name,post,phone,join_date,salary,account_id,note,created_by) VALUES(?,?,?,?,?,?,?,?,?)",
                         (code, name, post_, phone, jd, salary, aid, note, user)).lastrowid
        audit(db, user, "staff.add", f"{code} {name} salary {rs(salary):,.0f}")
        ob = _money(b.get("opening"), "Opening balance")
        if ob:
            side = b.get("opening_side")
            if side not in ("advance", "owed"):
                raise ErpError("Choose what the opening balance is: advance he took, or salary we owe him")
            od = _date(b.get("opening_date") or _today())
            acct.opening_balance(db, user, od, {"account_id": aid}, rs(ob), "Dr" if side == "advance" else "Cr",
                                 memo=("Opening advance - " if side == "advance" else "Opening salary owed - ") + name, commit=False)
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"id": eid, "code": code, "name": name}


# ---------------------------------------------------------------- advance and salary payment
def advance(db, user, b):
    r = _emp(db, b.get("employee_id"))
    if not r["active"]:
        raise ErpError(f"{r['name']} has left. Mark him active again first.")
    amt = _money(b.get("amount"), "Advance", allow_zero=False)
    d = _date(b.get("date") or _today())
    cash = _cash(db, b.get("cash_account"))
    note = _clean(b.get("note"), 120)
    jid = acct.post(db, user, d, "PV", f"Advance to {r['name']}" + (f" - {note}" if note else ""),
                    [{"account_id": r["account_id"], "debit": rs(amt), "memo": "Advance"}, {"account": cash, "credit": rs(amt)}],
                    ref_type="staff_adv", ref_id=r["id"])
    vno = db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()[0]
    bal = balance(db, r["account_id"])
    return {"ok": True, "vno": vno, "journal_id": jid, "employee": r["name"], "amount": rs(amt), "balance": rs(bal), "advance_now": rs(max(-bal, 0))}


def pay(db, user, b):
    rows = b.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ErpError("Tick the staff to pay")
    d = _date(b.get("date") or _today())
    cash = _cash(db, b.get("cash_account"))
    run = None
    if b.get("run_id"):
        run = db.execute("SELECT * FROM pay_run WHERE id=? AND status='posted'", (_id(b.get("run_id"), "salary sheet"),)).fetchone()
    label = month_name(run["month"]) if run else ""
    out, seen = [], set()
    try:
        for x in rows:
            if not isinstance(x, dict):
                raise ErpError("Wrong data")
            r = _emp(db, x.get("employee_id"))
            if r["id"] in seen:
                raise ErpError(f"{r['name']} is twice in the list")
            seen.add(r["id"])
            amt = _money(x.get("amount"), f"{r['name']}: amount")
            if not amt:
                continue
            owed = balance(db, r["account_id"])
            if amt > owed:
                raise ErpError(f"{r['name']} is owed only Rs {max(rs(owed), 0):,.2f} now. For more money use Advance to staff.")
            jid = acct.post(db, user, d, "PV", f"Salary {label} paid to {r['name']}".replace("  ", " "),
                            [{"account_id": r["account_id"], "debit": rs(amt), "memo": "Salary paid"}, {"account": cash, "credit": rs(amt)}],
                            ref_type="salary_pay", ref_id=run["id"] if run else None, commit=False)
            vno = db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()[0]
            out.append({"employee": r["name"], "amount": rs(amt), "vno": vno})
        if not out:
            raise ErpError("Type the amount to pay")
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"ok": True, "paid": out, "total": round(sum(x["amount"] for x in out), 2)}


# ---------------------------------------------------------------- salary sheet
def _run_of(db, month):
    return db.execute("SELECT * FROM pay_run WHERE month=? AND status='posted' ORDER BY id DESC LIMIT 1", (month,)).fetchone()


def sheet(db, month):
    month = _month(month)
    run = _run_of(db, month)
    out = {"month": month, "name": month_name(month), "posted": bool(run), "cash_accounts": cash_accounts(db), "rows": []}
    if run:
        j = db.execute("SELECT vno FROM journal WHERE id=?", (run["journal_id"],)).fetchone()
        out.update({"run_id": run["id"], "date": run["pdate"], "vno": j[0] if j else "", "by": run["created_by"], "note": run["note"] or ""})
        for l in db.execute("SELECT pl.*, e.code, e.name, e.post, e.account_id, e.active FROM pay_line pl JOIN employee e ON e.id=pl.employee_id "
                            "WHERE pl.run_id=? ORDER BY e.name", (run["id"],)).fetchall():
            paid = db.execute("SELECT COALESCE(SUM(jl.debit),0) FROM journal j JOIN journal_line jl ON jl.journal_id=j.id "
                              "WHERE j.ref_type='salary_pay' AND j.ref_id=? AND j.voided=0 AND jl.account_id=?", (run["id"], l["account_id"])).fetchone()[0]
            now = balance(db, l["account_id"])
            net = l["amount"] + l["before_bal"]
            out["rows"].append({"employee_id": l["employee_id"], "code": l["code"], "name": l["name"], "post": l["post"] or "", "salary": rs(l["salary"]),
                                "bonus": rs(l["bonus"]), "deduction": rs(l["deduction"]), "amount": rs(l["amount"]),
                                "advance": rs(max(-l["before_bal"], 0)), "old_owed": rs(max(l["before_bal"], 0)), "net": rs(net),
                                "paid": rs(paid), "owed_now": rs(max(now, 0)), "advance_now": rs(max(-now, 0)), "note": l["note"] or ""})
    else:
        for r in db.execute("SELECT * FROM employee WHERE active=1 ORDER BY name").fetchall():
            before = balance(db, r["account_id"])
            out["rows"].append({"employee_id": r["id"], "code": r["code"], "name": r["name"], "post": r["post"] or "", "salary": rs(r["salary"]),
                                "bonus": 0, "deduction": 0, "amount": rs(r["salary"]), "advance": rs(max(-before, 0)), "old_owed": rs(max(before, 0)),
                                "net": rs(r["salary"] + before), "note": ""})
    for k in ("salary", "bonus", "deduction", "amount", "advance", "old_owed", "net", "paid", "owed_now"):
        out["total_" + k] = round(sum(x.get(k, 0) or 0 for x in out["rows"]), 2)
    prev = db.execute("SELECT month FROM pay_run WHERE status='posted' ORDER BY month DESC LIMIT 1").fetchone()
    out["last_posted"] = prev[0] if prev else ""
    return out


def post_sheet(db, user, b):
    month = _month(b.get("month"))
    if _run_of(db, month):
        raise ErpError(f"Salary for {month_name(month)} is already made. Open it to pay, or undo it first.")
    if month > _today()[:7]:
        raise ErpError("The salary of a future month cannot be made yet")
    rows = b.get("rows")
    if not isinstance(rows, list):
        raise ErpError("Wrong data")
    d = min(_last_day(month), _today())
    lines, keep, seen = [], [], set()
    for x in rows:
        if not isinstance(x, dict):
            raise ErpError("Wrong data")
        r = _emp(db, x.get("employee_id"))
        if r["id"] in seen:
            raise ErpError(f"{r['name']} is twice in the sheet")
        seen.add(r["id"])
        if not r["active"]:
            raise ErpError(f"{r['name']} has left")
        sal = r["salary"]
        bonus = _money(x.get("bonus"), f"{r['name']}: bonus")
        ded = _money(x.get("deduction"), f"{r['name']}: deduction")
        amt = sal + bonus - ded
        if amt < 0:
            raise ErpError(f"{r['name']}: the deduction is more than the salary and bonus")
        keep.append((r, sal, bonus, ded, amt, _clean(x.get("note"), 80)))
    if not keep:
        raise ErpError("There is no staff to pay. Add the staff first.")
    total = sum(k[4] for k in keep)
    if total <= 0:
        raise ErpError("The salary sheet comes to zero")
    try:
        for r, sal, bonus, ded, amt, note in keep:
            if amt:
                lines.append({"account_id": r["account_id"], "credit": rs(amt), "memo": f"Salary {month_name(month)}" + (f" - {note}" if note else "")})
        lines.insert(0, {"account": SALARY_ACC[0], "debit": rs(total), "memo": f"Salary {month_name(month)}"})
        befores = {r["id"]: balance(db, r["account_id"]) for r, *_ in keep}
        jid = acct.post(db, user, d, "JV", f"Staff salary for {month_name(month)}", lines, ref_type="salary", commit=False)
        rid = db.execute("INSERT INTO pay_run(month,pdate,status,journal_id,total,note,created_by) VALUES(?,?,?,?,?,?,?)",
                         (month, d, "posted", jid, total, _clean(b.get("note"), 120), user)).lastrowid
        db.execute("UPDATE journal SET ref_id=? WHERE id=?", (rid, jid))
        for r, sal, bonus, ded, amt, note in keep:
            db.execute("INSERT INTO pay_line(run_id,employee_id,salary,bonus,deduction,amount,before_bal,note) VALUES(?,?,?,?,?,?,?,?)",
                       (rid, r["id"], sal, bonus, ded, amt, befores[r["id"]], note))
        audit(db, user, "salary.post", f"{month} {len(keep)} staff Rs {rs(total):,.0f}")
        db.commit()
    except Exception:
        db.rollback(); raise
    vno = db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()[0]
    return {"ok": True, "run_id": rid, "vno": vno, "total": rs(total), "month": month}


def void_sheet(db, user, rid):
    run = db.execute("SELECT * FROM pay_run WHERE id=?", (rid,)).fetchone()
    if not run or run["status"] != "posted":
        raise ErpError("Salary sheet not found")
    paid = db.execute("SELECT COUNT(*) FROM journal WHERE ref_type='salary_pay' AND ref_id=? AND voided=0", (rid,)).fetchone()[0]
    if paid:
        raise ErpError(f"{paid} salary payment(s) of {month_name(run['month'])} are already made. Delete those payments first (Day book), then undo the sheet.")
    acct.void(db, user, run["journal_id"])
    db.execute("UPDATE pay_run SET status='void', voided_by=? WHERE id=?", (user, rid))
    audit(db, user, "salary.void", run["month"])
    db.commit()
    return {"ok": True}


def statement(db, eid, frm=None, to=None):
    r = _emp(db, eid)
    frm = _date(frm) if frm else (_today()[:4] + "-01-01")
    to = _date(to) if to else _today()
    ob = db.execute("SELECT COALESCE(SUM(jl.credit-jl.debit),0) FROM journal_line jl JOIN journal j ON j.id=jl.journal_id WHERE jl.account_id=? AND j.vdate<?",
                    (r["account_id"], frm)).fetchone()[0]
    rows, bal = [], ob
    for l in db.execute("SELECT j.vdate, j.vno, j.narration, j.vtype, jl.debit, jl.credit, jl.memo FROM journal_line jl JOIN journal j ON j.id=jl.journal_id "
                        "WHERE jl.account_id=? AND j.vdate BETWEEN ? AND ? ORDER BY j.vdate, j.id", (r["account_id"], frm, to)).fetchall():
        bal += l["credit"] - l["debit"]
        rows.append({"date": l["vdate"], "vno": l["vno"], "text": l["memo"] or l["narration"], "salary": rs(l["credit"]), "paid": rs(l["debit"]), "balance": rs(bal)})
    return {"employee": _emp_out(db, r), "from": frm, "to": to, "opening": rs(ob), "rows": rows, "closing": rs(bal)}


# ---------------------------------------------------------------- daily wages
def wage_conf(db):
    return {"labourers": [{"id": r["id"], "name": r["name"], "phone": r["phone"] or "", "day_rate": rs(r["day_rate"]), "active": r["active"]}
                          for r in db.execute("SELECT * FROM labourer ORDER BY active DESC, name")],
            "work": [{"id": r["id"], "name": r["name"], "unit": r["unit"], "rate": rs(r["rate"]), "account": r["account_code"], "active": r["active"],
                      "account_name": (db.execute("SELECT name FROM account WHERE code=?", (r["account_code"],)).fetchone() or ["?"])[0]}
                     for r in db.execute("SELECT * FROM work_type ORDER BY active DESC, id")],
            "expense_accounts": [{"code": r["code"], "name": r["name"]} for r in
                                 db.execute("SELECT code, name FROM account WHERE type='expense' AND is_group=0 AND active=1 AND code NOT IN ('5100','5800','5905') ORDER BY code")],
            "cash_accounts": cash_accounts(db), "units": list(UNITS)}


def save_labourer(db, user, b):
    name = _clean(b.get("name"), 50).upper()
    if len(name) < 2:
        raise ErpError("Type the labourer's name")
    rate = _money(b.get("day_rate"), "Day wage")
    phone = _clean(b.get("phone"), 20)
    lid = b.get("id")
    if lid:
        r = db.execute("SELECT * FROM labourer WHERE id=?", (_id(lid, "labourer"),)).fetchone()
        if not r:
            raise ErpError("Labourer not found")
        if db.execute("SELECT 1 FROM labourer WHERE name=? AND id<>?", (name, r["id"])).fetchone():
            raise ErpError(f"{name} is already in the list")
        act = 1 if b.get("active", r["active"]) in (1, True, "1", "true") else 0
        db.execute("UPDATE labourer SET name=?, phone=?, day_rate=?, active=? WHERE id=?", (name, phone, rate, act, r["id"]))
        audit(db, user, "labourer.edit", name)
        db.commit()
        return {"id": r["id"], "name": name}
    if db.execute("SELECT 1 FROM labourer WHERE name=?", (name,)).fetchone():
        raise ErpError(f"{name} is already in the list")
    lid = db.execute("INSERT INTO labourer(name,phone,day_rate,created_by) VALUES(?,?,?,?)", (name, phone, rate, user)).lastrowid
    audit(db, user, "labourer.add", name)
    db.commit()
    return {"id": lid, "name": name}


def save_work(db, user, b):
    name = _clean(b.get("name"), 50)
    if len(name) < 2:
        raise ErpError("Type the name of the work")
    unit = b.get("unit") or "day"
    if unit not in UNITS:
        raise ErpError("Unit must be one of: " + ", ".join(UNITS))
    rate = _money(b.get("rate"), "Rate")
    code = str(b.get("account") or WAGE_ACC[0])
    a = db.execute("SELECT * FROM account WHERE code=? AND type='expense' AND is_group=0", (code,)).fetchone()
    if not a:
        raise ErpError("Choose the expense account of this work")
    wid = b.get("id")
    if wid:
        r = db.execute("SELECT * FROM work_type WHERE id=?", (_id(wid, "work"),)).fetchone()
        if not r:
            raise ErpError("Work not found")
        if db.execute("SELECT 1 FROM work_type WHERE name=? AND id<>?", (name, r["id"])).fetchone():
            raise ErpError(f"{name} is already in the list")
        act = 1 if b.get("active", r["active"]) in (1, True, "1", "true") else 0
        db.execute("UPDATE work_type SET name=?, unit=?, rate=?, account_code=?, active=? WHERE id=?", (name, unit, rate, code, act, r["id"]))
        audit(db, user, "work.edit", f"{name} {unit} {rs(rate):,.2f}")
        db.commit()
        return {"id": r["id"]}
    if db.execute("SELECT 1 FROM work_type WHERE name=?", (name,)).fetchone():
        raise ErpError(f"{name} is already in the list")
    wid = db.execute("INSERT INTO work_type(name,unit,rate,account_code) VALUES(?,?,?,?)", (name, unit, rate, code)).lastrowid
    audit(db, user, "work.add", f"{name} {unit} {rs(rate):,.2f}")
    db.commit()
    return {"id": wid}


def _labourer(db, user, x):
    if x.get("labourer_id"):
        r = db.execute("SELECT * FROM labourer WHERE id=?", (_id(x.get("labourer_id"), "labourer"),)).fetchone()
        if not r:
            raise ErpError("Labourer not found")
        return r
    name = _clean(x.get("labourer"), 50).upper()
    if len(name) < 2:
        raise ErpError("Type the labourer's name on every line")
    r = db.execute("SELECT * FROM labourer WHERE name=?", (name,)).fetchone()
    if r:
        return r
    lid = db.execute("INSERT INTO labourer(name,created_by) VALUES(?,?)", (name, user)).lastrowid
    return db.execute("SELECT * FROM labourer WHERE id=?", (lid,)).fetchone()


def save_wages(db, user, b):
    d = _date(b.get("date") or _today())
    cash = _cash(db, b.get("cash_account"))
    rows = b.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ErpError("Add the labourers and their work")
    if len(rows) > 300:
        raise ErpError("Too many lines in one entry")
    note = _clean(b.get("note"), 120)
    try:
        lines, by_acc, total = [], {}, 0
        for i, x in enumerate(rows, 1):
            if not isinstance(x, dict):
                raise ErpError("Wrong data")
            if not any(str(x.get(k) or "").strip() for k in ("labourer", "labourer_id", "qty", "rate")):
                continue
            lab = _labourer(db, user, x)
            if not lab["active"]:
                raise ErpError(f"{lab['name']} is marked as not working. Open Labourers and work rates to mark him again.")
            w = db.execute("SELECT * FROM work_type WHERE id=?", (_id(x.get("work_type_id"), "work"),)).fetchone()
            if not w:
                raise ErpError(f"Line {i}: choose the work")
            q = _qty(x.get("qty"), f"{lab['name']}: {w['unit']}s")
            rate = _money(x.get("rate"), f"{lab['name']}: rate", allow_zero=False)
            amt = (q * rate + 500) // 1000
            if amt <= 0:
                raise ErpError(f"{lab['name']}: the amount comes to zero")
            lines.append((lab["id"], w["id"], q, rate, amt, _clean(x.get("note"), 80)))
            by_acc[w["account_code"]] = by_acc.get(w["account_code"], 0) + amt
            total += amt
        if not lines:
            raise ErpError("Add the labourers and their work")
        number = seq_no(db, "wage_entry", "number", "WG", 6)
        names = sorted({db.execute("SELECT name FROM labourer WHERE id=?", (l[0],)).fetchone()[0] for l in lines})
        narr = f"Daily wages {number}: " + ", ".join(names[:6]) + (f" and {len(names) - 6} more" if len(names) > 6 else "") + (f" - {note}" if note else "")
        jl = [{"account": a, "debit": rs(v), "memo": "Daily wages"} for a, v in sorted(by_acc.items())] + [{"account": cash, "credit": rs(total)}]
        jid = acct.post(db, user, d, "EV", narr[:200], jl, ref_type="wages", commit=False)
        wid = db.execute("INSERT INTO wage_entry(number,wdate,cash_account,total,note,journal_id,created_by) VALUES(?,?,?,?,?,?,?)",
                         (number, d, cash, total, note, jid, user)).lastrowid
        db.execute("UPDATE journal SET ref_id=? WHERE id=?", (wid, jid))
        for l in lines:
            db.execute("INSERT INTO wage_line(entry_id,labourer_id,work_type_id,qty,rate,amount,note) VALUES(?,?,?,?,?,?,?)", (wid, *l))
        audit(db, user, "wages.add", f"{number} {d} Rs {rs(total):,.0f}")
        db.commit()
    except Exception:
        db.rollback(); raise
    vno = db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()[0]
    return {"ok": True, "id": wid, "number": number, "vno": vno, "total": rs(total), "labourers": len(names)}


def void_wages(db, user, wid):
    w = db.execute("SELECT * FROM wage_entry WHERE id=?", (wid,)).fetchone()
    if not w or w["status"] != "posted":
        raise ErpError("Wage entry not found")
    acct.void(db, user, w["journal_id"])
    db.execute("UPDATE wage_entry SET status='void' WHERE id=?", (wid,))
    audit(db, user, "wages.void", w["number"])
    db.commit()
    return {"ok": True}


def _wage_lines(db, wid):
    return [{"labourer": r["lname"], "work": r["wname"], "unit": r["unit"], "qty": r["qty"] / 1000, "rate": rs(r["rate"]), "amount": rs(r["amount"]), "note": r["note"] or ""}
            for r in db.execute("SELECT wl.*, l.name lname, w.name wname, w.unit FROM wage_line wl JOIN labourer l ON l.id=wl.labourer_id "
                                "JOIN work_type w ON w.id=wl.work_type_id WHERE wl.entry_id=? ORDER BY wl.id", (wid,))]


def wages(db, frm=None, to=None, voided=False):
    frm = _date(frm) if frm else _today()[:8] + "01"
    to = _date(to) if to else _today()
    out = []
    for w in db.execute("SELECT * FROM wage_entry WHERE wdate BETWEEN ? AND ?" + ("" if voided else " AND status='posted'") + " ORDER BY wdate DESC, id DESC", (frm, to)):
        cash = db.execute("SELECT name FROM account WHERE code=?", (w["cash_account"],)).fetchone()
        out.append({"id": w["id"], "number": w["number"], "date": w["wdate"], "total": rs(w["total"]), "note": w["note"] or "", "status": w["status"],
                    "paid_from": cash[0] if cash else w["cash_account"], "by": w["created_by"], "lines": _wage_lines(db, w["id"])})
    return {"from": frm, "to": to, "entries": out, "total": round(sum(x["total"] for x in out if x["status"] == "posted"), 2)}


def wage_report(db, frm=None, to=None):
    frm = _date(frm) if frm else _today()[:8] + "01"
    to = _date(to) if to else _today()
    base = ("FROM wage_line wl JOIN wage_entry we ON we.id=wl.entry_id JOIN labourer l ON l.id=wl.labourer_id JOIN work_type w ON w.id=wl.work_type_id "
            "WHERE we.status='posted' AND we.wdate BETWEEN ? AND ?")
    by_l = {}
    for r in db.execute("SELECT l.id, l.name, w.unit, SUM(wl.qty) q, SUM(wl.amount) a, COUNT(DISTINCT we.wdate) days " + base + " GROUP BY l.id, w.unit", (frm, to)):
        x = by_l.setdefault(r["id"], {"name": r["name"], "qty": {}, "amount": 0, "days_worked": 0})
        x["qty"][r["unit"]] = round(r["q"] / 1000, 3)
        x["amount"] += r["a"]
    for r in db.execute("SELECT l.id, COUNT(DISTINCT we.wdate) d " + base + " GROUP BY l.id", (frm, to)):
        by_l[r["id"]]["days_worked"] = r["d"]
    labourers = sorted(({**v, "amount": rs(v["amount"])} for v in by_l.values()), key=lambda v: -v["amount"])
    work = [{"name": r["name"], "unit": r["unit"], "qty": round(r["q"] / 1000, 3), "amount": rs(r["a"])}
            for r in db.execute("SELECT w.name, w.unit, SUM(wl.qty) q, SUM(wl.amount) a " + base + " GROUP BY w.id ORDER BY a DESC", (frm, to))]
    days = [{"date": r["wdate"], "amount": rs(r["a"]), "labourers": r["n"]}
            for r in db.execute("SELECT we.wdate, SUM(wl.amount) a, COUNT(DISTINCT wl.labourer_id) n " + base + " GROUP BY we.wdate ORDER BY we.wdate", (frm, to))]
    return {"from": frm, "to": to, "labourers": labourers, "work": work, "days": days, "total": round(sum(x["amount"] for x in work), 2)}


# ---------------------------------------------------------------- printing
CSS = ("body{font-family:'Segoe UI',Arial,sans-serif;color:#1b2430;margin:0;font-size:13px}.page{max-width:820px;margin:18px auto;padding:0 16px}"
       ".top{display:flex;justify-content:space-between;border-bottom:2px solid #1F3A5F;padding-bottom:8px;margin-bottom:10px}.co{font-size:20px;font-weight:700;color:#1F3A5F}"
       ".sub{color:#5b6877;font-size:12px}.doc{text-align:right}.doc b{font-size:18px;color:#1F3A5F;display:block}table{border-collapse:collapse;width:100%;margin:8px 0}"
       "th{background:#eef1f5;font-size:11px;padding:6px;border:1px solid #d8dee6;text-align:left}td{padding:6px;border:1px solid #d8dee6}.r{text-align:right}.c{text-align:center}"
       "tr.tot td{font-weight:700;background:#f6f8fa}.meta{display:grid;grid-template-columns:1fr 1fr;gap:4px 16px;margin:6px 0}.meta span{color:#5b6877}"
       ".box{border:1px solid #d8dee6;padding:8px;margin-top:8px}.sig{display:flex;justify-content:space-between;margin-top:56px}"
       ".sig div{border-top:1px solid #333;width:30%;text-align:center;padding-top:4px;font-size:12px}.slip{page-break-inside:avoid;border:1px dashed #9aa5b1;padding:12px;margin-bottom:18px}"
       ".big td{font-size:15px}@media print{.noprint{display:none}.page{margin:0 auto}}")


def _f(p):
    return f"{rs(p):,.2f}"


def _page(db, title, body, auto=False):
    co = e(setting(db, "company", "My Company")); ad = e(setting(db, "address", "Karachi")); ph = e(setting(db, "phone", ""))
    head = f"<div class='top'><div><div class='co'>{co}</div><div class='sub'>{ad}{' &middot; ' + ph if ph else ''}</div></div><div class='doc'><b>{e(title)}</b></div></div>"
    sc = "<script>window.onload=function(){setTimeout(function(){window.print()},300)}</script>" if auto else ""
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{e(title)}</title><style>{CSS}</style></head><body><div class='page'>"
            f"<p class='noprint'><button onclick='window.print()'>Print / Save as PDF</button></p>{head}{body}</div>{sc}</body></html>").encode()


def print_slips(db, rid, eid=None, auto=False):
    run = db.execute("SELECT * FROM pay_run WHERE id=?", (rid,)).fetchone()
    if not run:
        raise ErpError("Salary sheet not found")
    s = sheet(db, run["month"]) if run["status"] == "posted" else None
    if not s:
        raise ErpError("This salary sheet was undone")
    rows = [r for r in s["rows"] if not eid or r["employee_id"] == eid]
    if not rows:
        raise ErpError("Employee not found on this sheet")
    out = []
    for r in rows:
        pays = db.execute("SELECT j.vdate, j.vno, SUM(jl.debit) a FROM journal j JOIN journal_line jl ON jl.journal_id=j.id JOIN employee em ON em.account_id=jl.account_id "
                          "WHERE j.ref_type='salary_pay' AND j.ref_id=? AND j.voided=0 AND em.id=? GROUP BY j.id ORDER BY j.vdate", (rid, r["employee_id"])).fetchall()
        pl = "".join(f"<tr><td>{e(p['vdate'])}</td><td>{e(p['vno'])}</td><td class='r'>{_f(p['a'])}</td></tr>" for p in pays) or "<tr><td colspan='3' class='sub'>Not paid yet</td></tr>"
        out.append(f"<div class='slip'><div class='meta'><div><span>Name:</span> <b>{e(r['name'])}</b> ({e(r['code'])})</div><div><span>Month:</span> <b>{e(s['name'])}</b></div>"
                   f"<div><span>Post:</span> {e(r['post'])}</div><div><span>Salary entry:</span> {e(s.get('vno', ''))} on {e(s.get('date', ''))}</div></div>"
                   f"<table class='big'><tr><td>Monthly salary</td><td class='r'>{r['salary']:,.2f}</td></tr>"
                   + (f"<tr><td>Bonus / overtime (+)</td><td class='r'>{r['bonus']:,.2f}</td></tr>" if r["bonus"] else "")
                   + (f"<tr><td>Deduction (-)</td><td class='r'>{r['deduction']:,.2f}</td></tr>" if r["deduction"] else "")
                   + f"<tr class='tot'><td>Salary for {e(s['name'])}</td><td class='r'>{r['amount']:,.2f}</td></tr>"
                   + (f"<tr><td>Advance taken, cut now (-)</td><td class='r'>{r['advance']:,.2f}</td></tr>" if r["advance"] else "")
                   + (f"<tr><td>Salary still due from before (+)</td><td class='r'>{r['old_owed']:,.2f}</td></tr>" if r["old_owed"] else "")
                   + f"<tr class='tot'><td>Net to pay</td><td class='r'>{max(r['net'], 0):,.2f}</td></tr>"
                   + (f"<tr><td>Advance still left (to cut next month)</td><td class='r'>{-r['net']:,.2f}</td></tr>" if r["net"] < 0 else "")
                   + f"</table>" + (f"<div class='sub'>Note: {e(r['note'])}</div>" if r["note"] else "")
                   + f"<table><tr><th>Paid on</th><th>Voucher</th><th class='r'>Amount</th></tr>{pl}</table>"
                   f"<div class='sig' style='margin-top:40px'><div>Paid by</div><div>Checked by</div><div>Received by {e(r['name'])}</div></div></div>")
    return _page(db, f"SALARY SLIP - {s['name'].upper()}", "".join(out), auto)


def print_sheet(db, month, auto=False):
    s = sheet(db, month)
    rows = "".join(f"<tr><td>{e(r['code'])}</td><td>{e(r['name'])}</td><td>{e(r['post'])}</td><td class='r'>{r['salary']:,.0f}</td><td class='r'>{r['bonus']:,.0f}</td>"
                   f"<td class='r'>{r['deduction']:,.0f}</td><td class='r'>{r['amount']:,.0f}</td><td class='r'>{r['advance']:,.0f}</td><td class='r'>{max(r['net'], 0):,.0f}</td>"
                   f"<td class='r'>{r.get('paid', 0):,.0f}</td><td></td></tr>" for r in s["rows"])
    body = (f"<div class='meta'><div><span>Month:</span> <b>{e(s['name'])}</b></div><div><span>Status:</span> "
            f"{'Posted ' + e(s.get('vno', '')) + ' on ' + e(s.get('date', '')) if s['posted'] else 'NOT POSTED YET (draft)'}</div></div>"
            f"<table><tr><th>Code</th><th>Name</th><th>Post</th><th class='r'>Salary</th><th class='r'>Bonus</th><th class='r'>Deduction</th><th class='r'>This month</th>"
            f"<th class='r'>Advance cut</th><th class='r'>Net to pay</th><th class='r'>Paid</th><th>Signature</th></tr>{rows}"
            f"<tr class='tot'><td></td><td>Total</td><td></td><td class='r'>{s['total_salary']:,.0f}</td><td class='r'>{s['total_bonus']:,.0f}</td><td class='r'>{s['total_deduction']:,.0f}</td>"
            f"<td class='r'>{s['total_amount']:,.0f}</td><td class='r'>{s['total_advance']:,.0f}</td><td class='r'>{sum(max(r['net'], 0) for r in s['rows']):,.0f}</td>"
            f"<td class='r'>{s.get('total_paid', 0):,.0f}</td><td></td></tr></table><div class='sig'><div>Prepared by</div><div>Checked by</div><div>Approved by</div></div>")
    return _page(db, f"SALARY SHEET - {s['name'].upper()}", body, auto)


def print_wages(db, wid, auto=False):
    w = db.execute("SELECT * FROM wage_entry WHERE id=?", (wid,)).fetchone()
    if not w:
        raise ErpError("Wage entry not found")
    ls = _wage_lines(db, wid)
    rows = "".join(f"<tr><td class='c'>{i}</td><td>{e(l['labourer'])}</td><td>{e(l['work'])}</td><td class='r'>{l['qty']:g} {e(l['unit'])}</td>"
                   f"<td class='r'>{l['rate']:,.2f}</td><td class='r'>{l['amount']:,.2f}</td><td>{e(l['note'])}</td><td style='width:110px'></td></tr>" for i, l in enumerate(ls, 1))
    cash = db.execute("SELECT name FROM account WHERE code=?", (w["cash_account"],)).fetchone()
    body = (f"<div class='meta'><div><span>Number:</span> <b>{e(w['number'])}</b>{' (DELETED)' if w['status'] != 'posted' else ''}</div><div><span>Date:</span> {e(w['wdate'])}</div>"
            f"<div><span>Paid from:</span> {e(cash[0] if cash else w['cash_account'])}</div><div><span>By:</span> {e(w['created_by'] or '')}</div></div>"
            + (f"<div class='box'><span class='sub'>Note:</span> {e(w['note'])}</div>" if w["note"] else "") +
            f"<table><tr><th>#</th><th>Labourer</th><th>Work</th><th class='r'>Qty</th><th class='r'>Rate</th><th class='r'>Amount</th><th>Note</th><th>Signature / thumb</th></tr>{rows}"
            f"<tr class='tot'><td></td><td>Total</td><td></td><td></td><td></td><td class='r'>{rs(w['total']):,.2f}</td><td></td><td></td></tr></table>"
            f"<div class='sig'><div>Paid by</div><div>Checked by</div><div>Approved by</div></div>")
    return _page(db, "DAILY WAGES (MAZDOORI)", body, auto)


# ---------------------------------------------------------------- server glue
def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def _user(ctx):
    return (ctx.get("user") or {}).get("username", "")


def _body(ctx):
    b = ctx.get("body")
    if not isinstance(b, dict):
        raise ErpError("Wrong data")
    return b


def api_staff(ctx):
    return staff(_db(), _q(ctx, "all") == "1")


def api_staff_save(ctx):
    return save_employee(_db(), _user(ctx), _body(ctx))


def api_sheet(ctx):
    return sheet(_db(), _q(ctx, "month") or _today()[:7])


def api_sheet_post(ctx):
    return post_sheet(_db(), _user(ctx), _body(ctx))


def api_sheet_void(ctx):
    return void_sheet(_db(), _user(ctx), int(ctx["m"].group(1)))


def api_advance(ctx):
    return advance(_db(), _user(ctx), _body(ctx))


def api_pay(ctx):
    return pay(_db(), _user(ctx), _body(ctx))


def api_statement(ctx):
    return statement(_db(), _q(ctx, "employee_id"), _q(ctx, "from"), _q(ctx, "to"))


def api_wage_conf(ctx):
    return wage_conf(_db())


def api_labourer(ctx):
    return save_labourer(_db(), _user(ctx), _body(ctx))


def api_work(ctx):
    return save_work(_db(), _user(ctx), _body(ctx))


def api_wages(ctx):
    return wages(_db(), _q(ctx, "from"), _q(ctx, "to"), _q(ctx, "voided") == "1")


def api_wages_save(ctx):
    return save_wages(_db(), _user(ctx), _body(ctx))


def api_wages_void(ctx):
    return void_wages(_db(), _user(ctx), int(ctx["m"].group(1)))


def api_wage_report(ctx):
    return wage_report(_db(), _q(ctx, "from"), _q(ctx, "to"))


def _html(ctx):
    ctx["ctype"] = "text/html; charset=utf-8"


def print_slip_route(ctx):
    _html(ctx)
    eid = int(ctx["m"].group(2)) if ctx["m"].group(2) else None
    return print_slips(_db(), int(ctx["m"].group(1)), eid, _q(ctx, "print") == "1")


def print_sheet_route(ctx):
    _html(ctx)
    return print_sheet(_db(), _month(ctx["m"].group(1)), _q(ctx, "print") == "1")


def print_wages_route(ctx):
    _html(ctx)
    return print_wages(_db(), int(ctx["m"].group(1)), _q(ctx, "print") == "1")


def install(g):
    if g.get("_v12o_installed"):
        return
    global _G
    _G = g
    ensure(g["DB"])
    from . import ext11 as X11                  # the purchaser ID cannot make these (not in its list); the accounts department may (they wait for approval)
    route, gd = g["route"], X11._guarded
    from .counters import ui_file
    route("GET", "/ui/(payroll\\.js)")(ui_file)
    route("GET", "/api/payroll/staff", "reports")(api_staff)
    route("POST", "/api/payroll/staff", "users")(gd(api_staff_save))
    route("GET", "/api/payroll/sheet", "reports")(api_sheet)
    route("POST", "/api/payroll/sheet", "users")(gd(api_sheet_post))
    route("POST", "/api/payroll/sheet/(\\d+)/void", "users")(gd(api_sheet_void))
    route("POST", "/api/payroll/advance", "post", approve=True, label=lambda c: f"Advance to staff Rs {(c.get('body') or {}).get('amount', '')}")(gd(api_advance))
    route("POST", "/api/payroll/pay", "post", approve=True, label="Salary payment")(gd(api_pay))
    route("GET", "/api/payroll/statement", "reports")(api_statement)
    route("GET", "/api/payroll/wage-conf", "view")(api_wage_conf)
    route("POST", "/api/payroll/labourer", "master")(gd(api_labourer))
    route("POST", "/api/payroll/work", "master")(gd(api_work))
    route("GET", "/api/payroll/wages", "view")(api_wages)
    route("POST", "/api/payroll/wages", "post", approve=True, label="Daily wages (mazdoori)")(gd(api_wages_save))
    route("POST", "/api/payroll/wages/(\\d+)/void", "void", approve=True, label="Delete daily wages entry")(gd(api_wages_void))
    route("GET", "/api/payroll/wage-report", "reports")(api_wage_report)
    route("GET", "/print/salary-slip/(\\d+)(?:/(\\d+))?", "reports")(print_slip_route)
    route("GET", "/print/salary-sheet/(\\d{4}-\\d{2})", "reports")(print_sheet_route)
    route("GET", "/print/wages/(\\d+)", "view")(print_wages_route)
    g["_v12o_installed"] = True
