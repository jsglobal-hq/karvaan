"""v18l: the owner / admin may set counter rates below cost: the daily cut and the full rate.

Manesh, 25-11-2026: "mein as a admin new rate set krrha hun wo bhi nhi horhe costing se km hai is wjah se" (atta rates fell
below the cost of the stock in hand).
- POST /api/counter/cuts by the owner / admin: a cut that brings a bag under its cost + transport is accepted. Before the
  cuts are saved, each such item gets the owner's loss permission (setting 'loss_ok:<item id>', as POST /api/loss-ok and the
  counter rate screen already do for an owner's rate below cost): its lowest counter price becomes the lowest bag price of
  the new rates. It stops by itself once the cost goes up more than 1%.
- POST /api/fullrates by the owner / admin, in force today: the same for the bags whose price with today's cuts falls under
  cost + transport, so the counters keep selling at the new rate.
- Everyone else: as before (a cut below cost is not saved).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import sys

from .db import to_paisa


def _boss(ctx):
    u = (ctx or {}).get("user") or {}
    return bool(set(str(u.get("role") or "").replace(",", "+").replace(" ", "").split("+")) & {"owner", "admin"})


def _allow(db, user, day, wanted):
    """wanted: {name key: {counter: net50 paisa}} -> loss permission for every bag of those names that would sell under cost."""
    from . import counters as C
    I = C.I if hasattr(C, "I") else None
    if I is None:
        from . import inventory as I
    bk = C.Book(db, day).preload()
    real = getattr(C.Book.floor, "_orig", C.Book.floor)
    out = []
    for it in db.execute("SELECT * FROM item WHERE active=1 AND weight_kg>0").fetchall():
        per = wanted.get(C._key(it["name"]))
        if not per:
            continue
        cf = real(bk, it)
        ps = [C.pack_price(n50, it["weight_kg"]) for n50 in per.values() if n50 > 0]
        if cf > 0 and any(0 < p < cf for p in ps):
            m = C._set_loss(db, user, it, I._label(it), cf, ps)
            if m:
                out.append(m)
    return out


def _cuts_wrap(fn):
    def w(ctx):
        if _boss(ctx):
            try:
                from . import counters as C
                db, b = C._db(), ctx.get("body") or {}
                day = C._date(b.get("date") or C._today())
                if day <= C._today():
                    bk = C.Book(db, day)
                    wanted = {}
                    for name, per in (b.get("cuts") or {}).items():
                        k = C._key(name)
                        f = bk.full.get(k, 0)
                        if f <= 0:
                            continue
                        for c in C.COUNTERS:
                            v = (per or {}).get(c)
                            if v in (None, ""):
                                cur = bk.cut.get((k, c))
                                cut = cur["cut"] if cur else 0
                            else:
                                cut = to_paisa(v)
                            if 0 <= cut < f:
                                wanted.setdefault(k, {})[c] = f - cut
                    _allow(db, ctx["user"]["username"], day, wanted)          # rolled back with the cuts if they are not saved
            except Exception as e:
                sys.stderr.write("v18l cut below cost: %r\n" % (e,))
            return fn(ctx)
        from . import cashloss as CL                 # a user's sale-bill allowance (cashloss) does not open the cuts
        keep = getattr(CL._T, "user", None)
        CL._T.user = None
        try:
            return fn(ctx)
        finally:
            CL._T.user = keep
    w._v18l = True
    for k, v in getattr(fn, "__dict__", {}).items():
        try:
            setattr(w, k, v)
        except Exception:
            pass
    return w


def _full_wrap(fn):
    def w(ctx):
        res = fn(ctx)
        if _boss(ctx):
            try:
                from . import counters as C
                db, b = C._db(), ctx.get("body") or {}
                day = C._date(b.get("effective_from") or C._today())
                if day <= C._today():
                    bk = C.Book(db, C._today())
                    wanted = {}
                    for name in (b.get("rates") or {}):
                        k = C._key(name)
                        f = bk.full.get(k, 0)
                        if f <= 0:
                            continue
                        for c in C.COUNTERS:
                            cur = bk.cut.get((k, c))
                            cut = cur["cut"] if cur else 0
                            if 0 <= cut < f:
                                wanted.setdefault(k, {})[c] = f - cut
                    msgs = _allow(db, ctx["user"]["username"], C._today(), wanted)
                    db.commit()
                    if msgs and isinstance(res, dict):
                        res["loss_ok"] = msgs
            except Exception as e:
                sys.stderr.write("v18l full rate below cost: %r\n" % (e,))
        return res
    w._v18l = True
    for k, v in getattr(fn, "__dict__", {}).items():
        try:
            setattr(w, k, v)
        except Exception:
            pass
    return w


def install(g):
    R = g["ROUTES"]
    for i, rt in enumerate(R):
        pat = getattr(rt[1], "pattern", "")
        if rt[0] == "POST" and pat == "^/api/counter/cuts$" and not getattr(rt[3], "_v18l", False):
            R[i] = (rt[0], rt[1], rt[2], _cuts_wrap(rt[3])) + tuple(rt[4:])
        elif rt[0] == "POST" and pat == "^/api/fullrates$" and not getattr(rt[3], "_v18l", False):
            R[i] = (rt[0], rt[1], rt[2], _full_wrap(rt[3])) + tuple(rt[4:])
