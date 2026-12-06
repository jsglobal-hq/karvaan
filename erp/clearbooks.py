"""v14b: start the books fresh after testing - every entry goes (bills, vouchers, stock, trips, orders, POS, approvals, counts,
wages), the masters stay (items, barcodes, parties, accounts, godowns, companies, users, settings, rates, staff).
A full copy of the database is kept on the server first. Owner / admin only.
v14d: with a shop server connected, the clearing is done on the online site and every removed row goes to the shop server as
a normal change, so both computers are cleared together (only while the shop server is connected right now).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import os
import sqlite3
import time

from .db import ErpError, audit

_G = {}
CONFIRM = "DELETE ALL ENTRIES"
CLEAR = ("allocation", "chalan", "chalan_line", "contract", "contract_line", "count_line", "count_sheet", "counter_cash", "drv_fare",
         "freight", "grn", "grn_line", "invoice", "invoice_line", "journal", "journal_line", "late_entry", "mill_pickup", "notice",
         "pay_line", "pay_run", "pdc", "pdc_bill", "pending", "po_line", "pos_exchange", "pos_receipt", "purchase_order", "recv",
         "recv_line", "short_sale", "short_settle", "sorder", "sorder_line", "stock_doc", "stock_move", "tin_entry", "tin_move", "trip",
         "trip_block", "trip_line", "wage_entry", "wage_line", "work_done", "work_seen", "draft")


def _db():
    return _G["g"]["DB"]


def _has(db, t):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone())


def plan(db):
    out = []
    for t in CLEAR:
        if _has(db, t):
            out.append({"table": t, "rows": db.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]})
    keep = {}
    for t in ("item", "party", "account", "godown", "user", "company", "employee"):
        if _has(db, t):
            keep[t] = db.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
    res = {"clear": out, "rows": sum(x["rows"] for x in out), "keep": keep, "confirm": CONFIRM, "shop_server": ""}
    if _paired(db):
        ok, why = _shop(db)
        res["shop_server"] = "connected: it clears too" if ok else why
    return res


def _paired(db):
    try:
        r = db.execute("SELECT v FROM sync_local WHERE k='key'").fetchone()
        return bool(r and r[0])
    except sqlite3.Error:
        return False


def _shop(db):
    """(ok, reason) for clearing while a shop server is connected: only on the online site, and only while it is connected."""
    try:
        from . import sync as S
        if S.site(db) != "O":
            return False, "Clear the entries on the online site. The shop server then clears by itself."
        if S.is_down(db):
            return False, "The shop server is not connected right now. Start it (and check its internet), then try again, so both clear together."
        return True, ""
    except Exception as x:
        return False, "Could not check the shop server connection: %s" % x


CHUNK = 500


def _delete_noted(db, t):
    """Removes every row of t as normal changes (each goes to the shop server), a few hundred per change batch."""
    n = 0
    while True:
        c = db.execute('DELETE FROM "%s" WHERE rowid IN (SELECT rowid FROM "%s" LIMIT %d)' % (t, t, CHUNK)).rowcount
        if not c:
            return n
        n += c
        db.execute("UPDATE sync_local SET v=CAST(CAST(v AS INTEGER)+1 AS TEXT) WHERE k='txn'")


def clear(db, user, db_path):
    paired = _paired(db)
    if paired:
        ok, why = _shop(db)
        if not ok:
            raise ErpError(why)
    p = plan(db)
    folder = os.path.dirname(os.path.abspath(db_path)) if db_path else "."
    keep_file = os.path.join(folder, "erp_before_clear_%s.db" % time.strftime("%Y%m%d_%H%M%S"))
    dst = sqlite3.connect(keep_file)
    db.backup(dst)
    dst.close()
    has_sync = _has(db, "sync_local")
    try:
        if paired:                                                              # v14d: every removed row goes to the shop server too
            db.execute("UPDATE sync_local SET v='0' WHERE k='applying'")
            for x in p["clear"]:
                _delete_noted(db, x["table"])
        else:
            if has_sync:
                db.execute("UPDATE sync_local SET v='1' WHERE k='applying'")      # no change notes for this (no shop server yet)
            for x in p["clear"]:
                db.execute('DELETE FROM "%s"' % x["table"])
            if has_sync:
                db.execute("DELETE FROM sync_log")
                db.execute("UPDATE sync_local SET v='0' WHERE k='applying'")
        audit(db, user, "books.clear", "%d entry rows removed%s; full copy kept as %s" % (p["rows"], " (shop server too)" if paired else "",
                                                                                           os.path.basename(keep_file)))
        db.commit()
    except Exception:
        db.rollback()
        if paired and has_sync:
            db.execute("UPDATE sync_local SET v='0' WHERE k='applying'")
            db.commit()
        raise
    return {"ok": True, "removed": p["rows"], "tables": len(p["clear"]), "backup": os.path.basename(keep_file), "keep": p["keep"],
            "shop_server": "clears too, within a few seconds" if paired else ""}


def api_plan(ctx):
    if ctx["user"]["role"] not in ("owner", "admin"):
        raise ErpError("Only the owner or admin can do this")
    return plan(_db())


def api_clear(ctx):
    if ctx["user"]["role"] not in ("owner", "admin"):
        raise ErpError("Only the owner or admin can do this")
    if (ctx["body"] or {}).get("confirm") != CONFIRM:
        raise ErpError('Type exactly "%s" to clear every entry' % CONFIRM)
    return clear(_db(), ctx["user"]["username"], _G["g"].get("DB_PATH"))


def install(g):
    if g.get("_v14b_clear"):
        return
    _G["g"] = g
    g["route"]("GET", "/api/admin/clear-entries", "users")(api_plan)
    g["route"]("POST", "/api/admin/clear-entries", "users")(api_clear)
    g["_v14b_clear"] = True
