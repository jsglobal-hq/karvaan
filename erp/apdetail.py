"""v17qb (+v17qd): Supervision shows every waiting entry in full, so it can be checked before it is approved (Manesh, 04-11-2026).
GET /api/approvals/<id>/detail gives, for the entry as it would be posted now:
- journal voucher / cash book: every line with its account or party (Dr / Cr, amount, memo) and each account's balance now
  and after;
- sale / purchase / return bills: party, items with bags / kg, rate, amount, stock now and after, cost, the party's balance;
- mill trip: the trip as it stands now (mill, vehicle, gatepass, purchase, every party block, profit), and what changed
  after it was sent for approval;
- void: the voucher that would be voided, line by line, and what it does to the balances;
- price change: old and new TP / M.R.P. / retail / wholesale with the cost;
- counter return: items, quantities, drawer.
And warnings: a bank or cash book going below zero, a receipt bigger than what the party owes, a supplier paid more than
owed, the same account on both sides, a transfer entered the other way round from its narration ("MBL TO UBL"), lines that
are already in a posted voucher (double entry) or wait in another entry, a void and its re-entry that must be approved
together, stock going below zero, items that never had stock (maybe the wrong item), sale below cost, prices below cost.
Read only: nothing is changed. Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import json
import re
from decimal import Decimal

from .db import ErpError, rs, qn, to_paisa, local_ts
from . import approvals as AP
from . import auth

_G = {}
MONEY_GROUPS = ("1050", "1200")            # Cash Book, Bank Accounts
BANK_WORDS = {"MBL": "MEEZAN", "MEEZAN": "MEEZAN", "UBL": "UBL", "BAHL": "BAHL", "HBL": "HBL", "JAZZ": "JAZZ", "JAZZCASH": "JAZZ",
              "JC": "JAZZ", "EASYPAISA": "EASYPAISA", "EP": "EASYPAISA", "CASH": "CASH"}


def _db():
    return _G["g"]["DB"]


def _f(p):
    return rs(p)


def _date(s, days=0):
    try:
        return (dt.date.fromisoformat(str(s)[:10]) + dt.timedelta(days=days)).isoformat()
    except Exception:
        return (dt.date.today() + dt.timedelta(days=days)).isoformat()


# ---------------------------------------------------------------- accounts and balances
def _acc(db, aid):
    r = db.execute("SELECT a.id, a.code, a.name, a.type, a.parent_id, g.code gcode, g.name gname, p.id pid, p.name pname, p.kind "
                   "FROM account a LEFT JOIN account g ON g.id=a.parent_id LEFT JOIN party p ON p.account_id=a.id WHERE a.id=?", (aid,)).fetchone()
    if not r:
        return {"id": aid, "name": "#%s" % aid, "code": "", "type": "", "group": "", "kind": "", "money": False}
    return {"id": r["id"], "code": r["code"], "name": r["pname"] or r["name"], "type": r["type"], "group": r["gname"] or "",
            "kind": r["kind"] or "", "party_id": r["pid"], "money": (r["gcode"] or "") in MONEY_GROUPS}


def _line_acc(db, l):
    """The account of one entry line: account_id, account code or party_id."""
    if l.get("party_id") not in (None, ""):
        r = db.execute("SELECT account_id FROM party WHERE id=?", (int(l["party_id"]),)).fetchone()
        return r[0] if r else None
    if l.get("account_id") not in (None, ""):
        return int(l["account_id"])
    if l.get("account") not in (None, ""):
        r = db.execute("SELECT id FROM account WHERE code=?", (str(l["account"]),)).fetchone()
        return r[0] if r else None
    return None


def _bal(db, aid):
    """Balance in paisa (debit - credit). A voided voucher and its reversing voucher are both counted: together they make 0."""
    return db.execute("SELECT COALESCE(SUM(debit),0)-COALESCE(SUM(credit),0) FROM journal_line WHERE account_id=?", (aid,)).fetchone()[0]


def _words(a, b):
    """Balance in plain words."""
    v = abs(_f(b))
    if a["kind"] == "customer":
        return "owes Rs %s" % format(v, ",.2f") if b > 0 else ("advance Rs %s (we owe him)" % format(v, ",.2f") if b < 0 else "nothing due")
    if a["kind"] in ("supplier", "transporter"):
        return "we owe Rs %s" % format(v, ",.2f") if b < 0 else ("advance Rs %s (paid more than owed)" % format(v, ",.2f") if b > 0 else "nothing due")
    if a["type"] in ("asset", "expense"):
        return ("Rs %s" % format(v, ",.2f")) if b >= 0 else ("MINUS Rs %s" % format(v, ",.2f"))
    return ("Rs %s" % format(v, ",.2f")) if b <= 0 else ("Dr Rs %s (wrong side)" % format(v, ",.2f"))


def _acc_text(a):
    t = a["name"] + (" (%s)" % a["code"] if a["code"] and not a.get("party_id") else "")
    if a.get("party_id"):
        t += " - " + (a["kind"] or "party")
    elif a["group"]:
        t += " - " + a["group"]
    return t


# ---------------------------------------------------------------- voucher lines
def _norm_lines(db, lines):
    """[{aid, d, c, memo}] in paisa, from journal voucher lines."""
    out = []
    for l in lines or []:
        if not isinstance(l, dict):
            continue
        aid = _line_acc(db, l)
        d, c = to_paisa(l.get("debit") or 0), to_paisa(l.get("credit") or 0)
        if aid is None or (not d and not c):
            continue
        out.append({"aid": aid, "d": d, "c": c, "memo": str(l.get("memo") or "").strip()})
    return out


def _cash_lines(db, b):
    """A cash book entry as voucher lines (as acct.cash_entry posts it)."""
    amt = to_paisa(b.get("amount") or 0)
    cash = _line_acc(db, {"account": b.get("cash_account")})
    other = _line_acc(db, {"party_id": b.get("party_id")}) if b.get("party_id") not in (None, "") else _line_acc(db, {"account_id": b.get("account_id")})
    memo = str(b.get("narration") or "").strip()
    if cash is None or other is None or not amt:
        return []
    if b.get("direction") == "in":
        return [{"aid": cash, "d": amt, "c": 0, "memo": memo}, {"aid": other, "d": 0, "c": amt, "memo": memo}]
    return [{"aid": other, "d": amt, "c": 0, "memo": memo}, {"aid": cash, "d": 0, "c": amt, "memo": memo}]


def _journal_lines(db, jid):
    return [{"aid": r["account_id"], "d": r["debit"], "c": r["credit"], "memo": (r["memo"] or "").strip()}
            for r in db.execute("SELECT account_id, debit, credit, memo FROM journal_line WHERE journal_id=? ORDER BY id", (jid,))]


def _keys(lines):
    return [(l["aid"], l["d"], l["c"]) for l in lines]


def _overlap(a, b):
    """How many lines of a are also in b (each line counted once)."""
    pool = list(b)
    n = 0
    for k in a:
        if k in pool:
            pool.remove(k)
            n += 1
    return n


def _lines_table(db, lines, accs):
    rows = []
    for i, l in enumerate(lines, 1):
        a = accs[l["aid"]]
        rows.append([str(i), "Dr" if l["d"] else "Cr", _acc_text(a), format(_f(l["d"] or l["c"]), ",.2f"), l["memo"]])
    return {"title": "Lines", "cols": ["#", "Dr / Cr", "Account / party", "Amount", "Memo"], "right": [3], "rows": rows}


def _effects(db, lines, accs, sign=1):
    """Each account's balance now and after (sign -1 = the lines are taken out, as a void does)."""
    ch = {}
    for l in lines:
        ch[l["aid"]] = ch.get(l["aid"], 0) + sign * (l["d"] - l["c"])
    rows, warns = [], []
    same = [aid for aid, v in ch.items() if not v]
    for aid, v in ch.items():
        if not v:
            continue
        a = accs[aid]
        now = _bal(db, aid)
        after = now + v
        rows.append([_acc_text(a), _words(a, now), _words(a, after), ("+" if v > 0 else "") + format(_f(v), ",.2f")])
        if a["money"] and after < 0 and v < 0:
            warns.append("%s goes below zero: %s. A bank or cash book cannot be minus: an entry is missing or is on the wrong account."
                         % (a["name"], _words(a, after)))
        if a["kind"] == "customer" and v < 0 and after < -100 and now >= -100:
            warns.append("%s owes only Rs %s, but Rs %s is received: he will show %s. Check the amount and the party."
                         % (a["name"], format(_f(max(now, 0)), ",.2f"), format(_f(-v), ",.2f"), _words(a, after)))
        if a["kind"] == "customer" and v < 0 and now < -100:
            warns.append("%s already has an advance (%s) and more is received: %s after this." % (a["name"], _words(a, now), _words(a, after)))
        if a["kind"] in ("supplier", "transporter") and v > 0 and after > 100 and now <= 100:
            warns.append("%s: we owe only Rs %s, but Rs %s is paid: he will show %s. Check the amount, or enter his bill first."
                         % (a["name"], format(_f(max(-now, 0)), ",.2f"), format(_f(v), ",.2f"), _words(a, after)))
    if same:
        rows.append(["%d other account(s) stay the same" % len(same), "", "", "0.00"])
    return {"title": "Balances", "cols": ["Account / party", "Now", "After approval", "Change"], "right": [3], "rows": rows}, warns


