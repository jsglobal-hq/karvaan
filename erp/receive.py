"""v12w: the godown incharge receives every purchase (Roman Urdu, phone).
When the vehicle is unloaded he writes what came (against a P.O. or not): quantity, broken / damaged, vehicle, driver, bilty.
This changes no stock and no books. The purchaser is told to make the purchase bill; the bill is filled from the receiving
note, and the bill shows a warning (also to the accountant who checks it) when it has more than the godown received.
The stock comes in only by the purchase bill, as before (one way, no confusion).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
from decimal import Decimal
from html import escape as e

from .db import ErpError, audit, qn, rs, to_milli, local_ts, seq_no
from . import inventory as I, auth, approvals as AP

_G = {}


def _db():
    return _G["DB"]


def _today():
    return dt.date.today().isoformat()


def _now():
    return dt.datetime.now().isoformat(timespec="minutes")


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS recv(id INTEGER PRIMARY KEY, number TEXT UNIQUE, rdate TEXT, party_id INT, po_id INT, godown_id INT, vehicle TEXT DEFAULT '',
  driver TEXT DEFAULT '', bilty TEXT DEFAULT '', note TEXT DEFAULT '', status TEXT DEFAULT 'open', created_by TEXT DEFAULT '', created_at TEXT DEFAULT '',
  invoice_id INT, billed_by TEXT DEFAULT '', billed_at TEXT DEFAULT '', cancel_note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS recv_line(id INTEGER PRIMARY KEY, recv_id INT, item_id INT, qty INT DEFAULT 0, damaged INT DEFAULT 0, note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_recv_line ON recv_line(recv_id);
CREATE INDEX IF NOT EXISTS ix_recv_status ON recv(status);
""")
    db.commit()


def _number(db):
    return seq_no(db, "recv", "number", "RN", 6)


def _dec(v, what):
    try:
        d = Decimal(str(v if v not in (None, "") else 0).replace(",", ""))
    except Exception:
        raise ErpError("%s: write a valid number" % what)
    if d < 0 or d != d:
        raise ErpError("%s: cannot be minus" % what)
    return d


def create(db, user, b):
    try:
        pid = int(b.get("party_id") or 0)
    except (TypeError, ValueError):
        pid = 0
    po = None
    if b.get("po_id"):
        po = db.execute("SELECT * FROM purchase_order WHERE id=?", (int(b["po_id"]),)).fetchone()
        if not po:
            raise ErpError("P.O. not found")
        if po["status"] in ("cancelled", "closed"):
            raise ErpError("%s is closed / cancelled" % po["number"])
        pid = po["party_id"]
    if not pid:
        raise ErpError("Choose the vendor (who sent the goods)")
    p = I._party(db, pid, ("supplier", "customer"))   # v17px: any party (Khan Traders is a customer)
    gid = b.get("godown_id") or (po["godown_id"] if po else None)
    g = I._godown(db, int(gid)) if gid else db.execute("SELECT * FROM godown WHERE active=1 ORDER BY id LIMIT 1").fetchone()
    lines, seen = [], set()
    for l in b.get("lines") or []:
        if not isinstance(l, dict) or not l.get("item_id"):
            continue
        it = I._item(db, int(l["item_id"]))
        q = _dec(l.get("qty"), I._label(it))
        d = _dec(l.get("damaged"), I._label(it) + " (toota / kharab)")
        if q == 0 and d == 0:
            continue
        if d > q:
            raise ErpError("%s: broken / damaged (%s) cannot be more than the goods unloaded (%s)" % (I._label(it), d.normalize(), q.normalize()))
        if it["id"] in seen:
            raise ErpError("%s is written twice" % I._label(it))
        seen.add(it["id"])
        lines.append((it, int(q * 1000), int(d * 1000), str(l.get("note") or "").strip()[:120]))
    if not lines:
        raise ErpError("Write the qty of at least one item (as unloaded from the vehicle)")
    try:
        rid = db.execute("INSERT INTO recv(number,rdate,party_id,po_id,godown_id,vehicle,driver,bilty,note,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                         (_number(db), _today(), p["id"], po["id"] if po else None, g["id"], str(b.get("vehicle") or "").strip()[:40], str(b.get("driver") or "").strip()[:60],
                          str(b.get("bilty") or "").strip()[:60], str(b.get("note") or "").strip()[:300], user, _now())).lastrowid
        for it, q, d, nt in lines:
            db.execute("INSERT INTO recv_line(recv_id,item_id,qty,damaged,note) VALUES(?,?,?,?,?)", (rid, it["id"], q, d, nt))
        num = db.execute("SELECT number FROM recv WHERE id=?", (rid,)).fetchone()[0]
        audit(db, user, "recv.create", "%s %s" % (num, p["name"]))
        _tell(db, user, num, p["name"], rid)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"id": rid, "number": num, "party": p["name"], "po": po["number"] if po else ""}


