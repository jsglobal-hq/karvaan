"""Counter POS: barcode only, rates come from the item list and cannot be changed at the counter, cash bills."""
import datetime as dt
from decimal import Decimal
from .db import ErpError, to_paisa, to_milli, rs, qn, setting, audit
from . import inventory as I

def godown_id(db):
    return int(setting(db, "pos_godown", "1") or 1)

def lookup(db, barcode):
    code = (barcode or "").strip()
    if not code: raise ErpError("Scan a barcode")
    it = db.execute("SELECT * FROM item WHERE barcode=? AND active=1", (code,)).fetchone()
    if not it: raise ErpError(f"Barcode {code} is not in the item list")
    if it["sale_price"] <= 0: raise ErpError(f"{I._label(it)} has no sale price. Ask the admin to set it.")
    return {"item_id": it["id"], "barcode": code, "item": I._label(it), "unit": it["unit"], "price": rs(it["sale_price"]),
            "in_stock": qn(I.on_hand(db, it["id"], godown_id(db)))}

def sale(db, user, lines, cash_received, date=None):
    """lines: [{'barcode', 'qty'}]. Rates are taken from the item list here, never from the screen."""
    if not lines: raise ErpError("The bill is empty")
    merged = {}
    for l in lines:
        info = lookup(db, l.get("barcode")); q = to_milli(l.get("qty") or 1)
        if q <= 0: raise ErpError("Quantity must be above zero")
        merged.setdefault(info["item_id"], [0, info]); merged[info["item_id"]][0] += q
    inv_lines = [{"item_id": iid, "qty": qn(q), "rate": info["price"]} for iid, (q, info) in merged.items()]
    total = sum(int((Decimal(q) * to_paisa(info["price"]) / 1000).quantize(Decimal("1"))) for q, info in merged.values())
    cash = to_paisa(cash_received)
    if cash < total: raise ErpError(f"Cash received {rs(cash):,.0f} is less than the bill {rs(total):,.0f}")
    r = I.create_invoice(db, user, "SI", date or dt.date.today().isoformat(), godown_id(db), inv_lines, party_id=None, paid=rs(total), cash_account="1100", narration="Counter")
    db.execute("UPDATE invoice SET kind_note='POS' WHERE id=?", (r["id"],)); db.commit()
    return {**r, "cash": rs(cash), "change": rs(cash - total)}

def summary(db, date, user=None):
    q = "SELECT COUNT(*), COALESCE(SUM(total),0) FROM invoice WHERE kind_note='POS' AND status='posted' AND doc_date=?" + (" AND created_by=?" if user else "")
    n, t = db.execute(q, (date, user) if user else (date,)).fetchone()
    by = [{"user": r[0], "bills": r[1], "total": rs(r[2])} for r in db.execute("SELECT created_by, COUNT(*), SUM(total) FROM invoice WHERE kind_note='POS' AND status='posted' AND doc_date=? GROUP BY created_by", (date,))]
    return {"date": date, "bills": n, "total": rs(t), "by_user": by}
