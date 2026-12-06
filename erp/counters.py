"""Counter POS v8: two counters (Retail and Wholesale), each with its own rate list.

Rules
- Nobody at the counter can change a rate. Rates come from the counter rate list (owner / manager / accountant set them).
- Atta-type items (an item whose name has a full rate, for example Atta, Maida, Fine) are priced from the full rate:
      counter price of a bag = (full rate per 50 kg - today's cut of that counter) x bag weight / 50   (whole rupees)
  The same full rate is used by mill direct trips. The cut is set every day, separately for each counter.
- No sale below purchase cost + transport. Purchase cost = latest purchase cost or average cost, whichever is higher
  (trip goods already carry their freight in the cost). Transport per unit is set on the item (0 when there is none).
- One discount on the whole bill. It is allowed only while the bill stays at or above that cost.

server.py calls install(globals()) once (added by apply_v8.py).
"""
import datetime as dt
import os
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
from html import escape as _e

from erp.db import ErpError, to_paisa, to_milli, rs, qn, setting, set_setting, audit, local_ts
from erp import inventory as I
from erp import auth
from erp.acct import _date

COUNTERS = {"retail": "Retail counter", "wholesale": "Wholesale counter"}
IN_TYPES = ("PI", "TRIP", "GRN", "OPEN")  # stock coming in at a purchase cost
DEFAULT_NAMES = ["Atta", "Maida", "Fine", "Suji", "Bran"]
_G = {}
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # folder that holds server.py


# ---------------------------------------------------------------- helpers
def _db():
    return _G["DB"]  # read at call time: server.py swaps DB while it tries an entry


def _today():
    return dt.date.today().isoformat()


def _q(ctx, k, default=None):
    v = (ctx["q"].get(k) or [None])[0]
    return default if v in (None, "") else v


def _g(row, key, default=0):
    try:
        v = row[key]
    except (IndexError, KeyError):
        return default
    return default if v is None else v


def _key(name):
    return (name or "").strip().lower()


def _cols(db, table):
    return {r[1] for r in db.execute("PRAGMA table_info(%s)" % table)}


def _amt(qty, rate):
    """Same rounding as inventory.create_invoice, so our totals agree with the posted bill."""
    return int((Decimal(qty) * Decimal(rate) / 1000).quantize(Decimal("1")))


def _amt_up(qty, rate):
    return int((Decimal(qty) * Decimal(rate) / 1000).to_integral_value(rounding=ROUND_CEILING))


def _unit(qsum, vsum):
    return Decimal(vsum) * 1000 / Decimal(qsum) if qsum and qsum > 0 else Decimal(0)


def pos_godown(db):
    return int(setting(db, "pos_godown", "1") or 1)


def ensure(db):
    """New columns and tables (old data stays as it is)."""
    ic = _cols(db, "item")
    if "wholesale_price" not in ic:
        db.execute("ALTER TABLE item ADD COLUMN wholesale_price INT DEFAULT 0")
    if "transport_cost" not in ic:
        db.execute("ALTER TABLE item ADD COLUMN transport_cost INT DEFAULT 0")
    if "counter" not in _cols(db, "price_history"):
        db.execute("ALTER TABLE price_history ADD COLUMN counter TEXT DEFAULT 'retail'")
    if "counter" not in _cols(db, "invoice"):
        db.execute("ALTER TABLE invoice ADD COLUMN counter TEXT")
    if "created_at" not in _cols(db, "invoice"):
        db.execute("ALTER TABLE invoice ADD COLUMN created_at TEXT")
    db.execute("CREATE TABLE IF NOT EXISTS daily_cut(id INTEGER PRIMARY KEY, item_name TEXT, counter TEXT, cut INT, cdate TEXT, "
               "changed_by TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP)")
    db.execute("CREATE INDEX IF NOT EXISTS ix_daily_cut ON daily_cut(item_name, counter, cdate)")
    db.commit()


# ---------------------------------------------------------------- prices and costs
def latest_only_items(db):
    """v17qg: item ids whose lowest counter price follows the latest purchase cost (setting floor_latest_items, ids by commas)."""
    out = set()
    for x in str(setting(db, "floor_latest_items", "") or "").replace(" ", "").split(","):
        if x.isdigit():
            out.add(int(x))
    return out


