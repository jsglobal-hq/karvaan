"""v18a: the ERP bot - every user hears about his own work, the owner hears about everything, all day, by itself.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

Manesh, 12-11-2026: "A bot that reports the day's activity, audits the work and points out mistakes, running 24/7",
"and tells the recovery staff (and every department) their work", Telegram needs a VPN in Pakistan: staff on the ERP app, owner on WhatsApp.

Where the messages go
  - ERP app notifications (web push): every user switches them on once on his phone (Bot screen). Staff get their own work.
  - WhatsApp (official WhatsApp Business Cloud API, Meta): the owner's numbers. Reports, alerts and answers to what he types
    ("aaj", "cash", "audit", "kaam", "recovery", "stock dalda", "party ali"). WhatsApp lets a business write freely only within
    24 hours of the person's last message; outside it the bot sends one short template ("reply REPORT") and keeps the rest
    until he answers.
  - Every message also stays in the user's Bot screen (inbox), where anyone can ask the bot the same questions.

What it sends
  - morning: each user's work (My work), the recovery man's list for today, the owner's morning brief;
  - all day: new tasks / notes / approvals for each user, entries waiting for approval to the approvers;
  - owner: serious smart-audit findings and touchy actions (bill deleted, posted entry edited, loss rate, stock adjusted,
    user rights changed ...) at once, counter short at closing, the work of every hour, shop server not connected / back,
    and the night report.

How it runs
  The always-on task abot_pump.py (PythonAnywhere > Tasks) calls /api/abot/pull every few seconds with a key. The server
  works out what is due and hands back ready-made HTTPS requests (encrypted push / WhatsApp); the pump sends them and reports
  back. So nothing here waits on the internet while the server lock is held. The bot's tables stay on the online site
  (never sent to the shop server)."""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import struct
import sys
import time
import urllib.parse

from .db import ErpError, rs, qn
from . import abotai as AI

_G = {}
TABLES = ("abot_kv", "abot_push", "abot_out", "abot_sent", "abot_wa", "abot_pref", "abot_tg") + AI.TABLES
KEY_HEADER = "X-Abot-Key"
PUSH_SUB = __import__("os").environ.get("ERP_SITE", "https://example.com").rstrip("/")   # web-push contact (VAPID "sub")
DEFAULT = {"open": "09:00", "close": "22:00", "morning": "09:15", "night": "22:30", "audit_min": 10, "down_min": 10,
           "hourly": True, "report_to": None,                     # None: every active owner / admin
           "wa_on": False, "wa_ver": "v21.0", "wa_phone_id": "", "wa_tpl": "erp_update", "wa_lang": "en",
           "tg_on": False, "tg_bot": "",
           "ai_on": False, "ai_model": "claude-haiku-5-5", "ai_daily": 400,      # v18c: the bot understands any question (Claude API, own key)
           "slip_late_h": 3}                                                     # v18c: a godown slip with no bill this many hours -> tell the owner
SECRETS = ("wa_token", "wa_app_secret", "tg_token", "ai_key")
WINDOW = 23.5 * 3600                                               # WhatsApp: free text only this long after his last message

# touchy actions from the activity log (table audit) that the owner hears about at once
WATCH = {
    "invoice.void": "Voided (deleted) a bill", "journal.void": "Voided (deleted) a voucher", "pos.delete": "Deleted a counter bill",
    "invoice.edit": "Edited a posted bill", "journal.edit": "Edited a posted voucher", "approval.edit": "Edited an entry waiting for approval",
    "loss_ok": "Set a sale rate below cost (loss)", "stock.adjust": "Made a stock adjustment", "user.create": "Made a new user",
    "user.role": "Changed a user's rights", "user.delete": "Deleted a user", "user.active": "Turned a user off / on",
    "settings.backdate": "Changed the back-date setting", "security.unlock": "Unlocked security", "books.clear": "Cleared the books",
    "item.merge": "Merged items", "party.merge": "Merged parties", "pos.recost": "Changed the cost of a counter bill",
    "item.costfix": "Changed an item's cost", "account.edit": "Changed an account", "password.code": "Gave a password reset code",
    "trip.void": "Voided a mill trip", "trip.reopen": "Reopened a mill trip", "gslip.cancel": "Cancelled a godown slip",
    "order.cancel": "Cancelled an order", "pos.cash.fix_day": "Counter day fixed", "journal.move": "Moved a voucher to another account",
}


def _db():
    return _G["g"]["DB"]


# ---------------------------------------------------------------- tables and settings
def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS abot_kv(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS abot_push(endpoint TEXT PRIMARY KEY, username TEXT NOT NULL, p256dh TEXT NOT NULL, auth TEXT NOT NULL,
  device TEXT DEFAULT '', made_at TEXT DEFAULT '', ok_at TEXT DEFAULT '', fails INT DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_abot_push_u ON abot_push(username);
CREATE TABLE IF NOT EXISTS abot_out(oid INTEGER PRIMARY KEY AUTOINCREMENT, made REAL, username TEXT DEFAULT '', channel TEXT, target TEXT DEFAULT '',
  kind TEXT DEFAULT 'info', title TEXT DEFAULT '', body TEXT DEFAULT '', go TEXT DEFAULT '', arg TEXT DEFAULT '', prio TEXT DEFAULT 'normal',
  state TEXT DEFAULT 'new', tries INT DEFAULT 0, next_at REAL DEFAULT 0, taken REAL DEFAULT 0, sent REAL DEFAULT 0, err TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_abot_out_s ON abot_out(state, next_at);
CREATE INDEX IF NOT EXISTS ix_abot_out_u ON abot_out(username, channel, oid);
CREATE TABLE IF NOT EXISTS abot_sent(k TEXT PRIMARY KEY, at REAL);
CREATE TABLE IF NOT EXISTS abot_wa(phone TEXT PRIMARY KEY, username TEXT NOT NULL, last_in REAL DEFAULT 0, last_ping REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS abot_pref(username TEXT PRIMARY KEY, morning INT DEFAULT 1, hourly INT DEFAULT 1, alerts INT DEFAULT 1, push_too INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS abot_tg(chat_id TEXT PRIMARY KEY, username TEXT NOT NULL, tg_name TEXT DEFAULT '', linked_at TEXT DEFAULT '');
""")
    db.commit()


def _keep_local(db):
    """The bot's tables belong to this computer only: never sent to the shop server (it does not have them)."""
    try:
        from . import sync as S
        S.LOCAL.update(TABLES)
        for t in TABLES:
            for p in ("i", "u", "d", "g"):
                db.execute('DROP TRIGGER IF EXISTS "sync_%s_%s"' % (p, t))
        db.execute("DELETE FROM sync_log WHERE tbl IN (%s)" % ",".join("?" * len(TABLES)), TABLES)
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass


def kv(db, k, default=None):
    r = db.execute("SELECT v FROM abot_kv WHERE k=?", (k,)).fetchone()
    return r[0] if r and r[0] is not None else default


def kv_set(db, k, v):
    db.execute("INSERT INTO abot_kv(k, v) VALUES(?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, None if v is None else str(v)))


def cfg(db):
    c = dict(DEFAULT)
    try:
        c.update(json.loads(kv(db, "cfg", "{}") or "{}"))
    except ValueError:
        pass
    for k in SECRETS:
        c[k] = kv(db, k, "") or ""
    return c


def _hm(s):
    try:
        h, m = str(s or "").strip().split(":")
        h, m = int(h), int(m)
        if 0 <= h < 24 and 0 <= m < 60:
            return "%02d:%02d" % (h, m)
    except ValueError:
        pass
    raise ErpError("Time is written like 09:30")


def pump_key(db):
    k = kv(db, "pump_key")
    if not k:
        k = secrets.token_urlsafe(32)
        kv_set(db, "pump_key", k)
        db.commit()
    try:                                                         # the pump reads it from the data folder (same account)
        path = os.path.join(os.path.dirname(db.execute("PRAGMA database_list").fetchone()[2] or "."), "abot_key")
        if not os.path.exists(path) or open(path).read().strip() != k:
            with open(path, "w") as f:
                f.write(k)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
    except Exception as e:
        sys.stderr.write("v18a bot: key file not written: %r\n" % (e,))
    return k


# ---------------------------------------------------------------- people
def _parts(role):
    return [x for x in str(role or "").split("+") if x]


def users(db):
    return [dict(r) for r in db.execute("SELECT username, role, full_name, active FROM user WHERE active=1 ORDER BY username")]


def user(db, username):
    r = db.execute("SELECT username, role, full_name, active FROM user WHERE username=?", (username,)).fetchone()
    return dict(r) if r else None


def can(u, perm):
    try:
        from . import auth
        role = str((u or {}).get("role") or "")
        if "+" in role and role not in auth.ROLES:          # v18c: a user with several roles (a+b) is known to the ERP only after he logs in
            try:
                from . import roles as RL
                RL.register(role)
            except Exception:
                pass
        return bool(auth.can(u, perm))
    except Exception:
        return False


def boss(u):
    return any(p in ("owner", "admin") for p in _parts((u or {}).get("role")))


def name(u):
    return ((u or {}).get("full_name") or (u or {}).get("username") or "").strip()


def report_to(db, c=None):
    c = c or cfg(db)
    lst = c.get("report_to")
    us = users(db)
    if not isinstance(lst, list):
        return [u for u in us if boss(u)]
    return [u for u in us if u["username"] in lst]


def prefs(db, username):
    r = db.execute("SELECT * FROM abot_pref WHERE username=?", (username,)).fetchone()
    return dict(r) if r else {"username": username, "morning": 1, "hourly": 1, "alerts": 1, "push_too": 0}


def reachable(db, username, c=None):
    c = c or cfg(db)
    if db.execute("SELECT 1 FROM abot_push WHERE username=?", (username,)).fetchone():
        return True
    if c.get("tg_on") and db.execute("SELECT 1 FROM abot_tg WHERE username=?", (username,)).fetchone():
        return True
    return bool(c.get("wa_on") and db.execute("SELECT 1 FROM abot_wa WHERE username=?", (username,)).fetchone())


# ---------------------------------------------------------------- sending (into the outbox; the pump does the rest)
def _now():
    return dt.datetime.now()


def _today():
    return dt.date.today().isoformat()


def _short(t, n):
    t = str(t or "")
    return t if len(t) <= n else t[:n - 1] + "…"


def money(p):
    """Rupees from paisa, whole rupees: Rs 125,000."""
    return money_r(rs(p))


def money_r(v):
    try:
        v = float(v or 0)
    except (TypeError, ValueError):
        v = 0.0
    return "Rs " + "{:,.0f}".format(v)


def send(db, username, title, body="", kind="info", go="", arg="", prio="normal", c=None):
    """One message to one user: kept in his Bot screen, and sent to his phone(s) / WhatsApp."""
    c = c or cfg(db)
    p = prefs(db, username)
    now = time.time()
    db.execute("INSERT INTO abot_out(made, username, channel, kind, title, body, go, arg, prio, state) VALUES(?,?,?,?,?,?,?,?,?,?)",
               (now, username, "inbox", kind, _short(title, 200), _short(body, 6000), go or "", arg or "", prio, "kept"))
    if kind in ("morning", "hourly", "alert") and not p.get(kind, 1) and prio != "urgent":
        return 0
    n = 0
    was = []
    if c.get("wa_on"):
        was = [r[0] for r in db.execute("SELECT phone FROM abot_wa WHERE username=?", (username,))]
    for ph in was:
        db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, body, go, arg, prio) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (now, username, "wa", ph, kind, _short(title, 200), _short(body, 3600), go or "", arg or "", prio))
        n += 1
    tgs = []
    if c.get("tg_on"):
        tgs = [r[0] for r in db.execute("SELECT chat_id FROM abot_tg WHERE username=?", (username,))]
    for ch in tgs:
        db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, body, go, arg, prio) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (now, username, "tg", ch, kind, _short(title, 200), _short(body, 3800), go or "", arg or "", prio))
        n += 1
    if not (was or tgs) or p.get("push_too") or prio == "urgent":
        for (ep,) in db.execute("SELECT endpoint FROM abot_push WHERE username=?", (username,)).fetchall():
            db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, body, go, arg, prio) VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (now, username, "push", ep, kind, _short(title, 200), _short(body, 1500), go or "", arg or "", prio))
            n += 1
    return n


