"""Fill a NEW Karvaan database with made-up sample data, so anyone can try Karvaan in a minute.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

    python3 tools/demo_data.py                  # writes data/demo.db
    ERP_DB=data/demo.db python3 server.py       # then open http://localhost:8000

Log in as   demo / demo1234   (owner)   or   counter1 / counter1234   (cash counter only).
It makes one sample business: a wholesale shop with customers, suppliers, items with barcodes, and 30 days of purchases,
credit sales, counter (POS) bills, receipts, supplier payments and expenses, ending today; plus a gas station with a
convenience store (14 days of shifts, deliveries and dips, promotions, an ID-check item, loyalty points), a second store,
and two delivery routes with visits, collections and a van.
Every name and number here is invented. It never touches an existing database (use --force to replace it)."""
import datetime as dt
import os
import random
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

args = [a for a in sys.argv[1:] if not a.startswith("--")]
PATH = os.path.abspath(args[0] if args else os.path.join(HERE, "data", "demo.db"))
if os.path.exists(PATH):
    if "--force" not in sys.argv:
        sys.exit("%s already exists. Use --force to replace it, or give another file name." % PATH)
    for ext in ("", "-wal", "-shm"):
        if os.path.exists(PATH + ext):
            os.remove(PATH + ext)
os.makedirs(os.path.dirname(PATH), exist_ok=True)
os.environ["ERP_DB"] = PATH

import server                                    # noqa: E402  creates the database with every table
from erp import acct, auth, inventory as I, pos  # noqa: E402
from erp.db import ErpError, set_setting         # noqa: E402

db = server.DB
rnd = random.Random(2026)
U = "demo"
DAYS = 30
today = dt.date.today()
start = today - dt.timedelta(days=DAYS - 1)

# ---------------------------------------------------------------- company, users
for k, v in {"company": "Sunrise Traders", "address": "Shop 12, Main Market", "phone": "000-0000000",
             "currency": "$", "date_format": "YYYY-MM-DD"}.items():
    set_setting(db, k, v)
auth.create_user(db, "system", "demo", "demo1234", "owner", "Demo Owner")
auth.create_user(db, "system", "counter1", "counter1234", "cashier", "Counter One")
db.commit()

# ---------------------------------------------------------------- parties
CUSTOMERS = ["Ali Traders", "Corner Market", "Green Valley Mart", "Star General Store", "City Superstore",
             "Maria's Grocery", "Sunrise Grocers", "Al-Noor Traders", "Fresh Choice", "Metro Mini Mart",
             "Hilltop Bakery", "Golden Spoon Restaurant"]
SUPPLIERS = [("City Flour Mills", 12), ("Golden Sugar Co.", 7), ("Pure Oil Industries", 15),
             ("Royal Rice Traders", 20), ("Valley Pulses Co.", 20)]
cust = [acct.create_party(db, U, n, "customer", city="Main Market", credit_days=rnd.choice([7, 10, 15, 30]),
                          credit_limit=rnd.choice([1500, 2500, 4000])) for n in CUSTOMERS]
supp = {n: acct.create_party(db, U, n, "supplier", credit_days=d) for n, d in SUPPLIERS}
acct.create_party(db, U, "Speedy Goods Transport", "transporter")

# ---------------------------------------------------------------- items: (name, brand, unit, kg, sale price, cost, supplier, barcode)
ITEMS = [("Wheat Flour", "Sunrise", "bag", 50, 29.0, 27.8, "City Flour Mills", "200001"),
         ("Wheat Flour", "Sunrise", "bag", 10, 6.2, 5.9, "City Flour Mills", "200002"),
         ("Fine Flour", "Sunrise", "bag", 50, 31.5, 30.2, "City Flour Mills", "200003"),
         ("Sugar", "Golden", "bag", 50, 27.5, 26.4, "Golden Sugar Co.", "200004"),
         ("Sugar", "Golden", "bag", 1, 0.65, 0.58, "Golden Sugar Co.", "200005"),
         ("Cooking Oil", "Pure", "carton", 16, 32.0, 30.8, "Pure Oil Industries", "200006"),
         ("Vegetable Ghee", "Pure", "tin", 16, 33.5, 32.2, "Pure Oil Industries", "200007"),
         ("Basmati Rice", "Royal", "bag", 25, 34.0, 32.5, "Royal Rice Traders", "200008"),
         ("Long Grain Rice", "Royal", "bag", 25, 28.5, 27.2, "Royal Rice Traders", "200009"),
         ("Chickpeas", "Valley", "bag", 40, 41.0, 39.2, "Valley Pulses Co.", "200010"),
         ("Red Lentils", "Valley", "bag", 40, 45.0, 43.2, "Valley Pulses Co.", "200011")]
