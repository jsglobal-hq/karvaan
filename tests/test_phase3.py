import pytest
from erp.db import connect, ErpError, set_setting
from erp import acct, reports as R, inventory as I, trip as T, transport as TR, pos as POS, auth

def base():
    db = connect()
    mill = acct.create_party(db, "t", "City Flour Mills", "supplier", credit_days=7)
    veh = acct.create_party(db, "t", "JX 0595", "transporter")
    cs = [acct.create_party(db, "t", n, "customer", credit_days=15) for n in ("Ali Traders", "Naeemullah", "Najibullah")]
    a10 = I.create_item(db, "t", "Atta", "Sultan", "bag", 10, 1650, barcode="111")
    a40 = I.create_item(db, "t", "Atta", "Sultan", "bag", 40, 6500)
    a50 = I.create_item(db, "t", "Atta", "Sultan", "bag", 50, 8050, barcode="555")
    T.set_full_rates(db, "admin", {"Atta": 8050, "Maida": 8650, "Fine": 8800}, "2026-10-01")
    return db, mill, veh, cs, a10, a40, a50

def full_trip(prate="Ex mill"):
    db, mill, veh, cs, a10, a40, a50 = base()
    tid = T.create_trip(db, "t", "2026-10-21", veh, mill, prate, 50)
    T.save_purchase(db, "t", tid, [{"item_id": a10, "bags": 500, "cut": 450}, {"item_id": a40, "bags": 50, "cut": 450}, {"item_id": a50, "bags": 60, "cut": 450}])
    T.save_block(db, "t", tid, None, [{"item_id": a10, "bags": 100, "cut": 350}, {"item_id": a50, "bags": 20, "cut": 350}], cs[0], "Delivered", 15)
    T.save_block(db, "t", tid, None, [{"item_id": a10, "bags": 100, "cut": 350}, {"item_id": a40, "bags": 25, "cut": 350}], cs[1], "Delivered", 30)
    T.save_block(db, "t", tid, None, [{"item_id": a10, "bags": 100, "cut": 350}, {"item_id": a50, "bags": 20, "cut": 350}], cs[2], "Delivered")
    store = [b["id"] for b in T.compute(db, tid)["blocks"] if b["store"]][0]
    T.save_block(db, "t", tid, store, [{"item_id": a10, "bags": 200}, {"item_id": a40, "bags": 25}, {"item_id": a50, "bags": 20}], receiver="Ali", remarks="godown 1")
    return db, mill, veh, cs, a10, a40, a50, tid, store

def test_trip_numbers_match_the_design():
    db, mill, veh, cs, a10, a40, a50, tid, store = full_trip()
    c = T.compute(db, tid)
    assert c["purchase_amount"] == 1520000 and c["balance_kg"] == 0 and c["can_post"], c["reasons"]
    assert c["party_sales"] == 924000 and c["godown_value"] == 612000 and c["freight_total"] == 10000 and c["net_profit"] == 6000
    assert c["purchase"][0]["full_pack"] == 1610 and c["purchase"][0]["net_pack"] == 1520
    sb = [b for b in c["blocks"] if b["store"]][0]; assert sb["rows"][0]["cut"] == 400
    T.post_trip(db, "t", tid)
    assert R.trial_balance(db, "2026-10-31")["balanced"]
    assert R.profit_loss(db, "2026-10-01", "2026-10-31")["net_profit"] == 6000
    st = I.stock_summary(db); assert st["total_value"] == 612000 and st["difference"] == 0
    assert I.on_hand(db, a10, 1) == 200000
    t1420 = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN account a ON a.id=l.account_id WHERE a.code='1420'").fetchone()[0]
    assert t1420 == 0
    assert TR.summary(db, "2026-10-01", "2026-10-31")["rows"][0]["balance"] == 10000
    ag = R.aging(db, "2026-10-21", "customer")
    assert ag["totals"]["total"] == 924000 and ag["totals"]["not_due"] == 924000
    assert R.aging(db, "2026-11-10", "customer")["totals"]["d1_30"] == 616000          # Naeemullah has 30 days, not due yet
    assert R.aging(db, "2026-10-21", "supplier")["totals"]["total"] == 1520000
    bills = R.aging_bills(db, "2026-11-10", cs[1]); assert bills["bills"][0]["due_date"] == "2026-11-20"
    invs = I.list_invoices(db); assert len(invs) == 4 and all(i["trip_id"] == tid for i in invs)
    with pytest.raises(ErpError, match="whole trip"): I.void_invoice(db, "t", invs[0]["id"])
    assert I.sales_by_item(db, "2026-10-01", "2026-10-31")["total_margin"] == 6000       # freight to the parties is part of the sale cost

