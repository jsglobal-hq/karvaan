"""v15j: the counters may change a line's rate (up, or down to the purchase price); the slip fits the receipt paper and numbers its items.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

- POS bill line: an optional "rate" next to the counter rate. Every counter user may raise it, or lower it down to the purchase price
  (Book.floor: purchase cost + transport). When the purchase price is not known it cannot go below the counter rate. The bill keeps
  the counter rate as the list rate, and the change is written in the activity log (pos.rate).
- The purchase price of an item still only in the stock audit (not posted as opening stock yet) is the audit's purchase price, so
  the floor works during the audit too.
- /api/counter/lookup also gives "floor", so the counter screen checks a typed rate at once.
- POS slips: narrower (setting receipt_width_mm, default 60; receipt_left_mm, default 4) so nothing is cut at the paper's edge,
  and every item line starts with its serial number.
- v15v: 64 + 5 mm still lost the last letter at the right edge (bill no SI-S00381 printed as SI-S0038), so 60 + 4 mm; both can be
  set in POST /api/settings (receipt_width_mm 40-78, receipt_left_mm 0-20).
- v15y: counter slips in English only (pos_urdu=1 in POST /api/settings brings the Urdu lines back); each item's main name
  prints big and bold, the rest of its name (size, flavour, pack) and its barcode small under it."""
import html
import re
from decimal import Decimal

from .db import ErpError, to_paisa, to_milli, rs, setting, audit

_G = {}


def _db():
    return _G["DB"]


def price_lines(db, counter, lines, allow_disc):
    from . import ext12 as X
    from . import counters as C
    from . import inventory as I
    bk = C.Book(db)
    out = []
    for l in lines or []:
        it = C._item_by(db, l.get("barcode"), l.get("item_id"))
        lab = I._label(it)
        q = to_milli(l.get("qty") or 0)
        if q <= 0:
            raise ErpError(f"Quantity of {lab} must be above zero")
        pr, fl = C._checked(bk, it, counter)
        listp = price = pr["price"]
        if l.get("rate") not in (None, ""):
            try:
                nr = to_paisa(l.get("rate"))
            except Exception:
                raise ErpError(f"Rate of {lab} must be a number")
            if nr <= 0:
                raise ErpError(f"Rate of {lab} must be above zero")
            if nr != price:
                if fl > 0 and nr < fl:
                    raise ErpError(f"Rate of {lab} cannot go below its purchase price Rs {rs(fl):,.2f}")
                if fl <= 0 and nr < price:
                    raise ErpError(f"{lab}: purchase price not known, so the rate cannot go below the counter rate Rs {rs(price):,.2f}")
                price = nr
        amt = C._amt(q, price)
        dp = X._pct(l.get("disc_pct"), f"Disc % of {lab}")
        flat = to_paisa(l.get("disc_flat") or 0)
        if flat < 0:
            raise ErpError(f"Flat discount of {lab} cannot be below zero")
        disc = X._of(amt, dp) + flat
        if disc and not allow_disc:
            raise ErpError("You cannot give a discount at this counter. Ask the owner / manager.")
        if disc and disc >= amt:
            raise ErpError(f"Discount on {lab} cannot be the whole amount")
        least = C._amt_up(q, fl)
        if disc and amt - disc < least:
            raise ErpError(f"Discount on {lab} is too high: it would sell below purchase + transport cost (lowest Rs {rs(least):,.2f} for this line)")
        out.append({"it": it, "q": q, "price": price, "list": listp, "amt": amt, "dp": dp, "flat": flat, "disc": disc, "net": amt - disc, "least": least})
    if not out:
        raise ErpError("The bill is empty")
    return out


def _fix_wrap(old):
    def _fix_lines(db, inv_id, rows, extra):
        old(db, inv_id, rows, extra)
        ids = [r[0] for r in db.execute("SELECT id FROM invoice_line WHERE invoice_id=? ORDER BY id", (inv_id,))]
        if len(ids) != len(rows):
            return
        ch = [(lid, r) for lid, r in zip(ids, rows) if r.get("list") is not None and r["list"] != r["price"]]
        if not ch:
            return
        num = (db.execute("SELECT number FROM invoice WHERE id=?", (inv_id,)).fetchone() or [""])[0]
        from . import inventory as I
        for lid, r in ch:
            db.execute("UPDATE invoice_line SET list_rate=? WHERE id=?", (r["list"], lid))
        user = db.execute("SELECT created_by FROM invoice WHERE id=?", (inv_id,)).fetchone()[0]
        audit(db, user, "pos.rate", "%s: " % num + "; ".join("%s %s -> %s" % (I._label(r["it"]), format(rs(r["list"]), ",.2f"), format(rs(r["price"]), ",.2f"))
                                                         for _, r in ch))
    _fix_lines._v15j = True
    return _fix_lines


def _lookup_wrap(fn):
    def w(ctx):
        r = fn(ctx)
        try:
            if isinstance(r, dict) and r.get("item_id") and not r.get("error"):
                from . import counters as C
                it = _db().execute("SELECT * FROM item WHERE id=?", (int(r["item_id"]),)).fetchone()
                if it:
                    r["floor"] = rs(C.Book(_db()).floor(it))
        except Exception:
            pass
        return r
    return w


SLIP_ROUTES = ("^/print/pos2/(\\d+)$", "^/print/pos2-recv/(\\d+)$", "^/print/pos2-close/(\\d+)$", "^/print/counter-receipt/(\\d+)$")


