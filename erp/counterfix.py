"""v17pw11 (Manesh, 06-11-2026): counter udhaar and counter cash short.
1. Counter udhaar lists only the counter's own udhaar customers ("counter pe sirf jo udhaar genuine ho wo dikhe, ye to regular
   khate hain"). A party with its own khata - an opening balance, or a sale bill made outside the counter (godown sale, mill
   trip) - is a regular account: its counter bills on udhaar go to its ledger as before (one account), but it is not shown as
   counter udhaar (My work, the F3 list with nothing typed, the counter udhaar report). Setting counter_udhaar_skip (party ids)
   takes more parties out (e.g. KITCHEN EXPENSE); counter_udhaar_keep keeps a regular party in.
2. A counter closed later (owner / manager, a past day) with less cash than it should have: the short goes to that counter
   user's own account, never to the shop's Counter Cash Short ("jisne short kiye uske khate mein jane chahiye"). The account is
   setting counter_short_accounts {"username": "account code"}, else the one staff account (24xx) whose name holds the user's
   name. With no account the closing is not saved. More cash than it should have (over) stays as before.
3. A party that is a shop expense, not a customer (Manesh, 07-11-2026: KITCHEN EXPENSE - "ye dukaan ka kharcha hai, customer se
   hatao"): setting counter_expense_parties {party id: expense account code}. Every bill made on it from then on (counter udhaar)
   moves at once to that expense account (JV: Dr expense / Cr the party), so the party never holds a balance, is not a customer
   to recover from and is not counter udhaar; a void of such a bill voids its move too. Net profit stays right (the sale and the
   expense are the same figure).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import functools
import json
import re
import sys
import traceback

from .db import ErpError, audit, setting, to_paisa, rs

_G = {}


def _ids(v):
    out = set()
    for x in re.split(r"[,\s]+", str(v or "")):
        if x.isdigit():
            out.add(int(x))
    return out


def regular_ids(db):
    """Parties that keep a khata of their own (not counter udhaar customers)."""
    ids = set()
    try:
        ids |= {r[0] for r in db.execute(
            "SELECT DISTINCT p.id FROM party p JOIN journal_line l ON l.account_id=p.account_id JOIN journal j ON j.id=l.journal_id "
            "WHERE j.vtype='OB' AND COALESCE(j.voided,0)=0")}
    except Exception:
        sys.stderr.write("v17pw11 opening parties: " + traceback.format_exc())
    ids |= {r[0] for r in db.execute("SELECT DISTINCT party_id FROM invoice WHERE doc_type='SI' AND status='posted' AND party_id IS NOT NULL "
                                     "AND COALESCE(kind_note,'')<>'POS'")}
    ids |= _ids(setting(db, "counter_udhaar_skip", ""))
    ids -= _ids(setting(db, "counter_udhaar_keep", ""))
    return ids


def _ccids_wrap(orig):
    def counter_customer_ids(db):
        ids = orig(db)
        try:
            return set(ids) - regular_ids(db)
        except Exception:
            sys.stderr.write("v17pw11 counter customers: " + traceback.format_exc())
            return ids
    counter_customer_ids._v17pw11 = True
    return counter_customer_ids


def _norm(s):
    return re.sub(r"[^A-Z]", "", str(s or "").upper())


def staff_account(db, who):
    """The counter user's own account (id, code, name) for his cash short, or None."""
    try:
        m = json.loads(setting(db, "counter_short_accounts", "") or "{}")
    except Exception:
        m = {}
    code = m.get(who) if isinstance(m, dict) else None
    if code:
        r = db.execute("SELECT id, code, name FROM account WHERE code=? AND active=1 AND is_group=0", (str(code),)).fetchone()
        if r:
            return r
    keys = [k for k in {_norm(who)} if len(k) >= 4]
    try:
        u = db.execute("SELECT full_name FROM user WHERE username=?", (who,)).fetchone()
        if u and len(_norm(u[0])) >= 4:
            keys.append(_norm(u[0]))
    except Exception:
        pass
    for k in keys:
        hit = [r for r in db.execute("SELECT id, code, name FROM account WHERE code LIKE '24%' AND is_group=0 AND active=1").fetchall()
               if k in _norm(r["name"])]
        if len(hit) == 1:
            return hit[0]
    return None


