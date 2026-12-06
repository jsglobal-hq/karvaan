"""v12u: the bills that go to customers in Roman Urdu with Urdu beside it (the customers read Urdu): sale bill, sale return,
delivery chalan, sale order. Purchase bills and other papers stay as they are.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

Off by default (English bills). Setting 'bill_urdu' = '1' turns the Roman Urdu + Urdu bills on."""
from html import escape as e

from .db import setting, rs
from . import inventory as I

FONT = ("<link rel='preconnect' href='https://fonts.gstatic.com' crossorigin>"
        "<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Noto+Nastaliq+Urdu:wght@400;700&display=swap'>")
CSS = (".ur{font-family:'Noto Nastaliq Urdu','Jameel Noori Nastaleeq','Urdu Typesetting','Segoe UI',serif;direction:rtl;unicode-bidi:isolate;"
       "font-size:.9em;line-height:1.9;margin:0 4px;font-weight:400}"
       "th .ur{display:block;margin:0;font-size:11px;line-height:1.9}.doc .urt{display:block;font-size:13px;margin:0;color:#5b6877}"
       ".sig .ur{margin:0}.thanks{text-align:center;margin-top:18px;color:#5b6877}.thanks .ur{font-size:15px}"
       ".t2i{font-size:.84em;color:#5b6877;font-weight:400;margin-left:3px}th .t2i,.sig .t2i{display:block;margin:0}th .t2i .ur{display:inline;font-size:11px}")
TITLES = {"SI": ("Bill", "فروخت کا بل"), "MS": ("Bill", "فروخت کا بل"), "SR": ("Wapsi ka bill", "واپسی کا بل")}


def on(db):
    return setting(db, "bill_urdu", "0") != "0"


def _urdu():
    """True when the owner turned the Roman Urdu + Urdu bills on (setting bill_urdu = 1)."""
    db = _G.get("DB")
    try:
        return bool(db) and on(db)
    except Exception:
        return False


EN = {"Adaigi kab": "Payment due", "Adaigi ki tareekh": "Due date", "Asal bill": "Against invoice", "Banaya": "Prepared by", "Band": "CLOSED", "Baqaya": "Balance",
      "Baqi": "Still to send", "Bill ban gaya": "Billed", "Cancel": "CANCELLED", "Chalan": "Chalan", "Check kiya": "Checked by", "Driver": "Driver", "Gaari": "Vehicle",
      "Gahak": "Customer", "Godown se": "From godown", "Godown wala": "Store keeper", "Godown": "Godown", "Haalat": "Status", "Kul raqam": "Total", "Kul": "Total",
      "Loaded, bill not made": "Loaded, bill not made", "Load hona hai": "To load", "Load hua": "Loaded", "Load kiya": "Loaded by", "Maal ki raqam": "Subtotal",
      "Maal theek haalat mein bheja gaya hai. Bill baad mein aayega.": "Goods are sent in good condition. The bill will follow.", "Maal": "Item", "Note": "Note",
      "Order liya": "Taken by", "Order": "Order", "Raqam": "Amount", "Rate": "Rate", "Riayat": "Discount", "Sauda": "Contract", "Shukriya": "Thank you", "Tadaad": "Qty",
      "Tareekh": "Date", "Tin / gallon": "Tins / gallons", "Credit days": "Credit days", "Wazan kg": "Weight kg", "Wusool kiya (gahak)": "Received by (customer)",
      "Wusool kiya": "Received by", "har maal ke alag, neeche dekhein": "Different for each item (see below)", "Wusool hua": "Paid", "Wapas kiye": "Refunded",
      "Bill": "Sale invoice", "Wapsi ka bill": "Sale return", "Delivery chalan": "Delivery chalan", "Khata": "Account statement"}


def L(r, u, en=None):
    """English first, then the Roman Urdu and the Urdu (smaller). Without an English word: Roman Urdu with the Urdu beside it."""
    en = EN.get(r) if en is None else en
    if not _urdu():                                   # Urdu bills off (the default): plain English
        return e(en or r)
    if not en:
        return "%s <span class='ur'>%s</span>" % (e(r), u)
    return "%s <span class='t2i'>%s<span class='ur'>%s</span></span>" % (e(en), "" if en.lower() == r.lower() else e(r) + " &middot; ", u)


def dmy(s):
    s = str(s or "")
    return "%s-%s-%s" % (s[8:10], s[5:7], s[:4]) if len(s) >= 10 and s[4] == "-" else s


