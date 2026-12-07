"""Shop ERP server. Run:  python3 server.py   (Python 3.8+, no packages needed)
The shop computer runs this; every laptop opens  http://<shop-computer-ip>:8000  in a browser."""
import csv, datetime as dt, io, json, os, re, sqlite3, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, unquote
from erp import db as D, acct, bills as BL, approvals as AP, smartaudit as SA, reports as R, auth, importer, inventory as I, pdc as PDC, printing, trip as TP, transport as TRN, pos as POS
from erp.db import ErpError

HERE = os.path.dirname(os.path.abspath(__file__))
from erp import pktime as _pkt                           # v15g: dates, times and "today" in Pakistan time (UTC+5) on every computer
_pkt.setup()                                             # (Windows read the old TZ=Asia/Karachi as UTC: shop times were 5 hours behind)
DB_PATH = os.environ.get("ERP_DB", os.path.join(HERE, "data", "erp.db"))
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
DB = D.connect(DB_PATH)
try:                                                     # v11q: a party's credit days can be locked
    DB.execute("ALTER TABLE party ADD COLUMN lock_credit INT DEFAULT 0"); DB.commit()
except Exception:
    pass
try:                                                     # v11u: post dated cheques keep our bank account
    PDC.ensure(DB)
except Exception:
    pass
LOCK = threading.RLock()
ROUTES = []

def route(method, pattern, perm=None, approve=None, label=None):
    """approve: True (or a function of ctx) = when the user cannot approve, the entry waits for the manager / owner."""
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), perm, fn, approve, label)); return fn
    return deco

class _NoCommit:
    """Used to try an entry without saving it: every commit is ignored and everything is rolled back afterwards."""
    def __init__(self, db): self._db = db
    def commit(self): pass
    def __getattr__(self, k): return getattr(self._db, k)

def _dry_run(fn, ctx):
    global DB
    real = DB; DB = _NoCommit(real)
    try:
        return fn(ctx)
    finally:
        DB = real; real.rollback()

def _needs_approval(ctx, flag):
    if not flag or ctx.get("approving") or not AP.required(DB) or auth.can(ctx["user"], "approve"): return False
    return flag(ctx) if callable(flag) else True

def _queue(ctx, fn, label, method, path, query):
    lab = label(ctx) if callable(label) else (label or fn.__name__)
    preview = _dry_run(fn, ctx)                       # errors (no stock, credit limit...) show to the maker at once
    num = AP.queue(DB, ctx["user"]["username"], method, path, query, ctx["body"], lab, preview if isinstance(preview, dict) else {})
    return {"pending": True, "number": num, "label": lab,
            "message": f"Sent for approval as {num}. It will be posted when the manager or owner approves it."}

def _find(method, path):
    for mt, rx, perm, fn, appr, lab in ROUTES:
        m = rx.match(path)
        if mt == method and m: return fn, m
    raise ErpError("This kind of entry is not known any more")

def _b(ctx, k, default=0):
    try: return float(ctx["body"].get(k) or default)
    except (TypeError, ValueError): return default

def today(): return dt.date.today().isoformat()
def q1(q, k, default=None): return (q.get(k) or [default])[0]
def need(b, *keys):
    for k in keys:
        if b.get(k) in (None, ""): raise ErpError(f"{k.replace('_', ' ').capitalize()} is required")

# ---------------- auth ----------------
@route("POST", "/api/login")
def login(ctx):
    tok, u = auth.login(DB, ctx["body"].get("username"), ctx["body"].get("password"))
    ctx["cookie"] = tok; return u
@route("POST", "/api/logout")
def logout(ctx): auth.logout(DB, ctx["tok"]); ctx["cookie"] = ""; return {"ok": True}
@route("GET", "/api/me", "any")
def me(ctx): return {"pos_godown": D.setting(DB, "pos_godown", "1"), **ctx["user"], "perms": sorted(auth.ROLES[ctx["user"]["role"]]), "lock_date": D.setting(DB, "lock_date"),
                     "company": D.setting(DB, "company", "Karvaan"), "address": D.setting(DB, "address", "Karachi"), "phone": D.setting(DB, "phone", ""), "allow_negative_cash": D.setting(DB, "allow_negative_cash", "0"),
                     "approval_required": D.setting(DB, "approval_required", "1"), "role_text": auth.ROLE_TEXT.get(ctx["user"]["role"], "")}

# ---------------- masters ----------------
@route("GET", "/api/accounts", "view")
def accounts(ctx):
    return [dict(r) for r in DB.execute("SELECT id,code,name,type,is_group,party_id,parent_id,active FROM account ORDER BY code")]
@route("POST", "/api/accounts", "master")
def add_account(ctx):
    b = ctx["body"]; need(b, "code", "name", "type")
    return {"id": acct.create_account(DB, ctx["user"]["username"], b["code"], b["name"], b["type"], b.get("parent_code"), b.get("is_group", 0))}
@route("POST", "/api/parties/(\\d+)/credit", "users")
def party_credit(ctx):
    b = ctx["body"]; acct.set_party_credit(DB, U(ctx), int(ctx["m"].group(1)), b.get("credit_days"), b.get("lock")); return {"ok": True}
@route("GET", "/api/parties", "view")
def parties(ctx):
    kind = q1(ctx["q"], "kind")
    sql = ("SELECT p.*, COALESCE((SELECT SUM(debit-credit) FROM journal_line WHERE account_id=p.account_id),0) bal FROM party p WHERE p.active=1"
           + (" AND p.kind=?" if kind else "") + " ORDER BY p.name")
    return [{"id": r["id"], "name": r["name"], "kind": r["kind"], "phone": r["phone"], "city": r["city"], "credit_days": r["credit_days"],
             "credit_limit": D.rs(r["credit_limit"]), "account_id": r["account_id"], "balance": D.rs(r["bal"]),
             "lock_credit": r["lock_credit"] if "lock_credit" in r.keys() else 0}
            for r in DB.execute(sql, (kind,) if kind else ())]
@route("POST", "/api/parties", "master", approve=lambda c: _b(c, "opening_balance") != 0, label="New party with opening balance")
def add_party(ctx):
    b = ctx["body"]; need(b, "name", "kind")
    pid = acct.create_party(DB, ctx["user"]["username"], b["name"], b["kind"], b.get("phone", ""), b.get("city", ""), b.get("credit_days", 0), b.get("credit_limit", 0))
    if b.get("opening_balance"):
        acct.opening_balance(DB, ctx["user"]["username"], b.get("opening_date") or today(), {"party_id": pid}, b["opening_balance"],
                             b.get("side") or ("Dr" if b["kind"] == "customer" else "Cr"), "Opening balance " + b["name"])
    return {"id": pid}

# ---------------- vouchers ----------------
@route("POST", "/api/vouchers/(receipt|payment|expense|journal)", "post", approve=True,
       label=lambda c: {"receipt": "Receipt voucher", "payment": "Payment voucher", "expense": "Expense voucher", "journal": "Journal voucher"}[c["m"].group(1)])
def voucher(ctx):
    kind, b, u = ctx["m"].group(1), ctx["body"], ctx["user"]["username"]
    need(b, "date")
    if kind == "journal":
        lines = [{k: l.get(k) for k in ("account_id", "party_id", "debit", "credit", "due_date", "memo")} for l in b.get("lines", [])]
        return {"id": acct.post(DB, u, b["date"], "JV", b.get("narration", ""), lines)}
    need(b, "amount", "cash_account")
    if kind == "receipt": need(b, "party_id"); return {"id": acct.receipt(DB, u, b["date"], int(b["party_id"]), b["amount"], b["cash_account"], b.get("narration", ""), allocations=b.get("allocations"))}
    if kind == "payment": need(b, "party_id"); return {"id": acct.payment(DB, u, b["date"], int(b["party_id"]), b["amount"], b["cash_account"], b.get("narration", ""), allocations=b.get("allocations"))}
    need(b, "expense_account"); return {"id": acct.expense(DB, u, b["date"], b["expense_account"], b["amount"], b["cash_account"], b.get("narration", ""))}
