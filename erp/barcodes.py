"""v12w: the company changes a product's barcode from time to time.
Barcode change: the new barcode becomes the item's barcode (labels, purchase); the old barcode keeps working everywhere a barcode
is scanned (counter, bills, purchase, P.O., stock count, search) while old stock is still on the shelf, until it is taken off.
Every change is kept (who, when, old, new).
v12y: a second (alternate) barcode can be added to an item from the item master; both barcodes find the item.
v13f: any number of extra barcodes on one item (some products come with 5 or more); several can be scanned one after another or
pasted at once, and each can be taken off.
v15r: each extra barcode has its quantity (the item's own barcode is always 1): a carton barcode = 6 or 12 pieces. Scanned at the
counter (sale and return) or in the stock audit, it adds that many pieces at once (the cashier does not change the qty).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import re

from .db import ErpError, audit
from . import inventory as I

_G = {}
CODE = re.compile(r"^[0-9A-Za-z\-\.]{3,40}$")


def _db():
    return _G["DB"]


def _now():
    return dt.datetime.now().isoformat(timespec="minutes")


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS item_barcode(id INTEGER PRIMARY KEY, item_id INT NOT NULL, barcode TEXT NOT NULL UNIQUE, added_at TEXT DEFAULT '',
  added_by TEXT DEFAULT '', note TEXT DEFAULT '', active INT DEFAULT 1, removed_at TEXT DEFAULT '', removed_by TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_item_barcode_item ON item_barcode(item_id);
CREATE TABLE IF NOT EXISTS barcode_log(id INTEGER PRIMARY KEY, item_id INT, old TEXT DEFAULT '', new TEXT DEFAULT '', kept INT DEFAULT 0,
  ts TEXT DEFAULT '', by TEXT DEFAULT '', note TEXT DEFAULT '');
""")
    if "qty" not in {r[1] for r in db.execute("PRAGMA table_info(item_barcode)")}:
        db.execute("ALTER TABLE item_barcode ADD COLUMN qty REAL DEFAULT 1")          # v15r: pieces per scan
    db.commit()


def _qty(v):
    """v15r: pieces one scan of an extra barcode stands for (more than 0, up to 3 decimals)."""
    try:
        q = float(str(v if v not in (None, "") else 1).replace(",", "").strip())
    except (TypeError, ValueError):
        raise ErpError("Qty must be a number, e.g. 6 or 12")
    if not (0 < q <= 100000) or round(q, 3) != q:
        raise ErpError("Qty must be more than 0 (up to 3 decimals), e.g. 6 or 12")
    return q


def qty_of(db, code):
    """Pieces for an active extra barcode (1 when not set)."""
    try:
        r = db.execute("SELECT qty FROM item_barcode WHERE barcode=? AND active=1", (str(code or "").strip(),)).fetchone()
    except Exception:
        return 1.0
    return float(r[0]) if r and r[0] else 1.0


def item_by_old(db, code):
    code = str(code or "").strip()
    if not code:
        return None
    return db.execute("SELECT it.* FROM item_barcode b JOIN item it ON it.id=b.item_id WHERE b.barcode=? AND b.active=1 AND it.active=1", (code,)).fetchone()


def _owner(db, code, not_item=None):
    """Which other item uses this code (as its barcode or as a working old barcode)."""
    r = db.execute("SELECT id, name, brand, weight_kg, unit FROM item WHERE barcode=? AND id<>?", (code, not_item or 0)).fetchone()
    if r:
        return r
    return db.execute("SELECT it.id, it.name, it.brand, it.weight_kg, it.unit FROM item_barcode b JOIN item it ON it.id=b.item_id "
                      "WHERE b.barcode=? AND b.active=1 AND b.item_id<>?", (code, not_item or 0)).fetchone()


def info(db, iid):
    it = db.execute("SELECT * FROM item WHERE id=?", (int(iid),)).fetchone()
    if not it:
        raise ErpError("Item not found")
    old = [{"barcode": r["barcode"], "since": r["added_at"], "by": r["added_by"], "note": r["note"] or "", "qty": float(r["qty"] or 1) if "qty" in r.keys() else 1.0}
           for r in db.execute("SELECT * FROM item_barcode WHERE item_id=? AND active=1 ORDER BY id DESC", (it["id"],))]
    log = [{"old": r["old"], "new": r["new"], "kept": bool(r["kept"]), "at": r["ts"], "by": r["by"], "note": r["note"] or ""}
           for r in db.execute("SELECT * FROM barcode_log WHERE item_id=? ORDER BY id DESC LIMIT 30", (it["id"],))]
    return {"id": it["id"], "item": I._label(it), "unit": it["unit"], "barcode": it["barcode"] or "", "old": old, "log": log}


