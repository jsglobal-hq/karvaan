import pytest
from erp.db import connect, ErpError, set_setting
from erp import acct, reports as R, inventory as I, pdc

def setup():
    db = connect()
    c = acct.create_party(db, "t", "Ali Traders", "customer", credit_days=15, credit_limit=0)
    c2 = acct.create_party(db, "t", "Naeemullah", "customer", credit_limit=100000)
    s = acct.create_party(db, "t", "City Flour Mills", "supplier")
    atta50 = I.create_item(db, "t", "Atta", "Sultan", "bag", 50, 8000)
    atta10 = I.create_item(db, "t", "Atta", "Sultan", "bag", 10, 1650)
    g1, g2 = 1, 2
    return db, c, c2, s, atta50, atta10, g1, g2

def reconcile(db):
    st = I.stock_summary(db)
    l1430 = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN account a ON a.id=l.account_id WHERE a.code='1430'").fetchone()[0]
    return st["difference"], l1430

def test_purchase_avg_cost_and_ledger():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "qty": 100, "rate": 7600}], party_id=s)
    acct.opening_balance(db, "t", "2026-10-01", "1100", 200000, "Dr")
    I.create_invoice(db, "t", "PI", "2026-10-02", g1, [{"item_id": a50, "qty": 100, "rate": 7800}], party_id=s, paid=100000)
    assert I.on_hand(db, a50) == 200000 and I.cost_of(db, a50, 1000) == 770000      # avg Rs 7,700
    ag = R.aging(db, "2026-10-10", "supplier")["rows"][0]
    assert ag["total"] == 1540000 - 100000
    assert R.trial_balance(db, "2026-10-31")["balanced"] and reconcile(db)[0] == 0

def test_sale_cogs_profit_and_oversell():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "qty": 100, "rate": 7600}], party_id=s)
    r = I.create_invoice(db, "t", "SI", "2026-10-03", g1, [{"item_id": a50, "qty": 40, "rate": 7700}], party_id=c)
    assert r["warnings"] == []
    pl = R.profit_loss(db, "2026-10-01", "2026-10-31")
    assert pl["total_income"] == 308000 and pl["net_profit"] == 4000
    set_setting(db, "si_allow_short", "0")                          # selling without stock is allowed by default; this shop turns it off
    with pytest.raises(ErpError, match="Not enough stock"):
        I.create_invoice(db, "t", "SI", "2026-10-03", g1, [{"item_id": a50, "qty": 61, "rate": 7700}], party_id=c)
    with pytest.raises(ErpError, match="Not enough stock"):            # stock is in godown 1, not 2
        I.create_invoice(db, "t", "SI", "2026-10-03", g2, [{"item_id": a50, "qty": 1, "rate": 7700}], party_id=c)
    w = I.create_invoice(db, "t", "SI", "2026-10-03", g1, [{"item_id": a50, "qty": 1, "rate": 7000}], party_id=c)["warnings"]
    assert w and "below cost" in w[0]
    assert reconcile(db)[0] == 0

def test_walk_in_cash_sale_and_discount():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a10, "qty": 100, "rate": 1520}, {"item_id": a50, "qty": 10, "rate": 7600}], party_id=s, discount=1000)
    assert reconcile(db)[0] == 0                                         # discount spread into stock cost
    with pytest.raises(ErpError, match="walk-in"):
        I.create_invoice(db, "t", "SI", "2026-10-02", g1, [{"item_id": a10, "qty": 2, "rate": 1650}], paid=0)
    I.create_invoice(db, "t", "SI", "2026-10-02", g1, [{"item_id": a10, "qty": 2, "rate": 1650}], paid=3300)
    assert R.dashboard(db, "2026-10-02")["cash"] == 3300

