"""v17px: the godown slip. The godown boy writes on his phone what went out (sale / loading), what came in (purchase) and what
customers brought back (return), instead of the paper sale book. Manesh, 09-11-2026: "taake sara kam wo neeche uspe update kre,
ye manual bills band hojaen".
- Any party (customer or vendor) can be chosen; a new party can be made from the slip itself.
- Rate is optional. Ex / pohnch, the vehicle (ours, or the party's own) and who pays the kiraya (we / the party) are written.
- The slip changes no stock and no books. The office makes the bill from it with one click (the rates are checked there):
  sale -> SI, purchase -> PI, return -> SR. The kiraya follows the slip: our vehicle's fare from the fare list, charged to our
  freight expense (or the stock cost on a purchase), or to the party's account when the party pays it.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import re
import sys
import traceback
from decimal import Decimal

from .db import ErpError, audit, qn, rs, seq_no, to_paisa

_G = {}
KINDS = {"sale": ("SI", "SS", "Goods out (sale)"), "purchase": ("PI", "PS", "Goods in (purchase)"), "return": ("SR", "RS", "Goods back (return)")}
OWN_NAME = "PARTY'S OWN VEHICLE"


def _g():
    return _G["g"]


def _db():
    return _G["g"]["DB"]


def _today():
    return dt.date.today().isoformat()


def _now():
    return dt.datetime.now().isoformat(timespec="minutes")


BACK_DAYS = 30


def _sdate(b):
    """v17px8: the day the goods went / came (the godown boy picks it: today, yesterday ...). Today when not given."""
    d = str(b.get("date") or "").strip()[:10]
    if not d:
        return _today()
    try:
        x = dt.date.fromisoformat(d)
    except ValueError:
        raise ErpError("Date is not right: %s" % d)
    t = dt.date.today()
    if x > t:
        raise ErpError("The date cannot be in the future (%s)" % x.strftime("%d-%m-%Y"))
    if (t - x).days > BACK_DAYS:
        raise ErpError("A date older than %s days cannot be entered (%s). Talk to the office." % (BACK_DAYS, x.strftime("%d-%m-%Y")))
    return x.isoformat()


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS gslip(id INTEGER PRIMARY KEY, number TEXT UNIQUE, kind TEXT, sdate TEXT, party_id INT, godown_id INT, terms TEXT DEFAULT '',
  vehicle_id INT, vehicle_no TEXT DEFAULT '', fare_payer TEXT DEFAULT '', note TEXT DEFAULT '', status TEXT DEFAULT 'open', created_by TEXT DEFAULT '',
  created_at TEXT DEFAULT '', invoice_id INT, billed_by TEXT DEFAULT '', billed_at TEXT DEFAULT '', cancel_note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS gslip_line(id INTEGER PRIMARY KEY, slip_id INT, item_id INT, qty INT DEFAULT 0, rate INT DEFAULT 0, note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_gslip_line ON gslip_line(slip_id);
CREATE INDEX IF NOT EXISTS ix_gslip_status ON gslip(status);
CREATE INDEX IF NOT EXISTS ix_gslip_inv ON gslip(invoice_id);
""")
    cols = {r[1] for r in db.execute("PRAGMA table_info(gslip)")}
    for c in ("edited_by", "edited_at", "cid"):
        if c not in cols:
            db.execute("ALTER TABLE gslip ADD COLUMN %s TEXT DEFAULT ''" % c)
    db.execute("CREATE INDEX IF NOT EXISTS ix_gslip_cid ON gslip(cid)")     # v17px6: the phone's own id of an entry (sent twice = saved once)
    db.commit()


def _I():
    from . import inventory as I
    return I


def _dec(v, what):
    try:
        d = Decimal(str(v if v not in (None, "") else 0).replace(",", ""))
    except Exception:
        raise ErpError("%s: write a valid number" % what)
    if d < 0 or d != d:
        raise ErpError("%s: cannot be minus" % what)
    return d


def _own_id(db):
    r = db.execute("SELECT id FROM party WHERE kind='transporter' AND lower(name)=lower(?)", (OWN_NAME,)).fetchone()
    return r[0] if r else None


def _vehicle(db, vid):
    """Our vehicle (a transporter), or None for the party's own vehicle."""
    if vid in (None, "", 0, "0", "own"):
        return None
    try:
        vid = int(vid)
    except (TypeError, ValueError):
        raise ErpError("Choose the vehicle properly")
    if vid == _own_id(db):
        return None
    v = db.execute("SELECT * FROM party WHERE id=? AND kind='transporter'", (vid,)).fetchone()
    if not v:
        raise ErpError("Vehicle not found")
    return v


def _can(user, *perms):
    from . import auth
    return any(auth.can(user, p) for p in perms)


