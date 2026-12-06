"""v14f: Stock audit (scan). (File name kept from v14e, the first version of this screen.)
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

The audit list: the owner's Excel (item name, barcode, purchase price, sale price) is imported once into the audit item list; the
same import also updates the ERP items (a barcode found on an ERP item links to it and its sale price is updated; else the item is
found by its exact name and the barcode is put on it; else a new ERP item is made). A barcode that the Excel has on two different
items stays on both in the audit list: the screen asks which one when it is scanned.

An audit: a named count of one godown, saved as it goes, continued any time, completed by the owner / manager. Each entry is a
barcode (scanned or typed) and a qty typed by hand; the same item again adds to its total. Search by barcode or name. The report
(item, barcode, purchase price, sale price, total audited qty, values) is printed or downloaded as Excel. The audit does not touch
the stock or the books; only when the owner presses "Post as opening stock" on a completed audit does its count go in as opening
stock, at the purchase prices (Godown Stock Dr, Opening Balance Equity Cr).
v15f3: the audit list, the audits and their counts go across like every business table: an audit can be counted on the online site
and on the shop server together (each count is its own line, so the totals add up). "Post as opening stock" only while the two are
connected, so one audit is never posted on both.
v14k: the report also shows each counted item's retail and wholesale counter rates (the ERP item's own); the owner / manager sets them there or
from the report's Excel (Purchase price, Retail price, Wholesale price filled in and uploaded back: Check first, then Save). The rates go on the
ERP item at once (the POS counters use them), with the price history; the purchase price stays the audit's (the opening stock value)."""
import csv
import datetime as dt
import io
import re

from .db import ErpError, audit, to_milli, to_paisa, rs, qn

_G = {}
LOCAL_T = ("audit_item", "audit_session", "audit_line")
UNITS = ("piece", "bag", "kg", "carton", "dozen", "litre", "tin", "box", "packet")


def _db():
    return _G["g"]["DB"]


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS audit_item(id INTEGER PRIMARY KEY, barcode TEXT DEFAULT '', name TEXT NOT NULL, purchase INT, sale INT, item_id INT,
  shared INT DEFAULT 0, added_by TEXT DEFAULT '', added_at TEXT DEFAULT '', active INT DEFAULT 1);