def fm(x):
    from .printing import fm as f
    return f(x)


def head(db, r, u, number, date):
    co = e(setting(db, "company", "My Company")); ad = e(setting(db, "address", "")); ph = e(setting(db, "phone", ""))
    en = EN.get(r, r)
    if not _urdu():
        return ("<div class='top'><div><div class='co'>%s</div><div class='sub'>%s%s</div></div>"
                "<div class='doc'><b>%s</b>%s<br>Date: %s</div></div>") % (co, ad, (" &middot; " + ph) if ph else "", e(en), e(number), e(dmy(date)))
    return ("<div class='top'><div><div class='co'>%s</div><div class='sub'>%s%s</div></div>"
            "<div class='doc'><b>%s</b><span class='urt'>%s<span class='ur'>%s</span></span>%s<br>%s: %s</div></div>") % (
        co, ad, (" &middot; " + ph) if ph else "", e(en), "" if en.lower() == r.lower() else e(r) + " &middot; ", u, e(number), L("Tareekh", "تاریخ"), e(dmy(date)))


def page(body, auto):
    from .printing import page as P
    out = P(body, auto)
    if not _urdu():
        return out
    return out.replace(b"<style>", (FONT + "<style>" + CSS).encode(), 1).replace(b"<html>", b"<html lang='ur'>", 1)


def _table(lines, with_amount=True, with_rate=True, with_days=False):
    from .printing import disc_text
    with_disc = with_amount and any((l.get("disc") or 0) for l in lines)      # v13b: riayat (discount) on the items
    h = ("<table><tr><th>#</th><th>%s</th><th class='r'>%s</th><th class='r'>%s</th>" % (L("Maal", "مال"), L("Tadaad", "تعداد"), L("Wazan kg", "وزن کلو"))
         + ("<th class='r'>%s</th>" % L("Rate", "ریٹ") if with_rate else "") + ("<th class='r'>%s</th>" % L("Credit days", "ادھار دن") if with_days else "")
         + ("<th class='r'>%s</th>" % L("Riayat", "رعایت") if with_disc else "") + ("<th class='r'>%s</th>" % L("Raqam", "رقم") if with_amount else "") + "</tr>")
    tq = tk = ta = td = 0
    for i, l in enumerate(lines, 1):
        tq += l["qty"]; tk += l.get("kg") or 0; ta += l.get("amount") or 0; td += l.get("disc") or 0
        h += ("<tr><td>%d</td><td>%s <span style='color:#5b6877'>(%s)</span></td><td class='r'>%s</td><td class='r'>%s</td>" % (
            i, e(l["item"]), e(l["unit"]), fm(l["qty"]), fm(l["kg"]) if l.get("kg") else "")
              + ("<td class='r'>%s</td>" % fm(l["rate"]) if with_rate else "")
              + ("<td class='r'>%s</td>" % ("" if l.get("credit_days") is None else l["credit_days"]) if with_days else "")
              + ("<td class='r'>%s</td>" % disc_text(l) if with_disc else "")
              + ("<td class='r'>%s</td>" % fm(l["amount"]) if with_amount else "") + "</tr>")
    h += ("<tr class='tot'><td></td><td>%s</td><td class='r'>%s</td><td class='r'>%s</td>" % (L("Kul", "کل"), fm(round(tq, 3)), fm(round(tk, 3)) if tk else "")
          + ("<td></td>" if with_rate else "") + ("<td></td>" if with_days else "") + ("<td class='r'>%s</td>" % fm(round(td, 2)) if with_disc else "")
          + ("<td class='r'>%s</td>" % fm(round(ta, 2)) if with_amount else "") + "</tr></table>")
    return h


