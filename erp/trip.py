"""Mill Direct Trip: a truck is loaded at the mill, parties are supplied directly, the rest goes to our godown.
Rates are per 50 kg: Net = Full - Cut. Full rates come from the admin's full rate list.
Drafts: purchase first, sale blocks one by one as drivers bring details. Post only when every item's balance on the truck is 0.
Posting makes: purchase bill (mill), one sale bill per party, stock into the godown at cost + freight, freight credited to the vehicle."""
import datetime as dt
from decimal import Decimal, ROUND_CEILING
from .db import ErpError, to_paisa, to_milli, rs, qn, audit, seq_no
from . import acct
from . import inventory as I
from .acct import _date

OPEN_RATE = ("suji", "bran")      # bought and sold at an open rate per bag: no full rate, no cut

def is_open(name):
    return (name or "").strip().lower() in OPEN_RATE

def _per_bag(rate50, w):
    """Open-rate lines keep their rate per 50 kg; this gives back the exact rate per bag."""
    return int((Decimal(rate50) * w / 50).quantize(Decimal("1")))

def _line_amt(l, kg, net):
    if is_open(l["name"]) and l["weight_kg"]:
        return int((Decimal(l["bags"]) * _per_bag(net, l["weight_kg"]) / 1000).quantize(Decimal("1")))
    return _amt(kg, net)

# ---------------- full rates (admin) ----------------
def set_full_rates(db, user, rates, effective_from):
    effective_from = _date(effective_from)
    for name, r in rates.items():
        if to_paisa(r) < 0: raise ErpError("Rates cannot be negative")
        db.execute("INSERT INTO full_rate(item_name,rate,effective_from,changed_by) VALUES(?,?,?,?)", (name.strip(), to_paisa(r), effective_from, user))
    for t in db.execute("SELECT id FROM trip WHERE status='draft'").fetchall():      # drafts follow the new rates; sale blocks must be saved again
        for l in db.execute("SELECT l.id, it.name FROM trip_line l JOIN item it ON it.id=l.item_id WHERE l.trip_id=?", (t["id"],)).fetchall():
            if is_open(l["name"]): continue      # open-rate items keep their own rate
            db.execute("UPDATE trip_line SET full=? WHERE id=?", (full_rate(db, l["name"]), l["id"]))
        db.execute("UPDATE trip_block SET saved=0 WHERE trip_id=?", (t["id"],))
    audit(db, user, "fullrate.set", str(rates)); db.commit()

def full_rate(db, name, day=None):
    """v12p: the full rate in force on that day (today): the latest one whose "Effective from" has come. A rate for a later date waits."""
    r = db.execute("SELECT rate FROM full_rate WHERE lower(trim(item_name))=lower(trim(?)) AND effective_from<=? ORDER BY effective_from DESC, id DESC LIMIT 1",
                   (name, day or dt.date.today().isoformat())).fetchone()
    return r[0] if r else 0

def full_rates(db):
    names = [r[0] for r in db.execute("SELECT DISTINCT item_name FROM full_rate ORDER BY item_name")]
    hist = [dict(r) for r in db.execute("SELECT item_name, rate, effective_from, changed_by FROM full_rate ORDER BY effective_from DESC, id DESC LIMIT 200")]
    for h in hist: h["rate"] = rs(h["rate"])
    return {"current": {n: rs(full_rate(db, n)) for n in names}, "history": hist}

# ---------------- drafts ----------------
def _trip(db, tid, draft=True):
    t = db.execute("SELECT * FROM trip WHERE id=?", (tid,)).fetchone()
    if not t: raise ErpError("Trip not found")
    if draft and t["status"] != "draft": raise ErpError(f"Trip is {t['status']} and cannot be changed")
    return t

def _party(db, pid, kind, label):
    p = db.execute("SELECT * FROM party WHERE id=?", (pid,)).fetchone() if pid else None
    if not p: raise ErpError(f"Choose the {label}")
    if p["kind"] != kind: raise ErpError(f"{p['name']} is not a {kind}")
    return p

