"""Run once in the host's console:   python3 setup_admin.py
Creates the admin user and prints its password. Forgot the admin password?   python3 setup_admin.py reset"""
import os, secrets, sys
os.environ.setdefault("ERP_WAL", "0")
import server
from erp import auth
if len(sys.argv) > 1 and sys.argv[1] == "reset":
    pw = secrets.token_urlsafe(6); auth.set_password(server.DB, "console", "admin", pw)
    print("Admin password reset. Login: admin   Password:", pw)
else:
    pw = auth.ensure_admin(server.DB)
    print("Admin created. Login: admin   Password:", pw) if pw else print("Users already exist. To reset the admin password run: python3 setup_admin.py reset")
