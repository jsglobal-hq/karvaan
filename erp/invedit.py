"""v17ps: Edit a sale bill and keep its number.
The bill is posted again with the new lines (item, qty, rate) and keeps its number, party, date, godown, credit days / due date,
narration, cash received, counter details and the receipts set against it. The old version stays as a voided bill under the next free
number of the series (its narration says which bill it was), so no number is skipped; nothing is deleted, the audit trail stays.
All in one save: if anything is refused, nothing changes.
Only the admin / owner may edit a bill (v17pt).
Not for: POS counter bills, bills made from delivery chalans or a mill trip, bills with a return against them, purchase bills.
v17pu: item merge (admin): the stock of the same goods kept under several names (also a minus stock) goes to one item; the others close.
v17pv3: a counter bill marked mill pickup by mistake can be made a normal shop sale (admin).
v17pv: installs erp/counterlock.py (returns only by accountant with the admin's approval; counter users do not see the drawer's figures).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt

from .db import ErpError, audit, rs, qn

_G = {}
COPY = ("kind_note", "counter", "pay_method", "pay_ref", "gatepass", "vehicle_no", "vendor_inv", "ntn", "created_by", "created_at", "contract_id")
LINK = (("chalan", "invoice_id"), ("freight", "invoice_id"), ("grn", "invoice_id"), ("mill_pickup", "invoice_id"), ("tin_move", "invoice_id"),
        ("recv", "invoice_id"), ("drv_fare", "invoice_id"), ("pos_exchange", "si_id"))


class _NC:
    """Every commit inside the voiding and posting is held back: one commit at the end, or one rollback."""
    def __init__(self, db):
        self._db = db

    def commit(self):
        pass

    def __getattr__(self, k):
        return getattr(self._db, k)


def _db():
    return _G["g"]["DB"]


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) and v else v) or ""


def _tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _cols(db, t):
    return {r[1] for r in db.execute("PRAGMA table_info(%s)" % t)}


def _find(db, number=None, inv_id=None):
    if inv_id:
        inv = db.execute("SELECT * FROM invoice WHERE id=?", (int(inv_id),)).fetchone()
    else:
        n = str(number or "").strip().upper()
        if not n:
            raise ErpError("Write the bill number")
        inv = db.execute("SELECT * FROM invoice WHERE upper(number)=?", (n,)).fetchone()
        if not inv and n.isdigit():
            inv = db.execute("SELECT * FROM invoice WHERE doc_type='SI' AND (number=? OR number=?) ORDER BY id DESC",
                             ("SI-%06d" % int(n), "SI-S%05d" % int(n))).fetchone()
    if not inv:
        raise ErpError("Bill not found: %s" % (number or inv_id))
    return inv


def why_not(db, inv):
    """Why this bill cannot be edited here ('' = it can)."""
    if inv["doc_type"] != "SI":
        return "Only sale bills (SI) can be edited for now"
    if inv["status"] != "posted":
        return "%s is void" % inv["number"]
    if inv["kind_note"] == "POS":
        return "This is a POS counter bill: do the return / exchange at the counter"
    if inv["from_chalan"]:
        return "This bill was made from a delivery chalan"
    if inv["trip_id"]:
        return "This bill is from a mill direct trip: change it from the trip"
    r = db.execute("SELECT number FROM invoice WHERE ref_invoice_id=? AND status='posted'", (inv["id"],)).fetchone()
    if r:
        return "Return %s is made against this bill: void the return first" % r[0]
    T = _tables(db)
    for t, c in LINK:
        if t in T and c in _cols(db, t) and db.execute("SELECT 1 FROM %s WHERE %s=? LIMIT 1" % (t, c), (inv["id"],)).fetchone():
            return "The bill is linked to %s" % t
    return ""


def load(db, number=None, inv_id=None):
    from . import inventory as I
    inv = _find(db, number, inv_id)
    g = I.get_invoice(db, inv["id"])
    return {"id": inv["id"], "number": inv["number"], "date": inv["doc_date"], "party": g.get("party"), "party_id": inv["party_id"],
            "godown": g.get("godown"), "total": rs(inv["total"]), "paid": rs(inv["paid"]), "due_date": inv["due_date"], "credit_days": inv["credit_days"],
            "narration": inv["narration"] or "", "by": inv["created_by"], "status": inv["status"], "why_not": why_not(db, inv),
            "lines": [{"item_id": l["item_id"], "item": l["item"], "unit": l.get("unit"), "qty": l["qty"], "rate": l["rate"], "disc_pct": l.get("disc_pct") or 0,
                       "disc_amt": l.get("disc_amt") or 0, "amount": l.get("net", l.get("amount"))} for l in g["lines"]]}


def _ar_lines(db, journal_id, account_id):
    return [r[0] for r in db.execute("SELECT id FROM journal_line WHERE journal_id=? AND account_id=? AND debit>0 ORDER BY id", (journal_id, account_id))]


def edit(db, user, inv_id, lines, note=""):
    from . import inventory as I
    inv = _find(db, inv_id=inv_id)
    w = why_not(db, inv)
    if w:
        raise ErpError(w)
    new = []
    for l in lines or []:
        if not l or not l.get("item_id"):
            continue
        try:
            q, r = float(l.get("qty") or 0), float(l.get("rate") or 0)
        except (TypeError, ValueError):
            raise ErpError("Qty / rate number hona chahiye")
        if q <= 0:
            raise ErpError("The qty of every line must be above 0")
        if r < 0:
            raise ErpError("The rate cannot be minus")
        x = {"item_id": int(l["item_id"]), "qty": q, "rate": r}
        for k in ("disc_pct", "disc_amt"):
            if l.get(k) not in (None, "", 0, "0"):
                x[k] = l.get(k)
        new.append(x)
    if not new:
        raise ErpError("The bill needs at least one item")
    num = inv["number"]
    oj = inv["journal_id"]
    ojv = (db.execute("SELECT vno FROM journal WHERE id=?", (oj,)).fetchone() or [""])[0] if oj else ""
    party = db.execute("SELECT * FROM party WHERE id=?", (inv["party_id"],)).fetchone() if inv["party_id"] else None
    T = _tables(db)
    old_ar = _ar_lines(db, inv["journal_id"], party["account_id"]) if party and inv["journal_id"] else []
    moved = {t: db.execute("SELECT COUNT(*) FROM %s WHERE bill_line_id IN (%s)" % (t, ",".join(str(i) for i in old_ar)), ()).fetchone()[0]
             for t in ("allocation", "pdc_bill") if t in T and old_ar}
    if sum(moved.values()) and len(old_ar) != 1:
        raise ErpError("Payments are allocated to this bill in several parts: remove the payment first, then edit")
    due_from = None
    if inv["due_date"] and inv["credit_days"] is not None:
        try:
            due_from = (dt.date.fromisoformat(inv["due_date"]) - dt.timedelta(days=int(inv["credit_days"] or 0))).isoformat()
        except ValueError:
            due_from = None
    try:
        from . import counters as C
        short = C.allow_short(db)
    except Exception:
        short = True
    nc = _NC(db)
    try:
        I.void_invoice(nc, user, inv["id"])
        kw = dict(party_id=inv["party_id"], paid=rs(inv["paid"]), cash_account=inv["cash_account"] or "1100", discount=rs(inv["discount"] or 0),
                  narration=inv["narration"] or "", override_limit=True, contract_id=inv["contract_id"], commit=False, credit_days=inv["credit_days"],
                  allow_short=short)
        if due_from and due_from != inv["doc_date"]:
            kw["due_from"] = due_from
        if "adv_tax_rate" in inv.keys() and inv["adv_tax_rate"]:
            kw["adv_tax_rate"] = inv["adv_tax_rate"] / 100
        res = I.create_invoice(nc, user, "SI", inv["doc_date"], inv["godown_id"], new, **kw)
        nid = res["id"]
        tmp = db.execute("SELECT number FROM invoice WHERE id=?", (nid,)).fetchone()[0]
        old_no = tmp                                         # the old version takes the new bill's number: no number is skipped
        db.execute("UPDATE invoice SET number=? WHERE id=?", (tmp + "~", nid))
        db.execute("UPDATE invoice SET number=? WHERE id=?", (old_no, inv["id"]))
        cols = _cols(db, "invoice")
        sets = [c for c in COPY if c in cols]
        db.execute("UPDATE invoice SET number=?, %s WHERE id=?" % ", ".join("%s=?" % c for c in sets),
                   [num] + [inv[c] for c in sets] + [nid])
        if inv["due_date"]:
            db.execute("UPDATE invoice SET due_date=? WHERE id=?", (inv["due_date"], nid))
        nj = db.execute("SELECT journal_id FROM invoice WHERE id=?", (nid,)).fetchone()[0]
        njv = (db.execute("SELECT vno FROM journal WHERE id=?", (nj,)).fetchone() or [""])[0] if nj else ""
        if nj and oj and ojv == num and njv == tmp:          # the voucher numbers follow the bill numbers
            db.execute("UPDATE journal SET vno=? WHERE id=?", (tmp + "~", nj))
            db.execute("UPDATE journal SET vno=? WHERE id=?", (tmp, oj))
            db.execute("UPDATE journal SET vno=? WHERE id=?", (num, nj))
        elif nj:
            db.execute("UPDATE journal SET narration=replace(narration, ?, ?) WHERE id=?", (tmp, num, nj))
        if sum(moved.values()):
            new_ar = _ar_lines(db, nj, party["account_id"])
            if len(new_ar) != 1:
                raise ErpError("The payment could not be applied to the new bill")
            for t, n in moved.items():
                if n:
                    db.execute("UPDATE %s SET bill_line_id=? WHERE bill_line_id=?" % t, (new_ar[0], old_ar[0]))
        db.execute("UPDATE invoice SET narration=? WHERE id=?",
                   ((("%s | " % inv["narration"]) if inv["narration"] else "") + "Old version: bill %s was edited, the new bill keeps number %s" % (num, num), inv["id"]))
        audit(db, user, "invoice.edit", "%s: Rs %s -> Rs %s%s" % (num, "{:,.2f}".format(rs(inv["total"])), "{:,.2f}".format(res.get("total") or 0),
                                                                 (" (" + note.strip()[:80] + ")") if note and note.strip() else ""))
        db.commit()
    except Exception:
        db.rollback()
        raise
    out = {"ok": True, "id": nid, "number": num, "old_id": inv["id"], "old_copy": old_no, "old_total": rs(inv["total"]), "total": res.get("total"),
           "warnings": res.get("warnings") or []}
    return out


def audit_link(db, user, aitem_id, item_id):
    """The stock audit line of a duplicate item shows under the item that is kept (the audit history stays the same)."""
    a = db.execute("SELECT * FROM audit_item WHERE id=?", (int(aitem_id or 0),)).fetchone()
    it = db.execute("SELECT * FROM item WHERE id=?", (int(item_id or 0),)).fetchone()
    if not a or not it:
        raise ErpError("Audit item or ERP item not found")
    old = a["item_id"]
    db.execute("UPDATE audit_item SET item_id=? WHERE id=?", (it["id"], a["id"]))
    audit(db, user, "saudit.relink", "%s: ERP item %s -> %s" % (a["name"], old, it["id"]))
    db.commit()
    return {"ok": True, "aitem": a["name"], "item_id": it["id"], "was": old}


def api_audit_link(ctx):
    b = ctx.get("body") or {}
    return audit_link(_db(), ctx["user"]["username"], b.get("aitem_id"), b.get("item_id"))


# ---------------------------------------------------------------- v17pu: item merge
def _today(db):
    from .db import setting
    try:
        tz = float(setting(db, "tz_hours", "5") or 5)
    except Exception:
        tz = 5.0
    return (dt.datetime.utcnow() + dt.timedelta(hours=tz)).date().isoformat()


def _now_min():
    return dt.datetime.now().isoformat(timespec="minutes")


def item_merge(db, user, keep_id, merge_ids, note="", dry=False, unit_ok=False):
    """Two or more items are the same goods (one brand under several names, a duplicate). Their stock - also a minus stock - goes to
    the item that is kept, at the value it has (the total stock value does not change, so no voucher). The open sales without purchase,
    the barcodes and the stock-audit lines move to the kept item; the merged items are closed. Old bills keep their old item."""
    from . import inventory as I
    from . import acct as A
    keep = db.execute("SELECT * FROM item WHERE id=?", (int(keep_id or 0),)).fetchone()
    if not keep:
        raise ErpError("Item not found")
    if not keep["active"]:
        raise ErpError("%s is inactive; the item you keep must be active" % I._label(keep))
    ids = []
    for m in merge_ids or []:
        m = int(m)
        if m != keep["id"] and m not in ids:
            ids.append(m)
    if not ids:
        raise ErpError("Choose the item to merge into")
    its = []
    for m in ids:
        it = db.execute("SELECT * FROM item WHERE id=?", (m,)).fetchone()
        if not it:
            raise ErpError("Item %s not found" % m)
        if (it["unit"] or "") != (keep["unit"] or "") and not unit_ok:          # unit_ok: the admin says 1 of one = 1 of the other
            raise ErpError("%s (%s) and %s (%s) have different units" % (I._label(it), it["unit"], I._label(keep), keep["unit"]))
        if float(it["weight_kg"] or 0) != float(keep["weight_kg"] or 0):
            raise ErpError("%s and %s have different bag weights" % (I._label(it), I._label(keep)))
        its.append(it)
    date = _today(db)
    A.check_open(db, date)
    has_audit = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='audit_item'").fetchone())
    has_short = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='short_sale'").fetchone())
    has_bc = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='item_barcode'").fetchone())
    has_vf = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vehicle_fare'").fetchone())
    plan = []
    for it in its:
        per = [dict(r) for r in db.execute("SELECT godown_id, COALESCE(SUM(qty),0) q, COALESCE(SUM(value),0) v FROM stock_move WHERE item_id=? "
                                           "GROUP BY godown_id", (it["id"],)).fetchall() if r["q"] or r["v"]]
        shorts = db.execute("SELECT * FROM short_sale WHERE item_id=? AND status='open'", (it["id"],)).fetchall() if has_short else []
        plan.append({"it": it, "per": per, "shorts": shorts, "qty": sum(p["q"] for p in per), "value": sum(p["v"] for p in per)})
    before = I.on_hand(db, keep["id"])
    after = before + sum(p["qty"] for p in plan)
    view = {"keep": I._label(keep), "keep_id": keep["id"], "date": date, "stock_before": qn(before), "stock_after": qn(after),
            "items": [{"id": p["it"]["id"], "item": I._label(p["it"]), "stock": qn(p["qty"]), "value": rs(p["value"]),
                       "open_short": len(p["shorts"]), "barcode": p["it"]["barcode"] or ""} for p in plan]}
    if dry:
        return dict(view, dry=True)
    from . import ext13 as X
    reason = ("Item merge: %s" % ", ".join(I._label(p["it"]) for p in plan))[:250] + " -> " + I._label(keep)
    if note and str(note).strip():
        reason += " (" + str(note).strip()[:100] + ")"
    try:
        did = None
        for p in plan:
            it = p["it"]
            for g in p["per"]:
                if did is None:
                    did = db.execute("INSERT INTO stock_doc(doc_type,ddate,note,created_by) VALUES('ADJ',?,?,?)", (date, reason, user)).lastrowid
                I._move(db, it["id"], g["godown_id"], -g["q"], -g["v"], date, "ADJ", did, "merged into " + I._label(keep))
                I._move(db, keep["id"], g["godown_id"], g["q"], g["v"], date, "ADJ", did, "merged from " + I._label(it))
            for s in p["shorts"]:
                e = X._eff(db, s)
                if e <= 0:
                    db.execute("UPDATE short_sale SET status='returned' WHERE id=?", (s["id"],))
                else:
                    db.execute("UPDATE short_sale SET item_id=?, qty_open=? WHERE id=?", (keep["id"], e, s["id"]))
            codes = []
            if has_bc:
                for b in db.execute("SELECT barcode FROM item_barcode WHERE item_id=? AND active=1", (it["id"],)).fetchall():
                    codes.append(b["barcode"])
                db.execute("UPDATE item_barcode SET item_id=?, note=? WHERE item_id=? AND active=1", (keep["id"], "merged from " + I._label(it), it["id"]))
            bc = (it["barcode"] or "").strip()
            db.execute("UPDATE item SET active=0, barcode='' WHERE id=?", (it["id"],))
            if bc and has_bc and bc != (keep["barcode"] or "").strip():
                if db.execute("SELECT 1 FROM item_barcode WHERE barcode=?", (bc,)).fetchone():
                    db.execute("UPDATE item_barcode SET item_id=?, active=1, added_at=?, added_by=?, note=?, removed_at='', removed_by='' WHERE barcode=?",
                               (keep["id"], _now_min(), user, "merged from " + I._label(it), bc))
                else:
                    db.execute("INSERT INTO item_barcode(item_id, barcode, added_at, added_by, note) VALUES(?,?,?,?,?)",
                               (keep["id"], bc, _now_min(), user, "merged from " + I._label(it)))
                db.execute("INSERT INTO barcode_log(item_id, old, new, kept, ts, by, note) VALUES(?,?,?,?,?,?,?)",
                           (keep["id"], "", bc, 1, _now_min(), user, "merged from " + I._label(it)))
                codes.append(bc)
            if has_audit:
                db.execute("UPDATE audit_item SET item_id=? WHERE item_id=?", (keep["id"], it["id"]))
            if has_vf:                                      # a vehicle fare the kept item does not have yet
                db.execute("INSERT OR IGNORE INTO vehicle_fare(vehicle_id, item_id, dir, rate, updated_by, updated_at) "
                           "SELECT vehicle_id, ?, dir, rate, ?, ? FROM vehicle_fare WHERE item_id=?", (keep["id"], user, _now_min().replace("T", " "), it["id"]))
            audit(db, user, "item.merge", "%s (stock %s, %d open short, barcodes %s) -> %s" % (I._label(it), qn(p["qty"]), len(p["shorts"]),
                                                                                              ", ".join(codes) or "-", I._label(keep)))
        db.commit()
    except Exception:
        db.rollback()
        raise
    view["stock_now"] = qn(I.on_hand(db, keep["id"]))
    view["doc"] = did
    return dict(view, ok=True)


def mill_undo(db, user, inv_id, note=""):
    """v17pv3: a counter bill marked "mill pickup" by mistake (the goods went from the shop) becomes a normal shop sale. The bill,
    its number and its cash stay as they are; the goods go out of the shop stock at their cost, the cost of goods sold is booked
    on the bill's date, and the bill leaves the Mill pickups list."""
    from . import inventory as I
    from . import acct as A
    inv = db.execute("SELECT * FROM invoice WHERE id=?", (int(inv_id or 0),)).fetchone()
    if not inv or inv["doc_type"] != "SI" or inv["status"] != "posted":
        raise ErpError("Bill not found or void")
    m = db.execute("SELECT * FROM mill_pickup WHERE invoice_id=?", (inv["id"],)).fetchone()
    if not m:
        raise ErpError("%s is not a mill pickup" % inv["number"])
    if m["status"] != "pending" or m["pi_id"]:
        raise ErpError("The mill purchase for %s is already made: void that purchase first" % inv["number"])
    if db.execute("SELECT 1 FROM stock_move WHERE doc_type='SI' AND doc_id=? LIMIT 1", (inv["id"],)).fetchone():
        raise ErpError("The stock of %s has already left the shop" % inv["number"])
    A.check_open(db, inv["doc_date"])
    lines = db.execute("SELECT * FROM invoice_line WHERE invoice_id=? ORDER BY id", (inv["id"],)).fetchall()
    total, done = 0, []
    try:
        for l in lines:
            q = l["qty"] or 0
            if q <= 0:
                continue
            cost = I.cost_of(db, l["item_id"], q) if I.on_hand(db, l["item_id"]) >= q else (I.last_cost(db, l["item_id"], q) or I.cost_of(db, l["item_id"], q))
            I._move(db, l["item_id"], inv["godown_id"], -q, -cost, inv["doc_date"], "SI", inv["id"], "counter sale %s (mill pickup by mistake)" % inv["number"])
            db.execute("UPDATE invoice_line SET cost=? WHERE id=?", (cost, l["id"]))
            total += cost
            done.append({"item_id": l["item_id"], "qty": qn(q), "cost": rs(cost)})
        if total:
            A.post(db, user, inv["doc_date"], "JV", "Cost of goods sold %s: the goods went from the shop (marked mill pickup by mistake)" % inv["number"],
                   [{"account": "5100", "debit": rs(total)}, {"account": "1410", "credit": rs(total)}], ref_type="invoice", ref_id=inv["id"], commit=False)
        db.execute("DELETE FROM mill_pickup WHERE id=?", (m["id"],))
        nar = str(inv["narration"] or "")
        cut = nar.find(" - mill pickup from ")
        nar = (nar[:cut] if cut >= 0 else nar) + " | marked as mill pickup by mistake, the goods went from the shop" + ((" (" + str(note).strip()[:80] + ")") if note and str(note).strip() else "")
        db.execute("UPDATE invoice SET narration=? WHERE id=?", (nar, inv["id"]))
        try:
            from . import ext13 as X
            X.record_short(db, inv["id"])                   # any part sold beyond the shop stock waits for its purchase, as at the counter
        except Exception:
            pass
        audit(db, user, "pos.mill_undo", "%s: not a mill pickup, goods from the shop (cost Rs %s)" % (inv["number"], "{:,.2f}".format(rs(total))))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"ok": True, "number": inv["number"], "cost": rs(total), "lines": done}