@route("POST", "/api/journal/(\\d+)/void", "void", approve=True,
       label=lambda c: "Void of " + ((DB.execute("SELECT vno FROM journal WHERE id=?", (int(c["m"].group(1)),)).fetchone() or ["entry"])[0]))
def void(ctx): return {"id": acct.void(DB, ctx["user"]["username"], int(ctx["m"].group(1)))}

# ---------------- reports ----------------
@route("GET", "/api/ledger", "reports")
def ledger(ctx):
    q = ctx["q"]; aid = q1(q, "account_id")
    if q1(q, "party_id"): aid = acct.party_account_id(DB, int(q1(q, "party_id")))
    if not aid: raise ErpError("Choose an account or a party")
    res = R.ledger(DB, int(aid), q1(q, "from"), q1(q, "to"))
    try: res["pdc"] = PDC.ledger_memo(DB, int(aid), today())   # v11u: cheques not yet realised (not in the balance)
    except Exception: res["pdc"] = []
    return res
@route("GET", "/api/trial-balance", "reports")
def tb(ctx): return R.trial_balance(DB, q1(ctx["q"], "to", today()), q1(ctx["q"], "detail") == "1")
@route("GET", "/api/profit-loss", "reports")
def pl(ctx): return R.profit_loss(DB, q1(ctx["q"], "from", today()[:8] + "01"), q1(ctx["q"], "to", today()))
@route("GET", "/api/balance-sheet", "reports")
def bs(ctx): return R.balance_sheet(DB, q1(ctx["q"], "to", today()))
@route("GET", "/api/aging", "reports")
def ag(ctx): return R.aging(DB, q1(ctx["q"], "to", today()), q1(ctx["q"], "kind", "customer"))
@route("GET", "/api/daybook", "view")
def dbk(ctx): return R.daybook(DB, q1(ctx["q"], "from", today()), q1(ctx["q"], "to", today()), q1(ctx["q"], "type") or None)
@route("POST", "/api/cashbook/entry", "post", approve=True, label=lambda c: "Cash book: " + ("cash in" if c["body"].get("direction") == "in" else "cash out"))
def cb_entry(ctx):
    b = ctx["body"]; need(b, "date", "direction", "amount", "cash_account")
    return {"id": acct.cash_entry(DB, ctx["user"]["username"], b["date"], b["direction"], b["amount"], b["cash_account"], b.get("party_id") or None, b.get("account_id") or None, b.get("narration", ""), allocations=b.get("allocations"))}
@route("GET", "/api/bills/open", "view")
def bills_open(ctx): return BL.open_bills(DB, int(q1(ctx["q"], "party_id", 0) or 0), q1(ctx["q"], "to") or today())
@route("GET", "/api/journal/(\\d+)/allocations", "view")
def j_alloc(ctx): return BL.allocations_of(DB, int(ctx["m"].group(1)))
@route("GET", "/api/cashbook", "view")
def cbk(ctx): return R.cashbook(DB, q1(ctx["q"], "from", today()[:8] + "01"), q1(ctx["q"], "to", today()), q1(ctx["q"], "account", "all"))
@route("GET", "/api/dashboard", "reports")
def dash(ctx):
    d = R.dashboard(DB, today()); d["pdc"] = PDC.summary(DB, today())
    d["low_stock"] = [r for r in I.stock_summary(DB)["rows"] if r["low"]][:10]
    return d

# ---------------- items, godowns, stock ----------------
def U(ctx): return ctx["user"]["username"]
@route("GET", "/api/items", "view")
def items(ctx):
    oh = {r[0]: r[1] for r in DB.execute("SELECT item_id, SUM(qty) FROM stock_move GROUP BY item_id")}
    return [{"id": r["id"], "name": r["name"], "brand": r["brand"], "unit": r["unit"], "weight_kg": r["weight_kg"], "sale_price": D.rs(r["sale_price"]),
             "reorder_level": D.qn(r["reorder_level"]), "barcode": r["barcode"], "active": r["active"], "on_hand": D.qn(oh.get(r["id"], 0)), "category": r["category"],
             "label": (r["name"] + " " + r["brand"]).strip() + (f" {r['weight_kg']} kg" if r["weight_kg"] else "") + f" ({r['unit']})"}
            for r in DB.execute("SELECT * FROM item ORDER BY name, brand, weight_kg")]
@route("POST", "/api/items", "master")
def add_item(ctx):
    b = ctx["body"]; need(b, "name")
    return {"id": I.create_item(DB, U(ctx), b["name"], b.get("brand", ""), b.get("unit", "bag"), b.get("weight_kg", 0), b.get("sale_price", 0), b.get("reorder_level", 0), b.get("barcode", ""), category=b.get("category", "Goods"))}
@route("POST", "/api/items/(\\d+)", "master", approve=lambda c: c["body"].get("sale_price") not in (None, ""), label="Change of sale price")
def edit_item(ctx):
    b = ctx["body"]; I.update_item(DB, U(ctx), int(ctx["m"].group(1)), b.get("sale_price"), b.get("reorder_level"), b.get("active"), b.get("barcode")); return {"ok": True}
@route("GET", "/api/godowns", "view")
def godowns(ctx): return [dict(r) for r in DB.execute("SELECT id,name FROM godown WHERE active=1 ORDER BY id")]
@route("POST", "/api/godowns", "master")
def add_godown(ctx): return {"id": I.create_godown(DB, U(ctx), ctx["body"].get("name"))}
@route("GET", "/api/stock", "view")
def stock(ctx): return I.stock_summary(DB, q1(ctx["q"], "to"), q1(ctx["q"], "godown_id"), q1(ctx["q"], "category"))
@route("GET", "/api/stock/ledger", "view")
def stock_led(ctx): return I.stock_ledger(DB, int(q1(ctx["q"], "item_id", 0)), q1(ctx["q"], "from"), q1(ctx["q"], "to"))
@route("POST", "/api/stock/transfer", "stock", approve=True, label="Godown transfer")
def st_tr(ctx):
    b = ctx["body"]; need(b, "date", "from_id", "to_id"); return {"id": I.transfer(DB, U(ctx), b["date"], b["from_id"], b["to_id"], b.get("lines", []), b.get("note", ""))}
@route("POST", "/api/stock/adjust", "void", approve=True, label="Stock adjustment")
def st_adj(ctx):
    b = ctx["body"]; need(b, "date", "godown_id"); return {"id": I.adjust(DB, U(ctx), b["date"], b["godown_id"], b.get("lines", []), b.get("reason") or "Stock adjustment")}
@route("GET", "/api/reports/sales-by-item", "reports")
def sbi(ctx): return I.sales_by_item(DB, q1(ctx["q"], "from", today()[:8] + "01"), q1(ctx["q"], "to", today()))

# ---------------- invoices, returns, chalans, contracts ----------------
@route("GET", "/api/invoices", "view")
def invs(ctx): q = ctx["q"]; return I.list_invoices(DB, q1(q, "type"), q1(q, "from"), q1(q, "to"), q1(q, "party_id"))
@route("GET", "/api/invoices/(\\d+)", "view")
def inv1(ctx): return I.get_invoice(DB, int(ctx["m"].group(1)))
@route("POST", "/api/invoices", "post", approve=True,
       label=lambda c: {"PI": "Purchase invoice", "PR": "Purchase return", "SI": "Sale invoice", "SR": "Sale return"}.get(c["body"].get("type"), "Invoice")
       + (" from chalans" if c["body"].get("chalan_ids") else "") + (" from GRN" if c["body"].get("grn_ids") else ""))