class Book:
    """Full rates, cuts and costs, read once per request."""

    def __init__(self, db, day=None):
        self.db, self.day = db, day or _today()
        self.full, self.full_from, self.names = {}, {}, {}
        for n, r, f in db.execute("SELECT item_name, rate, effective_from FROM full_rate WHERE effective_from<=? ORDER BY effective_from, id", (self.day,)):   # v12p: a later date waits
            k = _key(n)
            self.full[k], self.full_from[k] = r or 0, f
            self.names.setdefault(k, (n or "").strip())
        self.cut = {}
        for n, c, cut, d, by in db.execute("SELECT item_name, counter, cut, cdate, changed_by FROM daily_cut WHERE cdate<=? ORDER BY cdate, id", (self.day,)):
            self.cut[(_key(n), c)] = {"cut": cut or 0, "since": d, "by": by or ""}
        self._avg = self._last = None
        self.latest_only = latest_only_items(db)         # v17qg

    def base_cost(self, iid):
        """v17qg: cost one unit may not go below: the latest purchase cost for the chosen items, else the higher of average and latest."""
        a, last = self.unit_costs(iid)
        return last if (iid in self.latest_only and last > 0) else max(a, last)

    def preload(self):
        if self._avg is None:
            self._avg = {r[0]: _unit(r[1], r[2]) for r in self.db.execute("SELECT item_id, SUM(qty), SUM(value) FROM stock_move GROUP BY item_id")}
            self._last = {}
            for iid, q, v in self.db.execute("SELECT item_id, qty, value FROM stock_move WHERE qty>0 AND value>0 AND doc_type IN (%s) ORDER BY mdate, id"
                                             % ",".join("?" * len(IN_TYPES)), IN_TYPES):
                self._last[iid] = _unit(q, v)
        return self

    def unit_costs(self, iid):
        if self._avg is not None:
            return self._avg.get(iid, Decimal(0)), self._last.get(iid, Decimal(0))
        q, v = self.db.execute("SELECT COALESCE(SUM(qty),0), COALESCE(SUM(value),0) FROM stock_move WHERE item_id=?", (iid,)).fetchone()
        r = self.db.execute("SELECT qty, value FROM stock_move WHERE item_id=? AND qty>0 AND value>0 AND doc_type IN (%s) ORDER BY mdate DESC, id DESC LIMIT 1"
                            % ",".join("?" * len(IN_TYPES)), (iid,) + IN_TYPES).fetchone()
        return _unit(q, v), (_unit(r[0], r[1]) if r else Decimal(0))

    def floor(self, it, transport=None):
        """Lowest allowed price of one unit (paisa): purchase cost + transport."""
        base = self.base_cost(it["id"])                  # v17qg
        t = _g(it, "transport_cost") if transport is None else transport
        return int((base + Decimal(t or 0)).to_integral_value(rounding=ROUND_CEILING))

    def full50(self, it):
        return self.full.get(_key(it["name"]), 0) if (it["weight_kg"] or 0) > 0 else 0

    def cut_of(self, name, counter):
        return self.cut.get((_key(name), counter)) or {"cut": 0, "since": None, "by": ""}

    def price(self, it, counter):
        f = self.full50(it)
        if f > 0:
            c = self.cut_of(it["name"], counter)
            net = f - c["cut"]
            return {"price": pack_price(net, it["weight_kg"]), "by_full": True, "full50": f, "cut50": c["cut"], "net50": net, "cut_since": c["since"]}
        p = it["sale_price"] if counter == "retail" else _g(it, "wholesale_price")
        return {"price": p or 0, "by_full": False}


