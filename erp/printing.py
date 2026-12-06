"""Printable pages (A4). Browser print dialog: choose a printer, or 'Save as PDF'."""
from html import escape as e
from .db import setting, rs
from . import inventory as I

CSS = """body{font-family:'Segoe UI',Arial,sans-serif;color:#1b2430;margin:0;font-size:13px}.page{max-width:820px;margin:18px auto;padding:0 16px}
.top{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px solid #1F3A5F;padding-bottom:8px;margin-bottom:10px}
.co{font-size:20px;font-weight:700;color:#1F3A5F}.sub{color:#5b6877;font-size:12px}.doc{text-align:right}.doc b{font-size:16px;color:#1F3A5F;display:block}
table{border-collapse:collapse;width:100%;margin:8px 0}th{background:#eef1f5;text-align:left;font-size:11px;padding:5px;border:1px solid #d8dee6}
td{padding:5px;border:1px solid #d8dee6}.r{text-align:right}tr.tot td{font-weight:700;background:#f6f8fa}
.meta{display:grid;grid-template-columns:1fr 1fr;gap:4px 16px;margin:6px 0}.meta div span{color:#5b6877}
.sig{display:flex;justify-content:space-between;margin-top:56px}.sig div{border-top:1px solid #333;width:30%;text-align:center;padding-top:4px;font-size:12px}
.void{color:#9B2F2F;font-weight:700;font-size:18px;border:2px solid #9B2F2F;display:inline-block;padding:2px 10px;margin:6px 0}
.terms{white-space:pre-wrap;border:1px solid #d8dee6;padding:8px;margin-top:6px}
@media print{.noprint{display:none}.page{margin:0 auto}}"""

def fm(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".") if isinstance(x, float) else f"{x:,}"

def _head(db, title, number, date):
    co = e(setting(db, "company", "My Company")); ad = e(setting(db, "address", "Karachi")); ph = e(setting(db, "phone", ""))
    return (f"<div class='top'><div><div class='co'>{co}</div><div class='sub'>{ad}{' &middot; ' + ph if ph else ''}</div></div>"
            f"<div class='doc'><b>{e(title)}</b>{e(number)}<br>Date {e(date)}</div></div>")

def page(body, auto):
    sc = "<script>window.onload=function(){setTimeout(function(){window.print()},300)}</script>" if auto else ""
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>Print</title><style>{CSS}</style><script src='/ui/i18n.js?v=2'></script></head><body><div class='page'>"
            f"<p class='noprint'><button onclick='window.print()'>Print / Save as PDF</button></p>{body}</div>{sc}</body></html>").encode()

def disc_text(l):
    """v13b: the discount on an item line: 'Rs 150 (5% + Rs 50)'."""
    d, p, f = l.get("disc") or 0, l.get("disc_pct") or 0, l.get("disc_amt") or 0
    if not d: return ""
    parts = ([f"{p:g}%"] if p else []) + ([f"Rs {fm(f)}"] if f else [])
    return fm(d) + (f" <span style='color:#5b6877'>({' + '.join(parts)})</span>" if parts and (p or f != d) else "")

def _lines_table(lines, with_amount=True, with_rate=True, with_days=False):
    with_disc = with_amount and any((l.get("disc") or 0) for l in lines)      # v13b: discount on the items
    h = ("<table><tr><th>#</th><th>Item</th><th class='r'>Bags / qty</th><th class='r'>Weight kg</th>" + ("<th class='r'>Rate</th>" if with_rate else "")
         + ("<th class='r'>Credit days</th>" if with_days else "") + ("<th class='r'>Discount</th>" if with_disc else "") + ("<th class='r'>Amount</th>" if with_amount else "") + "</tr>")
    tq = tk = ta = td = 0
    for i, l in enumerate(lines, 1):
        tq += l["qty"]; tk += l.get("kg") or 0; ta += l.get("amount") or 0; td += l.get("disc") or 0
        h += (f"<tr><td>{i}</td><td>{e(l['item'])} <span style='color:#5b6877'>({e(l['unit'])})</span></td><td class='r'>{fm(l['qty'])}</td><td class='r'>{fm(l.get('kg') or 0)}</td>"
              + (f"<td class='r'>{fm(l['rate'])}</td>" if with_rate else "") + (f"<td class='r'>{'' if l.get('credit_days') is None else l['credit_days']}</td>" if with_days else "")
              + (f"<td class='r'>{disc_text(l)}</td>" if with_disc else "") + (f"<td class='r'>{fm(l['amount'])}</td>" if with_amount else "") + "</tr>")
    h += (f"<tr class='tot'><td></td><td>Total</td><td class='r'>{fm(round(tq, 3))}</td><td class='r'>{fm(round(tk, 3))}</td>" + ("<td></td>" if with_rate else "")
          + ("<td></td>" if with_days else "") + (f"<td class='r'>{fm(round(td, 2))}</td>" if with_disc else "") + (f"<td class='r'>{fm(round(ta, 2))}</td>" if with_amount else "") + "</tr></table>")
    return h

