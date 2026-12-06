"""v18c: the bot understands any question and answers from the ERP.

Manesh, 14-11-2026: "bot ko mazeed train kro ... store wala bnda entries krrha hai uski report ... bills kabse kitne pending hain
rates dalke post hone tk ... hr party ka ledger nam lgake dalne se ajaye ... sorted msg mein aur pdf mein ... spelling mistake ko
khud identify krle ya fr similar name hon to wo pooche konsa chahiye ... har item ka stock ... a to z har cheez jo erp mein hai
wo bot se pooche to uska jawab wo dede bhle ulti poochein". Chose: Claude AI (his own API key) and WhatsApp on its own number.

How a question is answered
  - A message (WhatsApp, Telegram or the Bot screen) becomes a job here. The pump (abot_pump.py) sends the job to the Claude API
    (api.anthropic.com) like any other message; the answer comes back through /api/abot/pull. When Claude asks for ERP data
    (a "tool": ledger, stock, pending slips ...), the tool runs here, read-only, with the asking user's own rights, and the next
    question goes out at once. When Claude has written the answer it goes to the user, with any ready report (ledger, list)
    and PDF the tools made. So the server never waits on the internet while it holds its lock.
  - Names are found even with spelling mistakes; when two or more are close, the bot asks "kaun sa?" with numbers, and the
    next message ("2", or part of the name) is understood from the chat so far.
  - Without an API key (or when the AI is down) the bot still answers commands and plain party / item names (fuzzy).
  - Nothing is ever changed in the books from the bot.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import base64
import datetime as dt
import difflib
import json
import re
import secrets
import sys
import time

from .db import ErpError, qn, rs, setting

AB = None                                   # the auditbot module (set by install)
_G = {}
TABLES = ("abot_ai", "abot_doc", "abot_chat")
API_URL = "https://api.anthropic.com/v1/messages"
SITE = __import__("os").environ.get("ERP_SITE", "http://localhost:8000").rstrip("/")   # public address of this ERP, for document links
MAX_ROUNDS = 7
MAX_PER_HOUR = 60                            # questions per user per hour (a runaway loop or a stuck phone cannot cost much)
MSG_MAX = 3500                               # one WhatsApp / Telegram message


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS abot_ai(oid INTEGER PRIMARY KEY AUTOINCREMENT, made REAL, username TEXT, channel TEXT, target TEXT DEFAULT '',
  text TEXT DEFAULT '', state TEXT DEFAULT 'ready', rounds INT DEFAULT 0, tries INT DEFAULT 0, msgs TEXT DEFAULT '[]', outs TEXT DEFAULT '[]',
  answer TEXT DEFAULT '', err TEXT DEFAULT '', tin INT DEFAULT 0, tout INT DEFAULT 0, updated REAL DEFAULT 0, next_at REAL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_abot_ai_s ON abot_ai(state);
CREATE TABLE IF NOT EXISTS abot_doc(token TEXT PRIMARY KEY, made REAL, username TEXT, name TEXT, data BLOB);
CREATE TABLE IF NOT EXISTS abot_chat(oid INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, channel TEXT, at REAL, role TEXT, text TEXT);
CREATE INDEX IF NOT EXISTS ix_abot_chat_u ON abot_chat(username, channel, oid);
""")
    db.commit()


# ---------------------------------------------------------------- small helpers
def _today():
    return dt.date.today()


def _d(s, default=None):
    """'2026-11-05', '05-11-2026', '5/11', 'aaj', 'kal' -> date (or default)."""
    if s in (None, ""):
        return default
    if isinstance(s, dt.date):
        return s
    t = str(s).strip().lower()
    if t in ("aaj", "today"):
        return _today()
    if t in ("kal", "yesterday"):
        return _today() - dt.timedelta(days=1)
    try:
        return dt.date.fromisoformat(t[:10])
    except ValueError:
        pass
    m = re.match(r"(\d{1,2})[-/.](\d{1,2})(?:[-/.](\d{2,4}))?$", t)
    if m:
        y = int(m.group(3) or _today().year)
        y = y + 2000 if y < 100 else y
        try:
            return dt.date(y, int(m.group(2)), int(m.group(1)))
        except ValueError:
            pass
    raise ErpError("Could not understand the date: %s" % s)


def _dmy(d):
    if not d:
        return ""
    if isinstance(d, str):
        try:
            d = dt.date.fromisoformat(d[:10])
        except ValueError:
            return d
    return d.strftime("%d-%m-%Y")


def _n(v, dec=0):
    """1234567.5 -> '1,234,568' (dec=0) / '1,234,567.50'."""
    try:
        v = float(v or 0)
    except (TypeError, ValueError):
        v = 0.0
    s = ("{:,.%df}" % dec).format(v)
    return "0" if s in ("-0", "-0.00") and dec == 0 else s


def _rs(p):
    return "Rs " + _n(rs(p))


def _q(v):
    """quantity (thousandths in the db) -> '12' / '12.5'."""
    x = qn(v)
    return ("%.3f" % x).rstrip("0").rstrip(".") if x != int(x) else str(int(x))


def _age(since, now=None):
    """'3 ghante', '2 din', '25 minute' since an ISO time string or epoch."""
    now = now or time.time()
    if isinstance(since, str):
        try:
            since = dt.datetime.fromisoformat(since.replace("T", " ")[:19]).timestamp()
        except ValueError:
            return ""
    if not since:
        return ""
    m = max(0, int((now - since) / 60))
    if m < 60:
        return "%d min" % m
    if m < 48 * 60:
        return "%d h" % (m // 60)
    return "%d days" % (m // 1440)


def _hours(since):
    if isinstance(since, str):
        try:
            since = dt.datetime.fromisoformat(since.replace("T", " ")[:19]).timestamp()
        except ValueError:
            return 0
    return max(0.0, (time.time() - (since or time.time())) / 3600)


def _short(t, n):
    t = str(t or "")
    return t if len(t) <= n else t[:n - 1] + "…"


def _live():
    """journal filter: deleted (voided) entries and their reversals never show (Manesh: deleted entries must not show anywhere)."""
    return "j.voided=0 AND j.reversal_of IS NULL"


class Denied(Exception):
    pass


def _need(u, *perms):
    if not any(AB.can(u, p) for p in perms):
        raise Denied("This is not allowed for your login.")


def _boss(u):
    return AB.boss(u)


def _wide(u):
    """owner / admin / manager: sees money everywhere."""
    return _boss(u) or "manager" in AB._parts((u or {}).get("role"))


# ---------------------------------------------------------------- finding names (spelling mistakes, look-alikes)
SYN = {"aata": "atta", "ata": "atta", "cheeni": "sugar", "chini": "sugar", "cheni": "sugar", "shakar": "sugar", "chawal": "rice",
       "chaval": "rice", "chawl": "rice", "daal": "dal", "dhal": "dal", "dall": "dal", "tel": "oil", "sooji": "suji", "sujji": "suji",
       "chokar": "chokar", "bran": "chokar", "ghi": "ghee", "maida": "maida", "mayda": "maida", "fine": "fine", "kilo": "kg"}


def _norm(s):
    s = re.sub(r"[^a-z0-9]+", " ", str(s or "").lower())
    s = re.sub(r"(\d+)\s*(kg|kgs|kilo|k\.g|gm|gram|grams|ltr|litre|liter|l)\b", r"\1 \2", s)
    return " ".join(SYN.get(w, w) for w in s.split())


def _sim(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def _score(q, name):
    qn_, nn = _norm(q), _norm(name)
    if not qn_ or not nn:
        return 0.0
    if qn_ == nn:
        return 1.0
    qt, nt = qn_.split(), nn.split()
    tot = 0.0
    for t in qt:
        best = 0.0
        for w in nt:
            if w == t:
                b = 1.0
            elif (len(t) >= 2 and w.startswith(t)) or (len(w) >= 3 and t.startswith(w)):
                b = 0.93
            elif t.isdigit() or w.isdigit():
                b = 0.0
            else:
                b = _sim(t, w)
            best = max(best, b)
        tot += best
    cov = tot / len(qt)
    whole = _sim(qn_, nn)
    sc = max(cov * 0.97, whole)
    if qn_ in nn:
        sc = max(sc, 0.9)
    if len(qt) < len(nt):                          # fewer words asked than the name has: a bit less sure
        sc -= 0.01 * (len(nt) - len(qt))
    return round(min(sc, 0.999), 3)


def _vocab(db, key, sql):
    """word -> how many names have it (cached 10 minutes)."""
    c = _G.get("vocab:" + key)
    if c and time.time() - c[0] < 600:
        return c[1]
    words = {}
    for (t,) in db.execute(sql):
        for w in set(_norm(t).split()):
            if len(w) >= 3 and not w.isdigit():
                words[w] = words.get(w, 0) + 1
    _G["vocab:" + key] = (time.time(), words)
    return words


def _fix_words(q, vocab):
    """each word of the question -> the closest real word (dlda -> dalda, sugr -> sugar: the commoner of equally close words)."""
    out = []
    keys = list(vocab)
    for w in _norm(q).split():
        if w.isdigit() or len(w) < 3 or w in vocab:
            out.append(w)
            continue
        m = difflib.get_close_matches(w, keys, n=6, cutoff=0.72)
        if m:
            m.sort(key=lambda x: (-round(_sim(w, x), 1), -vocab.get(x, 0)))
            out.append(m[0])
        else:
            out.append(w)
    return " ".join(out)


def _rank(cands, q, key=lambda r: r["name"], limit=8):
    sc = sorted(((_score(q, key(r)), r) for r in cands), key=lambda x: -x[0])
    return [x for x in sc if x[0] >= 0.55][:limit]


def find_parties(db, u, q, limit=8):
    rows = db.execute("SELECT p.*, a.code acode FROM party p LEFT JOIN account a ON a.id=p.account_id WHERE p.active=1").fetchall()
    lim = None
    try:
        from . import mobile as M
        lim = M.limited(db, u)
    except Exception:
        pass
    if lim is not None:
        rows = [r for r in rows if r["id"] in lim]
    got = _rank(rows, q, key=lambda r: r["name"] + " " + (r["city"] or ""), limit=limit)
    if not got or got[0][0] < 0.8:                  # try the spelling-fixed words too
        fq = _fix_words(q, _vocab(db, "party", "SELECT name || ' ' || COALESCE(city,'') FROM party WHERE active=1"))
        if fq != _norm(q):
            got2 = _rank(rows, fq, key=lambda r: r["name"] + " " + (r["city"] or ""), limit=limit)
            if got2 and (not got or got2[0][0] > got[0][0]):
                got = got2
    return got


def find_items(db, q, limit=10):
    nq = _norm(q)
    if not nq:
        return []
    words = [w for w in nq.split() if w not in ("kg", "gm", "l", "ltr")]
    voc = _vocab(db, "item", "SELECT name || ' ' || COALESCE(brand,'') FROM item WHERE active=1")
    fixed = _fix_words(" ".join(words), voc).split()

    def pull(ws):
        if not ws:
            return []
        conds, args = [], []
        for w in ws[:5]:
            if w.isdigit():
                conds.append("(CAST(weight_kg AS TEXT) LIKE ? OR LOWER(name || ' ' || COALESCE(brand,'')) LIKE ?)")
                args += [w + "%", "%" + w + "%"]
            else:
                conds.append("LOWER(name || ' ' || COALESCE(brand,'')) LIKE ?")
                args.append("%" + w + "%")
        return db.execute("SELECT * FROM item WHERE active=1 AND " + " AND ".join(conds) + " LIMIT 400", args).fetchall()
    rows = pull(words)
    target = nq
    if not rows:
        rows, target = pull(fixed), " ".join(fixed)
    if not rows:                                      # any one word
        seen, rows = set(), []
        for w in fixed:
            if len(w) < 3:
                continue
            for r in db.execute("SELECT * FROM item WHERE active=1 AND LOWER(name || ' ' || COALESCE(brand,'')) LIKE ? LIMIT 200", ("%" + w + "%",)):
                if r["id"] not in seen:
                    seen.add(r["id"])
                    rows.append(r)
    return _rank(rows, target, key=_ilabel, limit=limit)


def find_users(db, q, limit=5):
    rows = [dict(r) for r in db.execute("SELECT username, role, full_name, active FROM user")]
    for r in rows:
        r["name"] = "%s %s" % (r["username"], r["full_name"] or "")
    return _rank(rows, q, limit=limit)


def find_accounts(db, q, limit=8):
    rows = db.execute("SELECT * FROM account WHERE active=1 AND is_group=0").fetchall()
    return _rank(rows, q, key=lambda r: r["name"] + " " + (r["code"] or ""), limit=limit)


def _pick(got, q):
    """(row, None) when one is clearly meant, else (None, choices)."""
    if not got:
        return None, []
    top = got[0][0]
    exact = [r for s, r in got if _norm(r["name"]) == _norm(q)]
    if len(exact) == 1:
        return exact[0], None
    if top >= 0.86 and (len(got) == 1 or top - got[1][0] >= 0.08):
        return got[0][1], None
    if top >= 0.97 and got[1][0] < 0.97:
        return got[0][1], None
    return None, [r for s, r in got if s >= max(0.55, top - 0.15)][:6]


def _ilabel(it):
    w = it["weight_kg"]
    return ("%s %s" % (it["name"], it["brand"] or "")).strip() + ((" %s kg" % (("%g" % w))) if w else "")


# ---------------------------------------------------------------- the tools (all read-only)
class Out:
    """What a tool hands to the user as it is (exact numbers, no AI rewording): text messages and PDF files."""

    def __init__(self):
        self.items = []

    def text(self, title, body):
        self.items.append({"type": "text", "title": title, "body": body})

    def doc(self, name, token):
        self.items.append({"type": "doc", "name": name, "token": token})


def _choices(kind, rows, label):
    return {"ambiguous": True, "kind": kind, "choices": [{"n": i + 1, "name": label(r)} for i, r in enumerate(rows)],
            "note": "Several similar names: ask the user which one (give a numbered list)."}


def _not_found(kind, q):
    return {"not_found": True, "kind": kind, "asked": q, "note": "Nothing found with this name. Ask the user for the right name."}


def _party_or_account(db, u, q):
    """('party', row) / ('account', row) / ('choices', dict) / ('none', dict)."""
    got = find_parties(db, u, q)
    p, ch = _pick(got, q)
    if p:
        return "party", p
    acc_got = []
    if AB.can(u, "reports"):
        acc_got = [(s, r) for s, r in find_accounts(db, q) if r["party_id"] is None]
        a, ach = _pick(acc_got, q)
        if a and (not got or acc_got[0][0] > got[0][0] + 0.05):
            return "account", a
    if ch:
        return "choices", _choices("party", ch, lambda r: "%s%s" % (r["name"], (", " + r["city"]) if r["city"] else ""))
    if acc_got:
        a, ach = _pick(acc_got, q)
        if ach:
            return "choices", _choices("account", ach, lambda r: "%s (%s)" % (r["name"], r["code"]))
    return "none", _not_found("party", q)


def _ledger_rows(db, acc_id, frm, to):
    op = 0
    if frm:
        op = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND j.vdate<? AND "
                        + _live(), (acc_id, frm.isoformat())).fetchone()[0]
    q = ("SELECT l.debit, l.credit, l.memo, j.id jid, j.vdate, j.vno, j.vtype, j.narration FROM journal_line l JOIN journal j ON j.id=l.journal_id "
         "WHERE l.account_id=? AND " + _live())
    a = [acc_id]
    if frm:
        q += " AND j.vdate>=?"
        a.append(frm.isoformat())
    if to:
        q += " AND j.vdate<=?"
        a.append(to.isoformat())
    rows, bal = [], op
    for r in db.execute(q + " ORDER BY j.vdate, j.id", a):
        bal += r["debit"] - r["credit"]
        rows.append({"jid": r["jid"], "date": r["vdate"], "vno": r["vno"], "vtype": r["vtype"],
                     "text": " - ".join(x for x in (r["narration"], r["memo"]) if x) or r["vtype"], "dr": r["debit"], "cr": r["credit"], "bal": bal})
    return op, rows


def _bill_items(db, jids):
    """journal id -> [(item label, qty, rate, amount)] for the bills in a ledger."""
    out = {}
    if not jids:
        return out
    jl = list(jids)
    for i in range(0, len(jl), 400):
        part = jl[i:i + 400]
        q = ("SELECT v.journal_id jid, v.number, it.name, it.brand, it.weight_kg, l.qty, l.rate, l.amount FROM invoice v JOIN invoice_line l ON l.invoice_id=v.id "
             "JOIN item it ON it.id=l.item_id WHERE v.journal_id IN (%s) ORDER BY l.id" % ",".join("?" * len(part)))
        for r in db.execute(q, part):
            out.setdefault(r["jid"], []).append((_ilabel(r), _q(r["qty"]), rs(r["rate"]), rs(r["amount"])))
    return out


def _bal_txt(p_kind, bal):
    """party balance -> 'Rs 25,000 Dr (lene hain)'."""
    if bal == 0:
        return "Rs 0 (settled)"
    side = "Dr" if bal > 0 else "Cr"
    if p_kind == "supplier":
        what = "we owe" if bal < 0 else "advance given"
    elif p_kind in ("customer", None, ""):
        what = "owes us" if bal > 0 else "advance / we owe"
    elif p_kind == "transporter":
        what = "we owe" if bal < 0 else "advance given"
    else:
        what = ""
    return "%s %s%s" % (_rs(abs(bal)), side, (" (%s)" % what) if what else "")


def t_party_ledger(db, u, out, party, date_from=None, date_to=None, items=True, pdf=True):
    if not (AB.can(u, "recover") or AB.can(u, "reports")):
        raise Denied("The ledger is not in your login.")
    kind, row = _party_or_account(db, u, party)
    if kind in ("choices", "none"):
        return row
    if kind == "party":
        if not (AB.can(u, "recover") or AB.can(u, "reports")):
            raise Denied("The party ledger is not in your login.")
        acc_id, title, pk = row["account_id"], row["name"], row["kind"]
        sub = ", ".join(x for x in (row["city"], row["phone"]) if x)
    else:
        _need(u, "reports")
        acc_id, title, pk, sub = row["id"], "%s (%s)" % (row["name"], row["code"]), "account", ""
    frm, to = _d(date_from), _d(date_to)
    if frm and to and frm > to:
        frm, to = to, frm
    op, rows = _ledger_rows(db, acc_id, frm, to)
    its = _bill_items(db, {r["jid"] for r in rows if r["vtype"] in ("SI", "PI", "SR", "PR")}) if items else {}
    close = rows[-1]["bal"] if rows else op
    td, tc = sum(r["dr"] for r in rows), sum(r["cr"] for r in rows)
    period = "%s to %s" % (_dmy(frm) if frm else "start", _dmy(to or _today()))
    late = ""
    if kind == "party" and pk == "customer":
        try:
            from . import bills as B
            day = _today().isoformat()
            bl, adv = B.open_items(db, row, day)
            ld = [b for b in bl if b["open"] and (_today() - dt.date.fromisoformat(b["due_date"])).days > 0]
            if ld:
                late = "Late: %s (oldest %d days)" % (_rs(sum(b["open"] for b in ld)), max((_today() - dt.date.fromisoformat(b["due_date"])).days for b in ld))
        except Exception:
            pass
    # the message, sorted by date, like the ERP statement
    L = [period, "Opening: %s" % _bal_txt(pk, op), ""]
    show = rows[-45:]
    if len(rows) > len(show):
        L.append("(first %d entries in the PDF)" % (len(rows) - len(show)))
    for r in show:
        amt = ("Dr %s" % _n(rs(r["dr"]))) if r["dr"] else ("Cr %s" % _n(rs(r["cr"])))
        L.append("%s %s %s | %s = %s %s" % (_dmy(r["date"])[:5], r["vno"], _short(r["text"], 40), amt, _n(rs(abs(r["bal"]))), "Dr" if r["bal"] >= 0 else "Cr"))
        for lab, qty, rate, amount in (its.get(r["jid"]) or [])[:6]:
            L.append("   - %s x%s @%s" % (_short(lab, 34), qty, _n(rate, 2 if rate != int(rate) else 0)))
    L += ["", "Total: Dr %s | Cr %s" % (_n(rs(td)), _n(rs(tc))), "*Closing: %s*" % _bal_txt(pk, close)]
    if late:
        L.append(late)
    out.text("Ledger: %s" % title + (" (%s)" % sub if sub else ""), "\n".join(L))
    if pdf:
        data = ledger_pdf(title, sub, frm, to or _today(), op, rows, its, pk)
        out.doc("Ledger %s %s.pdf" % (re.sub(r"[^A-Za-z0-9 ]+", "", title)[:40].strip(), _today().strftime("%d-%m-%Y")), doc_put(db, u, "ledger.pdf", data))
    return {"ok": True, "account": title, "kind": pk, "period": period, "opening": rs(op), "closing": rs(close), "closing_text": _bal_txt(pk, close),
            "entries": len(rows), "total_debit": rs(td), "total_credit": rs(tc), "late": late, "kind_note": "account" if pk == "account" else pk,
            "note": "The bot is sending the full ledger message and PDF to the user itself. Write just one line (do not repeat it)."}


def t_party_info(db, u, out, party):
    if not (AB.can(u, "recover") or AB.can(u, "reports")):
        raise Denied("The party account is not in your login.")
    kind, row = _party_or_account(db, u, party)
    if kind in ("choices", "none"):
        return row
    if kind == "account":
        _need(u, "reports")
        b = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND " + _live(),
                       (row["id"],)).fetchone()[0]
        return {"account": row["name"], "code": row["code"], "type": row["type"], "balance": rs(b), "balance_text": _bal_txt("", b)}
    if not (AB.can(u, "recover") or AB.can(u, "reports")):
        raise Denied("The party account is not in your login.")
    last_sale = db.execute("SELECT MAX(doc_date) FROM invoice WHERE party_id=? AND doc_type='SI' AND status='posted'", (row["id"],)).fetchone()[0]
    last_buy = db.execute("SELECT MAX(doc_date) FROM invoice WHERE party_id=? AND doc_type='PI' AND status='posted'", (row["id"],)).fetchone()[0]
    b = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND " + _live(),
                   (row["account_id"],)).fetchone()[0]
    lp = db.execute("SELECT j.vdate, l.credit, l.debit FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND j.vtype IN ('RV','PV') AND "
                    + _live() + " ORDER BY j.vdate DESC, j.id DESC LIMIT 1", (row["account_id"],)).fetchone()
    late = None
    if row["kind"] == "customer":
        try:
            from . import bills as B
            bl, adv = B.open_items(db, row, _today().isoformat())
            ld = [x for x in bl if x["open"] and (_today() - dt.date.fromisoformat(x["due_date"])).days > 0]
            if ld:
                late = {"amount": rs(sum(x["open"] for x in ld)), "oldest_days": max((_today() - dt.date.fromisoformat(x["due_date"])).days for x in ld)}
        except Exception:
            pass
    return {"party": row["name"], "kind": row["kind"], "city": row["city"], "phone": row["phone"], "credit_days": row["credit_days"],
            "balance": rs(b), "balance_text": _bal_txt(row["kind"], b), "late": late, "last_sale": last_sale or "", "last_purchase": last_buy or "",
            "last_payment": ({"date": lp["vdate"], "amount": rs(lp["credit"] or lp["debit"])} if lp else None)}