def test_trip_rules():
    db, mill, veh, cs, a10, a40, a50 = base()
    tid = T.create_trip(db, "t", "2026-10-21", veh, mill)
    with pytest.raises(ErpError, match="purchase as draft"): T.save_block(db, "t", tid, None, [{"item_id": a10, "bags": 1, "cut": 350}], cs[0])
    T.save_purchase(db, "t", tid, [{"item_id": a50, "bags": 100, "cut": 450}])
    with pytest.raises(ErpError, match="below cost"): T.save_block(db, "t", tid, None, [{"item_id": a50, "bags": 10, "cut": 500}], cs[0], "Delivered")
    T.save_block(db, "t", tid, None, [{"item_id": a50, "bags": 10, "cut": 450}], cs[0], "Ex mill")      # ex mill party: floor is cost only
    with pytest.raises(ErpError, match="only 100"): T.save_block(db, "t", tid, None, [{"item_id": a50, "bags": 91, "cut": 350}], cs[1])
    with pytest.raises(ErpError, match="already has a block"): T.save_block(db, "t", tid, None, [{"item_id": a50, "bags": 1, "cut": 350}], cs[0])
    with pytest.raises(ErpError, match="not on the purchase"): T.save_block(db, "t", tid, None, [{"item_id": a10, "bags": 1, "cut": 350}], cs[1])
    with pytest.raises(ErpError, match="Cannot post yet"): T.post_trip(db, "t", tid)     # goods still on the truck, no godown receiver
    store = [b["id"] for b in T.compute(db, tid)["blocks"] if b["store"]][0]
    with pytest.raises(ErpError, match="receiver"): T.save_block(db, "t", tid, store, [{"item_id": a50, "bags": 90}])
    T.save_block(db, "t", tid, store, [{"item_id": a50, "bags": 90, "cut": 9999}], receiver="Ali")
    c = T.compute(db, tid); assert c["can_post"] and [b for b in c["blocks"] if b["store"]][0]["rows"][0]["cut"] == 400   # cut ignored for store
    T.set_full_rates(db, "admin", {"Atta": 8100}, "2026-10-21")
    c = T.compute(db, tid); assert not c["can_post"] and c["purchase"][0]["full50"] == 8100 and any("not saved" in r for r in c["reasons"])

def test_trip_delivered_purchase_and_void():
    db, mill, veh, cs, a10, a40, a50 = base()
    tid = T.create_trip(db, "t", "2026-10-21", veh, mill, "Delivered")
    T.save_purchase(db, "t", tid, [{"item_id": a50, "bags": 100, "cut": 450}])
    T.save_block(db, "t", tid, None, [{"item_id": a50, "bags": 40, "cut": 400}], cs[0], "Delivered")
    store = [b["id"] for b in T.compute(db, tid)["blocks"] if b["store"]][0]
    T.save_block(db, "t", tid, store, [{"item_id": a50, "bags": 60}], receiver="Ali")
    c = T.post_trip(db, "t", tid)
    assert c["freight_total"] == 0 and c["godown_value"] == 456000 and c["net_profit"] == 2000
    T.void_trip(db, "t", tid)
    assert I.on_hand(db, a50) == 0 and R.trial_balance(db, "2026-10-31")["rows"] == [] and T.compute(db, tid)["status"] == "void"

