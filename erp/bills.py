"""Bill-wise settlement of party accounts.

A "bill" is a party ledger line on the side the party owes (customer: debit, supplier / vehicle: credit).
A "settlement" is a line on the other side (receipt, payment, return, discount, journal).

How a settlement is matched to bills, in this order:
  1. Amounts the user chose bill by bill when entering the receipt / payment (table allocation).
  2. Cash paid on the bill itself (same voucher as the bill).
  3. A sale return or purchase return is matched to the original invoice it was made against.
  4. Whatever is still not matched goes to the oldest open bills first.
Voided entries and their reversals are left out completely (they cancel each other).
"""
import datetime as dt
from .db import ErpError, to_paisa, rs, audit

BILL_SIDE = {"customer": "debit"}          # suppliers and vehicles: credit


def _side(kind):
    return BILL_SIDE.get(kind, "credit")


def _party(db, party_id):
    p = db.execute("SELECT * FROM party WHERE id=?", (int(party_id),)).fetchone()
    if not p: raise ErpError("Party not found")
    return p


def open_items(db, party, as_of=None, exclude_journal=None):
    """Returns (bills, advance). bills: list of dicts with paisa amounts, oldest first."""
    if not hasattr(party, "keys"): party = _party(db, party)
    side = _side(party["kind"])
    q = ("SELECT l.id, l.journal_id, l.debit, l.credit, l.due_date, l.memo, j.vdate, j.vno, j.vtype, j.narration, j.ref_type, j.ref_id, "
         "i.number inv_no, i.id inv_id FROM journal_line l JOIN journal j ON j.id=l.journal_id LEFT JOIN invoice i ON i.journal_id=j.id "
         "WHERE l.account_id=? AND j.voided=0 AND j.reversal_of IS NULL" + (" AND j.vdate<=?" if as_of else "") +
         (" AND j.id<>?" if exclude_journal else "") + " ORDER BY j.vdate, j.id, l.id")
    args = [party["account_id"]] + ([as_of] if as_of else []) + ([exclude_journal] if exclude_journal else [])
    bills, by_id, settle = [], {}, {}          # settle: journal_id -> remaining amount not matched yet
    bills_of_journal = {}                      # v12h: one sale bill can have parts with different due dates
    for l in db.execute(q, args).fetchall():
        amt, opp = (l["debit"], l["credit"]) if side == "debit" else (l["credit"], l["debit"])
        if amt:
            due = l["due_date"] or (dt.date.fromisoformat(l["vdate"]) + dt.timedelta(days=party["credit_days"] or 0)).isoformat()
            b = {"line_id": l["id"], "journal_id": l["journal_id"], "vno": l["vno"], "vtype": l["vtype"], "invoice": l["inv_no"] or "",
                 "invoice_id": l["inv_id"], "date": l["vdate"], "due_date": due, "narration": l["narration"], "amount": amt, "open": amt, "memo": l["memo"] or ""}
            bills.append(b); by_id[l["id"]] = b; bills_of_journal.setdefault(l["journal_id"], []).append(b)
        if opp:
            s = settle.setdefault(l["journal_id"], {"amt": 0, "ref_type": l["ref_type"], "ref_id": l["ref_id"], "vtype": l["vtype"]})
            s["amt"] += opp

    def use(b, s, want=None):
        v = min(b["open"], s["amt"], want if want is not None else b["open"])
        if v > 0: b["open"] -= v; s["amt"] -= v

    # 1. chosen by the user
    if settle and by_id:
        ph = ",".join("?" * len(settle))
        for a in db.execute(f"SELECT journal_id, bill_line_id, amount FROM allocation WHERE journal_id IN ({ph}) ORDER BY id", list(settle)).fetchall():
            b = by_id.get(a["bill_line_id"])
            if b: use(b, settle[a["journal_id"]], a["amount"])
    def parts(jid):
        return sorted(bills_of_journal.get(jid, []), key=lambda b: (b["due_date"], b["line_id"]))
    # 2. paid on the bill itself (a bill in parts: the part due first is paid first)
    for jid, s in settle.items():
        if s["amt"] and jid in bills_of_journal:
            for b in parts(jid): use(b, s)
    # 3. returns against their original invoice (a bill in parts: first the part of the returned items)
    for jid, s in settle.items():
        if s["amt"] and s["ref_type"] == "invoice" and s["vtype"] in ("SR", "PR"):
            r = db.execute("SELECT o.journal_id, o.id, o.doc_date FROM invoice i JOIN invoice o ON o.id=i.ref_invoice_id WHERE i.id=?", (s["ref_id"],)).fetchone()
            if r and r[0] in bills_of_journal:
                ps = parts(r[0])
                if len(ps) > 1:
                    for due, amt in _return_parts(db, s["ref_id"], r[1], r[2]):
                        for b in ps:
                            if b["due_date"] == due: use(b, s, amt)
                for b in ps: use(b, s)
    # 4. the rest, oldest bill first
    pool = sum(s["amt"] for s in settle.values())
    for b in bills:
        if pool <= 0: break
        v = min(b["open"], pool); b["open"] -= v; pool -= v
    return bills, pool