def t_item_stock(db, u, out, item):
    _need(u, "view", "pos", "stock")
    got = find_items(db, item, limit=12)
    if not got:
        return _not_found("item", item)
    sc = {r["id"]: s for s, r in got}
    rows = [r for s, r in got if s >= max(0.55, got[0][0] - 0.2)]
    ids = [r["id"] for r in rows]
    st = {r[0]: (r[1] or 0, r[2] or 0) for r in db.execute(
        "SELECT item_id, SUM(qty), SUM(value) FROM stock_move WHERE item_id IN (%s) GROUP BY item_id" % ",".join("?" * len(ids)), ids)}
    rows.sort(key=lambda r: (-round(sc[r["id"]], 1), -(st.get(r["id"], (0, 0))[0])))
    gd = {}
    for r in db.execute("SELECT m.item_id, g.name, SUM(m.qty) FROM stock_move m JOIN godown g ON g.id=m.godown_id WHERE m.item_id IN (%s) GROUP BY 1,2"
                        % ",".join("?" * len(ids)), ids):
        if r[2]:
            gd.setdefault(r[0], []).append("%s %s" % (r[1], _q(r[2])))
    try:
        from . import lastbuy as LB
        see = LB.may_see(u)
    except Exception:
        see = AB.can(u, "reports")
    res, L = [], []
    for it in rows:
        sq, sv = st.get(it["id"], (0, 0))
        lp = db.execute("SELECT l.rate, v.doc_date, p.name FROM invoice_line l JOIN invoice v ON v.id=l.invoice_id LEFT JOIN party p ON p.id=v.party_id "
                        "WHERE v.doc_type='PI' AND v.status='posted' AND l.item_id=? AND l.qty>0 ORDER BY v.doc_date DESC, v.id DESC LIMIT 1", (it["id"],)).fetchone()
        x = {"item": _ilabel(it), "stock": qn(sq), "unit": it["unit"] or ""}
        if it["weight_kg"] and it["unit"] in ("bag", "katta", "bori"):
            x["kg"] = round(qn(sq) * it["weight_kg"], 1)
        if len(gd.get(it["id"], [])) > 1:
            x["godowns"] = ", ".join(gd[it["id"]])
        if see and lp:
            x["last_purchase"] = {"rate": rs(lp["rate"]), "date": _dmy(lp["doc_date"]), "vendor": lp["name"] or ""}
        if see and sq > 0:
            x["avg_cost"] = round(rs(sv * 1000 // sq), 2)
        if _wide(u):
            x["value"] = rs(sv)
        if it["sale_price"]:
            x["retail_rate"] = rs(it["sale_price"])
        if it["wholesale_price"]:
            x["wholesale_rate"] = rs(it["wholesale_price"])
        res.append(x)
        s = "- %s: *%s %s*" % (x["item"], _n(x["stock"], 0 if x["stock"] == int(x["stock"]) else 2), x["unit"])
        if "kg" in x:
            s += " (%s kg)" % _n(x["kg"])
        if "last_purchase" in x:
            s += ", last purchase Rs %s (%s, %s)" % (_n(x["last_purchase"]["rate"], 2), x["last_purchase"]["date"], _short(x["last_purchase"]["vendor"], 25))
        L.append(s)
    out.text("Stock: %s" % (res[0]["item"] if len(res) == 1 else item), "\n".join(L))
    return {"items": res, "note": "The bot is sending the stock list to the user itself; do not repeat it. If many items came and the user asked about one item, then "
                                  "poochein kaun sa."}


def t_item_movements(db, u, out, item, date_from=None, date_to=None):
    _need(u, "view", "stock")
    got = find_items(db, item, limit=8)
    it, ch = _pick(got, item)
    if not it:
        return _choices("item", ch, _ilabel) if ch else _not_found("item", item)
    frm, to = _d(date_from, _today() - dt.timedelta(days=30)), _d(date_to, _today())
    q = ("SELECT m.mdate, m.qty, m.doc_type, m.doc_id, m.note, v.number, p.name pname FROM stock_move m LEFT JOIN invoice v ON v.id=m.doc_id AND "
         "m.doc_type IN ('SI','PI','SR','PR') LEFT JOIN party p ON p.id=v.party_id WHERE m.item_id=? AND m.mdate BETWEEN ? AND ? ORDER BY m.mdate, m.id")
    rows = db.execute(q, (it["id"], frm.isoformat(), to.isoformat())).fetchall()
    op = db.execute("SELECT COALESCE(SUM(qty),0) FROM stock_move WHERE item_id=? AND mdate<?", (it["id"], frm.isoformat())).fetchone()[0]
    bal, L = op, []
    for r in rows:
        bal += r["qty"]
        L.append("%s %s %s %s%s = %s" % (_dmy(r["mdate"])[:5], "+" if r["qty"] > 0 else "-", _q(abs(r["qty"])), r["number"] or r["doc_type"] or "",
                                       (" " + _short(r["pname"], 22)) if r["pname"] else "", _q(bal)))
    out.text("Stock in and out: %s" % _ilabel(it), "%s to %s\nOpening: %s\n%s\nClosing: %s %s" % (_dmy(frm), _dmy(to), _q(op), "\n".join(L[-60:]), _q(bal), it["unit"] or ""))
    return {"item": _ilabel(it), "opening": qn(op), "closing": qn(bal), "moves": len(rows), "note": "The bot is sending the list itself."}


def _users_like(db, q):
    got = find_users(db, q)
    us, ch = _pick(got, q)
    return us, ch


def _slip_lines(db, sid):
    return ", ".join("%s x%s" % (_short(_ilabel(r), 26), _q(r["qty"])) for r in db.execute(
        "SELECT l.qty, it.name, it.brand, it.weight_kg FROM gslip_line l JOIN item it ON it.id=l.item_id WHERE l.slip_id=? ORDER BY l.id", (sid,)))


SLIP_KIND = {"sale": "Goods out", "purchase": "Goods in", "return": "Returned"}


def user_entries(db, username, frm, to):
    """everything this user did between two dates (lists of dicts)."""
    a, b = frm.isoformat(), to.isoformat()
    R = {}
    R["slips"] = [dict(r) for r in db.execute(
        "SELECT s.id, s.number, s.kind, s.sdate, s.status, s.created_at, s.billed_at, s.billed_by, p.name pname, v.number inv FROM gslip s "
        "LEFT JOIN party p ON p.id=s.party_id LEFT JOIN invoice v ON v.id=s.invoice_id WHERE s.created_by=? AND substr(s.created_at,1,10) BETWEEN ? AND ? ORDER BY s.id",
        (username, a, b))] if _has(db, "gslip") else []
    R["recv"] = [dict(r) for r in db.execute(
        "SELECT r.number, r.rdate, r.status, p.name pname FROM recv r LEFT JOIN party p ON p.id=r.party_id WHERE r.created_by=? AND r.rdate BETWEEN ? AND ?",
        (username, a, b))] if _has(db, "recv") else []
    R["bills"] = [dict(r) for r in db.execute(
        "SELECT v.doc_type, v.number, v.doc_date, v.total, v.status, v.counter, p.name pname FROM invoice v LEFT JOIN party p ON p.id=v.party_id "
        "WHERE v.created_by=? AND v.doc_date BETWEEN ? AND ? AND v.status<>'void' ORDER BY v.id", (username, a, b))]
    R["vouchers"] = [dict(r) for r in db.execute(
        "SELECT j.vno, j.vtype, j.vdate, j.narration, (SELECT SUM(debit) FROM journal_line WHERE journal_id=j.id) amt FROM journal j WHERE j.created_by=? "
        "AND j.vdate BETWEEN ? AND ? AND j.vtype IN ('PV','RV','JV','EV') AND COALESCE(j.ref_type,'')='' AND " + _live() + " ORDER BY j.id", (username, a, b))]
    R["waiting"] = [dict(r) for r in db.execute(
        "SELECT number, label, amount, created_at, status FROM pending WHERE created_by=? AND substr(created_at,1,10) BETWEEN ? AND ? ORDER BY id",
        (username, a, b))]
    R["acts"] = {r[0]: r[1] for r in db.execute("SELECT action, COUNT(*) FROM audit WHERE username=? AND substr(ts,1,10) BETWEEN ? AND ? GROUP BY action",
                                                  (username, a, b))}
    return R


def _has(db, t):
    k = "has:" + t
    if k not in _G:
        _G[k] = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone())
    return _G[k]


DOC = {"SI": "Sale bill", "PI": "Purchase bill", "SR": "Sale return", "PR": "Purchase return"}


def user_report_text(db, u_row, frm, to, money=True):
    R = user_entries(db, u_row["username"], frm, to)
    L = []
    if R["slips"]:
        L.append("*Godown slips: %d*" % len(R["slips"]))
        for s in R["slips"]:
            st = ("bill %s" % s["inv"]) if s["status"] == "billed" else ("cancel" if s["status"] == "cancelled" else "*bill not made, since %s*" % _age(s["created_at"]))
            L.append("- %s %s %s: %s (%s) - %s" % (s["created_at"][11:16] if frm == to else _dmy(s["created_at"])[:5], s["number"], SLIP_KIND.get(s["kind"], s["kind"]),
                                                  _short(s["pname"] or "", 28), _short(_slip_lines(db, s["id"]), 90), st))
    if R["recv"]:
        L.append("*Goods received: %d*" % len(R["recv"]))
        for r in R["recv"]:
            L.append("- %s %s %s (%s)" % (_dmy(r["rdate"])[:5], r["number"], _short(r["pname"] or "", 28), r["status"]))
    bills = [x for x in R["bills"] if not x["counter"]]
    pos = [x for x in R["bills"] if x["counter"]]
    if bills:
        L.append("*Bills: %d*" % len(bills))
        for x in bills[:40]:
            L.append("- %s %s %s%s" % (x["number"], DOC.get(x["doc_type"], x["doc_type"]), _short(x["pname"] or "", 28), (" " + _rs(x["total"])) if money else ""))
    if pos:
        si = [x for x in pos if x["doc_type"] == "SI"]
        sr = [x for x in pos if x["doc_type"] == "SR"]
        L.append("*Counter: %d bill%s*%s" % (len(si), (", %d return" % len(sr)) if sr else "",
                                             (" sale %s" % _rs(sum(x["total"] for x in si) - sum(x["total"] for x in sr))) if money else ""))
    if R["vouchers"]:
        L.append("*Vouchers: %d*" % len(R["vouchers"]))
        for v in R["vouchers"][:30]:
            L.append("- %s %s%s" % (v["vno"], _short(v["narration"] or "", 40), (" " + _rs(v["amt"] or 0)) if money else ""))
    w = [x for x in R["waiting"] if x["status"] == "pending"]
    if w:
        L.append("*Waiting for approval: %d*" % len(w))
        for x in w:
            L.append("- %s %s%s, for %s" % (x["number"], _short(x["label"], 40), (" " + _rs(x["amount"])) if (money and x["amount"]) else "", _age(x["created_at"])))
    other = {k: n for k, n in R["acts"].items() if k.split(".")[0] in ("item", "party", "count", "label", "stock", "gatepass", "barcode")}
    if other:
        L.append("Work pending: " + ", ".join("%s %d" % (k, n) for k, n in sorted(other.items(), key=lambda x: -x[1])[:8]))
    return L, R


def t_user_activity(db, u, out, user="", date_from=None, date_to=None):
    frm = _d(date_from, _today())
    to = _d(date_to) or (frm if date_from else _today())
    if not user:
        user = u["username"]
    us, ch = _users_like(db, user)
    if not us:
        if ch:
            return _choices("user", ch, lambda r: "%s (%s)" % (r["username"], r["full_name"] or r["role"]))
        return _not_found("user", user)
    if us["username"] != u["username"]:
        _need(u, "reports")
    L, R = user_report_text(db, us, frm, to, money=AB.can(u, "reports"))
    head = "%s (%s) - %s" % (us["full_name"] or us["username"], us["username"], _dmy(frm) if frm == to else "%s se %s" % (_dmy(frm), _dmy(to)))
    out.text("Work: " + head, "\n".join(L) if L else "No entries in this time.")
    return {"user": us["username"], "slips": len(R["slips"]), "bills": len(R["bills"]), "vouchers": len(R["vouchers"]),
            "waiting_approval": len([x for x in R["waiting"] if x["status"] == "pending"]),
            "slips_not_billed": len([s for s in R["slips"] if s["status"] == "open"]), "note": "The bot is sending the report itself."}


def pending_lists(db):
    P = {}
    P["slips"] = [dict(r) for r in db.execute(
        "SELECT s.id, s.number, s.kind, s.created_at, s.created_by, p.name pname FROM gslip s LEFT JOIN party p ON p.id=s.party_id WHERE s.status='open' "
        "ORDER BY s.created_at")] if _has(db, "gslip") else []
    P["approvals"] = [dict(r) for r in db.execute("SELECT number, label, amount, created_at, created_by FROM pending WHERE status='pending' ORDER BY id")]
    P["trips"] = [dict(r) for r in db.execute("SELECT t.number, t.tdate, t.created_by, p.name mill FROM trip t LEFT JOIN party p ON p.id=t.mill_id "
                                              "WHERE t.status='draft' ORDER BY t.id")] if _has(db, "trip") else []
    P["recv"] = [dict(r) for r in db.execute("SELECT r.number, r.rdate, r.created_at, r.created_by, p.name pname FROM recv r LEFT JOIN party p ON p.id=r.party_id "
                                             "WHERE r.status='open' ORDER BY r.id")] if _has(db, "recv") else []
    sp = []
    if _has(db, "gslip"):
        since = (dt.datetime.now() - dt.timedelta(days=7)).isoformat(timespec="minutes")
        for r in db.execute("SELECT created_at, billed_at FROM gslip WHERE status='billed' AND billed_at>?", (since,)):
            try:
                a = dt.datetime.fromisoformat(r[0].replace("T", " ")[:16])
                b = dt.datetime.fromisoformat(r[1].replace("T", " ")[:16])
                sp.append((b - a).total_seconds() / 3600)
            except (ValueError, AttributeError):
                pass
    P["speed"] = (len(sp), sum(sp) / len(sp), max(sp)) if sp else None
    return P


def pending_text(db, money=True, short=False):
    P = pending_lists(db)
    L = []
    if P["slips"]:
        old = P["slips"][0]
        L.append("*Godown slips without a bill: %d* (oldest since %s)" % (len(P["slips"]), _age(old["created_at"])))
        if not short:
            for s in P["slips"][:30]:
                L.append("- %s %s: %s (%s) - for %s, %s" % (s["number"], SLIP_KIND.get(s["kind"], s["kind"]), _short(s["pname"] or "", 26),
                                                         _short(_slip_lines(db, s["id"]), 60), _age(s["created_at"]), s["created_by"]))
    if P["approvals"]:
        L.append("*Waiting for approval: %d* (oldest since %s)" % (len(P["approvals"]), _age(P["approvals"][0]["created_at"])))
        if not short:
            for x in P["approvals"][:30]:
                L.append("- %s %s%s - %s, for %s" % (x["number"], _short(x["label"], 40), (" " + _rs(x["amount"])) if (money and x["amount"]) else "",
                                                   x["created_by"], _age(x["created_at"])))
    if P["recv"]:
        L.append("*Receive (GRN) bill not made: %d*" % len(P["recv"]))
        if not short:
            for r in P["recv"][:15]:
                L.append("- %s %s, for %s" % (r["number"], _short(r["pname"] or "", 28), _age(r["created_at"] or r["rdate"])))
    if P["trips"]:
        L.append("*Mill trip draft: %d*" % len(P["trips"]))
        if not short:
            for t in P["trips"][:15]:
                L.append("- %s %s (%s)" % (t["number"], _dmy(t["tdate"]), _short(t["mill"] or "", 25)))
    if P["speed"]:
        n, avg, mx = P["speed"]
        L.append("Last 7 days: %d slips billed, %.1f hours on average from slip to bill, %.1f hours at most." % (n, avg, mx))
    return L, P


def t_pending_work(db, u, out):
    _need(u, "reports", "approve", "post")
    L, P = pending_text(db, money=AB.can(u, "reports"))
    out.text("Pending work (%s)" % dt.datetime.now().strftime("%d-%m %H:%M"), "\n".join(L) if L else "No slip or bill is pending.")
    return {"slips_open": len(P["slips"]), "approvals_waiting": len(P["approvals"]), "trip_drafts": len(P["trips"]), "receive_open": len(P["recv"]),
            "oldest_slip_age": _age(P["slips"][0]["created_at"]) if P["slips"] else "", "note": "The bot is sending the list itself."}


def _find_doc_no(db, no):
    t = re.sub(r"\s+", "", str(no or "").upper())
    if not t:
        return None
    for tbl, col in (("invoice", "number"), ("journal", "vno"), ("gslip", "number"), ("trip", "number"), ("pending", "number")):
        if tbl in ("gslip", "trip") and not _has(db, tbl):
            continue
        r = db.execute("SELECT * FROM %s WHERE UPPER(%s)=?" % (tbl, col), (t,)).fetchone()
        if r:
            return tbl, r
    m = re.match(r"([A-Z]*)[-]?([A-Z]?)(\d+)$", t)
    if m:
        pre, s, num = m.group(1), m.group(2), int(m.group(3))
        for tbl, col in (("invoice", "number"), ("journal", "vno"), ("gslip", "number")):
            if tbl == "gslip" and not _has(db, tbl):
                continue
            rows = db.execute("SELECT * FROM %s WHERE %s LIKE ? ORDER BY id DESC LIMIT 20" % (tbl, col), ("%" + str(num),)).fetchall()
            rows = [r for r in rows if re.sub(r"\D", "", r[col]).lstrip("0") == str(num) and (not pre or r[col].upper().startswith(pre))]
            if len(rows) == 1:
                return tbl, rows[0]
            if rows:
                return "many", [r[col] for r in rows]
    return None


def t_bill_detail(db, u, out, number):
    _need(u, "view", "reports", "recover")
    f = _find_doc_no(db, number)
    if not f:
        return _not_found("bill", number)
    tbl, r = f
    if tbl == "many":
        return {"ambiguous": True, "kind": "bill", "choices": [{"n": i + 1, "name": x} for i, x in enumerate(r)]}
    money = AB.can(u, "reports") or AB.can(u, "recover")
    if tbl == "journal" and r["ref_type"] == "invoice" and r["ref_id"]:
        inv = db.execute("SELECT * FROM invoice WHERE id=?", (r["ref_id"],)).fetchone()
        if inv:
            tbl, r = "invoice", inv
    if tbl == "invoice":
        p = db.execute("SELECT name FROM party WHERE id=?", (r["party_id"],)).fetchone()
        jv = db.execute("SELECT vno FROM journal WHERE id=?", (r["journal_id"],)).fetchone() if r["journal_id"] else None
        lines = db.execute("SELECT l.*, it.name, it.brand, it.weight_kg FROM invoice_line l JOIN item it ON it.id=l.item_id WHERE l.invoice_id=? ORDER BY l.id",
                           (r["id"],)).fetchall()
        L = ["%s, %s, %s" % (DOC.get(r["doc_type"], r["doc_type"]) + (" (counter)" if r["counter"] else ""), _dmy(r["doc_date"]), (p[0] if p else "Cash")),
             "Status: %s, banaya: %s%s" % (r["status"], r["created_by"] or "", (", voucher %s" % jv[0]) if jv else "")]
        for x in lines:
            s = "- %s x%s" % (_short(_ilabel(x), 38), _q(x["qty"]))
            if money:
                s += " @%s = %s" % (_n(rs(x["rate"]), 2 if x["rate"] % 100 else 0), _n(rs(x["amount"])))
                if _wide(u) and x["cost"] is not None and r["doc_type"] == "SI":
                    s += " (cost %s)" % _n(rs(x["cost"]))
            L.append(s)
        if money:
            L.append("*Total: %s*" % _rs(r["total"]))
            if r["discount"]:
                L.append("Discount: %s" % _rs(r["discount"]))
        out.text("Bill %s" % r["number"], "\n".join(L))
        return {"bill": r["number"], "type": r["doc_type"], "date": r["doc_date"], "party": p[0] if p else "", "total": rs(r["total"]) if money else None,
                "status": r["status"], "lines": len(lines), "note": "The bot is sending the bill itself."}
    if tbl == "journal":
        _need(u, "reports", "post")
        ls = db.execute("SELECT l.debit, l.credit, l.memo, a.name FROM journal_line l JOIN account a ON a.id=l.account_id WHERE l.journal_id=? ORDER BY l.id",
                        (r["id"],)).fetchall()
        L = ["%s, %s" % (r["vtype"], _dmy(r["vdate"])), r["narration"] or "", "Banaya: %s%s%s" % (r["created_by"] or "", (", approve: %s" % r["approved_by"]) if r["approved_by"] else "",
                                                                                            ", DELETE (void) ho chuka" if r["voided"] else "")]
        for x in ls:
            L.append("- %s: %s %s%s" % (_short(x["name"], 34), "Dr" if x["debit"] else "Cr", _n(rs(x["debit"] or x["credit"])), (" (%s)" % x["memo"]) if x["memo"] else ""))
        out.text("Voucher %s" % r["vno"], "\n".join(L))
        return {"voucher": r["vno"], "note": "The bot is sending the voucher itself."}
    if tbl == "gslip":
        p = db.execute("SELECT name FROM party WHERE id=?", (r["party_id"],)).fetchone()
        inv = db.execute("SELECT number FROM invoice WHERE id=?", (r["invoice_id"],)).fetchone() if r["invoice_id"] else None
        L = ["%s, %s, %s" % (SLIP_KIND.get(r["kind"], r["kind"]), _dmy(r["sdate"]), p[0] if p else ""), "Banaya: %s (%s)" % (r["created_by"], (r["created_at"] or "")[:16].replace("T", " ")),
             ("Bill: %s (%s ne, %s)" % (inv[0] if inv else "", r["billed_by"], (r["billed_at"] or "")[:16].replace("T", " "))) if r["status"] == "billed" else
             ("Cancel: %s" % r["cancel_note"]) if r["status"] == "cancelled" else "*Bill not made yet (since %s)*" % _age(r["created_at"])]
        for x in db.execute("SELECT l.qty, l.rate, it.name, it.brand, it.weight_kg FROM gslip_line l JOIN item it ON it.id=l.item_id WHERE l.slip_id=? ORDER BY l.id", (r["id"],)):
            L.append("- %s x%s%s" % (_short(_ilabel(x), 38), _q(x["qty"]), (" @%s" % _n(rs(x["rate"]), 2)) if (money and x["rate"]) else ""))
        out.text("Godown slip %s" % r["number"], "\n".join(L))
        return {"slip": r["number"], "status": r["status"], "note": "The bot is sending the slip itself."}
    if tbl == "trip":
        _need(u, "reports", "post")
        from . import trip as TP
        c = TP.compute(db, r["id"])
        return {"trip": r["number"], "date": r["tdate"], "status": r["status"], "summary": {k: v for k, v in c.items() if not k.startswith("_") and not isinstance(v, (list, dict))}}
    if tbl == "pending":
        _need(u, "approve", "reports")
        return {"approval": r["number"], "label": r["label"], "status": r["status"], "amount": rs(r["amount"] or 0), "by": r["created_by"], "at": r["created_at"],
                "summary": _short(r["summary"], 800)}
    return _not_found("bill", number)


def t_sales_report(db, u, out, date_from=None, date_to=None, kind="sale", group_by="item", party="", item=""):
    _need(u, "reports")
    frm = _d(date_from, _today())
    to = _d(date_to) or (frm if date_from else _today())
    dt_main, dt_ret = ("SI", "SR") if kind != "purchase" else ("PI", "PR")
    cond, args = ["v.status='posted'", "v.doc_date BETWEEN ? AND ?"], [frm.isoformat(), to.isoformat()]
    if party:
        k, row = _party_or_account(db, u, party)
        if k != "party":
            return row if k in ("choices", "none") else _not_found("party", party)
        cond.append("v.party_id=?")
        args.append(row["id"])
    if item:
        got = find_items(db, item, limit=30)
        ids = [r["id"] for s, r in got if s >= max(0.6, got[0][0] - 0.15)] if got else []
        if not ids:
            return _not_found("item", item)
        cond.append("l.item_id IN (%s)" % ",".join("?" * len(ids)))
        args += ids
    gb = {"item": "it.id", "party": "v.party_id", "day": "v.doc_date", "user": "v.created_by"}.get(group_by, "it.id")
    lab = {"item": "it.name || ' ' || COALESCE(it.brand,'') || CASE WHEN it.weight_kg THEN ' ' || it.weight_kg || ' kg' ELSE '' END",
           "party": "COALESCE(p.name,'Cash / counter')", "day": "v.doc_date", "user": "v.created_by"}.get(group_by, "it.name")
    q = ("SELECT %s g, %s lab, SUM(CASE WHEN v.doc_type=? THEN l.qty ELSE -l.qty END) qty, SUM(CASE WHEN v.doc_type=? THEN l.amount ELSE -l.amount END) amt, "
         "SUM(CASE WHEN v.doc_type=? THEN COALESCE(l.cost,0) ELSE -COALESCE(l.cost,0) END) cost, COUNT(DISTINCT v.id) n FROM invoice v JOIN invoice_line l ON l.invoice_id=v.id "
         "JOIN item it ON it.id=l.item_id LEFT JOIN party p ON p.id=v.party_id WHERE v.doc_type IN (?,?) AND %s GROUP BY 1 ORDER BY amt DESC") % (gb, lab, " AND ".join(cond))
    rows = db.execute(q, [dt_main, dt_main, dt_main, dt_main, dt_ret] + args).fetchall()
    tot = sum(r["amt"] for r in rows)
    profit = _wide(u) and kind != "purchase"
    tc = sum(r["cost"] for r in rows)
    L = ["%s se %s" % (_dmy(frm), _dmy(to)) if frm != to else _dmy(frm)]
    for r in rows[:40]:
        s = "- %s: %s%s" % (_short(r["lab"], 38), ("qty %s, " % _q(r["qty"])) if group_by == "item" else "", _rs(r["amt"]))
        if profit and r["amt"]:
            s += " (profit %s)" % _rs(r["amt"] - r["cost"])
        L.append(s)
    if len(rows) > 40:
        L.append("... and %d more" % (len(rows) - 40))
    L.append("*Kul: %s*%s" % (_rs(tot), (", profit %s" % _rs(tot - tc)) if profit else ""))
    out.text("%s report" % ("Purchase" if kind == "purchase" else "Sale"), "\n".join(L))
    return {"total": rs(tot), "profit": rs(tot - tc) if profit else None, "rows": len(rows),
            "top": [{"name": r["lab"], "amount": rs(r["amt"])} for r in rows[:8]], "note": "The bot is sending the report itself."}


def t_day_summary(db, u, out, date=None):
    _need(u, "reports")
    d = _d(date, _today())
    T = AB.totals(db, d.isoformat())
    body = AB.night_text(db, u, d.isoformat()) if T else "No work was done on this day."
    out.text("Summary %s" % _dmy(d), body)
    return {"date": d.isoformat(), "note": "The bot is sending the day's summary itself."}


def t_cash_bank(db, u, out):
    _need(u, "reports")
    from . import dash2 as D2
    d = D2.dashboard(db, _today().isoformat())
    res = {"cash_in_hand": d.get("cash"), "bank": d.get("bank")}
    accs = db.execute("SELECT a.id, a.name, a.code FROM account a WHERE a.is_group=0 AND a.active=1 AND (a.code LIKE '11%' OR a.code LIKE '12%') AND a.party_id IS NULL").fetchall()
    bl = []
    for a in accs:
        b = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND " + _live(),
                       (a["id"],)).fetchone()[0]
        if b:
            bl.append({"account": a["name"], "balance": rs(b)})
    res["accounts"] = bl
    res["counters"] = [{"user": r["user"], "at_counter": r.get("still_at_counter"), "status": r.get("status")} for r in AB.counter_rows(db, _today().isoformat())]
    L = ["Cash: *Rs %s* | Bank: *Rs %s*" % (_n(res["cash_in_hand"] or 0), _n(res["bank"] or 0))]
    L += ["- %s: Rs %s" % (_short(a["account"], 34), _n(a["balance"])) for a in bl]
    L += ["- counter %s: Rs %s, %s" % (c["user"], _n(c["at_counter"] or 0), "band" if c["status"] == "Closed" else "khula") for c in res["counters"]]
    out.text("Cash and bank (%s)" % _dmy(_today()), "\n".join(L))
    res["note"] = "The bot is sending this itself."
    return res


