"""v17pw15: write the paper bill book number and the paper bill date on a posted sale bill (Manesh, 08-11-2026: the manual bill book
is tallied with the ERP; some bills were entered without the book number, or on a later day than the paper bill).
POST /api/invedit/bill-note {number, book_no, bill_date} (admin): adds "bill no 1472" and, when the paper date is before the day the
bill was entered, "Bill date 05-11-2026 (2 days old), entered 07-11-2026" to the bill's narration and to its voucher - the same words
the no-back-date rule writes on a late entry. The entry keeps the day it was entered (no back date); the due date counts from the paper
bill date. Nothing is written twice: a book number or a bill date already on the bill is left as it is.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import re

from .db import ErpError, audit

_G = {}
BOOK = r"\b(?:bill|bil|blll|billl)\s*(?:no)?\.?\s*%s\b"


def note(db, user, number, book_no="", bill_date=""):
    n = str(number or "").strip().upper()
    if not n:
        raise ErpError("Bill number likhein")
    inv = db.execute("SELECT * FROM invoice WHERE upper(number)=? AND status='posted'", (n,)).fetchone()
    if not inv:
        raise ErpError("Bill nahi mila ya void hai: %s" % n)
    narr = inv["narration"] or ""
    parts = []
    b = str(book_no or "").strip()
    if b:
        if not b.isdigit():
            raise ErpError("Bill book number sirf ginti mein likhein")
        if not re.search(BOOK % re.escape(b), narr, re.I):
            parts.append("bill no %s" % b)
    due = None
    d = str(bill_date or "").strip()[:10]
    if d:
        try:
            bd = dt.date.fromisoformat(d)
        except ValueError:
            raise ErpError("Bill date sahi nahi: %s" % d)
        doc = dt.date.fromisoformat(inv["doc_date"])
        if bd > doc:
            raise ErpError("Paper bill ki date entry ki date (%s) ke baad nahi ho sakti" % doc.strftime("%d-%m-%Y"))
        days = (doc - bd).days
        if days and "Bill date" not in narr:
            parts.append("Bill date %s (%d day%s old), entered %s" % (bd.strftime("%d-%m-%Y"), days, "" if days == 1 else "s", doc.strftime("%d-%m-%Y")))
        if days:
            due = (bd + dt.timedelta(days=int(inv["credit_days"] or 0))).isoformat()
    if due == (inv["due_date"] or ""):
        due = None
    if not parts and not due:
        return {"ok": True, "number": inv["number"], "changed": False, "narration": narr}
    new = " | ".join(x for x in [narr.strip()] + parts if x)
    db.execute("UPDATE invoice SET narration=? WHERE id=?", (new, inv["id"]))
    if due and due != (inv["due_date"] or ""):
        db.execute("UPDATE invoice SET due_date=? WHERE id=?", (due, inv["id"]))
    if parts and inv["journal_id"]:
        j = db.execute("SELECT narration FROM journal WHERE id=?", (inv["journal_id"],)).fetchone()
        if j is not None:
            db.execute("UPDATE journal SET narration=? WHERE id=?", (" | ".join(x for x in [(j[0] or "").strip()] + parts if x), inv["journal_id"]))
    audit(db, user, "invoice.billnote", "%s: %s%s" % (inv["number"], " | ".join(parts) or "-", (" (due %s)" % due) if due else ""))
    db.commit()
    return {"ok": True, "number": inv["number"], "changed": True, "narration": new, "due_date": due or inv["due_date"]}


def api_note(ctx):
    u = ctx.get("user") or {}
    if not any(p in ("owner", "admin") for p in str(u.get("role") or "").split("+")):
        raise ErpError("Yeh sirf admin kar sakta hai")
    b = ctx.get("body") or {}
    return note(_G["g"]["DB"], u.get("username"), b.get("number"), b.get("book_no"), b.get("bill_date"))


def install(g):
    if g.get("_v17pw15_billnote"):
        return
    g["_v17pw15_billnote"] = True
    _G["g"] = g
    g["route"]("POST", "/api/invedit/bill-note", "void")(api_note)
    try:                                                   # v17px: the godown slip (sale / purchase / return from the godown boy's phone)
        from . import godown as _gd
        _gd.install(g)
    except Exception:
        import sys as _s
        import traceback as _t
        _s.stderr.write("v17px godown not loaded: " + _t.format_exc())