# ---------------------------------------------------------------- the slip
def _parse(db, b, kind):
    """The slip as typed: party, godown, ex / pohnch, vehicle and who pays its kiraya, the lines (rate optional)."""
    I = _I()
    try:
        pid = int(b.get("party_id") or 0)
    except (TypeError, ValueError):
        pid = 0
    if not pid:
        raise ErpError("Choose the party (who the goods went to / came from)")
    p = I._party(db, pid, ("customer", "supplier"))
    gid = b.get("godown_id")
    g = I._godown(db, int(gid)) if gid else db.execute("SELECT * FROM godown WHERE active=1 ORDER BY id LIMIT 1").fetchone()
    terms = str(b.get("terms") or "").strip().lower()
    if terms not in ("ex", "pohnch"):
        raise ErpError("Choose Ex or Delivered")
    v = _vehicle(db, b.get("vehicle_id"))
    payer = ""
    if v:
        payer = str(b.get("fare_payer") or "").strip().lower()
        if payer not in ("us", "party"):
            raise ErpError("Kiraya kaun dega: hum ya party?")
    if kind == "sale" and terms == "ex" and v:            # v18i (Manesh, 20-11-2026): an Ex sale goes in the party's own vehicle,
        terms = "pohnch"                                   # no kiraya at all; our vehicle means we deliver it: pohnch
    lines, seen = [], set()
    for l in b.get("lines") or []:
        if not isinstance(l, dict) or not l.get("item_id"):
            continue
        it = I._item(db, int(l["item_id"]))
        q = _dec(l.get("qty"), I._label(it))
        r = _dec(l.get("rate"), I._label(it) + " ka rate")
        if q == 0:
            continue
        if it["id"] in seen:
            raise ErpError("%s is written twice" % I._label(it))
        seen.add(it["id"])
        lines.append((it, int(q * 1000), to_paisa(r), str(l.get("note") or "").strip()[:120]))
    if not lines:
        raise ErpError("Write at least one item and its qty")
    return {"p": p, "g": g, "terms": terms, "v": v, "payer": payer, "lines": lines, "sdate": _sdate(b),
            "vehicle_no": str(b.get("vehicle_no") or "").strip()[:40] if not v else "", "note": str(b.get("note") or "").strip()[:300]}


def create(db, user, b):
    kind = str(b.get("kind") or "").strip().lower()
    if kind not in KINDS:
        raise ErpError("Choose sale, purchase or return")
    cid = str(b.get("cid") or "").strip()
    cid = cid if re.fullmatch(r"[A-Za-z0-9_-]{6,40}", cid) else ""
    if cid:                                      # v17px6: the net went while saving and the phone sent it again: it is already saved
        o = db.execute("SELECT g.id, g.number, g.kind, p.name FROM gslip g LEFT JOIN party p ON p.id=g.party_id WHERE g.cid=? AND g.created_by=?",
                       (cid, user)).fetchone()
        if o:
            return {"id": o[0], "number": o[1], "party": o[3] or "", "kind": o[2], "again": True}
    x = _parse(db, b, kind)
    p, v = x["p"], x["v"]
    num = seq_no(db, "gslip", "number", KINDS[kind][1], 6, "kind=?", (kind,))
    try:
        sid = db.execute("INSERT INTO gslip(number,kind,sdate,party_id,godown_id,terms,vehicle_id,vehicle_no,fare_payer,note,created_by,created_at,cid) "
                         "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (num, kind, x["sdate"], p["id"], x["g"]["id"], x["terms"], v["id"] if v else None, x["vehicle_no"], x["payer"],
                          x["note"], user, _now(), cid)).lastrowid
        for it, q, r, nt in x["lines"]:
            db.execute("INSERT INTO gslip_line(slip_id,item_id,qty,rate,note) VALUES(?,?,?,?,?)", (sid, it["id"], q, r, nt))
        audit(db, user, "gslip.create", "%s %s %s" % (num, kind, p["name"]))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"id": sid, "number": num, "party": p["name"], "kind": kind, "date": x["sdate"]}


def _brief(db, sid):
    I = _I()
    s = _get(db, sid)
    ls = "; ".join("%s %g%s" % (I._label(l), qn(l["qty"]), (" @%s" % format(rs(l["rate"]), ",.2f")) if l["rate"] else "") for l in db.execute(
        "SELECT l.*, it.name, it.brand, it.weight_kg FROM gslip_line l JOIN item it ON it.id=l.item_id WHERE l.slip_id=? ORDER BY l.id", (s["id"],)))
    return "%s, %s, %s, %s, %s: %s" % (s["sdate"], s["pn"], s["terms"], s["vn"] or "own vehicle", s["fare_payer"] or "-", ls)