def api_mill_undo(ctx):
    _only_admin(ctx, "Only the admin can do this")
    b = ctx.get("body") or {}
    inv_id = b.get("invoice_id")
    if not inv_id and b.get("number"):
        inv_id = (_db().execute("SELECT id FROM invoice WHERE number=? AND doc_type='SI'", (str(b["number"]).strip().upper(),)).fetchone() or [0])[0]
    return mill_undo(_db(), ctx["user"]["username"], inv_id, b.get("note") or "")


def api_item_merge(ctx):
    _only_admin(ctx, "Only the admin can merge items")
    b = ctx.get("body") or {}
    return item_merge(_db(), ctx["user"]["username"], b.get("keep_id"), b.get("merge_ids") or [], b.get("note") or "", bool(b.get("dry")),
                      bool(b.get("unit_ok")))


def _only_admin(ctx, msg="Only the admin can edit a bill"):
    role = str((ctx.get("user") or {}).get("role") or "")
    if not any(x in ("admin", "owner") for x in role.split("+")):
        raise ErpError(msg)


def api_load(ctx):
    _only_admin(ctx)
    return load(_db(), _q(ctx, "number"), _q(ctx, "id") or None)


def api_edit(ctx):
    _only_admin(ctx)
    b = ctx.get("body") or {}
    return edit(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), b.get("lines"), b.get("note") or "")


