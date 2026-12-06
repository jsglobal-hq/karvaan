"""v12u: sale orders, delivery chalans for loading, and loading by the godown keeper.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

- Sale order (SO-...): the order taker writes the customer's order - items, quantity and rate. It is saved at once (no approval).
- Delivery chalan from the order: all or part of what is still to send. For every item the screen shows whether it is in the
  godown (stock in the books less the goods already on chalans waiting to be loaded). The chalan is made even when the stock is
  short. It goes to the godown keeper (My work: Chalans to load). Nothing moves in the books yet.
- Loading: the godown keeper loads the goods, types what was really loaded (and the vehicle) and presses Loaded. Only then the
  stock goes out (Goods delivered not yet billed), the chalan becomes a normal delivery chalan and the sale bill is made from it
  as before (Chalans - make bill). What was not loaded stays on the order as still to send.
- The order shows ordered / loaded / on chalans to load / still to send. It is done when everything is loaded. It can be closed
  (no more goods will go) or cancelled (nothing sent yet)."""
import datetime as dt
from html import escape as e

from .db import ErpError, rs, qn, to_paisa, audit, setting, seq_no
from . import inventory as I
from . import acct

_G = {}
STATES = ("open", "done", "closed", "cancelled")
SN = {"open": "khula", "done": "mukammal", "closed": "band", "cancelled": "cancel"}      # order status in Roman Urdu (the order taker reads Urdu)


def _db():
    return _G["DB"]


def _today():
    return dt.date.today().isoformat()


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _dmy(s):
    s = str(s or "")
    return "%s-%s-%s" % (s[8:10], s[5:7], s[:4]) if len(s) >= 10 else s


