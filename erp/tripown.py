"""v15y: mill direct trip with the customer's own vehicle; the trips list with customers and totals.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

- Vehicle "Party ki apni gaadi": the customer's own vehicle lifts the goods at the mill. It is a vehicle party named
  PARTY KI APNI GAADI with trip freight 0, made the first time it is chosen, so the trip has no freight and nothing goes to any
  vehicle ledger. Its number (e.g. LES-1234) is kept on the trip (trip.vehicle_no) and shown on the trip and in the list.
- Trips list: customer(s) of each trip, sale, weight, sold / left on the truck, transport and net profit, with totals; filter by
  status and dates.
- Change the vehicle of a trip (wrong vehicle chosen). A draft just takes the new vehicle and its freight rate. A posted trip:
  its freight entry is voided and posted again on the trip's date with the new vehicle, so the freight leaves the wrong vehicle's
  ledger and goes to the right one; bills, stock and amounts stay as they are. Only when both vehicles have the same trip freight
  per 50 kg (else the amounts would change: void the trip and make it again), and not when a payment to the vehicle is already
  set against this freight. A trip with no freight (mill delivered) just takes the new vehicle.
- v15z: a posted trip can be opened again for editing. Every entry of the trip (mill purchase bill, party sale bills, godown
  stock, freight) is reversed on the trip's date, the trip goes back to draft with all its rows, it is changed and posted
  again (new bill numbers). Not when a payment is already set against one of its bills, a return was made against one of
  its bills, or its godown goods are already sold / moved. A reopened trip that is not wanted any more is cancelled (void).
- v15z: a party may be sold below the mill cost (loss). It no longer stops the trip: it shows as a warning on the block and
  the trip, and the profit shows the loss."""
import datetime as dt

from .db import ErpError, rs, qn, audit

_G = {}
OWN_NAME = "PARTY KI APNI GAADI"


def _db():
    return _G["g"]["DB"]                    # the server's DB now (an approval's trial run puts a no-commit DB there)


def ensure(db):
    cols = [r[1] for r in db.execute("PRAGMA table_info(trip)")]
    if "vehicle_no" not in cols:
        db.execute("ALTER TABLE trip ADD COLUMN vehicle_no TEXT DEFAULT ''")
        db.commit()


def own_party(db, user="admin", create=False):
    r = db.execute("SELECT id FROM party WHERE kind='transporter' AND lower(name)=lower(?)", (OWN_NAME,)).fetchone()
    if r:
        pid = r[0]
    elif create:
        from . import acct as A
        pid = A.create_party(db, user, OWN_NAME, "transporter")
    else:
        return None
    if not db.execute("SELECT 1 FROM vehicle_trip_fare WHERE vehicle_id=? AND rate50=0", (pid,)).fetchone():
        db.execute("INSERT OR REPLACE INTO vehicle_trip_fare(vehicle_id,rate50,updated_by,updated_at) VALUES(?,0,?,CURRENT_TIMESTAMP)", (pid, user))
        db.commit()
    return pid


def _vehicle_in(db, user, b):
    v = b.get("vehicle_id")
    if str(v) == "own":
        b["vehicle_id"] = own_party(db, user, create=True)
    elif v not in (None, "") and own_party(db) and str(v) == str(own_party(db)):
        own_party(db, user)                                   # keeps its freight at 0
    return b


def _set_no(db, tid, b):
    if "vehicle_no" in b:
        no = _clean_no(b.get("vehicle_no"))
        db.execute("UPDATE trip SET vehicle_no=? WHERE id=?", (no, int(tid)))
        db.commit()


def _create_wrap(fn):
    def w(ctx):
        b = dict(ctx.get("body") or {})
        _vehicle_in(_db(), ctx["user"]["username"], b)
        ctx = dict(ctx, body=b)
        res = fn(ctx)
        if isinstance(res, dict) and res.get("id"):
            _set_no(_db(), res["id"], b)
        return res
    w._v15y = True
    return w


