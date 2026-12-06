"""v17pw9: the party ledger shows the vehicle of each bill (Manesh, 04-11-2026: "mill trip wali entry party ledger mein vehicle
number show nahi ho rahi"): a mill trip's bills -> the trip's vehicle (our vehicle, or the customer's own vehicle with its
number); a godown sale bill -> the delivery vehicle of its fare; a bill with a vehicle number of its own -> that number.
It is added at the end of the line's narration on the ledger / statement screens (and so on their print, PDF and Excel).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import functools
import sys
import traceback

_G = {}
OWN = "PARTY'S OWN VEHICLE"


def _cols(db, t):
    try:
        return {r[1] for r in db.execute("PRAGMA table_info(%s)" % t)}
    except Exception:
        return set()


def vehicles(db, jids):
    """journal id -> text such as 'VEHICLE NO 0595' or 'Customer's own vehicle (LES-1234)'."""
    jids = sorted({int(j) for j in jids if j})
    out = {}
    if not jids:
        return out
    tc, ic = _cols(db, "trip"), _cols(db, "invoice")
    for k in range(0, len(jids), 400):
        part = jids[k:k + 400]
        q = ",".join("?" * len(part))
        if "trip_id" in ic and tc:
            vno = "t.vehicle_no" if "vehicle_no" in tc else "''"
            for r in db.execute("SELECT i.journal_id, p.name, " + vno + " FROM invoice i JOIN trip t ON t.id=i.trip_id LEFT JOIN party p ON p.id=t.vehicle_id "
                                "WHERE i.journal_id IN (" + q + ")", part):
                name, no = (r[1] or "").strip(), (r[2] or "").strip()
                if name.upper() == OWN:
                    out[r[0]] = "Customer's own vehicle" + (" (%s)" % no if no else "")
                elif name or no:
                    out[r[0]] = (name + (" (%s)" % no if no else "")).strip()
        if "invoice_id" in _cols(db, "freight"):
            for r in db.execute("SELECT i.journal_id, p.name FROM freight f JOIN invoice i ON i.id=f.invoice_id JOIN party p ON p.id=f.vehicle_id "
                                "WHERE f.status='posted' AND i.journal_id IN (" + q + ")", part):
                out.setdefault(r[0], r[1])
        if "vehicle_no" in ic:
            for r in db.execute("SELECT journal_id, vehicle_no FROM invoice WHERE COALESCE(vehicle_no,'')<>'' AND journal_id IN (" + q + ")", part):
                out.setdefault(r[0], r[1])
    return out


def _wrap(fn):
    @functools.wraps(fn)
    def ledger(ctx):
        res = fn(ctx)
        try:
            rows = res.get("rows") if isinstance(res, dict) else None
            if rows:
                v = vehicles(_G["g"]["DB"], [r.get("journal_id") for r in rows if isinstance(r, dict)])
                for r in rows:
                    t = v.get(r.get("journal_id")) if isinstance(r, dict) else None
                    if t and ("Vehicle: " + t) not in str(r.get("narration") or ""):
                        r["vehicle"] = t
                        r["narration"] = (str(r.get("narration") or "") + " | Gaadi: " + t).lstrip(" |")
        except Exception:
            sys.stderr.write("v17pw9 ledger vehicle: " + traceback.format_exc())
        return res
    ledger._v17pw9 = True
    return ledger


def install(g):
    if g.get("_v17pw9_ledgerveh"):
        return
    g["_v17pw9_ledgerveh"] = True
    _G["g"] = g
    R = g["ROUTES"]
    for i, rt in enumerate(R):
        if (isinstance(rt, tuple) and rt[0] == "GET" and hasattr(rt[1], "pattern") and rt[1].pattern == "^/api/ledger$"
                and not getattr(rt[3], "_v17pw9", False)):
            R[i] = (rt[0], rt[1], rt[2], _wrap(rt[3])) + tuple(rt[4:])