def change(db, user, iid, new, keep_old=True, note=""):
    it = db.execute("SELECT * FROM item WHERE id=?", (int(iid),)).fetchone()
    if not it:
        raise ErpError("Item not found")
    new = str(new or "").strip()
    if not CODE.match(new):
        raise ErpError("Scan or type the new barcode (3 to 40 letters / numbers, no spaces)")
    old = (it["barcode"] or "").strip()
    if new == old:
        raise ErpError("This is already the barcode of %s" % I._label(it))
    o = _owner(db, new, it["id"])
    if o:
        raise ErpError("Barcode %s is already on %s. One barcode can be on one item only." % (new, I._label(o)))
    note = str(note or "").strip()[:200]
    try:
        db.execute("UPDATE item_barcode SET active=0, removed_at=?, removed_by=? WHERE item_id=? AND barcode=?", (_now(), user, it["id"], new))
        db.execute("UPDATE item SET barcode=? WHERE id=?", (new, it["id"]))
        kept = bool(old and keep_old)
        if kept:
            if db.execute("SELECT 1 FROM item_barcode WHERE barcode=?", (old,)).fetchone():
                db.execute("UPDATE item_barcode SET item_id=?, active=1, added_at=?, added_by=?, note=?, removed_at='', removed_by='' WHERE barcode=?",
                           (it["id"], _now(), user, note or "old barcode", old))
            else:
                db.execute("INSERT INTO item_barcode(item_id, barcode, added_at, added_by, note) VALUES(?,?,?,?,?)", (it["id"], old, _now(), user, note or "old barcode"))
        db.execute("INSERT INTO barcode_log(item_id, old, new, kept, ts, by, note) VALUES(?,?,?,?,?,?,?)", (it["id"], old, new, int(kept), _now(), user, note))
        audit(db, user, "item.barcode_change", "%s: %s -> %s%s" % (I._label(it), old or "-", new, " (old kept)" if kept else ""))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return info(db, it["id"])


def add_alt(db, user, iid, code, note="", qty=1):
    """v12y: a second barcode for the same item (both work). The item's own barcode does not change. v15r: qty = pieces per scan."""
    it = db.execute("SELECT * FROM item WHERE id=?", (int(iid),)).fetchone()
    if not it:
        raise ErpError("Item not found")
    code = str(code or "").strip()
    if not CODE.match(code):
        raise ErpError("Scan or type the barcode (3 to 40 letters / numbers, no spaces)")
    if code == (it["barcode"] or "").strip():
        raise ErpError("This is already the barcode of %s" % I._label(it))
    o = _owner(db, code, it["id"])
    if o:
        raise ErpError("Barcode %s is already on %s. One barcode can be on one item only." % (code, I._label(o)))
    if db.execute("SELECT 1 FROM item_barcode WHERE item_id=? AND barcode=? AND active=1", (it["id"], code)).fetchone():
        raise ErpError("Barcode %s is already a barcode of %s" % (code, I._label(it)))
    note = str(note or "").strip()[:200] or "extra barcode"
    q = _qty(qty)
    try:
        if db.execute("SELECT 1 FROM item_barcode WHERE barcode=?", (code,)).fetchone():
            db.execute("UPDATE item_barcode SET item_id=?, active=1, added_at=?, added_by=?, note=?, removed_at='', removed_by='', qty=? WHERE barcode=?",
                       (it["id"], _now(), user, note, q, code))
        else:
            db.execute("INSERT INTO item_barcode(item_id, barcode, added_at, added_by, note, qty) VALUES(?,?,?,?,?,?)", (it["id"], code, _now(), user, note, q))
        db.execute("INSERT INTO barcode_log(item_id, old, new, kept, ts, by, note) VALUES(?,?,?,?,?,?,?)",
                   (it["id"], "", code, 1, _now(), user, note + ("" if q == 1 else " (qty %g)" % q)))
        audit(db, user, "item.barcode_add", "%s: + %s%s" % (I._label(it), code, "" if q == 1 else " = %g" % q))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return info(db, it["id"])


