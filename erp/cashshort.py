"""v15m: every counter user answers for his own sales and their money.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

- A counter cannot be closed with less cash than it should have. The user first finds the money: cash given to someone
  (enter it as Cash taken out), a bill paid by bank / JazzCash but saved as cash, a bill made by mistake (delete it in My bills),
  or he puts the missing cash in. Then the counter closes. More cash than the books (over) still closes, as before.
- Counter user history (owner / manager / accountant): for each user and day - bills and sales (cash, bank / wallet, udhaar),
  returns, deleted bills and returns (who deleted, why), cash taken out / paid out, what the drawer should have, counted,
  short / over, and whether the counter was closed.
- v15u: entries can be moved off an account: each is voided and the same entry is posted again on its own date with the
  account changed (ledgers already leave voided entries and their voids out, so only the new entry shows)."""
import datetime as dt

from .db import ErpError, to_paisa, rs, qn

_G = {}


def _db():
    return _G["DB"]


def _today():
    return dt.date.today().isoformat()


def _counted(amount, denoms):
    if denoms:
        amt = 0
        for d, n in (denoms or {}).items():
            amt += int(d) * 100 * max(int(n or 0), 0)
        return amt
    return to_paisa(amount or 0)


def _cash_wrap(orig):
    def cash_entry(db, user, kind, amount=0, note="", taken_by="", denoms=None, username=None, counter="", acct="", force=False):
        if kind == "close":
            from . import ext12 as X
            who = username if username and username != user["username"] else user["username"]
            s = X.cash_summary(db, who, _today())
            exp = to_paisa(s["expected"])
            amt = _counted(amount, denoms)
            if amt < exp:
                raise ErpError(
                    "Cash is SHORT Rs %s: the drawer should have Rs %s, counted Rs %s. The counter cannot be closed until the full cash is there. "
                    "Check: cash given to someone (enter it as Cash taken out), a bill paid by bank / JazzCash saved as cash, a bill made by mistake "
                    "(delete it in My bills). Otherwise put the missing cash in, then close."
                    % (format(rs(exp - amt), ",.2f"), format(rs(exp), ",.2f"), format(rs(amt), ",.2f")))
        return orig(db, user, kind, amount, note, taken_by, denoms, username, counter, acct, force)
    cash_entry._v15m = True
    return cash_entry


