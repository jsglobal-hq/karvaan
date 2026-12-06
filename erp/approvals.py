"""Supervision: entries made by users who cannot approve wait here as Pending.
The manager or owner approves them (then they are posted exactly as entered, under the maker's name) or rejects them.
Nothing waiting here touches the books or the stock."""
import datetime as dt, hashlib, json
from .db import ErpError, rs, to_paisa, audit, setting, local_ts, seq_no


def required(db):
    return setting(db, "approval_required", "1") == "1"


def _num(db):
    return seq_no(db, "pending", "number", "P", 6)


def fingerprint(method, path, query, body):
    b = {k: v for k, v in (body or {}).items() if k not in ("at",)}
    return hashlib.sha256((method + path + (query or "") + json.dumps(b, sort_keys=True, default=str)).encode()).hexdigest()[:24]


def _party_name(db, pid):
    try:
        r = db.execute("SELECT name FROM party WHERE id=?", (int(pid),)).fetchone()
        return r[0] if r else ""
    except (TypeError, ValueError):
        return ""


def _item_name(db, iid):
    try:
        r = db.execute("SELECT name, brand, weight_kg, unit FROM item WHERE id=?", (int(iid),)).fetchone()
    except (TypeError, ValueError):
        return "?"
    if not r: return "?"
    return (f"{r['name']} {r['brand']}".strip() + (f" {r['weight_kg']} kg" if r["weight_kg"] else ""))


# ---------------------------------------------------------------- v17qc: the accounts of a cash book entry / voucher / void
# (Manesh, 05-11-2026: "cash book ki debit entries ki details show nahi ho rahi approval section main"). A cash book entry
# against an account (expense, staff, bank, loan...) showed only "Cash book: cash out: date | narration": now the list says
# which account is debited and which credited, e.g. "Dr ARSALAN SHAH STAFF (Staff Salary Accounts) / Cr Cash in Hand (Cash Book)".

def _acc_row(db, aid=None, code=None, party_id=None):
    try:
        if party_id not in (None, ""):
            r = db.execute("SELECT name, kind FROM party WHERE id=?", (int(party_id),)).fetchone()
            return ("%s (%s)" % (r["name"], r["kind"] or "party")) if r else "party #%s" % party_id
        if aid not in (None, ""):
            r = db.execute("SELECT a.name, a.code, a.party_id, g.name gname, p.name pname, p.kind FROM account a LEFT JOIN account g ON g.id=a.parent_id "
                           "LEFT JOIN party p ON p.id=a.party_id WHERE a.id=?", (int(aid),)).fetchone()
        elif code not in (None, ""):
            r = db.execute("SELECT a.name, a.code, a.party_id, g.name gname, p.name pname, p.kind FROM account a LEFT JOIN account g ON g.id=a.parent_id "
                           "LEFT JOIN party p ON p.id=a.party_id WHERE a.code=?", (str(code),)).fetchone()
        else:
            return "?"
    except (TypeError, ValueError):
        return "?"
    if not r:
        return "account %s" % (aid if aid not in (None, "") else code)
    if r["pname"]:
        return "%s (%s)" % (r["pname"], r["kind"] or "party")
    return "%s (%s)" % (r["name"], r["gname"]) if r["gname"] else r["name"]


