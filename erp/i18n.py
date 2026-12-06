"""Languages and region: sends the translation layer (static/i18n.js), the word lists (static/i18n/<code>.json),
the Settings card for the region (static/region.js) and /api/locale (currency, date format, time zone, default language).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

English is the base language of every screen. A word list maps the English text to another language;
words that are not in the list stay in English. The translation layer, the word lists and /api/locale are open
before log in (the log in page uses them).

Region settings (Settings > Region): currency (shown in place of "Rs"), date format, time zone (Linux / Mac servers;
the ERP_TZ environment variable wins when set) and the default language for users who have not picked one."""
import os
import re
import time

from .db import ErpError, setting

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(HERE, "static", "i18n")
CODE = re.compile(r"^[a-z]{2,3}$")
DATE_FORMATS = ("DD-MM-YYYY", "DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD")
_G = {}


def languages():
    if not os.path.isdir(DIR):
        return []
    return sorted(f[:-5] for f in os.listdir(DIR) if f.endswith(".json") and CODE.match(f[:-5]))


def ui_file(ctx):
    ctx["ctype"] = "application/javascript; charset=utf-8"
    with open(os.path.join(HERE, "static", ctx["m"].group(1)), "rb") as f:
        return f.read()


def word_list(ctx):
    code = ctx["m"].group(1)
    if code not in languages():
        raise ErpError("No word list for language " + code)
    ctx["ctype"] = "application/json; charset=utf-8"
    with open(os.path.join(DIR, code + ".json"), "rb") as f:
        return f.read()


def tz_minutes():
    """Minutes the ERP's local time is ahead of UTC right now."""
    t = time.time()
    return int(round((time.mktime(time.localtime(t)) - time.mktime(time.gmtime(t))) / 60.0))


def locale(db):
    fmt = setting(db, "date_format", "DD-MM-YYYY")
    return {"currency": (setting(db, "currency", "Rs") or "Rs").strip()[:6],
            "date_format": fmt if fmt in DATE_FORMATS else "DD-MM-YYYY",
            "timezone": os.environ.get("ERP_TZ") or setting(db, "timezone", "") or "",
            "tz_min": tz_minutes(),
            "lang": setting(db, "default_lang", "en") or "en",
            "vocabulary": setting(db, "vocabulary", "international") or "international",
            "languages": ["en"] + languages()}


_RS = re.compile(r"\bRs\.?(?![A-Za-z])( ?)(-?)(\d)?")
_DMY = re.compile(r"\b(\d{2})-(\d{2})-(\d{4})\b")


def localize(db, s):
    """The server-side twin of region() in static/i18n.js, for what leaves the screens (WhatsApp, Telegram, phone
    notifications, the bot's PDFs): 'Rs 1,200' becomes '$1,200' and '06-12-2026' the date format of Settings > Region."""
    if not s or not isinstance(s, str):
        return s
    cur = (setting(db, "currency", "Rs") or "Rs").strip()[:6]
    df = setting(db, "date_format", "DD-MM-YYYY")
    if cur != "Rs" and "Rs" in s:
        def money(m):
            sp, neg, d = m.group(1), m.group(2), m.group(3)
            if not d:
                return cur + sp + neg
            return neg + cur + (" " if cur[:1].isalpha() else "") + d
        s = _RS.sub(money, s)
    if df in DATE_FORMATS and df != "DD-MM-YYYY":
        s = _DMY.sub(lambda m: df.replace("DD", m.group(1)).replace("MM", m.group(2)).replace("YYYY", m.group(3)), s)
    return s


PDF_CODES = {"€": "EUR", "₹": "INR", "৳": "BDT", "₺": "TRY", "₦": "NGN", "₱": "PHP"}     # the PDF fonts are Latin-1


def loc(s):
    """localize() with the ERP's own database, for the PDF writers (which are not given one)."""
    db = _G.get("DB")
    try:
        s = localize(db, s) if db is not None else s
        for k, v in PDF_CODES.items():
            if k in s:
                s = s.replace(k, v + " ")
        return s
    except Exception:
        return s


def api_locale(ctx):
    return locale(_G["DB"])


def api_region(ctx):
    db = _G["DB"]
    return {"trade_menus": setting(db, "trade_menus", "0") or "0", "bill_urdu": setting(db, "bill_urdu", "0") or "0",
            "modules": setting(db, "modules", MODULES_DEFAULT)}


MODULES_DEFAULT = "fuel,dist,stores,cst"                  # industry editions shown in the menu (Settings > Region > Business type)


def apply_timezone(db):
    """Use the time zone from Settings when ERP_TZ is not set (Linux / Mac; Windows keeps the computer's own zone)."""
    tz = (setting(db, "timezone", "") or "").strip()
    if not tz or os.environ.get("ERP_TZ") or os.name == "nt" or not hasattr(time, "tzset"):
        return False
    os.environ["TZ"] = tz
    time.tzset()
    return True


def install(g):
    if g.get("_i18n_routes"):
        return
    g["_i18n_routes"] = True
    _G["DB"] = g["DB"]
    try:
        apply_timezone(g["DB"])
    except Exception:
        pass
    g["route"]("GET", "/ui/(i18n\\.js|region\\.js)")(ui_file)
    g["route"]("GET", "/ui/i18n/([a-z]{2,3})\\.json")(word_list)
    g["route"]("GET", "/api/locale")(api_locale)
    g["route"]("GET", "/api/region", "any")(api_region)
