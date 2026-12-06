"""v15n: F7 payment window at the counter, and the sale price typed at the counter.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

Payment (F7):
- One bill can be paid in parts: cash, card and a bank / other account (Easypaisa, JazzCash, bank transfer ...). The ways to pay
  and their accounts are the counter's payment methods (Counter cash report > Other ways to pay).
- The cash part goes into the drawer (Cash at Counter). Each card / bank part goes straight into its own account: the bill is
  received at the counter and one entry (JV, linked to the bill) moves the card / bank parts out of Cash at Counter.
- Change is given only from cash: card + bank cannot be more than the bill. A walk-in bill must be paid in full;
  an udhaar bill may be paid in part (the rest stays on his udhaar).
- The drawer's "should have" leaves out the card / bank parts, so the closing is not short by them.
- Deleting the bill (My bills) also reverses its card / bank entry. The slip lists every part, the cash given and the change.

Sale price at the counter:
- The counter sees the purchase price of every line.
- An item with no counter rate, or whose counter rate is below the purchase price, is no longer refused: the counter types the
  sale price, and it cannot be below the purchase price. When the purchase price is not known the item still cannot be sold.
- The server checks it again when the bill is saved."""
import html
import re
import threading

from .db import ErpError, to_paisa, rs, audit

_G = {}
_TL = threading.local()
REF = "pos_pay"


def _db():
    return _G["DB"]


def _f(p):
    return f"{rs(p):,.2f}"


# ---------------------------------------------------------------- sale price typed at the counter
def _rate_issue(bk, it, counter):
    """None when the item's trouble is not its rate (e.g. not counted in the stock audit yet). Else its purchase price (paisa,
    0 = not known): the item has no counter rate, or its counter rate is below the purchase price."""
    try:
        from .auditlock import check
        check(bk.db, it)
    except ErpError:
        return None
    except Exception:
        pass
    pr, fl = bk.price(it, counter), bk.floor(it)
    if pr["price"] <= 0 or pr["price"] < fl:
        return fl
    return None


def _checked_wrap(orig):
    def _checked(bk, it, counter):
        try:
            return orig(bk, it, counter)
        except ErpError:
            if not getattr(_TL, "lenient", False):
                raise
            fl = _rate_issue(bk, it, counter)
            if not fl:
                raise
            pr = dict(bk.price(it, counter))
            pr["price"] = 0                     # no usable counter rate: the counter types the sale price (not below fl)
            return pr, fl
    _checked._v15n = True
    _checked._strict = orig
    return _checked


def _strict(fn):
    return getattr(fn, "_strict", fn)


def price_lines_wrap(orig):
    def price_lines(db, counter, lines, allow_disc):
        from . import counters as C
        from . import inventory as I
        bk = C.Book(db)
        strict = _strict(C._checked)
        for l in lines or []:
            it = C._item_by(db, l.get("barcode"), l.get("item_id"))
            try:
                strict(bk, it, counter)
                continue
            except ErpError as e:
                why = str(e)
            lab = I._label(it)
            fl = _rate_issue(bk, it, counter)
            if fl is None:
                raise ErpError(why)
            if fl <= 0:
                raise ErpError(why + " Its purchase price is not known either, so it cannot be sold with a typed rate.")
            if l.get("rate") in (None, ""):
                raise ErpError(f"Type the sale price of {lab} (purchase price Rs {_f(fl)}).")
            try:
                nr = to_paisa(l.get("rate"))
            except Exception:
                raise ErpError(f"Rate of {lab} must be a number")
            if nr < fl:
                raise ErpError(f"Rate of {lab} cannot go below its purchase price Rs {_f(fl)}")
        _TL.lenient = True
        try:
            return orig(db, counter, lines, allow_disc)
        finally:
            _TL.lenient = False
    price_lines._v15n = True
    return price_lines


def _lenient_route(fn, many=False):
    """Counter lookup / search: an item with no usable counter rate comes back with price 0 and needs_rate, instead of an error."""
    def w(ctx):
        _TL.lenient = True
        try:
            r = fn(ctx)
        finally:
            _TL.lenient = False
        rows = r if (many and isinstance(r, list)) else [r] if isinstance(r, dict) else []
        for x in rows:
            if isinstance(x, dict) and x.get("item_id") and not x.get("error") and not x.get("price"):
                x["needs_rate"] = True
                if "floor" not in x:
                    try:
                        from . import counters as C
                        it = _db().execute("SELECT * FROM item WHERE id=?", (int(x["item_id"]),)).fetchone()
                        x["floor"] = rs(C.Book(_db()).floor(it)) if it else 0
                    except Exception:
                        pass
        return r
    w._v15n = True
    return w


