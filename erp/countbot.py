"""v18t: the bot knows the store's stock count and keeps the owner posted (Telegram / WhatsApp / app).

Manesh, 25-11-2026: "Make the bot understand the store keeper's work and keep me updated on Telegram".
1. While the store counts (from the count hour, 19:00, until 04:00): once an hour, if he counted anything since the last update,
   the owner (the bot's report list) gets: how many items, how many as the books (OK), how many with a difference and its value
   (less / more than the books), the biggest differences, what is left on each open list and when he last counted.
2. When a count list (or a part of a stock confirm list) is sent for checking - by the store's Done or by the ERP at 08:00 / at the
   count hour - the owner gets its summary: items, same as the books, short / extra in rupees, items found that the books had at
   zero, items that Post will close, and the biggest differences. It is a report only: Post stays with the owner.
3. Asking the bot ("ginti", "stock count", "how far the store keeper has got", "CS-000020 ka farq"): a tool for the AI (stock_count) and,
   with the AI off, the plain word "ginti" / "count".
Values: the books' average cost of the difference, as the count check screen shows them (Rupees).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import re
import sys

from .db import qn

WATCH_FROM = None          # None = the count hour (sc_hour); the updates run until WATCH_TO
WATCH_TO = "04:00"
TOP = 8
_G = {}


def _AB():
    return _G["AB"]


def _now():
    return dt.datetime.now()


def _ts(s):
    return str(s or "").replace("T", " ")[:19]


def _hour(db):
    try:
        from . import countpm as CP
        return CP._hour(db)
    except Exception:
        return "19:00"


def _rs(v):
    return _AB().money_r(v)


def _num(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def _q(x):
    v = _num(x)
    return ("{:,.3f}".format(v)).rstrip("0").rstrip(".") if v != int(v) else "{:,}".format(int(v))


def _review(db, sid, cache):
    if sid not in cache:
        from . import stockcount as SC
        cache[sid] = SC.review(db, sid)
    return cache[sid]


def _line_txt(l):
    return "%s: books %s, counted %s %s (%s)" % (_short(l["item"], 34), _q(l["book"]), _q(l["counted"]), l.get("unit") or "", _rs(l["value"]))


def _short(t, n):
    t = str(t or "")
    return t if len(t) <= n else t[:n - 1] + "…"


def sums(lines):
    """totals of counted review lines: (n, same, diff_n, short Rs, extra Rs, found (books 0, counted > 0), ok_pressed)."""
    n = same = dn = found = okp = 0
    short = extra = 0.0
    for l in lines:
        if l.get("counted") is None:
            continue
        n += 1
        if str(l.get("how") or "").startswith("OK"):
            okp += 1
        d = _num(l.get("diff"))
        if not d:
            same += 1
            continue
        if l.get("wait_bill") or l.get("waiting") or l.get("status") in ("skipped", "wait_approval", "wait_bill"):
            dn += 1
            continue
        dn += 1
        v = _num(l.get("value"))
        if v < 0:
            short += v
        else:
            extra += v
        if _num(l.get("book")) == 0 and _num(l.get("counted")) > 0:
            found += 1
    return n, same, dn, short, extra, found, okp


def _top(lines, k=TOP):
    d = [l for l in lines if l.get("counted") is not None and _num(l.get("diff"))]
    d.sort(key=lambda l: -abs(_num(l.get("value"))))
    return d[:k]


# ---------------------------------------------------------------- 2. a list sent for checking
def part_text(db, rv):
    lines = rv["lines"]
    n, same, dn, short, extra, found, okp = sums(lines)
    ats = sorted(l.get("at") or "" for l in lines if l.get("at"))
    by = sorted({l.get("by") for l in lines if l.get("by")})
    L = [rv.get("title") or rv.get("godown") or "",
         "Counted: %s%s%s" % (", ".join(by) or "-", (", %s se %s" % (ats[0], ats[-1])) if ats else "",
                           " (Done was not pressed: the ERP sent it for checking)" if rv.get("submitted_by") == "ERP" else ""),
         "- Items: %d (OK dabaya %d)" % (n, okp),
         "- Same as the books, no difference: %d" % same,
         "- With a difference: %d. Less: %s, more: %s, net: %s" % (dn, _rs(short), _rs(extra), _rs(short + extra))]
    if found:
        L.append("- 0 in the books but goods found: %d" % found)
    close = sum(1 for l in lines if l.get("close"))
    if close:
        L.append("- Will close on posting (0 on both sides, no movement for 30 days): %d" % close)
    wait = sum(1 for l in lines if l.get("wait_bill") or l.get("waiting"))
    if wait:
        L.append("- Cannot be adjusted yet because a bill / approval is still pending: %d" % wait)
    top = _top(lines)
    if top:
        L += ["", "Sab se bade farq:"] + ["%d. %s" % (i, _line_txt(l)) for i, l in enumerate(top, 1)]
    L += ["", "This is only a daily record: it will not be posted. Once the stock matches again and again we will save it (Stock > Count check > %s)." % rv["number"]]
    return "\n".join(L)


def j_parts(db, c):
    AB = _AB()
    rows = db.execute("SELECT id, number, kind FROM count_sheet WHERE status='submitted' AND kind IN ('verify','daily','full','list') "
                      "AND submitted_at>=? ORDER BY id", ((dt.date.today() - dt.timedelta(days=3)).isoformat(),)).fetchall()
    cache = {}
    for r in rows:
        k = "cnt:sub:%s" % r["id"]
        if AB.seen(db, k):
            continue
        AB.mark(db, k)
        try:
            rv = _review(db, r["id"], cache)
            n = sum(1 for l in rv["lines"] if l.get("counted") is not None)
            AB.send_many(db, AB.report_to(db, c), "Store count: %s came in for checking (%d items)" % (r["number"], n), part_text(db, rv),
                         kind="info", go="countchk", arg=str(r["id"]), c=c)
        except Exception as e:
            sys.stderr.write("v18t count part report %s failed: %r\n" % (r["number"], e))
        db.commit()


# ---------------------------------------------------------------- 1. once an hour while he counts
def _in_watch(db, t):
    return True                    # v18w: he counts in the evening and on Saturday morning: an update whenever he counted


def _session_start(now, db):
    h = _hour(db)
    d = now.date() if now.strftime("%H:%M") >= h else now.date() - dt.timedelta(days=1)
    return "%s %s:00" % (d.isoformat(), h)


def progress(db, since):
    """(lines counted after `since` with their review rows, open lists left, last count (time, by))."""
    rows = db.execute("SELECT l.id, l.sheet_id, l.counted_at, l.counted_by FROM count_line l JOIN count_sheet s ON s.id=l.sheet_id "
                      "WHERE l.counted IS NOT NULL AND s.status IN ('open','submitted','posted') AND REPLACE(l.counted_at,'T',' ')>? "
                      "ORDER BY l.counted_at", (_ts(since),)).fetchall()
    cache, got = {}, []
    for r in rows:
        rv = _review(db, r["sheet_id"], cache)
        for l in rv["lines"]:
            if l["id"] == r["id"]:
                got.append(l)
                break
    left = [dict(x) for x in db.execute(
        "SELECT s.number, s.kind, (SELECT COUNT(*) FROM count_line l WHERE l.sheet_id=s.id AND l.counted IS NULL) lft, "
        "(SELECT COUNT(*) FROM count_line l WHERE l.sheet_id=s.id) n FROM count_sheet s WHERE s.status='open' ORDER BY s.id").fetchall()]
    last = db.execute("SELECT MAX(REPLACE(counted_at,'T',' ')), (SELECT counted_by FROM count_line WHERE counted IS NOT NULL ORDER BY counted_at DESC LIMIT 1) "
                      "FROM count_line WHERE counted IS NOT NULL").fetchone()
    return got, left, (last[0], last[1]) if last else (None, None)


def progress_text(got, left, last, since):
    n, same, dn, short, extra, found, okp = sums(got)
    L = ["Since %s: %d items counted (OK %d)." % (since[11:16], n, okp),
         "- Same as the books: %d. With a difference: %d (less %s, more %s)" % (same, dn, _rs(short), _rs(extra))]
    if found:
        L.append("- 0 in the books but goods found: %d" % found)
    top = _top(got, 5)
    if top:
        L += ["Bade farq:"] + ["- " + _line_txt(l) for l in top]
    if left:
        L += ["", "Baqi:"] + ["- %s (%s): %d / %d" % (x["number"], {"verify": "stock confirm", "daily": "daily"}.get(x["kind"], x["kind"]), x["lft"], x["n"])
                              for x in left if x["lft"]]
    if last and last[0]:
        L.append("Last count %s (%s)" % (last[0][11:16], last[1] or "-"))
    return "\n".join(L)


def j_progress(db, c):
    AB = _AB()
    now = _now()
    t = now.strftime("%H:%M")
    if not _in_watch(db, t):
        return
    key = now.strftime("%Y-%m-%d %H")
    if AB.kv(db, "cnt_hour") == key:
        return
    AB.kv_set(db, "cnt_hour", key)
    db.commit()
    since = AB.kv(db, "cnt_prog_at") or ""
    start = _session_start(now, db)
    if not since or since < start:
        sub = db.execute("SELECT MAX(REPLACE(submitted_at,'T',' ')) FROM count_sheet WHERE REPLACE(submitted_at,'T',' ')>=?", (start,)).fetchone()[0]
        since = max(start, _ts(sub)) if sub else start             # what a list summary already told is not told again
    got, left, last = progress(db, since)
    if not got:
        return
    AB.kv_set(db, "cnt_prog_at", _ts(last[0]) if last and last[0] else now.strftime("%Y-%m-%d %H:%M:%S"))
    AB.send_many(db, AB.report_to(db, c), "Store count update (%s)" % t, progress_text(got, left, last, since), kind="info", go="countchk", c=c)
    db.commit()


def j_count_watch(db, c):
    j_parts(db, c)
    j_progress(db, c)


# ---------------------------------------------------------------- 3. asking the bot
def status(db, u, number=""):
    AB = _AB()
    boss = AB.can(u, "approve") or AB.can(u, "reports") or AB.boss(u)
    q = "SELECT * FROM count_sheet WHERE "
    a = []
    if number:
        m = re.search(r"(\d+)", str(number))
        q += "number LIKE ?"
        a.append("%%%06d" % int(m.group(1)) if m else "%" + str(number) + "%")
    else:
        q += "(status='open' OR (status IN ('submitted','posted') AND cdate>=?))"
        a.append((dt.date.today() - dt.timedelta(days=2)).isoformat())
    out, cache = [], {}
    for s in db.execute(q + " ORDER BY id DESC LIMIT 8", a).fetchall():
        mine = u["username"] in (s["assigned"] or "").split(",")
        if not boss and not mine:
            continue
        n = db.execute("SELECT COUNT(*), SUM(CASE WHEN counted IS NOT NULL THEN 1 ELSE 0 END), MAX(counted_at) FROM count_line WHERE sheet_id=?", (s["id"],)).fetchone()
        x = {"list": s["number"], "kind": s["kind"], "title": s["title"], "status": s["status"], "items": n[0], "counted": n[1] or 0,
             "left": (n[0] or 0) - (n[1] or 0), "last_count": _ts(n[2])[:16], "assigned": s["assigned"], "sent_by": s["submitted_by"],
             "posted_by": s["posted_by"]}
        if boss and (n[1] or 0):
            rv = _review(db, s["id"], cache)
            k, same, dn, short, extra, found, okp = sums(rv["lines"])
            x.update({"same_as_books": same, "with_difference": dn, "short_rs": round(-short), "extra_rs": round(extra), "net_rs": round(short + extra),
                      "found_at_zero_books": found, "ok_pressed": okp, "will_close_at_post": sum(1 for l in rv["lines"] if l.get("close")),
                      "biggest": [{"item": l["item"], "books": l["book"], "counted": l["counted"], "unit": l.get("unit"), "rs": l["value"]} for l in _top(rv["lines"], 10)]})
        out.append(x)
    return {"lists": out, "note": "The difference is valued at the books' average cost. The owner posts it; the difference goes to 3310 (Stock Count Difference - To Check), not to profit."
            if boss else "Only the owner / manager see the book stock."}


def t_stock_count(db, u, out, number=""):
    return status(db, u, number)


def plain_text(db, u, rest=""):
    st = status(db, u, rest)
    if not st["lists"]:
        return "No count list is open right now, and none was sent in the last 2 days."
    L = []
    for x in st["lists"]:
        L.append("%s (%s, %s): %d / %d counted, %d left%s" % (x["list"], {"verify": "stock confirm", "daily": "daily"}.get(x["kind"], x["kind"]),
                                                          {"open": "chal rahi", "submitted": "checking ke liye", "posted": "posted"}.get(x["status"], x["status"]),
                                                          x["counted"], x["items"], x["left"], (", aakhri %s" % x["last_count"][11:16]) if x["last_count"] else ""))
        if "with_difference" in x and x["with_difference"]:
            L.append("  difference in %d items: less Rs %s, more Rs %s" % (x["with_difference"], "{:,}".format(x["short_rs"]), "{:,}".format(x["extra_rs"])))
    return "\n".join(L)


def _plain_wrap(orig):
    def plain_answer(db, u, text, out):
        t = re.sub(r"\s+", " ", str(text or "").strip().lower()).lstrip("/")
        w, _, rest = t.partition(" ")
        if w in ("ginti", "gintee", "count", "stockcount", "confirm") or t.startswith("stock count"):
            return ("Store count", plain_text(db, u, rest if re.search(r"\d", rest) else ""), "countchk", "")
        return orig(db, u, text, out)
    plain_answer._v18t = True
    return plain_answer


TOOL = ("stock_count", t_stock_count,
        "The store's stock count (count lists): which list is running, how many items are counted and how many left, the last count, difference from the books "
        "(how many items, less / more in rupees, the biggest differences), lists that came in for checking. 'count', 'stock count', 'how far has the store keeper got', "
        "'confirm list', 'difference of CS-000020' = this. A list number can be given.",
        {"number": {"type": "string", "description": "list ka number, jaise CS-000020 ya 20 (khali = sab chalti / haal ki lists)"}}, [])


def install(g, ab):
    if g.get("_v18t_countbot"):
        return
    g["_v18t_countbot"] = True
    _G["AB"] = ab
    if j_count_watch not in ab.JOBS:
        ab.JOBS = tuple(ab.JOBS) + (j_count_watch,)
    try:
        from . import abotai as AI
        if "stock_count" not in AI.TOOL_FN:
            AI.TOOLS.insert(max(0, len(AI.TOOLS) - 1), TOOL)            # before sql_query (the last one keeps the cache mark)
            AI.TOOL_FN["stock_count"] = t_stock_count
        if not getattr(AI.plain_answer, "_v18t", False):
            AI.plain_answer = _plain_wrap(AI.plain_answer)
    except Exception as e:
        sys.stderr.write("v18t count tool not added: %r\n" % (e,))
