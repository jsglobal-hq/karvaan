"""v12u: main search - find a bill, chalan, order, voucher or contract by its number (the screens, parties and items are found on the
user's own screen, from what is already loaded). Read only.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import re

_G = {}
NUM = re.compile(r"^\s*([A-Za-z]{1,4})?\s*[-/ ]?\s*0*(\d{1,9})\s*$")
INV = {"SI": "Sale invoice", "PI": "Purchase invoice", "SR": "Sale return", "PR": "Purchase return"}
SKIP_VT = ("SI", "SR", "PI", "PR", "DC", "VOID", "GRN", "TRP")


def _num(col):
    return "CAST(SUBSTR(%s, INSTR(%s, '-') + 1) AS INTEGER)" % (col, col)


def find(db, q, limit=15):
    m = NUM.match(q or "")
    if not m:
        return []
    pre, n = (m.group(1) or "").upper(), int(m.group(2))
    out = []

    def add(rows):
        for r in rows:
            if len(out) < limit:
                out.append(r)

    def where(col):
        return ("%s=?" % _num(col) + (" AND %s LIKE ?" % col if pre else ""), [n] + ([pre + "-%"] if pre else []))
    w, a = where("i.number")
    add([{"kind": "invoice", "id": r["id"], "number": r["number"], "title": INV.get(r["doc_type"], r["doc_type"]), "party": r["pn"] or "", "date": r["doc_date"],
          "amount": round((r["total"] or 0) / 100, 2), "status": r["status"], "pos": r["kind_note"] in ("POS", "POSR")}
         for r in db.execute("SELECT i.id, i.number, i.doc_type, i.doc_date, i.total, i.status, i.kind_note, p.name pn FROM invoice i LEFT JOIN party p ON p.id=i.party_id "
                             "WHERE " + w + " ORDER BY i.id DESC LIMIT 8", a)])
    w, a = where("c.number")
    add([{"kind": "chalan", "id": r["id"], "number": r["number"], "title": "Delivery chalan", "party": r["pn"] or "", "date": r["cdate"], "status": r["status"]}
         for r in db.execute("SELECT c.id, c.number, c.cdate, c.status, p.name pn FROM chalan c LEFT JOIN party p ON p.id=c.party_id WHERE " + w + " ORDER BY c.id DESC LIMIT 5", a)])
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sorder'").fetchone():
        w, a = where("o.number")
        add([{"kind": "order", "id": r["id"], "number": r["number"], "title": "Sale order", "party": r["pn"] or "", "date": r["odate"], "status": r["status"]}
             for r in db.execute("SELECT o.id, o.number, o.odate, o.status, p.name pn FROM sorder o LEFT JOIN party p ON p.id=o.party_id WHERE " + w + " ORDER BY o.id DESC LIMIT 5", a)])
    w, a = where("j.vno")
    add([{"kind": "voucher", "id": r["id"], "number": r["vno"], "title": "Voucher", "party": (r["narration"] or "")[:60], "date": r["vdate"], "status": "void" if r["voided"] else ""}
         for r in db.execute("SELECT j.id, j.vno, j.vdate, j.narration, j.voided FROM journal j WHERE " + w + " AND j.vtype NOT IN (%s) ORDER BY j.id DESC LIMIT 5"
                             % ",".join("?" * len(SKIP_VT)), a + list(SKIP_VT))])
    w, a = where("t.number")
    add([{"kind": "contract", "id": r["id"], "number": r["number"], "title": "Purchase contract" if r["ctype"] == "PC" else "Sale contract", "party": r["pn"] or "",
          "date": r["cdate"], "status": r["status"]}
         for r in db.execute("SELECT t.id, t.number, t.ctype, t.cdate, t.status, p.name pn FROM contract t LEFT JOIN party p ON p.id=t.party_id WHERE " + w + " ORDER BY t.id DESC LIMIT 4", a)])
    return out


def api_find(ctx):
    v = (ctx.get("q") or {}).get("q")
    q = (v[0] if isinstance(v, list) else v) or ""
    return find(_G["DB"], q[:40])


def install(g):
    if g.get("_v12u_find"):
        return
    _G["DB"] = g["DB"]
    from .counters import ui_file
    g["route"]("GET", "/ui/(search\\.js)")(ui_file)
    g["route"]("GET", "/api/find", "view")(api_find)
    g["_v12u_find"] = True