def _recv_rows(db, u, kind="customer", only_late=False):
    """(day, rows): who owes us (or whom we owe) with the late part and the oldest late bill's days, late first, then the biggest."""
    from . import reports as R
    vend = kind in ("vendor", "supplier")
    day = _today()
    ag = R.aging(db, day.isoformat(), "supplier" if vend else "customer")
    lim = None
    if u:
        try:
            from . import mobile as M
            lim = M.limited(db, u)
        except Exception:
            pass
    res = []
    for r in ag.get("rows") or []:
        if lim is not None and r.get("party_id") not in lim:
            continue
        late = (r.get("d1_30") or 0) + (r.get("d31_60") or 0) + (r.get("d61_90") or 0) + (r.get("d90_plus") or 0)
        bal = (r.get("total") or 0) - (r.get("advance") or 0)
        if bal <= 0 or (only_late and not late):
            continue
        res.append({"party_id": r.get("party_id"), "party": r["party"], "phone": r.get("phone") or "", "balance": bal, "not_due": r.get("not_due") or 0,
                    "late": late, "d1_30": r.get("d1_30") or 0, "d31_60": r.get("d31_60") or 0, "d61_90": r.get("d61_90") or 0, "over_90": r.get("d90_plus") or 0,
                    "days": 0})
    for x in res:                                      # how old the oldest unpaid bill is
        if x["late"]:
            try:
                bl = R.aging_bills(db, day.isoformat(), x["party_id"])
                x["days"] = max([b["days_late"] for b in bl["bills"]] or [0])
            except Exception:
                pass
    res.sort(key=lambda x: (-x["late"], -x["balance"]))
    return day, res