def _close_past_wrap(orig):
    def close_past(db, user, who, day, counted=None, note="", post=True):
        from . import ext12 as X
        acc = None
        if post not in (False, 0, "0", "false", "no", "") and who:
            try:
                s = X.cash_summary(db, str(who).strip(), str(day or "").strip()[:10])
                exp = to_paisa(s["expected"])
            except Exception:
                exp = None
            if exp is not None:
                amt = to_paisa(counted) if str(counted if counted is not None else "").strip() != "" else max(exp, 0)
                if amt < exp:
                    acc = staff_account(db, str(who).strip())
                    if not acc:
                        raise ErpError("%s ka cash short Rs %s hai. Short counter user ke apne khate mein jata hai, magar %s ka staff account "
                                       "nahi mila. Admin setting counter_short_accounts mein us ka account code daale, phir close karein."
                                       % (who, format(rs(exp - amt), ",.2f"), who))
        res = orig(db, user, who, day, counted, note, post)
        if acc and isinstance(res, dict) and res.get("journal_id") and (res.get("short_over") or 0) < 0:
            try:
                sc = X.counter_accounts(db)[1]
                sid = db.execute("SELECT id FROM account WHERE code=?", (str(sc),)).fetchone()[0]
                jid = res["journal_id"]
                n = db.execute("UPDATE journal_line SET account_id=? WHERE journal_id=? AND account_id=? AND debit>0", (acc["id"], jid, sid)).rowcount
                if n:
                    db.execute("UPDATE journal SET narration=COALESCE(narration,'')||? WHERE id=?",
                               (" | short on %s's own account %s" % (who, acc["name"]), jid))
                    audit(db, user["username"], "pos.cash.short_to_user", "%s %s short Rs %s -> %s %s" % (
                        who, res.get("date"), format(-(res.get("short_over") or 0), ",.2f"), acc["code"], acc["name"]))
                    res["short_account"] = acc["name"]
                db.commit()
            except Exception:
                db.rollback()
                sys.stderr.write("v17pw11 short to user: " + traceback.format_exc())
        return res
    close_past._v17pw11 = True
    return close_past


def expense_parties(db):
    try:
        m = json.loads(setting(db, "counter_expense_parties", "") or "{}")
    except Exception:
        m = {}
    return {int(k): str(v) for k, v in (m.items() if isinstance(m, dict) else []) if str(k).isdigit()}


def sweep(db, user="system"):
    """Move the bills of expense parties to their expense account; undo the move of a voided bill. Returns the number of moves."""
    from . import acct as A
    m = expense_parties(db)
    if not m:
        return 0
    start = int(setting(db, "counter_expense_from_id", "0") or 0)
    n = 0
    for pid, code in m.items():
        pacc = db.execute("SELECT account_id, name FROM party WHERE id=?", (pid,)).fetchone()
        acc = db.execute("SELECT id, name FROM account WHERE code=? AND is_group=0", (code,)).fetchone()
        if not pacc or not acc:
            continue
        for inv in db.execute("SELECT id, number, journal_id, doc_date FROM invoice WHERE party_id=? AND id>? AND status='posted' AND journal_id IS NOT NULL "
                              "AND id NOT IN (SELECT ref_id FROM journal WHERE ref_type='expense_party' AND ref_id IS NOT NULL)", (pid, start)).fetchall():
            u = db.execute("SELECT COALESCE(SUM(debit-credit),0) FROM journal_line WHERE journal_id=? AND account_id=?", (inv["journal_id"], pacc[0])).fetchone()[0]
            if not u:
                continue
            ls = ([{"account_id": acc["id"], "debit": rs(u)}, {"party_id": pid, "credit": rs(u)}] if u > 0
                  else [{"party_id": pid, "debit": rs(-u)}, {"account_id": acc["id"], "credit": rs(-u)}])
            A.post(db, user, inv["doc_date"], "JV", "%s on %s is shop expense: to %s (not a customer)" % (inv["number"], pacc[1], acc["name"]), ls,
                   ref_type="expense_party", ref_id=inv["id"], commit=False)
            n += 1
        for j in db.execute("SELECT j.id FROM journal j JOIN invoice i ON i.id=j.ref_id WHERE j.ref_type='expense_party' AND COALESCE(j.voided,0)=0 "
                            "AND i.party_id=? AND i.status<>'posted' AND i.journal_id IS NOT NULL "
                            "AND EXISTS (SELECT 1 FROM journal x WHERE x.id=i.journal_id AND x.voided=1)", (pid,)).fetchall():
            rev = [{"account_id": l["account_id"], "debit": rs(l["credit"]), "credit": rs(l["debit"])} for l in
                   db.execute("SELECT * FROM journal_line WHERE journal_id=?", (j[0],)).fetchall()]
            A.post(db, user, _today_s(db), "VOID", "Void of the expense move (its bill was voided)", rev, commit=False, reversal_of=j[0])
            db.execute("UPDATE journal SET voided=1 WHERE id=?", (j[0],))
            n += 1
    return n


def _today_s(db):
    try:
        from .db import today
        return today()
    except Exception:
        import datetime as _dt
        return (_dt.datetime.utcnow() + _dt.timedelta(hours=5)).date().isoformat()


def _route_sweep(fn):
    @functools.wraps(fn)
    def wrapped(ctx):
        res = fn(ctx)
        try:
            db = _G["g"]["DB"]
            if expense_parties(db):
                u = (ctx.get("user") or {}).get("username") or "system"
                if sweep(db, u):
                    db.commit()
        except Exception:
            try:
                _G["g"]["DB"].rollback()
            except Exception:
                pass
            sys.stderr.write("v17pw11 expense sweep: " + traceback.format_exc())
        return res
    wrapped._v17pw11 = True
    return wrapped


