"""Industry editions: gas station, distribution routes and vans, multi-store / franchise fees, convenience store extras."""
import pytest
from erp.db import connect, ErpError
from erp import acct, inventory as I, fuel, dist, stores, cstore

D1, D2 = "2026-11-02", "2026-11-03"


def fresh():
    db = connect()
    for m in (fuel, dist, stores, cstore):
        m.ensure(db)
    sup = acct.create_party(db, "t", "Gulf Fuel Supply", "supplier", credit_days=10)
    cus = acct.create_party(db, "t", "Corner Market", "customer", credit_days=15, credit_limit=500000)
    return db, sup, cus


def station(db):
    g = I.create_godown(db, "t", "Gas Station")
    reg = fuel.create_grade(db, "t", "Regular 87", "gal", 3.50)
    t = fuel.create_tank(db, "t", "Tank 1", reg, 10000, 5000, 3.00, "2026-11-01", g)
    p1, p2 = fuel.create_pump(db, "t", "Pump 1", t, 1000), fuel.create_pump(db, "t", "Pump 2", t, 2000)
    return g, reg, t, p1, p2


def test_fuel_shift_posts_cash_sale_and_moves_stock():
    db, sup, cus = fresh()
    g, reg, t, p1, p2 = station(db)
    sid = fuel.open_shift(db, "t", D1, "Morning")
    with pytest.raises(ErpError, match="already open"):
        fuel.open_shift(db, "t", D1, "Again")
    with pytest.raises(ErpError, match="below the opening"):
        fuel.close_shift(db, "t", sid, [{"pump_id": p1, "close_reading": 900}, {"pump_id": p2, "close_reading": 2100}])
    r = fuel.close_shift(db, "t", sid, [{"pump_id": p1, "close_reading": 1400, "test_qty": 10}, {"pump_id": p2, "close_reading": 2200}], cash_counted=2000)
    assert r["status"] == "closed" and r["total"] == round((390 + 200) * 3.5, 2) and r["short"] == round(2000 - 2065, 2)
    inv = db.execute("SELECT * FROM invoice WHERE number=?", (r["invoices"][0],)).fetchone()
    assert inv["doc_type"] == "SI" and inv["party_id"] is None and inv["paid"] == inv["total"] == 206500
    assert I.on_hand(db, reg, g) == (5000 - 590) * 1000
    assert fuel.tank_book(db, t) == 4410
    nxt = fuel.open_shift(db, "t", D2, "Morning")                  # the next shift opens at the last closing readings
    assert {m["pump_id"]: m["open"] for m in fuel.shift(db, nxt)["meters"]} == {p1: 1400, p2: 2200}


def test_fuel_delivery_dip_and_wet_stock_variance():
    db, sup, cus = fresh()
    g, reg, t, p1, p2 = station(db)
    sid = fuel.open_shift(db, "t", D1)
    fuel.close_shift(db, "t", sid, [{"pump_id": p1, "close_reading": 1500}, {"pump_id": p2, "close_reading": 2500}])
    d = fuel.delivery(db, "t", D1, t, sup, 3000, 3.05)
    assert db.execute("SELECT doc_type, party_id FROM invoice WHERE number=?", (d["invoice"],)).fetchone()[:] == ("PI", sup)
    with pytest.raises(ErpError, match="capacity"):
        fuel.delivery(db, "t", D1, t, sup, 9000, 3.05)
    fuel.dip(db, "t", D1, t, 6990)                                  # book 5000 + 3000 - 1000 = 7000
    rec = fuel.reconciliation(db, "2026-11-01", D1)[0]
    row = [x for x in rec["rows"] if x["date"] == D1][0]
    assert row["book"] == 7000 and row["variance"] == -10 and row["pct"] == -1.0


def test_fuel_price_change_updates_the_open_shift():
    db, sup, cus = fresh()
    g, reg, t, p1, p2 = station(db)
    sid = fuel.open_shift(db, "t", D1)
    fuel.set_price(db, "t", reg, 3.75)
    assert all(m["price"] == 3.75 for m in fuel.shift(db, sid)["meters"])
    with pytest.raises(ErpError):
        fuel.set_price(db, "t", reg, 0)


def test_route_visits_collect_and_van_sells_only_what_it_has():
    db, sup, cus = fresh()
    it = I.create_item(db, "t", "Sugar", "Golden", "bag", 50, 30)
    I.create_invoice(db, "t", "PI", "2026-11-01", 1, [{"item_id": it, "qty": 50, "rate": 25}], party_id=sup)
    I.create_invoice(db, "t", "SI", "2026-11-01", 1, [{"item_id": it, "qty": 10, "rate": 30}], party_id=cus)
    rid = dist.save_route(db, "t", {"name": "North", "days": ["mon", "Wed", "xx"], "stops": [cus]})
    assert dist.routes(db)[0]["days"] == "Mon,Wed"
    with pytest.raises(ErpError, match="already exists"):
        dist.save_route(db, "t", {"name": "north"})
    sh = dist.sheet(db, rid, D1)
    assert sh["stops"][0]["balance"] == 300
    v = dist.visit(db, "t", rid, {"date": D1, "party_id": cus, "collected": 120})
    assert v["receipt"] and dist.sheet(db, rid, D1)["stops"][0]["balance"] == 180
    dist.load(db, "t", rid, {"date": D1, "godown_id": 1, "lines": [{"item_id": it, "qty": 5}]})
    with pytest.raises(ErpError, match="Not enough stock"):
        dist.van_sale(db, "t", rid, {"date": D1, "party_id": cus, "lines": [{"item_id": it, "qty": 6}]})
    s = dist.van_sale(db, "t", rid, {"date": D1, "party_id": cus, "paid": 60, "lines": [{"item_id": it, "qty": 2}]})
    assert s["total"] == 60
    left = dist.load(db, "t", rid, {"date": D1, "godown_id": 1, "all": 1}, "unload")
    assert left["rows"] == [] and I.on_hand(db, it, 1) == 38000


