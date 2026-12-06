"""v15a: the mobile app - the ERP installs on a phone (home screen icon, opens like an app) with one home screen for each job:
order booking, recovery, loading / unloading, and the owner's figures and approvals.

Salesmen: the owner puts each customer under a salesman. A salesman who has parties sees only those (customer lists, his orders,
his recovery list); a user with no parties, and the owner / manager / accountant, see everyone.

Recovery: the due list (most late first) from the bill-wise aging; the money received is a receipt voucher against the party
(oldest bills first) into the collector's own cash account ("Cash with <name>"), or straight into a bank / JazzCash account when
the customer paid there. It waits for the approval (accountant's check, then the owner) like every staff entry. When the
collector hands the cash in at the shop, that hand-over moves it from his cash to the shop cash (also after approval).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import json
import re
import struct
import zlib

from .db import ErpError, audit, rs, to_paisa, qn

_G = {}
LOCAL_T = ("party_rep", "rec_cash")
WIDE = ("owner", "admin", "manager", "accountant", "approver")
IOS = re.compile(r"iPhone|iPad|iPod", re.I)


def _db():
    return _G["g"]["DB"]


def _today():
    return dt.date.today().isoformat()


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS party_rep(party_id INTEGER PRIMARY KEY, username TEXT NOT NULL, set_by TEXT DEFAULT '', set_at TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_party_rep_u ON party_rep(username);
CREATE TABLE IF NOT EXISTS rec_cash(username TEXT PRIMARY KEY, account_id INT NOT NULL);
CREATE TABLE IF NOT EXISTS rplan(pdate TEXT NOT NULL, party_id INTEGER NOT NULL, added_by TEXT DEFAULT '', added_at TEXT DEFAULT '',
  done INTEGER DEFAULT 0, done_by TEXT DEFAULT '', done_at TEXT DEFAULT '', note TEXT DEFAULT '', PRIMARY KEY(pdate, party_id));
CREATE INDEX IF NOT EXISTS ix_rplan_p ON rplan(party_id);
""")
    db.commit()                                                       # v15f3: these go to the other computer too


def _parts(role):
    return [x for x in str(role or "").split("+") if x]


def _can(user, p):
    from . import auth
    return auth.can(user, p)


# ---------------------------------------------------------------- salesmen and their parties
def limited(db, user):
    """The party ids a salesman may work on, or None when he sees everyone."""
    if not user or any(p in WIDE for p in _parts(user.get("role"))):
        return None
    ids = {r[0] for r in db.execute("SELECT party_id FROM party_rep WHERE username=?", (user["username"],))}
    return ids or None


def reps(db):
    from . import auth
    users = []
    for u in db.execute("SELECT username, role, full_name, active FROM user ORDER BY username"):
        ps = auth.ROLES.get(u["role"], ())
        if u["active"] and ("order" in ps or "recover" in ps) and not any(x in WIDE for x in _parts(u["role"])):   # office users see everyone anyway
            users.append({"username": u["username"], "name": u["full_name"] or u["username"], "role": u["role"],
                          "parties": db.execute("SELECT COUNT(*) FROM party_rep WHERE username=?", (u["username"],)).fetchone()[0]})
    parties = [{"id": r["id"], "name": r["name"], "city": r["city"] or "", "phone": r["phone"] or "", "rep": r["rep"] or ""}
               for r in db.execute("SELECT p.id, p.name, p.city, p.phone, r.username rep FROM party p LEFT JOIN party_rep r ON r.party_id=p.id "
                                   "WHERE p.kind='customer' AND p.active=1 ORDER BY p.name")]
    return {"users": users, "parties": parties}


def set_reps(db, user, b):
    ids = b.get("party_ids") or []
    if not isinstance(ids, list) or not ids:
        raise ErpError("Tick the parties first")
    who = str(b.get("username") or "").strip().lower()
    if who:
        from . import auth
        u = db.execute("SELECT role, active FROM user WHERE username=?", (who,)).fetchone()
        if not u or not u["active"]:
            raise ErpError("This user was not found")
        ps = auth.ROLES.get(u["role"], ())
        if "order" not in ps and "recover" not in ps:
            raise ErpError("%s is not an order booker or recovery person" % who)
    n = 0
    for pid in ids:
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            continue
        if not db.execute("SELECT 1 FROM party WHERE id=? AND kind='customer'", (pid,)).fetchone():
            continue
        if who:
            db.execute("INSERT INTO party_rep(party_id, username, set_by, set_at) VALUES(?,?,?,?) ON CONFLICT(party_id) DO UPDATE SET "
                       "username=excluded.username, set_by=excluded.set_by, set_at=excluded.set_at", (pid, who, user, _now()))
        else:
            db.execute("DELETE FROM party_rep WHERE party_id=?", (pid,))
        n += 1
    audit(db, user, "mobile.reps", "%d parties -> %s" % (n, who or "(no salesman)"))
    db.commit()
    return {"ok": True, "changed": n}


# ---------------------------------------------------------------- recovery
def _party(db, pid):
    p = db.execute("SELECT * FROM party WHERE id=?", (int(pid),)).fetchone()
    if not p or p["kind"] != "customer":
        raise ErpError("Customer not found")
    return p


def _mine_ok(db, user, pid):
    lim = limited(db, user)
    if lim is not None and int(pid) not in lim:
        raise ErpError("This party is not in your list")


def _bal(db, account_id):
    return db.execute("SELECT COALESCE(SUM(debit-credit),0) FROM journal_line WHERE account_id=?", (account_id,)).fetchone()[0]


def due_list(db, user, q="", late_only=False):
    from . import bills as B
    lim = limited(db, user)
    today = _today()
    asd = dt.date.fromisoformat(today)
    q = re.sub(r"\s+", " ", str(q or "").strip().lower())
    out = []
    rep = {r[0]: r[1] for r in db.execute("SELECT party_id, username FROM party_rep")}
    for p in db.execute("SELECT * FROM party WHERE kind='customer' AND active=1 ORDER BY name").fetchall():
        if lim is not None and p["id"] not in lim:
            continue
        if q and q not in (p["name"] + " " + (p["city"] or "") + " " + (p["phone"] or "")).lower():
            continue
        bl, adv = B.open_items(db, p, today)
        bal = sum(b["open"] for b in bl) - adv
        if bal <= 0:
            continue
        late, maxd = 0, 0
        for b in bl:
            d = (asd - dt.date.fromisoformat(b["due_date"])).days
            if b["open"] and d > 0:
                late += b["open"]
                maxd = max(maxd, d)
        if late_only and not late:
            continue
        lr = db.execute("SELECT MAX(j.vdate) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND l.credit>0 AND j.vtype='RV' "
                        "AND j.voided=0", (p["account_id"],)).fetchone()[0]
        out.append({"party_id": p["id"], "name": p["name"], "city": p["city"] or "", "phone": p["phone"] or "", "balance": rs(bal), "late": rs(late),
                    "days": maxd, "last_paid": lr or "", "rep": rep.get(p["id"], ""), "limit": rs(p["credit_limit"] or 0)})
    out.sort(key=lambda x: (-x["days"] if x["late"] else 1, -x["late"], -x["balance"]))
    return {"rows": out, "total": rs(sum(to_paisa(x["balance"]) for x in out)), "late": rs(sum(to_paisa(x["late"]) for x in out)),
            "limited": lim is not None}