def _tell(db, by, num, vendor, rid):
    try:
        from . import mywork as MW
        for r in db.execute("SELECT username, role FROM user WHERE active=1"):
            if r["username"] != by and "purchase" in auth.ROLES.get(r["role"], ()) and "approve" not in auth.ROLES.get(r["role"], ()):
                MW.notify(db, r["username"], "work", "Goods received: %s %s" % (num, vendor), "%s received the goods from %s. Make the purchase bill." % (by, vendor),
                          ["recvbill", str(rid)], by)
    except Exception:
        pass


def cancel(db, user, rid, why):
    r = _get(db, rid)
    if r["status"] != "open":
        raise ErpError("%s is already billed / cancelled" % r["number"])
    u = db.execute("SELECT role FROM user WHERE username=?", (user,)).fetchone()
    if r["created_by"] != user and not (u and "approve" in auth.ROLES.get(u["role"], ())):
        raise ErpError("Only the person who made it or the owner can cancel it")
    why = str(why or "").strip()[:200]
    if not why:
        raise ErpError("Write the reason")
    db.execute("UPDATE recv SET status='cancelled', cancel_note=? WHERE id=?", ("%s: %s" % (user, why), r["id"]))
    audit(db, user, "recv.cancel", "%s %s" % (r["number"], why))
    db.commit()
    return {"ok": True}


def _get(db, rid):
    r = db.execute("SELECT r.*, p.name pn, g.name gn, o.number pon, i.number inv FROM recv r JOIN party p ON p.id=r.party_id LEFT JOIN godown g ON g.id=r.godown_id "
                   "LEFT JOIN purchase_order o ON o.id=r.po_id LEFT JOIN invoice i ON i.id=r.invoice_id WHERE r.id=?", (int(rid),)).fetchone()
    if not r:
        raise ErpError("Receiving note not found")
    return r


def detail(db, rid):
    r = _get(db, rid)
    ls = []
    for l in db.execute("SELECT l.*, it.name, it.brand, it.unit, it.weight_kg, it.barcode FROM recv_line l JOIN item it ON it.id=l.item_id WHERE l.recv_id=? ORDER BY l.id", (r["id"],)):
        ls.append({"item_id": l["item_id"], "item": I._label(l), "unit": l["unit"], "barcode": l["barcode"] or "", "qty": qn(l["qty"]), "damaged": qn(l["damaged"]),
                   "good": qn(l["qty"] - l["damaged"]), "kg": I.kg_of(l, l["qty"]), "note": l["note"] or ""})
    return {"id": r["id"], "number": r["number"], "date": r["rdate"], "party_id": r["party_id"], "party": r["pn"], "po_id": r["po_id"], "po": r["pon"] or "",
            "godown_id": r["godown_id"], "godown": r["gn"] or "", "vehicle": r["vehicle"], "driver": r["driver"], "bilty": r["bilty"], "note": r["note"],
            "status": r["status"], "by": r["created_by"], "at": r["created_at"], "invoice_id": r["invoice_id"], "invoice": r["inv"] or "", "billed_by": r["billed_by"],
            "billed_at": r["billed_at"], "cancel_note": r["cancel_note"], "lines": ls}


def listing(db, status=None, days=None):
    q, a = "SELECT id FROM recv WHERE 1=1", []
    if status:
        q += " AND status=?"; a.append(status)
    if days:
        q += " AND rdate>=?"; a.append((dt.date.today() - dt.timedelta(days=int(days))).isoformat())
    return [detail(db, r[0]) for r in db.execute(q + " ORDER BY id DESC LIMIT 100", a)]


