"""Items, godowns, stock (weighted average cost), purchase/sale invoices and returns, transfers, adjustments, stock reports."""
import datetime as dt
from decimal import Decimal
from .db import ErpError, to_paisa, to_milli, rs, qn, audit, local_ts, seq_no
from . import acct
from .acct import _date


def _si_short(db):
    """v17si: a sale invoice may sell without stock while setting si_allow_short is on (stock goes minus, a warning is shown)."""
    from .db import setting
    return setting(db, "si_allow_short", "1") != "0"

# ---------------- masters ----------------
CATEGORIES = ("Goods", "Bardana", "Material")

def create_item(db, user, name, brand="", unit="bag", weight_kg=0, sale_price=0, reorder_level=0, barcode="", commit=True, category="Goods"):
    name = (name or "").strip()
    if not name: raise ErpError("Item name is required")
    if db.execute("SELECT 1 FROM item WHERE lower(name)=lower(?) AND lower(brand)=lower(?) AND unit=? AND weight_kg=?", (name, brand or "", unit, int(weight_kg or 0))).fetchone():
        raise ErpError("This item already exists (same name, brand, unit and weight)")
    if barcode and db.execute("SELECT 1 FROM item WHERE barcode=?", (barcode.strip(),)).fetchone(): raise ErpError("This barcode is already on another item")
    category = (category or "Goods").strip().capitalize()
    if category not in CATEGORIES: raise ErpError("Category must be Goods, Bardana or Material")
    cur = db.execute("INSERT INTO item(name,brand,unit,weight_kg,sale_price,reorder_level,barcode,category) VALUES(?,?,?,?,?,?,?,?)",
                     (name, brand or "", unit or "bag", int(weight_kg or 0), to_paisa(sale_price), to_milli(reorder_level), barcode or "", category))
    audit(db, user, "item.create", name)
    if commit: db.commit()
    return cur.lastrowid

def update_item(db, user, item_id, sale_price=None, reorder_level=None, active=None, barcode=None):
    if barcode not in (None, ""):
        if db.execute("SELECT 1 FROM item WHERE barcode=? AND id<>?", (barcode.strip(), item_id)).fetchone(): raise ErpError("This barcode is already on another item")
        barcode = barcode.strip()
    if sale_price is not None:
        old = _item(db, item_id)["sale_price"]; new = to_paisa(sale_price)
        if new < 0: raise ErpError("Sale price cannot be negative")
        if new != old:
            db.execute("UPDATE item SET sale_price=? WHERE id=?", (new, item_id))
            db.execute("INSERT INTO price_history(item_id,old,new,changed_by) VALUES(?,?,?,?)", (item_id, old, new, user))
    if reorder_level is not None: db.execute("UPDATE item SET reorder_level=? WHERE id=?", (to_milli(reorder_level), item_id))
    if active is not None: db.execute("UPDATE item SET active=? WHERE id=?", (int(bool(active)), item_id))
    if barcode is not None: db.execute("UPDATE item SET barcode=? WHERE id=?", (barcode, item_id))
    audit(db, user, "item.update", str(item_id)); db.commit()

def create_godown(db, user, name):
    name = (name or "").strip()
    if not name: raise ErpError("Godown name is required")
    if db.execute("SELECT 1 FROM godown WHERE lower(name)=lower(?)", (name,)).fetchone(): raise ErpError("Godown already exists")
    cur = db.execute("INSERT INTO godown(name) VALUES(?)", (name,)); audit(db, user, "godown.create", name); db.commit(); return cur.lastrowid

def _label(it):
    return (f"{it['name']} {it['brand']}".strip() + (f" {it['weight_kg']} kg" if it["weight_kg"] else ""))

def _item(db, iid):
    r = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
    if not r: raise ErpError("Item not found")
    return r

def _godown(db, gid):
    r = db.execute("SELECT * FROM godown WHERE id=? AND active=1", (gid,)).fetchone()
    if not r: raise ErpError("Godown not found")
    return r

# ---------------- stock engine ----------------
def on_hand(db, item_id, godown_id=None, as_of=None):
    q, a = "SELECT COALESCE(SUM(qty),0) FROM stock_move WHERE item_id=?", [item_id]
    if godown_id: q += " AND godown_id=?"; a.append(godown_id)
    if as_of: q += " AND mdate<=?"; a.append(as_of)
    return db.execute(q, a).fetchone()[0]

def cost_of(db, item_id, qty):
    """Weighted average cost of `qty` (milli units) of this item across all godowns, in paisa."""
    r = db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move WHERE item_id=?", (item_id,)).fetchone()
    if r[0] <= 0: return 0
    return int((Decimal(r[1]) * Decimal(qty) / Decimal(r[0])).quantize(Decimal("1")))

def last_cost(db, item_id, qty):
    """Cost of `qty` (milli units) at the last purchase rate, in paisa. Used when POS sells without stock.
    v15x: only stock bought in (purchase, mill trip, GRN, opening) - a customer's return came back at a sale price, not a cost."""
    r = db.execute("SELECT qty, value FROM stock_move WHERE item_id=? AND qty>0 AND value>0 AND doc_type IN ('PI','TRIP','GRN','OPEN') "
                   "ORDER BY mdate DESC, id DESC LIMIT 1", (item_id,)).fetchone()
    if not r or not r[0]:
        return 0
    return int((Decimal(r[1]) * Decimal(qty) / Decimal(r[0])).quantize(Decimal("1")))

def _move(db, item_id, godown_id, qty, value, mdate, doc_type, doc_id, note=""):
    db.execute("INSERT INTO stock_move(item_id,godown_id,qty,value,mdate,doc_type,doc_id,note) VALUES(?,?,?,?,?,?,?,?)",
               (item_id, godown_id, qty, value, mdate, doc_type, doc_id, note))

def _need_stock(db, item, godown, qty):
    have = on_hand(db, item["id"], godown["id"])
    if have < qty:
        raise ErpError(f"Not enough stock of {item['name']} {item['brand']} in {godown['name']}: have {qn(have):g}, need {qn(qty):g}")

# ---------------- invoices ----------------
TYPES = {"PI": "Purchase invoice", "PR": "Purchase return", "SI": "Sale invoice", "SR": "Sale return"}

def _party(db, pid, kinds):
    p = db.execute("SELECT * FROM party WHERE id=?", (pid,)).fetchone()
    if not p: raise ErpError("Party not found")
    if p["kind"] not in kinds: raise ErpError(f"{p['name']} is a {p['kind']}; choose a {' or '.join(kinds)}")
    return p

def _balance(db, party):
    return db.execute("SELECT COALESCE(SUM(debit-credit),0) FROM journal_line WHERE account_id=?", (party["account_id"],)).fetchone()[0]

def _number(db, t):
    return seq_no(db, "invoice", "number", t, 6, "doc_type=?", (t,))

def qty_of(it, l):
    """Quantity in item units. Give 'qty', or 'bags' and/or 'kg'. Kg is converted with the item's bag weight."""
    if l.get("qty") not in (None, ""): return to_milli(l["qty"])
    bags, kg = Decimal(str(l.get("bags") or 0)), Decimal(str(l.get("kg") or 0))
    if kg and not it["weight_kg"]: raise ErpError(f"{it['name']} has no bag weight set, so kg cannot be converted. Enter bags instead.")
    total = bags + (kg / it["weight_kg"] if kg else 0)
    return to_milli(total)

def kg_of(it, qty):
    return round(qty * it["weight_kg"] / 1000, 3) if it["weight_kg"] else 0

def _returned(db, ref_id, item_id):
    return db.execute("SELECT COALESCE(SUM(l.qty),0) FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE i.ref_invoice_id=? AND l.item_id=? AND i.status='posted'", (ref_id, item_id)).fetchone()[0]

def _pct(v, what):
    """Percent typed on a bill -> hundredths of a percent (18.5 -> 1850)."""
    p = int((Decimal(str(v or 0)) * 100).quantize(Decimal("1"), rounding="ROUND_HALF_UP"))
    if p < 0 or p > 10000: raise ErpError(f"{what} must be between 0 and 100")
    return p

def _of(amount, pct):
    return int((Decimal(amount) * pct / 10000).quantize(Decimal("1"), rounding="ROUND_HALF_UP"))

def incl_tax(amount, rate):
    """GST already inside a price: amount x rate / (100 + rate), half up. rate in hundredths of a percent (18 % = 1800)."""
    if not amount or not rate: return 0
    return int((Decimal(amount) * rate / (10000 + rate)).quantize(Decimal("1"), rounding="ROUND_HALF_UP"))

def mrp_tax(qty, mrp, rate):
    """v12y 3rd Schedule goods: GST inside the retail price printed on the pack (M.R.P.): per unit M.R.P. x rate / (100 + rate),
    rounded to the paisa, times the quantity. qty in milli units, mrp in paisa, rate in hundredths of a percent (18 % = 1800)."""
    if not qty or not mrp or not rate: return 0
    unit = int((Decimal(mrp) * rate / (10000 + rate)).quantize(Decimal("1"), rounding="ROUND_HALF_UP"))
    return int((Decimal(qty) * unit / 1000).quantize(Decimal("1"), rounding="ROUND_HALF_UP"))

def vendor_cost(db, party_id, item_id):
    """What this supplier's goods cost us last time (paisa per unit, as it went into stock), with that bill and its rates."""
    r = db.execute("SELECT l.*, i.doc_date, i.number, i.pi_v FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                   "WHERE i.doc_type='PI' AND i.status='posted' AND i.party_id=? AND l.item_id=? AND l.qty>0 ORDER BY i.doc_date DESC, i.id DESC, l.id DESC LIMIT 1",
                   (party_id, item_id)).fetchone()
    if not r: return None
    return {"rate": int((Decimal(r["cost"] or r["net"]) * 1000 / Decimal(r["qty"])).quantize(Decimal("1"), rounding="ROUND_HALF_UP")), "date": r["doc_date"],
            "number": r["number"], "cost_price": r["rate"], "new": bool(r["pi_v"]), "disc_pct": r["disc_pct"] or 0, "gst_rate": r["gst_rate"] or 0,
            "fed_rate": r["fed_rate"] or 0, "spd_pct": r["spd_pct"] or 0, "gst_incl": r["gst_incl"] or 0, "gst_mrp": r["gst_mrp"] or 0}

