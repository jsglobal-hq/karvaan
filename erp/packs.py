"""v15h: Item Barcode Printing - weight packs of a KG item.

- Stock > Item Barcode Printing: choose the item, the weight (1 KG, 500 GM, 250 GM, 100 GM ...) and how many labels, then Print.
  38 x 28 mm labels: item name, weight, barcode and its number. Nothing is billed (no invoice).
- The stock stays ONE item in KG. Each item + weight has one permanent barcode, made from the two numbers:
      2 + item number (8 digits) + grams (5 digits)      e.g. 2 00009874 00500 = item 9874, 500 GM
  so the shop server and the online site always make the same barcode for the same item + weight (online or not).
- Scanned at the POS (sale and return), in the stock audit and in a purchase bill, a 500 GM barcode is 0.5 KG of its item:
  the KG rate x 0.5, and 0.5 KG off (or onto) the stock. The quantity typed after the scan is the number of packets.
- "Item's own barcode" prints labels with the item's normal barcode (any item); an item without a barcode first gets the
  ERP's own number (2000 + item number), the same as Items > Auto barcodes.
- v17t: a printed weight label always means its own item + weight. No item can take a weight label's code as its own or
  extra barcode (it is refused with a clear message), and even if one ever does (an import, an old copy of the program),
  the scan still goes to the label's item. (02-11-2026: the 1 KG SUGAR label had been typed in as the barcode of
  "SUGAR 1KG", so the counters billed the wrong item.)
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import functools
import inspect
import re
import sys

from .db import ErpError, audit, qn, rs, to_milli
from . import inventory as I

_G = {}
RX = re.compile(r"^2(\d{8})(\d{5})$")
MAX_G = 50000                                   # 50 KG: above that it is a bag, not a packet
WEIGHTS = [1000, 500, 250, 100, 2000, 5000, 200, 50]
MARK = "packs"                                   # the screens that know packets send ?packs=1 (an old copy of the page gets a clear message)
OLD_PAGE = "This is a weight packet barcode. Press Ctrl+F5 once (the page is old), then scan it again."


def _db():
    return _G["DB"]


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS item_pack(id INTEGER PRIMARY KEY, item_id INT NOT NULL, grams INT NOT NULL, barcode TEXT NOT NULL,
  added_at TEXT DEFAULT '', added_by TEXT DEFAULT '', labels INT DEFAULT 0, last_at TEXT DEFAULT '', active INT DEFAULT 1);
CREATE INDEX IF NOT EXISTS ix_item_pack_code ON item_pack(barcode);
CREATE INDEX IF NOT EXISTS ix_item_pack_item ON item_pack(item_id);
""")
    db.commit()


# ---------------------------------------------------------------- the barcode of an item + weight
def code_for(item_id, grams):
    return "2%08d%05d" % (int(item_id), int(grams))


def weight_label(grams):
    g = int(grams)
    if g >= 1000:
        return ("%.3f" % (g / 1000.0)).rstrip("0").rstrip(".") + " KG"
    return "%d GM" % g


def plain_name(it):
    """The name on a weight label: name and brand, without the item's own '1 kg' (the label shows its own weight)."""
    return ("%s %s" % (it["name"] or "", it["brand"] or "")).strip()


def is_kg(it):
    return str(it["unit"] or "").strip().lower() in ("kg", "kgs", "kilo")


def plain_owner(db, code):
    """The item that has this code as its own or extra barcode (a normal barcode, not a packet)."""
    r = db.execute("SELECT * FROM item WHERE barcode=? ORDER BY active DESC, id LIMIT 1", (code,)).fetchone()
    if r:
        return r
    return db.execute("SELECT it.* FROM item_barcode b JOIN item it ON it.id=b.item_id WHERE b.barcode=? AND b.active=1", (code,)).fetchone()


def unit_word(it):
    u = str(it["unit"] or "").strip().lower()
    return {"piece": "PCS", "pcs": "PCS", "kg": "KG", "kgs": "KG", "kilo": "KG"}.get(u, u.upper() or "PCS")


