"""Karvaan bot pump - the always-on task (PythonAnywhere > Tasks > Always-on tasks):

    python3 /home/yourname/karvaan/abot_pump.py

Every few seconds it asks the ERP site what to send (/api/abot/pull, with the key in erp/data/abot_key), sends those HTTPS
requests (app notifications, WhatsApp, Telegram, and the questions for the AI) and reports back how each went - for the AI the
whole answer (v18c). All the thinking is in erp/auditbot.py and erp/abotai.py on the site; this file only carries the messages.
If it stops, PythonAnywhere starts it again.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("ERP_SITE", "http://localhost:8000").rstrip("/")
KEY_FILE = os.environ.get("ERP_BOT_KEY", os.path.join(HERE, "data", "abot_key"))


def log(*a):
    sys.stdout.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a) + "\n")
    sys.stdout.flush()


def key():
    with open(KEY_FILE) as f:
        return f.read().strip()


def ask(done):
    req = urllib.request.Request(SITE + "/api/abot/pull", data=json.dumps({"done": done}).encode(),
                                 headers={"Content-Type": "application/json", "X-Abot-Key": key(), "User-Agent": "abot-pump/1"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode())


def deliver(d):
    body = base64.b64decode(d.get("body_b64") or "")
    full = bool(d.get("full"))                       # v18c: the AI's answer comes back whole
    req = urllib.request.Request(d["url"], data=body, method=d.get("method") or "POST", headers=dict(d.get("headers") or {}))
    try:
        with urllib.request.urlopen(req, timeout=float(d.get("timeout") or 30)) as r:
            return r.status, (r.read(2000000) if full else r.read(300)).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            txt = e.read(2000 if full else 300).decode("utf-8", "replace")
        except Exception:
            txt = ""
        return e.code, txt
    except Exception as e:
        return 0, repr(e)[:200]


def main():
    log("bot pump started, site", SITE)
    done, fails = [], 0
    while True:
        try:
            res = ask(done)
            done = []
            fails = 0
        except urllib.error.HTTPError as e:
            fails += 1
            log("site answered", e.code, "- waiting")
            time.sleep(min(300, 10 * fails))
            continue
        except Exception as e:
            fails += 1
            log("site not reached:", repr(e)[:200])
            time.sleep(min(300, 10 * fails))
            continue
        for d in res.get("send") or []:
            st, txt = deliver(d)
            done.append({"oid": d.get("oid"), "status": st, "text": txt})
            if not 200 <= st < 300:
                log("send failed", d.get("oid"), st, txt[:120])
        time.sleep(0.5 if done else float(res.get("wait") or 5))


if __name__ == "__main__":
    main()