def party_card(db, user, pid):
    from . import reports as R
    p = _party(db, pid)
    _mine_ok(db, user, p["id"])
    ab = R.aging_bills(db, _today(), p["id"])
    try:                                                              # v17px12: each open bill opens on the phone (its journal id)
        from . import bills as B
        opened = [b for b in B.open_items(db, p, _today())[0] if b["open"]]
        if len(opened) == len(ab["bills"]):
            for x, b in zip(ab["bills"], opened):
                x["journal_id"], x["invoice_id"] = b["journal_id"], b.get("invoice_id")
    except Exception:
        pass
    recs = [{"vno": r["vno"], "date": r["vdate"], "amount": rs(r["credit"]), "by": r["created_by"] or "", "journal_id": r["id"]}
            for r in db.execute("SELECT j.id, j.vno, j.vdate, l.credit, j.created_by FROM journal_line l JOIN journal j ON j.id=l.journal_id "
                                "WHERE l.account_id=? AND l.credit>0 AND j.vtype='RV' AND j.voided=0 ORDER BY j.vdate DESC, j.id DESC LIMIT 5", (p["account_id"],))]
    pend = [{"number": r["number"], "amount": rs(r["amount"]), "by": r["created_by"], "at": r["created_at"]}
            for r in db.execute("SELECT * FROM pending WHERE status='pending' AND path='/api/recovery/receive' ORDER BY id DESC")
            if str(json.loads(r["body"] or "{}").get("party_id")) == str(p["id"])]
    bal = _bal(db, p["account_id"])
    return {"party_id": p["id"], "name": p["name"], "phone": p["phone"] or "", "city": p["city"] or "", "balance": rs(bal),
            "credit_days": p["credit_days"] or 0, "limit": rs(p["credit_limit"] or 0), "bills": ab["bills"], "advance": ab["advance"],
            "receipts": recs, "pending": pend, "plan": _plan_safe(db, p["id"]), "loads": _loads_safe(db, p["id"])}


def _plan_safe(db, pid):
    try:
        return plan_of(db, pid)
    except Exception:
        return None



# ---------------------------------------------------------------- v17px12: one bill / payment in full on the phone
# Manesh, 10-11-2026: "Ye jo mobile pe bills ki detail arrhi hai inko click krne se inka pura detailed bill khulna chahiye mobile pe"
def bill_detail(db, user, jid):
    from . import bills as B
    from . import inventory as I
    j = db.execute("SELECT * FROM journal WHERE id=?", (int(jid),)).fetchone()
    if not j or j["voided"]:
        raise ErpError("This bill was not found (maybe deleted)")
    p = None
    for (aid,) in db.execute("SELECT DISTINCT account_id FROM journal_line WHERE journal_id=?", (j["id"],)).fetchall():
        r = db.execute("SELECT * FROM party WHERE account_id=? AND kind='customer'", (aid,)).fetchone()
        if r:
            p = r
            break
    if not p:
        raise ErpError("This entry has no customer")
    _mine_ok(db, user, p["id"])
    today = _today()
    asd = dt.date.fromisoformat(today)
    mine = [b for b in B.open_items(db, p, today)[0] if b["journal_id"] == j["id"]]
    left = [b for b in mine if b["open"]]
    open_ = sum(b["open"] for b in left)
    late = max([max((asd - dt.date.fromisoformat(b["due_date"])).days, 0) for b in left] or [0])
    due = min([b["due_date"] for b in left] or [b["due_date"] for b in mine] or [""])
    side = "credit" if j["vtype"] in ("RV", "CN") else "debit"
    amt = db.execute("SELECT COALESCE(SUM(%s),0) FROM journal_line WHERE journal_id=? AND account_id=?" % side, (j["id"], p["account_id"])).fetchone()[0]
    out = {"journal_id": j["id"], "kind": "voucher", "vno": j["vno"], "vtype": j["vtype"], "number": j["vno"], "date": j["vdate"],
           "narration": j["narration"] or "", "by": j["created_by"] or "", "party_id": p["id"], "party": p["name"], "phone": p["phone"] or "",
           "city": p["city"] or "", "amount": rs(amt), "open": rs(open_), "due_date": due, "days_late": late, "lines": [], "paid_by": [], "settled": []}
    inv = db.execute("SELECT id FROM invoice WHERE journal_id=? AND status='posted' ORDER BY id LIMIT 1", (j["id"],)).fetchone()
    if inv:
        d = I.get_invoice(db, inv[0])
        out.update(kind="bill", number=d["number"], title=d["title"], date=d["date"], subtotal=d["subtotal"], discount=d["discount"], total=d["total"],
                   paid=d["paid"], credit_days=d["credit_days"], due_parts=d.get("due_parts") or [], invoice_id=d["id"],
                   lines=[{"item": l["item"], "unit": l["unit"], "qty": l["qty"], "rate": l["rate"], "gross": l["gross"] or l["amount"],
                           "disc": round((l["disc"] or 0) + (l["disc_amt"] or 0), 2), "net": l["net"] or l["amount"]} for l in d["lines"]])
        try:
            if d.get("trip_id"):
                t = db.execute("SELECT number FROM trip WHERE id=?", (d["trip_id"],)).fetchone()
                if t:
                    out["trip"] = t[0]
        except Exception:
            pass
    else:
        out["title"] = {"RV": "Payment received (receipt)", "PV": "Payment di (party ko)", "JV": "Journal entry", "OB": "Opening balance",
                        "EV": "Expense", "SR": "Sale return", "CN": "Credit note", "DN": "Debit note"}.get(j["vtype"], j["vtype"] or "Entry")
        # v17px12b: the whole entry - every line (another party's line only as "doosri party"), who made it and when, its bill parts
        try:
            from .db import local_ts
            out["made_at"] = (local_ts(j["created_at"]) or "")[:16]
        except Exception:
            out["made_at"] = str(j["created_at"] or "")[:16]
        out["approved_by"] = (j["approved_by"] if "approved_by" in j.keys() else "") or ""
        ent, other = [], [0, 0]
        for l in db.execute("SELECT l.debit, l.credit, l.memo, a.name, a.party_id FROM journal_line l JOIN account a ON a.id=l.account_id "
                            "WHERE l.journal_id=? ORDER BY l.id", (j["id"],)).fetchall():
            if l["party_id"] and l["party_id"] != p["id"]:
                other[0] += l["debit"] or 0
                other[1] += l["credit"] or 0
                continue
            ent.append({"account": l["name"], "debit": rs(l["debit"] or 0), "credit": rs(l["credit"] or 0), "memo": l["memo"] or "",
                        "mine": l["party_id"] == p["id"]})
        if other[0] or other[1]:
            ent.append({"account": "Doosri parties", "debit": rs(other[0]), "credit": rs(other[1]), "memo": "", "mine": False})
        out["entries"] = ent
        if len(mine) > 1:
            out["parts"] = [{"memo": b.get("memo") or "", "due_date": b["due_date"], "amount": rs(b["amount"]), "open": rs(b["open"])} for b in mine]
        if side == "credit":                                      # a payment: into which cash / bank, and which bills it paid
            out["paid_by"] = [{"account": r[0], "amount": rs(r[1])} for r in db.execute(
                "SELECT a.name, SUM(l.debit) FROM journal_line l JOIN account a ON a.id=l.account_id WHERE l.journal_id=? AND l.debit>0 GROUP BY a.name",
                (j["id"],))]
            try:
                out["settled"] = [{"bill": r[0] or r[1], "date": r[2], "amount": rs(r[3])} for r in db.execute(
                    "SELECT i.number, j2.vno, j2.vdate, SUM(x.amount) FROM allocation x JOIN journal_line bl ON bl.id=x.bill_line_id "
                    "JOIN journal j2 ON j2.id=bl.journal_id LEFT JOIN invoice i ON i.journal_id=j2.id WHERE x.journal_id=? "
                    "GROUP BY bl.journal_id ORDER BY j2.vdate, j2.id", (j["id"],))]
            except Exception:
                out["settled"] = []
    return out


# ---------------------------------------------------------------- v17px12e: goods gone to the party, bill (rate) not made yet
# Manesh, 10-11-2026: "jese load hojae maal wo party ke ledger mein sbko show ho ke iska abhi tak rate pending hai baki ye ye maal gya hai".
# Godown slips (sale / return) still open and loaded delivery chalans without a sale bill. Shown with the ledger, never in its balance.
def _has_t(db, t):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone())