def history(db, frm=None, to=None, who=None):
    """Each counter user's day: sales, returns, deletes, cash and closing."""
    from . import ext12 as X
    to = str(to or _today())[:10]
    frm = str(frm or to)[:10]
    if frm > to:
        frm, to = to, frm
    if (dt.date.fromisoformat(to) - dt.date.fromisoformat(frm)).days > 62:
        raise ErpError("Choose up to 2 months at a time")
    args = [frm, to]
    w = ""
    if who:
        w = " AND created_by=?"
        args.append(who)
    pairs = {(r[0], r[1]) for r in db.execute("SELECT doc_date, created_by FROM invoice WHERE kind_note IN ('POS','POSR') AND doc_date BETWEEN ? AND ?" + w, args)}
    w2 = " AND username=?" if who else ""
    pairs |= {(r[0], r[1]) for r in db.execute("SELECT cdate, username FROM counter_cash WHERE cdate BETWEEN ? AND ?" + w2, args)}
    rows = []
    for day, u in sorted(pairs, key=lambda x: (x[0], x[1]), reverse=True):
        if not u:
            continue
        inv = db.execute("SELECT doc_type, status, party_id, pay_method, total, paid, number, narration FROM invoice "
                         "WHERE kind_note IN ('POS','POSR') AND doc_date=? AND created_by=?", (day, u)).fetchall()
        sale = [r for r in inv if r["doc_type"] == "SI" and r["status"] == "posted"]
        ret = [r for r in inv if r["doc_type"] == "SR" and r["status"] == "posted"]
        gone = [r for r in inv if r["status"] != "posted"]
        cash_s = sum(r["total"] for r in sale if not r["party_id"] and (r["pay_method"] or "Cash").lower().startswith("cash"))
        udh = sum(r["total"] for r in sale if r["party_id"])
        try:                                         # v15n: a walk-in bill paid part cash, part card / bank: only its cash part is a cash sale
            cash_s -= db.execute("SELECT COALESCE(SUM(l.debit),0) FROM journal j JOIN journal_line l ON l.journal_id=j.id JOIN invoice i ON i.id=j.ref_id "
                                 "WHERE j.ref_type='pos_pay' AND j.voided=0 AND l.debit>0 AND i.kind_note='POS' AND i.doc_type='SI' AND i.status='posted' "
                                 "AND i.party_id IS NULL AND lower(COALESCE(i.pay_method,'')) LIKE 'cash%' AND i.doc_date=? AND i.created_by=?", (day, u)).fetchone()[0]
        except Exception:
            pass
        other = sum(r["total"] for r in sale) - cash_s - udh
        dels = []
        for r in gone:
            n = r["narration"] or ""
            k = n.find(" | DELETED by ")
            dels.append({"number": r["number"], "total": rs(r["total"]), "kind": "Return" if r["doc_type"] == "SR" else "Bill",
                         "note": n[k + 3:] if k >= 0 else ""})
        s = X.cash_summary(db, u, day)
        closes = [e for e in s.get("entries", []) if e.get("kind") == "close"]
        notes = [{"time": e["time"], "kind": "Taken out" if e["kind"] == "pickup" else "Correction", "amount": e["amount"],
                  "by": e.get("taken_by") or "", "note": e.get("note") or ""}
                 for e in s.get("entries", []) if e.get("kind") in ("pickup", "adjust")]     # v15p2
        rows.append({"date": day, "user": u, "bills": len(sale), "sales": rs(sum(r["total"] for r in sale)), "cash_sales": rs(cash_s),
                     "other_sales": rs(other), "udhaar": rs(udh), "returns_n": len(ret), "returns": rs(sum(r["total"] for r in ret)),
                     "deleted_n": len(gone), "deleted": rs(sum(r["total"] for r in gone)), "deleted_list": dels,
                     "taken_out": s.get("taken_out", 0), "paid_out": s.get("paid_out", 0), "received": s.get("received", 0),
                     "adjusted": s.get("adjusted", 0), "notes": notes,
                     "should_have": round(sum(e["expected"] for e in closes) + (s.get("expected") or 0), 2), "counted": round(sum(e["amount"] for e in closes), 2),
                     "short_over": s.get("short_over", 0), "still_at_counter": s.get("expected", 0),
                     "closed": bool(s.get("closed")), "close_times": [e["time"] for e in closes],
                     "status": "Closed" if s.get("closed") and not s.get("expected") else ("Open" if not closes else "Closed, then more bills")})
    users = [r[0] for r in db.execute("SELECT DISTINCT created_by FROM invoice WHERE kind_note IN ('POS','POSR') AND created_by<>'' "
                                      "UNION SELECT DISTINCT username FROM counter_cash ORDER BY 1")]
    tot = {}
    for r in rows:
        t = tot.setdefault(r["user"], {"user": r["user"], "days": 0, "bills": 0, "sales": 0, "returns": 0, "deleted_n": 0, "deleted": 0,
                                       "short": 0, "over": 0, "open_days": 0})
        t["days"] += 1; t["bills"] += r["bills"]; t["sales"] = round(t["sales"] + r["sales"], 2); t["returns"] = round(t["returns"] + r["returns"], 2)
        t["deleted_n"] += r["deleted_n"]; t["deleted"] = round(t["deleted"] + r["deleted"], 2)
        if r["short_over"] < 0:
            t["short"] = round(t["short"] - r["short_over"], 2)
        elif r["short_over"] > 0:
            t["over"] = round(t["over"] + r["short_over"], 2)
        t["open_days"] += 0 if r["status"] == "Closed" else 1
    return {"from": frm, "to": to, "user": who or "", "rows": rows, "totals": sorted(tot.values(), key=lambda x: x["user"]), "users": users}