def _purchase_wrap(fn):
    def w(ctx):
        b = dict(ctx.get("body") or {})
        _vehicle_in(_db(), ctx["user"]["username"], b)
        _set_no(_db(), int(ctx["m"].group(1)), b)
        return fn(dict(ctx, body=b))
    w._v15y = True
    return w


LOSS = " is below cost "


def _loss_to_warning(c):
    """Below-cost rows stop nothing any more: they move from the block errors and the trip reasons to warnings."""
    warn = []
    for key in ("blocks", "_blocks"):                     # the public blocks first: both share the same error lists
        for b in c.get(key) or []:
            errs = b.get("errors") or []
            w = [e for e in errs if LOSS in e]
            if w:
                errs[:] = [e for e in errs if LOSS not in e]
                b["warnings"] = w
                if key == "blocks":
                    warn += ["%s: %s" % (b.get("party") or "", x) for x in w]
    if warn:
        c["reasons"] = [r for r in c.get("reasons") or [] if LOSS not in r]
        c["can_post"] = not c["reasons"]
        c["loss_warnings"] = warn
    return c


def _compute_wrap(orig):
    def compute(db, tid):
        c = _loss_to_warning(orig(db, tid))
        try:
            r = db.execute("SELECT vehicle_no FROM trip WHERE id=?", (int(tid),)).fetchone()
            c["vehicle_no"] = (r[0] if r else "") or ""
            op = own_party(db)
            c["own_vehicle_id"] = op
            c["own_vehicle"] = bool(op and c.get("vehicle_id") == op)
            c["reopened"] = bool(c.get("status") == "draft" and db.execute("SELECT 1 FROM invoice WHERE trip_id=? LIMIT 1", (int(tid),)).fetchone())
        except Exception:
            pass
        return c
    compute._v15y = True
    return compute


def _clean_no(v):
    return " ".join(str(v or "").upper().split())[:30]