def t_receivables(db, u, out, kind="customer", only_late=False, limit=40, pdf=True):
    """who owes how much (or whom we owe): party wise, late first, with the oldest bill's days; the full list also as a PDF.
    v18g: the customers' list comes as the narrow phone PDF + PNG pages (party, kul, due, din), like the bad debts list."""
    if not (AB.can(u, "reports") or AB.can(u, "recover")):
        raise Denied("This is not in your login.")
    vend = kind in ("vendor", "supplier")
    day, res = _recv_rows(db, u, kind, only_late)
    tot, tl = sum(x["balance"] for x in res), sum(x["late"] for x in res)
    n_late = sum(1 for x in res if x["late"])
    lim_n = max(1, min(int(limit or 40), 80))
    title = ("Payments due (suppliers)" if vend else ("Overdue balance" if only_late else "Balance / recovery")) + " (%s)" % _dmy(day)
    if not res:
        out.text(title, "Nothing outstanding." if not only_late else "Nothing overdue.")
        return {"parties": 0, "total": 0, "late": 0, "note": "Told the user that nothing is outstanding."}
    if pdf:                                            # v18g: phone layout (message = khulasa, list = PDF + PNG pages)
        try:
            from . import abotbd
            r = abotbd.rec_build(db, u, only_late, (day, res), "vendor" if vend else "customer")
        except Exception as e:
            sys.stderr.write("v18g recovery phone list failed: %r\n" % (e,))
            r = None
        if r:
            out.text(title, "\n".join(r["summary"]) + "\n\nThe full list is in the PDF / pictures.")
            out.doc("%s %s.pdf" % (r["base"], r["day"]), doc_put(db, u, "recovery.pdf", r["pdf"]))
            for i, png in enumerate(r["pngs"], 1):
                out.doc("%s %s page %d.png" % (r["base"], r["day"], i), doc_put(db, u, "recovery.png", png))
            return {"parties": len(res), "total": round(tot), "late": round(tl), "late_parties": n_late,
                    "top": [{"party": x["party"], "balance": round(x["balance"]), "late": round(x["late"]), "oldest_days": x["days"]} for x in res[:8]],
                    "note": "The bot is sending the summary message, PDF and pictures itself; do not repeat them."}
    L = ["*Kul: Rs %s* (%d parties)" % (_n(tot), len(res))]
    if not vend:
        L.append("Late: Rs %s (%d parties) | not due yet: Rs %s" % (_n(tl), n_late, _n(tot - tl)))
    L.append("")
    for i, x in enumerate(res[:lim_n], 1):
        s = "%d) %s: *Rs %s*" % (i, _short(x["party"], 32), _n(x["balance"]))
        if x["late"] and not vend:
            s += " | late Rs %s, %d din" % (_n(x["late"]), x["days"])
        elif not vend:
            s += " | not due yet"
        L.append(s)
    if len(res) > lim_n:
        L.append("... and %d more parties (full list in the PDF)" % (len(res) - lim_n))
    out.text(title, "\n".join(L))
    if pdf:
        cols = [("#", 24, "r"), ("Party", 0, "l"), ("Phone", 78, "l"), ("Total due", 74, "r"), ("Not due", 64, "r"), ("1-30 days", 64, "r"),
                ("31-60", 62, "r"), ("61-90", 62, "r"), ("Over 90", 62, "r"), ("Days late", 46, "r")]
        rows = [[str(i), x["party"], x["phone"], _n(x["balance"]), _n(x["not_due"]) if x["not_due"] else "", _n(x["d1_30"]) if x["d1_30"] else "",
                 _n(x["d31_60"]) if x["d31_60"] else "", _n(x["d61_90"]) if x["d61_90"] else "", _n(x["over_90"]) if x["over_90"] else "",
                 str(x["days"]) if x["days"] else ""] for i, x in enumerate(res, 1)]
        tr = ["", "Total (%d parties)" % len(res), "", _n(tot), _n(sum(x["not_due"] for x in res)), _n(sum(x["d1_30"] for x in res)),
              _n(sum(x["d31_60"] for x in res)), _n(sum(x["d61_90"] for x in res)), _n(sum(x["over_90"] for x in res)), ""]
        data = table_pdf("Payables (vendors)" if vend else "Receivables / Recovery list",
                         "As on %s - late first, then the biggest" % _dmy(day), cols, rows, tr, landscape=True)
        out.doc("%s %s.pdf" % ("Payables" if vend else "Recovery list", day.strftime("%d-%m-%Y")), doc_put(db, u, "recovery.pdf", data))
    return {"parties": len(res), "total": round(tot), "late": round(tl), "late_parties": n_late,
            "top": [{"party": x["party"], "balance": round(x["balance"]), "late": round(x["late"]), "oldest_days": x["days"]} for x in res[:8]],
            "note": "The bot is sending the full list in a message and PDF itself; do not repeat it."}


