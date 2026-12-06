"""v17pw4: a godown sale bill always says how the goods went (Manesh, 04-11-2026: "godown mein daldo"), so the vehicle's
delivery fare (kiraya) is never missed.
- Sale invoice (godown): the delivery vehicle must be chosen. Our vehicle -> its delivery fare is posted as before (freight
  expense, or the customer when he pays it, and the vehicle's account). "Customer khud le gaya (apni gaadi)" (or the vehicle
  party PARTY KI APNI GAADI) -> no fare, and the bill says so in its narration. No choice -> the bill is not saved.
- Delivery fare: an item that has no delivery fare of its own and no weight no longer stops the bill once a vehicle is chosen;
  the fare is put on the items that have one, and the bill answer lists the items without a fare (to set in Vehicle fares).
  The fare to the shop (purchase, GRN) works as before.
- Counter (POS) bills and mill trips are not touched.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import functools
import sys
import threading
import traceback

from .db import ErpError

_G = {}
_TL = threading.local()
OWN_NAME = "PARTY KI APNI GAADI"
OWN_NOTE = "Customer ki apni gaadi (kiraya nahi)"
NEED = ("Delivery vehicle chunein: hamari gaadi, ya 'Customer khud le gaya (apni gaadi)'. Is ke baghair godown ka bill save nahi hota, "
        "taake gaadi ka kiraya na chhoote.")


def _own_id(db):
    r = db.execute("SELECT id FROM party WHERE kind='transporter' AND lower(name)=lower(?)", (OWN_NAME,)).fetchone()
    return r[0] if r else None


def _inv_wrap(fn):
    @functools.wraps(fn)
    def invoices(ctx):
        b = ctx.get("body")
        if isinstance(b, dict) and str(b.get("type") or "").upper() == "SI" and not b.get("chalan_ids") and not ctx.get("approving"):
            vid = b.get("vehicle_id")
            own = bool(b.get("own_vehicle")) or str(vid or "").lower() == "own"
            if not own and vid not in (None, ""):
                try:
                    own = int(vid) == _own_id(_G["g"]["DB"])
                except (TypeError, ValueError):
                    raise ErpError("Delivery vehicle theek se chunein")
            if own:
                b.pop("vehicle_id", None)
                b["own_vehicle"] = True
                n = str(b.get("narration") or "").strip()
                if OWN_NOTE not in n:
                    b["narration"] = (n + " | " if n else "") + OWN_NOTE
            elif vid in (None, ""):
                raise ErpError(NEED)
        _TL.missing = []
        res = fn(ctx)
        miss = getattr(_TL, "missing", None)
        if miss and isinstance(res, dict):
            res = dict(res, fare_missing=miss, fare_note="In items ka delivery kiraya set nahi (Transport > Vehicle fares): " + ", ".join(miss))
        _TL.missing = []
        return res
    invoices._v17pw4 = True
    return invoices


def _fare_check_wrap(orig):
    def fare_check(db, vehicle_id, d, lines):
        if d != "out":
            return orig(db, vehicle_id, d, lines)
        try:
            return orig(db, vehicle_id, d, lines)
        except ErpError as e:
            t = str(e)
            if not t.startswith("No delivery fare"):
                raise
            try:                                         # the items without a fare: listed, not a stop
                part = t.split(": ", 1)[1].rsplit(". Set it in", 1)[0]
                _TL.missing = [x.strip() for x in part.split(", ") if x.strip()]
            except Exception:
                _TL.missing = []
            return 0
    fare_check._v17pw4 = True
    return fare_check


def install(g):
    if g.get("_v17pw4_delivery"):
        return
    g["_v17pw4_delivery"] = True
    _G["g"] = g
    try:
        from . import ext11 as X
        if not getattr(X.fare_check, "_v17pw4", False):
            X.fare_check = _fare_check_wrap(X.fare_check)
    except Exception:
        sys.stderr.write("v17pw4 fare check: " + traceback.format_exc())
    R = g["ROUTES"]
    for i, rt in enumerate(R):
        if (isinstance(rt, tuple) and rt[0] == "POST" and hasattr(rt[1], "pattern") and rt[1].pattern == "^/api/invoices$"
                and not getattr(rt[3], "_v17pw4", False)):
            R[i] = (rt[0], rt[1], rt[2], _inv_wrap(rt[3])) + tuple(rt[4:])
