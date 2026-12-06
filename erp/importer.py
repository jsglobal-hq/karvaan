"""Import parties and opening balances from CSV or Excel (.xlsx). All-or-nothing: any error and nothing is imported."""
import csv, io
from .db import ErpError, to_paisa
from . import acct

KINDS = {"customer": "customer", "debtor": "customer", "buyer": "customer", "party": "customer",
         "supplier": "supplier", "creditor": "supplier", "vendor": "supplier", "mill": "supplier",
         "transporter": "transporter", "vehicle": "transporter", "transport": "transporter"}

def read_table(filename, data):
    """Returns list of dicts with normalised lower_case headers."""
    if filename.lower().endswith((".xlsx", ".xlsm")):
        try: import openpyxl
        except ImportError: raise ErpError("Excel files need: pip install openpyxl. Or save the sheet as CSV and import that.")
        ws = openpyxl.load_workbook(io.BytesIO(data), data_only=True).active
        rows = [[("" if c is None else str(c)) for c in r] for r in ws.iter_rows(values_only=True)]
    else:
        try: text = data.decode("utf-8-sig")
        except UnicodeDecodeError: text = data.decode("latin-1")
        rows = list(csv.reader(io.StringIO(text)))
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if not rows: raise ErpError("The file is empty")
    head = [h.strip().lower().replace(" ", "_") for h in rows[0]]
    return [dict(zip(head, [str(c).strip() for c in r])) for r in rows[1:]]

def _num(s, row, errs, col):
    s = (s or "").replace(",", "").strip()
    if not s: return 0.0
    try: return float(s)
    except ValueError: errs.append(f"Row {row}: {col} '{s}' is not a number"); return 0.0

def import_parties(db, user, filename, data, opening_date, dry_run=False):
    """Columns: name, kind (customer/supplier/transporter), phone, city, credit_days, credit_limit, opening_balance, side (Dr/Cr)."""
    rows, errs, plan, seen = read_table(filename, data), [], [], set()
    for i, r in enumerate(rows, start=2):
        name = r.get("name", "").strip()
        if not name: errs.append(f"Row {i}: name is empty"); continue
        if name.lower() in seen: errs.append(f"Row {i}: '{name}' appears twice in the file"); continue
        seen.add(name.lower())
        if db.execute("SELECT 1 FROM party WHERE lower(name)=lower(?)", (name,)).fetchone(): errs.append(f"Row {i}: '{name}' already exists"); continue
        kind = KINDS.get(r.get("kind", "customer").lower() or "customer")
        if not kind: errs.append(f"Row {i}: kind '{r.get('kind')}' is not customer, supplier or transporter"); continue
        bal = _num(r.get("opening_balance"), i, errs, "opening_balance")
        side = (r.get("side") or "").strip().capitalize()
        if bal and side not in ("Dr", "Cr"):
            side = "Dr" if kind == "customer" else "Cr"          # sensible default: customers owe us, suppliers are owed
        plan.append((name, kind, r.get("phone", ""), r.get("city", ""), int(_num(r.get("credit_days"), i, errs, "credit_days")),
                     _num(r.get("credit_limit"), i, errs, "credit_limit"), bal, side))
    if errs: return {"ok": False, "errors": errs[:50], "count": 0}
    if dry_run: return {"ok": True, "errors": [], "count": len(plan), "dry_run": True}
    try:
        for name, kind, phone, city, cd, cl, bal, side in plan:
            pid = acct.create_party(db, user, name, kind, phone, city, cd, cl)
            if bal: acct.opening_balance(db, user, opening_date, {"party_id": pid}, bal, side, "Opening balance " + name, commit=False)
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"ok": True, "errors": [], "count": len(plan)}

def import_opening(db, user, filename, data, opening_date, dry_run=False):
    """Columns: account_code, balance, side (Dr/Cr). For cash, bank, stock, loans and so on."""
    rows, errs, plan = read_table(filename, data), [], []
    for i, r in enumerate(rows, start=2):
        code = r.get("account_code", "").strip()
        a = db.execute("SELECT * FROM account WHERE code=?", (code,)).fetchone()
        if not a: errs.append(f"Row {i}: account code '{code}' not found"); continue
        if a["is_group"]: errs.append(f"Row {i}: {code} is a group account"); continue
        bal = _num(r.get("balance"), i, errs, "balance"); side = (r.get("side") or "").strip().capitalize()
        if side not in ("Dr", "Cr"): errs.append(f"Row {i}: side must be Dr or Cr"); continue
        plan.append((code, bal, side))
    if errs: return {"ok": False, "errors": errs[:50], "count": 0}
    if dry_run: return {"ok": True, "errors": [], "count": len(plan), "dry_run": True}
    try:
        for code, bal, side in plan: acct.opening_balance(db, user, opening_date, code, bal, side, "Opening balance", commit=False)
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"ok": True, "errors": [], "count": len(plan)}
