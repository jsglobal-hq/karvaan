import pytest
from erp.db import connect, ErpError
from erp import acct, reports as R, auth, importer

def fresh():
    db = connect()
    a = acct.create_party(db, "t", "Ali Traders", "customer", credit_days=15, credit_limit=500000)
    s = acct.create_party(db, "t", "City Flour Mills", "supplier", credit_days=7)
    return db, a, s

def test_unbalanced_entry_refused():
    db, a, s = fresh()
    with pytest.raises(ErpError, match="not balanced"):
        acct.post(db, "t", "2026-10-01", "JV", "x", [{"account": "1100", "debit": 100}, {"account": "4100", "credit": 90}])

def test_group_and_inactive_and_bad_lines():
    db, a, s = fresh()
    with pytest.raises(ErpError): acct.post(db, "t", "2026-10-01", "JV", "x", [{"account": "1000", "debit": 5}, {"account": "4100", "credit": 5}])
    with pytest.raises(ErpError): acct.post(db, "t", "2026-10-01", "JV", "x", [{"account": "1100", "debit": 5, "credit": 5}, {"account": "4100", "credit": 0}])
    with pytest.raises(ErpError): acct.post(db, "t", "2026-10-01", "JV", "x", [{"account": "1100", "debit": 5}])
    with pytest.raises(ErpError): acct.post(db, "t", "bad-date", "JV", "x", [{"account": "1100", "debit": 5}, {"account": "4100", "credit": 5}])

def sale(db, party, date, amt, vno="SV"):
    return acct.post(db, "t", date, vno, "Sale", [{"party_id": party, "debit": amt}, {"account": "4100", "credit": amt}])

def test_ledger_running_balance_and_opening():
    db, a, s = fresh()
    sale(db, a, "2026-09-10", 1000); acct.receipt(db, "t", "2026-09-20", a, 400, "1100"); sale(db, a, "2026-10-05", 300)
    pa = db.execute("SELECT account_id FROM party WHERE id=?", (a,)).fetchone()[0]
    L = R.ledger(db, pa, "2026-10-01", "2026-10-31")
    assert L["opening"] == 600 and L["closing"] == 900 and L["rows"][0]["balance"] == 900

def test_trial_balance_balances_and_rolls_up_parties():
    db, a, s = fresh()
    sale(db, a, "2026-10-01", 5000); acct.receipt(db, "t", "2026-10-02", a, 2000, "1100")
    acct.expense(db, "t", "2026-10-03", "5400", 700, "1100")
    tb = R.trial_balance(db, "2026-10-31")
    assert tb["balanced"] and tb["total_debit"] == tb["total_credit"]
    names = [r["name"] for r in tb["rows"]]
    assert "Accounts Receivable (Customers)" in names and "Ali Traders" not in names
    assert "Ali Traders" in [r["name"] for r in R.trial_balance(db, "2026-10-31", True)["rows"]]

def test_profit_loss_and_balance_sheet():
    db, a, s = fresh()
    acct.opening_balance(db, "t", "2026-10-01", "1100", 10000, "Dr")
    sale(db, a, "2026-10-05", 5000)
    acct.post(db, "t", "2026-10-06", "JV", "cogs", [{"account": "5100", "debit": 3000}, {"account": "1410", "credit": 3000}])
    acct.expense(db, "t", "2026-10-07", "5200", 500, "1100")
    pl = R.profit_loss(db, "2026-10-01", "2026-10-31")
    assert pl["total_income"] == 5000 and pl["total_expenses"] == 3500 and pl["net_profit"] == 1500
    bs = R.balance_sheet(db, "2026-10-31")
    assert bs["balanced"]

def test_aging_fifo_and_buckets():
    db, a, s = fresh()
    sale(db, a, "2026-07-01", 1000)      # due 2026-07-16
    sale(db, a, "2026-09-20", 500)       # due 2026-10-05
    sale(db, a, "2026-10-20", 200)       # due 2026-11-04
    acct.receipt(db, "t", "2026-10-21", a, 1200, "1100")   # clears 1000 (oldest) + 200 of the 2nd
    ag = R.aging(db, "2026-10-31", "customer")
    r = ag["rows"][0]
    assert r["total"] == 500 and r["d1_30"] == 300 and r["not_due"] == 200 and r["d90_plus"] == 0
    assert ag["totals"]["total"] == 500

def test_aging_supplier_and_advance():
    db, a, s = fresh()
    acct.post(db, "t", "2026-10-01", "PI", "Purchase", [{"account": "1410", "debit": 800}, {"party_id": s, "credit": 800}])
    ag = R.aging(db, "2026-10-31", "supplier")
    assert ag["rows"][0]["total"] == 800 and ag["rows"][0]["d1_30"] == 800
    acct.opening_balance(db, "t", "2026-10-01", "1100", 5000, "Dr")
    acct.payment(db, "t", "2026-10-31", s, 1000, "1100")
    ag = R.aging(db, "2026-10-31", "supplier")
    assert ag["rows"][0]["advance"] == 200 and ag["rows"][0]["total"] == 0

def test_void_posts_reversal_not_delete():
    db, a, s = fresh()
    j = sale(db, a, "2026-10-01", 900)
    acct.void(db, "t", j)
    assert db.execute("SELECT COUNT(*) FROM journal").fetchone()[0] == 2
    assert R.trial_balance(db, "2026-10-31")["rows"] == []
    with pytest.raises(ErpError): acct.void(db, "t", j)

