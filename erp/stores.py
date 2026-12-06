"""Multi-store and franchise: each store is a warehouse; store-by-store sales, cost, gross profit and average ticket;
franchise royalty and marketing-fund fees worked out from net sales and posted as an accrual.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

How it fits the books
- A store is a warehouse with a manager, address and fee rates. Every sale, POS bill and return made from that warehouse
  belongs to the store, so nothing has to be entered twice.
- Franchise fees (for a franchisee who pays the brand): royalty % and marketing % of net sales. Posting a period makes one
  journal entry: Dr Franchise Royalty, Dr Franchise Marketing Fund, Cr Franchise Fees Payable. A period is posted only once
  per store; paying the brand is a normal payment from Franchise Fees Payable."""
import datetime as dt
import os

from .db import ErpError, audit, rs
from . import inventory as I
from . import acct

_G = {}

SCHEMA = """
CREATE TABLE IF NOT EXISTS store(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, godown_id INT NOT NULL UNIQUE, manager TEXT DEFAULT '',
  phone TEXT DEFAULT '', address TEXT DEFAULT '', royalty_pct REAL DEFAULT 0, marketing_pct REAL DEFAULT 0, opened TEXT, active INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS store_fee(id INTEGER PRIMARY KEY, store_id INT NOT NULL, dfrom TEXT NOT NULL, dto TEXT NOT NULL, net_sales REAL,
  royalty REAL, marketing REAL, journal_id INT, created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""
ACCOUNTS = (("5450", "Franchise Royalty", "expense", "5000"), ("5460", "Franchise Marketing Fund", "expense", "5000"),
            ("2210", "Franchise Fees Payable", "liability", "2000"))


def ensure(db):
    db.executescript(SCHEMA)


def _d(s):
    try:
        return dt.date.fromisoformat(str(s or dt.date.today().isoformat())[:10]).isoformat()
    except ValueError:
        raise ErpError("Date is not right: %s" % s)


def _pct(x, what):
    try:
        v = float(str(x or 0).replace("%", "").replace(",", ""))
    except ValueError:
        raise ErpError("%s must be a number" % what)
    if v < 0 or v > 50:
        raise ErpError("%s must be between 0 and 50" % what)
    return v


def fee_accounts(db, user):
    """The three fee accounts, made the first time. Returns {name: code}."""
    out = {}
    for code, name, typ, parent in ACCOUNTS:
        r = db.execute("SELECT code FROM account WHERE name=?", (name,)).fetchone()
        if r:
            out[name] = r[0]
            continue
        c = int(code)
        while db.execute("SELECT 1 FROM account WHERE code=?", (str(c),)).fetchone():
            c += 1
        acct.create_account(db, user, str(c), name, typ, parent, 0)
        out[name] = str(c)
    return out


# ---------------------------------------------------------------- stores
def save_store(db, user, b):
    name = (b.get("name") or "").strip()
    if not name:
        raise ErpError("Write the store name")
    sid = b.get("id")
    roy, mkt = _pct(b.get("royalty_pct"), "Royalty %"), _pct(b.get("marketing_pct"), "Marketing %")
    vals = ((b.get("manager") or "").strip(), (b.get("phone") or "").strip(), (b.get("address") or "").strip(), roy, mkt)
    try:
        if sid:
            if not db.execute("SELECT 1 FROM store WHERE id=?", (int(sid),)).fetchone():
                raise ErpError("Store not found")
            db.execute("UPDATE store SET name=?, manager=?, phone=?, address=?, royalty_pct=?, marketing_pct=?, active=? WHERE id=?",
                       (name,) + vals + (0 if b.get("active") in (0, False, "0") else 1, int(sid)))
        else:
            gid = b.get("godown_id")
            if gid in (None, "", "new"):
                g = db.execute("SELECT id FROM godown WHERE lower(name)=lower(?)", (name,)).fetchone()
                gid = g[0] if g else I.create_godown(db, user, name)
            gid = int(gid)
            I._godown(db, gid)
            if db.execute("SELECT 1 FROM store WHERE godown_id=?", (gid,)).fetchone():
                raise ErpError("This warehouse is already a store")
            if db.execute("SELECT 1 FROM store WHERE lower(name)=lower(?)", (name,)).fetchone():
                raise ErpError("A store with this name already exists")
            sid = db.execute("INSERT INTO store(name,godown_id,manager,phone,address,royalty_pct,marketing_pct,opened) VALUES(?,?,?,?,?,?,?,?)",
                             (name, gid) + vals + (_d(b.get("opened")),)).lastrowid
        audit(db, user, "store.save", name)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return int(sid)


def stores(db):
    return [dict(r) for r in db.execute("SELECT s.*, g.name warehouse FROM store s JOIN godown g ON g.id=s.godown_id ORDER BY s.active DESC, s.name")]


def _figures(db, gid, frm, to):
    r = db.execute("SELECT "
                   "COALESCE(SUM(CASE WHEN v.doc_type='SI' THEN l.net ELSE -l.net END),0), "
                   "COALESCE(SUM(CASE WHEN v.doc_type='SI' THEN COALESCE(l.cost,0) ELSE -COALESCE(l.cost,0) END),0), "
                   "COALESCE(SUM(CASE WHEN v.doc_type='SR' THEN l.net ELSE 0 END),0) "
                   "FROM invoice v JOIN invoice_line l ON l.invoice_id=v.id WHERE v.status='posted' AND v.doc_type IN ('SI','SR') "
                   "AND v.godown_id=? AND v.doc_date BETWEEN ? AND ?", (gid, frm, to)).fetchone()
    n = db.execute("SELECT COUNT(*) FROM invoice WHERE status='posted' AND doc_type='SI' AND godown_id=? AND doc_date BETWEEN ? AND ?", (gid, frm, to)).fetchone()[0]
    net, cost, ret = rs(r[0]), rs(r[1]), rs(r[2])
    return {"net_sales": net, "returns": ret, "cost": cost, "gross_profit": round(net - cost, 2), "gp_pct": round(100.0 * (net - cost) / net, 1) if net else None,
            "tickets": n, "avg_ticket": round(net / n, 2) if n else 0}


def performance(db, frm, to):
    frm, to = _d(frm), _d(to)
    days = (dt.date.fromisoformat(to) - dt.date.fromisoformat(frm)).days + 1
    p_to = (dt.date.fromisoformat(frm) - dt.timedelta(days=1)).isoformat()
    p_frm = (dt.date.fromisoformat(frm) - dt.timedelta(days=days)).isoformat()
    rows = []
    for s in db.execute("SELECT * FROM store WHERE active=1 ORDER BY name"):
        f = _figures(db, s["godown_id"], frm, to)
        prev = _figures(db, s["godown_id"], p_frm, p_to)["net_sales"]
        f.update({"store_id": s["id"], "store": s["name"], "manager": s["manager"], "prev_sales": prev,
                  "growth": round(100.0 * (f["net_sales"] - prev) / prev, 1) if prev else None,
                  "royalty": round(f["net_sales"] * (s["royalty_pct"] or 0) / 100, 2), "marketing": round(f["net_sales"] * (s["marketing_pct"] or 0) / 100, 2),
                  "royalty_pct": s["royalty_pct"], "marketing_pct": s["marketing_pct"],
                  "posted": bool(db.execute("SELECT 1 FROM store_fee WHERE store_id=? AND dfrom<=? AND dto>=?", (s["id"], to, frm)).fetchone())})
        rows.append(f)
    tot = {k: round(sum(r[k] for r in rows), 2) for k in ("net_sales", "returns", "cost", "gross_profit", "tickets", "royalty", "marketing", "prev_sales")}
    tot["gp_pct"] = round(100.0 * tot["gross_profit"] / tot["net_sales"], 1) if tot["net_sales"] else None
    tot["avg_ticket"] = round(tot["net_sales"] / tot["tickets"], 2) if tot["tickets"] else 0
    total_sales = tot["net_sales"] or 1
    for r in rows:
        r["share"] = round(100.0 * r["net_sales"] / total_sales, 1)
    return {"from": frm, "to": to, "rows": rows, "total": tot, "days": days}


def post_fees(db, user, frm, to, store_ids=None):
    frm, to = _d(frm), _d(to)
    if to < frm:
        raise ErpError("The end date is before the start date")
    acc = fee_accounts(db, user)
    perf = {r["store_id"]: r for r in performance(db, frm, to)["rows"]}
    done = []
    try:
        for sid, r in perf.items():
            if store_ids and sid not in [int(x) for x in store_ids]:
                continue
            if r["posted"]:
                raise ErpError("Fees of %s for these dates are already posted" % r["store"])
            if r["royalty"] <= 0 and r["marketing"] <= 0:
                continue
            lines = []
            if r["royalty"] > 0:
                lines.append({"account": acc["Franchise Royalty"], "debit": r["royalty"]})
            if r["marketing"] > 0:
                lines.append({"account": acc["Franchise Marketing Fund"], "debit": r["marketing"]})
            lines.append({"account": acc["Franchise Fees Payable"], "credit": round(r["royalty"] + r["marketing"], 2)})
            jid = acct.post(db, user, to, "JV", "Franchise fees %s, %s to %s (royalty %g%%, marketing %g%% of net sales %s)" %
                            (r["store"], frm, to, r["royalty_pct"], r["marketing_pct"], r["net_sales"]), lines, "store_fee", sid, False)
            db.execute("INSERT INTO store_fee(store_id,dfrom,dto,net_sales,royalty,marketing,journal_id,created_by) VALUES(?,?,?,?,?,?,?,?)",
                       (sid, frm, to, r["net_sales"], r["royalty"], r["marketing"], jid, user))
            done.append({"store": r["store"], "royalty": r["royalty"], "marketing": r["marketing"],
                         "entry": db.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone()[0]})
        if not done:
            raise ErpError("Nothing to post: no store has fee rates and sales in these dates")
        audit(db, user, "store.fees", "%s to %s, %d stores" % (frm, to, len(done)))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return done


def fee_history(db):
    return [dict(r) for r in db.execute("SELECT f.dfrom, f.dto, f.net_sales, f.royalty, f.marketing, s.name store, j.vno entry FROM store_fee f "
                                        "JOIN store s ON s.id=f.store_id LEFT JOIN journal j ON j.id=f.journal_id ORDER BY f.id DESC LIMIT 50")]


# ---------------------------------------------------------------- HTTP
def ui_file(ctx):
    ctx["ctype"] = "application/javascript; charset=utf-8"
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "stores.js"), "rb") as f:
        return f.read()


def install(g):
    if g.get("_store_routes"):
        return
    g["_store_routes"] = True
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    route, q1 = g["route"], g["q1"]
    U = lambda ctx: ctx["user"]["username"]
    B = lambda ctx: ctx["body"] or {}
    D = lambda: _G["DB"]
    first = lambda: dt.date.today().replace(day=1).isoformat()
    route("GET", "/ui/stores\\.js")(ui_file)
    route("GET", "/api/stores", "view")(lambda ctx: stores(D()))
    route("POST", "/api/stores", "master")(lambda ctx: {"id": save_store(D(), U(ctx), B(ctx))})
    route("GET", "/api/stores/performance", "reports")(lambda ctx: performance(D(), q1(ctx["q"], "from", first()), q1(ctx["q"], "to", dt.date.today().isoformat())))
    route("GET", "/api/stores/fees", "reports")(lambda ctx: fee_history(D()))
    route("POST", "/api/stores/fees", "post")(lambda ctx: post_fees(D(), U(ctx), B(ctx).get("from"), B(ctx).get("to"), B(ctx).get("stores")))
