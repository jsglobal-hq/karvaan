"""v17ob: the stock audit becomes opening stock as it stood on the opening date, and the sales made before it get their cost.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

The audit was counted while the shop kept selling. A count taken after some bills of that item had already gone out misses those
goods (and includes purchases that came in before it), so posting the counted quantity on the opening date would cut those bills
twice. plan(): for every counted ERP item the stock entries of its bills made before the item was first counted are put back
(sales and purchase returns added, purchases and sale returns taken off): opening = counted - (stock in/out before the count).
A bill counts as "before" when it was saved before the item's first scan (time of its 'invoice.create' line in the activity log),
or when its date is before the day of the first scan (a back-dated bill). Between an item's first and last scan, sales are taken
out of what was counted so far; what that could not cover was sold out of stock not yet counted and is put back as well.
A bill whose saving time is not known and that is dated on the day of the scan is taken as after the count and listed as unsure.

post(): one entry, all or nothing - the opening stock voucher (OB, stock 1410 / opening equity 3300) and the stock lines on the
opening date (items that already have opening stock in the godown are left as they are and listed), the audit marked posted, and
then the sales made without stock (short_sale) of the counted items are settled at the opening cost, like a purchase does
(ext13.settle_purchase): the bill line's cost and the stock value are corrected and one journal voucher per sale date moves the
difference between Cost of Goods Sold (5100) and Stock (1410). Those sales then count in the profit. dry=1 does it all and undoes it.
Nothing is deleted.
"""
import io
from decimal import Decimal, ROUND_HALF_UP

from .db import ErpError, audit, rs, qn, local_ts, to_milli, to_paisa

_G = {}
BILLS = ("SI", "SR", "PI", "PR")


def _db():
    return _G["g"]["DB"]


def _t(s):
    return str(s or "").replace("T", " ")[:19]


def _bill_times(db, inv_ids):
    """invoice id -> time it was first saved (Pakistan time, 'YYYY-MM-DD HH:MM:SS'): its 'invoice.create' line in the activity log,
    else the time its voucher was made (both kept in UTC)."""
    out, num = {}, {}
    ids = sorted(set(int(i) for i in inv_ids if i))
    for k in range(0, len(ids), 500):
        part = ids[k:k + 500]
        for r in db.execute("SELECT i.id, i.number, j.created_at FROM invoice i LEFT JOIN journal j ON j.id=i.journal_id WHERE i.id IN (%s)"
                            % ",".join("?" * len(part)), part):
            num[r[1]] = r[0]
            if r[2]:
                out[r[0]] = _t(local_ts(r[2]))
    seen = set()
    for ts, det in db.execute("SELECT ts, detail FROM audit WHERE action IN ('invoice.create', 'pos.return') AND ts >= '2026-10-01' ORDER BY id"):
        n = str(det or "").split(" ")[0].strip()
        if n in num and n not in seen:
            seen.add(n)
            out[num[n]] = _t(local_ts(ts))
    return out