def pack_price(net50, weight_kg):
    """Price of one bag in whole rupees (paisa value)."""
    return int((Decimal(net50) * Decimal(weight_kg) / 50 / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) * 100


def max_cut(full50, floor_p, weight_kg):
    """Biggest cut per 50 kg (whole rupees) that keeps this bag at or above its floor."""
    if not weight_kg:
        return 0
    lo, hi = 0, full50 // 100  # rupees
    while lo < hi:  # largest cut (rupees) with pack_price(full - cut) >= floor
        mid = (lo + hi + 1) // 2
        if pack_price(full50 - mid * 100, weight_kg) >= floor_p:
            lo = mid
        else:
            hi = mid - 1
    return lo * 100 if pack_price(full50 - lo * 100, weight_kg) >= floor_p else -1


def counter_of(db, username):
    """'retail', 'wholesale', 'both' (may switch) or '' (not chosen)."""
    c = setting(db, "counter_of:" + (username or ""), "")
    return c if (c in COUNTERS or c == "both") else ""


def may_switch(db, user):
    return auth.can(user, "approve") or counter_of(db, user["username"]) == "both"


def pick_counter(db, user, asked=None):
    """Owner / manager and users set to 'both' may work on either counter. Everyone else works on the counter the admin gave them (Retail if none)."""
    asked = (asked or "").strip().lower()
    if asked in COUNTERS and may_switch(db, user):
        return asked
    mine = counter_of(db, user["username"])
    return mine if mine in COUNTERS else "retail"


def _item_by(db, barcode=None, item_id=None):
    if item_id not in (None, ""):
        try:
            iid = int(item_id)
        except (TypeError, ValueError):                 # v12j: a name was typed instead of choosing the item
            raise ErpError(f'"{item_id}" is not an item. Choose the item from the list, or scan its barcode.')
        it = db.execute("SELECT * FROM item WHERE id=? AND active=1", (iid,)).fetchone()
        if not it:
            raise ErpError("Item not found")
        return it
    code = str(barcode or "").strip()
    if not code:
        raise ErpError("Scan a barcode")
    it = db.execute("SELECT * FROM item WHERE barcode=? AND active=1", (code,)).fetchone()
    if not it:
        raise ErpError(f"Barcode {code} is not in the item list")
    return it


def _checked(bk, it, counter):
    """Price and floor of one unit, or a clear reason why it cannot be sold on this counter."""
    pr = bk.price(it, counter)
    lab = I._label(it)
    if pr["price"] <= 0:
        raise ErpError(f"{lab} has no {COUNTERS[counter].lower()} rate. Ask the owner / manager to set it in Counter rates.")
    fl = bk.floor(it)
    if pr["price"] < fl:
        how = "the daily cut is too high for today's cost" if pr["by_full"] else "the rate is below purchase + transport cost"
        raise ErpError(f"{lab} cannot be sold on the {COUNTERS[counter].lower()}: {how}. Ask the owner / manager to update it.")
    return pr, fl


# ---------------------------------------------------------------- counter screen
def api_info(ctx):
    db, u = _db(), ctx["user"]
    c = pick_counter(db, u, _q(ctx, "counter"))
    bk = Book(db)
    atta = []
    for k in sorted(bk.full, key=lambda x: bk.names.get(x, x)):
        f = bk.full[k]
        if f <= 0:
            continue
        cu = bk.cut_of(k, c)
        atta.append({"name": bk.names.get(k, k), "full50": rs(f), "cut50": rs(cu["cut"]), "net50": rs(f - cu["cut"]), "since": cu["since"]})
    return {"counter": c, "name": COUNTERS[c], "counters": COUNTERS, "can_choose": may_switch(db, u), "assigned": counter_of(db, u["username"]),
            "date": bk.day, "atta": atta, "user": u["username"]}


def api_lookup(ctx):
    db, u = _db(), ctx["user"]
    c = pick_counter(db, u, _q(ctx, "counter"))
    it = _item_by(db, _q(ctx, "barcode"), _q(ctx, "item_id"))
    pr, _fl = _checked(Book(db), it, c)
    out = {"item_id": it["id"], "barcode": it["barcode"] or "", "item": I._label(it), "unit": it["unit"], "price": rs(pr["price"]),
           "in_stock": qn(I.on_hand(db, it["id"], pos_godown(db))), "counter": c, "by_full": pr["by_full"]}
    if pr["by_full"]:
        out.update({"full50": rs(pr["full50"]), "cut50": rs(pr["cut50"]), "net50": rs(pr["net50"])})
    return out


def api_search(ctx):
    db, u = _db(), ctx["user"]
    c = pick_counter(db, u, _q(ctx, "counter"))
    q = (_q(ctx, "q") or "").strip()
    if not q:
        return []
    exact = db.execute("SELECT * FROM item WHERE barcode=? AND active=1", (q,)).fetchone()
    if exact:
        hits = [exact]
    else:
        if len(q) < 2:
            return []
        words = q.lower().split()
        hits = []
        for it in db.execute("SELECT * FROM item WHERE active=1 ORDER BY name, brand, weight_kg"):
            text = (I._label(it) + " " + (it["unit"] or "") + " " + (it["barcode"] or "")).lower()
            if all(w in text for w in words):
                hits.append(it)
                if len(hits) >= 15:
                    break
    bk, g, out = Book(db), pos_godown(db), []
    for it in hits:
        try:
            pr, _fl = _checked(bk, it, c)
            price, err = rs(pr["price"]), ""
        except ErpError as e:
            price, err = 0, str(e)
        out.append({"item_id": it["id"], "item": I._label(it), "unit": it["unit"], "barcode": it["barcode"] or "", "price": price,
                    "in_stock": qn(I.on_hand(db, it["id"], g)), "error": err})
    return out


def api_sale(ctx):
    db, u, b = _db(), ctx["user"], ctx["body"]
    c = pick_counter(db, u, b.get("counter"))
    lines = b.get("lines") or []
    if not lines:
        raise ErpError("The bill is empty")
    bk, merged = Book(db), {}
    for l in lines:
        it = _item_by(db, l.get("barcode"), l.get("item_id"))
        q = to_milli(l.get("qty") or 1)
        if q <= 0:
            raise ErpError("Quantity must be above zero")
        if it["id"] not in merged:
            pr, fl = _checked(bk, it, c)
            merged[it["id"]] = {"it": it, "q": 0, "price": pr["price"], "floor": fl}
        merged[it["id"]]["q"] += q
    sub = sum(_amt(m["q"], m["price"]) for m in merged.values())
    least = sum(_amt_up(m["q"], m["floor"]) for m in merged.values())
    disc = to_paisa(b.get("discount") or 0)
    if disc < 0:
        raise ErpError("Discount cannot be below zero")
    if disc >= sub:
        raise ErpError("Discount cannot be the whole bill")
    total = sub - disc
    if total < least:
        why = "Discount is too high: the bill would go below purchase + transport cost."
        if auth.can(u, "approve"):
            why += f" The most discount on this bill is Rs {rs(max(sub - least, 0)):,.0f}."
        raise ErpError(why)
    cash = total if b.get("cash") in (None, "") else to_paisa(b.get("cash"))
    if cash < total:
        raise ErpError(f"Cash received {rs(cash):,.0f} is less than the bill {rs(total):,.0f}")
    inv = [{"item_id": iid, "qty": qn(m["q"]), "rate": rs(m["price"])} for iid, m in merged.items()]
    r = I.create_invoice(db, u["username"], "SI", _today(), pos_godown(db), inv, party_id=None, paid=rs(total),
                         cash_account="1100", discount=rs(disc), narration=COUNTERS[c], allow_short=allow_short(db))
    db.execute("UPDATE invoice SET kind_note='POS', counter=?, created_at=? WHERE id=?", (c, dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), r["id"]))
    db.commit()
    return {**r, "counter": c, "subtotal": rs(sub), "discount": rs(disc), "total": rs(total), "cash": rs(cash), "change": rs(cash - total)}


def api_summary(ctx):
    db, u = _db(), ctx["user"]
    day = _date(_q(ctx, "date") or _today())
    where, args = "kind_note='POS' AND status='posted' AND doc_date=?", [day]
    mine = not auth.can(u, "reports")
    if mine:
        where += " AND created_by=?"
        args.append(u["username"])
    n, tot, disc = db.execute("SELECT COUNT(*), COALESCE(SUM(total),0), COALESCE(SUM(discount),0) FROM invoice WHERE " + where, args).fetchone()
    byc = [{"counter": r[0], "name": COUNTERS.get(r[0], r[0]), "bills": r[1], "total": rs(r[2]), "discount": rs(r[3])}
           for r in db.execute("SELECT COALESCE(counter,'retail'), COUNT(*), SUM(total), SUM(discount) FROM invoice WHERE " + where +
                               " GROUP BY COALESCE(counter,'retail') ORDER BY 1 DESC", args)]
    byu = [{"user": r[0], "counter": COUNTERS.get(r[1], r[1]), "bills": r[2], "total": rs(r[3]), "discount": rs(r[4])}
           for r in db.execute("SELECT created_by, COALESCE(counter,'retail'), COUNT(*), SUM(total), SUM(discount) FROM invoice WHERE " + where +
                               " GROUP BY created_by, COALESCE(counter,'retail') ORDER BY 1", args)]
    out = {"date": day, "bills": n, "total": rs(tot), "discount": rs(disc), "by_counter": byc, "by_user": byu, "mine": mine}
    if auth.can(u, "reports"):
        # kind_note, status, doc_date and created_by are columns of invoice only, so the same filter works here
        p = db.execute("SELECT COALESCE(SUM(l.net - l.cost),0) FROM invoice_line l JOIN invoice i ON i.id=l.invoice_id WHERE " + where, args).fetchone()[0]
        out["profit"] = rs(p)
    return out