def vendor_qty(db, party_id, item_id):
    """(bought, returned) quantity of this item with this supplier, milli units."""
    q = "SELECT COALESCE(SUM(l.qty),0) FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE i.doc_type=? AND i.status='posted' AND i.party_id=? AND l.item_id=?"
    return db.execute(q, ("PI", party_id, item_id)).fetchone()[0], db.execute(q, ("PR", party_id, item_id)).fetchone()[0]

def last_tp(db, item_id, before=None):
    """Last purchase cost per unit of this item from any supplier (paisa), and its date. before = (date, invoice id)."""
    q, a = "SELECT l.cost, l.net, l.qty, i.doc_date FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE i.doc_type='PI' AND i.status='posted' AND l.item_id=? AND l.qty>0", [item_id]
    if before: q += " AND (i.doc_date<? OR (i.doc_date=? AND i.id<?))"; a += [before[0], before[0], before[1]]
    r = db.execute(q + " ORDER BY i.doc_date DESC, i.id DESC, l.id DESC LIMIT 1", a).fetchone()
    if not r: return 0, ""
    return int((Decimal(r[0] or r[1]) * 1000 / Decimal(r[2])).quantize(Decimal("1"), rounding="ROUND_HALF_UP")), r[3]

def create_invoice(db, user, doc_type, date, godown_id, lines, party_id=None, paid=0, cash_account="1100", discount=0,
                   due_date=None, narration="", override_limit=False, ref_invoice_id=None, contract_id=None, chalan_ids=None, commit=True, credit_days=None,
                   grn_ids=None, grn_rates=None, allow_short=False, adv_tax_rate=None, auto_rate=False, include_tp=True, vendor_inv="", ntn="", due_from=None,
                   vr_mill=None):
    """Posts stock moves and the accounting entry together. Returns {'id','number','total','warnings'}.
    doc_type: PI purchase, PR purchase return, SI sale, SR sale return.
    chalan_ids (SI only): invoice the goods already delivered on those chalans; stock is not moved again."""
    if doc_type not in TYPES: raise ErpError("Unknown invoice type")
    date = _date(date); acct.check_open(db, date)
    g = _godown(db, int(godown_id))
    purchase = doc_type in ("PI", "PR")
    chalans = []
    if chalan_ids:
        if doc_type != "SI": raise ErpError("Only a sale invoice can be made from delivery chalans")
        for cid in chalan_ids:
            c = db.execute("SELECT * FROM chalan WHERE id=?", (int(cid),)).fetchone()
            if not c or c["status"] != "open": raise ErpError("Chalan is not open for invoicing")
            chalans.append(c)
        if len({c["party_id"] for c in chalans}) != 1: raise ErpError("All chalans must be for the same customer")
        party_id = chalans[0]["party_id"]
        lines = []
        for c in chalans:
            for cl in db.execute("SELECT * FROM chalan_line WHERE chalan_id=?", (c["id"],)):
                lines.append({"item_id": cl["item_id"], "qty": qn(cl["qty"]), "rate": rs(cl["rate"]), "_cost": cl["cost"],
                              "credit_days": cl["credit_days"] if "credit_days" in cl.keys() else None})      # v12u: credit days of the item from the sale order
    grns = []
    if grn_ids:
        if doc_type != "PI": raise ErpError("Only a purchase invoice can be made from GRNs")
        rates = {int(k): v for k, v in (grn_rates or {}).items()}
        for gid in grn_ids:
            gr = db.execute("SELECT * FROM grn WHERE id=?", (int(gid),)).fetchone()
            if not gr or gr["status"] != "open": raise ErpError("GRN is not open for billing")
            grns.append(gr)
        if len({x["party_id"] for x in grns}) != 1: raise ErpError("All GRNs must be from the same supplier")
        party_id = grns[0]["party_id"]; lines = []
        for gr in grns:
            for gl in db.execute("SELECT * FROM grn_line WHERE grn_id=?", (gr["id"],)):
                lines.append({"item_id": gl["item_id"], "qty": qn(gl["qty"]), "rate": rates.get(gl["id"]) or rs(gl["rate"]), "_grnval": gl["value"]})
    if not lines: raise ErpError("Add at least one item")
    party = _party(db, int(party_id), ("supplier", "customer")) if party_id else None   # v17an: a supplier can also buy from us, a customer can also sell to us
    if purchase and not party: raise ErpError("Choose a supplier")
    ref = None
    if ref_invoice_id:
        ref = db.execute("SELECT * FROM invoice WHERE id=?", (int(ref_invoice_id),)).fetchone()
        want = {"SR": "SI", "PR": "PI"}.get(doc_type)
        if not want or not ref or ref["doc_type"] != want or ref["status"] != "posted": raise ErpError("Choose the original posted " + ("sale" if doc_type == "SR" else "purchase") + " invoice for this return")
        if party and ref["party_id"] != party["id"]: raise ErpError("The return party must be the party of the original invoice")
    taxed = doc_type == "PI" and not grns and (adv_tax_rate not in (None, "") or any(("gst_rate" in l or "disc_pct" in l or "disc_amt" in l) for l in lines))
    if doc_type == "PR" and auto_rate:              # return at this supplier's own purchase cost, never another supplier's
        if ref: raise ErpError("Use either the original invoice or the supplier's own cost, not both")
        fixed = []
        for l in lines:
            vc = vendor_cost(db, party["id"], int(l["item_id"]))
            if not vc: raise ErpError(f"{_item(db, int(l['item_id']))['name']} was never bought from {party['name']}")
            fixed.append(dict(l, rate=rs(vc["rate"])))
        lines = fixed
    rows, subtotal = [], 0
    for l in lines:
        it = _item(db, int(l["item_id"])); qty = qty_of(it, l); rate = to_paisa(l.get("rate"))
        if qty <= 0: raise ErpError(f"Quantity of {it['name']} must be above zero")
        if rate <= 0: raise ErpError(f"Rate of {it['name']} must be above zero")
        amt = int((Decimal(qty) * Decimal(rate) / 1000).quantize(Decimal("1")))
        x = {}
        if taxed:   # G. amount -> less Disc % -> add GST % and FED % -> less Spe. Disc % -> net amount
            x["gross"] = amt
            x["disc_pct"] = _pct(l.get("disc_pct"), f"Disc % of {it['name']}"); x["disc_amt"] = _flat(l, it, amt)       # v13b: Disc % and / or a flat Rs on the item
            x["disc"] = _of(amt, x["disc_pct"]) + x["disc_amt"]; a1 = amt - x["disc"]
            if a1 <= 0: raise ErpError(f"Discount on {it['name']} cannot be the whole amount")
            x["gst_rate"] = _pct(l.get("gst_rate"), f"GST % of {it['name']}")
            x["sale_price"] = to_paisa(l.get("sale_price")) if l.get("sale_price") not in (None, "") else 0
            x["mrp"] = to_paisa(l.get("mrp")) if l.get("mrp") not in (None, "") else 0
            if x["sale_price"] < 0 or x["mrp"] < 0: raise ErpError(f"Sale price and MRP of {it['name']} cannot be negative")
            x["gst_incl"] = 1 if l.get("gst_incl") in (True, 1, "1", "true", "yes") else 0
            x["gst_mrp"] = 1 if (l.get("gst_mrp") in (True, 1, "1", "true", "yes") or l.get("gst_on") == "mrp") else 0
            if x["gst_mrp"]:                        # v12y 3rd Schedule goods: GST on the retail price printed on the pack, added on top
                if not x["mrp"]: raise ErpError(f"Enter the M.R.P. of {it['name']}: 3rd Schedule GST is taken on the M.R.P.")
                x["gst_incl"] = 0
                x["gst"] = mrp_tax(qty, x["mrp"], x["gst_rate"])
            else:
                # GST in Cost Price: the cost price already has GST inside it, so it is taken out (x 18/118) and not added again
                x["gst"] = incl_tax(a1, x["gst_rate"]) if x["gst_incl"] else _of(a1, x["gst_rate"])
            x["fed_rate"] = _pct(l.get("fed_rate"), f"FED % of {it['name']}"); x["fed"] = _of(a1, x["fed_rate"])
            a2 = a1 + (0 if x["gst_incl"] else x["gst"]) + x["fed"]
            x["spd_pct"] = _pct(l.get("spd_pct"), f"Spe. Disc % of {it['name']}"); x["spd"] = _of(a2, x["spd_pct"])
            amt = a2 - x["spd"]
            if amt <= 0: raise ErpError(f"Net amount of {it['name']} must be above zero")
            x["old_sale"] = it["sale_price"]; x["last_tp"], x["last_date"] = last_tp(db, it["id"], (date, 1 << 62))
        elif doc_type in ("SI", "MS") and (l.get("disc_pct") not in (None, "", 0, "0") or l.get("disc_amt") not in (None, "", 0, "0")):
            x["gross"] = amt                      # v13b: sale bill - discount on the item: Disc % and / or a flat Rs, the line amount is after it
            x["disc_pct"] = _pct(l.get("disc_pct"), f"Disc % of {it['name']}"); x["disc_amt"] = _flat(l, it, amt)
            x["disc"] = _of(amt, x["disc_pct"]) + x["disc_amt"]
            if x["disc"] >= amt: raise ErpError(f"Discount on {it['name']} cannot be the whole amount")
            amt -= x["disc"]
        cd = None
        if (doc_type == "SI" or (doc_type == "PI" and not grns)) and l.get("credit_days") not in (None, ""):      # v12h/v12i: credit days of this item (sugar 3 days, atta 10 days on one bill)
            try:
                cd = int(float(l.get("credit_days")))
            except (TypeError, ValueError):
                raise ErpError(f"Credit days of {it['name']} must be a number")
            if cd < 0 or cd > 365: raise ErpError(f"Credit days of {it['name']} must be between 0 and 365")
        rows.append({"it": it, "qty": qty, "rate": rate, "amt": amt, "cost0": l.get("_cost"), "grnval": l.get("_grnval"), "x": x, "cd": cd}); subtotal += amt
    if vr_mill is not None:                         # v17qe: return sent straight to the mill: each line's value at the mill's rate
        if doc_type not in ("SR", "PR") or len(vr_mill) != len(rows): raise ErpError("Mill rates do not match the lines")
        for r, mr in zip(rows, vr_mill):
            mr = to_paisa(mr)
            if mr <= 0: raise ErpError(f"Enter the mill rate of {r['it']['name']}")
            r["mill"] = int((Decimal(r["qty"]) * Decimal(mr) / 1000).quantize(Decimal("1")))
    if ref:
        need = {}
        for r in rows: need[r["it"]["id"]] = need.get(r["it"]["id"], 0) + r["qty"]
        for iid, q in need.items():
            sold = db.execute("SELECT COALESCE(SUM(qty),0) FROM invoice_line WHERE invoice_id=? AND item_id=?", (ref["id"], iid)).fetchone()[0]
            if sold == 0: raise ErpError(f"{_item(db, iid)['name']} is not on the original invoice {ref['number']}")
            if _returned(db, ref["id"], iid) + q > sold: raise ErpError(f"Return of {_item(db, iid)['name']} is more than was billed on {ref['number']}")
    if doc_type == "PR" and auto_rate:
        need = {}
        for r in rows: need[r["it"]["id"]] = need.get(r["it"]["id"], 0) + r["qty"]
        for iid, q in need.items():
            bought, back = vendor_qty(db, party["id"], iid)
            if back + q > bought: raise ErpError(f"Return of {_item(db, iid)['name']} is more than was bought from {party['name']} (bought {qn(bought):g}, already returned {qn(back):g})")
    contract = None
    if contract_id:
        contract = db.execute("SELECT * FROM contract WHERE id=? AND status='open'", (int(contract_id),)).fetchone()
        if not contract: raise ErpError("Contract not found or not open")
        if contract["ctype"] != ("PC" if purchase else "SC") or (party and contract["party_id"] != party["id"]): raise ErpError("Contract does not match this party or invoice type")
    disc = to_paisa(discount)
    if disc < 0 or disc > subtotal: raise ErpError("Discount cannot be more than the bill amount")
    total = subtotal - disc
    if total <= 0: raise ErpError("Bill total must be above zero")
    left = disc
    for i, r in enumerate(rows):                       # spread the discount over lines
        share = left if i == len(rows) - 1 else int(Decimal(disc) * r["amt"] / subtotal)
        left -= share; r["net"] = r["amt"] - share
    at_rate = at_total = 0                          # advance tax: % of the bill after the invoice discount, kept in its own account
    if taxed and adv_tax_rate not in (None, ""): at_rate = _pct(adv_tax_rate, "Advance tax %")
    for r in rows:
        r["at"] = _of(r["net"], at_rate) if at_rate else 0
        at_total += r["at"]
    total += at_total
    include_tp = bool(include_tp) or not taxed      # older screens always put the bill discount into the stock cost
    paid_p = to_paisa(paid)
    if paid_p < 0 or paid_p > total: raise ErpError("Paid amount must be between 0 and the bill total")
    if not party and doc_type in ("SI", "SR") and paid_p != total: raise ErpError("A walk-in (no customer) bill must be fully paid in cash")
    if doc_type == "SI" and party and party["credit_limit"] and not override_limit:
        newbal = _balance(db, party) + total - paid_p
        if newbal > party["credit_limit"]:
            raise ErpError(f"Credit limit exceeded for {party['name']}: balance would be {rs(newbal):,.2f}, limit {rs(party['credit_limit']):,.2f}")
    cash_acc = acct.account(db, cash_account)
    if paid_p and (cash_acc["is_group"] or cash_acc["type"] != "asset"): raise ErpError("Choose a cash or bank account")
    if party and acct.locked_credit(db, party["id"]) is not None: credit_days = acct.locked_credit(db, party["id"])      # v11q: credit days locked for this party
    if credit_days in ("", None): credit_days = party["credit_days"] if party else 0
    credit_days = int(credit_days)
    if credit_days < 0 or credit_days > 365: raise ErpError("Credit days must be between 0 and 365")
    dbase = dt.date.fromisoformat(_date(due_from) if due_from else date)      # v12r: credit days count from the bill date written on the paper bill
    if not due_date and doc_type in ("PI", "SI"): due_date = (dbase + dt.timedelta(days=credit_days)).isoformat()
    parts = []                                      # v12h: [(days, due date, amount, item names)] when the items of one bill have different credit days
    for r in rows: r["cd_eff"] = None
    if doc_type in ("SI", "PI") and party and any(r["cd"] is not None for r in rows):
        if acct.locked_credit(db, party["id"]) is not None:
            for r in rows: r["cd_eff"] = credit_days
        else:
            grp = {}
            for r in rows:
                r["cd_eff"] = r["cd"] if r["cd"] is not None else credit_days
                grp.setdefault(r["cd_eff"], []).append(r)
            if len(grp) > 1:
                for d_ in sorted(grp):
                    names = []
                    for r in grp[d_]:
                        nm = (r["it"]["name"] + " " + (r["it"]["brand"] or "")).strip()
                        if nm not in names: names.append(nm)
                    parts.append((d_, (dbase + dt.timedelta(days=d_)).isoformat(), sum(r["net"] + r.get("at", 0) for r in grp[d_]), names))
                credit_days, due_date = parts[0][0], parts[0][1]
            elif next(iter(grp)) != credit_days:      # every item has the same days: the bill simply takes those days
                credit_days = next(iter(grp)); due_date = (dbase + dt.timedelta(days=credit_days)).isoformat()
    warnings, cogs, stock_val = [], 0, 0
    grn_total = stock_diff = var_diff = 0
    try:
        inv_id = db.execute("INSERT INTO invoice(doc_type,number,doc_date,party_id,godown_id,due_date,subtotal,discount,total,paid,cash_account,narration,created_by,ref_invoice_id,contract_id,from_chalan,credit_days) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (doc_type, _number(db, doc_type), date, party["id"] if party else None, g["id"], due_date or None, subtotal, disc, total, paid_p, cash_account, narration or "",
                             user, ref["id"] if ref else None, contract["id"] if contract else None, 1 if chalans else 0, credit_days)).lastrowid
        for r in rows:
            it = r["it"]
            if r["cd_eff"] is not None: r["x"]["credit_days"] = r["cd_eff"]
            if chalans:                                 # goods already left on the chalan; only the sale is booked now
                cost = r["cost0"]; cogs += cost
                if r["net"] < cost: warnings.append(f"{it['name']} {it['brand']} is sold below cost")
            elif doc_type == "PI" and grns:          # goods already came in on the GRN; book only the price difference
                cost = r["net"]; grn_total += r["grnval"]; diff = r["net"] - r["grnval"]
                if diff and on_hand(db, it["id"]) >= r["qty"]:
                    gw = db.execute("SELECT godown_id FROM grn WHERE id=?", (grns[0]["id"],)).fetchone()[0]
                    _move(db, it["id"], gw, 0, diff, date, doc_type, inv_id, "price difference on GRN"); stock_diff += diff
                elif diff: var_diff += diff
            elif doc_type == "PI":
                _sv = r["net"] if include_tp else r["amt"]  # Include in TP = No: the invoice discount is income, not a lower cost
                _move(db, it["id"], g["id"], r["qty"], _sv, date, doc_type, inv_id); cost = _sv; stock_val += _sv
            elif doc_type == "SR" and vr_mill is not None:     # v17qe: the goods only pass through: in at the mill's value
                cost = r["mill"]
                _move(db, it["id"], g["id"], r["qty"], cost, date, doc_type, inv_id); cogs += cost
            elif doc_type == "SR":
                if ref:
                    oq, oc = db.execute("SELECT SUM(qty), SUM(cost) FROM invoice_line WHERE invoice_id=? AND item_id=?", (ref["id"], it["id"])).fetchone()
                    cost = int(Decimal(oc) * r["qty"] / Decimal(oq)) if oq else 0
                else: cost = 0
                cost = cost or cost_of(db, it["id"], r["qty"]) or (r["net"] if ref else last_cost(db, it["id"], r["qty"]))   # v15x: no bill: purchase price, never the sale price
                _move(db, it["id"], g["id"], r["qty"], cost, date, doc_type, inv_id); cogs += cost
            elif doc_type == "PR" and vr_mill is not None:     # v17qe: the same goods came in on the customer's return a moment ago
                cost = r["mill"]
                _move(db, it["id"], g["id"], -r["qty"], -cost, date, doc_type, inv_id); stock_val += cost
            else:                                       # SI, PR: stock goes out at average cost
                _short_ok = (allow_short or _si_short(db)) and doc_type == "SI"   # v17si
                if _short_ok:
                    _have = on_hand(db, it["id"], g["id"])
                    if _have < r["qty"]:
                        warnings.append(f"{it['name']} {it['brand']} sold without stock in {g['name']} (stock was {qn(_have):g}). Enter its purchase.")
                else:
                    _need_stock(db, it, g, r["qty"])
                cost = cost_of(db, it["id"], r["qty"])
                if _short_ok and cost <= 0:
                    cost = last_cost(db, it["id"], r["qty"])
                _move(db, it["id"], g["id"], -r["qty"], -cost, date, doc_type, inv_id)
                if doc_type == "SI":
                    cogs += cost
                    if r["net"] < cost: warnings.append(f"{it['name']} {it['brand']} is sold below cost (rate {rs(r['net']*1000//r['qty']):,.2f}, cost {rs(cost*1000//r['qty']):,.2f})")
                else: stock_val += cost
            if contract:
                cl = db.execute("SELECT rate FROM contract_line WHERE contract_id=? AND item_id=?", (contract["id"], it["id"])).fetchone()
                if not cl: warnings.append(f"{it['name']} is not on contract {contract['number']}")
                elif cl["rate"] != r["rate"]: warnings.append(f"{it['name']}: rate {rs(r['rate']):,.2f} differs from contract rate {rs(cl['rate']):,.2f}")
            _x = r["x"]
            db.execute("INSERT INTO invoice_line(invoice_id,item_id,qty,rate,amount,net,cost,gross,disc_pct,disc,gst_rate,gst,fed_rate,fed,spd_pct,spd,adv_tax,sale_price,old_sale,mrp,last_tp,last_date,gst_incl,credit_days,gst_mrp,disc_amt) "
                       "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (inv_id, it["id"], r["qty"], r["rate"], r["amt"], r["net"], cost, _x.get("gross", 0), _x.get("disc_pct", 0), _x.get("disc", 0), _x.get("gst_rate", 0), _x.get("gst", 0),
                        _x.get("fed_rate", 0), _x.get("fed", 0), _x.get("spd_pct", 0), _x.get("spd", 0), r.get("at", 0), _x.get("sale_price", 0), _x.get("old_sale", 0), _x.get("mrp", 0),
                        _x.get("last_tp", 0), _x.get("last_date", ""), _x.get("gst_incl", 0), _x.get("credit_days"), _x.get("gst_mrp", 0), _x.get("disc_amt", 0)))
        if taxed:
            db.execute("UPDATE invoice SET pi_v=1, adv_tax_rate=?, adv_tax=?, include_tp=?, vendor_inv=?, ntn=? WHERE id=?",
                       (at_rate, at_total, 1 if include_tp else 0, (vendor_inv or "").strip(), (ntn or "").strip(), inv_id))
            if (ntn or "").strip(): db.execute("UPDATE party SET ntn=? WHERE id=?", ((ntn or "").strip(), party["id"]))
        T, P, J = rs(total), rs(paid_p), []
        pl = {"party_id": party["id"]} if party else None
        due = due_date or None
        stock_acc = "1430" if chalans else "1410"
        if doc_type == "PI" and grns:
            J = [{"account": "2250", "debit": rs(grn_total)}, {**pl, "credit": T, "due_date": due}]
            if stock_diff: J.append({"account": "1410", "debit" if stock_diff > 0 else "credit": rs(abs(stock_diff))})
            if var_diff: J.append({"account": "5800", "debit" if var_diff > 0 else "credit": rs(abs(var_diff))})
            if paid_p: J += [{**pl, "debit": P}, {"account": cash_account, "credit": P}]
        elif doc_type == "PI":
            J = [{"account": "1410", "debit": rs(stock_val)}]
            if parts:                                   # v12i: the vendor gave different credit days for different items: one payable part per due date
                J += [{**pl, "credit": rs(a_), "due_date": du_, "memo": ("%d days: " % d_) + ", ".join(nm_)[:120]} for d_, du_, a_, nm_ in parts if a_ > 0]
            else:
                J.append({**pl, "credit": T, "due_date": due})
            if at_total: J.append({"account": "1550", "debit": rs(at_total)})
            if not include_tp and disc: J.append({"account": "4300", "credit": rs(disc)})
            if paid_p: J += [{**pl, "debit": P}, {"account": cash_account, "credit": P}]
        elif doc_type == "PR":
            var = total - stock_val
            J = [{**pl, "debit": T}, {"account": "1410", "credit": rs(stock_val)}]
            if var > 0: J.append({"account": "5800", "credit": rs(var)})
            elif var < 0: J.append({"account": "5800", "debit": rs(-var)})
            if paid_p: J += [{"account": cash_account, "debit": P}, {**pl, "credit": P}]
        elif doc_type == "SI":
            if party and parts:
                J = [{**pl, "debit": rs(a_), "due_date": du_, "memo": ("%d days: " % d_) + ", ".join(nm_)[:120]} for d_, du_, a_, nm_ in parts if a_ > 0]
                J.append({"account": "4100", "credit": T})
                if paid_p: J += [{"account": cash_account, "debit": P}, {**pl, "credit": P}]
            elif party:
                J = [{**pl, "debit": T, "due_date": due}, {"account": "4100", "credit": T}]
                if paid_p: J += [{"account": cash_account, "debit": P}, {**pl, "credit": P}]
            else: J = [{"account": cash_account, "debit": T}, {"account": "4100", "credit": T}]
            if cogs: J += [{"account": "5100", "debit": rs(cogs)}, {"account": stock_acc, "credit": rs(cogs)}]
        elif vr_mill is not None and party:            # v17qe: SR of a return sent to the mill
            diff = total - cogs                         # party credit minus what the mill credits us
            J = [{"account": "4100", "debit": rs(cogs)}, {**pl, "credit": T}]
            if diff:
                if not db.execute("SELECT 1 FROM account WHERE code=?", (VR_DIFF_ACC,)).fetchone():   # a new chart of accounts does not have it yet
                    db.execute("INSERT INTO account(code,name,type,parent_id,is_group) VALUES(?,?,?,?,0)",      # no commit: part of this bill
                               (VR_DIFF_ACC, "Discount and Rate Difference", "expense", acct.account(db, "5000")["id"]))
                acct.account(db, VR_DIFF_ACC)
                J.append({"account": VR_DIFF_ACC, "debit" if diff > 0 else "credit": rs(abs(diff)),
                          "memo": "Rate diff: party Rs %s, mill Rs %s" % (format(rs(total), ",.2f"), format(rs(cogs), ",.2f"))})
            if paid_p: J += [{**pl, "debit": P}, {"account": cash_account, "credit": P}]
            if cogs: J += [{"account": "1410", "debit": rs(cogs)}, {"account": "5100", "credit": rs(cogs)}]
        else:  # SR
            J = [{"account": "4100", "debit": T}, {**pl, "credit": T} if party else {"account": cash_account, "credit": T}]
            if party and paid_p: J += [{**pl, "debit": P}, {"account": cash_account, "credit": P}]
            if cogs: J += [{"account": "1410", "debit": rs(cogs)}, {"account": "5100", "credit": rs(cogs)}]
        jid = acct.post(db, user, date, doc_type, f"{TYPES[doc_type]} {narration}".strip(), J, ref_type="invoice", ref_id=inv_id, commit=False)
        db.execute("UPDATE invoice SET journal_id=? WHERE id=?", (jid, inv_id))
        for c in chalans: db.execute("UPDATE chalan SET status='invoiced', invoice_id=? WHERE id=?", (inv_id, c["id"]))
        for gr in grns: db.execute("UPDATE grn SET status='billed', invoice_id=? WHERE id=?", (inv_id, gr["id"]))
        num = db.execute("SELECT number FROM invoice WHERE id=?", (inv_id,)).fetchone()[0]
        for r in rows:                              # the MRP printed on the pack goes onto the item
            _x = r["x"]                             # v13b: the sale price does not change by itself: "Update Product Price" after saving
            if _x.get("mrp"): db.execute("UPDATE item SET mrp=? WHERE id=?", (_x["mrp"], r["it"]["id"]))
        audit(db, user, "invoice.create", f"{num} {rs(total):,.2f}")
        if commit: db.commit()
    except Exception:
        db.rollback(); raise
    return {"id": inv_id, "number": num, "total": rs(total), "warnings": warnings}