def api_conf(ctx):
    """Admin: GET-like answer of the three settings; body keys udhaar_skip / udhaar_keep (party ids) and short_accounts {user: code}."""
    from .db import set_setting
    u = ctx.get("user") or {}
    if not any(p in ("owner", "admin") for p in str(u.get("role") or "").split("+")):
        raise ErpError("Yeh sirf admin kar sakta hai")
    db = _G["g"]["DB"]
    b = ctx.get("body") or {}
    for key, name in (("udhaar_skip", "counter_udhaar_skip"), ("udhaar_keep", "counter_udhaar_keep")):
        if key in b:
            ids = sorted(_ids(",".join(str(x) for x in b[key]) if isinstance(b[key], list) else b[key]))
            for i in ids:
                if not db.execute("SELECT 1 FROM party WHERE id=?", (i,)).fetchone():
                    raise ErpError("Party %s not found" % i)
            set_setting(db, name, ",".join(str(i) for i in ids))
            audit(db, u.get("username"), "setting." + name, ",".join(str(i) for i in ids))
    if "short_accounts" in b:
        m = b["short_accounts"] if isinstance(b["short_accounts"], dict) else {}
        for k, v in m.items():
            if not db.execute("SELECT 1 FROM account WHERE code=? AND is_group=0", (str(v),)).fetchone():
                raise ErpError("Account %s not found" % v)
        set_setting(db, "counter_short_accounts", json.dumps({str(k): str(v) for k, v in m.items()}))
        audit(db, u.get("username"), "setting.counter_short_accounts", json.dumps(m))
    if "expense_parties" in b:
        m = b["expense_parties"] if isinstance(b["expense_parties"], dict) else {}
        for k, v in m.items():
            if not str(k).isdigit() or not db.execute("SELECT 1 FROM party WHERE id=?", (int(k),)).fetchone():
                raise ErpError("Party %s not found" % k)
            if not db.execute("SELECT 1 FROM account WHERE code=? AND is_group=0", (str(v),)).fetchone():
                raise ErpError("Account %s not found" % v)
        set_setting(db, "counter_expense_parties", json.dumps({str(k): str(v) for k, v in m.items()}))
        if "expense_from_id" in b:
            set_setting(db, "counter_expense_from_id", str(int(b["expense_from_id"] or 0)))
        elif not setting(db, "counter_expense_from_id", ""):
            set_setting(db, "counter_expense_from_id", str(db.execute("SELECT COALESCE(MAX(id),0) FROM invoice").fetchone()[0]))
        audit(db, u.get("username"), "setting.counter_expense_parties", json.dumps(m))
    moved = sweep(db, u.get("username") or "admin")
    db.commit()
    from . import ext12 as X
    users = [r[0] for r in db.execute("SELECT DISTINCT username FROM counter_cash")] if db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='counter_cash'").fetchone() else []
    return {"ok": True, "udhaar_skip": setting(db, "counter_udhaar_skip", ""), "udhaar_keep": setting(db, "counter_udhaar_keep", ""),
            "short_accounts": setting(db, "counter_short_accounts", ""),
            "short_account_of": {x: (tuple(a)[1:] if a else None) for x in users for a in [staff_account(db, x)]},
            "counter_udhaar_customers": [db.execute("SELECT name FROM party WHERE id=?", (i,)).fetchone()[0] for i in sorted(X.counter_customer_ids(db))],
            "taken_out_as_regular": len(regular_ids(db)), "expense_parties": setting(db, "counter_expense_parties", ""),
            "expense_from_id": setting(db, "counter_expense_from_id", ""), "expense_moves_now": moved}


def install(g):
    if g.get("_v17pw11_counterfix"):
        return
    g["_v17pw11_counterfix"] = True
    _G["g"] = g
    from . import ext12 as X
    if not getattr(X.counter_customer_ids, "_v17pw11", False):
        X.counter_customer_ids = _ccids_wrap(X.counter_customer_ids)
    g["route"]("POST", "/api/counterfix/conf", "users")(api_conf)
    R = g.get("ROUTES") or []
    for i, rt in enumerate(R):                                 # after a counter bill / return / void: move expense-party bills
        try:
            pat = rt[1].pattern if hasattr(rt[1], "pattern") else ""
        except Exception:
            continue
        if (isinstance(rt, tuple) and rt[0] == "POST" and not getattr(rt[3], "_v17pw11", False) and
                any(w in pat for w in ("/sale$", "/return", "/void$", "/api/invoices$", "/receive$", "/delete"))):
            R[i] = (rt[0], rt[1], rt[2], _route_sweep(rt[3])) + tuple(rt[4:])
    try:
        from . import cashshort as CS
        if not getattr(CS.close_past, "_v17pw11", False):
            CS.close_past = _close_past_wrap(CS.close_past)
    except Exception:
        sys.stderr.write("v17pw11 cash short: " + traceback.format_exc())