def send_many(db, us, title, body="", **kw):
    for u in us:
        send(db, u["username"] if isinstance(u, dict) else u, title, body, **kw)


def seen(db, k):
    return db.execute("SELECT 1 FROM abot_sent WHERE k=?", (k,)).fetchone() is not None


def mark(db, k):
    db.execute("INSERT OR IGNORE INTO abot_sent(k, at) VALUES(?, ?)", (k, time.time()))


# ---------------------------------------------------------------- web push (RFC 8030 / 8291 / 8292), no extra library
def _b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _b64u_dec(s):
    s = str(s or "").strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def vapid(db):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    pem = kv(db, "vapid_priv")
    if not pem:
        k = ec.generate_private_key(ec.SECP256R1())
        pem = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
        kv_set(db, "vapid_priv", pem)
        db.commit()
    key = serialization.load_pem_private_key(pem.encode(), None)
    pub = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return key, _b64u(pub)


def _jwt(key, aud):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    h = _b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    p = _b64u(json.dumps({"aud": aud, "exp": int(time.time()) + 12 * 3600, "sub": PUSH_SUB}, separators=(",", ":")).encode())
    r, s = decode_dss_signature(key.sign((h + "." + p).encode(), ec.ECDSA(hashes.SHA256())))
    return h + "." + p + "." + _b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))