def test_credit_limit():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "qty": 100, "rate": 7600}], party_id=s)
    with pytest.raises(ErpError, match="Credit limit"):
        I.create_invoice(db, "t", "SI", "2026-10-03", g1, [{"item_id": a50, "qty": 20, "rate": 7700}], party_id=c2)
    I.create_invoice(db, "t", "SI", "2026-10-03", g1, [{"item_id": a50, "qty": 20, "rate": 7700}], party_id=c2, paid=60000)   # part paid keeps it under
    I.create_invoice(db, "t", "SI", "2026-10-03", g1, [{"item_id": a50, "qty": 20, "rate": 7700}], party_id=c2, override_limit=True)

def test_bags_and_kg_quantities():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "bags": 10, "kg": 25, "rate": 7600}], party_id=s)
    assert I.on_hand(db, a50) == 10500                                   # 10 bags + 25 kg = 10.5 bags
    inv = I.get_invoice(db, 1); assert inv["lines"][0]["kg"] == 525 and inv["total"] == 79800
    loose = I.create_item(db, "t", "Sugar", "", "kg", 0, 150)
    with pytest.raises(ErpError, match="bag weight"):
        I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": loose, "kg": 5, "rate": 140}], party_id=s)

def test_sale_return_to_godown_by_kg_capped():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "qty": 100, "rate": 7600}], party_id=s)
    si = I.create_invoice(db, "t", "SI", "2026-10-03", g1, [{"item_id": a50, "qty": 40, "rate": 7700}], party_id=c)
    sr = I.create_invoice(db, "t", "SR", "2026-10-05", g2, [{"item_id": a50, "bags": 2, "kg": 25, "rate": 7700}], party_id=c, ref_invoice_id=si["id"])
    assert sr["total"] == 19250 and I.on_hand(db, a50, g2) == 2500
    assert R.aging(db, "2026-10-10", "customer")["rows"][0]["total"] == 308000 - 19250
    with pytest.raises(ErpError, match="more than was billed"):
        I.create_invoice(db, "t", "SR", "2026-10-05", g2, [{"item_id": a50, "qty": 38, "rate": 7700}], party_id=c, ref_invoice_id=si["id"])
    assert reconcile(db)[0] == 0 and R.trial_balance(db, "2026-10-31")["balanced"]

def test_purchase_return_with_variance():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    pi = I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "qty": 100, "rate": 7600}], party_id=s)
    I.create_invoice(db, "t", "PR", "2026-10-02", g1, [{"item_id": a50, "bags": 5, "rate": 7500}], party_id=s, ref_invoice_id=pi["id"])
    assert I.on_hand(db, a50) == 95000
    assert R.aging(db, "2026-10-05", "supplier")["rows"][0]["total"] == 760000 - 37500
    assert reconcile(db)[0] == 0 and R.trial_balance(db, "2026-10-31")["balanced"]
    pl = R.profit_loss(db, "2026-10-01", "2026-10-31"); assert pl["net_profit"] == -500    # returned below cost

def test_return_via_vendor_stock_unchanged():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "qty": 100, "rate": 7600}], party_id=s)
    si = I.create_invoice(db, "t", "SI", "2026-10-03", g1, [{"item_id": a50, "qty": 40, "rate": 7700}], party_id=c)
    before = I.on_hand(db, a50)
    r = I.return_via_vendor(db, "t", "2026-10-06", si["id"], s, g1, [{"item_id": a50, "bags": 4, "rate": 7700}], {a50: 7600})
    assert I.on_hand(db, a50) == before
    assert R.aging(db, "2026-10-10", "customer")["rows"][0]["total"] == 308000 - 30800
    assert R.aging(db, "2026-10-10", "supplier")["rows"][0]["total"] == 760000 - 30400
    assert reconcile(db)[0] == 0 and R.trial_balance(db, "2026-10-31")["balanced"]

def test_void_invoice_rules():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    pi = I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "qty": 10, "rate": 7600}], party_id=s)
    si = I.create_invoice(db, "t", "SI", "2026-10-03", g1, [{"item_id": a50, "qty": 6, "rate": 7700}], party_id=c)
    with pytest.raises(ErpError, match="already been sold"): I.void_invoice(db, "t", pi["id"])
    I.void_invoice(db, "t", si["id"]); assert I.on_hand(db, a50) == 10000
    I.void_invoice(db, "t", pi["id"]); assert I.on_hand(db, a50) == 0
    assert R.trial_balance(db, "2026-10-31")["rows"] == [] and reconcile(db)[0] == 0

