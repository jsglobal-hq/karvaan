"""v18w: one count list a day, with the book stock on it (the stock confirm kind), as a record only; Friday's list on Saturday morning.

Manesh, 27-11-2026:
- "store wala keh rha hai uske pas list wo nhi arrhi jo humne usko di thi jismein books ka stock dikh rha tha aur wo apna stock daal rha
  tha wo wali list isko daily jani chahiye sham ko" and, asked which list: "Ek hi list, books ke saath".
- "On Friday the list should come on Saturday morning at 7, before the shop opens, instead of Friday evening".
- "store wale ne jo counting dali hai wo post krne ki zarurat nhi hai wo srf daily ka record hota jaye fr end mein usko br br jab stock
  match khaeja fr save kreinge".
Now (setting count_daily_mode: 'confirm' (this), 'blind' = the old v18i/v18k blind main-goods list):
1. At the count hour (sc_hour, 19:00; on Saturday also SAT_AM, 06:30, before the shop opens; on Friday no list) the ERP
   - sends for the record what was counted on the earlier lists (a part under a new number) and closes them; the items not counted
     on an earlier stock confirm list are carried to the new one;
   - makes ONE list per godown, kind 'verify' (the book stock shows; OK or type what is there): every main-goods item with stock
     (atta, maida, fine, suji, cheeni, ghee, oil, chawal, daal - first on his screen), then the items still to confirm once.
   - The blind daily list is not made any more (stockcount.ensure_today does nothing in this mode); an open blind list is closed
     at the next count hour (its counted items kept as a record).
2. Record only (setting count_record=1): the lists sent for checking are kept as the daily record - not in the owner's My work
   as "to check", and the bot's report says it is a record. Post stays possible from Count check, when the owner decides.
3. My work shows the count from the count hour (Saturday from 06:30; not on Friday).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import sys

from .db import setting, audit

FRI, SAT = 4, 5
SAT_AM = "06:30"
SAT_AM_LAST = "10:00"
_G = {}


def mode(db):
    return str(setting(db, "count_daily_mode", "confirm") or "confirm").strip()


def record_only(db):
    return str(setting(db, "count_record", "1") or "1").strip() != "0"


def _sat_am(db):
    return str(setting(db, "sc_sat_hour", SAT_AM) or SAT_AM).strip()


def session_open(db, now=None):
    """Is it the count's time (My work shows it)?"""
    from . import countpm as CP
    now = now or dt.datetime.now()
    t, wd = now.strftime("%H:%M"), now.weekday()
    if wd == FRI:
        return False
    if wd == SAT and t >= _sat_am(db):
        return True
    return t >= CP._hour(db)


def before_hour(db, now=None):
    if isinstance(now, str):
        now = None
    return not session_open(db, now)


# ---------------------------------------------------------------- the list
def _godowns(db):
    gs = str(setting(db, "sc_godowns", "") or "").strip()
    ids = [int(x) for x in gs.split(",") if x.strip().isdigit()] if gs else []
    if not ids:
        ids = [r[0] for r in db.execute("SELECT DISTINCT godown_id FROM count_sheet WHERE kind IN ('daily','verify') AND godown_id IS NOT NULL")] or [1]
    return ids


def make_daily(db, user="ERP"):
    from . import stockcount as SC
    from . import verify as V
    day = SC._today()
    carry, rolled = {}, []
    for s in db.execute("SELECT * FROM count_sheet WHERE status='open' AND kind IN ('daily','verify') ORDER BY id").fetchall():
        if s["kind"] == "verify" and (s["cdate"] or "") >= day:
            continue                                        # today's list stays open
        left_ids = [r[0] for r in db.execute("SELECT item_id FROM count_line WHERE sheet_id=? AND counted IS NULL", (s["id"],))]
        num, done, left = V.split_done(db, s, user)
        if left:
            if s["kind"] == "verify":
                carry.setdefault(s["godown_id"], []).extend(left_ids)
            db.execute("UPDATE count_sheet SET status='cancelled', note=? WHERE id=?",
                       ("Moved into the new daily list (%s): %d counted%s, %d not counted" % (day, done, (" (" + num + " mein record)") if num else "", left), s["id"]))
        rolled.append((s["number"], num, done, left))
    made = []
    for gid in _godowns(db):
        if db.execute("SELECT 1 FROM count_sheet WHERE status='open' AND kind='verify' AND godown_id=? AND cdate>=?", (gid, day)).fetchone():
            continue
        try:
            main = [r[0] for r in SC.pick_main(db, gid)] if hasattr(SC, "pick_main") else []
        except Exception as e:
            sys.stderr.write("v18w main goods not picked: %r\n" % (e,))
            main = []
        busy = {r[0] for r in db.execute("SELECT l.item_id FROM count_line l JOIN count_sheet s ON s.id=l.sheet_id WHERE s.godown_id=? AND s.status='open'", (gid,))}
        active = {r[0] for r in db.execute("SELECT id FROM item WHERE active=1")}
        ids, seen = [], set()
        for i in main + carry.get(gid, []):
            if i in seen or i in busy or i not in active:
                continue
            seen.add(i)
            ids.append(i)
        if not ids:
            continue
        ms = set(main)
        g = db.execute("SELECT name FROM godown WHERE id=?", (gid,)).fetchone()
        sid = SC.make_sheet(db, user, gid, "verify", [(i, "Main goods (daily)" if i in ms else "Confirm once (the rest)", 0, "") for i in ids],
                            SC.counters(db), "Daily count " + (g[0] if g else "Godown"), commit=False)
        num = db.execute("SELECT number FROM count_sheet WHERE id=?", (sid,)).fetchone()[0]
        made.append(num)
        audit(db, user, "count.daily_confirm", "%s: %d items with the book stock (%d main goods, %d to confirm once); earlier lists: %r"
              % (num, len(ids), len([i for i in ids if i in ms]), len([i for i in ids if i not in ms]), rolled))
    db.commit()
    return len(made)


