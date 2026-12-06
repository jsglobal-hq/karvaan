"""v12q: stock count - a short count list every day for the store manager, blind counting, checking and leakage report.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

Every morning (the first time anyone opens the ERP that day) a count list is made for each godown: the items whose stock looks
wrong come first (stock below zero, a difference at the last count, a sale bill deleted, sale returns, a hand adjustment, an item
that sells every week but did not sell for 7 days), then the items that are due by their class (A: fast and costly items, every
7 days; B: every 30; C: every 90), then one or two surprise items. The list goes to the people who count (the store manager) as
work in My work, with a notification.

The counter sees only the items, never the stock in the books (blind count). Each count keeps the book stock at that moment.
The owner / manager checks the sheet: book stock, counted, difference and its value. Big differences can be sent back for a
second count. Posting makes one stock adjustment for the differences (Stock adjustment and variance), so the books follow the
shelf. An item sold before its purchase bill was entered is not adjusted: the purchase bill must be entered first.
The leakage report shows the shortage and extra found by the counts, by item, company, godown and counter, and as a % of sales."""
import datetime as dt
import json
import random
from decimal import Decimal
from html import escape as e

from .db import ErpError, rs, qn, audit, setting, local_ts, seq_no
from . import inventory as I

_G = {}
CLASS_DAYS = {"A": 7, "B": 30, "C": 90}
BELOW_ZERO = 300                                       # stock below zero always comes first


def _db():
    return _G["DB"]