def test_transfer_and_adjustment():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "qty": 100, "rate": 7600}], party_id=s)
    I.transfer(db, "t", "2026-10-02", g1, g2, [{"item_id": a50, "bags": 30}])
    assert I.on_hand(db, a50, g1) == 70000 and I.on_hand(db, a50, g2) == 30000
    with pytest.raises(ErpError): I.transfer(db, "t", "2026-10-02", g2, g2, [{"item_id": a50, "qty": 1}])
    I.adjust(db, "t", "2026-10-03", g2, [{"item_id": a50, "qty": -2}], "2 bags torn")
    assert R.profit_loss(db, "2026-10-01", "2026-10-31")["total_expenses"] == 15200
    assert reconcile(db)[0] == 0

def test_delivery_chalan_then_invoice_then_void():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "qty": 100, "rate": 7600}], party_id=s)
    ch = I.create_chalan(db, "t", "2026-10-02", c, g1, [{"item_id": a50, "bags": 40, "rate": 7700}], vehicle="JX 0595", driver="Gul")
    assert I.on_hand(db, a50) == 60000
    d, l1430 = reconcile(db); assert d == 0 and l1430 == 30400000               # cost held as goods delivered not invoiced
    assert R.profit_loss(db, "2026-10-01", "2026-10-31")["total_income"] == 0
    inv = I.create_invoice(db, "t", "SI", "2026-10-04", g1, [], chalan_ids=[ch["id"]])
    assert inv["total"] == 308000 and I.on_hand(db, a50) == 60000                # stock not moved twice
    assert reconcile(db) == (0, 0) and R.profit_loss(db, "2026-10-01", "2026-10-31")["net_profit"] == 4000
    with pytest.raises(ErpError): I.cancel_chalan(db, "t", ch["id"])
    I.void_invoice(db, "t", inv["id"]); assert I.get_chalan(db, ch["id"])["status"] == "open"
    I.cancel_chalan(db, "t", ch["id"]); assert I.on_hand(db, a50) == 100000 and reconcile(db) == (0, 0)

def test_contracts_fulfilment():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    pc = I.create_contract(db, "t", "PC", "2026-10-01", s, [{"item_id": a50, "bags": 200, "rate": 7600}], "2026-10-01", "2026-10-31", "Ex mill", "15 days")
    I.create_invoice(db, "t", "PI", "2026-10-02", g1, [{"item_id": a50, "qty": 120, "rate": 7600}], party_id=s, contract_id=pc["id"])
    k = I.get_contract(db, pc["id"]); assert k["lines"][0]["delivered"] == 120 and k["lines"][0]["pending"] == 80 and k["lines"][0]["pending_kg"] == 4000
    sc = I.create_contract(db, "t", "SC", "2026-10-01", c, [{"item_id": a50, "bags": 50, "rate": 7700}])
    ch = I.create_chalan(db, "t", "2026-10-03", c, g1, [{"item_id": a50, "bags": 30}], contract_id=sc["id"])
    assert I.get_chalan(db, ch["id"])["lines"][0]["rate"] == 7700                 # contract rate used on chalan
    I.create_invoice(db, "t", "SI", "2026-10-04", g1, [], chalan_ids=[ch["id"]])
    assert I.get_contract(db, sc["id"])["lines"][0]["delivered"] == 30            # chalan counted once, not again for its invoice
    w = I.create_invoice(db, "t", "SI", "2026-10-05", g1, [{"item_id": a50, "qty": 20, "rate": 7800}], party_id=c, contract_id=sc["id"])["warnings"]
    assert any("contract rate" in x for x in w) and I.get_contract(db, sc["id"])["fulfilled"]
    with pytest.raises(ErpError): I.create_invoice(db, "t", "SI", "2026-10-05", g1, [{"item_id": a50, "qty": 1, "rate": 7700}], party_id=c, contract_id=pc["id"])

