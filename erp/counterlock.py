"""v17pv: the counter users do only their own work (Manesh, 03-11-2026).

1. Returns: only the owner / admin and the users in setting returns_users (default: kelash) make a return - counter return (F4),
   sale return, purchase return, return via vendor. Everyone else is refused, also by the server.
   A return made by accountant waits for the approval of the owner / admin (also when he may approve other entries), and only the
   owner / admin can approve it. A counter return comes out of the drawer of the counter user he chooses: once approved, the
   return is booked in that user's drawer (the narration says who made it).
   A counter user cannot delete a counter return.
   v17pv2: a counter user deletes no bill, and prints a bill only once, right after it is made (no reprint).
2. The counter users (and every user who is not owner / admin / manager / accountant / accounts / approver / viewer) do not see
   what the drawer should have: the counter cash box shows only what they enter themselves (opening, cash taken out); the
   closing takes the cash counted and, when it is short, only says so (not by how much). The "should be", short / over, the day's
   sale and return totals and the counter summary are not shown to them (screen, My work, closing slip).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import functools
import json

from .db import ErpError, audit, setting, rs

_G = {}
FULL = {"owner", "admin"}
OPEN = {"owner", "admin", "manager", "accountant", "accounts", "approver", "viewer"}     # these still see the money
NO_RETURN = "Return sirf Accountant kar sakta hai (admin ki approval se). Customer ko accountant ke paas bhejein."
SHORT_MSG = ("Cash poora nahi hai, is liye counter band nahi hua. Note dobara ginein (aur dekhein: kisi ko cash diya ho to "
             "'Cash taken out' mein likhein). Phir bhi kam ho to admin ya accountant ko batayein.")
MONEY = ("sales", "returns", "received", "moved", "short_over", "expected", "close_expected", "difference", "udhaar_given")
RET_PATHS = ("^/api/pos2/return$", "^/api/returns/vendor$")


def _db():
    return _G["g"]["DB"]


def _parts(user):
    return [p for p in str((user or {}).get("role") or "").split("+") if p]


def is_full(user):
    return any(p in FULL for p in _parts(user))


def is_open(user):
    return any(p in OPEN for p in _parts(user))


def blind(user):
    return bool(user) and not is_open(user)


def return_users(db):
    v = setting(db, "returns_users", "kelash") or ""
    return {x.strip().lower() for x in v.replace(";", ",").split(",") if x.strip()}


def may_return(db, user):
    return bool(user) and (is_full(user) or str(user.get("username") or "").lower() in return_users(db))


def _is_return(pattern, body):
    if pattern in RET_PATHS:
        return True
    return pattern == "^/api/invoices$" and str((body or {}).get("type") or "").upper() in ("SR", "PR")


# ---------------------------------------------------------------- approval: the accountant's returns wait for the owner / admin
def _na_wrap(orig):
    def needs(ctx, flag):
        _wrap_all(final=True)
        rx = ctx.get("m")
        pat = rx.re.pattern if rx is not None and hasattr(rx, "re") else ""
        if not ctx.get("approving") and _is_return(pat, ctx.get("body")):
            u = ctx.get("user")
            if not may_return(_db(), u):
                raise ErpError(NO_RETURN)
            if not is_full(u):
                return True                                  # waits for the owner / admin, also for a user who may approve
        return orig(ctx, flag)
    needs._v17pv = True
    return needs


def _approve_wrap(fn):
    def approve(ctx):
        from . import approvals as AP
        p = AP.get(_db(), int(ctx["m"].group(1)))
        try:
            body = json.loads(p["body"] or "{}")
        except Exception:
            body = {}
        pat = "^" + str(p["path"] or "") + "$"
        if _is_return(pat, body) and not is_full(ctx.get("user")):
            raise ErpError("Return ki approval sirf admin / owner de sakta hai")
        return fn(ctx)
    return approve


# ---------------------------------------------------------------- returns
def _guard(fn):
    def w(ctx):
        if not may_return(_db(), ctx.get("user")):
            raise ErpError(NO_RETURN)
        return fn(ctx)
    return w


def _guard_inv(fn):
    def w(ctx):
        if str((ctx.get("body") or {}).get("type") or "").upper() in ("SR", "PR") and not may_return(_db(), ctx.get("user")):
            raise ErpError(NO_RETURN)
        return fn(ctx)
    return w


def drawers(db):
    """The users whose counter drawer a return can come out of (they work on the POS)."""
    from . import auth
    out = []
    for r in db.execute("SELECT username, role, full_name FROM user WHERE active=1 ORDER BY username").fetchall():
        u = dict(r)
        if any(p in FULL for p in _parts(u)):
            continue
        if "pos" in auth.ROLES.get(u["role"], ()) or (setting(db, "counter_of:" + u["username"], "") or ""):
            out.append({"username": u["username"], "name": u["full_name"] or ""})
    return out


def _pos_return(fn):
    def w(ctx):
        db, u = _db(), ctx.get("user")
        if not may_return(db, u):
            raise ErpError(NO_RETURN)
        b = ctx.get("body") or {}
        drawer = str(b.get("drawer") or "").strip().lower()
        if not is_full(u):
            if (b.get("mode") or "cash") == "exchange":
                raise ErpError("Approval wale return mein exchange nahi hota. Pehle return (cash back) karein; admin approve kare to naya bill banayein.")
            if not drawer:
                raise ErpError("Pehle chunein: cash kis counter user ke drawer se wapas jayega.")
        if drawer and drawer not in {d["username"] for d in drawers(db)} and drawer != str(u.get("username") or "").lower():
            raise ErpError("%s counter user nahi hai" % drawer)
        res = fn(ctx)
        if drawer and isinstance(res, dict) and res.get("id") and drawer != str(u.get("username") or "").lower():
            db.execute("UPDATE invoice SET created_by=?, narration=COALESCE(narration,'') || ? WHERE id=?",
                       (drawer, " | return %s ne banaya, cash %s ke drawer se" % (u.get("username"), drawer), int(res["id"])))
            audit(db, u.get("username"), "pos.return.drawer", "%s: cash from the drawer of %s" % (res.get("number"), drawer))
            db.commit()
            res = dict(res, drawer=drawer)
        return res
    return w


def _no_ret_delete(fn):
    def w(ctx):
        u = ctx.get("user")
        if blind(u):                                         # v17pv2: a counter user deletes no bill and no return
            raise ErpError("Bill delete sirf admin / Accountant kar sakta hai. Galat bill ho to accountant ko batayein.")
        if not may_return(_db(), u):
            b = ctx.get("body") or {}
            iid = b.get("id") or b.get("invoice_id") or b.get("bill_id")
            r = _db().execute("SELECT kind_note FROM invoice WHERE id=?", (int(iid),)).fetchone() if str(iid or "").isdigit() else None
            if r and r[0] == "POSR":
                raise ErpError("Return delete sirf admin / Accountant kar sakta hai")
        return fn(ctx)
    return w


# ---------------------------------------------------------------- the money the counter users do not see
def strip_cash(s):
    if not isinstance(s, dict):
        return s
    s = dict(s)
    for k in MONEY:
        if k in s:
            s[k] = None
    if "counted" in s and not s.get("closed"):
        s["counted"] = None
    s["non_cash"] = [dict(x, amount=None) for x in (s.get("non_cash") or []) if isinstance(x, dict)]
    s["entries"] = [dict(e, expected=None) for e in (s.get("entries") or []) if isinstance(e, dict)]
    s.pop("warning", None)
    s["blind"] = True
    return s


def _cash_get(fn):
    def w(ctx):
        r = fn(ctx)
        return strip_cash(r) if blind(ctx.get("user")) else r
    return w


def _info_get(fn):
    def w(ctx):
        r = fn(ctx)
        if blind(ctx.get("user")) and isinstance(r, dict) and "cash" in r:
            r = dict(r, cash=strip_cash(r["cash"]), blind=True)
        return r
    return w


def _cash_post(fn):
    def w(ctx):
        u = ctx.get("user")
        if not blind(u):
            return fn(ctx)
        b = ctx.get("body") or {}
        if b.get("kind") in ("pickup", "paid"):
            b["force"] = True                                # no "the books say only Rs ..." question: it would tell the figure
        try:
            r = fn(ctx)
        except ErpError as e:
            t = str(e)
            if t.startswith("Cash is SHORT"):
                try:
                    audit(_db(), u.get("username"), "pos.cash.close_short", "close refused: cash short")
                    _db().commit()
                except Exception:
                    pass
                raise ErpError(SHORT_MSG)
            if t.startswith("CONFIRM:"):
                b["force"] = True
                return strip_cash(fn(ctx))
            raise
        return strip_cash(r)
    return w


def _bills_get(fn):
    def w(ctx):
        r = fn(ctx)
        u = ctx.get("user")
        if isinstance(r, dict):
            if not may_return(_db(), u):
                r = dict(r, rows=[dict(x, can_return=False) for x in r.get("rows") or []])
            if blind(u):
                t = r.get("total") or {}
                r = dict(r, total={"bills": t.get("bills"), "sales": None, "returns": None, "net": None}, blind=True,
                         rows=[dict(x, can_delete=False, can_reprint=False) for x in r.get("rows") or []])
        return r
    return w


REPRINT = "Reprint sirf admin / Accountant kar sakta hai."


def _print_once(fn):
    """v17pv2: a counter user's bill prints once, right after it is made (his latest bill); a reprint is for the admin / accountant."""
    def w(ctx):
        u = ctx.get("user")
        if not blind(u):
            return fn(ctx)
        db = _db()
        iid = int(ctx["m"].group(1))
        r = db.execute("SELECT created_by FROM invoice WHERE id=?", (iid,)).fetchone()
        if not r:
            raise KeyError
        last = db.execute("SELECT MAX(id) FROM invoice WHERE kind_note IN ('POS','POSR') AND created_by=?", (u.get("username"),)).fetchone()[0]
        done = db.execute("SELECT 1 FROM audit WHERE action='pos.print' AND detail=? LIMIT 1", (str(iid),)).fetchone()
        if r[0] != u.get("username") or iid != last or done:
            raise ErpError(REPRINT)
        res = fn(ctx)
        audit(db, u.get("username"), "pos.print", str(iid))
        db.commit()
        return res
    return w


