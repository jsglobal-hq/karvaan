"""v15i: POS while the opening stock audit is still running.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

While a stock audit is not yet posted as opening stock, the counters sell only items that are already counted in it (or that have
stock in the books, e.g. a purchase). An item sold before it is counted would be counted after the sale and then cut again, so its
stock would come out short. Owner switch: setting pos_needs_count = 0 turns this off.
A POS sale without stock is costed at the item's last purchase rate; an item never bought yet (stock still in the audit) is now costed
at the audit's purchase price, so the day's profit is right and the opening stock value comes out right when the audit is posted.
v15k: a barcode the stock audit counted under another ERP item (the audit list made its own item for it, while the barcode is still on an
older ERP item that has no stock and no count), or a barcode that is only in the audit list, scans at the counters as the counted item, so
the counter sells what the audit counted."""
from decimal import Decimal

from .db import ErpError, setting

_G = {}


def _db():
    return _G["DB"]


def unposted(db):
    return db.execute("SELECT 1 FROM audit_session WHERE status IN ('open','done') LIMIT 1").fetchone() is not None


def counted(db, item_id):
    return db.execute("SELECT COALESCE(SUM(l.qty),0) FROM audit_line l JOIN audit_item a ON a.id=l.aitem_id "
                      "JOIN audit_session s ON s.id=l.session_id WHERE a.item_id=? AND s.status IN ('open','done')",
                      (item_id,)).fetchone()[0]


def has_stock_in(db, item_id):
    return db.execute("SELECT 1 FROM stock_move WHERE item_id=? AND qty>0 LIMIT 1", (item_id,)).fetchone() is not None


def check(db, it):
    """Stop the sale of an item not counted yet while the audit runs."""
    if setting(db, "pos_needs_count", "1") == "0" or not unposted(db):
        return
    if has_stock_in(db, it["id"]) or counted(db, it["id"]) > 0:
        return
    from . import inventory as I
    raise ErpError("%s is not counted in the stock audit yet. Count it first, then it can be sold." % I._label(it))


def audit_price(db, item_id):
    """Purchase price of one unit (paisa) from the stock audit list: the counted line first."""
    r = db.execute("SELECT a.purchase FROM audit_item a WHERE a.item_id=? AND a.purchase>0 "
                   "ORDER BY EXISTS(SELECT 1 FROM audit_line l WHERE l.aitem_id=a.id) DESC, a.id DESC LIMIT 1", (item_id,)).fetchone()
    return r[0] if r else 0


def audit_owner(db, code, not_id=None):
    """v15k: the ERP item the stock audit counted this barcode under (the one with the biggest count, or with stock)."""
    rows = db.execute("SELECT a.item_id, COALESCE(SUM(CASE WHEN s.status IN ('open','done') THEN l.qty ELSE 0 END),0) q FROM audit_item a "
                      "LEFT JOIN audit_line l ON l.aitem_id=a.id LEFT JOIN audit_session s ON s.id=l.session_id "
                      "WHERE a.barcode=? AND a.active=1 AND a.item_id IS NOT NULL AND a.item_id<>? GROUP BY a.item_id ORDER BY q DESC, a.item_id",
                      (code, not_id or 0)).fetchall()
    for r in rows:
        it = db.execute("SELECT * FROM item WHERE id=? AND active=1", (r[0],)).fetchone()
        if it and (r[1] > 0 or has_stock_in(db, it["id"])):
            return it
    return None


def _item_by_wrap(orig):
    def _item_by(db, barcode=None, item_id=None):
        code = str(barcode or "").strip()
        by_code = item_id in (None, "") and bool(code)
        try:
            it = orig(db, barcode, item_id)
        except ErpError:
            if by_code:
                a = audit_owner(db, code)
                if a is not None:
                    return a
            raise
        if by_code and not has_stock_in(db, it["id"]) and counted(db, it["id"]) <= 0:
            a = audit_owner(db, code, it["id"])
            if a is not None:
                return a
        return it
    _item_by._v15k = True
    return _item_by


def _quiet(fn):
    """While the audit runs every counter sale is 'without stock' (the count is not posted yet): no note to the cashier for it."""
    def wrapped(ctx):
        r = fn(ctx)
        if isinstance(r, dict) and r.get("warnings") and unposted(_db()):
            r["warnings"] = [w for w in r["warnings"] if "sold without stock" not in str(w)]
        return r
    return wrapped


def install(g):
    if g.get("_v15i_auditlock"):
        return
    g["_v15i_auditlock"] = True
    _G["DB"] = g["DB"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(g["ROUTES"]):
        if mt == "POST" and rx.pattern in ("^/api/pos2/sale$", "^/api/counter/sale$"):
            g["ROUTES"][i] = (mt, rx, perm, _quiet(fn), appr, lab)
    from . import counters as C
    from . import inventory as I
    if not getattr(C._checked, "_v15i", False):
        old = C._checked

        def _checked(bk, it, counter):
            check(_db(), it)
            return old(bk, it, counter)
        _checked._v15i = True
        C._checked = _checked
    if not getattr(C._item_by, "_v15k", False):
        C._item_by = _item_by_wrap(C._item_by)
    if not getattr(I.last_cost, "_v15i", False):
        old_lc = I.last_cost

        def last_cost(db, item_id, qty):
            c = old_lc(db, item_id, qty)
            if c:
                return c
            p = audit_price(db, item_id)
            return int((Decimal(p) * Decimal(qty) / 1000).quantize(Decimal("1"))) if p else 0
        last_cost._v15i = True
        I.last_cost = last_cost
