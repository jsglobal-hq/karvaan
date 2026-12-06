"""v11k: admin dashboard and genuine profit.

1. Who is using the ERP now: every request of a logged-in user notes its session (a hash of the session token, never the token),
   the device, the IP and the screen. The admin dashboard shows the users online now (and on how many devices), each user's
   entries today, and a live list of the latest entries; it refreshes itself every 15 seconds.
2. Genuine profit: a sale made when the item had no stock (its purchase is not entered yet) is kept apart as "sale without purchase".
   Its sale is not counted in the profit (dashboard, profit and loss) until the purchase invoice of that item is saved. When the
   purchase is saved, the cost of those sold units is set to the purchase cost (rate + transport put on the goods), the difference
   to the cost booked at the sale goes to Cost of Goods Sold, and the sale then counts in the profit. Counter bills whose goods are
   lifted at the mill (mill pickup, waiting for the mill rate) are shown in the same list.
Installed from erp/ext12.py (no change to server.py)."""
import datetime as dt
import hashlib
import sqlite3
import time
from decimal import Decimal, ROUND_HALF_UP
from .db import ErpError, rs, qn, setting, audit
from . import inventory as I
from . import acct as A

_G = None
_SEEN = {}
POLL = {"/api/approvals/count", "/api/me", "/api/admin/live"}


def _db():
    return _G["DB"]


def _q(ctx, k, default=None):
    v = ((ctx.get("q") or {}).get(k) or [None])[0]
    return default if v in (None, "") else v