def t_collections(db, u, out, date_from=None, date_to=None):
    """recovery received: customer payments (cash / bank receipts, and online transfers booked as JV) party wise."""
    if not (AB.can(u, "reports") or AB.can(u, "recover")):
        raise Denied("This is not in your login.")
    frm = _d(date_from, _today())
    to = _d(date_to) or (frm if date_from else _today())
    if frm > to:
        frm, to = to, frm
    lim = None
    try:
        from . import mobile as M
        lim = M.limited(db, u)
    except Exception:
        pass
    js = db.execute("SELECT j.id, j.vtype FROM journal j WHERE j.vtype IN ('RV','JV') AND j.vdate BETWEEN ? AND ? AND " + _live(),
                    (frm.isoformat(), to.isoformat())).fetchall()
    per, how = {}, {}
    for j in js:
        ls = db.execute("SELECT l.debit, l.credit, a.code, a.name, a.party_id, p.kind, p.name pname FROM journal_line l JOIN account a ON a.id=l.account_id "
                        "LEFT JOIN party p ON p.id=a.party_id WHERE l.journal_id=?", (j["id"],)).fetchall()
        money_in = [l for l in ls if l["debit"] and not l["party_id"] and (str(l["code"] or "").startswith("11") or str(l["code"] or "").startswith("12"))]
        if not money_in:
            continue
        via = "cash" if all(str(l["code"] or "").startswith("11") for l in money_in) else "bank"
        for l in ls:
            if l["party_id"] and l["kind"] == "customer" and l["credit"] > l["debit"] and (lim is None or l["party_id"] in lim):
                per[l["pname"]] = per.get(l["pname"], 0) + l["credit"] - l["debit"]
                how.setdefault(l["pname"], set()).add(via)
    rows = sorted(per.items(), key=lambda x: -x[1])
    tot = sum(v for k, v in rows)
    L = ["%s" % (_dmy(frm) if frm == to else "%s se %s" % (_dmy(frm), _dmy(to))), "*Total collected: Rs %s* (%d parties)" % (_n(rs(tot)), len(rows)), ""]
    for i, (k, v) in enumerate(rows[:60], 1):
        L.append("%d) %s: Rs %s (%s)" % (i, _short(k, 34), _n(rs(v)), "/".join(sorted(how[k]))))
    if len(rows) > 60:
        L.append("... and %d more" % (len(rows) - 60))
    if not rows:
        L.append("No money was collected in this time.")
    out.text("Recovery mili (wasooli)", "\n".join(L))
    return {"total": rs(tot), "parties": len(rows), "top": [{"party": k, "amount": rs(v)} for k, v in rows[:8]], "note": "The bot is sending the list itself."}


def t_bad_debts(db, u, out):
    from . import abotbd
    return abotbd.t_bad_debts(db, u, out)


def t_mazdoori(db, u, out, days=7):
    """v18i: godown labour check - work done (bori in + out) against the mazdoori paid, day by day."""
    if not AB.can(u, "reports"):
        raise Denied("This is not in your login.")
    from . import mazdoori as MZ
    try:
        days = max(1, min(int(days or 7), 31))
    except (TypeError, ValueError):
        days = 7
    to = _today()
    r = MZ.report(db, (to - dt.timedelta(days=days - 1)).isoformat(), to.isoformat())
    out.text("Mazdoori check (%d din)" % days, "\n".join(MZ.lines(r, days)))
    return {"bori": r["bori"], "paid": r["paid"], "per_bori": r["per_bori"], "rate": r["rate_used"], "should": r["should"], "diff": r["diff"],
            "formula": "work = (KG into the godown + out) / 50; should cost = work x rate (setting mz_rate, otherwise the average)",
            "note": "The bot is sending the message itself; do not repeat it."}


def t_audit(db, u, out, date=None):
    _need(u, "audit")
    d = _d(date, _today())
    fs = AB.findings(db, d.isoformat())
    return {"date": d.isoformat(), "findings": [{"check": f.get("check"), "level": f.get("level"), "detail": _short(f.get("detail"), 200), "by": f.get("by")} for f in fs[:40]],
            "count": len(fs)}


def t_counter(db, u, out, date=None):
    if not (AB.can(u, "reports") or AB.can(u, "pos")):
        raise Denied("This is not in your login.")
    d = _d(date, _today())
    rows = AB.counter_rows(db, d.isoformat())
    if not AB.can(u, "reports"):
        rows = [r for r in rows if r["user"] == u["username"]]
    return {"date": d.isoformat(), "counters": rows}


def t_my_work(db, u, out):
    from . import mywork as MW
    return {"work": [{"what": it["label"], "count": it["n"]} for it in MW.compute(db, u) if not it["soft"]][:20]}


SCHEMA = ("ONLY for this sql_query tool's raw rows: money columns are in PAISA (divide by 100), quantities x1000 (divide by 1000); every other tool already gives whole currency units. Tables (SQLite). Live journals only: journal.voided=0 AND journal.reversal_of IS NULL. "
          "account(id,code,name,type,parent_id,is_group,party_id); party(id,name,kind[customer|supplier|transporter],phone,city,credit_days,account_id,active); "
          "item(id,name,brand,unit,weight_kg,sale_price,wholesale_price,category,active); journal(id,vno,vdate,vtype[SI,PI,SR,PR,RV,PV,JV,TRP,FRT,OB,VOID],narration,"
          "ref_type,ref_id,voided,reversal_of,created_by,created_at,approved_by); journal_line(id,journal_id,account_id,debit,credit,due_date,memo); "
          "invoice(id,doc_type[SI,PI,SR,PR],number,doc_date,party_id,total,discount,status[posted|void],created_by,counter[NULL or retail/wholesale for POS],trip_id,journal_id,"
          "created_at,gatepass,vehicle_no); invoice_line(id,invoice_id,item_id,qty,rate,amount,cost); stock_move(id,item_id,godown_id,qty,value,mdate,doc_type,doc_id); "
          "gslip(id,number,kind[sale|purchase|return],sdate,party_id,status[open|billed|cancelled],created_by,created_at,invoice_id,billed_by,billed_at); "
          "gslip_line(slip_id,item_id,qty,rate); pending(id,number,label,amount,status[pending|approved|rejected],created_by,created_at,decided_by,decided_at); "
          "trip(id,number,tdate,status,mill_id,vehicle_id); freight(id,fdate,vehicle_id,amount,charge_to,party_id); user(username,role,full_name,active); "
          "audit(ts,username,action,detail); counter_cash(cdate,username,counter,kind,amount); pdc(kind,party_id,cheque_no,bank,amount,cheque_date,status); "
          "sorder(id,number,odate,party_id,status); godown(id,name).")


def t_sql(db, u, out, sql):
    if not _boss(u):
        raise Denied("This is only for the owner / admin.")
    s = str(sql or "").strip().rstrip(";").strip()
    if not re.match(r"(?is)^(select|with)\b", s) or ";" in s:
        return {"error": "Only one SELECT query."}
    if re.search(r"(?i)\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex)\b", s):
        return {"error": "Read-only query."}
    t0 = time.time()

    def stop():
        return 1 if time.time() - t0 > 3 else 0
    try:
        db.execute("PRAGMA query_only=ON")
        db.set_progress_handler(stop, 20000)
        cur = db.execute("SELECT * FROM (%s) LIMIT 60" % s)
        cols = [c[0] for c in cur.description]
        rows = [list(r) for r in cur.fetchall()]
    except Exception as e:
        return {"error": _short(str(e), 300)}
    finally:
        db.set_progress_handler(None, 0)
        db.execute("PRAGMA query_only=OFF")
    return {"columns": cols, "rows": rows, "count": len(rows), "note": "Money is in paisa (divide by 100), qty in thousandths (divide by 1000)."}


# name, function, description, properties, required
TOOLS = [
    ("party_ledger", t_party_ledger, "The full ledger of a party (customer / vendor) or an account (cash, bank, expense...): the bot sends the message and PDF itself. "
     "Use this when the user writes only a party name, or asks for an account / ledger / statement. The name may be misspelt.",
     {"party": {"type": "string", "description": "party ya account ka naam (jaisa user ne likha)"},
      "date_from": {"type": "string", "description": "YYYY-MM-DD, khali = shuru se"}, "date_to": {"type": "string", "description": "YYYY-MM-DD, khali = aaj"},
      "items": {"type": "boolean", "description": "bills ke items saath (default true)"}, "pdf": {"type": "boolean", "description": "PDF bhi (default true)"}}, ["party"]),
    ("party_info", t_party_info, "Short party summary: balance, overdue, last payment, phone, credit days.", {"party": {"type": "string"}}, ["party"]),
    ("item_stock", t_item_stock, "Stock of an item (bags / kg), last purchase rate, average cost. A partial or misspelt name works too.",
     {"item": {"type": "string"}}, ["item"]),
    ("item_movements", t_item_movements, "Where an item's stock came from and went, and when (with bill number and party).",
     {"item": {"type": "string"}, "date_from": {"type": "string"}, "date_to": {"type": "string"}}, ["item"]),
    ("user_activity", t_user_activity, "What entries a user (e.g. the store keeper, the cashier, the accountant) made: warehouse slips (sale / purchase / return), bills, "
     "vouchers, entries waiting for approval, whether bills were made and how long they are pending. Empty user = the one asking.",
     {"user": {"type": "string", "description": "username ya naam, jaise store, counter1"}, "date_from": {"type": "string"}, "date_to": {"type": "string"}}, []),
    ("pending_work", t_pending_work, "What is pending and since when: godown slips without a bill (no rate entered yet), entries waiting for approval, "
     "receiving (GRN), mill trip drafts; the average time from slip to bill.", {}, []),
    ("bill_detail", t_bill_detail, "Full detail of a bill / voucher / warehouse slip / trip by its number (a partial number works too, e.g. 1234 or SS-45).",
     {"number": {"type": "string"}}, ["number"]),
    ("sales_report", t_sales_report, "Sale or purchase report for a period: by item / party / day / user, with profit (for the owner).",
     {"date_from": {"type": "string"}, "date_to": {"type": "string"}, "kind": {"type": "string", "enum": ["sale", "purchase"]},
      "group_by": {"type": "string", "enum": ["item", "party", "day", "user"]}, "party": {"type": "string"}, "item": {"type": "string"}}, []),
    ("day_summary", t_day_summary, "The full summary of a day (sale, purchase, cash, expenses, profit, counters).", {"date": {"type": "string"}}, []),
    ("cash_bank", t_cash_bank, "How much money is in cash in hand, bank accounts and counters.", {}, []),
    ("bad_debts", t_bad_debts, "Bad debts list: OLD BAD DEBTS, NEW BAD DEBTS and customers who paid nothing since the ERP started (1 Nov); "
     "only party, amount, days; the bot sends a phone-size PDF and PNG pictures itself. 'bad debts', 'lost money' = this.", {}, []),
    ("mazdoori", t_mazdoori, "Godown labour account: how many bags came in and went out each day (counted as 50 kg), how much labour was paid, "
     "the cost per bag, and how much it should have been at the rate. 'labour', 'is labour right?', 'loading unloading' = this.",
     {"days": {"type": "integer", "description": "how many days (default 7)"}}, []),
    ("receivables", t_receivables, "Dues / recovery / outstanding / credit list: how much customers owe us (or we owe vendors), party wise, overdue first, "
     "the oldest bill's days. The bot sends a summary, a phone-size PDF and PNG pictures itself. 'who owes how much', 'recovery of all parties', 'late payments' = this.",
     {"kind": {"type": "string", "enum": ["customer", "vendor"]}, "only_late": {"type": "boolean"}, "limit": {"type": "integer"}}, []),
    ("collections", t_collections, "Collections: how much recovery (payment) came from customers on a day / in a time, party wise, cash or bank. 'how much recovery yesterday', "
     "'how much payment came today' = this.", {"date_from": {"type": "string"}, "date_to": {"type": "string"}}, []),
    ("audit_findings", t_audit, "Smart audit mistakes / doubts of a day.", {"date": {"type": "string"}}, []),
    ("counter_report", t_counter, "Counter (POS) sale, short / over, closed or not.", {"date": {"type": "string"}}, []),
    ("my_work", t_my_work, "This user's own pending work (My work).", {}, []),
    ("sql_query", t_sql, "Owner / admin only: any other question with no tool above, one SELECT query on the ERP database. " + SCHEMA,
     {"sql": {"type": "string"}}, ["sql"]),
]
TOOL_FN = {t[0]: t[1] for t in TOOLS}


def tool_defs(u):
    out = []
    for n, fn, desc, props, req in TOOLS:
        if n == "sql_query" and not _boss(u):
            continue
        out.append({"name": n, "description": desc, "input_schema": {"type": "object", "properties": props, "required": req}})
    if out:
        out[-1] = dict(out[-1], cache_control={"type": "ephemeral"})
    return out


def run_tool(db, u, name, args, out):
    fn = TOOL_FN.get(name)
    if not fn or (name == "sql_query" and not _boss(u)):
        return json.dumps({"error": "this tool is not for you"})
    try:
        res = fn(db, u, out, **{k: v for k, v in (args or {}).items() if v not in (None, "")})
    except Denied as e:
        res = {"not_allowed": str(e)}
    except ErpError as e:
        res = {"error": str(e)}
    except TypeError as e:
        res = {"error": "galat input: %s" % _short(str(e), 200)}
    except Exception as e:
        sys.stderr.write("v18c bot tool %s failed: %r\n" % (name, e))
        res = {"error": "this part has not run yet"}
    if isinstance(res, dict) and name != "sql_query":
        res = dict(res, amounts="currency units (already in currency units: do not divide or multiply by 100)")
    s = json.dumps(res, ensure_ascii=False, default=str)
    if len(s) > 9000:
        s = s[:9000] + "...(baqi kaat diya)"
    return s


# ---------------------------------------------------------------- the AI: jobs that the pump carries to the Claude API
def system_prompt(db, u):
    now = dt.datetime.now()
    role = u.get("role") or ""
    return ("You are the WhatsApp / Telegram bot of the Karvaan ERP of " + (setting(db, "company", "") or "this business") + ". "
            "Today is %s, time %s. Asked by: %s (%s), rights: %s.\n"
            "Rules:\n"
            "- Always answer in the same language the user writes in; short, clear, WhatsApp style (*bold*). No long introduction.\n"
            "- Amounts from tools (except sql_query) are already in the shop's currency (" + (setting(db, "currency", "Rs") or "Rs") + "): write the number exactly as it is with that currency, never divide by 100, never add cents (.xx).\n"
            "- Take every ERP number from the tools; never guess or make up a number. If the question is reversed, incomplete or misspelt, work out what is meant.\n"
            "- Only a party name = its ledger (party_ledger). Only an item name = stock (item_stock). The name of a user / staff member or 'store keeper' = "
            "user_activity (store keeper = username 'store'). 'pending', 'no rate yet', 'bills not made' = pending_work.\n"
            "- If a tool returns 'ambiguous', ask the user which one: a numbered list '1) ...' (for WhatsApp write '1)', not '1.'). If the user's next answer "
            "is a number or part of a name, take it from the last list and run the same tool again.\n"
            "- If a tool returns 'not_found', search for similar names or ask the user for the right name.\n"
            "- When a tool says the bot is sending the report / ledger / list itself, do not write its content again: just one short line (or nothing).\n"
            "- If 'not_allowed' comes back, say that this is not in their login.\n"
            "- The bot only reads: making, changing, deleting or approving entries is done in the ERP itself; say so if asked.\n"
            "- Give dates to tools as YYYY-MM-DD: work out today, yesterday, this week, this month, last month yourself. Write amounts as 'Rs 123,456', not 'Rs 1,23,456'.\n"
            "- 'dues', 'recovery list', 'who owes how much', 'everyone's balance', 'late payments' = receivables. 'recovery made / payment came / money collected' "
            "(kitni mili) = collections. 'we owe', 'vendors' = receivables kind=vendor.\n"
            "- Words: bori/katta = bag, khata/hisaab = ledger, baqaya/udhaar = balance, lene hain = owed by the customer, dene hain = owed to the vendor, maal aaya = purchase, maal gaya = sale.") % (
        now.strftime("%A %d-%m-%Y (%Y-%m-%d)"), now.strftime("%H:%M"), AB.name(u), u.get("username"), role)