SPLIT = re.compile(r"[\s,;]+")


def add_many(db, user, iid, codes, note="", qty=1):
    """v13f: several extra barcodes for one item at once (no limit). Each is checked on its own: the good ones are saved,
    the others come back with the reason (already on another item, wrong format...)."""
    it = db.execute("SELECT id FROM item WHERE id=?", (int(iid),)).fetchone()
    if not it:
        raise ErpError("Item not found")
    raw = codes if isinstance(codes, list) else [codes]
    seen, todo, qs = set(), [], {}
    for c in raw:
        if isinstance(c, dict):                     # v15r: [{barcode, qty}, ...]
            x = str(c.get("barcode") or "").strip()
            if x and x not in seen:
                seen.add(x)
                todo.append(x)
                qs[x] = c.get("qty")
            continue
        for x in SPLIT.split(str(c or "")):
            x = x.strip()
            if x and x not in seen:
                seen.add(x)
                todo.append(x)
    if not todo:
        raise ErpError("Scan or type the barcode")
    if len(todo) > 300:
        raise ErpError("Up to 300 barcodes at a time")
    added, errors = [], []
    for c in todo:
        try:
            add_alt(db, user, it["id"], c, note, qs.get(c, qty))
            added.append(c)
        except ErpError as e:
            errors.append({"barcode": c, "error": str(e)})
    return {**info(db, it["id"]), "added": added, "errors": errors}


def set_qty(db, user, iid, code, qty):
    """v15r: change the pieces one scan of an extra barcode stands for."""
    code = str(code or "").strip()
    r = db.execute("SELECT * FROM item_barcode WHERE item_id=? AND barcode=? AND active=1", (int(iid), code)).fetchone()
    if not r:
        raise ErpError("This barcode is not an extra barcode of this item")
    q = _qty(qty)
    old = float(r["qty"] or 1)
    if q != old:
        db.execute("UPDATE item_barcode SET qty=? WHERE id=?", (q, r["id"]))
        db.execute("INSERT INTO barcode_log(item_id, old, new, kept, ts, by, note) VALUES(?,?,?,?,?,?,?)",
                   (int(iid), code, code, 1, _now(), user, "qty %g -> %g" % (old, q)))
        audit(db, user, "item.barcode_qty", "%s %s: %g -> %g" % (iid, code, old, q))
        db.commit()
    return info(db, int(iid))


def remove_old(db, user, iid, code):
    code = str(code or "").strip()
    r = db.execute("SELECT * FROM item_barcode WHERE item_id=? AND barcode=? AND active=1", (int(iid), code)).fetchone()
    if not r:
        raise ErpError("This old barcode is not on this item")
    db.execute("UPDATE item_barcode SET active=0, removed_at=?, removed_by=? WHERE id=?", (_now(), user, r["id"]))
    db.execute("INSERT INTO barcode_log(item_id, old, new, kept, ts, by, note) VALUES(?,?,?,?,?,?,?)", (int(iid), code, "", 0, _now(), user, "old barcode taken off"))
    audit(db, user, "item.barcode_old_off", "%s %s" % (iid, code))
    db.commit()
    return info(db, int(iid))


def find(db, code):
    code = str(code or "").strip()
    it = db.execute("SELECT * FROM item WHERE barcode=?", (code,)).fetchone() if code else None
    old = False
    if not it:
        it = item_by_old(db, code)
        old = bool(it)
    if not it:
        raise ErpError("Barcode %s is not on any item" % code)
    return {**info(db, it["id"]), "by_old": old}


# ---------------------------------------------------------------- wraps: an old barcode works wherever a barcode is scanned
def _item_by_wrap(orig):
    def _item_by(db, barcode=None, item_id=None):
        try:
            return orig(db, barcode, item_id)
        except ErpError:
            if item_id in (None, "") and barcode:
                it = item_by_old(db, barcode)
                if it:
                    return it
            raise
    _item_by._v12w = True
    return _item_by


def _lookup_wrap(orig):
    def lookup(db, barcode):
        try:
            return orig(db, barcode)
        except ErpError:
            it = item_by_old(db, barcode)
            if it and it["barcode"]:
                return orig(db, it["barcode"])
            raise
    lookup._v12w = True
    return lookup