VR_DIFF_ACC = "5701"            # v17qe: DISCOUNT AND RATE DIFF: party rate minus mill rate on a customer return sent straight to the mill


def return_via_vendor(db, user, date, sale_invoice_id, supplier_id, godown_id, lines, vendor_rates=None, narration="", party_id=None, old_bill=""):
    """Customer returns goods that go straight back to the vendor or flour mill (they never stay in our godown).
    Books the sale return for the customer and the purchase return for the mill in one step, so our stock stays the same.
    lines: [{'item_id', 'qty' or 'bags'/'kg', 'rate'}]  rate = sale return rate for the customer; vendor_rates = {item_id: rate the mill credits us}."""
    old_bill = str(old_bill or "").strip()
    if sale_invoice_id not in (None, "") and str(sale_invoice_id).strip().upper() != "OLD":
        sale = db.execute("SELECT * FROM invoice WHERE id=?", (int(sale_invoice_id),)).fetchone()
        if not sale or sale["doc_type"] != "SI": raise ErpError("Choose the original sale invoice")
        sale = {"id": sale["id"], "party_id": sale["party_id"], "number": sale["number"]}
        n_sr = narration or "Return, sent back to vendor"
        n_pr = narration or "Sent back to vendor, customer return " + sale["number"]
    else:   # v17qh: a bill made before the software is only inside the party's opening balance: no ERP bill to choose
        if not old_bill: raise ErpError("Write the old bill number (bill made before the software)")
        _pid = str(party_id or "").strip()
        p = db.execute("SELECT id, name FROM party WHERE id=?", (int(_pid),)).fetchone() if _pid.isdigit() else None
        if not p: raise ErpError("Choose the customer")
        sale = {"id": None, "party_id": p["id"], "number": "old bill " + old_bill}
        _t = "old bill %s (before software)" % old_bill
        n_sr = (narration + " | " if narration else "Return, sent back to mill, ") + _t
        n_pr = (narration + " | " if narration else "Sent back to mill, customer return ") + _t + ", " + p["name"]
    vendor_rates = {int(k): v for k, v in (vendor_rates or {}).items()}
    if not supplier_id: raise ErpError("Choose the mill / supplier the goods go back to")
    pr_lines, mill = [], []
    for l in lines:
        it = _item(db, int(l["item_id"]))
        rate = l.get("mill_rate") or vendor_rates.get(it["id"]) or l.get("rate")     # v17qe: each line may carry its own mill rate
        mill.append(rate)
        pr_lines.append({"item_id": it["id"], "qty": qn(qty_of(it, l)), "rate": rate})
    try:
        a = create_invoice(db, user, "SR", date, godown_id, lines, party_id=sale["party_id"], ref_invoice_id=sale["id"], narration=n_sr, commit=False, vr_mill=mill)
        b = create_invoice(db, user, "PR", date, godown_id, pr_lines, party_id=supplier_id, narration=n_pr, commit=False, vr_mill=mill)
        db.execute("UPDATE invoice SET kind_note=? WHERE id IN (?,?)", ("vendor return " + sale["number"], a["id"], b["id"]))
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"sale_return": a, "purchase_return": b}

