"""v18y: the oil munshi ID - a role that does only the loose oil godown work.
Manesh, 29-11-2026: "jo khule tel pe munshi hai uske liye user bnana hai ... han srf oil ka bnao baki ka nahi" and then
"meer ka kam filling ka hai oil utrwana dena stock pura krke dena uska kam hai".
- New role "Oil munshi" (oil), user meer. He makes no bills: he writes the godown slip (godown.py) for the oil that went out
  (sale), came in (purchase, unloading) or came back (return), the empty tins / gallons given / taken back (tin / gallon entry),
  and sees the oil stock and the tins with each party. The office makes the bills from his slips, as for the store keeper.
- Menu (scope.py job): Godown entry (slips), Oil stock, Tins / gallons with parties, Tin / gallon entry, My entries.
  He opens on the godown entry. The server answers only these (scope.py rules); he sees only his own slips.
- Every slip of this ID may have only the oil items and the empty tins / gallons of Stock > Oil setup (the oil_item list:
  Olein, Canola, POD, Sarso, empty kanastar, plastic gallons). Any other item is refused with its name. The item lists he
  reads (items, stock) show only these items.
- His tin / gallon entries wait for approval like any other ID without the approval right.
- My work of this ID makes only its light parts (tasks, approvals, returned entries, his count list), not the shop-wide lists.
v18y3, Manesh 29-11-2026, asked whether Meer should count the tanks every day like the store keeper: "han wo bhi dalna hai usne
khali dabon ka stock bhi dalna hai".
- Every evening, with the store keeper's list (the count hour, Friday's on Saturday morning: CP.make_evening), the oil munshi gets
  his own list "Roz ki ginti Tel / khali dabbe": every active item of Stock > Oil setup (the oil first, then the empty tins /
  gallons) in the oil godown, with the book stock beside it (the same list kind as the store keeper's). He types what he finds.
- These items come off the store keeper's open lists of that godown (only the lines not counted yet): one person counts them.
- Record only, as the store keeper's count (dailyconf): nothing is posted to the stock. The counted part of an older list stays as
  the record; the uncounted part closes when the next day's list comes.
- He may open / fill / send only his own lists (stockcount: the assigned user); recount, post and cancel stay with the approvers.
- POST /api/oil/count-now (approvers): today's oil list at once (the first day).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import sys

from .db import ErpError

_G = {}
ROLE = "oil"
TEXT = ("Oil munshi: sirf khula tel (Olein, Canola, POD, Sarso) aur khali kanastar / gallon ka godown ka kaam - tel aaya / gaya / "
        "wapas aaya (godown slip), tin / gallon entry, oil stock, roz tel aur khali dabbon ki ginti")
NOT_OIL = "Oil munshi ki ID se sirf tel aur khali kanastar / gallon ki entry ho sakti hai. Ye item tel ka nahi:"
LIGHT = {"w_tasks", "w_approvals", "w_pwreq", "w_rejected", "w_waiting", "w_count"}      # My work parts for this ID
SLIP_GET = [r"/api/gslip", r"/api/gslip/\d+", r"/api/gslip/meta", r"/api/gslip/count", r"/print/gslip/\d+"]
SLIP_POST = [r"/api/gslip", r"/api/gslip/party"]
COUNT_GET = [r"/api/count/sheets", r"/api/count/sheet/\d+", r"/print/count/\d+"]
COUNT_POST = [r"/api/count/sheet/\d+/line", r"/api/count/sheet/\d+/submit"]
OIL_TITLE = "Roz ki ginti Tel / khali dabbe"


def _db():
    return _G["DB"]


def oil_ids(db=None):
    try:
        return {int(r[0]) for r in (db or _db()).execute("SELECT item_id FROM oil_item")}
    except Exception:
        return set()


def oil_only(role):
    ps = [p for p in str(role or "").split("+") if p]
    return bool(ps) and all(p == ROLE for p in ps)


def _user_oil_only(db, username):
    try:
        r = db.execute("SELECT role FROM user WHERE username=?", (str(username or ""),)).fetchone()
    except Exception:
        return False
    return bool(r) and oil_only(r[0])


def _oil_js(js):
    return bool(js) and all(isinstance(j, dict) and j.get("oil_only") for j in js)


def _label(db, iid):
    try:
        r = db.execute("SELECT name, brand FROM item WHERE id=?", (iid,)).fetchone()
    except Exception:
        r = None
    if not r:
        return str(iid)
    return " ".join(x for x in (r[0], r[1]) if x)


def check_lines(lines, pos=False, skip_empty=False):
    """Every line must be an oil item or an empty tin / gallon (by item id, or by barcode at the counter)."""
    db = _db()
    ids = oil_ids(db)
    bad = []
    for l in lines or []:
        if not isinstance(l, dict):
            continue
        iid = l.get("item_id")
        if iid in (None, "", 0, "0") and pos and l.get("barcode"):
            try:
                from . import ext12 as X12
                iid = X12.C._item_by(db, l.get("barcode"), None)["id"]
            except Exception:
                iid = None
        if skip_empty and iid in (None, "", 0, "0"):
            continue                                     # an empty row of the slip: the slip itself skips it
        try:
            iid = int(iid)
        except (TypeError, ValueError):
            bad.append(str(l.get("barcode") or l.get("item_id") or "?"))
            continue
        if iid not in ids:
            bad.append(_label(db, iid))
    if bad:
        raise ErpError(NOT_OIL + " " + ", ".join(bad[:5]) + (" ..." if len(bad) > 5 else ""))


def _precheck_wrap(orig):
    def precheck(js, method, path, ctx):
        orig(js, method, path, ctx)
        if method == "POST" and _oil_js(js):
            b = ctx.get("body") or {}
            if path == "/api/invoices":
                check_lines(b.get("lines"))
            elif path == "/api/pos2/sale":
                check_lines(b.get("lines"), pos=True)
    precheck._v18y = True
    return precheck


def _shape_wrap(orig):
    def shape(js, method, path, ctx, res):
        res = orig(js, method, path, ctx, res)
        if method != "GET" or not _oil_js(js):
            return res
        ids = oil_ids()

        def ok(r, *keys):
            if not isinstance(r, dict):
                return True
            for k in keys:
                if r.get(k) is not None:
                    try:
                        return int(r[k]) in ids
                    except (TypeError, ValueError):
                        return False
            return False
        if path == "/api/items" and isinstance(res, list):
            return [r for r in res if ok(r, "id")]
        if path == "/api/counter/search" and isinstance(res, list):
            return [r for r in res if ok(r, "item_id", "id")]
        if path == "/api/items/by-code" and isinstance(res, dict) and (res.get("id") is not None or res.get("item_id") is not None):
            if not ok(res, "id", "item_id"):
                raise ErpError(NOT_OIL + " " + str(res.get("name") or res.get("label") or res.get("item") or ""))
            return res
        if path == "/api/stock" and isinstance(res, dict) and isinstance(res.get("rows"), list):
            res = dict(res)
            res["rows"] = [r for r in res["rows"] if ok(r, "item_id", "id")]
            return res
        return res
    shape._v18y = True
    return shape


def _slip_create_wrap(orig):
    """godown.create(db, username, body): the oil munshi's slip may have only oil / tin items."""
    def create(db, user, b, *a, **k):
        if _user_oil_only(db, user):
            check_lines((b or {}).get("lines") if isinstance(b, dict) else None, skip_empty=True)
        return orig(db, user, b, *a, **k)
    create._v18y = True
    return create