def encrypt(p256dh, auth_secret, payload):
    """aes128gcm content encoding for one push message (RFC 8291)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    ua_pub = _b64u_dec(p256dh)
    secret = _b64u_dec(auth_secret)
    ua_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub)
    as_key = ec.generate_private_key(ec.SECP256R1())
    as_pub = as_key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    shared = as_key.exchange(ec.ECDH(), ua_key)
    salt = os.urandom(16)

    def hm(k, m):
        return hmac.new(k, m, hashlib.sha256).digest()
    ikm = hm(hm(secret, shared), b"WebPush: info\x00" + ua_pub + as_pub + b"\x01")
    prk = hm(salt, ikm)
    cek = hm(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = hm(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    return salt + struct.pack(">I", 4096) + bytes([len(as_pub)]) + as_pub + AESGCM(cek).encrypt(nonce, payload + b"\x02", None)


def _push_req(db, r, key, pub):
    sub = db.execute("SELECT * FROM abot_push WHERE endpoint=?", (r["target"],)).fetchone()
    if not sub:
        return None
    payload = json.dumps({"title": _short(r["title"], 120), "body": _short(r["body"], 600), "go": r["go"] or "abot", "arg": r["arg"] or "",
                          "tag": "abot%d" % r["oid"], "urgent": r["prio"] == "urgent"}, ensure_ascii=False).encode()
    u = urllib.parse.urlsplit(sub["endpoint"])
    return {"url": sub["endpoint"], "method": "POST", "body_b64": base64.b64encode(encrypt(sub["p256dh"], sub["auth"], payload)).decode(),
            "headers": {"TTL": "86400", "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream",
                        "Urgency": "high" if r["prio"] in ("urgent", "high") or r["kind"] == "alert" else "normal",
                        "Authorization": "vapid t=%s, k=%s" % (_jwt(key, u.scheme + "://" + u.netloc), pub)}}


# ---------------------------------------------------------------- WhatsApp Business Cloud API
def _wa_url(c):
    return "https://graph.facebook.com/%s/%s/messages" % (c.get("wa_ver") or "v21.0", c.get("wa_phone_id") or "")


def _wa_req(c, payload):
    return {"url": _wa_url(c), "method": "POST", "body_b64": base64.b64encode(json.dumps(payload, ensure_ascii=False).encode()).decode(),
            "headers": {"Authorization": "Bearer " + (c.get("wa_token") or ""), "Content-Type": "application/json"}}


def wa_text(r):
    t = ("*%s*" % r["title"]) if r["title"] else ""
    if r["body"]:
        t += ("\n" if t else "") + r["body"]
    return _short(t, 4000)


def _wa_template(c, phone, line):
    line = re.sub(r"\s+", " ", str(line or "")).strip() or "nayi report"
    return {"messaging_product": "whatsapp", "to": phone, "type": "template",
            "template": {"name": c.get("wa_tpl") or "erp_update", "language": {"code": c.get("wa_lang") or "en"},
                         "components": [{"type": "body", "parameters": [{"type": "text", "text": _short(line, 200)}]}]}}


def wa_ready(c):
    return bool(c.get("wa_on") and c.get("wa_phone_id") and c.get("wa_token"))


def _clean_phone(p):
    d = re.sub(r"\D", "", str(p or ""))
    if d.startswith("00"):
        d = d[2:]
    if d.startswith("03") and len(d) == 11:                    # 0300 1234567 -> 92300 1234567
        d = "92" + d[1:]
    if len(d) < 10 or len(d) > 15:
        raise ErpError("Write the WhatsApp number correctly, like 923001234567")
    return d


# ---------------------------------------------------------------- Telegram (for the owner on a phone that has a VPN)
def tg_ready(c):
    return bool(c.get("tg_on") and c.get("tg_token"))


def _tg_req(c, method, payload):
    return {"url": "https://api.telegram.org/bot%s/%s" % (c.get("tg_token") or "", method), "method": "POST",
            "body_b64": base64.b64encode(json.dumps(payload, ensure_ascii=False).encode()).decode(), "headers": {"Content-Type": "application/json"}}


def _esc(t):
    return str(t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def tg_text(r):
    body = re.sub(r"\*([^*\n]{1,200})\*", r"<b>\1</b>", _esc(r["body"])) if r["body"] else ""
    if not r["title"]:
        return _short(body, 4000)
    return _short("<b>%s</b>%s" % (_esc(r["title"]), ("\n" + body) if body else ""), 4000)


# ---------------------------------------------------------------- the pump: what to send now, and what happened
def deliveries(db, c, limit=25):
    now = time.time()
    db.execute("UPDATE abot_out SET state='new' WHERE state='taking' AND taken<?", (now - 300,))
    out = []
    key = pub = None
    try:
        out += AI.requests(db, c)                                  # v18c: questions waiting for the AI
    except Exception as e:
        sys.stderr.write("v18c bot: ai requests failed: %r\n" % (e,))
    rows = db.execute("SELECT * FROM abot_out WHERE state='new' AND next_at<=? AND channel IN ('push','wa','wa_tpl','tg','tg_api','wa_doc','tg_doc') "
                      "ORDER BY oid LIMIT ?", (now, limit)).fetchall()
    try:
        from .i18n import localize as _loc                         # currency and date format of Settings > Region
    except Exception:
        _loc = lambda db, x: x
    for r in rows:
        d = None
        r = dict(r)
        r["title"], r["body"] = _loc(db, r.get("title")), _loc(db, r.get("body"))
        try:
            if r["channel"] == "push":
                if key is None:
                    key, pub = vapid(db)
                d = _push_req(db, r, key, pub)
                if d is None:
                    db.execute("UPDATE abot_out SET state='dead', err='device removed' WHERE oid=?", (r["oid"],))
                    continue
            elif r["channel"] == "wa":
                if not wa_ready(c):
                    db.execute("UPDATE abot_out SET state='off', err='WhatsApp is not set up' WHERE oid=?", (r["oid"],))
                    continue
                w = db.execute("SELECT * FROM abot_wa WHERE phone=?", (r["target"],)).fetchone()
                if not w:
                    db.execute("UPDATE abot_out SET state='dead', err='number removed' WHERE oid=?", (r["oid"],))
                    continue
                if now - (w["last_in"] or 0) > WINDOW:          # 24-hour window closed: keep it, ring once with the template
                    db.execute("UPDATE abot_out SET state='held' WHERE oid=?", (r["oid"],))
                    gap = 600 if r["prio"] == "urgent" else 3600
                    if now - (w["last_ping"] or 0) > gap:
                        db.execute("UPDATE abot_wa SET last_ping=? WHERE phone=?", (now, w["phone"]))
                        cur = db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, state, taken) VALUES(?,?,?,?,?,?,?,?)",
                                         (now, r["username"], "wa_tpl", w["phone"], "ping", r["title"], "taking", now))
                        out.append(dict(_wa_req(c, _wa_template(c, w["phone"], r["title"])), oid=cur.lastrowid))
                    continue
                d = _wa_req(c, {"messaging_product": "whatsapp", "to": r["target"], "type": "text",
                                "text": {"body": wa_text(r), "preview_url": False}})
            elif r["channel"] == "wa_tpl":
                if not wa_ready(c):
                    db.execute("UPDATE abot_out SET state='off' WHERE oid=?", (r["oid"],))
                    continue
                d = _wa_req(c, _wa_template(c, r["target"], r["title"]))
            elif r["channel"] == "tg":
                if not tg_ready(c):
                    db.execute("UPDATE abot_out SET state='off', err='Telegram is not set up' WHERE oid=?", (r["oid"],))
                    continue
                d = _tg_req(c, "sendMessage", {"chat_id": r["target"], "text": tg_text(r), "parse_mode": "HTML", "disable_web_page_preview": True})
            elif r["channel"] == "wa_doc":                       # v18c: a PDF (the bot's secret link) on WhatsApp
                if not wa_ready(c):
                    db.execute("UPDATE abot_out SET state='off' WHERE oid=?", (r["oid"],))
                    continue
                d = _wa_req(c, {"messaging_product": "whatsapp", "to": r["target"], "type": "document",
                                "document": {"link": r["arg"], "filename": r["title"] or "file.pdf", "caption": _short(r["body"] or "", 900)}})
            elif r["channel"] == "tg_doc":
                if not tg_ready(c):
                    db.execute("UPDATE abot_out SET state='off' WHERE oid=?", (r["oid"],))
                    continue
                d = _tg_req(c, "sendDocument", {"chat_id": r["target"], "document": r["arg"], "caption": _short(r["body"] or "", 900)})
            elif r["channel"] == "tg_api":                       # a set-up call (setWebhook): method in target, JSON in body
                if not c.get("tg_token"):
                    db.execute("UPDATE abot_out SET state='off' WHERE oid=?", (r["oid"],))
                    continue
                d = _tg_req(c, r["target"], json.loads(r["body"] or "{}"))
        except Exception as e:
            db.execute("UPDATE abot_out SET state='fail', err=? WHERE oid=?", (_short("could not make it: %r" % (e,), 300), r["oid"]))
            continue
        db.execute("UPDATE abot_out SET state='taking', taken=? WHERE oid=?", (now, r["oid"]))
        d["oid"] = r["oid"]
        out.append(d)
    return out


def results(db, done):
    now = time.time()
    for x in done or []:
        try:
            oid, st = int(x.get("oid")), int(x.get("status") or 0)
        except (TypeError, ValueError):
            continue
        r = db.execute("SELECT * FROM abot_out WHERE oid=?", (oid,)).fetchone()
        if not r:
            continue
        if r["channel"] == "ai":                                   # v18c: the AI's answer (full text)
            try:
                AI.on_result(db, r, st, str(x.get("text") or ""))
            except Exception as e:
                sys.stderr.write("v18c bot: ai result failed: %r\n" % (e,))
                db.execute("UPDATE abot_out SET state='fail', err=? WHERE oid=?", (_short(repr(e), 300), oid))
            continue
        txt = _short(str(x.get("text") or ""), 300)
        if 200 <= st < 300:
            db.execute("UPDATE abot_out SET state='sent', sent=?, err=? WHERE oid=?", (now, txt if r["channel"] == "tg_api" else "", oid))
            if r["channel"] == "tg_api" and r["target"] == "setWebhook":
                kv_set(db, "tg_error", "")
                kv_set(db, "tg_hook", "%s: %s" % (_now().strftime("%d-%m %H:%M"), txt))
            if r["channel"] == "push":
                db.execute("UPDATE abot_push SET ok_at=?, fails=0 WHERE endpoint=?", (_now().strftime("%Y-%m-%d %H:%M"), r["target"]))
            continue
        err = "%s %s" % (st or "no answer", txt)
        if r["channel"] == "push" and st in (404, 410):            # the phone took the notifications off / app removed
            db.execute("DELETE FROM abot_push WHERE endpoint=?", (r["target"],))
            db.execute("UPDATE abot_out SET state='dead', err=? WHERE oid=?", (err, oid))
        elif r["channel"] == "tg_api" and r["target"] == "sendChatAction":
            db.execute("UPDATE abot_out SET state='fail', err=? WHERE oid=?", (err, oid))
        elif r["channel"] in ("wa", "wa_tpl", "wa_doc") and st in (400, 401, 403):   # set-up problem (token, template ...): do not hammer
            db.execute("UPDATE abot_out SET state='fail', err=? WHERE oid=?", (err, oid))
            kv_set(db, "wa_error", "%s: %s" % (_now().strftime("%d-%m %H:%M"), err))
        elif r["channel"] in ("tg", "tg_api", "tg_doc") and st in (400, 401, 403, 404):   # wrong token / the person blocked the bot
            db.execute("UPDATE abot_out SET state='fail', err=? WHERE oid=?", (err, oid))
            kv_set(db, "tg_error", "%s: %s" % (_now().strftime("%d-%m %H:%M"), err))
            if r["channel"] == "tg" and st == 403:
                db.execute("DELETE FROM abot_tg WHERE chat_id=?", (r["target"],))
        else:
            n = (r["tries"] or 0) + 1
            if r["channel"] == "push":
                db.execute("UPDATE abot_push SET fails=fails+1 WHERE endpoint=?", (r["target"],))
            db.execute("UPDATE abot_out SET state=?, tries=?, next_at=?, err=? WHERE oid=?",
                       ("fail" if n >= 6 else "new", n, now + min(3600, 30 * 2 ** n), err, oid))


def release_held(db, phone):
    """He wrote to us: the 24-hour window is open - send what was kept (the last 8; older ones only stay in the Bot screen)."""
    held = [r[0] for r in db.execute("SELECT oid FROM abot_out WHERE channel='wa' AND target=? AND state='held' ORDER BY oid DESC", (phone,))]
    for i, oid in enumerate(held):
        db.execute("UPDATE abot_out SET state=?, next_at=0 WHERE oid=?", ("new" if i < 8 else "skipped", oid))
    return min(len(held), 8)


def housekeeping(db):
    now = time.time()
    db.execute("DELETE FROM abot_out WHERE channel<>'inbox' AND made<?", (now - 4 * 86400,))
    db.execute("DELETE FROM abot_out WHERE channel='inbox' AND made<?", (now - 45 * 86400,))
    db.execute("DELETE FROM abot_sent WHERE at<?", (now - 10 * 86400,))
    AI.housekeeping(db)


# ---------------------------------------------------------------- numbers of a day
def totals(db, d):
    def one(sql, a):
        return db.execute(sql, a).fetchone()
    T = {}
    r = one("SELECT COUNT(*), COALESCE(SUM(total),0) FROM invoice WHERE kind_note='POS' AND doc_type='SI' AND status='posted' AND doc_date=?", (d,))
    T["pos_n"], T["pos"] = r[0], r[1]
    r = one("SELECT COUNT(*), COALESCE(SUM(total),0) FROM invoice WHERE kind_note='POSR' AND doc_type='SR' AND status='posted' AND doc_date=?", (d,))
    T["posr_n"], T["posr"] = r[0], r[1]
    r = one("SELECT COUNT(*), COALESCE(SUM(total),0) FROM invoice WHERE doc_type='SI' AND status='posted' AND doc_date=? "
            "AND COALESCE(kind_note,'') NOT IN ('POS','POSR')", (d,))
    T["si_n"], T["si"] = r[0], r[1]
    r = one("SELECT COUNT(*), COALESCE(SUM(total),0) FROM invoice WHERE doc_type='SR' AND status='posted' AND doc_date=? "
            "AND COALESCE(kind_note,'') NOT IN ('POS','POSR')", (d,))
    T["sr_n"], T["sr"] = r[0], r[1]
    r = one("SELECT COUNT(*), COALESCE(SUM(total),0) FROM invoice WHERE doc_type='PI' AND status='posted' AND doc_date=? AND trip_id IS NULL", (d,))
    T["pi_n"], T["pi"] = r[0], r[1]
    r = one("SELECT COUNT(*), COALESCE(SUM(total),0) FROM invoice WHERE doc_type='PR' AND status='posted' AND doc_date=?", (d,))
    T["pr_n"], T["pr"] = r[0], r[1]
    T["trip_n"] = one("SELECT COUNT(DISTINCT trip_id) FROM invoice WHERE trip_id IS NOT NULL AND status='posted' AND doc_date=?", (d,))[0]
    T["del_n"] = one("SELECT COUNT(*) FROM invoice WHERE kind_note IN ('POS','POSR') AND status<>'posted' AND doc_date=?", (d,))[0]
    for vt in ("RV", "PV", "EV", "JV"):
        r = one("SELECT COUNT(DISTINCT j.id), COALESCE(SUM(l.debit),0) FROM journal j JOIN journal_line l ON l.journal_id=j.id "
                "WHERE j.vtype=? AND j.vdate=? AND j.voided=0 AND j.reversal_of IS NULL", (vt, d))
        T[vt.lower() + "_n"], T[vt.lower()] = r[0], r[1]
    T["pending"] = one("SELECT COUNT(*) FROM pending WHERE status='pending'", ())[0]
    by = {}
    for u, n in db.execute("SELECT created_by, COUNT(*) FROM invoice WHERE doc_date=? AND COALESCE(created_by,'')<>'' GROUP BY created_by", (d,)):
        by[u] = by.get(u, 0) + n
    for u, n in db.execute("SELECT created_by, COUNT(*) FROM journal WHERE vdate=? AND vtype IN ('RV','PV','EV','JV') AND voided=0 "
                           "AND COALESCE(created_by,'')<>'' GROUP BY created_by", (d,)):
        by[u] = by.get(u, 0) + n
    T["by"] = by
    return T


def _delta(now, before):
    out = {}
    for k, v in now.items():
        if k == "by":
            b = before.get("by") or {}
            out[k] = {u: n - b.get(u, 0) for u, n in v.items() if n - b.get(u, 0) > 0}
        elif k == "pending":
            out[k] = v
        else:
            out[k] = v - (before.get(k) or 0)
    return out


def activity_lines(T):
    L = []
    if T.get("pos_n") or T.get("posr_n"):
        L.append("Counter sale: %s (%d bill)" % (money(T["pos"]), T["pos_n"]) + (", wapsi %s (%d)" % (money(T["posr"]), T["posr_n"]) if T.get("posr_n") else ""))
    if T.get("si_n"):
        L.append("Sale bills: %s (%d)" % (money(T["si"]), T["si_n"]))
    if T.get("sr_n"):
        L.append("Sale return: %s (%d)" % (money(T["sr"]), T["sr_n"]))
    if T.get("pi_n"):
        L.append("Purchase: %s (%d)" % (money(T["pi"]), T["pi_n"]))
    if T.get("pr_n"):
        L.append("Purchase return: %s (%d)" % (money(T["pr"]), T["pr_n"]))
    if T.get("trip_n"):
        L.append("Mill direct trip: %d" % T["trip_n"])
    if T.get("rv_n"):
        L.append("Payment received (RV): %s (%d)" % (money(T["rv"]), T["rv_n"]))
    if T.get("pv_n"):
        L.append("Payment di (PV): %s (%d)" % (money(T["pv"]), T["pv_n"]))
    if T.get("ev_n"):
        L.append("Expense (EV): %s (%d)" % (money(T["ev"]), T["ev_n"]))
    if T.get("jv_n"):
        L.append("JV: %d" % T["jv_n"])
    if T.get("del_n"):
        L.append("Counter bill delete: %d" % T["del_n"])
    return L


# ---------------------------------------------------------------- the jobs (run by the pump about once a minute)
def _clock():
    return _now().strftime("%H:%M")


def _ts_pk(ts):
    """'2026-11-12 04:10:00' saved by SQLite (UTC) -> '09:10' Pakistan time."""
    try:
        return (dt.datetime.fromisoformat(str(ts)[:19]) + dt.timedelta(seconds=__import__('erp.pktime', fromlist=['x']).offset_now())).strftime("%H:%M")
    except ValueError:
        return str(ts or "")[11:16]


def j_notices(db, c):
    """Tasks, notes and approval results each user got inside the ERP (not the automatic 'work' counts)."""
    first = not kv(db, "init_notice")
    for n in db.execute("SELECT * FROM notice WHERE kind<>'work' AND created_at>=datetime('now','-1 day') ORDER BY id").fetchall():
        k = "n%d" % n["id"]
        if seen(db, k):
            continue
        mark(db, k)
        if first or not reachable(db, n["to_user"], c):
            continue
        frm = (" (%s)" % n["from_user"]) if n["from_user"] else ""
        t = ("New work" if n["task"] else "Pegham") + frm + ": " + (n["title"] or "")
        b = n["body"] or ""
        if n["due"]:
            b += ("\n" if b else "") + "Until: " + n["due"]
        send(db, n["to_user"], t, b, kind="alert" if n["task"] else "info", go="mywork", c=c)
    kv_set(db, "init_notice", 1)


def j_pending(db, c):
    """Entries waiting for approval: the approvers hear at once."""
    first = not kv(db, "init_pending")
    new = []
    for p in db.execute("SELECT * FROM pending WHERE status='pending' AND created_at>=datetime('now','-1 day') ORDER BY id").fetchall():
        k = "p%d" % p["id"]
        if seen(db, k):
            continue
        mark(db, k)
        if not first:
            new.append(p)
    kv_set(db, "init_pending", 1)
    if not new:
        return
    for u in users(db):
        if not can(u, "approve") or not reachable(db, u["username"], c):
            continue
        mine = [p for p in new if p["created_by"] != u["username"]]
        if not mine:
            continue
        lines = ["%s: %s (%s)%s" % (p["number"] or "", p["label"] or "", p["created_by"] or "", (" " + money(p["amount"])) if p["amount"] else "")
                 for p in mine[:10]]
        if len(mine) > 10:
            lines.append("... and %d more" % (len(mine) - 10))
        send(db, u["username"], "%d new entries for approval" % len(mine), "\n".join(lines), kind="alert", go="approvals", arg="pending", c=c)


def j_watch(db, c):
    """Touchy actions in the activity log: the owner hears at once (not about what he did himself)."""
    first = not kv(db, "init_watch")
    acts = list(WATCH)
    rows = db.execute("SELECT * FROM audit WHERE ts>=datetime('now','-1 day') AND action IN (%s) ORDER BY id" % ",".join("?" * len(acts)), acts).fetchall()
    new = []
    for a in rows:
        k = "a%d" % a["id"]
        if seen(db, k):
            continue
        mark(db, k)
        if not first:
            new.append(a)
    fails = db.execute("SELECT username, COUNT(*) n FROM audit WHERE action='login.fail' AND ts>=datetime('now','-15 minutes') GROUP BY username").fetchall()
    kv_set(db, "init_watch", 1)
    bad = []
    for f in fails:
        if f["n"] >= 5:
            k = "lf%s|%s" % (f["username"], _now().strftime("%Y%m%d%H"))
            if not seen(db, k):
                mark(db, k)
                bad.append(f)
    if not new and not bad:
        return
    for u in report_to(db, c):
        mine = [a for a in new if a["username"] != u["username"]]
        lines = ["%s %s: %s%s" % (_ts_pk(a["ts"]), a["username"], WATCH.get(a["action"], a["action"]),
                                  (" - " + _short(a["detail"], 140)) if a["detail"] else "") for a in mine[:15]]
        if len(mine) > 15:
            lines.append("... and %d more" % (len(mine) - 15))
        for f in bad:
            lines.append("%d wrong passwords: user '%s' (in 15 minutes)" % (f["n"], f["username"]))
        if lines:
            send(db, u["username"], "Attention: %d sensitive items" % (len(mine) + len(bad)), "\n".join(lines), kind="alert", go="audit", c=c)


def findings(db, day):
    from . import smartaudit as SA
    try:
        r = SA.run(db, day, day)
        return list(r.get("findings") or []) if isinstance(r, dict) else list(r or [])
    except Exception as e:
        sys.stderr.write("v18a bot: smart audit failed: %r\n" % (e,))
        return []


# smart-audit checks that describe a state (they stay true all day) or are many small things: counted in the hourly / night
# report, never rung one by one. Everything else at level "high" rings at once.
QUIET_CHECKS = {"Negative stock", "Look-alike item names", "Look-alike party names", "Old entries waiting for approval", "Rate far from the list price",
                "Entries made at night", "Price changed many times", "Stock does not match the books", "Many voids", "Over credit limit",
                "Very late payment"}
ONCE_A_DAY = {"Cash in hand below zero", "Trial balance not balanced"}      # serious, but true for hours: ring once a day


def _fkey(f, day=""):
    if f.get("check") in ONCE_A_DAY:
        return "fd" + hashlib.sha1(("%s|%s" % (f.get("check"), day)).encode()).hexdigest()[:16]
    if f.get("check") in QUIET_CHECKS:                    # amounts in the text change all day: one line per thing per day
        return "fq" + hashlib.sha1(("%s|%s|%s" % (f.get("check"), day, str(f.get("detail") or "")[:40])).encode()).hexdigest()[:16]
    return "f" + hashlib.sha1(("%s|%s|%s" % (f.get("check"), f.get("ref"), f.get("detail"))).encode()).hexdigest()[:16]


def counter_rows(db, day):
    try:
        from . import cashshort as CS
        return CS.history(db, day, day)["rows"]
    except Exception as e:
        sys.stderr.write("v18a bot: counter history failed: %r\n" % (e,))
        return []


def j_audit(db, c):
    """Smart audit of today every few minutes: serious findings at once, the rest in the hourly report. Counter short at closing."""
    every = max(3, int(c.get("audit_min") or 10)) * 60
    if time.time() - float(kv(db, "audit_at", "0") or 0) < every:
        return
    kv_set(db, "audit_at", time.time())
    day = _today()
    first = not kv(db, "init_audit")
    high, other = [], []
    for f in findings(db, day):
        k = _fkey(f, day)
        if seen(db, k):
            continue
        mark(db, k)
        if first:
            continue
        (high if f.get("level") == "high" and f.get("check") not in QUIET_CHECKS else other).append(f)
    shorts = []
    for r in counter_rows(db, day):
        if r.get("closed") and (r.get("short_over") or 0) < 0:
            k = "cs%s|%s|%s" % (day, r["user"], r.get("counted"))
            if not seen(db, k):
                mark(db, k)
                if not first:
                    shorts.append(r)
    kv_set(db, "init_audit", 1)
    if other:
        dg = json.loads(kv(db, "digest", "[]") or "[]")
        dg += [{"check": f.get("check"), "detail": f.get("detail"), "by": f.get("by")} for f in other]
        kv_set(db, "digest", json.dumps(dg[-300:]))
    if not high and not shorts:
        return
    lines = ["%s: %s%s" % (f.get("check"), f.get("detail"), (" (%s)" % f["by"]) if f.get("by") else "") for f in high[:12]]
    if len(high) > 12:
        lines.append("... and %d more" % (len(high) - 12))
    for r in shorts:
        lines.append("Counter SHORT: %s closed counter %s short (should have been %s, counted %s)" %
                     (r["user"], money_r(-r["short_over"]), money_r(r.get("should_have")), money_r(r.get("counted"))))
    send_many(db, report_to(db, c), "Audit: %d ghalti / shak" % (len(high) + len(shorts)), "\n".join(lines), kind="alert", go="smartaudit", c=c)


def j_down(db, c):
    """The shop server stopped talking to the online site (PC off, no light, no internet) - and when it is back."""
    try:
        from . import sync as S
        if S.site(db) != "O" or not S.paired(db):
            return
        seen_at = int(S.get(db, "peer_seen", "0") or 0)
    except Exception:
        return
    if not seen_at:
        return
    gap = time.time() - seen_at
    since = kv(db, "down_since", "")
    lim = max(3, int(c.get("down_min") or 10)) * 60
    if gap > lim and not since:
        kv_set(db, "down_since", seen_at)
        at = dt.datetime.fromtimestamp(seen_at).strftime("%H:%M")
        send_many(db, report_to(db, c), "Lost contact with the shop server",
                  "Last contact at %s (%d minutes ago).\nCheck the shop PC, power or internet. The shop's entries are not coming online, "
                  "and the Door Check alerts may also stop." % (at, gap // 60), kind="alert", prio="urgent", c=c)
    elif gap <= lim and since:
        kv_set(db, "down_since", "")
        a = dt.datetime.fromtimestamp(int(since))
        send_many(db, report_to(db, c), "Shop server back online",
                  "Was down: %d minutes (from %s to %s). Entries are coming in again." %
                  ((time.time() - int(since)) // 60, a.strftime("%H:%M"), _clock()), kind="info", c=c)


def _in_hours(c, t=None):
    t = t or _clock()
    return _hm(c["open"]) <= t <= "23:59" if _hm(c["close"]) >= "23:00" else _hm(c["open"]) <= t < "%02d:%s" % (int(_hm(c["close"])[:2]) + 1, _hm(c["close"])[3:])


def j_hourly(db, c):
    """Every hour in shop time: what was done since the last report, who did how much, new smaller findings."""
    if not c.get("hourly"):
        return
    now = _now()
    if not _in_hours(c):
        return
    key = now.strftime("%Y-%m-%d %H")
    if kv(db, "hour_done") == key:
        return
    day = _today()
    T = totals(db, day)
    try:
        prev = json.loads(kv(db, "snap", "{}") or "{}")
    except ValueError:
        prev = {}
    since = prev.get("at") if prev.get("day") == day else "subah"
    D = _delta(T, prev if prev.get("day") == day else {})
    kv_set(db, "snap", json.dumps(dict(T, day=day, at=now.strftime("%H:%M"))))
    kv_set(db, "hour_done", key)
    dg = json.loads(kv(db, "digest", "[]") or "[]")
    kv_set(db, "digest", "[]")
    L = activity_lines(D)
    if D.get("by"):
        L.append("")
        L.append("Entries by user: " + ", ".join("%s %d" % (u, n) for u, n in sorted(D["by"].items(), key=lambda x: -x[1])))
    if dg:
        L.append("")
        L.append("Choti ghaltiyan / shak (%d):" % len(dg))
        groups = {}
        for f in dg:
            groups.setdefault(f["check"], []).append(f)
        for chk, fs in sorted(groups.items(), key=lambda x: -len(x[1]))[:6]:
            L.append("- %s: %d (jaise: %s)" % (chk, len(fs), _short(fs[0]["detail"], 110)))
    try:                                                       # v18c: the store's entries this hour, and what still has no bill
        sl, last = AI.new_slip_lines(db, int(kv(db, "slip_seen", "0") or 0))
        if sl:
            L.append("")
            L.append("Warehouse / store entries (%d):" % len(sl))
            L += sl[:25]
            if len(sl) > 25:
                L.append("... and %d more" % (len(sl) - 25))
        kv_set(db, "slip_seen", last)
        pl, P = AI.pending_text(db, short=True)
        if pl:
            L.append("")
            L += pl
    except Exception as e:
        sys.stderr.write("v18c bot: store lines failed: %r\n" % (e,))
    if T.get("pending") and not any(x.startswith("*Approval") for x in L):
        L.append("")
        L.append("Waiting for approval: %d entries" % T["pending"])
    if not activity_lines(D) and not dg and not any(x.startswith("Godown /") for x in L):
        L.insert(0, "No new work in this time.")
    head = "Today so far: counter %s, sale bills %s, purchase %s" % (money(T["pos"] - T["posr"]), money(T["si"] - T["sr"]), money(T["pi"]))
    send_many(db, report_to(db, c), "Summary at %s (from %s until now)" % (now.strftime("%H:00"), since), head + "\n\n" + "\n".join(L),
              kind="hourly", go="daysheet", c=c)


def staff_morning(db, u, c):
    from . import mywork as MW
    msgs = 0
    try:
        items = [it for it in MW.compute(db, u) if not it["soft"]]
    except Exception as e:
        sys.stderr.write("v18a bot: my work failed for %s: %r\n" % (u["username"], e))
        items = []
    if items:
        lines = []
        for it in items[:12]:
            ln = "- %s: %d" % (it["label"], it["n"])
            if it.get("amount"):
                try:
                    ln += " (%s)" % money_r(it["amount"])
                except (TypeError, ValueError):
                    pass
            lines.append(ln)
        lines.append("\nOpen 'My work' in the ERP: every task is there.")
        send(db, u["username"], "Good morning %s! Today's work (%d)" % (name(u), sum(it["n"] for it in items)), "\n".join(lines),
             kind="morning", go="mywork", c=c)
        msgs += 1
    if can(u, "recover") and not boss(u):
        b = recovery_text(db, u, "aaj")
        if b:
            send(db, u["username"], b[0], b[1], kind="morning", go="mobile", arg="ra", c=c)
            msgs += 1
    return msgs


def recovery_text(db, u, day="aaj"):
    from . import mobile as M
    try:
        P = M.plan_list(db, u, day)
    except Exception as e:
        sys.stderr.write("v18a bot: recovery plan failed: %r\n" % (e,))
        return None
    rows = P.get("rows") or []
    L = []
    if rows:
        for i, x in enumerate(rows[:20], 1):
            s = "%d. %s%s - %s" % (i, x["name"], (" (%s)" % x["city"]) if x.get("city") else "", money_r(x["balance"]))
            if x.get("days"):
                s += ", %d din late" % x["days"]
            if x.get("phone"):
                s += ", " + x["phone"]
            if x.get("ok"):
                s += "  [done]"
            L.append(s)
        if len(rows) > 20:
            L.append("... and %d more" % (len(rows) - 20))
    left = P.get("left") or []
    if left:
        L.append("")
        L.append("Left from the last list (not contacted): " + ", ".join("%s %s" % (x["name"], money_r(x["balance"])) for x in left[:10]))
    if not rows:
        try:
            due = [x for x in M.due_list(db, u)["rows"] if x.get("late")]
        except Exception:
            due = []
        if not due and not left:
            return None
        due.sort(key=lambda x: -(x.get("days") or 0))
        L.insert(0, "Today's list is empty. Oldest balances:")
        for i, x in enumerate(due[:10], 1):
            L.insert(i, "%d. %s - %s late (%d din)%s" % (i, x["name"], money_r(x.get("late")), x.get("days") or 0, (", " + x["phone"]) if x.get("phone") else ""))
        return ("Recovery: today's list was not made", "\n".join(L) + "\n\nIn the app: Recovery > Today's list, choose the parties.")
    t = "Today's collections: %d parties, %s" % (len(rows), money_r(P.get("total")))
    if P.get("done_count"):
        t += " (%d done)" % P["done_count"]
    return (t, "\n".join(L) + "\n\nOnce contacted, press 'Contacted' in the app.")


def owner_brief(db, u, c, day):
    from . import dash2 as D2
    L = []
    y = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
    try:
        dy = D2.dashboard(db, y)
        t = dy.get("today") or {}
        L.append("Yesterday's sale %s, gross profit %s, expenses %s, net %s" % (money_r(t.get("sale")), money_r(t.get("gross_profit")),
                                                                          money_r(t.get("expenses")), money_r(t.get("net_profit"))))
        d = D2.dashboard(db, day)
        L.append("Cash %s, bank %s" % (money_r(d.get("cash")), money_r(d.get("bank"))))
        L.append("Owed to us (customers) %s, we owe (suppliers) %s" % (money_r(d.get("receivable")), money_r(d.get("payable"))))
        od = sorted(d.get("top_debtors") or [], key=lambda r: -(r.get("total") or 0))
        if od:
            L.append("")
            L.append("Biggest balances:")
            L += ["- %s %s" % (r.get("party"), money_r(r.get("total"))) for r in od[:5]]
    except Exception as e:
        sys.stderr.write("v18a bot: owner brief failed: %r\n" % (e,))
    from . import mywork as MW
    try:
        items = [it for it in MW.compute(db, u) if not it["soft"]]
        if items:
            L.append("")
            L.append("Pending work:")
            L += ["- %s: %d" % (it["label"], it["n"]) for it in items[:10]]
    except Exception:
        pass
    try:                                                       # v18c
        pl, P = AI.pending_text(db, short=True)
        if pl:
            L.append("")
            L += pl
    except Exception:
        pass
    rt = recovery_text(db, u, "aaj")
    if rt:
        L.append("")
        L.append(rt[0])
    L.append("")
    L.append("Shop server: " + shop_state(db))
    send(db, u["username"], "Good morning! Start of %s" % dt.date.fromisoformat(day).strftime("%d-%m-%Y"), "\n".join(L), kind="morning", go="dash", c=c)


def shop_state(db):
    try:
        from . import sync as S
        if S.site(db) != "O" or not S.paired(db):
            return "not linked"
        s = int(S.get(db, "peer_seen", "0") or 0)
        if not s:
            return "not contacted yet"
        gap = int(time.time() - s)
        return "online" if gap < 120 else "no contact for %d minutes (last %s)" % (gap // 60, dt.datetime.fromtimestamp(s).strftime("%d-%m %H:%M"))
    except Exception:
        return "-"


def j_morning(db, c):
    now = _clock()
    day = _today()
    if now < _hm(c["morning"]) or kv(db, "morning_done") == day or now > "14:00":
        return
    kv_set(db, "morning_done", day)
    bosses = {u["username"] for u in report_to(db, c)}
    for u in users(db):
        if not reachable(db, u["username"], c):
            continue
        try:
            if u["username"] in bosses:
                owner_brief(db, u, c, day)
            else:
                staff_morning(db, u, c)
        except Exception as e:
            sys.stderr.write("v18a bot: morning for %s failed: %r\n" % (u["username"], e))


def night_text(db, u, day):
    from . import dash2 as D2
    L = []
    T = totals(db, day)
    try:
        d = D2.dashboard(db, day)
        t = d.get("today") or {}
        L.append("Sale %s, cost of goods %s, gross profit %s" % (money_r(t.get("sale")), money_r(t.get("cost")), money_r(t.get("gross_profit"))))
        L.append("Expenses %s, net profit %s" % (money_r(t.get("expenses")), money_r(t.get("net_profit"))))
        L.append("Cash %s, bank %s" % (money_r(d.get("cash")), money_r(d.get("bank"))))
    except Exception as e:
        sys.stderr.write("v18a bot: night dashboard failed: %r\n" % (e,))
    a = activity_lines(T)
    if a:
        L.append("")
        L += a
    rows = counter_rows(db, day)
    if rows:
        L.append("")
        L.append("Counter:")
        for r in rows:
            s = "- %s: %s (%d bill)" % (r["user"], money_r(r["sales"]), r["bills"])
            so = r.get("short_over") or 0
            if so < 0:
                s += ", SHORT %s" % money_r(-so)
            elif so > 0:
                s += ", more %s" % money_r(so)
            s += ", " + ("closed" if r.get("status") == "Closed" else "NOT CLOSED" if r.get("status") == "Open" else "close it, then bills can be made")
            if r.get("deleted_n"):
                s += ", %d bill delete" % r["deleted_n"]
            L.append(s)
    fs = findings(db, day)
    if fs:
        h = [f for f in fs if f.get("level") == "high"]
        L.append("")
        L.append("Smart audit: %d serious, %d left" % (len(h), len(fs) - len(h)))
        cnt = {}
        for f in h:
            cnt[f.get("check")] = cnt.get(f.get("check"), 0) + 1
        L += ["- %s: %d" % (k, n) for k, n in sorted(cnt.items(), key=lambda x: -x[1])]
        ev = [f for f in h if f.get("check") not in QUIET_CHECKS]
        L += ["  %s: %s" % (f.get("check"), _short(f.get("detail"), 140)) for f in ev[:5]]
    try:                                                       # v18c
        sl = AI.day_store_lines(db, day)
        pl, P = AI.pending_text(db, short=True)
        if sl or pl:
            L.append("")
            L += sl + pl
    except Exception as e:
        sys.stderr.write("v18c bot: night store lines failed: %r\n" % (e,))
    rt = recovery_text(db, u, "aaj")
    if rt:
        L.append("")
        L.append(rt[0])
    from . import mywork as MW
    try:
        items = [it for it in MW.compute(db, u) if not it["soft"] and it["key"] in ("approvals", "chalans", "grn", "unpurchased", "millpu", "trips", "close")]
        if items:
            L.append("")
            L.append("Left for tomorrow:")
            L += ["- %s: %d" % (it["label"], it["n"]) for it in items]
    except Exception:
        pass
    return "\n".join(L)


def j_night(db, c):
    now = _clock()
    day = _today()
    if now < _hm(c["night"]) or kv(db, "night_done") == day:
        return
    kv_set(db, "night_done", day)
    for u in report_to(db, c):
        if reachable(db, u["username"], c):
            send(db, u["username"], "Today's full summary (%s)" % dt.date.fromisoformat(day).strftime("%d-%m-%Y"), night_text(db, u, day),
                 kind="hourly", go="daysheet", c=c)


def j_slips(db, c):
    """v18c: a godown slip still without a bill (rates not put, not posted) after slip_late_h hours: the owner hears once."""
    if not _in_hours(c):
        return
    if time.time() - float(kv(db, "slips_at", "0") or 0) < 600:
        return
    kv_set(db, "slips_at", time.time())
    hl = int(c.get("slip_late_h") or 3)
    late = [s for s in AI.late_slips(db, hl) if not seen(db, "slip:%s" % s["id"])]
    if not late:
        return
    for s in late:
        mark(db, "slip:%s" % s["id"])
    L = ["- %s %s: %s, %s se (%s)" % (s["number"], AI.SLIP_KIND.get(s["kind"], s["kind"]), _short(s["pname"] or "", 30), AI._age(s["created_at"]), s["created_by"])
         for s in late[:20]]
    send_many(db, report_to(db, c), "%d godown slips over %d hours without a bill" % (len(late), hl), "\n".join(L) + "\n\nRate daal kar bill banwayein.",
              kind="alert", go="gslips", c=c)


JOBS = (j_notices, j_pending, j_watch, j_audit, j_down, j_hourly, j_morning, j_night, j_slips)


def tick(db, force=False):
    now = time.time()
    if not force and now - float(kv(db, "tick_at", "0") or 0) < 55:
        return False
    kv_set(db, "tick_at", now)
    db.commit()
    c = cfg(db)
    for job in JOBS:
        try:
            job(db, c)
            db.commit()
        except Exception as e:
            db.rollback()
            sys.stderr.write("v18a bot: %s failed: %r\n" % (job.__name__, e))
            kv_set(db, "job_error", "%s %s: %r" % (_now().strftime("%d-%m %H:%M"), job.__name__, e))
            db.commit()
    if now - float(kv(db, "clean_at", "0") or 0) > 6 * 3600:
        kv_set(db, "clean_at", now)
        housekeeping(db)
        db.commit()
    return True


# ---------------------------------------------------------------- asking the bot ("aaj", "kaam", "recovery", "stock dalda" ...)
HELP = [("today", "today's summary so far", "reports"), ("cash", "cash, bank and counters", "reports"), ("audit", "today's mistakes / doubts", "audit"),
        ("counter", "counter staff: sale, short, closed or not", "reports"), ("approval", "entries waiting for approval", "approve"),
        ("work", "my pending work", ""), ("recovery", "today's collection list", "recover"), ("stock <name>", "stock and rate of an item", "view"),
        ("party <name>", "party balance", "recover"), ("yesterday", "yesterday's full summary", "reports"),
        ("ledger <name>", "a party's full ledger, with PDF (just the name is enough)", "recover"),
        ("pending", "which slips have no bill yet, and since when", "reports"), ("store", "the store keeper's entries today", "reports"),
        ("bill <number>", "detail of a bill / slip", "view")]


def help_text(u):
    rows = [h for h in HELP if not h[2] or can(u, h[2]) or (h[2] == "recover" and can(u, "reports"))]
    return ("Ask anything in your own language (spelling does not matter). For example:\n" + "\n".join("- %s: %s" % (a, b) for a, b, _ in rows))


def _need(u, perm):
    if not can(u, perm):
        raise ErpError("This is not allowed for your login.")


def answer(db, u, text):
    """(title, body, go, arg) for what the user typed."""
    t = re.sub(r"\s+", " ", str(text or "").strip().lower())
    t = t.lstrip("/")
    if not t or t in ("menu", "help", "hi", "hello", "salam", "aoa", "assalam o alaikum", "assalamualaikum", "start", "?"):
        return ("Karvaan bot", help_text(u), "abot", "")
    w, _, rest = t.partition(" ")
    day = _today()
    if w in ("aaj", "today", "report", "hisaab", "hisab", "sale") and not rest:
        _need(u, "reports")
        T = totals(db, day)
        return ("Today so far (%s)" % _clock(), night_text(db, u, day) if T else "No work done yet.", "daysheet", "")
    if w in ("kal", "yesterday") and not rest:
        _need(u, "reports")
        y = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        return ("Yesterday's summary (%s)" % dt.date.fromisoformat(y).strftime("%d-%m-%Y"), night_text(db, u, y), "daysheet", "")
    if w in ("cash", "bank", "balance"):
        _need(u, "reports")
        from . import dash2 as D2
        d = D2.dashboard(db, day)
        L = ["Cash %s, bank %s" % (money_r(d.get("cash")), money_r(d.get("bank")))]
        for r in counter_rows(db, day):
            L.append("- %s: now at the counter %s, %s" % (r["user"], money_r(r.get("still_at_counter")), "band" if r.get("status") == "Closed" else "khula"))
        return ("Cash and bank", "\n".join(L), "cashbook", "")
    if w in ("audit", "ghalti", "ghaltiyan", "galti", "galtiyan", "mistake", "mistakes"):
        _need(u, "audit")
        fs = findings(db, day)
        if not fs:
            return ("Today's audit", "No mistake or doubt found today.", "smartaudit", "")
        fs.sort(key=lambda f: {"high": 0, "medium": 1}.get(f.get("level"), 2))
        ev = [f for f in fs if f.get("check") not in QUIET_CHECKS and f.get("level") in ("high", "medium")]
        L = ["%s %s: %s%s" % ("[!]" if f.get("level") == "high" else "-", f.get("check"), _short(f.get("detail"), 170), (" (%s)" % f["by"]) if f.get("by") else "")
             for f in ev[:15]]
        if len(ev) > 15:
            L.append("... and %d more" % (len(ev) - 15))
        cnt = {}
        for f in fs:
            if f not in ev[:15]:
                cnt[f.get("check")] = cnt.get(f.get("check"), 0) + 1
        if not L:
            L.append("No new mistake or doubt (in bills or entries) found today.")
        if cnt:
            L.append("")
            L.append("Others (count): " + ", ".join("%s %d" % (k, n) for k, n in sorted(cnt.items(), key=lambda x: -x[1])))
        return ("Today's audit: %d" % len(fs), "\n".join(L), "smartaudit", "")
    if w in ("counter", "counters", "pos"):
        if not (can(u, "reports") or can(u, "pos")):
            _need(u, "reports")
        rows = counter_rows(db, day)
        if not can(u, "reports"):
            rows = [r for r in rows if r["user"] == u["username"]]
        if not rows:
            return ("Counter", "No bill at the counter yet today.", "possum", "")
        L = []
        for r in rows:
            so = r.get("short_over") or 0
            L.append("- %s: %s (%d bill), counter pe %s, %s%s" % (r["user"], money_r(r["sales"]), r["bills"], money_r(r.get("still_at_counter")),
                                                              r.get("status"), (", short %s" % money_r(-so)) if so < 0 else (", more %s" % money_r(so)) if so > 0 else ""))
        return ("Registers today", "\n".join(L), "possum", "")
    if w in ("approval", "approvals", "pending", "approve"):
        _need(u, "approve")
        ps = db.execute("SELECT * FROM pending WHERE status='pending' ORDER BY id DESC LIMIT 25").fetchall()
        if not ps:
            return ("Approvals", "No entry is waiting.", "approvals", "pending")
        n = db.execute("SELECT COUNT(*) FROM pending WHERE status='pending'").fetchone()[0]
        L = ["%s: %s (%s)%s" % (p["number"], p["label"], p["created_by"], (" " + money(p["amount"])) if p["amount"] else "") for p in ps]
        return ("Waiting for approval: %d" % n, "\n".join(L), "approvals", "pending")
    if w in ("kaam", "work", "mera", "task", "tasks") or t in ("mera kaam", "my work"):
        from . import mywork as MW
        items = [it for it in MW.compute(db, u) if not it["soft"]]
        if not items:
            return ("My work", "You have no pending work right now.", "mywork", "")
        return ("My work (%d)" % sum(it["n"] for it in items), "\n".join("- %s: %d" % (it["label"], it["n"]) for it in items[:15]), "mywork", "")
    if w in ("recovery", "vasooli", "wasooli", "list"):
        if not (can(u, "recover") or can(u, "reports")):
            _need(u, "recover")
        r = recovery_text(db, u, "kal" if rest in ("kal", "tomorrow") else "aaj")
        if not r:
            return ("Recovery", "Today's recovery list is empty and nothing is overdue.", "mobile", "ra")
        return (r[0], r[1], "mobile", "rk" if rest in ("kal", "tomorrow") else "ra")
    if w in ("stock", "item", "rate", "maal") and rest:
        _need(u, "view")
        return ("Stock: " + rest, stock_text(db, u, rest), "items", "")
    if w in ("party", "khata", "ledger", "baqaya") and rest:
        if not (can(u, "recover") or can(u, "reports")):
            _need(u, "recover")
        return ("Party: " + rest, party_text(db, u, rest), "mobile", "due")
    return ("Did not understand", "Did not understand '%s'.\n\n%s" % (_short(text, 60), help_text(u)), "abot", "")


def _words(q):
    return [w for w in re.split(r"\s+", q.strip().lower()) if w][:5]


def stock_text(db, u, q):
    from . import lastbuy as LB
    ws = _words(q)
    if not ws:
        return "Write the item name, e.g.: stock oil 5"
    cond = " AND ".join(["LOWER(name || ' ' || COALESCE(brand,'') || ' ' || COALESCE(weight_kg,'')) LIKE ?"] * len(ws))
    items = db.execute("SELECT * FROM item WHERE active=1 AND " + cond + " ORDER BY name LIMIT 60", ["%" + w + "%" for w in ws]).fetchall()
    if not items:
        return "No item found for '%s'." % q
    try:
        see = LB.may_see(u)
    except Exception:
        see = can(u, "reports")
    want = {it["id"] for it in items}
    lb = {r[0]: r for r in LB.lastbuy(db) if r[0] in want}
    from . import inventory as I
    L = []
    items = sorted(items, key=lambda it: -((lb.get(it["id"]) or [0, 0])[1] or 0))[:8]
    for it in items:
        r = lb.get(it["id"])
        s = "- %s: stock %s" % (I._label(it), ("{:,.3f}".format(r[1]).rstrip("0").rstrip(".") if r else "0"))
        if see and r and r[2]:
            s += ", last purchase %s (%s%s)" % (money_r(r[2]), r[4] or "", (", " + r[5]) if r[5] else "")
        L.append(s)
    return "\n".join(L)


def party_text(db, u, q):
    from . import bills as B
    ws = _words(q)
    if not ws:
        return "Write the party name, e.g.: party ali traders"
    cond = " AND ".join(["LOWER(name || ' ' || COALESCE(city,'') || ' ' || COALESCE(phone,'')) LIKE ?"] * len(ws))
    ps = db.execute("SELECT * FROM party WHERE active=1 AND " + cond + " ORDER BY name LIMIT 8", ["%" + w + "%" for w in ws]).fetchall()
    lim = None
    try:
        from . import mobile as M
        lim = M.limited(db, u)
    except Exception:
        pass
    if lim is not None:
        ps = [p for p in ps if p["id"] in lim]
    if not ps:
        return "No party named '%s' was found%s." % (q, " (in your list)" if lim is not None else "")
    day = _today()
    asd = dt.date.fromisoformat(day)
    L = []
    for p in ps:
        bal = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND j.voided=0 "
                         "AND j.reversal_of IS NULL", (p["account_id"],)).fetchone()[0]     # v18c: a void's own reversal does not count either
        s = "- %s (%s): " % (p["name"], {"customer": "customer", "supplier": "vendor"}.get(p["kind"], p["kind"]))
        if p["kind"] == "supplier":
            s += ("we owe %s" % money(-bal)) if bal < 0 else ("advance %s" % money(bal)) if bal > 0 else "settled"
        else:
            s += ("owes us %s" % money(bal)) if bal > 0 else ("advance %s" % money(-bal)) if bal < 0 else "settled"
            try:
                bl, adv = B.open_items(db, p, day)
                late = [b for b in bl if b["open"] and (asd - dt.date.fromisoformat(b["due_date"])).days > 0]
                if late:
                    s += ", overdue %s (up to %d days)" % (money(sum(b["open"] for b in late)), max((asd - dt.date.fromisoformat(b["due_date"])).days for b in late))
            except Exception:
                pass
            lp = db.execute("SELECT MAX(j.vdate) FROM journal_line l JOIN journal j ON j.id=l.journal_id WHERE l.account_id=? AND j.vtype='RV' AND j.voided=0 "
                            "AND l.credit>0", (p["account_id"],)).fetchone()[0]
            if lp:
                s += ", aakhri payment " + dt.date.fromisoformat(lp).strftime("%d-%m-%Y")
        if p["phone"]:
            s += ", " + p["phone"]
        L.append(s)
    return "\n".join(L)


# ---------------------------------------------------------------- API
def _key_ok(ctx):
    db = _db()
    got = ""
    try:
        got = ctx["headers"].get(KEY_HEADER) or ""
    except Exception:
        pass
    if not got or not hmac.compare_digest(str(got), pump_key(db)):
        raise ErpError("Not allowed")


def api_pull(ctx):
    _key_ok(ctx)
    db = _db()
    b = ctx["body"] or {}
    if time.time() - float(kv(db, "pump_at", "0") or 0) > 30:     # the pump is alive (written now and then, not every call)
        kv_set(db, "pump_at", time.time())
    results(db, b.get("done"))
    db.commit()
    try:
        tick(db)
    except Exception as e:
        db.rollback()
        sys.stderr.write("v18a bot: tick failed: %r\n" % (e,))
    c = cfg(db)
    out = deliveries(db, c)
    db.commit()
    return {"ok": True, "send": out, "wait": 2 if out else 5}


def _me(ctx):
    u = ctx["user"]
    return dict(u) if not isinstance(u, dict) else u


def api_me(ctx):
    db, u = _db(), _me(ctx)
    c = cfg(db)
    try:
        _, pub = vapid(db)
    except Exception as e:
        pub = ""
        sys.stderr.write("v18a bot: push keys: %r\n" % (e,))
    subs = [{"endpoint": r["endpoint"], "device": r["device"], "made_at": r["made_at"], "ok_at": r["ok_at"]}
            for r in db.execute("SELECT * FROM abot_push WHERE username=? ORDER BY made_at", (u["username"],))]
    wa = [r[0][:-4] + "****" for r in db.execute("SELECT phone FROM abot_wa WHERE username=?", (u["username"],))]
    tg = [{"chat": r["chat_id"], "name": r["tg_name"], "at": r["linked_at"]} for r in db.execute("SELECT * FROM abot_tg WHERE username=?", (u["username"],))]
    return {"vapid": pub, "subs": subs, "prefs": prefs(db, u["username"]), "wa": wa if c.get("wa_on") else [], "boss": u["username"] in {x["username"] for x in report_to(db, c)},
            "tg_on": bool(tg_ready(c) and c.get("tg_bot")), "tg": tg,
            "admin": can(u, "users"), "help": help_text(u), "quick": [h[0] for h in HELP if "<" not in h[0] and (not h[2] or can(u, h[2]))]}


def api_sub(ctx):
    db, u = _db(), _me(ctx)
    b = ctx["body"] or {}
    ep = str(b.get("endpoint") or "")
    keys = b.get("keys") or {}
    if not ep.startswith("https://") or not keys.get("p256dh") or not keys.get("auth"):
        raise ErpError("Notification set-up is not complete. Please try again.")
    try:
        if len(_b64u_dec(keys["p256dh"])) != 65 or len(_b64u_dec(keys["auth"])) < 8:
            raise ValueError
    except Exception:
        raise ErpError("Notification set-up is not complete. Please try again.")
    dev = _short(re.sub(r"\s+", " ", str(b.get("device") or "")), 80)
    db.execute("INSERT INTO abot_push(endpoint, username, p256dh, auth, device, made_at) VALUES(?,?,?,?,?,?) ON CONFLICT(endpoint) DO UPDATE SET "
               "username=excluded.username, p256dh=excluded.p256dh, auth=excluded.auth, device=excluded.device, fails=0",
               (ep, u["username"], keys["p256dh"], keys["auth"], dev, _now().strftime("%Y-%m-%d %H:%M")))
    db.commit()
    send(db, u["username"], "Notifications are on", "Your work and important news will now come to this phone.", go="abot")
    db.commit()
    return {"ok": True}


def api_unsub(ctx):
    db, u = _db(), _me(ctx)
    ep = str((ctx["body"] or {}).get("endpoint") or "")
    n = db.execute("DELETE FROM abot_push WHERE endpoint=? AND (username=? OR ?)", (ep, u["username"], 1 if can(u, "users") else 0)).rowcount
    db.commit()
    return {"ok": True, "removed": n}


def api_prefs(ctx):
    db, u = _db(), _me(ctx)
    b = ctx["body"] or {}
    p = prefs(db, u["username"])
    for k in ("morning", "hourly", "alerts", "push_too"):
        if k in b:
            p[k] = 1 if b[k] else 0
    db.execute("INSERT INTO abot_pref(username, morning, hourly, alerts, push_too) VALUES(?,?,?,?,?) ON CONFLICT(username) DO UPDATE SET "
               "morning=excluded.morning, hourly=excluded.hourly, alerts=excluded.alerts, push_too=excluded.push_too",
               (u["username"], p["morning"], p["hourly"], p["alerts"], p["push_too"]))
    db.commit()
    return {"ok": True, "prefs": p}


def api_test(ctx):
    db, u = _db(), _me(ctx)
    n = send(db, u["username"], "Test: the bot is working", "This is a test message (%s)." % _now().strftime("%d-%m-%Y %H:%M"), prio="high", go="abot")
    db.commit()
    if not n:
        raise ErpError("This user has neither a phone (notifications) nor WhatsApp set up. First press 'Notifications ON'.")
    return {"ok": True, "queued": n}


def api_inbox(ctx):
    db, u = _db(), _me(ctx)
    rows = db.execute("SELECT oid, made, kind, title, body, go, arg, prio FROM abot_out WHERE username=? AND channel='inbox' ORDER BY oid DESC LIMIT 80",
                      (u["username"],)).fetchall()
    return {"rows": [{"id": r["oid"], "at": dt.datetime.fromtimestamp(r["made"]).strftime("%d-%m %H:%M"), "kind": r["kind"], "title": r["title"],
                      "body": r["body"], "go": r["go"], "arg": r["arg"], "prio": r["prio"]} for r in rows]}


def ask_bot(db, u, channel, target, text):
    """v18c: every question becomes a job: the AI answers it (or, with the AI off, the plain commands and names at once)."""
    jid = AI.new_job(db, u, channel, target, text)
    if not AI.ai_ready(cfg(db)):
        j = db.execute("SELECT state FROM abot_ai WHERE oid=?", (jid,)).fetchone()
        if j and j["state"] == "ready":
            AI._fallback(db, jid)
    return jid


def api_ask(ctx):
    db, u = _db(), _me(ctx)
    text = str((ctx["body"] or {}).get("text") or "")[:1500]
    if not text.strip():
        raise ErpError("Type something to ask")
    jid = ask_bot(db, u, "app", "", text)
    db.commit()
    v = AI.job_view(db, jid, u["username"])
    v["id"] = jid
    return v


def api_ask_get(ctx):
    db, u = _db(), _me(ctx)
    return AI.job_view(db, int(ctx["m"].group(1)), u["username"])


def api_admin(ctx):
    db = _db()
    c = cfg(db)
    pub = {k: v for k, v in c.items() if k not in SECRETS}
    pub["wa_token_set"] = bool(c.get("wa_token"))
    pub["wa_app_secret_set"] = bool(c.get("wa_app_secret"))
    pub["tg_token_set"] = bool(c.get("tg_token"))
    pub["ai_key_set"] = bool(c.get("ai_key"))
    verify = kv(db, "wa_verify")
    if not verify:
        verify = secrets.token_urlsafe(18)
        kv_set(db, "wa_verify", verify)
        db.commit()
    host = ""
    try:
        host = ctx["headers"].get("Host") or ""
    except Exception:
        pass
    st = {r[0]: r[1] for r in db.execute("SELECT state, COUNT(*) FROM abot_out WHERE channel<>'inbox' AND made>? GROUP BY state", (time.time() - 86400,))}
    errs = [{"at": dt.datetime.fromtimestamp(r["made"]).strftime("%d-%m %H:%M"), "to": r["username"], "channel": r["channel"], "title": r["title"], "err": r["err"]}
            for r in db.execute("SELECT * FROM abot_out WHERE state IN ('fail','dead','off') AND made>? ORDER BY oid DESC LIMIT 10", (time.time() - 3 * 86400,))]
    pa = float(kv(db, "pump_at", "0") or 0)
    return {"cfg": pub, "users": [{"username": u["username"], "name": name(u), "role": u["role"], "boss": boss(u),
                                   "devices": db.execute("SELECT COUNT(*) FROM abot_push WHERE username=?", (u["username"],)).fetchone()[0]} for u in users(db)],
            "wa_numbers": [{"phone": r["phone"], "username": r["username"], "last_in": dt.datetime.fromtimestamp(r["last_in"]).strftime("%d-%m %H:%M") if r["last_in"] else ""}
                           for r in db.execute("SELECT * FROM abot_wa ORDER BY username")],
            "webhook": "https://%s/api/abot/wa" % (host or "localhost:8000"), "verify": verify,
            "pump": {"seen": dt.datetime.fromtimestamp(pa).strftime("%d-%m %H:%M:%S") if pa else "", "ok": bool(pa and time.time() - pa < 120)},
            "today": st, "errors": errs, "wa_error": kv(db, "wa_error", ""), "job_error": kv(db, "job_error", ""), "shop": shop_state(db),
            "tg_error": kv(db, "tg_error", ""), "tg_hook": kv(db, "tg_hook", ""), "tg_webhook": "https://%s/api/abot/tg" % (host or "localhost:8000"),
            "tg_chats": [{"username": r["username"], "name": r["tg_name"], "at": r["linked_at"]} for r in db.execute("SELECT * FROM abot_tg ORDER BY username")],
            "ai_error": kv(db, "ai_error", ""), "ai_usage": AI.usage(db)}


def api_admin_save(ctx):
    db = _db()
    b = ctx["body"] or {}
    c = cfg(db)
    keep = {k: c[k] for k in DEFAULT}
    for k in ("open", "close", "morning", "night"):
        if k in b:
            keep[k] = _hm(b[k])
    for k, lo, hi in (("audit_min", 3, 120), ("down_min", 3, 240)):
        if k in b:
            try:
                keep[k] = max(lo, min(hi, int(b[k])))
            except (TypeError, ValueError):
                raise ErpError("Write the minutes as a number")
    for k in ("hourly", "wa_on", "tg_on", "ai_on"):
        if k in b:
            keep[k] = bool(b[k])
    for k, lo, hi in (("ai_daily", 10, 5000), ("slip_late_h", 1, 72)):
        if k in b:
            try:
                keep[k] = max(lo, min(hi, int(b[k])))
            except (TypeError, ValueError):
                raise ErpError("Write %s as a number" % k)
    if "ai_model" in b:
        v = str(b["ai_model"] or "").strip()
        if v and not re.fullmatch(r"[a-z0-9.\-]{3,60}", v):
            raise ErpError("The AI model name is not right")
        keep["ai_model"] = v or DEFAULT["ai_model"]
    for k in ("wa_ver", "wa_phone_id", "wa_tpl", "wa_lang", "tg_bot"):
        if k in b:
            v = re.sub(r"\s+", "", str(b[k] or ""))
            if v and not re.fullmatch(r"[A-Za-z0-9_.\-]{1,64}", v):
                raise ErpError("%s is not right" % k)
            keep[k] = (v.lstrip("@") if k == "tg_bot" else v) or DEFAULT[k]
    if "report_to" in b:
        rt = b["report_to"]
        keep["report_to"] = None if rt is None else [str(x) for x in rt if user(db, str(x))]
    kv_set(db, "cfg", json.dumps(keep))
    for k in SECRETS:
        v = str(b.get(k) or "").strip()
        if v:
            kv_set(db, k, v)
        elif b.get(k + "_clear"):
            kv_set(db, k, "")
    if isinstance(b.get("wa_numbers"), list):
        db.execute("DELETE FROM abot_wa WHERE phone NOT IN (%s)" % ",".join("?" * len(b["wa_numbers"]) or "''"),
                   [_clean_phone(x.get("phone")) for x in b["wa_numbers"]] if b["wa_numbers"] else [])
        for x in b["wa_numbers"]:
            ph, un = _clean_phone(x.get("phone")), str(x.get("username") or "")
            if not user(db, un):
                raise ErpError("User '%s' not found" % un)
            db.execute("INSERT INTO abot_wa(phone, username) VALUES(?,?) ON CONFLICT(phone) DO UPDATE SET username=excluded.username", (ph, un))
    from .db import audit
    audit(db, ctx["user"]["username"], "bot.settings", "ERP bot settings saved")
    db.commit()
    return api_admin(ctx)


def api_admin_wa_test(ctx):
    """Template message to one number (works even before he has written to the bot): shows if the WhatsApp set-up is right."""
    db = _db()
    c = cfg(db)
    if not wa_ready(c):
        raise ErpError("First turn WhatsApp ON and save the Phone number ID and token.")
    ph = _clean_phone((ctx["body"] or {}).get("phone"))
    w = db.execute("SELECT * FROM abot_wa WHERE phone=?", (ph,)).fetchone()
    if not w:
        raise ErpError("This number is not in the list. Save the number and user first.")
    db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title) VALUES(?,?,?,?,?,?)",
               (time.time(), w["username"], "wa_tpl", ph, "ping", "Test - WhatsApp set-up is working"))
    kv_set(db, "wa_error", "")
    db.commit()
    return {"ok": True}


def api_wa_get(ctx):
    """Meta checks the webhook once: answer its challenge if the verify token matches."""
    q = ctx["q"]
    mode, tok, ch = (q.get("hub.mode") or [""])[0], (q.get("hub.verify_token") or [""])[0], (q.get("hub.challenge") or [""])[0]
    db = _db()
    v = kv(db, "wa_verify", "")
    if mode == "subscribe" and v and hmac.compare_digest(tok, v):
        ctx["ctype"] = "text/plain; charset=utf-8"
        return ch.encode()
    raise ErpError("Not allowed")


def api_wa_post(ctx):
    """Messages from WhatsApp: the owner asks something - answer, and send what was kept while the 24-hour window was closed."""
    db = _db()
    c = cfg(db)
    sec = c.get("wa_app_secret") or ""
    raw = ctx.get("raw") or b""
    if sec:
        sig = ""
        try:
            sig = ctx["headers"].get("X-Hub-Signature-256") or ""
        except Exception:
            pass
        good = "sha256=" + hmac.new(sec.encode(), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            raise ErpError("Not allowed")
    b = ctx["body"] or {}
    n = 0
    for e in b.get("entry") or []:
        for ch in e.get("changes") or []:
            v = ch.get("value") or {}
            pid = str((v.get("metadata") or {}).get("phone_number_id") or "")
            if c.get("wa_phone_id") and pid and pid != str(c.get("wa_phone_id")):
                continue                                         # v18c: another number of the same Meta account (e.g. the mill's bot)
            for st in v.get("statuses") or []:                 # delivery reports: only failures matter
                if st.get("status") == "failed":
                    er = (st.get("errors") or [{}])[0]
                    kv_set(db, "wa_error", "%s: %s %s" % (_now().strftime("%d-%m %H:%M"), er.get("code", ""), _short(er.get("title") or er.get("message") or "", 150)))
            for m in v.get("messages") or []:
                ph = re.sub(r"\D", "", str(m.get("from") or ""))
                w = db.execute("SELECT * FROM abot_wa WHERE phone=?", (ph,)).fetchone()
                if not w:
                    continue                                     # not one of our numbers: no answer
                db.execute("UPDATE abot_wa SET last_in=? WHERE phone=?", (time.time(), ph))
                k = "wa" + str(m.get("id") or "")
                if seen(db, k):
                    continue
                mark(db, k)
                u = user(db, w["username"])
                if not u:
                    continue
                txt = ""
                if m.get("type") == "text":
                    txt = (m.get("text") or {}).get("body") or ""
                elif m.get("type") == "interactive":
                    it = m.get("interactive") or {}
                    txt = ((it.get("button_reply") or it.get("list_reply") or {}).get("id")) or ""
                elif m.get("type") == "button":
                    txt = (m.get("button") or {}).get("text") or ""
                released = release_held(db, ph)
                low = txt.strip().lower()
                if low in ("report", "reports") and released:
                    n += 1
                    continue
                if low in ("report", "reports"):
                    db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, body) VALUES(?,?,?,?,?,?,?)",
                               (time.time(), u["username"], "wa", ph, "reply", "No message is stuck", help_text(u)))
                elif txt.strip():
                    ask_bot(db, u, "wa", ph, txt)                # v18c: the AI (or the plain answer) replies through the outbox
                n += 1
    db.commit()
    return {"ok": True, "n": n}


def api_tg_link(ctx):
    """A one-time link: the user taps it, Telegram opens our bot, he presses Start, and his chat is joined to his ERP login."""
    db, u = _db(), _me(ctx)
    c = cfg(db)
    if not (tg_ready(c) and c.get("tg_bot")):
        raise ErpError("Telegram is not set up yet (admin: Bot screen > Telegram).")
    code = secrets.token_urlsafe(12).replace("-", "x").replace("_", "y")
    kv_set(db, "tgcode:" + code, "%s|%d" % (u["username"], time.time()))
    db.execute("DELETE FROM abot_kv WHERE k LIKE 'tgcode:%' AND CAST(substr(v, instr(v,'|')+1) AS REAL) < ?", (time.time() - 3600,))
    db.commit()
    return {"link": "https://t.me/%s?start=%s" % (c["tg_bot"], code), "code": code}


def api_tg_unlink(ctx):
    db, u = _db(), _me(ctx)
    n = db.execute("DELETE FROM abot_tg WHERE username=?", (u["username"],)).rowcount
    db.commit()
    return {"ok": True, "removed": n}


def api_admin_tg_hook(ctx):
    """Tell Telegram where to bring the messages people type to the bot (once, after the token is saved)."""
    db = _db()
    c = cfg(db)
    if not c.get("tg_token"):
        raise ErpError("Save the Telegram bot token first.")
    sec = kv(db, "tg_secret")
    if not sec:
        sec = secrets.token_urlsafe(24)
        kv_set(db, "tg_secret", sec)
    host = "localhost:8000"
    try:
        host = ctx["headers"].get("Host") or host
    except Exception:
        pass
    body = json.dumps({"url": "https://%s/api/abot/tg" % host, "secret_token": sec, "allowed_updates": ["message"], "drop_pending_updates": True})
    db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, body) VALUES(?,?,?,?,?,?,?)",
               (time.time(), ctx["user"]["username"], "tg_api", "setWebhook", "setup", "Telegram webhook", body))
    kv_set(db, "tg_hook", "waiting for the pump ...")
    db.commit()
    return {"ok": True}


def api_tg_post(ctx):
    """Messages people type to the Telegram bot."""
    db = _db()
    c = cfg(db)
    sec = kv(db, "tg_secret", "")
    got = ""
    try:
        got = ctx["headers"].get("X-Telegram-Bot-Api-Secret-Token") or ""
    except Exception:
        pass
    if not sec or not hmac.compare_digest(str(got), sec):
        raise ErpError("Not allowed")
    b = ctx["body"] or {}
    m = b.get("message") or {}
    chat = str((m.get("chat") or {}).get("id") or "")
    if not chat or (m.get("chat") or {}).get("type") not in (None, "private"):
        return {"ok": True}
    k = "tg%s" % b.get("update_id")
    if seen(db, k):
        return {"ok": True}
    mark(db, k)
    txt = str(m.get("text") or "")
    frm = m.get("from") or {}
    who = " ".join(x for x in (frm.get("first_name"), frm.get("last_name")) if x) or frm.get("username") or ""

    def reply(title, body, username=""):
        db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, body) VALUES(?,?,?,?,?,?,?)",
                   (time.time(), username, "tg", chat, "reply", _short(title, 200), _short(body, 3800)))
    if txt.startswith("/start"):
        code = txt[6:].strip()
        v = kv(db, "tgcode:" + code, "") if code else ""
        if v:
            un, at = v.split("|", 1)
            db.execute("DELETE FROM abot_kv WHERE k=?", ("tgcode:" + code,))
            if time.time() - float(at) < 3600 and user(db, un):
                db.execute("INSERT INTO abot_tg(chat_id, username, tg_name, linked_at) VALUES(?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET "
                           "username=excluded.username, tg_name=excluded.tg_name, linked_at=excluded.linked_at",
                           (chat, un, _short(who, 60), _now().strftime("%Y-%m-%d %H:%M")))
                reply("Connected: %s" % un, "Ab ERP ke messages yahan aayenge.\n\n" + help_text(user(db, un)), un)
                db.commit()
                return {"ok": True}
        reply("The link is old or wrong", "Press 'Connect Telegram' again in ERP > Bot screen.")
        db.commit()
        return {"ok": True}
    r = db.execute("SELECT username FROM abot_tg WHERE chat_id=?", (chat,)).fetchone()
    u = user(db, r[0]) if r else None
    if not u or not u.get("active"):
        reply("Connect first", "This Telegram is not linked to any ERP login yet. Press 'Connect Telegram' in ERP > Bot screen.")
        db.commit()
        return {"ok": True}
    if txt.strip():
        ask_bot(db, u, "tg", chat, txt)                          # v18c
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- the app: notifications in the service worker, the Bot screen
SW_PUSH = r"""
// v18a: ERP bot notifications
self.addEventListener('push', function (e) {
  var d = {};
  try { d = e.data ? e.data.json() : {}; } catch (x) { d = {title: 'Karvaan', body: e.data ? e.data.text() : ''}; }
  e.waitUntil(self.registration.showNotification(d.title || 'My Company', {body: d.body || '', tag: d.tag || undefined,
    icon: '/app-icon-192.png', badge: '/app-icon-192.png', data: {go: d.go || 'abot', arg: d.arg || ''},
    requireInteraction: !!d.urgent, vibrate: d.urgent ? [400, 150, 400, 150, 400] : [200]}));
});
self.addEventListener('notificationclick', function (e) {
  e.notification.close();
  var d = e.notification.data || {}, go = d.go || 'abot', arg = d.arg || '';
  var url = '/?app=1&abgo=' + encodeURIComponent(go) + '&abarg=' + encodeURIComponent(arg);
  e.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(function (cs) {
    for (var i = 0; i < cs.length; i++) {
      if ('focus' in cs[i]) { cs[i].postMessage({abgo: go, abarg: arg}); return cs[i].focus(); }
    }
    return self.clients.openWindow(url);
  }));
});
"""


def _sw_wrap(orig):
    def sw(ctx):
        out = orig(ctx)
        if isinstance(out, str):
            out = out.encode()
        if isinstance(out, bytes) and b"v18a: ERP bot" not in out:
            out += SW_PUSH.encode()
        ctx["ctype"] = "application/javascript; charset=utf-8"
        return out
    sw._v18a = True
    return sw


def _sw_plain(ctx):
    ctx["ctype"] = "application/javascript; charset=utf-8"
    return ("self.addEventListener('install', function (e) { self.skipWaiting(); });\n"
            "self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });\n" + SW_PUSH).encode()


def install(g):
    if g.get("_v18a_bot"):
        return
    _G["g"] = g
    db = g["DB"]
    _keep_local(db)                                    # before the tables exist on a fresh site, and every start
    ensure(db)
    AI.ensure(db)
    _keep_local(db)
    pump_key(db)
    r = g["route"]
    r("POST", "/api/abot/pull")(api_pull)
    r("GET", "/api/abot/wa")(api_wa_get)
    r("POST", "/api/abot/wa")(api_wa_post)
    r("GET", "/api/abot/me", "any")(api_me)
    r("POST", "/api/abot/sub", "any")(api_sub)
    r("POST", "/api/abot/unsub", "any")(api_unsub)
    r("POST", "/api/abot/prefs", "any")(api_prefs)
    r("POST", "/api/abot/test", "any")(api_test)
    r("GET", "/api/abot/inbox", "any")(api_inbox)
    r("POST", "/api/abot/ask", "any")(api_ask)
    r("GET", "/api/abot/ask/(\\d+)", "any")(api_ask_get)
    AI.install(g, sys.modules[__name__])
    r("GET", "/api/abot/admin", "users")(api_admin)
    r("POST", "/api/abot/admin", "users")(api_admin_save)
    r("POST", "/api/abot/admin/wa-test", "users")(api_admin_wa_test)
    r("POST", "/api/abot/admin/tg-hook", "users")(api_admin_tg_hook)
    r("POST", "/api/abot/tg")(api_tg_post)
    r("POST", "/api/abot/tglink", "any")(api_tg_link)
    r("POST", "/api/abot/tgunlink", "any")(api_tg_unlink)
    from .counters import ui_file
    r("GET", "/ui/(abot\\.js)")(ui_file)
    R = g.get("ROUTES") or []
    has_sw = False
    for i, rt in enumerate(R):                           # the app's service worker learns to show notifications
        if isinstance(rt, tuple) and len(rt) >= 4 and rt[0] == "GET" and hasattr(rt[1], "pattern") and rt[1].pattern == "^/sw\\.js$":
            has_sw = True
            if not getattr(rt[3], "_v18a", False):
                R[i] = (rt[0], rt[1], rt[2], _sw_wrap(rt[3])) + tuple(rt[4:])
    if not has_sw:
        r("GET", "/sw\\.js")(_sw_plain)
    try:                                                 # every page loads the Bot screen script
        from . import jsguard as JG
        if not getattr(JG.page, "_v18a", False):
            orig = JG.page

            def page(headers):
                out = orig(headers)
                if isinstance(out, bytes) and b"/ui/sync.js" in out and b"/ui/abot.js" not in out:
                    out = out.replace(b"</body>", b'<script src="/ui/abot.js?v=1.1"></script></body>', 1)
                return out
            page._v18a = True
            JG.page = page
    except Exception:
        sys.stderr.write("v18a bot: page hook not set\n")
    try:                                                 # asking for the inbox is not "working" (user activity list)
        from . import ext13 as _x13
        _x13.POLL.add("/api/abot/me")
    except Exception:
        pass
    g["_v18a_bot"] = True