# ---------------------------------------------------------------- counter rate lists
def api_rates(ctx):
    db, u = _db(), ctx["user"]
    show = auth.can(u, "rates")
    bk = Book(db).preload()
    oh = {r[0]: r[1] for r in db.execute("SELECT item_id, SUM(qty) FROM stock_move GROUP BY item_id")}
    out = []
    for it in db.execute("SELECT * FROM item WHERE active=1 ORDER BY name, brand, weight_kg"):
        r = {"id": it["id"], "label": I._label(it), "name": it["name"], "barcode": it["barcode"] or "", "category": it["category"] or "Goods",
             "unit": it["unit"], "weight_kg": it["weight_kg"] or 0, "on_hand": qn(oh.get(it["id"], 0)),
             "retail": rs(it["sale_price"]), "wholesale": rs(_g(it, "wholesale_price")), "transport": rs(_g(it, "transport_cost")), "by_full": False}
        if bk.full50(it) > 0:
            pr, pw = bk.price(it, "retail"), bk.price(it, "wholesale")
            r.update({"by_full": True, "retail": rs(pr["price"]), "wholesale": rs(pw["price"]), "full50": rs(pr["full50"])})
        if show:
            r["cost"] = rs(int(bk.base_cost(it["id"]).to_integral_value(rounding=ROUND_CEILING)))     # v17qg
            r["min"] = rs(bk.floor(it))
        out.append(r)
    return {"items": out, "show_cost": show, "counters": COUNTERS}


def _boss(db, username):
    """v17px15: owner / admin (Manesh, 10-11-2026: "kholdo admin ke liye loss pe rate sell ka update krne ke liye")."""
    try:
        r = db.execute("SELECT role FROM user WHERE username=?", (username,)).fetchone()
        return bool(r) and any(p in ("owner", "admin") for p in str(r[0] or "").split("+"))
    except Exception:
        return False


def _cost_floor(bk, it, t):
    """v17px15: purchase cost + transport of one unit, without any loss permission."""
    return int((bk.base_cost(it["id"]) + Decimal(t or 0)).to_integral_value(rounding=ROUND_CEILING))


def _set_loss(db, user, it, lab, cf, ps):
    """v17px15: an owner / admin rate below cost: the item's lowest counter price becomes the lowest rate typed now (retail or
    wholesale), the same as POST /api/loss-ok ('loss_ok:<item id>' = "<lowest>|<cost when set>|<by>|<date>"; it stops by itself
    once the cost goes up more than 1%)."""
    ps = [p for p in ps if 0 < p < cf]
    if not ps:
        return None
    lo = min(ps)
    db.execute("INSERT OR REPLACE INTO setting(k,v) VALUES(?,?)", ("loss_ok:%d" % it["id"], "%d|%d|%s|%s" % (lo, cf, str(user).replace("|", " "), _today())))
    audit(db, user, "loss_ok", f"{lab}: lowest Rs {rs(lo):,.2f} (cost Rs {rs(cf):,.2f}, loss Rs {rs(cf - lo):,.2f} each) - counter rates")
    return f"{lab}: LOSS par - lowest Rs {rs(lo):,.2f} (cost Rs {rs(cf):,.2f}, har piece par loss Rs {rs(cf - lo):,.2f})"