def update(db, user, sid, b):
    """v17px5: the office (admin / accountant) puts any part of an open slip right: party, ex / pohnch, vehicle, kiraya, items, qty, rate,
    note. The slip keeps its number; what it was is kept in the audit."""
    s = _get(db, sid)
    if s["status"] != "open":
        raise ErpError("%s is already billed / cancelled: edit the bill now" % s["number"])
    keep = str(b.get("date") or "").strip()[:10] in ("", s["sdate"])     # the date as it was: not checked again
    if keep:
        b = dict(b, date="")
    x = _parse(db, b, s["kind"])
    p, v = x["p"], x["v"]
    before = _brief(db, s["id"])
    try:
        db.execute("UPDATE gslip SET sdate=?, party_id=?, godown_id=?, terms=?, vehicle_id=?, vehicle_no=?, fare_payer=?, note=?, edited_by=?, edited_at=? "
                   "WHERE id=?", (s["sdate"] if keep else x["sdate"], p["id"], x["g"]["id"], x["terms"], v["id"] if v else None, x["vehicle_no"],
                                  x["payer"], x["note"], user, _now(), s["id"]))
        db.execute("DELETE FROM gslip_line WHERE slip_id=?", (s["id"],))
        for it, q, r, nt in x["lines"]:
            db.execute("INSERT INTO gslip_line(slip_id,item_id,qty,rate,note) VALUES(?,?,?,?,?)", (s["id"], it["id"], q, r, nt))
        audit(db, user, "gslip.edit", ("%s was: %s" % (s["number"], before))[:900])
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"id": s["id"], "number": s["number"], "party": p["name"], "kind": s["kind"]}


def _entry_when(d):
    at = (d["at"] or "").replace("T", " ")
    return at[11:16] if at[:10] == d["date"] else "%s-%s-%s %s" % (at[8:10], at[5:7], at[:4], at[11:16])


def print_slip(db, sid, auto=False):
    """v17px5: the slip on paper: the driver takes it with the goods and brings it back signed (sale and purchase)."""
    from html import escape as e
    from . import printing as P
    d = detail(db, sid)
    title = {"sale": "Delivery slip (goods out)", "purchase": "Receiving slip (goods in)", "return": "Return slip (goods back)"}.get(d["kind"], "Godown slip")
    dd = d["date"]
    b = P._head(db, title, d["number"], dd[8:10] + "-" + dd[5:7] + "-" + dd[:4])
    if d["status"] == "cancelled":
        b += "<div class='void'>CANCEL</div>"
    gaadi = (d["vehicle"] + (", fare paid by the party" if d["fare_payer"] == "party" else ", fare paid by us")) if d["vehicle_id"] else \
        ("Party's own vehicle" + ((" " + d["vehicle_no"]) if d["vehicle_no"] else ""))
    b += ("<div class='meta'><div><span>Party:</span> <b>%s</b></div><div><span>Soda:</span> %s</div><div><span>Gaadi:</span> %s</div>"
          "<div><span>Godown:</span> %s</div><div><span>Entry:</span> %s %s</div>%s%s</div>") % (
        e(d["party"]), "Pohnch" if d["terms"] == "pohnch" else "Ex", e(gaadi), e(d["godown"]), e(d["by"]), e(_entry_when(d)),
        ("<div><span>Bill:</span> %s</div>" % e(d["invoice"])) if d["invoice"] else "", ("<div><span>Note:</span> %s</div>" % e(d["note"])) if d["note"] else "")
    rated = any(l["rate"] for l in d["lines"])
    b += "<table><tr><th>#</th><th>Item</th><th class='r'>Qty</th><th class='r'>Wazan kg</th>" + ("<th class='r'>Rate</th><th class='r'>Amount</th>" if rated else "") + "</tr>"
    tot = 0
    for i, l in enumerate(d["lines"], 1):
        amt = round(l["qty"] * l["rate"], 2) if l["rate"] else 0
        tot += amt
        b += "<tr><td>%d</td><td>%s</td><td class='r'><b>%s</b> %s</td><td class='r'>%s</td>%s</tr>" % (
            i, e(l["item"]), P.fm(l["qty"]), e(l["unit"]), P.fm(l["kg"]) if l["kg"] else "",
            ("<td class='r'>%s</td><td class='r'>%s</td>" % (P.fm(l["rate"]) if l["rate"] else "", P.fm(amt) if amt else "")) if rated else "")
    if rated and tot:
        b += "<tr><td colspan='5' class='r'><b>Total</b></td><td class='r'><b>%s</b></td></tr>" % P.fm(round(tot, 2))
    b += "</table>"
    who = "Received by (party)" if d["kind"] == "sale" else "Maal dene wala (party)"
    b += "<div class='sig'><div>Godown incharge</div><div>Driver</div><div>%s</div></div>" % who
    b += "<p style='font-size:12px;color:#555'>Driver: take this slip with the goods and bring it back with the party's sign / stamp.</p>"
    return P.page(b, auto)


def cancel(db, user, sid, why):
    from . import auth
    s = _get(db, sid)
    if s["status"] != "open":
        raise ErpError("%s is already billed / cancelled" % s["number"])
    u = db.execute("SELECT role FROM user WHERE username=?", (user,)).fetchone()
    if s["created_by"] != user and not (u and ("approve" in auth.ROLES.get(u["role"], ()) or "post" in auth.ROLES.get(u["role"], ()))):
        raise ErpError("Only the person who made it or the office can cancel it")
    why = str(why or "").strip()[:200]
    if not why:
        raise ErpError("Write the reason")
    db.execute("UPDATE gslip SET status='cancelled', cancel_note=? WHERE id=?", ("%s: %s" % (user, why), s["id"]))
    audit(db, user, "gslip.cancel", "%s %s" % (s["number"], why))
    db.commit()
    return {"ok": True}