def create_trip(db, user, date, vehicle_id, mill_id, prate_type="Ex mill", freight50=50, godown_id=1, mill_credit_days=None):
    date = _date(date); acct.check_open(db, date)
    v = _party(db, int(vehicle_id), "transporter", "vehicle"); m = _party(db, int(mill_id), "supplier", "mill")
    if prate_type not in ("Ex mill", "Delivered"): raise ErpError("Purchase rate type must be Ex mill or Delivered")
    I._godown(db, int(godown_id))
    if acct.locked_credit(db, m["id"]) is not None: mill_credit_days = acct.locked_credit(db, m["id"])      # credit days locked for this mill
    num = seq_no(db, "trip", "number", "TRIP", 5)
    tid = db.execute("INSERT INTO trip(number,tdate,vehicle_id,mill_id,prate_type,freight50,godown_id,mill_credit_days,created_by) VALUES(?,?,?,?,?,?,?,?,?)",
                     (num, date, v["id"], m["id"], prate_type, to_paisa(freight50), int(godown_id), m["credit_days"] if mill_credit_days in (None, "") else int(mill_credit_days), user)).lastrowid
    db.execute("INSERT INTO trip_block(trip_id,is_store,rate_type) VALUES(?,1,'Delivered')", (tid,))
    audit(db, user, "trip.create", num); db.commit()
    return tid

def _clean_lines(db, lines, store=False):
    out = []
    for l in lines:
        if not l.get("item_id"): continue
        it = I._item(db, int(l["item_id"]))
        if not it["weight_kg"]: raise ErpError(f"{it['name']} has no bag weight. Trips work on weight, so set the bag weight in Items.")
        bags = I.qty_of(it, l)
        if bags <= 0: continue
        if is_open(it["name"]):                     # open rate per bag, kept as a rate per 50 kg with no cut
            rb = to_paisa(l.get("rate") or 0)
            if rb <= 0: raise ErpError(f"Enter the rate per bag for {it['name']}")
            out.append((it["id"], bags, 0, int((Decimal(rb) * 50 / it["weight_kg"]).quantize(Decimal("1")))))
            continue
        full = full_rate(db, it["name"])
        if full <= 0: raise ErpError(f"The full rate for {it['name']} is not set. Admin must enter it in Full rates.")
        cut = 0 if store else to_paisa(l.get("cut"))
        if cut < 0 or cut >= full: raise ErpError(f"Cut for {it['name']} must be between 0 and the full rate {rs(full):,.0f}")
        out.append((it["id"], bags, cut, full))
    return out

def _fill_store(db, tid):
    """Main store block = whatever is left on the truck after the parties (auto transfer to the godown)."""
    sb = db.execute("SELECT id FROM trip_block WHERE trip_id=? AND is_store=1", (tid,)).fetchone()
    if not sb: return
    left, full = {}, {}
    for r in db.execute("SELECT item_id, SUM(bags), MAX(full) FROM trip_line WHERE trip_id=? AND block_id IS NULL GROUP BY item_id", (tid,)).fetchall():
        left[r[0]] = r[1] or 0; full[r[0]] = r[2] or 0
    for r in db.execute("SELECT l.item_id, SUM(l.bags) FROM trip_line l JOIN trip_block b ON b.id=l.block_id WHERE l.trip_id=? AND b.is_store=0 GROUP BY l.item_id", (tid,)).fetchall():
        if r[0] in left: left[r[0]] -= r[1] or 0
    db.execute("DELETE FROM trip_line WHERE block_id=?", (sb["id"],))
    for iid, bags in left.items():
        if bags > 0:
            db.execute("INSERT INTO trip_line(trip_id,block_id,item_id,bags,cut,full) VALUES(?,?,?,?,?,?)", (tid, sb["id"], iid, bags, 0, full[iid]))
    db.execute("UPDATE trip_block SET saved=1, saved_at=COALESCE(saved_at, ?) WHERE id=?", (dt.datetime.now().strftime("%H:%M"), sb["id"]))