def api_rates_set(ctx):
    db, user, b = _db(), ctx["user"]["username"], ctx["body"]
    note = (b.get("note") or "").strip()
    bk = Book(db)
    errs, warns, n = [], [], 0
    boss, loss, keep, seen = _boss(db, user), {}, {}, {}  # v17px15: owner / admin may set a rate below cost (sold at a loss)
    for c in b.get("changes") or []:
        it = I._item(db, int(c.get("item_id")))
        lab = I._label(it)
        trans = _g(it, "transport_cost")
        if c.get("transport") not in (None, ""):
            nt = to_paisa(c.get("transport"))
            if nt < 0:
                errs.append(f"Transport of {lab} cannot be below zero")
                continue
            if nt != trans:
                db.execute("UPDATE item SET transport_cost=? WHERE id=?", (nt, it["id"]))
                db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note,counter) VALUES(?,?,?,?,?,?)", (it["id"], trans, nt, user, note, "transport"))
                trans = nt
                n += 1
        fl = bk.floor(it, trans)
        cf = _cost_floor(bk, it, trans) if boss else fl
        if boss:
            seen[it["id"]] = (it, lab, cf)
        by_full = bk.full50(it) > 0
        for counter, col in (("retail", "sale_price"), ("wholesale", "wholesale_price")):
            v = c.get(counter)
            if v in (None, ""):
                if boss and not by_full and fl <= _g(it, col) < cf:     # v17px15: a rate the counters may use now stays usable
                    keep.setdefault(it["id"], []).append(_g(it, col))
                if not by_full and 0 < (_g(it, col)) < fl:
                    warns.append(f"{lab}: {COUNTERS[counter].lower()} rate {rs(_g(it, col)):,.2f} is now below cost + transport {rs(fl):,.2f}")
                continue
            if by_full:
                errs.append(f"{lab} is priced from the full rate and the daily cut. Change the cut instead.")
                continue
            new = to_paisa(v)
            if new <= 0:
                errs.append(f"{COUNTERS[counter]} rate of {lab} must be above zero")
                continue
            if new < fl and not boss:
                errs.append(f"{lab}: {COUNTERS[counter].lower()} rate {rs(new):,.2f} is below purchase + transport cost {rs(fl):,.2f}")
                continue
            if boss and new < cf:
                loss.setdefault(it["id"], (it, lab, cf, []))[3].append(new)
            old = _g(it, col)
            if new != old:
                db.execute("UPDATE item SET %s=? WHERE id=?" % col, (new, it["id"]))
                db.execute("INSERT INTO price_history(item_id,old,new,changed_by,note,counter) VALUES(?,?,?,?,?,?)", (it["id"], old, new, user, note, counter))
                n += 1
    if errs:
        db.rollback()
        more = f" (and {len(errs) - 12} more)" if len(errs) > 12 else ""
        raise ErpError("Not saved. " + "; ".join(errs[:12]) + more)
    for iid, (it, lab, cf) in seen.items():             # v17px15: the loss permission follows the owner / admin rates
        was = db.execute("SELECT v FROM setting WHERE k=?", ("loss_ok:%d" % iid,)).fetchone()
        w = _set_loss(db, user, it, lab, cf, (loss[iid][3] if iid in loss else []) + keep.get(iid, []))
        if w:
            now = db.execute("SELECT v FROM setting WHERE k=?", ("loss_ok:%d" % iid,)).fetchone()
            if not was or str(was[0]).split("|")[0] != str(now[0]).split("|")[0]:
                n += 1                                  # opening (or moving) the loss price is a change too
            warns.insert(0, w)
            continue
        if not db.execute("SELECT 1 FROM setting WHERE k=?", ("loss_ok:%d" % iid,)).fetchone():
            continue
        row = db.execute("SELECT * FROM item WHERE id=?", (iid,)).fetchone()
        if all(p >= cf for p in (_g(row, "sale_price"), _g(row, "wholesale_price")) if p > 0):   # all rates at / above cost: it ends
            db.execute("DELETE FROM setting WHERE k=?", ("loss_ok:%d" % iid,))
            audit(db, user, "loss_ok_clear", lab)
            warns.insert(0, f"{lab}: rates above cost - sale at a loss is off (it will not sell below the cost of Rs {rs(cf):,.2f})")
    if not n:
        db.rollback()
        raise ErpError("No rate was changed")
    audit(db, user, "rates.counter", f"{n} changes {note}".strip())
    db.commit()
    return {"changed": n, "warnings": warns}


def api_rate_history(ctx):
    db = _db()
    q, a = "SELECT h.*, it.name, it.brand, it.weight_kg, it.unit FROM price_history h JOIN item it ON it.id=h.item_id", []
    if _q(ctx, "item_id"):
        q += " WHERE h.item_id=?"
        a.append(int(_q(ctx, "item_id")))
    out = []
    for r in db.execute(q + " ORDER BY h.id DESC LIMIT 400", a):
        ctr = _g(r, "counter", "retail") or "retail"
        out.append({"ts": local_ts(r["ts"]), "item": I._label(r), "list": {"retail": "Retail rate", "wholesale": "Wholesale rate", "transport": "Transport per unit"}.get(ctr, ctr),
                    "old": rs(r["old"]), "new": rs(r["new"]), "change": rs(r["new"] - r["old"]),
                    "pct": round((r["new"] - r["old"]) * 100 / r["old"], 1) if r["old"] else None, "by": r["changed_by"], "note": r["note"] or ""})
    return out


# ---------------------------------------------------------------- full rate and daily cut
def api_cuts(ctx):
    db, u = _db(), ctx["user"]
    day = _date(_q(ctx, "date") or _today())
    show = auth.can(u, "rates")
    bk = Book(db, day).preload()
    keys = sorted(bk.full, key=lambda k: bk.names.get(k, k)) or [_key(n) for n in DEFAULT_NAMES]
    items = db.execute("SELECT * FROM item WHERE active=1 AND weight_kg>0 ORDER BY name, brand, weight_kg").fetchall()
    oh = {r[0]: r[1] for r in db.execute("SELECT item_id, SUM(qty) FROM stock_move GROUP BY item_id")}
    names = []
    for k in keys:
        f = bk.full.get(k, 0)
        e = {"name": bk.names.get(k) or k.title(), "full50": rs(f), "full_from": bk.full_from.get(k), "items": []}
        for c in COUNTERS:
            cu = bk.cut_of(k, c)
            e[c] = {"cut": rs(cu["cut"]), "since": cu["since"], "by": cu["by"], "net50": rs(f - cu["cut"]) if f else 0}
        for it in items:
            if _key(it["name"]) != k:
                continue
            x = {"item_id": it["id"], "label": I._label(it), "weight_kg": it["weight_kg"], "on_hand": qn(oh.get(it["id"], 0))}
            if f:
                x["retail"] = rs(bk.price(it, "retail")["price"])
                x["wholesale"] = rs(bk.price(it, "wholesale")["price"])
            if show:
                x["min"] = rs(bk.floor(it))
            e["items"].append(x)
        names.append(e)
    hist = [{"ts": local_ts(r["ts"]), "name": r["item_name"], "counter": COUNTERS.get(r["counter"], r["counter"]), "cut": rs(r["cut"]), "date": r["cdate"], "by": r["changed_by"]}
            for r in db.execute("SELECT * FROM daily_cut ORDER BY id DESC LIMIT 60")]
    fhist = [{"name": r["item_name"], "rate": rs(r["rate"]), "from": r["effective_from"], "by": r["changed_by"]}
             for r in db.execute("SELECT item_name, rate, effective_from, changed_by FROM full_rate ORDER BY effective_from DESC, id DESC LIMIT 40")]
    return {"date": day, "today": _today(), "names": names, "history": hist, "full_history": fhist, "show_cost": show, "counters": COUNTERS}


