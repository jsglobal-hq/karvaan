"""Users, password hashing, sessions, role permissions."""
import hashlib, os, secrets, datetime as dt
from .db import ErpError, audit

ALL = {"view", "post", "master", "reports", "import", "users", "void", "lock", "backup", "pos", "approve", "rates", "audit", "grn", "barcode", "stock"}
ROLES = {
    "owner": set(ALL),                                                      # everything, final say
    "admin": set(ALL),                                                      # same as owner (first user)
    "manager": ALL - {"users", "lock", "backup"},                           # approves entries, changes rates
    "accountant": {"view", "post", "master", "reports", "void", "grn", "barcode", "stock", "rates", "pos"},   # entries and rate changes wait for approval
    "store": {"view", "grn", "barcode", "stock"},                           # godown: GRN, barcodes, transfers
    "staff": {"view", "post", "pos"},
    "cashier": {"pos"},                                                     # only the POS counter
    "viewer": {"view", "reports"},
}
ROLE_TEXT = {"owner": "Owner: everything, final approval", "admin": "Admin (owner): everything", "manager": "Manager: approves entries, changes rates, all reports",
             "accountant": "Accountant: makes all entries, they wait for approval", "store": "Store keeper: GRN (goods received), barcodes, godown transfer",
             "staff": "Staff: basic entries", "cashier": "Cashier: POS counter only", "viewer": "Viewer: can only see reports"}
ROLE_ORDER = ["owner", "admin", "manager", "accountant", "store", "cashier", "staff", "viewer"]

def _hash(pw, salt=None):
    salt = salt or secrets.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 120_000).hex()

def _check(pw, stored):
    salt = stored.split("$", 1)[0]
    return secrets.compare_digest(_hash(pw, salt), stored)

def create_user(db, actor, username, password, role, full_name=""):
    if role not in ROLES: raise ErpError("Role must be one of: " + ", ".join(ROLE_ORDER))
    username = (username or "").strip().lower()
    if not username: raise ErpError("Username is required")
    if len(password or "") < 6: raise ErpError("Password must be at least 6 characters")
    if db.execute("SELECT 1 FROM user WHERE username=?", (username,)).fetchone(): raise ErpError("Username already exists")
    db.execute("INSERT INTO user(username,pw,role,full_name) VALUES(?,?,?,?)", (username, _hash(password), role, full_name))
    audit(db, actor, "user.create", f"{username} {role}"); db.commit()

def set_password(db, actor, username, password):
    if len(password or "") < 6: raise ErpError("Password must be at least 6 characters")
    name = (username or "").strip().lower()
    if not db.execute("SELECT 1 FROM user WHERE username=?", (name,)).fetchone(): raise ErpError("User not found")
    db.execute("UPDATE user SET pw=? WHERE username=?", (_hash(password), name))
    logout_everywhere(db, name)                                             # v12: a new password logs the user out on every device
    audit(db, actor, "user.password", name); db.commit()

def logout_everywhere(db, username):
    """v12: delete every login (session) of this user: all computers, laptops and phones."""
    name = (username or "").strip().lower()
    n = db.execute("SELECT COUNT(*) FROM session WHERE user_id IN (SELECT id FROM user WHERE username=?)", (name,)).fetchone()[0]
    db.execute("DELETE FROM session WHERE user_id IN (SELECT id FROM user WHERE username=?)", (name,))
    try: db.execute("DELETE FROM user_activity WHERE username=?", (name,))
    except Exception: pass
    return n

def set_active(db, actor, username, active):
    if username.lower() == actor and not active: raise ErpError("You cannot disable your own user")
    db.execute("UPDATE user SET active=? WHERE username=?", (int(bool(active)), username.lower()))
    if not active:
        db.execute("DELETE FROM session WHERE user_id IN (SELECT id FROM user WHERE username=?)", (username.lower(),))
    audit(db, actor, "user.active", f"{username} {active}"); db.commit()

def set_role(db, actor, username, role):
    if role not in ROLES: raise ErpError("Unknown role")
    u = db.execute("SELECT * FROM user WHERE username=?", (username.lower(),)).fetchone()
    if not u: raise ErpError("User not found")
    if username.lower() == actor and role not in ("owner", "admin"): raise ErpError("You cannot take away your own owner rights")
    db.execute("UPDATE user SET role=? WHERE username=?", (role, username.lower()))
    db.execute("DELETE FROM session WHERE user_id=?", (u["id"],))
    audit(db, actor, "user.role", f"{username} {u['role']} -> {role}"); db.commit()

STANDARD = [("manager", "manager", "Manager"), ("accountant", "accountant", "Accountant"), ("store", "store", "Store keeper"),
            ("counter1", "cashier", "Counter 1"), ("counter2", "cashier", "Counter 2"), ("counter3", "cashier", "Counter 3")]

def create_standard(db, actor):
    """Owner presses one button: the usual users are made with random passwords, shown once."""
    out = []
    for name, role, full in STANDARD:
        if db.execute("SELECT 1 FROM user WHERE username=?", (name,)).fetchone(): continue
        pw = secrets.token_urlsafe(6)
        create_user(db, actor, name, pw, role, full)
        out.append({"username": name, "role": role, "password": pw})
    return out

def login(db, username, password, hours=12):
    name = (username or "").strip().lower()
    fails = db.execute("SELECT COUNT(*) FROM audit WHERE action='login.fail' AND username=? AND ts >= datetime('now','-15 minutes')", (name,)).fetchone()[0]
    if fails >= 8: raise ErpError("Too many wrong passwords. Wait 15 minutes and try again.")
    u = db.execute("SELECT * FROM user WHERE username=? AND active=1", (name,)).fetchone()
    if not u or not _check(password or "", u["pw"]):
        audit(db, name or "?", "login.fail"); db.commit(); raise ErpError("Wrong username or password")
    tok = secrets.token_urlsafe(24)
    db.execute("INSERT INTO session(token,user_id,expires) VALUES(?,?,?)", (tok, u["id"], (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=hours)).isoformat()))
    audit(db, u["username"], "login"); db.commit()
    return tok, {"username": u["username"], "role": u["role"], "full_name": u["full_name"]}

def user_from_token(db, tok):
    if not tok: return None
    r = db.execute("SELECT u.username,u.role,u.full_name,s.expires FROM session s JOIN user u ON u.id=s.user_id WHERE s.token=? AND u.active=1", (tok,)).fetchone()
    if not r or r["expires"] < dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).isoformat(): return None
    return {"username": r["username"], "role": r["role"], "full_name": r["full_name"]}

def logout(db, tok):
    db.execute("DELETE FROM session WHERE token=?", (tok,)); db.commit()

def can(user, perm):
    return bool(user) and perm in ROLES.get(user["role"], ())

def list_users(db):
    return [dict(r) for r in db.execute("SELECT username, role, full_name, active FROM user ORDER BY username")]

def ensure_admin(db):
    """First run: create admin with a random password and return it (shown once on screen)."""
    if db.execute("SELECT 1 FROM user").fetchone(): return None
    pw = secrets.token_urlsafe(6)
    create_user(db, "system", "admin", pw, "admin", "Administrator")
    return pw