def change_vehicle(db, user, tid, vehicle_id, vehicle_no=None):
    from . import acct as A
    from .ext11 import trip_rate
    tid = int(tid)
    t = db.execute("SELECT * FROM trip WHERE id=?", (tid,)).fetchone()
    if not t:
        raise ErpError("Trip not found")
    if t["status"] not in ("draft", "posted"):
        raise ErpError("Trip %s is %s" % (t["number"], t["status"]))
    b = _vehicle_in(db, user, {"vehicle_id": vehicle_id})
    v = db.execute("SELECT id, name FROM party WHERE id=? AND kind='transporter'", (int(b.get("vehicle_id") or 0),)).fetchone()
    if not v:
        raise ErpError("Choose the vehicle (Transport > Vehicles)")
    old = db.execute("SELECT id, name FROM party WHERE id=?", (t["vehicle_id"],)).fetchone()
    old_name = old["name"] if old else "-"
    cur_no = (t["vehicle_no"] if "vehicle_no" in t.keys() else "") or ""
    no = cur_no if vehicle_no is None else _clean_no(vehicle_no)
    if v["id"] == t["vehicle_id"] and no == cur_no:
        raise ErpError("This trip already has %s" % v["name"])
    rate = trip_rate(db, v["id"])
    if rate is None:
        raise ErpError("Trip freight for %s is not set. Set it in Transport > Vehicle fares." % v["name"])
    res = {"ok": True, "trip": t["number"], "from": old_name, "to": v["name"], "vehicle_no": no, "journal": "", "void": ""}
    try:
        if v["id"] != t["vehicle_id"] and t["status"] == "posted":
            fr = db.execute("SELECT * FROM freight WHERE trip_id=? AND COALESCE(status,'posted')='posted' ORDER BY id", (tid,)).fetchall()
            if fr and rate != t["freight50"]:
                raise ErpError("Trip freight of %s is Rs %s per 50 kg, this trip was posted at Rs %s with %s. On a posted trip the vehicle "
                               "can be changed only when the freight is the same; else void the trip and make it again."
                               % (v["name"], format(rs(rate), ",.2f"), format(rs(t["freight50"]), ",.2f"), old_name))
            old_acc = A.party_account_id(db, t["vehicle_id"])
            new_acc = A.party_account_id(db, v["id"])
            for f in fr:
                j = db.execute("SELECT * FROM journal WHERE id=?", (f["journal_id"],)).fetchone()
                if not j or j["voided"]:
                    raise ErpError("The freight entry of this trip is not found or is voided")
                lines = db.execute("SELECT * FROM journal_line WHERE journal_id=? ORDER BY id", (j["id"],)).fetchall()
                vl = [l["id"] for l in lines if l["account_id"] == old_acc]
                if not vl:
                    raise ErpError("The freight entry %s has no line for %s" % (j["vno"], old_name))
                if db.execute("SELECT 1 FROM allocation WHERE bill_line_id IN (%s)" % ",".join("?" * len(vl)), vl).fetchone():
                    raise ErpError("A payment to %s is already set against this trip's freight. Undo that payment's bill choice first." % old_name)
                A.check_open(db, j["vdate"])
                rev = [{"account_id": l["account_id"], "debit": rs(l["credit"]), "credit": rs(l["debit"]), "due_date": l["due_date"],
                        "memo": l["memo"] or ""} for l in lines]
                vid = A.post(db, user, j["vdate"], "VOID", "Void of %s (trip %s: vehicle %s changed to %s)" % (j["vno"], t["number"], old_name, v["name"]),
                             rev, commit=False, reversal_of=j["id"])
                db.execute("UPDATE journal SET voided=1 WHERE id=?", (j["id"],))
                new = [{"account_id": new_acc if l["account_id"] == old_acc else l["account_id"], "debit": rs(l["debit"]), "credit": rs(l["credit"]),
                        "due_date": l["due_date"], "memo": l["memo"] or ""} for l in lines]
                nid = A.post(db, user, j["vdate"], j["vtype"] or "TRP", (j["narration"] or "") + " [In place of %s: vehicle %s changed to %s]" % (j["vno"], old_name, v["name"]),
                             new, ref_type=j["ref_type"], ref_id=j["ref_id"], commit=False)
                db.execute("UPDATE freight SET vehicle_id=?, journal_id=? WHERE id=?", (v["id"], nid, f["id"]))
                res["void"] = db.execute("SELECT vno FROM journal WHERE id=?", (vid,)).fetchone()[0]
                res["journal"] = db.execute("SELECT vno FROM journal WHERE id=?", (nid,)).fetchone()[0]
                res["freight"] = rs(f["amount"])
            db.execute("UPDATE trip SET vehicle_id=? WHERE id=?", (v["id"], tid))
        elif v["id"] != t["vehicle_id"]:
            db.execute("UPDATE trip SET vehicle_id=?, freight50=? WHERE id=?", (v["id"], rate, tid))
        db.execute("UPDATE trip SET vehicle_no=? WHERE id=?", (no, tid))
        audit(db, user, "trip.vehicle", "%s: %s -> %s%s%s" % (t["number"], old_name, v["name"], (" (%s)" % no) if no else "",
                                                              (", freight %s -> %s" % (res["void"], res["journal"])) if res["journal"] else ""))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return res


def api_vehicle(ctx):
    b = ctx.get("body") or {}
    return change_vehicle(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), b.get("vehicle_id"), b.get("vehicle_no"))