def alt_qty(db, code):
    """v15r: an extra barcode of an item with its own quantity (a carton barcode = 6 or 12 pieces) -> the same shape as a weight
    packet (kg = pieces per scan), so the counter, the return and the stock audit treat it the same way. None for qty 1."""
    try:
        r = db.execute("SELECT b.qty AS bq, b.item_id AS iid FROM item_barcode b JOIN item it ON it.id=b.item_id WHERE b.barcode=? AND b.active=1 AND it.active=1",
                       (code,)).fetchone()
    except Exception:
        return None
    if not r or not r["bq"] or abs(float(r["bq"]) - 1) < 1e-9:
        return None
    q = float(r["bq"])
    it = db.execute("SELECT * FROM item WHERE id=?", (r["iid"],)).fetchone()
    return {"item": it, "grams": int(round(q * 1000)), "kg": q, "label": ("%g %s" % (q, unit_word(it))), "barcode": code, "qty_pack": True}


def label_code(db, code):
    """v17t: a weight label made by Item Barcode Printing (kept in item_pack) -> (its item, grams); None for any other code."""
    code = str(code or "").strip()
    if not code or not RX.match(code):
        return None
    try:
        r = db.execute("SELECT item_id, grams FROM item_pack WHERE barcode=? AND active=1 ORDER BY id LIMIT 1", (code,)).fetchone()
    except Exception:
        return None
    if not r or not (0 < int(r["grams"] or 0) <= MAX_G):
        return None
    it = db.execute("SELECT * FROM item WHERE id=? AND active=1", (r["item_id"],)).fetchone()
    if not it or not is_kg(it):
        return None
    return it, int(r["grams"])


def label_clash(db, code, item_id=None):
    """v17t: why this code cannot be an item's own or extra barcode ("" = it can). A printed weight label belongs to its
    item + weight only; an unprinted label number of another KG item is kept free for its label."""
    code = str(code or "").strip()
    if not code:
        return ""
    lab = label_code(db, code)
    if lab:
        it, g = lab
        return ("Barcode %s is the %s weight label of %s. A weight label cannot be the barcode of an item. "
                "Scan the item's own barcode, or leave it empty." % (code, weight_label(g), plain_name(it)))
    m = RX.match(code)
    if not m:
        return ""
    iid, g = int(m.group(1)), int(m.group(2))
    try:
        same = int(item_id or 0) == iid
    except (TypeError, ValueError):
        same = False
    if same or not (0 < g <= MAX_G):
        return ""
    it = db.execute("SELECT * FROM item WHERE id=? AND active=1", (iid,)).fetchone()
    if it and is_kg(it):
        return ("Barcode %s is the number of the %s weight label of %s. Use another barcode for this item."
                % (code, weight_label(g), plain_name(it)))
    return ""


def parse(db, code):
    """A weight packet barcode -> {item, grams, kg, label, barcode}; v15r: an extra barcode with a qty -> the same shape;
    None for every other code. v17t: a printed weight label comes first, whatever else has the same code."""
    code = str(code or "").strip()
    lab = label_code(db, code) if code else None
    if lab:
        it, g = lab
        return {"item": it, "grams": g, "kg": g / 1000.0, "label": weight_label(g), "barcode": code}
    q = alt_qty(db, code) if code else None
    if q:
        return q
    m = RX.match(code)
    if not m:
        return None
    iid, g = int(m.group(1)), int(m.group(2))
    if not (0 < g <= MAX_G) or plain_owner(db, code):
        return None
    it = db.execute("SELECT * FROM item WHERE id=? AND active=1", (iid,)).fetchone()
    if not it or not is_kg(it):
        return None
    return {"item": it, "grams": g, "kg": g / 1000.0, "label": weight_label(g), "barcode": code}


def info(p):
    out = {"pack_g": p["grams"], "pack_kg": p["kg"], "pack_label": p["label"], "pack_code": p["barcode"]}
    if p.get("qty_pack"):                       # v15r: pieces, not KG - the screens word it as "1 scan = 6 PCS"
        out.update(pack_qty=True, pack_unit=unit_word(p["item"]))
    return out


def _item(db, item_id):
    try:
        iid = int(item_id)
    except (TypeError, ValueError):
        raise ErpError("Choose the item from the list")
    it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
    if not it:
        raise ErpError("Item not found")
    if not it["active"]:
        raise ErpError("%s is not active" % I._label(it))
    return it


