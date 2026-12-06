"""v16a: counter (POS) bills have their own serial, apart from the sale invoices made directly.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

- A counter bill is numbered POS-S00001 on the shop server (POS-000001 online) and a counter return POSR-S00001, so the sale
  invoices made from Sales (cash / credit sale, chalans, trips) keep the SI series for themselves. Bills made before keep
  their numbers. At the counter a short number (12, S12) finds the new POS bill first, then an older SI bill.
- Sale invoice lists show the direct sale invoices; the counter bills are shown on their own (Show: direct / counter / all).
  Counter bills stay in Counter POS > My bills, the counter reports and the ledgers as before."""
import threading

from .db import ErpError, rs, site_tag

_G = {}
_T = threading.local()
POS_KINDS = ("POS", "POSR")
PREFIX = {"SI": "POS", "SR": "POSR"}


def _db():
    return _G["g"]["DB"]


def pos_number(db, prefix):
    """The next number of a counter series: POS-S00001 on the shop server, POS-000001 online."""
    tag = site_tag(db)
    head, wid = ("%s-%s" % (prefix, tag), 5) if tag else ("%s-" % prefix, 6)
    if tag:
        n = db.execute("SELECT COUNT(*) FROM invoice WHERE number LIKE ?", (head + "%",)).fetchone()[0] + 1
    else:
        n = db.execute("SELECT COUNT(*) FROM invoice WHERE number LIKE ? AND number NOT LIKE ?", (head + "%", "%s-S%%" % prefix)).fetchone()[0] + 1
    while True:
        num = "%s%0*d" % (head, wid, n)
        if not db.execute("SELECT 1 FROM invoice WHERE number=?", (num,)).fetchone():
            return num
        n += 1


def _number_wrap(orig):
    def _number(db, t):
        if getattr(_T, "pos", 0) and t in PREFIX:
            return pos_number(db, PREFIX[t])
        return orig(db, t)
    _number._v16a = True
    return _number


def _pos_route(fn):
    """While a counter route runs, the bills it makes take the counter series."""
    def w(ctx):
        _T.pos = getattr(_T, "pos", 0) + 1
        try:
            return fn(ctx)
        finally:
            _T.pos -= 1
    w._v16a = True
    return w


def _forms_wrap(orig):
    def _num_forms(prefix, s, tag):
        old = orig(prefix, s, tag)
        p = PREFIX.get(prefix)
        if not p:
            return old
        s2 = str(s or "").strip().upper()
        new = []
        if s2.isdigit():
            a, b = "%s-%06d" % (p, int(s2)), "%s-S%05d" % (p, int(s2))
            new = [b, a] if tag else [a, b]
        elif s2[:1] == "S" and s2[1:].isdigit():
            new = ["%s-S%05d" % (p, int(s2[1:]))]
        return new + old
    _num_forms._v16a = True
    return _num_forms


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    v = (v[0] if isinstance(v, list) and v else v) or ""
    return str(v).strip().lower()


def _kinds(db, ids):
    out = {}
    ids = list(ids)
    for k in range(0, len(ids), 400):
        chunk = ids[k:k + 400]
        for r in db.execute("SELECT id, COALESCE(kind_note,'') FROM invoice WHERE id IN (%s)" % ",".join("?" * len(chunk)), chunk):
            out[r[0]] = r[1] in POS_KINDS
    return out


def list_invoices(db, doc_type=None, frm=None, to=None, party_id=None, pos=""):
    """inventory.list_invoices with Show: 'no' = sale invoices made directly, 'only' = counter bills, '' = all."""
    q, a = "SELECT i.*, p.name pn FROM invoice i LEFT JOIN party p ON p.id=i.party_id WHERE 1=1", []
    if doc_type:
        q += " AND i.doc_type=?"; a.append(doc_type)
    if frm:
        q += " AND i.doc_date>=?"; a.append(frm)
    if to:
        q += " AND i.doc_date<=?"; a.append(to)
    if party_id:
        q += " AND i.party_id=?"; a.append(int(party_id))
    if pos == "no":
        q += " AND COALESCE(i.kind_note,'') NOT IN ('POS','POSR')"
    elif pos == "only":
        q += " AND COALESCE(i.kind_note,'') IN ('POS','POSR')"
    return [{"id": r["id"], "number": r["number"], "type": r["doc_type"], "date": r["doc_date"], "party": r["pn"] or "Walk-in", "total": rs(r["total"]), "paid": rs(r["paid"]),
             "balance": rs(r["total"] - r["paid"]), "status": r["status"], "due_date": r["due_date"], "credit_days": r["credit_days"], "trip_id": r["trip_id"],
             "pos": (r["kind_note"] or "") in POS_KINDS} for r in db.execute(q + " ORDER BY i.doc_date DESC, i.id DESC LIMIT 500", a)]


