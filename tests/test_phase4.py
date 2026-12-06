import pytest
from erp.db import connect, ErpError, set_setting
from erp import acct, reports as R, inventory as I, bills as B


def base():
    db = connect()
    c = acct.create_party(db, "t", "Ali Traders", "customer", credit_days=15)
    s = acct.create_party(db, "t", "City Flour Mills", "supplier", credit_days=7)
    acct.opening_balance(db, "t", "2026-01-01", "1100", 100000, "Dr")
    return db, c, s


def sale(db, party, date, amt):
    return acct.post(db, "t", date, "SV", "Sale", [{"party_id": party, "debit": amt}, {"account": "4100", "credit": amt}])


def line_of(db, jid):
    return db.execute("SELECT id FROM journal_line WHERE journal_id=? AND (debit>0) AND account_id IN (SELECT account_id FROM party) ", (jid,)).fetchone()[0]


def test_receipt_settles_the_chosen_bill_not_the_oldest():
    db, c, s = base()
    j1 = sale(db, c, "2026-07-01", 1000); j2 = sale(db, c, "2026-09-20", 500); sale(db, c, "2026-10-20", 200)
    b2 = line_of(db, j2)
    acct.receipt(db, "t", "2026-10-21", c, 500, "1100", allocations=[{"bill_line_id": b2, "amount": 500}])
    r = R.aging(db, "2026-10-31", "customer")["rows"][0]
    assert r["total"] == 1200 and r["d90_plus"] == 1000 and r["not_due"] == 200 and r["d1_30"] == 0
    ob = B.open_bills(db, c, "2026-10-31")
    assert [b["open"] for b in ob["bills"]] == [1000, 200] and ob["total_open"] == 1200


def test_unmatched_part_goes_to_oldest_bill():
    db, c, s = base()
    j1 = sale(db, c, "2026-07-01", 1000); j2 = sale(db, c, "2026-09-20", 500)
    acct.receipt(db, "t", "2026-10-21", c, 700, "1100", allocations=[{"bill_line_id": line_of(db, j2), "amount": 500}])
    bills = R.aging_bills(db, "2026-10-31", c)["bills"]
    assert [(b["vno"], b["open"]) for b in bills] == [("SV-000001", 800)]


def test_allocation_rules():
    db, c, s = base()
    j1 = sale(db, c, "2026-07-01", 1000)
    with pytest.raises(ErpError, match="only 1,000.00 open"):
        acct.receipt(db, "t", "2026-10-21", c, 2000, "1100", allocations=[{"bill_line_id": line_of(db, j1), "amount": 1500}])
    assert db.execute("SELECT COUNT(*) FROM journal WHERE vtype='RV'").fetchone()[0] == 0          # nothing saved
    with pytest.raises(ErpError, match="more than the payment"):
        acct.receipt(db, "t", "2026-10-21", c, 100, "1100", allocations=[{"bill_line_id": line_of(db, j1), "amount": 500}])
    with pytest.raises(ErpError, match="does not belong"):
        acct.receipt(db, "t", "2026-10-21", c, 100, "1100", allocations=[{"bill_line_id": 99999, "amount": 50}])
    with pytest.raises(ErpError, match="only for money received"):
        acct.receipt(db, "t", "2026-10-21", s, 100, "1100", allocations=[{"bill_line_id": line_of(db, j1), "amount": 50}])
    assert R.trial_balance(db, "2026-12-31")["balanced"]


def test_void_receipt_reopens_its_bill():
    db, c, s = base()
    j1 = sale(db, c, "2026-07-01", 1000); j2 = sale(db, c, "2026-09-20", 500)
    rv = acct.receipt(db, "t", "2026-10-21", c, 500, "1100", allocations=[{"bill_line_id": line_of(db, j2), "amount": 500}])
    acct.void(db, "t", rv)
    bills = R.aging_bills(db, "2026-10-31", c)["bills"]
    assert [b["open"] for b in bills] == [1000, 500]