def _get(db, sid):
    s = db.execute("SELECT s.*, p.name pn, p.kind pk, p.credit_days pcd, p.phone pph, g.name gn, v.name vn, i.number inv FROM gslip s JOIN party p ON p.id=s.party_id "
                   "LEFT JOIN godown g ON g.id=s.godown_id LEFT JOIN party v ON v.id=s.vehicle_id LEFT JOIN invoice i ON i.id=s.invoice_id WHERE s.id=?",
                   (int(sid),)).fetchone()
    if not s:
        raise ErpError("Slip not found")
    return s


def _last_rate(db, doc, item_id, party_id=None):
    q = ("SELECT l.rate FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE i.status='posted' AND i.doc_type=? AND l.item_id=? "
         "AND COALESCE(i.kind_note,'')<>'POS' AND l.rate>0")
    a = [doc, item_id]
    if party_id:
        q += " AND i.party_id=?"
        a.append(party_id)
    r = db.execute(q + " ORDER BY i.id DESC LIMIT 1", a).fetchone()
    return r[0] if r else 0


def detail(db, sid, suggest=False):
    I = _I()
    s = _get(db, sid)
    doc = KINDS.get(s["kind"], ("SI",))[0]
    ls = []
    for l in db.execute("SELECT l.*, it.name, it.brand, it.unit, it.weight_kg, it.sale_price FROM gslip_line l JOIN item it ON it.id=l.item_id "
                        "WHERE l.slip_id=? ORDER BY l.id", (s["id"],)):
        x = {"item_id": l["item_id"], "item": I._label(l), "unit": l["unit"], "qty": qn(l["qty"]), "kg": I.kg_of(l, l["qty"]), "rate": rs(l["rate"]),
             "note": l["note"] or ""}
        if suggest:
            src, r = "slip", l["rate"]
            if not r:
                rdoc = "SI" if doc == "SR" else doc
                r, src = _last_rate(db, rdoc, l["item_id"], s["party_id"]), "party"
                if not r:
                    r, src = _last_rate(db, rdoc, l["item_id"]), "last"
                if not r and doc != "PI":
                    r, src = l["sale_price"] or 0, "list"
                if not r:
                    src = ""
            x["suggest"] = rs(r)
            x["src"] = src
        ls.append(x)
    return {"id": s["id"], "number": s["number"], "kind": s["kind"], "doc": doc, "kind_text": KINDS.get(s["kind"], ("", "", s["kind"]))[2],
            "date": s["sdate"], "party_id": s["party_id"], "party": s["pn"], "party_kind": s["pk"], "party_phone": s["pph"] or "", "credit_days": s["pcd"] or 0,
            "godown_id": s["godown_id"], "godown": s["gn"] or "", "terms": s["terms"], "vehicle_id": s["vehicle_id"], "vehicle": s["vn"] or "",
            "vehicle_no": s["vehicle_no"] or "", "fare_payer": s["fare_payer"] or "", "note": s["note"] or "", "status": s["status"],
            "by": s["created_by"], "at": s["created_at"], "invoice_id": s["invoice_id"], "invoice": s["inv"] or "", "billed_by": s["billed_by"],
            "billed_at": s["billed_at"], "cancel_note": s["cancel_note"], "edited_by": s["edited_by"] if "edited_by" in s.keys() else "",
            "edited_at": s["edited_at"] if "edited_at" in s.keys() else "", "lines": ls}


def listing(db, status=None, days=None, kind=None, mine=None):
    q, a = "SELECT id FROM gslip WHERE 1=1", []
    if status:
        q += " AND status=?"
        a.append(status)
    if kind:
        q += " AND kind=?"
        a.append(kind)
    if mine:
        q += " AND created_by=?"
        a.append(mine)
    if days:
        q += " AND (sdate>=? OR substr(created_at,1,10)>=?)"
        since = (dt.date.today() - dt.timedelta(days=int(days))).isoformat()
        a += [since, since]
    return [detail(db, r[0]) for r in db.execute(q + " ORDER BY id DESC LIMIT 150", a)]


def new_party(db, user, b):
    from . import acct
    name = " ".join(str(b.get("name") or "").split()).upper()
    if len(name) < 3:
        raise ErpError("Write the party's full name")
    kind = str(b.get("kind") or "customer").strip().lower()
    if kind not in ("customer", "supplier"):
        raise ErpError("Choose a customer or vendor")
    old = db.execute("SELECT id, name, kind FROM party WHERE lower(name)=lower(?)", (name,)).fetchone()
    if old:
        raise ErpError("%s already exists (%s). Choose that one." % (old["name"], old["kind"]))
    pid = acct.create_party(db, user, name, kind, str(b.get("phone") or "").strip()[:30], str(b.get("city") or "").strip()[:60], 0, 0)
    return {"id": pid, "name": name, "kind": kind}