CREATE INDEX IF NOT EXISTS ix_audit_item_bc ON audit_item(barcode);
CREATE INDEX IF NOT EXISTS ix_audit_item_name ON audit_item(name);
CREATE TABLE IF NOT EXISTS audit_session(id INTEGER PRIMARY KEY, name TEXT NOT NULL, godown_id INT NOT NULL, status TEXT DEFAULT 'open',
  started_by TEXT DEFAULT '', started_at TEXT DEFAULT '', done_by TEXT DEFAULT '', done_at TEXT DEFAULT '', posted TEXT DEFAULT '', note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS audit_line(id INTEGER PRIMARY KEY, session_id INT NOT NULL, aitem_id INT NOT NULL, barcode TEXT DEFAULT '', qty INT NOT NULL,
  by TEXT DEFAULT '', at TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_audit_line_s ON audit_line(session_id, aitem_id);
""")
    for t in ("opscan", "opscan_rate"):                                # old v14e tables: each computer's own, never sent
        for k in ("i", "u", "d", "g"):
            db.execute('DROP TRIGGER IF EXISTS "sync_%s_%s"' % (k, t))
    db.commit()


# ---------------------------------------------------------------- helpers
def _label(it):
    t = (it["name"] + " " + (it["brand"] or "")).strip()
    return t + (" %s kg" % it["weight_kg"] if it["weight_kg"] else "")


def _num(v):
    s = str(v if v is not None else "").replace(",", "").replace("Rs", "").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _money(v):
    f = _num(v)
    return to_paisa(round(f, 2)) if f is not None and f > 0 else None


def _qty(v):
    try:
        q = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        raise ErpError("Qty must be a number")
    if q == 0:
        raise ErpError("Qty cannot be 0")
    if abs(q) > 1000000:
        raise ErpError("Qty is too big")
    return to_milli(q)


def _ai(r):
    return {"id": r["id"], "barcode": r["barcode"] or "", "name": r["name"], "purchase": rs(r["purchase"]) if r["purchase"] else None,
            "sale": rs(r["sale"]) if r["sale"] else None, "item_id": r["item_id"], "shared": bool(r["shared"])}


def _session(db, sid, want_open=False):
    try:
        s = db.execute("SELECT * FROM audit_session WHERE id=?", (int(sid),)).fetchone()
    except (TypeError, ValueError):
        s = None
    if not s:
        raise ErpError("Choose the audit")
    if want_open and s["status"] != "open":
        raise ErpError("This audit is completed. The owner can open it again to add more.")
    return s


def _total(db, sid, aid):
    return db.execute("SELECT COALESCE(SUM(qty),0), COUNT(*) FROM audit_line WHERE session_id=? AND aitem_id=?", (sid, aid)).fetchone()


# ---------------------------------------------------------------- import (audit list + ERP items)
COLS = [("erp id", "item_id"), ("barcode", "barcode"), ("bar code", "barcode"), ("item code", "barcode"), ("item name", "name"),
        ("item", "name"), ("name", "name"), ("purchase price*", "purchase"), ("purchase*", "purchase"), ("cost*", "purchase"),
        ("p price*", "purchase"), ("sale price*", "sale"), ("sale*", "sale"), ("retail*", "sale"), ("s price*", "sale")]


def read_list(filename, data):
    from . import opening as OP
    t = OP._table(OP.sheets(filename, data), COLS, ("name",), (), prefer=("stock count",))
    if not t or not any(f in t[2] for f in ("barcode", "purchase", "sale")):
        raise ErpError("No heading row found. The sheet needs: Barcode, Item name, Purchase price, Sale price.")
    sheet, head, cm, rows = t

    def col(r, f):
        j = cm.get(f)
        return r[j] if j is not None and j < len(r) else ""

    out = []
    for n, r in enumerate(rows, start=head + 1):
        name = " ".join(str(col(r, "name") or "").split())
        if not name:
            continue
        bc = str(col(r, "barcode") or "").strip()
        if bc.lower() in ("none", "nan"):
            bc = ""
        out.append({"row": n, "barcode": bc, "name": name, "purchase": _money(col(r, "purchase")), "sale": _money(col(r, "sale"))})
    return sheet, out


def _erp_index(db):
    items, by_bc, by_name = {}, {}, {}
    for it in db.execute("SELECT id, name, brand, weight_kg, unit, barcode, sale_price, active FROM item").fetchall():
        it = dict(it)
        items[it["id"]] = it
        if (it["barcode"] or "").strip():
            by_bc.setdefault(it["barcode"].strip(), it["id"])
        for k in {_norm(it["name"]), _norm(_label(it)), _norm(it["name"] + " " + (it["brand"] or ""))}:
            by_name.setdefault(k, []).append(it["id"])
    alt = {}
    for r in db.execute("SELECT barcode, item_id FROM item_barcode WHERE active=1"):
        alt.setdefault(str(r[0]).strip(), r[1])
    for k, v in alt.items():
        by_bc.setdefault(k, v)
    return items, by_bc, by_name, set(alt)


def _name_pick(items, by_name, name):
    ids = by_name.get(_norm(name)) or []
    if len(ids) == 1:
        return ids[0]
    act = [i for i in ids if items[i]["active"]]
    return act[0] if len(act) == 1 else None


class _Bump:
    """Many ERP changes in one save: the change notes for the shop server are cut into parts of a few hundred."""
    def __init__(self, db):
        self.db, self.n = db, 0
        self.on = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sync_local'").fetchone())

    def __call__(self):
        self.n += 1
        if self.on and self.n % 300 == 0:
            self.db.execute("UPDATE sync_local SET v=CAST(CAST(v AS INTEGER)+1 AS TEXT) WHERE k='txn'")


def import_list(db, user, filename, data, dry=True, erp=True):
    sheet, rows = read_list(filename, data)
    if not rows:
        raise ErpError("No item names in the sheet")
    # 1. one line per (barcode, name): repeated lines are merged (prices from the line that has them)
    merged, order, repeats = {}, [], 0
    for r in rows:
        k = (r["barcode"], _norm(r["name"]))
        if k in merged:
            m = merged[k]
            repeats += 1
            m["purchase"] = m["purchase"] or r["purchase"]
            m["sale"] = m["sale"] or r["sale"]
            continue
        merged[k] = dict(r)
        order.append(k)
    lines = [merged[k] for k in order]
    names_of = {}
    for x in lines:
        if x["barcode"]:
            names_of.setdefault(x["barcode"], set()).add(_norm(x["name"]))
    shared = {b for b, ns in names_of.items() if len(ns) > 1}
    for x in lines:
        x["shared"] = 1 if x["barcode"] in shared else 0
    # 2. the ERP items (a new item planned for one line is found by the next line of the same name / barcode: no doubles)
    items, by_bc, by_name, alt = _erp_index(db)
    st = {"linked_barcode": 0, "linked_name": 0, "barcode_added": 0, "price_changed": 0, "new_items": 0}
    samples = {"new_items": [], "price_changed": [], "barcode_added": []}
    plan_new, plan_bc, plan_price = [], [], []
    used_bc = set(by_bc)
    tmp = [0]

    def new_temp(x, give):
        tmp[0] -= 1
        t = tmp[0]
        items[t] = {"id": t, "name": x["name"].upper(), "brand": "", "weight_kg": 0, "unit": "piece", "barcode": give, "sale_price": x["sale"] or 0, "active": 1}
        by_name.setdefault(_norm(x["name"]), []).append(t)
        if give:
            by_bc[give] = t
            used_bc.add(give)
        plan_new.append(t)
        if len(samples["new_items"]) < 25:
            samples["new_items"].append(x["name"] + (" (%s)" % give if give else ""))
        return t

    for x in lines:
        iid, bc = None, x["barcode"]
        if bc and not x["shared"] and bc in by_bc:
            iid = by_bc[bc]
            st["linked_barcode"] += 1 if iid > 0 else 0
        elif bc and x["shared"] and bc in by_bc and _norm(items[by_bc[bc]]["name"]) == _norm(x["name"]):
            iid = by_bc[bc]
            st["linked_barcode"] += 1 if iid > 0 else 0
        else:
            iid = _name_pick(items, by_name, x["name"])
            if iid:
                st["linked_name"] += 1 if iid > 0 else 0
                if bc and not x["shared"] and bc not in used_bc:
                    if not (items[iid]["barcode"] or "").strip():
                        items[iid]["barcode"] = bc
                        if iid > 0:
                            plan_bc.append((iid, bc, "main"))
                    else:
                        plan_bc.append((iid, bc, "alt"))
                    by_bc[bc] = iid
                    used_bc.add(bc)
                    if iid > 0:
                        st["barcode_added"] += 1
                        if len(samples["barcode_added"]) < 15:
                            samples["barcode_added"].append("%s: %s" % (_label(items[iid]), bc))
        if not iid:
            iid = new_temp(x, bc if bc and not x["shared"] and bc not in used_bc else "")
        x["item_id"] = iid
        if x["sale"] and x["sale"] != items[iid]["sale_price"]:
            if iid > 0:
                plan_price.append((iid, items[iid]["sale_price"], x["sale"]))
                if len(samples["price_changed"]) < 15:
                    samples["price_changed"].append("%s: %s -> %s" % (_label(items[iid]), rs(items[iid]["sale_price"]), rs(x["sale"])))
            else:
                items[iid]["sale_price"] = x["sale"]
    st["new_items"] = len(plan_new)
    seen_price = {}
    for iid, old, new in plan_price:                                  # one ERP item listed twice: the last price wins
        seen_price[iid] = (old if iid not in seen_price else seen_price[iid][0], new)
    st["price_changed"] = len(seen_price)
    have = {(r["barcode"] or "", _norm(r["name"])): r["id"] for r in db.execute("SELECT id, barcode, name FROM audit_item")}
    res = {"ok": True, "dry_run": dry, "sheet": sheet, "rows": len(rows), "items": len(lines), "repeats_merged": repeats,
           "shared_barcodes": len(shared), "shared_list": sorted(shared)[:40], "with_purchase": sum(1 for x in lines if x["purchase"]),
           "with_sale": sum(1 for x in lines if x["sale"]), "without_barcode": sum(1 for x in lines if not x["barcode"]),
           "audit_new": sum(1 for x in lines if (x["barcode"], _norm(x["name"])) not in have),
           "audit_updated": sum(1 for x in lines if (x["barcode"], _norm(x["name"])) in have),
           "erp": st if erp else None, "samples": samples if erp else None}
    if dry:
        return res
    try:
        now = _now()
        bump = _Bump(db)
        if erp:
            real = {}
            for t in plan_new:
                bump()
                it = items[t]
                cur = db.execute("INSERT INTO item(name,brand,unit,weight_kg,sale_price,reorder_level,barcode,category) VALUES(?,?,?,?,?,?,?,?)",
                                 (it["name"], "", "piece", 0, it["sale_price"] or 0, 0, it["barcode"] or "", "Goods"))
                real[t] = cur.lastrowid
            for x in lines:
                if x.get("item_id") and x["item_id"] < 0:
                    x["item_id"] = real[x["item_id"]]
            for iid, bc, how in plan_bc:
                iid = real.get(iid, iid)
                bump()
                if how == "main":
                    db.execute("UPDATE item SET barcode=? WHERE id=? AND COALESCE(barcode,'')=''", (bc, iid))
                else:
                    if db.execute("SELECT 1 FROM item_barcode WHERE barcode=?", (bc,)).fetchone():
                        db.execute("UPDATE item_barcode SET item_id=?, active=1, added_at=?, added_by=?, note='audit list import', removed_at='', removed_by='' "
                                   "WHERE barcode=?", (iid, now, user, bc))
                    else:
                        db.execute("INSERT INTO item_barcode(item_id, barcode, added_at, added_by, note) VALUES(?,?,?,?,?)", (iid, bc, now, user, "audit list import"))
                db.execute("INSERT INTO barcode_log(item_id, old, new, kept, ts, by, note) VALUES(?,?,?,?,?,?,?)", (iid, "", bc, 1, now, user, "audit list import"))
            pcols = {r[1] for r in db.execute("PRAGMA table_info(price_history)")}
            for iid, (old, new) in seen_price.items():
                bump()
                db.execute("UPDATE item SET sale_price=? WHERE id=?", (new, iid))
                if "counter" in pcols:
                    db.execute("INSERT INTO price_history(item_id, old, new, changed_by, note, counter) VALUES(?,?,?,?,?,?)", (iid, old, new, user, "audit list import", "retail"))
                else:
                    db.execute("INSERT INTO price_history(item_id, old, new, changed_by, note) VALUES(?,?,?,?,?)", (iid, old, new, user, "audit list import"))
        for x in lines:
            k = (x["barcode"], _norm(x["name"]))
            if k in have:
                db.execute("UPDATE audit_item SET purchase=COALESCE(?, purchase), sale=COALESCE(?, sale), item_id=COALESCE(?, item_id), shared=?, active=1 WHERE id=?",
                           (x["purchase"], x["sale"], x.get("item_id"), x["shared"], have[k]))
            else:
                db.execute("INSERT INTO audit_item(barcode, name, purchase, sale, item_id, shared, added_by, added_at) VALUES(?,?,?,?,?,?,?,?)",
                           (x["barcode"], x["name"].upper(), x["purchase"], x["sale"], x.get("item_id"), x["shared"], user, now))
        for b in shared:                                              # an older line of a barcode that is now shared
            db.execute("UPDATE audit_item SET shared=1 WHERE barcode=?", (b,))
        audit(db, user, "audit.import", "%d lines: audit list +%d, ERP: %s" % (len(lines), res["audit_new"], st if erp else "not changed"))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return res


# ---------------------------------------------------------------- audits
def sessions(db):
    rows = db.execute("SELECT s.*, g.name godown, (SELECT COUNT(DISTINCT aitem_id) FROM audit_line l WHERE l.session_id=s.id) items, "
                      "(SELECT COALESCE(SUM(qty),0) FROM audit_line l WHERE l.session_id=s.id) q, (SELECT COUNT(*) FROM audit_line l WHERE l.session_id=s.id) n "
                      "FROM audit_session s LEFT JOIN godown g ON g.id=s.godown_id ORDER BY CASE s.status WHEN 'open' THEN 0 ELSE 1 END, s.id DESC LIMIT 50").fetchall()
    return [{"id": r["id"], "name": r["name"], "godown": r["godown"], "godown_id": r["godown_id"], "status": r["status"], "started_by": r["started_by"],
             "started_at": r["started_at"], "done_at": r["done_at"], "posted": r["posted"], "items": r["items"], "qty": qn(r["q"]), "entries": r["n"]} for r in rows]


def new_session(db, user, b):
    name = " ".join(str(b.get("name") or "").split())
    if len(name) < 3:
        raise ErpError("Give the audit a name (for example: Godown audit 30-10-2026)")
    g = db.execute("SELECT id FROM godown WHERE id=?", (int(b.get("godown_id") or 0),)).fetchone()
    if not g:
        raise ErpError("Choose the godown")
    cur = db.execute("INSERT INTO audit_session(name, godown_id, started_by, started_at) VALUES(?,?,?,?)", (name, g[0], user, _now()))
    audit(db, user, "audit.start", name)
    db.commit()
    return {"ok": True, "id": cur.lastrowid}


def look(db, sid, code):
    """The audit items of a barcode (more than one when the Excel has it on two items) with their totals so far."""
    s = _session(db, sid)
    code = str(code or "").strip()
    if not code:
        raise ErpError("Scan or type a barcode")
    rows = db.execute("SELECT * FROM audit_item WHERE barcode=? AND active=1 ORDER BY id", (code,)).fetchall()
    if not rows:                                                      # an ERP barcode (incl. extra barcodes) not in the audit list
        it = db.execute("SELECT * FROM item WHERE barcode=? ORDER BY active DESC, id LIMIT 1", (code,)).fetchone() or \
            db.execute("SELECT it.* FROM item_barcode b JOIN item it ON it.id=b.item_id WHERE b.barcode=? AND b.active=1", (code,)).fetchone()
        if it:
            a = db.execute("SELECT * FROM audit_item WHERE item_id=? AND active=1 ORDER BY id LIMIT 1", (it["id"],)).fetchone()
            if a:
                rows = [a]
            else:
                cur = db.execute("INSERT INTO audit_item(barcode, name, purchase, sale, item_id, added_by, added_at) VALUES(?,?,?,?,?,?,?)",
                                 (code, _label(it).upper(), None, it["sale_price"] or None, it["id"], "(from ERP)", _now()))
                db.commit()
                rows = [db.execute("SELECT * FROM audit_item WHERE id=?", (cur.lastrowid,)).fetchone()]
    out = []
    for r in rows:
        t, n = _total(db, s["id"], r["id"])
        out.append({**_ai(r), "total": qn(t), "entries": n})
    return {"code": code, "found": bool(out), "items": _with_rates(db, out)}


def find(db, sid, q):
    s = _session(db, sid)
    q = " ".join(str(q or "").split())
    if len(q) < 2:
        return {"items": []}
    words = [w for w in q.lower().split(" ") if w][:5]
    sql = "SELECT * FROM audit_item WHERE active=1 AND (barcode=? OR (" + " AND ".join("lower(name) LIKE ?" for _ in words) + ")) ORDER BY barcode=? DESC, name LIMIT 25"
    rows = db.execute(sql, [q] + ["%" + w + "%" for w in words] + [q]).fetchall()
    out = []
    for r in rows:
        t, n = _total(db, s["id"], r["id"])
        out.append({**_ai(r), "total": qn(t), "entries": n})
    return {"items": _with_rates(db, out)}


def add(db, user, b):
    s = _session(db, b.get("session_id"), True)
    a = db.execute("SELECT * FROM audit_item WHERE id=?", (int(b.get("aitem_id") or 0),)).fetchone()
    if not a:
        raise ErpError("Choose the item")
    q = _qty(b.get("qty"))
    t = _total(db, s["id"], a["id"])[0]
    if t + q < 0:
        raise ErpError("%s count would go below zero (now %s)" % (a["name"], qn(t)))
    cur = db.execute("INSERT INTO audit_line(session_id, aitem_id, barcode, qty, by, at) VALUES(?,?,?,?,?,?)",
                     (s["id"], a["id"], str(b.get("barcode") or a["barcode"] or "").strip(), q, user, _now()))
    db.commit()
    t, n = _total(db, s["id"], a["id"])
    return _with_rates(db, [{**_ai(a), "line_id": cur.lastrowid, "added": qn(q), "total": qn(t), "entries": n}])[0]


def new_aitem(db, user, b):
    """An item that is not in the audit list (nor in the ERP): added to the audit list (and as a new ERP item)."""
    _session(db, b.get("session_id"), True)
    name = " ".join(str(b.get("name") or "").upper().split())
    if len(name) < 3:
        raise ErpError("Type the item name")
    code = str(b.get("barcode") or "").strip()
    if code and db.execute("SELECT 1 FROM audit_item WHERE barcode=? AND lower(name)=lower(?)", (code, name)).fetchone():
        raise ErpError("This item is already in the audit list")
    unit = (b.get("unit") or "piece").strip().lower()
    unit = unit if unit in UNITS else "piece"
    pur, sal = _money(b.get("purchase")), _money(b.get("sale"))
    from . import inventory as I
    taken = code and (db.execute("SELECT 1 FROM item WHERE barcode=?", (code,)).fetchone() or
                      db.execute("SELECT 1 FROM item_barcode WHERE barcode=? AND active=1", (code,)).fetchone())
    iid = I.create_item(db, user, name, "", unit, 0, rs(sal) if sal else 0, 0, "" if taken else code)
    cur = db.execute("INSERT INTO audit_item(barcode, name, purchase, sale, item_id, added_by, added_at) VALUES(?,?,?,?,?,?,?)",
                     (code, name, pur, sal, iid, user, _now()))
    db.commit()
    return _with_rates(db, [_ai(db.execute("SELECT * FROM audit_item WHERE id=?", (cur.lastrowid,)).fetchone())])[0]


def set_price(db, user, b):
    a = db.execute("SELECT * FROM audit_item WHERE id=?", (int(b.get("aitem_id") or 0),)).fetchone()
    if not a:
        raise ErpError("Item not found")
    k = "purchase" if b.get("kind") == "purchase" else "sale"
    v = b.get("value")
    p = None if v in (None, "") else _money(v)
    if v not in (None, "") and p is None:
        raise ErpError("Price must be a number above zero")
    db.execute("UPDATE audit_item SET %s=? WHERE id=?" % k, (p, a["id"]))
    audit(db, user, "audit.price", "%s %s: %s" % (a["name"], k, rs(p) if p else "-"))
    db.commit()
    return _ai(db.execute("SELECT * FROM audit_item WHERE id=?", (a["id"],)).fetchone())


# ---------------------------------------------------------------- v14k: retail / wholesale counter rates of the counted items
RATE_COL = {"retail": "sale_price", "wholesale": "wholesale_price"}


def _book(db):
    try:
        from .counters import Book
        return Book(db)
    except Exception:
        return None


def _rates(bk, r):
    """The ERP item's counter rates (paisa) of one audit row: retail, wholesale; an atta item is priced from the full rate."""
    if not r["i_id"]:
        return {"r": 0, "w": 0, "erp": False, "full": False}
    it = {"name": r["i_name"] or "", "weight_kg": r["i_kg"] or 0, "sale_price": r["r_p"], "wholesale_price": r["w_p"]}
    if bk is not None and bk.full50(it) > 0:
        return {"r": bk.price(it, "retail")["price"], "w": bk.price(it, "wholesale")["price"], "erp": True, "full": True}
    return {"r": r["r_p"] or 0, "w": r["w_p"] or 0, "erp": True, "full": False}


def _with_rates(db, rows, bk=None):
    """v15e: the scan screen shows each item's purchase and both sale prices (the ERP item's retail and wholesale counter rates)."""
    bk = bk if bk is not None else _book(db)
    for d in rows:
        rr = {"r": 0, "w": 0}
        if d.get("item_id"):
            it = db.execute("SELECT id i_id, name i_name, weight_kg i_kg, COALESCE(sale_price,0) r_p, COALESCE(wholesale_price,0) w_p FROM item WHERE id=?",
                            (d["item_id"],)).fetchone()
            if it:
                try:
                    rr = _rates(bk, it)
                except Exception:
                    rr = {"r": it["r_p"] or 0, "w": it["w_p"] or 0}
        d["retail"] = rs(rr["r"]) if rr.get("r") else None
        d["wholesale"] = rs(rr["w"]) if rr.get("w") else None
        d["by_full"] = bool(rr.get("full"))
    return rows


def _hist(db):
    if "_ph_counter" not in _G:
        _G["_ph_counter"] = any(c[1] == "counter" for c in db.execute("PRAGMA table_info(price_history)"))
    return _G["_ph_counter"]


def _put_rate(db, user, it, kind, new):
    col = RATE_COL[kind]
    old = it[col] or 0
    if new == old:
        return False
    db.execute("UPDATE item SET %s=? WHERE id=?" % col, (new, it["id"]))
    if _hist(db):
        db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note,counter) VALUES(?,?,?,?,?,?)", (it["id"], old, new, user, "stock audit", kind))
    else:
        db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note) VALUES(?,?,?,?,?)", (it["id"], old, new, user, "stock audit " + kind))
    return True


