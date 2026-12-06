"""v18f: the bad debts / no-recovery list, in the narrow phone layout (PDF + PNG pages).

Three lists, each biggest first, showing only party, rupees and days:
  1) OLD BAD DEBTS (the parties kept under the OLD BAD DEBTS head),
  2) NEW BAD DEBTS (under the NEW BAD DEBTS head),
  3) ordinary customers who owe us and have paid nothing since the ERP started (1 Nov 2026).
The owners get it every day at the shop's opening and closing time (Bot screen: Dukaan khulne / band hone ka time), and anyone with
the rights gets it on asking ("bad debts"). Manesh asked for this list on 14-11-2026, in the phone layout (no zoom needed).
v18g (15-11-2026): the recovery list (party, kul baqaya, due = the late part, din) is drawn the same narrow way, comes on asking
("recovery", "dues") and goes with the bad debts list at opening and closing. So does the suppliers' list (payments we have to make:
"we owe"), as its own list in the same layout.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import datetime as dt
import io
import json
import sys
import time

AB = None                        # auditbot (set by install)
AI = None                        # abotai (set by install)
SINCE = "2026-11-01"             # the first day of the ERP: "no payment since" counts from here
PW, PH = 270, 585                # page in points: phone shaped, so it opens full width with no zoom
SCALE = 4                        # PNG = 1080 x 2340 px


# ---------------------------------------------------------------- the numbers
def collect(db, u=None):
    """{'old': [...], 'new': [...], 'none': [...]} each row {name, bal, days}, biggest first."""
    from . import cfm_api as CA
    ag = CA.aging({"q": {"kind": ["customer"]}, "m": None, "user": u})
    lim = None
    if u:
        try:
            from . import mobile as M
            lim = M.limited(db, u)
        except Exception:
            lim = None
    got = {}
    js = {}
    for r in db.execute("SELECT jl.journal_id, jl.debit, jl.credit, a.code, a.party_id FROM journal_line jl JOIN journal j ON j.id=jl.journal_id "
                        "JOIN account a ON a.id=jl.account_id WHERE j.vtype IN ('RV','JV') AND j.vdate>=? AND " + AI._live(), (SINCE,)):
        js.setdefault(r["journal_id"], []).append(r)
    for ls in js.values():
        if not any(l["debit"] and not l["party_id"] and str(l["code"] or "")[:2] in ("11", "12") for l in ls):
            continue                                           # money did not come into cash / bank
        for l in ls:
            if l["party_id"] and (l["credit"] or 0) > (l["debit"] or 0):
                got[l["party_id"]] = got.get(l["party_id"], 0) + l["credit"] - l["debit"]
    out = {"old": [], "new": [], "none": []}
    for p in ag.get("parties") or []:
        if p.get("side") != "receivable" or (p.get("balance") or 0) <= 0.5:
            continue
        if lim is not None and p["party_id"] not in lim:
            continue
        head = (p.get("head") or "").upper()
        row = {"name": " ".join(str(p["name"]).upper().split()), "bal": int(round(p["balance"])),
               "days": max([b.get("days_late") or 0 for b in p.get("bills") or []] or [0])}
        if "BAD DEBT" in head and "OLD" in head:
            out["old"].append(row)
        elif "BAD DEBT" in head:
            out["new"].append(row)
        elif str(p.get("head_code") or "").startswith("13") and not got.get(p["party_id"]):
            out["none"].append(row)
    for k in out:
        out[k].sort(key=lambda r: -r["bal"])
    return out


def _n(v):
    return "{:,}".format(int(v))


def summary(d):
    t = [("Old bad debts", d["old"]), ("New bad debts", d["new"]), ("No payment came", d["none"])]
    L = ["%s (%d): *Rs %s*" % (a, len(b), _n(sum(r["bal"] for r in b))) for a, b in t]
    L.append("Total (%d): *Rs %s*" % (sum(len(b) for a, b in t), _n(sum(sum(r["bal"] for r in b) for a, b in t))))
    return L


# ---------------------------------------------------------------- the layout (drawn once, then as PDF and as PNG)
def layout(d, day):
    """pages: each a list of ('text', x, y, s, size, bold, align, gray, maxw) / ('box', x, y, w, h, gray) / ('line', x1, y1, x2, y2, w, gray)."""
    M = 10
    W = PW - 2 * M
    FS, RH = 9.2, 13.5
    xa, xd = PW - M - 31, PW - M - 3
    pages = []
    st = {"y": 0, "p": None}

    def T(*a):
        st["p"].append(("text",) + a)

    def new_page():
        st["p"] = []
        pages.append(st["p"])
        y = PH - 20
        T(PW / 2, y, _company_name(), 11, True, "c", 0, 0)
        y -= 12
        T(PW / 2, y, "Bad debts and recovery - %s" % day, 8.2, False, "c", 0.35, 0)
        st["y"] = y - 16

    def cols_head():
        y = st["y"]
        st["p"].append(("box", M, y - 4, W, 14, 0.86))
        T(M + 3, y, "Party", 8.6, True, "l", 0, 0)
        T(xa, y, "Rupay", 8.6, True, "r", 0, 0)
        T(xd, y, "Din", 8.6, True, "r", 0, 0)
        st["y"] = y - 15

    def section(title, items):
        if st["y"] < 90:
            new_page()
        y = st["y"] - 2
        st["p"].append(("box", M, y - 5, W, 16, 0.25))
        T(M + 4, y, title, 9.6, True, "l", 1.0, 0)
        st["y"] = y - 18
        cols_head()
        if not items:
            T(M + 3, st["y"], "None", FS, False, "l", 0.4, 0)
            st["y"] -= RH
        for i, r in enumerate(items):
            if st["y"] < 26:
                new_page()
                cols_head()
            y = st["y"]
            if i % 2:
                st["p"].append(("box", M, y - 3.5, W, RH, 0.95))
            T(M + 3, y, r["name"], FS, False, "l", 0, xa - 48 - (M + 3))
            T(xa, y, _n(r["bal"]), FS, True, "r", 0, 0)
            T(xd, y, str(r["days"]) if r["days"] else "-", FS, False, "r", 0, 0)
            st["y"] = y - RH
        y = st["y"]
        st["p"].append(("line", M, y + 9, PW - M, y + 9, 0.8, 0.3))
        T(M + 3, y - 1, "Total %d parties" % len(items), FS, True, "l", 0, 0)
        T(xa, y - 1, _n(sum(r["bal"] for r in items)), FS, True, "r", 0, 0)
        st["y"] = y - 22

    new_page()
    y = st["y"]
    rows = [("Old bad debts", d["old"]), ("New bad debts", d["new"]), ("No payment came", d["none"])]
    st["p"].append(("box", M, y - 4 - 14 * len(rows) - 2, W, 14 * len(rows) + 22, 0.94))
    T(M + 4, y, "Khulasa", 9.4, True, "l", 0, 0)
    y -= 14
    for t, b in rows:
        T(M + 4, y, "%s (%d)" % (t, len(b)), FS, False, "l", 0, 0)
        T(xd, y, "Rs " + _n(sum(r["bal"] for r in b)), FS, True, "r", 0, 0)
        y -= 14
    T(M + 4, y, "Total (%d)" % sum(len(b) for t, b in rows), FS, True, "l", 0, 0)
    T(xd, y, "Rs " + _n(sum(sum(r["bal"] for r in b) for t, b in rows)), FS + 0.4, True, "r", 0, 0)
    st["y"] = y - 14
    T(M, st["y"], "Days = how many days overdue (since the ERP started)", 7.2, False, "l", 0.4, 0)
    st["y"] -= 14
    section("1) OLD BAD DEBTS", d["old"])
    section("2) NEW BAD DEBTS", d["new"])
    section("3) Customers who never paid", d["none"])
    for i, p in enumerate(pages):
        p.append(("text", PW / 2, 8, "%d / %d" % (i + 1, len(pages)), 7, False, "c", 0, 0))
    return pages


def to_pdf(pages):
    P = AI.Pdf()
    P.W, P.H = PW, PH
    for ops in pages:
        P.page()
        for op in ops:
            if op[0] == "text":
                x, y, s, size, bold, al, gray, maxw = op[1:]
                P.text(x, y, AI._fit(s, maxw, size, bold) if maxw else s, size, bold, al, gray)
            elif op[0] == "box":
                P.box(*op[1:])
            elif op[0] == "line":
                P.line(*op[1:])
    return P.bytes()


def _font(px, bold):
    from PIL import ImageFont
    names = ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf") if bold else \
            ("DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "LiberationSans-Regular.ttf")
    for f in names:
        try:
            return ImageFont.truetype(f, px)
        except Exception:
            continue
    return None


def to_png(pages):
    """the same pages as PNG (1080 px wide); [] when the server cannot draw (no PIL / fonts)."""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return []
    fonts = {}
    out = []
    for ops in pages:
        im = Image.new("RGB", (PW * SCALE, PH * SCALE), (255, 255, 255))
        dr = ImageDraw.Draw(im)
        for op in ops:
            if op[0] == "box":
                x, y, w, h, g = op[1:]
                c = int(g * 255)
                dr.rectangle([x * SCALE, (PH - y - h) * SCALE, (x + w) * SCALE, (PH - y) * SCALE], fill=(c, c, c))
            elif op[0] == "line":
                x1, y1, x2, y2, w, g = op[1:]
                c = int(g * 255)
                dr.line([x1 * SCALE, (PH - y1) * SCALE, x2 * SCALE, (PH - y2) * SCALE], fill=(c, c, c), width=max(1, int(w * SCALE)))
            elif op[0] == "text":
                x, y, s, size, bold, al, gray, maxw = op[1:]
                px = int(round(size * SCALE * 0.94))             # DejaVu runs a little wider than Helvetica
                k = (px, bold)
                if k not in fonts:
                    fonts[k] = _font(px, bold)
                f = fonts[k]
                if f is None:
                    return []
                s = str(s)
                if maxw and f.getlength(s) > maxw * SCALE:
                    while s and f.getlength(s + "...") > maxw * SCALE:
                        s = s[:-1]
                    s += "..."
                c = int(gray * 255)
                dr.text((x * SCALE, (PH - y) * SCALE), s, fill=(c, c, c), font=f, anchor={"l": "ls", "r": "rs", "c": "ms"}[al])
        b = io.BytesIO()
        im.save(b, "PNG", optimize=True)
        out.append(b.getvalue())
    return out


def _loc(db, pages):
    """currency and date format of Settings > Region on every text of the pages"""
    try:
        from .i18n import localize
    except Exception:
        return pages
    return [[(it[:3] + (localize(db, it[3]),) + it[4:]) if it and it[0] == "text" and isinstance(it[3], str) else it for it in pg] for pg in pages]


def build(db, u=None):
    day = AB._now().strftime("%d-%m-%Y")
    d = collect(db, u)
    pages = _loc(db, layout(d, day))
    return {"day": day, "data": d, "pdf": to_pdf(pages), "pngs": to_png(pages), "summary": summary(d)}


# ---------------------------------------------------------------- v18g: the recovery list in the same phone layout
def _wrap(s, w, size, bold=False):
    """one or two lines that fit w (the second cut with ... if still too long)."""
    s = " ".join(str(s or "").split())
    if AI._tw(s, size, bold) <= w:
        return [s]
    ws, a = s.split(" "), ""
    while ws and AI._tw((a + " " + ws[0]).strip(), size, bold) <= w:
        a = (a + " " + ws.pop(0)).strip()
    if not a:                                             # one long word
        return [AI._fit(s, w, size, bold)]
    return [a, AI._fit(" ".join(ws), w, size, bold)] if ws else [a]


LBL = {"customer": {"head": "Recovery list", "late_head": "Late recovery", "kul": "Total balance", "base": "Recovery",
                    "s1": "1) Late / due parties", "note": ("Total = full balance, Due = the overdue part, Days = how many days the oldest", "late bill is overdue")},
       "vendor": {"head": "Payments due (suppliers)", "late_head": "Late payments (suppliers)", "kul": "Kul dena", "base": "Payments",
                  "s1": "1) Late / due suppliers", "note": ("Total = full amount we owe, Due = past its date, Days = how many days the", "oldest bill is overdue")}}


def rec_collect(db, u=None, only_late=False, got=None, kind="customer"):
    """{'late': [...], 'ok': [...]} each row {name, bal, due, days}; late biggest due first, the rest biggest first."""
    day, res = got or AI._recv_rows(db, u, kind, only_late)
    d = {"late": [], "ok": []}
    for x in res:
        row = {"name": " ".join(str(x["party"]).upper().split()), "bal": int(round(x["balance"])), "due": int(round(x["late"])), "days": x["days"] or 0}
        if row["bal"] <= 0:
            continue                                      # a few paisa left over
        if row["due"] <= 0:
            row["due"] = row["days"] = 0
        (d["late"] if row["due"] > 0 else d["ok"]).append(row)
    d["late"].sort(key=lambda r: (-r["due"], -r["bal"]))
    d["ok"].sort(key=lambda r: -r["bal"])
    return d


def rec_summary(d, only_late=False, kind="customer"):
    a, b = d["late"], d["ok"]
    L = []
    if not only_late:
        L.append("%s (%d parties): *Rs %s*" % (LBL[kind]["kul"], len(a) + len(b), _n(sum(r["bal"] for r in a + b))))
    L.append("Late / due (%d): *Rs %s*" % (len(a), _n(sum(r["due"] for r in a))))
    if not only_late:
        L.append("Not due yet (%d): Rs %s" % (len(b), _n(sum(r["bal"] for r in b))))
    return L


def rec_layout(d, day, only_late=False, kind="customer"):
    """the recovery (or suppliers') list: Party | Kul | Due | Din, two sections (late, not due yet)."""
    lb = LBL[kind]
    M = 10
    W = PW - 2 * M
    FS, RH, L2 = 9.0, 13.5, 10.5
    xd = PW - M - 3                      # din (right edge)
    xu = xd - 25                         # due
    xk = xu - 58                         # kul
    nw = xk - 44 - (M + 3)               # party name width

    def fs(v):                           # crores: a little smaller so the two money columns never touch
        return FS if len(v) < 10 else FS - 0.8
    pages = []
    st = {"y": 0, "p": None}

    def T(*a):
        st["p"].append(("text",) + a)

    def new_page():
        st["p"] = []
        pages.append(st["p"])
        y = PH - 20
        T(PW / 2, y, _company_name(), 11, True, "c", 0, 0)
        y -= 12
        T(PW / 2, y, (lb["late_head"] if only_late else lb["head"]) + " - %s" % day, 8.2, False, "c", 0.35, 0)
        st["y"] = y - 16

    def cols_head():
        y = st["y"]
        st["p"].append(("box", M, y - 4, W, 14, 0.86))
        T(M + 3, y, "Party", 8.4, True, "l", 0, 0)
        T(xk, y, "Kul", 8.4, True, "r", 0, 0)
        T(xu, y, "Due", 8.4, True, "r", 0, 0)
        T(xd, y, "Din", 8.4, True, "r", 0, 0)
        st["y"] = y - 15

    def section(title, items, late):
        if st["y"] < 90:
            new_page()
        y = st["y"] - 2
        st["p"].append(("box", M, y - 5, W, 16, 0.25))
        T(M + 4, y, title, 9.6, True, "l", 1.0, 0)
        st["y"] = y - 18
        cols_head()
        if not items:
            T(M + 3, st["y"], "None", FS, False, "l", 0.4, 0)
            st["y"] -= RH
        for i, r in enumerate(items):
            nm = _wrap(r["name"], nw, FS)
            h = RH + L2 * (len(nm) - 1)
            if st["y"] - h + RH < 26:
                new_page()
                cols_head()
            y = st["y"]
            if i % 2:
                st["p"].append(("box", M, y - 3.5 - (h - RH), W, h, 0.95))
            T(M + 3, y, nm[0], FS, False, "l", 0, nw)
            if len(nm) > 1:
                T(M + 3, y - L2, nm[1], FS, False, "l", 0, nw)
            k, du = _n(r["bal"]), (_n(r["due"]) if r["due"] else "-")
            T(xk, y, k, fs(k), not late, "r", 0, 0)
            T(xu, y, du, fs(du), late, "r", 0, 0)
            T(xd, y, str(r["days"]) if r["days"] else "-", FS, False, "r", 0, 0)
            st["y"] = y - h
        y = st["y"]
        st["p"].append(("line", M, y + 9, PW - M, y + 9, 0.8, 0.3))
        T(M + 3, y - 1, "Total %d parties" % len(items), FS, True, "l", 0, 0)
        T(xd, y - 1, "Kul  " + _n(sum(r["bal"] for r in items)), FS, True, "r", 0, 0)
        if late:
            y -= 12
            T(xd, y - 1, "Due  " + _n(sum(r["due"] for r in items)), FS, True, "r", 0, 0)
        st["y"] = y - 22

    new_page()
    y = st["y"]
    a, b = d["late"], d["ok"]
    rows = [("Late / due (%d)" % len(a), sum(r["due"] for r in a))]
    if not only_late:
        rows = [("%s (%d)" % (lb["kul"], len(a) + len(b)), sum(r["bal"] for r in a + b))] + rows + \
               [("Not due yet (%d)" % len(b), sum(r["bal"] for r in b))]
    st["p"].append(("box", M, y - 14 * len(rows) - 5, W, 14 * len(rows) + 17, 0.94))
    T(M + 4, y, "Khulasa", 9.4, True, "l", 0, 0)
    y -= 14
    for t, v in rows:
        T(M + 4, y, t, FS, False, "l", 0, 0)
        T(xd, y, "Rs " + _n(v), FS + 0.2, True, "r", 0, 0)
        y -= 14
    st["y"] = y
    T(M, st["y"], lb["note"][0], 6.9, False, "l", 0.4, W)
    st["y"] -= 9
    T(M, st["y"], lb["note"][1], 6.9, False, "l", 0.4, W)
    st["y"] -= 14
    section(lb["s1"], a, True)
    if not only_late:
        section("2) Not due yet", b, False)
    for i, p in enumerate(pages):
        p.append(("text", PW / 2, 8, "%d / %d" % (i + 1, len(pages)), 7, False, "c", 0, 0))
    return pages


def rec_build(db, u=None, only_late=False, got=None, kind="customer"):
    day = AB._now().strftime("%d-%m-%Y")
    d = rec_collect(db, u, only_late, got, kind)
    pages = _loc(db, rec_layout(d, day, only_late, kind))
    return {"day": day, "data": d, "pdf": to_pdf(pages), "pngs": to_png(pages), "summary": rec_summary(d, only_late, kind),
            "base": LBL[kind]["base"]}


# ---------------------------------------------------------------- on asking (app, WhatsApp, Telegram, AI)
def t_bad_debts(db, u, out):
    """tool: the bad debts / no-recovery list as a message + the phone PDF + PNG pages."""
    if not (AB.can(u, "reports") or AB.can(u, "recover")):
        raise AI.Denied("This is not in your login.")
    r = build(db, u)
    out.text("Bad debts and recovery (%s)" % r["day"], "\n".join(r["summary"]) + "\n\nThe full list is in the PDF / pictures.")
    stamp = r["day"]
    out.doc("Bad debts %s.pdf" % stamp, AI.doc_put(db, u, "baddebts.pdf", r["pdf"]))
    for i, png in enumerate(r["pngs"], 1):
        out.doc("Bad debts %s page %d.png" % (stamp, i), AI.doc_put(db, u, "baddebts.png", png))
    return {"old": len(r["data"]["old"]), "new": len(r["data"]["new"]), "no_payment": len(r["data"]["none"]),
            "note": "The bot is sending the list, PDF and pictures itself; do not repeat them."}


# ---------------------------------------------------------------- every day at opening and closing, to the owners
def _late(t, now, hours=3):
    """the slot time t ('HH:MM') was more than `hours` ago (the server was down): skip it today."""
    try:
        a = dt.datetime.strptime(AB._hm(t), "%H:%M")
        b = dt.datetime.strptime(now, "%H:%M")
        return (b - a).total_seconds() > hours * 3600
    except Exception:
        return False


def _push(db, c, u, title, lines, pdf, pngs, base, day):
    """one list to one owner: the app inbox (khulasa + PDF link), Telegram (the pages as photos, then the PDF), WhatsApp (the PDF)."""
    name = u["username"]
    now = time.time()
    pdf_name = "%s %s.pdf" % (base, day)
    pdf_url = AI.doc_url(AI.doc_put(db, u, pdf_name.replace(" ", "_").lower(), pdf), pdf_name)
    png_urls = [AI.doc_url(AI.doc_put(db, u, "%s.png" % base.replace(" ", "_").lower(), png), "%s %s page %d.png" % (base, day, i))
                for i, png in enumerate(pngs, 1)]
    AB.send(db, name, title, "\n".join(lines) + "\n\nPDF: " + pdf_url, kind="hourly", go="", c=c)
    if c.get("tg_on"):
        for (ch,) in db.execute("SELECT chat_id FROM abot_tg WHERE username=?", (name,)).fetchall():
            for k in range(0, len(png_urls), 10):                    # Telegram takes 10 photos in one album
                media = [{"type": "photo", "media": x} for x in png_urls[k:k + 10]]
                if k == 0:
                    media[0]["caption"] = title
                db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, body) VALUES(?,?,?,?,?,?,?)",
                           (now, name, "tg_api", "sendMediaGroup", "hourly", base, json.dumps({"chat_id": ch, "media": media})))
            db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, body, arg) VALUES(?,?,?,?,?,?,?,?)",
                       (now, name, "tg_doc", ch, "hourly", pdf_name, title, pdf_url))
    if c.get("wa_on"):
        for (ph,) in db.execute("SELECT phone FROM abot_wa WHERE username=?", (name,)).fetchall():
            db.execute("INSERT INTO abot_out(made, username, channel, target, kind, title, body, arg) VALUES(?,?,?,?,?,?,?,?)",
                       (now, name, "wa_doc", ph, "hourly", pdf_name, title, pdf_url))