def _line_checks(db, lines, accs):
    warns = []
    by_acc = {}
    for i, l in enumerate(lines, 1):
        by_acc.setdefault(l["aid"], []).append((i, l))
    # same account on both sides with the same memo and amount: nothing moves
    for aid, ls in by_acc.items():
        dr = [(i, l) for i, l in ls if l["d"]]
        cr = [(i, l) for i, l in ls if l["c"]]
        for i, l in dr:
            for j, m in cr:
                if m["c"] == l["d"] and m["memo"] == l["memo"] and abs(i - j) == 1:
                    warns.append("Lines %d and %d: %s is on both sides (Dr and Cr Rs %s): nothing moves. The other account is missing."
                                 % (min(i, j), max(i, j), accs[aid]["name"], format(_f(l["d"]), ",.2f")))
    # "X TO Y" in the memo: money goes from X (Cr) to Y (Dr)
    for i in range(len(lines) - 1):
        a, b = lines[i], lines[i + 1]
        if a["memo"] != b["memo"] or not ((a["d"] and b["c"]) or (a["c"] and b["d"])):
            continue
        m = re.search(r"\b([A-Z]+)\s+TO\s+([A-Z]+)\b", a["memo"].upper())
        if not m or m.group(1) not in BANK_WORDS or m.group(2) not in BANK_WORDS:
            continue
        src, dst = BANK_WORDS[m.group(1)], BANK_WORDS[m.group(2)]
        dr, cr = (a, b) if a["d"] else (b, a)
        drn, crn = accs[dr["aid"]]["name"].upper(), accs[cr["aid"]]["name"].upper()
        if dst in crn and src in drn:
            warns.append("Lines %d-%d: the memo says \"%s\" (money goes out of %s into %s), but the entry is the other way round "
                         "(Dr %s / Cr %s)." % (i + 1, i + 2, a["memo"], m.group(1), m.group(2), accs[dr["aid"]]["name"], accs[cr["aid"]]["name"]))
    # a discount given to a customer put in Discount Received (income)
    for i, l in enumerate(lines, 1):
        a = accs[l["aid"]]
        if l["d"] and a["code"] == "4300":
            alt = db.execute("SELECT code, name FROM account WHERE code='5701'").fetchone()
            warns.append("Line %d: a discount we give is debited to Discount Received (income)%s." % (
                i, ("; it belongs in %s (%s)" % (alt["name"], alt["code"])) if alt else ""))
    return warns


def _dupes(db, lines, vdate, own_jid=None, pend_id=None):
    """Posted vouchers and waiting entries that already have most of these lines; paired = [(journal id, void entry no, vno)]."""
    out, notes, paired = [], [], []
    keys = _keys(lines)
    if not keys:
        return out, notes, paired
    need = max(2, (len(keys) + 1) // 2) if len(keys) > 2 else len(keys)
    hits = {}
    for aid, d, c in set(keys):
        for r in db.execute("SELECT DISTINCT l.journal_id FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND l.debit=? "
                            "AND l.credit=? AND COALESCE(j.voided,0)=0 AND j.reversal_of IS NULL AND j.vtype<>'VOID' AND j.vdate BETWEEN ? AND ?",
                            (aid, d, c, _date(vdate, -7), _date(vdate, 7))):
            if r[0] != own_jid:
                hits[r[0]] = 1
    for jid in hits:
        n = _overlap(keys, _keys(_journal_lines(db, jid)))
        if n >= need:
            j = db.execute("SELECT vno, vdate, narration FROM journal WHERE id=?", (jid,)).fetchone()
            pv = db.execute("SELECT number FROM pending WHERE status='pending' AND path=?", ("/api/journal/%d/void" % jid,)).fetchone()
            t = "%d of these %d lines are already posted in %s (%s, \"%s\")." % (n, len(keys), j["vno"], j["vdate"], (j["narration"] or "")[:60])
            if pv:
                t += " %s voids %s: approve both together, otherwise these lines are in the books twice." % (pv[0], j["vno"])
                paired.append((jid, pv[0], j["vno"]))
            else:
                t += " If this is the same money, it will be counted twice."
            out.append(t)
    for p in db.execute("SELECT id, number, path, body FROM pending WHERE status='pending' AND id<>? AND (path LIKE '/api/vouchers/%' OR path='/api/cashbook/entry')",
                        (pend_id or 0,)):
        try:
            b = json.loads(p["body"] or "{}")
        except Exception:
            continue
        ol = _cash_lines(db, b) if p["path"] == "/api/cashbook/entry" else _norm_lines(db, b.get("lines"))
        n = _overlap(keys, _keys(ol))
        if n >= need:
            notes.append("%s (also waiting) has %d of these %d lines. Approve only one of them, unless it is really two payments." % (p["number"], n, len(keys)))
    return out, notes, paired


# ---------------------------------------------------------------- items
def _item(db, iid):
    r = db.execute("SELECT * FROM item WHERE id=?", (int(iid),)).fetchone()
    if not r:
        return None
    return r


def _ilabel(it):
    return ("%s %s" % (it["name"], it["brand"] or "")).strip() + (" %g kg" % it["weight_kg"] if it["weight_kg"] else "") + " (%s)" % (it["unit"] or "")


def _stock(db, iid):
    q, v = db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(value),0), COUNT(*) FROM stock_move WHERE item_id=?", (iid,)).fetchone()[:2]
    n = db.execute("SELECT COUNT(*) FROM stock_move WHERE item_id=?", (iid,)).fetchone()[0]
    return q, v, n


