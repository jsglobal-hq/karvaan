"""v18i: mazdoori check - what the godown labour should cost, worked out from the day's work in the ERP.

Manesh, 20-11-2026: "daily jo labour charges derrhe hain uska kese pta chale sahi jarrhe hain ya zyada jarrhe hain koi uska
calculation formula bnao jo daily ka kam erp mein hoga uske hisab se mazdoori bane".

The formula (each day):
  kaam (bori)       = (KG that came into our godowns + KG that went out of them) / 50
      in:  purchase bills (PI) and customers' returns (SR)
      out: sale bills (SI, counter bills too) and returns to vendors (PR)
      not counted: mill direct trips and mill pickups (the goods never touch our godown), atta returned straight to the mill
      (it comes in and goes out the same day), palti / adjustments / cost entries, and oil sold by the KG from the tank (pumped,
      not carried; shown apart as oil KG).
      KG of a line: bags x bag weight; KG items as they are; packets, tins and cartons by the weight in their name (1KG, 500GM,
      16KG, 5LTR ...).
  mazdoori di       = that day's debits to LABHOUR EXP A/C (5703), Daily Wages (5350) and Loading and Unloading (5600)
  Rs per bori       = mazdoori di / kaam
  banni chahiye     = kaam x rate: setting mz_rate (Rs per 50 kg carried once, in or out); until it is set, the period's own
                      average Rs per bori, so a day far above the usual still shows
  farq              = di - banni chahiye
Labour is often paid the next morning or for two days at once, so the week's totals matter more than one day.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import re

from .db import ErpError, rs, setting

LAB_CODES = ("5703", "5350", "5600")
_KG = re.compile(r"(\d+(?:\.\d+)?)\s*(KG|KGS|K\.G|GM|GMS|GRAM|G|LTR|LITRE|LITER|LT|L|ML)\b", re.I)
_OIL = re.compile(r"\b(OIL|OLEIN|CANOLA|SARSO|POD)\b", re.I)


def _today():
    return dt.date.today().isoformat()


def kg_each(it):
    """KG of one unit of this item (0 when it cannot be told)."""
    unit = (it["unit"] or "").lower()
    if unit == "bag":
        return float(it["weight_kg"] or 0)
    if unit == "kg":
        return 1.0
    m = _KG.search(str(it["name"] or ""))
    if not m:
        return 0.0
    n, u = float(m.group(1)), m.group(2).upper()
    if u in ("GM", "GMS", "GRAM", "G", "ML"):
        n = n / 1000
    return n if n <= 60 else 0.0


def rate(db):
    try:
        v = float(setting(db, "mz_rate", "") or 0)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def report(db, frm=None, to=None):
    to = to or _today()
    frm = frm or (dt.date.fromisoformat(to) - dt.timedelta(days=6)).isoformat()
    if frm > to:
        raise ErpError("From date is after the to date")
    items = {r["id"]: r for r in db.execute("SELECT id, name, unit, weight_kg FROM item")}
    days = {}

    def day(d):
        return days.setdefault(d, {"date": d, "in_kg": 0.0, "out_kg": 0.0, "oil_kg": 0.0, "paid": 0.0})

    per = {}
    for r in db.execute("SELECT m.mdate d, m.doc_type t, m.item_id iid, SUM(m.qty) q FROM stock_move m JOIN invoice i ON i.id=m.doc_id "
                        "WHERE m.doc_type IN ('PI','SR','SI','PR') AND m.qty<>0 AND m.mdate>=? AND m.mdate<=? AND i.status='posted' "
                        "AND COALESCE(i.kind_note,'') NOT LIKE 'Trip%' AND COALESCE(i.kind_note,'')<>'MILLPU' "
                        "GROUP BY m.mdate, m.doc_type, m.item_id", (frm, to)):
        k = (r["d"], r["iid"])
        per.setdefault(k, {"PI": 0, "SR": 0, "SI": 0, "PR": 0})[r["t"]] += abs(r["q"]) / 1000
    for (d, iid), q in per.items():
        it = items.get(iid)
        if not it:
            continue
        through = min(q["SR"], q["PR"])                 # returned straight to the mill: in and out the same day, never carried
        qin, qout = q["PI"] + q["SR"] - through, q["SI"] + q["PR"] - through
        kg = kg_each(it)
        x = day(d)
        if (it["unit"] or "").lower() == "kg" and _OIL.search(str(it["name"] or "")):
            x["oil_kg"] += (qin + qout) * kg
            continue
        x["in_kg"] += qin * kg
        x["out_kg"] += qout * kg
    acc = [r[0] for r in db.execute("SELECT id FROM account WHERE code IN (%s)" % ",".join("?" * len(LAB_CODES)), LAB_CODES)]
    if acc:
        for r in db.execute("SELECT j.vdate d, SUM(l.debit-l.credit) v FROM journal j JOIN journal_line l ON l.journal_id=j.id "
                            "WHERE l.account_id IN (%s) AND COALESCE(j.voided,0)=0 AND j.vdate>=? AND j.vdate<=? GROUP BY j.vdate"
                            % ",".join("?" * len(acc)), acc + [frm, to]):
            day(r["d"])["paid"] += rs(r["v"] or 0)
    d0, d1 = dt.date.fromisoformat(frm), dt.date.fromisoformat(to)
    while d0 <= d1:
        day(d0.isoformat())
        d0 += dt.timedelta(days=1)
    rows = sorted(days.values(), key=lambda x: x["date"])
    tb = sum(x["in_kg"] + x["out_kg"] for x in rows) / 50
    tp = sum(x["paid"] for x in rows)
    set_rate = rate(db)
    use = set_rate or (tp / tb if tb else None)
    for x in rows:
        x["bori"] = round((x["in_kg"] + x["out_kg"]) / 50, 1)
        x["per_bori"] = round(x["paid"] / x["bori"], 2) if x["bori"] else None
        x["should"] = round(x["bori"] * use) if use else None
        x["diff"] = round(x["paid"] - x["should"]) if x["should"] is not None else None
        for k in ("in_kg", "out_kg", "oil_kg", "paid"):
            x[k] = round(x[k], 1) if k != "paid" else round(x[k])
    return {"from": frm, "to": to, "rate": set_rate, "rate_used": round(use, 2) if use else None,
            "rate_note": "Aap ka rate" if set_rate else "Average for this period (no rate set)",
            "days": rows, "bori": round(tb, 1), "paid": round(tp), "per_bori": round(tp / tb, 2) if tb else None,
            "should": round(tb * use) if use else None, "diff": round(tp - tb * use) if use else None}


def lines(r, last=7):
    """A short text for the bot."""
    L = ["Kaam %s se %s: *%s bori* (in + out, 50 kg ki bori ke hisab se)" % (r["from"][5:], r["to"][5:], f"{r['bori']:,.0f}"),
         "Mazdoori di: *Rs %s*  |  Rs %s fi bori" % (f"{r['paid']:,.0f}", f"{r['per_bori']:,.2f}" if r["per_bori"] else "-")]
    if r["rate_used"]:
        L.append("Should be (%s Rs %s): Rs %s  |  difference: Rs %s" % (r["rate_note"].lower(), f"{r['rate_used']:,.2f}",
                                                                   f"{r['should']:,.0f}", f"{r['diff']:+,.0f}"))
    L.append("")
    for x in r["days"][-last:]:
        L.append("%s: %s bori, di Rs %s%s%s" % (x["date"][8:] + "-" + x["date"][5:7], f"{x['bori']:,.0f}", f"{x['paid']:,.0f}",
                                               (", Rs %s/bori" % f"{x['per_bori']:,.1f}") if x["per_bori"] else "",
                                               (", farq %s" % f"{x['diff']:+,.0f}") if x["diff"] else ""))
    return L


def api(ctx):
    from urllib.parse import parse_qs  # noqa: F401  (the query is already parsed in ctx)
    q = ctx.get("q") or {}
    g = lambda k: (q.get(k) or [None])[0]
    return report(_G["DB"], g("from"), g("to"))


_G = {}


def install(g):
    _G["DB"] = g["DB"]
    g["route"]("GET", r"/api/mazdoori", "reports")(api)