# ---------------- delivery chalan ----------------
def _chalan_no(db):
    return seq_no(db, "chalan", "number", "DC", 6)

def create_chalan(db, user, date, party_id, godown_id, lines, vehicle="", driver="", contract_id=None, note=""):
    """Goods leave the godown for a customer. Stock goes out at once, held in 'Goods delivered not yet invoiced' until the invoice."""
    date = _date(date); acct.check_open(db, date); g = _godown(db, int(godown_id)); p = _party(db, int(party_id), ("customer",))
    if not lines: raise ErpError("Add at least one item")
    contract = None
    if contract_id:
        contract = db.execute("SELECT * FROM contract WHERE id=? AND status='open' AND ctype='SC'", (int(contract_id),)).fetchone()
        if not contract or contract["party_id"] != p["id"]: raise ErpError("Contract not found, not open, or for another customer")
    try:
        cid = db.execute("INSERT INTO chalan(number,cdate,party_id,godown_id,vehicle,driver,contract_id,note,created_by) VALUES(?,?,?,?,?,?,?,?,?)",
                         (_chalan_no(db), date, p["id"], g["id"], vehicle, driver, contract["id"] if contract else None, note, user)).lastrowid
        total_cost = 0
        for l in lines:
            it = _item(db, int(l["item_id"])); q = qty_of(it, l)
            if q <= 0: raise ErpError(f"Quantity of {it['name']} must be above zero")
            rate = to_paisa(l.get("rate")) or (db.execute("SELECT rate FROM contract_line WHERE contract_id=? AND item_id=?", (contract["id"], it["id"])).fetchone() or [0])[0] if contract else to_paisa(l.get("rate"))
            _need_stock(db, it, g, q); cost = cost_of(db, it["id"], q)
            _move(db, it["id"], g["id"], -q, -cost, date, "DC", cid, "chalan"); total_cost += cost
            db.execute("INSERT INTO chalan_line(chalan_id,item_id,qty,rate,cost) VALUES(?,?,?,?,?)", (cid, it["id"], q, rate or it["sale_price"], cost))
        jid = acct.post(db, user, date, "DC", "Delivery chalan", [{"account": "1430", "debit": rs(total_cost)}, {"account": "1410", "credit": rs(total_cost)}], ref_type="chalan", ref_id=cid, commit=False)
        db.execute("UPDATE chalan SET journal_id=? WHERE id=?", (jid, cid))
        num = db.execute("SELECT number FROM chalan WHERE id=?", (cid,)).fetchone()[0]
        audit(db, user, "chalan.create", num); db.commit()
    except Exception:
        db.rollback(); raise
    return {"id": cid, "number": num}