def test_pdc_lifecycle_and_cashbook():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "qty": 10, "rate": 7600}], party_id=s)
    I.create_invoice(db, "t", "SI", "2026-10-02", g1, [{"item_id": a50, "qty": 5, "rate": 7700}], party_id=c)
    pdc.ensure(db)                                                  # the server does this at start
    p1 = pdc.create(db, "t", "received", c, "001122", "HBL", 20000, "2026-10-25", "2026-10-02")
    with pytest.raises(ErpError): pdc.create(db, "t", "received", c, "001122", "HBL", 1, "2026-10-26")
    assert R.aging(db, "2026-10-21", "customer")["rows"][0]["total"] == 38500      # memo only, no ledger effect yet
    assert pdc.summary(db, "2026-10-21")["due_week_received"] == 20000
    with pytest.raises(ErpError, match="before its date"): pdc.clear(db, "t", p1, "2026-10-20", "1210")
    pdc.deposit(db, "t", p1); pdc.clear(db, "t", p1, "2026-10-25", "1210")
    assert R.aging(db, "2026-10-26", "customer")["rows"][0]["total"] == 18500
    p2 = pdc.create(db, "t", "received", c, "001123", "HBL", 5000, "2026-10-28")
    pdc.bounce(db, "t", p2, "2026-10-29", 300, "1210")
    with pytest.raises(ErpError): pdc.clear(db, "t", p2, "2026-10-29", "1210")
    p3 = pdc.create(db, "t", "issued", s, "900001", "MCB", 76000, "2026-10-30", bank_account="1210")      # an issued check names our bank
    pdc.clear(db, "t", p3, "2026-10-30", "1210")
    cb = R.cashbook(db, "2026-10-01", "2026-10-31", "1210")
    assert cb["total_receipts"] == 20000 and cb["total_payments"] == 76300 and cb["closing"] == -56300
    assert len(cb["days"]) == 3 and cb["rows"][0]["particulars"] == "Ali Traders"
    allc = R.cashbook(db, "2026-10-01", "2026-10-31", "all"); assert allc["closing"] == -56300
    assert len(R.daybook(db, "2026-10-01", "2026-10-31", "JV")) == 1

def test_items_import_with_opening_stock():
    db = connect()
    data = b"name,brand,unit,weight_kg,sale_price,reorder_level,opening_qty,opening_cost,godown\nAtta,Sultan,bag,50,8000,20,100,7600,Main Store\nMaida,Sultan,bag,50,8650,10,0,0,\n"
    assert I.import_items(db, "t", "i.csv", data, "2026-10-01")["ok"]
    st = I.stock_summary(db); assert st["total_value"] == 760000 and st["difference"] == 0
    assert R.trial_balance(db, "2026-10-31")["balanced"]
    bad = b"name,unit,weight_kg,opening_qty,opening_cost,godown\nRice,bag,25,10,0,Main Store\nOil,tin,0,5,100,Nowhere\n"
    r = I.import_items(db, "t", "i.csv", bad, "2026-10-01"); assert not r["ok"] and len(r["errors"]) == 2

def test_sales_by_item_report():
    db, c, c2, s, a50, a10, g1, g2 = setup()
    I.create_invoice(db, "t", "PI", "2026-10-01", g1, [{"item_id": a50, "qty": 100, "rate": 7600}], party_id=s)
    si = I.create_invoice(db, "t", "SI", "2026-10-03", g1, [{"item_id": a50, "qty": 40, "rate": 7700}], party_id=c)
    I.create_invoice(db, "t", "SR", "2026-10-05", g1, [{"item_id": a50, "qty": 10, "rate": 7700}], party_id=c, ref_invoice_id=si["id"])
    r = I.sales_by_item(db, "2026-10-01", "2026-10-31")["rows"][0]
    assert r["qty"] == 30 and r["sales"] == 231000 and r["margin"] == 3000
