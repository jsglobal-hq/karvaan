"""v13b: every user sees and can use only his own work.
Each role is a job: the screens of that job are its menu, and the server answers only the requests of that job (reading too).
A user with several roles gets the work of each of them. The owner, admin, manager and accountant do all the work, as before.
The menu and the requests use the same list (JOBS below), so what a user cannot see he cannot open or read either.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import json
import re
import sys

from .db import ErpError
from . import auth

_G = {}
SEP = "+"
WIDE = {"owner", "admin", "manager", "accountant"}             # all the work: no job limits
NOT_YOURS = "This is not part of your work. Ask the admin if you need it."

# ---------------------------------------------------------------- the jobs
ITEMS = [r"/api/items", r"/api/items/by-code", r"/api/items/\d+/barcodes", r"/api/godowns", r"/api/companies"]
ORDERS = [r"/api/orders", r"/api/orders/stock", r"/api/orders/\d+", r"/print/order/\d+", r"/api/loading", r"/api/loading/\d+"]
COMMON_GET = [r"/api/me", r"/api/roles", r"/api/items-version", r"/api/live", r"/api/drafts", r"/api/backdate/conf", r"/api/oil/conf",
              r"/api/approvals", r"/api/approvals/count", r"/api/approvals/\d+",          # his own entries (the routes check it)
              r"/api/work", r"/api/work/summary", r"/api/notices",
              r"/api/parties", r"/api/accounts", r"/api/find"]                            # trimmed to his job below
COMMON_POST = [r"/api/logout", r"/api/logout-all", r"/api/password/change", r"/api/users/[^/]+/password", r"/api/presence",
               r"/api/work/dismiss", r"/api/notices/read", r"/api/notices/\d+/done", r"/api/approvals/\d+/(cancel|reject)",
               r"/api/drafts", r"/api/drafts/delete"]
ALL = "*"
SOFT_GET = {"/api/ratings": {"grades": [], "rows": [], "count": 0}}   # read by every screen in the background: an empty answer, not an error


def _m(g, s, a="", force=0):
    """a menu line: group, screen, its argument; force = show it even though the role has no permission of its own for it."""
    return [g, s, a, force]


JOBS = {
    "sales": {                                   # order taker
        "home": "orders",
        "menu": [_m("work", "mywork"), _m("sal", "orders"), _m("sal", "orders", "new"), _m("sal", "loading", "", 1)],
        "perms": ["order"],
        "get": ORDERS + ITEMS + [r"/api/ratings", r"/api/ratings/\d+", r"/api/sale/item-days", r"/print/chalan/\d+"],
        "post": [r"/api/loading/\d+/cancel"],          # a chalan of his order that cannot be loaded (with the reason)
        "parties": ["customer"], "accounts": "none", "find": ["order"],
    },
    "store": {                                   # godown incharge
        "home": "receive",
        "menu": [_m("work", "mywork"), _m("stk", "receive"), _m("stk", "loading"), _m("stk", "stock"), _m("stk", "transfer"),
                 _m("stk", "count"), _m("stk", "barcodes"), _m("stk", "bcchange"), _m("stk", "expiry"), _m("stk", "oilstock"), _m("stk", "tins")],
        "perms": ["grn", "stock", "load", "barcode"],
        "get": ITEMS + [r"/api/recv", r"/api/recv/\d+", r"/print/recv/\d+", r"/api/loading", r"/api/loading/\d+", r"/print/chalan/\d+",
                        r"/api/po", r"/api/po/\d+", r"/api/grns", r"/api/grns/\d+", r"/print/grn/\d+",
                        r"/api/stock", r"/api/stock/ledger", r"/api/expiry", r"/api/oil/stock", r"/api/oil/tins", r"/api/oil/tin-entries",
                        r"/api/ratings", r"/api/ratings/\d+"],
        "post": [r"/api/loading/\d+/cancel"],
        "parties": ["supplier", "customer"], "hide": ["balance", "credit_limit", "credit_days", "lock_credit"], "accounts": "none", "find": [],
        "money": False,                          # the stock report without costs and values
    },
    "purchaser": {
        "home": "mywork",
        "menu": [_m("work", "mywork"), _m("sup", "myentries"),
                 _m("pur", "doc", "PI"), _m("pur", "receive"), _m("pur", "cf_purchases"), _m("pur", "pricepi"), _m("pur", "gatepass"), _m("pur", "tinentry"),
                 _m("pur", "doc", "PR"), _m("pur", "parties", "supplier"), _m("pur", "po"), _m("pur", "polist"), _m("pur", "ordersheet"),
                 _m("pur", "expiry"), _m("pur", "polist", "receive"), _m("pur", "purrep", "purchase"), _m("pur", "tpana"), _m("pur", "inquiry"),
                 _m("pur", "items", "Goods"), _m("pur", "companies"), _m("pur", "sledger", "Goods"),
                 _m("stk", "stock"), _m("stk", "countchk"), _m("stk", "barcodes"), _m("stk", "bcchange")],
        "perms": ["purchase"],
        "get": ITEMS + [r"/api/invoices", r"/api/invoices/\d+", r"/print/invoice/\d+", r"/api/cfm/invoices", r"/api/cfm/invoice-lines",
                        r"/api/grns", r"/api/grns/\d+", r"/print/grn/\d+", r"/api/po", r"/api/po/\d+", r"/print/po/\d+",
                        r"/api/recv", r"/api/recv/\d+", r"/print/recv/\d+", r"/api/stock", r"/api/stock/ledger",
                        r"/api/purchase/(item-info|party-info|item-days|tp)", r"/api/purchase-report", r"/api/expiry", r"/api/ordersheet",
                        r"/api/gatepass", r"/api/gatepass/check", r"/api/fares", r"/api/fares/trip", r"/api/rates/history",
                        r"/api/count/sheets", r"/api/count/sheet/\d+", r"/api/count/report", r"/print/count/\d+",
                        r"/api/oil/stock", r"/api/oil/tins", r"/api/oil/tin-entries", r"/api/returns/from-invoice"],
        "post": ["PURCHASER_OK"],                # the purchaser's own list (ext11): P.O., GRN, purchase invoice / return, items, vendors
        "parties": ["supplier", "transporter"], "accounts": "cash", "inv": ["PI", "PR"], "find": ["invoice"],
    },
    "accounts": {                                # accounts department: vouchers, ledgers, accounting reports
        "home": "cashbook",
        "menu": [_m("dash", "dash"), _m("work", "mywork"), _m("sup", "myentries"), _m("sup", "deleted"), _m("cash", "cashbook"),
                 _m("jv", "voucher", "journal"), _m("jv", "daybook", "JV"),
                 _m("acc", "ledger", "head"), _m("acc", "ledger", "party"), _m("acc", "parties"), _m("acc", "coa"), _m("acc", "voucher", "receipt"), _m("acc", "pdc"),
                 _m("pur", "aging", "supplier"), _m("sal", "aging", "customer"),
                 _m("trans", "freight"), _m("trans", "fares"), _m("trans", "tsummary", "pay"), _m("trans", "tsummary"), _m("trans", "parties", "transporter"),
                 _m("trans", "ledger", "party"),
                 _m("pay", "staff"), _m("pay", "salsheet"), _m("pay", "saladv"), _m("pay", "staffst"), _m("pay", "wages"), _m("pay", "wagesetup"), _m("pay", "wagerep"),
                 _m("rep", "invlist", "PI"), _m("rep", "invlist", "SI"), _m("rep", "sbi"), _m("rep", "tb"), _m("rep", "pl"), _m("rep", "bs"),
                 _m("rep", "aging", "transporter"), _m("rep", "daybook"), _m("rep", "ledger")],
        "perms": [],
        "get": [ALL],
        "get_no": [r"/api/counter/.*", r"/api/pos/.*", r"/api/pos2/(?!cash-report|counter-balance|udhaar).*", r"/print/(receipt|counter-receipt|pos2[^/]*)/.*", r"/api/orders.*",
                   r"/api/loading.*", r"/api/recv.*", r"/print/recv/.*", r"/api/count/.*", r"/print/count/.*", r"/api/stock(/.*)?",
                   r"/api/oil/(stock|tins|tin-entries)", r"/api/po(/.*)?", r"/print/po/.*", r"/api/grns.*", r"/print/grn/.*",
                   r"/api/purchase/.*", r"/api/purchase-report", r"/api/ordersheet", r"/api/expiry", r"/api/items/.+"],
        "post": [ALL],                           # the accounts ID's own limits (ext11) still apply: no purchase, sale, stock or counter entries
    },
    "cashier": {
        "home": "pos",
        "menu": [_m("work", "mywork"), _m("pos", "pos"), _m("pos", "possum"), _m("pos", "posbills"), _m("pos", "pos", "return")],
        "perms": ["pos"],
        "get": [r"/print/rates", r"/print/counter-rates", r"/api/ratings", r"/api/ratings/\d+"],
        "post": [],
        "parties": [], "accounts": "none", "find": [],
    },
    "staff": {                                   # sale counter staff: sale bills, chalans, orders and the POS
        "home": "mywork",
        "menu": [_m("work", "mywork"), _m("sup", "myentries"),
                 _m("sal", "doc", "SI"), _m("sal", "cf_sales"), _m("sal", "doc", "MS"), _m("sal", "doc", "DC"), _m("sal", "chlist"),
                 _m("sal", "orders"), _m("sal", "orders", "new"), _m("sal", "items", "all"), _m("sal", "doc", "SR"), _m("sal", "ratings"), _m("sal", "expiry"),
                 _m("pos", "pos"), _m("pos", "possum"), _m("pos", "posbills"), _m("pos", "pos", "return")],
        "perms": ["pos", "order"],
        "get": ORDERS + ITEMS + [r"/api/invoices", r"/api/invoices/\d+", r"/print/invoice/\d+", r"/api/cfm/invoices", r"/api/cfm/invoice-lines",
                                 r"/api/chalans", r"/api/chalans/\d+", r"/print/chalan/\d+", r"/api/sale/item-days", r"/api/ratings", r"/api/ratings/\d+",
                                 r"/api/expiry", r"/api/purchase/item-info", r"/api/bills/open", r"/api/stock", r"/print/rates", r"/print/counter-rates",
                                 r"/api/returns/from-invoice"],
        "post": [r"/api/invoices", r"/api/chalans"],
        "parties": ["customer"], "accounts": "cash", "inv": ["SI", "MS", "SR"], "find": ["invoice", "chalan", "order"],
    },
    "viewer": {                                  # sees the reports only
        "home": "dash",
        "menu": [_m("dash", "dash"), _m("work", "mywork"), _m("cash", "cashbook"), _m("acc", "ledger", "head"), _m("acc", "ledger", "party"),
                 _m("stk", "stock"), _m("rep", "stock"), _m("rep", "invlist", "PI"), _m("rep", "purrep", "sale"),
                 _m("rep", "invlist", "SI"), _m("rep", "sbi"), _m("rep", "tb"), _m("rep", "pl"), _m("rep", "bs"), _m("rep", "aging", "transporter"),
                 _m("rep", "daybook"), _m("rep", "ledger"), _m("rep", "unpurchased"), _m("rep", "ratings")],
        "perms": [],
        "get": [ALL],
        "post": [],
    },
    "approver": {                                # final approval: approves, and reads everything to check the entries
        "home": "mywork",
        "menu": [_m("dash", "dash"), _m("work", "mywork"), _m("sup", "approvals", "pending"), _m("sup", "deleted"), _m("stk", "countchk"),
                 _m("cash", "cashbook"), _m("acc", "ledger", "head"), _m("acc", "ledger", "party"), _m("stk", "stock"),
                 _m("rep", "stock"), _m("rep", "invlist", "PI"), _m("rep", "purrep", "sale"), _m("rep", "invlist", "SI"), _m("rep", "sbi"),
                 _m("rep", "tb"), _m("rep", "pl"), _m("rep", "bs"), _m("rep", "aging", "transporter"), _m("rep", "daybook"), _m("rep", "ledger"),
                 _m("rep", "unpurchased"), _m("rep", "ratings")],
        "perms": ["approve"],
        "get": [ALL],
        "post": [],
    },
}
COMMON_SCREENS = ["mywork", "myentries", "notices"]
ARG_STRICT = ["doc", "voucher", "purrep"]        # here the argument is the kind of entry / report: it must be one of his own


# ---------------------------------------------------------------- whose job
def jobs_of(role):
    """The jobs of a role, or None when the role does all the work (owner, admin, manager, accountant, or a role without a job list)."""
    ps = [p for p in str(role or "").split(SEP) if p]
    if not ps or any(p in WIDE or p not in JOBS for p in ps):
        return None
    return [JOBS[p] for p in ps]


def _rx(p):
    if p == "PURCHASER_OK":
        try:
            from . import ext11 as X
            return list(X.PURCHASER_OK)
        except Exception:
            return []
    return [p]


def _any(pats, path):
    for p in pats:
        for q in _rx(p):
            if q == ALL or re.fullmatch(q, path):
                return True
    return False


def allowed(js, method, path, perm):
    if _any(COMMON_GET if method == "GET" else COMMON_POST, path):
        return True
    for j in js:
        if perm and perm in j.get("perms", ()):
            return True
        if _any(j.get("get" if method == "GET" else "post", ()), path) and not _any(j.get(method.lower() + "_no", ()), path):
            return True
    return False


def scope_for(role):
    """What the screen needs to draw his menu (None: the whole menu, as before)."""
    js = jobs_of(role)
    if js is None:
        return None
    menu, seen = [], set()
    for j in js:
        for m in j["menu"]:
            k = tuple(m[:3])
            if k not in seen:
                seen.add(k)
                menu.append(m)
    ps = [p for p in str(role).split(SEP) if p]
    return {"jobs": ps, "menu": menu, "home": js[0]["home"], "common": COMMON_SCREENS, "strict": ARG_STRICT, "money": not no_money(js)}


# ---------------------------------------------------------------- trimming what he reads
def _union(js, k):
    """What his jobs together may read of this kind; None = no limit (a job that reads everything and has no list of its own)."""
    out = set()
    for j in js:
        v = j.get(k)
        if v is None:
            if ALL in j.get("get", ()):
                return None
            continue
        out |= set(v)
    return out


def _hidden(js):
    """Fields hidden only when every job of his hides them."""
    h = None
    for j in js:
        s = set(j.get("hide", ()))
        h = s if h is None else (h & s)
    return h or set()


MONEY = ("avg_cost", "value", "last_rate", "last_tp", "last_vendor", "total_value", "ledger_value", "difference")


def no_money(js):
    return all(j.get("money", True) is False for j in js)


def _accounts_mode(js):
    order = {"none": 0, "cash": 1, "all": 2}
    return max((j.get("accounts", "all") for j in js), key=lambda m: order.get(m, 2))


def _is_cash(a):
    code = str(a.get("code") or "")
    return not a.get("is_group") and a.get("type") == "asset" and (code == "1100" or re.fullmatch(r"12\d\d", code) is not None)


def _inv_type(iid):
    r = _G["DB"].execute("SELECT doc_type FROM invoice WHERE id=?", (int(iid),)).fetchone()
    return r[0] if r else None


def shape(js, method, path, ctx, res):
    if method != "GET":
        return res
    if path == "/api/parties" and isinstance(res, list):
        kinds, hide = _union(js, "parties"), _hidden(js)
        out = []
        for p in res:
            if kinds is not None and p.get("kind") not in kinds:
                continue
            if hide and isinstance(p, dict):
                p = {k: v for k, v in p.items() if k not in hide}
            out.append(p)
        return out
    if path == "/api/stock" and isinstance(res, dict) and no_money(js):
        res = {k: (None if k in MONEY else v) for k, v in res.items()}
        res["rows"] = [{k: (None if k in MONEY else v) for k, v in r.items()} if isinstance(r, dict) else r for r in res.get("rows") or []]
        res["no_money"] = True
        return res
    if path == "/api/accounts" and isinstance(res, list):
        m = _accounts_mode(js)
        return res if m == "all" else [a for a in res if m == "cash" and isinstance(a, dict) and _is_cash(a)]
    types = _union(js, "inv")
    if types is not None and path in ("/api/invoices", "/api/cfm/invoices", "/api/cfm/invoice-lines"):
        def ok(r):
            if not isinstance(r, dict):
                return True
            t = r.get("doc_type", r.get("type"))
            return t is None or t in types
        if isinstance(res, list):
            return [r for r in res if ok(r)]
        if isinstance(res, dict):
            for k, v in list(res.items()):
                if isinstance(v, list):
                    res[k] = [r for r in v if ok(r)]
            return res
    if path == "/api/find" and isinstance(res, list):
        kinds = _union(js, "find")
        out = []
        for r in res:
            if kinds is not None and r.get("kind") not in kinds:
                continue
            if r.get("kind") == "invoice" and types is not None and _inv_type(r.get("id")) not in types:
                continue
            out.append(r)
        return out
    return res


def precheck(js, method, path, ctx):
    """Checks before the request runs: a bill of another kind."""
    types = _union(js, "inv")
    if types is None:
        return
    if method == "GET" and path == "/api/returns/from-invoice":       # a return from a bill of his own kind only
        want = {"PR": "PI", "SR": "SI"}.get(str(((ctx.get("q") or {}).get("type") or [""])[0]).upper())
        if want not in types:
            raise ErpError(NOT_YOURS)
    m = re.fullmatch(r"/api/invoices/(\d+)|/print/invoice/(\d+)", path) if method == "GET" else None
    if m and _inv_type(m.group(1) or m.group(2)) not in types:
        raise ErpError(NOT_YOURS)
    if method == "POST" and path == "/api/invoices":
        t = str((ctx.get("body") or {}).get("type") or "")
        if t not in types:
            raise ErpError(NOT_YOURS)


# ---------------------------------------------------------------- the wrap on every request
def _wrap(method, perm, fn):
    def w(ctx):
        u = ctx.get("user")
        if not u or ctx.get("approving"):
            return fn(ctx)
        js = jobs_of(u.get("role"))
        if js is None:
            return fn(ctx)
        path = ctx["m"].string
        if not allowed(js, method, path, perm):
            if method == "GET" and path in SOFT_GET:
                return json.loads(json.dumps(SOFT_GET[path]))
            sys.stderr.write("SCOPE-BLOCK %s %s %s\n" % (u.get("role"), method, path))
            raise ErpError(NOT_YOURS)
        precheck(js, method, path, ctx)
        return shape(js, method, path, ctx, fn(ctx))
    for a in dir(fn):
        if a.startswith("_v1"):
            try:
                setattr(w, a, getattr(fn, a))
            except Exception:
                pass
    w.__name__ = getattr(fn, "__name__", "route")
    w._v13b = True
    return w


def _me_wrap(fn):
    def me(ctx):
        r = fn(ctx)
        if isinstance(r, dict) and ctx.get("user"):
            r["scope"] = scope_for(ctx["user"].get("role"))
        return r
    me._v13b_me = True
    return me


COUNT_READ = ("^/api/count/sheets$", "^/api/count/sheet/(\\d+)$", "^/print/count/(\\d+)$")


def _count_read(fn):
    """The final approval checks the stock counts (the manager does not approve any more): he may read the count sheets.
    Counting itself stays with the stock permission."""
    def w(ctx):
        u = ctx.get("user")
        if not (auth.can(u, "stock") or auth.can(u, "approve")):
            raise ErpError("You do not have permission for this")
        return fn(ctx)
    w.__name__ = getattr(fn, "__name__", "route")
    return w


def install(g):
    if g.get("_v13b_scope"):
        return
    _G["DB"] = g["DB"]
    R = g["ROUTES"]
    for i, rt in enumerate(R):
        if not (isinstance(rt, tuple) and hasattr(rt[1], "pattern")) or not rt[2] or getattr(rt[3], "_v13b", False):
            continue
        fn, perm = rt[3], rt[2]
        if rt[0] == "GET" and rt[1].pattern == "^/api/me$" and not getattr(fn, "_v13b_me", False):
            fn = _me_wrap(fn)
        if rt[0] == "GET" and rt[1].pattern in COUNT_READ and perm == "stock":
            fn, perm = _count_read(fn), "any"                # the route lets the approver in; his job check still uses "stock"
        R[i] = (rt[0], rt[1], perm, _wrap(rt[0], rt[2], fn)) + tuple(rt[4:])
    g["_v13b_scope"] = True