def close_past(db, user, who, day, counted=None, note="", post=True):
    """v15p: the owner / manager closes a counter left open on a past day (the counter's own Close works only for today).
    post=True: the usual closing entry, dated today - counted cash to Cash in Hand, the drawer out of Cash at Counter, the
    difference to Counter Cash Short/Over. post=False: only marks the day closed, when a JV has already settled its cash
    (the note must say which)."""
    from . import ext12 as X
    from .db import audit
    who = (who or "").strip()
    day = str(day or "").strip()[:10]
    if not who:
        raise ErpError("Choose the counter user")
    try:
        dt.date.fromisoformat(day)
    except Exception:
        raise ErpError("Choose the day")
    if day >= _today():
        raise ErpError("Today's counter is closed from the counter itself (Cash > Close counter)")
    s = X.cash_summary(db, who, day)
    exp = to_paisa(s["expected"])
    if not s["entries"] and not s["bills"] and not s["returns_count"] and not s["received_count"]:
        raise ErpError("%s has no counter work on %s" % (who, day))
    if s["closed"] and exp == 0:
        raise ErpError("%s's counter is already closed for %s" % (who, day))
    amt = to_paisa(counted) if str(counted if counted is not None else "").strip() != "" else max(exp, 0)
    if amt < 0:
        raise ErpError("Counted cash cannot be below zero")
    note = (note or "").strip()[:200]
    post = post not in (False, 0, "0", "false", "no", "")
    if not post and not note:
        raise ErpError("No entry is posted, so type why (for example the JV that already settled this cash)")
    cash, short = X.counter_accounts(db)
    tag = "Closed later by %s" % user["username"]
    cid = db.execute("INSERT INTO counter_cash(cdate,username,counter,kind,amount,expected,note,taken_by,denoms,by_user,acct) "
                     "VALUES(?,?,?,?,?,?,?,?,?,?,?)", (day, who, "", "close", amt, exp, (tag + (": " + note if note else ""))[:200], "", "",
                                                      user["username"], "")).lastrowid
    jid = None
    diff = amt - exp
    if post:
        narr = "Counter closed later (%s, %s): counted cash moved to cash in hand" % (who, day) + (
            ", short Rs %s" % format(rs(-diff), ",.2f") if diff < 0 else ", over Rs %s" % format(rs(diff), ",.2f") if diff > 0 else "")
        jid = X._post(db, user["username"], [("1100", amt), (cash, -exp), (short, -diff)], narr, cid)
        if jid:
            db.execute("UPDATE counter_cash SET journal_id=? WHERE id=?", (jid, cid))
    audit(db, user["username"], "pos.cash.close_past", "%s %s should Rs %s counted Rs %s%s" % (
        who, day, format(rs(exp), ",.2f"), format(rs(amt), ",.2f"), "" if post else " (no entry: %s)" % note))
    db.commit()
    return {"ok": True, "id": cid, "journal_id": jid, "user": who, "date": day, "should_have": rs(exp), "counted": rs(amt), "short_over": rs(diff)}


def api_close_past(ctx):
    b = ctx.get("body") or {}
    return close_past(_db(), ctx["user"], b.get("user"), b.get("date"), b.get("counted"), b.get("note"), b.get("post", True))


def _summary_wrap(orig):
    """v15p2: corrections noted on a past day (a bill that was really udhaar, a refund paid from this drawer, the cash part of a
    bank bill) change what the drawer should have had. amount > 0 = less cash in the drawer."""
    def cash_summary(db, username, day=None):
        s = orig(db, username, day)
        try:
            adj = db.execute("SELECT COALESCE(SUM(amount),0), COUNT(*) FROM counter_cash WHERE cdate=? AND username=? AND kind='adjust'",
                             (s["date"], username)).fetchone()
        except Exception:
            adj = (0, 0)
        if adj[1]:
            s["expected"] = rs(to_paisa(s["expected"]) - adj[0])
            s["adjusted"] = rs(adj[0])
        return s
    cash_summary._v15p2 = True
    return cash_summary