# ---------------------------------------------------------------- payment in parts
def _plan(db, user, b, pays):
    """Check the payment parts against the bill. Returns what the counter sale gets (cash, method, ref) and the card / bank parts."""
    from . import counters as C
    from . import ext12 as X
    methods = {m["key"]: m for m in X.pay_methods(db)}
    cash, parts = 0, []
    for p in pays:
        if not isinstance(p, dict):
            continue
        k = str(p.get("method") if p.get("method") is not None else "0").strip()
        try:
            amt = to_paisa(p.get("amount") or 0)
        except Exception:
            raise ErpError("Type the amounts in numbers")
        if amt < 0:
            raise ErpError("An amount cannot be below zero")
        if amt == 0:
            continue
        if k in ("0", "cash", ""):
            cash += amt
            continue
        m = methods.get(k)
        if not m:
            raise ErpError("This way to pay is not set up. Ask the owner to add it in Counter cash report > Other ways to pay.")
        parts.append({"m": m, "amt": amt, "ref": " ".join(str(p.get("ref") or "").split())[:30]})
    noncash = sum(x["amt"] for x in parts)
    c = C.pick_counter(db, user, b.get("counter"))
    rows = X.price_lines(db, c, b.get("lines") or [], X.may_discount(db, user, c))
    try:
        bd = to_paisa(b.get("discount") or 0)
    except Exception:
        bd = 0
    total = sum(r["amt"] for r in rows) - sum(r["disc"] for r in rows) - bd
    credit = 0
    if b.get("return_id"):
        sr = db.execute("SELECT total FROM invoice WHERE id=?", (int(b["return_id"]),)).fetchone()
        credit = sr[0] if sr else 0
    due = total - credit
    cust = b.get("party_id") not in (None, "", 0, "0")
    if parts and credit:
        raise ErpError("A bill against a return (exchange) is settled in cash only")
    if noncash > max(total if cust else due, 0):
        raise ErpError(f"Card / bank Rs {_f(noncash)} is more than the bill Rs {_f(total if cust else due)}. Change is given from cash only: "
                       "make the card / bank amount at most the bill.")
    if not cust and due > 0 and cash + noncash < due:
        raise ErpError(f"Paid Rs {_f(cash + noncash)} is less than the bill Rs {_f(due)}: Rs {_f(due - cash - noncash)} is still to be paid.")
    if not parts:
        return {"cash": rs(cash), "pm": "0", "ref": "", "parts": [], "cash_part": min(cash, total if cust else max(due, 0)), "cash_given": cash,
                "total": total, "due": due}
    if len(parts) == 1 and cash == 0:
        x = parts[0]
        return {"cash": rs(x["amt"]), "pm": x["m"]["key"], "ref": x["ref"], "parts": [], "cash_part": 0, "total": total, "due": due, "single": x}
    paid_now = min(cash + noncash, total) if cust else total
    return {"cash": rs(cash + noncash), "pm": "0", "ref": "", "parts": parts, "cash_part": max(paid_now - noncash, 0), "cash_given": cash,
            "total": total, "due": due}


def _label(parts, cash_part):
    names = (["Cash"] if cash_part > 0 else []) + [x["m"]["label"] for x in parts]
    return " + ".join(names)[:80]


def _detail(parts, cash_part):
    d = (["Cash %s" % _f(cash_part)] if cash_part > 0 else []) + ["%s %s%s" % (x["m"]["label"], _f(x["amt"]), " ref " + x["ref"] if x["ref"] else "") for x in parts]
    return "; ".join(d)[:200]