def meta(db):
    own = _own_id(db)
    vs = [{"id": r["id"], "name": r["name"]} for r in db.execute("SELECT id, name FROM party WHERE kind='transporter' AND active=1 ORDER BY name")
          if r["id"] != own]
    gs = [{"id": r["id"], "name": r["name"]} for r in db.execute("SELECT id, name FROM godown WHERE active=1 ORDER BY id")]
    return {"vehicles": vs, "godowns": gs, "own_id": own}


# ---------------------------------------------------------------- the bill made from a slip (POST /api/invoices with gslip_id)
def _parts(db, inv_id):
    return [(r[0], r[1], r[2]) for r in db.execute("SELECT l.item_id, l.qty, it.weight_kg FROM invoice_line l JOIN item it ON it.id=l.item_id WHERE l.invoice_id=?",
                                                    (inv_id,))]


def _fare_party_in(db, user, inv, v, route):
    """Purchase brought by our vehicle, the vendor pays the kiraya: the vendor's account is debited, the vehicle's credited."""
    from . import ext11 as X, acct
    total, kg = 0, 0
    for iid, q, w in _parts(db, inv["id"]):
        total += X._of(q, X.fare_rate(db, v["id"], iid, "in"))
        kg += q * (w or 0)
    if total <= 0:
        return None
    p = db.execute("SELECT * FROM party WHERE id=?", (inv["party_id"],)).fetchone()
    jid = acct.post(db, user, inv["doc_date"], "FRT", "Freight %s %s (fare paid by %s)" % (v["name"], route, p["name"]),
                    [{"party_id": p["id"], "debit": rs(total), "memo": "Kiraya " + route}, {"party_id": v["id"], "credit": rs(total), "memo": route}],
                    ref_type="freight", commit=False)
    fid = db.execute("INSERT INTO freight(fdate,vehicle_id,route,kg,amount,charge_to,party_id,journal_id,note,created_by,invoice_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                     (inv["doc_date"], v["id"], route, kg, total, "party", p["id"], jid, "godown slip: vendor pays", user, inv["id"])).lastrowid
    db.execute("UPDATE journal SET ref_id=? WHERE id=?", (fid, jid))
    audit(db, user, "freight.fare", "%s %s %s (vendor)" % (v["name"], route, "{:,.2f}".format(rs(total))))
    return {"amount": rs(total)}


def _post_fare(db, user, inv_id, kind, vid, payer):
    """The kiraya of the bill made from a slip (purchase and return; a sale's kiraya is posted by the sale bill itself)."""
    from . import ext11 as X
    inv = db.execute("SELECT * FROM invoice WHERE id=?", (inv_id,)).fetchone()
    v = X._vehicle(db, vid)
    if kind == "purchase":
        route = "Purchase " + inv["number"]
        if payer == "party":
            return _fare_party_in(db, user, inv, v, route)
        return X._post_fare(db, user, inv["doc_date"], v, "in", route, _parts(db, inv_id), inv["godown_id"], None, invoice_id=inv_id)
    route = "Return " + inv["number"]
    return X._post_fare(db, user, inv["doc_date"], v, "out", route, _parts(db, inv_id), inv["godown_id"],
                        inv["party_id"] if payer == "party" else None, invoice_id=inv_id)


def _inv_wrap(orig):
    def invoices(ctx):
        b = ctx.get("body")
        if not isinstance(b, dict) or not b.get("gslip_id"):
            return orig(ctx)
        from . import auth, approvals as AP
        db = _db()
        try:
            s = _get(db, int(b["gslip_id"]))
        except (TypeError, ValueError):
            raise ErpError("Galat slip")
        if s["status"] == "billed":
            raise ErpError("%s is already billed: %s" % (s["number"], s["inv"] or ""))
        if s["status"] == "cancelled":
            raise ErpError("%s is cancelled" % s["number"])
        want = KINDS[s["kind"]][0]
        if str(b.get("type") or "").upper() != want:
            raise ErpError("%s can only be made from %s" % (s["number"], want))
        try:
            same = int(b.get("party_id") or 0) == s["party_id"]
        except (TypeError, ValueError):
            same = False
        if not same:
            raise ErpError("%s is a slip of %s. Choose the same party on the bill." % (s["number"], s["pn"]))
        vid, payer = None, ""
        if s["kind"] != "sale":                       # purchase / return: this module posts the kiraya after the bill
            v = _vehicle(db, b.pop("vehicle_id", None))
            b.pop("fare_payer", None)
            b.pop("own_vehicle", None)
            if v:
                vid = v["id"]
                payer = "party" if str(b.get("slip_fare_payer") or "").lower() == "party" else "us"
        b.pop("slip_fare_payer", None)
        n = str(b.get("narration") or "").strip()
        if s["number"] not in n:
            b["narration"] = (n + " | " if n else "") + "Godown slip " + s["number"] + ((" (" + ("Pohnch" if s["terms"] == "pohnch" else "Ex") + ")") if s["terms"] else "")
        res = orig(ctx)
        if not isinstance(res, dict) or not res.get("id") or res.get("pending"):
            return res
        real = ctx.get("approving") or auth.can(ctx["user"], "approve") or not AP.required(db)
        if vid:
            try:
                f = _post_fare(db, ctx["user"]["username"], res["id"], s["kind"], vid, payer)
                res["fare"] = f["amount"] if f else 0
                db.commit()
            except Exception as e:
                try:
                    db.rollback()
                except Exception:
                    pass
                res["warnings"] = list(res.get("warnings") or []) + ["Bill made, but the vehicle fare was not added: %s. Enter it in Transport > Freight." % e]
        if real:
            db.execute("UPDATE gslip SET status='billed', invoice_id=?, billed_by=?, billed_at=? WHERE id=?",
                       (res["id"], ctx["user"]["username"], _now(), s["id"]))
            db.commit()
        res["slip"] = s["number"]
        return res
    for k, v in getattr(orig, "__dict__", {}).items():         # keep the marks other modules look for
        try:
            setattr(invoices, k, v)
        except Exception:
            pass
    invoices._v17px = True
    return invoices


def _void_wrap(orig):
    def void_invoice(db, user, invoice_id):
        out = orig(db, user, invoice_id)
        if type(db).__name__ != "_NC":                            # a bill edit (invedit) keeps its slip: moved to the new copy there
            db.execute("UPDATE gslip SET status='open', invoice_id=NULL, billed_by='', billed_at='' WHERE invoice_id=? AND status='billed'", (invoice_id,))
            db.commit()
        return out
    void_invoice._v17px = True
    for k in ("_v12w", "_v13j"):
        if getattr(orig, k, False):
            setattr(void_invoice, k, True)
    return void_invoice


def _edit_wrap(orig):
    def edit(db, user, inv_id, lines, note=""):
        out = orig(db, user, inv_id, lines, note)
        try:
            if isinstance(out, dict) and out.get("id") and out.get("old_id"):
                db.execute("UPDATE gslip SET invoice_id=? WHERE invoice_id=?", (out["id"], out["old_id"]))
                db.commit()
        except Exception:
            pass
        return out
    edit._v17px = True
    return edit


# ---------------------------------------------------------------- My work: the office makes the bills
def w_gslips(db, u, P):
    if "post" not in P:
        return None
    from . import mywork as MW
    rows = []
    for d in listing(db, "open"):
        rows.append({"ref": d["number"], "title": "%s  %s" % (d["number"], d["party"]),
                     "sub": "%s, %s %s: %s" % (d["kind_text"], d["by"], (d["at"] or "").replace("T", " ")[:16],
                                               "; ".join("%s %g %s" % (l["item"], l["qty"], l["unit"]) for l in d["lines"][:4])) + ". Make the bill.",
                     "go": ["gslips", str(d["id"])]})
    return MW._item("gslips", "Sales", "Godown slips: bills to make", "The godown wrote what goods went out / came in / came back. Check the rate and make the bill.",
                    rows, ["gslips", ""])


# ---------------------------------------------------------------- routes
def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def _need(ctx, *perms):
    if not _can(ctx["user"], *perms):
        raise ErpError("You are not allowed to do this")


def api_list(ctx):
    mine = None if _can(ctx["user"], "post", "approve") else ctx["user"]["username"]
    return listing(_db(), _q(ctx, "status") or None, _q(ctx, "days") or None, _q(ctx, "kind") or None, mine)


def api_get(ctx):
    return detail(_db(), int(ctx["m"].group(1)), suggest=_can(ctx["user"], "post", "approve"))


def api_new(ctx):
    b = ctx.get("body")
    if not isinstance(b, dict):
        raise ErpError("Wrong data")
    _need(ctx, "grn", "load", "post")
    return create(_db(), ctx["user"]["username"], b)


def api_cancel(ctx):
    return cancel(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), (ctx.get("body") or {}).get("reason"))


