"""v18v: the auto order sheet / My work "Items running out: order now" only for goods that sold in the last 7 days.

Manesh, 26-11-2026 ("Dono krdo"): retail was closed around 20 Nov; the sheet works from the sale of the last 4 weeks, so ~490 retail
items that have not sold since then still came as "Out of stock / Order now" (Rs 1.4 crore of orders) and filled My work.
- An item with a sale in the last 4 weeks but none in the last 7 days goes out of Order now / Order this week (status
  "not sold for 7 days"; it still shows with "show all").
- Main goods (atta, maida, fine, suji, cheeni, ghee, oil, chawal, daal: the daily count's list) stay as before: a main item out of
  stock for a week must still be ordered. An item at its reorder level (set by hand) stays too.
- Setting order_7d=0 brings back the old sheet.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import sys

from .db import setting

_G = {}


def _f(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def _main(db, name):
    try:
        from . import stockcount as SC
        return SC.is_main(name, db) if hasattr(SC, "is_main") else False
    except Exception:
        return False


def trim(db, out, show_all=False):
    if str(setting(db, "order_7d", "1") or "1").strip() == "0":
        return out
    n = 0
    for g in out.get("groups") or []:
        keep = []
        for l in g["lines"]:
            w = l.get("weeks") or []
            if (l.get("rank", 3) < 3 and l.get("status") != "At reorder level" and w and _f(w[-1]) <= 0
                    and any(_f(x) > 0 for x in w) and not _main(db, l.get("item"))):
                l["status"], l["rank"] = "not sold for 7 days", 3
                n += 1
                if not show_all:
                    continue
            keep.append(l)
        g["lines"] = keep
        g["need"] = sum(1 for l in keep if l["rank"] < 3)
        g["amount"] = round(sum(_f(l.get("amount")) for l in keep if l["rank"] < 3), 2)
    out["groups"] = [g for g in out.get("groups") or [] if g["lines"]]
    out["groups"].sort(key=lambda g: (g["vendor_id"] is None, -g["need"], g["vendor"]))
    lines = [l for g in out["groups"] for l in g["lines"]]
    out["count"] = {"out": sum(1 for l in lines if l["rank"] == 0), "now": sum(1 for l in lines if l["rank"] == 1),
                    "week": sum(1 for l in lines if l["rank"] == 2)}
    out["not_sold_7d"] = n
    return out


def _wrap(orig):
    def order_sheet(db, lead_days=None, cover_weeks=None, show_all=False, today=None):
        out = orig(db, lead_days, cover_weeks, show_all, today)
        try:
            return trim(db, out, show_all)
        except Exception as e:
            sys.stderr.write("v18v order sheet 7-day trim failed: %r\n" % (e,))
            return out
    order_sheet._v18v = True
    return order_sheet


def install(g):
    if g.get("_v18v_ordernow"):
        return
    g["_v18v_ordernow"] = True
    from . import stockplan as SP
    if not getattr(SP.order_sheet, "_v18v", False):
        SP.order_sheet = _wrap(SP.order_sheet)