def _jlines(db, body, label="", path=""):
    """[(Dr/Cr, account text, paisa)] as the entry will post (or, for a void, the lines it takes out)."""
    body = body or {}
    label, path = str(label or ""), str(path or "")
    try:
        if path.startswith("/api/journal/") and path.endswith("/void"):
            jid = int(path.split("/")[3])
            return [("Dr" if l["debit"] else "Cr", _acc_row(db, aid=l["account_id"]), l["debit"] or l["credit"])
                    for l in db.execute("SELECT account_id, debit, credit FROM journal_line WHERE journal_id=? ORDER BY id", (jid,))]
    except Exception:
        return []
    amt = to_paisa(body.get("amount") or 0)
    cash = body.get("cash_account")
    if body.get("direction") in ("in", "out") and cash not in (None, ""):               # cash book
        other = _acc_row(db, party_id=body["party_id"]) if body.get("party_id") not in (None, "") else _acc_row(db, aid=body.get("account_id"))
        cash = _acc_row(db, code=cash)
        return [("Dr", cash, amt), ("Cr", other, amt)] if body["direction"] == "in" else [("Dr", other, amt), ("Cr", cash, amt)]
    if cash not in (None, "") and amt:                                                   # receipt / payment / expense voucher
        cash = _acc_row(db, code=cash)
        if body.get("expense_account") not in (None, ""):
            return [("Dr", _acc_row(db, code=body["expense_account"]), amt), ("Cr", cash, amt)]
        if body.get("party_id") not in (None, ""):
            other = _acc_row(db, party_id=body["party_id"])
            if label.startswith("Receipt") or path.endswith("/receipt"):
                return [("Dr", cash, amt), ("Cr", other, amt)]
            if label.startswith("Payment") or path.endswith("/payment"):
                return [("Dr", other, amt), ("Cr", cash, amt)]
        return []
    lines = body.get("lines") or []
    if not (lines and isinstance(lines, list) and isinstance(lines[0], dict)) or lines[0].get("item_id"):
        return []
    out = []
    for l in lines:                                                                      # journal voucher
        if not isinstance(l, dict):
            continue
        d, c = to_paisa(l.get("debit") or 0), to_paisa(l.get("credit") or 0)
        if not d and not c:
            continue
        if l.get("party_id") not in (None, ""):
            a = _acc_row(db, party_id=l["party_id"])
        elif l.get("account_id") not in (None, ""):
            a = _acc_row(db, aid=l["account_id"])
        else:
            a = _acc_row(db, code=l.get("account"))
        out.append(("Dr" if d else "Cr", a, d or c))
    return out


def _void_info(db, path):
    """The date and narration of the voucher a void takes out."""
    try:
        j = db.execute("SELECT vdate, narration FROM journal WHERE id=?", (int(str(path).split("/")[3]),)).fetchone()
        return " | ".join(x for x in (str(j["vdate"] or ""), str(j["narration"] or "").strip()) if x) if j else ""
    except Exception:
        return ""


def accounts_text(db, body, label="", path="", most=6):
    """'Dr X / Cr Y' for a two-line entry; with amounts when there are more lines."""
    ls = _jlines(db, body, label, path)
    if not ls:
        return ""
    if len(ls) == 2 and ls[0][2] == ls[1][2]:
        return " / ".join("%s %s" % (s, a) for s, a, p in sorted(ls, key=lambda x: x[0] != "Dr"))
    dr = [x for x in ls if x[0] == "Dr"] + [x for x in ls if x[0] != "Dr"]
    t = "; ".join("%s %s %s" % (s, a, format(rs(p), ",.2f")) for s, a, p in dr[:most])
    return t + ("; and %d more lines (see Details)" % (len(dr) - most) if len(dr) > most else "")


def _with_accounts(db, r, d):
    """The list line of an entry that was saved before v17qc: put its accounts in front."""
    try:
        s = d.get("summary") or ""
        lab = r["label"] or ""
        if s[len(lab) + 2:].startswith(("Dr ", "Cr ")):              # saved by v17qc: has them already
            return d
        body = json.loads(r["body"] or "{}")
        acc = accounts_text(db, body, lab, r["path"] or "")
        if not acc:
            return d
        rest = s[len(lab) + 2:] if s.startswith(lab + ": ") else ("" if s == lab else s)
        if not rest and (r["path"] or "").endswith("/void"):
            rest = _void_info(db, r["path"])
        if body.get("direction") in ("in", "out") and body.get("party_id") not in (None, ""):
            pn = _party_name(db, body["party_id"])
            if pn and rest.startswith(pn + " | "):
                rest = rest[len(pn) + 3:]
            elif pn and rest == pn:
                rest = ""
        d["summary"] = lab + ": " + acc + ((" | " + rest) if rest else "")
        if not d.get("amount") and (r["path"] or "").endswith("/void"):
            d["amount"] = rs(sum(p for s_, a_, p in _jlines(db, body, lab, r["path"]) if s_ == "Dr"))
    except Exception:
        pass
    return d