def api_party(ctx):
    _need(ctx, "grn", "load", "post")
    return new_party(_db(), ctx["user"]["username"], ctx.get("body") or {})


def api_edit(ctx):
    _need(ctx, "post", "approve")
    b = ctx.get("body")
    if not isinstance(b, dict):
        raise ErpError("Wrong data")
    return update(_db(), ctx["user"]["username"], int(ctx["m"].group(1)), b)


def api_print(ctx):
    ctx["ctype"] = "text/html; charset=utf-8"
    return print_slip(_db(), int(ctx["m"].group(1)), _q(ctx, "print") == "1")


def api_meta(ctx):
    return meta(_db())


def api_count(ctx):
    db = _db()
    return {"open": db.execute("SELECT COUNT(*) FROM gslip WHERE status='open'").fetchone()[0],
            "mine": db.execute("SELECT COUNT(*) FROM gslip WHERE created_by=? AND substr(created_at,1,10)=?",
                               (ctx["user"]["username"], _today())).fetchone()[0]}


def _cfm_inv_wrap(orig):
    """v17px10: the purchase list leaves out the mill direct trip bills (Manesh, 09-11-2026: "mill trips ki invoices ko purchase list mein
    show nhi karo mix hojata hai sara kam"); they are under Mill Direct Trip. ?trips=1 lists them too."""
    def invoices(ctx):
        res = orig(ctx)
        if not isinstance(res, list) or not res or _q(ctx, "type").upper() != "PI" or _q(ctx, "trips") == "1":
            return res
        db = _db()
        ids = [r["id"] for r in res if isinstance(r, dict) and r.get("id")]
        trip = set()
        for k in range(0, len(ids), 400):
            ch = ids[k:k + 400]
            trip.update(x[0] for x in db.execute("SELECT id FROM invoice WHERE COALESCE(trip_id,0)<>0 AND id IN (%s)" % ",".join("?" * len(ch)), ch))
        return [r for r in res if not (isinstance(r, dict) and r.get("id") in trip)]
    for k, v in getattr(orig, "__dict__", {}).items():
        try:
            setattr(invoices, k, v)
        except Exception:
            pass
    invoices._v17px10 = True
    return invoices