def api_cuts_set(ctx):
    db, user, b = _db(), ctx["user"]["username"], ctx["body"]
    day = _date(b.get("date") or _today())
    bk = Book(db, day).preload()
    items = db.execute("SELECT * FROM item WHERE active=1 AND weight_kg>0").fetchall()
    errs, n = [], 0
    for name, per in (b.get("cuts") or {}).items():
        k = _key(name)
        f = bk.full.get(k, 0)
        if f <= 0:
            errs.append(f"{name}: the full rate is not set yet")
            continue
        for c in COUNTERS:
            v = (per or {}).get(c)
            if v in (None, ""):
                continue
            cut = to_paisa(v)
            if cut < 0 or cut >= f:
                errs.append(f"{name} {COUNTERS[c].lower()}: cut must be from 0 to less than the full rate {rs(f):,.0f}")
                continue
            for it in items:
                if _key(it["name"]) != k:
                    continue
                fl = bk.floor(it)
                if fl > 0 and pack_price(f - cut, it["weight_kg"]) < fl:
                    mc = max_cut(f, fl, it["weight_kg"])
                    errs.append(f"{I._label(it)}: with cut {rs(cut):,.0f} the {COUNTERS[c].lower()} price {rs(pack_price(f - cut, it['weight_kg'])):,.0f} "
                                f"is below cost {rs(fl):,.0f}. " + (f"Most cut for {COUNTERS[c].lower()} is {rs(mc):,.0f} per 50 kg" if mc >= 0 else "Even the full rate is below cost; change the full rate"))
            cur = bk.cut.get((k, c))
            if cur and cur["cut"] == cut and cur["since"] == day:
                continue
            db.execute("INSERT INTO daily_cut(item_name,counter,cut,cdate,changed_by) VALUES(?,?,?,?,?)", (bk.names.get(k) or name.strip(), c, cut, day, user))
            n += 1
    if errs:
        db.rollback()
        raise ErpError("Not saved. " + "; ".join(errs[:10]) + (f" (and {len(errs) - 10} more)" if len(errs) > 10 else ""))
    if not n:
        raise ErpError("Nothing changed")
    audit(db, user, "cut.set", f"{day} {n} cuts")
    db.commit()
    return {"saved": n, "date": day}


# ---------------------------------------------------------------- who works on which counter
def api_users(ctx):
    db = _db()
    return [{"username": r["username"], "role": r["role"], "full_name": r["full_name"] or "", "active": r["active"], "counter": counter_of(db, r["username"])}
            for r in db.execute("SELECT username, role, full_name, active FROM user ORDER BY username")
            if auth.can({"role": r["role"]}, "pos")]


def api_assign(ctx):
    db, b = _db(), ctx["body"]
    name = (b.get("username") or "").strip().lower()
    c = (b.get("counter") or "").strip().lower()
    if not db.execute("SELECT 1 FROM user WHERE username=?", (name,)).fetchone():
        raise ErpError("User not found")
    if c and c not in COUNTERS and c != "both":
        raise ErpError("Counter must be retail, wholesale or both")
    set_setting(db, "counter_of:" + name, c)
    audit(db, ctx["user"]["username"], "counter.assign", f"{name} {c or 'none'}")
    db.commit()
    return {"ok": True, "username": name, "counter": c}


# ---------------------------------------------------------------- print
def _fm(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".") if isinstance(x, float) else f"{x:,}"


DEFAULT_TERMS = "No return or exchange without receipt\nNo exchange after 3 days of purchase\nNo cash refunds"


def allow_short(db):
    """POS may sell an item even when the godown shows no stock (the owner / manager can switch this off)."""
    return setting(db, "pos_allow_short", "1") != "0"


def api_settings(ctx):
    db = _db()
    return {"si_allow_short": setting(db, "si_allow_short", "1"), "pos_allow_short": "1" if allow_short(db) else "0", "receipt_terms": setting(db, "receipt_terms", DEFAULT_TERMS),
            "pos_company": setting(db, "pos_company", ""), "pos_address": setting(db, "pos_address", ""),
            "pos_phone": setting(db, "pos_phone", ""), "floor_latest_items": setting(db, "floor_latest_items", "")}


def api_settings_set(ctx):
    db, b = _db(), ctx["body"]
    if "si_allow_short" in b:   # v17si
        set_setting(db, "si_allow_short", "1" if str(b.get("si_allow_short")).strip().lower() in ("1", "true", "yes", "on") else "0")
    if "pos_allow_short" in b:
        on = str(b.get("pos_allow_short")).strip().lower() in ("1", "true", "yes", "on")
        set_setting(db, "pos_allow_short", "1" if on else "0")
    if "receipt_terms" in b:
        set_setting(db, "receipt_terms", str(b.get("receipt_terms") or "").strip()[:800])
    for k in ("pos_company", "pos_address", "pos_phone"):
        if k in b:
            set_setting(db, k, str(b.get(k) or "").strip()[:200])
    if "floor_latest_items" in b:                       # v17qg: items whose lowest price follows the latest purchase cost
        v = b.get("floor_latest_items")
        ids = sorted({int(x) for x in (v if isinstance(v, list) else str(v or "").replace(" ", "").split(",")) if str(x).isdigit()})
        for i in ids:
            I._item(db, i)
        set_setting(db, "floor_latest_items", ",".join(str(i) for i in ids))
        audit(db, ctx["user"]["username"], "counter.floor_latest", ",".join(str(i) for i in ids) or "none")
    audit(db, ctx["user"]["username"], "counter.settings", "sale without stock " + ("on" if allow_short(db) else "off"))
    db.commit()
    return api_settings(ctx)


