"""v17pw: the trial balance in the owner's order (Manesh, 04-11-2026: "owner capital wali aur profit wali figures top pe rakho,
uske baad purchase sale, uske baad partners ka uthaya hua expense, phir neeche bakaya").
1. Capital aur profit: the owner's capital (his investment), the other partners' capital, Capital (the profit up to 31-10-2026)
   and the opening balance equity while it is not zero.
2. Purchase aur sale: cost of goods sold (the purchase cost of the goods sold), the godown stock (bought, not sold yet), sales.
3. Partners ka uthaya hua: every account under the partners' group (3500) on its own line, also when the report shows group
   totals, and drawings.
4. Baqi accounts, by code as before.
Only the order changes, with a heading line before each part: the totals stay the same.
The detailed trial balance (Reports > Trial Balance, by group) gets the same order: the Equity group (the owner's capital first, then
the profit), a group "Purchase aur Sale" (cost of goods sold, godown stock, sales: taken out of their own groups), the partners'
group, then the other groups as before.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import functools
import sys
import traceback

from .db import rs

_G = {}
PARTNERS = "3500"
PARTS = [
    ("CAPITAL AUR PROFIT", ["3102", "3101", "3100", "3300"], ("31",)),
    ("PURCHASE AUR SALE", ["5100", "1410", "4100"], ()),
    ("PARTNERS KA UTHAYA HUA (PERSONAL EXPENSE)", [PARTNERS, "3200"], ("35",)),
]
REST = "BAQI ACCOUNTS"


def _part(code, partners=()):
    code = str(code or "")
    if code in partners:                                 # every account under the partners' group, whatever its code
        return 2
    for i, (_, codes, starts) in enumerate(PARTS):
        if code in codes or any(code.startswith(s) for s in starts):
            return i
    return None


def _rank(i, code):
    codes = PARTS[i][1]
    return (codes.index(code) if code in codes else len(codes), code)


def _head(name):
    return {"code": "", "name": name, "type": "head", "debit": 0, "credit": 0, "head": True}


def _partners(db, to, row):
    """The partners' group line (party accounts rolled into it) -> one line for each partner."""
    g = db.execute("SELECT id FROM account WHERE code=?", (PARTNERS,)).fetchone()
    if not g:
        return [row]
    q = ("SELECT a.code, a.name, a.type, COALESCE(SUM(l.debit),0) d, COALESCE(SUM(l.credit),0) c FROM journal_line l "
         "JOIN journal j ON j.id=l.journal_id JOIN account a ON a.id=l.account_id "
         "WHERE ((a.parent_id=? AND a.party_id IS NOT NULL) OR a.id=?)")
    args = [g[0], g[0]]
    if to:
        q += " AND j.vdate<=?"
        args.append(to)
    out, net_all = [], 0
    for r in db.execute(q + " GROUP BY a.id ORDER BY a.code", args).fetchall():
        net = (r[3] or 0) - (r[4] or 0)
        if not net:
            continue
        net_all += net
        out.append({"code": r[0], "name": r[1], "type": r[2], "debit": rs(net) if net > 0 else 0, "credit": rs(-net) if net < 0 else 0})
    if not out or abs(rs(net_all) - ((row.get("debit") or 0) - (row.get("credit") or 0))) > 0.005:
        return [row]                                     # does not add up to the group: leave the group line as it was
    return out


def order(db, res):
    rows = [r for r in (res.get("rows") or []) if not r.get("head")]
    partners = {x[0] for x in db.execute("SELECT code FROM account WHERE parent_id=(SELECT id FROM account WHERE code=?)", (PARTNERS,))}
    parts, rest = [[] for _ in PARTS], []
    for r in rows:
        i = _part(r.get("code"), partners)
        if i is None:
            rest.append(r)
        elif i == 2 and str(r.get("code")) == PARTNERS:
            parts[i].extend(_partners(db, res.get("as_of"), r))
        else:
            parts[i].append(r)
    out = []
    for i, p in enumerate(parts):
        if p:
            out.append(_head(PARTS[i][0]))
            out.extend(sorted(p, key=lambda r: _rank(i, str(r.get("code")))))
    if out and rest:
        out.append(_head(REST))
    out.extend(rest)
    return dict(res, rows=out, ordered=True)


