"""v12c: code protection for the Karvaan.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). This software and its code may not be copied, shared or reused.

- A visitor who is not logged in gets only the small login page (static/login.html). The ERP screens (static/app.html)
  and their script files (/ui/*.js, /ui/*.css) are sent only to a logged-in user. /ui/login.js stays open: the login
  page needs it.
- Scripts are sent without comments and indentation (a light minify done here on the server). The source files on the
  server stay exactly as they are, so they can still be edited normally.
- If anything here fails, the ERP falls back to sending the files as before, so a mistake can never lock anyone out."""
import hashlib
import os
import re
import sys
from http.cookies import SimpleCookie

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))        # the erp folder (has static/)
STATIC = os.path.join(HERE, "static")
OPEN_UI = {"/ui/login.js"}                                                   # needed by the login page
NOTICE = "/* Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). Copying or reuse of this software is not allowed. */\n"
_G = {}
_CACHE = {}

_IDENT = re.compile(r"[A-Za-z0-9_$\u0080-\uffff]+")
_KEYWORDS = {"return", "typeof", "instanceof", "in", "of", "new", "delete", "void", "throw", "case", "do", "else", "yield", "await"}
_REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^}")
_TIGHT = set("{}()[];,:=<>!&|?*%^~")            # a space next to one of these can go


def _template_end(s, i):
    """Index just after the template literal that starts at s[i] == '`' (handles ${ ... } with nested strings)."""
    n, j = len(s), i + 1
    while j < n:
        c = s[j]
        if c == "\\":
            j += 2; continue
        if c == "`":
            return j + 1
        if c == "$" and j + 1 < n and s[j + 1] == "{":
            depth, j = 1, j + 2
            while j < n and depth:
                c = s[j]
                if c in "'\"":
                    q, j = c, j + 1
                    while j < n and s[j] != q:
                        j += 2 if s[j] == "\\" else 1
                elif c == "`":
                    j = _template_end(s, j) - 1
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                j += 1
            continue
        j += 1
    return n


def strip_js(src):
    """Remove comments and indentation from JavaScript. Strings, regular expressions and template literals are copied
    exactly; line breaks between statements are kept, so automatic semicolons work the same."""
    out, i, n = [], 0, len(src)
    pend = ""        # whitespace waiting: "", " " or "\n"
    prev = ""        # last character written (not whitespace)
    word = ""        # last identifier or keyword written, "" if the last token was something else

    def put(tok, is_word=False):
        nonlocal pend, prev, word
        if pend and out:
            if pend == "\n":
                out.append("\n")
            elif not (prev in _TIGHT or tok[0] in _TIGHT):
                out.append(" ")
        pend = ""
        out.append(tok); prev = tok[-1]; word = tok if is_word else ""

    while i < n:
        c = src[i]
        if c == "\n" or c == "\u2028" or c == "\u2029":
            pend = "\n"; i += 1; continue
        if c in " \t\r\f\v\u00a0\ufeff":
            if pend != "\n": pend = " "
            i += 1; continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            j = src.find("\n", i); i = n if j < 0 else j; continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            j = src.find("*/", i + 2); j = n if j < 0 else j + 2
            if "\n" in src[i:j]: pend = "\n"
            elif pend != "\n": pend = " "
            i = j; continue
        if c in "'\"":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            put(src[i:j + 1]); i = j + 1; continue
        if c == "`":
            j = _template_end(src, i); put(src[i:j]); i = j; continue
        if c == "/" and (prev == "" or prev in _REGEX_AFTER or word in _KEYWORDS):
            j, cls = i + 1, False                          # a regular expression: copy it as it is
            while j < n and src[j] != "\n":
                ch = src[j]
                if ch == "\\": j += 2; continue
                if ch == "[": cls = True
                elif ch == "]": cls = False
                elif ch == "/" and not cls: break
                j += 1
            j += 1
            m = _IDENT.match(src, j)
            if m: j = m.end()                               # flags
            put(src[i:j]); i = j; continue
        m = _IDENT.match(src, i)
        if m:
            put(m.group(0), True); i = m.end(); continue
        put(c); i += 1
    return "".join(out)


def _html_min(text):
    """app.html: shrink the inline <script> blocks (not the ones with src=)."""
    def one(m):
        return m.group(1) + NOTICE + strip_js(m.group(2)) + m.group(3)
    return re.sub(r"(<script>)(.*?)(</script>)", one, text, flags=re.S)


def _cached(key, data, fn):
    h = hashlib.md5(data).hexdigest()
    hit = _CACHE.get(key)
    if hit and hit[0] == h:
        return hit[1]
    try:
        out = fn(data.decode("utf-8")).encode("utf-8")
    except Exception:
        sys.stderr.write("v12c minify failed for %s, sent as it is\n" % key); out = data
    _CACHE[key] = (h, out)
    return out


def _user(headers):
    try:
        ck = SimpleCookie(headers.get("Cookie") or "")
        tok = ck["sid"].value if "sid" in ck else None
        if not tok: return None
        with _G["LOCK"]:
            return _G["auth"].user_from_token(_G["DB"], tok)
    except Exception:
        return None


def page(headers):
    """The page for '/': the ERP for a logged-in user, the login page for everyone else."""
    app = os.path.join(STATIC, "app.html"); login = os.path.join(STATIC, "login.html")
    if _user(headers) or not os.path.isfile(login):
        with open(app, "rb") as f:
            return _cached("app.html", f.read(), _html_min)
    with open(login, "rb") as f:
        return f.read()


def ui_open(path, headers):
    return path in OPEN_UI or bool(_user(headers))


def ui_body(path, body):
    if path.endswith(".js"):
        return _cached(path, body, lambda t: NOTICE + strip_js(t))
    return body


def install(g):
    _G.update({"DB": g["DB"], "LOCK": g["LOCK"], "auth": g["auth"]})