def list_trips(db, status=None, frm=None, to=None):
    from . import trip as TP
    q, a = ("SELECT t.*, v.name vn, m.name mn FROM trip t LEFT JOIN party v ON v.id=t.vehicle_id LEFT JOIN party m ON m.id=t.mill_id WHERE 1=1", [])
    if status:
        q += " AND t.status=?"; a.append(status)
    if frm:
        q += " AND t.tdate>=?"; a.append(frm)
    if to:
        q += " AND t.tdate<=?"; a.append(to)
    out = []
    for t in db.execute(q + " ORDER BY t.tdate DESC, t.id DESC LIMIT 300", a).fetchall():
        c = TP.compute(db, t["id"])
        cust = [b["party"] for b in c.get("blocks", []) if not b.get("store") and b.get("party")]
        out.append({"id": t["id"], "number": t["number"], "date": t["tdate"], "status": t["status"], "vehicle": t["vn"] or "",
                    "vehicle_no": (t["vehicle_no"] if "vehicle_no" in t.keys() else "") or "", "own_vehicle": bool(c.get("own_vehicle")),
                    "mill": t["mn"] or "", "gatepass": (t["gatepass"] if "gatepass" in t.keys() else "") or "", "customers": cust, "customer": ", ".join(cust),
                    "purchase_kg": c["purchase_kg"], "sold_kg": c.get("party_kg", 0), "balance_kg": c["balance_kg"], "purchase_amount": c.get("purchase_amount", 0),
                    "sale": c.get("party_sales", 0), "godown_value": c.get("godown_value", 0), "freight": c["freight_total"], "net_profit": c["net_profit"],
                    "can_post": c.get("can_post"), "reasons": c.get("reasons", [])[:3]})
    return out


def api_list(ctx):
    q = ctx.get("q") or {}

    def g(k):
        v = q.get(k)
        return ((v[0] if isinstance(v, list) and v else v) or "").strip()
    st = g("status") or None
    if st and st not in ("draft", "posted", "void"):
        raise ErpError("Status must be draft, posted or void")
    d = lambda s: dt.date.fromisoformat(s).isoformat() if s else None
    try:
        return list_trips(_db(), st, d(g("from")), d(g("to")))
    except ValueError:
        raise ErpError("Dates must be like 2026-11-01")


def _stock_net(db, tid):
    """What the trip has put in the godowns now: its stock entries less what was taken back when it was opened for editing."""
    out = {}
    for r in db.execute("SELECT item_id, godown_id, COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move WHERE doc_id=? AND doc_type IN ('TRIP','TRIPR') "
                        "GROUP BY item_id, godown_id", (int(tid),)):
        if r[2] or r[3]:
            out[(r[0], r[1])] = (r[2], r[3])
    return out


def _check_free(db, t):
    """Nothing outside the trip leans on its entries."""
    from . import inventory as I
    tid = t["id"]
    jids = [r[0] for r in db.execute("SELECT id FROM journal WHERE ref_type='trip' AND ref_id=? AND voided=0 AND reversal_of IS NULL", (tid,))]
    if jids:
        q = ",".join("?" * len(jids))
        al = db.execute("SELECT j.vno FROM allocation a JOIN journal_line l ON l.id=a.bill_line_id JOIN journal j ON j.id=l.journal_id "
                        "WHERE l.journal_id IN (%s) LIMIT 1" % q, jids).fetchone()
        if al:
            raise ErpError("A payment is already set against %s of trip %s. Undo that payment's bill choice first." % (al[0], t["number"]))
    ids = [r[0] for r in db.execute("SELECT id FROM invoice WHERE trip_id=? AND status='posted'", (tid,))]
    if ids:
        q = ",".join("?" * len(ids))
        r = db.execute("SELECT number FROM invoice WHERE ref_invoice_id IN (%s) AND status='posted' LIMIT 1" % q, ids).fetchone()
        if r:
            raise ErpError("Return %s was made against a bill of trip %s. Void that return first." % (r[0], t["number"]))
    net = _stock_net(db, tid)
    for (iid, gid), (qq, vv) in net.items():
        if qq > 0 and I.on_hand(db, iid, gid) < qq:
            raise ErpError("Goods of trip %s in the godown are already sold or moved, so its entries cannot be reversed" % t["number"])
    return jids, net


