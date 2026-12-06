"""v15g: the whole ERP works in Pakistan time (Asia/Karachi, UTC+5) on every computer.

Every module takes "now" and "today" from Python's local time (datetime.now(), date.today()), and the times SQLite
saves itself (CURRENT_TIMESTAMP, UTC) are shown in local time. So the program's local time must be Pakistan time.

Up to v15f the server set TZ=Asia/Karachi. Linux (the online site) understands that name. The Windows C runtime does
not: it read "Asia/Karachi" as UTC, so on the Windows shop server every time made in Python came out 5 hours behind
(stock audit scans, bill / voucher times, "today" between 12 midnight and 5 am, ...). Windows needs the POSIX form
"PKT-5" (= 5 hours ahead of UTC, no daylight saving), and the C runtime must be told to read TZ again.

Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import os
import sys
import time

PK_OFFSET = 5 * 3600            # Pakistan: UTC+5, no daylight saving
WIN_TZ = "PKT-5"                # the same zone in the form the Windows C runtime reads
STATE = {"offset": None, "how": "", "ok": None}


def offset_now():
    """Seconds this program's local time is ahead of UTC right now."""
    t = time.time()
    loc = dt.datetime.fromtimestamp(t)
    utc = dt.datetime.fromtimestamp(t, dt.timezone.utc).replace(tzinfo=None)
    return int(round((loc - utc).total_seconds() / 60.0)) * 60


def _crt_tzset():
    """Windows: make the C runtime (ucrtbase, the one Python uses) read TZ again. Python has no time.tzset there."""
    try:
        import ctypes
        ctypes.cdll.ucrtbase._tzset()
        return True
    except Exception:
        return False


def setup():
    """Call once when the program starts. Returns True when the program now runs on Pakistan time."""
    want = (os.environ.get("ERP_TZ") or "Asia/Karachi").strip()
    pk = want in ("Asia/Karachi", WIN_TZ)
    if os.name == "nt":
        os.environ["TZ"] = WIN_TZ if (pk or "/" in want) else want
        _crt_tzset()
        how = "TZ=" + os.environ["TZ"]
        if pk and offset_now() != PK_OFFSET:             # last try: no TZ at all = the zone set in Windows itself
            os.environ.pop("TZ", None)
            _crt_tzset()
            how = "Windows time zone"
    else:
        os.environ["TZ"] = want
        try:
            time.tzset()
        except AttributeError:
            pass
        how = "TZ=" + want
    off = offset_now()
    STATE.update(offset=off, how=how, ok=(off == PK_OFFSET) if pk else True)
    if not STATE["ok"]:
        sys.stderr.write("\n WARNING: the ERP could not set Pakistan time. Times are UTC%+.1f, not UTC+5.\n"
                         " Set this computer's time zone to (UTC+05:00) Islamabad, Karachi and start the ERP again.\n\n"
                         % (off / 3600.0))
    return STATE["ok"]


def describe():
    """One line for the server window: the time the ERP uses now."""
    off = STATE["offset"] if STATE["offset"] is not None else offset_now()
    return "%s  (UTC%+d%s)" % (dt.datetime.now().strftime("%d-%m-%Y %I:%M %p"), off // 3600,
                               ", Pakistan time" if off == PK_OFFSET else "  WRONG - should be UTC+5")
