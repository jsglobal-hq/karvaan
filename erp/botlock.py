"""v18y4: the bot's minute jobs no longer hold the database's write lock while they do long work.
Manesh, 03-12-2026: "ye website ki screen nhi arrhi" - the dashboard took 1.5 minutes, every screen was slow.

What was found on the live server (03-12-2026, 19:15 Pakistan time):
- A test that only asks for the write lock (and gives it back at once) found it taken 40 times out of 40 in 10 seconds, then
  60 out of 60 in 30 seconds while the database file did not change at all: one process held a save open for about 48 seconds.
- The bot's minute check (auditbot.tick, called by abot_pump.py about every 5 seconds) runs its jobs one after the other. The
  smart audit job (j_audit, every 10 minutes) first writes "audit_at" and only then runs the smart audit of the day (15 to 70
  seconds on the live server). From that first write until the job ends, the write lock stays with it: every bill, sale, slip
  and the shop server's sync waited (up to 10 seconds, then "database is locked"), and the screens waited on them.
  Other jobs (the morning / night brief, the hourly report) also write their "done" mark first and then do long work.

Now:
- A bot mark (abot_kv: audit_at, tick_at, morning, ...) written while no other save is open is saved at once, so the long work
  after it runs without the write lock.
- If a job then fails, the marks it wrote are put back as they were, so it runs again on the next minute check, as before.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import sys
import threading

_TL = threading.local()


def _kv_set_wrap(orig, kv):
    def kv_set(db, k, v):
        was = True
        try:
            was = bool(db.in_transaction)
        except Exception:
            pass
        J = getattr(_TL, "journal", None)
        if J is not None and k not in J:
            try:
                J[k] = kv(db, k)
            except Exception:
                J[k] = None
        orig(db, k, v)
        if not was:
            try:
                db.commit()                         # the mark alone: the long work after it does not hold the lock
            except Exception as e:
                sys.stderr.write("v18y4 bot mark %s not saved at once: %r\n" % (k, e))
    kv_set._v18y4 = True
    kv_set._orig = orig
    return kv_set


def _job_wrap(job, orig_kv_set):
    def run(db, c, *a, **k):
        old = getattr(_TL, "journal", None)
        _TL.journal = {}
        try:
            return job(db, c, *a, **k)
        except Exception:
            J = _TL.journal or {}
            try:
                db.rollback()
            except Exception:
                pass
            if J:
                try:                                # the job failed: its marks go back, so it runs again next time
                    for key, val in J.items():
                        orig_kv_set(db, key, val)
                    db.commit()
                except Exception as e:
                    try:
                        db.rollback()
                    except Exception:
                        pass
                    sys.stderr.write("v18y4 bot marks of %s not put back: %r\n" % (getattr(job, "__name__", "?"), e))
            raise
        finally:
            _TL.journal = old
    run.__name__ = getattr(job, "__name__", "job")
    run.__doc__ = getattr(job, "__doc__", None)
    run._v18y4 = True
    run._orig = job
    return run


def _tick_wrap(AB, orig_tick, orig_kv_set):
    def tick(db, *a, **k):
        js = tuple(AB.JOBS)
        if any(not getattr(j, "_v18y4", False) for j in js):
            AB.JOBS = tuple(j if getattr(j, "_v18y4", False) else _job_wrap(j, orig_kv_set) for j in js)
        return orig_tick(db, *a, **k)
    tick._v18y4 = True
    tick._orig = orig_tick
    return tick


def install(g=None):
    from . import auditbot as AB
    if getattr(AB.kv_set, "_v18y4", False):
        return
    orig_kv_set = AB.kv_set
    AB.kv_set = _kv_set_wrap(orig_kv_set, AB.kv)
    AB.tick = _tick_wrap(AB, AB.tick, orig_kv_set)
