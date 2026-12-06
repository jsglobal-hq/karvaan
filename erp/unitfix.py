"""v17pw5: the admin puts right the unit / weight of an item whose stock is already counted in another unit than its label
(Manesh, 04-11-2026: RICE ATTA 40KG was labelled "bag of 40 kg" but is bought, counted and sold by the kg, so a bill of
600 kg showed 24,000 kg and its delivery fare would be 40 times too much).
Only the label changes (unit, weight per unit, and the name when given): quantities, rates, costs and values stay as they are,
so it is only for an item whose entries are already in the new unit. Admin / owner only; written in the audit.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
from .db import ErpError, audit

UNITS = ("bag", "kg", "piece", "carton", "tin", "packet")


def unit_fix(db, user, item_id, unit, weight_kg, name=None):
    it = db.execute("SELECT * FROM item WHERE id=?", (int(item_id),)).fetchone()
    if not it:
        raise ErpError("Item not found")
    unit = str(unit or "").strip()
    if unit not in UNITS:
        raise ErpError("Unit must be one of: " + ", ".join(UNITS))
    try:
        w = float(weight_kg)
    except (TypeError, ValueError):
        raise ErpError("Weight must be a number")
    if w < 0:
        raise ErpError("Weight cannot be negative")
    w = int(w) if w == int(w) else round(w, 3)
    nm = " ".join(str(name or it["name"]).split())
    if not nm:
        raise ErpError("Name is required")
    if db.execute("SELECT 1 FROM item WHERE id<>? AND lower(name)=lower(?) AND lower(COALESCE(brand,''))=lower(?) AND unit=? AND weight_kg=?",
                  (it["id"], nm, it["brand"] or "", unit, w)).fetchone():
        raise ErpError("Another item already has this name, unit and weight")
    old = "%s | %s | %s" % (it["name"], it["unit"], it["weight_kg"])
    db.execute("UPDATE item SET name=?, unit=?, weight_kg=? WHERE id=?", (nm, unit, w, it["id"]))
    audit(db, user, "item.unit_fix", "%s: %s -> %s | %s | %s (quantities already in %s)" % (it["id"], old, nm, unit, w, unit))
    db.commit()
    return {"ok": True, "item_id": it["id"], "old": old, "name": nm, "unit": unit, "weight_kg": w}


def api_unit_fix(ctx):
    u = ctx.get("user") or {}
    if not any(p in ("owner", "admin") for p in str(u.get("role") or "").split("+")):
        raise ErpError("Yeh sirf admin kar sakta hai")
    b = ctx.get("body") or {}
    return unit_fix(_G["g"]["DB"], u.get("username"), b.get("item_id"), b.get("unit"), b.get("weight_kg"), b.get("name"))


_G = {}


def install(g):
    if g.get("_v17pw5_unitfix"):
        return
    g["_v17pw5_unitfix"] = True
    _G["g"] = g
    g["route"]("POST", "/api/invedit/unit-fix", "import")(api_unit_fix)