def inv_new(ctx):
    b = ctx["body"]; need(b, "type", "date", "godown_id")
    ov = bool(b.get("override_limit")) and auth.can(ctx["user"], "void")
    return I.create_invoice(DB, U(ctx), b["type"], b["date"], b["godown_id"], b.get("lines", []), b.get("party_id") or None, b.get("paid", 0), b.get("cash_account") or "1100",
                            b.get("discount", 0), b.get("due_date") or None, b.get("narration", ""), ov, b.get("ref_invoice_id") or None, b.get("contract_id") or None, b.get("chalan_ids") or None,
                            credit_days=b.get("credit_days"), grn_ids=b.get("grn_ids") or None, grn_rates=b.get("grn_rates") or None,
                            adv_tax_rate=b.get("adv_tax_rate"), auto_rate=bool(b.get("auto_rate")), include_tp=b.get("include_tp", True) not in (False, 0, "0", "no", "No"),
                            vendor_inv=b.get("vendor_inv") or "", ntn=b.get("ntn") or "", due_from=b.get("bill_date") or None)
@route("POST", "/api/invoices/(\\d+)/void", "void", approve=True,
       label=lambda c: "Void of invoice " + ((DB.execute("SELECT number FROM invoice WHERE id=?", (int(c["m"].group(1)),)).fetchone() or [""])[0]))
def inv_void(ctx): I.void_invoice(DB, U(ctx), int(ctx["m"].group(1))); return {"ok": True}
@route("POST", "/api/returns/vendor", "post", approve=True, label="Sale return sent to vendor / mill")
def ret_vendor(ctx):
    b = ctx["body"]; need(b, "date", "supplier_id", "godown_id")   # v17qh: no ERP bill for an old bill (before the software)
    return I.return_via_vendor(DB, U(ctx), b["date"], b.get("sale_invoice_id"), b["supplier_id"], b["godown_id"], b.get("lines", []), b.get("vendor_rates") or {}, b.get("narration", ""), party_id=b.get("party_id"), old_bill=b.get("old_bill", ""))
@route("GET", "/api/chalans", "view")
def chs(ctx): return I.list_chalans(DB, q1(ctx["q"], "status"), q1(ctx["q"], "party_id"))
@route("GET", "/api/chalans/(\\d+)", "view")
def ch1(ctx): return I.get_chalan(DB, int(ctx["m"].group(1)))
@route("POST", "/api/chalans", "post", approve=True, label="Delivery chalan")
def ch_new(ctx):
    b = ctx["body"]; need(b, "date", "party_id", "godown_id")
    return I.create_chalan(DB, U(ctx), b["date"], b["party_id"], b["godown_id"], b.get("lines", []), b.get("vehicle", ""), b.get("driver", ""), b.get("contract_id") or None, b.get("note", ""))
@route("POST", "/api/chalans/(\\d+)/cancel", "void", approve=True, label="Cancel delivery chalan")
def ch_cancel(ctx): I.cancel_chalan(DB, U(ctx), int(ctx["m"].group(1))); return {"ok": True}
@route("GET", "/api/contracts", "view")
def cts(ctx): return I.list_contracts(DB, q1(ctx["q"], "type"), q1(ctx["q"], "status"))
@route("GET", "/api/contracts/(\\d+)", "view")
def ct1(ctx): return I.get_contract(DB, int(ctx["m"].group(1)))
@route("POST", "/api/contracts", "post", approve=True, label=lambda c: "Purchase contract" if c["body"].get("type") == "PC" else "Sale contract")
def ct_new(ctx):
    b = ctx["body"]; need(b, "type", "date", "party_id")
    terms, note = (b.get("terms") or "").strip(), " ".join(str(b.get("note") or "").split())       # v12p: the Note box is kept, under the terms
    if note: terms = (terms + "\n" if terms else "") + "Note: " + note
    return I.create_contract(DB, U(ctx), b["type"], b["date"], b["party_id"], b.get("lines", []), b.get("delivery_from") or None, b.get("delivery_to") or None,
                             b.get("rate_type", "Ex mill"), b.get("payment_terms", ""), terms)
@route("POST", "/api/contracts/(\\d+)/status", "void", approve=True, label=lambda c: "Contract " + str(c["body"].get("status")))
def ct_status(ctx): I.set_contract_status(DB, U(ctx), int(ctx["m"].group(1)), ctx["body"].get("status")); return {"ok": True}

# ---------------- post dated cheques ----------------
@route("GET", "/api/pdc", "view")
def pdcs(ctx): return PDC.listing(DB, today(), q1(ctx["q"], "status"), q1(ctx["q"], "kind"), None, None, q1(ctx["q"], "party_id"))
@route("GET", "/api/pdc/reminders", "view")
def pdc_rem(ctx): return PDC.summary(DB, today())
@route("GET", "/api/pdc/banks", "view")
def pdc_banks(ctx): return {"issued": PDC.bank_accounts(DB), "received": PDC.bank_accounts(DB, True)}
@route("GET", "/api/pdc/bills", "view")                  # v13g: the party's unpaid bills for a cheque (amount and date from the bills)
def pdc_bills(ctx): return PDC.bills_for(DB, int(q1(ctx["q"], "party_id", 0) or 0), q1(ctx["q"], "kind") or "issued")
@route("POST", "/api/pdc", "post")
def pdc_new(ctx):
    b = ctx["body"]; need(b, "kind", "party_id", "cheque_no", "amount", "cheque_date")
    return {"id": PDC.create(DB, U(ctx), b["kind"], int(b["party_id"]), b["cheque_no"], b.get("bank", ""), b["amount"], b["cheque_date"], b.get("received_date") or today(), b.get("note", ""), b.get("bank_account") or None, b.get("bills") or None)}
@route("POST", "/api/pdc/(\\d+)/(deposit|clear|bounce|cancel)", "post", approve=lambda c: c["m"].group(2) != "deposit",
       label=lambda c: "Cheque " + {"clear": "realised", "bounce": "bounced", "cancel": "cancelled", "deposit": "deposited"}[c["m"].group(2)] + PDC.label(DB, int(c["m"].group(1))))
def pdc_act(ctx):
    pid, act, b = int(ctx["m"].group(1)), ctx["m"].group(2), ctx["body"]
    out = {"ok": True}                                   # v11u: realise uses the cheque's own bank
    if act == "deposit": PDC.deposit(DB, U(ctx), pid, b.get("account") or None)
    elif act == "clear":
        jid = PDC.clear(DB, U(ctx), pid, b.get("date") or today(), b.get("account") or None)
        out["vno"] = (DB.execute("SELECT vno FROM journal WHERE id=?", (jid,)).fetchone() or [""])[0]
    elif act == "bounce": PDC.bounce(DB, U(ctx), pid, b.get("date") or today(), b.get("bank_charge", 0), b.get("account") or None)
    else: PDC.cancel(DB, U(ctx), pid)
    return out

# ---------------- mill direct trip ----------------
@route("GET", "/api/fullrates", "view")
def frates(ctx): return TP.full_rates(DB)
@route("POST", "/api/fullrates", "users")
def frates_set(ctx):
    b = ctx["body"]; need(b, "effective_from"); TP.set_full_rates(DB, U(ctx), b.get("rates") or {}, b["effective_from"]); return TP.full_rates(DB)
@route("GET", "/api/trips", "view")
def trips(ctx): return TP.list_trips(DB, q1(ctx["q"], "status"))
@route("POST", "/api/trips", "post")
def trip_new(ctx):
    b = ctx["body"]; need(b, "date", "vehicle_id", "mill_id")
    return {"id": TP.create_trip(DB, U(ctx), b["date"], b["vehicle_id"], b["mill_id"], b.get("prate_type", "Ex mill"), b.get("freight50", 50), b.get("godown_id", 1), b.get("mill_credit_days"))}