def _invs_wrap(fn):
    def w(ctx):
        pos = _q(ctx, "pos")
        if pos not in ("no", "only", "all"):
            res = fn(ctx)
            if isinstance(res, list):
                k = _kinds(_db(), [r["id"] for r in res if isinstance(r, dict) and r.get("id")])
                for r in res:
                    if isinstance(r, dict) and r.get("id"):
                        r["pos"] = k.get(r["id"], False)
            return res
        q = ctx.get("q") or {}

        def g(n):
            v = q.get(n)
            return ((v[0] if isinstance(v, list) and v else v) or "") or None
        return list_invoices(_db(), g("type"), g("from"), g("to"), g("party_id"), "" if pos == "all" else pos)
    w._v16a = True
    return w


def _cfm_wrap(fn):
    """Classic sale invoices list: each row says whether it is a counter bill; pos=no / only filters."""
    def w(ctx):
        res = fn(ctx)
        if not isinstance(res, list):
            return res
        k = _kinds(_db(), [r["id"] for r in res if isinstance(r, dict) and r.get("id")])
        for r in res:
            if isinstance(r, dict) and r.get("id"):
                r["pos"] = k.get(r["id"], False)
        pos = _q(ctx, "pos")
        if pos == "no":
            res = [r for r in res if not r.get("pos")]
        elif pos == "only":
            res = [r for r in res if r.get("pos")]
        return res
    w._v16a = True
    return w


def _lines_wrap(fn):
    """Classic sale ledger (bill lines): pos=no / only, as the invoices list. A party statement (ids=...) is never filtered."""
    def w(ctx):
        res = fn(ctx)
        if not isinstance(res, list):
            return res
        k = _kinds(_db(), {r["invoice_id"] for r in res if isinstance(r, dict) and r.get("invoice_id")})
        for r in res:
            if isinstance(r, dict) and r.get("invoice_id"):
                r["pos"] = k.get(r["invoice_id"], False)
        pos = _q(ctx, "pos")
        if not _q(ctx, "ids"):
            if pos == "no":
                res = [r for r in res if not r.get("pos")]
            elif pos == "only":
                res = [r for r in res if r.get("pos")]
        return res
    w._v16a = True
    return w


COUNTER_ROUTES = ("^/api/pos2/sale$", "^/api/pos2/return$", "^/api/counter/sale$")


def install(g):
    if g.get("_v16a_posnum"):
        return
    g["_v16a_posnum"] = True
    _G["g"] = g
    from . import inventory as I
    from . import ext12 as X
    if not getattr(I._number, "_v16a", False):
        I._number = _number_wrap(I._number)
    if not getattr(X._num_forms, "_v16a", False):
        X._num_forms = _forms_wrap(X._num_forms)
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if getattr(fn, "_v16a", False):
            continue
        p = rx.pattern
        if mt == "POST" and p in COUNTER_ROUTES:
            R[i] = (mt, rx, perm, _pos_route(fn), appr, lab)
        elif mt == "GET" and p == "^/api/invoices$":
            R[i] = (mt, rx, perm, _invs_wrap(fn), appr, lab)
        elif mt == "GET" and p == "^/api/cfm/invoices$":
            R[i] = (mt, rx, perm, _cfm_wrap(fn), appr, lab)
        elif mt == "GET" and p == "^/api/cfm/invoice\\-lines$" or (mt == "GET" and p == "^/api/cfm/invoice-lines$"):
            R[i] = (mt, rx, perm, _lines_wrap(fn), appr, lab)
    from .counters import ui_file
    g["route"]("GET", "/ui/(posnum\\.js)")(ui_file)