def _erp_item(db, bk, a):
    if not a["item_id"]:
        raise ErpError("%s is not in the ERP item list" % a["name"])
    it = db.execute("SELECT * FROM item WHERE id=?", (a["item_id"],)).fetchone()
    if not it:
        raise ErpError("%s is not in the ERP item list" % a["name"])
    if bk is not None and bk.full50(it) > 0:
        raise ErpError("%s is priced from the atta full rate and the daily cut (Counter rates)" % a["name"])
    return it


def set_rate(db, user, b):
    """The owner sets the retail or wholesale counter rate of one counted item: it goes on the ERP item at once."""
    kind = b.get("kind")
    if kind not in RATE_COL:
        raise ErpError("Choose retail or wholesale")
    a = db.execute("SELECT * FROM audit_item WHERE id=?", (int(b.get("aitem_id") or 0),)).fetchone()
    if not a:
        raise ErpError("Item not found")
    it = _erp_item(db, _book(db), a)
    new = _money(b.get("value"))
    if new is None:
        raise ErpError("The %s rate must be a number above zero" % kind)
    if _put_rate(db, user, it, kind, new):
        audit(db, user, "audit.rate", "%s %s: %s -> %s" % (a["name"], kind, rs(it[RATE_COL[kind]] or 0), rs(new)))
    db.commit()
    warn = ("%s rate %s is below the purchase price %s" % (kind.capitalize(), format(rs(new), ",.2f"), format(rs(a["purchase"]), ",.2f"))
            if a["purchase"] and new < a["purchase"] else "")
    return {"ok": True, "kind": kind, "value": rs(new), "warning": warn}