def _update_wrap(orig):
    def update_item(db, user, item_id, sale_price=None, reorder_level=None, active=None, barcode=None):
        if barcode not in (None, ""):
            r = db.execute("SELECT it.name, it.brand, it.weight_kg, it.unit, b.item_id FROM item_barcode b JOIN item it ON it.id=b.item_id WHERE b.barcode=? AND b.active=1",
                           (str(barcode).strip(),)).fetchone()
            if r and r["item_id"] != int(item_id):
                raise ErpError("This barcode is the old barcode of %s" % I._label(r))
            if r:
                db.execute("UPDATE item_barcode SET active=0, removed_at=?, removed_by=? WHERE barcode=?", (_now(), user, str(barcode).strip()))
        return orig(db, user, item_id, sale_price, reorder_level, active, barcode)
    update_item._v12w = True
    return update_item


def _create_wrap(orig):
    """v12y: a new item cannot take a barcode that already finds another item (as its 2nd or old barcode)."""
    def create_item(db, user, name, *a, **k):
        bc = k.get("barcode") if "barcode" in k else (a[5] if len(a) > 5 else "")
        bc = str(bc or "").strip()
        if bc:
            r = item_by_old(db, bc)
            if r:
                raise ErpError("Barcode %s is already on %s" % (bc, I._label(r)))
        return orig(db, user, name, *a, **k)
    create_item._v12w = True
    return create_item


def _version_wrap(orig):
    """v12y: the items list on the screens is fetched again when a 2nd / old barcode is added or taken off."""
    def items_version(db):
        v = orig(db)
        try:
            n = db.execute("SELECT COUNT(*), COALESCE(MAX(id),0), COALESCE(SUM(active),0), COALESCE(MAX(removed_at),'') FROM item_barcode").fetchone()
            return v + "-%s-%s-%s-%s" % tuple(n)
        except Exception:
            return v
    items_version._v12w = True
    return items_version


def _items_wrap(orig):
    def items(ctx):
        out = orig(ctx)
        try:
            old, qty = {}, {}
            for r in _db().execute("SELECT item_id, barcode, qty FROM item_barcode WHERE active=1"):
                old.setdefault(r[0], []).append(r[1])
                if r[2] and abs(float(r[2]) - 1) > 1e-9:           # v15r: the barcodes that add more than 1
                    qty.setdefault(r[0], {})[r[1]] = float(r[2])
            if old and isinstance(out, list):
                for x in out:
                    if isinstance(x, dict) and x.get("id") in old:
                        x["old_barcodes"] = " ".join(old[x["id"]])
                        if x["id"] in qty:
                            x["alt_qty"] = qty[x["id"]]
        except Exception:
            pass
        return out
    items._v12w = True
    return items


def _check_alts(db, alts, main=""):
    """v15r: the extra barcodes typed on Add item, checked before the item is made (so nothing is half saved)."""
    out, seen = [], set()
    for a in alts if isinstance(alts, list) else []:
        c = str((a or {}).get("barcode") if isinstance(a, dict) else a or "").strip()
        if not c:
            continue
        if not CODE.match(c):
            raise ErpError("Alternate barcode %s: 3 to 40 letters / numbers, no spaces" % c)
        if c == str(main or "").strip():
            raise ErpError("Alternate barcode %s is the same as the main barcode" % c)
        if c in seen:
            continue
        o = _owner(db, c)
        if o:
            raise ErpError("Alternate barcode %s is already on %s. One barcode can be on one item only." % (c, I._label(o)))
        seen.add(c)
        out.append({"barcode": c, "qty": _qty((a or {}).get("qty") if isinstance(a, dict) else 1)})
    return out


def _new_item_wrap(fn):
    """v15r: Add item can bring its alternate barcodes, each with its qty: [{barcode, qty}]."""
    def w(ctx):
        b = ctx.get("body") if isinstance(ctx.get("body"), dict) else {}
        alts = _check_alts(_db(), b.get("alt_barcodes"), b.get("barcode")) if b.get("alt_barcodes") else []
        res = fn(ctx)
        if alts and isinstance(res, dict) and res.get("id") and not res.get("pending"):
            r = add_many(_db(), ctx["user"]["username"], int(res["id"]), alts, "added with the item")
            res = dict(res, alt_added=r["added"], alt_errors=r["errors"])
        return res
    w._v15r = True
    return w


