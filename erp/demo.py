"""Public demo mode. Start the server with KARVAAN_DEMO=1 (tools/docker_start.sh and deploy/demo/ do this).
- The login page shows the demo username and password and fills them in.
- After log in a small note says this is a shared demo shop that resets, with a link to the code.
- Writes that would lock other visitors out or reach outside the demo are turned off:
  passwords, users, sign-out / lock of other users, the books lock date, sync with other servers and file imports.
Everything else (bills, the register, stock, reports, settings) works; the demo data is rebuilt on a timer.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import json
import os
import re

ON = os.environ.get("KARVAAN_DEMO") == "1"
USER = os.environ.get("KARVAAN_DEMO_USER", "demo")
PASSWORD = os.environ.get("KARVAAN_DEMO_PASSWORD", "demo1234")
RESETS = os.environ.get("KARVAAN_DEMO_RESETS", "every hour")
CODE_URL = "https://github.com/jsglobal-hq/karvaan"

# POST routes turned off in the demo (matched against the start of each route's path)
BLOCK = re.compile(r"^/api/(password/|users|security/|sync/|import/|v11/import|lock$)")
MESSAGE = "This is turned off in the public demo, so every visitor can keep using it. Install Karvaan to try it."

JS = r"""(function () {
  var D = document, K = window.KARVAAN_DEMO || {};
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function css() {
    if (D.getElementById('kv-demo-css')) return;
    var s = D.createElement('style'); s.id = 'kv-demo-css';
    s.textContent = '.kv-demo{background:#fff7e0;border:1px solid #f0d58a;color:#5c4400;border-radius:10px;padding:10px 12px;margin:0 0 14px;font-size:13.5px;line-height:1.45}' +
      '.kv-demo code{background:#fff;border:1px solid #ecd9a4;border-radius:5px;padding:0 5px;font-size:13px}' +
      '#kv-demo-pill{position:fixed;left:10px;bottom:44px;z-index:9000;background:#1f3a5f;color:#fff;border-radius:999px;padding:6px 8px 6px 12px;font:12.5px system-ui,sans-serif;box-shadow:0 2px 8px rgba(0,0,0,.25);display:flex;gap:8px;align-items:center}' +
      '#kv-demo-pill a{color:#ffd27a}#kv-demo-pill button{background:transparent;border:0;color:#fff;cursor:pointer;font-size:14px;padding:0 4px}' +
      '@media print{#kv-demo-pill{display:none}}';
    D.head.appendChild(s);
  }
  function login() {
    var v = D.getElementById('se-view'), u = D.getElementById('se-u'), p = D.getElementById('se-p');
    if (!v || !u || !p || D.getElementById('kv-demo')) return;
    css();
    var n = D.createElement('div'); n.id = 'kv-demo'; n.className = 'kv-demo';
    n.innerHTML = '<b>Public demo</b><div>The username and password are filled in. Just press Log in.</div>' +
      '<div>Everyone shares this sample shop. It resets ' + esc(K.r) + '.</div><div><code>' + esc(K.u) + '</code> / <code>' + esc(K.p) + '</code></div>';
    v.insertBefore(n, v.firstChild);
    if (!u.value) u.value = K.u;
    if (!p.value) p.value = K.p;
  }
  function pill() {
    if (D.getElementById('se-login') || D.getElementById('kv-demo-pill') || !D.body) return;
    try { if (sessionStorage.getItem('kv_demo_pill') === '0') return; } catch (e) { /* storage off */ }
    css();
    var b = D.createElement('div'); b.id = 'kv-demo-pill';
    b.innerHTML = '<span><span>Demo shop, resets ' + esc(K.r) + '.</span> <a href="' + esc(K.c) + '" target="_blank" rel="noopener">Get Karvaan</a></span><button type="button" aria-label="Close">&times;</button>';
    b.querySelector('button').onclick = function () { b.remove(); try { sessionStorage.setItem('kv_demo_pill', '0'); } catch (e) { /* storage off */ } };
    D.body.appendChild(b);
  }
  function tick() { login(); pill(); }
  new MutationObserver(tick).observe(D.documentElement, { childList: true, subtree: true });
  if (D.readyState === 'loading') D.addEventListener('DOMContentLoaded', tick); else tick();
})();"""


def _blocked(ctx):
    from .db import ErpError
    raise ErpError(MESSAGE)


def install(g):
    if not ON or g.get("_kv_demo"):
        return
    routes = g.get("ROUTES") or []
    for i, (mt, rx, perm, fn, appr, lab) in enumerate(list(routes)):
        if mt == "POST" and BLOCK.match(rx.pattern.lstrip("^").rstrip("$")):
            routes[i] = (mt, rx, perm, _blocked, None, lab)
    try:
        from . import jsguard as JG
        orig = JG.page
        tag = ("<script>window.KARVAAN_DEMO=" + json.dumps({"u": USER, "p": PASSWORD, "r": RESETS, "c": CODE_URL}) +
               ";</script><script>" + JS + "</script></body>").encode("utf-8")

        def page(headers):
            out = orig(headers)
            if isinstance(out, bytes) and b"</body>" in out and b"KARVAAN_DEMO" not in out:
                out = out.replace(b"</body>", tag, 1)
            return out
        JG.page = page
    except Exception:
        pass
    g["_kv_demo"] = True