def cancel_chalan(db, user, cid):
    c = db.execute("SELECT * FROM chalan WHERE id=?", (cid,)).fetchone()
    if not c: raise ErpError("Chalan not found")
    if c["status"] != "open": raise ErpError("Only an open (not yet invoiced) chalan can be cancelled")
    acct.check_open(db, c["cdate"])
    try:
        acct.void(db, user, c["journal_id"])
        for m in db.execute("SELECT * FROM stock_move WHERE doc_type='DC' AND doc_id=?", (cid,)).fetchall():
            _move(db, m["item_id"], m["godown_id"], -m["qty"], -m["value"], c["cdate"], "VOID", cid, "cancel " + c["number"])
        db.execute("UPDATE chalan SET status='cancelled' WHERE id=?", (cid,)); audit(db, user, "chalan.cancel", c["number"]); db.commit()
    except Exception:
        db.rollback(); raise

def get_chalan(db, cid):
    c = db.execute("SELECT c.*, p.name pn, g.name gn FROM chalan c JOIN party p ON p.id=c.party_id JOIN godown g ON g.id=c.godown_id WHERE c.id=?", (cid,)).fetchone()
    if not c: raise ErpError("Chalan not found")
    ls = db.execute("SELECT l.*, it.name, it.brand, it.unit, it.weight_kg FROM chalan_line l JOIN item it ON it.id=l.item_id WHERE l.chalan_id=?", (cid,)).fetchall()
    return {"id": c["id"], "number": c["number"], "date": c["cdate"], "party": c["pn"], "party_id": c["party_id"], "godown": c["gn"], "vehicle": c["vehicle"], "driver": c["driver"],
            "status": c["status"], "invoice_id": c["invoice_id"], "note": c["note"], "contract_id": c["contract_id"],
            "lines": [{"item_id": l["item_id"], "item": _label(l), "unit": l["unit"], "qty": qn(l["qty"]), "kg": round(l["qty"] * l["weight_kg"] / 1000, 3), "rate": rs(l["rate"])} for l in ls]}

def list_chalans(db, status=None, party_id=None):
    q, a = "SELECT c.*, p.name pn FROM chalan c JOIN party p ON p.id=c.party_id WHERE 1=1", []
    if status: q += " AND c.status=?"; a.append(status)
    if party_id: q += " AND c.party_id=?"; a.append(int(party_id))
    return [{"id": r["id"], "number": r["number"], "date": r["cdate"], "party": r["pn"], "vehicle": r["vehicle"], "status": r["status"]} for r in db.execute(q + " ORDER BY c.cdate DESC, c.id DESC LIMIT 300", a)]

# ---------------- contracts ----------------
def create_contract(db, user, ctype, date, party_id, lines, delivery_from=None, delivery_to=None, rate_type="Ex mill", payment_terms="", terms=""):
    if ctype not in ("PC", "SC"): raise ErpError("Contract type must be purchase (PC) or sale (SC)")
    p = _party(db, int(party_id), ("supplier",) if ctype == "PC" else ("customer",))
    date = _date(date)
    if not lines: raise ErpError("Add at least one item")
    for k in (delivery_from, delivery_to):
        if k: _date(k)
    if delivery_from and delivery_to and delivery_to < delivery_from: raise ErpError("Delivery end date is before the start date")
    num = seq_no(db, "contract", "number", ctype, 5, "ctype=?", (ctype,))
    try:
        cid = db.execute("INSERT INTO contract(ctype,number,cdate,party_id,delivery_from,delivery_to,rate_type,payment_terms,terms,created_by) VALUES(?,?,?,?,?,?,?,?,?,?)",
                         (ctype, num, date, p["id"], delivery_from, delivery_to, rate_type, payment_terms, terms, user)).lastrowid
        for l in lines:
            it = _item(db, int(l["item_id"])); q = qty_of(it, l); r = to_paisa(l.get("rate"))
            if q <= 0 or r <= 0: raise ErpError("Quantity and rate must be above zero")
            db.execute("INSERT INTO contract_line(contract_id,item_id,qty,rate) VALUES(?,?,?,?)", (cid, it["id"], q, r))
        audit(db, user, "contract.create", num); db.commit()
    except Exception:
        db.rollback(); raise
    return {"id": cid, "number": num}

def get_contract(db, cid):
    c = db.execute("SELECT c.*, p.name pn FROM contract c JOIN party p ON p.id=c.party_id WHERE c.id=?", (cid,)).fetchone()
    if not c: raise ErpError("Contract not found")
    out, all_done = [], True
    for l in db.execute("SELECT l.*, it.name, it.brand, it.unit, it.weight_kg FROM contract_line l JOIN item it ON it.id=l.item_id WHERE l.contract_id=?", (cid,)):
        inv = db.execute("SELECT COALESCE(SUM(l2.qty),0) FROM invoice_line l2 JOIN invoice i ON i.id=l2.invoice_id WHERE i.contract_id=? AND i.status='posted' AND i.from_chalan=0 AND l2.item_id=?", (cid, l["item_id"])).fetchone()[0]
        ch = db.execute("SELECT COALESCE(SUM(l2.qty),0) FROM chalan_line l2 JOIN chalan ch ON ch.id=l2.chalan_id WHERE ch.contract_id=? AND ch.status IN ('open','invoiced') AND l2.item_id=?", (cid, l["item_id"])).fetchone()[0]
        done = inv + ch; pend = max(l["qty"] - done, 0)
        if pend > 0: all_done = False
        w = l["weight_kg"]
        out.append({"item_id": l["item_id"], "item": _label(l), "unit": l["unit"], "qty": qn(l["qty"]), "kg": round(l["qty"] * w / 1000, 3), "rate": rs(l["rate"]),
                    "delivered": qn(done), "delivered_kg": round(done * w / 1000, 3), "pending": qn(pend), "pending_kg": round(pend * w / 1000, 3), "over": qn(max(done - l["qty"], 0)),
                    "value": rs(int(Decimal(l["qty"]) * l["rate"] / 1000))})
    return {"id": c["id"], "type": c["ctype"], "title": "Purchase contract" if c["ctype"] == "PC" else "Sale contract", "number": c["number"], "date": c["cdate"], "party": c["pn"], "party_id": c["party_id"],
            "delivery_from": c["delivery_from"], "delivery_to": c["delivery_to"], "rate_type": c["rate_type"], "payment_terms": c["payment_terms"], "terms": c["terms"],
            "status": c["status"], "fulfilled": all_done, "lines": out, "total_value": round(sum(x["value"] for x in out), 2)}

