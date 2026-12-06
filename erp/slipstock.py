"""v18l: a godown slip moves the godown stock the moment it is made (for the count and the stock screen), the mill / vendor
return slip, and a reminder for slips not billed in 24 hours.

Manesh, 25-11-2026: "jo store wala bnda sale purchase return ke en sbke challan bna leta hai loading wo real time stock se minus
plus hojane chahiye taake stock ka balance mila sakein rate bhle baad mein dale post baad mein ho pr stock chalan bnate plus minus
ho is wajah se bhi stock ki ginti mein match hone mein msla aaskta hai" ... "do these three things".

1. Godown stock = the books +/- the godown slips not billed yet (sale and mill return go out, purchase and customer return come in).
   The books (stock value, cost, profit) still change only with the bill: a slip has no rate, and stock moved without its value
   would spoil the item's cost. Where the slips count:
   - the stock count: an item's expected stock when it was counted = the books then +/- the slips open then. A slip billed after
     the count counts with its bill's qty (the bill may differ from the slip, e.g. SS-000165: 236 on the slip, 226 billed).
     The difference, its value, the totals and Post all use it, so once the bills come the stock lands exactly on the count.
     The review lines carry "slips" (qty), "slip_nums" and "book_books" (the books alone).
   - the Stock screen and the count check: a card with the items that have open slips (books, slips, in the godown).
   - GET /api/gslip/stock: the items with open slips now.
2. Slip kind "vreturn" - Maal wapas gaya (mill / vendor ko): the bill made from it is a purchase return (PR), numbers VR-000001.
3. Slips open more than 24 hours: marked first in My work ("N din se"), and at 11:00 and 17:00 the bot sends the office (users
   who make bills, not the owner) the list. Setting slip_due_msg=0 stops the message.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import os
import sys

from .db import qn, rs, setting

SIGN = {"sale": -1, "purchase": 1, "return": 1, "vreturn": -1}
VRETURN = ("PR", "VR", "Goods returned (to mill / vendor)")
DUE_HOURS = 24
DUE_AT = ("11:00", "17:00")
_G = {}


def _ts(s):
    return str(s or "").replace("T", " ")[:19]


def _I():
    from . import inventory
    return inventory


def _slips(db, gid=None, since=None, until=None):
    """Slips that could be open at some moment in [since, until]: made by `until`, and open or billed after `since`.
    With no times: the open slips now."""
    q = "SELECT id, number, kind, godown_id, status, created_at, billed_at, invoice_id, sdate, party_id FROM gslip WHERE status<>'cancelled'"
    a = []
    if until is None:
        q += " AND status='open'"
    else:
        q += (" AND substr(REPLACE(created_at,'T',' '),1,16)<=substr(?,1,16) AND (status='open' OR "
              "substr(REPLACE(COALESCE(billed_at,''),'T',' '),1,16)>=substr(?,1,16))")
        a += [_ts(until), _ts(since or until)]
    if gid:
        q += " AND godown_id=?"
        a.append(int(gid))
    out = []
    for s in db.execute(q, a).fetchall():
        sg = SIGN.get(s["kind"])
        if not sg:
            continue
        mv = None
        if s["status"] == "billed" and s["invoice_id"]:           # what really moved: the bill's qty
            ls = db.execute("SELECT item_id, SUM(qty) FROM invoice_line WHERE invoice_id=? GROUP BY item_id", (s["invoice_id"],)).fetchall()
            mv = db.execute("SELECT MIN(id) FROM stock_move WHERE doc_id=? AND doc_type IN ('SI','PI','SR','PR')", (s["invoice_id"],)).fetchone()[0]
        else:
            ls = db.execute("SELECT item_id, SUM(qty) FROM gslip_line WHERE slip_id=? GROUP BY item_id", (s["id"],)).fetchall()
        out.append({"number": s["number"], "kind": s["kind"], "gid": s["godown_id"], "status": s["status"], "made": _ts(s["created_at"]),
                    "billed": _ts(s["billed_at"]), "mv": mv, "sdate": s["sdate"], "party_id": s["party_id"],
                    "lines": {r[0]: sg * (r[1] or 0) for r in ls}})
    return out


def delta_at(slips, iid, gid, at, move_id=None):
    """(qty milli, [numbers]) of the slips open at `at` for this item in this godown. A billed slip counts when its bill came
    after the count: its stock moves are newer than the last move the count saw (move_id), or, without one, by the minute."""
    at = _ts(at)[:16]
    q, nums = 0, []
    for s in slips:
        if s["gid"] != gid or iid not in s["lines"]:
            continue
        if s["made"][:16] > at:
            continue
        if s["status"] != "open":
            if move_id is not None and s.get("mv"):
                if s["mv"] <= move_id:
                    continue
            elif s["billed"] and s["billed"][:16] < at:
                continue
        q += s["lines"][iid]
        nums.append(s["number"])
    return q, nums


def now_open(db, gid=None):
    """{(item_id, godown_id): [qty milli, [numbers]]} of the slips open now."""
    out = {}
    for s in _slips(db, gid):
        for iid, q in s["lines"].items():
            x = out.setdefault((iid, s["gid"]), [0, []])
            x[0] += q
            x[1].append(s["number"])
    return out


# ---------------------------------------------------------------- 1. the stock count
def apply_review(db, rv):
    """The review of an open / submitted count with the slips open at each line's count."""
    if rv.get("status") not in ("open", "submitted"):
        return rv
    I = _I()
    gid = rv.get("godown_id")
    rows = {r["id"]: r for r in db.execute("SELECT id, item_id, counted, sys_qty, counted_at, move_id FROM count_line WHERE sheet_id=?", (rv["id"],))}
    times = [_ts(r["counted_at"]) for r in rows.values() if r["counted_at"]]
    if not times:
        return rv
    slips = _slips(db, gid, min(times), max(times))
    changed = 0
    for l in rv["lines"]:
        r = rows.get(l["id"])
        if not r or r["counted"] is None or r["sys_qty"] is None or not r["counted_at"]:
            continue
        sq, nums = delta_at(slips, r["item_id"], gid, r["counted_at"], r["move_id"])
        if not nums:
            continue
        exp = r["sys_qty"] + sq
        dm = r["counted"] - exp
        l["book_books"] = qn(r["sys_qty"])
        l["slips"] = qn(sq)
        l["slip_nums"] = nums
        l["book"] = qn(exp)
        l["diff"] = qn(dm)
        if dm:
            c = I.cost_of(db, r["item_id"], abs(dm)) or I.last_cost(db, r["item_id"], abs(dm)) or 0
            l["value"] = rs(c * (1 if dm > 0 else -1))
        else:
            l["value"] = 0
        changed += 1
    if changed:
        ts, tx = 0.0, 0.0
        for l in rv["lines"]:
            if l.get("diff") and not l.get("wait_bill") and not l.get("waiting") and l.get("status") not in ("skipped", "wait_approval", "wait_bill"):
                if (l.get("value") or 0) < 0:
                    ts += l["value"]
                else:
                    tx += l.get("value") or 0
        rv["shortage"], rv["extra"], rv["net"] = round(ts, 2), round(tx, 2), round(ts + tx, 2)
        rv["slip_lines"] = changed
    return rv


