"""v13j: freight paid to the driver for a delivered-rate ("pohnch") purchase.
The rate on the vendor's bill already includes the freight, so the freight belongs to the vendor. When we pay the driver at
unloading, that money is paid for the vendor: it is saved as a payment to the vendor against this same purchase bill
(the vendor's balance goes down by it), never as our freight expense, and the stock cost stays the bill's rate.
On the purchase invoice: "Freight paid to driver" + the cash / bank it was paid from (+ bilty / vehicle number).
Voiding the bill voids this payment too.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import re
import sys

from .db import ErpError, to_paisa, rs, audit

_G = {}


def _db():                                  # the server's DB at this moment (a trial run before approval swaps in a no-commit one)
    return _G["g"]["DB"]


def ensure(db):
    db.execute("CREATE TABLE IF NOT EXISTS drv_fare(id INTEGER PRIMARY KEY, invoice_id INT UNIQUE, journal_id INT, amount INT, cash_account TEXT, "
               "note TEXT DEFAULT '', created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    db.commit()


def _cash(db, code):
    code = str(code or "").strip()
    a = db.execute("SELECT * FROM account WHERE code=? AND is_group=0 AND COALESCE(active,1)=1", (code,)).fetchone()
    if not a or a["type"] != "asset" or not (code == "1100" or code.startswith("12")):
        raise ErpError("Choose the cash / bank the freight was paid to the driver from")
    return a


def check(db, b):
    """The freight fields of a purchase bill, checked before the bill is saved. Returns (paisa, cash code, note) or None."""
    amt = to_paisa(b.get("driver_fare") or 0)
    if amt <= 0:
        if amt < 0:
            raise ErpError("Freight paid to driver cannot be below zero")
        return None
    if b.get("type") != "PI":
        raise ErpError("Freight paid to driver goes on a purchase invoice only")
    if not b.get("party_id"):
        raise ErpError("Choose the vendor")
    a = _cash(db, b.get("driver_fare_from") or "1100")
    est = 0
    for l in b.get("lines") or []:
        try:
            est += to_paisa(l.get("qty") or 0) * to_paisa(l.get("rate") or 0) // 100
        except Exception:
            pass
    if est and amt > est:
        raise ErpError(f"Freight paid to driver (Rs {rs(amt):,.2f}) is more than the whole bill (Rs {rs(est):,.2f})")
    note = re.sub(r"\s+", " ", str(b.get("driver_fare_note") or "")).strip()[:60]
    return amt, a["code"], note


def pay(db, user, inv_id, amt, cash_code, note=""):
    """The payment to the vendor for the freight, put against this bill. Returns {vno, amount, left}."""
    from . import acct, bills as BL
    inv = db.execute("SELECT * FROM invoice WHERE id=?", (int(inv_id),)).fetchone()
    if not inv or inv["doc_type"] != "PI" or inv["status"] != "posted":
        raise ErpError("The purchase bill is not there")
    if db.execute("SELECT 1 FROM drv_fare WHERE invoice_id=?", (inv["id"],)).fetchone():
        raise ErpError(f"The freight of {inv['number']} is already entered")
    p = BL._party(db, inv["party_id"])
    open_, _ = BL.open_items(db, p, None)
    mine = sorted([x for x in open_ if x.get("invoice") == inv["number"] and x["open"] > 0], key=lambda x: (x.get("due_date") or "", x["line_id"]))
    left, allocs = amt, []
    for x in mine:
        if left <= 0:
            break
        a = min(left, x["open"])
        allocs.append({"bill_line_id": x["line_id"], "amount": rs(a)}); left -= a
    veh = inv["vehicle_no"] if "vehicle_no" in inv.keys() and inv["vehicle_no"] else ""
    nar = (f"Freight paid to driver for {inv['number']} (delivered rate, on {p['name']}'s account)"
           + (f" - {note}" if note else "") + (f" - vehicle {veh}" if veh and veh not in note else ""))
    jid = acct.payment(db, user, inv["doc_date"], p["id"], rs(amt), cash_code, nar, allocs)
    db.execute("INSERT INTO drv_fare(invoice_id, journal_id, amount, cash_account, note, created_by) VALUES(?,?,?,?,?,?)",
               (inv["id"], jid, amt, cash_code, note, user))
    audit(db, user, "purchase.driver_fare", f"{inv['number']} Rs {rs(amt):,.2f} paid to the driver for {p['name']}")
    db.commit()
    vno = db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()[0]
    after, _ = BL.open_items(db, p, None)
    still = sum(x["open"] for x in after if x.get("invoice") == inv["number"])
    return {"vno": vno, "amount": rs(amt), "left": rs(still), "journal_id": jid}


def _inv_wrap(fn):
    def w(ctx):
        b = ctx.get("body") or {}
        f = check(_db(), b) if b.get("type") == "PI" else None
        res = fn(ctx)
        if f and isinstance(res, dict) and res.get("id") and not res.get("pending"):
            u = ctx["user"]["username"] if isinstance(ctx.get("user"), dict) else str(ctx.get("user") or "")
            try:
                res["driver_fare"] = pay(_db(), u, res["id"], f[0], f[1], f[2])
            except Exception as e:                                    # the bill is saved: say clearly what is still to do
                try:
                    _db().rollback()
                except Exception:
                    pass
                res["warnings"] = list(res.get("warnings") or []) + [
                    f"The bill is saved, but the freight paid to the driver was not: {e}. Enter it in Accounts > Payment, against this bill."]
        return res
    for k, v in getattr(fn, "__dict__", {}).items():                 # keep the marks other modules look for
        try:
            setattr(w, k, v)
        except Exception:
            pass
    w._v13j = True
    return w


def _void_wrap(orig):
    def void_invoice(db, user, invoice_id):
        r = orig(db, user, invoice_id)
        f = db.execute("SELECT d.journal_id FROM drv_fare d JOIN journal j ON j.id=d.journal_id WHERE d.invoice_id=? AND j.voided=0",
                       (int(invoice_id),)).fetchone()
        if f:
            from . import acct
            acct.void(db, user, f[0])
            audit(db, user, "purchase.driver_fare.void", f"with bill {invoice_id}")
            db.commit()
        return r
    void_invoice._v13j = True
    for k in ("_v11g", "_v11k"):
        if getattr(orig, k, False):
            setattr(void_invoice, k, True)
    return void_invoice


def _wrap(g, method, pattern, make):
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if mt == method and rx.pattern == "^" + pattern + "$":
            R[i] = (mt, rx, perm, make(fn), appr, lab)
            return True
    sys.stderr.write("v13j: route not found %s %s\n" % (method, pattern))
    return False


def get_wrap(orig):
    """The bill (screen / print) tells the freight paid to the driver."""
    def get_invoice(db, invoice_id, *a, **k):
        r = orig(db, invoice_id, *a, **k)
        try:
            f = db.execute("SELECT d.amount, d.note, j.vno FROM drv_fare d JOIN journal j ON j.id=d.journal_id WHERE d.invoice_id=? AND j.voided=0",
                           (int(invoice_id),)).fetchone()
            if f and isinstance(r, dict):
                r["driver_fare"] = {"amount": rs(f["amount"]), "note": f["note"], "vno": f["vno"]}
        except Exception:
            pass
        return r
    return get_invoice


def install(g):
    if g.get("_v13j_drv"):
        return
    _G["g"] = g
    ensure(g["DB"])
    _wrap(g, "POST", "/api/invoices", _inv_wrap)
    from . import inventory as I
    if not getattr(I.void_invoice, "_v13j", False):
        I.void_invoice = _void_wrap(I.void_invoice)
    I.get_invoice = get_wrap(I.get_invoice)
    g["_v13j_drv"] = True