def _slip_update_wrap(orig):
    def update(db, user, sid, b, *a, **k):
        if _user_oil_only(db, user):
            check_lines((b or {}).get("lines") if isinstance(b, dict) else None, skip_empty=True)
        return orig(db, user, sid, b, *a, **k)
    update._v18y = True
    return update


def _tins_wrap(fn):
    """POST /api/oil/tins needed the 'post' right (bills); the oil munshi has no bills, but the tin / gallon entry is his work."""
    def w(ctx):
        from . import auth
        u = ctx.get("user")
        if not (auth.can(u, "post") or (isinstance(u, dict) and oil_only(u.get("role")))):
            raise ErpError("You do not have permission for this")
        return fn(ctx)
    for a in dir(fn):
        if a.startswith("_v1"):
            try:
                setattr(w, a, getattr(fn, a))
            except Exception:
                pass
    w.__name__ = getattr(fn, "__name__", "route")
    w._v18y = True
    return w


def _compute_wrap(orig):
    """My work of the oil munshi: only the light parts (the shop-wide lists are not his work and cost the server time)."""
    def compute(db, user):
        if not oil_only((user or {}).get("role") if isinstance(user, dict) else None):
            return orig(db, user)
        from . import mywork as MW
        P = MW._perms(user)
        items = []
        for fn in list(MW.SOURCES):
            if getattr(fn, "__name__", "") not in LIGHT:
                continue
            try:
                r = fn(db, user, P)
            except Exception as e:
                sys.stderr.write("v18y %s failed: %r\n" % (getattr(fn, "__name__", "?"), e))
                continue
            for it in (r if isinstance(r, list) else [r]):
                if it and it.get("n"):
                    items.append(it)
        items.sort(key=lambda it: (it["soft"], MW.AREAS.index(it["area"]) if it["area"] in MW.AREAS else 99))
        return items
    for k, v in getattr(orig, "__dict__", {}).items():
        try:
            setattr(compute, k, v)
        except Exception:
            pass
    compute._v18y = True
    return compute


