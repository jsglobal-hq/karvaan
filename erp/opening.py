"""v14c: opening figures for items and parties that are already in the list.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

Opening stock: the godown count sheet (Excel or CSV). Each item is found by its ERP item ID, else its barcode, else its exact
name. The counted quantity goes into the chosen godown at the rate written (value = qty x rate), and the total value is
one entry: Godown Stock (1410) Dr, Opening Balance Equity (3300) Cr.

Opening balances: the opening balances workbook. Parties sheet: each party found by its ERP ID, else its exact name;
Lena = the party owes us (Dr), Dena = we owe the party (Cr). The oldest unpaid bill date + the party's credit days
becomes the due date, so the aging shows how late the money is. Cash & Bank sheet: account code and balance.
v14m: bill-wise - a party may have several rows, one per unpaid bill (Bill no, Bill date, Amount, Credit days or Due date): each
becomes its own open bill with its own due date, so the aging is exact and a payment settles the oldest bill first.
Every line goes against Opening Balance Equity (3300).

All or nothing: when any row has a mistake nothing is saved and every bad row is listed. "Check only" runs the whole
entry and then undoes it. An item, party or account that already has an opening figure is never given a second one."""
import csv
import datetime as dt
import io
import re
from decimal import Decimal

from .db import ErpError, audit, to_paisa, to_milli, rs, qn
from . import acct

_G = {}
STOCK_CODES = ("1410", "1420", "1430", "2250")
MAX_ERR = 80