def history(db, username, channel, limit=8):
    rows = db.execute("SELECT role, text, at FROM abot_chat WHERE username=? AND channel=? ORDER BY oid DESC LIMIT ?", (username, channel, limit)).fetchall()
    rows = [r for r in reversed(rows) if time.time() - r["at"] < 3 * 3600]
    msgs = []
    for r in rows:
        role = "user" if r["role"] == "user" else "assistant"
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n" + r["text"]
        else:
            msgs.append({"role": role, "content": r["text"]})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    if msgs and msgs[-1]["role"] == "user":                 # an unanswered question before this one
        msgs.append({"role": "assistant", "content": "(answer not sent)"})
    return msgs


def chat_add(db, username, channel, role, text):
    db.execute("INSERT INTO abot_chat(username, channel, at, role, text) VALUES(?,?,?,?,?)", (username, channel, time.time(), role, _short(text, 1500)))


def ai_ready(c):
    return bool(c.get("ai_on") and c.get("ai_key"))


def new_job(db, u, channel, target, text):
    """a question -> a job (the pump takes it on its next call). Returns the job id."""
    c = AB.cfg(db)
    text = _short(str(text or "").strip(), 1500)
    n = db.execute("SELECT COUNT(*) FROM abot_ai WHERE username=? AND made>?", (u["username"], time.time() - 3600)).fetchone()[0]
    day = db.execute("SELECT COUNT(*) FROM abot_ai WHERE made>?", (time.time() - 86400,)).fetchone()[0]
    msgs = history(db, u["username"], channel) + [{"role": "user", "content": text}]
    st = "ready"
    err = ""
    if n >= MAX_PER_HOUR or day >= int(c.get("ai_daily") or 400):
        st, err = "limit", "limit"
    cur = db.execute("INSERT INTO abot_ai(made, username, channel, target, text, state, msgs, updated, err) VALUES(?,?,?,?,?,?,?,?,?)",
                     (time.time(), u["username"], channel, target or "", text, st, json.dumps(msgs, ensure_ascii=False), time.time(), err))
    jid = cur.lastrowid
    chat_add(db, u["username"], channel, "user", text)
    if st == "limit":
        _fallback(db, jid, "Today's limit of bot questions is used up; a direct answer:")
    elif channel == "tg" and target:
        db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, body) VALUES(?,?,?,?,?,?,?)",
                   (time.time(), u["username"], "tg_api", "sendChatAction", "info", "typing", json.dumps({"chat_id": target, "action": "typing"})))
    return jid


def requests(db, c):
    """jobs waiting for the AI -> HTTPS requests for the pump."""
    now = time.time()
    db.execute("UPDATE abot_ai SET state='ready' WHERE state='asking' AND updated<?", (now - 150,))
    out = []
    if not ai_ready(c):
        for r in db.execute("SELECT oid FROM abot_ai WHERE state='ready'").fetchall():
            _fallback(db, r[0])
        return out
    for j in db.execute("SELECT * FROM abot_ai WHERE state='ready' AND next_at<=? ORDER BY oid LIMIT 4", (now,)).fetchall():
        u = AB.user(db, j["username"])
        if not u:
            db.execute("UPDATE abot_ai SET state='fail', err='no user' WHERE oid=?", (j["oid"],))
            continue
        body = {"model": c.get("ai_model") or "claude-haiku-5-5", "max_tokens": 1500,
                "system": [{"type": "text", "text": system_prompt(db, u), "cache_control": {"type": "ephemeral"}}],
                "tools": tool_defs(u), "messages": json.loads(j["msgs"] or "[]")}
        cur = db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, arg, state, taken) VALUES(?,?,?,?,?,?,?,?,?)",
                         (now, j["username"], "ai", "", "ai", "AI", str(j["oid"]), "taking", now))
        db.execute("UPDATE abot_ai SET state='asking', updated=? WHERE oid=?", (now, j["oid"]))
        out.append({"oid": cur.lastrowid, "url": API_URL, "method": "POST", "full": True, "timeout": 90,
                    "headers": {"x-api-key": c.get("ai_key"), "anthropic-version": "2023-06-01", "content-type": "application/json"},
                    "body_b64": base64.b64encode(json.dumps(body, ensure_ascii=False).encode()).decode()})
    return out


def on_result(db, out_row, status, text):
    """the AI answered (or failed) for one job."""
    db.execute("UPDATE abot_out SET state=?, sent=?, err=? WHERE oid=?", ("sent" if 200 <= status < 300 else "fail", time.time(),
                                                                           "" if 200 <= status < 300 else _short("%s %s" % (status, text), 300), out_row["oid"]))
    try:
        jid = int(out_row["arg"])
    except (TypeError, ValueError):
        return
    j = db.execute("SELECT * FROM abot_ai WHERE oid=?", (jid,)).fetchone()
    if not j or j["state"] != "asking":
        return
    if not 200 <= status < 300:
        AB.kv_set(db, "ai_error", "%s: %s %s" % (dt.datetime.now().strftime("%d-%m %H:%M"), status, _short(text, 200)))
        if status in (429, 500, 502, 503, 504, 529, 0) and (j["tries"] or 0) < 3:
            db.execute("UPDATE abot_ai SET state='ready', tries=tries+1, next_at=?, updated=? WHERE oid=?", (time.time() + 4 * (j["tries"] + 1), time.time(), jid))
            return
        db.execute("UPDATE abot_ai SET state='fail', err=? WHERE oid=?", (_short("%s %s" % (status, text), 300), jid))
        _fallback(db, jid)
        return
    try:
        res = json.loads(text)
    except ValueError:
        db.execute("UPDATE abot_ai SET state='fail', err='bad answer' WHERE oid=?", (jid,))
        _fallback(db, jid)
        return
    AB.kv_set(db, "ai_error", "")
    us = res.get("usage") or {}
    tin = (us.get("input_tokens") or 0) + (us.get("cache_read_input_tokens") or 0) + (us.get("cache_creation_input_tokens") or 0)
    db.execute("UPDATE abot_ai SET tin=tin+?, tout=tout+?, rounds=rounds+1 WHERE oid=?", (tin, us.get("output_tokens") or 0, jid))
    content = res.get("content") or []
    msgs = json.loads(j["msgs"] or "[]")
    msgs.append({"role": "assistant", "content": content})
    outs = json.loads(j["outs"] or "[]")
    calls = [b for b in content if b.get("type") == "tool_use"]
    if calls and res.get("stop_reason") == "tool_use" and (j["rounds"] or 0) + 1 < MAX_ROUNDS:
        u = AB.user(db, j["username"])
        o = Out()
        results = []
        for b in calls:
            results.append({"type": "tool_result", "tool_use_id": b.get("id"), "content": run_tool(db, u, b.get("name"), b.get("input") or {}, o)})
        outs += o.items
        msgs.append({"role": "user", "content": results})
        db.execute("UPDATE abot_ai SET state='ready', msgs=?, outs=?, tries=0, next_at=0, updated=? WHERE oid=?",
                   (json.dumps(msgs, ensure_ascii=False), json.dumps(outs, ensure_ascii=False), time.time(), jid))
        return
    txt = "\n".join(b.get("text") or "" for b in content if b.get("type") == "text").strip()
    if txt and any(o.get("type") == "text" for o in outs) and (len(txt) > 220 or txt.count("\n") > 2):
        txt = ""                                          # the report itself is sent; the AI's retelling would only repeat (or garble) it
    if not txt and not outs:
        txt = "Could not make an answer. Please write the question a little differently."
    db.execute("UPDATE abot_ai SET state='done', msgs=?, outs=?, answer=?, updated=? WHERE oid=?",
               (json.dumps(msgs, ensure_ascii=False)[-60000:], json.dumps(outs, ensure_ascii=False), txt, time.time(), jid))
    deliver(db, jid)


def _fallback(db, jid, lead=""):
    """no AI (off / key wrong / down): the plain command answer, with fuzzy names."""
    j = db.execute("SELECT * FROM abot_ai WHERE oid=?", (jid,)).fetchone()
    u = AB.user(db, j["username"]) if j else None
    if not u:
        return
    o = Out()
    try:
        t, b, go, arg = plain_answer(db, u, j["text"], o)
        txt = ("%s\n\n" % lead if lead else "") + ("*%s*\n%s" % (t, b) if t else b)
    except ErpError as e:
        txt = str(e)
    except Exception as e:
        sys.stderr.write("v18c bot fallback failed: %r\n" % (e,))
        txt = "Could not make an answer right now. Please try again in a while."
    db.execute("UPDATE abot_ai SET state='done', answer=?, outs=?, updated=? WHERE oid=?", (txt, json.dumps(o.items, ensure_ascii=False), time.time(), jid))
    deliver(db, jid)


def _split(text):
    """long text -> pieces that fit one WhatsApp / Telegram message (cut at line ends)."""
    parts, cur = [], ""
    for line in str(text or "").split("\n"):
        while len(line) > MSG_MAX:
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(line[:MSG_MAX])
            line = line[MSG_MAX:]
        if cur and len(cur) + len(line) + 1 > MSG_MAX:
            parts.append(cur)
            cur = ""
        cur = cur + "\n" + line if cur else line
    if cur.strip():
        parts.append(cur)
    return parts or [""]


def doc_url(token, name):
    return "%s/api/abot/doc/%s/%s" % (SITE, token, re.sub(r"[^A-Za-z0-9_.-]+", "_", name))


def deliver(db, jid):
    """the answer (and the tools' ready reports and PDFs) to where the question came from."""
    j = db.execute("SELECT * FROM abot_ai WHERE oid=?", (jid,)).fetchone()
    if not j:
        return
    outs = json.loads(j["outs"] or "[]")
    ans = (j["answer"] or "").strip()
    chat_add(db, j["username"], j["channel"], "assistant", ans + "".join("\n[%s bheja]" % (o.get("title") or o.get("name")) for o in outs))
    if j["channel"] not in ("wa", "tg"):
        return                                            # the Bot screen reads it from the job
    now = time.time()

    def put(kind, title, body, arg=""):
        db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, body, arg) VALUES(?,?,?,?,?,?,?,?)",
                   (now, j["username"], j["channel"] if kind != "doc" else j["channel"] + "_doc", j["target"], "reply", _short(title, 200), body, arg))
    if ans:
        for part in _split(ans):
            put("text", "", part)
    for o in outs:
        if o["type"] == "text":
            ps = _split(o["body"])
            for i, part in enumerate(ps):
                put("text", o["title"] + ((" (%d/%d)" % (i + 1, len(ps))) if len(ps) > 1 else ""), part)
        elif o["type"] == "doc":
            put("doc", o["name"], o["name"], doc_url(o["token"], o["name"]))
    db.execute("INSERT INTO abot_out(made, username, channel, kind, title, body, state) VALUES(?,?,?,?,?,?,?)",
               (now, j["username"], "inbox", "reply", _short(j["text"], 150), _short(ans + "".join("\n\n*%s*\n%s" % (o["title"], o["body"]) for o in outs if o["type"] == "text"), 6000), "kept"))


def job_view(db, jid, username):
    j = db.execute("SELECT * FROM abot_ai WHERE oid=? AND username=?", (jid, username)).fetchone()
    if not j:
        raise ErpError("Not found")
    if j["state"] not in ("done", "fail") or (j["state"] == "fail" and not j["answer"]):
        return {"done": False}
    outs = json.loads(j["outs"] or "[]")
    return {"done": True, "answer": j["answer"], "outs": [dict(o, url=doc_url(o["token"], o["name"])) if o["type"] == "doc" else o for o in outs]}


# ---------------------------------------------------------------- without the AI: commands, and plain names (fuzzy)
FILLER = set("ka ki ke ko do de dein dena dedo bhejo bhejdo bhej send please plz pls batao bata btao btado bta btaa hai hain hy hn he kya kia kitna kitni kitne "
             "kitnay ktna ktne mujhe muje zara jaldi aur or ya the tha thi wala wali wale walay ab abhi tak se main mein me mai show dikhao dikha dikhado check "
             "karo kr kro krdo kardo ne kiya kar rha raha rahe rhe hua hue huwa ho hon hoga sir bhai jee ji yaar".split())
W_LEDGER = {"ledger", "ledgar", "lejar", "khata", "khaata", "khatta", "hisaab", "hisab", "hesab", "statement"}
W_STOCK = {"stock", "stok", "stoke", "stck", "inventory", "qty", "quantity", "godown", "gudam", "godam", "bacha", "bachi", "bache", "pada", "pari", "para"}
W_DUES = {"dues", "due", "dew", "dewz", "duez", "recovery", "recoveri", "rcovery", "recvery", "recovry", "recoverys", "wasooli", "wasuli", "wasoli", "vasooli",
          "vasuli", "baqaya", "bakaya", "baqiya", "bakiya", "baqaye", "bakaye", "bqaya", "udhar", "udhaar", "udaar", "udhari", "udhaari", "receivable",
          "receivables", "outstanding", "aging", "ageing", "overdue", "recievable", "recievables"}
W_LATE = {"late", "lait", "leit", "overdue", "purane", "purana", "purani", "lambe", "der"}
W_OWE = {"lena", "lene", "lenay", "leny", "baki", "baqi", "baaki", "paise", "paisay", "paisa", "raqam", "rakam", "payment", "payments", "pement"}
W_PAY = {"payable", "payables", "vendor", "vendors", "supplier", "suppliers", "dene", "denay", "deny"}
W_SALE = {"sale", "sales", "sail", "sell", "bikri", "bikree", "biki", "becha", "bechi", "farokht", "sold"}
W_PUR = {"purchase", "purchases", "parchase", "purchse", "kharid", "khareed", "kharida", "khareeda", "kharidari", "khareedari", "kharidi", "bought"}
W_PROFIT = {"munafa", "munafah", "profit", "nafa", "faida", "fayda", "margin"}
W_CASH = {"cash", "kash", "bank", "galla", "gallah", "naqd", "naqdi", "naqad"}
W_ALL = {"sari", "sare", "saari", "saare", "sab", "sabhi", "sb", "all", "parties", "party", "partyon", "partiyon", "partio", "customer", "customers", "kiske",
         "kis", "kinke", "kin", "kon", "kaun", "kaunsi", "konsi", "kaunse", "konse", "ooper", "upar", "oopar", "uper", "opar", "par", "pe", "pr", "jo", "jin",
         "jinke", "wo", "woh", "list", "report", "total", "kul", "log", "logo", "logon", "din", "days", "zyada", "ziada", "gaye", "gai", "gya", "gaya", "pending",
         "item", "items", "maal", "mal", "rate", "hai", "detail", "tafseel", "puri", "poori", "pura", "poora", "aaj", "kal", "today", "is", "iss", "pichle",
         "mahine", "mahina", "month", "hafte", "hafta", "week", "saal", "year", "roz", "daily", "har", "ek", "wise", "wize", "wala", "wali", "balance",
         "naam", "name", "bhi", "sirf", "only", "wa", "x", "aani", "ani", "aana", "aane", "ane", "baqi", "hona"}
