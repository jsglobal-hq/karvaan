# Hosting the public demo

The public demo runs at https://karvaan.imatched.net with the Linux server setup below.

The live demo is a normal Karvaan install that runs the sample shop from `tools/demo_data.py` with `KARVAAN_DEMO=1`.
In demo mode the login page shows the demo username and password, and the writes that would lock other visitors out
(passwords, users, the books lock date, sync and file imports) are turned off. Everything else works.

## On your own Linux server (systemd and Caddy)

The files are in `deploy/demo/`. On an Ubuntu or Debian server that already runs [Caddy](https://caddyserver.com):

```bash
git clone https://github.com/jsglobal-hq/karvaan.git /tmp/karvaan
sudo bash /tmp/karvaan/deploy/demo/install.sh demo.example.com
```

Point `demo.example.com` (your own name) at the server first; Caddy then gets the HTTPS certificate by itself.
The demo listens only on `127.0.0.1:8711`. Every hour a timer takes the newest code from GitHub and restarts the demo,
which rebuilds the sample shop.

## On a free PythonAnywhere account

The sample shop is rebuilt every night. It costs nothing.

1. Make a free **Beginner** account on pythonanywhere.com (the username becomes `username.pythonanywhere.com`).
2. Open a **Bash console** and run:

   ```bash
   git clone https://github.com/jsglobal-hq/karvaan.git
   cd karvaan && bash tools/demo_reset.sh
   ```

3. **Web** tab > **Add a new web app** > **Manual configuration** > the newest Python.
   Open the **WSGI configuration file** link, replace everything in it with (put your username in):

   ```python
   import os, sys
   os.environ["ERP_DB"] = "/home/username/karvaan/data/demo.db"
   os.environ["KARVAAN_DEMO"] = "1"
   sys.path.insert(0, "/home/username/karvaan")
   from wsgi import application
   ```

   Save, then press **Reload** on the Web tab.
4. **Tasks** tab > a daily scheduled task: `bash /home/username/karvaan/tools/demo_reset.sh`
5. Free web apps sleep after three months: press **Run until 3 months from today** on the Web tab now and then.

Visitors log in as **demo / demo1234**. Every name and number in the demo is invented.