def _no_summary(fn):
    def w(ctx):
        if blind(ctx.get("user")):
            raise ErpError("Yeh hisaab admin dekhta hai. Aap ke bills F10 (mere bills) mein hain.")
        return fn(ctx)
    return w


def _print_close(fn):
    def w(ctx):
        u = ctx.get("user")
        if not blind(u):
            return fn(ctx)
        db = _db()
        e = db.execute("SELECT * FROM counter_cash WHERE id=? AND kind='close'", (int(ctx["m"].group(1)),)).fetchone()
        if not e:
            raise KeyError
        if e["username"] != u.get("username"):
            raise ErpError("Yeh aap ke counter ki closing nahi hai")
        from .db import local_ts
        ctx["ctype"] = "text/html; charset=utf-8"
        auto = "<script>window.onload=function(){try{window.print()}catch(x){}}</script>" if ((ctx.get("q") or {}).get("print") or [""])[0] == "1" else ""
        h = ("<!doctype html><meta charset='utf-8'><title>Counter closing</title><style>body{font:13px monospace;width:72mm;margin:0 auto}"
             "td{padding:2px 0}.r{text-align:right}h3{text-align:center;margin:6px 0}</style>" + auto +
             "<h3>Counter Closing</h3><table style='width:100%%'><tr><td>Cashier</td><td class='r'>%s</td></tr><tr><td>Date</td><td class='r'>%s %s</td></tr>"
             "<tr><td><b>Cash counted</b></td><td class='r'><b>%s</b></td></tr></table><p style='margin-top:30px;text-align:center'>______________ &nbsp; ______________<br>"
             "Cashier &nbsp;&nbsp;&nbsp;&nbsp;&nbsp; Owner</p>") % (
            e["username"], e["cdate"], (local_ts(e["ts"]) or "")[11:16], "{:,.2f}".format(rs(e["amount"])))
        return h.encode("utf-8")
    return w


