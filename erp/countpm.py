"""v18k: the stock count is the evening's job only - no reminder of it in the morning, and a message to the store at 7 pm.

Manesh, 22-11-2026: "Why is the store keeper still getting the stock notification in the morning, when the count was done after 7 in the evening?"
(v18i moved the making of the daily count list to after 19:00, but the reminders still came in the morning:)
  - the bot's morning message (09:15, "Aaj ka kaam") lists everything open in My work, and last evening's list is open until
    it is counted, so it came there every morning;
  - the My work notification goes out only when the store keeper's own app looks at My work: a list made after 7 pm while
    his app was closed reached him the next morning, when he opened the app.
Now:
  - before sc_hour (setting, default 19:00) the stock count is not in My work at all: no badge, no notification, no line in
    the morning message. The count screen (Stock > Stock count) still opens the lists for whoever wants them.
  - at sc_hour the bot makes the evening list (if it is not made yet) and sends each person who counts (the list's
    assigned users) one message: which godown, how many items, open it in My work. Telegram / WhatsApp / phone, as his
    other bot messages. Setting sc_msg=0 stops the message.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import sys

from .db import setting

AB = None


def _hour(db):
    from . import stockcount as SC
    h = str(setting(db, "sc_hour", SC.SC_HOUR) or SC.SC_HOUR).strip() or SC.SC_HOUR
    try:
        return AB._hm(h) if AB else h
    except Exception:
        return SC.SC_HOUR


def before_hour(db, now=None):
    now = now or dt.datetime.now().strftime("%H:%M")
    return now < _hour(db)


def _w_wrap(orig):
    def w_count(db, u, P):
        try:
            if before_hour(db):
                return None                                  # the count is the evening's job: nothing about it before 7 pm
        except Exception as e:
            sys.stderr.write("v18k count hour check failed: %r\n" % (e,))
        return orig(db, u, P)
    w_count._v18k = True
    w_count._orig = orig
    return w_count


def evening_lines(db, day):
    """{username: [text lines]} for every open daily list of today (and an older one still being counted)."""
    from . import stockcount as SC
    who_all = SC.counters(db)
    out = {}
    for r in db.execute("SELECT s.id, s.number, s.cdate, s.assigned, g.name gname, (SELECT COUNT(*) FROM count_line l WHERE l.sheet_id=s.id) n, "
                        "(SELECT COUNT(*) FROM count_line l WHERE l.sheet_id=s.id AND l.counted IS NOT NULL) done "
                        "FROM count_sheet s LEFT JOIN godown g ON g.id=s.godown_id WHERE s.status='open' AND s.kind='daily' ORDER BY s.id").fetchall():
        left = (r["n"] or 0) - (r["done"] or 0)
        if left <= 0:                                        # counted but never sent: no new list comes until it is sent
            txt = "- %s (%s): everything counted, but not sent. Press 'Done' to send it for checking; only then is a new list made" % (
                r["gname"] or "Godown", r["number"])
            for u in ([x for x in (r["assigned"] or "").split(",") if x] or who_all):
                out.setdefault(u, []).append(txt)
            continue
        txt = "- %s (%s): %d item%s to count" % (r["gname"] or "Godown", r["number"], left, "" if left == 1 else "s")
        if r["cdate"] and r["cdate"] < day:
            txt += " (pichli list, adhoori)"
        for u in ([x for x in (r["assigned"] or "").split(",") if x] or who_all):
            out.setdefault(u, []).append(txt)
    return out


def replace_unstarted(db, day):
    """v18k-b (24-11): the shop computer, until its code is updated, makes a 20-item list in the morning and marks the day as
    made (the settings go across), so the online evening list never came. At the count hour every open daily list that
    nobody has started gives way to the evening main-goods list; a list being counted stays."""
    n = 0
    for o in db.execute("SELECT s.id FROM count_sheet s WHERE s.kind='daily' AND s.status='open' AND NOT EXISTS "
                        "(SELECT 1 FROM count_line l WHERE l.sheet_id=s.id AND (l.counted IS NOT NULL OR l.recount=1))").fetchall():
        db.execute("UPDATE count_sheet SET status='cancelled', note=? WHERE id=?",
                   ("Not counted. Replaced by the evening main-goods list on " + day, o[0]))
        n += 1
    return n


def make_evening(db, user="ERP"):
    from . import stockcount as SC
    day = AB._today()
    replace_unstarted(db, day)
    made = SC.ensure_today(db, force=True, user=user)
    db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES('sc_made',?)", (day,))
    db.commit()
    return made


def send_evening(db, c=None, made=False):
    day = AB._today()
    if not made:
        try:
            make_evening(db)
        except Exception as e:
            sys.stderr.write("v18k evening count list not made: %r\n" % (e,))
    n = 0
    for u, L in evening_lines(db, day).items():
        body = "\n".join(L + ["", "Close the shop, count the goods and enter them in the ERP: My work > Stock count.",
                              "Main goods only: flour (maida, fine, suji), sugar, ghee, oil, rice, pulses."])
        AB.send(db, u, "Stock count ka waqt (%s)" % _hour(db), body, kind="task", go="mywork", c=c)
        n += 1
    return n


def j_count_pm(db, c):
    if str(setting(db, "sc_msg", "1") or "1").strip() == "0" or str(setting(db, "sc_on", "1") or "1").strip() == "0":
        return
    now, day = AB._clock(), AB._today()
    t = _hour(db)
    if now < t or AB.kv(db, "count_pm") == day:
        return
    AB.kv_set(db, "count_pm", day)
    try:
        late = (dt.datetime.strptime(now, "%H:%M") - dt.datetime.strptime(t, "%H:%M")).total_seconds() > 3 * 3600
    except Exception:
        late = False
    if late:
        return                                               # the server was down at 7 pm: no message near midnight
    try:
        send_evening(db, c)
    except Exception as e:
        sys.stderr.write("v18k evening count message failed: %r\n" % (e,))


def now_list(db, user="ERP"):
    """Today's evening list made now (even if today's slot has passed) and the message sent - for the owner's
    "give today's list now". A godown whose daily list is still open gets no second one."""
    made = make_evening(db, user)
    AB.kv_set(db, "count_pm", AB._today())                  # the 7 pm job does not send it a second time today
    db.commit()
    sent = send_evening(db, made=True)
    db.commit()
    return {"made": made, "sent": sent, "hour": _hour(db)}


def api_now(ctx):
    return now_list(AB._G["g"]["DB"], ctx["user"]["username"])


def install(ab):
    global AB
    AB = ab
    try:                                                     # POST /api/count/evening-now (approvers): today's list now
        g = AB._G.get("g")
        if g and not g.get("_v18k_now"):
            g["route"]("POST", r"/api/count/evening-now", "approve")(api_now)
            g["_v18k_now"] = True
    except Exception as e:
        sys.stderr.write("v18k count now route not added: %r\n" % (e,))
    from . import mywork as MW
    from . import stockcount as SC
    if not getattr(SC.w_count, "_v18k", False):                 # a later stockcount.install() joins the wrapped one
        SC.w_count = _w_wrap(SC.w_count)
    for i, fn in enumerate(MW.SOURCES):
        if getattr(fn, "__name__", "") == "w_count" and not getattr(fn, "_v18k", False):
            MW.SOURCES[i] = _w_wrap(fn)
    if j_count_pm not in AB.JOBS:
        AB.JOBS = tuple(AB.JOBS) + (j_count_pm,)