def _floor(db, it):
    try:
        from . import counters as C
        return C.Book(db).floor(it)
    except Exception:
        q, v, n = _stock(db, it["id"])
        return int(v * 1000 / q) if q > 0 else 0


def _similar(db, it, limit=3):
    """Items with stock whose name starts with the same two words (when an item that never had stock is sold)."""
    w = re.findall(r"[A-Z0-9]+", (it["name"] or "").upper())
    if len(w) < 2:
        return []
    pat = "%s %s%%" % (w[0], w[1])
    out = []
    for r in db.execute("SELECT i.id, i.name, i.brand, i.weight_kg, i.unit, COALESCE(SUM(m.qty),0) q FROM item i JOIN stock_move m ON m.item_id=i.id "
                        "WHERE UPPER(i.name) LIKE ? AND i.id<>? AND i.active=1 GROUP BY i.id HAVING q>0 ORDER BY q DESC LIMIT ?", (pat, it["id"], limit)):
        out.append("%s (stock %g)" % (("%s %s" % (r["name"], r["brand"] or "")).strip(), qn(r["q"])))
    return out


def _units(it, l):
    """Quantity of a bill line in the item's units (milli)."""
    if l.get("qty") not in (None, "") and not l.get("bags") and not l.get("kg"):
        return int(Decimal(str(l.get("qty") or 0)) * 1000)
    b = Decimal(str(l.get("bags") or 0))
    k = Decimal(str(l.get("kg") or 0))
    w = Decimal(str(it["weight_kg"] or 0))
    return int((b + (k / w if (k and w) else 0)) * 1000)


INV_NAMES = {"SI": "Sale invoice", "PI": "Purchase invoice", "SR": "Sale return", "PR": "Purchase return", "VR": "Sale return to vendor"}


def _invoice(db, d, b, pv):
    t = str(b.get("type") or "")
    sign = {"SI": -1, "PR": -1, "SR": 1, "PI": 1}.get(t, 0)
    party = db.execute("SELECT * FROM party WHERE id=?", (int(b.get("party_id") or 0),)).fetchone() if b.get("party_id") not in (None, "") else None
    veh = db.execute("SELECT name FROM party WHERE id=?", (int(b.get("vehicle_id")),)).fetchone() if str(b.get("vehicle_id") or "").isdigit() else None
    gd = db.execute("SELECT name FROM godown WHERE id=?", (int(b.get("godown_id") or 0),)).fetchone() if b.get("godown_id") else None
    head = [["Bill", INV_NAMES.get(t, t)], ["Party", (party["name"] + " - " + party["kind"]) if party else "(walk-in / none)"]]
    for k, lab in (("bill_date", "Bill date (paper)"), ("date", "Entry date"), ("credit_days", "Credit days"), ("due_date", "Due date"),
                   ("vendor_inv", "Vendor bill no"), ("gatepass", "Gatepass"), ("vehicle_no", "Vehicle no"), ("fare_payer", "Fare paid by"),
                   ("narration", "Narration")):
        if b.get(k) not in (None, "", 0):
            head.append([lab, str(b.get(k))])
    if veh:
        head.append(["Vehicle", veh[0]])
    if gd:
        head.append(["Godown", gd[0]])
    if b.get("paid"):
        head.append(["Paid now", format(float(b.get("paid") or 0), ",.2f")])
    if b.get("discount"):
        head.append(["Discount", format(float(b.get("discount") or 0), ",.2f")])
    if isinstance(pv, dict) and pv.get("fare"):
        head.append(["Kiraya (fare)", format(float(pv["fare"]), ",.2f")])
    rows, warns, total = [], [], 0
    for l in b.get("lines") or []:
        it = _item(db, l.get("item_id") or 0)
        if not it:
            rows.append(["#%s" % l.get("item_id"), "", "", "", "", "", ""])
            continue
        q = _units(it, l)
        rate = to_paisa(l.get("rate") or 0)
        amt = int(Decimal(q) * rate / 1000)
        amt -= int(Decimal(amt) * Decimal(str(l.get("disc_pct") or 0)) / 100) + to_paisa(l.get("disc_amt") or 0)
        total += amt
        sq, sv, n = _stock(db, it["id"])
        after = sq + sign * q
        unit_cost = int(sv * 1000 / sq) if sq > 0 else 0
        fl = _floor(db, it) if t == "SI" else 0
        bags = ("%g" % float(l.get("bags") or 0)) if l.get("bags") else ("%g" % float(l.get("qty") or 0) if l.get("qty") else "")
        rows.append([_ilabel(it), bags, ("%g" % float(l.get("kg"))) if l.get("kg") else "", format(_f(rate), ",.2f"), format(_f(amt), ",.2f"),
                     "%g -> %g" % (qn(sq), qn(after)), format(_f(fl if t == "SI" else unit_cost), ",.2f") if (fl or unit_cost) else "-"])
        if sign < 0 and after < 0:
            warns.append("%s: stock goes below zero (%g -> %g). Its purchase is not entered yet, or the bill is on the wrong item." % (_ilabel(it), qn(sq), qn(after)))
        if t == "SI" and n == 0:
            sim = _similar(db, it)
            warns.append("%s has never had any stock (no opening, no purchase)%s. Maybe the wrong item was chosen%s." % (
                _ilabel(it), "" if (it["sale_price"] or 0) else " and has no sale price", (": items with stock: " + ", ".join(sim)) if sim else ""))
        if t == "SI" and fl and rate and rate < fl:
            warns.append("%s: sold at %s, below its cost %s (loss Rs %s)." % (_ilabel(it), format(_f(rate), ",.2f"), format(_f(fl), ",.2f"),
                                                                            format(_f(int(Decimal(q) * (fl - rate) / 1000)), ",.2f")))
    tot = to_paisa(pv["total"]) if isinstance(pv, dict) and pv.get("total") else total - to_paisa(b.get("discount") or 0)
    head.append(["Bill total", format(_f(tot), ",.2f")])
    sections = [{"title": "Items", "cols": ["Item", "Bags / qty", "Loose kg", "Rate", "Amount", "Stock now -> after", "Cost" if t != "SI" else "Lowest price (cost)"],
                 "right": [1, 2, 3, 4, 6], "rows": rows}]
    if party:
        a = _acc(db, party["account_id"])
        now = _bal(db, party["account_id"])
        ch = {"SI": tot - to_paisa(b.get("paid") or 0), "SR": -tot + to_paisa(b.get("paid") or 0),
              "PI": -tot + to_paisa(b.get("paid") or 0), "PR": tot - to_paisa(b.get("paid") or 0)}.get(t, 0)
        sections.append({"title": "Party balance", "cols": ["Party", "Now", "After approval", "Change"], "right": [3],
                         "rows": [[_acc_text(a), _words(a, now), _words(a, now + ch), ("+" if ch > 0 else "") + format(_f(ch), ",.2f")]]})
        if party["credit_limit"] and t == "SI" and now + ch > party["credit_limit"]:
            warns.append("%s goes over the credit limit Rs %s." % (party["name"], format(_f(party["credit_limit"]), ",.2f")))
        lo, hi = _date(b.get("bill_date") or b.get("date"), -3), _date(b.get("bill_date") or b.get("date"), 3)
        for r in db.execute("SELECT number, doc_date FROM invoice WHERE party_id=? AND doc_type=? AND status='posted' AND total=? AND doc_date BETWEEN ? AND ?",
                            (party["id"], t, tot, lo, hi)):
            warns.append("%s (%s) is already posted for %s with the same total Rs %s: maybe the same bill twice." % (r["number"], r["doc_date"], party["name"], format(_f(tot), ",.2f")))
    return head, sections, warns