def _return_parts(db, ret_id, orig_id, orig_date):
    """v12h: [(due date of the original part, amount returned)] for a return against a bill whose items had different credit days."""
    days = {}
    for r in db.execute("SELECT item_id, credit_days FROM invoice_line WHERE invoice_id=? ORDER BY id", (orig_id,)):
        if r[1] is not None and r[0] not in days: days[r[0]] = r[1]
    out = {}
    for r in db.execute("SELECT item_id, SUM(net) FROM invoice_line WHERE invoice_id=? GROUP BY item_id", (ret_id,)):
        if r[0] in days:
            due = (dt.date.fromisoformat(orig_date) + dt.timedelta(days=days[r[0]])).isoformat()
            out[due] = out.get(due, 0) + (r[1] or 0)
    return sorted(out.items())


def open_bills(db, party_id, as_of=None):
    p = _party(db, party_id)
    as_of = as_of or dt.date.today().isoformat()
    asd = dt.date.fromisoformat(as_of)
    bills, adv = open_items(db, p, as_of)
    out = [{"bill_line_id": b["line_id"], "vno": b["vno"], "invoice": b["invoice"], "date": b["date"], "due_date": b["due_date"],
            "narration": b["narration"] + (" (" + b["memo"] + ")" if b.get("memo") else ""), "amount": rs(b["amount"]), "open": rs(b["open"]), "part": b.get("memo") or "",
            "days_late": max((asd - dt.date.fromisoformat(b["due_date"])).days, 0)} for b in bills if b["open"]]
    return {"party_id": p["id"], "party": p["name"], "kind": p["kind"], "side": _side(p["kind"]), "bills": out, "advance": rs(adv),
            "total_open": rs(sum(b["open"] for b in bills))}


def allocate(db, user, journal_id, party_id, allocations, direction):
    """Save the user's bill-by-bill choice for one receipt / payment (journal not yet committed).
    direction: 'in' = money came from the party (settles customer bills), 'out' = money paid to the party."""
    allocations = [a for a in (allocations or []) if to_paisa(a.get("amount")) > 0]
    if not allocations: return
    p = _party(db, party_id)
    if (direction == "in") != (_side(p["kind"]) == "debit"):
        raise ErpError("Bills can be chosen only for money received from a customer or money paid to a supplier or vehicle")
    total = db.execute("SELECT COALESCE(SUM(debit+credit),0) FROM journal_line WHERE journal_id=? AND account_id=?", (journal_id, p["account_id"])).fetchone()[0]
    bills, _ = open_items(db, p, None, exclude_journal=journal_id)
    by_id = {b["line_id"]: b for b in bills}
    seen, used = set(), 0
    for a in allocations:
        lid = int(a.get("bill_line_id") or 0); amt = to_paisa(a.get("amount"))
        b = by_id.get(lid)
        if not b: raise ErpError("A chosen bill does not belong to this party or is already fully paid")
        if lid in seen: raise ErpError("The same bill is chosen twice")
        seen.add(lid)
        if amt > b["open"]: raise ErpError(f"Bill {b['invoice'] or b['vno']} has only {rs(b['open']):,.2f} open, but {rs(amt):,.2f} was put against it")
        used += amt
        db.execute("INSERT INTO allocation(journal_id,bill_line_id,amount,created_by) VALUES(?,?,?,?)", (journal_id, lid, amt, user))
    if used > total: raise ErpError(f"Amounts put against bills ({rs(used):,.2f}) are more than the payment ({rs(total):,.2f})")
    audit(db, user, "allocation", f"journal {journal_id}: {rs(used):,.2f} on {len(seen)} bills")


def allocations_of(db, journal_id):
    return [{"bill_line_id": r["bill_line_id"], "amount": rs(r["amount"]), "vno": r["vno"], "invoice": r["number"] or ""}
            for r in db.execute("SELECT a.bill_line_id, a.amount, j.vno, i.number FROM allocation a JOIN journal_line l ON l.id=a.bill_line_id "
                                "JOIN journal j ON j.id=l.journal_id LEFT JOIN invoice i ON i.journal_id=j.id WHERE a.journal_id=? ORDER BY a.id", (journal_id,))]