def invoice(db, iid, auto=False):
    v = I.get_invoice(db, iid)
    r, u = TITLES.get(v["type"], TITLES["SI"])
    b = head(db, r, u, v["number"], v["date"])
    if v["status"] == "void":
        b += "<div class='void'>VOID &middot; %s</div>" % L("Mansookh", "منسوخ")
    m = ["<div><span>%s:</span> <b>%s</b></div>" % (L("Gahak", "گاہک"), e(v["party"] or "")), "<div><span>%s:</span> %s</div>" % (L("Godown", "گودام"), e(v["godown"]))]
    if v.get("due_parts"):
        m.append("<div><span>%s:</span> %s</div>" % (L("Credit days", "ادھار دن"), L("har maal ke alag, neeche dekhein", "ہر مال کے الگ، نیچے دیکھیں")))
    elif v["due_date"]:
        m.append("<div><span>%s:</span> %s &middot; <span>%s:</span> <b>%s</b></div>" % (L("Credit days", "ادھار دن"), v["credit_days"] or 0,
                                                                                    L("Adaigi ki tareekh", "ادائیگی کی تاریخ"), e(dmy(v["due_date"]))))
    if v["narration"]:
        m.append("<div><span>%s:</span> %s</div>" % (L("Note", "نوٹ"), e(v["narration"])))
    if v.get("vehicle_no"):
        m.append("<div><span>%s:</span> %s</div>" % (L("Gaari", "گاڑی"), e(v["vehicle_no"])))
    if v.get("tins_note"):
        m.append("<div><span>%s:</span> %s</div>" % (L("Tin / gallon", "ٹین / گیلن"), e(v["tins_note"])))
    if v["ref_invoice_id"]:
        x = db.execute("SELECT number FROM invoice WHERE id=?", (v["ref_invoice_id"],)).fetchone()
        m.append("<div><span>%s:</span> %s</div>" % (L("Asal bill", "اصل بل"), e(x[0] if x else "")))
    if v["contract_id"]:
        x = db.execute("SELECT number FROM contract WHERE id=?", (v["contract_id"],)).fetchone()
        m.append("<div><span>%s:</span> %s</div>" % (L("Sauda", "سودا"), e(x[0] if x else "")))
    b += "<div class='meta'>" + "".join(m) + "</div>"
    b += _table(v["lines"], with_days=bool(v.get("due_parts")))
    if v.get("due_parts"):
        b += ("<table style='width:74%%'><tr><th>%s</th><th>%s</th><th class='r'>%s</th><th class='r'>%s</th></tr>" % (
            L("Adaigi kab", "ادائیگی کب"), L("Maal", "مال"), L("Credit days", "ادھار دن"), L("Raqam", "رقم"))
              + "".join("<tr><td><b>%s</b></td><td>%s</td><td class='r'>%s</td><td class='r'>%s</td></tr>" % (
                  e(dmy(p["due_date"])), e(p["items"]), "" if p["days"] is None else p["days"], fm(p["amount"])) for p in v["due_parts"]) + "</table>")
    paid_r, paid_u = ("Wapas kiye", "واپس کیے") if v["type"] == "SR" else ("Wusool hua", "وصول ہوا")
    b += "<table style='width:52%;margin-left:auto'>"
    b += "<tr><td>%s</td><td class='r'>%s</td></tr>" % (L("Maal ki raqam", "مال کی رقم"), fm(v["subtotal"]))
    if v["discount"]:
        b += "<tr><td>%s</td><td class='r'>- %s</td></tr>" % (L("Riayat", "رعایت"), fm(v["discount"]))
    b += "<tr class='tot'><td>%s</td><td class='r'>Rs %s</td></tr>" % (L("Kul raqam", "کل رقم"), fm(v["total"]))
    b += "<tr><td>%s</td><td class='r'>%s</td></tr><tr class='tot'><td>%s</td><td class='r'>Rs %s</td></tr></table>" % (
        L(paid_r, paid_u), fm(v["paid"]), L("Baqaya", "بقایا"), fm(v["balance"]))
    b += "<div class='sig'><div>%s %s</div><div>%s</div><div>%s</div></div>" % (L("Banaya", "بنایا"), e(v["by"] or ""), L("Check kiya", "چیک کیا"),
                                                                            L("Wusool kiya", "وصول کیا"))
    b += "<div class='thanks'>%s</div>" % L("Shukriya", "شکریہ")
    return page(b, auto)


