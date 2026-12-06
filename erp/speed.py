"""v11d: speed for a big product list (10,000+ items).
- Dashboard and Stock screens: the stock of every item was worked out with one database query per item; with 10,634 items
  that took about 15 seconds on the server, so the dashboard stayed blank. Now one query for all items gives exactly the
  same report (same rows, same order, same totals).
- Supervision audit, look-alike names: names that differ only in their numbers (LUX SOAP 100GM / LUX SOAP 150GM,
  GADI NO 1 / GADI NO 2) are different products, not look-alikes; the check is also much faster."""
import difflib
import re
import types
from . import inventory as I
from .acct import _date
from .db import rs, qn
from decimal import Decimal, ROUND_HALF_UP

_ORIG = {}


def stock_summary(db, as_of=None, godown_id=None, category=None):
    as_of = _date(as_of) if as_of else None
    gs = [dict(r) for r in db.execute("SELECT id,name FROM godown WHERE active=1 ORDER BY id")]
    per_all = {}
    q = "SELECT item_id, godown_id, SUM(qty), SUM(value) FROM stock_move" + (" WHERE mdate<=?" if as_of else "") + " GROUP BY item_id, godown_id"
    for iid, gid, sq, sv in db.execute(q, (as_of,) if as_of else ()):
        per_all.setdefault(iid, {})[gid] = (sq or 0, sv or 0)
    lastp = {}                                       # v12b: each item's last purchase bill line (one query for all items)
    q2 = ("SELECT l.item_id, l.rate, l.cost, l.net, l.qty, i.doc_date, p.name FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
          "LEFT JOIN party p ON p.id=i.party_id WHERE i.doc_type='PI' AND i.status='posted' AND l.qty>0" + (" AND i.doc_date<=?" if as_of else "") +
          " ORDER BY i.doc_date DESC, i.id DESC, l.id DESC")
    for r2 in db.execute(q2, (as_of,) if as_of else ()):
        if r2[0] not in lastp: lastp[r2[0]] = r2
    gsel = int(godown_id) if godown_id else None
    rows, tv = [], 0
    for it in db.execute("SELECT * FROM item WHERE active=1" + (" AND category=?" if category else "") + " ORDER BY name, brand, weight_kg",
                         (category,) if category else ()).fetchall():
        per = per_all.get(it["id"])
        if not per:
            continue
        if gsel:
            per = {k: v for k, v in per.items() if k == gsel}
        qty = sum(v[0] for v in per.values()); val = sum(v[1] for v in per.values())
        if qty == 0 and val == 0:
            continue
        tv += val; lp = lastp.get(it["id"])
        rows.append({"item_id": it["id"], "item": I._label(it), "category": it["category"], "unit": it["unit"], "qty": qn(qty),
                     "avg_cost": rs(val * 1000 // qty) if qty else 0, "value": rs(val),
                     "godowns": {g["name"]: qn(per.get(g["id"], (0, 0))[0]) for g in gs}, "low": bool(it["reorder_level"] and qty <= it["reorder_level"]),
                     "sale_price": rs(it["sale_price"]), "last_rate": rs(lp[1]) if lp else 0,
                     "last_tp": rs(int((Decimal(lp[2] or lp[3]) * 1000 / Decimal(lp[4])).quantize(Decimal("1"), rounding=ROUND_HALF_UP))) if lp else 0,
                     "last_date": lp[5] if lp else "", "last_vendor": (lp[6] or "") if lp else ""})
    led = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id JOIN account a ON a.id=l.account_id "
                     "WHERE a.code='1410'" + (" AND j.vdate<=?" if as_of else ""), (as_of,) if as_of else ()).fetchone()[0]
    return {"as_of": as_of, "godowns": [g["name"] for g in gs], "rows": rows, "total_value": rs(tv), "ledger_value": rs(led), "difference": rs(led - tv)}


_NUM = re.compile(r"\d+")


class _Matcher:
    """Same answer as difflib.SequenceMatcher(None, a, b).ratio() for the '> 0.92' test of the audit, but names whose numbers
    differ are never look-alikes, and the quick upper bounds skip the slow full comparison for names that are far apart."""

    def __init__(self, isjunk=None, a="", b=""):
        self.a, self.b = a, b

    def ratio(self):
        a, b = self.a, self.b
        if _NUM.findall(a) != _NUM.findall(b):
            return 0.0
        m = difflib.SequenceMatcher(None, a, b)
        if m.real_quick_ratio() <= 0.92 or m.quick_ratio() <= 0.92:
            return 0.0
        return m.ratio()


FAST_DIFFLIB = types.ModuleType("difflib_v11d")
FAST_DIFFLIB.__dict__.update({k: v for k, v in difflib.__dict__.items() if not k.startswith("__")})
FAST_DIFFLIB.SequenceMatcher = _Matcher


def install(g=None):
    if getattr(I, "_v11d_speed", False):
        return
    _ORIG["stock_summary"] = getattr(I, "stock_summary", None)
    I.stock_summary = stock_summary
    try:
        from . import smartaudit as SA
        if getattr(SA, "difflib", None) is difflib:
            SA.difflib = FAST_DIFFLIB
    except Exception:
        pass
    I._v11d_speed = True