def plan(db, sid, odate, last_items=()):
    from . import opscan as OS
    s = OS._session(db, sid)
    od = str(odate or "")[:10]
    if len(od) != 10:
        raise ErpError("Choose the opening date")
    R = OS.report(db, s["id"])
    gid = s["godown_id"]
    by = {}                                                    # ERP item -> counted qty (milli), value (paisa), audit names
    for x in R["items"]:
        if not x.get("item_id"):
            continue
        q = to_milli(x["qty"])
        v = to_paisa(x["purchase"] or 0) * q // 1000
        b = by.setdefault(x["item_id"], {"q": 0, "v": 0, "names": [], "aids": []})
        b["q"] += q
        b["v"] += v
        b["names"].append(x["name"])
        b["aids"].append(x["id"])
    first = {}
    for aid, a0, a1, n in db.execute("SELECT aitem_id, MIN(at), MAX(at), COUNT(*) FROM audit_line WHERE session_id=? GROUP BY aitem_id", (s["id"],)):
        first[aid] = (_t(a0), _t(a1), n)
    lines_of, scan_q = {}, {}
    for aid, at, q, who in db.execute("SELECT aitem_id, at, qty, by FROM audit_line WHERE session_id=? ORDER BY at, id", (s["id"],)):
        lines_of.setdefault(aid, []).append("%s %s %s" % (_t(at), qn(q), who or ""))
        scan_q.setdefault(aid, []).append((_t(at), q))
    for iid, b in by.items():
        b["lines"] = sorted(sum((lines_of.get(a, []) for a in b["aids"]), []))
        b["scan_q"] = sorted(sum((scan_q.get(a, []) for a in b["aids"]), []))
        ts = [first[a] for a in b["aids"] if a in first]
        b["first"] = min(t[0] for t in ts) if ts else ""
        b["last"] = max(t[1] for t in ts) if ts else ""
        b["scans"] = sum(t[2] for t in ts)
    has_open = {r[0]: (r[1], r[2]) for r in db.execute(
        "SELECT item_id, COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move WHERE doc_type='OPEN' AND godown_id=? GROUP BY item_id", (gid,))}
    moves = {}
    nums = set()
    ids = list(by)
    for k in range(0, len(ids), 500):
        part = ids[k:k + 500]
        for r in db.execute("SELECT m.item_id, m.qty, m.mdate, m.doc_type, m.doc_id, i.number FROM stock_move m LEFT JOIN invoice i "
                            "ON i.id=m.doc_id AND m.doc_type IN ('SI','SR','PI','PR') WHERE m.godown_id=? AND m.qty<>0 AND m.doc_type<>'OPEN' "
                            "AND m.mdate>? AND m.item_id IN (%s) ORDER BY m.id" % ",".join("?" * len(part)), [gid, od] + part):
            moves.setdefault(r["item_id"], []).append(r)
            if r["number"]:
                nums.add(r["doc_id"])
    bt = _bill_times(db, nums)
    names = {r[0]: r[1] for r in db.execute("SELECT id, name FROM item WHERE id IN (%s)" % ",".join(str(int(i)) for i in ids))} if ids else {}
    items, skip, unsure_n, timed, untimed = [], [], 0, 0, 0
    use_last = {int(x) for x in (last_items or []) if str(x).strip().lstrip("-").isdigit()}
    for iid, b in by.items():
        T = b["last"] if iid in use_last else b["first"]
        before, unsure, back_lines, if_last, flow = 0, 0, [], 0, []
        for m in moves.get(iid, []):
            tm = bt.get(m["doc_id"]) if m["number"] else None
            if tm:
                timed += 1
            else:
                untimed += 1
            if not T:
                continue
            if m["mdate"] < b["last"][:10] or (tm and tm < b["last"]):
                if_last += m["qty"]
            if m["mdate"] < T[:10] or (tm and tm < T):
                before += m["qty"]
                back_lines.append("%s %s %s" % (m["number"] or m["doc_type"], tm or m["mdate"], qn(m["qty"])))
            else:
                if not tm and m["mdate"] == T[:10]:
                    unsure += m["qty"]
                at = tm or (m["mdate"] + " 12:00:00")
                if at < b["last"]:
                    flow.append((at, 1, m["qty"], m["number"] or m["doc_type"]))
        # between the first and the last scan: goods sold come out of what was already counted first; what the counted part
        # cannot cover was sold out of stock not counted yet - it is put back too (the least that must have been missed).
        over = 0
        if flow and iid not in use_last:
            ev = sorted([(_t(at), 0, q, "") for at, q in b["scan_q"]] + flow)
            avail = 0
            for at, kind, q, num in ev:
                if kind == 0 or q > 0:
                    avail += q
                    continue
                take = min(max(avail, 0), -q)
                avail -= take
                if -q - take:
                    over += -q - take
                    back_lines.append("%s %s %s (more than counted so far)" % (num, at, qn(q + take)))
        before -= over
        if unsure:
            unsure_n += 1
        op = b["q"] - before
        unit = Decimal(b["v"]) / Decimal(b["q"]) if b["q"] else Decimal(0)
        ov = int((unit * op).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if op > 0 else 0
        row = {"item_id": iid, "name": names.get(iid) or b["names"][0], "audit_names": b["names"], "counted": qn(b["q"]),
               "first_scan": b["first"], "last_scan": b["last"], "cut": "last scan" if iid in use_last else "first scan", "scans": b["scans"], "before_count": qn(-before), "more_than_counted": qn(over), "before_if_last_scan": qn(-if_last), "opening": qn(op),
               "rate": rs(int(unit * 1000)) if b["q"] else 0, "value": rs(ov), "unsure_same_day": qn(-unsure), "bills_before": back_lines[:30], "scan_lines": b["lines"][:40],
               "_q": op, "_v": ov, "_unit": unit}
        if iid in has_open:
            row["already_open"] = qn(has_open[iid][0])
            skip.append(row)
        elif op <= 0 or ov <= 0:
            row["why"] = "nothing left for the opening (the count is all purchases that came in before it)"
            skip.append(row)
        else:
            items.append(row)
    return {"session": {"id": s["id"], "name": s["name"], "status": s["status"], "godown_id": gid}, "date": od,
            "items": items, "skipped": skip, "bills_timed": timed, "bills_untimed": untimed, "unsure_items": unsure_n,
            "counted_value": rs(sum(b["v"] for b in by.values())), "opening_value": rs(sum(r["_v"] for r in items)),
            "changed": sum(1 for r in items if r["_q"] != to_milli(r["counted"]))}


def _settle(db, user, iid, gid, avail, unit, ref, label, per_date, tally):
    from . import ext13 as X
    from . import inventory as I
    for row in db.execute("SELECT s.*, i.number, i.doc_date FROM short_sale s JOIN invoice i ON i.id=s.invoice_id WHERE s.item_id=? "
                          "AND s.status='open' AND i.status='posted' ORDER BY i.doc_date, s.id", (iid,)).fetchall():
        if avail <= 0:
            break
        e = X._eff(db, row)
        if e <= 0:
            db.execute("UPDATE short_sale SET status='returned' WHERE id=?", (row["id"],))
            continue
        take = min(e, avail)
        given = X._part(row["cost"], take, row["qty"])
        true = int((unit * take).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        diff = true - given
        if diff:
            I._move(db, iid, gid, 0, -diff, row["doc_date"], "SHORT", ref, "cost of %s (sold before the opening stock was posted)" % row["number"])
            db.execute("UPDATE invoice_line SET cost=cost+? WHERE id=?", (diff, row["line_id"]))
        cur = db.execute("INSERT INTO short_settle(short_id,pi_id,qty,cost_true,cost_given,diff,godown_id,sdate) VALUES(?,?,?,?,?,?,?,?)",
                         (row["id"], -int(ref), take, true, given, diff, gid, row["doc_date"]))
        left = row["qty_open"] - take
        db.execute("UPDATE short_sale SET qty_open=?, status=? WHERE id=?", (left, "settled" if left <= 0 or e - take <= 0 else "open", row["id"]))
        avail -= take
        d = per_date.setdefault(row["doc_date"], {"diff": 0, "ids": []})
        d["diff"] += diff
        d["ids"].append(cur.lastrowid)
        tally["lines"] += 1
        tally["qty"] += take
        tally["cost"] += true
        tally["diff"] += diff
    return avail


def post(db, user, b):
    from . import acct as A
    from . import inventory as I
    sid, od, dry = b.get("session_id"), str(b.get("date") or "")[:10], bool(b.get("dry"))
    P = plan(db, sid, od, b.get("last_items") or [])
    if P["session"]["status"] != "done":
        raise ErpError("Complete the audit first, then post it" if P["session"]["status"] == "open" else "This audit is already posted")
    if not dry:
        from . import sync as S
        S.connected_or_stop(db, "Post the audit")
    if not P["items"]:
        raise ErpError("Nothing to post")
    gid = P["session"]["godown_id"]
    g = db.execute("SELECT name FROM godown WHERE id=?", (gid,)).fetchone()
    gname = g[0] if g else "godown"
    total = sum(r["_v"] for r in P["items"])
    try:
        jid = A.post(db, user, od, "OB", "Opening stock %s: %d items (stock audit %s, as on %s)" % (gname, len(P["items"]), P["session"]["name"], od),
                     [{"account": "1410", "debit": rs(total), "memo": "Opening stock " + gname},
                      {"account": "3300", "credit": rs(total), "memo": "Opening stock " + gname}], commit=False)
        for r in P["items"]:
            I._move(db, r["item_id"], gid, r["_q"], r["_v"], od, "OPEN", jid, "Opening stock (audit)")
        vno = (db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone() or [""])[0]
        db.execute("UPDATE audit_session SET status='posted', posted=? WHERE id=?", (vno or "posted", P["session"]["id"]))
        reval, rv_items = 0, []
        if b.get("open_at_audit_rate"):                         # items whose opening was put in before: their value at the audit rate
            per_item, d0 = [], None
            for r in P["skipped"]:
                if r.get("already_open") is None:
                    continue
                q, v, dd = db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(value),0), MIN(mdate) FROM stock_move WHERE doc_type='OPEN' "
                                      "AND godown_id=? AND item_id=?", (gid, r["item_id"])).fetchone()
                want = int((r["_unit"] * q).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if q > 0 else v
                if q > 0 and want != v:
                    per_item.append((r, q, v, want))
                    d0 = min(d0 or dd, dd)
            if per_item:
                reval = sum(w - v for r, q, v, w in per_item)
                lines = ([{"account": "1410", "debit": rs(reval)}, {"account": "3300", "credit": rs(reval)}] if reval > 0
                         else [{"account": "3300", "debit": rs(-reval)}, {"account": "1410", "credit": rs(-reval)}])
                j3 = A.post(db, user, d0, "OB", "Opening stock value of %d items put at the stock audit rate (%s)" % (len(per_item), P["session"]["name"]),
                            lines, commit=False)
                for r, q, v, w in per_item:
                    I._move(db, r["item_id"], gid, 0, w - v, d0, "OPEN", j3, "Opening value at the audit rate %s (was %s)" % (r["rate"], rs(v * 1000 // q)))
                    rv_items.append({"item": r["name"], "qty": qn(q), "was": rs(v), "now": rs(w)})
        per_date, tally = {}, {"lines": 0, "qty": 0, "cost": 0, "diff": 0, "items": 0}
        for r in P["items"]:
            left = _settle(db, user, r["item_id"], gid, r["_q"], Decimal(r["_v"]) / Decimal(r["_q"]), jid, vno, per_date, tally)
            if left != r["_q"]:
                tally["items"] += 1
        for r in P["skipped"]:                                   # items whose opening was put in before: their sales without stock too
            if r.get("already_open") is None:
                continue
            q, v = db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move WHERE doc_type='OPEN' AND godown_id=? AND item_id=?",
                              (gid, r["item_id"])).fetchone()
            if q > 0 and v > 0:
                left = _settle(db, user, r["item_id"], gid, q, Decimal(v) / Decimal(q), jid, vno, per_date, tally)
                if left != q:
                    tally["items"] += 1
        jvs = []
        for d in sorted(per_date):
            x = per_date[d]["diff"]
            if not x:
                continue
            lines = ([{"account": "5100", "debit": rs(x)}, {"account": "1410", "credit": rs(x)}] if x > 0
                     else [{"account": "1410", "debit": rs(-x)}, {"account": "5100", "credit": rs(-x)}])
            j2 = A.post(db, user, d, "JV", "Cost of goods sold before the opening stock (%s) was posted" % vno, lines,
                        ref_type="short_sale", ref_id=jid, commit=False)
            db.execute("UPDATE short_settle SET journal_id=? WHERE id IN (%s)" % ",".join(str(int(i)) for i in per_date[d]["ids"]), (j2,))
            jvs.append({"date": d, "diff": rs(x)})
        audit(db, user, "audit.post", "%s: %s on %s, %d items, Rs %s (counted Rs %s); %d sales without stock settled" % (
            P["session"]["name"], vno, od, len(P["items"]), format(rs(total), ",.2f"), format(P["counted_value"], ",.2f"), tally["lines"]))
        res = {"ok": True, "dry": dry, "vno": vno if not dry else "", "date": od, "items": len(P["items"]), "qty": qn(sum(r["_q"] for r in P["items"])),
               "value": rs(total), "counted_value": P["counted_value"], "changed": P["changed"], "skipped": len(P["skipped"]),
               "settled": {"items": tally["items"], "lines": tally["lines"], "qty": qn(tally["qty"]), "cost": rs(tally["cost"]), "diff": rs(tally["diff"])},
               "cost_jvs": jvs, "revalued": {"total": rs(reval), "items": rv_items}}
        if dry:
            db.rollback()
        else:
            db.commit()
        return res
    except Exception:
        db.rollback()
        raise


def plan_xlsx(db, sid, odate, last_items=()):
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    P = plan(db, sid, odate, last_items)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Opening as on " + P["date"]
    ws.append([_company_name() + " - STOCK AUDIT AS OPENING STOCK ON %s" % P["date"]])
    ws.append(["Opening = counted - stock in/out of bills saved before the item was first scanned. Rate = audit purchase price."])
    ws.append([])
    head = ["ERP ID", "Item", "Counted", "First scan", "Last scan", "Scans", "Sold/returned before the count (put back)", "Opening qty",
            "Rate", "Opening value", "Same-day bills not sure", "Bills put back", "Note"]
    ws.append(head)
    for c in ws[4]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDEBF7")
    for r in P["items"] + P["skipped"]:
        note = r.get("why") or ("already has opening stock %s - left as it is" % r["already_open"] if r.get("already_open") is not None else "")
        ws.append([r["item_id"], r["name"], r["counted"], r["first_scan"], r["last_scan"], r["scans"], r["before_count"], r["opening"],
                   r["rate"], r["value"], r["unsure_same_day"] or "", "; ".join(r["bills_before"]), note])
    for col, w in zip("ABCDEFGHIJKLM", (10, 42, 10, 19, 19, 7, 14, 11, 10, 14, 12, 60, 40)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "C5"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _body(ctx):
    return ctx.get("body") or {}


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) and v else v) or ""


def api_plan(ctx):
    P = plan(_db(), _q(ctx, "session_id"), _q(ctx, "date"), [x for x in _q(ctx, "last").split(",") if x])
    for r in P["items"] + P["skipped"]:
        r.pop("_q", None)
        r.pop("_v", None)
        r.pop("_unit", None)
    return P


def api_post(ctx):
    return post(_db(), ctx["user"]["username"], _body(ctx))


def api_xlsx(ctx):
    ctx["ctype"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return plan_xlsx(_db(), _q(ctx, "session_id"), _q(ctx, "date"), [x for x in _q(ctx, "last").split(",") if x])


def link_party(db, user, account_id, kind="customer"):
    """v17oc: an account that is not a party (a partner's drawings account) becomes a party on the same account, so it shows in the
    aging and in the party lists. Nothing is posted; the account keeps its code, group and entries."""
    from .db import ErpError as E
    try:
        a = db.execute("SELECT * FROM account WHERE id=?", (int(account_id),)).fetchone()
    except (TypeError, ValueError):
        a = None
    if not a or a["is_group"]:
        raise E("Choose a ledger account")
    if a["party_id"]:
        raise E("%s is already a party" % a["name"])
    if kind not in ("customer", "supplier"):
        raise E("Kind must be customer or supplier")
    if db.execute("SELECT 1 FROM party WHERE lower(name)=lower(?)", (a["name"],)).fetchone():
        raise E("A party named %s already exists" % a["name"])
    pid = db.execute("INSERT INTO party(name,kind,phone,city,credit_days,credit_limit,account_id) VALUES(?,?,?,?,?,?,?)",
                     (a["name"], kind, "", "", 0, 0, a["id"])).lastrowid
    db.execute("UPDATE account SET party_id=? WHERE id=?", (pid, a["id"]))
    audit(db, user, "party.link", "%s %s: account %s made a %s" % (a["code"], a["name"], a["id"], kind))
    db.commit()
    return {"ok": True, "party_id": pid, "name": a["name"], "kind": kind, "account": a["code"]}


def api_link(ctx):
    b = _body(ctx)
    return link_party(_db(), ctx["user"]["username"], b.get("account_id"), b.get("kind") or "customer")


# ---------------------------------------------------------------- v17od: no sale below cost on the sale invoice screen either
import threading as _th
_TL = _th.local()


def _is_owner(u):
    roles = set(str((u or {}).get("role") or "").replace(",", "+").replace(" ", "").split("+"))
    return bool(roles & {"admin", "owner"})


def below_cost(db, inv_id):
    """Lines of a saved (not yet committed) sale invoice whose net price is under purchase cost + transport (counters.Book.floor)."""
    from .counters import Book
    bk = Book(db)
    bad = []
    for l in db.execute("SELECT l.id, l.item_id, l.qty, l.net FROM invoice_line l WHERE l.invoice_id=? ORDER BY l.id", (int(inv_id),)).fetchall():
        if not l["qty"] or l["qty"] <= 0:
            continue
        it = db.execute("SELECT * FROM item WHERE id=?", (l["item_id"],)).fetchone()
        if not it:
            continue
        try:
            fl = bk.floor(it)
        except Exception:
            fl = 0
        if not fl or fl <= 0:
            continue                                            # cost not known: nothing to compare with
        least = fl * l["qty"] // 1000
        if (l["net"] or 0) + 100 < least:                       # one rupee for rounding
            bad.append("%s: Rs %s per unit, cost Rs %s (purchase + transport)" % (
                it["name"], format(rs((l["net"] or 0) * 1000 // l["qty"]), ",.2f"), format(rs(fl), ",.2f")))
    return bad


def _ci_wrap(orig):
    def create_invoice(db, user, doc_type, *a, **k):
        if doc_type != "SI" or not getattr(_TL, "guard", False):
            return orig(db, user, doc_type, *a, **k)
        _TL.guard = False                                       # inner calls (if any) are not checked again
        want = k.get("commit", True)
        try:
            res = orig(db, user, doc_type, *a, **dict(k, commit=False))
            bad = below_cost(db, res["id"]) if isinstance(res, dict) and res.get("id") else []
        except Exception:
            db.rollback()
            raise
        if bad:
            db.rollback()
            raise ErpError("Bill not saved - sale below cost: " + "; ".join(bad[:5]) + (" ..." if len(bad) > 5 else "")
                           + ". Correct the rate or the discount. Only the owner can sell below cost.")
        if want:
            db.commit()
        return res
    create_invoice._v17od = True
    return create_invoice


def _route_wrap(fn):
    def w(ctx):
        b = ctx.get("body") or {}
        if b.get("type") == "SI" and not _is_owner(ctx.get("user")):
            _TL.guard = True
            try:
                return fn(ctx)
            finally:
                _TL.guard = False
        return fn(ctx)
    w._v17od = True
    return w


def _install_guard(g):
    import sys
    try:
        from . import inventory as I
        if not getattr(I.create_invoice, "_v17od", False):
            I.create_invoice = _ci_wrap(I.create_invoice)
        R = g["ROUTES"]
        for i, x in enumerate(R):
            if x[0] == "POST" and x[1].pattern == "^/api/invoices$" and not getattr(x[3], "_v17od", False):
                R[i] = (x[0], x[1], x[2], _route_wrap(x[3])) + tuple(x[4:])
                break
    except Exception:
        import traceback
        sys.stderr.write("v17od below-cost guard not loaded: " + traceback.format_exc())


def install(g):
    if g.get("_v17ob"):
        return
    g["_v17ob"] = True
    _G["g"] = g
    r = g["route"]
    r("GET", "/api/opfix/plan", "import")(api_plan)
    r("POST", "/api/opfix/post", "import")(api_post)
    r("GET", "/api/opfix/plan\\.xlsx", "import")(api_xlsx)
    r("POST", "/api/opfix/link-party", "import")(api_link)
    _install_guard(g)
    try:                                                      # v17pp: Update Product Price for any items
        from . import pricetool as _PT
        _PT.install(g)
    except Exception:
        import sys as _s, traceback as _tb
        _s.stderr.write("v17pp pricetool not loaded: " + _tb.format_exc())
    try:                                                      # v17ps: bill edit, the number stays
        from . import invedit as _IE
        _IE.install(g)
    except Exception:
        import sys as _s2, traceback as _tb2
        _s2.stderr.write("v17ps invedit not loaded: " + _tb2.format_exc())


def _company_name():
    """The company name from Settings, in capitals, for report headings (Karvaan when none is set)."""
    try:
        from .db import setting as _s
        import sys as _sys
        _srv = _sys.modules.get("server") or _sys.modules.get("__main__")
        _db = getattr(_srv, "DB", None)
        return ((_s(_db, "company", "") if _db is not None else "") or "Karvaan").upper()
    except Exception:
        return "KARVAAN"