W_CHAT = {"haal", "hal", "kaise", "kese", "kaisay", "kesay", "kaisa", "kesa", "theek", "thik", "shukriya", "shukria", "thanks", "thank", "thx", "ok", "okay",
          "acha", "achha", "acha", "good", "nice", "hello", "hi", "hey", "salam", "aoa", "assalam", "assalamualaikum", "alaikum", "walaikum", "help", "madad",
          "menu", "start", "?", "kon", "ho", "tum", "aap", "bot", "g", "jee", "ji", "han", "haan", "nahi", "no", "yes"}
W_DONE = {"hui", "hoi", "huwi", "aayi", "aai", "ayi", "aaya", "aya", "mili", "mila", "wasool", "received", "receive", "collection", "collect", "jama", "aagai", "agai"}
W_SKIP = W_CHAT | FILLER | W_LEDGER | W_STOCK | W_DUES | W_LATE | W_OWE | W_PAY | W_SALE | W_PUR | W_PROFIT | W_CASH | W_ALL


def _period(ws, low):
    """(from, to) from the words: aaj, kal, is hafte, is mahine, pichle mahine, dd-mm ... dd-mm; None when nothing said."""
    t = _today()
    ds = re.findall(r"\b(\d{1,2}[-/.]\d{1,2}(?:[-/.]\d{2,4})?)\b", low)
    if ds:
        a = _d(ds[0])
        b = _d(ds[1]) if len(ds) > 1 else a
        if a and b:
            return (min(a, b), max(a, b))
    w = set(ws)
    if w & {"mahine", "mahina", "month", "mah"}:
        if w & {"pichle", "pichla", "last", "guzre"}:
            end = t.replace(day=1) - dt.timedelta(days=1)
            return end.replace(day=1), end
        return t.replace(day=1), t
    if w & {"hafte", "hafta", "week"}:
        return t - dt.timedelta(days=6), t
    if w & {"saal", "year"}:
        return t.replace(month=1, day=1), t
    if w & {"kal", "yesterday"}:
        y = t - dt.timedelta(days=1)
        return y, y
    if w & {"aaj", "today", "aj"}:
        return t, t
    return None


def _help(u, asked=""):
    lead = ("Did not fully understand '%s'.\n\n" % _short(asked, 60)) if asked else ""
    ex = ["- *name* (e.g. corner market) = that party's ledger + PDF",
          "- *dues* / recovery / who owes how much = list of all parties (PDF + picture)",
          "- *late dues* = only the overdue ones",
          "- *payables* / vendors = whom we owe and how much (PDF + picture)",
          "- *bad debts* = old / new bad debts and parties that never paid (PDF + picture)",
          "- *labour* = bags in + out each day, labour paid, cost per bag",
          "- *stock sugar* = stock of an item (spelling does not matter)",
          "- *today's sale* / this month's purchase / profit",
          "- *pending* = which slips have no bill yet, and since when",
          "- *store* = the store keeper's entries",
          "- *cash* = cash, bank, counters",
          "- *bill SI-S01691* = detail of a bill"]
    note = "\n\n(With AI on, the bot understands any kind of question by itself.)"
    return ("Did not understand" if asked else "Karvaan bot", lead + "Ask like this:\n" + "\n".join(ex) + note, "abot", "")


def plain_answer(db, u, text, out):
    """the answer without the AI: what the user wants from the words (any order, Roman Urdu or English, spelling mistakes ok)."""
    try:
        return _plain(db, u, text, out)
    except Denied as e:
        return ("Not allowed", str(e), "abot", "")


def _party_hit(db, u, rest, need=0.8):
    if not rest or not (AB.can(u, "recover") or AB.can(u, "reports")):
        return None
    got = find_parties(db, u, rest)
    return got if got and got[0][0] >= need else None


def _item_hit(db, u, rest, need=0.75):
    if not rest or not (AB.can(u, "view") or AB.can(u, "stock") or AB.can(u, "pos")):
        return None
    got = find_items(db, rest, limit=10)
    return got if got and got[0][0] >= need else None


def _which(db, u, rest, need=0.85):
    """('party'|'item'|None, hits) for a bare name: the better match wins; a product word (sugar, atta, dalda...) goes to the item."""
    words = _norm(rest).split()
    if not words or (len(words) == 1 and len(words[0]) < 4):
        return None, None
    pp, ip = _party_hit(db, u, rest, need), _item_hit(db, u, rest, need - 0.05)
    if pp and ip:
        iv = _vocab(db, "item", "SELECT name || ' ' || COALESCE(brand,'') FROM item WHERE active=1")
        pv = _vocab(db, "party", "SELECT name || ' ' || COALESCE(city,'') FROM party WHERE active=1")
        product = all(iv.get(w, 0) >= 3 and iv.get(w, 0) >= pv.get(w, 0) for w in words if not w.isdigit())
        if product or ip[0][0] > pp[0][0] + 0.02:
            return "item", ip
        return "party", pp
    return ("party", pp) if pp else ("item", ip) if ip else (None, None)


def _plain(db, u, text, out):
    t = str(text or "").strip()
    low = t.lower()
    m = re.match(r"^(bill|voucher|slip|invoice)\s+(.+)$", low) or re.search(r"\b((?:si|pi|sr|pr|rv|pv|jv|gs|trp|trip|ob)-?s?\d{2,6})\b", low)
    if m:
        return _plain_tool(t_bill_detail(db, u, out, m.group(m.lastindex)), "Bill")
    ws = re.findall(r"[a-z0-9./-]+", low)
    W = set(ws)
    rest = " ".join(w for w in ws if w not in W_SKIP and not re.match(r"^\d{1,2}[-/.]\d{1,2}", w))
    nrest = len(rest.split())
    if not ws or W <= (W_CHAT | FILLER):
        return _help(u)
    # 0a) mazdoori check (v18i)
    if W & {"mazdoori", "mazdori", "mazduri", "mazdoory", "labour", "labor", "labhour", "lebar", "utrai", "ladai"}:
        return _plain_tool(t_mazdoori(db, u, out), "Mazdoori")
    # 0) bad debts list (v18f)
    if W & {"bad", "baddebt", "baddebts", "debt", "debts", "dept", "depts", "doobi", "dubi", "doobay"}:
        return _plain_tool(t_bad_debts(db, u, out), "Bad debts")
    # 1) dues / recovery: who owes how much
    if (W & W_DUES or (W & W_OWE and W & W_ALL) or (W & W_LATE and W & (W_OWE | {"parties", "party", "payment", "payments"}))) and not W & W_PAY:
        if low.strip() in ("recovery", "recovery list", "recovery kal", "wasooli", "vasooli"):
            return AB.answer(db, u, low)
        pr = _period(ws, low)
        if W & W_DONE or (W & {"kitni", "kitna"} and pr and W & {"recovery", "wasooli", "vasooli", "payment", "payments"}):
            pr = pr or (_today(), _today())
            return _plain_tool(t_collections(db, u, out, pr[0].isoformat(), pr[1].isoformat()), "Collections")
        hit = _party_hit(db, u, rest) if nrest else None
        if hit:
            return AB.answer(db, u, "party " + rest)
        only_late = bool(W & W_LATE) and not W & {"ya", "or", "more", "sab", "sari", "saari", "all"}
        return _plain_tool(t_receivables(db, u, out, "customer", only_late=only_late), "Dues")
    # 2) what we owe: vendors
    if W & W_PAY or "dena hai" in low or "dene hain" in low or "we owe" in low or "payable" in low:
        hit = _party_hit(db, u, rest) if nrest else None
        if hit:
            return AB.answer(db, u, "party " + rest)
        return _plain_tool(t_receivables(db, u, out, "vendor"), "Dues")
    # 3) pending slips / approvals
    if W & {"pending", "pendng", "pendig"} or "bill nahi" in low or "rate nahi" in low or "post nahi" in low or (W & {"slip", "slips"} and W & W_LATE):
        if W & {"approval", "approvals", "approve"}:
            return AB.answer(db, u, "approval")
        return _plain_tool(t_pending_work(db, u, out), "Pending")
    # 4) a user's work (the store man)
    m = re.match(r"^(user|staff)\s+(.+)$", low)
    if m:
        return _plain_tool(t_user_activity(db, u, out, m.group(2)), "Kaam")
    if "store" in W and not W & W_STOCK and nrest <= 2:
        pr = _period(ws, low)
        return _plain_tool(t_user_activity(db, u, out, "store", pr[0].isoformat() if pr else None, pr[1].isoformat() if pr else None), "Kaam")
    # 5) sale / purchase / profit reports
    if W & (W_SALE | W_PUR | W_PROFIT) and not W & {"slip", "slips"}:
        if W & {"aaj", "today", "kal", "yesterday"} and nrest == 0 and not W & (W_PUR | W_PROFIT) and len(ws) <= 4:
            return AB.answer(db, u, "kal" if W & {"kal", "yesterday"} else "aaj")
        pr = _period(ws, low) or (_today(), _today())
        kind = "purchase" if W & W_PUR and not W & W_SALE else "sale"
        gb = "party" if W & {"party", "parties", "customer", "customers", "vendor", "vendors"} else "day" if W & {"roz", "daily", "din"} else \
            "user" if W & {"user", "staff", "users"} else "item"
        party = item = ""
        if nrest:
            k, _h = _which(db, u, rest, 0.82)
            party, item = (rest, "") if k == "party" else ("", rest) if k == "item" else ("", "")
        return _plain_tool(t_sales_report(db, u, out, pr[0].isoformat(), pr[1].isoformat(), kind, gb, party, item), "Report")
    # 6) cash and bank
    if (W & W_CASH and nrest <= 1) or (W == {"balance"} or (W - FILLER) == {"balance"}):
        _need(u, "reports")
        return _plain_tool(t_cash_bank(db, u, out), "Cash")
    # 7) a party's ledger / balance
    if W & W_LEDGER or ("balance" in W and nrest):
        if not nrest:
            return ("Whose?", "Also write the party name, e.g.: ledger corner market", "abot", "")
        if "balance" in W and not W & W_LEDGER:
            return AB.answer(db, u, "party " + rest)
        return _plain_tool(t_party_ledger(db, u, out, rest, *(x.isoformat() for x in (_period(ws, low) or ()))), "Ledger")
    # 8) an item's stock
    if W & W_STOCK or W & {"maal", "mal", "rate"} and nrest:
        if not nrest:
            return ("Kaun sa item?", "Also write the item name, e.g.: stock sugar", "abot", "")
        if not _item_hit(db, u, rest, 0.6):
            return ("Not found", "No item named '%s' was found. Please check the name." % rest, "abot", "")
        return _plain_tool(t_item_stock(db, u, out, rest), "Stock")
    # 9) the short commands the bot always knew (aaj, kal, cash, audit, counter, kaam, ...)
    if len(ws) <= 3:
        tt, b, go, arg = AB.answer(db, u, t)
        if tt != "Did not understand":
            return tt, b, go, arg
    # 10) just a name (a few words): party -> ledger, item -> stock
    if 0 < nrest <= 4:
        k, _h = _which(db, u, rest, 0.85)
        if k == "party":
            return _plain_tool(t_party_ledger(db, u, out, rest), "Ledger")
        if k == "item":
            return _plain_tool(t_item_stock(db, u, out, rest), "Stock")
    return _help(u, t)


def _plain_tool(r, what):
    if r.get("ambiguous"):
        return ("Kaun sa?", "\n".join("%d) %s" % (c["n"], c["name"]) for c in r["choices"]) + "\n\nPoora naam likh kar dobara bhejein.", "abot", "")
    if r.get("not_found"):
        return ("Not found", "'%s' was not found. Please check the name." % r.get("asked"), "abot", "")
    if r.get("not_allowed"):
        return ("Not allowed", r["not_allowed"], "abot", "")
    return ("", "", "abot", "")


# ---------------------------------------------------------------- PDF files (a small writer: no outside library)
HELV = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + [278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722,
        667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500,
        556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]
HELVB = [278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + [333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722,
         667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556,
         611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584]


def _tw(s, size, bold=False):
    t = HELVB if bold else HELV
    return sum(t[ord(ch) - 32] if 32 <= ord(ch) < 127 else 556 for ch in s) * size / 1000.0


def _pdf_s(s):
    s = str(s or "").encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").replace("\r", " ").replace("\n", " ")


def _fit(s, w, size, bold=False):
    s = str(s or "")
    if _tw(s, size, bold) <= w:
        return s
    while s and _tw(s + "...", size, bold) > w:
        s = s[:-1]
    return s + "..."


def _region(s):
    try:
        from .i18n import loc
        return loc(s)
    except Exception:
        return s


class Pdf:
    W, H = 595.28, 841.89

    def __init__(self):
        self.pages = []
        self.cur = None

    def page(self):
        self.cur = []
        self.pages.append(self.cur)

    def text(self, x, y, s, size=9, bold=False, align="l", gray=0):
        s = _region(str(s or ""))
        w = _tw(s, size, bold)
        x = x - w if align == "r" else x - w / 2 if align == "c" else x
        self.cur.append("%s BT /%s %.1f Tf %.2f %.2f Td (%s) Tj ET%s" % ("%.2f g" % gray if gray else "", "F2" if bold else "F1", size, x, y, _pdf_s(s), " 0 g" if gray else ""))

    def line(self, x1, y1, x2, y2, w=0.5, gray=0.6):
        self.cur.append("%.2f G %.2f w %.2f %.2f m %.2f %.2f l S 0 G" % (gray, w, x1, y1, x2, y2))

    def box(self, x, y, w, h, gray=0.92):
        self.cur.append("%.2f g %.2f %.2f %.2f %.2f re f 0 g" % (gray, x, y, w, h))

    def bytes(self):
        objs = []

        def add(o):
            objs.append(o)
            return len(objs)
        add("<< /Type /Catalog /Pages 2 0 R >>")
        add(None)
        f1 = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2 = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        kids = []
        for p in self.pages:
            data = "\n".join(p).encode("latin-1", "replace")
            c = add("<< /Length %d >>\nstream\n" % len(data) + data.decode("latin-1") + "\nendstream")
            kids.append(add("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> /Contents %d 0 R >>"
                            % (self.W, self.H, f1, f2, c)))
        objs[1] = "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join("%d 0 R" % k for k in kids), len(kids))
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offs = []
        for i, o in enumerate(objs):
            offs.append(len(out))
            out += ("%d 0 obj\n" % (i + 1)).encode() + o.encode("latin-1", "replace") + b"\nendobj\n"
        x = len(out)
        out += ("xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)).encode()
        for o in offs:
            out += ("%010d 00000 n \n" % o).encode()
        out += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)).encode()
        return bytes(out)