def reopen_trip(db, user, tid):
    from . import acct as A
    from . import inventory as I
    from . import trip as TP
    tid = int(tid)
    t = db.execute("SELECT * FROM trip WHERE id=?", (tid,)).fetchone()
    if not t:
        raise ErpError("Trip not found")
    if t["status"] != "posted":
        raise ErpError("Only a posted trip can be opened for editing (this one is %s)" % t["status"])
    A.check_open(db, t["tdate"])
    jids, net = _check_free(db, t)
    try:
        for jid in jids:
            j = db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()
            lines = db.execute("SELECT * FROM journal_line WHERE journal_id=? ORDER BY id", (jid,)).fetchall()
            A.post(db, user, t["tdate"], "VOID", "Trip %s opened for editing: void of %s" % (t["number"], j[0]),
                   [{"account_id": l["account_id"], "debit": rs(l["credit"]), "credit": rs(l["debit"]), "due_date": l["due_date"], "memo": l["memo"] or ""} for l in lines],
                   commit=False, reversal_of=jid)
            db.execute("UPDATE journal SET voided=1 WHERE id=?", (jid,))
        for (iid, gid), (qq, vv) in net.items():
            I._move(db, iid, gid, -qq, -vv, t["tdate"], "TRIPR", tid, "%s opened for editing" % t["number"])
        bills = [r[0] for r in db.execute("SELECT number FROM invoice WHERE trip_id=? AND status='posted' ORDER BY id", (tid,))]
        db.execute("UPDATE invoice SET status='void' WHERE trip_id=? AND status='posted'", (tid,))
        db.execute("UPDATE freight SET status='void' WHERE trip_id=? AND COALESCE(status,'posted')='posted'", (tid,))
        db.execute("UPDATE trip SET status='draft', posted_by=NULL, posted_at=NULL WHERE id=?", (tid,))
        audit(db, user, "trip.reopen", "%s opened for editing: %d entries and bills %s reversed" % (t["number"], len(jids), ", ".join(bills) or "-"))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return TP.public(TP.compute(db, tid))


def void_trip(db, user, tid):
    """trip.void_trip, but the godown stock taken back is the trip's net (a trip opened for editing and posted again has its
    first stock entries already taken back)."""
    from . import acct as A
    from . import inventory as I
    tid = int(tid)
    t = db.execute("SELECT * FROM trip WHERE id=?", (tid,)).fetchone()
    if not t:
        raise ErpError("Trip not found")
    if t["status"] != "posted":
        raise ErpError("Only a posted trip can be voided")
    A.check_open(db, t["tdate"])
    net = _stock_net(db, tid)
    for (iid, gid), (qq, vv) in net.items():
        if qq > 0 and I.on_hand(db, iid, gid) < qq:
            raise ErpError("Cannot void: goods from this trip have already been sold or moved from the godown")
    try:
        for j in db.execute("SELECT id FROM journal WHERE ref_type='trip' AND ref_id=? AND voided=0 AND reversal_of IS NULL", (tid,)).fetchall():
            lines = db.execute("SELECT * FROM journal_line WHERE journal_id=?", (j["id"],)).fetchall()
            A.post(db, user, t["tdate"], "VOID", "Void of trip %s" % t["number"], [{"account_id": l["account_id"], "debit": rs(l["credit"]), "credit": rs(l["debit"])} for l in lines],
                   commit=False, reversal_of=j["id"])
            db.execute("UPDATE journal SET voided=1 WHERE id=?", (j["id"],))
        for (iid, gid), (qq, vv) in net.items():
            I._move(db, iid, gid, -qq, -vv, t["tdate"], "VOID", tid, "void " + t["number"])
        db.execute("UPDATE invoice SET status='void' WHERE trip_id=?", (tid,))
        db.execute("UPDATE freight SET status='void' WHERE trip_id=?", (tid,))
        db.execute("UPDATE trip SET status='void' WHERE id=?", (tid,))
        audit(db, user, "trip.void", t["number"])
        db.commit()
    except Exception:
        db.rollback()
        raise