@route("GET", "/api/trips/(\\d+)", "view")
def trip_get(ctx): return TP.public(TP.compute(DB, int(ctx["m"].group(1))))
@route("POST", "/api/trips/(\\d+)/purchase", "post")
def trip_pur(ctx):
    b, tid = ctx["body"], int(ctx["m"].group(1))
    TP.save_purchase(DB, U(ctx), tid, b.get("lines", []), b.get("date"), b.get("vehicle_id"), b.get("mill_id"), b.get("prate_type"), b.get("freight50"), b.get("mill_credit_days"))
    return TP.public(TP.compute(DB, tid))
@route("POST", "/api/trips/(\\d+)/block", "post")
def trip_blk(ctx):
    b, tid = ctx["body"], int(ctx["m"].group(1))
    TP.save_block(DB, U(ctx), tid, b.get("block_id"), b.get("lines", []), b.get("party_id"), b.get("rate_type", "Delivered"), b.get("credit_days"), b.get("receiver"), b.get("remarks"), b.get("godown_id"), b.get("at", ""))
    return TP.public(TP.compute(DB, tid))
@route("POST", "/api/trips/(\\d+)/block/(\\d+)/remove", "post")
def trip_rm(ctx):
    tid = int(ctx["m"].group(1)); TP.remove_block(DB, U(ctx), tid, int(ctx["m"].group(2))); return TP.public(TP.compute(DB, tid))
@route("POST", "/api/trips/(\\d+)/post", "post", approve=True,
       label=lambda c: "Post mill trip " + ((DB.execute("SELECT number FROM trip WHERE id=?", (int(c["m"].group(1)),)).fetchone() or [""])[0]))
def trip_post(ctx): return TP.public(TP.post_trip(DB, U(ctx), int(ctx["m"].group(1))))
@route("POST", "/api/trips/(\\d+)/void", "void", approve=True,
       label=lambda c: "Void mill trip " + ((DB.execute("SELECT number FROM trip WHERE id=?", (int(c["m"].group(1)),)).fetchone() or [""])[0]))
def trip_void(ctx): TP.void_trip(DB, U(ctx), int(ctx["m"].group(1))); return {"ok": True}
@route("POST", "/api/trips/(\\d+)/delete", "post")
def trip_del(ctx): TP.delete_draft(DB, U(ctx), int(ctx["m"].group(1))); return {"ok": True}

# ---------------- transport ----------------
@route("GET", "/api/freight", "view")
def frl(ctx): q = ctx["q"]; return TRN.freight_list(DB, q1(q, "from", today()[:8] + "01"), q1(q, "to", today()), q1(q, "vehicle_id"))
@route("POST", "/api/freight", "post", approve=True, label="Freight entry")
def fra(ctx):
    b = ctx["body"]; need(b, "date", "vehicle_id")
    return {"id": TRN.add_freight(DB, U(ctx), b["date"], b["vehicle_id"], b.get("amount"), b.get("kg"), b.get("rate50"), b.get("route", ""), b.get("charge_to", "expense"), b.get("party_id"), b.get("note", ""))}
@route("POST", "/api/freight/(\\d+)/void", "void", approve=True, label="Void freight entry")
def frv(ctx): TRN.void_freight(DB, U(ctx), int(ctx["m"].group(1))); return {"ok": True}
@route("POST", "/api/transport/pay", "post", approve=True, label="Payment to vehicle")
def trp(ctx):
    b = ctx["body"]; need(b, "date", "vehicle_id", "amount")
    return {"id": TRN.pay_vehicle(DB, U(ctx), b["date"], b["vehicle_id"], b["amount"], b.get("cash_account") or "1100", b.get("narration", ""))}
@route("GET", "/api/transport/summary", "reports")
def trs(ctx): return TRN.summary(DB, q1(ctx["q"], "from", today()[:8] + "01"), q1(ctx["q"], "to", today()))
@route("GET", "/api/aging/bills", "reports")
def agb(ctx): return R.aging_bills(DB, q1(ctx["q"], "to", today()), q1(ctx["q"], "party_id", 0))

# ---------------- counter POS ----------------
@route("GET", "/api/pos/lookup", "pos")
def posl(ctx): return POS.lookup(DB, q1(ctx["q"], "barcode", ""))
@route("POST", "/api/pos/sale", "pos")
def poss(ctx): b = ctx["body"]; return POS.sale(DB, U(ctx), b.get("lines", []), b.get("cash", 0))
@route("GET", "/api/pos/summary", "pos")
def posm(ctx):
    mine = not auth.can(ctx["user"], "reports")
    return POS.summary(DB, q1(ctx["q"], "date", today()), U(ctx) if mine else None)
@route("GET", "/print/receipt/(\\d+)", "pos")
def prr(ctx):
    ctx["ctype"] = "text/html; charset=utf-8"
    return printing.receipt(DB, int(ctx["m"].group(1)), q1(ctx["q"], "print") == "1", q1(ctx["q"], "cash"))
@route("GET", "/print/trip/(\\d+)", "view")
def prt(ctx):
    ctx["ctype"] = "text/html; charset=utf-8"
    return printing.trip(DB, int(ctx["m"].group(1)), q1(ctx["q"], "print") == "1", q1(ctx["q"], "part", "all"))

# ---------------- print pages ----------------
@route("GET", "/print/(invoice|chalan|contract|voucher)/(\\d+)", "view")
def prn(ctx):
    kind, i, auto = ctx["m"].group(1), int(ctx["m"].group(2)), q1(ctx["q"], "print") == "1"
    ctx["ctype"] = "text/html; charset=utf-8"
    return getattr(printing, kind)(DB, i, auto)
@route("POST", "/api/settings", "users")
def settings(ctx):
    for k in ("company", "address", "phone", "pos_godown", "allow_negative_cash", "approval_required", "audit_cash_limit", "audit_adjust_limit",
              "currency", "date_format", "timezone", "default_lang", "bill_urdu", "trade_menus", "vocabulary", "modules"):
        if k in ctx["body"]: D.set_setting(DB, k, ctx["body"][k])
    return {"ok": True}

# ---------------- import ----------------
@route("POST", "/api/import/(parties|opening|items)", "import")
def imp(ctx):
    fn = ctx["headers"].get("X-Filename", "file.csv"); date = q1(ctx["q"], "date", today()); dry = q1(ctx["q"], "dry") == "1"
    f = {"parties": importer.import_parties, "opening": importer.import_opening, "items": I.import_items}[ctx["m"].group(1)]
    return f(DB, ctx["user"]["username"], fn, ctx["raw"], date, dry)
TEMPLATES = {"parties": "name,kind,phone,city,credit_days,credit_limit,opening_balance,side\nAli Traders,customer,555-0100,Springfield,15,5000,250,Dr\nCity Flour Mills,supplier,,Springfield,7,0,800,Cr\nSpeedy Transport,transporter,,,0,0,0,Cr\n",
             "opening": "account_code,balance,side\n1100,50000,Dr\n1210,300000,Dr\n3100,350000,Cr\n",
             "items": "name,brand,unit,weight_kg,sale_price,reorder_level,opening_qty,opening_cost,godown,category\nWheat Flour,Sunrise,bag,50,29,20,100,27.5,Main Store,Goods\nWheat Flour,Sunrise,bag,10,6.2,50,500,5.9,Main Store,Goods\nSugar,Golden,bag,50,27.5,10,0,0,,Goods\nEmpty bag 50 kg,Plain,piece,0,0,500,2000,0.28,Main Store,Bardana\nBran,,bag,40,24,0,0,0,,Material\n"}

