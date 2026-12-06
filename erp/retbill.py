"""v13b: a return made from the bill number.
Purchase return: type the purchase invoice number; sale return: type the sale invoice number. The party, the godown and every item
come from that bill with the quantity that can still be returned (sold / bought less what was returned already), so a whole bill
is returned at once; for part of it, lower the quantities. The rate is what the bill really cost / was paid per unit (after its
discounts and taxes). The server checks again that nothing more is returned than was on the bill.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import re
from decimal import Decimal, ROUND_HALF_UP

from .db import ErpError, rs, qn
from . import inventory as I

_G = {}
NUM = re.compile(r"^\s*([A-Za-z]{1,4})?\s*[-/ ]?\s*0*(\d{1,9})\s*$")
WANT = {"PR": "PI", "SR": "SI"}


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def find_bill(db, typ, text):
    t = str(text or "").strip()
    if not t:
        raise ErpError("Type the bill number")
    r = db.execute("SELECT * FROM invoice WHERE doc_type=? AND UPPER(number)=UPPER(?)", (typ, t)).fetchone()
    if not r:
        m = NUM.match(t)
        if m:
            rows = db.execute("SELECT * FROM invoice WHERE doc_type=? AND CAST(SUBSTR(number, INSTR(number, '-') + 1) AS INTEGER)=?", (typ, int(m.group(2)))).fetchall()
            if len(rows) == 1:
                r = rows[0]
    if not r:
        raise ErpError("%s %s not found" % ("Purchase invoice" if typ == "PI" else "Sale invoice", t))
    return r


def from_bill(db, ret, text):
    typ = WANT.get(ret)
    if not typ:
        raise ErpError("Choose purchase return or sale return")
    inv = find_bill(db, typ, text)
    if inv["status"] != "posted":
        raise ErpError(inv["number"] + " is " + (inv["status"] or "not posted") + ": nothing to return")
    by, order = {}, []
    for l in db.execute("SELECT l.*, it.name, it.brand, it.unit, it.weight_kg FROM invoice_line l JOIN item it ON it.id=l.item_id WHERE l.invoice_id=? ORDER BY l.id", (inv["id"],)):
        x = by.get(l["item_id"])
        if not x:
            x = by[l["item_id"]] = {"item_id": l["item_id"], "item": I._label(l), "unit": l["unit"], "q": 0, "val": 0}
            order.append(l["item_id"])
        x["q"] += l["qty"]
        x["val"] += (l["cost"] or l["net"] or 0) if typ == "PI" else (l["net"] or l["amount"] or 0)
    lines = []
    for iid in order:
        x = by[iid]
        back = I._returned(db, inv["id"], iid)
        left = x["q"] - back
        rate = int((Decimal(x["val"]) * 1000 / Decimal(x["q"])).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if x["q"] else 0
        lines.append({"item_id": iid, "item": x["item"], "unit": x["unit"], "sold": qn(x["q"]), "returned": qn(back), "qty": qn(max(left, 0)), "rate": rs(rate)})
    if not any(l["qty"] > 0 for l in lines):
        raise ErpError("Everything on %s has already been returned" % inv["number"])
    p = db.execute("SELECT name FROM party WHERE id=?", (inv["party_id"],)).fetchone() if inv["party_id"] else None
    return {"id": inv["id"], "number": inv["number"], "date": inv["doc_date"], "party_id": inv["party_id"], "party": p[0] if p else "Walk-in customer",
            "godown_id": inv["godown_id"], "total": rs(inv["total"]), "lines": lines}


def api_from(ctx):
    return from_bill(_G["DB"], _q(ctx, "type").upper(), _q(ctx, "number"))


def install(g):
    if g.get("_v13b_retbill"):
        return
    _G["DB"] = g["DB"]
    g["route"]("GET", "/api/returns/from-invoice", "post")(api_from)
    from .counters import ui_file
    g["route"]("GET", "/ui/(retbill\\.js)")(ui_file)
    g["_v13b_retbill"] = True
