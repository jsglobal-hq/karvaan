"""v12f: user working time for the owner.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

Every open ERP screen sends a small signal once a minute: is the page in front, and did the user type, click or touch in
that minute. The server keeps one row per user per minute (local time), so for any day the owner sees when each user
started and stopped, how long the ERP was open, how much of that time the user was really working, how long it sat open
with nobody using it, and what entries the user saved. History stays for every day."""
import datetime as dt

from .db import ErpError, rs, setting

_G = {}
VT = {"SI": "Sale", "SR": "Sale return", "PI": "Purchase", "PR": "Purchase return", "CR": "Cash receipt", "CP": "Cash payment",
      "BR": "Bank receipt", "BP": "Bank payment", "JV": "Journal", "RV": "Receipt", "PV": "Payment", "POS": "Counter sale",
      "POSR": "Counter return", "TRIP": "Mill trip", "GRN": "Goods received", "OB": "Opening", "VOID": "Deleted"}


def _db():
    return _G["DB"]


def ensure(db):
    db.executescript("""
CREATE TABLE IF NOT EXISTS user_minute(username TEXT, day TEXT, minute INT, vis INT DEFAULT 0, act INT DEFAULT 0, inputs INT DEFAULT 0,
  screen TEXT DEFAULT '', device TEXT DEFAULT '', PRIMARY KEY(username, day, minute));
CREATE INDEX IF NOT EXISTS ix_umin_day ON user_minute(day);
""")
    db.commit()


def _tz(db):
    try:
        return float(setting(db, "tz_hours", "5") or 5)
    except Exception:
        return 5.0


def _device(a):
    a = a or ""
    osn = ("Android" if "Android" in a else "iPhone" if ("iPhone" in a or "iPad" in a) else "Windows" if "Windows" in a
           else "Mac" if "Mac OS" in a else "Linux" if "Linux" in a else "")
    br = "Edge" if "Edg/" in a else "Chrome" if ("Chrome/" in a or "CriOS/" in a) else "Firefox" if "Firefox/" in a else "Safari" if "Safari/" in a else ""
    return (osn + " " + br).strip() or "Browser"


