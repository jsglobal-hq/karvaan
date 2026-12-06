"""v12y: a user can have several roles; he can do everything any of his roles can do.
Each role stays on its own (no mixed roles). The final approval is its own role "Final approval" (approver): the manager no
longer approves by himself. A user with several roles is stored as e.g. "manager+accountant" (in the order of the role list).
Owner / admin already have everything, so ticking them with other roles keeps just owner / admin.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
from .db import ErpError, audit, setting, set_setting
from . import auth

_G = {}
SEP = "+"


def _db():
    return _G["DB"]


def base_roles():
    return [r for r in auth.ROLE_ORDER if SEP not in r]


def parts(role):
    return [x for x in str(role or "").split(SEP) if x]


def has(role, name):
    return name in parts(role)


def title(r):
    t = auth.ROLE_TEXT.get(r, r)
    return t.split(":", 1)[0].strip() if ":" in t else r


def canon(roles):
    """A list (or "a+b") of roles -> one stored role name."""
    if isinstance(roles, str):
        roles = parts(roles)
    base = base_roles()
    got = []
    for r in roles or []:
        r = str(r or "").strip().lower()
        if not r:
            continue
        if r not in base:
            raise ErpError("Unknown role: " + r)
        if r not in got:
            got.append(r)
    if not got:
        raise ErpError("Tick at least one role")
    for top in ("owner", "admin"):                 # they can do everything already
        if top in got:
            return top
    got.sort(key=base.index)
    name = SEP.join(got)
    register(name)
    return name


def register(name):
    """Make the permissions of a role made of several roles (the union of their permissions)."""
    if SEP not in name:
        return name
    ps = parts(name)
    perms = set()
    for p in ps:
        if p not in auth.ROLES or SEP in p:
            raise ErpError("Unknown role: " + p)
        perms |= auth.ROLES[p]
    auth.ROLES[name] = perms
    auth.ROLE_TEXT[name] = " + ".join(title(p) for p in ps)
    return name


def setup_roles():
    R = auth.ROLES
    auth.ALL.add("approve")
    R["approver"] = {"view", "reports", "approve"}
    auth.ROLE_TEXT["approver"] = "Final approval: approves the entries after the accountant's check (Nothing goes into the books before it)"
    if "manager" in R:
        R["manager"].discard("approve")
        auth.ROLE_TEXT["manager"] = "Manager: all entries, rates, all reports and audit (his entries wait for the final approval)"
    o = auth.ROLE_ORDER
    if "approver" not in o:
        o.insert(o.index("admin") + 1 if "admin" in o else 0, "approver")
    for old in ("acct_manager",):                  # v12x mixed role: replaced by ticking Manager + Accountant
        R.pop(old, None)
        auth.ROLE_TEXT.pop(old, None)
        if old in o:
            o.remove(old)
    try:
        from . import mywork as MW
        MW.ROLE_SKIP.pop("acct_manager", None)
    except Exception:
        pass


def migrate(db):
    """Once: v12x 'acct_manager' -> manager + accountant; a manager keeps his approval as manager + final approval."""
    if setting(db, "roles_v12y", "") == "1":
        return
    for u in db.execute("SELECT username, role FROM user").fetchall():
        new = None
        if u["role"] == "acct_manager":
            new = canon(["manager", "accountant"])
        elif u["role"] == "manager":
            new = canon(["approver", "manager"])
        if new:
            db.execute("UPDATE user SET role=? WHERE username=?", (new, u["username"]))
            audit(db, "system", "user.role", "%s %s -> %s (roles can now be ticked)" % (u["username"], u["role"], new))
    set_setting(db, "roles_v12y", "1")
    db.commit()


# ---------------------------------------------------------------- wraps
def _create_wrap(orig):
    def create_user(db, actor, username, password, role, full_name=""):
        return orig(db, actor, username, password, canon(role) if role not in auth.ROLES or SEP in str(role) else role, full_name)
    create_user._v12y = True
    return create_user


def _set_wrap(orig):
    def set_role(db, actor, username, role):
        return orig(db, actor, username, canon(role) if role not in auth.ROLES or SEP in str(role) else role)
    set_role._v12y = True
    return set_role


def _token_wrap(orig):
    def user_from_token(db, tok):
        u = orig(db, tok)
        if u and SEP in (u.get("role") or "") and u["role"] not in auth.ROLES:
            try:
                register(u["role"])
            except ErpError:
                pass
        return u
    user_from_token._v12y = True
    return user_from_token


# ---------------------------------------------------------------- routes
def api_set(ctx):
    from urllib.parse import unquote
    name = unquote(ctx["m"].group(1))
    roles = (ctx.get("body") or {}).get("roles") or []
    auth.set_role(_db(), ctx["user"]["username"], name, canon(roles))
    r = _db().execute("SELECT role FROM user WHERE username=?", (name.lower(),)).fetchone()
    return {"ok": True, "role": r["role"] if r else ""}


def install(g):
    if g.get("_v12y_roles"):
        return
    db = g["DB"]
    _G["DB"] = db
    setup_roles()
    for r in db.execute("SELECT DISTINCT role FROM user").fetchall():
        if SEP in (r[0] or ""):
            try:
                register(r[0])
            except ErpError:
                pass
    migrate(db)
    if not getattr(auth.create_user, "_v12y", False):
        auth.create_user = _create_wrap(auth.create_user)
    if not getattr(auth.set_role, "_v12y", False):
        auth.set_role = _set_wrap(auth.set_role)
    if not getattr(auth.user_from_token, "_v12y", False):
        auth.user_from_token = _token_wrap(auth.user_from_token)
    g["route"]("POST", "/api/users/([^/]+)/roles", "users")(api_set)
    from .counters import ui_file                    # v13a: the menu of a narrow job (order taker, godown) shows only its screens
    g["route"]("GET", "/ui/(scope\\.js)")(ui_file)
    g["_v12y_roles"] = True