def _today():
    return dt.date.today().isoformat()


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _days_ago(n):
    return (dt.date.today() - dt.timedelta(days=n)).isoformat()


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS count_sheet(id INTEGER PRIMARY KEY, number TEXT UNIQUE, cdate TEXT, godown_id INT, kind TEXT DEFAULT 'daily',
  status TEXT DEFAULT 'open', assigned TEXT DEFAULT '', title TEXT DEFAULT '', created_by TEXT, created_at TEXT, submitted_by TEXT DEFAULT '',
  submitted_at TEXT DEFAULT '', posted_by TEXT DEFAULT '', posted_at TEXT DEFAULT '', adjust_doc INT, note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_count_sheet_s ON count_sheet(status, godown_id);
CREATE TABLE IF NOT EXISTS count_line(id INTEGER PRIMARY KEY, sheet_id INT, item_id INT, reason TEXT DEFAULT '', score INT DEFAULT 0, abc TEXT DEFAULT '',
  counted INT, counted_by TEXT DEFAULT '', counted_at TEXT DEFAULT '', sys_qty INT, move_id INT, first_count INT, first_by TEXT DEFAULT '',
  recount INT DEFAULT 0, diff INT, value INT, status TEXT DEFAULT '', note TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_count_line_s ON count_line(sheet_id);
CREATE INDEX IF NOT EXISTS ix_count_line_i ON count_line(item_id);
CREATE TABLE IF NOT EXISTS count_pack(item_id INTEGER PRIMARY KEY, per_pack INT, updated_by TEXT DEFAULT '', updated_at TEXT DEFAULT '');
""")
    cols = {r[1] for r in db.execute("PRAGMA table_info(count_line)")}
    if "how" not in cols:
        db.execute("ALTER TABLE count_line ADD COLUMN how TEXT DEFAULT ''")
    db.commit()


# ---------------------------------------------------------------- full packs and loose: how an item is counted
def mode(it):
    """bagkg: full bags + loose kg (bag weight known); bag: bags only; kg: full bags / tins x kg in one + loose kg;
    carton: full cartons + loose pieces (pieces in one carton); piece (piece, tin, packet): full cartons x pieces in one + loose pieces."""
    u = (it["unit"] or "").lower()
    if u == "bag":
        return "bagkg" if it["weight_kg"] else "bag"
    if u == "kg":
        return "kg"
    if u == "carton":
        return "carton"
    return "piece"


def labels(it):
    """The words on the two boxes (full, loose) and the pack-size box."""
    m = mode(it)
    if m == "bagkg":
        return ("Full bags", "Loose kg", "")
    if m == "bag":
        return ("Bags", "", "")
    if m == "kg":
        return ("Full bags / tins", "Loose kg", "kg in one")
    if m == "carton":
        return ("Full cartons", "Loose pieces", "pieces in one carton")
    u = (it["unit"] or "piece").lower()
    u = u if u in ("tin", "packet") else "piece"
    return ("Full cartons", "Loose %ss" % u, "%ss in one carton" % u)


def per_pack(db, iid):
    r = db.execute("SELECT per_pack FROM count_pack WHERE item_id=?", (iid,)).fetchone()
    return r[0] / 1000 if r and r[0] else None


def _dec(x, what):
    try:
        v = Decimal(str(x if x not in (None, "") else 0).replace(",", "").strip())
    except Exception:
        raise ErpError("%s: type a number" % what)
    if v < 0:
        raise ErpError("%s cannot be below zero" % what)
    if v > 10000000:
        raise ErpError("%s is too big" % what)
    return v


def counted_qty(db, user, it, b):
    """The count in the item's own unit (milli) from full packs and loose; the pack size is remembered for the next count."""
    if b.get("qty") not in (None, "") and b.get("full") in (None, "") and b.get("loose") in (None, ""):
        q = _dec(b.get("qty"), "Count")
        return int(q * 1000), "%s" % (q.normalize() if q else 0)
    m = mode(it)
    lb = labels(it)
    full, loose = _dec(b.get("full"), lb[0]), _dec(b.get("loose"), lb[1] or "Loose")
    pp = None
    if m in ("kg", "carton", "piece"):
        need = full if m in ("kg", "piece") else loose
        if b.get("per_pack") not in (None, ""):
            pp = _dec(b.get("per_pack"), lb[2].capitalize())
        elif need:
            pp = Decimal(str(per_pack(db, it["id"]) or 0))
        if need and not pp:
            raise ErpError("%s: type how many %s" % (_label(it), lb[2]))
        if pp:
            db.execute("INSERT OR REPLACE INTO count_pack(item_id,per_pack,updated_by,updated_at) VALUES(?,?,?,?)", (it["id"], int(pp * 1000), user, _now()))
    f = lambda d: str(d.normalize()) if d != d.to_integral() else str(int(d))
    u = lb[1].split()[-1] if lb[1] else ""
    def two(a, an, b_, bn):                            # "3 bags + 5 kg", "3 bags", "5 kg"
        if a and b_:
            return "%s %s + %s %s" % (f(a), an, f(b_), bn)
        return "%s %s" % (f(b_), bn) if b_ else "%s %s" % (f(a), an)
    if m == "bagkg":
        q = full + loose / Decimal(it["weight_kg"])
        how = two(full, "bags", loose, "kg")
    elif m == "bag":
        q = full + loose
        how = "%s bags" % f(q)
    elif m == "carton":
        q = full + (loose / pp if loose else 0)
        how = two(full, "cartons", loose, "pieces") + (" (%s in one)" % f(pp) if pp and loose else "")
    elif m == "kg":
        q = full * (pp or 0) + loose
        how = two(full, "x %s kg" % f(pp or Decimal(0)), loose, "kg")
    else:
        q = full * (pp or 0) + loose
        how = two(full, "cartons x %s" % f(pp or Decimal(0)), loose, u)
    return int((q * 1000).quantize(Decimal("1"))), how


# ---------------------------------------------------------------- settings
def conf(db):
    def num(k, d):
        try:
            return max(0, int(float(setting(db, k, d) or d)))
        except ValueError:
            return int(d)
    return {"on": setting(db, "sc_on", "1") != "0", "users": [u for u in (setting(db, "sc_users", "") or "").split(",") if u],
            "godowns": [int(x) for x in (setting(db, "sc_godowns", "") or "").split(",") if x.strip().isdigit()],
            "per_day": num("sc_per_day", "20") or 20, "days": setting(db, "sc_days", "0123456"),
            "A": num("sc_a", "7") or 7, "B": num("sc_b", "30") or 30, "C": num("sc_c", "90") or 90}


def tanks(db):
    try:
        return {r[0] for r in db.execute("SELECT godown_id FROM oil_tank")}
    except Exception:
        return set()


def count_godowns(db, c=None):
    c = c or conf(db)
    gs = [dict(r) for r in db.execute("SELECT id, name FROM godown WHERE active=1 ORDER BY id")]
    if c["godowns"]:
        return [g for g in gs if g["id"] in c["godowns"]]
    tk = tanks(db)
    return [g for g in gs if g["id"] not in tk]


def counters(db, c=None):
    """The people who count: chosen in Stock count settings, else every store keeper, else the managers, else the owner / admin."""
    c = c or conf(db)
    act = {r["username"]: r["role"] for r in db.execute("SELECT username, role FROM user WHERE active=1")}
    if c["users"]:
        u = [x for x in c["users"] if x in act]
        if u:
            return u
    for roles in (("store",), ("manager",), ("owner", "admin")):
        u = sorted(n for n, r in act.items() if set(str(r or "").split("+")) & set(roles))      # v12y: a user can have several roles
        if u:
            return u
    return []


def save_conf(db, user, b):
    users = [str(x).strip().lower() for x in (b.get("users") or []) if str(x).strip()]
    act = {r[0] for r in db.execute("SELECT username FROM user WHERE active=1")}
    bad = [u for u in users if u not in act]
    if bad:
        raise ErpError("User not found: " + ", ".join(bad))
    gds = [int(x) for x in (b.get("godowns") or [])]
    for g in gds:
        I._godown(db, g)
    try:
        per = int(b.get("per_day") or 20)
        a, bb, cc = (int(b.get(k) or d) for k, d in (("A", 7), ("B", 30), ("C", 90)))
    except (TypeError, ValueError):
        raise ErpError("Numbers only")
    if not 1 <= per <= 300:
        raise ErpError("Items a day must be from 1 to 300")
    if not (1 <= a <= 365 and 1 <= bb <= 365 and 1 <= cc <= 365):
        raise ErpError("Days must be from 1 to 365")
    days = "".join(sorted({str(d) for d in (b.get("days") or []) if str(d) in "0123456"}))
    for k, v in (("sc_on", "1" if b.get("on", True) else "0"), ("sc_users", ",".join(users)), ("sc_godowns", ",".join(map(str, gds))),
                 ("sc_per_day", per), ("sc_days", days), ("sc_a", a), ("sc_b", bb), ("sc_c", cc)):
        db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES(?,?)", (k, str(v)))
    audit(db, user, "count.settings", f"users {','.join(users) or '(default)'}, {per} a day, A {a} B {bb} C {cc}")
    db.commit()
    return api_conf_data(db)


def api_conf_data(db):
    c = conf(db)
    return {"conf": c, "counters_now": counters(db, c), "godowns_now": [g["id"] for g in count_godowns(db, c)],
            "users": [{"username": r["username"], "role": r["role"], "full_name": r["full_name"] or ""}
                      for r in db.execute("SELECT username, role, full_name FROM user WHERE active=1 ORDER BY username")],
            "godowns": [dict(r) for r in db.execute("SELECT id, name FROM godown WHERE active=1 ORDER BY id")], "tanks": sorted(tanks(db))}


# ---------------------------------------------------------------- which items to count
def classify(db):
    """A / B / C by sale value of the last 90 days: A = the items making the first 70% of sales, B the next 20%, C the rest."""
    rows = db.execute("SELECT l.item_id, SUM(COALESCE(l.net, l.amount, 0)) v FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id "
                      "WHERE i.doc_type='SI' AND i.status='posted' AND i.doc_date>=? GROUP BY l.item_id ORDER BY v DESC", (_days_ago(90),)).fetchall()
    tot = sum(max(r["v"] or 0, 0) for r in rows) or 1
    out, run = {}, 0
    for r in rows:
        if (r["v"] or 0) <= 0:
            continue
        out[r["item_id"]] = "A" if run < tot * 0.7 else "B" if run < tot * 0.9 else "C"
        run += r["v"]
    return out


def _open_short(db, gid=None):
    try:
        q = "SELECT DISTINCT s.item_id FROM short_sale s JOIN invoice i ON i.id=s.invoice_id WHERE s.status='open' AND i.status='posted'"
        return {r[0] for r in db.execute(q + (" AND s.godown_id=?" if gid else ""), (gid,) if gid else ())}
    except Exception:
        return set()


def _stock(db, gid):
    return {r[0]: r[1] for r in db.execute("SELECT m.item_id, SUM(m.qty) FROM stock_move m JOIN item it ON it.id=m.item_id WHERE it.active=1 AND m.godown_id=? "
                                           "GROUP BY m.item_id", (gid,))}


def _last_counted(db, gid):
    return {r[0]: r[1] for r in db.execute("SELECT l.item_id, MAX(substr(l.counted_at,1,10)) FROM count_line l JOIN count_sheet s ON s.id=l.sheet_id "
                                           "WHERE s.godown_id=? AND s.status<>'cancelled' AND l.counted IS NOT NULL GROUP BY l.item_id", (gid,))}


def risks(db, gid, stock, abc, last=None):
    """Items whose stock looks wrong, with a score and the reasons (shown to the owner, not to the counter).
    Only what happened since the item was last counted in this godown counts (an older deleted bill was already checked)."""
    R = {}
    last = last if last is not None else _last_counted(db, gid)

    def add(iid, pts, why):
        s, w = R.get(iid, (0, []))
        R[iid] = (s + pts, w + [why])

    def after(iid, day):
        return (day or "") >= last.get(iid, "")
    d30, d7 = _days_ago(30), _days_ago(7)
    short = _open_short(db, gid)
    for iid, q in stock.items():
        if q < 0 and iid not in short:
            add(iid, BELOW_ZERO, "Stock below zero in the books")
    # last count of the item in this godown had a difference
    for r in db.execute("SELECT l.item_id, l.diff, l.status FROM count_line l JOIN count_sheet s ON s.id=l.sheet_id WHERE s.godown_id=? AND s.status='posted' "
                        "AND l.id IN (SELECT MAX(l2.id) FROM count_line l2 JOIN count_sheet s2 ON s2.id=l2.sheet_id WHERE s2.godown_id=? AND s2.status='posted' "
                        "AND l2.counted IS NOT NULL GROUP BY l2.item_id) AND s.posted_at>=?", (gid, gid, _days_ago(60))):
        if r["diff"]:
            add(r["item_id"], 60, "Difference at the last count")

    def events(q, a):
        n = {}
        for r in db.execute(q, a):
            if after(r[0], r[1]):
                n[r[0]] = n.get(r[0], 0) + 1
        return n
    for iid, n in events("SELECT DISTINCT l.item_id, i.doc_date, i.id FROM invoice i JOIN invoice_line l ON l.invoice_id=i.id WHERE i.doc_type='SI' AND i.status='void' "
                         "AND i.doc_date>=? AND (i.godown_id=? OR i.godown_id IS NULL)", (d30, gid)).items():
        add(iid, min(40 * n, 80), "Sale bill deleted (%d)" % n)
    for iid, n in events("SELECT DISTINCT l.item_id, i.doc_date, i.id FROM invoice i JOIN invoice_line l ON l.invoice_id=i.id WHERE i.doc_type='SR' AND i.status='posted' "
                         "AND i.doc_date>=? AND (i.godown_id=? OR i.godown_id IS NULL)", (d30, gid)).items():
        add(iid, min(20 * n, 40), "Sale return (%d)" % n)
    for iid in events("SELECT item_id, mdate FROM stock_move WHERE doc_type='ADJ' AND godown_id=? AND mdate>=? AND COALESCE(note,'') NOT LIKE 'Stock count%'",
                      (gid, d30)):
        add(iid, 30, "Stock adjusted by hand")
    sold7 = {r[0] for r in db.execute("SELECT DISTINCT l.item_id FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE i.doc_type='SI' AND i.status='posted' "
                                      "AND i.doc_date>=?", (d7,))}
    sold37 = {r[0] for r in db.execute("SELECT DISTINCT l.item_id FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE i.doc_type='SI' AND i.status='posted' "
                                       "AND i.doc_date>=? AND i.doc_date<?", (_days_ago(37), d7))}
    for iid, q in stock.items():
        if q > 0 and abc.get(iid) == "A" and iid in sold37 and iid not in sold7 and after(iid, d7):
            add(iid, 35, "Sells every week, no sale for 7 days")
    for iid in events("SELECT DISTINCT item_id, mdate FROM stock_move WHERE doc_type='TR' AND godown_id=? AND mdate>=?", (gid, d7)):
        add(iid, 10, "Godown transfer this week")
    return R


def pick(db, gid, n, c=None, today=None):
    """[(item_id, reason, score, abc)] for today's list of this godown: risky items first, then the items due, then a surprise or two."""
    c = c or conf(db)
    today = today or _today()
    stock = _stock(db, gid)
    short = _open_short(db, gid)
    abc = classify(db)
    last = _last_counted(db, gid)
    R = risks(db, gid, stock, abc, last)
    t0 = dt.date.fromisoformat(today)

    def since(iid):
        d = last.get(iid)
        return (t0 - dt.date.fromisoformat(d)).days if d else None
    chosen, out = set(), []
    for iid, (score, why) in sorted(R.items(), key=lambda kv: -kv[1][0]):
        if len(out) >= n:
            break
        if iid in short or iid not in stock or score < 25:
            continue
        s = since(iid)
        if s is not None and s < 3 and score < BELOW_ZERO:
            continue                                   # counted a day or two ago: not again so soon
        chosen.add(iid); out.append((iid, ", ".join(why), score, abc.get(iid, "C")))
    keep = 2 if n >= 10 else 0
    due = []
    for iid, q in stock.items():
        if iid in chosen or iid in short or q <= 0:
            continue
        k = abc.get(iid, "C")
        s = since(iid)
        if s is None:
            due.append((3.0 + {"A": 2, "B": 1, "C": 0}[k], iid, k, "Never counted"))
        elif s >= c[k]:
            due.append((s / c[k] * {"A": 3, "B": 2, "C": 1}[k], iid, k, "Class %s: count every %d days, last %d days ago" % (k, c[k], s)))
    due.sort(key=lambda x: (-x[0], x[1]))
    for w, iid, k, why in due:
        if len(out) >= n - keep:
            break
        chosen.add(iid); out.append((iid, why, 0, k))
    rnd = random.Random("%s-%s" % (today, gid))
    pool = sorted(iid for iid, q in stock.items() if q > 0 and iid not in chosen and iid not in short and abc.get(iid) in ("A", "B") and (since(iid) is None or since(iid) >= 7))
    rnd.shuffle(pool)
    for iid in pool:
        if len(out) >= n:
            break
        chosen.add(iid); out.append((iid, "Surprise check", 0, abc.get(iid, "C")))
    if len(out) < n:                                   # still room: more of the items due
        for w, iid, k, why in due:
            if len(out) >= n:
                break
            if iid not in chosen:
                chosen.add(iid); out.append((iid, why, 0, k))
    return out


def _number(db):
    return seq_no(db, "count_sheet", "number", "CS", 6)


def make_sheet(db, user, gid, kind, items, assigned, title="", commit=True):
    if not items:
        raise ErpError("No items to count in this godown")
    num = _number(db)
    sid = db.execute("INSERT INTO count_sheet(number,cdate,godown_id,kind,status,assigned,title,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                     (num, _today(), gid, kind, "open", ",".join(assigned), title, user, _now())).lastrowid
    for iid, why, score, k in items:
        db.execute("INSERT INTO count_line(sheet_id,item_id,reason,score,abc) VALUES(?,?,?,?,?)", (sid, iid, why, score, k))
    audit(db, user, "count.list", f"{num} {kind} {len(items)} items")
    if commit:
        db.commit()
    return sid


# ---------------------------------------------------------------- v18i: the evening list of the main goods
# Manesh, 20-11-2026: "stock counting wala kam subha ki jgah sham 7 bje ke baad ajae kam bnd krke daily apna stock update kare ...
# retail khtm krdi hai ... main dealing atta cheeni ghee oil rice daal mein hai ye cheezein wo daily stock mein daale".
# The daily list is made after sc_hour (setting, default 19:00) and holds every main-goods item with stock in that godown, the
# risky ones first. Setting sc_main=0 brings back the old mixed list (pick); sc_main_re can change which names count as main goods.
SC_HOUR = "19:00"
MAIN_RE = (r"\b(ATTA|AATA|MAIDA|FINE|SUJI|SOOJI|CHOKAR|BRAN|SUGAR|CHEENI|CHINI|GHEE|BANASPATI|OIL|OLEIN|CANOLA|SARSO|RICE|CHAWAL"
           r"|DAL|DAAL|DALL|CHANA|MASOOR|MOONG|MASH|LOBIA|RAJMA|BESAN)\b")
NOT_MAIN_RE = (r"HAIR|BABY|BODY|MASSAGE|ALMOND|COCONUT|AMLA|JASMINE|LOTION|SHAMPOO|SOAP|MASALA|BISCUIT|NOODLE|CHIPS|SNACK|NIMKO"
               r"|CHAAT|SAUCE|SEED|ENGINE|MOTOR|LAMP|\bRS[-: ]?\d")


def main_only(db):
    return str(setting(db, "sc_main", "1") or "1").strip() != "0"


def is_main(name, db=None):
    import re
    s = str(name or "").upper()
    inc = (setting(db, "sc_main_re", "") if db is not None else "") or MAIN_RE
    return bool(re.search(inc, s)) and not re.search(NOT_MAIN_RE, s)


def pick_main(db, gid, c=None, today=None):
    """[(item_id, reason, score, abc)]: every main-goods item with stock in this godown, the risky ones first."""
    stock = _stock(db, gid)
    short = _open_short(db, gid)
    abc = classify(db)
    R = risks(db, gid, stock, abc, _last_counted(db, gid))
    names = {r[0]: r[1] for r in db.execute("SELECT id, name FROM item WHERE active=1")}
    out = []
    for iid, q in stock.items():
        if iid in short or iid not in names or not is_main(names[iid], db):
            continue
        score, why = R.get(iid, (0, []))
        if q <= 0 and score < BELOW_ZERO:
            continue
        out.append((iid, ", ".join(why) or "Daily count (main goods)", score, abc.get(iid, "C")))
    out.sort(key=lambda x: (-x[2], names.get(x[0], "")))
    return out


def ensure_today(db, force=False, user="ERP"):
    """Make today's count lists (once a day). An older daily list of a godown still being counted is not doubled."""
    c = conf(db)
    td = _today()
    if not force and dt.datetime.now().strftime("%H:%M") < (str(setting(db, "sc_hour", SC_HOUR) or SC_HOUR).strip() or SC_HOUR):
        return 0                                           # v18i: the list comes in the evening, after the day's work
    if not force:
        if not c["on"] or setting(db, "sc_made", "") == td:
            return 0
        db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('sc_made',?)", (td,)); db.commit()
        if str(dt.date.today().weekday()) not in (c["days"] or ""):
            return 0
    who = counters(db, c)
    made = 0
    for g in count_godowns(db, c):
        if not force:                                      # an older daily list nobody started is replaced by today's (the risky items come again)
            for o in db.execute("SELECT s.id FROM count_sheet s WHERE s.godown_id=? AND s.kind='daily' AND s.status='open' AND s.cdate<? AND NOT EXISTS "
                                "(SELECT 1 FROM count_line l WHERE l.sheet_id=s.id AND (l.counted IS NOT NULL OR l.recount=1))", (g["id"], td)).fetchall():
                db.execute("UPDATE count_sheet SET status='cancelled', note=? WHERE id=?", ("Not counted. A new list was made on " + td, o[0]))
        if db.execute("SELECT 1 FROM count_sheet WHERE godown_id=? AND kind='daily' AND status='open'" + ("" if force else " AND cdate<?"),
                      (g["id"],) if force else (g["id"], td)).fetchone():
            continue                                       # yesterday's list is still being counted
        if not force and db.execute("SELECT 1 FROM count_sheet WHERE godown_id=? AND kind='daily' AND cdate=? AND status<>'cancelled'", (g["id"], td)).fetchone():
            continue
        items = pick_main(db, g["id"], c, td) if main_only(db) else pick(db, g["id"], c["per_day"], c, td)
        if not items:
            continue
        make_sheet(db, user, g["id"], "daily", items, who, "Daily count " + g["name"], commit=False)
        made += 1
    db.commit()
    return made


# ---------------------------------------------------------------- sheets
def _sheet(db, sid):
    s = db.execute("SELECT s.*, g.name gname FROM count_sheet s LEFT JOIN godown g ON g.id=s.godown_id WHERE s.id=?", (int(sid),)).fetchone()
    if not s:
        raise ErpError("Count list not found")
    return s


def _label(r):
    return (("%s %s" % (r["name"], r["brand"] or "")).strip() + (" %s kg" % r["weight_kg"] if r["weight_kg"] else ""))


def _can_count(user, s, P):
    return "approve" in P or user["username"] in (s["assigned"] or "").split(",")


def _perms(user):
    from . import auth
    return auth.ROLES.get(user.get("role"), set())


def _sees(P):
    """v12w: the owner / manager, and the purchaser and accountant (countview) see the count results (plus / minus)."""
    return "approve" in P or "countview" in P


def sheets(db, user, status=None, all_=False):
    P = _perms(user)
    q = ("SELECT s.*, g.name gname, (SELECT COUNT(*) FROM count_line WHERE sheet_id=s.id) n, (SELECT COUNT(*) FROM count_line WHERE sheet_id=s.id AND counted IS NOT NULL) done, "
         "(SELECT COUNT(*) FROM count_line WHERE sheet_id=s.id AND recount=1 AND counted IS NULL) again FROM count_sheet s LEFT JOIN godown g ON g.id=s.godown_id")
    a = []
    if status:
        q += " WHERE s.status IN (%s)" % ",".join("?" * len(status.split(","))); a += status.split(",")
    q += " ORDER BY s.id DESC LIMIT 200"
    out = []
    for r in db.execute(q, a):
        if not (all_ and _sees(P)) and not _can_count(user, r, P):
            continue
        out.append({"id": r["id"], "number": r["number"], "date": r["cdate"], "godown": r["gname"], "godown_id": r["godown_id"], "kind": r["kind"], "status": r["status"],
                    "assigned": [x for x in (r["assigned"] or "").split(",") if x], "title": r["title"], "items": r["n"], "counted": r["done"], "again": r["again"],
                    "late": r["status"] == "open" and r["cdate"] < _today(), "submitted_by": r["submitted_by"], "posted_by": r["posted_by"],
                    "posted_at": (r["posted_at"] or "")[:16]})
    return out


def sheet_for_counter(db, user, sid):
    """What the counter sees: the items only, never the book stock."""
    s = _sheet(db, sid)
    P = _perms(user)
    if not _can_count(user, s, P):
        raise ErpError("This count list is given to " + (s["assigned"] or "someone else"))
    lines = [{"id": r["id"], "item_id": r["item_id"], "item": _label(r), "barcode": r["barcode"] or "", "unit": r["unit"] or "", "weight_kg": r["weight_kg"] or 0,
              "counted": qn(r["counted"]) if r["counted"] is not None else None, "again": bool(r["recount"]) and r["counted"] is None,
              "mode": mode(r), "labels": labels(r), "per_pack": per_pack(db, r["item_id"]), "how": r["how"] or ""}
             for r in db.execute("SELECT l.*, it.name, it.brand, it.weight_kg, it.unit, it.barcode FROM count_line l JOIN item it ON it.id=l.item_id "
                                 "WHERE l.sheet_id=? ORDER BY l.recount DESC, it.name, it.brand, it.weight_kg", (s["id"],))]
    return {"id": s["id"], "number": s["number"], "date": s["cdate"], "godown": s["gname"], "godown_id": s["godown_id"], "status": s["status"], "kind": s["kind"],
            "title": s["title"], "lines": lines, "counted": sum(1 for l in lines if l["counted"] is not None), "total": len(lines)}


def save_line(db, user, sid, b):
    s = _sheet(db, sid)
    if s["status"] != "open":
        raise ErpError("This count list is already sent for checking" if s["status"] == "submitted" else "This count list is closed")
    if not _can_count(user, s, _perms(user)):
        raise ErpError("This count list is given to " + (s["assigned"] or "someone else"))
    if b.get("line_id"):
        l = db.execute("SELECT * FROM count_line WHERE id=? AND sheet_id=?", (int(b["line_id"]), s["id"])).fetchone()
        if not l:
            raise ErpError("Line not found")
        it = I._item(db, l["item_id"])
    else:
        try:
            it = I._item(db, int(b.get("item_id")))
        except (TypeError, ValueError):
            raise ErpError("Choose the item")
        l = db.execute("SELECT * FROM count_line WHERE sheet_id=? AND item_id=?", (s["id"], it["id"])).fetchone()
        if not l:
            lid = db.execute("INSERT INTO count_line(sheet_id,item_id,reason,abc) VALUES(?,?,?,?)", (s["id"], it["id"], "Added while counting", "")).lastrowid
            l = db.execute("SELECT * FROM count_line WHERE id=?", (lid,)).fetchone()
    if b.get("clear"):
        db.execute("UPDATE count_line SET counted=NULL, counted_by='', counted_at='', sys_qty=NULL, move_id=NULL, how='' WHERE id=?", (l["id"],))
        db.commit()
        return _progress(db, s["id"], l["id"])
    q, how = counted_qty(db, user["username"], it, b)
    sysq = I.on_hand(db, it["id"], s["godown_id"])
    mid = db.execute("SELECT COALESCE(MAX(id),0) FROM stock_move").fetchone()[0]
    db.execute("UPDATE count_line SET counted=?, counted_by=?, counted_at=?, sys_qty=?, move_id=?, how=? WHERE id=?",
               (q, user["username"], _now(), sysq, mid, how, l["id"]))
    db.commit()
    return _progress(db, s["id"], l["id"])


def _progress(db, sid, lid):
    n, d = db.execute("SELECT COUNT(*), SUM(CASE WHEN counted IS NOT NULL THEN 1 ELSE 0 END) FROM count_line WHERE sheet_id=?", (sid,)).fetchone()
    r = db.execute("SELECT counted, how FROM count_line WHERE id=?", (lid,)).fetchone()
    return {"ok": True, "line_id": lid, "counted": qn(r[0]) if r and r[0] is not None else None, "how": (r[1] or "") if r else "", "done": d or 0, "total": n}


def submit(db, user, sid):
    s = _sheet(db, sid)
    if s["status"] != "open":
        raise ErpError("This count list is not open")
    if not _can_count(user, s, _perms(user)):
        raise ErpError("This count list is given to " + (s["assigned"] or "someone else"))
    left = db.execute("SELECT COUNT(*) FROM count_line WHERE sheet_id=? AND counted IS NULL", (s["id"],)).fetchone()[0]
    if left:
        raise ErpError("%d item(s) are not counted yet. Count them (type 0 when there is none), then send." % left)
    db.execute("UPDATE count_sheet SET status='submitted', submitted_by=?, submitted_at=? WHERE id=?", (user["username"], _now(), s["id"]))
    audit(db, user["username"], "count.submit", s["number"])
    db.commit()
    return {"ok": True, "number": s["number"]}


def _waiting(db, gid):
    """{item_id: [P-numbers]}: entries still waiting for approval that would move this item in this godown (the books change only after approval)."""
    out = {}
    try:
        rows = db.execute("SELECT number, body FROM pending WHERE status='pending'").fetchall()
    except Exception:
        return out
    for num, body in rows:
        try:
            b = json.loads(body or "{}")
        except Exception:
            continue
        gs = {str(b.get(k)) for k in ("godown_id", "from_id", "to_id") if isinstance(b, dict) and b.get(k) not in (None, "")}
        if gs and str(gid) not in gs:
            continue
        ids = set()

        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k == "item_id" and str(v).isdigit():
                        ids.add(int(v))
                    else:
                        walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(b)
        for i in ids:
            out.setdefault(i, []).append(num)
    return out


def review(db, sid):
    """For the owner / manager: book stock at the count, counted, difference and its value."""
    s = _sheet(db, sid)
    short = _open_short(db, s["godown_id"])
    waiting = _waiting(db, s["godown_id"]) if s["status"] in ("open", "submitted") else {}
    out, tshort, textra = [], 0, 0
    for r in db.execute("SELECT l.*, it.name, it.brand, it.weight_kg, it.unit, it.barcode FROM count_line l JOIN item it ON it.id=l.item_id WHERE l.sheet_id=? "
                        "ORDER BY l.score DESC, it.name, it.brand", (s["id"],)):
        d = None if r["counted"] is None or r["sys_qty"] is None else r["counted"] - r["sys_qty"]
        if s["status"] == "posted":
            d = r["diff"] if r["diff"] is not None else d
        val = r["value"] if s["status"] == "posted" and r["value"] is not None else (I.cost_of(db, r["item_id"], abs(d)) or I.last_cost(db, r["item_id"], abs(d))) * (1 if d and d > 0 else -1) if d else 0
        moved = db.execute("SELECT COUNT(*) FROM stock_move WHERE item_id=? AND godown_id=? AND id>? AND NOT (doc_type='ADJ' AND doc_id=?)",
                           (r["item_id"], s["godown_id"], r["move_id"] or 0, s["adjust_doc"] or -1)).fetchone()[0] \
            if r["move_id"] is not None and s["status"] in ("open", "submitted") else 0
        wait = r["item_id"] in short
        if d and not wait and not waiting.get(r["item_id"]) and r["status"] not in ("skipped", "wait_approval", "wait_bill"):
            if val < 0:
                tshort += val
            else:
                textra += val
        out.append({"id": r["id"], "item_id": r["item_id"], "item": _label(r), "unit": r["unit"] or "", "barcode": r["barcode"] or "", "reason": r["reason"] or "",
                    "abc": r["abc"] or "", "score": r["score"] or 0, "book": qn(r["sys_qty"]) if r["sys_qty"] is not None else None,
                    "counted": qn(r["counted"]) if r["counted"] is not None else None, "diff": qn(d) if d is not None else None, "value": rs(val),
                    "by": r["counted_by"] or "", "at": (r["counted_at"] or "")[11:16], "how": r["how"] or "", "first": qn(r["first_count"]) if r["first_count"] is not None else None,
                    "first_by": r["first_by"] or "", "again": bool(r["recount"]), "moved_after": moved, "wait_bill": wait, "status": r["status"] or "",
                    "waiting": waiting.get(r["item_id"], [])})
    return {"id": s["id"], "number": s["number"], "date": s["cdate"], "godown": s["gname"], "godown_id": s["godown_id"], "status": s["status"], "kind": s["kind"],
            "title": s["title"], "assigned": [x for x in (s["assigned"] or "").split(",") if x], "submitted_by": s["submitted_by"],
            "submitted_at": (s["submitted_at"] or "")[:16], "posted_by": s["posted_by"], "posted_at": (s["posted_at"] or "")[:16], "lines": out,
            "shortage": rs(tshort), "extra": rs(textra), "net": rs(tshort + textra), "adjust_doc": s["adjust_doc"]}


def recount(db, user, sid, ids):
    s = _sheet(db, sid)
    if s["status"] not in ("open", "submitted"):
        raise ErpError("This count list is closed")
    ids = [int(x) for x in ids or []]
    if not ids:
        raise ErpError("Tick the items to count again")
    n = 0
    for lid in ids:
        l = db.execute("SELECT * FROM count_line WHERE id=? AND sheet_id=?", (lid, s["id"])).fetchone()
        if not l or l["counted"] is None:
            continue
        db.execute("UPDATE count_line SET first_count=COALESCE(first_count, counted), first_by=CASE WHEN first_by='' THEN counted_by ELSE first_by END, "
                   "counted=NULL, counted_by='', counted_at='', sys_qty=NULL, move_id=NULL, how='', recount=1 WHERE id=?", (lid,))
        n += 1
    if not n:
        raise ErpError("Tick counted items to count again")
    db.execute("UPDATE count_sheet SET status='open' WHERE id=?", (s["id"],))
    audit(db, user["username"], "count.recount", "%s: %d item(s)" % (s["number"], n))
    try:
        from . import mywork as MW
        for u in [x for x in (s["assigned"] or "").split(",") if x and x != user["username"]]:
            MW.notify(db, u, "work", "Count again: %s" % s["number"], "%d item(s) of %s must be counted again." % (n, s["gname"] or "the godown"), ["count", str(s["id"])],
                      user["username"])
    except Exception:
        pass
    db.commit()
    return {"ok": True, "again": n}


def post(db, user, sid, b):
    """Make the stock follow the count: one stock adjustment for all the differences. Items waiting for a purchase bill are left out."""
    s = _sheet(db, sid)
    if s["status"] != "submitted":
        raise ErpError("Only a count list sent for checking can be posted" if s["status"] == "open" else "This count list is already closed")
    skip = {int(x) for x in (b.get("skip") or [])}
    rv = review(db, s["id"])
    adj, upd = [], []
    for l in rv["lines"]:
        if l["counted"] is None:
            raise ErpError("Some items are not counted")
        if l["wait_bill"]:
            upd.append((l["id"], "wait_bill", None, 0)); continue
        if l["waiting"]:                                # the pending entry would move the stock again after approval: not adjusted
            upd.append((l["id"], "wait_approval", None, 0)); continue
        dm = round((l["counted"] - l["book"]) * 1000)
        if l["id"] in skip and dm:
            upd.append((l["id"], "skipped", dm, round(l["value"] * 100))); continue
        if not dm:
            upd.append((l["id"], "ok", 0, 0)); continue
        cost = I.last_cost(db, l["item_id"], 1000) or I.cost_of(db, l["item_id"], 1000) or \
            (db.execute("SELECT sale_price FROM item WHERE id=?", (l["item_id"],)).fetchone()[0] or 0)
        adj.append({"item_id": l["item_id"], "qty": str(Decimal(dm) / 1000), "cost": rs(cost)})
        upd.append((l["id"], "adjusted", dm, round(l["value"] * 100)))
    did = None
    if adj:
        did = I.adjust(db, user["username"], _today(), s["godown_id"], adj, reason="Stock count %s" % s["number"] + (" - " + str(b.get("note"))[:80] if b.get("note") else ""))
    for lid, st, dm, val in upd:
        db.execute("UPDATE count_line SET status=?, diff=?, value=? WHERE id=?", (st, dm, val, lid))
    db.execute("UPDATE count_sheet SET status='posted', posted_by=?, posted_at=?, adjust_doc=?, note=? WHERE id=?",
               (user["username"], _now(), did, str(b.get("note") or "")[:200], s["id"]))
    audit(db, user["username"], "count.post", "%s: %d difference(s), net Rs %s" % (s["number"], len(adj), rv["net"]))
    db.commit()
    return {"ok": True, "adjusted": len(adj), "net": rv["net"], "number": s["number"]}


def cancel(db, user, sid):
    s = _sheet(db, sid)
    if s["status"] in ("posted", "cancelled"):
        raise ErpError("This count list is already closed")
    db.execute("UPDATE count_sheet SET status='cancelled' WHERE id=?", (s["id"],))
    audit(db, user["username"], "count.cancel", s["number"])
    db.commit()
    return {"ok": True}


def new_sheet(db, user, b):
    try:
        gid = int(b.get("godown_id"))
    except (TypeError, ValueError):
        raise ErpError("Choose the godown")
    g = I._godown(db, gid)
    kind = b.get("kind") or "full"
    who = [str(x).strip().lower() for x in (b.get("assign") or []) if str(x).strip()] or counters(db)
    if kind == "today":
        items = pick(db, gid, conf(db)["per_day"])
        return {"id": make_sheet(db, user["username"], gid, "daily", items, who, "Daily count " + g["name"])}
    stock = _stock(db, gid)
    short = _open_short(db, gid)
    abc = classify(db)
    ids = [int(x) for x in (b.get("item_ids") or [])]
    if kind == "list":
        if not ids:
            raise ErpError("Choose the items to count")
        items = [(i, "Chosen by " + user["username"], 0, abc.get(i, "C")) for i in ids]
        title = "Count list " + g["name"]
    else:
        comp = b.get("company_id")
        q = "SELECT id FROM item WHERE active=1"
        a = []
        if comp not in (None, "", "all"):
            if str(comp) == "0":
                q += " AND (company_id IS NULL OR company_id=0)"
            else:
                q += " AND company_id=?"; a.append(int(comp))
        allowed = {r[0] for r in db.execute(q, a)}
        items = [(i, "Full count", 0, abc.get(i, "C")) for i, qq in sorted(stock.items()) if qq != 0 and i in allowed and i not in short]
        title = "Full count " + g["name"]
    if not items:
        raise ErpError("No items with stock in %s" % g["name"])
    return {"id": make_sheet(db, user["username"], gid, kind, items, who, title)}


# ---------------------------------------------------------------- report
def report(db, frm=None, to=None):
    frm = frm or _today()[:8] + "01"
    to = to or _today()
    rows = db.execute("SELECT l.*, s.number, s.godown_id, g.name gname, substr(s.posted_at,1,10) pdate, it.name, it.brand, it.weight_kg, it.unit, "
                      "COALESCE(c.name,'(No company)') cname FROM count_line l JOIN count_sheet s ON s.id=l.sheet_id LEFT JOIN godown g ON g.id=s.godown_id "
                      "JOIN item it ON it.id=l.item_id LEFT JOIN company c ON c.id=it.company_id WHERE s.status='posted' AND substr(s.posted_at,1,10) BETWEEN ? AND ?",
                      (frm, to)).fetchall() if _has_col(db, "item", "company_id") else \
        db.execute("SELECT l.*, s.number, s.godown_id, g.name gname, substr(s.posted_at,1,10) pdate, it.name, it.brand, it.weight_kg, it.unit, '(No company)' cname "
                   "FROM count_line l JOIN count_sheet s ON s.id=l.sheet_id LEFT JOIN godown g ON g.id=s.godown_id JOIN item it ON it.id=l.item_id "
                   "WHERE s.status='posted' AND substr(s.posted_at,1,10) BETWEEN ? AND ?", (frm, to)).fetchall()
    items, comps, gds, people = {}, {}, {}, {}
    short = extra = 0
    counted = withdiff = 0
    for r in rows:
        counted += 1
        v = r["value"] or 0 if r["status"] == "adjusted" else 0
        dq = r["diff"] or 0 if r["status"] == "adjusted" else 0
        if dq:
            withdiff += 1
        if v < 0:
            short += v
        else:
            extra += v
        k = r["item_id"]
        x = items.setdefault(k, {"item": _label(r), "unit": r["unit"] or "", "counts": 0, "short_times": 0, "qty": 0, "value": 0})
        x["counts"] += 1; x["qty"] += dq; x["value"] += v
        if dq < 0:
            x["short_times"] += 1
        for D, key in ((comps, r["cname"]), (gds, r["gname"] or "?"), (people, r["counted_by"] or "?")):
            y = D.setdefault(key, {"name": key, "counted": 0, "diff": 0, "short": 0, "extra": 0})
            y["counted"] += 1
            if dq:
                y["diff"] += 1
            if v < 0:
                y["short"] += v
            else:
                y["extra"] += v
    sales = db.execute("SELECT COALESCE(SUM(total),0) FROM invoice WHERE doc_type='SI' AND status='posted' AND doc_date BETWEEN ? AND ?", (frm, to)).fetchone()[0]
    net = short + extra
    fix = lambda D: [{**d, "short": rs(d["short"]), "extra": rs(d["extra"])} for d in sorted(D.values(), key=lambda d: d["short"])]
    top = sorted(items.values(), key=lambda d: d["value"])
    sheets_ = [{"id": r["id"], "number": r["number"], "date": r["cdate"], "godown": r["gname"], "status": r["status"], "kind": r["kind"],
                "by": r["submitted_by"] or "", "checked": r["posted_by"] or ""}
               for r in db.execute("SELECT s.*, g.name gname FROM count_sheet s LEFT JOIN godown g ON g.id=s.godown_id WHERE s.cdate BETWEEN ? AND ? ORDER BY s.id DESC",
                                   (frm, to))]
    return {"from": frm, "to": to, "lines": counted, "with_diff": withdiff, "shortage": rs(short), "extra": rs(extra), "net": rs(net), "sales": rs(sales),
            "leak_pct": round(-net / sales * 100, 2) if sales and net < 0 else 0,
            "items": [{**d, "qty": qn(d["qty"]), "value": rs(d["value"])} for d in top if d["value"] or d["qty"]][:100],
            "companies": fix(comps), "godowns": fix(gds), "people": fix(people), "sheets": sheets_, "coverage": coverage(db)}


def coverage(db):
    """How many items of each class were counted in time (in their godowns)."""
    c = conf(db)
    abc = classify(db)
    out = {k: {"items": 0, "on_time": 0} for k in "ABC"}
    for g in count_godowns(db, c):
        last = _last_counted(db, g["id"])
        t0 = dt.date.today()
        for iid, q in _stock(db, g["id"]).items():
            if q <= 0:
                continue
            k = abc.get(iid, "C")
            out[k]["items"] += 1
            d = last.get(iid)
            if d and (t0 - dt.date.fromisoformat(d)).days <= c[k]:
                out[k]["on_time"] += 1
    return [{"class": k, "days": c[k], **v} for k, v in out.items()]


def _has_col(db, t, col):
    return col in {r[1] for r in db.execute('PRAGMA table_info("%s")' % t)}


# ---------------------------------------------------------------- print (blind sheet for counting on paper)
def print_sheet(db, sid):
    s = sheet_for_counter(db, {"username": "", "role": "admin"}, sid)
    co = e(setting(db, "company", "My Company"))
    rows = "".join("<tr><td class='c'>%d</td><td>%s<div class='s'>%s</div></td><td>%s</td><td class='b'><div class='s'>%s</div></td><td class='b'><div class='s'>%s</div></td></tr>"
                   % (i, e(l["item"]), e(l["barcode"]), e(l["unit"]), e(l["labels"][0] + (" (%s: %s)" % (l["labels"][2], ("%g" % l["per_pack"]) if l["per_pack"] else "____")
                                                                                         if l["labels"][2] else "")), e(l["labels"][1]))
                   for i, l in enumerate(s["lines"], 1))
    css = ("body{font-family:Arial,sans-serif;font-size:13px;color:#111;margin:0}.p{max-width:820px;margin:16px auto;padding:0 14px}h1{font-size:18px;margin:0}"
           "table{border-collapse:collapse;width:100%;margin-top:10px}th,td{border:1px solid #999;padding:7px;text-align:left}th{background:#eee;font-size:11px}"
           ".c{text-align:center;width:28px}.b{width:150px;height:34px;vertical-align:bottom}.s{color:#666;font-size:11px}.sig{display:flex;justify-content:space-between;margin-top:50px}"
           ".sig div{border-top:1px solid #333;width:30%;text-align:center;padding-top:4px}@media print{.np{display:none}}")
    body = ("<p class='np'><button onclick='window.print()'>Print</button></p><h1>%s</h1><div>STOCK COUNT %s &middot; %s &middot; %s</div>"
            "<div class='s'>Count what is on the shelf and in the godown. Full = closed cartons / bags. Loose = open pieces / kg. Write 0 when there is none.</div>"
            "<table><tr><th>#</th><th>Item</th><th>Unit</th><th>Full</th><th>Loose</th></tr>%s</table>"
            "<div class='sig'><div>Counted by</div><div>Checked by</div><div>Date / time</div></div>") % (co, e(s["number"]), e(s["godown"] or ""), e("%s-%s-%s" % (s["date"][8:10], s["date"][5:7], s["date"][:4]) if s["date"] else ""), rows)
    return ("<!doctype html><html><head><meta charset='utf-8'><title>Stock count %s</title><style>%s</style></head><body><div class='p'>%s</div></body></html>"
            % (e(s["number"]), css, body)).encode()


# ---------------------------------------------------------------- My work
def w_count(db, u, P):
    try:
        ensure_today(db)
    except Exception as x:
        import sys
        sys.stderr.write("v12q count list not made: %r\n" % (x,))
    if "stock" not in P:
        return None
    from . import mywork as MW
    rows, left = [], 0
    for s in sheets(db, u, "open"):
        if u["username"] not in s["assigned"] and s["assigned"]:
            continue
        n = s["items"] - s["counted"]
        if n <= 0:
            n = 0
        left += n
        rows.append({"ref": s["number"], "title": "%s  %s: %d of %d to count" % (s["number"], s["godown"] or "", n, s["items"]) + (" (late)" if s["late"] else ""),
                     "sub": ("%d item(s) to count again. " % s["again"] if s["again"] else "") + ("All counted: press Done, send for checking." if not n else
                            "Count each item on the shelf and type the number."), "go": ["count", str(s["id"])], "late": s["late"]})
    if not rows:
        return None
    return MW._item("stockcount", "Stock", "Stock count: lists to count", "Count the items of today's list, then send it for checking.", rows,
                    ["count", ""])


def w_countview(db, u, P):
    """v12w: the purchaser and the accountant see what the godown count found short or extra, to work on it (missing bills, reasons)."""
    if "countview" not in P or "approve" in P:
        return None
    from . import mywork as MW
    hide = MW._hidden(db, u["username"], "countdiff")
    since = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    rows = []
    for s in sheets(db, u, "submitted,posted", all_=True):
        if s["status"] == "posted" and (s["date"] or "") < since:
            continue
        ref = "%s-%s" % (s["number"], s["status"])
        if ref in hide:
            continue
        n = db.execute("SELECT SUM(CASE WHEN counted<sys_qty THEN 1 ELSE 0 END), SUM(CASE WHEN counted>sys_qty THEN 1 ELSE 0 END) FROM count_line "
                       "WHERE sheet_id=? AND counted IS NOT NULL AND sys_qty IS NOT NULL", (s["id"],)).fetchone()
        minus, plus = n[0] or 0, n[1] or 0
        if not (minus or plus):
            continue
        rows.append({"ref": ref, "title": "%s  %s: %d minus, %d plus" % (s["number"], s["godown"] or "", minus, plus),
                     "sub": ("Counted by %s, waiting for the owner's check. " % (s["submitted_by"] or "?") if s["status"] == "submitted" else
                             "Posted by %s: the stock now follows the count. " % (s["posted_by"] or "?")) +
                            "Open it: enter any missing purchase bill, find the reason for the difference.",
                     "go": ["countchk", str(s["id"])]})
    return MW._item("countdiff", "Stock", "Stock count: plus / minus found", "See what the godown count found short or extra and work on it. Press Hide when done.",
                    rows, ["countchk", ""])


def w_countchk(db, u, P):
    if "approve" not in P:
        return None
    from . import mywork as MW
    rows = [{"ref": s["number"], "title": "%s  %s: %d items" % (s["number"], s["godown"] or "", s["items"]), "sub": "Counted by %s. Check the differences and post." % (s["submitted_by"] or "?"),
             "go": ["countchk", str(s["id"])]} for s in sheets(db, u, "submitted", all_=True)]
    return MW._item("countchk", "Supervision", "Stock counts to check", "See the differences, send big ones for a second count, then post.", rows, ["countchk", ""])


# ---------------------------------------------------------------- API
def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def _body(ctx):
    b = ctx.get("body")
    if not isinstance(b, dict):
        raise ErpError("Wrong data")
    return b


def api_sheets(ctx):
    db = _db()
    try:
        ensure_today(db)
    except Exception:
        pass
    return sheets(db, ctx["user"], _q(ctx, "status") or None, _q(ctx, "all") == "1")


def api_sheet(ctx):
    db, u = _db(), ctx["user"]
    sid = int(ctx["m"].group(1))
    if _q(ctx, "review") == "1":
        P = _perms(u)
        if not _sees(P):
            raise ErpError("Only the owner or manager checks the counts")
        if "approve" not in P:
            s = _sheet(db, sid)
            if s["status"] == "open" and u["username"] in (s["assigned"] or "").split(","):
                raise ErpError("You are counting this list. The book stock shows after the list is sent for checking.")
        return review(db, sid)
    return sheet_for_counter(db, u, sid)


def api_line(ctx):
    return save_line(_db(), ctx["user"], int(ctx["m"].group(1)), _body(ctx))


def api_submit(ctx):
    return submit(_db(), ctx["user"], int(ctx["m"].group(1)))


def api_recount(ctx):
    return recount(_db(), ctx["user"], int(ctx["m"].group(1)), _body(ctx).get("ids"))


def api_post(ctx):
    return post(_db(), ctx["user"], int(ctx["m"].group(1)), _body(ctx))


def api_cancel(ctx):
    return cancel(_db(), ctx["user"], int(ctx["m"].group(1)))


def api_new(ctx):
    return new_sheet(_db(), ctx["user"], _body(ctx))


def api_conf(ctx):
    return api_conf_data(_db())


def api_conf_save(ctx):
    return save_conf(_db(), ctx["user"]["username"], _body(ctx))


def api_report(ctx):
    P = _perms(ctx["user"])
    if not ("reports" in P or "countview" in P):
        raise ErpError("Not allowed")
    return report(_db(), _q(ctx, "from") or None, _q(ctx, "to") or None)


def print_route(ctx):
    ctx["ctype"] = "text/html; charset=utf-8"
    return print_sheet(_db(), int(ctx["m"].group(1)))


def install(g):
    if g.get("_v12q_installed"):
        return
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    from . import auth                                  # v12w: the purchaser and accountant see the count results
    auth.ALL.add("countview")
    for r in ("purchaser", "accountant"):
        if r in auth.ROLES:
            auth.ROLES[r].add("countview")
    if "purchaser" in auth.ROLE_TEXT and "count" not in auth.ROLE_TEXT["purchaser"]:
        auth.ROLE_TEXT["purchaser"] += ", stock count results (plus / minus)"
    route = g["route"]
    from .counters import ui_file
    route("GET", "/ui/(count\\.js)")(ui_file)
    route("GET", "/api/count/sheets", "stock")(api_sheets)
    route("GET", "/api/count/sheet/(\\d+)", "stock")(api_sheet)
    route("POST", "/api/count/sheet/(\\d+)/line", "stock")(api_line)
    route("POST", "/api/count/sheet/(\\d+)/submit", "stock")(api_submit)
    route("POST", "/api/count/sheet/(\\d+)/recount", "approve")(api_recount)
    route("POST", "/api/count/sheet/(\\d+)/post", "approve")(api_post)
    route("POST", "/api/count/sheet/(\\d+)/cancel", "approve")(api_cancel)
    route("POST", "/api/count/new", "approve")(api_new)
    route("GET", "/api/count/conf", "users")(api_conf)
    route("POST", "/api/count/conf", "users")(api_conf_save)
    route("GET", "/api/count/report", "view")(api_report)
    route("GET", "/print/count/(\\d+)", "stock")(print_route)
    try:
        from . import mywork as MW
        for fn in (w_count, w_countchk, w_countview):
            if fn.__name__ not in [f.__name__ for f in MW.SOURCES]:
                MW.SOURCES.append(fn)
        MW.DISMISS.add("countdiff")
    except Exception as x:
        import sys
        sys.stderr.write("v12q my work not joined: %r\n" % (x,))
    g["_v12q_installed"] = True
