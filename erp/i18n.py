"""Languages: sends the translation layer (static/i18n.js) and the word lists (static/i18n/<code>.json).
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

English is the base language of every screen. A word list maps the English text to another language;
words that are not in the list stay in English. Both files are open before log in (the log in page uses them)."""
import os
import re

from .db import ErpError

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(HERE, "static", "i18n")
CODE = re.compile(r"^[a-z]{2,3}$")


def languages():
    if not os.path.isdir(DIR):
        return []
    return sorted(f[:-5] for f in os.listdir(DIR) if f.endswith(".json") and CODE.match(f[:-5]))


def ui_file(ctx):
    ctx["ctype"] = "application/javascript; charset=utf-8"
    with open(os.path.join(HERE, "static", "i18n.js"), "rb") as f:
        return f.read()


def word_list(ctx):
    code = ctx["m"].group(1)
    if code not in languages():
        raise ErpError("No word list for language " + code)
    ctx["ctype"] = "application/json; charset=utf-8"
    with open(os.path.join(DIR, code + ".json"), "rb") as f:
        return f.read()


def install(g):
    if g.get("_i18n_routes"):
        return
    g["_i18n_routes"] = True
    g["route"]("GET", "/ui/(i18n\\.js)")(ui_file)
    g["route"]("GET", "/ui/i18n/([a-z]{2,3})\\.json")(word_list)