def _vendor_return(db, b):
    """v17qe: a customer return sent straight to the mill: the party's rate, the mill's rate and the difference (5701)."""
    sale = db.execute("SELECT i.number, i.doc_date, i.party_id, p.name pname, p.account_id FROM invoice i LEFT JOIN party p ON p.id=i.party_id WHERE i.id=?",
                      (int(b.get("sale_invoice_id") or 0),)).fetchone()
    mill = db.execute("SELECT * FROM party WHERE id=?", (int(b.get("supplier_id") or 0),)).fetchone() if str(b.get("supplier_id") or "").isdigit() else None
    if not sale and str(b.get("party_id") or "").strip().isdigit():   # v17qh: old bill made before the software (no ERP bill)
        _p = db.execute("SELECT name, account_id FROM party WHERE id=?", (int(str(b["party_id"]).strip()),)).fetchone()
        if _p:
            sale = {"number": "Old bill %s" % (b.get("old_bill") or "?"), "doc_date": "before software",
                    "party_id": int(str(b["party_id"]).strip()), "pname": _p["name"], "account_id": _p["account_id"]}
    vr = {str(k): v for k, v in (b.get("vendor_rates") or {}).items()}
    head = [["Bill", "Sale return sent straight to the mill (sale return + purchase return)"],
            ["Party", sale["pname"] if sale else "(not found)"], ["Original bill", ("%s (%s)" % (sale["number"], sale["doc_date"])) if sale else "(not found)"],
            ["Mill / supplier", mill["name"] if mill else "(not chosen)"], ["Date", str(b.get("date") or "")]]
    if b.get("narration"):
        head.append(["Narration", str(b["narration"])])
    rows, warns, tp, tm = [], [], 0, 0
    for l in b.get("lines") or []:
        it = _item(db, l.get("item_id") or 0)
        if not it:
            continue
        q = _units(it, l)
        pr = to_paisa(l.get("rate") or 0)
        mr = to_paisa(l.get("mill_rate") or vr.get(str(l.get("item_id"))) or l.get("rate") or 0)
        pa = int((Decimal(q) * pr / 1000).quantize(Decimal("1")))
        ma = int((Decimal(q) * mr / 1000).quantize(Decimal("1")))
        tp += pa
        tm += ma
        rows.append([_ilabel(it), "%g" % qn(q), format(_f(pr), ",.2f"), format(_f(pa), ",.2f"), format(_f(mr), ",.2f"), format(_f(ma), ",.2f"),
                     format(_f(pa - ma), ",.2f")])
        if mr <= 0:
            warns.append("%s has no mill rate." % _ilabel(it))
    d = tp - tm
    rows.append(["Total", "", "", format(_f(tp), ",.2f"), "", format(_f(tm), ",.2f"), format(_f(d), ",.2f")])
    head += [["Party gets credit", format(_f(tp), ",.2f")], ["Mill credits us", format(_f(tm), ",.2f")],
             ["Rate difference", ("Rs %s to 5701 DISCOUNT AND RATE DIFF (%s)" % (format(_f(abs(d)), ",.2f"), "debit: our loss" if d > 0 else "credit: our gain")) if d else "none"]]
    sections = [{"title": "Items: party rate and mill rate", "cols": ["Item", "Bags / qty", "Party rate", "Party amount", "Mill rate", "Mill amount", "Difference"],
                 "right": [1, 2, 3, 4, 5, 6], "rows": rows}]
    bal = []
    if sale and sale["account_id"]:
        a = _acc(db, sale["account_id"]); now = _bal(db, sale["account_id"])
        bal.append([_acc_text(a), _words(a, now), _words(a, now - tp), format(_f(-tp), ",.2f")])
    if mill and mill["account_id"]:
        a = _acc(db, mill["account_id"]); now = _bal(db, mill["account_id"])
        bal.append([_acc_text(a), _words(a, now), _words(a, now + tm), "+" + format(_f(tm), ",.2f")])
    if bal:
        sections.append({"title": "Party balance", "cols": ["Party", "Now", "After approval", "Change"], "right": [3], "rows": bal})
    if not mill:
        warns.append("Choose the mill the goods go back to.")
    if tm and d > 0 and d * 100 > tm * 5:
        warns.append("The party gets Rs %s more than the mill gives back (%s%% of the mill amount): check both rates." % (format(_f(d), ",.2f"), round(d * 100.0 / tm, 1)))
    return head, sections, warns