def _money(p):
    return f"{rs(p):,.2f}"


def _qty(m):
    return f"{qn(m):,.3f}".rstrip("0").rstrip(".")


def _rdate(d):
    try:
        return dt.datetime.strptime(d, "%Y-%m-%d").strftime("%d-%b-%Y")
    except (TypeError, ValueError):
        return d or ""


def _lab(r):
    try:
        return I._label(r)
    except Exception:
        return " ".join(x for x in (r["name"], r["brand"]) if x)


RECEIPT_CSS = (
    "body{font-family:Arial,Helvetica,sans-serif;width:72mm;margin:0 auto;font-size:12px;color:#000}"
    "*{-webkit-print-color-adjust:exact;print-color-adjust:exact}"
    ".c{text-align:center}.r{text-align:right}.b{font-weight:700}"
    "h1{font-size:17px;text-align:center;margin:4px 0 2px}"
    ".band{background:#000;color:#fff;text-align:center;font-weight:700;font-size:14px;padding:3px 0;margin:6px 0 4px}"
    "table{width:100%;border-collapse:collapse}td,th{padding:1px 0;vertical-align:top}"
    "th{font-weight:400;text-align:left}.hd th{border-bottom:1px solid #000}.hd1 th{border-top:1px solid #000;padding-top:2px}"
    ".ln td{padding-top:4px}"
    ".dash{border-top:1px dashed #000;margin:4px 0}.tot td{font-size:13px}.net td{font-size:15px;font-weight:700}"
    ".terms{font-size:10px;margin:2px 0 0;padding:0;list-style:none}"
    "@page{size:80mm auto;margin:3mm}"
)


def print_receipt(ctx):
    db = _db()
    iid = int(ctx["m"].group(1))
    inv = db.execute("SELECT * FROM invoice WHERE id=?", (iid,)).fetchone()
    if not inv or inv["kind_note"] != "POS":
        raise KeyError
    ctr = _g(inv, "counter", "") or "retail"
    ca = str(_g(inv, "created_at", "") or "")
    ls = db.execute("SELECT l.qty AS lq, l.rate AS lr, l.amount AS la, it.* FROM invoice_line l JOIN item it ON it.id=l.item_id "
                    "WHERE l.invoice_id=? ORDER BY l.id", (iid,)).fetchall()
    if setting(db, "pos_company", ""):
        co, ad, ph = (setting(db, k, "") for k in ("pos_company", "pos_address", "pos_phone"))
    else:
        co, ad, ph = setting(db, "company", "My Company"), setting(db, "address", ""), setting(db, "phone", "")
    co, ad, ph = _e(co or ""), _e(ad or ""), _e(ph or "")
    h = [f"<!doctype html><html><head><meta charset='utf-8'><title>Receipt {_e(inv['number'] or '')}</title>"
         f"<style>{RECEIPT_CSS}</style></head><body><h1>{co}</h1>"]
    if ad:
        h.append(f"<div class='c'>{ad}</div>")
    if ph:
        h.append(f"<div class='c'>Ph # {ph}</div>")
    when = _e(_rdate(inv["doc_date"])) + (f"&nbsp;&nbsp;{_e(ca[11:19])}" if len(ca) >= 19 else "")
    h.append("<div class='band'>Sale Receipt</div><table>"
             f"<tr><td>Bill No:</td><td class='r b'>{_e(inv['number'] or '')}</td></tr>"
             f"<tr><td>Date &amp; Time:</td><td class='r'>{when}</td></tr></table>"
             "<table style='margin-top:4px'><tr class='hd1'><th colspan='3'>Barcode &nbsp; Description</th></tr>"
             "<tr class='hd'><th>Qty</th><th class='r'>Price</th><th class='r'>Total</th></tr>")
    tq = 0
    for l in ls:
        tq += l["lq"] or 0
        bc = _e(l["barcode"] or "")
        h.append(f"<tr class='ln'><td colspan='3'>{bc + ' ' if bc else ''}<b>{_e(_lab(l))}</b></td></tr>"
                 f"<tr><td>{_qty(l['lq'])} {_e(l['unit'] or '')}</td><td class='r'>{_money(l['lr'])}</td>"
                 f"<td class='r'>{_money(l['la'])}</td></tr>")
    h.append("</table><div class='dash'></div>"
             f"<table><tr><td>Qty: <b>{_qty(tq)}</b></td><td class='r'>No Of Items: <b>{len(ls)}</b></td></tr></table>"
             "<div class='dash'></div><table class='tot'>"
             f"<tr><td>Gross Total:</td><td class='r'>{_money(inv['subtotal'])}</td></tr>")
    if inv["discount"]:
        h.append(f"<tr><td>Discount:</td><td class='r'>- {_money(inv['discount'])}</td></tr>")
    h.append(f"<tr class='net'><td>Net Total:</td><td class='r'>Rs {_money(inv['total'])}</td></tr>")
    cash = _q(ctx, "cash")
    if cash:
        try:
            cp = to_paisa(cash)
            h.append(f"<tr><td>Cash Received:</td><td class='r'>{_money(cp)}</td></tr>"
                     f"<tr><td>Cash Back:</td><td class='r'>{_money(cp - inv['total'])}</td></tr>")
        except Exception:
            pass
    h.append("</table><div class='dash'></div>"
             f"<table><tr><td>User: <b>{_e(inv['created_by'] or '')}</b></td>"
             f"<td class='r'>Counter: <b>{_e(COUNTERS.get(ctr, ctr))}</b></td></tr></table>"
             "<div class='c b' style='margin-top:8px'>THANK YOU</div><div class='c'>Have A Nice Day</div>")
    terms = [t.strip() for t in (setting(db, "receipt_terms", DEFAULT_TERMS) or "").splitlines() if t.strip()]
    if terms:
        h.append("<div class='c b' style='margin-top:6px;text-decoration:underline'>Terms And Conditions</div><ul class='terms'>")
        h.extend(f"<li>* {_e(t)}</li>" for t in terms)
        h.append("</ul>")
    if _q(ctx, "print") == "1":
        h.append("<script>window.onload=function(){window.print()};window.onafterprint=function(){window.close()}</script>")
    ctx["ctype"] = "text/html; charset=utf-8"
    return ("".join(h) + "</body></html>").encode()