# ---------------------------------------------------------------- v18y3: his daily count of the oil and the empty tins / gallons
def oil_counters(db):
    """The active users whose every role is the oil munshi."""
    try:
        return sorted(r[0] for r in db.execute("SELECT username, role FROM user WHERE active=1") if oil_only(r[1]))
    except Exception:
        return []


def _oil_items(db):
    """[(item_id, kind)] of the active items of Stock > Oil setup: the oil first, then the tins / gallons, by name."""
    rows = db.execute("SELECT o.item_id, COALESCE(o.kind,''), i.name FROM oil_item o JOIN item i ON i.id=o.item_id WHERE i.active=1").fetchall()
    rows = sorted(rows, key=lambda r: (0 if str(r[1]).lower() == "oil" else 1, str(r[2] or "")))
    return [(int(r[0]), str(r[1] or "").lower()) for r in rows]


def _oil_godown(db):
    """The godown of the daily lists (dailyconf), where the oil stock is kept (Main Store)."""
    try:
        from . import dailyconf as DC
        gs = DC._godowns(db)
        if gs:
            return int(gs[0])
    except Exception:
        pass
    return 1


def is_oil_list(s):
    try:
        return str(s["title"] or "").startswith(OIL_TITLE)
    except Exception:
        return False


def take_off_others(db, gid, ids):
    """The oil / tin items are the oil munshi's count: their lines not counted yet come off the other open lists of the godown."""
    ids = [int(i) for i in ids]
    if not ids:
        return 0
    return db.execute("DELETE FROM count_line WHERE counted IS NULL AND COALESCE(recount,0)=0 AND item_id IN (%s) AND sheet_id IN "
                      "(SELECT id FROM count_sheet WHERE status='open' AND kind IN ('daily','verify') AND godown_id=? "
                      "AND COALESCE(title,'') NOT LIKE ?)" % ",".join("?" * len(ids)), ids + [gid, OIL_TITLE + "%"]).rowcount


def make_oil_list(db, user="ERP"):
    """Today's oil list for the oil munshi (once a day). Returns {"number", "made", "items", "removed", "rolled"} or None."""
    from . import stockcount as SC
    from .db import audit
    who = oil_counters(db)
    items = _oil_items(db)
    if not who or not items:
        return None
    gid = _oil_godown(db)
    day = SC._today()
    removed = take_off_others(db, gid, [i for i, k in items])
    have, rolled = None, []
    for s in db.execute("SELECT * FROM count_sheet WHERE status='open' AND kind='verify' AND godown_id=? ORDER BY id", (gid,)).fetchall():
        if not is_oil_list(s):
            continue
        if (s["cdate"] or "") >= day:
            have = s["number"]
            continue
        from . import verify as V                       # an older oil list: the counted part stays as the record, the rest closes
        num, done, left = V.split_done(db, s, user)
        if left:
            db.execute("UPDATE count_sheet SET status='cancelled', note=? WHERE id=?",
                       ("Roz ki nayi tel list (%s) aa gayi: %d gine%s, %d nahi gine" % (day, done, (" (" + num + " mein record)") if num else "", left),
                        s["id"]))
        rolled.append((s["number"], num, done, left))
    if have:
        db.commit()
        return {"number": have, "made": False, "items": 0, "removed": removed, "rolled": rolled}
    busy = {r[0] for r in db.execute("SELECT l.item_id FROM count_line l JOIN count_sheet s ON s.id=l.sheet_id WHERE s.godown_id=? AND s.status='open'",
                                     (gid,))}
    lines = [(i, "Tel (roz)" if k == "oil" else "Khali kanastar / gallon (roz)", 0, "") for i, k in items if i not in busy]
    if not lines:
        db.commit()
        return {"number": None, "made": False, "items": 0, "removed": removed, "rolled": rolled}
    sid = SC.make_sheet(db, user, gid, "verify", lines, who, OIL_TITLE, commit=False)
    num = db.execute("SELECT number FROM count_sheet WHERE id=?", (sid,)).fetchone()[0]
    audit(db, user, "count.oil_daily", "%s for %s: %d oil / tin items with the book stock (record only); %d line(s) taken off the other "
          "lists; earlier oil lists: %r" % (num, ",".join(who), len(lines), removed, rolled))
    db.commit()
    return {"number": num, "made": True, "items": len(lines), "removed": removed, "rolled": rolled}