items = []
for name, brand, unit, kg, price, cost, sup, bc in ITEMS:
    iid = I.create_item(db, U, name, brand, unit, kg, price, reorder_level=10, barcode=bc)
    items.append({"id": iid, "price": price, "cost": cost, "sup": supp[sup], "small": kg <= 1, "barcode": bc})
GODOWN = int(pos.godown_id(db))


def day(n):
    return (start + dt.timedelta(days=n)).isoformat()


def on_hand(it):
    return I.on_hand(db, it["id"], GODOWN) / 1000


def buy(d, sup_id, its, top_to):
    lines = []
    for it in its:
        need = top_to * (20 if it["small"] else 1) - on_hand(it)
        if need > 0:
            lines.append({"item_id": it["id"], "qty": round(need), "rate": round(it["cost"] * rnd.uniform(0.98, 1.02), 2)})
    if lines:
        I.create_invoice(db, U, "PI", d, GODOWN, lines, party_id=sup_id, narration="Stock purchase")


# ---------------------------------------------------------------- day 0: opening cash and stock
acct.opening_balance(db, U, day(0), "1100", 12000, "Dr")
for sid in supp.values():
    buy(day(0), sid, [it for it in items if it["sup"] == sid], 120)

made = {"sales": 0, "pos": 0, "receipts": 0, "payments": 0, "expenses": 0}
for n in range(DAYS):
    d = day(n)
    if n and n % 7 == 0:                                          # weekly restock and supplier payments
        for sid in supp.values():
            buy(d, sid, [it for it in items if it["sup"] == sid], 100)
            acct.payment(db, U, d, sid, rnd.choice([1500, 2200, 3200]), "1100", "Weekly payment")
            made["payments"] += 1
    for _ in range(rnd.randint(3, 6)):                            # credit sales to shops
        c = rnd.choice(cust)
        pick = rnd.sample([it for it in items if not it["small"]], rnd.randint(1, 3))
        lines = [{"item_id": it["id"], "qty": q, "rate": round(it["price"] * rnd.uniform(0.98, 1.01), 2)}
                 for it in pick for q in [rnd.randint(2, 12)] if on_hand(it) >= q]
        if lines:
            try:
                I.create_invoice(db, U, "SI", d, GODOWN, lines, party_id=c, override_limit=True,
                                 credit_days=rnd.choice([7, 10, 15]))
                made["sales"] += 1
            except ErpError:
                pass
    for _ in range(rnd.randint(4, 9)):                            # walk-in counter bills
        pick = rnd.sample(items, rnd.randint(1, 3))
        lines = [{"barcode": it["barcode"], "qty": rnd.randint(1, 10 if it["small"] else 2)}
                 for it in pick if on_hand(it) >= 10]
        if lines:
            try:
                pos.sale(db, "counter1", lines, 5000, date=d)
                made["pos"] += 1
            except ErpError:
                pass
    for c in rnd.sample(cust, rnd.randint(1, 4)):                 # recovery
        acct.receipt(db, U, d, c, rnd.choice([200, 300, 400, 550, 900]), "1100", "Recovery")
        made["receipts"] += 1
    acct.expense(db, U, d, "5350", rnd.choice([9, 11, 12.5]), "1100", "Loading labour")
    made["expenses"] += 1
    if n == 1:
        acct.expense(db, U, d, "5400", 550, "1100", "Shop rent"); made["expenses"] += 1
    if n == 20:
        acct.expense(db, U, d, "5500", 170, "1100", "Electricity bill"); made["expenses"] += 1
    if n == DAYS - 2:
        acct.expense(db, U, d, "5300", 1500, "1100", "Staff salaries"); made["expenses"] += 1
db.commit()

# ---------------------------------------------------------------- industry editions: gas station, stores, routes, convenience store
from erp import fuel, dist, stores, cstore     # noqa: E402

FDAYS = 14
fstart = today - dt.timedelta(days=FDAYS - 1)
fsup = acct.create_party(db, U, "Gulf Fuel Supply", "supplier", credit_days=10)
station = I.create_godown(db, U, "Gas Station")
regular = fuel.create_grade(db, U, "Regular 87", "gal", 3.49)
diesel = fuel.create_grade(db, U, "Diesel", "gal", 3.99)
t_reg = fuel.create_tank(db, U, "Tank 1", regular, 12000, 7000, 2.98, fstart.isoformat(), station)
t_dsl = fuel.create_tank(db, U, "Tank 2", diesel, 10000, 5200, 3.41, fstart.isoformat(), station)
pumps = [(fuel.create_pump(db, U, "Pump 1 Regular", t_reg, 182400), t_reg, (420, 620)), (fuel.create_pump(db, U, "Pump 2 Regular", t_reg, 97310), t_reg, (380, 560)),
         (fuel.create_pump(db, U, "Pump 3 Diesel", t_dsl, 64120), t_dsl, (330, 520))]