def test_lock_date():
    db, a, s = fresh()
    acct.set_lock_date(db, "t", "2026-09-30")
    with pytest.raises(ErpError, match="locked"): sale(db, a, "2026-09-30", 10)
    sale(db, a, "2026-10-01", 10)

def test_vouchers_reject_zero():
    db, a, s = fresh()
    with pytest.raises(ErpError): acct.receipt(db, "t", "2026-10-01", a, 0, "1100")
    with pytest.raises(ErpError): acct.payment(db, "t", "2026-10-01", a, -5, "1100")

def test_party_rules():
    db, a, s = fresh()
    with pytest.raises(ErpError): acct.create_party(db, "t", "ali traders", "customer")
    with pytest.raises(ErpError): acct.create_party(db, "t", "X", "alien")
    v = acct.create_party(db, "t", "JX 0595", "transporter")
    acct.post(db, "t", "2026-10-01", "JV", "freight", [{"account": "5200", "debit": 6000}, {"party_id": v, "credit": 6000}])
    assert R.aging(db, "2026-10-31", "transporter")["rows"][0]["total"] == 6000

def test_import_parties_all_or_nothing_and_openings():
    db = connect()
    csv_ok = b"name,kind,phone,city,credit_days,credit_limit,opening_balance,side\nAhmed,customer,0300,Karachi,15,100000,25000,Dr\nMill A,supplier,,,7,0,80000,\n"
    r = importer.import_parties(db, "t", "p.csv", csv_ok, "2026-10-01")
    assert r["ok"] and r["count"] == 2
    assert R.aging(db, "2026-10-31", "customer")["totals"]["total"] == 25000
    assert R.aging(db, "2026-10-31", "supplier")["totals"]["total"] == 80000       # default side Cr for supplier
    assert R.trial_balance(db, "2026-10-31")["balanced"]
    bad = b"name,kind,opening_balance\nNew One,customer,10\nAhmed,customer,5\nZed,alien,1\n"
    r = importer.import_parties(db, "t", "p.csv", bad, "2026-10-01")
    assert not r["ok"] and len(r["errors"]) == 2
    assert db.execute("SELECT COUNT(*) FROM party").fetchone()[0] == 2            # nothing from the bad file got in
    r = importer.import_opening(db, "t", "o.csv", b"account_code,balance,side\n1100,50000,Dr\n1410,200000,Dr\n3100,100000,Cr\n", "2026-10-01")
    assert r["ok"] and R.trial_balance(db, "2026-10-31")["balanced"]
    assert not importer.import_opening(db, "t", "o.csv", b"account_code,balance,side\n9999,1,Dr\n", "2026-10-01")["ok"]

def test_users_roles_sessions():
    db = connect()
    pw = auth.ensure_admin(db); assert pw and auth.ensure_admin(db) is None
    tok, u = auth.login(db, "admin", pw)
    assert auth.can(auth.user_from_token(db, tok), "users")
    auth.create_user(db, "admin", "ali", "secret1", "staff")
    t2, u2 = auth.login(db, "Ali", "secret1")
    assert auth.can(u2, "post") and not auth.can(u2, "reports") and not auth.can(u2, "users")
    with pytest.raises(ErpError): auth.login(db, "ali", "wrong")
    auth.set_active(db, "admin", "ali", False)
    assert auth.user_from_token(db, t2) is None
    with pytest.raises(ErpError): auth.set_active(db, "admin", "admin", False)
    with pytest.raises(ErpError): auth.create_user(db, "admin", "x", "123", "staff")

def test_dashboard_runs():
    db, a, s = fresh()
    acct.opening_balance(db, "t", "2026-10-01", "1100", 1000, "Dr"); sale(db, a, "2026-10-05", 5000)
    d = R.dashboard(db, "2026-10-21")
    assert d["cash"] == 1000 and d["receivable"] == 5000 and d["month_income"] == 5000

def test_cash_book_entry():
    db, a, s = fresh()
    acct.cash_entry(db, "t", "2026-10-01", "in", 50000, "1100", account_id=acct.account(db, "3100")["id"], narration="Capital")
    acct.cash_entry(db, "t", "2026-10-02", "in", 2000, "1100", party_id=a)
    acct.cash_entry(db, "t", "2026-10-02", "out", 700, "1100", account_id=acct.account(db, "5500")["id"], narration="Electricity bill")
    acct.cash_entry(db, "t", "2026-10-03", "out", 1000, "1100", party_id=s)
    cb = R.cashbook(db, "2026-10-01", "2026-10-31", "1100")
    assert cb["total_receipts"] == 52000 and cb["total_payments"] == 1700 and cb["closing"] == 50300 and len(cb["days"]) == 3
    with pytest.raises(ErpError): acct.cash_entry(db, "t", "2026-10-03", "out", 10, "1100", account_id=acct.account(db, "1100")["id"])
    with pytest.raises(ErpError): acct.cash_entry(db, "t", "2026-10-03", "out", 10, "1100")
    with pytest.raises(ErpError): acct.cash_entry(db, "t", "2026-10-03", "sideways", 10, "1100", party_id=a)
    assert R.trial_balance(db, "2026-10-31")["balanced"]

def test_login_lockout():
    db = connect(); auth.create_user(db, "t", "ali", "secret1", "staff")
    for _ in range(8):
        with pytest.raises(ErpError, match="Wrong"): auth.login(db, "ali", "bad")
    with pytest.raises(ErpError, match="Too many"): auth.login(db, "ali", "secret1")