def _evening_wrap(orig):
    """The store keeper's evening list (CP.make_evening, every layer), then the oil munshi's."""
    def make_evening(db, user="ERP"):
        r = orig(db, user)
        try:
            got = make_oil_list(db, user)
            if got and got.get("made"):
                sys.stderr.write("v18y3 oil count list %s: %d items, %d taken off the store list\n" % (got["number"], got["items"], got["removed"]))
        except Exception as e:
            try:
                db.rollback()
            except Exception:
                pass
            sys.stderr.write("v18y3 oil count list not made: %r\n" % (e,))
        return r
    for k, v in getattr(orig, "__dict__", {}).items():
        try:
            setattr(make_evening, k, v)
        except Exception:
            pass
    make_evening._v18y3 = True
    return make_evening


def api_count_now(ctx):
    got = make_oil_list(_db(), (ctx.get("user") or {}).get("username") or "ERP")
    if not got:
        raise ErpError("Oil munshi ki koi active ID ya Stock > Oil setup mein koi item nahi")
    return dict(got, ok=True)


def install(g):
    if g.get("_v18y_oilonly"):
        return
    g["_v18y_oilonly"] = True
    _G["DB"] = g["DB"]
    from . import auth
    auth.ROLES[ROLE] = {"view", "grn", "stock"}          # grn: godown slips (godown.py); stock: his count list (scope: only the paths below)
    auth.ROLE_TEXT[ROLE] = TEXT
    o = auth.ROLE_ORDER
    if ROLE not in o:
        o.insert(o.index("store") + 1 if "store" in o else len(o), ROLE)
    from . import scope as SC
    m = SC._m
    SC.JOBS[ROLE] = {
        "home": "godown",
        "menu": [m("stk", "godown", "", 1), m("stk", "count"), m("stk", "oilstock"), m("stk", "tins"), m("stk", "tinentry", "", 1),
                 m("sup", "myentries")],
        "perms": [],
        "get": SC.ITEMS + SLIP_GET + COUNT_GET + [r"/api/oil/stock", r"/api/oil/tins", r"/api/oil/tin-entries", r"/api/fares",
                                                  r"/api/fares/trip", r"/api/ratings", r"/api/ratings/\d+"],
        "post": SLIP_POST + COUNT_POST + [r"/api/oil/tins"],
        "parties": ["customer", "supplier"], "accounts": "none", "inv": [], "find": [],
        "oil_only": True,
    }
    if not getattr(SC.precheck, "_v18y", False):
        SC.precheck = _precheck_wrap(SC.precheck)
    if not getattr(SC.shape, "_v18y", False):
        SC.shape = _shape_wrap(SC.shape)
    try:
        from . import godown as GD
        if not getattr(GD.create, "_v18y", False):
            GD.create = _slip_create_wrap(GD.create)
        if not getattr(GD.update, "_v18y", False):
            GD.update = _slip_update_wrap(GD.update)
    except Exception as e:
        sys.stderr.write("v18y godown slip check not added: %r\n" % (e,))
    R = g.get("ROUTES") or []
    for i, rt in enumerate(R):
        if isinstance(rt, tuple) and rt[0] == "POST" and hasattr(rt[1], "pattern") and rt[1].pattern == "^/api/oil/tins$" \
                and not getattr(rt[3], "_v18y", False):
            R[i] = (rt[0], rt[1], "any", _tins_wrap(rt[3])) + tuple(rt[4:])
    from . import mywork as MW
    if not getattr(MW.compute, "_v18y", False):
        MW.compute = _compute_wrap(MW.compute)
    try:                                                 # v18y3: his daily count list, after the store keeper's
        from . import countpm as CP
        if not getattr(CP.make_evening, "_v18y3", False):
            CP.make_evening = _evening_wrap(CP.make_evening)
    except Exception as e:
        sys.stderr.write("v18y3 oil count list not hooked: %r\n" % (e,))
    if callable(g.get("route")) and not g.get("_v18y3_route"):
        g["_v18y3_route"] = True
        g["route"]("POST", r"/api/oil/count-now", "approve")(api_count_now)