# ---------------- admin ----------------
@route("GET", "/api/users", "users")
def users(ctx): return auth.list_users(DB)
@route("POST", "/api/users", "users")
def add_user(ctx):
    b = ctx["body"]; auth.create_user(DB, ctx["user"]["username"], b.get("username"), b.get("password"), b.get("role"), b.get("full_name", "")); return {"ok": True}
@route("POST", "/api/users/([^/]+)/(password|active)", "any")
def user_edit(ctx):
    name, what, me_, b = unquote(ctx["m"].group(1)), ctx["m"].group(2), ctx["user"], ctx["body"]
    if what == "password":
        if name != me_["username"] and not auth.can(me_, "users"): raise ErpError("Not allowed")
        auth.set_password(DB, me_["username"], name, b.get("password"))
    else:
        if not auth.can(me_, "users"): raise ErpError("Not allowed")
        auth.set_active(DB, me_["username"], name, b.get("active"))
    return {"ok": True}
@route("POST", "/api/lock", "lock")
def lock(ctx): acct.set_lock_date(DB, ctx["user"]["username"], ctx["body"].get("date", "")); return {"lock_date": D.setting(DB, "lock_date")}
@route("GET", "/api/audit", "audit")
def audit_log(ctx): return [{**dict(r), "ts": D.local_ts(r["ts"])} for r in DB.execute("SELECT ts,username,action,detail FROM audit ORDER BY id DESC LIMIT 200")]

# ---------------- supervision (approvals) ----------------
@route("GET", "/api/approvals", "any")
def appr_list(ctx):
    st = q1(ctx["q"], "status") or None
    mine = q1(ctx["q"], "mine") == "1" or not auth.can(ctx["user"], "approve")
    return AP.listing(DB, st, U(ctx) if mine else None)
@route("GET", "/api/approvals/count", "any")
def appr_count(ctx):
    return {"waiting": AP.count(DB) if auth.can(ctx["user"], "approve") else len(AP.listing(DB, "pending", U(ctx))), "required": AP.required(DB)}
@route("GET", "/api/approvals/(\\d+)", "any")
def appr_one(ctx):
    p = AP.get(DB, int(ctx["m"].group(1)))
    if p["created_by"] != U(ctx) and not auth.can(ctx["user"], "approve"): raise ErpError("Not allowed")
    return {**AP.public(p), "body": json.loads(p["body"] or "{}"), "preview": p["preview"]}
@route("POST", "/api/approvals/(\\d+)/approve", "approve")
def appr_ok(ctx):
    pid = int(ctx["m"].group(1)); p = AP.get(DB, pid)
    if p["status"] != "pending": raise ErpError(f"{p['number']} is already {p['status']}")
    if p["created_by"] == U(ctx) and ctx["user"]["role"] not in ("owner", "admin"): raise ErpError("Someone else must approve your own entry")
    fn, m = _find(p["method"], p["path"])
    mk = DB.execute("SELECT username, role, full_name FROM user WHERE username=?", (p["created_by"],)).fetchone()
    maker = dict(mk) if mk else {"username": p["created_by"], "role": "staff", "full_name": ""}
    c2 = {"m": m, "q": parse_qs(p["query"] or ""), "body": json.loads(p["body"] or "{}"), "raw": b"", "headers": {}, "user": maker, "tok": None, "approving": True}
    before = DB.execute("SELECT COALESCE(MAX(id),0) FROM journal").fetchone()[0]
    try:
        res = fn(c2)
    except ErpError as e:
        DB.rollback(); DB.execute("UPDATE pending SET last_error=? WHERE id=?", (str(e), pid)); DB.commit()
        raise ErpError(f"{p['number']} could not be posted: {e}")
    _r = getattr(DB, "_site_r", 0)                      # v14a: only this computer's new vouchers (not ones the shop server sent meanwhile)
    DB.execute("UPDATE journal SET approved_by=? WHERE id>?" + (" AND id %% %d = %d" % (D.ID_MOD, _r) if _r else ""), (U(ctx), before))
    AP.mark(DB, pid, "approved", U(ctx), ctx["body"].get("note", ""), res)
    return {"ok": True, "number": p["number"], "result": res}
@route("POST", "/api/approvals/(\\d+)/reject", "approve")
def appr_no(ctx):
    pid = int(ctx["m"].group(1)); p = AP.get(DB, pid)
    if p["status"] != "pending": raise ErpError(f"{p['number']} is already {p['status']}")
    if not (ctx["body"].get("note") or "").strip(): raise ErpError("Write why it is rejected, so the maker can fix it")
    AP.mark(DB, pid, "rejected", U(ctx), ctx["body"].get("note")); return {"ok": True}
@route("POST", "/api/approvals/(\\d+)/cancel", "any")
def appr_cancel(ctx):
    pid = int(ctx["m"].group(1)); p = AP.get(DB, pid)
    if p["created_by"] != U(ctx): raise ErpError("Only the maker can take back an entry")
    if p["status"] != "pending": raise ErpError(f"{p['number']} is already {p['status']}")
    AP.mark(DB, pid, "cancelled", U(ctx), "taken back by the maker"); return {"ok": True}

# ---------------- GRN, rates, barcodes ----------------
@route("GET", "/api/grns", "view")
def grns(ctx): return I.list_grns(DB, q1(ctx["q"], "status"), q1(ctx["q"], "party_id"))
@route("GET", "/api/grns/(\\d+)", "view")
def grn1(ctx): return I.get_grn(DB, int(ctx["m"].group(1)))
@route("POST", "/api/grns", "grn", approve=True, label="GRN (goods received)")
def grn_new(ctx):
    b = ctx["body"]; need(b, "date", "party_id", "godown_id")
    return I.create_grn(DB, U(ctx), b["date"], b["party_id"], b["godown_id"], b.get("lines", []), b.get("vehicle", ""), b.get("driver", ""), b.get("bilty", ""), b.get("note", ""), b.get("contract_id") or None)
@route("POST", "/api/grns/(\\d+)/cancel", "grn", approve=True, label="Cancel GRN")
def grn_cancel(ctx): I.cancel_grn(DB, U(ctx), int(ctx["m"].group(1))); return {"ok": True}
@route("GET", "/api/rates/history", "view")
def rates_hist(ctx): return I.price_history(DB, q1(ctx["q"], "item_id"))
@route("POST", "/api/rates", "rates", approve=True, label=lambda c: f"Rate list: {len(c['body'].get('changes') or [])} prices")
def rates_set(ctx): return I.set_rates(DB, U(ctx), ctx["body"].get("changes") or [], ctx["body"].get("note", ""))
@route("POST", "/api/items/(\\d+)/barcode", "barcode")
def item_bar(ctx): I.update_item(DB, U(ctx), int(ctx["m"].group(1)), barcode=ctx["body"].get("barcode") or ""); return {"ok": True}
@route("POST", "/api/items/barcodes/auto", "barcode")
def item_bar_auto(ctx): return I.auto_barcodes(DB, U(ctx))
@route("GET", "/print/rates", "any")
def prt_rates(ctx):
    if not (auth.can(ctx["user"], "view") or auth.can(ctx["user"], "pos")): raise ErpError("Not allowed")
    ctx["ctype"] = "text/html; charset=utf-8"; return printing.rate_list(DB, q1(ctx["q"], "category"), q1(ctx["q"], "print") == "1")
@route("GET", "/print/grn/(\\d+)", "view")
def prt_grn(ctx):
    ctx["ctype"] = "text/html; charset=utf-8"; return printing.grn(DB, int(ctx["m"].group(1)), q1(ctx["q"], "print") == "1")

