"""Fill a NEW Karvaan database with made-up sample data, so anyone can try Karvaan in a minute.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

    python3 tools/demo_data.py                  # writes data/demo.db
    ERP_DB=data/demo.db python3 server.py       # then open http://localhost:8000

Log in as   demo / demo1234   (owner)   or   counter1 / counter1234   (cash counter only).
It makes one sample trader: customers, suppliers, items with barcodes, and 30 days of purchases,
credit sales, counter (POS) bills, receipts, supplier payments and expenses, ending today.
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
for k, v in {"company": "Sunrise Traders", "address": "Shop 12, Main Market", "phone": "000-0000000"}.items():
    set_setting(db, k, v)
auth.create_user(db, "system", "demo", "demo1234", "owner", "Demo Owner")
auth.create_user(db, "system", "counter1", "counter1234", "cashier", "Counter One")
db.commit()

# ---------------------------------------------------------------- parties
CUSTOMERS = ["Ali Traders", "Bismillah Store", "Green Valley Mart", "Star General Store", "City Superstore",
             "Rahman Kiryana", "Sunrise Grocers", "Al-Noor Traders", "Fresh Choice", "Metro Mini Mart",
             "Hilltop Bakery", "Golden Spoon Restaurant"]
SUPPLIERS = [("City Flour Mills", 12), ("Golden Sugar Mills", 7), ("Pure Oil Industries", 15),
             ("Royal Rice Traders", 20), ("Valley Pulses Co.", 20)]
cust = [acct.create_party(db, U, n, "customer", city="Main Market", credit_days=rnd.choice([7, 10, 15, 30]),
                          credit_limit=rnd.choice([300000, 500000, 800000])) for n in CUSTOMERS]
supp = {n: acct.create_party(db, U, n, "supplier", credit_days=d) for n, d in SUPPLIERS}
acct.create_party(db, U, "Speedy Goods Transport", "transporter")

# ---------------------------------------------------------------- items: (name, brand, unit, kg, sale price, cost, supplier, barcode)
ITEMS = [("Atta", "Sunrise", "bag", 50, 7900, 7600, "City Flour Mills", "200001"),
         ("Atta", "Sunrise", "bag", 10, 1620, 1550, "City Flour Mills", "200002"),
         ("Maida", "Sunrise", "bag", 50, 8600, 8250, "City Flour Mills", "200003"),
         ("Sugar", "Golden", "bag", 50, 7450, 7200, "Golden Sugar Mills", "200004"),
         ("Sugar", "Golden", "bag", 1, 152, 145, "Golden Sugar Mills", "200005"),
         ("Cooking Oil", "Pure", "carton", 16, 8800, 8450, "Pure Oil Industries", "200006"),
         ("Ghee", "Pure", "tin", 16, 9200, 8850, "Pure Oil Industries", "200007"),
         ("Rice Basmati", "Royal", "bag", 25, 9500, 9000, "Royal Rice Traders", "200008"),
         ("Rice Sella", "Royal", "bag", 25, 7800, 7400, "Royal Rice Traders", "200009"),
         ("Daal Chana", "Valley", "bag", 40, 11200, 10700, "Valley Pulses Co.", "200010"),
         ("Daal Masoor", "Valley", "bag", 40, 12400, 11900, "Valley Pulses Co.", "200011")]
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
            lines.append({"item_id": it["id"], "qty": round(need), "rate": round(it["cost"] * rnd.uniform(0.98, 1.02))})
    if lines:
        I.create_invoice(db, U, "PI", d, GODOWN, lines, party_id=sup_id, narration="Stock purchase")


# ---------------------------------------------------------------- day 0: opening cash and stock
acct.opening_balance(db, U, day(0), "1100", 3000000, "Dr")
for sid in supp.values():
    buy(day(0), sid, [it for it in items if it["sup"] == sid], 120)

made = {"sales": 0, "pos": 0, "receipts": 0, "payments": 0, "expenses": 0}
for n in range(DAYS):
    d = day(n)
    if n and n % 7 == 0:                                          # weekly restock and supplier payments
        for sid in supp.values():
            buy(d, sid, [it for it in items if it["sup"] == sid], 100)
            acct.payment(db, U, d, sid, rnd.choice([400000, 600000, 900000]), "1100", "Weekly payment")
            made["payments"] += 1
    for _ in range(rnd.randint(3, 6)):                            # credit sales to shops
        c = rnd.choice(cust)
        pick = rnd.sample([it for it in items if not it["small"]], rnd.randint(1, 3))
        lines = [{"item_id": it["id"], "qty": q, "rate": round(it["price"] * rnd.uniform(0.98, 1.01))}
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
                pos.sale(db, "counter1", lines, 1000000, date=d)
                made["pos"] += 1
            except ErpError:
                pass
    for c in rnd.sample(cust, rnd.randint(1, 4)):                 # recovery
        acct.receipt(db, U, d, c, rnd.choice([50000, 75000, 100000, 150000, 250000]), "1100", "Recovery")
        made["receipts"] += 1
    acct.expense(db, U, d, "5350", rnd.choice([2500, 3000, 3500]), "1100", "Loading labour")
    made["expenses"] += 1
    if n == 1:
        acct.expense(db, U, d, "5400", 150000, "1100", "Shop rent"); made["expenses"] += 1
    if n == 20:
        acct.expense(db, U, d, "5500", 48000, "1100", "Electricity bill"); made["expenses"] += 1
    if n == DAYS - 2:
        acct.expense(db, U, d, "5300", 420000, "1100", "Staff salaries"); made["expenses"] += 1
db.commit()

print("Demo data ready in", PATH)
print("  %(sales)d credit sales, %(pos)d counter bills, %(receipts)d receipts, %(payments)d supplier payments, %(expenses)d expenses" % made)
shown = os.path.relpath(PATH, HERE) if PATH.startswith(HERE + os.sep) else PATH
print("  Start it:  ERP_DB=%s python3 server.py   then log in as demo / demo1234" % shown)