def invoice(db, iid, auto=False):
    v = I.get_invoice(db, iid)
    if v["type"] == "PI" and v.get("pi_v"):        # purchase bill laid out like the shop's purchase invoice
        from . import purchase as PU
        return PU.print_pi(db, v, auto)
    b = _head(db, v["title"], v["number"], v["date"])
    if v["status"] == "void": b += "<div class='void'>VOID</div>"
    party_label = "Supplier" if v["type"] in ("PI", "PR") else "Customer"
    b += (f"<div class='meta'><div><span>{party_label}:</span> <b>{e(v['party'])}</b></div><div><span>Godown:</span> {e(v['godown'])}</div>"
          + (f"<div><span>Credit days:</span> {v['credit_days'] or 0} &middot; <span>Due date:</span> {e(v['due_date'])}</div>" if v["due_date"] and not v.get("due_parts") else "")
          + ("<div><span>Credit days:</span> different for each item (see below)</div>" if v.get("due_parts") else "") + (f"<div><span>Note:</span> {e(v['narration'])}</div>" if v["narration"] else "")
          + (f"<div><span>Gatepass #:</span> {e(v['gatepass'])}</div>" if v.get("gatepass") else "") + (f"<div><span>Vehicle:</span> {e(v['vehicle_no'])}</div>" if v.get("vehicle_no") else "")
          + (f"<div><span>Tins / gallons:</span> {e(v['tins_note'])}</div>" if v.get("tins_note") else "")
          + (f"<div><span>Against invoice:</span> {e(db.execute('SELECT number FROM invoice WHERE id=?', (v['ref_invoice_id'],)).fetchone()[0])}</div>" if v["ref_invoice_id"] else "")
          + (f"<div><span>Contract:</span> {e(db.execute('SELECT number FROM contract WHERE id=?', (v['contract_id'],)).fetchone()[0])}</div>" if v["contract_id"] else "") + "</div>")
    b += _lines_table(v["lines"], with_days=bool(v.get("due_parts")))
    if v.get("due_parts"):                          # v12h: items with different credit days are due on different dates
        b += ("<table style='width:70%'><tr><th>Payment due</th><th>Items</th><th class='r'>Credit days</th><th class='r'>Amount</th></tr>"
              + "".join(f"<tr><td>{e(p['due_date'][8:10] + '-' + p['due_date'][5:7] + '-' + p['due_date'][:4])}</td><td>{e(p['items'])}</td><td class='r'>{'' if p['days'] is None else p['days']}</td>"
                        f"<td class='r'>{fm(p['amount'])}</td></tr>" for p in v["due_parts"]) + "</table>")
    b += "<table style='width:46%;margin-left:auto'>"
    b += f"<tr><td>Subtotal</td><td class='r'>{fm(v['subtotal'])}</td></tr>"
    if v["discount"]: b += f"<tr><td>Discount</td><td class='r'>- {fm(v['discount'])}</td></tr>"
    b += f"<tr class='tot'><td>Total</td><td class='r'>Rs {fm(v['total'])}</td></tr>"
    lab = "Refunded" if v["type"] in ("SR", "PR") else "Paid"
    b += f"<tr><td>{lab}</td><td class='r'>{fm(v['paid'])}</td></tr><tr class='tot'><td>Balance</td><td class='r'>Rs {fm(v['balance'])}</td></tr></table>"
    b += "<div class='sig'><div>Prepared by " + e(v["by"] or "") + "</div><div>Checked by</div><div>Received by</div></div>"
    return page(b, auto)

