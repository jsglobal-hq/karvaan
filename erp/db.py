"""Database layer. SQLite, money stored as integer paisa (no rounding errors)."""
import datetime as _dt
import os
import re
import sqlite3
from decimal import Decimal, ROUND_HALF_UP

class ErpError(Exception):
    """Business-rule error. Message is safe to show to the user."""

def to_milli(x):
    return int((Decimal(str(x or 0)) * 1000).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

def qn(m):
    return round((m or 0) / 1000, 3)

def to_paisa(x):
    return int((Decimal(str(x or 0)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

def rs(p):
    return round((p or 0) / 100, 2)

# ---------------------------------------------------------------- v14a: one set of books on two computers
# The shop server and the online site both make entries. So that the two never give the same number to two different rows,
# every new row gets an id above all ids the computer knows, ending in the computer's own mark (id % ID_MOD): 1 online, 2 shop.
# Ids below ID_FLOOR are the rows made before the shop server started (the same on both).
ID_MOD = 8
ID_FLOOR = 10_000_000
_INS = re.compile(r"^(\s*INSERT\s+(?:OR\s+[A-Za-z]+\s+)?INTO\s+)([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)(\s*VALUES\s*\()", re.I | re.S)


class Conn(sqlite3.Connection):
    """The database connection. With the shop server on (sync), a new row's id comes from site_id() inside the INSERT itself,
    so it is taken while the database is locked for writing (no two web workers can take the same id)."""
    _site_r = 0            # 0: ids as SQLite gives them; 1 online; 2 shop
    _site_tag = ""         # number series of this computer: "" online, "S" shop (SI-S00001 ...)

    def _has_id(self, t):
        c = self.__dict__.setdefault("_idt", {})
        if t not in c:
            cols = super().execute("PRAGMA table_info(%s)" % t).fetchall()
            pk = [x for x in cols if x[5]]
            c[t] = len(pk) == 1 and pk[0][1].lower() == "id" and (pk[0][2] or "").upper() == "INTEGER"
        return c[t]

    def _rw(self, sql):
        m = _INS.match(sql)
        if not m or m.group(2).startswith("sqlite_") or not self._has_id(m.group(2)):
            return sql
        cols = [x.strip().strip('"`[]').lower() for x in m.group(3).split(",")]
        if "id" in cols or not m.group(3).strip():
            return sql
        t = m.group(2)
        new_id = "MAX((((SELECT COALESCE(MAX(id),0) FROM %s)/%d)+1)*%d+%d, %d)" % (t, ID_MOD, ID_MOD, self._site_r, ID_FLOOR + self._site_r)
        return m.group(1) + t + "(id," + m.group(3) + ")" + m.group(4) + new_id + "," + sql[m.end():]

    def execute(self, sql, params=()):
        if self._site_r and sql.lstrip()[:6].upper() == "INSERT":
            sql = self._rw(sql)
        try:
            return super().execute(sql, params)
        except sqlite3.IntegrityError as e:
            if "SYNC_" in str(e):
                raise ErpError(_sync_msg(str(e))) from None
            raise

    def executemany(self, sql, seq):
        if self._site_r and sql.lstrip()[:6].upper() == "INSERT":
            sql = self._rw(sql)
        return super().executemany(sql, seq)

    def commit(self):
        if self._site_r and self.in_transaction:           # rows saved together are sent to the other computer together
            try:
                super().execute("UPDATE sync_local SET v=CAST(v AS INTEGER)+1 WHERE k='txn'")
            except sqlite3.Error:
                pass
        super().commit()


def _sync_msg(e):
    if "SYNC_OWNER" in e:
        other = "the shop server" if "shop" in e else "the online site"
        return ("This entry was made on %s. While the shop server and the online site are not connected, it can be voided or "
                "decided only there. Try again when they are connected (the green mark at the bottom shows it)." % other)
    if "SYNC_ID" in e:
        return "Could not save: the new row got no number of this computer (%s). Tell the developer." % e.split("SYNC_ID", 1)[1].strip()
    return e


def site_tag(db):
    """'' on the online site, 'S' on the shop server."""
    return getattr(db, "_site_tag", "") or ""


def seq_no(db, table, col, prefix, width, where="", args=()):
    """The next document number: PREFIX-000123 online, PREFIX-S00123 on the shop server (two series, so they never clash).
    where/args: extra filter of the series (for example doc_type=?)."""
    tag = site_tag(db)
    w = (" AND " + where) if where else ""
    if tag:
        head, wid = "%s-%s" % (prefix, tag), max(1, width - 1)
        n = db.execute("SELECT COUNT(*) FROM %s WHERE %s LIKE ?%s" % (table, col, w), (head + "%",) + tuple(args)).fetchone()[0] + 1
    else:
        head, wid = "%s-" % prefix, width
        n = db.execute("SELECT COUNT(*) FROM %s WHERE %s NOT LIKE ?%s" % (table, col, w), ("%s-S%%" % prefix,) + tuple(args)).fetchone()[0] + 1
    while True:
        num = "%s%0*d" % (head, wid, n)
        if not db.execute("SELECT 1 FROM %s WHERE %s=?" % (table, col), (num,)).fetchone():
            return num
        n += 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS setting(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS user(id INTEGER PRIMARY KEY, username TEXT UNIQUE, pw TEXT, role TEXT, active INTEGER DEFAULT 1, full_name TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS session(token TEXT PRIMARY KEY, user_id INT, expires TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, ts TEXT DEFAULT CURRENT_TIMESTAMP, username TEXT, action TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS account(id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT, type TEXT,
  parent_id INT, is_group INT DEFAULT 0, party_id INT, active INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS party(id INTEGER PRIMARY KEY, name TEXT UNIQUE, kind TEXT, phone TEXT DEFAULT '', city TEXT DEFAULT '',
  credit_days INT DEFAULT 0, credit_limit INT DEFAULT 0, account_id INT, active INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY, vno TEXT UNIQUE, vdate TEXT, vtype TEXT, narration TEXT DEFAULT '',
  ref_type TEXT, ref_id INT, voided INT DEFAULT 0, reversal_of INT, created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS journal_line(id INTEGER PRIMARY KEY, journal_id INT, account_id INT, debit INT DEFAULT 0,
  credit INT DEFAULT 0, due_date TEXT, memo TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS item(id INTEGER PRIMARY KEY, name TEXT, brand TEXT DEFAULT '', unit TEXT DEFAULT 'bag', weight_kg INT DEFAULT 0,
  sale_price INT DEFAULT 0, reorder_level INT DEFAULT 0, barcode TEXT DEFAULT '', active INT DEFAULT 1, category TEXT DEFAULT 'Goods');
CREATE TABLE IF NOT EXISTS godown(id INTEGER PRIMARY KEY, name TEXT UNIQUE, active INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS stock_doc(id INTEGER PRIMARY KEY, doc_type TEXT, ddate TEXT, note TEXT DEFAULT '', created_by TEXT, journal_id INT);
CREATE TABLE IF NOT EXISTS stock_move(id INTEGER PRIMARY KEY, item_id INT, godown_id INT, qty INT, value INT, mdate TEXT, doc_type TEXT, doc_id INT, note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_sm_item ON stock_move(item_id, godown_id);
CREATE TABLE IF NOT EXISTS invoice(id INTEGER PRIMARY KEY, doc_type TEXT, number TEXT UNIQUE, doc_date TEXT, party_id INT, godown_id INT, due_date TEXT,
  subtotal INT, discount INT DEFAULT 0, total INT, paid INT DEFAULT 0, cash_account TEXT, journal_id INT, status TEXT DEFAULT 'posted', narration TEXT DEFAULT '', created_by TEXT,
  ref_invoice_id INT, contract_id INT, from_chalan INT DEFAULT 0, kind_note TEXT DEFAULT '', credit_days INT, trip_id INT);
CREATE TABLE IF NOT EXISTS invoice_line(id INTEGER PRIMARY KEY, invoice_id INT, item_id INT, qty INT, rate INT, amount INT, net INT, cost INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS chalan(id INTEGER PRIMARY KEY, number TEXT UNIQUE, cdate TEXT, party_id INT, godown_id INT, vehicle TEXT DEFAULT '', driver TEXT DEFAULT '',
  contract_id INT, status TEXT DEFAULT 'open', invoice_id INT, journal_id INT, note TEXT DEFAULT '', created_by TEXT);
CREATE TABLE IF NOT EXISTS chalan_line(id INTEGER PRIMARY KEY, chalan_id INT, item_id INT, qty INT, rate INT DEFAULT 0, cost INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS contract(id INTEGER PRIMARY KEY, ctype TEXT, number TEXT UNIQUE, cdate TEXT, party_id INT, delivery_from TEXT, delivery_to TEXT,
  rate_type TEXT DEFAULT 'Ex mill', payment_terms TEXT DEFAULT '', terms TEXT DEFAULT '', status TEXT DEFAULT 'open', created_by TEXT);
CREATE TABLE IF NOT EXISTS contract_line(id INTEGER PRIMARY KEY, contract_id INT, item_id INT, qty INT, rate INT);
CREATE TABLE IF NOT EXISTS full_rate(id INTEGER PRIMARY KEY, item_name TEXT, rate INT, effective_from TEXT, changed_by TEXT);
CREATE TABLE IF NOT EXISTS trip(id INTEGER PRIMARY KEY, number TEXT UNIQUE, tdate TEXT, vehicle_id INT, mill_id INT, prate_type TEXT DEFAULT 'Ex mill', freight50 INT DEFAULT 5000,
  mill_credit_days INT, status TEXT DEFAULT 'draft', purchase_saved INT DEFAULT 0, godown_id INT DEFAULT 1, receiver TEXT DEFAULT '', remarks TEXT DEFAULT '',
  created_by TEXT, posted_by TEXT, posted_at TEXT);
CREATE TABLE IF NOT EXISTS trip_block(id INTEGER PRIMARY KEY, trip_id INT, party_id INT, is_store INT DEFAULT 0, rate_type TEXT DEFAULT 'Delivered', credit_days INT,
  saved INT DEFAULT 0, saved_at TEXT);
CREATE TABLE IF NOT EXISTS trip_line(id INTEGER PRIMARY KEY, trip_id INT, block_id INT, item_id INT, bags INT, cut INT DEFAULT 0, full INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS freight(id INTEGER PRIMARY KEY, fdate TEXT, vehicle_id INT, trip_id INT, route TEXT DEFAULT '', kg INT DEFAULT 0, amount INT,
  charge_to TEXT DEFAULT 'expense', party_id INT, journal_id INT, note TEXT DEFAULT '', status TEXT DEFAULT 'posted', created_by TEXT);
CREATE TABLE IF NOT EXISTS pdc(id INTEGER PRIMARY KEY, kind TEXT, party_id INT, cheque_no TEXT, bank TEXT DEFAULT '', amount INT, cheque_date TEXT,
  received_date TEXT, status TEXT DEFAULT 'pending', note TEXT DEFAULT '', journal_id INT, cleared_date TEXT, created_by TEXT);
CREATE INDEX IF NOT EXISTS ix_pdc_status ON pdc(status, cheque_date);
CREATE INDEX IF NOT EXISTS ix_jl_acc ON journal_line(account_id);
CREATE INDEX IF NOT EXISTS ix_jl_j ON journal_line(journal_id);
CREATE INDEX IF NOT EXISTS ix_j_date ON journal(vdate);
CREATE TABLE IF NOT EXISTS allocation(id INTEGER PRIMARY KEY, journal_id INT, bill_line_id INT, amount INT, created_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_alloc_j ON allocation(journal_id);
CREATE INDEX IF NOT EXISTS ix_alloc_b ON allocation(bill_line_id);
CREATE INDEX IF NOT EXISTS ix_inv_j ON invoice(journal_id);
CREATE INDEX IF NOT EXISTS ix_party_acc ON party(account_id);
CREATE TABLE IF NOT EXISTS pending(id INTEGER PRIMARY KEY, number TEXT UNIQUE, created_at TEXT DEFAULT CURRENT_TIMESTAMP, created_by TEXT, method TEXT, path TEXT,
  query TEXT DEFAULT '', body TEXT, label TEXT, summary TEXT, amount INT DEFAULT 0, edate TEXT, status TEXT DEFAULT 'pending', decided_by TEXT, decided_at TEXT,
  note TEXT DEFAULT '', result TEXT DEFAULT '', fingerprint TEXT, preview TEXT DEFAULT '', last_error TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_pending_status ON pending(status);
CREATE TABLE IF NOT EXISTS grn(id INTEGER PRIMARY KEY, number TEXT UNIQUE, gdate TEXT, party_id INT, godown_id INT, vehicle TEXT DEFAULT '', driver TEXT DEFAULT '',
  bilty TEXT DEFAULT '', note TEXT DEFAULT '', status TEXT DEFAULT 'open', invoice_id INT, journal_id INT, contract_id INT, created_by TEXT);
CREATE TABLE IF NOT EXISTS grn_line(id INTEGER PRIMARY KEY, grn_id INT, item_id INT, qty INT, rate INT, value INT);
CREATE TABLE IF NOT EXISTS price_history(id INTEGER PRIMARY KEY, item_id INT, old INT, new INT, changed_by TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP, note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_ph_item ON price_history(item_id);
"""

TYPES = ("asset", "liability", "equity", "income", "expense")
DEBIT_NORMAL = ("asset", "expense")

# code, name, type, parent code, is_group
COA = [
 ("1000","Assets","asset",None,1),("1100","Cash in Hand","asset","1000",0),("1200","Bank Accounts","asset","1000",1),
 ("1210","Main Bank","asset","1200",0),("1300","Accounts Receivable (Customers)","asset","1000",1),
 ("1400","Inventory","asset","1000",1),("1410","Godown Stock","asset","1400",0),("1420","Trip Stock (on truck)","asset","1400",0),("1430","Goods Delivered Not Yet Invoiced","asset","1400",0),
 ("1500","Advances and Deposits","asset","1000",0),("1550","Advance Income Tax","asset","1000",0),("1600","Fixed Assets","asset","1000",0),
 ("2000","Liabilities","liability",None,1),("2100","Accounts Payable (Suppliers)","liability","2000",1),
 ("2150","Transporters Payable (Vehicles)","liability","2000",1),("2200","Other Payables","liability","2000",0),("2250","Goods Received Not Yet Billed","liability","2000",0),("2300","Loans","liability","2000",0),
 ("3000","Equity","equity",None,1),("3100","Capital","equity","3000",0),("3200","Drawings","equity","3000",0),
 ("3300","Opening Balance Equity","equity","3000",0),
 ("4000","Income","income",None,1),("4100","Sales","income","4000",0),("4200","Other Income","income","4000",0),("4300","Discount Received","income","4000",0),
 ("5000","Expenses","expense",None,1),("5100","Cost of Goods Sold","expense","5000",0),("5200","Freight and Transport","expense","5000",0),
 ("5300","Salaries and Wages","expense","5000",0),("5400","Rent","expense","5000",0),("5500","Electricity and Utilities","expense","5000",0),
 ("5600","Loading and Unloading","expense","5000",0),("5700","Other Expenses","expense","5000",0),
 ("5800","Stock Adjustment and Variance","expense","5000",0),("5900","Bank Charges and Bounced Cheque Fees","expense","5000",0),
]
PARTY_PARENT = {"customer": "1300", "supplier": "2100", "transporter": "2150"}

def connect(path=":memory:"):
    db = sqlite3.connect(path, check_same_thread=False, factory=Conn)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    if path != ":memory:":
        db.execute("PRAGMA journal_mode=" + ("WAL" if os.environ.get("ERP_WAL", "1") == "1" else "DELETE"))
    db.execute("PRAGMA busy_timeout=10000")
    db.executescript(SCHEMA)
    site_load(db)                                       # v14a: before any row is added (new rows take this computer's ids)
    if not db.execute("SELECT 1 FROM account").fetchone():
        for code, name, typ, parent, grp in COA:
            pid = None
            if parent: pid = db.execute("SELECT id FROM account WHERE code=?", (parent,)).fetchone()[0]
            db.execute("INSERT INTO account(code,name,type,parent_id,is_group) VALUES(?,?,?,?,?)", (code, name, typ, pid, grp))
        db.commit()
    for code, name, typ, parent, grp in COA:           # upgrade older databases with accounts added later
        if not db.execute("SELECT 1 FROM account WHERE code=?", (code,)).fetchone():
            pid = db.execute("SELECT id FROM account WHERE code=?", (parent,)).fetchone()[0] if parent else None
            db.execute("INSERT INTO account(code,name,type,parent_id,is_group) VALUES(?,?,?,?,?)", (code, name, typ, pid, grp))
    icols = [r[1] for r in db.execute("PRAGMA table_info(invoice)")]
    for col in ("credit_days INT", "trip_id INT", "adv_tax_rate INT DEFAULT 0", "adv_tax INT DEFAULT 0", "include_tp INT DEFAULT 1", "vendor_inv TEXT DEFAULT ''",
                "ntn TEXT DEFAULT ''", "pi_v INT DEFAULT 0"):
        if col.split()[0] not in icols: db.execute("ALTER TABLE invoice ADD COLUMN " + col)
    lcols = [r[1] for r in db.execute("PRAGMA table_info(invoice_line)")]
    for col in ("gross INT DEFAULT 0", "disc_pct INT DEFAULT 0", "disc INT DEFAULT 0", "gst_rate INT DEFAULT 0", "gst INT DEFAULT 0", "fed_rate INT DEFAULT 0", "fed INT DEFAULT 0",
                "spd_pct INT DEFAULT 0", "spd INT DEFAULT 0", "adv_tax INT DEFAULT 0", "sale_price INT DEFAULT 0", "old_sale INT DEFAULT 0", "mrp INT DEFAULT 0",
                "last_tp INT DEFAULT 0", "last_date TEXT DEFAULT ''", "gst_mrp INT DEFAULT 0", "gst_incl INT DEFAULT 0", "credit_days INT",
                "disc_amt INT DEFAULT 0"):
        if col.split()[0] not in lcols: db.execute("ALTER TABLE invoice_line ADD COLUMN " + col)
    if "mrp" not in [r[1] for r in db.execute("PRAGMA table_info(item)")]: db.execute("ALTER TABLE item ADD COLUMN mrp INT DEFAULT 0")
    if "ntn" not in [r[1] for r in db.execute("PRAGMA table_info(party)")]: db.execute("ALTER TABLE party ADD COLUMN ntn TEXT DEFAULT ''")
    if "approved_by" not in [r[1] for r in db.execute("PRAGMA table_info(journal)")]:
        db.execute("ALTER TABLE journal ADD COLUMN approved_by TEXT")
    if "category" not in [r[1] for r in db.execute("PRAGMA table_info(item)")]:
        db.execute("ALTER TABLE item ADD COLUMN category TEXT DEFAULT 'Goods'")
    if not db.execute("SELECT 1 FROM godown").fetchone():
        db.execute("INSERT INTO godown(name) VALUES('Main Store')"); db.execute("INSERT INTO godown(name) VALUES('Godown 1')")
    db.commit()
    return db


def site_load(db):
    """v14a: which computer this database is (set by the sync module and the shop server setup)."""
    try:
        r = db.execute("SELECT v FROM sync_local WHERE k='site'").fetchone()
    except sqlite3.Error:
        r = None
    s = (r[0] if r else "") or ""
    db._site_r = {"O": 1, "S": 2}.get(s, 0)
    db._site_tag = "S" if s == "S" else ""
    return s

def local_ts(s):
    """v11v: times saved by SQLite (CURRENT_TIMESTAMP) are UTC; screens show them in Pakistan time (the server's local time)."""
    if not s:
        return s
    try:
        t = _dt.datetime.strptime(str(s)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(tzinfo=_dt.timezone.utc).astimezone()
        return t.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return s

def setting(db, k, default=""):
    r = db.execute("SELECT v FROM setting WHERE k=?", (k,)).fetchone()
    return r[0] if r else default

def set_setting(db, k, v):
    db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES(?,?)", (k, str(v)))
    db.commit()

def audit(db, user, action, detail=""):
    db.execute("INSERT INTO audit(username,action,detail) VALUES(?,?,?)", (user, action, detail))