def chalan(db, cid, auto=False):
    c = I.get_chalan(db, cid)
    x = db.execute("SELECT * FROM chalan WHERE id=?", (int(cid),)).fetchone()
    b = head(db, "Delivery chalan", "ڈلیوری چالان", c["number"], c["date"])
    if c["status"] == "cancelled":
        b += "<div class='void'>CANCEL &middot; %s</div>" % L("Mansookh", "منسوخ")
    m = ["<div><span>%s:</span> <b>%s</b></div>" % (L("Gahak", "گاہک"), e(c["party"])), "<div><span>%s:</span> %s</div>" % (L("Godown se", "گودام سے"), e(c["godown"])),
         "<div><span>%s:</span> %s</div>" % (L("Gaari", "گاڑی"), e(c["vehicle"] or "")), "<div><span>%s:</span> %s</div>" % (L("Driver", "ڈرائیور"), e(c["driver"] or ""))]
    keys = x.keys() if x else []
    if x and "order_id" in keys and x["order_id"]:
        o = db.execute("SELECT number FROM sorder WHERE id=?", (x["order_id"],)).fetchone()
        m.append("<div><span>%s:</span> %s</div>" % (L("Order", "آرڈر"), e(o[0] if o else "")))
    if x and "loaded_by" in keys and x["loaded_by"] and c["status"] != "cancelled":
        m.append("<div><span>%s:</span> %s %s</div>" % (L("Load kiya", "لوڈ کیا"), e(x["loaded_by"]), e(dmy(x["loaded_at"][:10]) + x["loaded_at"][10:16])))
    if c["note"]:
        m.append("<div><span>%s:</span> %s</div>" % (L("Note", "نوٹ"), e(c["note"])))
    b += "<div class='meta'>" + "".join(m) + "</div>"
    b += _table(c["lines"], with_amount=False, with_rate=False)
    b += "<p class='sub'>%s</p>" % L("Maal theek haalat mein bheja gaya hai. Bill baad mein aayega.", "مال ٹھیک حالت میں بھیجا گیا ہے۔ بل بعد میں آئے گا۔")
    b += "<div class='sig'><div>%s</div><div>%s</div><div>%s</div></div>" % (L("Godown wala", "گودام والا"), L("Driver", "ڈرائیور"), L("Wusool kiya (gahak)", "وصول کیا (گاہک)"))
    return page(b, auto)


def _wrap_invoice(orig):
    def invoice_(db, iid, auto=False):
        try:
            t = db.execute("SELECT doc_type FROM invoice WHERE id=?", (int(iid),)).fetchone()
            if t and t[0] in TITLES and on(db):
                return invoice(db, iid, auto)
        except Exception as x:
            import sys
            sys.stderr.write("v12u urdu bill failed, English sent: %r\n" % (x,))
        return orig(db, iid, auto)
    invoice_._v12u_ur = True
    return invoice_


def _wrap_chalan(orig):
    def chalan_(db, cid, auto=False):
        try:
            r = db.execute("SELECT status FROM chalan WHERE id=?", (int(cid),)).fetchone()
            if r and r["status"] != "to_load" and on(db):          # the loading slip (to load) is made by orders.py
                return chalan(db, cid, auto)
        except Exception as x:
            import sys
            sys.stderr.write("v12u urdu chalan failed, English sent: %r\n" % (x,))
        return orig(db, cid, auto)
    chalan_._v12u_ur = True
    return chalan_


def install(g=None):
    from . import printing as P
    if not getattr(P.invoice, "_v12u_ur", False):
        P.invoice = _wrap_invoice(P.invoice)
    if not getattr(P.chalan, "_v12u_ur", False):
        P.chalan = _wrap_chalan(P.chalan)


# ---------------------------------------------------------------- counter (POS) slip: English with Roman Urdu and Urdu under it
def two(ru, ur):
    return "<span class='t2'>%s &middot; <span class='ur'>%s</span></span>" % (e(ru), ur)


SLIP_CSS = (".t2{display:block;font-size:10.5px;font-weight:400;line-height:1.5}.band .t2{font-size:11px}.hd th .t2,.hd1 th .t2{font-size:9.5px}"
            ".ur{font-family:'Noto Nastaliq Urdu','Jameel Noori Nastaleeq','Urdu Typesetting','Segoe UI',serif;direction:rtl;unicode-bidi:isolate;font-size:11.5px;line-height:1.8}")