def chalan(db, cid, auto=False):
    c = I.get_chalan(db, cid)
    b = _head(db, "Delivery chalan", c["number"], c["date"])
    if c["status"] == "cancelled": b += "<div class='void'>CANCELLED</div>"
    b += (f"<div class='meta'><div><span>Customer:</span> <b>{e(c['party'])}</b></div><div><span>From godown:</span> {e(c['godown'])}</div>"
          f"<div><span>Vehicle:</span> {e(c['vehicle'])}</div><div><span>Driver:</span> {e(c['driver'])}</div>" + (f"<div><span>Note:</span> {e(c['note'])}</div>" if c["note"] else "") + "</div>")
    b += _lines_table(c["lines"], with_amount=False, with_rate=False)
    b += "<p class='sub'>Goods are sent in good condition. The bill will follow.</p><div class='sig'><div>Store keeper</div><div>Driver</div><div>Received by (customer)</div></div>"
    return page(b, auto)

def contract(db, cid, auto=False):
    c = I.get_contract(db, cid)
    b = _head(db, c["title"], c["number"], c["date"])
    if c["status"] != "open": b += f"<div class='void'>{e(c['status'].upper())}</div>"
    who = "Supplier" if c["type"] == "PC" else "Buyer"
    b += (f"<div class='meta'><div><span>{who}:</span> <b>{e(c['party'])}</b></div><div><span>Rate basis:</span> {e(c['rate_type'])}</div>"
          f"<div><span>Delivery from:</span> {e(c['delivery_from'] or '-')}</div><div><span>Delivery to:</span> {e(c['delivery_to'] or '-')}</div>"
          f"<div><span>Payment terms:</span> {e(c['payment_terms'] or '-')}</div></div>")
    b += "<table><tr><th>Item</th><th class='r'>Bags / qty</th><th class='r'>Weight kg</th><th class='r'>Rate</th><th class='r'>Value</th><th class='r'>Delivered</th><th class='r'>Pending</th><th class='r'>Pending kg</th></tr>"
    for l in c["lines"]:
        b += (f"<tr><td>{e(l['item'])}</td><td class='r'>{fm(l['qty'])}</td><td class='r'>{fm(l['kg'])}</td><td class='r'>{fm(l['rate'])}</td><td class='r'>{fm(l['value'])}</td>"
              f"<td class='r'>{fm(l['delivered'])}</td><td class='r'>{fm(l['pending'])}</td><td class='r'>{fm(l['pending_kg'])}</td></tr>")
    b += f"<tr class='tot'><td>Total value</td><td></td><td></td><td></td><td class='r'>Rs {fm(c['total_value'])}</td><td></td><td></td><td></td></tr></table>"
    if c["terms"]: b += f"<b>Terms</b><div class='terms'>{e(c['terms'])}</div>"
    b += f"<div class='sig'><div>For {e(setting(db, 'company', 'Karvaan'))}</div><div></div><div>For {e(c['party'])}</div></div>"
    return page(b, auto)

VTYPES = {"JV": "Journal voucher", "RV": "Receipt voucher", "PV": "Payment voucher", "EV": "Expense voucher", "OB": "Opening balance", "VOID": "Reversal voucher",
          "SI": "Sale invoice entry", "PI": "Purchase invoice entry", "SR": "Sale return entry", "PR": "Purchase return entry", "DC": "Delivery chalan entry", "SA": "Stock adjustment"}

