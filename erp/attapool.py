"""v18i: atta stock in KG - the bag sizes of one atta brand share one stock (automatic palti).

Manesh, 20-11-2026: "sultan atta ... total kgs stock mein mila sakeinge baki bags ko palti krte rehte hain jese ke 50kg se 40kg
convert krdya tbhi minus hojata hai" / "han sb atton ke liye krdo".

- An atta pool = the bag items named ATTA of one brand (10, 20, 40, 50 kg ...) and that brand's loose atta (kg), e.g. SULTAN:
  ATTA SULTAN 10 / 20 / 40 / 50 kg + SULTAN ATTA LOOSE. Each size stays its own item (its own rate, its own lines on the bill).
- When a sale (or a purchase return) takes more of one size than that godown has, the ERP first makes the palti itself: the KG
  that is missing comes from the other sizes of the same brand in that godown (loose first, then the size with the most KG),
  at their cost. Two stock moves (doc type PALTI, the bill's id), no money entry: the value only moves inside the stock.
  So a size never goes below zero while the brand has KG, and the sale is never "without stock".
- The evening count: when a count list with atta is posted, the sizes are netted first (counted more of one size, less of another
  = a palti), so only the brand's real KG difference becomes a stock adjustment.
- Once, at install: the sizes already below zero are made good the same way, and the sales of them that waited for a purchase
  bill (short_sale) get their cost from that palti, like a purchase would (short_settle with no purchase bill, one JV).
- Setting palti_on = 0 stops it.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import re
import sys
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from .db import audit, setting, rs
from . import inventory as I

HEAL_KEY = "attapool_heal_v18i"


def _today():
    return dt.date.today().isoformat()


def _nm(s):
    return " ".join(str(s or "").upper().split())


def on(db):
    return str(setting(db, "palti_on", "1") or "1").strip() != "0"


def pools(db):
    """{brand: {item_id: kg per unit}} for every atta brand with two or more bag sizes; loose atta of the brand at 1 kg per unit."""
    rows = db.execute("SELECT id, name, brand, unit, weight_kg FROM item WHERE active=1").fetchall()
    bags = {}
    for r in rows:
        nm, br = _nm(r["name"]), _nm(r["brand"])
        if (r["unit"] or "") == "bag" and (r["weight_kg"] or 0) > 0 and br and re.match(r"^AA?TT?A\b", nm) and "LOOSE" not in nm:
            bags.setdefault(br, {})[r["id"]] = Decimal(str(r["weight_kg"]))
    out = {}
    for br, m in bags.items():
        if len(m) < 2:
            continue
        for r in rows:
            nm = _nm(r["name"])
            if (r["unit"] or "") == "kg" and "LOOSE" in nm and re.search(r"\bAA?TT?A\b", nm) and (br in nm or _nm(r["brand"]) == br):
                m[r["id"]] = Decimal(1)
        out[br] = m
    return out


def member_map(P):
    return {iid: br for br, m in P.items() for iid in m}


def _label(db, iid):
    r = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
    return I._label(r) if r else str(iid)


def _move(db, iid, gid, qty, value, date, doc_id, note):
    cur = db.execute("INSERT INTO stock_move(item_id,godown_id,qty,value,mdate,doc_type,doc_id,note) VALUES(?,?,?,?,?,?,?,?)",
                     (iid, gid, qty, value, date, "PALTI", doc_id, note))
    return cur.lastrowid


def palti(db, gid, src, w_src, tgt, w_tgt, kg, date, doc_id=0, why=""):
    """Move `kg` of atta from item src to item tgt in godown gid at src's cost. Returns (src_milli, tgt_milli, value, move ids)."""
    src_m = int((kg * 1000 / w_src).to_integral_value(rounding=ROUND_CEILING))
    tgt_m = int((kg * 1000 / w_tgt).to_integral_value(rounding=ROUND_HALF_UP))
    if src_m <= 0 or tgt_m <= 0:
        return 0, 0, 0, []
    val = I.cost_of(db, src, src_m) or I.last_cost(db, src, src_m)
    note = "Palti %s kg: %s -> %s%s" % (f"{kg.normalize():f}", _label(db, src), _label(db, tgt), (" " + why) if why else "")
    ids = [_move(db, src, gid, -src_m, -val, date, doc_id, note), _move(db, tgt, gid, tgt_m, val, date, doc_id, note)]
    return src_m, tgt_m, val, ids