SLIP = [  # (English as printed, Roman Urdu, Urdu) - the English stays, the other two go under it
    ("<div class='band'>Sale Receipt</div>", "<div class='band'>Sale Receipt" + two("Bill", "بل") + "</div>"),
    ("<div class='band'>Sale Return</div>", "<div class='band'>Sale Return" + two("Wapsi", "واپسی") + "</div>"),
    ("<div class='band'>CREDIT BILL</div>", "<div class='band'>CREDIT BILL" + two("Udhaar bill", "ادھار بل") + "</div>"),
    ("<div class='band'>CREDIT RETURN</div>", "<div class='band'>CREDIT RETURN" + two("Udhaar wapsi", "ادھار واپسی") + "</div>"),
    ("<div class='band'>MILL PICKUP</div>", "<div class='band'>MILL PICKUP" + two("Mill se maal uthayein", "مل سے مال اٹھائیں") + "</div>"),
    ("<div class='c'>These goods are not given from the shop.</div>", "<div class='c'>These goods are not given from the shop." + two("Ye maal dukan se nahi milega", "یہ مال دکان سے نہیں ملے گا") + "</div>"),
    ("<div class='band'>MILL COPY - LOAD THESE GOODS</div>", "<div class='band'>MILL COPY - LOAD THESE GOODS" + two("Ye maal load karein", "یہ مال لوڈ کریں") + "</div>"),
    ("<div class='band'>CREDIT RECEIVED</div>", "<div class='band'>CREDIT RECEIVED" + two("Udhaar wusool hua", "ادھار وصول ہوا") + "</div>"),
    ("<td>Bill No:</td>", "<td>Bill No:" + two("Bill number", "بل نمبر") + "</td>"),
    ("<td>Return No:</td>", "<td>Return No:" + two("Wapsi number", "واپسی نمبر") + "</td>"),
    ("<td>Receipt No:</td>", "<td>Receipt No:" + two("Raseed number", "رسید نمبر") + "</td>"),
    ("<td>Date &amp; Time:</td>", "<td>Date &amp; Time:" + two("Tareekh, waqt", "تاریخ، وقت") + "</td>"),
    ("<td>Against bill:</td>", "<td>Against bill:" + two("Asal bill", "اصل بل") + "</td>"),
    ("<th colspan='4'>Barcode &nbsp; Description</th>", "<th colspan='4'>Barcode &nbsp; Description" + two("Maal", "مال") + "</th>"),
    ("<tr class='hd'><th>Qty</th><th class='r'>Price</th><th class='r'>Disc</th><th class='r'>Total</th></tr>",
     "<tr class='hd'><th>Qty" + two("Tadaad", "تعداد") + "</th><th class='r'>Price" + two("Rate", "ریٹ") + "</th><th class='r'>Disc" + two("Riayat", "رعایت") +
     "</th><th class='r'>Total" + two("Raqam", "رقم") + "</th></tr>"),
    ("<tr class='hd'><th>Bill</th><th class='r'>Paid</th></tr>", "<tr class='hd'><th>Bill" + two("Bill", "بل") + "</th><th class='r'>Paid" + two("Wusool", "وصول") + "</th></tr>"),
    ("<td>Gross Total:</td>", "<td>Gross Total:" + two("Maal ki raqam", "مال کی رقم") + "</td>"),
    ("<td>Item discount:</td>", "<td>Item discount:" + two("Maal pe riayat", "مال پر رعایت") + "</td>"),
    ("<td>Bill discount:</td>", "<td>Bill discount:" + two("Bill pe riayat", "بل پر رعایت") + "</td>"),
    ("<td>Net Total:</td>", "<td>Net Total:" + two("Kul raqam", "کل رقم") + "</td>"),
    ("<td>Refund:</td>", "<td>Refund:" + two("Wapas kiye", "واپس کیے") + "</td>"),
    ("<td>Taken off credit:</td>", "<td>Taken off credit:" + two("Udhaar se kam kiye", "ادھار سے کم کیے") + "</td>"),
    ("<td>Cash paid now:</td>", "<td>Cash paid now:" + two("Abhi naqad diye", "ابھی نقد دیے") + "</td>"),
    ("<td>Credit on this bill:</td>", "<td>Credit on this bill:" + two("Is bill ka udhaar", "اس بل کا ادھار") + "</td>"),
    ("<td>Total credit now:</td>", "<td>Total credit now:" + two("Ab kul udhaar", "اب کل ادھار") + "</td>"),
    ("<td>Cash Due:</td>", "<td>Cash Due:" + two("Dena hai", "دینا ہے") + "</td>"),
    ("<td>Cash Back:</td>", "<td>Cash Back:" + two("Wapas", "واپس") + "</td>"),
    ("<td>Paid by:</td>", "<td>Paid by:" + two("Adaigi", "ادائیگی") + "</td>"),
    ("<td>Cash Received:</td>", "<td>Cash Received:" + two("Wusool hue", "وصول ہوئے") + "</td>"),
    ("<td>Cash received:</td>", "<td>Cash received:" + two("Wusool hue", "وصول ہوئے") + "</td>"),
    ("<td>Credit left now:</td>", "<td>Credit left now:" + two("Baqi udhaar", "باقی ادھار") + "</td>"),
    ("<td>Mill:</td>", "<td>Mill:" + two("Mill", "مل") + "</td>"),
    ("<td>Counter bill:</td>", "<td>Counter bill:" + two("Counter ka bill", "کاؤنٹر کا بل") + "</td>"),
    ("<div class='c' style='margin-top:6px'>Paid at the counter.</div>", "<div class='c' style='margin-top:6px'>Paid at the counter." + two("Paise counter pe diye gaye", "پیسے کاؤنٹر پر دیے گئے") + "</div>"),
    ("<div class='c b' style='margin-top:8px'>THANK YOU</div><div class='c'>Have A Nice Day</div>",
     "<div class='c b' style='margin-top:8px'>THANK YOU" + two("Shukriya", "شکریہ") + "</div><div class='c'>Have A Nice Day" + two("Phir tashreef layein", "پھر تشریف لائیں") + "</div>"),
    ("<div class='c b' style='margin-top:8px'>THANK YOU</div>", "<div class='c b' style='margin-top:8px'>THANK YOU" + two("Shukriya", "شکریہ") + "</div>"),
    ("text-decoration:underline'>Terms And Conditions</div>", "text-decoration:underline'>Terms And Conditions</div><div class='c'>" + two("Sharait", "شرائط") + "</div>"),
    ("<div class='c'>Customer signature</div>", "<div class='c'>Customer signature" + two("Gahak ke dastakhat", "گاہک کے دستخط") + "</div>"),
]
SLIP_RX = [(r"<td>Paid now \(([^<]*)\):</td>", lambda m: "<td>Paid now (%s):%s</td>" % (m.group(1), two("Abhi diye", "ابھی دیے"))),
           (r"<td>Less return ([^<]*):</td>", lambda m: "<td>Less return %s:%s</td>" % (m.group(1), two("Wapsi minus", "واپسی منفی"))),
           (r"Collect from: ([^<]*)</div>", lambda m: "Collect from: %s%s</div>" % (m.group(1), two("Yahan se lein", "یہاں سے لیں")))]