def test_supplier_payment_by_bill():
    db, c, s = base()
    j1 = acct.post(db, "t", "2026-08-01", "PI", "P1", [{"account": "1410", "debit": 3000}, {"party_id": s, "credit": 3000}])
    j2 = acct.post(db, "t", "2026-10-01", "PI", "P2", [{"account": "1410", "debit": 2000}, {"party_id": s, "credit": 2000}])
    l2 = db.execute("SELECT id FROM journal_line WHERE journal_id=? AND credit>0", (j2,)).fetchone()[0]
    acct.cash_entry(db, "t", "2026-10-05", "out", 2000, "1100", party_id=s, allocations=[{"bill_line_id": l2, "amount": 2000}])
    bills = R.aging_bills(db, "2026-10-31", s)["bills"]
    assert [(b["vno"], b["open"]) for b in bills] == [("PI-000001", 3000)]


def test_sale_return_matched_to_its_own_invoice():
    db, c, s = base()
    it = I.create_item(db, "t", "Atta", "", "bag", 50, 8000)
    I.create_invoice(db, "t", "PI", "2026-07-01", 1, [{"item_id": it, "qty": 100, "rate": 7000}], party_id=s)
    a = I.create_invoice(db, "t", "SI", "2026-07-02", 1, [{"item_id": it, "qty": 10, "rate": 8000}], party_id=c)
    b = I.create_invoice(db, "t", "SI", "2026-10-02", 1, [{"item_id": it, "qty": 5, "rate": 8000}], party_id=c)
    I.create_invoice(db, "t", "SR", "2026-10-03", 1, [{"item_id": it, "qty": 2, "rate": 8000}], party_id=c, ref_invoice_id=b["id"])
    bills = {x["invoice"]: x["open"] for x in R.aging_bills(db, "2026-10-31", c)["bills"]}
    assert bills == {a["number"]: 80000, b["number"]: 24000}


def test_cash_in_hand_cannot_go_negative():
    db = connect()
    with pytest.raises(ErpError, match="Not enough cash"):
        acct.expense(db, "t", "2026-10-01", "5400", 500, "1100")
    acct.expense(db, "t", "2026-10-01", "5400", 500, "1210")             # bank overdraft is allowed
    acct.opening_balance(db, "t", "2026-10-01", "1100", 300, "Dr")
    with pytest.raises(ErpError, match="Cash in hand is 300.00"):
        acct.expense(db, "t", "2026-10-01", "5400", 301, "1100")
    acct.expense(db, "t", "2026-10-01", "5400", 300, "1100")
    set_setting(db, "allow_negative_cash", "1")
    acct.expense(db, "t", "2026-10-02", "5400", 50, "1100")
    assert R.dashboard(db, "2026-10-02")["cash"] == -50


def test_cash_book_particulars_show_party_or_walk_in():
    db, c, s = base()
    it = I.create_item(db, "t", "Atta", "", "bag", 50, 8000)
    I.create_invoice(db, "t", "PI", "2026-10-01", 1, [{"item_id": it, "qty": 10, "rate": 7000}], party_id=s, paid=1000)
    I.create_invoice(db, "t", "SI", "2026-10-02", 1, [{"item_id": it, "qty": 1, "rate": 8000}], party_id=c, paid=500)
    I.create_invoice(db, "t", "SI", "2026-10-02", 1, [{"item_id": it, "qty": 1, "rate": 8000}], paid=8000)
    cb = R.cashbook(db, "2026-10-01", "2026-10-31", "1100")
    assert [r["particulars"] for r in cb["rows"]] == ["City Flour Mills", "Ali Traders", "Walk-in customer (cash sale)"]