def cover(db, gid, date, needs, P=None, doc_id=0, why=""):
    """Make good every pooled item of `needs` ({item_id: milli going out now}) that this godown is short of, from its brand's
    other sizes. Returns [(tgt, tgt_milli, value, move ids)]."""
    P = P if P is not None else pools(db)
    mm = member_map(P)
    done = []
    for tgt, need in needs.items():
        br = mm.get(tgt)
        if not br:
            continue
        m = P[br]
        short = need - I.on_hand(db, tgt, gid)
        if short <= 0:
            continue
        kg_left = Decimal(short) * m[tgt] / 1000
        srcs = []
        for s, w in m.items():
            if s == tgt:
                continue
            avail = I.on_hand(db, s, gid) - needs.get(s, 0)
            if avail > 0:
                srcs.append((1 if w == 1 else 0, -(Decimal(avail) * w), s, w, avail))   # bags first (the most KG), loose last
        for _, _, s, w, avail in sorted(srcs):
            if kg_left <= 0:
                break
            take = min(Decimal(avail) * w / 1000, kg_left)
            sm, tm, val, ids = palti(db, gid, s, w, tgt, m[tgt], take, date, doc_id, why)
            if tm:
                done.append((tgt, tm, val, ids))
                kg_left -= take
    return done


# ---------------------------------------------------------------- at the sale
def _ci_wrap(orig):
    def create_invoice(db, user, doc_type, *a, **k):
        made = []
        if doc_type in ("SI", "PR") and k.get("vr_mill") is None:
            try:
                date = a[0] if len(a) > 0 else k.get("date")
                gid = a[1] if len(a) > 1 else k.get("godown_id")
                lines = a[2] if len(a) > 2 else k.get("lines")
                if lines and gid and on(db):
                    P = pools(db)
                    mm = member_map(P)
                    needs = {}
                    for l in lines:
                        if isinstance(l, dict) and l.get("item_id") and int(l["item_id"]) in mm:
                            it = I._item(db, int(l["item_id"]))
                            needs[it["id"]] = needs.get(it["id"], 0) + I.qty_of(it, l)
                    if needs:
                        db.execute("SAVEPOINT v18i_palti")
                        try:
                            made = cover(db, int(gid), I._date(date) if hasattr(I, "_date") else (date or _today()), needs, P,
                                         0, "(%s)" % ("sale" if doc_type == "SI" else "purchase return"))
                            db.execute("RELEASE v18i_palti")
                        except Exception:
                            db.execute("ROLLBACK TO v18i_palti")
                            db.execute("RELEASE v18i_palti")
                            made = []
                            raise
            except Exception as e:
                sys.stderr.write("v18i palti skipped: %r\n" % (e,))
                made = []
        res = orig(db, user, doc_type, *a, **k)
        if made and isinstance(res, dict) and res.get("id"):
            try:
                ids = [i for _, _, _, x in made for i in x]
                db.execute("UPDATE stock_move SET doc_id=?, note=note || ?, mdate=COALESCE((SELECT doc_date FROM invoice WHERE id=?), mdate) WHERE id IN (%s)"
                           % ",".join("?" * len(ids)), [res["id"], " for " + str(res.get("number") or ""), res["id"]] + ids)
                audit(db, user if isinstance(user, str) else (user or {}).get("username", ""), "stock.palti",
                      "%s: %d palti (atta sizes) before the %s" % (res.get("number") or "", len(made), "sale" if doc_type == "SI" else "return"))
                if k.get("commit", True):
                    db.commit()
            except Exception as e:
                sys.stderr.write("v18i palti link failed: %r\n" % (e,))
        return res
    create_invoice._v18i = True
    return create_invoice


# ---------------------------------------------------------------- at the count
def net_count(db, user, sid):
    """A submitted count list: counted more of one atta size and less of another of the same brand = a palti; the book
    stock of those lines follows it, so the count only adjusts the brand's real KG difference."""
    from . import stockcount as SC
    s = db.execute("SELECT * FROM count_sheet WHERE id=?", (int(sid),)).fetchone()
    if not s or s["status"] != "submitted" or not on(db):
        return 0
    P = pools(db)
    mm = member_map(P)
    short = SC._open_short(db, s["godown_id"])
    lines = [r for r in db.execute("SELECT id, item_id, counted, sys_qty, status FROM count_line WHERE sheet_id=?", (s["id"],)).fetchall()
             if r["item_id"] in mm and r["counted"] is not None and r["sys_qty"] is not None and r["item_id"] not in short]
    n = 0
    for br in {mm[r["item_id"]] for r in lines}:
        m = P[br]
        L = [r for r in lines if mm[r["item_id"]] == br]
        plus = [[r, Decimal(r["counted"] - r["sys_qty"]) * m[r["item_id"]] / 1000] for r in L if r["counted"] > r["sys_qty"]]
        minus = [[r, Decimal(r["sys_qty"] - r["counted"]) * m[r["item_id"]] / 1000] for r in L if r["counted"] < r["sys_qty"]]
        for p in plus:
            for q in minus:
                if p[1] <= 0:
                    break
                if q[1] <= 0:
                    continue
                kg = min(p[1], q[1])
                src, tgt = q[0]["item_id"], p[0]["item_id"]
                sm, tm, val, ids = palti(db, s["godown_id"], src, m[src], tgt, m[tgt], kg, _today(), s["id"], "(count %s)" % s["number"])
                if not tm:
                    continue
                db.execute("UPDATE count_line SET sys_qty=sys_qty-? WHERE id=?", (sm, q[0]["id"]))
                db.execute("UPDATE count_line SET sys_qty=sys_qty+? WHERE id=?", (tm, p[0]["id"]))
                p[1] -= kg
                q[1] -= kg
                n += 1
    if n:
        audit(db, user["username"] if isinstance(user, dict) else str(user), "stock.palti", "%s: %d palti between atta sizes before posting the count" % (s["number"], n))
    return n