# ---------------- smart audit, users ----------------
@route("GET", "/api/smart-audit", "audit")
def smart_audit(ctx): return SA.run(DB, q1(ctx["q"], "from", today()[:8] + "01"), q1(ctx["q"], "to", today()))
@route("GET", "/api/roles", "any")
def roles(ctx): return [{"role": r, "text": auth.ROLE_TEXT[r], "perms": sorted(auth.ROLES[r])} for r in auth.ROLE_ORDER]
@route("POST", "/api/users/([^/]+)/role", "users")
def user_role(ctx): auth.set_role(DB, U(ctx), unquote(ctx["m"].group(1)), ctx["body"].get("role")); return {"ok": True}
@route("POST", "/api/users/standard", "users")
def user_std(ctx): return auth.create_standard(DB, U(ctx))
@route("GET", "/api/users/standard", "users")
def user_std_list(ctx):          # v12p: which standard users are not made yet (shown before the button is pressed)
    return [{"username": n, "role": r} for n, r, f in auth.STANDARD if not DB.execute("SELECT 1 FROM user WHERE username=?", (n,)).fetchone()]

# --- v7 Classic screens ---
from erp import cfm_api as _cfm
_cfm.install(globals())
# --- v8 counters ---
try:
    from erp import counters as _ctr
    _ctr.install(globals())
except Exception as _ctr_err:  # the ERP keeps working even if the new part has a problem
    sys.stderr.write("v8 counters not loaded: %r\n" % (_ctr_err,))
try:
    from erp import ext11 as _x11
    _x11.install(globals())
except Exception:
    import traceback as _tb11
    sys.stderr.write('v11 not loaded: ' + _tb11.format_exc())
try:
    from erp import ext12 as _x12
    _x12.install(globals())
except Exception:
    import traceback as _tb12
    sys.stderr.write('v11c POS not loaded: ' + _tb12.format_exc())
try:
    from erp import speed as _spd
    _spd.install(globals())
except Exception:
    import traceback as _tb13
    sys.stderr.write('v11d speed not loaded: ' + _tb13.format_exc())
try:                                                     # v12: login page, forgot password, log out of all devices
    from erp import pwreset as _pwr
    _pwr.install(globals())
except Exception:
    import traceback as _tb14
    sys.stderr.write('v12 login not loaded: ' + _tb14.format_exc())
_JG = None
try:                                                     # v12c: code protection (login page first, scripts only after log in)
    from erp import jsguard as _JG
    _JG.install(globals())
except Exception:
    _JG = None
    import traceback as _tb15
    sys.stderr.write('v12c code protection not loaded: ' + _tb15.format_exc())
try:                                                     # v12e: user security on the dashboard (lock / unlock / sign out / emergency lock)
    from erp import usersec as _usec
    _usec.install(globals())
except Exception:
    import traceback as _tb16
    sys.stderr.write('v12e user security not loaded: ' + _tb16.format_exc())
try:                                                     # v12f: user working time (open / working / idle minutes, entries)
    from erp import presence as _pres
    _pres.install(globals())
except Exception:
    import traceback as _tb17
    sys.stderr.write('v12f working time not loaded: ' + _tb17.format_exc())
try:                                                     # v12g: my work (pending work of each user, menu numbers) and notifications
    from erp import mywork as _work
    _work.install(globals())
except Exception:
    import traceback as _tb18
    sys.stderr.write('v12g my work not loaded: ' + _tb18.format_exc())
try:                                                     # v12h: customer rating, credit days of each item on a sale bill
    from erp import custrate as _crate
    _crate.install(globals())
except Exception:
    import traceback as _tb19
    sys.stderr.write('v12h customer rating not loaded: ' + _tb19.format_exc())
try:                                                     # v12j: auto order sheet and expiry dates of stock
    from erp import stockplan as _splan
    _splan.install(globals())
except Exception:
    import traceback as _tb20
    sys.stderr.write('v12j order sheet / expiry not loaded: ' + _tb20.format_exc())
try:                                                     # v12l: vendor gatepass number (purchase, mill trip), vehicle number on returns
    from erp import gatepass as _gpass
    _gpass.install(globals())
except Exception:
    import traceback as _tb21
    sys.stderr.write('v12l gatepass not loaded: ' + _tb21.format_exc())
try:                                                     # v12m: oil in tanks (kg), tins / gallons with parties, oil fare
    from erp import oil as _oil
    _oil.install(globals())
except Exception:
    import traceback as _tb22
    sys.stderr.write('v12m oil not loaded: ' + _tb22.format_exc())
try:                                                     # v12o: payroll - monthly staff salary, advance, daily wages (mazdoori)
    from erp import payroll as _payroll
    _payroll.install(globals())
except Exception:
    import traceback as _tb23
    sys.stderr.write('v12o payroll not loaded: ' + _tb23.format_exc())
try:                                                     # v12q: stock count - daily count list for the store manager, checking, leakage report
    from erp import stockcount as _scount
    _scount.install(globals())
except Exception:
    import traceback as _tb24
    sys.stderr.write('v12q stock count not loaded: ' + _tb24.format_exc())
_BD = None
try:                                                     # v12r: no back date (entries saved today, the typed date kept as the bill date)
    from erp import backdate as _BD
    _BD.install(globals())
except Exception:
    _BD = None
    import traceback as _tb25
    sys.stderr.write('v12r back date not loaded: ' + _tb25.format_exc())
try:                                                     # v12u: sale orders, delivery chalans for loading, loading by the godown keeper
    from erp import orders as _sord
    _sord.install(globals())
except Exception:
    import traceback as _tb26
    sys.stderr.write('v12u sale orders not loaded: ' + _tb26.format_exc())
try:                                                     # v12w: two-step approval (accountant checks first, owner approves)
    from erp import twostep as _two
    _two.install(globals())
except Exception:
    import traceback as _tb27
    sys.stderr.write('v12w two-step approval not loaded: ' + _tb27.format_exc())
try:                                                     # v12w: barcode change (new barcode from the company, old one keeps working)
    from erp import barcodes as _bcs
    _bcs.install(globals())
except Exception:
    import traceback as _tb28
    sys.stderr.write('v12w barcode change not loaded: ' + _tb28.format_exc())
try:                                                     # v12w: the godown incharge receives the goods (purchase bill made from it)
    from erp import receive as _recv
    _recv.install(globals())
except Exception:
    import traceback as _tb29
    sys.stderr.write('v12w receiving not loaded: ' + _tb29.format_exc())
try:                                                     # v12x: the admin can delete a user (history stays)
    from erp import userdel as _udel
    _udel.install(globals())
except Exception:
    import traceback as _tb30
    sys.stderr.write('v12x user delete not loaded: ' + _tb30.format_exc())
try:                                                     # v12y: several roles for one user; the final approval is its own role
    from erp import roles as _roles
    _roles.install(globals())
except Exception:
    import traceback as _tb31
    sys.stderr.write('v12y roles not loaded: ' + _tb31.format_exc())
try:                                                     # v13b: lists stay up to date without a refresh; drafts of half-made entries
    from erp import live as _live
    _live.install(globals())
except Exception:
    import traceback as _tb33
    sys.stderr.write('v13b live lists not loaded: ' + _tb33.format_exc())
try:                                                     # v13b: Update Product Price after a purchase bill (no price changes by itself)
    from erp import prices as _prices
    _prices.install(globals())
except Exception:
    import traceback as _tb34
    sys.stderr.write('v13b update product price not loaded: ' + _tb34.format_exc())
try:                                                     # v13b: purchase / sale return made from the bill number
    from erp import retbill as _retbill
    _retbill.install(globals())
except Exception:
    import traceback as _tb35
    sys.stderr.write('v13b return from bill not loaded: ' + _tb35.format_exc())