PCOLS = [("audit id", "aid"), ("item name", "name"), ("barcode", "barcode"), ("purchase price*", "purchase"), ("purchase*", "purchase"),
         ("retail price*", "retail"), ("retail*", "retail"), ("wholesale price*", "wholesale"), ("wholesale*", "wholesale")]


def prices_from_xlsx(db, user, sid, filename, data, dry=True):
    """The report's Excel with the Purchase / Retail / Wholesale price columns filled in: Check (dry) counts and lists the problems;
    Save puts them in (all or nothing). A blank cell changes nothing."""
    from . import opening as OP
    s = _session(db, sid)
    if s["status"] == "posted":
        raise ErpError("This audit is posted as opening stock; its purchase prices cannot change. Set the counter rates in Counter rates.")
    t = OP._table(OP.sheets(filename, data), PCOLS, ("purchase", "retail", "wholesale"), ("aid",), prefer=("audit report",))
    if not t:
        raise ErpError("This is not the audit report Excel. Download the report Excel, fill the Purchase / Retail / Wholesale price columns, upload that.")
    sheet, head, cm, rows = t

    def col(r, f):
        j = cm.get(f)
        return r[j] if j is not None and j < len(r) else ""

    counted = {r[0] for r in db.execute("SELECT aitem_id FROM audit_line WHERE session_id=? GROUP BY aitem_id HAVING SUM(qty)<>0", (s["id"],))}
    bk = _book(db)
    errs, warns, ch = [], [], {"purchase": [], "retail": [], "wholesale": []}
    seen = set()
    for n, r in enumerate(rows, start=head + 1):
        raw = str(col(r, "aid") or "").strip()
        if not raw:
            continue
        try:
            aid = int(float(raw))
        except ValueError:
            continue                                             # the TOTAL row and notes
        if aid in seen:
            errs.append("Row %d: item %s is twice in the sheet" % (n, aid))
            continue
        seen.add(aid)
        a = db.execute("SELECT * FROM audit_item WHERE id=?", (aid,)).fetchone()
        if not a or aid not in counted:
            errs.append("Row %d: %s is not counted in this audit" % (n, col(r, "name") or aid))
            continue
        vals = {}
        for k in ("purchase", "retail", "wholesale"):
            v = str(col(r, k) or "").strip()
            if not v or v.lower().startswith("atta"):              # the report's "atta rate": priced from the full rate
                continue
            m = _money(v)
            if m is None:
                errs.append("Row %d %s: %s price '%s' must be a number above zero" % (n, a["name"], k, v))
                continue
            vals[k] = m
        if not vals:
            continue
        it = None
        if "retail" in vals or "wholesale" in vals:
            try:
                it = _erp_item(db, bk, a)
            except ErpError as e:
                errs.append("Row %d: %s" % (n, e))
                continue
        pur = vals.get("purchase", a["purchase"])
        if "purchase" in vals and vals["purchase"] != a["purchase"]:
            ch["purchase"].append((a, vals["purchase"]))
        for k in ("retail", "wholesale"):
            if k in vals and vals[k] != (it[RATE_COL[k]] or 0):
                ch[k].append((a, it, vals[k]))
            if k in vals and pur and vals[k] < pur:
                warns.append("%s: %s %s is below purchase %s" % (a["name"], k, format(rs(vals[k]), ",.2f"), format(rs(pur), ",.2f")))
    out = {"ok": not errs, "dry": bool(dry), "sheet": sheet, "rows": len(seen), "purchase": len(ch["purchase"]), "retail": len(ch["retail"]),
           "wholesale": len(ch["wholesale"]), "errors": errs[:30], "more_errors": max(0, len(errs) - 30), "warnings": warns[:30], "more_warnings": max(0, len(warns) - 30)}
    if errs or dry:
        return out
    for a, v in ch["purchase"]:
        db.execute("UPDATE audit_item SET purchase=? WHERE id=?", (v, a["id"]))
    for k in ("retail", "wholesale"):
        for a, it, v in ch[k]:
            _put_rate(db, user, it, k, v)
    audit(db, user, "audit.prices", "%s: from Excel: %d purchase, %d retail, %d wholesale" % (s["name"], out["purchase"], out["retail"], out["wholesale"]))
    db.commit()
    return out