def _part(amount, part, whole):
    return int((Decimal(amount or 0) * part / whole).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if whole else 0


def _tz(db):
    try:
        return float(setting(db, "tz_hours", "5") or 5)
    except Exception:
        return 5.0


def _has(db, table, col=None):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
        return False
    return col is None or col in {r[1] for r in db.execute(f'PRAGMA table_info("{table}")')}


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS user_activity(skey TEXT PRIMARY KEY, username TEXT, role TEXT, first_seen REAL, last_seen REAL,
  last_path TEXT DEFAULT '', ip TEXT DEFAULT '', device TEXT DEFAULT '', hits INT DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_uact ON user_activity(last_seen);
CREATE TABLE IF NOT EXISTS short_sale(id INTEGER PRIMARY KEY, invoice_id INT, line_id INT UNIQUE, item_id INT, godown_id INT,
  qty INT, qty_open INT, net INT, cost INT, status TEXT DEFAULT 'open', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_short_item ON short_sale(item_id, status);
CREATE INDEX IF NOT EXISTS ix_short_inv ON short_sale(invoice_id);
CREATE TABLE IF NOT EXISTS short_settle(id INTEGER PRIMARY KEY, short_id INT, pi_id INT, qty INT, cost_true INT, cost_given INT,
  diff INT, godown_id INT, sdate TEXT, journal_id INT, voided INT DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_settle_pi ON short_settle(pi_id);
""")
    db.commit()


# ================================================================ 1. who is using the ERP
def _skey(tok):
    return hashlib.sha256(str(tok).encode()).hexdigest()[:20] if tok else ""


def _device(a):
    a = a or ""
    osn = ("Android" if "Android" in a else "iPhone" if ("iPhone" in a or "iPad" in a) else "Windows" if "Windows" in a
           else "Mac" if "Mac OS" in a else "Linux" if "Linux" in a else "")
    br = "Edge" if "Edg/" in a else "Chrome" if "Chrome/" in a else "Firefox" if "Firefox/" in a else "Safari" if "Safari/" in a else ""
    return (osn + " " + br).strip() or "Browser"


def _hdr(ctx, k):
    h = ctx.get("headers")
    try:
        return (h.get(k) or "") if h is not None else ""
    except Exception:
        return ""


def note_activity(ctx):
    u, tok = ctx.get("user"), ctx.get("tok")
    if not u or not tok:
        return
    m = ctx.get("m")
    path = getattr(m, "string", "") or ""
    key, now = _skey(tok), time.time()
    poll = path in POLL
    last = _SEEN.get(key)
    if last and now - last[0] < 30 and (poll or last[1] == path):
        return
    db = _G["DB"]
    if not isinstance(db, sqlite3.Connection) or db.in_transaction:
        return
    ip = (_hdr(ctx, "X-Real-IP") or _hdr(ctx, "X-Forwarded-For").split(",")[0]).strip()[:60]
    db.execute("INSERT INTO user_activity(skey,username,role,first_seen,last_seen,last_path,ip,device,hits) VALUES(?,?,?,?,?,?,?,?,1) "
               "ON CONFLICT(skey) DO UPDATE SET username=excluded.username, role=excluded.role, last_seen=excluded.last_seen, "
               "last_path=CASE WHEN excluded.last_path='' THEN user_activity.last_path ELSE excluded.last_path END, "
               "ip=excluded.ip, device=excluded.device, hits=user_activity.hits+1",
               (key, u.get("username"), u.get("role") or "", now, now, "" if poll else path[:120], ip, _device(_hdr(ctx, "User-Agent"))))
    db.commit()
    _SEEN[key] = (now, (last[1] if last else "") if poll else path)


def _track(fn):
    def w(ctx):
        res = fn(ctx)
        try:
            note_activity(ctx)
        except Exception:
            pass
        return res
    for a in dir(fn):
        if a.startswith("_v11"):
            try:
                setattr(w, a, getattr(fn, a))
            except Exception:
                pass
    w._v11k_t = True
    return w


def _logout_wrap(fn):
    def w(ctx):
        key = _skey(ctx.get("tok"))
        res = fn(ctx)
        try:
            if key:
                db = _db()
                if isinstance(db, sqlite3.Connection) and not db.in_transaction:
                    db.execute("DELETE FROM user_activity WHERE skey=?", (key,)); db.commit()
                _SEEN.pop(key, None)
        except Exception:
            pass
        return res
    w._v11k_t = True
    return w


WHERE = (("/api/pos2/mill", "Mill pickups"), ("/api/pos2/udhaar", "Counter credit"), ("/api/pos2/cash-report", "Counter cash report"),
         ("/api/pos2", "Counter POS"), ("/api/counter", "Counter POS"), ("/api/pos", "Counter POS"), ("/print/pos2", "Counter POS (printing)"),
         ("/api/cfm/cashbook", "Cash book"), ("/api/cashbook", "Cash book"), ("/api/ledger", "Ledger / statement"),
         ("/api/cfm/head-statement", "Head statement"), ("/api/cfm/vouchers", "Vouchers"), ("/api/daybook", "Day book"),
         ("/api/vouchers", "Vouchers"), ("/api/journal", "Vouchers"), ("/api/cfm/journal", "Vouchers"), ("/api/cfm/invoices", "Bills list"),
         ("/api/cfm/invoice-lines", "Bills list"), ("/api/invoices", "Bills"), ("/print/invoice", "Bills (printing)"), ("/api/po", "Purchase orders"),
         ("/api/trips", "Mill direct trip"), ("/api/stock", "Stock"), ("/api/items", "Items"), ("/api/parties", "Parties"),
         ("/api/accounts", "Chart of accounts"), ("/api/approvals", "Supervision"), ("/api/smart-audit", "Smart audit"), ("/api/audit", "Activity log"),
         ("/api/dashboard", "Dashboard"), ("/api/admin", "Dashboard"), ("/api/profit-loss", "Reports"), ("/api/trial-balance", "Reports"),
         ("/api/balance-sheet", "Reports"), ("/api/cfm/tb", "Reports"), ("/api/aging", "Reports"), ("/api/cfm/aging", "Reports"),
         ("/api/reports", "Reports"), ("/api/rates", "Rates"), ("/api/fullrates", "Rates"), ("/api/users", "Users"), ("/api/settings", "Settings"),
         ("/api/import", "Import"), ("/api/backup", "Backup"), ("/api/pdc", "Post dated cheques"), ("/api/contracts", "Contracts"),
         ("/api/chalans", "Delivery chalans"), ("/api/freight", "Transport"), ("/api/transport", "Transport"))


def _where(path):
    for p, name in WHERE:
        if path.startswith(p):
            return name
    return path.rsplit("/", 1)[-1].replace("-", " ").capitalize() if path else ""


def _local(db, ts_utc_text):
    """journal.created_at (UTC text) -> local 'HH:MM'."""
    try:
        t = dt.datetime.strptime(str(ts_utc_text)[:19], "%Y-%m-%d %H:%M:%S") + dt.timedelta(hours=_tz(db))
        return t.strftime("%H:%M"), t.date().isoformat()
    except Exception:
        return "", ""


def _pending(db):
    try:
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'approval%'").fetchall():
            cols = {r[1] for r in db.execute(f'PRAGMA table_info("{name}")')}
            who = next((c for c in ("maker", "created_by", "requested_by", "username", "by_user", "user") if c in cols), None)
            if "status" in cols and who:
                return {r[0]: r[1] for r in db.execute(f'SELECT "{who}", COUNT(*) FROM "{name}" WHERE status=\'pending\' GROUP BY "{who}"')}
    except Exception:
        pass
    return {}


VT = {"SI": "Sale", "SR": "Sale return", "PI": "Purchase", "PR": "Purchase return", "RV": "Receipt", "PV": "Payment", "EV": "Expense",
      "JV": "Journal", "CV": "Cash", "VOID": "Deleted", "OB": "Opening", "GRN": "Goods received", "TRIP": "Mill trip"}


def live(db):
    tz, now = _tz(db), time.time()
    local_now = dt.datetime.utcnow() + dt.timedelta(hours=tz)
    today = local_now.date().isoformat()
    utc_start = (dt.datetime.combine(local_now.date(), dt.time()) - dt.timedelta(hours=tz)).strftime("%Y-%m-%d %H:%M:%S")
    info = {}
    if _has(db, "user"):
        cols = {r[1] for r in db.execute('PRAGMA table_info("user")')}
        info = {r["username"]: dict(r) for r in db.execute("SELECT username, role" + (", full_name" if "full_name" in cols else "") +
                                                            (", active" if "active" in cols else "") + ' FROM "user"')}
    users = {}
    for a in db.execute("SELECT * FROM user_activity WHERE last_seen>=? ORDER BY last_seen DESC", (now - 12 * 3600,)).fetchall():
        u = users.setdefault(a["username"], {"user": a["username"], "role": a["role"] or (info.get(a["username"]) or {}).get("role", ""),
                                             "full_name": (info.get(a["username"]) or {}).get("full_name") or "", "sessions": []})
        ago = int(now - (a["last_seen"] or 0))
        u["sessions"].append({"ago": ago, "online": ago < 180, "where": _where(a["last_path"] or ""), "device": a["device"] or "",
                              "ip": a["ip"] or "", "since": (dt.datetime.utcfromtimestamp(a["first_seen"] or now) + dt.timedelta(hours=tz)).strftime("%H:%M")})
    online = []
    for u in users.values():
        on = [s for s in u["sessions"] if s["online"]]
        u["online"] = len(on)
        u["last"] = min(s["ago"] for s in u["sessions"])
        u["where"] = (on[0] if on else u["sessions"][0])["where"]
        if on:
            online.append(u)
    # entries today, by user (deleted ones and their reversals left out)
    js = db.execute("SELECT j.id, j.vno, j.vtype, j.narration, j.created_by, j.created_at, j.voided, j.reversal_of FROM journal j "
                    "WHERE j.created_at>=? ORDER BY j.id", (utc_start,)).fetchall()
    amt = {}
    ids = [j["id"] for j in js]
    for k in range(0, len(ids), 400):
        ch = ids[k:k + 400]
        for r in db.execute("SELECT journal_id, SUM(debit) FROM journal_line WHERE journal_id IN (" + ",".join("?" * len(ch)) + ") GROUP BY journal_id", ch):
            amt[r[0]] = r[1] or 0
        for r in db.execute("SELECT journal_id, total FROM invoice WHERE journal_id IN (" + ",".join("?" * len(ch)) + ")", ch):
            amt[r[0]] = r[1] or 0                     # a bill counts its bill total (not the cost lines of its entry)
    pend = _pending(db)
    work = {}
    for j in js:
        w = work.setdefault(j["created_by"] or "", {"user": j["created_by"] or "", "entries": 0, "amount": 0, "deleted": 0, "types": {}, "last": ""})
        if j["vtype"] == "VOID" or j["reversal_of"]:
            w["deleted"] += 1
            continue
        if j["voided"]:
            continue
        w["entries"] += 1; w["amount"] += amt.get(j["id"], 0)
        t = w["types"].setdefault(VT.get(j["vtype"], j["vtype"]), [0, 0]); t[0] += 1; t[1] += amt.get(j["id"], 0)
        w["last"] = _local(db, j["created_at"])[0]
    for name in set(pend) | set(users):
        work.setdefault(name, {"user": name, "entries": 0, "amount": 0, "deleted": 0, "types": {}, "last": ""})
    rows = []
    for w in work.values():
        rows.append({"user": w["user"], "role": (info.get(w["user"]) or {}).get("role", ""), "entries": w["entries"], "amount": rs(w["amount"]),
                     "deleted": w["deleted"], "pending": pend.get(w["user"], 0), "last": w["last"],
                     "types": [{"type": k, "count": v[0], "amount": rs(v[1])} for k, v in sorted(w["types"].items(), key=lambda x: -x[1][1])],
                     "online": (users.get(w["user"]) or {}).get("online", 0)})
    rows.sort(key=lambda r: (-r["online"], -r["entries"], r["user"]))
    # the latest entries (any day), newest first
    feed = []
    inv = {}
    last = db.execute("SELECT j.id, j.vno, j.vtype, j.vdate, j.narration, j.created_by, j.created_at, j.voided, j.reversal_of FROM journal j "
                      "ORDER BY j.id DESC LIMIT 30").fetchall()
    lid = [j["id"] for j in last]
    if lid:
        la = {r[0]: r[1] or 0 for r in db.execute("SELECT journal_id, SUM(debit) FROM journal_line WHERE journal_id IN (" + ",".join("?" * len(lid)) + ") GROUP BY journal_id", lid)}
        for r in db.execute("SELECT journal_id, number, total FROM invoice WHERE journal_id IN (" + ",".join("?" * len(lid)) + ")", lid):
            inv[r[0]] = r[1]; la[r[0]] = r[2] or 0
    for j in last:
        tm, day = _local(db, j["created_at"])
        feed.append({"id": j["id"], "time": tm, "day": day, "today": day == today, "user": j["created_by"] or "", "vno": j["vno"],
                     "type": VT.get(j["vtype"], j["vtype"]), "bill": inv.get(j["id"], ""), "narration": j["narration"] or "",
                     "amount": rs(la.get(j["id"], 0)), "deleted": bool(j["voided"]), "reversal": bool(j["reversal_of"]) or j["vtype"] == "VOID"})
    un = unpurchased_totals(db)
    return {"now": local_now.strftime("%d-%m-%Y %H:%M:%S"), "today": today, "online_users": len(online),
            "online_devices": sum(u["online"] for u in online), "users": sorted(users.values(), key=lambda u: (u["last"], u["user"])),
            "work": rows, "feed": feed, "pending": sum(pend.values()), "unpurchased": un}


# ================================================================ 2. sales without purchase
def _is_mill(db, inv_id):
    return _has(db, "mill_pickup") and bool(db.execute("SELECT 1 FROM mill_pickup WHERE invoice_id=?", (inv_id,)).fetchone())


def record_short(db, inv_id):
    """After a sale: the part of each line sold beyond the stock (all godowns) is a sale without purchase."""
    inv = db.execute("SELECT id, doc_type, status, godown_id FROM invoice WHERE id=?", (int(inv_id),)).fetchone()
    if not inv or inv["doc_type"] != "SI" or inv["status"] != "posted" or _is_mill(db, inv["id"]):
        return 0
    by = {}
    for l in db.execute("SELECT id, item_id, qty, net, cost FROM invoice_line WHERE invoice_id=? ORDER BY id", (inv["id"],)).fetchall():
        by.setdefault(l["item_id"], []).append(l)
    rows = []
    for iid, ls in by.items():
        if not db.execute("SELECT 1 FROM stock_move WHERE doc_type='SI' AND doc_id=? AND item_id=? AND qty<0", (inv["id"], iid)).fetchone():
            continue                                   # the goods did not go out of the shop's stock on this bill
        after = I.on_hand(db, iid)
        if after >= 0:
            continue
        left = min(sum(l["qty"] or 0 for l in ls), -after)
        for l in reversed(ls):
            if left <= 0:
                break
            q = l["qty"] or 0
            s = min(q, left); left -= s
            if s > 0:
                rows.append((inv["id"], l["id"], iid, inv["godown_id"], s, s, _part(l["net"], s, q), _part(l["cost"], s, q)))
    for r in rows:
        db.execute("INSERT OR IGNORE INTO short_sale(invoice_id,line_id,item_id,godown_id,qty,qty_open,net,cost) VALUES(?,?,?,?,?,?,?,?)", r)
    return len(rows)


def _eff(db, row):
    """Still waiting for its purchase: the open quantity less what came back on a sale return."""
    try:
        back = I._returned(db, row["invoice_id"], row["item_id"]) or 0
    except Exception:
        back = 0
    return max(0, min(row["qty_open"], row["qty"] - back))


def unpurchased(db, frm=None, to=None):
    out = []
    w, a = "", []
    if frm:
        w += " AND i.doc_date>=?"; a.append(frm)
    if to:
        w += " AND i.doc_date<=?"; a.append(to)
    for r in db.execute("SELECT s.*, i.number, i.doc_date, i.created_by, it.name, it.brand, it.weight_kg, it.unit FROM short_sale s "
                        "JOIN invoice i ON i.id=s.invoice_id JOIN item it ON it.id=s.item_id WHERE s.status='open' AND i.status='posted'" + w +
                        " ORDER BY i.doc_date, s.id", a).fetchall():
        e = _eff(db, r)
        if e <= 0:
            continue
        out.append({"kind": "No stock", "invoice_id": r["invoice_id"], "bill": r["number"], "date": r["doc_date"], "by": r["created_by"] or "",
                    "item_id": r["item_id"], "item": I._label(r) + f" ({r['unit']})", "qty": qn(e),
                    "sale": rs(_part(r["net"], e, r["qty"])), "cost": rs(_part(r["cost"], e, r["qty"]))})
    if _has(db, "mill_pickup"):
        for r in db.execute("SELECT l.qty, l.net, l.cost, l.item_id, i.id invoice_id, i.number, i.doc_date, i.created_by, it.name, it.brand, it.weight_kg, it.unit "
                            "FROM mill_pickup m JOIN invoice i ON i.id=m.invoice_id JOIN invoice_line l ON l.invoice_id=i.id JOIN item it ON it.id=l.item_id "
                            "WHERE m.status='pending' AND i.status='posted'" + w + " ORDER BY i.doc_date, l.id", a).fetchall():
            out.append({"kind": "Mill pickup", "invoice_id": r["invoice_id"], "bill": r["number"], "date": r["doc_date"], "by": r["created_by"] or "",
                        "item_id": r["item_id"], "item": I._label(r) + f" ({r['unit']})", "qty": qn(r["qty"]), "sale": rs(r["net"]), "cost": rs(r["cost"])})
    out.sort(key=lambda x: (x["date"], x["bill"]))
    return out


def unpurchased_totals(db, frm=None, to=None):
    rows = unpurchased(db, frm, to)
    return {"count": len(rows), "sale": round(sum(r["sale"] for r in rows), 2), "cost": round(sum(r["cost"] for r in rows), 2),
            "bills": len({r["bill"] for r in rows})}


def _unit_cost(db, pi_id, item_id):
    """Cost of one unit (milli) bought on this purchase invoice: its stock value plus the transport put on the goods."""
    q, v = db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move WHERE doc_type='PI' AND doc_id=? AND item_id=? AND qty>0",
                      (pi_id, item_id)).fetchone()
    if q <= 0:
        return 0, None
    if _has(db, "freight", "invoice_id"):
        f = db.execute("SELECT COALESCE(SUM(m.value),0) FROM stock_move m JOIN freight f ON f.id=m.doc_id WHERE m.doc_type='FRT' AND f.invoice_id=? AND m.item_id=?",
                       (pi_id, item_id)).fetchone()[0]
        v += f or 0
    return q, Decimal(v) / Decimal(q)


def settle_purchase(db, user, pi_id):
    """A purchase invoice is saved: the sales of its items made before (without stock) get the purchase cost. No commit here."""
    pi = db.execute("SELECT * FROM invoice WHERE id=?", (int(pi_id),)).fetchone()
    if not pi or pi["doc_type"] != "PI" or pi["status"] != "posted" or (pi["kind_note"] or "") == "MILLPU":
        return 0
    if db.execute("SELECT 1 FROM short_settle WHERE pi_id=? AND voided=0", (pi["id"],)).fetchone():
        return 0
    n, total = 0, 0
    for (iid,) in db.execute("SELECT DISTINCT item_id FROM invoice_line WHERE invoice_id=?", (pi["id"],)).fetchall():
        avail, unit = _unit_cost(db, pi["id"], iid)
        if not avail or unit is None:
            continue
        for row in db.execute("SELECT s.*, i.number FROM short_sale s JOIN invoice i ON i.id=s.invoice_id WHERE s.item_id=? AND s.status='open' "
                              "AND i.status='posted' ORDER BY i.doc_date, s.id", (iid,)).fetchall():
            if avail <= 0:
                break
            e = _eff(db, row)
            if e <= 0:
                db.execute("UPDATE short_sale SET status='returned' WHERE id=?", (row["id"],))
                continue
            take = min(e, avail)
            given = _part(row["cost"], take, row["qty"])
            true = int((unit * take).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            diff = true - given
            if diff:
                I._move(db, iid, pi["godown_id"], 0, -diff, pi["doc_date"], "SHORT", pi["id"], f"cost of {row['number']} (sold before this purchase)")
                db.execute("UPDATE invoice_line SET cost=cost+? WHERE id=?", (diff, row["line_id"]))
            db.execute("INSERT INTO short_settle(short_id,pi_id,qty,cost_true,cost_given,diff,godown_id,sdate) VALUES(?,?,?,?,?,?,?,?)",
                       (row["id"], pi["id"], take, true, given, diff, pi["godown_id"], pi["doc_date"]))
            left = row["qty_open"] - take
            db.execute("UPDATE short_sale SET qty_open=?, status=? WHERE id=?", (left, "settled" if left <= 0 or e - take <= 0 else "open", row["id"]))
            avail -= take; total += diff; n += 1
    if total:
        lines = ([{"account": "5100", "debit": rs(total)}, {"account": "1410", "credit": rs(total)}] if total > 0
                 else [{"account": "1410", "debit": rs(-total)}, {"account": "5100", "credit": rs(-total)}])
        jid = A.post(db, user, pi["doc_date"], "JV", f"Cost of goods sold before purchase {pi['number']} was entered", lines,
                     ref_type="short_sale", ref_id=pi["id"], commit=False)
        db.execute("UPDATE short_settle SET journal_id=? WHERE pi_id=? AND journal_id IS NULL", (jid, pi["id"]))
    if n:
        audit(db, user, "short_sale.settle", f"{pi['number']}: {n} sales without purchase now at purchase cost (Rs {rs(total):,.2f})")
    return n


def undo_settle(db, user, where, args):
    """Take back what settle_purchase did (the purchase or the sale is being voided). No commit here."""
    rows = db.execute("SELECT st.*, s.line_id, s.item_id FROM short_settle st JOIN short_sale s ON s.id=st.short_id WHERE st.voided=0 AND " + where, args).fetchall()
    by_date = {}
    for r in rows:
        if r["diff"]:
            I._move(db, r["item_id"], r["godown_id"], 0, r["diff"], r["sdate"], "VOID", r["pi_id"], "undo: cost of goods sold before purchase")
            db.execute("UPDATE invoice_line SET cost=cost-? WHERE id=?", (r["diff"], r["line_id"]))
            by_date[r["sdate"]] = by_date.get(r["sdate"], 0) + r["diff"]
        db.execute("UPDATE short_sale SET qty_open=qty_open+?, status='open' WHERE id=?", (r["qty"], r["short_id"]))
        db.execute("UPDATE short_settle SET voided=1 WHERE id=?", (r["id"],))
    for d, total in by_date.items():
        if total:
            lines = ([{"account": "1410", "debit": rs(total)}, {"account": "5100", "credit": rs(total)}] if total > 0
                     else [{"account": "5100", "debit": rs(-total)}, {"account": "1410", "credit": rs(-total)}])
            A.post(db, user, d, "JV", "Undo: cost of goods sold before purchase (bill voided)", lines, ref_type="short_sale_undo", ref_id=None, commit=False)
    return len(rows)


def fix_return_cost(db, sr_id):
    """A sale return of goods that were sold at no cost (sold without stock, purchase not entered) brings them back at no cost
    too. Before, the return took the sale value as their cost: stock value without stock and a lower cost of goods sold.
    No commit here."""
    inv = db.execute("SELECT id, number, doc_type, status, ref_invoice_id, journal_id FROM invoice WHERE id=?", (int(sr_id),)).fetchone()
    if not inv or inv["doc_type"] != "SR" or inv["status"] != "posted" or not inv["ref_invoice_id"]:
        return 0
    fix = []
    for (iid,) in db.execute("SELECT DISTINCT item_id FROM invoice_line WHERE invoice_id=? AND cost>0", (inv["id"],)).fetchall():
        oq, oc = db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(cost),0) FROM invoice_line WHERE invoice_id=? AND item_id=?",
                            (inv["ref_invoice_id"], iid)).fetchone()
        if oq > 0 and oc == 0:
            fix.append((iid, db.execute("SELECT COALESCE(SUM(cost),0) FROM invoice_line WHERE invoice_id=? AND item_id=?", (inv["id"], iid)).fetchone()[0]))
    total = sum(c for _, c in fix)
    if not total or not inv["journal_id"]:
        return 0
    db.execute("SAVEPOINT v11k_srfix")
    try:
        for code, col in (("1410", "debit"), ("5100", "credit")):
            ln = db.execute("SELECT l.id, l." + col + " amt FROM journal_line l JOIN account a ON a.id=l.account_id WHERE l.journal_id=? AND a.code=? AND l." + col +
                            ">=? ORDER BY l." + col + " DESC", (inv["journal_id"], code, total)).fetchone()
            if not ln:
                raise ValueError("cost line not found")
            if ln["amt"] == total:
                db.execute("DELETE FROM journal_line WHERE id=?", (ln["id"],))
            else:
                db.execute("UPDATE journal_line SET " + col + "=" + col + "-? WHERE id=?", (total, ln["id"]))
        for iid, _ in fix:
            db.execute("UPDATE invoice_line SET cost=0 WHERE invoice_id=? AND item_id=?", (inv["id"], iid))
            db.execute("UPDATE stock_move SET value=0 WHERE doc_type='SR' AND doc_id=? AND item_id=?", (inv["id"], iid))
        db.execute("RELEASE v11k_srfix")
    except Exception:
        db.execute("ROLLBACK TO v11k_srfix"); db.execute("RELEASE v11k_srfix")
        return 0
    return total


def repair_returns(db, user):
    """Once: returns already saved with the wrong cost."""
    if setting(db, "sr_cost_fix", ""):
        return 0, 0
    n, total = 0, 0
    for (sid,) in db.execute("SELECT id FROM invoice WHERE doc_type='SR' AND status='posted' AND ref_invoice_id IS NOT NULL ORDER BY id").fetchall():
        t = fix_return_cost(db, sid)
        if t:
            n += 1; total += t
            num = db.execute("SELECT number FROM invoice WHERE id=?", (sid,)).fetchone()[0]
            audit(db, user, "short_sale.return_cost", f"{num}: goods sold without stock came back at no cost (was Rs {rs(t):,.2f})")
    db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('sr_cost_fix',?)", (dt.datetime.utcnow().isoformat()[:19],))
    db.commit()
    return n, total


def _create_wrap(orig):
    def create_invoice(db, user, doc_type, *a, **k):
        res = orig(db, user, doc_type, *a, **k)
        if doc_type in ("SI", "SR") and isinstance(res, dict) and res.get("id"):
            try:
                done = record_short(db, res["id"]) if doc_type == "SI" else fix_return_cost(db, res["id"])
                if done and k.get("commit", True) and isinstance(db, sqlite3.Connection):
                    db.commit()
            except Exception:
                pass
        return res
    create_invoice._v11k = True
    return create_invoice


def _void_wrap(orig):
    def void_invoice(db, user, invoice_id):
        inv = db.execute("SELECT id, doc_type, status FROM invoice WHERE id=?", (int(invoice_id),)).fetchone()
        if inv is None or inv["status"] != "posted" or inv["doc_type"] not in ("PI", "SI"):
            return orig(db, user, invoice_id)
        try:
            if inv["doc_type"] == "PI":
                undo_settle(db, user, "st.pi_id=?", (inv["id"],))
            else:
                undo_settle(db, user, "s.invoice_id=?", (inv["id"],))
                db.execute("UPDATE short_sale SET status='void' WHERE invoice_id=?", (inv["id"],))
            return orig(db, user, invoice_id)
        except Exception:
            db.rollback(); raise
    void_invoice._v11k = True
    return void_invoice


def _pi_route(fn):
    """POST /api/invoices: after a purchase invoice is saved (with its transport), settle the sales made before it."""
    def w(ctx):
        res = fn(ctx)
        b = ctx.get("body") or {}
        if b.get("type") in ("PI", "SR") and isinstance(res, dict) and res.get("id") and not res.get("pending"):
            db = _db()
            try:
                if b.get("type") == "SR":
                    if fix_return_cost(db, int(res["id"])):
                        db.commit()
                    return res
                n = settle_purchase(db, (ctx.get("user") or {}).get("username", ""), int(res["id"]))
                if n:
                    db.commit(); res = dict(res, short_settled=n)
            except Exception:
                try:
                    db.rollback()
                except Exception:
                    pass
        return res
    w._v11k = True
    return w


def backfill(db, user):
    """Once, at install: walk the stock moves in order and find the sales already made without stock, settling those that a
    later purchase already covered."""
    if db.execute("SELECT 1 FROM short_sale LIMIT 1").fetchone() or setting(db, "short_sale_backfill", ""):
        return 0, 0
    done_pi, n_short, n_set = set(), 0, 0
    for m in db.execute("SELECT m.id, m.item_id, m.qty, m.mdate, m.doc_type, m.doc_id FROM stock_move m JOIN invoice i ON i.id=m.doc_id "
                        "WHERE m.doc_type IN ('SI','PI') AND i.status='posted' ORDER BY m.mdate, m.id").fetchall():
        if m["doc_type"] == "SI" and m["qty"] < 0:
            after = db.execute("SELECT COALESCE(SUM(qty),0) FROM stock_move WHERE item_id=? AND (mdate<? OR (mdate=? AND id<=?))",
                               (m["item_id"], m["mdate"], m["mdate"], m["id"])).fetchone()[0]
            if after >= 0 or _is_mill(db, m["doc_id"]):
                continue
            inv = db.execute("SELECT godown_id FROM invoice WHERE id=?", (m["doc_id"],)).fetchone()
            left = min(-m["qty"], -after)
            for l in reversed(db.execute("SELECT id, qty, net, cost FROM invoice_line WHERE invoice_id=? AND item_id=? ORDER BY id",
                                         (m["doc_id"], m["item_id"])).fetchall()):
                if left <= 0:
                    break
                if db.execute("SELECT 1 FROM short_sale WHERE line_id=?", (l["id"],)).fetchone():
                    continue
                q = l["qty"] or 0
                s = min(q, left); left -= s
                if s > 0:
                    db.execute("INSERT INTO short_sale(invoice_id,line_id,item_id,godown_id,qty,qty_open,net,cost) VALUES(?,?,?,?,?,?,?,?)",
                               (m["doc_id"], l["id"], m["item_id"], inv["godown_id"], s, s, _part(l["net"], s, q), _part(l["cost"], s, q)))
                    n_short += 1
        elif m["doc_type"] == "PI" and m["qty"] > 0 and m["doc_id"] not in done_pi:
            done_pi.add(m["doc_id"])
            n_set += settle_purchase(db, user, m["doc_id"])
    db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('short_sale_backfill',?)", (dt.datetime.utcnow().isoformat()[:19],))
    db.commit()
    return n_short, n_set


# ================================================================ profit without the sales whose purchase is not entered
def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _dash_wrap(fn):
    def w(ctx):
        res = fn(ctx)
        if not isinstance(res, dict):
            return res
        try:
            db = _db()
            day = dt.date.today().isoformat()
            t, m, al = unpurchased_totals(db, day, day), unpurchased_totals(db, day[:8] + "01", day), unpurchased_totals(db)
            for k in list(res):
                if "profit" in k and _num(res[k]):
                    x = m if "month" in k else t
                    res[k] = round(res[k] - (x["sale"] - x["cost"]), 2)
            res["unpurchased"] = {"today": t, "month": m, "all": al}
        except Exception:
            pass
        return res
    w._v11k = True
    return w


def _pl_wrap(fn):
    def w(ctx):
        res = fn(ctx)
        if not (isinstance(res, dict) and isinstance(res.get("income"), list) and res.get("from") and res.get("to")):
            return res
        try:
            u = unpurchased_totals(_db(), res["from"], res["to"])
            if not u["count"]:
                return res
            out = dict(res, income=list(res["income"]) + [{"code": "", "name": "Less: sales whose purchase is not entered yet", "amount": -u["sale"]}],
                       expenses=list(res.get("expenses") or []) + ([{"code": "", "name": "Less: cost booked on those sales", "amount": -u["cost"]}] if u["cost"] else []),
                       unpurchased=u)
            for k, v in (("total_income", u["sale"]), ("total_expenses", u["cost"])):
                if _num(out.get(k)):
                    out[k] = round(out[k] - v, 2)
            if _num(out.get("net_profit")):
                out["net_profit"] = round(out["net_profit"] - (u["sale"] - u["cost"]), 2)
            return out
        except Exception:
            return res
    w._v11k = True
    return w


# ================================================================ web
def api_live(ctx):
    return live(_db())


def api_unpurchased(ctx):
    db = _db()
    rows = unpurchased(db, _q(ctx, "from"), _q(ctx, "to"))
    return {"rows": rows, "count": len(rows), "sale": round(sum(r["sale"] for r in rows), 2), "cost": round(sum(r["cost"] for r in rows), 2)}


def install(g):
    global _G
    if g.get("_v11k_installed"):
        return
    _G = g
    ensure(g["DB"])
    route = g["route"]
    if not getattr(I.create_invoice, "_v11k", False):
        I.create_invoice = _create_wrap(I.create_invoice)
    if not getattr(I.void_invoice, "_v11k", False):
        I.void_invoice = _void_wrap(I.void_invoice)
    from erp.counters import ui_file
    route("GET", "/ui/(admin\\.js)")(ui_file)
    route("GET", "/api/admin/live", "users")(api_live)
    route("GET", "/api/admin/unpurchased", "reports")(api_unpurchased)
    R = g.get("ROUTES") or []
    for i, rt in enumerate(R):
        if not (isinstance(rt, tuple) and len(rt) >= 4 and hasattr(rt[1], "pattern")):
            continue
        path, fn = rt[1].pattern.lstrip("^").rstrip("$"), rt[3]
        if rt[0] == "GET" and path == "/api/dashboard" and not getattr(fn, "_v11k", False):
            fn = _dash_wrap(fn)
        elif rt[0] == "GET" and path == "/api/profit-loss" and not getattr(fn, "_v11k", False):
            fn = _pl_wrap(fn)
        elif rt[0] == "POST" and path == "/api/invoices" and not getattr(fn, "_v11k", False):
            fn = _pi_route(fn)
        if path.startswith("/ui/") or path in ("/api/login",):
            pass
        elif path == "/api/logout":
            if not getattr(fn, "_v11k_t", False):
                fn = _logout_wrap(fn)
        elif not getattr(fn, "_v11k_t", False):
            fn = _track(fn)
        if fn is not rt[3]:
            R[i] = (rt[0], rt[1], rt[2], fn) + tuple(rt[4:])
    g["_v11k_installed"] = True