def _post_parts(db, user, inv_id, parts):
    from . import ext12 as X
    from . import acct as A
    inv = db.execute("SELECT number, total FROM invoice WHERE id=?", (inv_id,)).fetchone()
    cash_code = X.counter_accounts(db)[0]
    lines = [{"account": x["m"]["account"], "debit": rs(x["amt"]), "memo": x["m"]["label"] + (" ref " + x["ref"] if x["ref"] else "")} for x in parts]
    lines.append({"account": cash_code, "credit": rs(sum(x["amt"] for x in parts)), "memo": "card / bank part of " + inv["number"]})
    nar = "Counter bill %s Rs %s paid in parts: %s (not in the cash drawer)" % (inv["number"], _f(inv["total"]),
                                                                              ", ".join("%s Rs %s" % (x["m"]["label"], _f(x["amt"])) for x in parts))
    return A.post(db, user, X._today(), "JV", nar, lines, ref_type=REF, ref_id=inv_id, commit=False)


def _sale_wrap(fn):
    def w(ctx):
        b = ctx.get("body") or {}
        pays = b.get("payments")
        if not isinstance(pays, list):
            return fn(ctx)
        db, user = _db(), ctx["user"]
        p = _plan(db, user, b, pays)
        nb = dict(b)
        nb.pop("payments", None)
        nb.update(cash=p["cash"], pay_method=p["pm"], pay_ref=p["ref"])
        ctx["body"] = nb
        res = fn(ctx)
        if not isinstance(res, dict) or not res.get("id") or res.get("pending"):
            return res
        if p["parts"]:
            iid = res["id"]
            try:
                _post_parts(db, user["username"], iid, p["parts"])
                db.execute("UPDATE invoice SET pay_method=?, pay_ref=? WHERE id=?", (_label(p["parts"], p["cash_part"]), _detail(p["parts"], p["cash_part"]), iid))
                audit(db, user["username"], "pos.pay", "%s paid in parts: %s" % (res.get("number"), _detail(p["parts"], p["cash_part"])))
                db.commit()
            except Exception as e:
                db.rollback()
                try:
                    from . import inventory as I
                    I.void_invoice(db, user["username"], iid)
                except Exception:
                    pass
                raise ErpError("The bill could not be saved with card / bank parts, so it was not kept: %s. Try again." % e)
            res["pay_method"] = _label(p["parts"], p["cash_part"])
        res["payments"] = ([{"method": "Cash", "amount": rs(p["cash_part"])}] if p.get("cash_part") else []) + \
            [{"method": x["m"]["label"], "amount": rs(x["amt"]), "ref": x["ref"]} for x in p["parts"]]
        if p.get("single"):
            x = p["single"]
            res["payments"] = [{"method": x["m"]["label"], "amount": rs(x["amt"]), "ref": x["ref"]}]
        res["cash_given"] = rs(p.get("cash_given", p["cash_part"] if not p.get("single") else 0))
        return res
    w._v15n = True
    return w


def split_parts(db, day, username):
    """Card / bank parts of this user's walk-in and udhaar counter bills of the day: [(label, bills, paisa)]."""
    return [(r[0] or "Card / bank", r[1], r[2] or 0) for r in db.execute(
        "SELECT l.memo, COUNT(DISTINCT j.id), SUM(l.debit) FROM journal j JOIN journal_line l ON l.journal_id=j.id JOIN invoice i ON i.id=j.ref_id "
        "WHERE j.ref_type=? AND j.voided=0 AND l.debit>0 AND i.kind_note='POS' AND i.doc_type='SI' AND i.status='posted' AND i.doc_date=? AND i.created_by=? "
        "GROUP BY l.memo ORDER BY l.memo", (REF, day, username))]


def bill_parts(db, inv_id):
    return [(r[0], r[1]) for r in db.execute(
        "SELECT l.memo, l.debit FROM journal j JOIN journal_line l ON l.journal_id=j.id WHERE j.ref_type=? AND j.ref_id=? AND j.voided=0 AND l.debit>0 ORDER BY l.id",
        (REF, inv_id))]


def _summary_wrap(orig):
    def cash_summary(db, username, day=None):
        r = orig(db, username, day)
        try:
            parts = split_parts(db, r["date"], username)
        except Exception:
            parts = []
        if parts:
            x = sum(p[2] for p in parts)
            r["sales"] = round(r["sales"] - rs(x), 2)
            r["expected"] = round(r["expected"] - rs(x), 2)
            r["non_cash"] = list(r.get("non_cash") or []) + [{"method": re.sub(r" ref .*$", "", p[0]) + " (part of a bill)", "bills": p[1], "amount": rs(p[2])} for p in parts]
        return r
    cash_summary._v15n = True
    return cash_summary