def test_store_performance_and_franchise_fees_post_once():
    db, sup, cus = fresh()
    it = I.create_item(db, "t", "Candy Bar", "", "pcs", 0, 2)
    b = I.create_godown(db, "t", "Airport Road")
    I.create_invoice(db, "t", "PI", "2026-11-01", 1, [{"item_id": it, "qty": 100, "rate": 1}], party_id=sup)
    I.create_invoice(db, "t", "PI", "2026-11-01", b, [{"item_id": it, "qty": 100, "rate": 1}], party_id=sup)
    s1 = stores.save_store(db, "t", {"name": "Main Street", "godown_id": 1, "royalty_pct": 5, "marketing_pct": 2})
    stores.save_store(db, "t", {"name": "Airport Road", "godown_id": b})
    with pytest.raises(ErpError, match="already a store"):
        stores.save_store(db, "t", {"name": "Other", "godown_id": b})
    I.create_invoice(db, "t", "SI", D1, 1, [{"item_id": it, "qty": 50, "rate": 2}], paid=100)
    I.create_invoice(db, "t", "SI", D1, b, [{"item_id": it, "qty": 10, "rate": 2}], paid=20)
    p = stores.performance(db, "2026-11-01", "2026-11-30")
    by = {r["store"]: r for r in p["rows"]}
    assert by["Main Street"]["net_sales"] == 100 and by["Main Street"]["gross_profit"] == 50 and by["Airport Road"]["net_sales"] == 20
    assert by["Main Street"]["royalty"] == 5 and by["Main Street"]["marketing"] == 2 and p["total"]["net_sales"] == 120
    done = stores.post_fees(db, "t", "2026-11-01", "2026-11-30")
    assert len(done) == 1 and done[0]["store"] == "Main Street"
    pay = db.execute("SELECT code FROM account WHERE name='Franchise Fees Payable'").fetchone()[0]
    bal = db.execute("SELECT COALESCE(SUM(credit-debit),0) FROM journal_line l JOIN account a ON a.id=l.account_id WHERE a.code=?", (pay,)).fetchone()[0]
    assert bal == 700
    with pytest.raises(ErpError, match="already posted"):
        stores.post_fees(db, "t", "2026-11-01", "2026-11-30", [s1])


def test_promotions_mix_and_match_and_percent():
    db, sup, cus = fresh()
    a = I.create_item(db, "t", "Candy A", "", "pcs", 0, 1.49)
    b_ = I.create_item(db, "t", "Candy B", "", "pcs", 0, 1.49)
    c = I.create_item(db, "t", "Coffee", "", "bag", 0, 9.00)
    today = cstore._today()
    cstore.save_promo(db, "t", {"name": "Candy 2 for 2.50", "kind": "multi", "n": 2, "price": 2.5, "from": today, "items": [a, b_]})
    cstore.save_promo(db, "t", {"name": "Coffee 10%", "kind": "pct", "pct": 10, "from": today, "items": [c]})
    rows = [{"item_id": a, "q": 3000, "price": 149, "amt": 447}, {"item_id": b_, "q": 1000, "price": 149, "amt": 149},
            {"item_id": c, "q": 1000, "price": 900, "amt": 900}]
    ds = [d for d, _ in cstore.promo_discounts(db, rows)]
    assert ds == [72, 24, 90]                                       # 4 candies = 2 pairs: 5.96 - 5.00 = 0.96 (0.24 a candy)
    with pytest.raises(ErpError):
        cstore.save_promo(db, "t", {"name": "x", "kind": "multi", "n": 1, "price": 2, "items": [a]})


def test_age_rule_and_loyalty_redeem():
    db, sup, cus = fresh()
    cig = I.create_item(db, "t", "Cigarettes", "", "pack", 0, 9.5)
    assert cstore.set_age(db, "t", cig, 21) == 21 and cstore.register_rules(db)["age"] == {str(cig): 21}
    with pytest.raises(ErpError):
        cstore.set_age(db, "t", cig, 5)
    cstore.set_age(db, "t", cig, 0)
    assert cstore.register_rules(db)["age"] == {}
    I.create_invoice(db, "t", "PI", "2026-11-01", 1, [{"item_id": cig, "qty": 100, "rate": 7}], party_id=sup)
    I.create_invoice(db, "t", "SI", "2026-11-02", 1, [{"item_id": cig, "qty": 80, "rate": 9.5}], party_id=cus)
    cstore.loyalty_save(db, "t", {"on": 1, "rate": 1, "value": 0.01, "min_redeem": 100, "start": "2026-11-01"})
    row = cstore.loyalty(db, cus)["rows"][0]
    assert row["earned"] == 760 and row["balance"] == 760
    with pytest.raises(ErpError):
        cstore.redeem(db, "t", cus, 800)
    r = cstore.redeem(db, "t", cus, 500, "2026-11-03")
    assert r["amount"] == 5.0 and cstore.loyalty(db, cus)["rows"][0]["balance"] == 260
    pa = db.execute("SELECT account_id FROM party WHERE id=?", (cus,)).fetchone()[0]
    assert db.execute("SELECT SUM(debit-credit) FROM journal_line WHERE account_id=?", (pa,)).fetchone()[0] == 76000 - 500
