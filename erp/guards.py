"""Safety rules that keep the books, the stock and the documents in step (v8).

1. A voucher that belongs to a document (bill, trip, chalan, GRN, stock adjustment, freight) cannot be voided on its own
   from the voucher screens. The document itself must be voided, so its stock and status are corrected too.
   A voucher that changes the stock accounts (for example opening stock of an item) cannot be voided on its own either.
2. When the voucher of a cleared cheque is voided, the cheque goes back to "waiting", so it can be cleared or bounced again.
3. Manual vouchers (journal, receipt, payment, expense, cash book) cannot use the stock and clearing accounts
   1410, 1420, 1430, 2250. Stock is corrected with Stock adjustment; those accounts move only with stock.
4. The opening balance import cannot put stock on those accounts. Opening stock goes with the items import (qty + cost).

counters.install() calls install(globals of server.py)."""
from erp.db import ErpError

STOCK_CODES = ("1410", "1420", "1430", "2250")
DOC_NAMES = {"invoice": "bill", "trip": "mill trip", "chalan": "delivery chalan", "grn": "GRN (goods received)",
             "stock_doc": "stock adjustment", "freight": "freight entry"}
_G = {}


def _db():
    return _G["DB"]


def _stock_ids(db):
    return {r[0]: r[1] for r in db.execute("SELECT id, code FROM account WHERE code IN (%s)" % ",".join("?" * len(STOCK_CODES)), STOCK_CODES)}


def _void_guard(fn):
    def guarded(ctx):
        db = _db()
        jid = int(ctx["m"].group(1))
        j = db.execute("SELECT * FROM journal WHERE id=?", (jid,)).fetchone()
        if j:
            inv = db.execute("SELECT number, doc_type FROM invoice WHERE journal_id=?", (jid,)).fetchone()
            if inv:
                where = "Purchase list" if inv["doc_type"] in ("PI", "PR") else "Sale invoices list"
                raise ErpError(f"This voucher belongs to bill {inv['number']}. Void the bill itself (Delete in the {where}), "
                               "so the stock and the bill are corrected too.")
            name = DOC_NAMES.get(j["ref_type"] or "")
            if name:
                raise ErpError(f"This voucher belongs to a {name}. Void the {name} itself, so the stock and the document are corrected too.")
            ids = _stock_ids(db)
            hit = [ids[r[0]] for r in db.execute("SELECT DISTINCT account_id FROM journal_line WHERE journal_id=?", (jid,)) if r[0] in ids]
            if hit:
                raise ErpError("This voucher changes the stock accounts (" + ", ".join(sorted(hit)) + "). "
                               "It cannot be voided on its own; correct the stock with Stock adjustment.")
        res = fn(ctx)
        if j:
            db.execute("UPDATE pdc SET status=CASE WHEN kind='received' THEN 'deposited' ELSE 'pending' END, cleared_date=NULL, journal_id=NULL "
                       "WHERE journal_id=? AND status='cleared'", (jid,))
            db.commit()
        return res
    return guarded


def _manual_guard(fn):
    def guarded(ctx):
        db, b = _db(), ctx["body"] or {}
        ids = _stock_ids(db)
        codes = set(ids.values())
        used = []
        for l in (b.get("lines") or []):
            if isinstance(l, dict):
                try:
                    if l.get("account_id") and int(l["account_id"]) in ids:
                        used.append(ids[int(l["account_id"])])
                except (TypeError, ValueError):
                    pass
                if str(l.get("account") or "") in codes:
                    used.append(str(l["account"]))
        for k in ("account_id",):
            try:
                if b.get(k) and int(b[k]) in ids:
                    used.append(ids[int(b[k])])
            except (TypeError, ValueError):
                pass
        for k in ("expense_account", "cash_account"):
            if str(b.get(k) or "") in codes:
                used.append(str(b[k]))
        if used:
            raise ErpError("Stock accounts (" + ", ".join(sorted(set(used))) + ") cannot be used in a manual voucher. "
                           "They move only with stock: use Stock adjustment, a purchase / sale bill or a GRN.")
        return fn(ctx)
    return guarded


def _import_guard(fn):
    def guarded(ctx):
        if ctx["m"].group(1) == "opening" and ctx.get("raw"):
            from erp import importer
            fname = (ctx.get("headers") or {}).get("X-Filename", "file.csv") if hasattr(ctx.get("headers"), "get") else "file.csv"
            rows = importer.read_table(fname, ctx["raw"])
            bad = sorted({(r.get("account_code") or "").strip() for r in rows} & set(STOCK_CODES))
            if bad:
                raise ErpError("Opening stock cannot go on account " + ", ".join(bad) + ". Put opening stock with the items "
                               "(Import from Excel > Items, with opening qty and cost), so the stock report and the books agree.")
        return fn(ctx)
    return guarded


def install(g):
    global _G
    if g.get("_guards_installed"):
        return
    _G = g
    db = g["DB"]
    db.execute("UPDATE journal_line SET memo='' WHERE memo IS NULL")
    db.commit()
    wrap = {("POST", "^/api/journal/(\\d+)/void$"): _void_guard,
            ("POST", "^/api/vouchers/(receipt|payment|expense|journal)$"): _manual_guard,
            ("POST", "^/api/cashbook/entry$"): _manual_guard,
            ("POST", "^/api/import/(parties|opening|items)$"): _import_guard}
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        w = wrap.get((mt, rx.pattern))
        if w:
            R[i] = (mt, rx, perm, w(fn), appr, lab)
    g["_guards_installed"] = True