def slip(html):
    import re
    s = html.decode("utf-8") if isinstance(html, bytes) else html
    for a, b in SLIP:
        s = s.replace(a, b)
    for rx, fn in SLIP_RX:
        s = re.sub(rx, fn, s)
    s = s.replace("</style></head>", SLIP_CSS + "</style>" + FONT + "</head>", 1)
    return s.encode("utf-8")


def _wrap_slip(fn):
    def w(ctx):
        out = fn(ctx)
        try:
            if isinstance(out, bytes) and on(_G["DB"]):
                return slip(out)
        except Exception as x:
            import sys
            sys.stderr.write("v12u urdu slip failed, English sent: %r\n" % (x,))
        return out
    w._v12u_ur = True
    return w


# ---------------------------------------------------------------- account statement (khata) for the customer
def T3(en, ru, ur):
    return "%s<span class='t2'>%s &middot; <span class='ur'>%s</span></span>" % (e(en), e(ru), ur)


VT = {"SI": ("Sale bill", "Bill", "بل"), "SR": ("Sale return", "Wapsi", "واپسی"), "RV": ("Payment received", "Wusooli", "وصولی"),
      "PV": ("Payment made", "Adaigi", "ادائیگی"), "OB": ("Opening balance", "Sabiqa baqaya", "سابقہ بقایا"), "JV": ("Journal", "Journal", "جرنل"),
      "PI": ("Purchase bill", "Khareed ka bill", "خریداری کا بل"), "PR": ("Purchase return", "Khareed wapsi", "خریداری واپسی"),
      "FRT": ("Freight", "Kiraya", "کرایہ"), "TRP": ("Trip", "Trip", "ٹرپ"), "EV": ("Expense", "Kharcha", "خرچہ")}
ST_CSS = (".t2{display:block;font-size:10.5px;font-weight:400;color:#5b6877;line-height:1.7}th .t2{font-size:10px}.n{text-align:right;white-space:nowrap}"
          ".it{font-size:11px;color:#334155;margin-top:2px}.it td{border:0;padding:1px 6px 1px 0}.bal{font-size:16px;font-weight:700;color:#1F3A5F}.dr{color:#5b6877;font-size:10px}")