def voucher(db, jid, auto=False):
    j = db.execute("SELECT * FROM journal WHERE id=?", (jid,)).fetchone()
    if not j: raise KeyError
    b = _head(db, VTYPES.get(j["vtype"], "Voucher"), j["vno"], j["vdate"])
    if j["voided"]: b += "<div class='void'>VOIDED</div>"
    b += f"<div class='meta'><div><span>Narration:</span> {e(j['narration'] or '')}</div><div><span>Entered by:</span> {e(j['created_by'])}" + (f" &middot; <span>Approved by:</span> {e(j['approved_by'])}" if "approved_by" in j.keys() and j["approved_by"] else "") + "</div></div>"
    b += "<table><tr><th>Code</th><th>Account</th><th>Memo</th><th class='r'>Debit</th><th class='r'>Credit</th></tr>"
    td = tc = 0
    for l in db.execute("SELECT l.*, a.code, a.name FROM journal_line l JOIN account a ON a.id=l.account_id WHERE l.journal_id=? ORDER BY l.id", (jid,)):
        td += l["debit"]; tc += l["credit"]
        b += f"<tr><td>{e(l['code'])}</td><td>{e(l['name'])}</td><td>{e(l['memo'] or '')}</td><td class='r'>{fm(rs(l['debit'])) if l['debit'] else ''}</td><td class='r'>{fm(rs(l['credit'])) if l['credit'] else ''}</td></tr>"
    b += f"<tr class='tot'><td></td><td>Total</td><td></td><td class='r'>{fm(rs(td))}</td><td class='r'>{fm(rs(tc))}</td></tr></table>"
    b += "<div class='sig'><div>Prepared by</div><div>Checked by</div><div>Approved by</div></div>"
    return page(b, auto)


def receipt(db, iid, auto=False, cash=None):
    v = I.get_invoice(db, iid)
    if v["note"] != "POS": raise KeyError
    co = e(setting(db, "company", "My Company"))
    h = (f"<!doctype html><html><head><meta charset='utf-8'><title>Receipt</title><style>body{{font-family:Arial,sans-serif;width:72mm;margin:0 auto;font-size:12px;color:#000}}"
         f"h1{{font-size:16px;text-align:center;margin:4px 0}}.c{{text-align:center}}table{{width:100%;border-collapse:collapse}}td{{padding:2px 0;vertical-align:top}}.r{{text-align:right}}"
         f".t td{{border-top:1px dashed #000;font-weight:700;font-size:14px}}@page{{size:80mm auto;margin:3mm}}</style></head><body><h1>{co}</h1>"
         f"<div class='c'>{e(setting(db, 'address', 'Karachi'))} {e(setting(db, 'phone', ''))}</div><div class='c'>Bill {e(v['number'])} &middot; {e(v['date'])} &middot; {e(v['by'])}</div><table>")
    for l in v["lines"]:
        h += f"<tr><td colspan='2'>{e(l['item'])}</td></tr><tr><td>{fm(l['qty'])} x {fm(l['rate'])}</td><td class='r'>{fm(l['amount'])}</td></tr>"
    h += f"<tr class='t'><td>Total</td><td class='r'>Rs {fm(v['total'])}</td></tr>"
    if cash:
        try:
            c = float(cash); h += f"<tr><td>Cash</td><td class='r'>{fm(round(c, 2))}</td></tr><tr><td>Change</td><td class='r'>{fm(round(c - v['total'], 2))}</td></tr>"
        except ValueError: pass
    h += "</table><p class='c'>Thank you</p>"
    sc = "<script>window.onload=function(){window.print()};window.onafterprint=function(){window.close()}</script>" if auto else ""
    return (h + sc + "</body></html>").encode()

