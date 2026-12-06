"""v17pw2: a mill direct trip at a loss is posted only by the admin / owner (Manesh, 04-11-2026: "ye loss band karna hai
accountant ke user se, sirf admin kar sakta hai").
A trip is at a loss when a customer's rate is below the mill cost (purchase + freight per 50 kg: the trip's loss warnings) or the
trip's net profit is below zero. accountant (and every user who is not the owner / admin) can still make the trip and save it as a
draft, but posting it is refused, also when it would wait for approval: the admin opens the draft and posts it himself (or the
rate is put right). An approval of such a trip is done only by the owner / admin.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import functools
import threading

from .db import ErpError

_G = {}
_TL = threading.local()
FULL = {"owner", "admin"}
POST = "^/api/trips/(\\d+)/post$"
APPROVE = "^/api/approvals/(\\d+)/approve$"


def _full(user):
    return bool(user) and any(p in FULL for p in str(user.get("role") or "").split("+") if p)


def loss_of(db, tid):
    """The loss lines of a trip ([] = no loss), worked out the same way as the trip screen."""
    from . import trip as TP
    c = TP.compute(db, int(tid))
    out = list(c.get("loss_warnings") or [])
    np = c.get("net_profit")
    try:
        if np is not None and float(np) < 0 and not out:
            out.append("sale is below the mill purchase + fare")
    except (TypeError, ValueError):
        pass
    return out, c


def _post_wrap(fn):
    @functools.wraps(fn)
    def post(ctx):
        who = getattr(_TL, "approver", None) if ctx.get("approving") else ctx.get("user")
        if not _full(who):
            loss, c = loss_of(_G["g"]["DB"], ctx["m"].group(1))
            if loss:
                np = c.get("net_profit")
                raise ErpError("This trip is at a loss (%s%s). Only the admin can post a trip at a loss: correct the rate, or ask the admin "
                               "to post it (the trip is saved as a draft)." % (loss[0], "" if np is None else "; net profit Rs {:,.0f}".format(float(np))))
        return fn(ctx)
    post._v17pw2 = True
    return post


def _approve_wrap(fn):
    @functools.wraps(fn)
    def approve(ctx):
        old = getattr(_TL, "approver", None)
        _TL.approver = ctx.get("user")
        try:
            return fn(ctx)
        finally:
            _TL.approver = old
    approve._v17pw2 = True
    return approve


def install(g):
    if g.get("_v17pw2_triploss"):
        return
    g["_v17pw2_triploss"] = True
    _G["g"] = g
    R = g["ROUTES"]
    for i, rt in enumerate(R):
        if not (isinstance(rt, tuple) and rt[0] == "POST" and hasattr(rt[1], "pattern")) or getattr(rt[3], "_v17pw2", False):
            continue
        if rt[1].pattern == POST:
            R[i] = (rt[0], rt[1], rt[2], _post_wrap(rt[3])) + tuple(rt[4:])
        elif rt[1].pattern == APPROVE:
            R[i] = (rt[0], rt[1], rt[2], _approve_wrap(rt[3])) + tuple(rt[4:])