# ---------------------------------------------------------------- reading the sheet
def _cell(v):
    if v is None:
        return ""
    if isinstance(v, (dt.datetime, dt.date)):
        return (v.date() if isinstance(v, dt.datetime) else v).isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def sheets(filename, data):
    """[(sheet name, [[cell text, ...], ...])] - every sheet of an Excel file, or the one table of a CSV file."""
    if (filename or "").lower().endswith((".xlsx", ".xlsm")):
        try:
            import openpyxl
        except ImportError:
            raise ErpError("Excel files need openpyxl on the server. Save the sheet as CSV and import that.")
        try:
            wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
        except Exception:
            raise ErpError("This file could not be opened as an Excel file")
        return [(ws.title, [[_cell(c) for c in r] for r in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return [("csv", [[c.strip() for c in r] for r in csv.reader(io.StringIO(text))])]


def _key(h):
    return re.sub(r"[^a-z0-9]+", " ", str(h or "").lower()).strip()


# column name in the sheet -> field; first matching rule wins (exact name, or "starts with" when it ends in *)
STOCK_COLS = [("erp id", "item_id"), ("item id", "item_id"), ("erp item id", "item_id"), ("id", "item_id"),
              ("barcode", "barcode"), ("bar code", "barcode"),
              ("item name", "name"), ("item", "name"), ("name", "name"), ("detail packing", "detail"), ("detail", "detail"),
              ("full packs*", "packs"), ("packs", "packs"), ("pieces in*", "per_pack"), ("pcs in*", "per_pack"), ("loose*", "loose"),
              ("total qty", "qty"), ("qty", "qty"), ("quantity", "qty"), ("opening qty", "qty"), ("counted qty", "qty"),
              ("rate*", "rate"), ("opening cost", "rate"), ("unit cost", "rate"), ("cost*", "rate"), ("value*", "value"),
              ("godown", "godown"), ("remarks", "remarks")]
PARTY_COLS = [("erp id", "party_id"), ("party id", "party_id"), ("id", "party_id"),
              ("party name", "name"), ("party", "name"), ("name", "name"), ("type", "kind"), ("kind", "kind"),
              ("balance*", "balance"), ("opening balance*", "balance"), ("amount*", "balance"),
              ("lena dena", "side"), ("side", "side"), ("dr cr", "side"),
              ("oldest bill date", "bill_date"), ("bill date", "bill_date"), ("invoice date", "bill_date"), ("credit days", "credit_days"),
              ("bill no", "bill_no"), ("bill number", "bill_no"), ("invoice no", "bill_no"), ("ref no", "bill_no"), ("due date", "due_date"),
              ("phone", "phone"), ("city", "city"), ("note", "note")]
CASH_COLS = [("account code", "code"), ("code", "code"), ("account", "account"), ("balance*", "balance"), ("side", "side"),
             ("dr cr", "side"), ("remarks", "remarks")]


def _map(row, cols):
    out = {}
    for j, h in enumerate(row):
        k = _key(h)
        if not k:
            continue
        for pat, f in cols:
            if (k.startswith(pat[:-1]) if pat.endswith("*") else k == pat) and f not in out:
                out[f] = j
                break
    return out


def _table(shs, cols, need_any, need_all, prefer=()):
    """Finds the sheet and the heading row. Returns (sheet name, heading row number, column map, rows below it)."""
    order = sorted(shs, key=lambda s: 0 if s[0].strip().lower() in prefer else 1)
    for name, rows in order:
        for i, r in enumerate(rows[:25]):
            m = _map(r, cols)
            if any(f in m for f in need_any) and all(f in m for f in need_all):
                return name, i + 1, m, rows[i + 1:]
    return None


def _num(s):
    s = str(s or "").replace(",", "").replace("Rs", "").replace("rs", "").strip()
    if not s:
        return None
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        return float(s)
    except ValueError:
        raise ValueError(s)


def _date(s):
    s = str(s or "").strip()
    if not s:
        return None
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return dt.date.fromisoformat(s[:10])
    if re.match(r"^\d{5}(\.0+)?$", s):                          # an Excel day number
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(float(s)))
    m = re.match(r"^(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{2,4})$", s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        return dt.date(y, mo, d)
    raise ValueError(s)


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def _dmy(d):
    return d.strftime("%d-%m-%Y") if d else ""


def _opening_date(s):
    try:
        d = _date(s) if s else dt.date.today()
    except ValueError:
        raise ErpError("Opening date is not a date")
    if d > dt.date.today():
        raise ErpError("Opening date cannot be after today")
    return d


class _NoCommit:
    """Hands the database to a helper that saves on its own: its save waits for the end of the whole entry."""
    def __init__(self, db):
        self._db = db

    def commit(self):
        pass

    def __getattr__(self, k):
        return getattr(self._db, k)


def _run(db, dry, work):
    """Runs the whole entry; on 'check only' (or any error) everything is undone."""
    try:
        out = work()
        if dry:
            db.rollback()
        else:
            db.commit()
        return out
    except Exception:
        db.rollback()
        raise


# ---------------------------------------------------------------- opening stock
def _label(it):
    t = (it["name"] + " " + (it["brand"] or "")).strip()
    return t + (" %s kg" % it["weight_kg"] if it["weight_kg"] else "")


def _item_index(db):
    by_id, by_bc, by_name = {}, {}, {}
    for it in db.execute("SELECT id, name, brand, unit, weight_kg, barcode, active FROM item").fetchall():
        it = dict(it)
        by_id[it["id"]] = it
        if (it["barcode"] or "").strip():
            by_bc.setdefault(it["barcode"].strip(), it["id"])
        for k in {_norm(it["name"]), _norm(_label(it)), _norm(it["name"] + " " + (it["brand"] or ""))}:
            by_name.setdefault(k, set()).add(it["id"])
    try:
        for r in db.execute("SELECT barcode, item_id FROM item_barcode"):
            by_bc.setdefault(str(r[0]).strip(), r[1])
    except Exception:
        pass
    return by_id, by_bc, by_name


def stock(db, user, filename, data, opening_date=None, godown_id=None, dry=True, new_items=False):
    od = _opening_date(opening_date)
    if not godown_id:
        raise ErpError("Choose the godown this stock is in")
    g = db.execute("SELECT id, name, active FROM godown WHERE id=?", (int(godown_id),)).fetchone()
    if not g:
        raise ErpError("Godown not found")
    t = _table(sheets(filename, data), STOCK_COLS, ("item_id", "barcode", "name"), (), prefer=("stock count",))
    if not t or not any(f in t[2] for f in ("qty", "packs", "loose")):
        raise ErpError("No heading row found. The sheet needs columns like: Barcode, Item name, Total qty, Rate.")
    sheet, head, cm, rows = t
    if "rate" not in cm and "value" not in cm:
        raise ErpError("The sheet needs a Rate (cost of 1 piece / bag) or a Value column")
    by_id, by_bc, by_name = _item_index(db)
    errs, lines, merged, missing, blank = [], {}, [], [], 0
    new_rows = []

    def col(r, f):
        j = cm.get(f)
        return r[j] if j is not None and j < len(r) else ""

    for n, r in enumerate(rows, start=head + 1):
        iid, bc, name, det = col(r, "item_id"), col(r, "barcode"), col(r, "name"), col(r, "detail")
        if not (iid or bc or name):
            continue
        try:
            qty = _num(col(r, "qty"))
            if qty is None and (col(r, "packs") or col(r, "loose")):
                qty = (_num(col(r, "packs")) or 0) * (_num(col(r, "per_pack")) or 1) + (_num(col(r, "loose")) or 0)
            rate, value = _num(col(r, "rate")), _num(col(r, "value"))
        except ValueError as e:
            errs.append("Row %d: '%s' is not a number" % (n, e))
            continue
        if not qty:
            blank += 1                                            # not counted or zero: nothing to put in
            continue
        if qty < 0:
            errs.append("Row %d: quantity cannot be minus (%s)" % (n, name or bc))
            continue
        if rate is None and value:
            rate = value / qty
        if rate is None or rate <= 0:
            errs.append("Row %d: %s - rate is missing" % (n, name or bc))
            continue
        q, v = to_milli(qty), int(Decimal(to_paisa(rate)) * to_milli(qty) / 1000)
        if q <= 0 or v <= 0:
            errs.append("Row %d: %s - quantity or rate too small" % (n, name or bc))
            continue
        it, why = None, ""
        if iid:
            try:
                it = by_id.get(int(float(iid)))
            except ValueError:
                pass
            if not it:
                errs.append("Row %d: ERP item ID %s not found" % (n, iid))
                continue
        if not it and bc and bc in by_bc:
            it = by_id.get(by_bc[bc])
        if not it and name:
            for k in ([_norm(name + " " + det)] if det else []) + [_norm(name)]:
                ids = by_name.get(k) or set()
                if len(ids) == 1:
                    it = by_id[next(iter(ids))]
                    break
                if len(ids) > 1:
                    act = [i for i in ids if by_id[i]["active"]]
                    if len(act) == 1:
                        it = by_id[act[0]]
                        break
                    why = "matches %d items in the list - write its ERP item ID" % len(ids)
                    break
        if not it:
            if why:
                errs.append("Row %d: %s %s" % (n, name or bc, why))
            elif new_items and name:
                same = [x for x in new_rows if _norm(x[1] + " " + x[2]) == _norm(name + " " + det)]
                if same:
                    x = same[0]
                    new_rows[new_rows.index(x)] = (x[0], x[1], x[2], x[3] or bc, x[4] + q, x[5] + v)
                    merged.append("Row %d is the same new item as row %d: %s (added together)" % (n, x[0], name))
                else:
                    new_rows.append((n, name, det, bc, q, v))
            else:
                missing.append({"row": n, "name": name, "detail": det, "barcode": bc, "qty": qn(q), "rate": rs(v * 1000 // q)})
            continue
        if it["id"] in lines:
            L = lines[it["id"]]
            L["q"] += q
            L["v"] += v
            L["rows"].append(n)
            merged.append("Rows %s are the same item: %s (added together)" % (", ".join(map(str, L["rows"])), _label(it)))
        else:
            lines[it["id"]] = {"item": it, "q": q, "v": v, "rows": [n]}
    if missing and not new_items:
        errs += ["Row %d: '%s' not found in the item list%s" % (m["row"], (m["name"] + " " + m["detail"]).strip() or m["barcode"],
                                                                  " (barcode %s)" % m["barcode"] if m["barcode"] else "") for m in missing]
    if lines:
        ph = ",".join("?" * len(lines))
        for r in db.execute("SELECT DISTINCT item_id FROM stock_move WHERE doc_type='OPEN' AND godown_id=? AND item_id IN (%s)" % ph,
                            [g["id"]] + list(lines)):
            errs.append("%s already has opening stock in %s - not put in twice" % (_label(lines[r[0]]["item"]), g["name"]))
    res = {"ok": not errs, "dry_run": dry, "sheet": sheet, "godown": g["name"], "date": od.isoformat(),
           "items": len(lines) + len(new_rows), "new_items": len(new_rows), "not_counted": blank,
           "qty": qn(sum(L["q"] for L in lines.values()) + sum(x[4] for x in new_rows)),
           "value": rs(sum(L["v"] for L in lines.values()) + sum(x[5] for x in new_rows)),
           "merged": sorted(set(merged))[:40], "missing": missing[:300], "errors": errs[:MAX_ERR], "more_errors": max(0, len(errs) - MAX_ERR)}
    if errs:
        res["count"] = 0
        return res

    def work():
        for n, name, det, bc, q, v in new_rows:
            nm = (name + " " + det).strip() if det and _norm(det) not in _norm(name) else name
            use_bc = bc if bc and bc not in by_bc else ""
            from . import inventory as I
            iid = I.create_item(_NoCommit(db), user, nm, "", "piece", 0, 0, 0, use_bc, commit=False)
            if use_bc:
                by_bc[use_bc] = iid
            lines[iid] = {"item": {"id": iid, "name": nm, "brand": "", "weight_kg": 0}, "q": q, "v": v, "rows": [n]}
        total = sum(L["v"] for L in lines.values())
        jid = acct.post(db, user, od.isoformat(), "OB", "Opening stock %s: %d items (stock count)" % (g["name"], len(lines)),
                        [{"account": "1410", "debit": rs(total), "memo": "Opening stock " + g["name"]},
                         {"account": "3300", "credit": rs(total), "memo": "Opening stock " + g["name"]}], commit=False)
        for iid, L in lines.items():
            db.execute("INSERT INTO stock_move(item_id,godown_id,qty,value,mdate,doc_type,doc_id,note) VALUES(?,?,?,?,?,?,?,?)",
                       (iid, g["id"], L["q"], L["v"], od.isoformat(), "OPEN", jid, "Opening stock"))
        audit(db, user, "opening.stock", "%s %s: %d items, Rs %s" % (g["name"], od.isoformat(), len(lines), format(rs(total), ",.2f")))
        v = db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()
        return v[0] if v else ""

    res["vno"] = _run(db, dry, work)
    res["count"] = len(lines)
    if dry:
        res.pop("vno", None)
    return res


# ---------------------------------------------------------------- opening balances (parties, cash and bank)
KINDS = {"customer": "customer", "customers": "customer", "buyer": "customer", "debtor": "customer",
         "supplier": "supplier", "suppliers": "supplier", "vendor": "supplier", "mill": "supplier", "creditor": "supplier",
         "vehicle": "transporter", "vehicles": "transporter", "transporter": "transporter", "transport": "transporter"}
LENA = {"lena", "dr", "debit", "receivable", "le", "lainay", "lene"}
DENA = {"dena", "cr", "credit", "payable", "de", "dainay", "dene"}


def _side(s, kind, amount):
    k = _norm(s).replace(".", "")
    side = "Dr" if k in LENA else "Cr" if k in DENA else ("Dr" if kind == "customer" else "Cr") if not k else None
    if side and amount < 0:
        side = "Cr" if side == "Dr" else "Dr"
    return side


def _has_opening(db, account_id):
    return db.execute("SELECT 1 FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND j.vtype='OB' "
                      "AND j.voided=0 AND j.reversal_of IS NULL AND l.account_id<>(SELECT id FROM account WHERE code='3300') LIMIT 1",
                      (account_id,)).fetchone() is not None


def balances(db, user, filename, data, opening_date=None, dry=True, new_parties=False):
    od = _opening_date(opening_date)
    shs = sheets(filename, data)
    pt = _table(shs, PARTY_COLS, ("party_id", "name"), ("balance",), prefer=("parties",))
    ct = _table([s for s in shs if not pt or s[0] != pt[0]], CASH_COLS, ("code",), ("balance",), prefer=("cash & bank", "cash and bank"))
    if not pt and not ct:
        raise ErpError("No heading row found. Parties sheet needs: ERP ID or Party name, Balance, Lena / Dena. "
                       "Cash & Bank sheet needs: Account code, Balance.")
    errs, plan, cash, seen, newp, dups = [], [], [], set(), [], set()
    parties = {r["id"]: dict(r) for r in db.execute("SELECT id, name, kind, credit_days, account_id, active FROM party")}
    by_name = {}
    for p in parties.values():
        by_name.setdefault(_norm(p["name"]), []).append(p["id"])
    if pt:
        sheet, head, cm, rows = pt

        def col(r, f):
            j = cm.get(f)
            return r[j] if j is not None and j < len(r) else ""

        for n, r in enumerate(rows, start=head + 1):
            pid, name = col(r, "party_id"), col(r, "name")
            try:
                bal = _num(col(r, "balance"))
            except ValueError as e:
                errs.append("Row %d (%s): balance '%s' is not a number" % (n, name or pid, e))
                continue
            if not bal:
                continue
            if not (pid or name):
                errs.append("Row %d: balance %s has no party name" % (n, col(r, "balance")))
                continue
            p = None
            if pid:
                try:
                    p = parties.get(int(float(pid)))
                except ValueError:
                    pass
                if not p:
                    errs.append("Row %d: ERP ID %s not found" % (n, pid))
                    continue
                if name and _norm(name) != _norm(p["name"]):
                    errs.append("Row %d: ERP ID %s is '%s', not '%s'" % (n, pid, p["name"], name))
                    continue
            else:
                ids = by_name.get(_norm(name)) or []
                if len(ids) == 1:
                    p = parties[ids[0]]
            kind = p["kind"] if p else KINDS.get(_norm(col(r, "kind")))
            side = _side(col(r, "side"), kind, bal)
            if not side:
                errs.append("Row %d (%s): write Lena or Dena, not '%s'" % (n, name or pid, col(r, "side")))
                continue
            try:
                bd = _date(col(r, "bill_date"))
            except (ValueError, OverflowError):
                errs.append("Row %d (%s): bill date '%s' is not a date (write like 15-09-2026)" % (n, name or pid, col(r, "bill_date")))
                continue
            if bd and bd > od:
                errs.append("Row %d (%s): bill date %s is after the opening date" % (n, name or pid, _dmy(bd)))
                continue
            try:
                cdays = _num(col(r, "credit_days"))
            except ValueError:
                cdays = None
            try:
                ddue = _date(col(r, "due_date"))
            except (ValueError, OverflowError):
                errs.append("Row %d (%s): due date '%s' is not a date (write like 30-10-2026)" % (n, name or pid, col(r, "due_date")))
                continue
            bno = str(col(r, "bill_no") or "").strip()
            dkey = (_norm(name) if not p else p["id"], bno, bd, round(abs(bal), 2), side)
            if dkey in dups:
                errs.append("Row %d (%s): the same bill is twice in the sheet" % (n, name or p["name"]))
                continue
            dups.add(dkey)
            if not p:
                if not new_parties:
                    errs.append("Row %d: party '%s' not found in the list (or tick 'Add parties not in the list')" % (n, name))
                    continue
                if not kind:
                    errs.append("Row %d: new party '%s' needs Type: Customer, Supplier or Vehicle" % (n, name))
                    continue
                newp.append((n, name, kind, int(cdays or 0), abs(bal), side, bd, bno, ddue))
                continue
            if p["id"] not in seen and p["account_id"] and _has_opening(db, p["account_id"]):
                errs.append("Row %d: %s already has an opening balance - not put in twice" % (n, p["name"]))
                continue
            seen.add(p["id"])
            plan.append((n, p, abs(bal), side, bd, int(cdays) if cdays is not None else (p["credit_days"] or 0), bno, ddue))
    if ct:
        sheet, head, cm, rows = ct

        def col2(r, f):
            j = cm.get(f)
            return r[j] if j is not None and j < len(r) else ""

        for n, r in enumerate(rows, start=head + 1):
            code = col2(r, "code")
            try:
                bal = _num(col2(r, "balance"))
            except ValueError as e:
                errs.append("Cash & Bank row %d: balance '%s' is not a number" % (n, e))
                continue
            if not bal:
                continue
            if not code:
                errs.append("Cash & Bank row %d (%s): account code is empty" % (n, col2(r, "account")))
                continue
            a = db.execute("SELECT id, code, name, is_group, party_id, active FROM account WHERE code=?", (code,)).fetchone()
            if not a:
                errs.append("Cash & Bank row %d: account code %s not found" % (n, code))
                continue
            if a["is_group"] or a["party_id"] or a["code"] in STOCK_CODES or a["code"] == "3300":
                errs.append("Cash & Bank row %d: %s %s cannot take an opening balance here" % (n, a["code"], a["name"]))
                continue
            if a["id"] in seen:
                errs.append("Cash & Bank row %d: %s is twice in the sheet" % (n, a["name"]))
                continue
            seen.add(a["id"])
            if _has_opening(db, a["id"]):
                errs.append("Cash & Bank row %d: %s already has an opening balance - not put in twice" % (n, a["name"]))
                continue
            sd = _norm(col2(r, "side"))
            side = "Cr" if sd in DENA else "Dr"
            if bal < 0:
                side = "Cr" if side == "Dr" else "Dr"
            cash.append((n, dict(a), abs(bal), side))
    def _due(x):
        d = x[7] or (x[4] + dt.timedelta(days=x[5]) if x[4] else None)
        return d.isoformat() if d else ""
    P = lambda s: sum(to_paisa(x[2]) for x in plan if x[3] == s) + sum(to_paisa(x[4]) for x in newp if x[5] == s)
    rec, pay = P("Dr"), P("Cr")
    cb = sum(to_paisa(x[2]) * (1 if x[3] == "Dr" else -1) for x in cash)
    res = {"ok": not errs, "dry_run": dry, "date": od.isoformat(), "parties": len({x[1]["id"] for x in plan}) + len({_norm(x[1]) for x in newp}),
           "bills": len(plan) + len(newp), "new_parties": len({_norm(x[1]) for x in newp}),
           "accounts": len(cash), "receivable": rs(rec), "payable": rs(pay), "cash_bank": rs(cb),
           "capital_change": rs(rec - pay + cb), "errors": errs[:MAX_ERR], "more_errors": max(0, len(errs) - MAX_ERR),
           "list": [{"row": x[0], "party": x[1]["name"], "kind": x[1]["kind"], "amount": x[2], "side": "Lena" if x[3] == "Dr" else "Dena",
                     "bill_no": x[6], "bill_date": x[4].isoformat() if x[4] else "", "credit_days": x[5],
                     "due_date": _due(x)} for x in plan][:400] +
                    [{"row": x[0], "party": x[1] + " (new)", "kind": x[2], "amount": x[4], "side": "Lena" if x[5] == "Dr" else "Dena", "bill_no": x[7],
                      "bill_date": x[6].isoformat() if x[6] else "", "credit_days": x[3],
                      "due_date": _due((x[0], None, x[4], x[5], x[6], x[3], x[7], x[8]))} for x in newp][:200]}
    if errs:
        res["count"] = 0
        return res
    if not plan and not cash and not newp:
        raise ErpError("No balance is filled in the sheet")

    def work():
        made = {}
        for n, name, kind, cd, amt, side, bd, bno, ddue in newp:
            k = _norm(name)
            if k not in made:
                pid = acct.create_party(_NoCommit(db), user, name, kind, "", "", cd, 0)
                made[k] = dict(db.execute("SELECT id, name, kind, credit_days, account_id FROM party WHERE id=?", (pid,)).fetchone())
            plan.append((n, made[k], amt, side, bd, cd, bno, ddue))
        per = {}
        for x in plan:
            per.setdefault(x[1]["id"], []).append(x)
        for rows_ in per.values():
            p = rows_[0][1]
            rows_.sort(key=lambda x: (x[4] or od, x[0]))          # oldest bill first: a payment settles it first
            lines, net = [], 0
            for n, _p, amt, side, bd, cd, bno, ddue in rows_:
                due = ddue or (bd + dt.timedelta(days=cd) if bd else None)
                bill = ("bill %s " % bno if bno else "") + ("dated %s" % _dmy(bd) if bd else "")
                memo = "Opening balance" + ((" (" + bill.strip() + ")") if bill.strip() else "")
                line = {"party_id": p["id"], "debit" if side == "Dr" else "credit": amt, "memo": memo}
                if due:
                    line["due_date"] = due.isoformat()
                lines.append(line)
                net += to_paisa(amt) * (1 if side == "Dr" else -1)
            if net:
                lines.append({"account": "3300", "credit" if net > 0 else "debit": rs(abs(net)), "memo": "Opening balance " + p["name"]})
            acct.post(db, user, od.isoformat(), "OB", "Opening balance " + p["name"] + (" (%d bills)" % len(rows_) if len(rows_) > 1 else ""),
                      lines, commit=False)
        for n, a, amt, side in cash:
            acct.post(db, user, od.isoformat(), "OB", "Opening balance " + a["name"],
                      [{"account_id": a["id"], "debit" if side == "Dr" else "credit": amt, "memo": "Opening balance"},
                       {"account": "3300", "credit" if side == "Dr" else "debit": amt, "memo": "Opening balance " + a["name"]}], commit=False)
        audit(db, user, "opening.balances", "%s: %d parties, %d cash/bank" % (od.isoformat(), len(plan), len(cash)))
        return True

    _run(db, dry, work)
    res["count"] = len(plan) + len(cash)
    return res


def summary(db):
    """What is in Opening Balance Equity (3300) so far, by kind."""
    rows = db.execute("SELECT a.code, a.name, a.party_id, SUM(l.debit) d, SUM(l.credit) c FROM journal_line l JOIN journal j ON j.id=l.journal_id "
                      "JOIN account a ON a.id=l.account_id WHERE j.vtype='OB' AND j.voided=0 AND j.reversal_of IS NULL AND a.code<>'3300' "
                      "GROUP BY a.id").fetchall()
    out = {"stock": 0, "receivable": 0, "payable": 0, "cash_bank": 0, "other": 0, "parties": 0}
    for r in rows:
        net = (r["d"] or 0) - (r["c"] or 0)
        if r["code"] in STOCK_CODES:
            out["stock"] += net
        elif r["party_id"]:
            out["parties"] += 1
            if net >= 0:
                out["receivable"] += net
            else:
                out["payable"] -= net
        elif r["code"][:2] in ("11", "12"):
            out["cash_bank"] += net
        else:
            out["other"] += net
    eq = db.execute("SELECT COALESCE(SUM(l.credit-l.debit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id JOIN account a ON a.id=l.account_id "
                    "WHERE a.code='3300' AND j.voided=0 AND j.reversal_of IS NULL").fetchone()[0]
    res = {k: (rs(v) if k != "parties" else v) for k, v in out.items()}
    res["capital"] = rs(eq)
    return res


# ---------------------------------------------------------------- API
def _db():
    return _G["g"]["DB"]


def _q(ctx, k, d=""):
    v = (ctx.get("q") or {}).get(k)
    if isinstance(v, list):
        v = v[0] if v else d
    return v if v not in (None, "") else d


def _fname(ctx):
    h = ctx.get("headers")
    return (h.get("X-Filename") if h is not None and hasattr(h, "get") else None) or "file.csv"


def api_stock(ctx):
    if not ctx.get("raw"):
        raise ErpError("Choose the count sheet file first")
    return stock(_db(), ctx["user"]["username"], _fname(ctx), ctx["raw"], _q(ctx, "date"), _q(ctx, "godown"),
                 _q(ctx, "dry") == "1", _q(ctx, "new") == "1")


def api_balances(ctx):
    if not ctx.get("raw"):
        raise ErpError("Choose the opening balances file first")
    return balances(_db(), ctx["user"]["username"], _fname(ctx), ctx["raw"], _q(ctx, "date"), _q(ctx, "dry") == "1", _q(ctx, "new") == "1")


def api_summary(ctx):
    return summary(_db())


def install(g):
    if g.get("_v14c_opening"):
        return
    _G["g"] = g
    g["route"]("POST", "/api/opening/stock", "import")(api_stock)
    g["route"]("POST", "/api/opening/balances", "import")(api_balances)
    g["route"]("GET", "/api/opening/summary", "import")(api_summary)
    from .counters import ui_file
    g["route"]("GET", "/ui/(opening\\.js)")(ui_file)
    g["_v14c_opening"] = True