def set_total(db, user, b):
    s = _session(db, b.get("session_id"), True)
    a = db.execute("SELECT * FROM audit_item WHERE id=?", (int(b.get("aitem_id") or 0),)).fetchone()
    if not a:
        raise ErpError("Item not found")
    try:
        want = to_milli(float(str(b.get("qty")).replace(",", "")))
    except (TypeError, ValueError):
        raise ErpError("Qty must be a number")
    if want < 0:
        raise ErpError("Qty cannot be minus")
    cur = _total(db, s["id"], a["id"])[0]
    if want != cur:
        db.execute("INSERT INTO audit_line(session_id, aitem_id, barcode, qty, by, at) VALUES(?,?,?,?,?,?)",
                   (s["id"], a["id"], "(corrected)", want - cur, user, _now()))
        audit(db, user, "audit.correct", "%s: %s: %s -> %s" % (s["name"], a["name"], qn(cur), qn(want)))
        db.commit()
    return {"ok": True, "total": qn(want)}


def undo(db, user, b, can_all):
    r = db.execute("SELECT * FROM audit_line WHERE id=?", (int(b.get("id") or 0),)).fetchone()
    if not r:
        raise ErpError("This entry is not there any more")
    _session(db, r["session_id"], True)
    if r["by"] != user and not can_all:
        raise ErpError("You can take back only your own entries")
    if _total(db, r["session_id"], r["aitem_id"])[0] - r["qty"] < 0:
        raise ErpError("Taking this back would make the count minus")
    db.execute("DELETE FROM audit_line WHERE id=?", (r["id"],))
    db.commit()
    return {"ok": True, "total": qn(_total(db, r["session_id"], r["aitem_id"])[0])}