def api_pur_item(ctx):
    """Purchase screen: last cost, stock, prices of an item, and what this supplier charged for it."""
    from erp import purchase as PU
    iid = _q(ctx, "item_id")
    if not iid: raise ErpError("Choose the item")
    return PU.item_info(_db(), int(iid), _q(ctx, "party_id") or None)


def api_pur_party(ctx):
    from erp import purchase as PU
    pid = _q(ctx, "party_id")
    if not pid: raise ErpError("Choose the supplier")
    return PU.party_info(_db(), int(pid))


def print_rates(ctx):
    u = ctx["user"]
    if not (auth.can(u, "view") or auth.can(u, "pos")):
        raise ErpError("Not allowed")
    from erp import printing as P
    db = _db()
    c = _q(ctx, "counter", "retail")
    if c not in COUNTERS:
        c = "retail"
    cat = _q(ctx, "category")
    bk = Book(db)
    rows = db.execute("SELECT * FROM item WHERE active=1" + (" AND category=?" if cat else "") + " ORDER BY name, brand, weight_kg", (cat,) if cat else ()).fetchall()
    ctx["ctype"] = "text/html; charset=utf-8"
    b = P._head(db, COUNTERS[c] + " rate list", cat or "All items", _today())
    b += "<table><tr><th>#</th><th>Item</th><th>Barcode</th><th class='r'>Rate</th></tr>"
    i = 0
    for r in rows:
        p = bk.price(r, c)["price"]
        if p <= 0:
            continue
        i += 1
        b += f"<tr><td>{i}</td><td>{_e(I._label(r))} <span style='color:#5b6877'>({_e(r['unit'])})</span></td><td>{_e(r['barcode'] or '')}</td><td class='r'><b>{P.fm(rs(p))}</b></td></tr>"
    return P.page(b + "</table>", _q(ctx, "print") == "1")


# ---------------------------------------------------------------- static file and install
def ui_file(ctx):
    name = ctx["m"].group(1)
    ctx["ctype"] = "application/javascript; charset=utf-8"
    with open(os.path.join(HERE, "static", name), "rb") as f:
        return f.read()


def install(g):
    """Register the routes on the running server (g = server.py globals)."""
    global _G
    if g.get("_ctr_installed"):
        return
    _G = g
    ensure(g["DB"])
    route = g["route"]
    route("GET", "/ui/(counters\\.js|trip\\.js|purchase\\.js)")(ui_file)
    route("GET", "/api/counter/info", "pos")(api_info)
    route("GET", "/api/counter/lookup", "pos")(api_lookup)
    route("GET", "/api/counter/search", "pos")(api_search)
    route("POST", "/api/counter/sale", "pos")(api_sale)
    route("GET", "/api/counter/summary", "pos")(api_summary)
    route("GET", "/api/counter/rates", "view")(api_rates)
    route("POST", "/api/counter/rates", "rates", approve=True, label=lambda c: f"Counter rates: {len(c['body'].get('changes') or [])} items")(api_rates_set)
    route("GET", "/api/counter/rate-history", "view")(api_rate_history)
    route("GET", "/api/counter/cuts", "view")(api_cuts)
    route("POST", "/api/counter/cuts", "rates", approve=True, label="Daily cut for the counters")(api_cuts_set)
    route("GET", "/api/counter/users", "users")(api_users)
    route("POST", "/api/counter/assign", "users")(api_assign)
    route("GET", "/print/counter-receipt/(\\d+)", "pos")(print_receipt)
    route("GET", "/api/counter/settings", "pos")(api_settings)
    route("POST", "/api/counter/settings", "users")(api_settings_set)
    route("GET", "/api/purchase/item-info", "post")(api_pur_item)
    route("GET", "/api/purchase/party-info", "post")(api_pur_party)
    route("GET", "/print/counter-rates", "any")(print_rates)
    # the old POS routes follow the same rules now (user's counter, cost check)
    R = g["ROUTES"]
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(R):
        if mt == "GET" and rx.pattern == "^/api/pos/lookup$":
            R[i] = (mt, rx, perm, api_lookup, appr, lab)
        elif mt == "POST" and rx.pattern == "^/api/pos/sale$":
            R[i] = (mt, rx, perm, api_sale, appr, lab)
    try:  # safety rules for the books (see guards.py); the ERP keeps working even if they cannot load
        from erp import guards
        guards.install(g)
    except Exception as e:
        import sys
        sys.stderr.write("v8 guards not loaded: %r\n" % (e,))
    g["_ctr_installed"] = True