phys = {t_reg: 7000.0, t_dsl: 5200.0}
reading = {p: db.execute("SELECT last_reading FROM fuel_pump WHERE id=?", (p,)).fetchone()[0] for p, _, _ in pumps}

# convenience store items sold at the station, with a promotion and an ID check
CST = [("Candy Bar", "Sweetco", "pcs", 1.49, 0.82, "300001"), ("Energy Drink", "Volt", "can", 2.99, 1.55, "300002"),
       ("Bottled Water", "Clear", "bottle", 1.29, 0.45, "300003"), ("Cigarettes", "Brand A", "pack", 9.50, 7.60, "300004"),
       ("Coffee Beans", "Morning", "bag", 8.99, 5.10, "300005")]
cst_items = []
cst_sup = acct.create_party(db, U, "Metro Wholesale Club", "supplier", credit_days=15)
for name, brand, unit, price, cost, bc in CST:
    iid = I.create_item(db, U, name, brand, unit, 0, price, reorder_level=24, barcode=bc)
    cst_items.append({"id": iid, "price": price, "cost": cost})
for g, q in ((station, 400), (GODOWN, 120)):
    I.create_invoice(db, U, "PI", fstart.isoformat(), g, [{"item_id": c["id"], "qty": q, "rate": c["cost"]} for c in cst_items], party_id=cst_sup, narration="Store stock")
cstore.set_age(db, U, cst_items[3]["id"], 21)
cstore.save_promo(db, U, {"name": "Candy 2 for 2.50", "kind": "multi", "n": 2, "price": 2.50, "from": fstart.isoformat(), "items": [cst_items[0]["id"]]})
cstore.save_promo(db, U, {"name": "Energy drinks 2 for 5", "kind": "multi", "n": 2, "price": 5.00, "from": fstart.isoformat(), "items": [cst_items[1]["id"]]})
cstore.save_promo(db, U, {"name": "Coffee 15% off", "kind": "pct", "pct": 15, "from": today.isoformat(), "to": (today + dt.timedelta(days=13)).isoformat(),
                          "items": [cst_items[4]["id"]]})
cstore.loyalty_save(db, U, {"on": 1, "rate": 1, "value": 0.01, "min_redeem": 500, "start": start.isoformat()})

for n in range(FDAYS):
    d = (fstart + dt.timedelta(days=n)).isoformat()
    for name in ("Morning", "Evening"):
        sid = fuel.open_shift(db, U, d, name)
        rd = []
        for p, _, (lo, hi) in pumps:
            reading[p] = round(reading[p] + rnd.uniform(lo, hi) / 2, 1)
            rd.append({"pump_id": p, "close_reading": reading[p], "test_qty": 5 if name == "Morning" and n % 7 == 0 else 0})
        mm = {m["pump_id"]: m for m in fuel.shift(db, sid)["meters"]}
        expect = sum(round((r["close_reading"] - mm[r["pump_id"]]["open"] - r["test_qty"]) * mm[r["pump_id"]]["price"], 2) for r in rd)
        fuel.close_shift(db, U, sid, rd, round(expect + rnd.choice([0, 0, 0, -2.5, 1.25, -10]), 2))
    if n % 5 == 2:                                                     # tanker deliveries
        fuel.delivery(db, U, d, t_reg, fsup, 5000, round(rnd.uniform(2.94, 3.04), 3), "BOL %d" % (4100 + n))
        fuel.delivery(db, U, d, t_dsl, fsup, 3000, round(rnd.uniform(3.36, 3.46), 3), "BOL %d" % (4200 + n))
    for t in (t_reg, t_dsl):                                           # end-of-day dips: small evaporation, one bad day
        sold = fuel._sold(db, t, d, d)
        phys[t] = phys[t] + fuel._delivered(db, t, d, d) - sold - sold * (0.025 if (n == 9 and t == t_reg) else rnd.uniform(0.0, 0.004))
        fuel.dip(db, U, d, t, round(phys[t], 0))
    lines = []                                                         # store sales at the station
    for c in rnd.sample(cst_items, 3):
        q = rnd.randint(6, 30)
        lines.append({"item_id": c["id"], "qty": q, "rate": c["price"]})
    tot = sum(round(l["qty"] * l["rate"], 2) for l in lines)
    I.create_invoice(db, U, "SI", d, station, lines, paid=round(tot, 2), narration="Store sales")
    made["fuel_shifts"] = made.get("fuel_shifts", 0) + 2