def _void_wrap(orig):
    def void_invoice(*a, **k):
        res = orig(*a, **k)
        try:
            db, user = a[0], a[1]
            iid = a[2] if len(a) > 2 else k.get("invoice_id")
            from . import acct as A
            for (jid,) in db.execute("SELECT id FROM journal WHERE ref_type=? AND ref_id=? AND voided=0", (REF, int(iid))).fetchall():
                A.void(db, user if isinstance(user, str) else user["username"], jid)
        except Exception:
            pass
        return res
    for k in dir(orig):
        if k.startswith("_v1"):
            try:
                setattr(void_invoice, k, getattr(orig, k))
            except Exception:
                pass
    void_invoice._v15n = True
    return void_invoice


def _slip_wrap(fn):
    def w(ctx):
        out = fn(ctx)
        if not isinstance(out, (bytes, str)):
            return out
        try:
            iid = int(ctx["m"].group(1))
            db = _db()
            parts = bill_parts(db, iid)
            if not parts:
                return out
            inv = db.execute("SELECT * FROM invoice WHERE id=?", (iid,)).fetchone()
            s = out.decode("utf-8") if isinstance(out, bytes) else out
            s = re.sub(r"<tr><td>Paid by:.*?</tr>(<tr><td>Ref:.*?</tr>)?", "", s, count=1, flags=re.S)
            try:
                from .urdubill import two
            except Exception:
                def two(a, b):
                    return ""
            noncash = sum(p[1] for p in parts)
            paid = inv["paid"] if inv["party_id"] else inv["total"]
            cash_part = max(paid - noncash, 0)
            rows = ["<tr><td colspan='2' class='b'>Paid by:" + two("Adaigi", "ادائیگی") + "</td></tr>"]
            if cash_part:
                rows.append(f"<tr><td>&nbsp;Cash:" + two("Naqad", "نقد") + f"</td><td class='r'>{_f(cash_part)}</td></tr>")
            rows += [f"<tr><td>&nbsp;{html.escape(m)}:</td><td class='r'>{_f(a)}</td></tr>" for m, a in parts]
            q = (ctx.get("q") or {}).get("cash")
            given = q[0] if isinstance(q, list) else q
            if given and not inv["party_id"]:
                try:
                    g = to_paisa(given)
                    if g >= cash_part:
                        rows.append("<tr><td>Cash Received:" + two("Wusool hue", "وصول ہوئے") + f"</td><td class='r'>{_f(g)}</td></tr>"
                                    "<tr><td>Cash Back:" + two("Wapas", "واپس") + f"</td><td class='r'>{_f(g - cash_part)}</td></tr>")
                except Exception:
                    pass
            mark = "</table><div class='dash'></div><table><tr><td>User:"
            k = s.rfind(mark)
            if k >= 0:
                s = s[:k] + "".join(rows) + s[k:]
            return s.encode("utf-8") if isinstance(out, bytes) else s
        except Exception:
            return out
    w._v15n = True
    return w


def install(g):
    if g.get("_v15n_posf7"):
        return
    g["_v15n_posf7"] = True
    _G["DB"] = g["DB"]
    from . import counters as C
    from . import ext12 as X
    from . import inventory as I
    if not getattr(C._checked, "_v15n", False):
        C._checked = _checked_wrap(C._checked)
    if not getattr(X.price_lines, "_v15n", False):
        X.price_lines = price_lines_wrap(X.price_lines)
    if not getattr(X.cash_summary, "_v15n", False):
        X.cash_summary = _summary_wrap(X.cash_summary)
    if not getattr(I.void_invoice, "_v15n", False):
        I.void_invoice = _void_wrap(I.void_invoice)
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if getattr(fn, "_v15n", False):
            continue
        if mt == "POST" and rx.pattern == "^/api/pos2/sale$":
            R[i] = (mt, rx, perm, _sale_wrap(fn), appr, lab)
        elif mt == "GET" and rx.pattern == "^/api/counter/lookup$":
            R[i] = (mt, rx, perm, _lenient_route(fn), appr, lab)
        elif mt == "GET" and rx.pattern == "^/api/counter/search$":
            R[i] = (mt, rx, perm, _lenient_route(fn, many=True), appr, lab)
        elif mt == "GET" and rx.pattern == "^/print/pos2/(\\d+)$":
            R[i] = (mt, rx, perm, _slip_wrap(fn), appr, lab)