def describe(db, label, body, preview, path=""):
    """Plain words for the approver: who, what, how much."""
    body = body or {}; bits = []
    acc = accounts_text(db, body, label, path)
    if acc: bits.append(acc)
    if acc and str(path or "").endswith("/void"):
        vi = _void_info(db, path)
        if vi: bits.append(vi)
    for k, t in (("party_id", ""), ("supplier_id", "to "), ("vehicle_id", "vehicle "), ("mill_id", "mill ")):
        if k == "party_id" and acc: continue                       # v17qc: already in the Dr / Cr text
        if body.get(k): bits.append(t + _party_name(db, body[k]))
    if body.get("date"): bits.append(str(body["date"]))
    lines = body.get("lines") or []
    if lines and isinstance(lines, list) and isinstance(lines[0], dict) and lines[0].get("item_id"):
        parts = []
        for l in lines[:4]:
            q = l.get("qty") or l.get("bags") or ""
            parts.append(f"{_item_name(db, l.get('item_id'))} x {q}{(' + ' + str(l['kg']) + ' kg') if l.get('kg') else ''}" + (f" @ {l['rate']}" if l.get("rate") else "")
                         + (f" ({l['credit_days']} days)" if l.get("credit_days") not in (None, "") else "")
                         + (f" expiry {l['expiry']}" if l.get("expiry") else ""))
        bits.append("; ".join(parts) + (f" and {len(lines) - 4} more" if len(lines) > 4 else ""))
    if body.get("changes"):
        ch = body["changes"]
        bits.append("; ".join(f"{_item_name(db, c.get('item_id'))}: {c.get('sale_price')}" for c in ch[:5]) + (f" and {len(ch) - 5} more" if len(ch) > 5 else ""))
    if body.get("sale_price") not in (None, ""): bits.append(f"new sale price {body['sale_price']}")
    for k in ("narration", "note", "reason", "route"):
        if body.get(k): bits.append(str(body[k]))
    if isinstance(preview, dict):
        for w in preview.get("warnings") or []: bits.append("WARNING: " + w)
    return label + (": " if bits else "") + " | ".join(bits)


def amount_of(body, preview):
    body = body or {}
    if isinstance(preview, dict) and preview.get("total"): return to_paisa(preview["total"])
    if body.get("amount"): return to_paisa(body["amount"])
    tot = 0
    for l in body.get("lines") or []:
        if isinstance(l, dict): tot += to_paisa(l.get("debit") or 0)
    return tot


def queue(db, user, method, path, query, body, label, preview):
    fp = fingerprint(method, path, query, body)
    dup = db.execute("SELECT number FROM pending WHERE fingerprint=? AND status='pending'", (fp,)).fetchone()
    if dup: raise ErpError(f"This same entry is already waiting for approval as {dup[0]}. It was not sent again.")
    num = _num(db)
    amt = amount_of(body, preview)
    if not amt and str(path or "").endswith("/void"):                      # v17qc: a void shows the amount it takes out
        amt = sum(p for s, a, p in _jlines(db, body, label, path) if s == "Dr")
    db.execute("INSERT INTO pending(number,created_by,method,path,query,body,label,summary,amount,edate,fingerprint,preview) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
               (num, user, method, path, query or "", json.dumps(body or {}), label, describe(db, label, body, preview, path), amt,
                (body or {}).get("date") or dt.date.today().isoformat(), fp, json.dumps(preview, default=str)[:4000]))
    audit(db, user, "approval.request", f"{num} {label}"); db.commit()
    return num


def get(db, pid):
    p = db.execute("SELECT * FROM pending WHERE id=?", (pid,)).fetchone()
    if not p: raise ErpError("Entry not found")
    return p


def public(r):
    return {"id": r["id"], "number": r["number"], "created_at": local_ts(r["created_at"]), "by": r["created_by"], "label": r["label"], "summary": r["summary"],
            "amount": rs(r["amount"]), "date": r["edate"], "status": r["status"], "decided_by": r["decided_by"], "decided_at": r["decided_at"],
            "note": r["note"], "error": r["last_error"] or "", "result": r["result"] or ""}


def listing(db, status=None, user=None, limit=300):
    q, a = "SELECT * FROM pending WHERE 1=1", []
    if status: q += " AND status=?"; a.append(status)
    if user: q += " AND created_by=?"; a.append(user)
    return [_with_accounts(db, r, public(r)) for r in db.execute(q + " ORDER BY id DESC LIMIT ?", (*a, limit))]


def count(db):
    return db.execute("SELECT COUNT(*) FROM pending WHERE status='pending'").fetchone()[0]


def mark(db, pid, status, by, note="", result=None):
    db.execute("UPDATE pending SET status=?, decided_by=?, decided_at=?, note=?, result=?, last_error='' WHERE id=?",
               (status, by, dt.datetime.now().isoformat(timespec="minutes"), note or "", json.dumps(result, default=str)[:2000] if result is not None else "", pid))
    audit(db, by, "approval." + status, f"{get(db, pid)['number']} {note or ''}".strip()); db.commit()