def test_credit_days_per_bill():
    db, mill, veh, cs, a10, a40, a50 = base()
    I.create_invoice(db, "t", "PI", "2026-09-01", 1, [{"item_id": a50, "qty": 100, "rate": 7600}], party_id=mill, credit_days=45)
    I.create_invoice(db, "t", "SI", "2026-10-01", 1, [{"item_id": a50, "qty": 10, "rate": 7700}], party_id=cs[0], credit_days=60)
    I.create_invoice(db, "t", "SI", "2026-10-01", 1, [{"item_id": a50, "qty": 10, "rate": 7700}], party_id=cs[0])      # party default 15
    ag = R.aging(db, "2026-10-31", "customer")["rows"][0]
    assert ag["not_due"] == 77000 and ag["d1_30"] == 77000
    sup = R.aging(db, "2026-10-31", "supplier")["rows"][0]; assert sup["d1_30"] == 760000        # due 2026-10-16
    assert I.get_invoice(db, 2)["credit_days"] == 60 and I.get_invoice(db, 2)["due_date"] == "2026-11-30"
    with pytest.raises(ErpError): I.create_invoice(db, "t", "SI", "2026-10-01", 1, [{"item_id": a50, "qty": 1, "rate": 7700}], party_id=cs[0], credit_days=-1)

def test_transport():
    db, mill, veh, cs, a10, a40, a50 = base()
    TR.add_freight(db, "t", "2026-10-05", veh, kg=5000, rate50=40, route="Godown to Hyderabad")
    TR.add_freight(db, "t", "2026-10-06", veh, amount=3000, route="Local", charge_to="party", party_id=cs[0])
    with pytest.raises(ErpError): TR.add_freight(db, "t", "2026-10-06", veh)
    s = TR.summary(db, "2026-10-01", "2026-10-31")["rows"][0]
    assert s["loads"] == 2 and s["freight"] == 7000 and s["balance"] == 7000 and s["kg"] == 5000
    acct.opening_balance(db, "t", "2026-10-01", "1100", 10000, "Dr")
    TR.pay_vehicle(db, "t", "2026-10-10", veh, 5000, "1100")
    s = TR.summary(db, "2026-10-01", "2026-10-31")["rows"][0]; assert s["paid"] == 5000 and s["balance"] == 2000
    assert R.aging(db, "2026-10-31", "customer")["rows"][0]["total"] == 3000          # freight charged to customer
    assert R.profit_loss(db, "2026-10-01", "2026-10-31")["total_expenses"] == 4000
    fid = TR.freight_list(db, "2026-10-01", "2026-10-31")[0]["id"]; TR.void_freight(db, "t", fid)
    assert TR.summary(db, "2026-10-01", "2026-10-31")["rows"][0]["freight"] == 4000

def test_pos_barcode_only_locked_rate():
    db, mill, veh, cs, a10, a40, a50 = base()
    I.create_invoice(db, "t", "PI", "2026-10-01", 1, [{"item_id": a10, "qty": 50, "rate": 1520}], party_id=mill)
    assert POS.lookup(db, "111")["price"] == 1650
    with pytest.raises(ErpError, match="not in the item list"): POS.lookup(db, "999")
    with pytest.raises(ErpError, match="less than the bill"): POS.sale(db, "cash1", [{"barcode": "111", "qty": 2}], 3000, "2026-10-22")
    r = POS.sale(db, "cash1", [{"barcode": "111", "qty": 2, "rate": 1}, {"barcode": "111", "qty": 1}], 5000, "2026-10-22")   # a rate sent from the screen is ignored
    assert r["total"] == 4950 and r["change"] == 50
    assert I.get_invoice(db, r["id"])["lines"][0]["qty"] == 3 and I.get_invoice(db, r["id"])["lines"][0]["rate"] == 1650
    set_setting(db, "si_allow_short", "0")                          # selling without stock is allowed by default; turned off here
    with pytest.raises(ErpError, match="Not enough stock"): POS.sale(db, "cash1", [{"barcode": "555", "qty": 1}], 9000, "2026-10-22")
    assert POS.summary(db, "2026-10-22") == {"date": "2026-10-22", "bills": 1, "total": 4950, "by_user": [{"user": "cash1", "bills": 1, "total": 4950}]}
    with pytest.raises(ErpError, match="barcode is already"): I.create_item(db, "t", "Maida", "", "bag", 50, 1, barcode="555")

def test_cashier_role():
    db = connect(); auth.ensure_admin(db); auth.create_user(db, "admin", "counter1", "secret1", "cashier")
    tok, u = auth.login(db, "counter1", "secret1")
    assert auth.can(u, "pos") and not auth.can(u, "view") and not auth.can(u, "post")