def report(db, sid, user=None):
    s = _session(db, sid)
    rows = db.execute("SELECT a.*, SUM(l.qty) q, COUNT(*) n, MAX(l.at) last_at, i.id i_id, i.name i_name, i.weight_kg i_kg, "
                      "COALESCE(i.sale_price,0) r_p, COALESCE(i.wholesale_price,0) w_p FROM audit_line l JOIN audit_item a ON a.id=l.aitem_id "
                      "LEFT JOIN item i ON i.id=a.item_id WHERE l.session_id=? GROUP BY l.aitem_id HAVING SUM(l.qty)<>0 ORDER BY a.name", (s["id"],)).fetchall()
    items, T = [], {"qty": 0, "pv": 0, "sv": 0, "no_purchase": 0, "no_sale": 0, "no_retail": 0, "no_wholesale": 0, "below": 0}
    bk = _book(db)
    for r in rows:
        rr = _rates(bk, r)
        pv = (r["purchase"] or 0) * r["q"] // 1000
        sv = (rr["r"] or r["sale"] or 0) * r["q"] // 1000                # v14k: at the retail counter rate (the list's sale price while it has none)
        T["qty"] += r["q"]
        T["pv"] += pv
        T["sv"] += sv
        T["no_purchase"] += 0 if r["purchase"] else 1
        T["no_sale"] += 0 if (rr["r"] or r["sale"]) else 1
        if rr["erp"] and not rr["full"]:
            T["no_retail"] += 0 if rr["r"] else 1
            T["no_wholesale"] += 0 if rr["w"] else 1
            T["below"] += 1 if r["purchase"] and any(0 < x < r["purchase"] for x in (rr["r"], rr["w"])) else 0
        items.append({**_ai(r), "qty": qn(r["q"]), "entries": r["n"], "purchase_value": rs(pv), "sale_value": rs(sv), "last_at": r["last_at"],
                      "retail": rs(rr["r"]) if rr["r"] else None, "wholesale": rs(rr["w"]) if rr["w"] else None, "erp": rr["erp"], "by_full": rr["full"]})
    people = {r[0]: {"entries": r[1]} for r in db.execute("SELECT by, COUNT(*) FROM audit_line WHERE session_id=? GROUP BY by", (s["id"],))}
    mine = []
    if user:
        mine = [{"id": r["id"], "item": r["name"], "barcode": r["barcode"], "qty": qn(r["qty"]), "at": r["at"][11:19], "total": qn(r["run"]),
                 "purchase": rs(r["purchase"]) if r["purchase"] else None, "sale": rs(r["sale"]) if r["sale"] else None, "item_id": r["item_id"]}
                for r in db.execute("SELECT l.id, l.qty, l.barcode, l.at, a.name, a.purchase, a.sale, a.item_id, (SELECT SUM(x.qty) FROM audit_line x WHERE x.session_id=l.session_id "
                                    "AND x.aitem_id=l.aitem_id AND x.id<=l.id) run FROM audit_line l JOIN audit_item a ON a.id=l.aitem_id "
                                    "WHERE l.session_id=? AND l.by=? ORDER BY l.id DESC LIMIT 20", (s["id"], user))]
        _with_rates(db, mine, bk)
    g = db.execute("SELECT name FROM godown WHERE id=?", (s["godown_id"],)).fetchone()
    return {"session": {"id": s["id"], "name": s["name"], "godown": g[0] if g else "", "godown_id": s["godown_id"], "status": s["status"],
                        "started_by": s["started_by"], "started_at": s["started_at"], "done_by": s["done_by"], "done_at": s["done_at"], "posted": s["posted"]},
            "items": items, "totals": {"items": len(items), "qty": qn(T["qty"]), "purchase_value": rs(T["pv"]), "sale_value": rs(T["sv"]),
                                       "no_purchase": T["no_purchase"], "no_sale": T["no_sale"], "no_retail": T["no_retail"],
                                       "no_wholesale": T["no_wholesale"], "below": T["below"]}, "people": people, "mine": mine}


def set_status(db, user, b):
    s = _session(db, b.get("session_id"))
    to = b.get("status")
    if to == "done":
        if s["status"] != "open":
            raise ErpError("This audit is not open")
        db.execute("UPDATE audit_session SET status='done', done_by=?, done_at=? WHERE id=?", (user, _now(), s["id"]))
    elif to == "open":
        if s["status"] == "posted":
            raise ErpError("This audit is posted as opening stock; it cannot be opened again")
        db.execute("UPDATE audit_session SET status='open' WHERE id=?", (s["id"],))
    else:
        raise ErpError("Unknown status")
    audit(db, user, "audit." + to, s["name"])
    db.commit()
    return {"ok": True}