def _post_wrap(orig):
    def post(db, user, sid, b):
        try:
            net_count(db, user, sid)
        except Exception as e:
            sys.stderr.write("v18i count palti skipped: %r\n" % (e,))
        return orig(db, user, sid, b)
    post._v18i = True
    return post


# ---------------------------------------------------------------- once: today's minus and the sales that waited
def settle_shorts(db, user, iid, gid, qty_milli, date):
    """The sales of this item made without stock get their cost from the palti that covered them (as a purchase would).
    Returns (lines settled, cost difference)."""
    left, n, total = qty_milli, 0, 0
    for row in db.execute("SELECT s.*, i.number FROM short_sale s JOIN invoice i ON i.id=s.invoice_id WHERE s.item_id=? AND s.godown_id=? "
                          "AND s.status='open' AND i.status='posted' ORDER BY i.doc_date, s.id", (iid, gid)).fetchall():
        if left <= 0:
            break
        try:
            back = I._returned(db, row["invoice_id"], iid) or 0
        except Exception:
            back = 0
        e = max(0, min(row["qty_open"], row["qty"] - back))
        if e <= 0:
            continue
        take = min(e, left)
        given = int(Decimal(row["cost"]) * take / row["qty"]) if row["qty"] else 0
        true = I.cost_of(db, iid, take) or I.last_cost(db, iid, take)
        if not true:
            continue
        diff = true - given
        if diff:
            I._move(db, iid, gid, 0, -diff, date, "SHORT", row["invoice_id"], "cost of %s (sold before the atta palti)" % row["number"])
            db.execute("UPDATE invoice_line SET cost=cost+? WHERE id=?", (diff, row["line_id"]))
        db.execute("INSERT INTO short_settle(short_id,pi_id,qty,cost_true,cost_given,diff,godown_id,sdate) VALUES(?,?,?,?,?,?,?,?)",
                   (row["id"], None, take, true, given, diff, gid, date))
        db.execute("UPDATE short_sale SET qty_open=?, status=? WHERE id=?", (row["qty_open"] - take, "settled" if e - take <= 0 else "open", row["id"]))
        left -= take; n += 1; total += diff
    return n, total


def heal(db, user="ERP"):
    if setting(db, HEAL_KEY, "") or not on(db):
        return None
    from . import acct as A
    P = pools(db)
    td = _today()
    moved, settled, total = 0, 0, 0
    for (gid,) in db.execute("SELECT id FROM godown WHERE active=1 ORDER BY id").fetchall():
        for br, m in P.items():
            got = cover(db, gid, td, {iid: 0 for iid in m}, P, 0, "(minus made good)")
            moved += len(got)
            per = {}
            for tgt, tm, val, ids in got:
                per[tgt] = per.get(tgt, 0) + tm
            for tgt, tm in per.items():
                n, d = settle_shorts(db, user, tgt, gid, tm, td)
                settled += n; total += d
    if total:
        lines = ([{"account": "5100", "debit": rs(total)}, {"account": "1410", "credit": rs(total)}] if total > 0
                 else [{"account": "1410", "debit": rs(-total)}, {"account": "5100", "credit": rs(-total)}])
        jid = A.post(db, user, td, "JV", "Cost of atta sold before the size palti (v18i)", lines, ref_type="short_sale", ref_id=None, commit=False)
        db.execute("UPDATE short_settle SET journal_id=? WHERE pi_id IS NULL AND journal_id IS NULL AND sdate=?", (jid, td))
    db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES(?,?)", (HEAL_KEY, dt.datetime.now().isoformat()[:19]))
    if moved or settled:
        audit(db, user, "stock.palti", "Atta sizes in minus made good: %d palti, %d sales settled (cost difference Rs %s)" % (moved, settled, f"{rs(total):,.2f}"))
    db.commit()
    return {"palti": moved, "settled": settled, "diff": rs(total)}


def install():
    from . import stockcount as SC
    if not getattr(I.create_invoice, "_v18i", False):
        I.create_invoice = _ci_wrap(I.create_invoice)
    if not getattr(SC.post, "_v18i", False):
        SC.post = _post_wrap(SC.post)