def _grams(v):
    try:
        g = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        raise ErpError("Choose the weight")
    if g != int(g) or g < 0 or g > MAX_G:
        raise ErpError("Weight must be whole grams, up to %d (%s)" % (MAX_G, weight_label(MAX_G)))
    return int(g)


def packs_of(db, item_id):
    return [{"grams": r["grams"], "weight": weight_label(r["grams"]), "barcode": r["barcode"], "added_at": r["added_at"], "added_by": r["added_by"],
             "labels": r["labels"] or 0, "last_at": r["last_at"] or r["added_at"]}
            for r in db.execute("SELECT grams, barcode, MIN(added_at) added_at, MIN(added_by) added_by, SUM(labels) labels, MAX(last_at) last_at "
                                "FROM item_pack WHERE item_id=? AND active=1 GROUP BY grams ORDER BY grams DESC", (int(item_id),))]


def item_info(db, item_id):
    it = _item(db, item_id)
    return {"item": {"id": it["id"], "name": it["name"], "label": I._label(it), "pack_name": plain_name(it), "unit": it["unit"], "barcode": it["barcode"] or "",
                     "kg": is_kg(it), "sale_price": rs(it["sale_price"])},
            "packs": packs_of(db, it["id"]) if is_kg(it) else [], "weights": [{"grams": g, "weight": weight_label(g)} for g in WEIGHTS]}


def make(db, user, item_id, grams, count):
    """The barcode to print (made the first time, the same ever after) and a note of the labels printed."""
    it = _item(db, item_id)
    g = _grams(grams)
    try:
        n = int(str(count).strip())
    except (TypeError, ValueError):
        raise ErpError("How many labels? Type a number")
    if not 1 <= n <= 1000:
        raise ErpError("Labels: 1 to 1000 at a time")
    lab = I._label(it)
    if g == 0:                                                       # the item's own barcode
        code = (it["barcode"] or "").strip()
        made = False
        if not code:
            code = "2000%08d" % it["id"]
            while plain_owner(db, code):
                code += "1"
            I.update_item(db, user, it["id"], barcode=code)
            made = True
        audit(db, user, "label.print", "%s: own barcode %s x %d" % (lab, code, n))
        db.commit()
        return {"item_id": it["id"], "item": lab, "name": it["name"], "barcode": code, "grams": 0, "weight": "", "count": n, "new": made,
                "unit": it["unit"]}
    if not is_kg(it):
        raise ErpError("%s is kept in %s, not in KG. Weight labels are only for KG items. Choose \"Item's own barcode\", "
                       "or change the item's unit to kg first." % (lab, it["unit"]))
    code = code_for(it["id"], g)
    o = plain_owner(db, code)
    if o:
        raise ErpError("Barcode %s is already the barcode of %s. Tell the developer." % (code, I._label(o)))
    now = _now()
    r = db.execute("SELECT id FROM item_pack WHERE barcode=? AND active=1 ORDER BY id LIMIT 1", (code,)).fetchone()
    if r:
        db.execute("UPDATE item_pack SET labels=COALESCE(labels,0)+?, last_at=? WHERE id=?", (n, now, r[0]))
    else:
        db.execute("INSERT INTO item_pack(item_id, grams, barcode, added_at, added_by, labels, last_at) VALUES(?,?,?,?,?,?,?)",
                   (it["id"], g, code, now, user, n, now))
    audit(db, user, "label.print", "%s %s: %s x %d" % (lab, weight_label(g), code, n))
    db.commit()
    return {"item_id": it["id"], "item": plain_name(it), "name": it["name"], "barcode": code, "grams": g, "weight": weight_label(g), "count": n,
            "new": not r, "unit": it["unit"], "kg_rate": rs(it["sale_price"])}