def trip(db, tid, auto=False, part="all"):
    from . import trip as T
    c = T.compute(db, tid)
    b = _head(db, "Godown receiving slip" if part == "store" else "Mill direct trip", c["number"], c["date"])
    if c["status"] != "posted": b += f"<div class='void'>{e(c['status'].upper())}</div>"
    b += (f"<div class='meta'><div><span>Vehicle:</span> <b>{e(c['vehicle'])}</b></div><div><span>Mill:</span> {e(c['mill'])} ({e(c['prate_type'])})</div>"
          f"<div><span>Freight:</span> Rs {fm(c['freight_applied50'])} per 50 kg</div><div><span>Godown:</span> {e(c['godown'])}</div></div>")
    def tbl(rows, store=False):
        h = "<table><tr><th>Item</th><th class='r'>Bags</th><th class='r'>Weight kg</th><th class='r'>Full/50</th><th class='r'>Cut/50</th><th class='r'>Net/50</th><th class='r'>Amount</th></tr>"
        tb = tk = ta = 0
        for r in rows:
            tb += r["bags"]; tk += r["kg"]; ta += r["amount"]
            h += f"<tr><td>{e(r['item'])}</td><td class='r'>{fm(r['bags'])}</td><td class='r'>{fm(r['kg'])}</td><td class='r'>{fm(r['full50'])}</td><td class='r'>{fm(r['cut'])}</td><td class='r'>{fm(r['net50'])}</td><td class='r'>{fm(r['amount'])}</td></tr>"
        return h + f"<tr class='tot'><td>Total</td><td class='r'>{fm(round(tb, 3))}</td><td class='r'>{fm(round(tk, 3))}</td><td></td><td></td><td></td><td class='r'>{fm(round(ta, 2))}</td></tr></table>"
    st = [x for x in c["blocks"] if x["store"]]
    if part == "store":
        b += "<h3>Goods received in godown at cost" + ("" if c["prate_type"] == "Delivered" else " + freight") + "</h3>" + (tbl(st[0]["rows"]) if st else "")
        b += f"<div class='meta'><div><span>Received by:</span> <b>{e(c['receiver'])}</b></div><div><span>Remarks:</span> {e(c['remarks'])}</div></div>"
        b += "<div class='sig'><div>Driver</div><div>Store keeper</div><div>Received by</div></div>"
        return page(b, auto)
    b += "<h3>Purchase from " + e(c["mill"]) + "</h3>" + tbl(c["purchase"])
    for x in c["blocks"]:
        if x["kg"]: b += f"<h3>{e(x['party'])}" + ("" if x["store"] else f" ({e(x['rate_type'])}, {x['credit_days'] or 0} credit days)") + "</h3>" + tbl(x["rows"])
    b += "<table style='width:60%;margin-left:auto'>"
    for k, lab in (("purchase_amount", "Purchase"), ("party_sales", "Sales to parties"), ("party_cost", "Cost of goods sold to parties"), ("godown_value", "Godown stock (cost + freight)"),
                   ("party_freight", "Freight on parties (expense)"), ("store_freight", "Freight on godown part (added to stock)"), ("freight_total", "Credited to vehicle " + c["vehicle"])):
        b += f"<tr><td>{e(lab)}</td><td class='r'>{fm(c[k])}</td></tr>"
    b += f"<tr class='tot'><td>Net profit</td><td class='r'>Rs {fm(c['net_profit'])}</td></tr></table>"
    b += f"<p class='sub'>Godown received by: {e(c['receiver'] or '-')} &middot; {e(c['remarks'] or '')}</p><div class='sig'><div>Prepared by</div><div>Checked by</div><div>Approved by</div></div>"
    return page(b, auto)

def grn(db, gid, auto=False):
    g = I.get_grn(db, gid)
    b = _head(db, "Goods received note (GRN)", g["number"], g["date"])
    if g["status"] == "cancelled": b += "<div class='void'>CANCELLED</div>"
    b += (f"<div class='meta'><div><span>Supplier / mill:</span> <b>{e(g['party'])}</b></div><div><span>Into godown:</span> {e(g['godown'])}</div>"
          f"<div><span>Vehicle:</span> {e(g['vehicle'])}</div><div><span>Driver:</span> {e(g['driver'])}</div>"
          f"<div><span>Bilty / gate pass:</span> {e(g['bilty'])}</div><div><span>Bill:</span> {e(g['invoice'] or 'not billed yet')}</div>"
          + (f"<div><span>Note:</span> {e(g['note'])}</div>" if g["note"] else "") + "</div>")
    b += _lines_table(g["lines"], with_amount=False, with_rate=False)
    b += "<div class='sig'><div>Store keeper " + e(g["by"] or "") + "</div><div>Driver</div><div>Checked by</div></div>"
    return page(b, auto)

def rate_list(db, category=None, auto=False):
    q = "SELECT * FROM item WHERE active=1 AND sale_price>0" + (" AND category=?" if category else "") + " ORDER BY name, brand, weight_kg"
    rows = db.execute(q, (category,) if category else ()).fetchall()
    import datetime as _dt
    b = _head(db, "Rate list", category or "All items", _dt.date.today().isoformat())
    b += "<table><tr><th>#</th><th>Item</th><th>Barcode</th><th class='r'>Rate</th></tr>"
    for i, r in enumerate(rows, 1):
        b += f"<tr><td>{i}</td><td>{e(I._label(r))} <span style='color:#5b6877'>({e(r['unit'])})</span></td><td>{e(r['barcode'] or '')}</td><td class='r'><b>{fm(rs(r['sale_price']))}</b></td></tr>"
    return page(b + "</table>", auto)