def _make_wrap(orig):
    def make_evening(db, user="ERP"):
        if mode(db) == "blind":
            return orig(db, user)
        return make_daily(db, user)
    make_evening._v18u = True
    make_evening._v18w = True
    return make_evening


def _ensure_wrap(orig):
    def ensure_today(db, *a, **k):
        if mode(db) == "blind":
            return orig(db, *a, **k)
        return 0                                            # the day's list comes from make_daily at the count hour
    ensure_today._v18w = True
    return ensure_today


def _sheets_wrap(orig):
    def sheets(db, user, status=None, all_=False):
        out = orig(db, user, status, all_)
        if mode(db) != "blind" and not all_:
            out = [s for s in out if not (s["kind"] == "daily" and s["status"] == "open" and not s["counted"])]
        return out
    sheets._v18w = True
    return sheets


def _chk_wrap(orig):
    def w_countchk(db, u, P):
        if record_only(db):
            return None                                     # the counts are kept as the daily record, not a task to check
        return orig(db, u, P)
    w_countchk._v18w = True
    return w_countchk


# ---------------------------------------------------------------- the times
def _jpm_wrap(orig):
    def j_count_pm(db, c):
        if dt.date.today().weekday() == FRI:
            return                                          # Friday's list comes on Saturday morning
        return orig(db, c)
    j_count_pm._v18w = True
    return j_count_pm


def j_sat_am(db, c):
    from . import countpm as CP
    AB = CP.AB
    if dt.date.today().weekday() != SAT:
        return
    if str(setting(db, "sc_msg", "1") or "1").strip() == "0" or str(setting(db, "sc_on", "1") or "1").strip() == "0":
        return
    t, day = AB._clock(), AB._today()
    if t < _sat_am(db) or t >= SAT_AM_LAST or AB.kv(db, "count_sat_am") == day:
        return
    AB.kv_set(db, "count_sat_am", day)
    db.commit()
    try:
        CP.send_evening(db, c)
    except Exception as e:
        sys.stderr.write("v18w Saturday morning count list failed: %r\n" % (e,))


def install(g, ab):
    if g.get("_v18w_daily"):
        return
    g["_v18w_daily"] = True
    from . import countpm as CP, stockcount as SC, mywork as MW
    AB = CP.AB or ab
    if not getattr(CP.make_evening, "_v18w", False):
        CP.make_evening = _make_wrap(CP.make_evening)
    CP.before_hour = before_hour
    if not getattr(SC.ensure_today, "_v18w", False):
        SC.ensure_today = _ensure_wrap(SC.ensure_today)
    if not getattr(SC.sheets, "_v18w", False):
        SC.sheets = _sheets_wrap(SC.sheets)
    if hasattr(SC, "w_countchk") and not getattr(SC.w_countchk, "_v18w", False):
        SC.w_countchk = _chk_wrap(SC.w_countchk)
    for i, fn in enumerate(MW.SOURCES):
        if getattr(fn, "__name__", "") == "w_countchk" and not getattr(fn, "_v18w", False):
            MW.SOURCES[i] = _chk_wrap(fn)
    if AB is not None:
        jobs = []
        for j in AB.JOBS:
            if getattr(j, "__name__", "") == "j_count_pm" and not getattr(j, "_v18w", False):
                j = _jpm_wrap(j)
            jobs.append(j)
        if j_sat_am not in jobs:
            jobs.append(j_sat_am)
        AB.JOBS = tuple(jobs)