def install(g):
    if g.get("_v17ps"):
        return
    g["_v17ps"] = True
    _G["g"] = g
    r = g["route"]
    r("GET", "/api/invedit/load", "void")(api_load)
    r("POST", "/api/invedit/(\\d+)", "void", approve=True,
      label=lambda c: "Edit of bill " + ((g["DB"].execute("SELECT number FROM invoice WHERE id=?", (int(c["m"].group(1)),)).fetchone() or [""])[0]))(api_edit)
    r("POST", "/api/invedit/audit-link", "import")(api_audit_link)
    r("POST", "/api/invedit/item-merge", "import")(api_item_merge)
    r("POST", "/api/invedit/mill-undo", "void")(api_mill_undo)
    from .counters import ui_file
    r("GET", "/ui/(invedit\\.js)")(ui_file)
    try:                                                   # v17pv: the counter users do only their own work
        from . import counterlock as _cl
        _cl.install(g)
    except Exception:
        import sys as _s
        import traceback as _t
        _s.stderr.write("v17pv counterlock not loaded: " + _t.format_exc())
    try:                                                   # v17pw: the trial balance in the owner's order
        from . import tborder as _tbo
        _tbo.install(g)
    except Exception:
        import sys as _s
        import traceback as _t
        _s.stderr.write("v17pw tborder not loaded: " + _t.format_exc())
    try:                                                   # v17pw2: a mill trip at a loss is posted only by the admin
        from . import triploss as _tl
        _tl.install(g)
    except Exception:
        import sys as _s
        import traceback as _t
        _s.stderr.write("v17pw2 triploss not loaded: " + _t.format_exc())
    for _mn in ("delivery", "unitfix", "shortclear", "ledgerveh", "pifix", "counterfix", "costfix", "profitview", "unreal", "billnote"):                     # v17pw4: godown bills need the delivery vehicle; v17pw5: unit fix
        try:
            import importlib as _il
            _il.import_module("." + _mn, __package__).install(g)
        except Exception:
            import sys as _s
            import traceback as _t
            _s.stderr.write("v17pw %s not loaded: %s" % (_mn, _t.format_exc()))