def save_purchase(db, user, tid, lines, date=None, vehicle_id=None, mill_id=None, prate_type=None, freight50=None, mill_credit_days=None):
    t = _trip(db, tid)
    if date: db.execute("UPDATE trip SET tdate=? WHERE id=?", (_date(date), tid))
    if vehicle_id: db.execute("UPDATE trip SET vehicle_id=? WHERE id=?", (_party(db, int(vehicle_id), "transporter", "vehicle")["id"], tid))
    if mill_id: db.execute("UPDATE trip SET mill_id=? WHERE id=?", (_party(db, int(mill_id), "supplier", "mill")["id"], tid))
    if prate_type:
        if prate_type not in ("Ex mill", "Delivered"): raise ErpError("Purchase rate type must be Ex mill or Delivered")
        db.execute("UPDATE trip SET prate_type=? WHERE id=?", (prate_type, tid))
    if freight50 not in (None, ""):
        if to_paisa(freight50) < 0: raise ErpError("Freight cannot be negative")
        db.execute("UPDATE trip SET freight50=? WHERE id=?", (to_paisa(freight50), tid))
    lk = acct.locked_credit(db, (db.execute("SELECT mill_id FROM trip WHERE id=?", (tid,)).fetchone() or [None])[0])
    if lk is not None: mill_credit_days = lk          # locked for this mill
    if mill_credit_days not in (None, ""): db.execute("UPDATE trip SET mill_credit_days=? WHERE id=?", (int(mill_credit_days), tid))
    rows = _clean_lines(db, lines)
    if not rows: raise ErpError("Add at least one purchase row with bags")
    db.execute("DELETE FROM trip_line WHERE trip_id=? AND block_id IS NULL", (tid,))
    for iid, bags, cut, full in rows:
        db.execute("INSERT INTO trip_line(trip_id,block_id,item_id,bags,cut,full) VALUES(?,?,?,?,?,?)", (tid, None, iid, bags, cut, full))
    db.execute("UPDATE trip SET purchase_saved=1 WHERE id=?", (tid,))
    db.execute("UPDATE trip_block SET saved=0 WHERE trip_id=?", (tid,))      # costs may have changed
    _fill_store(db, tid)
    audit(db, user, "trip.purchase", t["number"]); db.commit()

def save_block(db, user, tid, block_id, lines, party_id=None, rate_type="Delivered", credit_days=None, receiver=None, remarks=None, godown_id=None, at=""):
    """Saves one sale block as a draft. block_id None = new party block. The main store block ignores cuts: its rate is cost (+ freight)."""
    t = _trip(db, tid)
    if not t["purchase_saved"]: raise ErpError("Save the purchase as draft first")
    if block_id:
        b = db.execute("SELECT * FROM trip_block WHERE id=? AND trip_id=?", (int(block_id), tid)).fetchone()
        if not b: raise ErpError("Sale block not found")
    else:
        b = None
    store = bool(b and b["is_store"])
    if store:
        if godown_id: I._godown(db, int(godown_id)); db.execute("UPDATE trip SET godown_id=? WHERE id=?", (int(godown_id), tid))
        if receiver is not None: db.execute("UPDATE trip SET receiver=?, remarks=? WHERE id=?", (receiver.strip(), (remarks or "").strip(), tid))
    else:
        p = _party(db, int(party_id) if party_id else None, "customer", "customer")
        if rate_type not in ("Ex mill", "Delivered"): raise ErpError("Rate type must be Ex mill or Delivered")
        dup = db.execute("SELECT 1 FROM trip_block WHERE trip_id=? AND party_id=? AND id<>?", (tid, p["id"], b["id"] if b else 0)).fetchone()
        if dup: raise ErpError(f"{p['name']} already has a block in this trip. Add rows to that block.")
        if acct.locked_credit(db, p["id"]) is not None: credit_days = p["credit_days"]      # credit days locked for this party
        cd = p["credit_days"] if credit_days in (None, "") else int(credit_days)
        if cd < 0 or cd > 365: raise ErpError("Credit days must be between 0 and 365")
        if b: db.execute("UPDATE trip_block SET party_id=?, rate_type=?, credit_days=? WHERE id=?", (p["id"], rate_type, cd, b["id"]))
        else: b = db.execute("SELECT * FROM trip_block WHERE id=?", (db.execute("INSERT INTO trip_block(trip_id,party_id,rate_type,credit_days) VALUES(?,?,?,?)", (tid, p["id"], rate_type, cd)).lastrowid,)).fetchone()
    rows = [] if store else _clean_lines(db, lines, store)
    if not store:                                   # the main store block fills itself (what is left on the truck)
        db.execute("DELETE FROM trip_line WHERE block_id=?", (b["id"],))
        for iid, bags, cut, full in rows:
            db.execute("INSERT INTO trip_line(trip_id,block_id,item_id,bags,cut,full) VALUES(?,?,?,?,?,?)", (tid, b["id"], iid, bags, cut, full))
    _fill_store(db, tid)
    c = compute(db, tid)
    blk = [x for x in c["blocks"] if x["id"] == b["id"]][0]
    errs = blk["errors"] + [f"{x['item']}: sold {qn(x['sold']):g} bags, only {qn(x['purchased']):g} on the truck" for x in c["items"] if x["sold"] > x["purchased"]]
    if store and blk["kg"] > 0 and not (db.execute("SELECT receiver FROM trip WHERE id=?", (tid,)).fetchone()[0] or "").strip():
        errs.append("Enter the godown receiver name")
    if errs:
        db.rollback(); raise ErpError("; ".join(errs))
    if not rows and not store:
        db.rollback(); raise ErpError("Add at least one row with bags")
    db.execute("UPDATE trip_block SET saved=1, saved_at=? WHERE id=?", (at or dt.datetime.now().strftime("%H:%M"), b["id"]))
    audit(db, user, "trip.block", f"{t['number']} block {b['id']}"); db.commit()
    return b["id"]