# stores: the shop, the gas station and a second store (franchise fees on the shop and the second store)
airport = I.create_godown(db, U, "Airport Road")
stores.save_store(db, U, {"name": "Main Street", "godown_id": GODOWN, "manager": "Sara Khan", "phone": "000-1110001", "royalty_pct": 4, "marketing_pct": 2})
stores.save_store(db, U, {"name": "Gas Station", "godown_id": station, "manager": "Tom Reed", "phone": "000-1110002"})
stores.save_store(db, U, {"name": "Airport Road", "godown_id": airport, "manager": "Lina Park", "phone": "000-1110003", "royalty_pct": 4, "marketing_pct": 2})
I.transfer(db, U, fstart.isoformat(), GODOWN, airport, [{"item_id": it["id"], "qty": 30 if not it["small"] else 200} for it in items], "Stock for Airport Road")
for n in range(FDAYS):
    d = (fstart + dt.timedelta(days=n)).isoformat()
    for _ in range(rnd.randint(2, 5)):
        pick = rnd.sample([it for it in items if I.on_hand(db, it["id"], airport) >= 4000], 2)
        lines = [{"item_id": it["id"], "qty": rnd.randint(1, 3), "rate": it["price"]} for it in pick]
        tot = sum(round(l["qty"] * l["rate"], 2) for l in lines)
        I.create_invoice(db, U, "SI", d, airport, lines, paid=round(tot, 2), narration="Store sales")

# distribution: two routes with stops, visits, collections and a van
north = dist.save_route(db, U, {"name": "North route", "days": "Mon,Wed,Fri", "salesman": "Mike Lopez", "vehicle": "Van 1", "stops": cust[:6]})
south = dist.save_route(db, U, {"name": "South route", "days": "Tue,Thu,Sat", "salesman": "Omar Ali", "vehicle": "Van 2", "stops": cust[6:]})
for n in range(10, 0, -1):
    dd = today - dt.timedelta(days=n)
    rid = north if dd.weekday() in (0, 2, 4) else south if dd.weekday() in (1, 3, 5) else None
    if not rid:
        continue
    for s in dist.sheet(db, rid, dd.isoformat())["stops"]:
        r = rnd.random()
        if r < 0.15:
            dist.visit(db, U, rid, {"date": dd.isoformat(), "party_id": s["party_id"], "status": "closed"})
        elif r < 0.55 and s["balance"] > 300:
            dist.visit(db, U, rid, {"date": dd.isoformat(), "party_id": s["party_id"], "status": "visited", "collected": rnd.choice([150, 200, 250, 400])})
        else:
            dist.visit(db, U, rid, {"date": dd.isoformat(), "party_id": s["party_id"], "status": rnd.choice(["order", "no_order"])})
    made["route_days"] = made.get("route_days", 0) + 1
dist.load(db, U, north, {"date": today.isoformat(), "godown_id": GODOWN, "lines": [{"item_id": items[0]["id"], "qty": 20}, {"item_id": items[3]["id"], "qty": 12},
                                                                               {"item_id": items[7]["id"], "qty": 10}]})
ok_c = [c for c in cust[:6] if (lambda p: I._balance(db, p) + 20000 <= p["credit_limit"])(db.execute("SELECT * FROM party WHERE id=?", (c,)).fetchone())]
dist.van_sale(db, U, north, {"date": today.isoformat(), "party_id": ok_c[0] if ok_c else None, "paid": round(4 * items[0]["price"] + 2 * items[3]["price"], 2), "lines": [{"item_id": items[0]["id"], "qty": 4}, {"item_id": items[3]["id"], "qty": 2}]})
db.commit()

print("Demo data ready in", PATH)
print("  %(sales)d credit sales, %(pos)d counter bills, %(receipts)d receipts, %(payments)d supplier payments, %(expenses)d expenses" % made)
print("  %d fuel shifts, 3 stores, 2 delivery routes (%d route days), promotions, ID-check items and loyalty points" % (made["fuel_shifts"], made["route_days"]))
shown = os.path.relpath(PATH, HERE) if PATH.startswith(HERE + os.sep) else PATH
print("  Start it:  ERP_DB=%s python3 server.py   then log in as demo / demo1234" % shown)