def _date(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except Exception:
        raise ErpError("Choose a valid date")


def ping(db, user, body, headers, now=None):
    tz = _tz(db)
    t = (now or dt.datetime.utcnow()) + dt.timedelta(hours=tz)
    try:
        n = max(0, min(int(body.get("n") or 0), 100000))
    except Exception:
        n = 0
    try:
        ua = headers.get("User-Agent") if headers is not None else ""
    except Exception:
        ua = ""
    db.execute("INSERT INTO user_minute(username,day,minute,vis,act,inputs,screen,device) VALUES(?,?,?,?,?,?,?,?) "
               "ON CONFLICT(username,day,minute) DO UPDATE SET vis=MAX(vis,excluded.vis), act=MAX(act,excluded.act), inputs=inputs+excluded.inputs, "
               "screen=CASE WHEN excluded.screen='' THEN screen ELSE excluded.screen END, device=excluded.device",
               (user["username"], t.date().isoformat(), t.hour * 60 + t.minute, 1 if body.get("vis") else 0, 1 if body.get("act") else 0, n,
                str(body.get("screen") or "")[:60], _device(ua)))
    db.commit()
    return {"ok": True}


def _hm(m):
    return "%02d:%02d" % (m // 60, m % 60) if m is not None else ""


def _utc_range(db, d1, d2):
    """UTC text range covering local days d1..d2."""
    tz = _tz(db)
    a = dt.datetime.combine(d1, dt.time()) - dt.timedelta(hours=tz)
    b = dt.datetime.combine(d2 + dt.timedelta(days=1), dt.time()) - dt.timedelta(hours=tz)
    return a.strftime("%Y-%m-%d %H:%M:%S"), b.strftime("%Y-%m-%d %H:%M:%S")


def _local(db, ts):
    """UTC 'YYYY-MM-DD HH:MM:SS' -> (local date iso, minute of day)."""
    try:
        t = dt.datetime.strptime(str(ts)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S") + dt.timedelta(hours=_tz(db))
        return t.date().isoformat(), t.hour * 60 + t.minute
    except Exception:
        return "", 0


def _entries(db, d1, d2):
    """Entries saved by each user between local days d1..d2: {(day, user): [entry, ...]} (deleted ones counted apart)."""
    a, b = _utc_range(db, d1, d2)
    js = db.execute("SELECT id, vno, vtype, narration, created_by, created_at, voided, reversal_of FROM journal WHERE created_at>=? AND created_at<? ORDER BY id",
                    (a, b)).fetchall()
    ids = [j["id"] for j in js]
    amt = {}
    for k in range(0, len(ids), 400):
        ch = ids[k:k + 400]; q = ",".join("?" * len(ch))
        for r in db.execute("SELECT journal_id, SUM(debit) FROM journal_line WHERE journal_id IN (" + q + ") GROUP BY journal_id", ch):
            amt[r[0]] = r[1] or 0
        for r in db.execute("SELECT journal_id, total, number FROM invoice WHERE journal_id IN (" + q + ")", ch):
            amt[r[0]] = r[1] or 0
    out = {}
    for j in js:
        day, minute = _local(db, j["created_at"])
        e = {"minute": minute, "time": _hm(minute), "vno": j["vno"] or "", "type": VT.get(j["vtype"], j["vtype"] or ""),
             "amount": rs(amt.get(j["id"], 0)), "narration": (j["narration"] or "")[:80],
             "deleted": bool(j["vtype"] == "VOID" or j["reversal_of"]), "voided": bool(j["voided"])}
        out.setdefault((day, j["created_by"] or ""), []).append(e)
    return out


def _logins(db, d1, d2):
    a, b = _utc_range(db, d1, d2)
    out = {}
    for r in db.execute("SELECT ts, username, action FROM audit WHERE action IN ('login','login.fail','logout') AND ts>=? AND ts<? ORDER BY id", (a, b)):
        day, minute = _local(db, r["ts"])
        out.setdefault((day, r["username"] or ""), []).append({"time": _hm(minute), "what": {"login": "Logged in", "login.fail": "Wrong password",
                                                                                              "logout": "Logged out"}.get(r["action"], r["action"])})
    return out


def _rate(open_m, work_m):
    if open_m <= 0:
        return 0, ""
    pct = round(work_m * 100 / open_m)
    if open_m < 15:
        return pct, "Short use"
    return pct, "Busy" if pct >= 60 else "Average" if pct >= 30 else "Mostly idle"


def _summary(mins, ents, logins):
    open_m = len(mins)
    work_m = sum(1 for m in mins if m["act"])
    idle_m = sum(1 for m in mins if not m["act"] and m["vis"])
    bg_m = open_m - work_m - idle_m
    times = [m["minute"] for m in mins] + [e["minute"] for e in ents]
    good = [e for e in ents if not e["deleted"] and not e["voided"]]
    pct, label = _rate(open_m, work_m)
    return {"first": _hm(min(times)) if times else (logins[0]["time"] if logins else ""), "last": _hm(max(times)) if times else "",
            "open_min": open_m, "work_min": work_m, "idle_min": idle_m, "bg_min": bg_m, "work_pct": pct, "rating": label,
            "entries": len(good), "amount": round(sum(e["amount"] for e in good), 2), "deleted": sum(1 for e in ents if e["deleted"]),
            "per_hour": round(len(good) * 60 / work_m, 1) if work_m else None}


def day(db, date):
    d = _date(date)
    rows = db.execute("SELECT username, minute, vis, act, inputs, screen, device FROM user_minute WHERE day=? ORDER BY username, minute", (d.isoformat(),)).fetchall()
    ents = _entries(db, d, d); logs = _logins(db, d, d)
    roles = {r["username"]: (r["role"], r["full_name"] or "", r["active"]) for r in db.execute("SELECT username, role, full_name, active FROM user")}
    by = {}
    for r in rows:
        by.setdefault(r["username"], []).append(dict(r))
    names = set(by) | {u for (dd, u) in ents if u} | {u for (dd, u) in logs if u}
    out = []
    for u in names:
        mins = by.get(u, []); e = ents.get((d.isoformat(), u), []); lg = logs.get((d.isoformat(), u), [])
        s = _summary(mins, e, lg)
        scr = {}
        for m in mins:
            if m["screen"]: scr[m["screen"]] = scr.get(m["screen"], 0) + 1
        bars, cur = [], None                                   # runs of minutes in the same state: [start, end, state]
        for m in mins:
            st = 2 if m["act"] else 1 if m["vis"] else 0
            if cur and cur[2] == st and m["minute"] == cur[1] + 1:
                cur[1] = m["minute"]
            else:
                cur = [m["minute"], m["minute"], st]; bars.append(cur)
        role = roles.get(u, ("", "", 1))
        out.append({"user": u, "role": role[0], "full_name": role[1], "active": bool(role[2]), **s, "bars": bars,
                    "marks": [e2["minute"] for e2 in e if not e2["deleted"]], "entry_list": e, "logins": lg,
                    "screens": [{"screen": k, "min": v} for k, v in sorted(scr.items(), key=lambda x: -x[1])[:6]],
                    "devices": sorted({m["device"] for m in mins if m["device"]})})
    out.sort(key=lambda x: (-x["open_min"], -x["entries"], x["user"]))
    since = db.execute("SELECT MIN(day) FROM user_minute").fetchone()[0]
    return {"date": d.isoformat(), "users": out, "recorded_since": since or ""}


def history(db, frm, to, user=""):
    d2 = _date(to) if to else (dt.datetime.utcnow() + dt.timedelta(hours=_tz(db))).date()
    d1 = _date(frm) if frm else d2 - dt.timedelta(days=6)
    if d1 > d2: d1, d2 = d2, d1
    if (d2 - d1).days > 92: raise ErpError("Choose at most 3 months")
    q = ("SELECT day, username, MIN(minute) a, MAX(minute) b, COUNT(*) n, SUM(act) w, SUM(CASE WHEN act=0 AND vis=1 THEN 1 ELSE 0 END) i "
         "FROM user_minute WHERE day>=? AND day<=?" + (" AND username=?" if user else "") + " GROUP BY day, username")
    agg = {(r["day"], r["username"]): r for r in db.execute(q, (d1.isoformat(), d2.isoformat()) + ((user,) if user else ()))}
    ents = _entries(db, d1, d2); logs = _logins(db, d1, d2)
    keys = set(agg) | {k for k in ents if k[1]} | {k for k in logs if k[1]}
    if user: keys = {k for k in keys if k[1] == user}
    rows, tot = [], {}
    for k in sorted(keys, key=lambda k: (k[0], k[1]), reverse=True):
        a = agg.get(k); e = [x for x in ents.get(k, []) if not x["deleted"] and not x["voided"]]
        times = ([a["a"], a["b"]] if a else []) + [x["minute"] for x in ents.get(k, [])]
        open_m = a["n"] if a else 0; work_m = (a["w"] or 0) if a else 0; idle_m = open_m - work_m      # open but not used (in front or behind)
        pct, label = _rate(open_m, work_m)
        row = {"day": k[0], "user": k[1], "first": _hm(min(times)) if times else ((logs.get(k) or [{}])[0].get("time", "")), "last": _hm(max(times)) if times else "",
               "open_min": open_m, "work_min": work_m, "idle_min": idle_m, "work_pct": pct, "rating": label,
               "entries": len(e), "amount": round(sum(x["amount"] for x in e), 2), "logins": sum(1 for x in logs.get(k, []) if x["what"] == "Logged in")}
        rows.append(row)
        t = tot.setdefault(k[1], {"user": k[1], "days": 0, "open_min": 0, "work_min": 0, "idle_min": 0, "entries": 0, "amount": 0})
        t["days"] += 1; t["open_min"] += open_m; t["work_min"] += work_m; t["idle_min"] += idle_m; t["entries"] += len(e); t["amount"] = round(t["amount"] + row["amount"], 2)
    totals = []
    for t in sorted(tot.values(), key=lambda x: -x["work_min"]):
        t["work_pct"], t["rating"] = _rate(t["open_min"], t["work_min"])
        t["per_hour"] = round(t["entries"] * 60 / t["work_min"], 1) if t["work_min"] else None
        totals.append(t)
    since = db.execute("SELECT MIN(day) FROM user_minute").fetchone()[0]
    return {"from": d1.isoformat(), "to": d2.isoformat(), "rows": rows, "totals": totals, "recorded_since": since or "",
            "users": [r[0] for r in db.execute("SELECT username FROM user ORDER BY username")]}


def _q(ctx, k):
    v = (ctx.get("q") or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def install(g):
    if g.get("_v12f_installed"):
        return
    _G["DB"] = g["DB"]
    ensure(g["DB"])
    route = g["route"]
    route("POST", "/api/presence", "any")(lambda ctx: ping(_db(), ctx["user"], ctx["body"] or {}, ctx.get("headers")))
    route("GET", "/api/presence/day", "users")(lambda ctx: day(_db(), _q(ctx, "date") or (dt.datetime.utcnow() + dt.timedelta(hours=_tz(_db()))).date().isoformat()))
    route("GET", "/api/presence/history", "users")(lambda ctx: history(_db(), _q(ctx, "from"), _q(ctx, "to"), _q(ctx, "user")))
    g["_v12f_installed"] = True