def post_opening(db, user, b):
    """Owner: a completed audit becomes opening stock at its purchase prices (all or nothing; 'dry' only checks)."""
    s = _session(db, b.get("session_id"))
    if s["status"] != "done":
        raise ErpError("Complete the audit first, then post it" if s["status"] == "open" else "This audit is already posted")
    if not b.get("dry"):
        from . import sync as S
        S.connected_or_stop(db, "Post the audit")
    R = report(db, s["id"])
    if not R["items"]:
        raise ErpError("Nothing is counted in this audit")
    bad = [x["name"] for x in R["items"] if not x["purchase"]]
    nolink = [x["name"] for x in R["items"] if not x["item_id"]]
    if bad or nolink:
        errs = []
        if bad:
            errs.append("%d items have no purchase price: %s%s" % (len(bad), ", ".join(bad[:20]), " ..." if len(bad) > 20 else ""))
        if nolink:
            errs.append("%d items are not in the ERP item list: %s" % (len(nolink), ", ".join(nolink[:20])))
        return {"ok": False, "errors": errs, "count": 0}
    per = {}
    for x in R["items"]:                                             # two audit lines of one ERP item: qty added, value kept
        q = to_milli(x["qty"])
        v = to_paisa(x["purchase"]) * q // 1000
        p = per.setdefault(x["item_id"], [0, 0])
        p[0] += q
        p[1] += v
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["ERP ID", "Qty", "Value"])
    for iid, (q, v) in per.items():
        if q > 0:
            w.writerow([iid, qn(q), rs(v)])
    from . import opening as OP
    res = OP.stock(db, user, "audit.csv", out.getvalue().encode(), b.get("date") or None, s["godown_id"], bool(b.get("dry")), False)
    if res.get("ok") and not b.get("dry"):
        db.execute("UPDATE audit_session SET status='posted', posted=? WHERE id=?", (res.get("vno") or "posted", s["id"]))
        audit(db, user, "audit.post", "%s: %s, Rs %s" % (s["name"], res.get("vno"), format(res.get("value", 0), ",.2f")))
        db.commit()
    return res


def report_xlsx(db, sid):
    R = report(db, sid)
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Audit report"
    S = R["session"]
    ws.append([_company_name() + " - STOCK AUDIT REPORT"])
    ws.append(["Audit", S["name"], "", "Godown", S["godown"]])
    ws.append(["Started", "%s by %s" % (S["started_at"].replace("T", " ")[:16], S["started_by"]), "", "Status",
               {"open": "Open (not complete)", "done": "Completed", "posted": "Posted as opening stock " + S["posted"]}.get(S["status"], S["status"])])
    ws.append([])
    ws.append(["Fill in the Purchase / Retail / Wholesale price and upload this same file on the audit screen under 'Prices from Excel'. Do not change the Audit ID."])
    head = ["Sr", "Item name", "Barcode", "Purchase price", "Retail price", "Wholesale price", "Total audited qty", "Purchase value", "Sale value (retail)",
            "Entries", "List sale price", "Audit ID"]
    ws.append(head)
    hr = ws.max_row
    for c in ws[hr]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3A5F")
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    for i, x in enumerate(R["items"], 1):
        ws.append([i, x["name"], x["barcode"], x["purchase"], x["retail"], x["wholesale"], x["qty"], x["purchase_value"], x["sale_value"], x["entries"],
                   x["sale"], x["id"]])
        if x["by_full"]:
            ws.cell(ws.max_row, 5).value = "atta rate"
            ws.cell(ws.max_row, 6).value = "atta rate"
    T = R["totals"]
    ws.append([])
    ws.append(["", "TOTAL: %d items" % T["items"], "", "", "", "", T["qty"], T["purchase_value"], T["sale_value"], "", "", ""])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    ws["A1"].font = Font(bold=True, size=14)
    for col, wd in zip("ABCDEFGHIJKL", (6, 44, 16, 13, 12, 14, 13, 15, 15, 8, 12, 11)):
        ws.column_dimensions[col].width = wd
    fill = PatternFill("solid", fgColor="FFF7D6")
    for row in ws.iter_rows(min_row=hr + 1, max_row=ws.max_row):
        for c in row[3:10]:
            c.number_format = "#,##0.00"
        if row[11].value:
            for c in row[3:6]:
                c.fill = fill
    ws.freeze_panes = ws.cell(hr + 1, 1)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def report_html(db, sid):
    from html import escape as e
    R = report(db, sid)
    S, T = R["session"], R["totals"]
    f = lambda v: "" if v is None else format(v, ",.2f").rstrip("0").rstrip(".")
    rows = "".join("<tr><td>%d</td><td>%s</td><td>%s</td><td class=r>%s</td><td class=r>%s</td><td class=r>%s</td><td class=r><b>%s</b></td><td class=r>%s</td><td class=r>%s</td></tr>"
                   % (i, e(x["name"]), e(x["barcode"]), f(x["purchase"]), f(x["retail"]), f(x["wholesale"]), f(x["qty"]), f(x["purchase_value"]), f(x["sale_value"]))
                   for i, x in enumerate(R["items"], 1))
    return ("<!doctype html><html><head><meta charset=utf-8><title>Audit %s</title><style>body{font-family:Arial,sans-serif;font-size:12px;margin:16px}"
            "table{border-collapse:collapse;width:100%%}td,th{border:1px solid #999;padding:3px 5px}th{background:#1f3a5f;color:#fff}.r{text-align:right}"
            "h2{margin:0}@media print{button{display:none}}</style></head><body><button onclick=print()>Print</button><h2>Stock audit report</h2>"
            "<p><b>%s</b> &middot; %s &middot; started %s by %s &middot; %s</p><table><tr><th>Sr</th><th>Item name</th><th>Barcode</th><th>Purchase price</th>"
            "<th>Retail price</th><th>Wholesale price</th><th>Total audited qty</th><th>Purchase value</th><th>Sale value</th></tr>%s<tr><th></th><th>TOTAL %d items</th><th></th><th></th><th></th><th></th>"
            "<th class=r>%s</th><th class=r>%s</th><th class=r>%s</th></tr></table></body></html>"
            % (e(S["name"]), e(S["name"]), e(S["godown"]), e(S["started_at"].replace("T", " ")[:16]), e(S["started_by"]),
               {"open": "open", "done": "completed", "posted": "posted as opening stock " + S["posted"]}.get(S["status"], S["status"]),
               rows, T["items"], f(T["qty"]), f(T["purchase_value"]), f(T["sale_value"])))


# ---------------------------------------------------------------- API
def _body(ctx):
    return ctx.get("body") or {}


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) and v else v) or ""


def _can(ctx, p):
    from . import auth
    return auth.can(ctx["user"], p)