try:                                                     # v13j: freight paid to the driver for a delivered-rate purchase (on the vendor's account)
    from erp import drvfare as _drv
    _drv.install(globals())
except Exception:
    import traceback as _tb36
    sys.stderr.write('v13j driver freight not loaded: ' + _tb36.format_exc())
try:                                                     # v13b: every user sees and can use only his own work (keep this last)
    from erp import scope as _scope
    _scope.install(globals())
except Exception:
    import traceback as _tb32
    sys.stderr.write('v13b job scope not loaded: ' + _tb32.format_exc())
try:                                                     # v14a: shop server + online site, one set of books (after all tables are made)
    from erp import sync as _sync
    _sync.install(globals())
except Exception:
    import traceback as _tb40
    sys.stderr.write('v14a shop server sync not loaded: ' + _tb40.format_exc())
try:                                                     # v14b: clear every entry after testing (owner / admin, backup kept on the server)
    from erp import clearbooks as _clr
    _clr.install(globals())
except Exception:
    import traceback as _tb41
    sys.stderr.write('v14b clear entries not loaded: ' + _tb41.format_exc())
try:                                                     # v14c: opening stock and opening balances for items / parties already in the list
    from erp import opening as _opn
    _opn.install(globals())
except Exception:
    import traceback as _tb42
    sys.stderr.write('v14c opening figures not loaded: ' + _tb42.format_exc())
try:                                                     # v14e: opening count by scanning (counts add up, unknown barcodes go on their item)
    from erp import opscan as _ops
    _ops.install(globals())
except Exception:
    import traceback as _tb43
    sys.stderr.write('v14e opening scan not loaded: ' + _tb43.format_exc())
try:                                                     # v14g: POS cashier finds items by barcode only (owner / manager can still search by name)
    from erp import posbc as _pbc
    _pbc.install(globals())
except Exception:
    import traceback as _tb44
    sys.stderr.write('v14g pos barcode-only not loaded: ' + _tb44.format_exc())
try:                                                     # v14l: Stock TP analysis (stock, purchase / TP / retail / wholesale, values, profit; Excel out and in)
    from erp import stocktp as _stp
    _stp.install(globals())
except Exception:
    import traceback as _tb45
    sys.stderr.write('v14l stock tp analysis not loaded: ' + _tb45.format_exc())
try:                                                     # v15a: the mobile app (order booking, recovery, loading / unloading, owner)
    from erp import mobile as _mob
    _mob.install(globals())
except Exception:
    import traceback as _tb46
    sys.stderr.write('v15a mobile app not loaded: ' + _tb46.format_exc())
try:                                                     # v15h: Item Barcode Printing - weight packets of a KG item (500 GM label = 0.5 KG)
    from erp import packs as _packs
    _packs.install(globals())
except Exception:
    import traceback as _tb47
    sys.stderr.write('v15h item barcode printing not loaded: ' + _tb47.format_exc())
try:                                                     # v15i: while the stock audit runs, the counters sell only counted items
    from erp import auditlock as _alock
    _alock.install(globals())
except Exception:
    import traceback as _tb48
    sys.stderr.write('v15i audit lock not loaded: ' + _tb48.format_exc())
try:                                                     # v15j: the counter may change a rate (not below the purchase price); slip fits the paper
    from erp import posrate as _prate
    _prate.install(globals())
except Exception:
    import traceback as _tb49
    sys.stderr.write('v15j counter rates not loaded: ' + _tb49.format_exc())
try:                                                     # v15l: delete a counter bill / return from My bills (with a reason)
    from erp import posdel as _pdel
    _pdel.install(globals())
except Exception:
    import traceback as _tb50
    sys.stderr.write('v15l counter bill delete not loaded: ' + _tb50.format_exc())
try:                                                     # v15m: cash short at the counter closing goes to that user's staff account
    from erp import cashshort as _cshort
    _cshort.install(globals())
except Exception:
    import traceback as _tb51
    sys.stderr.write('v15m counter short not loaded: ' + _tb51.format_exc())
try:                                                     # v15n: F7 payment window (cash + card + bank in one bill), sale price typed at the counter
    from erp import posf7 as _pf7
    _pf7.install(globals())
except Exception:
    import traceback as _tb52
    sys.stderr.write('v15n counter payment not loaded: ' + _tb52.format_exc())
try:                                                     # v15o: daily sheet - the whole day's work on one page (for the accountant)
    from erp import daysheet as _dsh
    _dsh.install(globals())
except Exception:
    import traceback as _tb53
    sys.stderr.write('v15o daily sheet not loaded: ' + _tb53.format_exc())
try:                                                     # v15w: counter profit item by item; summary profit without the sale that has no cost
    from erp import posprofit as _ppf
    _ppf.install(globals())
except Exception:
    import traceback as _tb54
    sys.stderr.write('v15w counter profit detail not loaded: ' + _tb54.format_exc())
try:                                                     # v15x: counter bills sold without stock at the purchase price (owner's OK 01-11-2026)
    from erp import recost as _rcs
    _rcs.install(globals())
except Exception:
    import traceback as _tb55
    sys.stderr.write('v15x recost not loaded: ' + _tb55.format_exc())
try:                                                     # v15y: mill trip with the customer's own vehicle; trips list with customers and totals
    from erp import tripown as _tow
    _tow.install(globals())
except Exception:
    import traceback as _tb56
    sys.stderr.write('v15y trip own vehicle not loaded: ' + _tb56.format_exc())
try:                                                     # v16a: counter bills have their own serial (POS-S00001); sale lists show direct invoices
    from erp import posnum as _pnum
    _pnum.install(globals())
except Exception:
    import traceback as _tb57
    sys.stderr.write('v16a counter bill serial not loaded: ' + _tb57.format_exc())
try:                                                     # v17u: dashboard figures that add up (month from the books' start, kharcha apart, fast)
    from erp import dash2 as _dsh2
    _dsh2.install(globals())
except Exception:
    import traceback as _tb58
    sys.stderr.write('v17u dashboard not loaded: ' + _tb58.format_exc())

try:                                                     # v17qb: Supervision shows every waiting entry in full, with warnings; admin edits a waiting entry or a posted voucher
    from erp import apdetail as _apd
    _apd.install(globals())
except Exception:
    import traceback as _tb59
    sys.stderr.write('v17qb approval detail not loaded: ' + _tb59.format_exc())

try: # v17lb: search box shows each item's live stock and last purchase rate (even when the stock is zero)
    from erp import lastbuy as _lbuy
    _lbuy.install(globals())
except Exception:
    import traceback as _tb60
    sys.stderr.write('v17lb last purchase in search not loaded: ' + _tb60.format_exc())

try:                                                     # v18a: the ERP bot - app notifications / WhatsApp / Telegram, audit and reports all day
    from erp import auditbot as _abot
    _abot.install(globals())
except Exception:
    import traceback as _tb61
    sys.stderr.write('v18a bot not loaded: ' + _tb61.format_exc())

try:                                                     # v18b: mill trip freight to parties goes into the sale cost, not Freight expense
    from erp import tripfrt as _tfrt
    _tfrt.install(globals())
except Exception:
    import traceback as _tb62
    sys.stderr.write('v18b trip freight not loaded: ' + _tb62.format_exc())

try:                                                     # languages: the screens in the user's language (English is the base)
    from erp import i18n as _i18n
    _i18n.install(globals())
except Exception:
    import traceback as _tb63
    sys.stderr.write('i18n not loaded: ' + _tb63.format_exc())

try:                                                     # industry editions: gas station (tanks, pumps, shifts, wet stock)
    from erp import fuel as _fuel
    _fuel.install(globals())
except Exception:
    import traceback as _tb64
    sys.stderr.write('fuel module not loaded: ' + _tb64.format_exc())