# ---------------------------------------------------------------- trips
def _trip(db, d, tid, pv):
    from . import trip as T
    c = T.compute(db, tid)
    t = db.execute("SELECT * FROM trip WHERE id=?", (tid,)).fetchone()
    mill = db.execute("SELECT name, credit_days FROM party WHERE id=?", (t["mill_id"],)).fetchone()
    head = [["Trip", c["number"]], ["Date", c["date"]], ["Status", c["status"]], ["Mill", "%s (%s days credit)" % (c["mill"], t["mill_credit_days"] if t["mill_credit_days"] is not None else "-")],
            ["Vehicle", c["vehicle"] + ((" no " + t["vehicle_no"]) if (t["vehicle_no"] or "") else "")], ["Gatepass", t["gatepass"] or "(none)"],
            ["Purchase rate", c["prate_type"]], ["Kiraya per 50 kg", format(c["freight50"], ",.2f")], ["Godown", c["godown"]]]
    if t["receiver"]:
        head.append(["Godown receiver", t["receiver"]])
    if t["remarks"]:
        head.append(["Remarks", t["remarks"]])
    sec = [{"title": "Purchase from the mill", "cols": ["Item", "Bags", "Kg", "Full rate /50kg", "Cut", "Net /50kg", "Rate /bag", "Amount"], "right": [1, 2, 3, 4, 5, 6, 7],
            "rows": [[p["item"], "%g" % p["bags"], "%g" % p["kg"], format(p["full50"], ",.0f"), format(p["cut"], ",.0f"), format(p["net50"], ",.0f"),
                      format(p["rate_bag"], ",.2f"), format(p["amount"], ",.2f")] for p in c["purchase"]] +
                    [["Total", "", "%g" % c["purchase_kg"], "", "", format(c["purchase_avg50"], ",.0f"), "", format(c["purchase_amount"], ",.2f")]]}]
    for bl in c["blocks"]:
        if not bl["rows"]:
            continue
        sec.append({"title": ("To the godown" if bl["store"] else "Sale to %s" % bl["party"]) + " - %s%s" % (
            bl["rate_type"], (", %s days credit" % bl["credit_days"]) if bl["credit_days"] not in (None, "") else ""),
            "cols": ["Item", "Bags", "Kg", "Cut", "Net /50kg", "Lowest /50kg", "Rate /bag", "Amount"], "right": [1, 2, 3, 4, 5, 6, 7],
            "rows": [[r["item"], "%g" % r["bags"], "%g" % r["kg"], format(r["cut"], ",.0f"), format(r["net50"], ",.0f"), format(r.get("min50") or 0, ",.0f"),
                      format(r["rate_bag"], ",.2f"), format(r["amount"], ",.2f")] for r in bl["rows"]] +
                    [["Total", "", "%g" % bl["kg"], "", "", "", "kiraya %s" % format(bl["freight"], ",.2f"), format(bl["amount"], ",.2f")]]})
    sec.append({"title": "Account", "cols": ["", "Rs"], "right": [1], "rows": [
        ["Sales to parties", format(c["party_sales"], ",.2f")], ["Their purchase cost", format(c["party_cost"], ",.2f")],
        ["Kiraya (parties)", format(c["party_freight"], ",.2f")], ["To the godown (value)", format(c["godown_value"], ",.2f")],
        ["Net profit", format(c["net_profit"], ",.2f")]]})
    warns = [x for x in c["reasons"] if not x.startswith("Trip is ")]
    if c["status"] != "draft":
        warns.append("The trip is already %s." % c["status"])
    if c["balance_kg"]:
        warns.append("%g kg bought but not sold or sent to the godown." % c["balance_kg"])
    if c["net_profit"] <= 0 and c["party_sales"]:
        warns.append("Net profit is Rs %s: the margin does not cover the kiraya." % format(c["net_profit"], ",.2f"))
    if mill and mill["credit_days"] and t["mill_credit_days"] is not None and t["mill_credit_days"] != mill["credit_days"]:
        warns.append("Mill credit days on this trip are %s; %s's normal credit days are %s." % (t["mill_credit_days"], mill["name"], mill["credit_days"]))
    if t["gatepass"]:
        for r in db.execute("SELECT number FROM trip WHERE gatepass=? AND id<>? AND status<>'void'", (t["gatepass"], tid)):
            warns.append("Gatepass %s is also on %s." % (t["gatepass"], r[0]))
    # what changed after it was sent for approval
    if isinstance(pv, dict) and pv.get("number"):
        chg = []
        for k, lab in (("mill", "Mill"), ("vehicle", "Vehicle"), ("gatepass", "Gatepass"), ("mill_credit_days", "Mill credit days"),
                       ("purchase_amount", "Purchase total"), ("party_sales", "Sales total"), ("net_profit", "Net profit"), ("purchase_kg", "Purchase kg")):
            old = pv.get(k)
            new = t["gatepass"] if k == "gatepass" else c.get(k)
            if old is not None and str(old or "") != str(new or "") and not (isinstance(old, (int, float)) and isinstance(new, (int, float)) and abs(old - new) < 0.01):
                chg.append("%s: %s -> %s" % (lab, old if old not in ("", None) else "(none)", new if new not in ("", None) else "(none)"))
        oldp = sorted(str(bb.get("party")) for bb in pv.get("blocks") or [] if not bb.get("store") and bb.get("kg"))
        newp = sorted(str(bb["party"]) for bb in c["blocks"] if not bb["store"] and bb["kg"])
        if oldp != newp:
            chg.append("Parties: %s -> %s" % (", ".join(oldp) or "-", ", ".join(newp) or "-"))
        if chg:
            warns.append("The trip was changed after it was sent for approval (it posts as it is now): " + "; ".join(chg) + ".")
    return head, sec, warns