def list_contracts(db, ctype=None, status=None):
    q, a = "SELECT id FROM contract WHERE 1=1", []
    if ctype: q += " AND ctype=?"; a.append(ctype)
    if status: q += " AND status=?"; a.append(status)
    res = []
    for r in db.execute(q + " ORDER BY cdate DESC, id DESC LIMIT 300", a).fetchall():
        c = get_contract(db, r["id"]); pend = sum(l["pending"] for l in c["lines"])
        res.append({"id": c["id"], "number": c["number"], "type": c["type"], "date": c["date"], "party": c["party"], "status": c["status"], "total_value": c["total_value"],
                    "pending_qty": round(pend, 3), "delivery_to": c["delivery_to"], "fulfilled": c["fulfilled"]})
    return res

def set_contract_status(db, user, cid, status):
    if status not in ("open", "closed", "cancelled"): raise ErpError("Status must be open, closed or cancelled")
    if not db.execute("SELECT 1 FROM contract WHERE id=?", (cid,)).fetchone(): raise ErpError("Contract not found")
    db.execute("UPDATE contract SET status=? WHERE id=?", (status, cid)); audit(db, user, "contract." + status, str(cid)); db.commit()

def _vendor_pair(db, inv):
    """v11v: a customer return sent straight to the mill is two bills (sale return + purchase return). The other half, if still posted."""
    kn = (inv["kind_note"] or "") if inv else ""
    if not kn.startswith("vendor return "): return None
    if inv["doc_type"] == "SR":
        return db.execute("SELECT * FROM invoice WHERE kind_note=? AND doc_type='PR' AND status='posted' AND id>? ORDER BY id LIMIT 1", (kn, inv["id"])).fetchone()
    if inv["doc_type"] == "PR":
        return db.execute("SELECT * FROM invoice WHERE kind_note=? AND doc_type='SR' AND status='posted' AND id<? ORDER BY id DESC LIMIT 1", (kn, inv["id"])).fetchone()
    return None

def void_invoice(db, user, invoice_id):
    """Voids a bill. The two halves of a customer return sent to the mill are voided together (purchase return first, so the stock never dips)."""
    inv = db.execute("SELECT * FROM invoice WHERE id=?", (invoice_id,)).fetchone()
    pair = _vendor_pair(db, inv) if inv and inv["status"] == "posted" else None
    if pair and inv["doc_type"] == "SR":
        _void_one(db, user, pair["id"]); _void_one(db, user, invoice_id)
    elif pair:
        _void_one(db, user, invoice_id); _void_one(db, user, pair["id"])
    else:
        _void_one(db, user, invoice_id)

def _void_one(db, user, invoice_id):
    inv = db.execute("SELECT * FROM invoice WHERE id=?", (invoice_id,)).fetchone()
    if not inv: raise ErpError("Invoice not found")
    if inv["status"] == "void": raise ErpError("Invoice is already voided")
    if inv["trip_id"]: raise ErpError("This bill belongs to a mill direct trip. Void the whole trip instead.")
    rets = db.execute("SELECT number FROM invoice WHERE ref_invoice_id=? AND status='posted' ORDER BY id", (invoice_id,)).fetchall()     # v11v
    if rets: raise ErpError(f"{inv['number']} has returns made against it ({', '.join(r[0] for r in rets)}). Void the returns first, then this bill.")
    acct.check_open(db, inv["doc_date"])
    moves = db.execute("SELECT * FROM stock_move WHERE doc_type=? AND doc_id=?", (inv["doc_type"], invoice_id)).fetchall()
    for m in moves:                                    # reversing stock-in must not push stock below zero
        if m["qty"] > 0 and on_hand(db, m["item_id"], m["godown_id"]) < m["qty"]:
            it = _item(db, m["item_id"]); raise ErpError(f"Cannot void: {it['name']} from this invoice has already been sold or moved")
    try:
        acct.void(db, user, inv["journal_id"])          # commits the reversal journal
        for m in moves: _move(db, m["item_id"], m["godown_id"], -m["qty"], -m["value"], inv["doc_date"], "VOID", invoice_id, "void " + inv["number"])
        db.execute("UPDATE invoice SET status='void' WHERE id=?", (invoice_id,))
        db.execute("UPDATE chalan SET status='open', invoice_id=NULL WHERE invoice_id=?", (invoice_id,))
        db.execute("UPDATE grn SET status='open', invoice_id=NULL WHERE invoice_id=?", (invoice_id,))
        audit(db, user, "invoice.void", inv["number"]); db.commit()
    except Exception:
        db.rollback(); raise

def _flat(l, it, amt):
    """v13b: a flat discount in rupees on one item line (the whole line, not each unit)."""
    v = l.get("disc_amt")
    if v in (None, ""): return 0
    f = to_paisa(v)
    if f < 0: raise ErpError(f"Disc Rs of {it['name']} cannot be below zero")
    if f >= amt: raise ErpError(f"Disc Rs of {it['name']} cannot be the whole amount")
    return f

def get_invoice(db, invoice_id):
    inv = db.execute("SELECT i.*, p.name party_name, g.name godown_name FROM invoice i LEFT JOIN party p ON p.id=i.party_id JOIN godown g ON g.id=i.godown_id WHERE i.id=?", (invoice_id,)).fetchone()
    if not inv: raise ErpError("Invoice not found")
    ls = db.execute("SELECT l.*, it.name, it.brand, it.unit, it.weight_kg FROM invoice_line l JOIN item it ON it.id=l.item_id WHERE l.invoice_id=? ORDER BY l.id", (invoice_id,)).fetchall()
    return {"id": inv["id"], "type": inv["doc_type"], "title": TYPES[inv["doc_type"]], "number": inv["number"], "date": inv["doc_date"], "party": inv["party_name"] or "Walk-in customer",
            "party_id": inv["party_id"], "godown": inv["godown_name"], "due_date": inv["due_date"], "subtotal": rs(inv["subtotal"]), "discount": rs(inv["discount"]),
            "total": rs(inv["total"]), "paid": rs(inv["paid"]), "balance": rs(inv["total"] - inv["paid"]), "status": inv["status"], "narration": inv["narration"], "by": inv["created_by"],
            "ref_invoice_id": inv["ref_invoice_id"], "contract_id": inv["contract_id"], "note": inv["kind_note"], "credit_days": inv["credit_days"], "trip_id": inv["trip_id"],
            "lines": [{"item_id": l["item_id"], "item": _label(l), "unit": l["unit"], "qty": qn(l["qty"]), "kg": round(l["qty"] * l["weight_kg"] / 1000, 3), "rate": rs(l["rate"]), "amount": rs(l["amount"]),
                       "net": rs(l["net"]), "cost": rs(l["cost"] or 0), "gross": rs(l["gross"] or 0), "disc_pct": (l["disc_pct"] or 0) / 100, "disc": rs(l["disc"] or 0),
                       "disc_amt": rs((l["disc_amt"] if "disc_amt" in l.keys() else 0) or 0),
                       "gst_rate": (l["gst_rate"] or 0) / 100, "gst": rs(l["gst"] or 0), "fed_rate": (l["fed_rate"] or 0) / 100, "fed": rs(l["fed"] or 0),
                       "spd_pct": (l["spd_pct"] or 0) / 100, "spd": rs(l["spd"] or 0), "adv_tax": rs(l["adv_tax"] or 0), "sale_price": rs(l["sale_price"] or 0),
                       "old_sale": rs(l["old_sale"] or 0), "mrp": rs(l["mrp"] or 0), "last_tp": rs(l["last_tp"] or 0), "last_date": l["last_date"] or "",
                       "gst_incl": l["gst_incl"] or 0, "gst_in_cost": rs(incl_tax((l["gross"] or 0) - (l["disc"] or 0), l["gst_rate"] or 0)),
                       "gst_mrp": l["gst_mrp"] or 0, "gst_on_mrp": rs(mrp_tax(l["qty"], l["mrp"] or 0, l["gst_rate"] or 0)),
                       "gst_on_amt": rs(_of((l["gross"] or 0) - (l["disc"] or 0), l["gst_rate"] or 0)),
                       "credit_days": l["credit_days"] if "credit_days" in l.keys() else None} for l in ls],
            "due_parts": _due_parts(db, inv),
            "pi_v": inv["pi_v"] or 0, "adv_tax": rs(inv["adv_tax"] or 0), "adv_tax_rate": (inv["adv_tax_rate"] or 0) / 100,
            "include_tp": 1 if inv["include_tp"] is None else inv["include_tp"], "vendor_inv": inv["vendor_inv"] or "", "ntn": inv["ntn"] or "", "godown_id": inv["godown_id"]}

def _due_parts(db, inv):
    """v12h: a sale bill (v12i: or purchase bill) whose items have different credit days is due in parts: [{days, due_date, amount, items}]."""
    if inv["doc_type"] not in ("SI", "PI") or not inv["journal_id"] or not inv["party_id"]:
        return []
    side = "debit" if inv["doc_type"] == "SI" else "credit"
    acc = db.execute("SELECT account_id FROM party WHERE id=?", (inv["party_id"],)).fetchone()
    ls = db.execute(f"SELECT {side} amt, due_date, memo FROM journal_line WHERE journal_id=? AND account_id=? AND {side}>0 ORDER BY due_date, id",
                    (inv["journal_id"], acc[0] if acc else 0)).fetchall()
    if len(ls) < 2:
        return []
    out = []
    for l in ls:
        m = l["memo"] or ""
        days, _, items = m.partition(" days: ")
        out.append({"days": int(days) if days.isdigit() else None, "due_date": l["due_date"], "amount": rs(l["amt"]), "items": items})
    return out

def list_invoices(db, doc_type=None, frm=None, to=None, party_id=None):
    q, a = "SELECT i.*, p.name pn FROM invoice i LEFT JOIN party p ON p.id=i.party_id WHERE 1=1", []
    if doc_type: q += " AND i.doc_type=?"; a.append(doc_type)
    if frm: q += " AND i.doc_date>=?"; a.append(frm)
    if to: q += " AND i.doc_date<=?"; a.append(to)
    if party_id: q += " AND i.party_id=?"; a.append(int(party_id))
    return [{"id": r["id"], "number": r["number"], "type": r["doc_type"], "date": r["doc_date"], "party": r["pn"] or "Walk-in", "total": rs(r["total"]), "paid": rs(r["paid"]),
             "balance": rs(r["total"] - r["paid"]), "status": r["status"], "due_date": r["due_date"], "credit_days": r["credit_days"], "trip_id": r["trip_id"]} for r in db.execute(q + " ORDER BY i.doc_date DESC, i.id DESC LIMIT 500", a)]