def recent(db, limit=40):
    return [{"item_id": r["item_id"], "item": plain_name(r), "grams": r["grams"], "weight": weight_label(r["grams"]), "barcode": r["barcode"],
             "labels": r["labels"] or 0, "last_at": r["last_at"] or r["added_at"], "by": r["added_by"]}
            for r in db.execute("SELECT p.*, it.name, it.brand, it.weight_kg FROM item_pack p JOIN item it ON it.id=p.item_id WHERE p.active=1 "
                                "ORDER BY COALESCE(NULLIF(p.last_at,''), p.added_at) DESC, p.id DESC LIMIT ?", (int(limit),))]


# ---------------------------------------------------------------- the screens that scan: a packet = its weight in KG
def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    v = v[0] if isinstance(v, list) else v
    return v if v not in (None, "") else None


def _with_q(ctx, **kw):
    q = dict(ctx.get("q") or {})
    for k, v in kw.items():
        if v is None:
            q.pop(k, None)
        else:
            q[k] = [str(v)]
    c = dict(ctx)
    c["q"] = q
    return c


def _knows(ctx):
    return _q(ctx, MARK) == "1" or str((ctx.get("body") or {}).get(MARK) or "") == "1"


def _pos_lookup(fn):
    """POS sale scan: the item at its KG rate, with the packet's weight (the screen makes the line 0.5 KG per packet)."""
    def w(ctx):
        code = _q(ctx, "barcode")
        p = parse(_db(), code) if code and not _q(ctx, "item_id") else None
        if not p:
            return fn(ctx)
        if not _knows(ctx):
            raise ErpError(OLD_PAGE)
        out = fn(_with_q(ctx, barcode=None, item_id=p["item"]["id"]))
        if isinstance(out, dict):
            out.update(info(p))
            out["barcode"] = p["barcode"]
            if not p.get("qty_pack"):
                out["item"] = plain_name(p["item"])
            out["item_kg_barcode"] = p["item"]["barcode"] or ""
        return out
    w._v15h = True
    return w


def _pos_return_item(fn):
    def w(ctx):
        code = _q(ctx, "barcode")
        p = parse(_db(), code) if code and not _q(ctx, "item_id") else None
        if not p:
            return fn(ctx)
        if not _knows(ctx):
            raise ErpError(OLD_PAGE)
        out = fn(_with_q(ctx, barcode=None, item_id=p["item"]["id"]))
        if isinstance(out, dict):
            out.update(info(p))
            out["barcode"] = p["barcode"]
            if not p.get("qty_pack"):
                out["item"] = "%s (%s)" % (plain_name(p["item"]), p["item"]["unit"])
        return out
    w._v15h = True
    return w


def _audit_look(fn):
    """Stock audit scan: the packet finds its item's audit row (made from the ERP item when the audit list has none)."""
    def w(ctx):
        code = _q(ctx, "code")
        p = parse(_db(), code) if code else None
        if not p:
            return fn(ctx)
        db = _db()
        if not _knows(ctx):
            raise ErpError(OLD_PAGE)
        it = p["item"]
        main = (it["barcode"] or "").strip()
        out = None
        if main:
            out = fn(_with_q(ctx, code=main))
            if isinstance(out, dict):
                out["items"] = [x for x in out.get("items") or [] if x.get("item_id") == it["id"]]
        if not out or not out.get("items"):
            from . import opscan as OS
            s = OS._session(db, _q(ctx, "session"))
            a = db.execute("SELECT * FROM audit_item WHERE item_id=? AND active=1 ORDER BY id LIMIT 1", (it["id"],)).fetchone()
            if not a:
                cur = db.execute("INSERT INTO audit_item(barcode, name, purchase, sale, item_id, added_by, added_at) VALUES(?,?,?,?,?,?,?)",
                                 (main, I._label(it).upper(), None, it["sale_price"] or None, it["id"], "(from ERP)", _now()))
                db.commit()
                a = db.execute("SELECT * FROM audit_item WHERE id=?", (cur.lastrowid,)).fetchone()
            t, n = OS._total(db, s["id"], a["id"])
            out = {"code": code, "found": True, "items": OS._with_rates(db, [{**OS._ai(a), "total": qn(t), "entries": n}])}
        out["code"] = p["barcode"]
        for x in out["items"]:
            x.update(info(p))
        return out
    w._v15h = True
    return w