# ---------------------------------------------------------------- prices
def _prices(db, b):
    rows, warns = [], []
    for ch in b.get("changes") or []:
        it = _item(db, ch.get("item_id") or 0)
        if not it:
            continue
        sq, sv, n = _stock(db, it["id"])
        fl = _floor(db, it)
        cols = (("tp", "trade_price", "TP"), ("mrp", "mrp", "M.R.P."), ("retail", "sale_price", "Retail"), ("wholesale", "wholesale_price", "Wholesale"))
        cells = []
        for k, col, lab in cols:
            old = it[col] if col in it.keys() else 0
            new = ch.get(k)
            if new in (None, ""):
                cells.append(format(_f(old or 0), ",.2f"))
                continue
            newp = to_paisa(new)
            cells.append(("%s -> %s" % (format(_f(old or 0), ",.2f"), format(_f(newp), ",.2f"))) if newp != (old or 0) else format(_f(newp), ",.2f"))
            if k in ("retail", "wholesale") and fl and newp < fl:
                warns.append("%s: new %s %s is below its cost %s; the counter rules will refuse it." % (_ilabel(it), lab.lower(), format(_f(newp), ",.2f"), format(_f(fl), ",.2f")))
            if k in ("retail", "wholesale") and old and newp >= 5 * old:
                warns.append("%s: %s goes from %s to %s (%d times). Check the unit: is the item counted in pieces or boxes? Its cost is %s."
                             % (_ilabel(it), lab.lower(), format(_f(old), ",.2f"), format(_f(newp), ",.2f"), newp // old, format(_f(fl), ",.2f")))
        rows.append([_ilabel(it), "%g" % qn(sq), format(_f(fl), ",.2f")] + cells)
        for p in db.execute("SELECT number FROM pending WHERE status='pending' AND path='/api/pricetool/update' AND body LIKE ? AND id<>?",
                            ('%"item_id": ' + str(it["id"]) + ',%', _G.get("cur", 0))):
            warns.append("%s: another price change waits for it too (%s). Approve only one." % (_ilabel(it), p[0]))
    sec = [{"title": "Prices", "cols": ["Item", "Stock", "Cost (lowest price)", "TP", "M.R.P.", "Retail", "Wholesale"], "right": [1, 2, 3, 4, 5, 6], "rows": rows}]
    return [["Note", str(b.get("note") or "")]], sec, warns


def _counter_return(db, b, pv):
    head = [["Counter", str(b.get("counter") or "")], ["Cash back from drawer of", str(b.get("drawer") or "")], ["Paid back by", str(b.get("mode") or "")]]
    bill = None
    if b.get("bill_id"):
        bill = db.execute("SELECT number, doc_date FROM invoice WHERE id=?", (int(b["bill_id"]),)).fetchone()
    head.append(["Against bill", ("%s (%s)" % (bill["number"], bill["doc_date"])) if bill else "(no bill)"])
    if isinstance(pv, dict) and pv.get("total"):
        head.append(["Total", format(float(pv["total"]), ",.2f")])
    rows = []
    for l in b.get("lines") or []:
        it = _item(db, l.get("item_id") or 0)
        if not it:
            continue
        sq, sv, n = _stock(db, it["id"])
        q = int(Decimal(str(l.get("qty") or 0)) * 1000)
        rows.append([_ilabel(it), "%g" % qn(q), "%g -> %g" % (qn(sq), qn(sq + q))])
    warns = [] if bill else ["This return is not against a bill: check that these goods were really sold from this shop."]
    return head, [{"title": "Items back", "cols": ["Item", "Qty", "Stock now -> after"], "right": [1], "rows": rows}], warns


# ---------------------------------------------------------------- main
def detail(db, user, pid):
    p = AP.get(db, pid)
    _G["cur"] = pid
    if p["created_by"] != user["username"] and not (auth.can(user, "approve") or auth.can(user, "check")):
        raise ErpError("Not allowed")
    try:
        b = json.loads(p["body"] or "{}")
    except Exception:
        b = {}
    try:
        pv = json.loads(p["preview"] or "null")
        if isinstance(pv, str):
            pv = json.loads(pv)
    except Exception:
        pv = None
    path = p["path"] or ""
    pending = p["status"] == "pending"
    out = {"id": p["id"], "number": p["number"], "label": p["label"], "summary": p["summary"], "by": p["created_by"],
           "created_at": local_ts(p["created_at"]), "status": p["status"], "checked_by": (p["checked_by"] if "checked_by" in p.keys() else "") or "",
           "amount": rs(p["amount"]), "head": [], "sections": [], "warnings": [], "notes": [],
           "path": path}                                   # v17qd: the screen needs the kind of entry to offer "Edit this entry"
    if p["status"] != "pending":
        out["notes"].append("This entry is %s%s." % (p["status"], (" by %s at %s" % (p["decided_by"], p["decided_at"])) if p["decided_by"] else ""))
    try:
        if path in ("/api/vouchers/journal", "/api/cashbook/entry") or path.startswith("/api/vouchers/"):
            lines = _cash_lines(db, b) if path == "/api/cashbook/entry" else _norm_lines(db, b.get("lines"))
            accs = {l["aid"]: _acc(db, l["aid"]) for l in lines}
            out["head"] = [["Date", str(b.get("date") or "")]] + ([["Bill date (paper)", str(b["bill_date"])]] if b.get("bill_date") else []) + \
                          [["Narration", str(b.get("narration") or "")]]
            if path == "/api/cashbook/entry":
                out["head"].insert(0, ["Cash book", "Money %s" % ("received" if b.get("direction") == "in" else "paid")])
            out["head"].append(["Total", format(_f(sum(l["d"] for l in lines)), ",.2f")])
            out["sections"] = [_lines_table(db, lines, accs)]
            if pending:
                dup, notes, paired = _dupes(db, lines, b.get("date"), pend_id=p["id"])
                eff_lines = list(lines)
                for jid, vnum, vno in paired:              # a voucher that a waiting void takes out: count both, they go together
                    for l in _journal_lines(db, jid):
                        eff_lines.append({"aid": l["aid"], "d": l["c"], "c": l["d"], "memo": l["memo"]})
                        accs.setdefault(l["aid"], _acc(db, l["aid"]))
                    notes.append("The balances below count %s too (it voids %s). Approve %s and %s together." % (vnum, vno, vnum, p["number"]))
                eff, w1 = _effects(db, eff_lines, accs)
                out["sections"].append(eff)
                out["warnings"] = dup + _line_checks(db, lines, accs) + w1
                out["notes"] += notes
            else:
                out["warnings"] = _line_checks(db, lines, accs)
            if sum(l["d"] for l in lines) != sum(l["c"] for l in lines):
                out["warnings"].insert(0, "Debit and credit are not equal.")
        elif re.match(r"^/api/journal/(\d+)/void$", path):
            jid = int(re.match(r"^/api/journal/(\d+)/void$", path).group(1))
            j = db.execute("SELECT * FROM journal WHERE id=?", (jid,)).fetchone()
            if not j:
                raise ErpError("The voucher to void is not found")
            lines = _journal_lines(db, jid)
            accs = {l["aid"]: _acc(db, l["aid"]) for l in lines}
            out["head"] = [["Voids", j["vno"]], ["Voucher date", j["vdate"]], ["Made by", j["created_by"]], ["Made at", local_ts(j["created_at"])],
                           ["Narration", j["narration"] or ""], ["Total", format(_f(sum(l["d"] for l in lines)), ",.2f")]]
            if j["voided"] and pending:
                out["warnings"].append("%s is already voided." % j["vno"])
            t = _lines_table(db, lines, accs)
            t["title"] = "Lines of %s (to be voided)" % j["vno"]
            out["sections"] = [t]
            keys = _keys(lines)
            need = max(2, (len(keys) + 1) // 2) if len(keys) > 2 else len(keys)
            again = []
            for q in db.execute("SELECT id, number, path, body, status FROM pending WHERE id<>? AND (path LIKE '/api/vouchers/%' OR path='/api/cashbook/entry') "
                                "AND status IN ('pending','approved') AND created_at>=?", (p["id"], j["created_at"])):
                try:
                    qb = json.loads(q["body"] or "{}")
                except Exception:
                    continue
                ol = _cash_lines(db, qb) if q["path"] == "/api/cashbook/entry" else _norm_lines(db, qb.get("lines"))
                n = _overlap(keys, _keys(ol))
                if n >= need:
                    again.append((q["number"], q["status"], n, len(ol)))
            eff_lines = [{"aid": l["aid"], "d": l["c"], "c": l["d"], "memo": l["memo"]} for l in lines]
            waiting = [a for a in again if a[1] == "pending"]
            if pending and len(waiting) == 1:
                qb = json.loads(db.execute("SELECT body, path FROM pending WHERE number=?", (waiting[0][0],)).fetchone()[0] or "{}")
                qp = db.execute("SELECT path FROM pending WHERE number=?", (waiting[0][0],)).fetchone()[0]
                for l in (_cash_lines(db, qb) if qp == "/api/cashbook/entry" else _norm_lines(db, qb.get("lines"))):
                    eff_lines.append(l)
                    accs.setdefault(l["aid"], _acc(db, l["aid"]))
            if pending:
                eff, w1 = _effects(db, eff_lines, accs)
                eff["title"] = "Balances (this void%s)" % ((" together with " + waiting[0][0]) if len(waiting) == 1 else ": these lines come out of the books")
                out["sections"].append(eff)
            else:
                w1 = []
            for num, st, n, tot in again:
                if st == "pending":
                    out["notes"].append("%s (waiting) enters %d of these lines again (%d lines in all): it is the corrected copy. Approve this void and %s together."
                                        % (num, n, tot, num))
                else:
                    out["notes"].append("%s (already approved) has %d of these lines: until this void is approved, they are in the books twice." % (num, n))
            if not again and pending:
                out["notes"].append("No other entry enters these lines again: approving takes them out of the books.")
            out["warnings"] += w1
        elif path == "/api/returns/vendor":            # v17qe: customer return sent straight to the mill
            out["head"], out["sections"], out["warnings"] = _vendor_return(db, b)
        elif path == "/api/invoices" or path.startswith("/api/returns"):
            out["head"], out["sections"], out["warnings"] = _invoice(db, out, b, pv)
        elif re.match(r"^/api/trips/(\d+)/post$", path):
            out["head"], out["sections"], out["warnings"] = _trip(db, out, int(re.match(r"^/api/trips/(\d+)/post$", path).group(1)), pv)
        elif path == "/api/pricetool/update" or path.startswith("/api/prices"):
            out["head"], out["sections"], out["warnings"] = _prices(db, b)
        elif re.match(r"^/api/pos\d*/return$", path):
            out["head"], out["sections"], out["warnings"] = _counter_return(db, b, pv)
        else:
            out["head"] = [[k, json.dumps(v) if isinstance(v, (dict, list)) else str(v)] for k, v in b.items()]
    except ErpError as e:
        out["warnings"].append(str(e))
    except Exception as e:
        out["warnings"].append("The full detail could not be worked out (%s). The entry text is above." % (e.__class__.__name__,))
    if not pending:                     # decided: the checks against today's books would only find the entry itself
        out["warnings"] = []
        out["sections"] = [x for x in out["sections"] if not str(x.get("title", "")).startswith(("Balances", "Party balance"))]
        for s in out["sections"]:       # v17qd: a decided entry is already in the stock (or never will be): show the stock as it is now
            cols = list(s.get("cols") or [])
            if "Stock now -> after" in cols:
                k = cols.index("Stock now -> after")
                s["cols"] = cols[:k] + ["Stock now"] + cols[k + 1:]
                for r in s.get("rows") or []:
                    if len(r) > k and isinstance(r[k], str) and " -> " in r[k]:
                        r[k] = r[k].split(" -> ")[0]
        return out
    if isinstance(pv, dict):
        for w in pv.get("warnings") or []:
            if w not in out["warnings"]:
                out["warnings"].append(w)
    return out


def api_detail(ctx):
    return detail(_db(), ctx["user"], int(ctx["m"].group(1)))


# ---------------------------------------------------------------- admin: edit an entry that waits for approval
EDITABLE = ("/api/vouchers/journal", "/api/cashbook/entry", "/api/invoices", "/api/pricetool/update")
KEEP = {"/api/vouchers/journal": ("date", "narration", "lines", "bill_date"),
        "/api/cashbook/entry": ("direction", "amount", "cash_account", "narration", "party_id", "account_id"),
        "/api/invoices": ("party_id", "lines", "credit_days", "narration", "discount", "paid", "vehicle_id", "fare_payer", "due_date", "vendor_inv", "gatepass"),
        "/api/pricetool/update": ("changes", "note")}


def _only_admin(u):
    if not any(x in ("admin", "owner") for x in str(u.get("role") or "").split("+")):
        raise ErpError("Only the admin / owner can edit an entry")


class _NC:
    """Every commit inside is held back: one commit at the end, or one rollback."""
    def __init__(self, db):
        self._db = db

    def commit(self):
        pass

    def __getattr__(self, k):
        return getattr(self._db, k)


def edit_pending(user, pid, newb, note=""):
    g = _G["g"]
    db = g["DB"]
    _only_admin(user)
    p = AP.get(db, pid)
    if p["status"] != "pending":
        raise ErpError("%s is already %s" % (p["number"], p["status"]))
    path = p["path"] or ""
    if re.match(r"^/api/trips/\d+/post$", path):
        raise ErpError("A mill trip waits as a draft: change it on the trip screen (Mill Direct Trip), it posts as it is when approved")
    if path not in EDITABLE:
        raise ErpError("This kind of entry cannot be edited here: reject it with the reason, the maker makes it again")
    old = json.loads(p["body"] or "{}")
    body = dict(old)
    for k in KEEP[path]:
        if k in (newb or {}):
            body[k] = newb[k]
    if path == "/api/cashbook/entry":
        if body.get("party_id") not in (None, ""):
            body.pop("account_id", None)
        elif body.get("account_id") not in (None, ""):
            body.pop("party_id", None)
    if body == old:
        raise ErpError("Nothing was changed")
    fn, m = g["_find"](p["method"], path)
    mk = db.execute("SELECT username, role, full_name FROM user WHERE username=?", (p["created_by"],)).fetchone()
    maker = dict(mk) if mk else {"username": p["created_by"], "role": "staff", "full_name": ""}
    from urllib.parse import parse_qs
    c2 = {"m": m, "q": parse_qs(p["query"] or ""), "body": body, "raw": b"", "headers": {}, "user": maker, "tok": None, "approving": True}
    try:
        preview = g["_dry_run"](fn, c2)                 # the changed entry must post: errors show now, nothing is saved
    except ErpError as e:
        raise ErpError("Not saved: with this change the entry would not post: %s" % e)
    if not isinstance(preview, dict):
        preview = {}
    old_sum = p["summary"] or ""
    summary = AP.describe(db, p["label"], body, preview)
    tag = " | Edited by %s" % user["username"]
    db.execute("UPDATE pending SET body=?, summary=?, amount=?, fingerprint=?, preview=?, last_error='' WHERE id=? AND status='pending'",
               (json.dumps(body), (summary + tag)[:2000], AP.amount_of(body, preview), AP.fingerprint(p["method"], path, p["query"], body),
                json.dumps(preview, default=str)[:4000], pid))
    from .db import audit
    audit(db, user["username"], "approval.edit", "%s edited%s. Was: %s" % (p["number"], (" (" + note.strip()[:80] + ")") if (note or "").strip() else "", old_sum[:300]))
    db.commit()
    return {"ok": True, "number": p["number"], "summary": summary}


def api_edit(ctx):
    b = ctx.get("body") or {}
    return edit_pending(ctx["user"], int(ctx["m"].group(1)), b.get("body") or {}, b.get("note") or "")


# ---------------------------------------------------------------- admin: edit a posted journal voucher / receipt / payment (same number)
JV_TYPES = ("JV", "RV", "PV")
LINKED = (("invoice", "journal_id", "a bill"), ("chalan", "journal_id", "a delivery chalan"), ("freight", "journal_id", "freight / kiraya"),
          ("pdc", "journal_id", "a post dated cheque"), ("allocation", "journal_id", "bills (receipt set against bills)"), ("grn", "journal_id", "a GRN"),
          ("counter_cash", "journal_id", "the counter cash"), ("pos_receipt", "journal_id", "a counter receipt"), ("short_settle", "journal_id", "a purchase settlement"),
          ("pay_run", "journal_id", "payroll"), ("wage_entry", "journal_id", "payroll"), ("drv_fare", "journal_id", "driver fare"), ("stock_doc", "journal_id", "a stock entry"))


def _tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def jv_why_not(db, j):
    if j["voided"]:
        return "%s is voided" % j["vno"]
    if j["reversal_of"] or j["vtype"] == "VOID":
        return "A void entry cannot be edited"
    if j["vtype"] not in JV_TYPES:
        return "%s is made by a bill or another screen: edit it there" % j["vno"]
    if j["ref_type"] not in (None, ""):
        return "%s was made by %s: change it there" % (j["vno"], j["ref_type"])
    T = _tables(db)
    for t, c, what in LINKED:
        if t in T and db.execute("SELECT 1 FROM %s WHERE %s=? LIMIT 1" % (t, c), (j["id"],)).fetchone():
            return "%s is joined to %s: remove that first, then edit" % (j["vno"], what)
    for t in ("allocation", "pdc_bill"):
        if t in T and db.execute("SELECT 1 FROM %s WHERE bill_line_id IN (SELECT id FROM journal_line WHERE journal_id=?) LIMIT 1" % t, (j["id"],)).fetchone():
            return "Payments are set against %s: remove them first, then edit" % j["vno"]
    return ""


def _jv_find(db, number=None, jid=None):
    if jid:
        j = db.execute("SELECT * FROM journal WHERE id=?", (int(jid),)).fetchone()
    else:
        n = str(number or "").strip().upper()
        if not n:
            raise ErpError("Write the voucher number (JV-000057)")
        j = db.execute("SELECT * FROM journal WHERE UPPER(vno)=? ORDER BY voided, id DESC LIMIT 1", (n,)).fetchone()
    if not j:
        raise ErpError("Voucher not found: %s" % (number or jid))
    return j


def jv_load(db, number=None, jid=None):
    j = _jv_find(db, number, jid)
    lines = []
    for l in db.execute("SELECT * FROM journal_line WHERE journal_id=? ORDER BY id", (j["id"],)):
        a = _acc(db, l["account_id"])
        lines.append({"account_id": l["account_id"], "party_id": a.get("party_id"), "name": _acc_text(a), "debit": rs(l["debit"]), "credit": rs(l["credit"]),
                      "memo": l["memo"] or "", "due_date": l["due_date"] or ""})
    return {"id": j["id"], "vno": j["vno"], "vdate": j["vdate"], "vtype": j["vtype"], "narration": j["narration"] or "", "created_by": j["created_by"],
            "created_at": local_ts(j["created_at"]), "approved_by": j["approved_by"] if "approved_by" in j.keys() else "", "lines": lines, "why_not": jv_why_not(db, j)}


def jv_edit(user, jid, lines, narration, note=""):
    from . import acct as A
    from .db import audit
    db = _G["g"]["DB"]
    _only_admin(user)
    j = _jv_find(db, jid=jid)
    w = jv_why_not(db, j)
    if w:
        raise ErpError(w)
    new = []
    for l in lines or []:
        d, c = float(l.get("debit") or 0), float(l.get("credit") or 0)
        if not d and not c:
            continue
        x = {"debit": d, "credit": c, "memo": str(l.get("memo") or "")[:200]}
        if l.get("party_id") not in (None, ""):
            x["party_id"] = int(l["party_id"])
        elif l.get("account_id") not in (None, ""):
            x["account_id"] = int(l["account_id"])
        else:
            raise ErpError("Every line needs an account or party")
        if l.get("due_date"):
            x["due_date"] = l["due_date"]
        new.append(x)
    oldk = sorted((l["account_id"], l["debit"], l["credit"], (l["memo"] or "").strip()) for l in db.execute("SELECT * FROM journal_line WHERE journal_id=?", (j["id"],)))
    newk = sorted((_line_acc(db, x), to_paisa(x["debit"]), to_paisa(x["credit"]), x["memo"].strip()) for x in new)
    if oldk == newk and (narration or "") == (j["narration"] or ""):
        raise ErpError("Nothing was changed")
    num = j["vno"]
    old_total = db.execute("SELECT COALESCE(SUM(debit),0) FROM journal_line WHERE journal_id=?", (j["id"],)).fetchone()[0]
    nc = _NC(db)
    try:
        rid = A.void(nc, user["username"], j["id"])
        nid = A.post(nc, user["username"], j["vdate"], j["vtype"], narration, new, commit=False)
        tmp = db.execute("SELECT vno FROM journal WHERE id=?", (nid,)).fetchone()[0]
        db.execute("UPDATE journal SET vno=? WHERE id=?", (tmp + "~", nid))     # the old version takes the new number: no number is skipped
        db.execute("UPDATE journal SET vno=?, narration=? WHERE id=?", (tmp, ((j["narration"] + " | ") if j["narration"] else "") +
                                                                          "Old version of %s (edited, the new one keeps the number)" % num, j["id"]))
        db.execute("UPDATE journal SET vno=? WHERE id=?", (num, nid))
        db.execute("UPDATE journal SET narration=? WHERE id=?", ("Void of %s (old version of %s, edited)" % (tmp, num), rid))
        db.execute("UPDATE journal SET created_by=? WHERE id=?", (j["created_by"] or user["username"], nid))     # still the maker's entry
        if "approved_by" in j.keys():
            db.execute("UPDATE journal SET approved_by=? WHERE id=?", (user["username"], nid))
        for p in db.execute("SELECT id, result FROM pending WHERE status='approved' AND path IN ('/api/vouchers/journal', '/api/cashbook/entry') "
                            "AND result LIKE ?", ("%" + str(j["id"]) + "%",)).fetchall():
            try:
                r = json.loads(p["result"] or "{}")
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("id") == j["id"]:              # the approved entry now opens the edited voucher
                r["id"], r["edited_from"] = nid, j["id"]
                db.execute("UPDATE pending SET result=? WHERE id=?", (json.dumps(r), p["id"]))
        new_total = db.execute("SELECT COALESCE(SUM(debit),0) FROM journal_line WHERE journal_id=?", (nid,)).fetchone()[0]
        audit(db, user["username"], "journal.edit", "%s edited: Rs %s -> Rs %s, old version kept as voided %s%s" % (
            num, format(rs(old_total), ",.2f"), format(rs(new_total), ",.2f"), tmp, (" (" + note.strip()[:80] + ")") if (note or "").strip() else ""))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"ok": True, "id": nid, "number": num, "old_copy": tmp, "old_total": rs(old_total), "total": rs(new_total)}


def jv_check(db, jid, lines, narration=""):
    """What the edit does, before it is saved: the old and new lines, each balance now and after, warnings. Nothing is saved."""
    j = _jv_find(db, jid=jid)
    w = jv_why_not(db, j)
    if w:
        raise ErpError(w)
    old = _journal_lines(db, j["id"])
    new = _norm_lines(db, lines)
    for i, l in enumerate(lines or [], 1):
        if isinstance(l, dict) and (to_paisa(l.get("debit") or 0) or to_paisa(l.get("credit") or 0)) and _line_acc(db, l) is None:
            raise ErpError("Line %d: choose the account / party" % i)
    td, tc = sum(l["d"] for l in new), sum(l["c"] for l in new)
    warns = []
    if len(new) < 2:
        warns.append("An entry needs at least two lines")
    if td != tc:
        warns.append("Debit Rs %s and credit Rs %s are not equal" % (format(_f(td), ",.2f"), format(_f(tc), ",.2f")))
    accs = {}
    for l in old + new:
        accs.setdefault(l["aid"], _acc(db, l["aid"]))
    both = [dict(l, d=l["c"], c=l["d"]) for l in old] + new          # the old lines taken out, the new ones put in
    eff, ew = _effects(db, both, accs)
    eff["title"] = "Balances (only the accounts that change)"
    eff["cols"] = ["Account / party", "Now", "After the change", "Change"]
    warns += ew + _line_checks(db, new, accs)
    dup, _, _ = _dupes(db, new, j["vdate"], own_jid=j["id"])
    warns += dup
    o = _lines_table(db, old, accs)
    o["title"] = "Old lines (%s, Rs %s)" % (j["vno"], format(_f(sum(l["d"] for l in old)), ",.2f"))
    n = _lines_table(db, new, accs)
    n["title"] = "New lines (Rs %s)" % format(_f(td), ",.2f")
    return {"vno": j["vno"], "ok": td == tc and len(new) >= 2, "warnings": warns, "sections": [o, n, eff]}


def api_jv_check(ctx):
    _only_admin(ctx["user"])
    b = ctx.get("body") or {}
    return jv_check(_db(), int(ctx["m"].group(1)), b.get("lines") or [], b.get("narration") or "")


def api_jv_load(ctx):
    _only_admin(ctx["user"])
    q = ctx.get("q") or {}
    num = (q.get("number") or [""])[0]
    jid = (q.get("id") or [""])[0]
    return jv_load(_db(), number=num, jid=int(jid) if str(jid).isdigit() else None)


def api_jv_edit(ctx):
    b = ctx.get("body") or {}
    return jv_edit(ctx["user"], int(ctx["m"].group(1)), b.get("lines") or [], b.get("narration") or "", b.get("note") or "")


def install(g):
    if g.get("_v17qb_apdetail"):
        return
    g["_v17qb_apdetail"] = True
    _G["g"] = g
    g["route"]("GET", "/api/approvals/(\\d+)/detail", "any")(api_detail)
    g["route"]("POST", "/api/approvals/(\\d+)/edit", "approve")(api_edit)
    g["route"]("GET", "/api/jvedit/load", "void")(api_jv_load)
    g["route"]("POST", "/api/jvedit/(\\d+)/check", "void")(api_jv_check)
    g["route"]("POST", "/api/jvedit/(\\d+)", "void")(api_jv_edit)
    from .counters import ui_file
    g["route"]("GET", "/ui/(apdetail\\.js|oldret\\.js)")(ui_file)   # v17qh: oldret.js (old bill option on the mill return)