def table_pdf(title, sub, cols, rows, total=None, landscape=False):
    """an A4 table: cols = [(name, width or 0 for the rest, align)], rows = lists of text."""
    P = Pdf()
    if landscape:
        P.W, P.H = Pdf.H, P.W
    M, top = 24, P.H - 30
    fixed = sum(c[1] for c in cols)
    cols = [(n, (w or (P.W - 2 * M - fixed)), a) for n, w, a in cols]
    xs, x = [], M
    for c in cols:
        xs.append(x)
        x += c[1]

    def header():
        P.page()
        y = top
        P.text(P.W / 2, y, _company_name(), 15, True, "c")
        y -= 16
        P.text(M, y, _fit(title, 360, 12, True), 12, True)
        P.text(P.W - M, y, "Printed: %s" % dt.datetime.now().strftime("%d-%m-%Y %H:%M"), 8, False, "r", 0.4)
        y -= 13
        if sub:
            P.text(M, y, _fit(sub, P.W - 2 * M, 9), 9, False, "l", 0.3)
        y -= 14
        P.box(M, y - 4, P.W - 2 * M, 15, 0.88)
        for (n, w, a), x0 in zip(cols, xs):
            P.text(x0 + (w - 3 if a == "r" else 3), y, n, 8, True, a)
        return y - 15

    y = header()
    for i, r in enumerate(rows):
        if y < 46:
            y = header()
        if i % 2:
            P.box(M, y - 3, P.W - 2 * M, 11.5, 0.96)
        for (n, w, a), x0, v in zip(cols, xs, r):
            P.text(x0 + (w - 3 if a == "r" else 3), y, _fit(v, w - 5, 7.8), 7.8, False, a)
        y -= 11.5
    if total:
        if y < 50:
            y = header()
        P.line(M, y + 8, P.W - M, y + 8, 0.8, 0.3)
        for (n, w, a), x0, v in zip(cols, xs, total):
            P.text(x0 + (w - 3 if a == "r" else 3), y - 2, _fit(v, w - 5, 8.2, True), 8.2, True, a)
    for i, p in enumerate(P.pages):
        p.append("BT /F1 7.5 Tf %.2f 18 Td (%s) Tj ET" % (P.W - M - _tw("Page %d of %d" % (i + 1, len(P.pages)), 7.5), _pdf_s("Page %d of %d" % (i + 1, len(P.pages)))))
        p.append("BT /F1 7.5 Tf %.2f 18 Td (%s) Tj ET" % (M, _pdf_s("Karvaan - system generated")))
    return P.bytes()


def ledger_pdf(title, sub, frm, to, opening, rows, items, pkind):
    P = Pdf()
    M, top = 28, Pdf.H - 30
    cols = [("Date", 52, "l"), ("Voucher", 66, "l"), ("Description", 0, "l"), ("Debit", 70, "r"), ("Credit", 70, "r"), ("Balance", 84, "r")]
    fixed = sum(c[1] for c in cols)
    cols[2] = ("Description", Pdf.W - 2 * M - fixed, "l")
    xs, x = [], M
    for c in cols:
        xs.append(x)
        x += c[1]
    pages_total = [0]

    def header():
        P.page()
        y = top
        P.text(Pdf.W / 2, y, _company_name(), 15, True, "c")
        y -= 15
        P.text(Pdf.W / 2, y, "Party Ledger / Account Statement", 9.5, False, "c", 0.3)
        y -= 20
        P.text(M, y, _fit(title, 330, 12, True), 12, True)
        P.text(Pdf.W - M, y, "Period: %s to %s" % (_dmy(frm) if frm else "start", _dmy(to)), 9, False, "r")
        y -= 13
        if sub:
            P.text(M, y, _fit(sub, 330, 9), 9, False, "l", 0.3)
        P.text(Pdf.W - M, y, "Printed: %s" % dt.datetime.now().strftime("%d-%m-%Y %H:%M"), 8, False, "r", 0.4)
        y -= 14
        P.box(M, y - 4, Pdf.W - 2 * M, 15, 0.88)
        for (n, w, a), x0 in zip(cols, xs):
            P.text(x0 + (w - 3 if a == "r" else 3), y, n, 8.5, True, a)
        return y - 16

    def bal(v):
        return "%s %s" % (_n(rs(abs(v)), 2), "Dr" if v >= 0 else "Cr") if v else "0.00"

    y = header()
    P.text(xs[2] + 3, y, "Opening balance", 8.5, True)
    P.text(xs[5] + cols[5][1] - 3, y, bal(opening), 8.5, True, "r")
    y -= 13
    td = tc = 0
    for r in rows:
        its = items.get(r["jid"]) or []
        need = 12 + 10 * len(its)
        if y - need < 40:
            y = header()
        td += r["dr"]
        tc += r["cr"]
        P.text(xs[0] + 3, y, _dmy(r["date"]), 8.2)
        P.text(xs[1] + 3, y, _fit(r["vno"], cols[1][1] - 5, 8.2), 8.2)
        P.text(xs[2] + 3, y, _fit(r["text"], cols[2][1] - 6, 8.2), 8.2)
        if r["dr"]:
            P.text(xs[3] + cols[3][1] - 3, y, _n(rs(r["dr"]), 2), 8.2, False, "r")
        if r["cr"]:
            P.text(xs[4] + cols[4][1] - 3, y, _n(rs(r["cr"]), 2), 8.2, False, "r")
        P.text(xs[5] + cols[5][1] - 3, y, bal(r["bal"]), 8.2, False, "r")
        y -= 10
        for lab, qty, rate, amount in its:
            P.text(xs[2] + 12, y, _fit("%s  x%s @ %s = %s" % (lab, qty, _n(rate, 2), _n(amount, 2)), cols[2][1] + cols[3][1] - 14, 7.4), 7.4, False, "l", 0.35)
            y -= 9.5
        P.line(M, y + 6, Pdf.W - M, y + 6, 0.3, 0.85)
        y -= 3
    if y < 70:
        y = header()
    P.line(M, y + 8, Pdf.W - M, y + 8, 0.8, 0.3)
    P.text(xs[2] + 3, y - 2, "Total", 9, True)
    P.text(xs[3] + cols[3][1] - 3, y - 2, _n(rs(td), 2), 9, True, "r")
    P.text(xs[4] + cols[4][1] - 3, y - 2, _n(rs(tc), 2), 9, True, "r")
    close = rows[-1]["bal"] if rows else opening
    y -= 18
    P.box(M, y - 5, Pdf.W - 2 * M, 17, 0.9)
    P.text(M + 4, y, "Closing balance: %s" % _bal_txt(pkind, close).replace("Rs ", "Rs. "), 10, True)
    for i, p in enumerate(P.pages):
        p.append("BT /F1 7.5 Tf %.2f 18 Td (%s) Tj ET" % (Pdf.W - M - _tw("Page %d of %d" % (i + 1, len(P.pages)), 7.5), _pdf_s("Page %d of %d" % (i + 1, len(P.pages)))))
        p.append("BT /F1 7.5 Tf %.2f 18 Td (%s) Tj ET" % (M, _pdf_s("Karvaan - system generated")))
    return P.bytes()


def doc_put(db, u, name, data):
    tok = secrets.token_urlsafe(18)
    db.execute("INSERT INTO abot_doc(token, made, username, name, data) VALUES(?,?,?,?,?)", (tok, time.time(), (u or {}).get("username", ""), name, data))
    return tok


def api_doc(ctx):
    """a PDF the bot made (the link is secret and lives 3 days): WhatsApp / Telegram fetch it from here."""
    db = AB._db()
    r = db.execute("SELECT * FROM abot_doc WHERE token=?", (ctx["m"].group(1),)).fetchone()
    if not r or time.time() - r["made"] > 3 * 86400:
        raise ErpError("This file is no longer there")
    ctx["ctype"] = "image/png" if str(r["name"] or "").endswith(".png") else "application/pdf"
    return bytes(r["data"])


def housekeeping(db):
    db.execute("DELETE FROM abot_doc WHERE made<?", (time.time() - 3 * 86400,))
    db.execute("DELETE FROM abot_chat WHERE at<?", (time.time() - 7 * 86400,))
    db.execute("UPDATE abot_ai SET msgs='[]' WHERE made<? AND msgs<>'[]'", (time.time() - 86400,))
    db.execute("DELETE FROM abot_ai WHERE made<?", (time.time() - 30 * 86400,))


def usage(db):
    """questions and tokens in the last 24 hours and 30 days, and a cost estimate (Haiku: $0.10 / $0.50 per million tokens)."""
    out = {}
    for k, sec in (("day", 86400), ("month", 30 * 86400)):
        r = db.execute("SELECT COUNT(*), COALESCE(SUM(tin),0), COALESCE(SUM(tout),0) FROM abot_ai WHERE made>? AND rounds>0", (time.time() - sec,)).fetchone()
        out[k] = {"questions": r[0], "tokens_in": r[1], "tokens_out": r[2], "usd": round(r[1] * 0.10 / 1e6 + r[2] * 0.50 / 1e6, 3)}
    return out


# ---------------------------------------------------------------- the owner's reports: the store's entries, pending slips
def new_slip_lines(db, last_id):
    """godown slips made after slip id last_id: (lines, newest id)."""
    if not _has(db, "gslip"):
        return [], last_id
    rows = db.execute("SELECT s.*, p.name pname FROM gslip s LEFT JOIN party p ON p.id=s.party_id WHERE s.id>? ORDER BY s.id", (last_id,)).fetchall()
    L = []
    for s in rows:
        st = ("bill %s" % (db.execute("SELECT number FROM invoice WHERE id=?", (s["invoice_id"],)).fetchone() or [""])[0]) if s["status"] == "billed" else \
             "cancel" if s["status"] == "cancelled" else "bill pending"
        L.append("- %s %s %s: %s (%s) - %s, %s" % ((s["created_at"] or "")[11:16], s["number"], SLIP_KIND.get(s["kind"], s["kind"]), _short(s["pname"] or "", 26),
                                                  _short(_slip_lines(db, s["id"]), 80), s["created_by"], st))
    return L, (rows[-1]["id"] if rows else last_id)


def day_store_lines(db, day):
    """the day's godown slips per person, and what is still not billed."""
    if not _has(db, "gslip"):
        return []
    rows = db.execute("SELECT created_by, kind, status, COUNT(*) n FROM gslip WHERE substr(created_at,1,10)=? GROUP BY 1,2,3", (day,)).fetchall()
    if not rows:
        return []
    by = {}
    for r in rows:
        x = by.setdefault(r["created_by"] or "?", {"n": 0, "kinds": {}, "open": 0})
        x["n"] += r["n"]
        x["kinds"][SLIP_KIND.get(r["kind"], r["kind"])] = x["kinds"].get(SLIP_KIND.get(r["kind"], r["kind"]), 0) + r["n"]
        if r["status"] == "open":
            x["open"] += r["n"]
    L = ["Godown slips aaj:"]
    for un, x in sorted(by.items(), key=lambda t: -t[1]["n"]):
        L.append("- %s: %d (%s)%s" % (un, x["n"], ", ".join("%s %d" % kv for kv in x["kinds"].items()), (", %d not billed" % x["open"]) if x["open"] else ""))
    return L


def late_slips(db, hours):
    if not _has(db, "gslip"):
        return []
    return [dict(r) for r in db.execute("SELECT s.id, s.number, s.kind, s.created_at, s.created_by, p.name pname FROM gslip s LEFT JOIN party p ON p.id=s.party_id "
                                        "WHERE s.status='open' ORDER BY s.created_at") if _hours(r["created_at"]) >= hours]


def install(g, ab):
    global AB
    AB = ab
    db = g["DB"]
    ensure(db)
    if AB.kv(db, "slip_seen") is None and _has(db, "gslip"):          # the first hourly report starts from now, not from the first slip ever
        AB.kv_set(db, "slip_seen", db.execute("SELECT COALESCE(MAX(id),0) FROM gslip").fetchone()[0])
        db.commit()
    g["route"]("GET", r"/api/abot/doc/([A-Za-z0-9_\-]{10,40})/[A-Za-z0-9_.\-]{1,90}")(api_doc)
    try:                                                   # v18f: bad debts / no-recovery list, daily at opening and closing
        from . import abotbd
        abotbd.install(g, ab, sys.modules[__name__])
    except Exception as e:
        sys.stderr.write("v18f bad debts report not loaded: %r\n" % (e,))
    try:                                                   # v18h: the counter cashier may sell a little below cost (cashloss.py)
        from . import cashloss
        cashloss.install()
    except Exception as e:
        sys.stderr.write("v18h cashier loss not loaded: %r\n" % (e,))
    try:                                                   # v18j: dashboard gross profit by mill trip / counter / sale bills
        from . import dashch
        dashch.install(g)
    except Exception as e:
        sys.stderr.write("v18j dashboard channels not loaded: %r\n" % (e,))
    try:                                                   # v18k: stock count only in the evening (no morning reminder), 7 pm message
        from . import countpm
        countpm.install(ab)
    except Exception as e:
        sys.stderr.write("v18k count evening not loaded: %r\n" % (e,))
    try:                                                   # v18l: godown slips in the godown stock, mill return slip, slips not billed
        from . import slipstock
        slipstock.install(g, ab)
    except Exception as e:
        sys.stderr.write("v18l slip stock not loaded: %r\n" % (e,))
    try:                                                   # v18p: stock confirm list - the store sees the books and confirms (verify.py)
        from . import verify
        verify.install(g, ab)
    except Exception as e:
        sys.stderr.write("v18p verify list not loaded: %r\n" % (e,))
    try:                                                   # v18i: mazdoori check (mazdoori.py, GET /api/mazdoori)
        from . import mazdoori
        mazdoori.install(g)
    except Exception as e:
        sys.stderr.write("v18i mazdoori not loaded: %r\n" % (e,))
    try:                                                   # v18i: the atta bag sizes of a brand share one KG stock (attapool.py)
        from . import attapool
        attapool.install()
        try:
            attapool.heal(db)
        except Exception as e:
            db.rollback()
            sys.stderr.write("v18i atta minus not made good: %r\n" % (e,))
    except Exception as e:
        sys.stderr.write("v18i atta pool not loaded: %r\n" % (e,))


def _company_name():
    """The company name from Settings, in capitals, for report headings (Karvaan when none is set)."""
    try:
        from .db import setting as _s
        import sys as _sys
        _srv = _sys.modules.get("server") or _sys.modules.get("__main__")
        _db = getattr(_srv, "DB", None)
        return ((_s(_db, "company", "") if _db is not None else "") or "Karvaan").upper()
    except Exception:
        return "KARVAAN"