def _audit_add(fn):
    """Stock audit qty after a packet scan = number of packets; the count goes up by packets x weight (KG)."""
    def w(ctx):
        b = ctx.get("body") if isinstance(ctx.get("body"), dict) else {}
        p = parse(_db(), b.get("barcode")) if b.get("barcode") else None
        if not p:
            return fn(ctx)
        a = _db().execute("SELECT item_id FROM audit_item WHERE id=?", (int(b.get("aitem_id") or 0),)).fetchone()
        if not a or a["item_id"] != p["item"]["id"]:
            return fn(ctx)
        from . import opscan as OS
        packets = OS._qty(b.get("qty"))                             # milli-packets (checks the number)
        kg = int(round(packets * p["grams"] / 1000.0))              # milli-KG
        if kg == 0:
            raise ErpError("Qty is too small")
        nb = dict(b)
        nb["qty"] = "%.3f" % (kg / 1000.0)
        c = dict(ctx)
        c["body"] = nb
        out = fn(c)
        if isinstance(out, dict):
            out.update(info(p))
            out["packets"] = qn(packets)
        return out
    w._v15h = True
    return w


# ---------------------------------------------------------------- routes
def api_item(ctx):
    v = _q(ctx, "item_id")
    if not v:
        raise ErpError("Choose the item")
    return item_info(_db(), v)


def api_make(ctx):
    b = ctx.get("body") if isinstance(ctx.get("body"), dict) else {}
    return make(_db(), ctx["user"]["username"], b.get("item_id"), b.get("grams"), b.get("count"))


def api_recent(ctx):
    return recent(_db())


def api_code(ctx):
    """What a scanned code is: a weight packet (item + weight) or an item's normal barcode."""
    code = (_q(ctx, "code") or "").strip()
    db = _db()
    p = parse(db, code)
    if p:
        return {"code": code, "pack": True, "item_id": p["item"]["id"], "item": I._label(p["item"]), **info(p)}
    it = plain_owner(db, code)
    if it:
        return {"code": code, "pack": False, "item_id": it["id"], "item": I._label(it), "unit": it["unit"]}
    raise ErpError("Barcode %s is not on any item" % code)


def _rewrap(g, method, pattern, make_fn):
    R = g["ROUTES"]
    for i, rt in enumerate(R):
        if rt[0] == method and rt[1].pattern == "^" + pattern + "$" and not getattr(rt[3], "_v15h", False):
            R[i] = (rt[0], rt[1], rt[2], make_fn(rt[3])) + tuple(rt[4:])
            return True
    return False


def _arg(sig, a, k, name, default=None):
    try:
        return sig.bind_partial(*a, **k).arguments.get(name, default)
    except TypeError:
        return k.get(name, default)


def _guard_update(orig):
    """I.update_item: refuse a weight label as the item's barcode."""
    sig = inspect.signature(orig)

    @functools.wraps(orig)
    def update_item(*a, **k):
        bc = _arg(sig, a, k, "barcode")
        if bc not in (None, ""):
            why = label_clash(_arg(sig, a, k, "db"), bc, _arg(sig, a, k, "item_id"))
            if why:
                raise ErpError(why)
        return orig(*a, **k)
    update_item._v17t = True
    return update_item


def _guard_create(orig):
    """I.create_item(db, user, name, brand, unit, weight_kg, sale_price, reorder_level, barcode, ...): a new item cannot take a label."""
    @functools.wraps(orig)
    def create_item(db, user, name, *a, **k):
        bc = k.get("barcode") if "barcode" in k else (a[5] if len(a) > 5 else "")
        why = label_clash(db, bc, None) if str(bc or "").strip() else ""
        if why:
            raise ErpError(why)
        return orig(db, user, name, *a, **k)
    create_item._v17t = True
    return create_item


def _guard_code(orig, pos):
    """barcodes.change(db, user, iid, new, ...) / barcodes.add_alt(db, user, iid, code, ...): the same check."""
    @functools.wraps(orig)
    def run(db, user, iid, *a, **k):
        code = a[0] if a else (k.get("new") if "new" in k else k.get("code"))
        why = label_clash(db, code, iid) if str(code or "").strip() else ""
        if why:
            raise ErpError(why)
        return orig(db, user, iid, *a, **k)
    run._v17t = True
    return run