def fix_day(db, user, who, day, convert=None, pickups=None, adjusts=None):
    """v15p2: owner - put a past counter day right when cash was handed over during the day but saved as closings, or handed
    later by JV. A closing made only to hand over cash becomes Cash taken out; cash handed later is added as Cash taken out;
    bill corrections are noted; the last closing is then figured again so the drawer comes to nil and its short / over is the
    real one. No entry is posted: the JVs have already moved the money (the notes name them)."""
    from . import ext12 as X
    from .db import audit
    who = (who or "").strip()
    day = str(day or "").strip()[:10]
    try:
        dt.date.fromisoformat(day)
    except Exception:
        raise ErpError("Choose the day")
    if not who:
        raise ErpError("Choose the counter user")
    if day >= _today():
        raise ErpError("Only a past day can be put right here")
    rows = {r["id"]: r for r in db.execute("SELECT * FROM counter_cash WHERE cdate=? AND username=? ORDER BY id", (day, who))}
    closes = [i for i in rows if rows[i]["kind"] == "close"]
    conv = [int(i) for i in (convert or [])]
    for i in conv:
        if i not in rows or rows[i]["kind"] != "close":
            raise ErpError("Closing %s is not one of %s's closings on %s" % (i, who, day))
    last = [i for i in closes if i not in conv]
    if not last:
        raise ErpError("Keep one closing: the last one of the day")
    last = last[-1]
    lt = rows[last]["ts"]
    did = []
    for i in conv:
        tb = (rows[i]["taken_by"] or "").strip() or "Owner"
        db.execute("UPDATE counter_cash SET kind='pickup', taken_by=?, note=? WHERE id=?",
                   (tb[:60], ("Cash handed over during the day (was saved as a closing)" + (" - " + rows[i]["note"] if rows[i]["note"] else ""))[:200], i))
        did.append("closing %s -> taken out Rs %s" % (i, format(rs(rows[i]["amount"]), ",.2f")))
    for k, lst in (("pickup", pickups or []), ("adjust", adjusts or [])):
        for x in lst:
            amt = to_paisa(x.get("amount") or 0)
            note = (x.get("note") or "").strip()[:200]
            if not amt or not note:
                raise ErpError("Each %s needs an amount and a note (which JV)" % ("cash taken out" if k == "pickup" else "correction"))
            if k == "pickup" and amt < 0:
                raise ErpError("Cash taken out cannot be below zero")
            db.execute("INSERT INTO counter_cash(cdate,username,counter,kind,amount,expected,note,taken_by,denoms,by_user,acct,ts) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                       (day, who, "", k, amt, 0, note, ((x.get("taken_by") or "Owner") if k == "pickup" else "")[:60], "", user["username"], "", lt))
            did.append("%s Rs %s" % ("taken out" if k == "pickup" else "correction", format(rs(amt), ",.2f")))
    # the last closing: what the drawer should have had then = all of the day less what was taken out, paid out, corrected and closed before
    db.execute("UPDATE counter_cash SET expected=0 WHERE id=?", (last,))
    s = X.cash_summary(db, who, day)
    left = to_paisa(s["expected"])                      # with the last closing at nil, this is what it should have moved
    db.execute("UPDATE counter_cash SET expected=? WHERE id=?", (left, last))
    s = X.cash_summary(db, who, day)
    if to_paisa(s["expected"]) != 0:
        raise ErpError("The day does not come to nil (Rs %s) - nothing saved" % format(s["expected"], ",.2f"))
    audit(db, user["username"], "pos.cash.fix_day", "%s %s: %s; last closing %s should Rs %s, short/over Rs %s" % (
        who, day, "; ".join(did), last, format(rs(left), ",.2f"), format(s["short_over"], ",.2f")))
    db.commit()
    return {"ok": True, "user": who, "date": day, "taken_out": s["taken_out"], "adjusted": s.get("adjusted", 0), "short_over": s["short_over"],
            "last_close": last, "last_should_have": rs(left)}


def api_fix_day(ctx):
    b = ctx.get("body") or {}
    db = _db()
    try:
        return fix_day(db, ctx["user"], b.get("user"), b.get("date"), b.get("convert"), b.get("pickups"), b.get("adjusts"))
    except Exception:
        db.rollback()
        raise


def api_history(ctx):
    q = ctx.get("q") or {}

    def g(k):
        v = q.get(k)
        return (v[0] if isinstance(v, list) else v) or ""
    return history(_db(), g("from"), g("to"), g("user"))


# ---------------------------------------------------------------- v15u: move entries off an account
def move_account(db, user, vnos, from_code, to_code, note=""):
    """Each entry (by number) is voided and posted again on its own date, its lines on from_code put on to_code.
    An entry that would only move to_code against itself is just voided. All or nothing. Nothing is deleted."""
    from . import acct as A
    from .db import audit
    fa = db.execute("SELECT id, name FROM account WHERE code=?", (str(from_code),)).fetchone()
    ta = db.execute("SELECT id, name FROM account WHERE code=?", (str(to_code),)).fetchone()
    if not fa or not ta:
        raise ErpError("Account %s or %s not found" % (from_code, to_code))
    if not vnos:
        raise ErpError("Give the entry numbers")
    cc = [r[1] for r in db.execute("PRAGMA table_info(counter_cash)")]
    out = []
    try:
        for vno in vnos:
            j = db.execute("SELECT * FROM journal WHERE vno=?", (vno,)).fetchone()
            if not j:
                raise ErpError("%s not found" % vno)
            if j["voided"] or j["reversal_of"] or (j["vtype"] or "") == "VOID":
                raise ErpError("%s is already voided (or is a void)" % vno)
            if db.execute("SELECT 1 FROM invoice WHERE journal_id=?", (j["id"],)).fetchone():
                raise ErpError("%s belongs to a bill; it cannot be moved here" % vno)
            lines = db.execute("SELECT * FROM journal_line WHERE journal_id=? ORDER BY id", (j["id"],)).fetchall()
            if not any(l["account_id"] == fa["id"] for l in lines):
                raise ErpError("%s has no line on %s" % (vno, fa["name"]))
            A.check_open(db, j["vdate"])
            rev = [{"account_id": l["account_id"], "debit": rs(l["credit"]), "credit": rs(l["debit"]), "due_date": l["due_date"],
                    "memo": l["memo"] or ""} for l in lines]
            vid = A.post(db, user, j["vdate"], "VOID", "Void of %s (%s moved to %s)" % (j["vno"], fa["name"], ta["name"]), rev,
                         commit=False, reversal_of=j["id"])
            db.execute("UPDATE journal SET voided=1 WHERE id=?", (j["id"],))
            new = [{"account_id": ta["id"] if l["account_id"] == fa["id"] else l["account_id"], "debit": rs(l["debit"]),
                    "credit": rs(l["credit"]), "due_date": l["due_date"], "memo": l["memo"] or ""} for l in lines]
            nid = nvno = None
            if any(x["account_id"] != ta["id"] for x in new):
                narr = (j["narration"] or "") + " [In place of %s: %s changed to %s%s]" % (j["vno"], fa["name"], ta["name"], ("; " + note) if note else "")
                nid = A.post(db, user, j["vdate"], j["vtype"] or "JV", narr, new, ref_type=j["ref_type"], ref_id=j["ref_id"], commit=False)
                nvno = db.execute("SELECT vno FROM journal WHERE id=?", (nid,)).fetchone()[0]
                if "journal_id" in cc:
                    db.execute("UPDATE counter_cash SET journal_id=? WHERE journal_id=?", (nid, j["id"]))
            audit(db, user, "journal.move", "%s: %s -> %s, void %s, new %s" % (j["vno"], fa["name"], ta["name"], vid, nvno or "-"))
            out.append({"vno": j["vno"], "date": j["vdate"], "void_id": vid, "new_id": nid, "new_vno": nvno})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"ok": True, "moved": out, "from": fa["name"], "to": ta["name"]}


def api_move_account(ctx):
    b = ctx.get("body") or {}
    return move_account(_db(), ctx["user"]["username"], [str(v).strip() for v in (b.get("vnos") or []) if str(v).strip()],
                        b.get("from"), b.get("to"), (b.get("note") or "").strip())


def install(g):
    if g.get("_v15m_cashshort"):
        return
    g["_v15m_cashshort"] = True
    _G["DB"] = g["DB"]
    from . import ext12 as X
    if not getattr(X.cash_entry, "_v15m", False):
        X.cash_entry = _cash_wrap(X.cash_entry)
    g["route"]("GET", "/api/pos2/user-history", "reports")(api_history)
    g["route"]("POST", "/api/pos2/close-past", "approve")(api_close_past)
    g["route"]("POST", "/api/pos2/fix-day", "users")(api_fix_day)
    if not getattr(X.cash_summary, "_v15p2", False):
        X.cash_summary = _summary_wrap(X.cash_summary)
    g["route"]("POST", "/api/pos2/move-account", "users")(api_move_account)          # v15u