void_trip._v15z = True


def _delete_wrap(fn):
    """A draft that was posted before (opened for editing) keeps its reversed bills: it is cancelled (void), not deleted."""
    def w(ctx):
        db = _db()
        tid = int(ctx["m"].group(1))
        t = db.execute("SELECT * FROM trip WHERE id=?", (tid,)).fetchone()
        if t and t["status"] == "draft" and db.execute("SELECT 1 FROM invoice WHERE trip_id=? UNION ALL SELECT 1 FROM freight WHERE trip_id=?", (tid, tid)).fetchone():
            if db.execute("SELECT 1 FROM invoice WHERE trip_id=? AND status<>'void' UNION ALL SELECT 1 FROM freight WHERE trip_id=? AND COALESCE(status,'posted')<>'void'",
                          (tid, tid)).fetchone():
                return fn(ctx)
            db.execute("UPDATE trip SET status='void' WHERE id=?", (tid,))
            audit(db, ctx["user"]["username"], "trip.cancel", "%s (opened for editing earlier) cancelled" % t["number"])
            db.commit()
            return {"ok": True, "cancelled": True}
        return fn(ctx)
    w._v15y = True
    return w


def api_reopen(ctx):
    return reopen_trip(_db(), ctx["user"]["username"], int(ctx["m"].group(1)))


def install(g):
    if g.get("_v15y_tripown"):
        return
    g["_v15y_tripown"] = True
    _G["g"] = g
    ensure(g["DB"])
    from . import trip as TP
    if not getattr(TP.compute, "_v15y", False):
        TP.compute = _compute_wrap(TP.compute)
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        p = rx.pattern
        if getattr(fn, "_v15y", False):
            continue
        if mt == "POST" and p == "^/api/trips$":
            R[i] = (mt, rx, perm, _create_wrap(fn), appr, lab)
        elif mt == "POST" and p == "^/api/trips/(\\d+)/purchase$":
            R[i] = (mt, rx, perm, _purchase_wrap(fn), appr, lab)
        elif mt == "GET" and p == "^/api/trips$":
            api_list._v15y = True
            R[i] = (mt, rx, perm, api_list, appr, lab)
        elif mt == "POST" and p == "^/api/trips/(\\d+)/delete$":
            R[i] = (mt, rx, perm, _delete_wrap(fn), appr, lab)
    if not getattr(TP.void_trip, "_v15z", False):
        TP.void_trip = void_trip
    try:                                     # a trip opened for editing keeps the full rates it was sold at
        from . import ext11 as X11
        if not getattr(X11.sync_trip_freight, "_v15z", False):
            _orig_sync = X11.sync_trip_freight

            def sync_trip_freight(db, tid):
                if db.execute("SELECT 1 FROM invoice WHERE trip_id=? LIMIT 1", (int(tid),)).fetchone():
                    return
                return _orig_sync(db, tid)
            sync_trip_freight._v15z = True
            X11.sync_trip_freight = sync_trip_freight
    except Exception:
        pass
    g["route"]("POST", "/api/trips/(\\d+)/reopen", "void", approve=True,
               label=lambda c: "Open posted mill trip for editing " + ((g["DB"].execute("SELECT number FROM trip WHERE id=?", (int(c["m"].group(1)),)).fetchone() or [""])[0]))(api_reopen)
    g["route"]("POST", "/api/trips/(\\d+)/vehicle", "post", approve=True,
               label=lambda c: "Change the vehicle of mill trip " + ((g["DB"].execute("SELECT number FROM trip WHERE id=?", (int(c["m"].group(1)),)).fetchone() or [""])[0]))(api_vehicle)
