"""v18h: a cashier may sell a little below cost (Manesh, 15-11-2026: "counter wale larke ka loss mein sale kholdo" - har item,
cost se 2% tak neeche).

setting 'cashier_loss_pct' = JSON {"<username>": <percent>, ...}; with no setting, DEFAULT below. For that user's own requests the
counter's lowest price (counters.Book.floor = purchase cost + transport, or an owner's loss_ok price) comes down by that percent,
everywhere the counter checks it: the counter rate of an item, a rate the cashier types, the bill discount, and the lowest rate
the counter screen is given. Nobody else changes, and the real cost (Book.floor._orig) stays as it is, so the owner's loss
screen, the profit report (loss lines) and the audit still see these sales as below cost.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import json
import re
import sys
import threading
from decimal import Decimal, ROUND_CEILING

DEFAULT = {}   # username -> % a counter user may sell below cost (set in settings)
# v18l: per-user below-cost allowance can be limited to some items.
# a user listed here gets the allowance only on the items whose name matches (for example only the atta family); everyone else, every item.
ATTA_RE = r"\b(ATTA|AATA|MAIDA|FINE|SUJI|SOOJI|CHOKAR|BRAN)\b"
SCOPE = {}
MAX_PCT = 10                     # a typing mistake in the setting can never open more than this
_T = threading.local()


def pct_map(db):
    try:
        r = db.execute("SELECT v FROM setting WHERE k='cashier_loss_pct'").fetchone()
        m = json.loads(r[0]) if r and r[0] else DEFAULT
    except Exception:
        m = DEFAULT
    out = {}
    for k, v in (m or {}).items():
        try:
            p = float(v)
        except (TypeError, ValueError):
            continue
        if p > 0:
            out[str(k).strip().lower()] = min(p, MAX_PCT)
    return out


def current_pct(db):
    """the percent for the user of this request (0 for everyone else, and outside a request)."""
    name = getattr(_T, "user", None)
    if not name:
        return 0
    return pct_map(db).get(name.lower(), 0)


def in_scope(it):
    """v18l: is this item inside the request user's allowance (a user with no scope: every item)."""
    rx = SCOPE.get(str(getattr(_T, "user", "") or "").lower())
    if not rx:
        return True
    try:
        nm = ("%s %s" % (it["name"] or "", it["brand"] or "")).upper()
    except Exception:
        return False
    return bool(re.search(rx, nm))


def _who_wrap(orig):
    def user_from_token(db, tok):
        u = orig(db, tok)
        _T.user = (u or {}).get("username")
        return u
    user_from_token._v18h = True
    return user_from_token


def _floor_wrap(orig):
    real = getattr(orig, "_orig", orig)

    def floor(self, it, transport=None):
        f = orig(self, it, transport)
        try:
            p = getattr(self, "_v18h_p", None)            # one look per request (a Book lives for one request)
            if p is None:
                p = self._v18h_p = current_pct(self.db)
            if p and f > 0 and in_scope(it):
                return int((Decimal(f) * (Decimal(100) - Decimal(str(p))) / 100).to_integral_value(rounding=ROUND_CEILING))
        except Exception as e:
            sys.stderr.write("v18h cashier loss floor failed: %r\n" % (e,))
        return f
    floor._v18h = True
    floor._orig = real                       # the real purchase + transport cost, as before
    return floor


def install():
    from . import auth
    from . import counters as C
    if not getattr(auth.user_from_token, "_v18h", False):
        auth.user_from_token = _who_wrap(auth.user_from_token)
    if not getattr(C.Book.floor, "_v18h", False):
        C.Book.floor = _floor_wrap(C.Book.floor)
    try:                                         # v18l: the owner / admin may set counter rates (cut, full rate) below cost
        from . import rateloss, auditbot as AB
        g = AB._G.get("g")
        if g:
            rateloss.install(g)
    except Exception as e:
        sys.stderr.write("v18l rate loss not loaded: %r\n" % (e,))