def _review_wrap(orig):
    def review(db, sid):
        rv = orig(db, sid)
        try:
            return apply_review(db, rv)
        except Exception as e:
            sys.stderr.write("v18l count with slips failed: %r\n" % (e,))
            return rv
    review._v18l = True
    review._orig = orig
    return review


# ---------------------------------------------------------------- the stock screen
def stock_list(db, gid=None):
    I = _I()
    out = []
    for (iid, g), (q, nums) in sorted(now_open(db, gid).items()):
        if not q:
            continue
        it = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
        if not it:
            continue
        books = db.execute("SELECT COALESCE(SUM(qty),0) FROM stock_move WHERE item_id=? AND godown_id=?", (iid, g)).fetchone()[0]
        gn = db.execute("SELECT name FROM godown WHERE id=?", (g,)).fetchone()
        out.append({"item_id": iid, "item": I._label(it), "unit": it["unit"] or "", "godown": gn[0] if gn else "", "books": qn(books),
                    "slips": qn(q), "godown_qty": qn(books + q), "nums": nums})
    out.sort(key=lambda x: x["item"])
    return {"items": out, "open_slips": db.execute("SELECT COUNT(*) FROM gslip WHERE status='open'").fetchone()[0]}


def api_stock(ctx):
    q = ctx.get("q") or {}
    gid = (q.get("godown_id") or [None])[0]
    return stock_list(_G["g"]["DB"], int(gid) if gid and str(gid).isdigit() else None)


