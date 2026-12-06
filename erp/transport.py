"""Transport hisab: freight bills for vehicles (trips add theirs automatically), payments to vehicles, vehicle-wise summary."""
from decimal import Decimal
from .db import ErpError, to_paisa, to_milli, rs, qn, audit
from . import acct
from .acct import _date

def add_freight(db, user, date, vehicle_id, amount=None, kg=None, rate50=None, route="", charge_to="expense", party_id=None, note=""):
    """A freight bill from a vehicle. amount = fixed amount, or kg x rate per 50 kg.
    charge_to: 'expense' (we pay, Freight expense) or 'party' (customer pays it to us, added to the customer's account)."""
    date = _date(date)
    v = db.execute("SELECT * FROM party WHERE id=? AND kind='transporter'", (int(vehicle_id),)).fetchone() if vehicle_id else None
    if not v: raise ErpError("Choose a vehicle / transporter")
    kgm = to_milli(kg) if kg not in (None, "") else 0
    amt = to_paisa(amount) if amount not in (None, "", 0) else int((Decimal(kgm) * to_paisa(rate50 or 0) / 50000).quantize(Decimal("1")))
    if amt <= 0: raise ErpError("Enter the freight amount, or the weight and rate per 50 kg")
    if charge_to not in ("expense", "party"): raise ErpError("Charge to must be expense or party")
    if charge_to == "party":
        p = db.execute("SELECT * FROM party WHERE id=? AND kind='customer'", (int(party_id or 0),)).fetchone()
        if not p: raise ErpError("Choose the customer who pays this freight")
        dr = {"party_id": p["id"], "debit": rs(amt), "memo": "Freight " + route}
    else:
        dr = {"account": "5200", "debit": rs(amt), "memo": route}
    try:
        jid = acct.post(db, user, date, "FRT", f"Freight {v['name']} {route}".strip(), [dr, {"party_id": v["id"], "credit": rs(amt), "memo": route}], commit=False, ref_type="freight")
        fid = db.execute("INSERT INTO freight(fdate,vehicle_id,route,kg,amount,charge_to,party_id,journal_id,note,created_by) VALUES(?,?,?,?,?,?,?,?,?,?)",
                         (date, v["id"], route, kgm, amt, charge_to, party_id if charge_to == "party" else None, jid, note, user)).lastrowid
        db.execute("UPDATE journal SET ref_id=? WHERE id=?", (fid, jid)); audit(db, user, "freight.add", f"{v['name']} {rs(amt):,.2f}"); db.commit()
    except Exception:
        db.rollback(); raise
    return fid

def void_freight(db, user, fid):
    f = db.execute("SELECT * FROM freight WHERE id=?", (fid,)).fetchone()
    if not f: raise ErpError("Freight entry not found")
    if f["trip_id"]: raise ErpError("This freight belongs to a trip. Void the trip instead.")
    if f["status"] != "posted": raise ErpError("Already voided")
    acct.void(db, user, f["journal_id"]); db.execute("UPDATE freight SET status='void' WHERE id=?", (fid,)); db.commit()

def pay_vehicle(db, user, date, vehicle_id, amount, cash_account, narration=""):
    v = db.execute("SELECT * FROM party WHERE id=? AND kind='transporter'", (int(vehicle_id),)).fetchone()
    if not v: raise ErpError("Choose a vehicle / transporter")
    return acct.payment(db, user, date, v["id"], amount, cash_account, narration or f"Paid to {v['name']}")

def freight_list(db, frm, to, vehicle_id=None):
    frm, to = _date(frm), _date(to)
    q = ("SELECT f.*, v.name vn, p.name pn, t.number tn FROM freight f JOIN party v ON v.id=f.vehicle_id LEFT JOIN party p ON p.id=f.party_id LEFT JOIN trip t ON t.id=f.trip_id "
         "WHERE f.fdate BETWEEN ? AND ?" + (" AND f.vehicle_id=?" if vehicle_id else "") + " ORDER BY f.fdate DESC, f.id DESC")
    return [{"id": r["id"], "date": r["fdate"], "vehicle": r["vn"], "route": r["route"], "kg": qn(r["kg"]), "amount": rs(r["amount"]), "status": r["status"],
             "charged_to": ("Trip " + r["tn"]) if r["trip_id"] else ("Customer: " + r["pn"] if r["charge_to"] == "party" else "Our freight expense"), "trip_id": r["trip_id"], "journal_id": r["journal_id"]}
            for r in db.execute(q, (frm, to, int(vehicle_id)) if vehicle_id else (frm, to))]

def summary(db, frm, to):
    """Per vehicle for the period: loads, trips, weight carried, freight earned, paid; and balance owed to it as of the end date."""
    frm, to = _date(frm), _date(to); out, tot = [], {"loads": 0, "trips": 0, "kg": 0, "freight": 0, "paid": 0, "balance": 0}
    for v in db.execute("SELECT * FROM party WHERE kind='transporter' AND active=1 ORDER BY name").fetchall():
        f = db.execute("SELECT COUNT(*), COUNT(trip_id), COALESCE(SUM(kg),0), COALESCE(SUM(amount),0) FROM freight WHERE vehicle_id=? AND status='posted' AND fdate BETWEEN ? AND ?", (v["id"], frm, to)).fetchone()
        paid = db.execute("SELECT COALESCE(SUM(l.debit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND j.vtype IN ('PV','JV') AND j.voided=0 AND j.vdate BETWEEN ? AND ?", (v["account_id"], frm, to)).fetchone()[0]
        bal = -db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND j.vdate<=?", (v["account_id"], to)).fetchone()[0]
        row = {"vehicle_id": v["id"], "vehicle": v["name"], "phone": v["phone"], "loads": f[0], "trips": f[1], "kg": qn(f[2]), "freight": rs(f[3]), "paid": rs(paid), "balance": rs(bal)}
        if f[0] or paid or bal:
            out.append(row)
            for k in tot: tot[k] += row[k]
    return {"from": frm, "to": to, "rows": out, "totals": {k: round(v, 2) for k, v in tot.items()}, "note": "Balance is what we owe the vehicle (positive) or what it owes us (negative)."}
