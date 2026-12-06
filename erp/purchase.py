"""Purchase invoice helpers (v10): item / supplier info for the purchase screens, amount in words,
and the printed purchase invoice laid out like the shop's purchase invoice (A4 landscape)."""
from html import escape as e
from .db import setting, rs, qn
from . import inventory as I

_ONES = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen "
         "Sixteen Seventeen Eighteen Nineteen").split()
_TENS = "- - Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()


def _w999(n):
    out = []
    if n >= 100:
        out += [_ONES[n // 100], "Hundred"]; n %= 100
    if n >= 20:
        out.append(_TENS[n // 10]); n %= 10
    if n:
        out.append(_ONES[n])
    return " ".join(out)


def words(amount):
    """1234.5 -> 'One Thousand Two Hundred Thirty Four and Fifty Paisa Only'."""
    p = int(round(abs(amount) * 100)); r, ps = divmod(p, 100)
    parts = []
    for div, name in ((10 ** 9, "Billion"), (10 ** 6, "Million"), (1000, "Thousand"), (1, "")):
        q, r = divmod(r, div)
        if q: parts.append(_w999(q) + (" " + name if name else ""))
    s = " ".join(parts) or "Zero"
    if ps: s += " and " + _w999(ps) + " Paisa"
    return s + " Only"


def item_info(db, item_id, party_id=None):
    it = I._item(db, int(item_id))
    tp, tpd = I.last_tp(db, it["id"])
    out = {"item_id": it["id"], "stock": qn(I.on_hand(db, it["id"])), "sale_price": rs(it["sale_price"]), "mrp": rs(it["mrp"] or 0),
           "barcode": it["barcode"], "last_tp": rs(tp), "last_date": tpd, "vendor": None}
    lr = db.execute("SELECT l.rate, i.doc_date, i.number, p.name FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id LEFT JOIN party p ON p.id=i.party_id "
                    "WHERE i.doc_type='PI' AND i.status='posted' AND l.item_id=? AND l.qty>0 ORDER BY i.doc_date DESC, i.id DESC, l.id DESC LIMIT 1", (it["id"],)).fetchone()
    if lr: out.update({"last_rate": rs(lr[0]), "last_rate_date": lr[1], "last_rate_no": lr[2], "last_rate_party": lr[3] or ""})   # last cost price of this item, any vendor
    if party_id:
        pid = int(party_id)
        vc = I.vendor_cost(db, pid, it["id"]); b, back = I.vendor_qty(db, pid, it["id"])
        v = {"found": bool(vc), "bought": qn(b), "returned": qn(back)}
        if vc:
            v.update({"cost": rs(vc["rate"]), "date": vc["date"], "number": vc["number"], "cost_price": rs(vc["cost_price"]), "new": vc["new"],
                      "disc_pct": vc["disc_pct"] / 100, "gst_rate": vc["gst_rate"] / 100, "fed_rate": vc["fed_rate"] / 100, "spd_pct": vc["spd_pct"] / 100, "gst_incl": 1 if vc.get("gst_incl") else 0,
                      "gst_mrp": 1 if vc.get("gst_mrp") else 0})
        out["vendor"] = v
    return out


def party_info(db, party_id):
    p = db.execute("SELECT * FROM party WHERE id=?", (int(party_id),)).fetchone()
    if not p: raise I.ErpError("Party not found")
    return {"id": p["id"], "name": p["name"], "ntn": p["ntn"] or "", "credit_days": p["credit_days"] or 0}


def fm(x, d=2):
    """Money with 2 decimals, like the shop's invoice."""
    return f"{x:,.{d}f}"


def fq(x):
    return f"{x:,.3f}".rstrip("0").rstrip(".")


def fp(x):
    return (f"{x:.2f}".rstrip("0").rstrip(".")) if x else "0"


CSS = """@page{size:A4 landscape;margin:7mm}
body{font-family:'Segoe UI',Arial,sans-serif;color:#1b2430;margin:0;font-size:11px}.page{max-width:1140px;margin:12px auto;padding:0 10px}
.hd{display:grid;grid-template-columns:1.15fr 1.6fr 1fr;gap:12px;align-items:start;border-bottom:2px solid #1F3A5F;padding-bottom:6px;margin-bottom:8px}
.co{font-size:19px;font-weight:700;color:#1F3A5F}.sub{color:#5b6877;font-size:10.5px;margin-top:3px}.tt{font-size:17px;font-weight:700;color:#1F3A5F;margin-bottom:4px}
.kv{display:grid;grid-template-columns:auto 1fr;gap:2px 8px}.kv span{color:#5b6877}.kv b{font-weight:600}
table{border-collapse:collapse;width:100%}th{background:#eef1f5;font-size:9.5px;padding:4px 3px;border:1px solid #c9d1db;text-align:center;line-height:1.15}
td{padding:4px 3px;border:1px solid #d8dee6;font-size:10.5px;vertical-align:top}.r{text-align:right}.c{text-align:center}tr.tot td{font-weight:700;background:#f6f8fa}
.up{color:#9B2F2F}.dn{color:#1e8449}.nc{color:#8a96a3}.mut{color:#5b6877;font-size:9px;display:block}
.ft{display:grid;grid-template-columns:1.5fr 1fr 1fr;gap:14px;margin-top:10px;align-items:start}.box h4{margin:0 0 4px;font-size:12px;color:#1F3A5F}
.box tr.big td{font-size:13px;font-weight:700}.words{border:1px solid #d8dee6;padding:6px;margin-bottom:6px}.words span,.rem span{color:#5b6877}
.rem{border:1px solid #d8dee6;padding:6px;min-height:26px}.void{color:#9B2F2F;font-weight:700;font-size:16px;border:2px solid #9B2F2F;display:inline-block;padding:1px 8px;margin:4px 0}
.sig{display:flex;justify-content:space-between;margin-top:36px}.sig div{border-top:1px solid #333;width:28%;text-align:center;padding-top:4px;font-size:11px}
@media print{.noprint{display:none}.page{margin:0 auto;max-width:none}}"""


def _d(s):
    s = s or ""
    return s[8:10] + "-" + s[5:7] + "-" + s[:4] if len(s) >= 10 else s


def print_pi(db, v, auto=False):
    def dd(l):
        return ((f"<span class='mut'>{l['credit_days']} days credit</span>" if v.get("due_parts") and l.get("credit_days") is not None else "")
                + (f"<span class='mut'>Expiry {_d(l['expiry'])}</span>" if l.get("expiry") else ""))
    co = e(setting(db, "company", "My Company")); ad = e(setting(db, "address", "Karachi")); ph = e(setting(db, "phone", ""))
    status = "Void" if v["status"] == "void" else "Posted"
    h = (f"<div class='hd'><div><div class='co'>{co}</div><div class='sub'>{ad}{' &middot; ' + ph if ph else ''}</div></div>"
         f"<div><div class='tt'>Purchase Invoice ({status})</div><div class='kv'><span>Vendor:</span><b>{e(v['party'])}</b>"
         f"<span>Invoice #:</span><b>{e(v['number'])}</b><span>Invoice Date:</span><b>{e(v['date'])}</b><span>NTN #:</span><b>{e(v.get('ntn') or '')}</b></div></div>"
         f"<div class='kv'><span>Vendor Inv. #:</span><b>{e(v.get('vendor_inv') or '')}</b>"
         + (f"<span>Gatepass #:</span><b>{e(v.get('gatepass'))}</b>" if v.get("gatepass") else "")
         + f"<span>Godown:</span><b>{e(v['godown'])}</b>"
         + (f"<span>Credit days:</span><b>{v.get('credit_days') or 0}</b><span>Due date:</span><b>{e(v.get('due_date') or '')}</b></div></div>" if not v.get("due_parts") else
            "<span>Credit days:</span><b>different for each item</b><span>Due date:</span><b>" + " / ".join(e(_d(x["due_date"])) for x in v["due_parts"]) + "</b></div></div>"))
    if v["status"] == "void": h += "<div class='void'>VOID</div>"
    h += ("<table><tr><th>S.No</th><th>Barcode</th><th>Description</th><th>Qty</th><th>Cost<br>Price</th><th>G. Amount</th><th>Disc. (%)</th><th>GST in<br>Cost Price</th><th>GST on<br>Amount</th><th>3rd Schedule<br>GST on M.R.P.</th>"
          "<th>FED (%)</th><th>Spe. Disc. (%)</th><th>Net Amount</th><th>Net TP</th><th>Last TP<br>/ Date</th><th>TP<br>Diff</th><th>Sale<br>Price</th>"
          "<th>Old Sale<br>Price</th><th>M.R.P.</th><th>GP Amount<br>&amp; (%)</th><th>Current<br>Stock</th></tr>")
    t = {"q": 0, "g": 0, "d": 0, "s": 0, "f": 0, "x": 0, "n": 0, "m": 0, "a": 0, "r": 0}
    retail = purch = 0
    for i, l in enumerate(v["lines"], 1):
        bc = db.execute("SELECT barcode FROM item WHERE id=?", (l["item_id"],)).fetchone()
        stock = qn(I.on_hand(db, l["item_id"]))
        ntp = round(l["cost"] / l["qty"], 2) if l["qty"] else 0
        diff = round(ntp - l["last_tp"], 2) if l["last_tp"] else 0
        arrow = "" if not diff else (f"<span class='up'>&#9650;</span> " if diff > 0 else f"<span class='dn'>&#9660;</span> ")
        gp = round(l["sale_price"] - ntp, 2) if l["sale_price"] else 0
        gpp = round(gp * 100 / ntp, 2) if l["sale_price"] and ntp else 0
        if l["sale_price"]:
            retail += l["qty"] * l["sale_price"]; purch += l["cost"]
        t["q"] += l["qty"]; t["g"] += l["gross"]; t["d"] += l["disc"]; t["s"] += l["gst"]; t["f"] += l["fed"]; t["x"] += l["spd"]; t["n"] += l["amount"]
        t["m"] += l.get("gst_in_cost", 0); t["a"] += l.get("gst_on_amt", 0); t["r"] += l.get("gst_on_mrp", 0)

        def pc(a, p):
            return f"{fm(a)} <span class='mut'>({fp(p)}%)</span>" if a or p else ""

        def pd(l):                                    # v13b: Disc % and / or a flat Rs on the item
            fl = l.get("disc_amt") or 0
            if not fl: return pc(l["disc"], l["disc_pct"])
            return f"{fm(l['disc'])} <span class='mut'>({(fp(l['disc_pct']) + '% + ') if l['disc_pct'] else ''}Rs {fm(fl)})</span>"
        on_3 = bool(l.get("gst_mrp"))                 # v12y: 3rd Schedule (GST on the M.R.P.)
        on_m = bool(l.get("gst_incl")) and not on_3   # the basis used is ticked; the others are shown grey for comparison
        if not l["gst_rate"]: gm = ga = g3 = ""
        else:
            used = f"&#10003; {fm(l['gst'])} <span class='mut'>({fp(l['gst_rate'])}%)</span>"
            gm = used if on_m else f"<span class='nc'>{fm(l.get('gst_in_cost', 0))}</span>"
            ga = used if not (on_m or on_3) else f"<span class='nc'>{fm(l.get('gst_on_amt', 0))}</span>"
            g3 = used if on_3 else (f"<span class='nc'>{fm(l.get('gst_on_mrp', 0))}</span>" if l["mrp"] else "-")
        h += (f"<tr><td class='c'>{i}</td><td>{e(bc[0] if bc else '')}</td><td>{e(l['item'])}{dd(l)}</td><td class='r'>{fq(l['qty'])}</td><td class='r'>{fm(l['rate'])}</td>"
              f"<td class='r'>{fm(l['gross'])}</td><td class='r'>{pd(l)}</td><td class='r'>{gm}</td><td class='r'>{ga}</td><td class='r'>{g3}</td>"
              f"<td class='r'>{pc(l['fed'], l['fed_rate'])}</td><td class='r'>{pc(l['spd'], l['spd_pct'])}</td><td class='r'><b>{fm(l['amount'])}</b></td>"
              f"<td class='r'>{arrow}{fm(ntp)}</td><td class='r'>{fm(l['last_tp']) if l['last_tp'] else '-'}<span class='mut'>{e(l['last_date'] or '')}</span></td>"
              f"<td class='r'>{fm(diff) if l['last_tp'] else '-'}</td><td class='r'>{fm(l['sale_price']) if l['sale_price'] else '-'}</td>"
              f"<td class='r'>{fm(l['old_sale']) if l['old_sale'] else '-'}</td><td class='r'>{fm(l['mrp']) if l['mrp'] else '-'}</td>"
              f"<td class='r'>{fm(gp) + ' (' + fp(gpp) + '%)' if l['sale_price'] else '-'}</td><td class='r'>{fq(stock)}</td></tr>")
    h += (f"<tr class='tot'><td></td><td></td><td>Total</td><td class='r'>{fq(round(t['q'], 3))}</td><td></td><td class='r'>{fm(t['g'])}</td><td class='r'>{fm(t['d'])}</td>"
          f"<td class='r'>{fm(t['m'])}</td><td class='r'>{fm(t['a'])}</td><td class='r'>{fm(t['r'])}</td><td class='r'>{fm(t['f'])}</td><td class='r'>{fm(t['x'])}</td><td class='r'>{fm(t['n'])}</td><td colspan='8'></td></tr></table>")
    if v.get("due_parts"):                          # v12i: items with different credit days are paid on different dates
        h += ("<table style='width:62%;margin-top:8px'><tr><th>Payment due</th><th>Items</th><th>Credit days</th><th>Amount</th></tr>"
              + "".join(f"<tr><td>{e(_d(x['due_date']))}</td><td>{e(x['items'])}</td><td class='r'>{'' if x['days'] is None else x['days']}</td><td class='r'>{fm(x['amount'])}</td></tr>"
                        for x in v["due_parts"]) + "</table>")
    gpa = round(retail - purch, 2)
    h += (f"<div class='ft'><div><div class='words'><span>In Words:</span> <b>{e(words(v['total']))}</b></div>"
          f"<div class='rem'><span>Remarks:</span> {e(v.get('narration') or '')}</div>"
          + (f"<div class='rem'><span>Tins / gallons:</span> {e(v['tins_note'])}</div>" if v.get("tins_note") else "") + "</div>"
          f"<div class='box'><h4>Invoice Calculations</h4><table>"
          f"<tr><td>Net Amount Bef. Inv. Disc</td><td class='r'>{fm(v['subtotal'])}</td></tr>"
          f"<tr><td>GST in this bill</td><td class='r'>{fm(t['s'])}</td></tr>"
          f"<tr><td>(Less) Invoice Discount</td><td class='r'>{fm(v['discount']) if v['discount'] else '-'}</td></tr>"
          f"<tr><td>Include in TP</td><td class='r'>{'Yes' if v.get('include_tp') else 'No'}</td></tr>"
          f"<tr><td>Advance Tax{' (' + fp(v.get('adv_tax_rate') or 0) + '%)' if v.get('adv_tax') else ''}</td><td class='r'>{fm(v['adv_tax']) if v.get('adv_tax') else '-'}</td></tr>"
          f"<tr class='big'><td>Net Amount</td><td class='r'>{fm(v['total'])}</td></tr>"
          f"<tr><td>Paid</td><td class='r'>{fm(v['paid'])}</td></tr><tr><td>Balance</td><td class='r'>{fm(v['balance'])}</td></tr></table></div>"
          f"<div class='box'><h4>GP Calculations</h4><table>"
          f"<tr><td>Net Retail Amount</td><td class='r'>{fm(retail)}</td></tr><tr><td>Net Purchase Amount</td><td class='r'>{fm(purch)}</td></tr>"
          f"<tr><td>GP Amount</td><td class='r'>{fm(gpa)}</td></tr><tr class='big'><td>GP %</td><td class='r'>{fp(round(gpa * 100 / purch, 2)) if purch else '0'}%</td></tr></table></div></div>")
    h += "<div class='sig'><div>Prepared by " + e(v.get("by") or "") + "</div><div>Checked by</div><div>Received by</div></div>"
    sc = "<script>window.onload=function(){setTimeout(function(){window.print()},300)}</script>" if auto else ""
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>Purchase Invoice {e(v['number'])}</title><style>{CSS}</style></head><body><div class='page'>"
            f"<p class='noprint'><button onclick='window.print()'>Print / Save as PDF</button></p>{h}</div>{sc}</body></html>").encode()