# ---------------------------------------------------------------- the detailed trial balance (groups)
EQUITY, PS = "3000", ["5100", "1410", "4100"]
CAPITAL_FIRST = ["3102", "3101", "3100", "3300"]


def _tot(g):
    g["debit"] = round(sum(r.get("debit") or 0 for r in g["rows"]), 2)
    g["credit"] = round(sum(r.get("credit") or 0 for r in g["rows"]), 2)
    return g


def cfm_order(res):
    groups, ps = [], []
    for g in res.get("groups") or []:
        if g.get("code") == "PS":
            ps.extend(g.get("rows") or [])
            continue
        rows = list(g.get("rows") or [])
        keep = [r for r in rows if str(r.get("code")) not in PS]
        ps.extend(r for r in rows if str(r.get("code")) in PS)
        g = dict(g, rows=keep)
        if len(keep) != len(rows):
            _tot(g)
        if keep:
            groups.append(g)
    eq = [g for g in groups if str(g.get("code")) == EQUITY]
    pt = [g for g in groups if str(g.get("code")) == PARTNERS]
    rest = [g for g in groups if str(g.get("code")) not in (EQUITY, PARTNERS)]
    for g in eq:
        g["rows"] = sorted(g["rows"], key=lambda r: (CAPITAL_FIRST.index(str(r.get("code"))) if str(r.get("code")) in CAPITAL_FIRST
                                                     else len(CAPITAL_FIRST), str(r.get("code"))))
        g["name"] = "Capital aur Profit (Equity)"
    out = list(eq)
    if ps:
        out.append(_tot({"code": "PS", "name": "Purchase aur Sale", "type": "mixed",
                         "rows": sorted(ps, key=lambda r: PS.index(str(r.get("code"))) if str(r.get("code")) in PS else 9)}))
    for g in pt:
        g["name"] = "Partners ka uthaya hua (personal expense)"
    out.extend(pt)
    out.extend(rest)
    return dict(res, groups=out, ordered=True)


def _cfm_wrap(fn):
    @functools.wraps(fn)
    def detailed_tb(ctx):
        res = fn(ctx)
        try:
            if isinstance(res, dict) and isinstance(res.get("groups"), list):
                res = cfm_order(res)
        except Exception:
            sys.stderr.write("v17pw detailed trial balance order: " + traceback.format_exc())
        return res
    detailed_tb._v17pw = True
    return detailed_tb


def _wrap(fn):
    @functools.wraps(fn)
    def trial_balance(ctx):
        res = fn(ctx)
        try:
            if isinstance(res, dict) and isinstance(res.get("rows"), list):
                res = order(_G["g"]["DB"], res)
        except Exception:
            sys.stderr.write("v17pw trial balance order: " + traceback.format_exc())
        return res
    trial_balance._v17pw = True
    return trial_balance


def install(g):
    if g.get("_v17pw_tb"):
        return
    g["_v17pw_tb"] = True
    _G["g"] = g
    R = g["ROUTES"]
    for i, rt in enumerate(R):
        if (isinstance(rt, tuple) and rt[0] == "GET" and hasattr(rt[1], "pattern") and rt[1].pattern == "^/api/trial-balance$"
                and not getattr(rt[3], "_v17pw", False)):
            R[i] = (rt[0], rt[1], rt[2], _wrap(rt[3])) + tuple(rt[4:])
        elif (isinstance(rt, tuple) and rt[0] == "GET" and hasattr(rt[1], "pattern") and rt[1].pattern == "^/api/cfm/tb$"
                and not getattr(rt[3], "_v17pw", False)):
            R[i] = (rt[0], rt[1], rt[2], _cfm_wrap(rt[3])) + tuple(rt[4:])