# ---------------------------------------------------------------- 3. slips not billed in time
def _age_h(made, now=None):
    try:
        t = dt.datetime.strptime(_ts(made)[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return 0
    return ((now or dt.datetime.now()) - t).total_seconds() / 3600


def due(db, hours=DUE_HOURS):
    """Open slips made more than `hours` ago, oldest first."""
    out = []
    for s in db.execute("SELECT g.id, g.number, g.kind, g.sdate, g.created_at, g.created_by, p.name pn, (SELECT COUNT(*) FROM gslip_line l WHERE l.slip_id=g.id) n "
                        "FROM gslip g LEFT JOIN party p ON p.id=g.party_id WHERE g.status='open' ORDER BY g.id").fetchall():
        h = _age_h(s["created_at"])
        if h >= hours:
            out.append({"id": s["id"], "number": s["number"], "kind": s["kind"], "date": s["sdate"], "party": s["pn"] or "", "by": s["created_by"],
                        "items": s["n"], "hours": int(h), "days": int(h // 24)})
    out.sort(key=lambda x: -x["hours"])
    return out


def _w_wrap(orig):
    def w_gslips(db, u, P):
        item = orig(db, u, P)
        try:
            if not item or not isinstance(item, dict):
                return item
            old = {d["number"]: d for d in due(db)}
            rows = item.get("rows") or []
            for r in rows:
                d = old.get(r.get("ref"))
                if d:
                    r["title"] = "pending for %s days - %s" % (max(1, d["days"]), r.get("title") or "")
            rows.sort(key=lambda r: (0, -old[r["ref"]]["hours"]) if r.get("ref") in old else (1, 0))
            if old:
                item["sub"] = ("%d slips older than 24 hours. " % len(old)) + str(item.get("sub") or "")
        except Exception as e:
            sys.stderr.write("v18l slips due in My work failed: %r\n" % (e,))
        return item
    w_gslips._v18l = True
    return w_gslips


def billers(db):
    """Users who make bills (perm 'post'), not the owner / admin. A user with several roles ("manager+accountant") has what any of them has."""
    from . import auth
    out = []
    for u in db.execute("SELECT username, role FROM user WHERE active=1").fetchall():
        roles = [x for x in str(u["role"] or "").split("+") if x]
        if set(roles) & {"owner", "admin"}:
            continue
        perms = set()
        for r in roles:
            perms |= set(auth.ROLES.get(r, ()))
        if "post" in perms:
            out.append(u["username"])
    return out


def due_text(rows):
    L = []
    for d in rows[:25]:
        L.append("- %s, %s (%s): %d item, %s" % (d["number"], d["party"][:28], (d["date"] or "")[8:10] + "-" + (d["date"] or "")[5:7], d["items"],
                                              ("%d din se" % d["days"]) if d["days"] else "%d ghante se" % d["hours"]))
    if len(rows) > 25:
        L.append("... and %d more" % (len(rows) - 25))
    L += ["", "ERP > My work > Godown slips: check the rate and make the bill. Without the bill the stock count is not right."]
    return L


def j_slip_due(db, c):
    AB = _G.get("AB")
    if not AB or str(setting(db, "slip_due_msg", "1") or "1").strip() == "0":
        return
    now, day = AB._clock(), AB._today()
    for i, t in enumerate(DUE_AT):
        key = "slip_due_%d" % i
        if now < t or AB.kv(db, key) == day:
            continue
        AB.kv_set(db, key, day)
        try:
            late = (dt.datetime.strptime(now, "%H:%M") - dt.datetime.strptime(t, "%H:%M")).total_seconds() > 3 * 3600
        except Exception:
            late = False
        if late:
            continue
        try:
            rows = due(db)
            if not rows:
                continue
            body = "\n".join(due_text(rows))
            for u in billers(db):
                AB.send(db, u, "Godown slips: %d ka bill baqi (24 ghante se zyada)" % len(rows), body, kind="task", go="gslips", c=c)
        except Exception as e:
            sys.stderr.write("v18l slips due message failed: %r\n" % (e,))


# ---------------------------------------------------------------- page, routes, install
def ui(ctx):
    ctx["ctype"] = "application/javascript; charset=utf-8"
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "slipstock.js"), "rb") as f:
        return f.read()


def _page_wrap(orig):
    def page(headers):
        out = orig(headers)
        if isinstance(out, bytes) and b"/ui/live.js" in out:
            out = out.replace(b"/ui/godown.js?v=1.9", b"/ui/godown.js?v=2.0")      # the slip screens with the mill return
            if b"/ui/slipstock.js" not in out:
                out = out.replace(b"</body>", b'<script src="/ui/slipstock.js?v=1.0"></script></body>', 1)
        return out
    page._v18l = True
    return page


def install(g, ab=None):
    if g.get("_v18l_slipstock"):
        return
    g["_v18l_slipstock"] = True
    _G["g"] = g
    if ab is not None:
        _G["AB"] = ab
    from . import godown as GD, stockcount as SC, mywork as MW, jsguard as JG
    GD.KINDS.setdefault("vreturn", VRETURN)
    if not getattr(SC.review, "_v18l", False):
        SC.review = _review_wrap(SC.review)
    for i, fn in enumerate(MW.SOURCES):
        if getattr(fn, "__name__", "") == "w_gslips" and not getattr(fn, "_v18l", False):
            MW.SOURCES[i] = _w_wrap(fn)
    if not getattr(GD.w_gslips, "_v18l", False):
        GD.w_gslips = _w_wrap(GD.w_gslips)
    g["route"]("GET", r"/api/gslip/stock", "view")(api_stock)
    g["route"]("GET", r"/ui/(slipstock\.js)")(ui)
    if not getattr(JG.page, "_v18l", False):
        JG.page = _page_wrap(JG.page)
    if ab is not None and j_slip_due not in ab.JOBS:
        ab.JOBS = tuple(ab.JOBS) + (j_slip_due,)