def pending_loads(db, party_id):
    from . import inventory as I
    out = []

    def lines(sql, args):
        ls = []
        for l in db.execute(sql, args).fetchall():
            ls.append({"item": I._label(l), "unit": l["unit"] or "", "qty": qn(l["qty"] or 0), "rate": rs(l["rate"] or 0),
                       "amount": rs((l["qty"] or 0) * (l["rate"] or 0) // 1000) if l["rate"] else 0})
        return ls
    if _has_t(db, "gslip"):
        for s_ in db.execute("SELECT * FROM gslip WHERE party_id=? AND status='open' AND kind IN ('sale','return') ORDER BY sdate, id", (int(party_id),)).fetchall():
            ls = lines("SELECT l.qty, l.rate, it.name, it.brand, it.weight_kg, it.unit FROM gslip_line l JOIN item it ON it.id=l.item_id WHERE l.slip_id=? ORDER BY l.id",
                       (s_["id"],))
            out.append({"kind": "slip", "sign": 1 if s_["kind"] == "sale" else -1, "number": s_["number"], "date": s_["sdate"] or str(s_["created_at"] or "")[:10],
                        "what": "Goods out" if s_["kind"] == "sale" else "Goods back", "by": s_["created_by"] or "", "note": s_["note"] or "",
                        "vehicle": s_["vehicle_no"] or "", "lines": ls})
    if _has_t(db, "chalan"):
        cols = {r[1] for r in db.execute("PRAGMA table_info(chalan)")}
        for c in db.execute("SELECT * FROM chalan WHERE party_id=? AND status='open' AND invoice_id IS NULL ORDER BY cdate, id", (int(party_id),)).fetchall():
            ls = lines("SELECT l.qty, l.rate, it.name, it.brand, it.weight_kg, it.unit FROM chalan_line l JOIN item it ON it.id=l.item_id WHERE l.chalan_id=? ORDER BY l.id",
                       (c["id"],))
            out.append({"kind": "chalan", "sign": 1, "number": c["number"], "date": c["cdate"], "what": "Goods loaded (chalan)",
                        "by": (c["loaded_by"] if "loaded_by" in cols else "") or c["created_by"] or "", "note": c["note"] or "",
                        "vehicle": c["vehicle"] or "", "lines": ls})
    for x in out:
        x["rate_pending"] = any(not l["rate"] for l in x["lines"])
        x["known"] = round(sum(l["amount"] for l in x["lines"]), 2)
    return out


def _load_text(x):
    items = ", ".join("%s x %g%s" % (l["item"], l["qty"], (" @ %s" % _money(l["rate"])) if l["rate"] else "") for l in x["lines"])
    t = "%s %s - %s: %s" % (u"\u26a0", x["what"], "RATE TO BE ENTERED" if x["rate_pending"] else "BILL TO BE MADE", items)
    if not x["rate_pending"] and x["known"]:
        t += " | andaazan Rs %s" % _money(x["known"])
    if x["note"]:
        t += " | Note: " + x["note"]
    return t + " (not in the balance)"


def _with_loads(rows, loads, opening, frm, to, make):
    """v17px12f: each goods-gone-without-a-bill as a line of the khata at its date (no amount, the balance as it stands).
    Manesh, 10-11-2026: "this entry should show in the ledger with its note; the rate is still to be entered"."""
    out = list(rows)
    for x in sorted(loads, key=lambda y: (y["date"] or "")):
        d = x["date"] or ""
        if to and d > to:
            continue
        pos = 0
        for i, r in enumerate(out):
            if (r.get("date") or "") <= d:
                pos = i + 1
        bal = out[pos - 1]["balance"] if pos else opening
        out.insert(pos, make(x, bal))
    return out


def _ledger_wrap(fn):
    """The ledger / statement of a customer also lists the goods gone without a bill (never in the balance)."""
    def w(ctx):
        res = fn(ctx)
        try:
            pid = _q(ctx, "party_id")
            if isinstance(res, dict) and pid:
                p = _db().execute("SELECT kind FROM party WHERE id=?", (int(pid),)).fetchone()
                if p and p["kind"] == "customer":
                    res["loads"] = pending_loads(_db(), int(pid))
                    if res["loads"] and isinstance(res.get("rows"), list):
                        res["rows"] = _with_loads(res["rows"], res["loads"], res.get("opening") or 0, _q(ctx, "from"), _q(ctx, "to"),
                                                  lambda x, bal: {"date": x["date"], "vno": x["number"], "vtype": "SLIP", "narration": _load_text(x),
                                                                  "debit": 0, "credit": 0, "balance": bal, "voided": False, "journal_id": None, "pending": True})
        except Exception:
            pass
        return res
    for a in dir(fn):
        if a.startswith("_v1"):
            try:
                setattr(w, a, getattr(fn, a))
            except Exception:
                pass
    w._v17px12e = True
    return w

# ---------------------------------------------------------------- v17px12d: the recovery plan - which parties on which day, contacted or not
# Manesh, 10-11-2026: "kal jis jis party se humne recovery krni hain usko hum select krte jaen taake kal ko koi miss na ho ... aur jo jo
# party se humara rabta hogya hai usko bhi ok krte jaen". Table rplan (one row per day and party) goes to the other computer too.
def _pdate(d):
    d = str(d or "").strip().lower()[:10]
    today = dt.date.fromisoformat(_today())
    if d in ("", "kal", "tomorrow"):
        return (today + dt.timedelta(days=1)).isoformat()
    if d in ("aaj", "today"):
        return today.isoformat()
    try:
        x = dt.date.fromisoformat(d)
    except ValueError:
        raise ErpError("Write the date properly")
    if abs((x - today).days) > 60:
        raise ErpError("A recovery list can only be made up to 60 days ahead / back")
    return x.isoformat()


def _days(db):
    t = dt.date.fromisoformat(_today())
    return {"today": t.isoformat(), "tomorrow": (t + dt.timedelta(days=1)).isoformat()}


def _received(db, pids, d):
    out = {}
    for k in range(0, len(pids), 400):
        part = list(pids[k:k + 400])
        for pid, amt in db.execute("SELECT p.id, SUM(l.credit) FROM party p JOIN journal_line l ON l.account_id=p.account_id JOIN journal j ON j.id=l.journal_id "
                                   "WHERE p.id IN (%s) AND j.vtype='RV' AND j.voided=0 AND j.reversal_of IS NULL AND j.vdate=? GROUP BY p.id"
                                   % ",".join("?" * len(part)), part + [d]):
            out[pid] = amt or 0
    return out


def plan_list(db, user, d):
    d = _pdate(d)
    lim = limited(db, user)
    due = {x["party_id"]: x for x in due_list(db, user)["rows"]}
    rows = []
    for r in db.execute("SELECT r.*, p.name, p.city, p.phone FROM rplan r JOIN party p ON p.id=r.party_id WHERE r.pdate=? ORDER BY r.added_at, p.name", (d,)).fetchall():
        if lim is not None and r["party_id"] not in lim:
            continue
        x = due.get(r["party_id"]) or {}
        rows.append({"party_id": r["party_id"], "name": r["name"], "city": r["city"] or "", "phone": r["phone"] or "", "balance": x.get("balance", 0),
                     "late": x.get("late", 0), "days": x.get("days", 0), "last_paid": x.get("last_paid", ""), "rep": x.get("rep", ""),
                     "done": bool(r["done"]), "done_by": r["done_by"] or "", "done_at": r["done_at"] or "", "note": r["note"] or "", "added_by": r["added_by"] or ""})
    got = _received(db, [x["party_id"] for x in rows], d)
    for x in rows:
        x["received"] = rs(got.get(x["party_id"], 0))
        x["ok"] = x["done"] or got.get(x["party_id"], 0) > 0
    rows.sort(key=lambda x: (x["ok"], -x["days"], -x["balance"]))
    back = (dt.date.fromisoformat(d) - dt.timedelta(days=7)).isoformat()
    left = []
    for r in db.execute("SELECT r.party_id, MAX(r.pdate) pd, p.name FROM rplan r JOIN party p ON p.id=r.party_id WHERE r.pdate<? AND r.pdate>=? AND r.done=0 "
                        "AND r.party_id NOT IN (SELECT party_id FROM rplan WHERE pdate=?) GROUP BY r.party_id ORDER BY p.name", (d, back, d)).fetchall():
        if lim is not None and r["party_id"] not in lim:
            continue
        if r["party_id"] not in due:                                    # nothing due any more: not left out
            continue
        if _received(db, [r["party_id"]], r["pd"]).get(r["party_id"]):    # paid that day: it was contacted
            continue
        left.append({"party_id": r["party_id"], "name": r["name"], "date": r["pd"], "balance": due[r["party_id"]]["balance"]})
    return dict(_days(db), date=d, rows=rows, count=len(rows), done_count=sum(1 for x in rows if x["ok"]),
                total=round(sum(x["balance"] for x in rows), 2), received=round(sum(x["received"] for x in rows), 2), left=left)


def plan_set(db, user, b):
    d = _pdate(b.get("date"))
    ids = b.get("party_ids") if isinstance(b.get("party_ids"), list) else [b.get("party_id")]
    on = bool(b.get("on", True))
    n = 0
    for pid in ids:
        try:
            p = _party(db, int(pid))
        except (TypeError, ValueError):
            continue
        _mine_ok(db, user, p["id"])
        if on:
            n += db.execute("INSERT OR IGNORE INTO rplan(pdate, party_id, added_by, added_at) VALUES(?,?,?,?)", (d, p["id"], user["username"], _now())).rowcount
        else:
            n += db.execute("DELETE FROM rplan WHERE pdate=? AND party_id=?", (d, p["id"])).rowcount
    if n:
        audit(db, user["username"], "recovery.plan", "%s %d parties %s list %s" % ("added" if on else "removed", n, "to" if on else "from", d))
    db.commit()
    c = db.execute("SELECT COUNT(*) FROM rplan WHERE pdate=?", (d,)).fetchone()[0]
    return {"ok": True, "changed": n, "date": d, "count": c}


def plan_done(db, user, b):
    d = _pdate(b.get("date") or "aaj")
    p = _party(db, b.get("party_id"))
    _mine_ok(db, user, p["id"])
    done = bool(b.get("done", True))
    note = " ".join(str(b.get("note") or "").split())[:200]
    db.execute("INSERT OR IGNORE INTO rplan(pdate, party_id, added_by, added_at) VALUES(?,?,?,?)", (d, p["id"], user["username"], _now()))
    if done:
        db.execute("UPDATE rplan SET done=1, done_by=?, done_at=?, note=? WHERE pdate=? AND party_id=?", (user["username"], _now(), note, d, p["id"]))
    else:
        db.execute("UPDATE rplan SET done=0, done_by='', done_at='', note=? WHERE pdate=? AND party_id=?", (note, d, p["id"]))
    audit(db, user["username"], "recovery.contact", "%s %s %s%s" % (p["name"], d, "contacted" if done else "contact undone", (": " + note) if note else ""))
    db.commit()
    return {"ok": True, "date": d, "party_id": p["id"], "done": done, "note": note}


def plan_of(db, pid):
    """The party's place in today's and tomorrow's list (for the party screen)."""
    D_ = _days(db)
    out = {}
    for k in ("today", "tomorrow"):
        r = db.execute("SELECT * FROM rplan WHERE pdate=? AND party_id=?", (D_[k], int(pid))).fetchone()
        out[k] = {"date": D_[k], "on": bool(r), "done": bool(r and r["done"]), "note": (r["note"] or "") if r else "", "by": (r["done_by"] or "") if r else ""}
    return out

# ---------------------------------------------------------------- v17px12c: the party's whole ledger (khata) on the phone
# Manesh, 10-11-2026: "poora ledger bhi open ho party ka". Deleted (voided) entries and their reversals stay out, as everywhere.
KIND = {"SI": "Sale bill", "SR": "Sale return", "RV": "Payment received", "PV": "Payment di", "OB": "Opening", "JV": "Journal", "EV": "Expense",
        "CN": "Credit note", "DN": "Debit note"}


def party_ledger(db, user, pid, frm="", to=""):
    p = _party(db, pid)
    _mine_ok(db, user, p["id"])
    today = _today()
    try:
        to = dt.date.fromisoformat(str(to or today)[:10]).isoformat()
        frm = dt.date.fromisoformat(str(frm)[:10]).isoformat() if frm else (dt.date.fromisoformat(to) - dt.timedelta(days=90)).isoformat()
    except ValueError:
        raise ErpError("Write the date properly")
    if frm > to:
        frm, to = to, frm
    base = ("FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND j.voided=0 AND j.reversal_of IS NULL")
    opening = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) " + base + " AND j.vdate<?", (p["account_id"], frm)).fetchone()[0]
    rows = []
    for r in db.execute("SELECT l.journal_id, l.debit, l.credit, j.vdate, j.vno, j.vtype, j.narration " + base +
                        " AND j.vdate>=? AND j.vdate<=? ORDER BY j.vdate, j.id, l.id", (p["account_id"], frm, to)).fetchall():
        last = rows[-1] if rows else None
        if last and last["journal_id"] == r["journal_id"] and bool(last["_d"]) == bool(r["debit"]) and bool(last["_c"]) == bool(r["credit"]):
            last["_d"] += r["debit"] or 0                                # a bill due in parts: one row
            last["_c"] += r["credit"] or 0
            continue
        rows.append({"journal_id": r["journal_id"], "date": r["vdate"], "number": r["vno"], "vtype": r["vtype"], "kind": KIND.get(r["vtype"], r["vtype"] or ""),
                     "narration": r["narration"] or "", "_d": r["debit"] or 0, "_c": r["credit"] or 0})
    jids = [x["journal_id"] for x in rows]
    inv, items, other = {}, {}, {}
    for k in range(0, len(jids), 400):
        part = jids[k:k + 400]
        ph = ",".join("?" * len(part))
        for x in db.execute("SELECT id, journal_id, number, doc_type, kind_note FROM invoice WHERE journal_id IN (%s)" % ph, part):
            inv[x["journal_id"]] = x
        for x in db.execute("SELECT i.journal_id, it.name, it.brand, it.weight_kg, l.qty, it.unit FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                            "JOIN item it ON it.id=l.item_id WHERE i.journal_id IN (%s) ORDER BY l.id" % ph, part):
            items.setdefault(x["journal_id"], []).append(x)
        for x in db.execute("SELECT l.journal_id, a.name FROM journal_line l JOIN account a ON a.id=l.account_id WHERE l.journal_id IN (%s) "
                            "AND l.account_id<>? AND (a.party_id IS NULL OR a.party_id=?) ORDER BY l.id" % ph, part + [p["account_id"], p["id"]]):
            if not re.search(r"sales|stock|cost of goods|discount", x["name"] or "", re.I):
                other.setdefault(x["journal_id"], [])
                if x["name"] not in other[x["journal_id"]]:
                    other[x["journal_id"]].append(x["name"])
    LD = _loads_safe(db, p["id"])
    bal, td, tc, out = opening, 0, 0, []
    for x in rows:
        bal += x["_d"] - x["_c"]
        td += x["_d"]
        tc += x["_c"]
        i = inv.get(x["journal_id"])
        if i:
            x["number"] = i["number"] or x["number"]
            x["kind"] = "Counter bill" if (i["kind_note"] or "") == "POS" else ("Counter return" if (i["kind_note"] or "") == "POSR" else KIND.get(i["doc_type"], x["kind"]))
            its = items.get(x["journal_id"]) or []
            desc = ", ".join("%s %s" % (("%s %s" % (t["name"], t["brand"] or "")).strip() + (" %g kg" % t["weight_kg"] if t["weight_kg"] else ""), "x %g" % qn(t["qty"]))
                             for t in its[:2]) + (" +%d more" % (len(its) - 2) if len(its) > 2 else "")
        elif x["vtype"] in ("RV", "PV"):
            desc = ", ".join(other.get(x["journal_id"]) or []) + ((" | " + x["narration"]) if x["narration"] else "")
        else:
            desc = x["narration"]
        out.append({"journal_id": x["journal_id"], "date": x["date"], "number": x["number"], "kind": x["kind"], "desc": desc[:140],
                    "debit": rs(x["_d"]), "credit": rs(x["_c"]), "balance": rs(bal)})
    return {"party_id": p["id"], "name": p["name"], "phone": p["phone"] or "", "city": p["city"] or "", "from": frm, "to": to,
            "opening": rs(opening), "closing": rs(bal), "total_debit": rs(td), "total_credit": rs(tc),
            "rows": _with_loads(out, LD, rs(opening), frm, to, lambda x, b: {"journal_id": None, "date": x["date"], "number": x["number"], "pending": True,
                                                                       "kind": "Rate to be entered" if x["rate_pending"] else "Bill to be made",
                                                                       "desc": _load_text(x)[2:], "debit": 0, "credit": 0, "balance": b}),
            "loads": LD}


def _loads_safe(db, pid):
    try:
        return pending_loads(db, pid)
    except Exception:
        return []


def print_statement(ctx):
    """The customer's khata in three languages (urdubill), for a recovery / order booker - his own parties only."""
    q = ctx.get("q") or {}
    pid = (q.get("party_id") or ["0"])[0]
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        raise ErpError("Choose the party")
    p = _party(_db(), pid)
    _mine_ok(_db(), ctx["user"], p["id"])
    from . import urdubill as UB
    ctx2 = dict(ctx, user=dict(ctx["user"], role="owner"))         # the party is checked above; the khata reads the ledger as the office does
    out = UB.print_statement(ctx2)
    ctx["ctype"] = ctx2.get("ctype", "text/html; charset=utf-8")
    return out

# ---------------------------------------------------------------- v17px12: the recovery list as a PDF (WhatsApp / print)
# Manesh, 10-11-2026: "recovery ki list download bhi ho sake whatsapp pe bhejne ya print krne ke liye". A plain PDF, written here
# (no PDF library on the server or the shop computer): Helvetica, A4, the list most-late first.
_HW = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + \
      [278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611,
       722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556,
       556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]


def _pdf_s(s):
    s = " ".join(str(s if s is not None else "").split())
    return s.encode("cp1252", "replace").decode("cp1252")


def _pdf_w(s, size, bold=False):
    w = sum(_HW[ord(c) - 32] if 32 <= ord(c) <= 126 else 556 for c in s)
    return w * size / 1000.0 * (1.06 if bold else 1.0)


def _pdf_fit(s, size, width, bold=False):
    s = _pdf_s(s)
    if _pdf_w(s, size, bold) <= width:
        return s
    while s and _pdf_w(s + "..", size, bold) > width:
        s = s[:-1]
    return s.rstrip() + ".."


class _Pdf:
    W, H = 595.28, 841.89

    def __init__(self):
        self.pages = []
        self.cur = None

    def page(self):
        self.cur = []
        self.pages.append(self.cur)

    def text(self, x, y, s, size=9.0, bold=False, right=False, rgb=None):
        try:
            from .i18n import loc
            s = loc(str(s if s is not None else ""))
        except Exception:
            pass
        s = _pdf_s(s)
        if right:
            x -= _pdf_w(s, size, bold)
        e = s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        col = ("%.3f %.3f %.3f rg " % rgb) if rgb else ""
        self.cur.append("BT %s/%s %.2f Tf %.2f %.2f Td (%s) Tj ET%s" % (col, "F2" if bold else "F1", size, x, y, e, " 0 g" if rgb else ""))

    def box(self, x, y, w, h, gray):
        self.cur.append("%.3f g %.2f %.2f %.2f %.2f re f 0 g" % (gray, x, y, w, h))

    def line(self, x1, y1, x2, y2, gray=0.78, lw=0.5):
        self.cur.append("%.3f G %.2f w %.2f %.2f m %.2f %.2f l S 0 G" % (gray, lw, x1, y1, x2, y2))

    def bytes(self):
        objs = ["<< /Type /Catalog /Pages 2 0 R >>", None,
                "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
                "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
        kids = []
        for ops in self.pages:
            body = "\n".join(ops).encode("cp1252", "replace")
            objs.append(b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream")
            objs.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents %d 0 R >>"
                        % (self.W, self.H, len(objs)))
            kids.append(len(objs))
        objs[1] = "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join("%d 0 R" % k for k in kids), len(kids))
        out, offs = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
        for i, o in enumerate(objs, 1):
            offs.append(len(out))
            out += b"%d 0 obj\n" % i + (o if isinstance(o, bytes) else o.encode("latin-1")) + b"\nendobj\n"
        x = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
        out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
        return bytes(out)


def _money(v):
    v = float(v or 0)
    return format(int(round(v)), ",") if abs(v - round(v)) < 0.005 else format(v, ",.2f")


def _dmy(d):
    d = str(d or "")
    return "%s-%s-%s" % (d[8:10], d[5:7], d[:4]) if re.match(r"^\d{4}-\d{2}-\d{2}", d) else d


def due_pdf(db, user, q="", late_only=False, plan=""):
    from .db import setting
    if plan:                                                          # v17px12d: one day's recovery list, with contacted or not
        pl = plan_list(db, user, plan)
        r = {"rows": pl["rows"], "total": pl["total"], "late": round(sum(x["late"] for x in pl["rows"]), 2), "limited": limited(db, user) is not None}
        q, late_only = "", False
    else:
        r = due_list(db, user, q, late_only)
    rows = r["rows"]
    P = _Pdf()
    L, R = 28.0, P.W - 28.0
    # columns: (title, x, width, right-aligned)
    cols = [("#", L, 18, False), ("Party", L + 18, 150, False), ("Ilaqa", L + 168, 62, False), ("Phone", L + 230, 62, False),
            ("Balance (Rs)", L + 292, 62, True), ("Late (Rs)", L + 354, 56, True), ("Days", L + 410, 24, True),
            ("Aakhri pay", L + 438, 50, False), ("Received (Rs)", L + 488, 51, False)]
    rh, fs = 15.0, 8.3
    co = setting(db, "company", "My Company") or "Karvaan"
    now = dt.datetime.now()
    filt = []
    if q:
        filt.append('dhoond: "%s"' % q)
    if late_only:
        filt.append("overdue only")
    if r["limited"]:
        filt.append("only %s's parties" % user["username"])
    if plan:
        filt.insert(0, "%s's recovery list: %d parties, %d contacted" % (_dmy(pl["date"]), pl["count"], pl["done_count"]))
        cols[7] = ("Contacted", cols[7][1], cols[7][2], False)

    def head_row(y):
        P.box(L, y - 4, R - L, rh, 0.86)
        for t, x, w, right in cols:
            P.text(x + w - 3 if right else x + 2, y, t, 7.8, True, right)
        return y - rh

    def foot(n, total):
        P.line(L, 34, R, 34, 0.8)
        P.text(L, 24, "%s - Recovery list - %s" % (co, now.strftime("%d-%m-%Y %H:%M")), 7, False, False, (0.4, 0.4, 0.4))
        P.text(R, 24, "Page %d / %d" % (n, total), 7, False, True, (0.4, 0.4, 0.4))

    P.page()
    y = P.H - 46
    P.text(L, y, co, 15, True)
    P.text(R, y, "Recovery list", 13, True, True)
    y -= 18
    P.text(L, y, "Date: %s   |   Parties: %d   |   Made by: %s" % (now.strftime("%d-%m-%Y"), len(rows), user["username"]), 9)
    y -= 14
    P.text(L, y, "Total balance: Rs %s" % _money(r["total"]), 10, True)
    P.text(L + 200, y, "Late: Rs %s" % _money(r["late"]), 10, True, False, (0.72, 0.1, 0.1))
    if filt:
        y -= 13
        P.text(L, y, "Filter: " + ", ".join(filt), 8.5, False, False, (0.35, 0.35, 0.35))
    y -= 22
    y = head_row(y)
    for i, x in enumerate(rows, 1):
        if y < 50:
            P.page()
            y = head_row(P.H - 46)
        if i % 2 == 0:
            P.box(L, y - 4, R - L, rh, 0.955)
        late = float(x["late"] or 0) > 0
        red = (0.72, 0.1, 0.1) if late else None
        vals = [str(i), x["name"], x["city"], x["phone"], _money(x["balance"]), _money(x["late"]) if late else "-",
                str(x["days"]) if late else "-", (("Done" if x.get("ok") else "Baqi") if plan else (_dmy(x["last_paid"]) if x["last_paid"] else "-")), ""]
        for (t, cx, w, right), v in zip(cols, vals):
            v = _pdf_fit(v, fs, w - 5)
            P.text(cx + w - 3 if right else cx + 2, y, v, fs, t == "Balance (Rs)", right, red if t in ("Late (Rs)", "Days") else None)
        P.line(cols[-1][1] + 4, y - 3, R - 3, y - 3, 0.6, 0.4)       # a line to write the amount received
        y -= rh
    if y < 60:
        P.page()
        y = P.H - 46
    P.line(L, y + rh - 4, R, y + rh - 4, 0.3, 0.8)
    P.text(cols[1][1] + 2, y - 2, "Kul (%d parties)" % len(rows), 9, True)
    P.text(cols[4][1] + cols[4][2] - 3, y - 2, _money(r["total"]), 9, True, True)
    P.text(cols[5][1] + cols[5][2] - 3, y - 2, _money(r["late"]), 9, True, True, (0.72, 0.1, 0.1))
    if not rows:
        P.text(L, y - 22, "Nobody owes anything.", 10)
    for k in range(len(P.pages)):                                   # the page numbers, once the count is known
        P.cur = P.pages[k]
        foot(k + 1, len(P.pages))
    return P.bytes()


def _cash_acct(db, username, make=True):
    r = db.execute("SELECT account_id FROM rec_cash WHERE username=?", (username,)).fetchone()
    if r and db.execute("SELECT 1 FROM account WHERE id=?", (r[0],)).fetchone():
        return r[0]
    if not make:
        return None
    from . import acct
    u = db.execute("SELECT full_name FROM user WHERE username=?", (username,)).fetchone()
    name = "CASH WITH %s (RECOVERY)" % ((u["full_name"] if u and u["full_name"] else username).upper())[:40]
    have = {r[0] for r in db.execute("SELECT code FROM account WHERE code LIKE '11__'")}
    code = next((str(c) for c in range(1150, 1200) if str(c) not in have), None)
    if not code:
        raise ErpError("No free account code for the collector's cash")
    parent = db.execute("SELECT parent_id FROM account WHERE code='1100'").fetchone()
    pcode = db.execute("SELECT code FROM account WHERE id=?", (parent[0],)).fetchone()[0] if parent and parent[0] else None

    class NC:
        def __init__(s, d): s._d = d
        def commit(s): pass
        def __getattr__(s, k): return getattr(s._d, k)
    aid = acct.create_account(NC(db), username, code, name, "asset", pcode, 0)
    db.execute("INSERT OR REPLACE INTO rec_cash(username, account_id) VALUES(?,?)", (username, aid))
    return aid


def pay_accounts(db, user):
    mine = _cash_acct(db, user["username"], make=False)
    office = any(x in WIDE for x in _parts(user.get("role")))
    out = [{"code": "cash", "name": "Cash in Hand (office)" if office else "Cash (mere paas)"}]
    for r in db.execute("SELECT code, name FROM account WHERE is_group=0 AND active=1 AND party_id IS NULL AND code LIKE '12__' ORDER BY code"):
        out.append({"code": r["code"], "name": r["name"]})
    return {"accounts": out, "my_cash_account": mine}


def receive(db, user, b):
    from . import acct
    p = _party(db, b.get("party_id"))
    _mine_ok(db, user, p["id"])
    amt = to_paisa(b.get("amount") or 0)
    if amt <= 0:
        raise ErpError("Write the amount")
    if amt > 50000000 * 100:
        raise ErpError("The amount is too large")
    mode = str(b.get("mode") or "cash")
    if mode == "cash" and any(x in WIDE for x in _parts(user.get("role"))):
        code = "1100"                                       # the owner / manager / accountant: straight into the office cash
    elif mode == "cash":
        aid = _cash_acct(db, user["username"])
        code = db.execute("SELECT code FROM account WHERE id=?", (aid,)).fetchone()[0]
    else:
        a = db.execute("SELECT code FROM account WHERE code=? AND is_group=0 AND party_id IS NULL AND code LIKE '12__'", (mode,)).fetchone()
        if not a:
            raise ErpError("This bank / mobile wallet account was not found")
        code = a[0]
    note = " ".join(str(b.get("note") or "").split())[:120]
    nar = "Recovery by %s%s" % (user["username"], (": " + note) if note else "")
    jid = acct.receipt(db, user["username"], _today(), p["id"], rs(amt), code, nar)
    vno = db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()
    left = _bal(db, p["account_id"])
    return {"ok": True, "journal_id": jid, "vno": vno[0] if vno else "", "party": p["name"], "phone": p["phone"] or "", "amount": rs(amt),
            "balance": rs(left), "account": code}


def handover(db, user, b):
    from . import acct
    amt = to_paisa(b.get("amount") or 0)
    if amt <= 0:
        raise ErpError("Write the amount")
    aid = _cash_acct(db, user["username"], make=False)
    if not aid:
        raise ErpError("You have no recovery cash")
    have = _bal(db, aid)
    if amt > have:
        raise ErpError("You only have Rs %s (already approved)" % format(rs(have), ",.0f"))
    to = str(b.get("to") or "1100")
    if to not in ("1100", "1105"):
        raise ErpError("Choose Cash in Hand or Cash at Counter")
    jid = acct.post(db, user["username"], _today(), "JV", "Recovery cash handed over by %s" % user["username"],
                    [{"account": to, "debit": rs(amt), "memo": "Recovery cash from %s" % user["username"]},
                     {"account_id": aid, "credit": rs(amt), "memo": "Handed over at the shop"}])
    return {"ok": True, "journal_id": jid, "amount": rs(amt)}


def mine(db, user):
    aid = _cash_acct(db, user["username"], make=False)
    bal = _bal(db, aid) if aid else 0
    today = _today()
    recs = []
    if True:
        for r in db.execute("SELECT j.vno, j.vdate, j.narration, l.credit, a.name pn FROM journal j JOIN journal_line l ON l.journal_id=j.id "
                            "JOIN account a ON a.id=l.account_id WHERE j.vtype='RV' AND j.voided=0 AND j.created_by=? AND j.vdate=? AND l.credit>0 "
                            "AND a.party_id IS NOT NULL ORDER BY j.id DESC", (user["username"], today)):
            recs.append({"vno": r["vno"], "party": r["pn"], "amount": rs(r["credit"])})
    pend = []
    for r in db.execute("SELECT * FROM pending WHERE status='pending' AND created_by=? AND path IN ('/api/recovery/receive','/api/recovery/handover') ORDER BY id DESC",
                        (user["username"],)):
        bd = json.loads(r["body"] or "{}")
        pn = ""
        if bd.get("party_id"):
            x = db.execute("SELECT name FROM party WHERE id=?", (bd["party_id"],)).fetchone()
            pn = x[0] if x else ""
        pend.append({"number": r["number"], "kind": "handover" if r["path"].endswith("handover") else "receive", "party": pn,
                     "amount": rs(to_paisa(bd.get("amount") or 0)), "mode": bd.get("mode") or "cash"})
    return {"cash": rs(bal), "today": recs, "today_total": rs(sum(to_paisa(x["amount"]) for x in recs)), "pending": pend,
            "pending_total": rs(sum(to_paisa(x["amount"]) for x in pend if x["kind"] == "receive"))}


# ---------------------------------------------------------------- home and owner
def home(db, user):
    ps = {p: _can(user, p) for p in ("order", "recover", "load", "grn", "approve", "check", "reports", "master", "users")}
    out = {"user": user["username"], "name": user.get("full_name") or user["username"], "can": ps, "today": _today()}
    try:
        out["to_load"] = db.execute("SELECT COUNT(*) FROM chalan WHERE status='to_load'").fetchone()[0]
    except Exception:
        out["to_load"] = None
    try:
        out["open_orders"] = db.execute("SELECT COUNT(*) FROM sorder WHERE status='open'").fetchone()[0]
    except Exception:
        out["open_orders"] = None
    out["office"] = any(x in WIDE for x in _parts(user.get("role")))
    if ps["recover"]:
        aid = _cash_acct(db, user["username"], make=False)
        out["my_cash"] = rs(_bal(db, aid)) if aid else 0
        out["limited"] = limited(db, user) is not None
    if ps["approve"] or ps["check"]:
        out["pending"] = db.execute("SELECT COUNT(*) FROM pending WHERE status='pending'").fetchone()[0]
    return out


def owner(db, user):
    from . import reports as R
    d = R.dashboard(db, _today())
    coll = []
    for r in db.execute("SELECT c.username, c.account_id, a.name FROM rec_cash c JOIN account a ON a.id=c.account_id ORDER BY c.username"):
        coll.append({"username": r["username"], "account": r["name"], "cash": rs(_bal(db, r["account_id"]))})
    stage = {"check": 0, "final": 0}
    for r in db.execute("SELECT checked_by FROM pending WHERE status='pending'"):
        try:
            stage["final" if (r["checked_by"] or "") else "check"] += 1
        except (IndexError, KeyError):
            stage["final"] += 1
    out = {"today": _today(), "sale": d.get("today_sales"), "profit": d.get("today_profit"), "bills": d.get("today_bills"),
           "pos_sale": d.get("today_pos_sales"), "pos_bills": d.get("today_pos_bills"), "cash": d.get("cash"), "bank": d.get("bank"),
           "stock_value": d.get("stock_value"), "receivable": d.get("receivable"), "payable": d.get("payable"),
           "month_profit": d.get("month_profit"), "late": d.get("overdue_customers") or [], "collectors": coll,
           "pending": d.get("pending_approvals"), "pending_stage": stage}
    try:                                                              # v17px14: the day's and the month's expenses in detail
        out.update(_expenses(db, d))
    except Exception:
        pass
    return out


def _expenses(db, d):
    """Manesh, 10-11-2026: "Ismein aziz ko screen pe daily expenses wagera detail mein show nahi horrha"."""
    today = _today()
    day, month = d.get("today") or {}, d.get("month") or {}
    try:
        from .dash2 import COGS, _pl
    except Exception:
        COGS, _pl = ("5100", "5800"), None
    mf = d.get("month_from") or today[:8] + "01"
    items = []
    for r in db.execute("SELECT j.vno, j.vtype, j.narration, j.created_by, a.name, l.debit - l.credit amt, l.memo FROM journal_line l JOIN journal j ON j.id=l.journal_id "
                        "JOIN account a ON a.id=l.account_id WHERE a.type='expense' AND a.code NOT IN (%s) AND j.vdate=? AND j.voided=0 AND j.reversal_of IS NULL "
                        "ORDER BY j.id, l.id LIMIT 80" % ",".join("?" * len(COGS)), tuple(COGS) + (today,)).fetchall():
        if not r["amt"]:
            continue
        items.append({"vno": r["vno"], "account": r["name"], "amount": rs(r["amt"]), "by": r["created_by"] or "",
                      "note": " ".join(str(r["memo"] or r["narration"] or "").split())[:120]})
    mlines = _pl(db, mf, today)[1] if _pl else (d.get("month_expense_lines") or [])
    return {"today_expenses": day.get("expenses", round(sum(x["amount"] for x in items), 2)), "today_gross": day.get("gross_profit", d.get("today_profit")),
            "today_other_income": day.get("other_income", 0), "today_net": day.get("net_profit"), "today_expense_items": items,
            "month_from": mf, "month_expenses": d.get("month_expenses"), "month_gross": month.get("gross_profit"),
            "month_expense_lines": [{"name": x["name"], "amount": x["amount"]} for x in mlines]}


# ---------------------------------------------------------------- the app shell: manifest, service worker, icon
MANIFEST = {"name": "Karvaan", "short_name": "Karvaan", "start_url": "/?app=1", "scope": "/", "display": "standalone",
            "background_color": "#ffffff", "theme_color": "#1e3a8a", "orientation": "portrait",
            "icons": [{"src": "/app-icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
                      {"src": "/app-icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}]}
SW = """// Karvaan app: the pages always come from the server; without internet a short notice shows.
self.addEventListener('install', function (e) { self.skipWaiting(); });
self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', function (e) {
  if (e.request.method !== 'GET' || e.request.mode !== 'navigate') return;
  e.respondWith(fetch(e.request).catch(function () {
    return new Response('<!doctype html><meta name=viewport content="width=device-width"><body style="font-family:sans-serif;padding:24px;text-align:center">' +
      '<h2 style="color:#1e3a8a">Karvaan</h2><p>No internet. Open it again when the internet is back.</p><button onclick="location.reload()" ' +
      'style="font-size:18px;padding:10px 20px">Try again</button></body>', {headers: {'Content-Type': 'text/html; charset=utf-8'}});
  }));
});
"""
_ICON = {}


def _png_plain(n):
    """A plain dark-blue square with a white band (when the picture library is not there)."""
    raw = b""
    for y in range(n):
        row = b"\x00"
        for x in range(n):
            band = n * 0.42 < y < n * 0.58 and n * 0.2 < x < n * 0.8
            row += bytes((255, 255, 255) if band else (30, 58, 138))
        raw += row
    def ch(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw, 9)) + ch(b"IEND", b"")


def icon(n):
    if n in _ICON:
        return _ICON[n]
    try:
        from PIL import Image, ImageDraw, ImageFont
        im = Image.new("RGB", (n, n), (30, 58, 138))
        d = ImageDraw.Draw(im)
        font = None
        for f in ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "Arial Bold.ttf"):
            try:
                font = ImageFont.truetype(f, int(n * 0.34))
                break
            except Exception:
                continue
        font = font or ImageFont.load_default()
        t = "K"
        bb = d.textbbox((0, 0), t, font=font)
        d.text(((n - (bb[2] - bb[0])) / 2 - bb[0], (n - (bb[3] - bb[1])) / 2 - bb[1]), t, fill=(255, 255, 255), font=font)
        import io
        b = io.BytesIO()
        im.save(b, "PNG")
        _ICON[n] = b.getvalue()
    except Exception:
        _ICON[n] = _png_plain(n)
    return _ICON[n]


# ---------------------------------------------------------------- API
def _body(ctx):
    return ctx.get("body") if isinstance(ctx.get("body"), dict) else {}


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) and v else v) or ""


def api_home(ctx):
    return home(_db(), ctx["user"])


def api_owner(ctx):
    return owner(_db(), ctx["user"])


def api_reps(ctx):
    return reps(_db())


def api_reps_set(ctx):
    return set_reps(_db(), ctx["user"]["username"], _body(ctx))


def api_due(ctx):
    db = _db()
    r = due_list(db, ctx["user"], _q(ctx, "q"), _q(ctx, "late") == "1")
    try:                                                              # v17px12d: which of these are in the day's recovery list
        r.update(_days(db))
        pd = _pdate(_q(ctx, "pd"))
        on = {x[0]: x[1] for x in db.execute("SELECT party_id, done FROM rplan WHERE pdate=?", (pd,))}
        for x in r["rows"]:
            x["planned"] = x["party_id"] in on
            x["done"] = bool(on.get(x["party_id"]))
        r["pd"] = pd
        r["counts"] = {k: db.execute("SELECT COUNT(*) FROM rplan WHERE pdate=?", (v,)).fetchone()[0] for k, v in _days(db).items()}
    except Exception:
        pass
    return r


def api_plan(ctx):
    return plan_list(_db(), ctx["user"], _q(ctx, "date"))


def api_plan_set(ctx):
    return plan_set(_db(), ctx["user"], ctx.get("body") or {})


def api_plan_done(ctx):
    return plan_done(_db(), ctx["user"], ctx.get("body") or {})


def api_bill(ctx):
    return bill_detail(_db(), ctx["user"], int(ctx["m"].group(1)))


def api_ledger(ctx):
    return party_ledger(_db(), ctx["user"], int(ctx["m"].group(1)), _q(ctx, "from"), _q(ctx, "to"))


def api_due_pdf(ctx):
    ctx["ctype"] = "application/pdf"
    return due_pdf(_db(), ctx["user"], _q(ctx, "q"), _q(ctx, "late") == "1", _q(ctx, "plan"))


def api_party(ctx):
    return party_card(_db(), ctx["user"], int(ctx["m"].group(1)))


def api_accounts(ctx):
    return pay_accounts(_db(), ctx["user"])


def api_receive(ctx):
    return receive(_db(), ctx["user"], _body(ctx))


def api_handover(ctx):
    return handover(_db(), ctx["user"], _body(ctx))


def api_mine(ctx):
    return mine(_db(), ctx["user"])


def api_manifest(ctx):
    ctx["ctype"] = "application/manifest+json"
    return json.dumps(MANIFEST).encode()


def api_sw(ctx):
    ctx["ctype"] = "application/javascript; charset=utf-8"
    return SW.encode()


def api_icon(ctx):
    ctx["ctype"] = "image/png"
    return icon(512 if ctx["m"].group(1) == "512" else 192)


# ---------------------------------------------------------------- wrapping the order and party routes for salesmen
def _wrap(R, method, path, maker):
    for i, rt in enumerate(R):
        if isinstance(rt, tuple) and len(rt) >= 4 and rt[0] == method and hasattr(rt[1], "pattern") and rt[1].pattern == "^%s$" % path:
            if not getattr(rt[3], "_v15a", False):
                fn = maker(rt[3])
                fn._v15a = True
                R[i] = (rt[0], rt[1], rt[2], fn) + tuple(rt[4:])
            return True
    return False


def _w_parties(fn):
    def w(ctx):
        res = fn(ctx)
        lim = limited(_db(), ctx.get("user")) if not ctx.get("approving") else None
        if lim is not None and isinstance(res, list):
            res = [p for p in res if not isinstance(p, dict) or p.get("kind") != "customer" or p.get("id") in lim]
        return res
    return w


def _w_orders(fn):
    def w(ctx):
        res = fn(ctx)
        lim = limited(_db(), ctx.get("user")) if not ctx.get("approving") else None
        if lim is not None and isinstance(res, list):
            res = [o for o in res if not isinstance(o, dict) or o.get("party_id") in lim]
        return res
    return w


def _w_order_one(fn):
    def w(ctx):
        res = fn(ctx)
        lim = limited(_db(), ctx.get("user")) if not ctx.get("approving") else None
        if lim is not None and isinstance(res, dict) and res.get("party_id") not in lim:
            raise ErpError("This order is not for your party")
        return res
    return w


def _w_order_new(fn):
    def w(ctx):
        lim = limited(_db(), ctx.get("user")) if not ctx.get("approving") else None
        if lim is not None:
            b = ctx.get("body") or {}
            if ctx["m"].string == "/api/orders" or b.get("party_id") not in (None, ""):
                try:
                    pid = int(b.get("party_id") or 0)
                except (TypeError, ValueError):
                    pid = 0
                if pid not in lim:
                    raise ErpError("This party is not in your list. Ask the owner to assign the party to you.")
        return fn(ctx)
    return w


def roles():
    from . import auth
    auth.ALL.add("recover")
    for r in ("owner", "admin", "manager", "accountant", "sales", "staff"):
        if r in auth.ROLES:
            auth.ROLES[r].add("recover")
    if "recovery" not in auth.ROLES:
        auth.ROLES["recovery"] = {"view", "recover"}
        auth.ROLE_TEXT["recovery"] = "Recovery: customers' due list, money received (waits for approval), cash handed in at the shop"
    if "recovery" not in auth.ROLE_ORDER:
        at = auth.ROLE_ORDER.index("sales") + 1 if "sales" in auth.ROLE_ORDER else len(auth.ROLE_ORDER)
        auth.ROLE_ORDER.insert(at, "recovery")
    if "sales" in auth.ROLE_TEXT and "recovery" not in auth.ROLE_TEXT["sales"]:
        auth.ROLE_TEXT["sales"] += ", and recovery from his customers"
    try:
        from . import roles as RL
        for name in list(auth.ROLES):
            if "+" in name:
                RL.register(name)
    except Exception:
        pass


def scope_jobs():
    from . import scope as SC
    mob = SC._m("mob", "mobile", "", 1)
    if "mobile" not in SC.COMMON_SCREENS:
        SC.COMMON_SCREENS.append("mobile")
    if "recovery" not in SC.JOBS:
        SC.JOBS["recovery"] = {"home": "mobile", "menu": [mob, SC._m("work", "mywork")], "perms": ["recover"],
                               "get": list(SC.ITEMS) + [r"/api/mobile/home", r"/api/ratings", r"/api/ratings/\d+"], "post": [],
                               "parties": ["customer"], "accounts": "none", "find": []}
    for k in ("sales", "store", "staff", "approver", "viewer", "purchaser", "accounts", "cashier"):
        j = SC.JOBS.get(k)
        if not j:
            continue
        if not any(m[1] == "mobile" for m in j["menu"]):
            j["menu"].insert(0, mob)
        g = j.setdefault("get", [])
        if SC.ALL not in g and r"/api/mobile/home" not in g:
            g.append(r"/api/mobile/home")
    if "recover" not in SC.JOBS.get("sales", {}).get("perms", ["recover"]):
        SC.JOBS["sales"]["perms"].append("recover")


def install(g):
    if g.get("_v15a_mobile"):
        return
    _G["g"] = g
    ensure(g["DB"])
    try:                                                              # v15f3: salesmen's parties and collectors' cash go across too
        from . import sync as S
        S.share(g["DB"], LOCAL_T, "share_mobile")
        S.share(g["DB"], ("gslip", "gslip_line", "rplan"), "share_v17px16")   # v17px16: the shop server got these tables only now
    except Exception:
        pass
    roles()
    try:
        scope_jobs()
    except Exception:
        import sys, traceback
        sys.stderr.write("v15a mobile: scope jobs not set: " + traceback.format_exc())
    r = g["route"]
    r("GET", "/manifest\\.webmanifest")(api_manifest)
    r("GET", "/sw\\.js")(api_sw)
    r("GET", "/app-icon-(192|512)\\.png")(api_icon)
    from .counters import ui_file
    r("GET", "/ui/(mobile\\.js)")(ui_file)
    r("GET", "/api/mobile/home", "any")(api_home)
    r("GET", "/api/mobile/owner", "reports")(api_owner)
    r("GET", "/api/mobile/reps", "master")(api_reps)
    r("POST", "/api/mobile/reps", "master")(api_reps_set)
    r("GET", "/api/recovery/due", "recover")(api_due)
    r("GET", "/api/recovery/party/(\\d+)", "recover")(api_party)
    r("GET", "/api/recovery/bill/(\\d+)", "recover")(api_bill)            # v17px12
    r("GET", "/api/recovery/due-pdf", "recover")(api_due_pdf)
    r("GET", "/api/recovery/ledger/(\\d+)", "recover")(api_ledger)        # v17px12c
    r("GET", "/print/recovery-statement", "recover")(print_statement)
    r("GET", "/api/recovery/plan", "recover")(api_plan)                    # v17px12d
    r("POST", "/api/recovery/plan", "recover")(api_plan_set)
    r("POST", "/api/recovery/plan/done", "recover")(api_plan_done)
    r("GET", "/api/recovery/accounts", "recover")(api_accounts)
    r("GET", "/api/recovery/mine", "recover")(api_mine)
    r("POST", "/api/recovery/receive", "recover", approve=True,
      label=lambda c: "Recovery receipt Rs %s" % (c.get("body") or {}).get("amount", ""))(api_receive)
    r("POST", "/api/recovery/handover", "recover", approve=True,
      label=lambda c: "Recovery cash handed in Rs %s" % (c.get("body") or {}).get("amount", ""))(api_handover)
    R = g.get("ROUTES") or []
    for i, rt in enumerate(R):                                        # v17px12e: goods gone without a bill, with the ledger
        if isinstance(rt, tuple) and len(rt) >= 4 and rt[0] == "GET" and hasattr(rt[1], "pattern") and rt[1].pattern == "^/api/ledger$" \
                and not getattr(rt[3], "_v17px12e", False):
            R[i] = (rt[0], rt[1], rt[2], _ledger_wrap(rt[3])) + tuple(rt[4:])
            break
    _wrap(R, "GET", "/api/parties", _w_parties)
    _wrap(R, "GET", "/api/orders", _w_orders)
    _wrap(R, "GET", "/api/orders/(\\d+)", _w_order_one)
    _wrap(R, "POST", "/api/orders", _w_order_new)
    _wrap(R, "POST", "/api/orders/(\\d+)", _w_order_new)
    try:
        from . import jsguard as JG
        if not getattr(JG.page, "_v15a", False):
            orig = JG.page

            def page(headers):
                out = orig(headers)
                if not isinstance(out, bytes):
                    return out
                if b"/ui/sync.js" in out and b"/ui/mobile.js" not in out:
                    out = out.replace(b"</body>", b'<script src="/ui/mobile.js?v=2.0"></script></body>', 1)
                if b"manifest.webmanifest" not in out:                      # v15c: the login page too (an icon added from there opens as the app)
                    out = out.replace(b"</head>", b'<link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#1e3a8a">'
                                      b'<link rel="apple-touch-icon" href="/app-icon-192.png"><meta name="mobile-web-app-capable" content="yes"></head>', 1)
                try:                                                         # v15c: iPhone - no zoom-in when a box is tapped (login too)
                    ua = str(headers.get("User-Agent") or "") if headers is not None else ""
                except Exception:
                    ua = ""
                if IOS.search(ua) and b"maximum-scale" not in out:
                    out = out.replace(b"width=device-width,initial-scale=1", b"width=device-width,initial-scale=1,maximum-scale=1", 1)
                return out
            page._v15a = True
            JG.page = page
    except Exception:
        pass
    g["_v15a_mobile"] = True