def _num(v, d, lo, hi):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return d
    return f if lo <= f <= hi else d


def _slip_wrap(fn):
    def w(ctx):
        out = fn(ctx)
        if not isinstance(out, (bytes, str)):
            return out
        s = out.decode("utf-8") if isinstance(out, bytes) else out
        db = _db()
        wd = _num(setting(db, "receipt_width_mm", "60"), 60, 40, 78)
        lf = _num(setting(db, "receipt_left_mm", "4"), 4, 0, 20)
        s = s.replace("width:72mm;margin:0 auto;", "width:%gmm;margin:0 0 0 %gmm;" % (wd, lf), 1)
        s = s.replace("@page{size:80mm auto;margin:3mm}", "@page{size:80mm auto;margin:3mm 0}", 1)
        s = s.replace("</style>", "td.r{white-space:nowrap}</style>", 1)
        n = [0]

        def sr(m):
            n[0] += 1
            return m.group(0) + "%d. " % n[0]
        s = re.sub(r"<tr class='ln'><td colspan='4'>", sr, s)
        if setting(db, "pos_urdu", "0") != "1":           # v15y: counter slips in English only (setting pos_urdu=1 brings Urdu back)
            s = re.sub(r"<span class='t2'>.*?</span></span>", "", s)
            s = re.sub(r"<link[^>]*fonts\.g[^>]*>", "", s)
            s = s.replace("<div class='c'></div>", "")

        def item(m):                                       # v15y: the item's main name big and bold, the rest of the name and the barcode small
            main, rest = split_name(html.unescape(m.group(3)))
            small = " ".join(x for x in (rest, html.unescape((m.group(2) or "").strip())) if x)
            return "<tr class='ln'><td colspan='4'>%s<b class='nm'>%s</b>%s</td></tr>" % (
                m.group(1), html.escape(main, quote=False), "<div class='dt'>%s</div>" % html.escape(small, quote=False) if small else "")
        s = re.sub(r"<tr class='ln'><td colspan='4'>(\d+\. )([^<]*)<b>([^<]*)</b></td></tr>", item, s)
        s = re.sub(r"<tr><td>((?:Bill|Return|Receipt) No:.*?)</td><td class='r b'>([^<]*)</td></tr>",      # v15y: the bill number in the middle, big
                   lambda m: "<tr><td colspan='2' class='c' style='padding:2px 0 4px'>%s <b style='font-size:16px'>%s</b></td></tr>" % (m.group(1), m.group(2)), s, count=1)
        s = s.replace("</style>", ".nm{font-size:14.5px;font-weight:800;letter-spacing:.2px}.dt{font-size:10px;font-weight:400;line-height:1.25}</style>", 1)
        return s.encode("utf-8") if isinstance(out, bytes) else s
    w._v15j = True
    return w


def split_name(name):
    """Main name = the first words up to the first size / price / count word (one with a digit), at most 4 words."""
    words = str(name or "").split()
    main = []
    for w in words:
        if main and any(ch.isdigit() for ch in w):
            break
        main.append(w)
        if len(main) >= 4:
            break
    return " ".join(main), " ".join(words[len(main):])


def _settings_wrap(fn):
    def w(ctx):
        b = ctx.get("body") or {}
        db = _db()
        if "pos_urdu" in b:                                # v15y: 1 = Urdu lines on the counter slips again
            from .db import set_setting
            set_setting(db, "pos_urdu", "1" if str(b.get("pos_urdu")) in ("1", "true", "True") else "0")
        for k, lo, hi in (("receipt_width_mm", 40, 78), ("receipt_left_mm", 0, 20)):
            if k in b:
                v = _num(b.get(k), None, lo, hi)
                if v is None:
                    raise ErpError("%s must be a number from %d to %d" % (k, lo, hi))
                from .db import set_setting
                set_setting(db, k, "%g" % v)
        return fn(ctx)
    w._v15v = True
    return w


def install(g):
    if g.get("_v15j_posrate"):
        return
    g["_v15j_posrate"] = True
    _G["DB"] = g["DB"]
    from . import ext12 as X
    from . import counters as C
    X.price_lines = price_lines
    if not getattr(X._fix_lines, "_v15j", False):
        X._fix_lines = _fix_wrap(X._fix_lines)
    if not getattr(C.Book.unit_costs, "_v15j", False):
        old_uc = C.Book.unit_costs

        def unit_costs(self, iid):
            a, last = old_uc(self, iid)
            if not a and not last:
                try:
                    from .auditlock import audit_price
                    p = audit_price(self.db, iid)
                except Exception:
                    p = 0
                if p:
                    return Decimal(p), Decimal(p)
            return a, last
        unit_costs._v15j = True
        C.Book.unit_costs = unit_costs
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if mt == "GET" and rx.pattern == "^/api/counter/lookup$":
            R[i] = (mt, rx, perm, _lookup_wrap(fn), appr, lab)
        elif mt == "GET" and rx.pattern in SLIP_ROUTES and not getattr(fn, "_v15j", False):
            R[i] = (mt, rx, perm, _slip_wrap(fn), appr, lab)
        elif mt == "POST" and rx.pattern == "^/api/settings$" and not getattr(fn, "_v15v", False):
            R[i] = (mt, rx, perm, _settings_wrap(fn), appr, lab)