# ---------------------------------------------------------------- the purchase bill made from a receiving note
def _inv_wrap(orig):
    def post_invoice(ctx):
        b = ctx.get("body") or {}
        rid = b.get("recv_id")
        if not rid or b.get("type") != "PI":
            return orig(ctx)
        db = _db()
        try:
            r = _get(db, int(rid))
        except (TypeError, ValueError):
            raise ErpError("Wrong receiving note")
        if r["status"] == "billed":
            raise ErpError("%s already has its purchase bill %s" % (r["number"], r["inv"] or ""))
        if r["status"] == "cancelled":
            raise ErpError("%s is cancelled" % r["number"])
        try:
            same = int(b.get("party_id") or 0) == r["party_id"]
        except (TypeError, ValueError):
            same = False
        if not same:
            raise ErpError("%s is from %s. Choose that vendor on the bill." % (r["number"], r["pn"]))
        res = orig(ctx)
        got = {l["item_id"]: (l["qty"] - l["damaged"], l) for l in
               db.execute("SELECT l.*, it.name, it.brand, it.weight_kg, it.unit FROM recv_line l JOIN item it ON it.id=l.item_id WHERE l.recv_id=?", (r["id"],))}
        billed = {}
        for l in b.get("lines") or []:
            if isinstance(l, dict) and l.get("item_id"):
                try:
                    it = I._item(db, int(l["item_id"]))
                    billed[it["id"]] = billed.get(it["id"], 0) + I.qty_of(it, l)
                except Exception:
                    pass
        warns = []
        for iid, q in billed.items():
            g = got.get(iid, (0, None))[0]
            if q > g:
                it = I._item(db, iid)
                warns.append("%s: bill %g %s but the godown received %g (%s)" % (I._label(it), qn(q), it["unit"], qn(g), r["number"]))
        for iid, (g, l) in got.items():
            if g > 0 and iid not in billed:
                warns.append("%s: the godown received %g %s, not on this bill (%s)" % (I._label(l), qn(g), l["unit"], r["number"]))
        if isinstance(res, dict):
            res["warnings"] = list(res.get("warnings") or []) + warns
            res["recv"] = r["number"]
        real = ctx.get("approving") or auth.can(ctx["user"], "approve") or not AP.required(db)
        if real and isinstance(res, dict) and res.get("id"):           # never in the trial run made before an entry waits for approval
            db.execute("UPDATE recv SET status='billed', invoice_id=?, billed_by=?, billed_at=? WHERE id=?", (res["id"], ctx["user"]["username"], _now(), r["id"]))
            db.commit()
        return res
    post_invoice._v12w = True
    return post_invoice


def _void_wrap(orig):
    def void_invoice(db, user, invoice_id):
        out = orig(db, user, invoice_id)
        db.execute("UPDATE recv SET status='open', invoice_id=NULL, billed_by='', billed_at='' WHERE invoice_id=?", (invoice_id,))
        db.commit()
        return out
    void_invoice._v12w = True
    return void_invoice


# ---------------------------------------------------------------- My work
def w_recvbill(db, u, P):
    if "purchase" not in P or "approve" in P:
        return None
    from . import mywork as MW
    rows = [{"ref": d["number"], "title": "%s  %s" % (d["number"], d["party"]), "sub": "Received by %s %s%s: %s" % (
        d["by"], (d["at"] or "").replace("T", " ")[:16], (" on " + d["po"]) if d["po"] else "",
        "; ".join("%s %g %s%s" % (l["item"], l["qty"], l["unit"], (" (%g damaged)" % l["damaged"]) if l["damaged"] else "") for l in d["lines"][:4])) + ". Make the purchase bill.",
             "go": ["recvbill", str(d["id"])]} for d in listing(db, "open")]
    return MW._item("recvbill", "Purchase", "Goods received by the godown: make the purchase bill", "The godown incharge wrote what came. Make the purchase bill from it.",
                    rows, ["receive", "list"])


def w_recvcoming(db, u, P):
    if "grn" not in P or "purchase" in P:
        return None
    from . import mywork as MW
    rows = []
    try:
        from . import ext11
        for p in db.execute("SELECT o.*, v.name vn FROM purchase_order o JOIN party v ON v.id=o.party_id WHERE o.status='open' ORDER BY o.odate, o.id").fetchall():
            st = ext11.po_status(db, p)
            if st in ("Pending", "Partially Received"):
                rows.append({"ref": p["number"], "title": "%s  %s" % (p["number"], p["vn"]), "sub": "Goods are coming" + (", " + p["deliver_by"][8:10] + "-" + p["deliver_by"][5:7] if p["deliver_by"] else "") +
                             ". When the vehicle comes: Receive goods.", "go": ["receive", "po:%d" % p["id"]]})
    except Exception:
        return None
    return MW._item("recvcoming", "Stock", "Goods on the way (P.O.)", "When the vehicle comes, unload the goods and enter them in 'Receive goods'.", rows, ["receive", ""], soft=True, badge=None)