def remove_block(db, user, tid, block_id):
    _trip(db, tid)
    b = db.execute("SELECT * FROM trip_block WHERE id=? AND trip_id=?", (block_id, tid)).fetchone()
    if not b: raise ErpError("Sale block not found")
    if b["is_store"]: raise ErpError("The main store block cannot be removed")
    db.execute("DELETE FROM trip_line WHERE block_id=?", (block_id,)); db.execute("DELETE FROM trip_block WHERE id=?", (block_id,)); _fill_store(db, tid); db.commit()

def delete_draft(db, user, tid):
    """A draft trip has nothing posted yet (no bills, stock, freight or ledger entries), so it is removed completely."""
    t = _trip(db, tid)
    if db.execute("SELECT 1 FROM invoice WHERE trip_id=? UNION ALL SELECT 1 FROM freight WHERE trip_id=?", (tid, tid)).fetchone():
        raise ErpError(f"{t['number']} has bills or freight entries, so it cannot be deleted")
    try:
        db.execute("DELETE FROM trip_line WHERE trip_id=?", (tid,)); db.execute("DELETE FROM trip_block WHERE trip_id=?", (tid,))
        db.execute("DELETE FROM trip WHERE id=? AND status='draft'", (tid,)); audit(db, user, "trip.delete_draft", t["number"]); db.commit()
    except Exception:
        db.rollback(); raise

# ---------------- the maths (server is the only source of truth) ----------------
def _amt(kg_milli, rate50):
    return int((Decimal(kg_milli) * Decimal(rate50) / 50000).quantize(Decimal("1")))