# ---------------- transfer, adjustment, opening stock ----------------
def transfer(db, user, date, from_id, to_id, lines, note=""):
    date = _date(date); acct.check_open(db, date)
    gf, gt = _godown(db, int(from_id)), _godown(db, int(to_id))
    if gf["id"] == gt["id"]: raise ErpError("From and To godown must be different")
    if not lines: raise ErpError("Add at least one item")
    try:
        did = db.execute("INSERT INTO stock_doc(doc_type,ddate,note,created_by) VALUES('TR',?,?,?)", (date, note, user)).lastrowid
        for l in lines:
            it = _item(db, int(l["item_id"])); q = qty_of(it, l)
            if q <= 0: raise ErpError("Quantity must be above zero")
            _need_stock(db, it, gf, q); v = cost_of(db, it["id"], q)
            _move(db, it["id"], gf["id"], -q, -v, date, "TR", did, note); _move(db, it["id"], gt["id"], q, v, date, "TR", did, note)
        audit(db, user, "stock.transfer", f"{gf['name']} to {gt['name']}"); db.commit()
    except Exception:
        db.rollback(); raise
    return did

def adjust(db, user, date, godown_id, lines, reason="Stock adjustment"):
    """lines: [{'item_id', 'qty' (+ found / - lost), 'cost' (per unit, only needed when adding stock of an item with none)}]."""
    date = _date(date); acct.check_open(db, date); g = _godown(db, int(godown_id)); net = 0
    if not lines: raise ErpError("Add at least one item")
    try:
        did = db.execute("INSERT INTO stock_doc(doc_type,ddate,note,created_by) VALUES('ADJ',?,?,?)", (date, reason, user)).lastrowid
        for l in lines:
            it = _item(db, int(l["item_id"])); q = qty_of(it, l)
            if q == 0: continue
            if q < 0:
                _need_stock(db, it, g, -q); v = -cost_of(db, it["id"], -q)
            else:
                v = cost_of(db, it["id"], q) or int(Decimal(to_paisa(l.get("cost"))) * q / 1000)
                if v <= 0: raise ErpError(f"Enter the cost per unit for {it['name']}")
            _move(db, it["id"], g["id"], q, v, date, "ADJ", did, reason); net += v
        if net:
            J = [{"account": "1410", "debit": rs(net)}, {"account": "5800", "credit": rs(net)}] if net > 0 else [{"account": "5800", "debit": rs(-net)}, {"account": "1410", "credit": rs(-net)}]
            jid = acct.post(db, user, date, "SA", reason, J, ref_type="stock_doc", ref_id=did, commit=False)
            db.execute("UPDATE stock_doc SET journal_id=? WHERE id=?", (jid, did))
        audit(db, user, "stock.adjust", reason); db.commit()
    except Exception:
        db.rollback(); raise
    return did

def opening_stock(db, user, date, godown_id, item_id, qty, unit_cost, commit=True):
    date = _date(date); g = _godown(db, int(godown_id)); it = _item(db, int(item_id)); q = to_milli(qty)
    v = int(Decimal(to_paisa(unit_cost)) * q / 1000)
    if q <= 0 or v <= 0: return None
    _move(db, it["id"], g["id"], q, v, date, "OPEN", 0, "Opening stock")
    return acct.post(db, user, date, "OB", f"Opening stock {it['name']}", [{"account": "1410", "debit": rs(v)}, {"account": "3300", "credit": rs(v)}], commit=commit)

# ---------------- reports ----------------
def stock_summary(db, as_of=None, godown_id=None, category=None):
    as_of = _date(as_of) if as_of else None
    gs = [dict(r) for r in db.execute("SELECT id,name FROM godown WHERE active=1 ORDER BY id")]
    rows, tv = [], 0
    for it in db.execute("SELECT * FROM item WHERE active=1" + (" AND category=?" if category else "") + " ORDER BY name, brand, weight_kg", (category,) if category else ()).fetchall():
        q = "SELECT godown_id, SUM(qty) q, SUM(value) v FROM stock_move WHERE item_id=?" + (" AND mdate<=?" if as_of else "") + " GROUP BY godown_id"
        per = {r["godown_id"]: (r["q"], r["v"]) for r in db.execute(q, (it["id"], as_of) if as_of else (it["id"],))}
        if godown_id: per = {k: v for k, v in per.items() if k == int(godown_id)}
        qty = sum(v[0] for v in per.values()); val = sum(v[1] for v in per.values())
        if qty == 0 and val == 0: continue
        tv += val
        rows.append({"item_id": it["id"], "item": _label(it), "category": it["category"], "unit": it["unit"], "qty": qn(qty), "avg_cost": rs(val * 1000 // qty) if qty else 0, "value": rs(val),
                     "godowns": {g["name"]: qn(per.get(g["id"], (0, 0))[0]) for g in gs}, "low": bool(it["reorder_level"] and qty <= it["reorder_level"]), "sale_price": rs(it["sale_price"])})
    led = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id JOIN account a ON a.id=l.account_id WHERE a.code='1410'" + (" AND j.vdate<=?" if as_of else ""), (as_of,) if as_of else ()).fetchone()[0]
    return {"as_of": as_of, "godowns": [g["name"] for g in gs], "rows": rows, "total_value": rs(tv), "ledger_value": rs(led), "difference": rs(led - tv)}

def stock_ledger(db, item_id, frm=None, to=None):
    it = _item(db, int(item_id)); frm = _date(frm) if frm else None; to = _date(to) if to else None
    opening = db.execute("SELECT COALESCE(SUM(qty),0) FROM stock_move WHERE item_id=? AND mdate<?", (it["id"], frm)).fetchone()[0] if frm else 0
    q, a = "SELECT m.*, g.name gn FROM stock_move m JOIN godown g ON g.id=m.godown_id WHERE m.item_id=?", [it["id"]]
    if frm: q += " AND m.mdate>=?"; a.append(frm)
    if to: q += " AND m.mdate<=?"; a.append(to)
    bal, out = opening, []
    for m in db.execute(q + " ORDER BY m.mdate, m.id", a):
        bal += m["qty"]
        out.append({"date": m["mdate"], "doc": m["doc_type"], "godown": m["gn"], "in": qn(m["qty"]) if m["qty"] > 0 else 0, "out": qn(-m["qty"]) if m["qty"] < 0 else 0, "value": rs(m["value"]), "balance": qn(bal), "note": m["note"]})
    return {"item": _label(it), "opening": qn(opening), "rows": out, "closing": qn(bal)}

def sales_by_item(db, frm, to):
    frm, to = _date(frm), _date(to); out, tot = [], [0, 0, 0]
    q = ("SELECT it.id, it.name, it.brand, it.weight_kg, SUM(CASE WHEN i.doc_type='SR' THEN -l.qty ELSE l.qty END) q, SUM(CASE WHEN i.doc_type='SR' THEN -l.net ELSE l.net END) s, "
         "SUM(CASE WHEN i.doc_type='SR' THEN -l.cost ELSE l.cost END) c FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id JOIN item it ON it.id=l.item_id "
         "WHERE i.status='posted' AND i.doc_type IN ('SI','SR') AND i.doc_date BETWEEN ? AND ? GROUP BY it.id ORDER BY s DESC")
    for r in db.execute(q, (frm, to)):
        out.append({"item": (f"{r['name']} {r['brand']}".strip() + (f" {r['weight_kg']} kg" if r["weight_kg"] else "")), "qty": qn(r["q"]), "sales": rs(r["s"]), "cost": rs(r["c"]), "margin": rs(r["s"] - r["c"]),
                    "margin_pct": round((r["s"] - r["c"]) * 100 / r["s"], 1) if r["s"] else 0})
        tot[0] += r["s"]; tot[1] += r["c"]
    return {"from": frm, "to": to, "rows": out, "total_sales": rs(tot[0]), "total_cost": rs(tot[1]), "total_margin": rs(tot[0] - tot[1])}

# ---------------- import ----------------
def import_items(db, user, filename, data, opening_date, dry_run=False):
    """Columns: name, brand, unit, weight_kg, sale_price, reorder_level, opening_qty, opening_cost, godown, category (Goods / Bardana / Material)."""
    from .importer import read_table, _num
    rows, errs, plan, seen = read_table(filename, data), [], [], set()
    gmap = {r["name"].lower(): r["id"] for r in db.execute("SELECT id,name FROM godown")}
    for i, r in enumerate(rows, start=2):
        name = r.get("name", "").strip()
        if not name: errs.append(f"Row {i}: name is empty"); continue
        key = (name.lower(), r.get("brand", "").lower(), r.get("unit", "bag") or "bag", int(_num(r.get("weight_kg"), i, errs, "weight_kg")))
        if key in seen: errs.append(f"Row {i}: '{name}' appears twice"); continue
        seen.add(key)
        if db.execute("SELECT 1 FROM item WHERE lower(name)=? AND lower(brand)=? AND unit=? AND weight_kg=?", key).fetchone(): errs.append(f"Row {i}: '{name}' already exists"); continue
        oq = _num(r.get("opening_qty"), i, errs, "opening_qty"); oc = _num(r.get("opening_cost"), i, errs, "opening_cost")
        gn = (r.get("godown") or "Main Store").strip().lower()
        if oq and gn not in gmap: errs.append(f"Row {i}: godown '{r.get('godown')}' not found"); continue
        if oq and oc <= 0: errs.append(f"Row {i}: opening_cost is needed when opening_qty is given"); continue
        cat = (r.get("category") or "Goods").strip().capitalize()
        if cat not in CATEGORIES: errs.append(f"Row {i}: category must be Goods, Bardana or Material"); continue
        bc = (r.get("barcode") or "").strip()
        if bc and (bc in seen or db.execute("SELECT 1 FROM item WHERE barcode=?", (bc,)).fetchone()): errs.append(f"Row {i}: barcode {bc} is used twice"); continue
        if bc: seen.add(bc)
        plan.append((name, r.get("brand", ""), key[2], key[3], _num(r.get("sale_price"), i, errs, "sale_price"), _num(r.get("reorder_level"), i, errs, "reorder_level"), oq, oc, gmap.get(gn), cat, bc))
    if errs: return {"ok": False, "errors": errs[:50], "count": 0}
    if dry_run: return {"ok": True, "errors": [], "count": len(plan), "dry_run": True}
    try:
        for name, brand, unit, w, sp, rl, oq, oc, gid, cat, bc in plan:
            iid = create_item(db, user, name, brand, unit, w, sp, rl, bc, commit=False, category=cat)
            if oq: opening_stock(db, user, opening_date, gid, iid, oq, oc, commit=False)
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"ok": True, "errors": [], "count": len(plan)}