_G = {}


def _ledger_fn():
    for rt in _G.get("ROUTES") or []:
        if isinstance(rt, tuple) and len(rt) >= 4 and rt[0] == "GET" and hasattr(rt[1], "pattern") and rt[1].pattern.strip("^$") == "/api/ledger":
            return rt[3]
    return None


def statement(db, user, pid, frm, to, det):
    p = db.execute("SELECT * FROM party WHERE id=?", (int(pid),)).fetchone()
    if not p:
        raise KeyError
    fn = _ledger_fn()
    LG = fn({"m": None, "q": {"party_id": [str(p["id"])], "from": [frm], "to": [to]}, "body": {}, "user": user, "headers": {}})
    rows = []
    for r in LG.get("rows") or []:               # v12v: a bill due in parts (credit days per item) is one row with its due dates, not one row per part
        j = r.get("journal_id")
        last = rows[-1] if rows else None
        if last and j and last.get("journal_id") == j and bool(r.get("debit")) == bool(last.get("debit")) and bool(r.get("credit")) == bool(last.get("credit")):
            last["debit"] = round((last.get("debit") or 0) + (r.get("debit") or 0), 2)
            last["credit"] = round((last.get("credit") or 0) + (r.get("credit") or 0), 2)
            last["balance"] = r.get("balance")
            last["_n"] += 1
        else:
            x = dict(r); x["_n"] = 1; rows.append(x)
    items = {}
    if det:
        jids = [r["journal_id"] for r in rows if r.get("journal_id") and r.get("vtype") in ("SI", "SR", "PI", "PR")]
        for i in range(0, len(jids), 400):
            part = jids[i:i + 400]
            for x in db.execute("SELECT i.journal_id, l.qty, l.rate, l.amount, it.name, it.brand, it.unit, it.weight_kg FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                                "JOIN item it ON it.id=l.item_id WHERE i.journal_id IN (%s) ORDER BY l.id" % ",".join("?" * len(part)), part):
                items.setdefault(x["journal_id"], []).append(x)

    def drcr(v):
        return "%s <span class='dr'>%s</span>" % (fm(abs(round(v, 2))), "Dr" if v > 0.004 else "Cr" if v < -0.004 else "")
    b = head(db, "Khata", "کھاتہ", "", to)
    b = b.replace("<br>%s: %s" % (L_("Tareekh", "تاریخ"), e(dmy(to))), "<br>%s: %s - %s" % (L_("Tareekh", "تاریخ"), e(dmy(frm)), e(dmy(to))), 1)
    b += ("<div class='meta'><div><span>%s</span> <b>%s</b>%s</div><div><span>%s</span> %s - %s</div></div>"
          % (T3("Party", "Gahak", "گاہک"), e(p["name"]), (" &middot; " + e(p["phone"])) if p["phone"] else "", T3("Period", "Muddat", "مدت"), e(dmy(frm)), e(dmy(to))))
    b += ("<table><tr><th>%s</th><th>%s</th><th class='n'>%s</th><th class='n'>%s</th><th class='n'>%s</th></tr>"
          % (T3("Date", "Tareekh", "تاریخ"), T3("Details", "Tafseel", "تفصیل"), T3("Debit", "Banaam", "بنام"), T3("Credit", "Jama", "جمع"), T3("Balance", "Baqaya", "بقایا")))
    b += "<tr class='tot'><td></td><td>%s</td><td></td><td></td><td class='n'>%s</td></tr>" % (T3("Opening balance", "Sabiqa baqaya", "سابقہ بقایا"), drcr(LG.get("opening") or 0))
    for r in rows:
        t = VT.get(r.get("vtype"))
        nar = e(r.get("narration") or "")
        if r["_n"] > 1:
            inv = db.execute("SELECT * FROM invoice WHERE journal_id=?", (r["journal_id"],)).fetchone()
            parts = I._due_parts(db, inv) if inv else []
            nar = (" &middot; ".join("%s Rs %s%s" % (e(dmy(p["due_date"])), fm(p["amount"]), (" (%s din)" % p["days"]) if p["days"] is not None else "") for p in parts)
                   if parts else "")
            d = "<b>%s</b> %s" % (e(r.get("vno") or ""), T3(*t) if t else "") + ("<div class='t2'>%s: %s</div>" % (L("Adaigi", "ادائیگی"), nar) if nar else "")
        else:
            d = "<b>%s</b> %s" % (e(r.get("vno") or ""), T3(*t) if t else "") + ("<div class='t2'>%s</div>" % nar if nar and (not t or nar.lower() not in (t[0].lower(), "sale invoice", "purchase invoice")) else "")
        if r.get("journal_id") in items:
            d += "<table class='it'>" + "".join("<tr><td>%s</td><td class='n'>%g %s</td><td class='n'>x %s</td><td class='n'>%s</td></tr>" % (
                e((x["name"] + " " + (x["brand"] or "")).strip() + (" %g kg" % x["weight_kg"] if x["weight_kg"] else "")), (x["qty"] or 0) / 1000, e(x["unit"] or ""),
                fm(rs(x["rate"])), fm(rs(x["amount"]))) for x in items[r["journal_id"]]) + "</table>"
        b += "<tr><td style='white-space:nowrap'>%s</td><td>%s</td><td class='n'>%s</td><td class='n'>%s</td><td class='n'>%s</td></tr>" % (
            e(dmy(r.get("date"))), d, fm(r.get("debit") or 0) if r.get("debit") else "", fm(r.get("credit") or 0) if r.get("credit") else "", drcr(r.get("balance") or 0))
    b += "<tr class='tot'><td></td><td>%s</td><td class='n'>%s</td><td class='n'>%s</td><td class='n'>%s</td></tr></table>" % (
        T3("Total", "Kul", "کل"), fm(LG.get("total_debit") or 0), fm(LG.get("total_credit") or 0), drcr(LG.get("closing") or 0))
    c = LG.get("closing") or 0
    what = (T3("Due from you", "Aap se lena hai", "آپ سے لینا ہے") if c > 0.004 else T3("Due to you", "Aap ko dena hai", "آپ کو دینا ہے") if c < -0.004
            else T3("Nothing due", "Hisaab barabar", "حساب برابر"))
    b += ("<table style='width:60%%;margin-left:auto'><tr class='tot'><td>%s</td><td class='n bal'>Rs %s</td></tr><tr><td colspan='2'>%s</td></tr></table>"
          % (T3("Closing balance", "Akhri baqaya", "آخری بقایا"), fm(abs(round(c, 2))), what))
    b += ("<p class='sub'>%s</p><div class='thanks'>%s</div>" % (T3("Please check. If anything is wrong, tell us.", "Meherbani kar ke check karein, koi ghalti ho to batayein.",
                                                                    "براہ مہربانی چیک کریں، کوئی غلطی ہو تو بتائیں۔"), L("Shukriya", "شکریہ")))
    return b


def L_(r, u):
    return L(r, u)


def print_statement(ctx):
    q = ctx.get("q") or {}

    def g(k, d=""):
        v = q.get(k)
        return (v[0] if isinstance(v, list) else v) or d
    import datetime as dt
    to = g("to", dt.date.today().isoformat())
    frm = g("from", to[:8] + "01")
    try:
        pid = int(g("party_id", "0"))
        dt.date.fromisoformat(frm); dt.date.fromisoformat(to)
    except ValueError:
        from .db import ErpError
        raise ErpError("Wrong party or date")
    db = _G["DB"]
    body = statement(db, ctx["user"], pid, frm, to, g("det") == "1")
    ctx["ctype"] = "text/html; charset=utf-8"
    out = page(body, g("print") == "1")
    return out.replace(b"</style>", ST_CSS.encode() + b"</style>", 1)


def install_routes(g):
    """POS slips in three languages, the customer statement print."""
    _G["DB"] = g["DB"]; _G["ROUTES"] = g.get("ROUTES")
    R = g.get("ROUTES") or []
    for i, rt in enumerate(R):
        if isinstance(rt, tuple) and len(rt) >= 4 and hasattr(rt[1], "pattern") and rt[0] == "GET":
            path = rt[1].pattern.strip("^$")
            if path in ("/print/pos2/(\\d+)", "/print/pos2-recv/(\\d+)") and not getattr(rt[3], "_v12u_ur", False):
                R[i] = (rt[0], rt[1], rt[2], _wrap_slip(rt[3])) + tuple(rt[4:])
    if not any(isinstance(rt, tuple) and hasattr(rt[1], "pattern") and rt[1].pattern.strip("^$") == "/print/statement" for rt in R):
        g["route"]("GET", "/print/statement", "reports")(print_statement)
