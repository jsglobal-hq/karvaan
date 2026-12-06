"""v15l: delete a counter bill or counter return from My bills (counter bill history), where the mistake is seen.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

- The owner / admin / manager / accountant (who may void) can delete any counter's bill or return.
- A cashier can delete only his own bill or return of today (setting pos_cashier_delete = 0 takes this away).
- A reason must be given. The bill stays in the list, struck through, with who deleted it, when and why (and in the activity log).
- As before, a bill whose cash was already counted at that counter's closing cannot be deleted (make a return / sale instead),
  and a bill with a return against it needs the return deleted first.
- A counter return can be deleted even when the stock in the books is short (as at the counter, during the stock audit the goods
  are not in the books yet): the goods simply go out again."""
import datetime as dt
import threading

from .db import ErpError, audit, setting
from . import auth
from . import inventory as I

_G = {}
_TL = threading.local()


def _db():
    return _G["DB"]


def _today():
    return dt.date.today().isoformat()


def _on_hand_wrap(orig):
    def on_hand(db, item_id, godown_id=None, as_of=None):
        if getattr(_TL, "skip", False):
            return 10 ** 15
        return orig(db, item_id, godown_id, as_of)
    on_hand._v15l = True
    return on_hand


def _closed(db, inv):
    """The reason this bill can no longer be deleted at the counter (its cash was counted at the closing), else ''."""
    try:
        from . import ext12 as X
        X._closed_after(db, inv)
    except ErpError as e:
        return str(e)
    except Exception:
        return ""
    return ""


def may_delete(db, user, inv):
    """'' when this user may delete this counter bill / return now, else why not."""
    if inv is None or (inv["kind_note"] or "") not in ("POS", "POSR") or inv["doc_type"] not in ("SI", "SR"):
        return "This is not a counter bill"
    if inv["status"] != "posted":
        return "%s is already deleted" % inv["number"]
    if not auth.can(user, "void"):
        if setting(db, "pos_cashier_delete", "1") == "0":
            return "Ask the owner / manager to delete this bill"
        if (inv["created_by"] or "") != user["username"]:
            return "You can delete only your own bills. Ask the owner / manager."
        if inv["doc_date"] != _today():
            return "You can delete only today's bills. Ask the owner / manager."
    return _closed(db, inv)


def delete(db, user, inv_id, reason):
    reason = " ".join(str(reason or "").split())[:200]
    try:
        inv = db.execute("SELECT * FROM invoice WHERE id=?", (int(inv_id),)).fetchone()
    except (TypeError, ValueError):
        inv = None
    if inv is None:
        raise ErpError("Bill not found")
    why = may_delete(db, user, inv)
    if why:
        raise ErpError(why)
    if len(reason) < 3:
        raise ErpError("Write why this %s is deleted (e.g. made twice by mistake)" % ("return" if inv["doc_type"] == "SR" else "bill"))
    un = user["username"]
    _TL.skip = inv["doc_type"] == "SR"
    try:
        I.void_invoice(db, un, inv["id"])
    finally:
        _TL.skip = False
    stamp = dt.datetime.now().strftime("%d-%m %H:%M")
    db.execute("UPDATE invoice SET narration=COALESCE(narration,'') || ? WHERE id=?", (" | DELETED by %s %s: %s" % (un, stamp, reason), inv["id"]))
    audit(db, un, "pos.delete", "%s Rs %s (%s's %s): %s" % (inv["number"], format(inv["total"] / 100, ",.2f"), inv["created_by"],
                                                              "return" if inv["doc_type"] == "SR" else "bill", reason))
    db.commit()
    return {"ok": True, "number": inv["number"], "kind": "return" if inv["doc_type"] == "SR" else "bill"}


def api_delete(ctx):
    b = ctx.get("body") or {}
    return delete(_db(), ctx["user"], b.get("id"), b.get("reason"))


def _bills_wrap(fn):
    """My bills: each row says whether this user may delete it, and a deleted row says by whom and why."""
    def w(ctx):
        r = fn(ctx)
        if not isinstance(r, dict) or not isinstance(r.get("rows"), list):
            return r
        db, u = _db(), ctx["user"]
        ids = [x["id"] for x in r["rows"]]
        if not ids:
            return r
        inv = {}
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            for row in db.execute("SELECT * FROM invoice WHERE id IN (%s)" % ",".join("?" * len(part)), part):
                inv[row["id"]] = row
        for x in r["rows"]:
            row = inv.get(x["id"])
            if row is None:
                continue
            if x.get("deleted"):
                n = row["narration"] or ""
                k = n.find(" | DELETED by ")
                x["del_note"] = n[k + 3:] if k >= 0 else "Deleted"
                x["can_delete"] = False
            else:
                x["can_delete"] = may_delete(db, u, row) == ""
        return r
    w._v15l = True
    return w


def install(g):
    if g.get("_v15l_posdel"):
        return
    g["_v15l_posdel"] = True
    _G["DB"] = g["DB"]
    if not getattr(I.on_hand, "_v15l", False):
        I.on_hand = _on_hand_wrap(I.on_hand)
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if mt == "GET" and rx.pattern == "^/api/pos2/bills$" and not getattr(fn, "_v15l", False):
            R[i] = (mt, rx, perm, _bills_wrap(fn), appr, lab)
    g["route"]("POST", "/api/pos2/delete", "pos")(api_delete)
