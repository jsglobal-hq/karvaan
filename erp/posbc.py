"""v14g: POS - a cashier finds an item only by its barcode (scanned, or its number typed); the owner / manager can still search by name.
The rule is in static/pos2.js; this module makes the browsers load that new pos2.js instead of the copy they keep for a week.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""

OLD = b"/ui/pos2.js?v=15.9"
NEW = b"/ui/pos2.js?v=16.8"
MORE = ((b"/ui/opening.js?v=16.1", b"/ui/opening.js?v=16.9"),)         # v14m: the bill-wise opening balances screen


def install(g):
    if g.get("_v14g_posbc"):
        return
    try:
        from . import jsguard as JG
        if not getattr(JG.page, "_v14g", False):
            orig = JG.page

            def page(headers):
                out = orig(headers)
                if isinstance(out, bytes) and OLD in out:
                    out = out.replace(OLD, NEW, 1)
                if isinstance(out, bytes):
                    for a, b in MORE:
                        out = out.replace(a, b, 1)
                return out
            page._v14g = True
            JG.page = page
    except Exception:
        pass
    g["_v14g_posbc"] = True