def _fname(ctx):
    h = ctx.get("headers")
    return (h.get("X-Filename") if h is not None and hasattr(h, "get") else None) or "file.xlsx"


def api_import(ctx):
    if not ctx.get("raw"):
        raise ErpError("Choose the Excel file first")
    return import_list(_db(), ctx["user"]["username"], _fname(ctx), ctx["raw"], _q(ctx, "dry") == "1", _q(ctx, "erp") != "0")


def api_sessions(ctx):
    db = _db()
    return {"sessions": sessions(db), "list_size": db.execute("SELECT COUNT(*) FROM audit_item WHERE active=1").fetchone()[0],
            "owner": _can(ctx, "import")}


def api_new(ctx):
    return new_session(_db(), ctx["user"]["username"], _body(ctx))


def api_look(ctx):
    return look(_db(), _q(ctx, "session"), _q(ctx, "code"))


def api_find(ctx):
    return find(_db(), _q(ctx, "session"), _q(ctx, "q"))


def api_add(ctx):
    return add(_db(), ctx["user"]["username"], _body(ctx))


def api_new_item(ctx):
    if not (_can(ctx, "barcode") or _can(ctx, "master")):
        raise ErpError("Ask the owner or the barcode person to add this item")
    return new_aitem(_db(), ctx["user"]["username"], _body(ctx))


def api_price(ctx):
    if not _can(ctx, "import"):
        raise ErpError("Only the owner or manager can change the audit prices")
    return set_price(_db(), ctx["user"]["username"], _body(ctx))


def api_rate(ctx):
    if not _can(ctx, "import"):
        raise ErpError("Only the owner or manager can change the counter rates here")
    return set_rate(_db(), ctx["user"]["username"], _body(ctx))


def api_prices(ctx):
    if not _can(ctx, "import"):
        raise ErpError("Only the owner or manager can put the prices in")
    if not ctx.get("raw"):
        raise ErpError("Choose the Excel file first")
    return prices_from_xlsx(_db(), ctx["user"]["username"], ctx["m"].group(1), _fname(ctx), ctx["raw"], _q(ctx, "dry") == "1")


def api_set(ctx):
    return set_total(_db(), ctx["user"]["username"], _body(ctx))


def api_undo(ctx):
    return undo(_db(), ctx["user"]["username"], _body(ctx), _can(ctx, "import"))


def api_report(ctx):
    return report(_db(), ctx["m"].group(1), ctx["user"]["username"])


def api_status(ctx):
    return set_status(_db(), ctx["user"]["username"], _body(ctx))


def api_post(ctx):
    return post_opening(_db(), ctx["user"]["username"], _body(ctx))


def api_xlsx(ctx):
    ctx["ctype"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return report_xlsx(_db(), ctx["m"].group(1))


def api_html(ctx):
    ctx["ctype"] = "text/html; charset=utf-8"
    return report_html(_db(), ctx["m"].group(1)).encode("utf-8")


def install(g):
    if g.get("_v14f_audit"):
        return
    _G["g"] = g
    try:
        from . import sync as S
        S.LOCAL.update(("opscan", "opscan_rate"))
    except Exception:
        S = None
    ensure(g["DB"])
    if S is not None and hasattr(S, "share"):                         # v15f3: the audit goes to the shop server too
        S.share(g["DB"], LOCAL_T, "share_audit")
    try:
        from . import clearbooks as CB
        if "audit_line" not in CB.CLEAR:
            CB.CLEAR = tuple(CB.CLEAR) + ("audit_line", "audit_session")
    except Exception:
        pass
    try:
        from . import scope as SC
        m = SC.JOBS.get("store", {}).get("menu")
        if m is not None and not any(x[1] == "opscan" for x in m):
            m.insert(1, SC._m("stk", "opscan"))
    except Exception:
        pass
    r = g["route"]
    r("POST", "/api/saudit/import", "import")(api_import)
    r("GET", "/api/saudit", "stock")(api_sessions)
    r("POST", "/api/saudit/new", "stock")(api_new)
    r("GET", "/api/saudit/look", "stock")(api_look)
    r("GET", "/api/saudit/find", "stock")(api_find)
    r("POST", "/api/saudit/add", "stock")(api_add)
    r("POST", "/api/saudit/item", "stock")(api_new_item)
    r("POST", "/api/saudit/price", "stock")(api_price)
    r("POST", "/api/saudit/rate", "stock")(api_rate)
    r("POST", "/api/saudit/(\\d+)/prices", "stock")(api_prices)
    r("POST", "/api/saudit/set", "stock")(api_set)
    r("POST", "/api/saudit/undo", "stock")(api_undo)
    r("GET", "/api/saudit/(\\d+)", "stock")(api_report)
    r("POST", "/api/saudit/status", "import")(api_status)
    r("POST", "/api/saudit/post", "import")(api_post)
    try:                                                              # v17ob: audit as opening on the opening date + sales without stock settled
        from . import opfix as _OF
        _OF.install(g)
    except Exception:
        import sys as _sys17, traceback as _tb17
        _sys17.stderr.write("v17ob opfix not loaded: " + _tb17.format_exc())
    r("GET", "/api/saudit/(\\d+)/report\\.xlsx", "stock")(api_xlsx)
    r("GET", "/print/saudit/(\\d+)", "stock")(api_html)
    from .counters import ui_file
    r("GET", "/ui/(opscan\\.js)")(ui_file)
    try:                                                              # the screen's script: added to the ERP page when app.html does not list it
        from . import jsguard as JG
        if not getattr(JG.page, "_v14f", False):
            orig = JG.page

            def page(headers):
                out = orig(headers)
                if isinstance(out, bytes) and b"/ui/sync.js" in out and b"/ui/opscan.js" not in out:
                    out = out.replace(b"</body>", b'<script src="/ui/opscan.js?v=17.3"></script></body>', 1)
                return out
            page._v14f = True
            JG.page = page
    except Exception:
        pass
    g["_v14f_audit"] = True


def _company_name():
    """The company name from Settings, in capitals, for report headings (Karvaan when none is set)."""
    try:
        from .db import setting as _s
        import sys as _sys
        _srv = _sys.modules.get("server") or _sys.modules.get("__main__")
        _db = getattr(_srv, "DB", None)
        return ((_s(_db, "company", "") if _db is not None else "") or "Karvaan").upper()
    except Exception:
        return "KARVAAN"
