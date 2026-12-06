"""v18b: Mill Direct Trip freight on goods sent straight from the mill to a party is part of that sale's cost.

Before v18b a posted trip put this freight in Freight and Transport expense (5200) and the party's sale bill carried only the
mill cost, so each trip bill's profit looked higher than it was. Now (trip.py v18b) it goes to Cost of Goods Sold (5100) and
into the cost of each line of the party's bill (spread by weight).

fix_trip() moves a trip posted the old way to the new way, in place: the trip's freight line moves from 5200 to 5100 and the
freight is added to the cost of its sale bill lines. Bill numbers, voucher numbers, amounts and party balances do not change.
The shop server may still post trips the old way until its code is updated; the bot's regular check (every 10 minutes) moves
those too once they reach this computer. Only the admin / owner can run it by hand: GET /api/tripfrt (what would change),
POST /api/tripfrt (do it)."""
import sys
import time

from .db import rs, audit
from . import trip as TP

_G = {"last": 0.0}
EVERY = 600                                   # seconds between automatic runs


def _acc(db, code):
    r = db.execute("SELECT id FROM account WHERE code=?", (code,)).fetchone()
    return r[0] if r else None


def _old_trips(db):
    """Posted trips that still have a live freight line in 5200."""
    a52 = _acc(db, "5200")
    if not a52:
        return []
    return [r[0] for r in db.execute(
        "SELECT DISTINCT j.ref_id FROM journal j JOIN journal_line l ON l.journal_id=j.id "
        "WHERE j.ref_type='trip' AND j.vtype='TRP' AND j.voided=0 AND l.account_id=? ORDER BY j.ref_id", (a52,))]


def plan_trip(db, tid):
    """What fix_trip would change for one trip. status: todo / done / check (with why)."""
    t = db.execute("SELECT * FROM trip WHERE id=?", (tid,)).fetchone()
    if not t:
        return {"trip_id": tid, "status": "check", "why": "trip not found"}
    out = {"trip_id": tid, "number": t["number"], "date": t["tdate"]}
    if t["status"] != "posted":
        return {**out, "status": "check", "why": "trip is " + str(t["status"])}
    a52 = _acc(db, "5200")
    jl = db.execute("SELECT l.id, l.debit, l.credit, l.journal_id FROM journal_line l JOIN journal j ON j.id=l.journal_id "
                    "WHERE j.ref_type='trip' AND j.ref_id=? AND j.vtype='TRP' AND j.voided=0 AND l.account_id=?", (tid, a52)).fetchall()
    if not jl:
        return {**out, "status": "done"}
    if len(jl) != 1:
        return {**out, "status": "check", "why": "more than one freight expense line"}
    line = jl[0]
    c = TP.compute(db, tid)
    pblocks = [b for b in c["_blocks"] if not b["store"] and b["_kg"] != 0]
    party_frt = sum(b["_frt"] for b in pblocks)
    have = line["debit"] - line["credit"]
    if have != party_frt:
        return {**out, "status": "check", "why": f"freight line {rs(have):,.2f} is not the trip's party freight {rs(party_frt):,.2f}"}
    invs = db.execute("SELECT id, number, party_id, total FROM invoice WHERE trip_id=? AND doc_type='SI' AND status='posted' ORDER BY id", (tid,)).fetchall()
    if len(invs) != len(pblocks):
        return {**out, "status": "check", "why": f"{len(invs)} sale bills for {len(pblocks)} parties"}
    lines, bills = [], []
    for b, inv in zip(pblocks, invs):
        if inv["party_id"] != b["party_id"] or inv["total"] != b["_amt"]:
            return {**out, "status": "check", "why": f"bill {inv['number']} does not match its party on the trip"}
        il = db.execute("SELECT id, item_id, qty, amount, cost FROM invoice_line WHERE invoice_id=? ORDER BY id", (inv["id"],)).fetchall()
        if len(il) != len(b["rows"]):
            return {**out, "status": "check", "why": f"bill {inv['number']} lines differ from the trip"}
        shares = TP.frt_shares(b, c["_fr"])
        for l, r, f in zip(il, b["rows"], shares):
            if l["item_id"] != r["item_id"] or l["qty"] != r["_bags"] or l["amount"] != r["_amt"]:
                return {**out, "status": "check", "why": f"bill {inv['number']} lines differ from the trip"}
            if f:
                lines.append((l["id"], f))
        if b["_frt"]:
            bills.append({"bill": inv["number"], "freight": rs(b["_frt"])})
    if sum(f for _, f in lines) != party_frt:
        return {**out, "status": "check", "why": "freight split does not add up"}
    return {**out, "status": "todo", "freight": rs(party_frt), "bills": bills, "_line": line["id"], "_lines": lines}


def fix_trip(db, user, tid, commit=True):
    p = plan_trip(db, tid)
    if p["status"] != "todo":
        return p
    try:
        db.execute("UPDATE journal_line SET account_id=?, memo=? WHERE id=?", (_acc(db, "5100"), TP.FRT_MEMO, p["_line"]))
        for lid, add in p["_lines"]:
            db.execute("UPDATE invoice_line SET cost=COALESCE(cost,0)+? WHERE id=?", (add, lid))
        audit(db, user, "trip.frtfix", f"{p['number']}: freight {p['freight']:,.2f} moved from Freight expense into the sale bills' cost")
        if commit:
            db.commit()
    except Exception:
        db.rollback()
        raise
    p["status"] = "fixed"
    return p


def _public(p):
    return {k: v for k, v in p.items() if not k.startswith("_")}


def preview(db):
    rows = [_public(plan_trip(db, tid)) for tid in _old_trips(db)]
    return {"trips": rows, "todo": sum(1 for r in rows if r["status"] == "todo"),
            "freight": round(sum(r.get("freight", 0) for r in rows if r["status"] == "todo"), 2),
            "check": [r for r in rows if r["status"] == "check"]}


def run_all(db, user):
    done, check, total = [], [], 0
    for tid in _old_trips(db):
        p = fix_trip(db, user, tid)
        if p["status"] == "fixed":
            done.append(p["number"]); total += p["freight"]
        elif p["status"] == "check":
            check.append(_public(p))
    return {"fixed": len(done), "trips": done, "freight": round(total, 2), "check": check}


def _auto(db):
    now = time.time()
    if now - _G["last"] < EVERY:
        return
    _G["last"] = now
    try:
        r = run_all(db, "system")
        if r["fixed"]:
            sys.stderr.write("v18b trip freight moved to sale cost: %s\n" % ", ".join(r["trips"]))
    except Exception as e:
        sys.stderr.write("v18b trip freight auto-fix failed: %r\n" % (e,))


def install(g):
    if g.get("_v18b_tripfrt"):
        return
    db = g["DB"]
    r = g["route"]

    def api_preview(ctx):
        return preview(db)

    def api_apply(ctx):
        return run_all(db, ctx["user"]["username"])

    r("GET", "/api/tripfrt", "users")(api_preview)
    r("POST", "/api/tripfrt", "users")(api_apply)
    try:                                               # the bot's regular check also moves trips the shop posted the old way
        from . import auditbot as AB
        if not getattr(AB.tick, "_v18b", False):
            orig = AB.tick

            def tick(db_, *a, **k):
                out = orig(db_, *a, **k)
                _auto(db_)
                return out
            tick._v18b = True
            AB.tick = tick
    except Exception:
        sys.stderr.write("v18b: bot hook not set (trip freight will be moved only by hand)\n")
    g["_v18b_tripfrt"] = True