def guard_install():
    """v17t: put the weight-label check on every place an item gets a barcode."""
    if not getattr(I.update_item, "_v17t", False):
        I.update_item = _guard_update(I.update_item)
    if not getattr(I.create_item, "_v17t", False):
        I.create_item = _guard_create(I.create_item)
    try:
        from . import barcodes as B
        for nm in ("change", "add_alt"):
            f = getattr(B, nm, None)
            if f is not None and not getattr(f, "_v17t", False):
                setattr(B, nm, _guard_code(f, 3))
    except Exception:
        pass


def clashes(db):
    """v17t: printed weight labels that some item also has as its own or extra barcode (should always be empty)."""
    out = []
    for r in db.execute("SELECT p.barcode, p.item_id, p.grams FROM item_pack p WHERE p.active=1").fetchall():
        o = db.execute("SELECT id, name FROM item WHERE barcode=? AND id<>0", (r["barcode"],)).fetchone() or \
            db.execute("SELECT it.id, it.name FROM item_barcode b JOIN item it ON it.id=b.item_id WHERE b.barcode=? AND b.active=1", (r["barcode"],)).fetchone()
        if o:
            out.append("%s (%s label of item %s) is also the barcode of %s %s" % (r["barcode"], weight_label(r["grams"]), r["item_id"], o["id"], o["name"]))
    return out


def install(g):
    if g.get("_v15h_packs"):
        return
    try:                                                            # v17t: weight labels can never be an item's barcode
        guard_install()
        ensure(g["DB"])                                             # a brand-new database has no item_pack table yet
        for line in clashes(g["DB"]):
            sys.stderr.write("v17t weight label clash: %s\n" % line)
    except Exception:
        import traceback as _tb
        sys.stderr.write("v17t weight label guard not loaded: " + _tb.format_exc())
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    try:                                                            # the new table goes to the other computer from the first row
        if g["DB"].execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name LIKE 'sync_i_%' LIMIT 1").fetchone():
            from . import sync as S                                 # (only where the sync is on; it adds the table's triggers)
            S.triggers(g["DB"])
    except Exception:
        pass
    route = g["route"]
    route("GET", "/api/packs/item", "barcode")(api_item)
    route("POST", "/api/packs/make", "barcode")(api_make)
    route("GET", "/api/packs/recent", "barcode")(api_recent)
    route("GET", "/api/packs/code", "view")(api_code)
    from .counters import ui_file
    route("GET", "/ui/(packs\\.js)")(ui_file)
    _rewrap(g, "GET", "/api/counter/lookup", _pos_lookup)
    _rewrap(g, "GET", "/api/pos2/item-return", _pos_return_item)
    _rewrap(g, "GET", "/api/saudit/look", _audit_look)
    _rewrap(g, "POST", "/api/saudit/add", _audit_add)
    try:                                                            # the purchaser may print labels too (his own job list)
        from . import ext11 as X
        if r"/api/packs/make" not in X.PURCHASER_OK:
            X.PURCHASER_OK.append(r"/api/packs/make")
    except Exception:
        pass
    try:                                                            # in the menu of the store keeper and the purchaser
        from . import scope as SC
        for job in ("store", "purchaser"):
            m = SC.JOBS.get(job, {}).get("menu")
            if m is not None and not any(x[1] == "bclabels" for x in m):
                m.append(SC._m("stk", "bclabels"))
            gl = SC.JOBS.get(job, {}).get("get")
            if gl is not None and r"/api/packs/(item|recent|code)" not in gl:
                gl.append(r"/api/packs/(item|recent|code)")
    except Exception:
        pass
    try:                                                            # the screen's script on the ERP page
        from . import jsguard as JG
        if not getattr(JG.page, "_v15h", False):
            orig = JG.page

            def page(headers):
                out = orig(headers)
                if isinstance(out, bytes) and b"/ui/sync.js" in out and b"/ui/packs.js" not in out:
                    out = out.replace(b"</body>", b'<script src="/ui/packs.js?v=1.1"></script></body>', 1)
                return out
            page._v15h = True
            JG.page = page
    except Exception:
        pass
    g["_v15h_packs"] = True
