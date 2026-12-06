# Hosting the public demo

The live demo is a normal Karvaan install that runs the sample shop from `tools/demo_data.py` and rebuilds it every night.
It costs nothing on a free PythonAnywhere account.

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
   sys.path.insert(0, "/home/username/karvaan")
   from wsgi import application
   ```

   Save, then press **Reload** on the Web tab.
4. **Tasks** tab > a daily scheduled task: `bash /home/username/karvaan/tools/demo_reset.sh`
5. Free web apps sleep after three months: press **Run until 3 months from today** on the Web tab now and then.

Visitors log in as **demo / demo1234**. Every name and number in the demo is invented.