def _me(fn):
    def w(ctx):
        r = fn(ctx)
        u = ctx.get("user")
        if isinstance(r, dict) and u:
            try:
                r["cl"] = {"blind": blind(u), "returns": may_return(_db(), u), "full": is_full(u)}
            except Exception:
                pass
        return r
    return w


def api_drawers(ctx):
    if not may_return(_db(), ctx.get("user")):
        raise ErpError(NO_RETURN)
    return drawers(_db())


WRAPS = {("POST", "^/api/pos2/return$"): _pos_return, ("GET", "^/api/pos2/item-return$"): _guard,
         ("POST", "^/api/invoices$"): _guard_inv, ("POST", "^/api/returns/vendor$"): _guard, ("GET", "^/api/returns/from-invoice$"): _guard,
         ("POST", "^/api/pos2/delete$"): _no_ret_delete,
         ("GET", "^/api/pos2/info$"): _info_get, ("GET", "^/api/pos2/cash$"): _cash_get, ("POST", "^/api/pos2/cash$"): _cash_post,
         ("GET", "^/api/pos2/bills$"): _bills_get, ("GET", "^/api/counter/summary$"): _no_summary, ("GET", "^/api/pos/summary$"): _no_summary,
         ("GET", "^/print/pos2-close/(\\d+)$"): _print_close, ("GET", "^/api/me$"): _me,
         ("GET", "^/print/pos2/(\\d+)$"): _print_once, ("GET", "^/print/counter-receipt/(\\d+)$"): _print_once,
         ("POST", "^/api/approvals/(\\d+)/approve$"): _approve_wrap}