def _search_wrap(orig):
    def search(ctx):
        out = orig(ctx)
        if not out:
            v = (ctx.get("q") or {}).get("q")
            q = (v[0] if isinstance(v, list) else v) or ""
            it = item_by_old(_db(), q.strip())
            if it and it["barcode"]:
                ctx["q"] = dict(ctx.get("q") or {}); ctx["q"]["q"] = [it["barcode"]]
                out = orig(ctx)
        return out
    search._v12w = True
    return search


# ---------------------------------------------------------------- routes
def _body(ctx):
    b = ctx.get("body")
    return b if isinstance(b, dict) else {}


def api_info(ctx):
    return info(_db(), int(ctx["m"].group(1)))


def api_change(ctx):
    b = _body(ctx)
    return change(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), b.get("barcode"), b.get("keep_old", True) not in (False, 0, "0", "no"), b.get("note"))


def api_add(ctx):
    b = _body(ctx)
    return add_alt(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), b.get("barcode"), b.get("note"), b.get("qty", 1))


def api_add_many(ctx):
    b = _body(ctx)
    return add_many(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), b.get("barcodes") or b.get("barcode"), b.get("note"), b.get("qty", 1))


def api_qty(ctx):
    b = _body(ctx)
    return set_qty(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), b.get("barcode"), b.get("qty"))


def api_remove(ctx):
    return remove_old(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), _body(ctx).get("barcode"))


def api_find(ctx):
    v = (ctx.get("q") or {}).get("code")
    return find(_db(), (v[0] if isinstance(v, list) else v) or "")


def install(g):
    if g.get("_v12w_barcodes"):
        return
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    try:
        from . import ext11 as X
        if not getattr(X.items_version, "_v12w", False):
            X.items_version = _version_wrap(X.items_version)
        for pth in (r"/api/items/\d+/barcode-change", r"/api/items/\d+/barcode-old/remove", r"/api/items/\d+/barcode-add", r"/api/items/\d+/barcode-add-many"):
            if pth not in X.PURCHASER_OK:
                X.PURCHASER_OK.append(pth)
    except Exception:
        pass
    from . import counters as C
    if not getattr(C._item_by, "_v12w", False):
        C._item_by = _item_by_wrap(C._item_by)
    try:
        from . import pos as P
        if not getattr(P.lookup, "_v12w", False):
            P.lookup = _lookup_wrap(P.lookup)
    except Exception:
        pass
    if not getattr(I.update_item, "_v12w", False):
        I.update_item = _update_wrap(I.update_item)
    if not getattr(I.create_item, "_v12w", False):
        I.create_item = _create_wrap(I.create_item)
    R = g["ROUTES"]
    for i, rt in enumerate(R):
        if not (isinstance(rt, tuple) and hasattr(rt[1], "pattern")) or getattr(rt[3], "_v12w", False):
            continue
        if rt[0] == "GET" and rt[1].pattern == "^/api/items$":
            R[i] = (rt[0], rt[1], rt[2], _items_wrap(rt[3])) + tuple(rt[4:])
        elif rt[0] == "GET" and rt[1].pattern == "^/api/counter/search$":
            R[i] = (rt[0], rt[1], rt[2], _search_wrap(rt[3])) + tuple(rt[4:])
    for i, rt in enumerate(R):
        if isinstance(rt, tuple) and hasattr(rt[1], "pattern") and rt[0] == "POST" and rt[1].pattern == "^/api/items$" and not getattr(rt[3], "_v15r", False):
            R[i] = (rt[0], rt[1], rt[2], _new_item_wrap(rt[3])) + tuple(rt[4:])
    route = g["route"]
    route("GET", "/api/items/(\\d+)/barcodes", "view")(api_info)
    route("POST", "/api/items/(\\d+)/barcode-change", "barcode")(api_change)
    route("POST", "/api/items/(\\d+)/barcode-old/remove", "barcode")(api_remove)
    route("POST", "/api/items/(\\d+)/barcode-add", "barcode")(api_add)
    route("POST", "/api/items/(\\d+)/barcode-add-many", "barcode")(api_add_many)
    route("POST", "/api/items/(\\d+)/barcode-qty", "barcode")(api_qty)
    route("GET", "/api/items/by-code", "view")(api_find)
    from .counters import ui_file
    route("GET", "/ui/(barcodes\\.js)")(ui_file)
    g["_v12w_barcodes"] = True
