"""v18p: the stock confirm list - the store sees the book stock of each item and confirms it (OK) or writes what is there.

Manesh, 25-11-2026: "store wale ko list bnake bhejdo abhi ki jo stock ab humare pass prha hai wo us stock ko ok krta jaye agr uske
hisab se physically same hai books se agr km zyada hai to uske samne wo quantity likhke save krde taake bakaya cheezein confirm
hojaen". (A normal count list hides the book stock from the counter; this kind shows it.)
- POST /api/count/verify-now (approvers), body {godown_id}: one list (kind 'verify') of every active item with stock in that
  godown, leaving out the items already on an open / sent count list and the items counted today; the counters get one bot
  message (My work > Stock count).
- On a verify list the counter's screen shows "Books: ..." on each item with an OK button: OK saves the count as the book stock
  of that moment (difference 0); otherwise he types what is there and presses Save, as on any count list.
- An item not on the list (on the shelf but not in the books) is added from "Find an item" > "Add it and count" as on any list;
  an item already on another open list of that godown cannot be added (it would be counted twice).

v18s, 25-11-2026 (Manesh): "Ye list filhal uske pass daily jani chahiye aaj wo jitne items kr sake utne kre baki ye kuch din daily
krta rahega ... faltu items bnd krte jaenge jo genuinely zero ho chuke hain dono taraf" and "Roz sham ko jaye uske pass 7 baje ke
baad pr jab wo kam update krle bhle raat ko der se krle sale purchase return wala uske baad stock count krega to list fresh stock hi
le ese nahi 7 bje se pehle wala le mtlb real time ho".
1. Real time: "Books" on the screen is the godown stock at that moment = the books +/- the godown slips (challans) not billed
   yet, the same stock the count is checked against. It is worked out when he opens the list, again when he comes back to the
   app, and once more when he presses OK: if it changed since the screen showed it (a challan or bill came in between), OK does
   not save and the screen shows the new figure.
2. A part at a time: "Done: send for checking" on a stock confirm list sends the items done so far (a new list number, for the
   owner to check and post); the items not done stay on the same list. The items done and not sent go for checking by
   themselves at 08:00 (and at the evening count hour).
3. Every evening at the count hour (sc_hour, 19:00) the store's count message also carries the stock confirm list: how many
   items are left. A main-goods item on that evening's daily list is taken off the confirm list (counted there).
4. Post of any count list: the difference goes to 3310 "Stock Count Difference - To Check", not to profit (5800), until the
   owner decides (setting count_diff_acct; 5800 = back to profit).
5. Post of a stock confirm list closes the items that are zero on both sides (books 0, counted 0) and have had no sale /
   purchase / return in the last 30 days (setting verify_close_days), no open challan, no sale waiting for its purchase bill,
   and no stock in any godown. The check screen shows "item band hoga" before Post; a closed item can be opened again there
   ("Active again") or by POST /api/count/item-reopen {item_id}.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import re
import sys
import threading
from decimal import Decimal

from .db import ErpError, qn, audit, setting

KIND = "verify"
SPLIT_AM = "08:00"
SPLIT_AM_END = "12:00"
CLOSE_DAYS = 30
DIFF_ACCT = "3310"
_G = {}
_TL = threading.local()


def _f(d):
    d = Decimal(d).normalize()
    return format(d, "f") if d != d.to_integral() else str(int(d))


def book_how(it, q):
    """The book stock in the words of the count screen: '12 bags + 18 kg', '35 kg', '4 cartons + 6 pieces'."""
    from . import stockcount as SC
    unit = (it["unit"] or "").lower()
    m = SC.mode(it)
    v = Decimal(q) / 1000
    if m == "bagkg" and it["weight_kg"]:
        full = int(v) if v >= 0 else 0
        loose = (v - full) * Decimal(it["weight_kg"])
        loose = loose.quantize(Decimal("0.01"))
        return ("%s bags" % full) + (" + %s kg" % _f(loose) if loose else "")
    if m == "bag":
        return "%s bags" % _f(v)
    if m == "kg":
        return "%s kg" % _f(v)
    if m == "carton":
        return "%s cartons" % _f(v)
    return "%s %s" % (_f(v), unit or "pieces")


# ---------------------------------------------------------------- 1. the godown stock now (books +/- open challans)
def _slips_now(db, gid):
    try:
        from . import slipstock as SS
        return {iid: v for (iid, g), v in SS.now_open(db, gid).items() if g == gid}
    except Exception as e:
        sys.stderr.write("v18s open slips not read: %r\n" % (e,))
        return {}


def godown_now(db, gid, ids):
    """{item_id: (godown qty milli, books milli, slips milli, [slip numbers])} for these items in this godown, now."""
    ids = [int(i) for i in ids]
    if not ids:
        return {}
    books = {}
    for k in range(0, len(ids), 500):
        part = ids[k:k + 500]
        for r in db.execute("SELECT item_id, COALESCE(SUM(qty),0) FROM stock_move WHERE godown_id=? AND item_id IN (%s) GROUP BY item_id"
                            % ",".join("?" * len(part)), [int(gid)] + part):
            books[r[0]] = r[1] or 0
    sl = _slips_now(db, int(gid))
    out = {}
    for i in ids:
        b = books.get(i, 0)
        s, nums = sl.get(i, (0, []))
        out[i] = (b + s, b, s, list(nums))
    return out


def _how_now(it, q, s, nums, books=None):
    t = book_how(it, q) if it else str(qn(q))
    if s and it:
        t += " (%s in the books, chalan %s from %s)" % (book_how(it, books if books is not None else q - s), ", ".join(nums[:3]), "out" if s < 0 else "in")
    return t


def _counter_wrap(orig):
    def sheet_for_counter(db, user, sid):
        out = orig(db, user, sid)
        if out.get("kind") == KIND and out["lines"]:
            ids = [int(l["item_id"]) for l in out["lines"]]
            rows = {r["id"]: r for r in db.execute("SELECT id, name, unit, weight_kg FROM item WHERE id IN (%s)" % ",".join(str(i) for i in set(ids)))}
            now = godown_now(db, out["godown_id"], ids)
            for l in out["lines"]:
                q, b, s, nums = now.get(int(l["item_id"]), (0, 0, 0, []))
                l["book"] = qn(q)
                l["books_only"] = qn(b)
                l["slips"] = qn(s)
                it = rows.get(l["item_id"])
                l["book_how"] = _how_now(it, q, s, nums, b) if it else "%s %s" % (qn(q), l.get("unit") or "")
            out["as_of"] = dt.datetime.now().strftime("%H:%M")
            try:                                             # v18w: main goods first on his screen
                from . import stockcount as SC
                if hasattr(SC, "is_main"):
                    out["lines"].sort(key=lambda l: (0 if l.get("again") else 1, 0 if SC.is_main(l.get("item"), db) else 1, str(l.get("item") or "")))
            except Exception:
                pass
        return out
    sheet_for_counter._v18p = True
    sheet_for_counter._v18s = True
    return sheet_for_counter


def _save_wrap(orig):
    def save_line(db, user, sid, b):
        if b.get("ok") and b.get("line_id"):
            s = db.execute("SELECT id, kind, godown_id, status FROM count_sheet WHERE id=?", (int(sid),)).fetchone()
            l = db.execute("SELECT item_id FROM count_line WHERE id=? AND sheet_id=?", (int(b["line_id"]), int(sid))).fetchone()
            if not s or not l:
                raise ErpError("Line not found")
            if s["kind"] != KIND:
                raise ErpError("OK is only on a stock confirm list: type the count")
            q, bk, sl, nums = godown_now(db, s["godown_id"], [l["item_id"]])[int(l["item_id"])]
            it = db.execute("SELECT id, name, unit, weight_kg FROM item WHERE id=?", (l["item_id"],)).fetchone()
            how_now = _how_now(it, q, sl, nums, bk)
            seen = b.get("seen")
            if seen not in (None, ""):
                try:
                    seen_m = int((Decimal(str(seen)) * 1000).to_integral_value())
                except Exception:
                    seen_m = None
                if seen_m is not None and seen_m != q:                 # a challan / bill came after the screen was shown
                    return {"ok": False, "changed": True, "line_id": int(b["line_id"]), "book": qn(q), "book_how": how_now,
                            "error": "The stock has just changed (a chalan / bill came in): now %s. Look again and press OK, or write what is there." % how_now}
            if q < 0:
                raise ErpError("The books are below zero for this item: type what is there")
            res = orig(db, user, sid, {"line_id": b["line_id"], "qty": str(Decimal(q) / 1000)})
            how = "OK - same as the books" + (" (challan shamil)" if sl else "")
            db.execute("UPDATE count_line SET how=? WHERE id=?", (how, int(b["line_id"])))
            db.commit()
            res["how"] = how
            return res
        if b.get("item_id") and not b.get("line_id"):                  # an item added while counting: not one already on another list
            s = db.execute("SELECT id, kind, godown_id FROM count_sheet WHERE id=?", (int(sid),)).fetchone()
            if s and s["kind"] == KIND:
                o = db.execute("SELECT s.number FROM count_line l JOIN count_sheet s ON s.id=l.sheet_id WHERE l.item_id=? AND s.godown_id=? "
                               "AND s.id<>? AND s.status IN ('open','submitted') LIMIT 1", (int(b["item_id"]), s["godown_id"], s["id"])).fetchone()
                if o:
                    raise ErpError("This item is in list %s: count it there (one item cannot be in two lists)" % o[0])
        return orig(db, user, sid, b)
    save_line._v18p = True
    save_line._v18s = True
    return save_line


# ---------------------------------------------------------------- 2. a part at a time
def split_done(db, s, user):
    """The counted lines of an open confirm list go for checking under a new number; the rest stay on this list.
    Returns (new number or None, done, left). All counted: the list itself is sent (no new number)."""
    from . import stockcount as SC
    done = db.execute("SELECT COUNT(*) FROM count_line WHERE sheet_id=? AND counted IS NOT NULL", (s["id"],)).fetchone()[0]
    left = db.execute("SELECT COUNT(*) FROM count_line WHERE sheet_id=? AND counted IS NULL", (s["id"],)).fetchone()[0]
    if not done:
        return None, 0, left
    now = SC._now()
    if not left:
        db.execute("UPDATE count_sheet SET status='submitted', submitted_by=?, submitted_at=? WHERE id=?", (user, now, s["id"]))
        audit(db, user, "count.submit", "%s (stock confirm, all %d items)" % (s["number"], done))
        return s["number"], done, 0
    num = SC._number(db)
    title = "%s - %s ka hissa (%d items)" % ((s["title"] or "Stock confirm"), s["number"], done)
    nid = db.execute("INSERT INTO count_sheet(number,cdate,godown_id,kind,status,assigned,title,created_by,created_at,submitted_by,submitted_at,note) "
                     "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                     (num, SC._today(), s["godown_id"], s["kind"] or KIND, "submitted", s["assigned"] or "", title, user, now, user, now,
                      "Part of %s sent for checking" % s["number"])).lastrowid
    db.execute("UPDATE count_line SET sheet_id=? WHERE sheet_id=? AND counted IS NOT NULL", (nid, s["id"]))
    audit(db, user, "count.submit", "%s: %d item(s) of %s sent for checking, %d left on %s" % (num, done, s["number"], left, s["number"]))
    return num, done, left


def split_all(db, user="ERP"):
    out = []
    for s in db.execute("SELECT * FROM count_sheet WHERE kind=? AND status='open' ORDER BY id", (KIND,)).fetchall():
        num, done, left = split_done(db, s, user)
        if num:
            out.append((num, done, left, s["number"]))
    db.commit()
    return out


def _submit_wrap(orig):
    def submit(db, user, sid):
        from . import stockcount as SC
        s = SC._sheet(db, sid)
        if s["kind"] == KIND and s["status"] == "open":
            if not SC._can_count(user, s, SC._perms(user)):
                raise ErpError("This count list is given to " + (s["assigned"] or "someone else"))
            num, done, left = split_done(db, s, user["username"])
            if not num:
                raise ErpError("No item has been OK'd / counted yet. Do some items, then send.")
            db.commit()
            return {"ok": True, "number": num, "done": done, "left": left, "split": bool(left), "list": s["number"]}
        return orig(db, user, sid)
    submit._v18s = True
    return submit


def prune(db):
    """Uncounted confirm lines whose item is on an open daily list (counted there) or is closed: taken off. An empty list is closed."""
    n = db.execute("DELETE FROM count_line WHERE counted IS NULL AND COALESCE(recount,0)=0 AND sheet_id IN "
                   "(SELECT id FROM count_sheet WHERE kind=? AND status='open') AND (item_id IN (SELECT l.item_id FROM count_line l "
                   "JOIN count_sheet d ON d.id=l.sheet_id WHERE d.kind='daily' AND d.status='open') OR item_id IN (SELECT id FROM item WHERE active=0))",
                   (KIND,)).rowcount
    for s in db.execute("SELECT id, number FROM count_sheet s WHERE kind=? AND status='open' AND NOT EXISTS "
                        "(SELECT 1 FROM count_line l WHERE l.sheet_id=s.id)", (KIND,)).fetchall():
        db.execute("UPDATE count_sheet SET status='cancelled', note=? WHERE id=?", ("All items confirmed", s["id"]))
    return n


def roll_daily(db, user="ERP"):
    """v18u (Manesh, 26-11-2026: "Roz taaza list ... ye krlo"): at the count hour, a daily list of an earlier day that was started
    but not sent: its counted items go for checking (a new number, the owner gets the bot's report) and the rest of it is closed,
    so tonight's list is made fresh with every main-goods item. A list counted in full but not sent is sent as it is."""
    from . import stockcount as SC
    day = SC._today()
    out = []
    for s in db.execute("SELECT * FROM count_sheet WHERE kind='daily' AND status='open' AND cdate<? ORDER BY id", (day,)).fetchall():
        num, done, left = split_done(db, s, user)
        if not num:
            continue                                     # nobody started it: v18k's replace_unstarted closes it
        if left:
            db.execute("UPDATE count_sheet SET status='cancelled', note=? WHERE id=?",
                       ("Incomplete: %d counted (in %s for checking), %d not counted. A new list was made today (%s)" % (done, num, left, day), s["id"]))
            audit(db, user, "count.roll", "%s: %d counted sent as %s, %d not counted closed; a fresh list is made" % (s["number"], done, num, left))
        out.append((s["number"], num, done, left))
    db.commit()
    return out


def _evening_wrap(orig):
    def make_evening(db, user="ERP"):
        try:
            got = roll_daily(db)
            if got:
                sys.stderr.write("v18u daily lists rolled: %r\n" % (got,))
        except Exception as e:
            db.rollback()
            sys.stderr.write("v18u daily roll failed: %r\n" % (e,))
        return orig(db, user)
    make_evening._v18u = True
    return make_evening


# ---------------------------------------------------------------- 3. the evening message
def verify_lines(db):
    from . import stockcount as SC
    who_all = SC.counters(db)
    out = {}
    for r in db.execute("SELECT s.id, s.number, s.assigned, s.title, g.name gname, (SELECT COUNT(*) FROM count_line l WHERE l.sheet_id=s.id AND l.counted IS NULL) lft "
                        "FROM count_sheet s LEFT JOIN godown g ON g.id=s.godown_id WHERE s.kind=? AND s.status='open' ORDER BY s.id", (KIND,)).fetchall():
        if not r["lft"]:
            continue
        txt = "- %s (%s): %d items" % (r["title"] or ("Stock confirm " + (r["gname"] or "Godown")), r["number"], r["lft"])
        for u in ([x for x in (r["assigned"] or "").split(",") if x] or who_all):
            out.setdefault(u, []).append(txt)
    return out


def send_evening(db, c=None, made=False):
    """v18k's evening message, with the stock confirm list."""
    from . import countpm as CP
    AB = CP.AB
    day = AB._today()
    if not made:
        try:
            CP.make_evening(db)
        except Exception as e:
            sys.stderr.write("v18k evening count list not made: %r\n" % (e,))
    try:
        split_all(db, "ERP")
        prune(db)
        db.commit()
    except Exception as e:
        db.rollback()
        sys.stderr.write("v18s confirm list split / prune failed: %r\n" % (e,))
    daily = CP.evening_lines(db, day)
    ver = verify_lines(db)
    n = 0
    for u in sorted(set(daily) | set(ver)):
        L = ["First enter today's sale / purchase / return chalans and bills, then count: the list shows the stock at that moment.", ""]
        if daily.get(u):
            L += daily[u] + ["  (main goods only: flour, maida, fine, suji, sugar, ghee, oil, rice, pulses)"]
        if ver.get(u):
            L += ver[u] + ["  Each item shows the stock in the books: if it is the same press OK, if it is less / more write what is really there and Save.",
                           "  The main goods (flour, maida, fine, suji, sugar, ghee, oil, rice, pulses) are at the top of the list: do them for sure, then as many of the rest as you can.",
                           "  Then press 'Done'. Whatever is left will come again in the next list."]
        L += ["", "My work > Stock count."]
        AB.send(db, u, "Stock count ka waqt (%s)" % AB._clock(), "\n".join(L), kind="task", go="mywork", c=c)
        n += 1
    return n


def j_verify_am(db, c):
    """08:00: the items confirmed last night and not sent go for checking (no message to the store in the morning)."""
    from . import countpm as CP
    AB = CP.AB
    day, now = AB._today(), AB._clock()
    if dt.date.today().weekday() == 5:
        return                                       # v18w: Saturday's list comes at 06:30 and he counts in the morning
    if now < SPLIT_AM or now >= SPLIT_AM_END or AB.kv(db, "verify_am") == day:
        return                                       # only in the morning: at night he may still be counting
    AB.kv_set(db, "verify_am", day)
    db.commit()
    got = split_all(db, "ERP")
    if got:
        sys.stderr.write("v18s confirm lists sent for checking: %r\n" % (got,))


# ---------------------------------------------------------------- 4. the difference to 3310, not profit
def diff_acct(db):
    a = str(setting(db, "count_diff_acct", DIFF_ACCT) or "").strip()
    if not a or a == "5800":
        return None
    if not db.execute("SELECT 1 FROM account WHERE code=?", (a,)).fetchone():
        return None
    return a


def _acct_post_wrap(orig):
    def post(db, user, vdate, vtype, narration, lines, *a, **k):
        to = getattr(_TL, "acct", None)
        if to and vtype == "SA":
            lines = [dict(l, account=to) if str(l.get("account")) == "5800" else l for l in lines]
            narration = (narration or "") + " (difference in %s, not in profit)" % to
        return orig(db, user, vdate, vtype, narration, lines, *a, **k)
    post._v18s = True
    return post


# ---------------------------------------------------------------- 5. items zero on both sides are closed
def _close_marks(db, s, rv):
    """Mark l['close'] on the lines of a confirm list whose item would be closed at Post."""
    if s["kind"] != KIND:
        return rv
    days = CLOSE_DAYS
    try:
        days = int(setting(db, "verify_close_days", CLOSE_DAYS) or CLOSE_DAYS)
    except Exception:
        pass
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    cand = [l for l in rv["lines"] if l.get("counted") == 0 and l.get("book") == 0 and not l.get("slips") and not l.get("wait_bill")
            and not l.get("waiting") and l.get("status") not in ("skipped",)]
    if not cand:
        return rv
    from . import stockcount as SC
    short = SC._open_short(db)
    try:
        from . import slipstock as SS
        open_sl = {iid for (iid, g) in SS.now_open(db).keys()}
    except Exception:
        open_sl = set()
    for l in cand:
        iid = int(l["item_id"])
        if iid in short or iid in open_sl:
            continue
        if db.execute("SELECT COALESCE(SUM(qty),0) FROM stock_move WHERE item_id=?", (iid,)).fetchone()[0] != 0:
            continue
        if db.execute("SELECT 1 FROM stock_move WHERE item_id=? AND doc_type NOT IN ('ADJ','OPEN') AND mdate>=? LIMIT 1", (iid, since)).fetchone():
            continue
        if db.execute("SELECT 1 FROM count_line x JOIN count_sheet y ON y.id=x.sheet_id WHERE x.item_id=? AND y.id<>? AND y.status IN ('open','submitted') LIMIT 1",
                      (iid, s["id"])).fetchone():
            continue
        if not db.execute("SELECT 1 FROM item WHERE id=? AND active=1", (iid,)).fetchone():
            continue
        l["close"] = True
    return rv


def _review_wrap(orig):
    def review(db, sid):
        rv = orig(db, sid)
        if rv.get("kind") == KIND and rv.get("status") in ("open", "submitted"):
            try:
                s = db.execute("SELECT id, kind FROM count_sheet WHERE id=?", (rv["id"],)).fetchone()
                _close_marks(db, s, rv)
            except Exception as e:
                sys.stderr.write("v18s close marks failed: %r\n" % (e,))
        return rv
    review._v18s = True
    review._v18l = getattr(orig, "_v18l", False)
    return review


def _post_wrap(orig):
    def post(db, user, sid, b):
        from . import stockcount as SC
        s = SC._sheet(db, sid)
        close = []
        if s["kind"] == KIND and s["status"] == "submitted":
            try:
                rv = SC.review(db, s["id"])
                skip = {int(x) for x in (b.get("skip") or [])}
                close = [(l["id"], int(l["item_id"]), l["item"]) for l in rv["lines"] if l.get("close") and l["id"] not in skip]
            except Exception as e:
                sys.stderr.write("v18s close list failed: %r\n" % (e,))
        _TL.acct = diff_acct(db)
        try:
            res = orig(db, user, sid, b)
        finally:
            _TL.acct = None
        if close:
            names = []
            for lid, iid, name in close:
                if db.execute("UPDATE item SET active=0 WHERE id=? AND active=1", (iid,)).rowcount:
                    db.execute("UPDATE count_line SET status='closed', note=? WHERE id=?", ("Item closed: books 0, counted 0", lid))
                    names.append(name)
            if names:
                audit(db, user["username"], "count.close_items", "%s: %d item(s) zero on both sides closed: %s" % (s["number"], len(names), "; ".join(names)[:900]))
            db.commit()
            res["closed"] = len(names)
            res["closed_items"] = names
        return res
    post._v18s = True
    return post


def reopen(db, user, item_id):
    it = db.execute("SELECT id, name, active FROM item WHERE id=?", (int(item_id),)).fetchone()
    if not it:
        raise ErpError("Item not found")
    if it["active"]:
        return {"ok": True, "already": True}
    db.execute("UPDATE item SET active=1 WHERE id=?", (it["id"],))
    db.execute("UPDATE count_line SET note=note || ' / active again' WHERE item_id=? AND status='closed'", (it["id"],))
    audit(db, user, "item.reopen", "%s opened again (closed at a stock confirm)" % it["name"])
    db.commit()
    return {"ok": True}


def api_reopen(ctx):
    b = ctx.get("body") or {}
    try:
        iid = int(b.get("item_id"))
    except (TypeError, ValueError):
        raise ErpError("Choose the item")
    return reopen(_G["g"]["DB"], ctx["user"]["username"], iid)


# ---------------------------------------------------------------- making a list (v18p)
def make_list(db, user, gid=1):
    from . import stockcount as SC
    from . import inventory as I
    g = I._godown(db, int(gid))
    td = SC._today()
    stock = SC._stock(db, g["id"])
    busy = {r[0] for r in db.execute("SELECT l.item_id FROM count_line l JOIN count_sheet s ON s.id=l.sheet_id WHERE s.godown_id=? "
                                     "AND s.status IN ('open','submitted')", (g["id"],))}
    done = {r[0] for r in db.execute("SELECT l.item_id FROM count_line l JOIN count_sheet s ON s.id=l.sheet_id WHERE s.godown_id=? "
                                     "AND l.counted IS NOT NULL AND substr(l.counted_at,1,10)=?", (g["id"], td))}
    ids = [i for i, q in stock.items() if q > 0 and i not in busy and i not in done]
    if not ids:
        raise ErpError("No items with stock left to confirm in %s" % g["name"])
    who = SC.counters(db)
    sid = SC.make_sheet(db, user, g["id"], KIND, [(i, "Confirm the book stock", 0, "") for i in ids], who, "Stock confirm " + g["name"], commit=False)
    num = db.execute("SELECT number FROM count_sheet WHERE id=?", (sid,)).fetchone()[0]
    audit(db, user, "count.verify", "%s: %d items with stock to confirm (%d on other open lists, %d counted today left out)" % (num, len(ids), len(busy), len(done)))
    db.commit()
    sent = 0
    AB = _G.get("AB")
    if AB is not None:
        body = ("%s - %s: %d items.\n\nEach item shows the stock in the books.\n- If the shelf / godown has the same, press OK.\n"
                "- If it is less or more, write what is really there and Save.\n\nMy work > Stock count. Do as many as you can today, then press 'Done'."
                % (num, g["name"], len(ids)))
        for u in who:
            try:
                AB.send(db, u, "Stock confirm list %s (%d items)" % (num, len(ids)), body, kind="task", go="mywork")
                sent += 1
            except Exception as e:
                sys.stderr.write("v18p verify message to %s failed: %r\n" % (u, e))
        db.commit()
    return {"ok": True, "id": sid, "number": num, "items": len(ids), "left_out_open_lists": len(busy), "left_out_counted_today": len(done),
            "assigned": who, "sent": sent}


def api_now(ctx):
    b = ctx.get("body") or {}
    return make_list(_G["g"]["DB"], ctx["user"]["username"], b.get("godown_id") or 1)


def _page_wrap(orig):
    def page(headers):
        out = orig(headers)
        if isinstance(out, bytes) and b"/ui/count.js" in out:
            out = re.sub(rb"/ui/count\.js\?v=[0-9A-Za-z.]+", b"/ui/count.js?v=18s", out, count=1)
        return out
    page._v18p = True
    for k, v in getattr(orig, "__dict__", {}).items():
        if k != "_v18p":
            try:
                setattr(page, k, v)
            except Exception:
                pass
    return page


def install(g, ab=None):
    if g.get("_v18p_verify"):
        return
    g["_v18p_verify"] = True
    _G["g"] = g
    if ab is not None:
        _G["AB"] = ab
    from . import stockcount as SC, jsguard as JG
    if not getattr(SC.sheet_for_counter, "_v18s", False):
        SC.sheet_for_counter = _counter_wrap(SC.sheet_for_counter)
    if not getattr(SC.save_line, "_v18s", False):
        SC.save_line = _save_wrap(SC.save_line)
    if not getattr(SC.submit, "_v18s", False):
        SC.submit = _submit_wrap(SC.submit)
    if not getattr(SC.review, "_v18s", False):
        SC.review = _review_wrap(SC.review)
    if not getattr(SC.post, "_v18s", False):
        SC.post = _post_wrap(SC.post)
    if not getattr(JG.page, "_v18p", False):
        JG.page = _page_wrap(JG.page)
    try:
        from . import acct as A
        if not getattr(A.post, "_v18s", False):
            A.post = _acct_post_wrap(A.post)
    except Exception as e:
        sys.stderr.write("v18s count difference account not set: %r\n" % (e,))
    try:
        from . import countpm as CP
        CP.send_evening = send_evening
        if not getattr(CP.make_evening, "_v18u", False):
            CP.make_evening = _evening_wrap(CP.make_evening)
        AB = CP.AB or ab
        if AB is not None and j_verify_am not in AB.JOBS:
            AB.JOBS = tuple(AB.JOBS) + (j_verify_am,)
    except Exception as e:
        sys.stderr.write("v18s evening confirm list not hooked: %r\n" % (e,))
    g["route"]("POST", r"/api/count/verify-now", "approve")(api_now)
    g["route"]("POST", r"/api/count/item-reopen", "approve")(api_reopen)
    try:                                                   # v18t: the bot keeps the owner posted on the count (countbot.py)
        from . import countbot
        countbot.install(g, CP.AB or ab)
    except Exception as e:
        sys.stderr.write("v18t count bot not loaded: %r\n" % (e,))
    try:                                                   # v18v: order now only for goods sold in the last 7 days (ordernow.py)
        from . import ordernow
        ordernow.install(g)
    except Exception as e:
        sys.stderr.write("v18v order now trim not loaded: %r\n" % (e,))
    try:                                                   # v18w: one list a day with the book stock, record only (dailyconf.py)
        from . import dailyconf
        dailyconf.install(g, ab)
    except Exception as e:
        sys.stderr.write("v18w daily confirm list not loaded: %r\n" % (e,))
    try:                                                   # v18x: the admin dashboard in headings (dashfold.py)
        from . import dashfold
        dashfold.install(g)
    except Exception as e:
        sys.stderr.write("v18x dashboard fold not loaded: %r\n" % (e,))