def compute(db, tid):
    t = _trip(db, tid, draft=False)
    fr = 0 if t["prate_type"] == "Delivered" else t["freight50"]
    items = {}
    P = []
    for l in db.execute("SELECT l.*, it.name, it.brand, it.weight_kg FROM trip_line l JOIN item it ON it.id=l.item_id WHERE l.trip_id=? AND l.block_id IS NULL ORDER BY l.id", (tid,)):
        kg = l["bags"] * l["weight_kg"]; net = l["full"] - l["cut"]; amt = _line_amt(l, kg, net)
        P.append({"item_id": l["item_id"], "item": I._label(l), "bags": qn(l["bags"]), "kg": qn(kg), "full50": rs(l["full"]), "full_pack": rs(l["full"] * l["weight_kg"] // 50),
                  "cut": rs(l["cut"]), "net50": rs(net), "net_pack": rs(net * l["weight_kg"] // 50), "amount": rs(amt), "open": is_open(l["name"]), "rate_bag": rs(_per_bag(net, l["weight_kg"])), "_kg": kg, "_amt": amt, "_net": net, "_bags": l["bags"], "_w": l["weight_kg"]})
        x = items.setdefault(l["item_id"], {"item": I._label(l), "purchased": 0, "sold": 0, "kg": 0, "amount": 0})
        x["purchased"] += l["bags"]; x["kg"] += kg; x["amount"] += amt
    cost50 = {i: (Decimal(x["amount"]) * 50000 / x["kg"]) if x["kg"] else Decimal(0) for i, x in items.items()}
    blocks, pw, pa = [], sum(p["_kg"] for p in P), sum(p["_amt"] for p in P)
    for b in db.execute("SELECT b.*, p.name pn FROM trip_block b LEFT JOIN party p ON p.id=b.party_id WHERE b.trip_id=? ORDER BY b.is_store, b.id", (tid,)).fetchall():
        rows, errs, bk, ba = [], [], 0, 0
        for l in db.execute("SELECT l.*, it.name, it.brand, it.weight_kg FROM trip_line l JOIN item it ON it.id=l.item_id WHERE l.block_id=? ORDER BY l.id", (b["id"],)):
            kg = l["bags"] * l["weight_kg"]; c50 = cost50.get(l["item_id"])
            if c50 is None:
                errs.append(f"{I._label(l)} is not on the purchase"); c50 = Decimal(0)
            add = fr if (b["is_store"] or b["rate_type"] == "Delivered") else 0
            floor = int((c50 + add).to_integral_value(rounding=ROUND_CEILING))
            if b["is_store"]:
                net = c50 + fr; cut = Decimal(l["full"]) - net; amt = int((Decimal(kg) * net / 50000).quantize(Decimal("1")))
            else:
                net = Decimal(l["full"] - l["cut"]); cut = Decimal(l["cut"]); amt = _line_amt(l, kg, l["full"] - l["cut"])
                if net < floor and is_open(l["name"]): errs.append(f"{I._label(l)}: rate {rs(_per_bag(net, l['weight_kg'])):,.2f} per bag is below cost {rs(_per_bag(floor, l['weight_kg'])):,.2f} per bag")
                elif net < floor: errs.append(f"{I._label(l)}: rate {rs(int(net)):,.0f} is below cost {rs(floor):,.0f} per 50 kg. Maximum cut is {rs(l['full'] - floor):,.0f}")
            rows.append({"item_id": l["item_id"], "item": I._label(l), "bags": qn(l["bags"]), "kg": qn(kg), "full50": rs(l["full"]), "full_pack": rs(l["full"] * l["weight_kg"] // 50),
                         "cut": round(float(cut) / 100, 2), "net50": round(float(net) / 100, 2), "net_pack": round(float(net) * l["weight_kg"] / 50 / 100, 2), "amount": rs(amt), "open": is_open(l["name"]), "rate_bag": rs(_per_bag(net, l["weight_kg"])),
                         "min50": rs(floor), "_kg": kg, "_amt": amt, "_bags": l["bags"], "_net": net, "_w": l["weight_kg"]})
            if l["item_id"] in items: items[l["item_id"]]["sold"] += l["bags"]
            bk += kg; ba += amt
        frt = _amt(bk, fr) if (b["is_store"] or b["rate_type"] == "Delivered") else 0
        blocks.append({"id": b["id"], "store": bool(b["is_store"]), "party_id": b["party_id"], "party": "Main store (to godown)" if b["is_store"] else b["pn"], "rate_type": b["rate_type"],
                       "credit_days": b["credit_days"], "saved": bool(b["saved"]), "saved_at": b["saved_at"], "rows": rows, "kg": qn(bk), "amount": rs(ba), "freight": rs(frt),
                       "errors": errs, "_kg": bk, "_amt": ba, "_frt": frt})
    sold_kg = sum(b["_kg"] for b in blocks)
    party_sales = sum(b["_amt"] for b in blocks if not b["store"]); store_val = sum(b["_amt"] for b in blocks if b["store"])
    party_frt = sum(b["_frt"] for b in blocks if not b["store"]); store_frt = sum(b["_frt"] for b in blocks if b["store"])
    party_kg = sum(b["_kg"] for b in blocks if not b["store"])
    party_cost = sum(int((cost50[r["item_id"]] * r["_kg"] / 50000).quantize(Decimal("1"))) for b in blocks if not b["store"] for r in b["rows"] if r["item_id"] in cost50)
    reasons = []
    if not t["purchase_saved"]: reasons.append("Purchase is not saved as draft")
    for x in items.values():
        if x["sold"] != x["purchased"]: reasons.append(f"{x['item']}: {qn(x['purchased'] - x['sold']):g} bags still on the truck" if x["sold"] < x["purchased"] else f"{x['item']}: sold more than purchased")
    for b in blocks:
        if b["_kg"] > 0 and not b["saved"]: reasons.append(f"{b['party']} is not saved as draft")
        reasons += b["errors"]
    if any(b["store"] and b["_kg"] > 0 for b in blocks) and not (t["receiver"] or "").strip(): reasons.append("Enter the godown receiver name")
    if t["status"] != "draft": reasons = [f"Trip is {t['status']}"]
    v = db.execute("SELECT name FROM party WHERE id=?", (t["vehicle_id"],)).fetchone(); m = db.execute("SELECT name FROM party WHERE id=?", (t["mill_id"],)).fetchone()
    g = db.execute("SELECT name FROM godown WHERE id=?", (t["godown_id"],)).fetchone()
    return {"id": t["id"], "number": t["number"], "date": t["tdate"], "status": t["status"], "vehicle_id": t["vehicle_id"], "vehicle": v[0] if v else "", "mill_id": t["mill_id"], "mill": m[0] if m else "",
            "prate_type": t["prate_type"], "freight50": rs(t["freight50"]), "freight_applied50": rs(fr), "mill_credit_days": t["mill_credit_days"], "godown_id": t["godown_id"], "godown": g[0] if g else "",
            "receiver": t["receiver"], "remarks": t["remarks"], "purchase_saved": bool(t["purchase_saved"]),
            "purchase": [{k: v for k, v in p.items() if not k.startswith("_")} for p in P],
            "blocks": [{**{k: v for k, v in b.items() if not k.startswith("_")}, "rows": [{k: v for k, v in r.items() if not k.startswith("_")} for r in b["rows"]]} for b in blocks],
            "items": [{"item_id": i, "item": x["item"], "purchased": x["purchased"], "sold": x["sold"], "balance_bags": qn(x["purchased"] - x["sold"]),
                       "avg_cost50": round(float(cost50[i]) / 100, 2)} for i, x in items.items()],
            "purchase_kg": qn(pw), "purchase_amount": rs(pa), "sold_kg": qn(sold_kg), "balance_kg": qn(pw - sold_kg),
            "party_sales": rs(party_sales), "party_cost": rs(party_cost), "godown_value": rs(store_val), "party_freight": rs(party_frt), "store_freight": rs(store_frt),
            "freight_total": rs(party_frt + store_frt), "net_profit": rs(party_sales - party_cost - party_frt), "party_kg": qn(party_kg),
            "gross_margin": rs(party_sales + store_val - pa), "purchase_avg50": rs(int((Decimal(pa) * 50000 / pw).quantize(Decimal("1")))) if pw else 0,
            "blocks_total": sum(1 for b in blocks if b["_kg"] > 0), "blocks_saved": sum(1 for b in blocks if b["_kg"] > 0 and b["saved"]),
            "can_post": not reasons, "reasons": reasons, "_P": P, "_blocks": blocks, "_cost50": cost50, "_items": items, "_fr": fr}

# ---------------- post / void ----------------
FRT_MEMO = "Freight on direct sales (in sale cost)"

def frt_shares(b, fr):
    """v18b: a party block's freight spread over its rows by weight; the last row takes the rounding remainder (sum = block freight)."""
    rows, total = b["rows"], b["_frt"] or 0
    if not total or not rows:
        return [0] * len(rows)
    sh = [_amt(r["_kg"], fr) for r in rows]
    sh[-1] += total - sum(sh)
    return sh

def _insert_invoice(db, user, doc_type, date, party_id, godown_id, lines, total, jid, tid, number_note, credit_days):
    due = (dt.date.fromisoformat(date) + dt.timedelta(days=credit_days or 0)).isoformat()
    iid = db.execute("INSERT INTO invoice(doc_type,number,doc_date,party_id,godown_id,due_date,subtotal,discount,total,paid,cash_account,narration,created_by,journal_id,kind_note,credit_days,trip_id) "
                     "VALUES(?,?,?,?,?,?,?,0,?,0,'1100',?,?,?,?,?,?)", (doc_type, I._number(db, doc_type), date, party_id, godown_id, due, total, total, number_note, user, jid, "Trip " + number_note, credit_days, tid)).lastrowid
    for item_id, qty, rate, amt, cost in lines:
        db.execute("INSERT INTO invoice_line(invoice_id,item_id,qty,rate,amount,net,cost) VALUES(?,?,?,?,?,?,?)", (iid, item_id, qty, rate, amt, amt, cost))
    return iid, due

def post_trip(db, user, tid):
    c = compute(db, tid)
    if not c["can_post"]: raise ErpError("Cannot post yet: " + "; ".join(c["reasons"]))
    t = _trip(db, tid); date = t["tdate"]; acct.check_open(db, date)
    P, blocks, cost50, items = c["_P"], c["_blocks"], c["_cost50"], c["_items"]
    # allocate each item's purchase amount over all sold rows by weight; the last row takes the rounding remainder
    remaining = {i: x["amount"] for i, x in items.items()}; rows_left = {}
    for b in blocks:
        for r in b["rows"]: rows_left[r["item_id"]] = rows_left.get(r["item_id"], 0) + 1
    def cost_of_row(r):
        rows_left[r["item_id"]] -= 1
        if rows_left[r["item_id"]] == 0: v = remaining[r["item_id"]]
        else: v = int((cost50[r["item_id"]] * r["_kg"] / 50000).quantize(Decimal("1")))
        remaining[r["item_id"]] -= v; return v
    vehicle = {"party_id": t["vehicle_id"]}
    try:
        pa = sum(p["_amt"] for p in P)
        mcd = t["mill_credit_days"] or 0; mdue = (dt.date.fromisoformat(date) + dt.timedelta(days=mcd)).isoformat()
        jp = acct.post(db, user, date, "PI", f"Trip {t['number']} purchase", [{"account": "1420", "debit": rs(pa)}, {"party_id": t["mill_id"], "credit": rs(pa), "due_date": mdue}], commit=False, ref_type="trip", ref_id=tid)
        _insert_invoice(db, user, "PI", date, t["mill_id"], t["godown_id"], [(p["item_id"], p["_bags"], (_per_bag(p["_net"], p["_w"]) if p["open"] else int(p["_net"] * p["_w"] // 50)), p["_amt"], p["_amt"]) for p in P], pa, jp, tid, t["number"], mcd)
        store_cost = store_val = store_frt = party_frt = 0
        for b in blocks:
            if b["_kg"] == 0: continue
            costs = [cost_of_row(r) for r in b["rows"]]
            if b["store"]:
                for r, cst in zip(b["rows"], costs):
                    frt = _amt(r["_kg"], c["_fr"])
                    I._move(db, r["item_id"], t["godown_id"], r["_bags"], cst + frt, date, "TRIP", tid, f"{t['number']} received by {t['receiver']}")
                    store_cost += cst; store_frt += frt
                continue
            frts = frt_shares(b, c["_fr"])                       # v18b: the freight to this party is part of this sale's cost
            cogs = sum(costs); due = (dt.date.fromisoformat(date) + dt.timedelta(days=b["credit_days"] or 0)).isoformat()
            js = acct.post(db, user, date, "SI", f"Trip {t['number']} sale ({b['rate_type']})", [{"party_id": b["party_id"], "debit": rs(b["_amt"]), "due_date": due}, {"account": "4100", "credit": rs(b["_amt"])},
                           {"account": "5100", "debit": rs(cogs)}, {"account": "1420", "credit": rs(cogs)}], commit=False, ref_type="trip", ref_id=tid)
            _insert_invoice(db, user, "SI", date, b["party_id"], t["godown_id"], [(r["item_id"], r["_bags"], (_per_bag(r["_net"], r["_w"]) if r["open"] else int(r["_net"] * r["_w"] / 50)), r["_amt"], cst + f) for r, cst, f in zip(b["rows"], costs, frts)], b["_amt"], js, tid, t["number"], b["credit_days"] or 0)
            party_frt += b["_frt"]
        J = []
        if store_cost: J += [{"account": "1410", "debit": rs(store_cost + store_frt)}, {"account": "1420", "credit": rs(store_cost)}]
        if party_frt: J.append({"account": "5100", "debit": rs(party_frt), "memo": FRT_MEMO})   # v18b: in the cost of the sales, not Freight expense
        if store_frt + party_frt: J.append({**vehicle, "credit": rs(store_frt + party_frt), "memo": f"Freight {t['number']}"})
        if J:
            jt = acct.post(db, user, date, "TRP", f"Trip {t['number']}: godown transfer and freight", J, commit=False, ref_type="trip", ref_id=tid)
            if store_frt + party_frt:
                db.execute("INSERT INTO freight(fdate,vehicle_id,trip_id,route,kg,amount,charge_to,journal_id,note,created_by) VALUES(?,?,?,?,?,?,?,?,?,?)",
                           (date, t["vehicle_id"], tid, f"{c['mill']} to parties and godown", int(Decimal(str(c["purchase_kg"])) * 1000), store_frt + party_frt, "trip", jt, t["number"], user))
        left = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id JOIN account a ON a.id=l.account_id WHERE a.code='1420' AND j.ref_type='trip' AND j.ref_id=?", (tid,)).fetchone()[0]
        if left != 0: raise ErpError(f"Internal check failed: trip stock not zero ({rs(left)}). Nothing was posted.")
        db.execute("UPDATE trip SET status='posted', posted_by=?, posted_at=? WHERE id=?", (user, dt.datetime.now().isoformat(timespec="minutes"), tid))
        audit(db, user, "trip.post", t["number"]); db.commit()
    except Exception:
        db.rollback(); raise
    return compute(db, tid)

def void_trip(db, user, tid):
    t = _trip(db, tid, draft=False)
    if t["status"] != "posted": raise ErpError("Only a posted trip can be voided")
    acct.check_open(db, t["tdate"])
    moves = db.execute("SELECT * FROM stock_move WHERE doc_type='TRIP' AND doc_id=?", (tid,)).fetchall()
    for m in moves:
        if I.on_hand(db, m["item_id"], m["godown_id"]) < m["qty"]: raise ErpError("Cannot void: goods from this trip have already been sold or moved from the godown")
    try:
        for j in db.execute("SELECT id FROM journal WHERE ref_type='trip' AND ref_id=? AND voided=0 AND reversal_of IS NULL", (tid,)).fetchall():
            lines = db.execute("SELECT * FROM journal_line WHERE journal_id=?", (j["id"],)).fetchall()
            acct.post(db, user, t["tdate"], "VOID", f"Void of trip {t['number']}", [{"account_id": l["account_id"], "debit": rs(l["credit"]), "credit": rs(l["debit"])} for l in lines], commit=False, reversal_of=j["id"])
            db.execute("UPDATE journal SET voided=1 WHERE id=?", (j["id"],))
        for m in moves: I._move(db, m["item_id"], m["godown_id"], -m["qty"], -m["value"], t["tdate"], "VOID", tid, "void " + t["number"])
        db.execute("UPDATE invoice SET status='void' WHERE trip_id=?", (tid,)); db.execute("UPDATE freight SET status='void' WHERE trip_id=?", (tid,))
        db.execute("UPDATE trip SET status='void' WHERE id=?", (tid,)); audit(db, user, "trip.void", t["number"]); db.commit()
    except Exception:
        db.rollback(); raise

def list_trips(db, status=None):
    q, a = "SELECT t.*, v.name vn, m.name mn FROM trip t LEFT JOIN party v ON v.id=t.vehicle_id LEFT JOIN party m ON m.id=t.mill_id WHERE 1=1", []
    if status: q += " AND t.status=?"; a.append(status)
    out = []
    for t in db.execute(q + " ORDER BY t.tdate DESC, t.id DESC LIMIT 200", a).fetchall():
        c = compute(db, t["id"])
        out.append({"id": t["id"], "number": t["number"], "date": t["tdate"], "vehicle": t["vn"], "mill": t["mn"], "status": t["status"], "purchase_kg": c["purchase_kg"],
                    "balance_kg": c["balance_kg"], "net_profit": c["net_profit"], "freight": c["freight_total"]})
    return out

def public(c):
    return {k: v for k, v in c.items() if not k.startswith("_")}