# ---------------------------------------------------------------- print (Roman Urdu)
def print_recv(db, rid, auto=False):
    from . import printing as P
    d = detail(db, rid)
    b = P._head(db, "Goods received (receiving note)", d["number"], d["date"][8:10] + "-" + d["date"][5:7] + "-" + d["date"][:4])
    if d["status"] == "cancelled":
        b += "<div class='void'>CANCEL</div>"
    b += ("<div class='meta'><div><span>Vendor:</span> <b>%s</b></div><div><span>Godown:</span> %s</div><div><span>Gaari:</span> %s</div><div><span>Driver:</span> %s</div>"
          "<div><span>Bilty:</span> %s</div>%s<div><span>Receive kiya:</span> %s %s</div>%s</div>") % (
        e(d["party"]), e(d["godown"]), e(d["vehicle"]), e(d["driver"]), e(d["bilty"]), ("<div><span>P.O.:</span> %s</div>" % e(d["po"])) if d["po"] else "",
        e(d["by"]), e((d["at"] or "").replace("T", " ")[:16]), ("<div><span>Note:</span> %s</div>" % e(d["note"])) if d["note"] else "")
    b += "<table><tr><th>#</th><th>Item</th><th class='r'>Unloaded</th><th class='r'>Broken / damaged</th><th class='r'>Good</th><th class='r'>Weight kg</th></tr>"
    for i, l in enumerate(d["lines"], 1):
        b += "<tr><td>%d</td><td>%s <span style='color:#5b6877'>(%s)</span>%s</td><td class='r'>%s</td><td class='r'>%s</td><td class='r'><b>%s</b></td><td class='r'>%s</td></tr>" % (
            i, e(l["item"]), e(l["unit"]), (" <i>%s</i>" % e(l["note"])) if l["note"] else "", P.fm(l["qty"]), P.fm(l["damaged"]) if l["damaged"] else "",
            P.fm(l["good"]), P.fm(l["kg"]) if l["kg"] else "")
    b += "</table><div class='sig'><div>Godown incharge</div><div>Driver</div><div>Check kiya</div></div>"
    return P.page(b, auto)


# ---------------------------------------------------------------- routes
def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def api_list(ctx):
    return listing(_db(), _q(ctx, "status") or None, _q(ctx, "days") or None)


def api_get(ctx):
    return detail(_db(), int(ctx["m"].group(1)))


def api_new(ctx):
    b = ctx.get("body")
    if not isinstance(b, dict):
        raise ErpError("Wrong data")
    return create(_db(), ctx["user"]["username"], b)


def api_cancel(ctx):
    return cancel(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), (ctx.get("body") or {}).get("reason"))


def print_route(ctx):
    ctx["ctype"] = "text/html; charset=utf-8"
    return print_recv(_db(), int(ctx["m"].group(1)), _q(ctx, "print") == "1")


def install(g):
    if g.get("_v12w_recv"):
        return
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    route = g["route"]
    from .counters import ui_file
    route("GET", "/ui/(receive\\.js)")(ui_file)
    route("GET", "/api/recv", "view")(api_list)
    route("GET", "/api/recv/(\\d+)", "view")(api_get)
    route("POST", "/api/recv", "grn")(api_new)
    route("POST", "/api/recv/(\\d+)/cancel", "grn")(api_cancel)
    route("GET", "/print/recv/(\\d+)", "view")(print_route)
    R = g["ROUTES"]
    for i, rt in enumerate(R):
        if isinstance(rt, tuple) and rt[0] == "POST" and hasattr(rt[1], "pattern") and rt[1].pattern == "^/api/invoices$" and not getattr(rt[3], "_v12w", False):
            R[i] = (rt[0], rt[1], rt[2], _inv_wrap(rt[3])) + tuple(rt[4:])
            break
    if not getattr(I.void_invoice, "_v12w", False):
        I.void_invoice = _void_wrap(I.void_invoice)
    try:
        from . import mywork as MW
        for fn in (w_recvbill, w_recvcoming):
            if fn.__name__ not in [f.__name__ for f in MW.SOURCES]:
                MW.SOURCES.append(fn)
        MW.ROLE_SKIP.setdefault("store", set()).add("po_coming")
    except Exception:
        pass
    try:
        from . import ext11 as X
        for pth in (r"/api/recv", r"/api/recv/\d+/cancel"):
            if pth not in X.PURCHASER_OK:
                X.PURCHASER_OK.append(pth)
    except Exception:
        pass
    g["_v12w_recv"] = True