# ---------------------------------------------------------------- v17px11: owner-approved sale below cost for one item
# Manesh, 10-11-2026: "bunyad 1kg wala 1500 mein sale krna hai loss mein pos pe open kro" / "dono counter pe krdo".
# setting 'loss_ok:<item id>' = "<lowest price paisa>|<cost floor when it was set>|<by>|<date>". While it is there, the item's
# lowest allowed price (counters.Book.floor) is that price on every counter and screen. It lapses by itself when the cost goes
# up (a new purchase above the old cost); the owner can clear it (price 0).
LOSS_KEY = "loss_ok:"


def _loss_all(db):
    out = {}
    for k, v in db.execute("SELECT k, v FROM setting WHERE k LIKE 'loss_ok:%'"):
        try:
            p = str(v or "").split("|")
            iid, lo, at = int(k[len(LOSS_KEY):]), int(p[0]), int(p[1]) if len(p) > 1 and p[1] else 0
            if lo > 0:
                out[iid] = {"price": lo, "floor_then": at, "by": p[2] if len(p) > 2 else "", "date": p[3] if len(p) > 3 else ""}
        except Exception:
            continue
    return out


def _floor_wrap(orig):
    def floor(self, it, transport=None):
        f = orig(self, it, transport)
        try:
            if getattr(self, "_v17lo", None) is None:
                self._v17lo = _loss_all(self.db)
            o = self._v17lo.get(int(it["id"]))
            if o and 0 < o["price"] < f and (not o["floor_then"] or f <= o["floor_then"] + max(100, o["floor_then"] // 100)):
                return o["price"]
        except Exception:
            pass
        return f
    floor._v17px11 = True
    floor._orig = orig
    return floor


def _admin(ctx):
    u = ctx.get("user") or {}
    if not any(p in ("owner", "admin") for p in str(u.get("role") or "").split("+")):
        raise ErpError("Only the owner / admin can allow a sale at a loss")
    return u.get("username") or ""


def api_loss_list(ctx):
    db = _db()
    from . import counters as C
    bk = C.Book(db)
    real = getattr(C.Book.floor, "_orig", C.Book.floor)
    rows = []
    for iid, o in sorted(_loss_all(db).items()):
        it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
        if not it:
            continue
        cost = real(bk, it)
        rows.append({"item_id": iid, "item": _I()._label(it), "price": rs(o["price"]), "cost": rs(cost),
                     "loss_each": rs(max(0, cost - o["price"])), "active": bool(o["price"] < cost and (not o["floor_then"] or cost <= o["floor_then"] + max(100, o["floor_then"] // 100))),
                     "retail": rs(it["sale_price"] or 0), "wholesale": rs(it["wholesale_price"] or 0) if "wholesale_price" in it.keys() else 0,
                     "by": o["by"], "date": o["date"]})
    return rows


def api_loss_set(ctx):
    who = _admin(ctx)
    db, b = _db(), ctx.get("body") or {}
    from . import counters as C
    it = db.execute("SELECT * FROM item WHERE id=?", (int(b.get("item_id") or 0),)).fetchone()
    if not it:
        raise ErpError("Item not found")
    lab = _I()._label(it)
    price = to_paisa(b.get("price") or 0)
    k = LOSS_KEY + str(it["id"])
    if price <= 0:
        db.execute("DELETE FROM setting WHERE k=?", (k,))
        audit(db, who, "loss_ok_clear", lab)
        db.commit()
        return {"ok": True, "cleared": True, "message": f"{lab}: selling at a loss is off. It will not sell below cost any more."}
    bk = C.Book(db)
    cost = getattr(C.Book.floor, "_orig", C.Book.floor)(bk, it)
    if price >= cost:
        raise ErpError(f"{lab}: Rs {rs(price):,.0f} is not below the cost of Rs {rs(cost):,.0f}, so no loss permission is needed. Set the counter rate directly.")
    db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES(?,?)", (k, "%d|%d|%s|%s" % (price, cost, who.replace("|", " "), _today())))
    audit(db, who, "loss_ok", f"{lab}: lowest Rs {rs(price):,.2f} (cost Rs {rs(cost):,.2f}, loss Rs {rs(cost - price):,.2f} each)")
    db.commit()
    return {"ok": True, "item": lab, "price": rs(price), "cost": rs(cost), "loss_each": rs(cost - price),
            "message": f"{lab}: can now sell down to Rs {rs(price):,.0f} (cost Rs {rs(cost):,.0f}, loss of Rs {rs(cost - price):,.0f} per piece)."}


def _page_wrap(orig):
    def page(headers):
        out = orig(headers)
        if not isinstance(out, bytes):
            return out
        if b"/ui/sync.js" in out and b"/ui/godown.js" not in out:
            out = out.replace(b"/ui/receive.js?v=15.1", b"/ui/receive.js?v=17.1")
            out = out.replace(b"</body>", b'<script src="/ui/godown.js?v=1.9"></script></body>', 1)
        return out
    page._v17px = True
    return page


def _scope():
    from . import scope as SC
    st = SC.JOBS.get("store")
    if st:
        if not any(m[1] == "godown" for m in st["menu"]):
            st["menu"].insert(1, SC._m("stk", "godown", "", 1))
        st["home"] = "godown"
    for k in ("store", "sales", "staff", "purchaser", "accounts"):
        j = SC.JOBS.get(k)
        if not j:
            continue
        g = j.setdefault("get", [])
        for pth in (r"/api/gslip", r"/api/gslip/\d+", r"/api/gslip/meta", r"/api/gslip/count", r"/print/gslip/\d+"):
            if SC.ALL not in g and pth not in g:
                g.append(pth)
        p = j.setdefault("post", [])
        for pth in (r"/api/gslip", r"/api/gslip/\d+/cancel", r"/api/gslip/party", r"/api/gslip/\d+/edit"):
            if SC.ALL not in p and pth not in p:
                p.append(pth)
    if "godown" not in SC.COMMON_SCREENS:
        pass


def install(g):
    if g.get("_v17px_godown"):
        return
    _G["g"] = g
    ensure(g["DB"])
    r = g["route"]
    from .counters import ui_file
    r("GET", "/ui/(godown\\.js)")(ui_file)
    r("GET", "/api/gslip/meta", "any")(api_meta)
    r("GET", "/api/gslip/count", "any")(api_count)
    r("GET", "/api/gslip", "any")(api_list)
    r("GET", "/api/gslip/(\\d+)", "any")(api_get)
    r("POST", "/api/gslip", "any")(api_new)
    r("POST", "/api/gslip/(\\d+)/cancel", "any")(api_cancel)
    r("POST", "/api/gslip/party", "any")(api_party)
    r("POST", "/api/gslip/(\\d+)/edit", "any")(api_edit)
    r("GET", "/print/gslip/(\\d+)", "any")(api_print)
    R = g["ROUTES"]
    # the routes are searched in order: /api/gslip/meta must come before /api/gslip/(\d+) (it does: added first)
    for i, rt in enumerate(R):
        if isinstance(rt, tuple) and rt[0] == "POST" and hasattr(rt[1], "pattern") and rt[1].pattern == "^/api/invoices$" and not getattr(rt[3], "_v17px", False):
            R[i] = (rt[0], rt[1], rt[2], _inv_wrap(rt[3])) + tuple(rt[4:])
            break
    for i, rt in enumerate(R):                   # v17px10: the purchase list without the mill trip bills
        if isinstance(rt, tuple) and rt[0] == "GET" and hasattr(rt[1], "pattern") and rt[1].pattern == "^/api/cfm/invoices$" and \
                not getattr(rt[3], "_v17px10", False):
            R[i] = (rt[0], rt[1], rt[2], _cfm_inv_wrap(rt[3])) + tuple(rt[4:])
            break
    try:                                         # v17px11: owner-approved sale below cost (one item)
        from . import counters as C
        if not getattr(C.Book.floor, "_v17px11", False):
            C.Book.floor = _floor_wrap(C.Book.floor)
        r("GET", "/api/loss-ok", "view")(api_loss_list)
        r("POST", "/api/loss-ok", "rates")(api_loss_set)
    except Exception:
        sys.stderr.write("v17px11 loss: " + traceback.format_exc())
    I = _I()
    if not getattr(I.void_invoice, "_v17px", False):
        I.void_invoice = _void_wrap(I.void_invoice)
    try:
        from . import invedit as IE
        if not getattr(IE.edit, "_v17px", False):
            IE.edit = _edit_wrap(IE.edit)
    except Exception:
        sys.stderr.write("v17px invedit link: " + traceback.format_exc())
    try:
        from . import mywork as MW
        if "w_gslips" not in [f.__name__ for f in MW.SOURCES]:
            MW.SOURCES.append(w_gslips)
    except Exception:
        sys.stderr.write("v17px mywork: " + traceback.format_exc())
    try:
        _scope()
    except Exception:
        sys.stderr.write("v17px scope: " + traceback.format_exc())
    try:
        from . import jsguard as JG
        if not getattr(JG.page, "_v17px", False):
            JG.page = _page_wrap(JG.page)
    except Exception:
        sys.stderr.write("v17px page: " + traceback.format_exc())
    try:
        from . import sync as S
        S.triggers(g["DB"])
    except Exception:
        pass
    g["_v17px_godown"] = True