try:                                                     # industry editions: distribution (routes, route sheets, van sales)
    from erp import dist as _dist
    _dist.install(globals())
except Exception:
    import traceback as _tb65
    sys.stderr.write('distribution module not loaded: ' + _tb65.format_exc())

try:                                                     # industry editions: multi-store and franchise fees
    from erp import stores as _stores
    _stores.install(globals())
except Exception:
    import traceback as _tb66
    sys.stderr.write('stores module not loaded: ' + _tb66.format_exc())

try:                                                     # industry editions: convenience store (ID checks, promotions, loyalty)
    from erp import cstore as _cstore
    _cstore.install(globals())
except Exception:
    import traceback as _tb67
    sys.stderr.write('convenience store module not loaded: ' + _tb67.format_exc())

try:                                                     # public demo (KARVAAN_DEMO=1): login hint, demo note, account and lock writes off. Keep it last.
    from erp import demo as _demo
    _demo.install(globals())
except Exception:
    import traceback as _tb68
    sys.stderr.write('demo mode not loaded: ' + _tb68.format_exc())

def _bad_input(e):
    """v12j: a clear message when the error only means a wrong value was typed or sent (not a fault in the program)."""
    import re as _re
    t = str(e)
    if isinstance(e, TypeError) and "NoneType" in t and ("int()" in t or "float()" in t):
        return "Something needed is missing (empty). Choose it from the list and try again."
    if not isinstance(e, (ValueError, OverflowError)):
        return ""
    m = _re.search(r"invalid literal for int\(\) with base 10: '([^']*)'", t) or _re.search(r"could not convert string to float: '([^']*)'", t)
    if m:
        v = m.group(1)[:40]
        return ('"%s" is not a number. Choose it from the list, or type digits only.' % v) if v.strip() else "A number is missing. Choose it from the list."
    if isinstance(e, OverflowError) or "cannot convert float" in t:
        return "That number is too big. Type a normal number."
    if "isoformat" in t or "does not match format" in t or "out of range for month" in t or "month must be in" in t:
        return "That is not a date. Use the date box."
    return ""


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def out(self, code, body, ctype="application/json", extra=None):
        if not isinstance(body, bytes): body = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def handle_any(self, method):
        u = urlparse(self.path); path = u.path.rstrip("/") or "/"
        if method == "GET" and path == "/":
            if _JG:
                try: return self.out(200, _JG.page(self.headers), "text/html; charset=utf-8", {"Cache-Control": "no-store"})
                except Exception as e: sys.stderr.write("v12c page failed %r\n" % (e,))
            return self.out(200, open(os.path.join(HERE, "static", "app.html"), "rb").read(), "text/html; charset=utf-8")
        if _JG and method == "GET" and path.startswith("/ui/") and not _JG.ui_open(path, self.headers):
            return self.out(401, {"error": "Please log in"})
        m_t = re.match(r"^/api/template/(parties|opening|items)\.csv$", path)
        if m_t:
            return self.out(200, TEMPLATES[m_t.group(1)].encode(), "text/csv", {"Content-Disposition": f'attachment; filename="{m_t.group(1)}_template.csv"'})
        n = int(self.headers.get("Content-Length") or 0); raw = self.rfile.read(n) if n else b""
        body = {}
        if raw and "json" in (self.headers.get("Content-Type") or ""):
            try: body = json.loads(raw)
            except Exception: return self.out(400, {"error": "Bad request"})
        ck = SimpleCookie(self.headers.get("Cookie") or ""); tok = ck["sid"].value if "sid" in ck else None
        with LOCK:
            try:
                if path == "/api/backup" and method == "GET":
                    user = auth.user_from_token(DB, tok)
                    if not auth.can(user, "backup"): return self.out(403, {"error": "Not allowed"})
                    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db"); tmp.close()
                    dst = sqlite3.connect(tmp.name); DB.backup(dst); dst.close()
                    data = open(tmp.name, "rb").read(); os.unlink(tmp.name)
                    return self.out(200, data, "application/octet-stream", {"Content-Disposition": f'attachment; filename="erp_backup_{today()}.db"'})
                for mt, rx, perm, fn, appr, lab in ROUTES:
                    m = rx.match(path)
                    if mt == method and m:
                        user = auth.user_from_token(DB, tok)
                        if perm and not user: return self.out(401, {"error": "Please log in"})
                        if perm and perm != "any" and not auth.can(user, perm): return self.out(403, {"error": "You do not have permission for this"})
                        ctx = {"m": m, "q": parse_qs(u.query), "body": body, "raw": raw, "headers": self.headers, "user": user, "tok": tok}
                        if _BD and method == "POST": _BD.fix(ctx, method, path)      # v12r: no back date - saved today, the typed date kept as the bill date
                        res = _queue(ctx, fn, lab, method, path, u.query) if _needs_approval(ctx, appr) else fn(ctx)
                        if _BD and ctx.get("_late"): _BD.record(ctx, path, lab, res)
                        extra = {}
                        if "cookie" in ctx:
                            extra["Set-Cookie"] = f"sid={ctx['cookie']}; Path=/; HttpOnly; SameSite=Strict" + ("; Max-Age=43200" if ctx["cookie"] else "; Max-Age=0") + ("; Secure" if os.environ.get("ERP_SECURE_COOKIE") == "1" else "")
                        if isinstance(res, bytes):
                            if _JG and path.startswith("/ui/"): res = _JG.ui_body(path, res); extra["Cache-Control"] = "private, max-age=604800"
                            return self.out(200, res, ctx.get("ctype", "application/octet-stream"), extra)
                        return self.out(200, res, extra=extra)
                return self.out(404, {"error": "Not found"})
            except ErpError as e:
                DB.rollback(); return self.out(400, {"error": str(e)})
            except KeyError:
                return self.out(404, {"error": "Not found"})
            except Exception as e:
                DB.rollback()
                bad = _bad_input(e)                      # v12j: text typed where a number or a date is needed: say so, do not crash
                if bad: sys.stderr.write("BAD INPUT %r on %s\n" % (e, path)); return self.out(400, {"error": bad})
                sys.stderr.write("ERROR %r\n" % (e,)); return self.out(500, {"error": "Something went wrong. The details are in the server log."})
    do_GET = lambda s: s.handle_any("GET")
    do_POST = lambda s: s.handle_any("POST")

if __name__ == "__main__":
    pw = auth.ensure_admin(DB)
    port = int(os.environ.get("PORT", "8000"))
    try:
        srv = ThreadingHTTPServer((os.environ.get("HOST", "0.0.0.0"), port), H)   # HOST=127.0.0.1: only this computer (behind a web server)
    except OSError:
        print(f"\nThe ERP is already running (port {port} is in use). Open http://localhost:{port} in the browser.")
        sys.exit(3)
    import socket
    try:
        s_ = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s_.connect(("8.8.8.8", 80)); ip = s_.getsockname()[0]; s_.close()
    except OSError:
        ip = "this-computer-ip"
    print("\n==============================================================")
    print(f" Shop ERP is running. Keep this window open.")
    print(f" On this computer open:            http://localhost:{port}")
    print(f" On other laptops / phones (wifi): http://{ip}:{port}")
    print(f" ERP time now: {_pkt.describe()}")
    if pw: print(f"\n FIRST RUN. Login: admin    Password: {pw}\n Write it down now, then change it in Tools > Users.")
    try:                                                 # v14a
        if getattr(DB, "_site_tag", "") == "S":
            _u = DB.execute("SELECT v FROM sync_local WHERE k='url'").fetchone()
            print(f"\n SHOP SERVER: entries made here go to {_u[0] if _u else 'the online site'} by themselves")
            print(" (and the online entries come here). No internet: keep working, they go across later.")
    except Exception:
        pass
    print("==============================================================\n")
    srv.serve_forever()