# ---------------- GRN: goods received at the godown ----------------
def _grn_no(db):
    return seq_no(db, "grn", "number", "GRN", 6)

def expected_rate(db, item_id, contract_id=None):
    """Rate used to value goods on a GRN until the supplier's bill comes: contract rate, else last purchase rate, else average cost."""
    if contract_id:
        r = db.execute("SELECT rate FROM contract_line WHERE contract_id=? AND item_id=?", (int(contract_id), item_id)).fetchone()
        if r and r[0]: return r[0]
    r = db.execute("SELECT l.rate FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE i.doc_type='PI' AND i.status='posted' AND l.item_id=? ORDER BY i.doc_date DESC, i.id DESC LIMIT 1", (item_id,)).fetchone()
    if r and r[0]: return r[0]
    r = db.execute("SELECT rate FROM grn_line WHERE item_id=? ORDER BY id DESC LIMIT 1", (item_id,)).fetchone()
    if r and r[0]: return r[0]
    return cost_of(db, item_id, 1000)

def create_grn(db, user, date, party_id, godown_id, lines, vehicle="", driver="", bilty="", note="", contract_id=None):
    """Goods arrived from a supplier. Stock goes up at once at the expected rate, held in 'Goods received not yet billed'
    until the supplier's purchase invoice is made from this GRN."""
    date = _date(date); acct.check_open(db, date); g = _godown(db, int(godown_id)); p = _party(db, int(party_id), ("supplier",))
    lines = [l for l in (lines or []) if l.get("item_id")]
    if not lines: raise ErpError("Add at least one item")
    try:
        gid = db.execute("INSERT INTO grn(number,gdate,party_id,godown_id,vehicle,driver,bilty,note,contract_id,created_by) VALUES(?,?,?,?,?,?,?,?,?,?)",
                         (_grn_no(db), date, p["id"], g["id"], vehicle or "", driver or "", bilty or "", note or "", int(contract_id) if contract_id else None, user)).lastrowid
        total = 0
        for l in lines:
            it = _item(db, int(l["item_id"])); q = qty_of(it, l)
            if q <= 0: raise ErpError(f"Quantity of {it['name']} must be above zero")
            rate = to_paisa(l.get("rate")) or expected_rate(db, it["id"], contract_id)
            if rate <= 0: raise ErpError(f"No rate is known yet for {_label(it)}. Enter the expected rate once.")
            v = int((Decimal(q) * Decimal(rate) / 1000).quantize(Decimal("1")))
            _move(db, it["id"], g["id"], q, v, date, "GRN", gid, "GRN"); total += v
            db.execute("INSERT INTO grn_line(grn_id,item_id,qty,rate,value) VALUES(?,?,?,?,?)", (gid, it["id"], q, rate, v))
        jid = acct.post(db, user, date, "GRN", f"Goods received from {p['name']}", [{"account": "1410", "debit": rs(total)}, {"account": "2250", "credit": rs(total)}],
                        ref_type="grn", ref_id=gid, commit=False)
        db.execute("UPDATE grn SET journal_id=? WHERE id=?", (jid, gid))
        num = db.execute("SELECT number FROM grn WHERE id=?", (gid,)).fetchone()[0]
        audit(db, user, "grn.create", num); db.commit()
    except Exception:
        db.rollback(); raise
    return {"id": gid, "number": num, "total": rs(total)}

def cancel_grn(db, user, gid):
    gr = db.execute("SELECT * FROM grn WHERE id=?", (gid,)).fetchone()
    if not gr: raise ErpError("GRN not found")
    if gr["status"] != "open": raise ErpError("Only an open GRN (not yet billed) can be cancelled")
    acct.check_open(db, gr["gdate"])
    moves = db.execute("SELECT * FROM stock_move WHERE doc_type='GRN' AND doc_id=?", (gid,)).fetchall()
    for m in moves:
        if on_hand(db, m["item_id"], m["godown_id"]) < m["qty"]:
            raise ErpError(f"Cannot cancel: {_item(db, m['item_id'])['name']} from this GRN has already been sold or moved")
    try:
        acct.void(db, user, gr["journal_id"])
        for m in moves: _move(db, m["item_id"], m["godown_id"], -m["qty"], -m["value"], gr["gdate"], "VOID", gid, "cancel " + gr["number"])
        db.execute("UPDATE grn SET status='cancelled' WHERE id=?", (gid,)); audit(db, user, "grn.cancel", gr["number"]); db.commit()
    except Exception:
        db.rollback(); raise

def get_grn(db, gid):
    gr = db.execute("SELECT r.*, p.name pn, g.name gn FROM grn r JOIN party p ON p.id=r.party_id JOIN godown g ON g.id=r.godown_id WHERE r.id=?", (gid,)).fetchone()
    if not gr: raise ErpError("GRN not found")
    ls = db.execute("SELECT l.*, it.name, it.brand, it.unit, it.weight_kg FROM grn_line l JOIN item it ON it.id=l.item_id WHERE l.grn_id=? ORDER BY l.id", (gid,)).fetchall()
    inv = db.execute("SELECT number FROM invoice WHERE id=?", (gr["invoice_id"],)).fetchone() if gr["invoice_id"] else None
    return {"id": gr["id"], "number": gr["number"], "date": gr["gdate"], "party_id": gr["party_id"], "party": gr["pn"], "godown_id": gr["godown_id"], "godown": gr["gn"],
            "vehicle": gr["vehicle"], "driver": gr["driver"], "bilty": gr["bilty"], "note": gr["note"], "status": gr["status"], "by": gr["created_by"],
            "invoice": inv[0] if inv else "", "contract_id": gr["contract_id"],
            "lines": [{"line_id": l["id"], "item_id": l["item_id"], "item": _label(l), "unit": l["unit"], "qty": qn(l["qty"]), "kg": round(l["qty"] * l["weight_kg"] / 1000, 3),
                       "rate": rs(l["rate"]), "value": rs(l["value"])} for l in ls]}

def list_grns(db, status=None, party_id=None):
    q, a = "SELECT r.*, p.name pn, (SELECT COALESCE(SUM(value),0) FROM grn_line WHERE grn_id=r.id) v FROM grn r JOIN party p ON p.id=r.party_id WHERE 1=1", []
    if status: q += " AND r.status=?"; a.append(status)
    if party_id: q += " AND r.party_id=?"; a.append(int(party_id))
    return [{"id": r["id"], "number": r["number"], "date": r["gdate"], "party_id": r["party_id"], "party": r["pn"], "vehicle": r["vehicle"], "status": r["status"],
             "value": rs(r["v"]), "by": r["created_by"]} for r in db.execute(q + " ORDER BY r.gdate DESC, r.id DESC LIMIT 300", a)]

# ---------------- daily rates ----------------
def set_rates(db, user, changes, note=""):
    """Many sale prices at once (the counter rate list). Every change is kept in the price history."""
    n = 0
    for c in changes or []:
        it = _item(db, int(c.get("item_id")))
        new = to_paisa(c.get("sale_price"))
        if new <= 0: raise ErpError(f"Sale price of {_label(it)} must be above zero")
        if new == it["sale_price"]: continue
        db.execute("UPDATE item SET sale_price=? WHERE id=?", (new, it["id"]))
        db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note) VALUES(?,?,?,?,?)", (it["id"], it["sale_price"], new, user, note or ""))
        n += 1
    if not n: raise ErpError("No price was changed")
    audit(db, user, "rates.set", f"{n} items {note or ''}".strip()); db.commit()
    return {"changed": n}

def price_history(db, item_id=None, limit=300):
    q, a = "SELECT h.*, it.name, it.brand, it.weight_kg, it.unit FROM price_history h JOIN item it ON it.id=h.item_id", []
    if item_id: q += " WHERE h.item_id=?"; a.append(int(item_id))
    return [{"ts": local_ts(r["ts"]), "item_id": r["item_id"], "item": _label(r), "old": rs(r["old"]), "new": rs(r["new"]), "change": rs(r["new"] - r["old"]),
             "pct": round((r["new"] - r["old"]) * 100 / r["old"], 1) if r["old"] else None, "by": r["changed_by"], "note": r["note"]}
            for r in db.execute(q + " ORDER BY h.id DESC LIMIT ?", (*a, limit))]

def auto_barcodes(db, user):
    """Give a barcode to every active item that has none: 2000 + item number (12 digits)."""
    n = 0
    for it in db.execute("SELECT id FROM item WHERE active=1 AND (barcode IS NULL OR barcode='')").fetchall():
        code = f"2000{it['id']:08d}"
        while db.execute("SELECT 1 FROM item WHERE barcode=?", (code,)).fetchone(): code = code + "1"
        db.execute("UPDATE item SET barcode=? WHERE id=?", (code, it["id"])); n += 1
    audit(db, user, "barcode.auto", str(n)); db.commit()
    return {"count": n}