def _layer(wrapper, key, fn):
    """One copy of the rule around fn. When a later module wraps the route again, the rule is put outside it once more; the
    inner copy then only passes the call on (a flag in the request), so the rule runs once and has the last word."""
    inner = wrapper(fn)
    flag = "_cl_%s_%s" % key

    def w(ctx):
        if ctx.get(flag):
            return fn(ctx)
        ctx[flag] = True
        try:
            return inner(ctx)
        finally:
            ctx.pop(flag, None)
    w = functools.wraps(fn)(w)
    _G.setdefault("mine", set()).add(id(w))
    if key == ("POST", "^/api/pos2/return$"):
        w.__name__ = "Counter return"                         # the label of the entry waiting for approval
    return w


def _wrap_all(final=False):
    """At install some modules are not loaded yet: the first request puts the rules on the rest and outside any later wrapper."""
    g = _G.get("g")
    if not g or _G.get("all_done"):
        return
    R = g["ROUTES"]
    for key, wrapper in WRAPS.items():
        for i, rt in enumerate(R):
            if isinstance(rt, tuple) and rt[0] == key[0] and hasattr(rt[1], "pattern") and rt[1].pattern == key[1]:
                if id(rt[3]) not in _G.get("mine", ()):
                    R[i] = (rt[0], rt[1], rt[2], _layer(wrapper, key, rt[3])) + tuple(rt[4:])
                break
    if final:
        _G["all_done"] = True


def _menus():
    """The menu of the counter / sale staff / purchaser: no return and no counter summary."""
    try:
        from . import scope as S
    except Exception:
        return
    drop = {("pos", "possum", ""), ("pos", "pos", "return"), ("sal", "doc", "SR"), ("pur", "doc", "PR")}
    for name, j in S.JOBS.items():
        if name in ("cashier", "staff", "purchaser", "store", "sales"):
            j["menu"] = [m for m in j.get("menu", []) if (m[0], m[1], m[2] if len(m) > 2 else "") not in drop]


def _mywork():
    try:
        from . import mywork as M
    except Exception:
        return
    old = getattr(M, "w_close", None)
    if not old or getattr(old, "_v17pv", False):
        return

    def w_close(db, u, P):
        r = old(db, u, P)
        if r and blind(u):
            r = dict(r, amount=None, rows=[dict(x, amount=None, title="Aaj ka counter band karna hai") for x in r.get("rows") or []])
        return r
    w_close._v17pv = True
    M.w_close = w_close
    M.SOURCES = [w_close if f is old else f for f in M.SOURCES]


def install(g):
    if g.get("_v17pv"):
        return
    g["_v17pv"] = True
    _G["g"] = g
    if "_needs_approval" in g and not getattr(g["_needs_approval"], "_v17pv", False):
        g["_needs_approval"] = _na_wrap(g["_needs_approval"])
    g["route"]("GET", "/api/counterlock/drawers", "pos")(api_drawers)
    from .counters import ui_file
    g["route"]("GET", "/ui/(counterlock\\.js)")(ui_file)
    _menus()
    _mywork()
    _wrap_all()