def send_report(db, c, when):
    """bad debts list, then (v18g) the recovery list and the suppliers' list, to every owner who can be reached."""
    bd = rc = vd = mz = None
    part = "subah" if when == "open" else "raat"
    for u in AB.report_to(db, c):
        if not AB.reachable(db, u["username"], c):
            continue
        bd = bd or build(db)
        _push(db, c, u, "Bad debts and recovery - %s (%s)" % (part, bd["day"]), bd["summary"], bd["pdf"], bd["pngs"], "Bad debts", bd["day"])
        try:
            rc = rc or rec_build(db)
            _push(db, c, u, "Recovery list - %s (%s)" % (part, rc["day"]), rc["summary"], rc["pdf"], rc["pngs"], "Recovery", rc["day"])
        except Exception as e:
            sys.stderr.write("v18g recovery list failed: %r\n" % (e,))
        try:
            vd = vd or rec_build(db, kind="vendor")
            if vd["data"]["late"] or vd["data"]["ok"]:
                _push(db, c, u, "Payments due - %s (%s)" % (part, vd["day"]), vd["summary"], vd["pdf"], vd["pngs"], "Payments", vd["day"])
        except Exception as e:
            sys.stderr.write("v18g suppliers list failed: %r\n" % (e,))
        if when == "close":                                  # v18i: the day's mazdoori against the day's work
            try:
                from . import mazdoori as MZ
                mz = mz or MZ.report(db)
                AB.send(db, u["username"], "Mazdoori check - %s" % mz["to"][8:] + "-" + mz["to"][5:7], "\n".join(MZ.lines(mz)), kind="hourly", go="", c=c)
            except Exception as e:
                sys.stderr.write("v18i mazdoori check failed: %r\n" % (e,))


def j_baddebt(db, c):
    if c.get("bd_daily") is False:
        return
    now = AB._clock()
    day = AB._today()
    for when in ("open", "close"):
        key = "bd_" + when
        t = c.get(when)
        if not t or now < AB._hm(t) or AB.kv(db, key) == day:
            continue
        AB.kv_set(db, key, day)
        if _late(t, now):
            continue
        try:
            send_report(db, c, when)
        except Exception as e:
            sys.stderr.write("v18f bad debts report failed: %r\n" % (e,))


def install(g, ab, ai):
    global AB, AI
    AB, AI = ab, ai
    if j_baddebt not in AB.JOBS:
        AB.JOBS = tuple(AB.JOBS) + (j_baddebt,)


def _company_name():
    """The company name from Settings, in capitals, for report headings (Karvaan when none is set)."""
    try:
        from .db import setting as _s
        import sys as _sys
        _srv = _sys.modules.get("server") or _sys.modules.get("__main__")
        _db = getattr(_srv, "DB", None)
        return ((_s(_db, "company", "") if _db is not None else "") or "Karvaan").upper()
    except Exception:
        return "KARVAAN"