def test_grn_then_bill_with_price_difference():
    db, c, s = base()
    it = I.create_item(db, "t", "Atta", "Sultan", "bag", 50, 8000)
    I.create_invoice(db, "t", "PI", "2026-10-01", 1, [{"item_id": it, "qty": 10, "rate": 7000}], party_id=s)
    g = I.create_grn(db, "t", "2026-10-05", s, 1, [{"item_id": it, "bags": 100}], vehicle="JX 1")
    assert g["total"] == 700000 and I.on_hand(db, it) == 110000               # valued at the last purchase rate
    st = I.stock_summary(db); assert st["difference"] == 0
    assert R.aging(db, "2026-10-06", "supplier")["totals"]["total"] == 70000      # GRN is not owed to the supplier yet
    gl = I.get_grn(db, g["id"])["lines"][0]["line_id"]
    inv = I.create_invoice(db, "t", "PI", "2026-10-07", 1, [], grn_ids=[g["id"]], grn_rates={gl: 7100})
    assert inv["total"] == 710000 and I.on_hand(db, it) == 110000                 # stock not added twice
    assert I.get_grn(db, g["id"])["status"] == "billed"
    st = I.stock_summary(db); assert st["difference"] == 0 and st["total_value"] == 70000 + 710000
    l2250 = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN account a ON a.id=l.account_id WHERE a.code='2250'").fetchone()[0]
    assert l2250 == 0 and R.trial_balance(db, "2026-12-31")["balanced"]
    I.void_invoice(db, "t", inv["id"]); assert I.get_grn(db, g["id"])["status"] == "open"
    st = I.stock_summary(db); assert st["difference"] == 0 and st["total_value"] == 770000
    I.cancel_grn(db, "t", g["id"]); assert I.on_hand(db, it) == 10000 and R.trial_balance(db, "2026-12-31")["balanced"]


def test_rates_and_history_and_barcodes():
    db, c, s = base()
    a = I.create_item(db, "t", "Atta", "Sultan", "bag", 10, 1600)
    b = I.create_item(db, "t", "Maida", "", "bag", 50, 8600, barcode="999")
    r = I.set_rates(db, "mgr", [{"item_id": a, "sale_price": 1650}, {"item_id": b, "sale_price": 8600}], "daily")
    assert r["changed"] == 1 and I.price_history(db)[0]["old"] == 1600 and I.price_history(db)[0]["new"] == 1650
    with pytest.raises(ErpError): I.set_rates(db, "mgr", [{"item_id": a, "sale_price": 0}])
    assert I.auto_barcodes(db, "t")["count"] == 1
    assert db.execute("SELECT barcode FROM item WHERE id=?", (a,)).fetchone()[0].startswith("2000")


def test_dashboard_today_figures():
    db, c, s = base()
    it = I.create_item(db, "t", "Atta", "", "bag", 50, 8000)
    I.create_invoice(db, "t", "PI", "2026-10-01", 1, [{"item_id": it, "qty": 10, "rate": 7000}], party_id=s)
    I.create_invoice(db, "t", "SI", "2026-10-22", 1, [{"item_id": it, "qty": 2, "rate": 8000}], party_id=c)
    d = R.dashboard(db, "2026-10-22")
    assert d["today_sales"] == 16000 and d["today_profit"] == 2000 and d["stock_value"] == 56000


def test_smart_audit_finds_doubles_and_below_cost():
    from erp import smartaudit as SA
    db, c, s = base()
    it = I.create_item(db, "t", "Atta", "", "bag", 50, 8000)
    I.create_invoice(db, "t", "PI", "2026-10-01", 1, [{"item_id": it, "qty": 10, "rate": 7000}], party_id=s)
    I.create_invoice(db, "t", "SI", "2026-10-02", 1, [{"item_id": it, "qty": 1, "rate": 8000}], party_id=c)
    I.create_invoice(db, "t", "SI", "2026-10-03", 1, [{"item_id": it, "qty": 1, "rate": 8000}], party_id=c)
    I.create_invoice(db, "t", "SI", "2026-10-04", 1, [{"item_id": it, "qty": 1, "rate": 6000}], party_id=c)
    acct.receipt(db, "t", "2026-10-05", c, 5000, "1100"); acct.receipt(db, "t", "2026-10-05", c, 5000, "1100")
    acct.create_party(db, "t", "Ali Trader", "customer")
    f = SA.run(db, "2026-10-01", "2026-10-31")["findings"]
    checks = [x["check"] for x in f]
    assert "Possible double bill" in checks and "Possible double receipt / payment" in checks and "Sold below cost" in checks
    assert "Look-alike party names" in checks