def _cols(db, t):
    return {r[1] for r in db.execute('PRAGMA table_info("%s")' % t)}


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS sorder(id INTEGER PRIMARY KEY, number TEXT UNIQUE, odate TEXT, party_id INT, godown_id INT, status TEXT DEFAULT 'open',
  note TEXT DEFAULT '', created_by TEXT, created_at TEXT, closed_by TEXT DEFAULT '', closed_at TEXT DEFAULT '', close_note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_sorder_s ON sorder(status, party_id);
CREATE TABLE IF NOT EXISTS sorder_line(id INTEGER PRIMARY KEY, order_id INT, item_id INT, qty INT, rate INT DEFAULT 0, pos INT DEFAULT 0, credit_days INT);
CREATE INDEX IF NOT EXISTS ix_sorder_line_o ON sorder_line(order_id);
""")
    have = _cols(db, "chalan")
    for c, t in (("order_id", "INT"), ("made_at", "TEXT DEFAULT ''"), ("loaded_by", "TEXT DEFAULT ''"), ("loaded_at", "TEXT DEFAULT ''"), ("load_note", "TEXT DEFAULT ''")):
        if c not in have:
            db.execute("ALTER TABLE chalan ADD COLUMN %s %s" % (c, t))
    have = _cols(db, "chalan_line")
    for c in ("asked", "credit_days"):                # credit_days: the order's credit days of the item, used on the sale bill
        if c not in have:
            db.execute("ALTER TABLE chalan_line ADD COLUMN %s INT" % c)
    if "credit_days" not in _cols(db, "sorder_line"):
        db.execute("ALTER TABLE sorder_line ADD COLUMN credit_days INT")
    db.execute("CREATE INDEX IF NOT EXISTS ix_chalan_order ON chalan(order_id)")
    db.execute("CREATE INDEX IF NOT EXISTS ix_chalan_status ON chalan(status)")
    db.commit()


# ---------------------------------------------------------------- stock: in the godown, booked on chalans to load, free
def stock_info(db, item_ids, gid, skip_chalan=None):
    ids = sorted({int(i) for i in item_ids if i})
    if not ids:
        return {}
    ph = ",".join("?" * len(ids))
    here = dict(db.execute("SELECT item_id, SUM(qty) FROM stock_move WHERE godown_id=? AND item_id IN (%s) GROUP BY item_id" % ph, [gid] + ids).fetchall()) if gid else {}
    tot = dict(db.execute("SELECT item_id, SUM(qty) FROM stock_move WHERE item_id IN (%s) GROUP BY item_id" % ph, ids).fetchall())
    q = ("SELECT cl.item_id, SUM(cl.qty) FROM chalan_line cl JOIN chalan c ON c.id=cl.chalan_id WHERE c.status='to_load' AND c.godown_id=? "
         "AND cl.item_id IN (%s)" % ph) + (" AND c.id<>?" if skip_chalan else "") + " GROUP BY cl.item_id"
    booked = dict(db.execute(q, [gid] + ids + ([int(skip_chalan)] if skip_chalan else [])).fetchall()) if gid else {}
    out = {}
    for i in ids:
        h, b, t = here.get(i) or 0, booked.get(i) or 0, tot.get(i) or 0
        out[i] = {"here": qn(h), "booked": qn(b), "free": qn(h - b), "other": qn(t - h)}
    return out


def state_of(st, qty):
    """ok: enough free stock; short: some but not enough; none: nothing free in this godown."""
    if not st:
        return "none"
    return "ok" if st["free"] >= qty - 1e-9 else ("short" if st["free"] > 0 else "none")


def _short_text(it, st, qty, gname):
    s = state_of(st, qty)
    if s == "ok":
        return ""
    u = it["unit"] or ""
    if s == "short":
        return "%s: %s mein sirf %g %s hai (chahiye %g)" % (I._label(it), gname, st["free"], u, qty)
    return "%s: %s mein stock nahi (chahiye %g %s)" % (I._label(it), gname, qty, u) + (", doosre godown mein %g hai" % st["other"] if st and st["other"] > 0 else "")


# ---------------------------------------------------------------- orders
def _number(db):
    return seq_no(db, "sorder", "number", "SO", 6)


def _order(db, oid):
    o = db.execute("SELECT o.*, p.name pn, p.phone pph, g.name gn FROM sorder o JOIN party p ON p.id=o.party_id LEFT JOIN godown g ON g.id=o.godown_id WHERE o.id=?",
                   (int(oid),)).fetchone()
    if not o:
        raise ErpError("Order nahi mila")
    return o


def _moved(db, oid):
    """item_id -> (loaded, on chalans to load) for this order."""
    sent, load = {}, {}
    for r in db.execute("SELECT cl.item_id, c.status, SUM(cl.qty) q FROM chalan_line cl JOIN chalan c ON c.id=cl.chalan_id WHERE c.order_id=? "
                        "AND c.status IN ('to_load','open','invoiced') GROUP BY cl.item_id, c.status", (int(oid),)):
        d = load if r["status"] == "to_load" else sent
        d[r["item_id"]] = d.get(r["item_id"], 0) + (r["q"] or 0)
    return sent, load


def _lines(db, o, with_stock=True, gid=None):
    rows = db.execute("SELECT l.*, it.name, it.brand, it.unit, it.weight_kg FROM sorder_line l JOIN item it ON it.id=l.item_id WHERE l.order_id=? ORDER BY l.pos, l.id",
                      (o["id"],)).fetchall()
    sent, load = _moved(db, o["id"])
    st = stock_info(db, [r["item_id"] for r in rows], gid or o["godown_id"]) if with_stock else {}
    out = []
    for r in rows:
        s, ld = sent.get(r["item_id"], 0), load.get(r["item_id"], 0)
        pend = max(r["qty"] - s - ld, 0)
        x = {"item_id": r["item_id"], "item": I._label(r), "unit": r["unit"], "weight_kg": r["weight_kg"] or 0, "qty": qn(r["qty"]), "kg": I.kg_of(r, r["qty"]),
             "rate": rs(r["rate"]), "amount": rs(round(r["qty"] * r["rate"] / 1000)), "credit_days": r["credit_days"], "loaded": qn(s), "loading": qn(ld), "pending": qn(pend),
             "pending_kg": I.kg_of(r, pend), "loaded_amount": rs(round(s * r["rate"] / 1000)), "loading_amount": rs(round(ld * r["rate"] / 1000)),
             "pending_amount": rs(round(pend * r["rate"] / 1000))}
        if with_stock:
            x["stock"] = st.get(r["item_id"])
            x["state"] = state_of(x["stock"], qn(pend)) if pend else "ok"
        out.append(x)
    return out


def refresh(db, oid):
    """open <-> done by itself: done when every item is loaded (nothing still to send, nothing waiting to load)."""
    o = db.execute("SELECT * FROM sorder WHERE id=?", (int(oid),)).fetchone()
    if not o or o["status"] not in ("open", "done"):
        return
    sent, load = _moved(db, oid)
    left = any(r["qty"] - sent.get(r["item_id"], 0) - load.get(r["item_id"], 0) > 0 or load.get(r["item_id"], 0) > 0
               for r in db.execute("SELECT item_id, qty FROM sorder_line WHERE order_id=?", (int(oid),)))
    st = "open" if left else "done"
    if st != o["status"]:
        db.execute("UPDATE sorder SET status=? WHERE id=?", (st, int(oid)))


def _clean_lines(db, lines):
    if not isinstance(lines, list) or not lines:
        raise ErpError("Kam se kam ek item daalein")
    out, seen = [], {}
    for l in lines:
        if not isinstance(l, dict) or not l.get("item_id"):
            continue
        it = I._item(db, int(l["item_id"]))
        if not it["active"]:
            raise ErpError("%s band (inactive) hai" % I._label(it))
        q = I.qty_of(it, l)
        if q <= 0:
            raise ErpError("%s ki qty zero se zyada honi chahiye" % I._label(it))
        rate = to_paisa(l.get("rate")) if l.get("rate") not in (None, "") else (it["sale_price"] or 0)
        if rate < 0:
            raise ErpError("%s ka rate minus mein nahi ho sakta" % I._label(it))
        cd = None
        if l.get("credit_days") not in (None, ""):        # credit days of this item (sugar 3 days, atta 10 days on one bill)
            try:
                cd = int(float(l.get("credit_days")))
            except (TypeError, ValueError):
                raise ErpError("%s ke udhaar din number mein likhein" % I._label(it))
            if cd < 0 or cd > 365:
                raise ErpError("%s ke udhaar din 0 se 365 tak hon" % I._label(it))
        if it["id"] in seen:                       # the same item twice: one line
            seen[it["id"]]["qty"] += q
            continue
        seen[it["id"]] = {"item": it, "qty": q, "rate": rate, "cd": cd}
        out.append(seen[it["id"]])
    if not out:
        raise ErpError("Kam se kam ek item daalein")
    if len(out) > 150:
        raise ErpError("Ek order mein 150 se zyada item nahi")
    return out


def _note(v, n=300):
    return " ".join(str(v or "").split())[:n]


def _locked(db, party_id, lines):
    """A customer whose credit days are locked gets those days on every item (as on the sale bill)."""
    d = acct.locked_credit(db, party_id)
    if d is not None:
        for l in lines:
            l["cd"] = d
    return lines


def create_order(db, user, b):
    p = I._party(db, int(b.get("party_id") or 0), ("customer",))
    g = I._godown(db, int(b.get("godown_id") or 0))
    lines = _locked(db, p["id"], _clean_lines(db, b.get("lines")))
    try:
        oid = db.execute("INSERT INTO sorder(number,odate,party_id,godown_id,note,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
                         (_number(db), _today(), p["id"], g["id"], _note(b.get("note")), user, _now())).lastrowid
        for i, l in enumerate(lines):
            db.execute("INSERT INTO sorder_line(order_id,item_id,qty,rate,pos,credit_days) VALUES(?,?,?,?,?,?)", (oid, l["item"]["id"], l["qty"], l["rate"], i, l["cd"]))
        num = db.execute("SELECT number FROM sorder WHERE id=?", (oid,)).fetchone()[0]
        audit(db, user, "order.create", "%s %s" % (num, p["name"]))
        db.commit()
    except Exception:
        db.rollback()
        raise
    st = stock_info(db, [l["item"]["id"] for l in lines], g["id"])
    warn = [w for w in (_short_text(l["item"], st.get(l["item"]["id"]), qn(l["qty"]), g["name"]) for l in lines) if w]
    tot = sum(round(l["qty"] * l["rate"] / 1000) for l in lines)
    return {"id": oid, "number": num, "total": rs(tot), "party": p["name"], "warnings": warn}


def edit_order(db, user, oid, b):
    o = _order(db, oid)
    if o["status"] not in ("open", "done"):
        raise ErpError("Sirf khula order badal sakte hain (ye order %s hai)" % SN.get(o["status"], o["status"]))
    lines = _clean_lines(db, b.get("lines"))
    sent, load = _moved(db, oid)
    lines = _locked(db, int(b["party_id"]) if b.get("party_id") else o["party_id"], lines)
    used = {i: sent.get(i, 0) + load.get(i, 0) for i in set(sent) | set(load)}
    new = {l["item"]["id"]: l for l in lines}
    for iid, q in used.items():
        if q <= 0:
            continue
        it = I._item(db, iid)
        if iid not in new:
            raise ErpError("%s pehle se chalan pe hai (%g %s): order se nahi hata sakte" % (I._label(it), qn(q), it["unit"]))
        if new[iid]["qty"] < q:
            raise ErpError("%s: %g %s pehle se chalan pe hai, order is se kam nahi ho sakta" % (I._label(it), qn(q), it["unit"]))
    party_id, gid = o["party_id"], o["godown_id"]
    if b.get("party_id") and int(b["party_id"]) != o["party_id"]:
        if db.execute("SELECT 1 FROM chalan WHERE order_id=? AND status IN ('to_load','open','invoiced')", (int(oid),)).fetchone():
            raise ErpError("Is order ke chalan ban chuke hain: customer nahi badal sakte")
        party_id = I._party(db, int(b["party_id"]), ("customer",))["id"]
    if b.get("godown_id"):
        gid = I._godown(db, int(b["godown_id"]))["id"]
    try:
        old = {r["item_id"]: (r["rate"], r["credit_days"]) for r in db.execute("SELECT item_id, rate, credit_days FROM sorder_line WHERE order_id=?", (int(oid),))}
        db.execute("DELETE FROM sorder_line WHERE order_id=?", (int(oid),))
        for i, l in enumerate(lines):
            db.execute("INSERT INTO sorder_line(order_id,item_id,qty,rate,pos,credit_days) VALUES(?,?,?,?,?,?)", (int(oid), l["item"]["id"], l["qty"], l["rate"], i, l["cd"]))
            if l["item"]["id"] in old and old[l["item"]["id"]] != (l["rate"], l["cd"]):      # chalans not billed yet get the new rate / credit days
                db.execute("UPDATE chalan_line SET rate=?, credit_days=? WHERE item_id=? AND chalan_id IN (SELECT id FROM chalan WHERE order_id=? AND status IN ('to_load','open'))",
                           (l["rate"], l["cd"], l["item"]["id"], int(oid)))
        db.execute("UPDATE sorder SET party_id=?, godown_id=?, note=? WHERE id=?", (party_id, gid, _note(b.get("note", o["note"])), int(oid)))
        refresh(db, oid)
        audit(db, user, "order.edit", o["number"])
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"id": int(oid), "number": o["number"]}


def set_state(db, user, oid, action, b=None):
    o = _order(db, oid)
    note = _note((b or {}).get("note"), 200)
    if action == "close":
        if o["status"] not in ("open", "done"):
            raise ErpError("Ye order %s hai" % SN.get(o["status"], o["status"]))
        db.execute("UPDATE sorder SET status='closed', closed_by=?, closed_at=?, close_note=? WHERE id=?", (user, _now(), note, o["id"]))
    elif action == "cancel":
        if o["status"] not in ("open", "done", "closed"):
            raise ErpError("Ye order %s hai" % SN.get(o["status"], o["status"]))
        if db.execute("SELECT 1 FROM chalan WHERE order_id=? AND status IN ('to_load','open','invoiced')", (o["id"],)).fetchone():
            raise ErpError("Is order ka maal chalan pe ja chuka hai: cancel nahi ho sakta. 'Order band karein' dabayein (aur maal nahi jayega).")
        db.execute("UPDATE sorder SET status='cancelled', closed_by=?, closed_at=?, close_note=? WHERE id=?", (user, _now(), note, o["id"]))
    elif action == "reopen":
        if o["status"] != "closed":
            raise ErpError("Sirf band order dobara khul sakta hai")
        db.execute("UPDATE sorder SET status='open', closed_by='', closed_at='', close_note='' WHERE id=?", (o["id"],))
        refresh(db, o["id"])
    else:
        raise ErpError("Unknown action")
    audit(db, user, "order." + action, o["number"])
    db.commit()
    return {"id": o["id"], "number": o["number"], "status": db.execute("SELECT status FROM sorder WHERE id=?", (o["id"],)).fetchone()[0]}


def _chalans_of(db, oid):
    out = []
    for c in db.execute("SELECT c.*, i.number inv FROM chalan c LEFT JOIN invoice i ON i.id=c.invoice_id WHERE c.order_id=? ORDER BY c.id", (int(oid),)):
        ls = db.execute("SELECT cl.qty, cl.asked, it.name, it.brand, it.unit, it.weight_kg FROM chalan_line cl JOIN item it ON it.id=cl.item_id WHERE cl.chalan_id=?",
                        (c["id"],)).fetchall()
        out.append({"id": c["id"], "number": c["number"], "date": c["cdate"], "status": c["status"], "invoice": c["inv"] or "", "invoice_id": c["invoice_id"],
                    "vehicle": c["vehicle"] or "", "loaded_by": c["loaded_by"] or "", "loaded_at": c["loaded_at"] or "", "made_at": c["made_at"] or "",
                    "made_by": c["created_by"] or "", "note": c["load_note"] or "",
                    "items": ", ".join("%s %g %s" % (I._label(l), qn(l["qty"] if c["status"] != "to_load" else (l["asked"] or l["qty"])), l["unit"]) for l in ls)})
    return out


def get_order(db, oid, gid=None):
    o = _order(db, oid)
    ls = _lines(db, o, True, int(gid) if gid else None)
    g = db.execute("SELECT name FROM godown WHERE id=?", (int(gid) if gid else o["godown_id"],)).fetchone()
    return {"id": o["id"], "number": o["number"], "date": o["odate"], "party_id": o["party_id"], "party": o["pn"], "phone": o["pph"] or "",
            "godown_id": o["godown_id"], "godown": o["gn"] or "", "stock_godown": g[0] if g else "", "status": o["status"], "note": o["note"] or "",
            "by": o["created_by"] or "", "at": o["created_at"] or "", "closed_by": o["closed_by"] or "", "closed_at": o["closed_at"] or "", "close_note": o["close_note"] or "",
            "lines": ls, "total": round(sum(l["amount"] for l in ls), 2), "pending": round(sum(l["pending"] for l in ls), 3),
            "loading": round(sum(l["loading"] for l in ls), 3), "loaded": round(sum(l["loaded"] for l in ls), 3), "chalans": _chalans_of(db, o["id"]),
            "loaded_amount": round(sum(l["loaded_amount"] for l in ls), 2), "loading_amount": round(sum(l["loading_amount"] for l in ls), 2),
            "pending_amount": round(sum(l["pending_amount"] for l in ls), 2)}


def list_orders(db, status="active", party_id=None, mine=None, q=""):
    sql, a = "SELECT o.*, p.name pn FROM sorder o JOIN party p ON p.id=o.party_id WHERE 1=1", []
    if status == "active":
        sql += " AND o.status='open'"
    elif status in STATES:
        sql += " AND o.status=?"; a.append(status)
    if party_id:
        sql += " AND o.party_id=?"; a.append(int(party_id))
    if mine:
        sql += " AND o.created_by=?"; a.append(mine)
    q = (q or "").strip().lower()
    out = []
    for o in db.execute(sql + " ORDER BY o.id DESC LIMIT 400", a):
        if q and q not in (o["pn"] or "").lower() and q not in (o["number"] or "").lower():
            continue
        ls = _lines(db, o, False)
        n_load = db.execute("SELECT COUNT(*) FROM chalan WHERE order_id=? AND status='to_load'", (o["id"],)).fetchone()[0]
        out.append({"id": o["id"], "number": o["number"], "date": o["odate"], "party": o["pn"], "party_id": o["party_id"], "status": o["status"], "by": o["created_by"],
                    "items": len(ls), "total": round(sum(l["amount"] for l in ls), 2), "qty": round(sum(l["qty"] for l in ls), 3),
                    "loaded": round(sum(l["loaded"] for l in ls), 3), "loading": round(sum(l["loading"] for l in ls), 3),
                    "pending": round(sum(l["pending"] for l in ls), 3), "to_load": n_load, "loaded_amount": round(sum(l["loaded_amount"] for l in ls), 2),
                    "left": ", ".join("%s %g %s" % (l["item"], l["pending"], l["unit"]) for l in ls if l["pending"] > 0)[:300]})
    return out


# ---------------------------------------------------------------- chalan from the order (waits for loading)
def make_chalan(db, user, oid, b):
    o = _order(db, oid)
    if o["status"] != "open":
        raise ErpError("Chalan sirf khule order se banta hai (ye order %s hai)" % SN.get(o["status"], o["status"]))
    g = I._godown(db, int(b.get("godown_id") or o["godown_id"]))
    ol = {r["item_id"]: r for r in db.execute("SELECT * FROM sorder_line WHERE order_id=?", (o["id"],))}
    sent, load = _moved(db, o["id"])
    want = []
    for l in (b.get("lines") or []):
        if not isinstance(l, dict) or not l.get("item_id"):
            continue
        iid = int(l["item_id"])
        if iid not in ol:
            raise ErpError("Ye item order mein nahi hai")
        it = I._item(db, iid)
        q = I.qty_of(it, l)
        if q < 0:
            raise ErpError("%s ki qty minus mein nahi ho sakti" % I._label(it))
        if q == 0:
            continue
        pend = ol[iid]["qty"] - sent.get(iid, 0) - load.get(iid, 0)
        if q > pend:
            raise ErpError("%s: is order pe sirf %g %s baqi hai" % (I._label(it), qn(max(pend, 0)), it["unit"]))
        want.append((it, q, ol[iid]["rate"], ol[iid]["credit_days"]))
    if not want:
        raise ErpError("Kam se kam ek item ki qty likhein")
    st = stock_info(db, [w[0]["id"] for w in want], g["id"])
    try:
        cid = db.execute("INSERT INTO chalan(number,cdate,party_id,godown_id,vehicle,driver,note,created_by,status,order_id,made_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                         (I._chalan_no(db), _today(), o["party_id"], g["id"], _note(b.get("vehicle"), 40), _note(b.get("driver"), 60), _note(b.get("note")), user,
                          "to_load", o["id"], _now())).lastrowid
        for it, q, rate, cd in want:
            db.execute("INSERT INTO chalan_line(chalan_id,item_id,qty,rate,cost,asked,credit_days) VALUES(?,?,?,?,0,?,?)", (cid, it["id"], q, rate, q, cd))
        num = db.execute("SELECT number FROM chalan WHERE id=?", (cid,)).fetchone()[0]
        refresh(db, o["id"])
        audit(db, user, "chalan.toload", "%s for %s" % (num, o["number"]))
        db.commit()
    except Exception:
        db.rollback()
        raise
    warn = [w for w in (_short_text(it, st.get(it["id"]), qn(q), g["name"]) for it, q, r, cd in want) if w]
    return {"id": cid, "number": num, "order": o["number"], "party": o["pn"], "godown": g["name"], "to_load": True, "warnings": warn}


# ---------------------------------------------------------------- loading (godown keeper)
def _chalan(db, cid):
    c = db.execute("SELECT c.*, p.name pn, g.name gn, o.number onum FROM chalan c JOIN party p ON p.id=c.party_id JOIN godown g ON g.id=c.godown_id "
                   "LEFT JOIN sorder o ON o.id=c.order_id WHERE c.id=?", (int(cid),)).fetchone()
    if not c:
        raise ErpError("Chalan nahi mila")
    return c


def load_detail(db, cid):
    c = _chalan(db, cid)
    ls = db.execute("SELECT cl.*, it.name, it.brand, it.unit, it.weight_kg FROM chalan_line cl JOIN item it ON it.id=cl.item_id WHERE cl.chalan_id=? ORDER BY cl.id",
                    (c["id"],)).fetchall()
    st = stock_info(db, [l["item_id"] for l in ls], c["godown_id"], skip_chalan=c["id"])
    went = c["status"] in ("open", "invoiced") or (c["status"] == "cancelled" and db.execute(       # v12v: cancelled before loading = nothing loaded
        "SELECT 1 FROM stock_move WHERE doc_type='DC' AND doc_id=? LIMIT 1", (c["id"],)).fetchone() is not None)
    lines = []
    for l in ls:
        ask = l["asked"] if l["asked"] is not None else l["qty"]
        s = st.get(l["item_id"])
        lines.append({"item_id": l["item_id"], "item": I._label(l), "unit": l["unit"], "weight_kg": l["weight_kg"] or 0, "asked": qn(ask), "kg": I.kg_of(l, ask),
                      "loaded": (qn(l["qty"]) if went else 0) if c["status"] != "to_load" else None, "stock": s, "state": state_of(s, qn(ask))})
    return {"id": c["id"], "number": c["number"], "date": c["cdate"], "status": c["status"], "party": c["pn"], "party_id": c["party_id"], "godown": c["gn"],
            "godown_id": c["godown_id"], "vehicle": c["vehicle"] or "", "driver": c["driver"] or "", "note": c["note"] or "", "order_id": c["order_id"],
            "order": c["onum"] or "", "made_by": c["created_by"] or "", "made_at": c["made_at"] or "", "loaded_by": c["loaded_by"] or "",
            "loaded_at": c["loaded_at"] or "", "load_note": c["load_note"] or "", "lines": lines}


def loading_list(db, gid=None):
    sql, a = "SELECT id FROM chalan WHERE status='to_load'", []
    if gid:
        sql += " AND godown_id=?"; a.append(int(gid))
    waiting = [load_detail(db, r[0]) for r in db.execute(sql + " ORDER BY id", a)]
    sql2, a2 = "SELECT id FROM chalan WHERE loaded_at<>'' AND loaded_at>=? AND order_id IS NOT NULL", [(dt.date.today() - dt.timedelta(days=2)).isoformat()]
    if gid:
        sql2 += " AND godown_id=?"; a2.append(int(gid))
    done = [load_detail(db, r[0]) for r in db.execute(sql2 + " ORDER BY loaded_at DESC LIMIT 15", a2)]
    return {"waiting": waiting, "done": done}


def confirm_load(db, user, cid, b):
    c = _chalan(db, cid)
    if c["status"] != "to_load":
        raise ErpError("%s load ke liye nahi hai (%s)" % (c["number"], {"open": "pehle hi load ho chuka", "invoiced": "bill ban chuka", "cancelled": "cancel ho chuka"}.get(c["status"], c["status"])))
    day = _today()
    acct.check_open(db, day)
    got = {}
    for l in (b.get("lines") or []):
        if isinstance(l, dict) and l.get("item_id"):
            got[int(l["item_id"])] = l
    ls = db.execute("SELECT * FROM chalan_line WHERE chalan_id=? ORDER BY id", (c["id"],)).fetchall()
    plan, short = [], []
    for l in ls:
        it = I._item(db, l["item_id"])
        ask = l["asked"] if l["asked"] is not None else l["qty"]
        if l["item_id"] in got:
            q = I.qty_of(it, got[l["item_id"]])
        else:
            q = ask
        if q < 0:
            raise ErpError("%s: load qty minus mein nahi ho sakti" % I._label(it))
        if q > ask:
            raise ErpError("%s: %g %s manga tha. Is chalan pe is se zyada load nahi ho sakta - naya chalan banwayein." % (I._label(it), qn(ask), it["unit"]))
        plan.append((l, it, q))
        if q < ask:
            short.append("%s %g %s" % (I._label(it), qn(ask - q), it["unit"]))
    if not any(q > 0 for l, it, q in plan):
        raise ErpError("Kuch load nahi hua. Agar maal nahi ja sakta to 'Load nahi ho sakta' dabayein.")
    veh = _note(b.get("vehicle", c["vehicle"]), 40)
    drv = _note(b.get("driver", c["driver"]), 60)
    try:
        total = 0
        for l, it, q in plan:
            if q == 0:
                db.execute("DELETE FROM chalan_line WHERE id=?", (l["id"],))
                continue
            cost = I.cost_of(db, it["id"], q) or I.last_cost(db, it["id"], q)
            I._move(db, it["id"], c["godown_id"], -q, -cost, day, "DC", c["id"], "chalan")
            db.execute("UPDATE chalan_line SET qty=?, cost=? WHERE id=?", (q, cost, l["id"]))
            total += cost
        jid = None
        if total:
            jid = acct.post(db, user, day, "DC", "Delivery chalan", [{"account": "1430", "debit": rs(total)}, {"account": "1410", "credit": rs(total)}],
                            ref_type="chalan", ref_id=c["id"], commit=False)
        note = ("Load nahi hua: " + ", ".join(short)) if short else ""
        extra = _note(b.get("note"), 200)
        if extra:
            note = (note + ". " if note else "") + extra
        db.execute("UPDATE chalan SET status='open', cdate=?, vehicle=?, driver=?, journal_id=?, loaded_by=?, loaded_at=?, load_note=? WHERE id=?",
                   (day, veh, drv, jid, user, _now(), note, c["id"]))
        neg = []                                    # v12v: loaded more than the books show: tell, so the purchase / stock gets entered
        for l, it, q in plan:
            if q > 0:
                h = I.on_hand(db, it["id"], c["godown_id"])
                if h < 0:
                    neg.append("%s: books mein %g %s (minus)" % (I._label(it), qn(h), it["unit"]))
        if c["order_id"]:
            refresh(db, c["order_id"])
        audit(db, user, "chalan.loaded", c["number"] + ((" short: " + ", ".join(short)) if short else ""))
        _tell(db, c["created_by"], user, "%s load ho gaya" % c["number"],
              "%s: maal %s ne load kiya%s.%s" % (c["pn"], user, (" (gaari " + veh + ")") if veh else "", (" Load nahi hua: " + ", ".join(short) + " (order " + (c["onum"] or "") + " pe baqi hai).") if short else ""),
              ["orders", str(c["order_id"])] if c["order_id"] else ["chlist", ""])
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"id": c["id"], "number": c["number"], "short": short, "party": c["pn"], "order_id": c["order_id"], "minus": neg}


def cancel_load(db, user, cid, b):
    c = _chalan(db, cid)
    if c["status"] != "to_load":
        raise ErpError("%s load ke liye nahi hai" % c["number"])
    why = _note((b or {}).get("reason"), 200)
    if not why:
        raise ErpError("Wajah likhein ke maal kyun load nahi ho sakta")
    db.execute("UPDATE chalan SET status='cancelled', load_note=?, loaded_by=?, loaded_at=? WHERE id=?", ("Load nahi hua: " + why, user, _now(), c["id"]))
    if c["order_id"]:
        refresh(db, c["order_id"])
    audit(db, user, "chalan.notloaded", "%s: %s" % (c["number"], why))
    _tell(db, c["created_by"], user, "%s load nahi hua" % c["number"], "%s: %s ne kaha maal load nahi ho sakta: %s. Maal order %s pe baqi hai." % (c["pn"], user, why, c["onum"] or ""),
          ["orders", str(c["order_id"])] if c["order_id"] else ["chlist", ""])
    db.commit()
    return {"id": c["id"], "number": c["number"], "status": "cancelled"}


def _tell(db, to, frm, title, body, link):
    if not to or to == frm:
        return
    try:
        from . import mywork as MW
        MW.notify(db, to, "done", title, body, link, frm)
    except Exception:
        pass


# ---------------------------------------------------------------- print
CSS_EXTRA = ".big{font-size:22px;font-weight:800;letter-spacing:1px;border:2px solid #1F3A5F;color:#1F3A5F;display:inline-block;padding:2px 12px;margin:6px 0}.box{width:90px}"


def print_loading(db, cid, auto=False):
    from . import printing as P
    d = load_detail(db, cid)
    b = P._head(db, "Loading slip", d["number"], _dmy(d["date"]))
    b += "<style>%s</style>" % CSS_EXTRA
    b += "<div class='big'>LOAD KARNA HAI</div>" if d["status"] == "to_load" else ""
    b += ("<div class='meta'><div><span>Customer:</span> <b>%s</b></div><div><span>Godown:</span> %s</div><div><span>Gaari:</span> %s</div>"
          "<div><span>Driver:</span> %s</div>%s<div><span>Banaya:</span> %s %s</div>%s</div>") % (
        e(d["party"]), e(d["godown"]), e(d["vehicle"]), e(d["driver"]), ("<div><span>Order:</span> %s</div>" % e(d["order"])) if d["order"] else "",
        e(d["made_by"]), e(_dmy(d["made_at"][:10]) + d["made_at"][10:16]), ("<div><span>Note:</span> %s</div>" % e(d["note"])) if d["note"] else "")
    b += "<table><tr><th>#</th><th>Item</th><th class='r'>Load karna hai</th><th class='r'>Wazan kg</th><th class='r'>Kitna load hua</th></tr>"
    tq = tk = 0
    for i, l in enumerate(d["lines"], 1):
        tq += l["asked"]; tk += l["kg"] or 0
        b += "<tr><td>%d</td><td>%s <span style='color:#5b6877'>(%s)</span></td><td class='r'><b>%s</b></td><td class='r'>%s</td><td class='r box'>%s</td></tr>" % (
            i, e(l["item"]), e(l["unit"]), P.fm(l["asked"]), (P.fm(l["kg"]) if l["kg"] else ""), P.fm(l["loaded"]) if l["loaded"] is not None else "")
    b += "<tr class='tot'><td></td><td>Total</td><td class='r'>%s</td><td class='r'>%s</td><td></td></tr></table>" % (P.fm(round(tq, 3)), P.fm(round(tk, 3)) if tk else "")
    b += "<p class='sub'>Maal load karein, jitna load hua likhein, phir phone pe 'Load ho gaya' dabayein (Loading).</p>"
    b += "<div class='sig'><div>Load kiya (godown)</div><div>Driver</div><div>Check kiya</div></div>"
    return P.page(b, auto)


def print_order(db, oid, auto=False):
    from . import printing as P
    from . import urdubill as U
    o = get_order(db, oid)
    if not U.on(db):
        return _print_order_en(db, o, auto)
    L = U.L
    b = U.head(db, "Order", "آرڈر", o["number"], o["date"]).replace("<b>Order</b><span class='urt'>", "<b>Sale order</b><span class='urt'>Order &middot; ", 1)
    if o["status"] in ("cancelled", "closed"):
        b += "<div class='void'>%s</div>" % (L("Cancel", "منسوخ") if o["status"] == "cancelled" else L("Band", "بند"))
    b += ("<div class='meta'><div><span>%s:</span> <b>%s</b></div><div><span>%s:</span> %s</div><div><span>%s:</span> %s</div>%s</div>"
          % (L("Gahak", "گاہک"), e(o["party"]), L("Godown", "گودام"), e(o["godown"]), L("Order liya", "آرڈر لیا"), e(o["by"]),
             ("<div><span>%s:</span> %s</div>" % (L("Note", "نوٹ"), e(o["note"]))) if o["note"] else ""))
    b += ("<table><tr><th>#</th><th>%s</th><th class='r'>%s</th><th class='r'>%s</th><th class='r'>%s</th><th class='r'>%s</th><th class='r'>%s</th>"
          "<th class='r'>%s</th><th class='r'>%s</th></tr>") % (L("Maal", "مال"), L("Tadaad", "تعداد"), L("Wazan kg", "وزن کلو"), L("Rate", "ریٹ"), L("Raqam", "رقم"),
                                                             L("Udhaar din", "ادھار دن"), L("Load hua", "لوڈ ہوا"), L("Baqi", "باقی"))
    for i, l in enumerate(o["lines"], 1):
        b += ("<tr><td>%d</td><td>%s <span style='color:#5b6877'>(%s)</span></td><td class='r'>%s</td><td class='r'>%s</td><td class='r'>%s</td><td class='r'>%s</td>"
              "<td class='r'>%s</td><td class='r'>%s</td><td class='r'>%s</td></tr>") % (i, e(l["item"]), e(l["unit"]), P.fm(l["qty"]), (P.fm(l["kg"]) if l["kg"] else ""), P.fm(l["rate"]),
                                                                                     P.fm(l["amount"]), "" if l["credit_days"] is None else l["credit_days"],
                                                                                     P.fm(l["loaded"]), P.fm(l["pending"] if o["status"] == "open" else 0))
    b += "<tr class='tot'><td></td><td>%s</td><td></td><td></td><td></td><td class='r'>Rs %s</td><td></td><td></td><td></td></tr></table>" % (L("Kul", "کل"), P.fm(o["total"]))
    if o["chalans"]:
        b += ("<b>%s</b><table><tr><th>%s</th><th>%s</th><th>%s</th><th>%s</th></tr>" % (L("Chalan", "چالان"), L("Chalan", "چالان"), L("Tareekh", "تاریخ"), L("Maal", "مال"),
                                                                                         L("Haalat", "حالت"))
              + "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (e(c["number"]), e(_dmy(c["date"])), e(c["items"]), _status_ur(c)) for c in o["chalans"]) + "</table>")
    b += "<div class='sig'><div>%s</div><div>%s</div><div>%s</div></div>" % (L("Order liya", "آرڈر لیا"), L("Check kiya", "چیک کیا"), L("Gahak", "گاہک"))
    b += "<div class='thanks'>%s</div>" % L("Shukriya", "شکریہ")
    return U.page(b, auto)


def _status_ur(c):
    from .urdubill import L
    return {"to_load": L("Load hona hai", "لوڈ ہونا ہے"), "open": L("Load ho gaya, bill baqi", "لوڈ ہو گیا، بل باقی"),
            "invoiced": L("Bill ban gaya", "بل بن گیا") + " " + e(c.get("invoice") or ""), "cancelled": L("Cancel", "منسوخ")}.get(c["status"], e(c["status"]))


def _print_order_en(db, o, auto=False):
    from . import printing as P
    b = P._head(db, "Sale order", o["number"], _dmy(o["date"]))
    if o["status"] in ("cancelled", "closed"):
        b += "<div class='void'>%s</div>" % e(o["status"].upper())
    b += ("<div class='meta'><div><span>Customer:</span> <b>%s</b></div><div><span>Godown:</span> %s</div><div><span>Order taken by:</span> %s</div>%s</div>"
          % (e(o["party"]), e(o["godown"]), e(o["by"]), ("<div><span>Note:</span> %s</div>" % e(o["note"])) if o["note"] else ""))
    b += "<table><tr><th>#</th><th>Item</th><th class='r'>Qty</th><th class='r'>Weight kg</th><th class='r'>Rate</th><th class='r'>Amount</th><th class='r'>Credit days</th><th class='r'>Loaded</th><th class='r'>Still to send</th></tr>"
    for i, l in enumerate(o["lines"], 1):
        b += ("<tr><td>%d</td><td>%s <span style='color:#5b6877'>(%s)</span></td><td class='r'>%s</td><td class='r'>%s</td><td class='r'>%s</td><td class='r'>%s</td>"
              "<td class='r'>%s</td><td class='r'>%s</td><td class='r'>%s</td></tr>") % (i, e(l["item"]), e(l["unit"]), P.fm(l["qty"]), (P.fm(l["kg"]) if l["kg"] else ""), P.fm(l["rate"]),
                                                                 P.fm(l["amount"]), "" if l["credit_days"] is None else l["credit_days"], P.fm(l["loaded"]), P.fm(l["pending"]))
    b += "<tr class='tot'><td></td><td>Total</td><td></td><td></td><td></td><td class='r'>Rs %s</td><td></td><td></td><td></td></tr></table>" % P.fm(o["total"])
    if o["chalans"]:
        b += "<b>Chalans</b><table><tr><th>Chalan</th><th>Date</th><th>Items</th><th>Status</th></tr>" + "".join(
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (e(c["number"]), e(_dmy(c["date"])), e(c["items"]), e(_status_text(c))) for c in o["chalans"]) + "</table>"
    b += "<div class='sig'><div>Order taken by</div><div>Checked by</div><div>Customer</div></div>"
    return P.page(b, auto)


def _status_text(c):
    return {"to_load": "To load", "open": "Loaded (bill not made)", "invoiced": "Billed " + (c.get("invoice") or ""), "cancelled": "Cancelled"}.get(c["status"], c["status"])


def _wrap_print(orig):
    def chalan(db, cid, auto=False):
        r = db.execute("SELECT status, order_id FROM chalan WHERE id=?", (int(cid),)).fetchone()
        if r and r["status"] == "to_load":
            return print_loading(db, cid, auto)
        out = orig(db, cid, auto)
        if r and r["order_id"]:
            try:
                c = _chalan(db, cid)
                add = "<div><span>Order:</span> %s</div>" % e(c["onum"] or "")
                if c["loaded_by"]:
                    add += "<div><span>Loaded by:</span> %s %s</div>" % (e(c["loaded_by"]), e(_dmy(c["loaded_at"][:10]) + c["loaded_at"][10:16]))
                out = out.replace(b"<div class='meta'>", b"<div class='meta'>" + add.encode(), 1)
            except Exception:
                pass
        return out
    chalan._v12u = True
    return chalan


def _wrap_cancel(orig):
    """A loaded chalan whose goods had no cost has no journal entry: it is cancelled by moving the stock back only."""
    def cancel_chalan(db, user, cid):
        c = db.execute("SELECT * FROM chalan WHERE id=?", (cid,)).fetchone()
        if not c or c["status"] != "open" or c["journal_id"]:
            r = orig(db, user, cid)
            if c and c["order_id"]:                 # the order has goods to send again
                refresh(db, c["order_id"]); db.commit()
            return r
        acct.check_open(db, c["cdate"])
        try:
            for m in db.execute("SELECT * FROM stock_move WHERE doc_type='DC' AND doc_id=?", (cid,)).fetchall():
                I._move(db, m["item_id"], m["godown_id"], -m["qty"], -m["value"], c["cdate"], "VOID", cid, "cancel " + c["number"])
            db.execute("UPDATE chalan SET status='cancelled' WHERE id=?", (cid,))
            if c["order_id"]:
                refresh(db, c["order_id"])
            audit(db, user, "chalan.cancel", c["number"])
            db.commit()
        except Exception:
            db.rollback()
            raise
    cancel_chalan._v12u = True
    return cancel_chalan


# ---------------------------------------------------------------- My work
def w_load(db, u, P):
    if "load" not in P:
        return None
    from . import mywork as MW
    rows = []
    for c in db.execute("SELECT c.*, p.name pn, g.name gn, (SELECT COUNT(*) FROM chalan_line WHERE chalan_id=c.id) n FROM chalan c JOIN party p ON p.id=c.party_id "
                        "JOIN godown g ON g.id=c.godown_id WHERE c.status='to_load' ORDER BY c.id"):
        rows.append({"ref": c["number"], "title": "%s  %s" % (c["number"], c["pn"]), "by": c["created_by"],
                     "sub": "%d item, %s se%s. Load karke 'Load ho gaya' dabayein." % (c["n"], c["gn"], (", gaari " + c["vehicle"]) if c["vehicle"] else ""),
                     "go": ["loading", str(c["id"])]})
    if not rows:
        return None
    return MW._item("loading", "Godown", "Load karne wale chalan", "Maal gaari pe load karein, jitna load hua likhein aur 'Load ho gaya' dabayein.", rows, ["loading", ""])


def w_orders(db, u, P):
    if "order" not in P:
        return None
    from . import mywork as MW
    rows = []
    for o in list_orders(db, "active", mine=u["username"]):
        if o["pending"] <= 0:
            continue
        rows.append({"ref": o["number"], "title": "%s  %s" % (o["number"], o["party"]), "sub": "Baqi: " + o["left"], "go": ["orders", str(o["id"])]})
    if not rows:
        return None
    return MW._item("sorders", "Sales", "Orders jin ka maal baqi hai", "Baqi maal ka delivery chalan banayein, ya order band karein.", rows,
                    ["orders", ""], soft=True)


# ---------------------------------------------------------------- API
def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def _body(ctx):
    b = ctx.get("body")
    if not isinstance(b, dict):
        raise ErpError("Wrong data")
    return b


def _can(ctx, *perms):
    from . import auth
    if not any(auth.can(ctx["user"], p) for p in perms):
        raise ErpError("You do not have permission for this")


def _int(v, what="number"):
    try:
        return int(v)
    except (TypeError, ValueError):
        raise ErpError("Wrong %s" % what)


def api_list(ctx):
    pid = _q(ctx, "party_id")
    return list_orders(_db(), _q(ctx, "status") or "active", _int(pid, "customer") if pid else None, _q(ctx, "by") or None, _q(ctx, "q"))


def api_get(ctx):
    gid = _q(ctx, "godown_id")
    return get_order(_db(), int(ctx["m"].group(1)), _int(gid, "godown") if gid else None)


def api_stock(ctx):
    ids = [int(x) for x in (_q(ctx, "ids") or "").split(",") if x.strip().isdigit()][:200]
    gid = _q(ctx, "godown_id")
    return {str(k): v for k, v in stock_info(_db(), ids, _int(gid, "godown") if gid else None).items()}


def api_new(ctx):
    return create_order(_db(), ctx["user"]["username"], _body(ctx))


def api_edit(ctx):
    return edit_order(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), _body(ctx))


def api_state(ctx):
    return set_state(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), ctx["m"].group(2), ctx.get("body") if isinstance(ctx.get("body"), dict) else {})


def api_chalan(ctx):
    return make_chalan(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), _body(ctx))


def api_loading(ctx):
    _can(ctx, "load", "order", "view")
    gid = _q(ctx, "godown_id")
    return loading_list(_db(), _int(gid, "godown") if gid else None)


def api_load_get(ctx):
    _can(ctx, "load", "order", "view")
    return load_detail(_db(), int(ctx["m"].group(1)))


def api_loaded(ctx):
    return confirm_load(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), _body(ctx))


def api_notload(ctx):
    _can(ctx, "load", "order")
    return cancel_load(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), ctx.get("body") if isinstance(ctx.get("body"), dict) else {})


def print_order_route(ctx):
    ctx["ctype"] = "text/html; charset=utf-8"
    return print_order(_db(), int(ctx["m"].group(1)), _q(ctx, "print") == "1")


# ---------------------------------------------------------------- rights
def _rights():
    """New rights: 'order' (take sale orders, make chalans for loading) and 'load' (godown keeper: load the chalans).
    A new role 'sales' (order taker) is added; the store keeper gets loading."""
    from . import auth
    A = auth
    A.ALL.update({"order", "load"})
    for r in ("owner", "admin", "manager"):
        if r in A.ROLES:
            A.ROLES[r].update({"order", "load"})
    for r, p in (("accountant", "order"), ("staff", "order"), ("store", "load")):
        if r in A.ROLES:
            A.ROLES[r].add(p)
    if "sales" not in A.ROLES:
        A.ROLES["sales"] = {"view", "order"}
        A.ROLE_TEXT["sales"] = "Order taker: sale orders and delivery chalans for loading"
        if "sales" not in A.ROLE_ORDER:
            A.ROLE_ORDER.insert(A.ROLE_ORDER.index("store") if "store" in A.ROLE_ORDER else len(A.ROLE_ORDER), "sales")
    if "store" in A.ROLE_TEXT and "loading" not in A.ROLE_TEXT["store"]:
        A.ROLE_TEXT["store"] = A.ROLE_TEXT["store"] + ", loading the chalans"


def install(g):
    if g.get("_v12u_installed"):
        return
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    _rights()
    route = g["route"]
    from .counters import ui_file
    route("GET", "/ui/(orders\\.js)")(ui_file)
    route("GET", "/api/orders", "view")(api_list)
    route("GET", "/api/orders/stock", "view")(api_stock)
    route("GET", "/api/orders/(\\d+)", "view")(api_get)
    route("POST", "/api/orders", "order")(api_new)
    route("POST", "/api/orders/(\\d+)", "order")(api_edit)
    route("POST", "/api/orders/(\\d+)/(close|cancel|reopen)", "order")(api_state)
    route("POST", "/api/orders/(\\d+)/chalan", "order")(api_chalan)
    route("GET", "/api/loading", "any")(api_loading)
    route("GET", "/api/loading/(\\d+)", "any")(api_load_get)
    route("POST", "/api/loading/(\\d+)/loaded", "load")(api_loaded)
    route("POST", "/api/loading/(\\d+)/cancel", "any")(api_notload)
    route("GET", "/print/order/(\\d+)", "view")(print_order_route)
    try:
        from . import printing as P
        if not getattr(P.chalan, "_v12u", False):
            P.chalan = _wrap_print(P.chalan)
        if not getattr(I.cancel_chalan, "_v12u", False):
            I.cancel_chalan = _wrap_cancel(I.cancel_chalan)
        from . import urdubill as UB              # bills for customers in Roman Urdu + Urdu (after the loading slip wrapper)
        UB.install()
        UB.install_routes(g)                      # counter slips in English + Roman Urdu + Urdu, customer statement print
        from . import finder as FD                # main search: bills / chalans / orders / vouchers by number
        FD.install(g)
    except Exception as x:
        import sys
        sys.stderr.write("v12u chalan print not joined: %r\n" % (x,))
    try:
        from . import mywork as MW
        for fn in (w_load, w_orders):
            if fn.__name__ not in [f.__name__ for f in MW.SOURCES]:
                MW.SOURCES.append(fn)
    except Exception as x:
        import sys
        sys.stderr.write("v12u my work not joined: %r\n" % (x,))
    g["_v12u_installed"] = True
