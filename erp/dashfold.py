"""v18x: the admin dashboard in headings - each part shows its heading (and a one-line summary); the arrow opens the details.
Manesh, 29-11-2026: "dashboard kafi load krta hai admin ka usmein sare functions screen ko aghe peeche krrhe hain yaa to functions
ko heading dedo arrow dabane se detailed khule taake screen zyada scroll nhi krni prhe aur ek jgah tiki rahe".
- The page gets one small script (inline, at the end of the page): on the dashboard only, every part (Today, This month, Money
  and stock, Cheque reminders, Live now, User security, Overdue customers, ...) becomes a heading with an arrow; a closed part
  shows its key figures in one line and takes no room, so the parts that refresh no longer move the screen.
- v18x2: the dashboard shows at once, when its parts have loaded (hidden till then; v18x4: at most 25 s).
- v18x3: when the ERP builds the open dashboard again by itself (about once a minute when bills come in), the screen on view
  stays still and the new one takes its place in one go when it is ready - the parts no longer go and come back.
- v18x4: "ready" is the dashboard's own build finished (with the parts of last time back), not the ERP's "Processing: Done",
  which My work's minute check kept at Loading.
- v18x4 (server): My work's minute check (badge count) and the bot keep the slow kinds of work (smart audit, goods not
  purchased, order now, aging: 27-33 s together for the admin, every minute) for 10 minutes; the My work page itself is fresh.
- v18x5: one dashboard build asked for /api/dashboard three times in a row (~3 s each); a repeat within 5 s reuses the answer.
- v18x6: the dashboard's parts asked for their figures one after another (~19 s); the requests of the last build are now
  sent all at once when a build starts (learned on each browser, only the dashboard's own requests).
- Open by default: Today and Quick actions. What each person opens or closes is kept in his own browser.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md)."""
import sys

JS = '(function () {\n  /* v18x: the admin dashboard as headings - each part shows its heading (and a one-line summary); the arrow opens it.\n     Manesh, 29-11-2026: "dashboard kafi load krta hai ... sare functions screen ko aghe peeche krrhe hain ... functions ko heading\n     dedo arrow dabane se detailed khule taake screen zyada scroll nhi krni prhe aur ek jgah tiki rahe".\n     A closed part does not take room, so the parts that refresh (Live now every 15 s, User security, ...) no longer push the\n     screen up and down. What is open or closed is kept on this browser. Only the dashboard (#d17u) is touched. */\n  if (window.__dfold) return;\n  window.__dfold = 1;\n  var W = window, D = document, KEY = \'dfold.v1\', ST = {};\n  try { ST = JSON.parse(localStorage.getItem(KEY) || \'{}\') || {}; } catch (e) { ST = {}; }\n  function save() { try { localStorage.setItem(KEY, JSON.stringify(ST)); } catch (e) {} }\n  var OPEN_DEF = { \'h-today\': 1, \'c-quick-actions\': 1 };\n  function isOpen(k) { return Object.prototype.hasOwnProperty.call(ST, k) ? !!ST[k] : !!OPEN_DEF[k]; }\n  var css = D.createElement(\'style\');\n  css.textContent = [\n    \'.df-card.df-shut > :not(:first-child){display:none!important}\',\n    \'.df-card > :first-child{cursor:pointer;position:relative;padding-right:30px!important;user-select:none}\',\n    \'.df-card > :first-child::after,.df-h::after{content:"\\\\25BE";position:absolute;right:8px;top:50%;transform:translateY(-50%);font-size:18px;line-height:1;color:#64748b}\',\n    \'.df-card.df-shut > :first-child::after,.df-h.df-shut::after{content:"\\\\25B8"}\',\n    \'.df-h{cursor:pointer;position:relative;padding:8px 30px 8px 10px!important;margin:10px 0 6px!important;background:#fff;border:1px solid #e2e8f0;border-radius:8px;user-select:none}\',\n    \'.df-hid{display:none!important}\',\n    \'.df-sum{display:block;font-size:12px;font-weight:400;color:#475569;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;text-transform:none;letter-spacing:0}\',\n    \'.df-card.df-shut{padding-bottom:12px}\',\n    \'#d17u,main{overflow-anchor:auto}\',\n    \'main.df-wait{visibility:hidden}\',\n    \'main.df-off{position:absolute!important;left:-30000px!important;top:0!important;visibility:hidden!important;pointer-events:none!important}\',\n    \'.df-ld{position:fixed;left:50%;top:45%;transform:translate(-50%,-50%);background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px 22px;font:14px system-ui,sans-serif;color:#334155;box-shadow:0 4px 18px rgba(0,0,0,.08);z-index:50}\'\n  ].join(\'\\n\');\n  (D.head || D.documentElement).appendChild(css);\n\n  function slug(s) { return String(s || \'\').toLowerCase().replace(/[^a-z0-9]+/g, \'-\').replace(/^-|-$/g, \'\').slice(0, 40); }\n  function firstText(el) {\n    var f = el && el.firstElementChild; if (!f) return \'\';\n    var b = f.matches(\'h1,h2,h3,h4\') ? f : (f.querySelector(\'h3,h2,b,strong\') || f);\n    return (b.textContent || \'\').trim().split(\'\\n\')[0];\n  }\n  function idOf(el) { return el.id || el.getAttribute(\'data-dfid\') || \'\'; }\n  function keyCard(el) { var i = idOf(el); return i ? \'id-\' + i : \'c-\' + slug(firstText(el)); }\n  function keyH(h) {\n    var t = \'\';\n    for (var n = h.firstChild; n; n = n.nextSibling) { if (n.nodeType === 3) { t += n.textContent; } else break; }\n    t = (t || h.textContent || \'\').split(\'·\')[0];\n    return \'h-\' + slug(t);\n  }\n  var PICK = [/sale/i, /gross profit/i, /net profit/i, /cash (in|on) hand/i, /cash (at|in) (counter|register)/i, /^bank/i, /customers owe/i, /we owe/i, /(stock|inventory) value/i];\n  function summary(stats) {\n    var out = [];\n    PICK.forEach(function (rx) {\n      if (out.length >= 4) return;\n      for (var i = 0; i < stats.length; i++) {\n        if (rx.test(stats[i][0]) && out.indexOf(stats[i]) < 0) { out.push(stats[i]); break; }\n      }\n    });\n    return out.map(function (s) {\n      var lab = s[0].replace(/\\b(today|this month)\\b/ig, \'\').replace(/\\(.*?\\)/g, \'\').replace(/\\s+/g, \' \').trim();\n      return lab + \' \' + s[1];\n    }).join(\' · \');\n  }\n  var busy = false;\n  function apply() {\n    if (busy) return;\n    busy = true;\n    try {\n      var root = D.getElementById(\'d17u\');\n      if (root) applyOn(root, root.closest(\'main\') || root.parentNode);\n      var z = frz && frz.querySelector(\'[data-dfid="d17u"]\');\n      if (z) applyOn(z, frz);\n    } finally {\n      busy = false;\n    }\n  }\n  function applyOn(root, main) {\n    try {\n      var cand = [].slice.call(main.children).concat([].slice.call(root.children));\n      cand.forEach(function (el) {\n        if (el === root || /^H[1-4]$/.test(el.tagName)) return;\n        var isCard = el.classList.contains(\'card\') || /^(usec|adlive|pqrem|wk-dash|dch-today|dch-month)$/.test(idOf(el));\n        if (!isCard || !el.firstElementChild || el.children.length < 2) return;\n        var k = el.getAttribute(\'data-dfk\') || keyCard(el);      // the first key stays (the heading may be translated later)\n        if (el.getAttribute(\'data-dfk\') !== k) el.setAttribute(\'data-dfk\', k);\n        if (!el.classList.contains(\'df-card\')) el.classList.add(\'df-card\');\n        var shut = !isOpen(k);\n        if (el.classList.contains(\'df-shut\') !== shut) el.classList.toggle(\'df-shut\', shut);\n      });\n      var cur = null, groups = [];\n      [].slice.call(root.children).forEach(function (el) {\n        if (el.tagName === \'H3\') {\n          cur = { h: el, k: el.getAttribute(\'data-dfk\') || keyH(el), stats: [] };\n          groups.push(cur);\n          if (el.getAttribute(\'data-dfk\') !== cur.k) el.setAttribute(\'data-dfk\', cur.k);\n          if (!el.classList.contains(\'df-h\')) el.classList.add(\'df-h\');\n          var s = !isOpen(cur.k);\n          if (el.classList.contains(\'df-shut\') !== s) el.classList.toggle(\'df-shut\', s);\n          return;\n        }\n        if (!cur || el.classList.contains(\'df-card\')) return;\n        var hid = !isOpen(cur.k);\n        if (el.classList.contains(\'df-hid\') !== hid) el.classList.toggle(\'df-hid\', hid);\n        [].forEach.call(el.querySelectorAll(\'.stat\'), function (st) {\n          var a = st.querySelector(\'span\'), b = st.querySelector(\'b\');\n          if (a && b) cur.stats.push([a.textContent.trim(), b.textContent.trim()]);\n        });\n      });\n      groups.forEach(function (g) {\n        var sum = g.h.querySelector(\'.df-sum\');\n        var txt = summary(g.stats);\n        if (!sum) { sum = D.createElement(\'span\'); sum.className = \'df-sum\'; g.h.appendChild(sum); }\n        if (sum.textContent !== txt) sum.textContent = txt;\n        var disp = isOpen(g.k) || !txt ? \'none\' : \'\';\n        if (sum.style.display !== disp) sum.style.display = disp;\n      });\n    } catch (e) {\n      if (window.console) console.log(\'dashfold\', e);\n    }\n  }\n  /* v18x2 (Manesh 29-11: "abhi bhi rkh rkh ke load horrha hai ye khtm kro seedha ek bar screen load hoke khule"): when the dashboard\n     opens, it stays hidden (a small "khul raha hai" note shows) until its parts have loaded - the ERP\'s own "Processing" says Done\n     and nothing has changed for half a second - and then shows at once. At most 8 seconds. */\n  var waiting = false, wasDash = false, waitT = null, maxT = null, ld = null;\n  function mainEl() { return D.getElementById(\'main\') || D.querySelector(\'main\'); }\n  function isDash() {\n    var m = mainEl(), f = m && m.firstElementChild;\n    return !!(f && f.tagName === \'H2\' && /^\\s*Dashboard\\s*$/.test(f.textContent || \'\'));\n  }\n  function netBusy() {\n    var p = D.getElementById(\'cf-pr\'), t = p ? (p.textContent || \'\') : \'\';\n    return !!p && !/Done/i.test(t);\n  }\n  /* v18x4: "ready" no longer waits for the ERP\'s "Processing: Done" - My work\'s own check (every minute) keeps it at Loading\n     most of the time. Ready = the dashboard\'s own build (SCREENS.dash, with every part it waits for) has finished, and the parts\n     that were on the screen last time are there again (a part still missing is given 2.5 seconds more). */\n  var CYC = null, KEYS = \'dfold.keys\';\n  function keysNow() {\n    var m = D.getElementById(\'main\'), o = {};\n    if (m) [].forEach.call(m.querySelectorAll(\'[data-dfk]\'), function (e) { o[e.getAttribute(\'data-dfk\')] = 1; });\n    return o;\n  }\n  function savedKeys() { try { return JSON.parse(localStorage.getItem(KEYS) || \'[]\') || []; } catch (e) { return []; } }\n  function saveKeysSoon() {\n    setTimeout(function () {\n      if (!isDash() || waiting || frz) return;\n      try { localStorage.setItem(KEYS, JSON.stringify(Object.keys(keysNow()))); } catch (e) {}\n    }, 4000);\n  }\n  function allThere(exp) {\n    var o = keysNow();\n    for (var i = 0; i < (exp || []).length; i++) if (!o[exp[i]]) return false;\n    return true;\n  }\n  function ready(exp) {\n    if (!CYC) return !netBusy();\n    if (CYC.failed) return true;\n    if (!CYC.settled) return false;\n    return allThere(exp) || Date.now() - CYC.at > 2500;\n  }\n  function kick() { if (waiting) bump(); if (frz) bumpF(); }\n  function reveal() {\n    waiting = false; clearTimeout(waitT); clearTimeout(maxT);\n    var m = mainEl(); if (m) m.classList.remove(\'df-wait\');\n    if (ld && ld.parentNode) ld.parentNode.removeChild(ld);\n    saveKeysSoon();\n  }\n  function bump() {\n    clearTimeout(waitT);\n    waitT = setTimeout(function () { if (!ready(savedKeys())) { bump(); return; } reveal(); }, 300);\n  }\n  function startWait() {\n    var m = mainEl(); if (!m) return;\n    waiting = true; m.classList.add(\'df-wait\');\n    if (!ld) { ld = D.createElement(\'div\'); ld.className = \'df-ld\'; ld.textContent = \'Opening the dashboard\\u2026\'; }\n    if (!ld.parentNode) D.body.appendChild(ld);\n    clearTimeout(maxT); maxT = setTimeout(reveal, 25000);\n    bump();\n  }\n  /* v18x3 (Manesh 29-11: "ek br khul rhi hain cheezein to fr load kyun horrhi hai br br screen pe jarrhi hain arrhi hain"): the ERP\n     itself (live.js) builds an open dashboard again about once a minute when new bills come in, and each time the parts went\n     off the screen and came back one by one. Now the screen on view stays still (a copy of it) while the new one is made out\n     of sight, and the new one takes its place in one go when it is ready (v18x4 "ready" above; at most 60 seconds).\n     The copy has no ids, so the ERP\'s own code only ever finds the real screen. */\n  var frz = null, frzReal = null, frzW = \'\', frzT = null, frzMax = null, frzKeys = [], MIR = {}, mirCss = null;\n  function escRx(s) { return s.replace(/[.*+?^${}()|[\\]\\\\]/g, \'\\\\$&\'); }\n  function mirror(ids) {\n    var add = ids.filter(function (id) { return id && !MIR[id]; });\n    if (!add.length) return;\n    add.forEach(function (id) { MIR[id] = 1; });\n    var rx = new RegExp(\'#(\' + add.map(escRx).join(\'|\') + \')(?![\\\\w-])\', \'g\'), out = [];\n    [].forEach.call(D.styleSheets, function (ss) {\n      var rs;\n      try { rs = ss.cssRules; } catch (e) { return; }\n      [].forEach.call(rs || [], function (r) {\n        var s = r.selectorText;\n        if (!s || s.indexOf(\'#\') < 0) return;\n        rx.lastIndex = 0;\n        if (!rx.test(s)) return;\n        rx.lastIndex = 0;\n        out.push(s.replace(rx, \'#main.df-frz [data-dfid="$1"]\') + \'{\' + r.style.cssText + \'}\');\n      });\n    });\n    if (!out.length) return;\n    if (!mirCss) { mirCss = D.createElement(\'style\'); (D.head || D.documentElement).appendChild(mirCss); }\n    mirCss.textContent += out.join(\'\\n\') + \'\\n\';\n  }\n  function freeze() {\n    var m = D.getElementById(\'main\');\n    if (!m || !m.parentNode) return;\n    if (frz) { bumpF(); return; }\n    var c = m.cloneNode(true), ids = [];\n    [].forEach.call(c.querySelectorAll(\'[id]\'), function (e) { ids.push(e.id); e.setAttribute(\'data-dfid\', e.id); e.removeAttribute(\'id\'); });\n    var a = m.querySelectorAll(\'input,select,textarea,canvas\'), b = c.querySelectorAll(\'input,select,textarea,canvas\');\n    for (var i = 0; i < a.length && i < b.length; i++) {\n      try {\n        if (a[i].tagName === \'CANVAS\') b[i].getContext(\'2d\').drawImage(a[i], 0, 0);\n        else if (a[i].type === \'checkbox\' || a[i].type === \'radio\') b[i].checked = a[i].checked;\n        else if (a[i].type !== \'file\') b[i].value = a[i].value;\n      } catch (e) {}\n    }\n    try { mirror(ids); } catch (e) {}\n    frzKeys = Object.keys(keysNow());\n    c.classList.add(\'df-frz\'); c.classList.remove(\'df-wait\', \'df-off\'); c.setAttribute(\'aria-hidden\', \'true\');\n    frzW = m.style.width;\n    m.style.width = m.offsetWidth + \'px\';\n    frz = c; frzReal = m;\n    m.parentNode.insertBefore(c, m.nextSibling);\n    m.classList.add(\'df-off\');\n    clearTimeout(frzMax); frzMax = setTimeout(thaw, 60000);\n    bumpF();\n  }\n  function thaw() {\n    clearTimeout(frzMax); clearTimeout(frzT);\n    var c = frz, m = frzReal;\n    frz = frzReal = null;\n    if (m) { m.classList.remove(\'df-off\'); m.style.width = frzW; }\n    if (c && c.parentNode) { c.parentNode.removeChild(c); saveKeysSoon(); }\n  }\n  function bumpF() {\n    clearTimeout(frzT);\n    frzT = setTimeout(function () { if (!ready(frzKeys)) { bumpF(); return; } thaw(); }, 300);\n  }\n  /* the still copy has no click handlers of its own: a click on it (other than a heading\'s arrow, or a link / onclick that works\n     by itself) brings the real screen back at once, so nothing on the dashboard ever stops answering */\n  D.addEventListener(\'pointerdown\', function (ev) {\n    var t = ev.target;\n    if (!frz || !t || !t.closest || !frz.contains(t)) return;\n    if (t.closest(\'.df-h,.df-card > :first-child,[onclick],a[href]\')) return;\n    thaw();\n  }, true);\n  function wrapDash() {\n    var S = W.SCREENS;\n    if (!S || typeof S.dash !== \'function\' || S.dash.__dfz) return;\n    var f = S.dash;\n    var g = function () {\n      var cyc = { settled: false, failed: false, at: 0 };\n      CYC = cyc;\n      try { if (!waiting && !frz && isDash() && D.getElementById(\'d17u\')) freeze(); } catch (e) {}\n      try { preStart(); } catch (e) {}\n      var p;\n      try { p = f.apply(this, arguments); } catch (e) { cyc.settled = cyc.failed = true; cyc.at = Date.now(); try { preEnd(); } catch (x) {} kick(); throw e; }\n      try {\n        Promise.resolve(p).then(function () { cyc.settled = true; cyc.at = Date.now(); if (CYC === cyc) { try { preEnd(); } catch (x) {} } kick(); },\n          function () { cyc.settled = cyc.failed = true; cyc.at = Date.now(); if (CYC === cyc) { try { preEnd(); } catch (x) {} } kick(); });\n      } catch (e) {}\n      return p;\n    };\n    for (var k in f) { try { g[k] = f[k]; } catch (e) {} }\n    g.__dfz = 1;\n    S.dash = g;\n  }\n  function onChange() {\n    try { wrapDash(); } catch (e) {}\n    var d = isDash();\n    if (frz && !d) thaw();\n    if (d && !wasDash) startWait();\n    if (!d && waiting) reveal();\n    wasDash = d;\n    if (waiting) bump();\n    if (frz) bumpF();\n    apply();\n  }\n  D.addEventListener(\'click\', function (ev) {\n    var t = ev.target;\n    if (!t || !t.closest || !D.getElementById(\'d17u\')) return;\n    if (t.closest(\'a,button,input,select,textarea,label,.btn\')) return;\n    var el = t.closest(\'.df-h\');\n    if (!el) { var f = t.closest(\'.df-card > :first-child\'); if (f) el = f.parentNode; }\n    if (!el) return;\n    var k = el.getAttribute(\'data-dfk\');\n    if (!k) return;\n    ST[k] = isOpen(k) ? 0 : 1;\n    save();\n    apply();\n  });\n  /* v18x5: one dashboard build asked the server for the same /api/dashboard figures three times in a row (three parts of the\n     dashboard each read them, about 3 seconds each). A repeat while the first is on its way, or within 5 seconds after it came,\n     now gets the same answer (each its own copy). A later look (the minute refresh, Refresh, opening it again) asks afresh.\n     v18x6: the parts of the dashboard also asked for their own figures one after another (dashboard 4 s, then Live now 5 s,\n     then the profit split 4 s ...: ~19 s). The requests one build made are noted on this browser (only the dashboard\'s own:\n     PRE below), and the next build sends them all at once at its start; each part then finds its answer ready or on its\n     way. Outside a build (Live now every 15 s ...) every request goes to the server as before. */\n  var PRE = /^\\/api\\/(dashboard|dashboard\\/channels|admin\\/live|pdc\\/reminders|security\\/users|pos2\\/counter-balance)$/;\n  var MEMO = {}, RAW = null, LEARN = null, PREKEY = \'dfold.pre\';\n  function akey(u, extra) { try { return u + \' \' + JSON.stringify(extra); } catch (e) { return u; } }\n  function usable(c) { return !!c && (!c.done || Date.now() < c.until); }\n  function clone(d) { try { return JSON.parse(JSON.stringify(d)); } catch (e) { return d; } }\n  function send(self, args, k, pre) {\n    var p;\n    try { p = Promise.resolve(RAW.apply(self, args)); } catch (e) { p = Promise.reject(e); }\n    var c = MEMO[k] = { p: p, done: false, until: 0, pre: !!pre };\n    p.then(function () { c.done = true; c.until = Date.now() + (c.pre && CYC && !CYC.settled ? 30000 : 5000); },\n      function () { if (MEMO[k] === c) delete MEMO[k]; });\n    return c;\n  }\n  function dedupApi() {\n    var a0 = W.api;\n    if (typeof a0 !== \'function\' || a0.__dfdd) return;\n    RAW = a0;\n    var g = function (m, u) {\n      var url = String(u || \'\');\n      if (String(m || \'\').toUpperCase() !== \'GET\' || !PRE.test(url)) return a0.apply(this, arguments);\n      var extra = [].slice.call(arguments, 2), k = akey(url, extra);\n      if (LEARN && !LEARN.some(function (x) { return x.k === k; })) LEARN.push({ k: k, u: url, x: extra });\n      var c = MEMO[k];\n      if (!usable(c)) c = send(this, arguments, k, false);\n      return c.p.then(clone);\n    };\n    for (var k in a0) { try { g[k] = a0[k]; } catch (e) {} }\n    g.__dfdd = 1;\n    W.api = g;\n  }\n  function preStart() {                                  // at the start of a dashboard build\n    LEARN = [];\n    if (!RAW) return;\n    var list = [];\n    try { list = JSON.parse(localStorage.getItem(PREKEY) || \'[]\') || []; } catch (e) { list = []; }\n    list.forEach(function (x) {\n      if (!x || !PRE.test(String(x.u || \'\'))) return;\n      var k = akey(x.u, x.x || []);\n      if (!usable(MEMO[k])) send(W, [\'GET\', x.u].concat(x.x || []), k, true);\n    });\n  }\n  function preEnd() {                                    // the build has finished\n    var now = Date.now();\n    Object.keys(MEMO).forEach(function (k) { var c = MEMO[k]; if (c.pre && c.done) c.until = Math.min(c.until, now + 1000); c.pre = false; });\n    if (LEARN && LEARN.length) { try { localStorage.setItem(PREKEY, JSON.stringify(LEARN.map(function (x) { return { u: x.u, x: x.x }; }))); } catch (e) {} }\n    LEARN = null;\n  }\n  try { dedupApi(); } catch (e) {}\n  try { wrapDash(); } catch (e) {}\n  try {\n    new MutationObserver(function (ms) {\n      for (var i = 0; i < ms.length; i++) { if (ld && ms[i].target === D.body) continue; onChange(); return; }\n    }).observe(D.body || D.documentElement, { childList: true, subtree: true });\n  } catch (e) {}\n  if (D.readyState === \'loading\') D.addEventListener(\'DOMContentLoaded\', onChange); else onChange();\n})();\n'


def _page_wrap(orig):
    def page(headers):
        out = orig(headers)
        try:
            if isinstance(out, bytes) and b"</body>" in out and b"__dfold" not in out:
                out = out.replace(b"</body>", b"<script>" + JS.encode("utf-8") + b"</script></body>", 1)
        except Exception as e:
            sys.stderr.write("v18x dashboard fold not added: %r\n" % (e,))
        return out
    for k, v in getattr(orig, "__dict__", {}).items():
        try:
            setattr(page, k, v)
        except Exception:
            pass
    page._v18x = True
    return page


def install(g):
    if g.get("_v18x_dashfold"):
        return
    g["_v18x_dashfold"] = True
    from . import jsguard as JG
    if not getattr(JG.page, "_v18x", False):
        JG.page = _page_wrap(JG.page)
    try:                                                   # v18y: the oil munshi role (before the My work timing wraps compute)
        from . import oilonly
        oilonly.install(g)
    except Exception as e:
        sys.stderr.write("v18y oil munshi role not added: %r\n" % (e,))
    try:                                                   # v18y4: the bot's jobs do not hold the write lock during long work
        from . import botlock
        botlock.install(g)
    except Exception as e:
        sys.stderr.write("v18y4 bot lock fix not added: %r\n" % (e,))
    try:
        _time_work()
    except Exception as e:
        sys.stderr.write("v18x4 my work timing not added: %r\n" % (e,))


def _time_work():
    """v18x4: My work's minute check (the badge count, /api/work/summary) and the bot no longer make the slow kinds of work
    again every time. On the server log of 29-11 the admin's check took 27-33 seconds every minute (smart audit 16-20 s,
    goods not purchased 2-5 s, order now ~4 s, aging ~3 s), from every open screen, and kept the whole ERP slow.
    - For the minute check and the bot, a kind of work that took 1 second or more is kept for 10 minutes (per user, per day),
      shared by the server's processes through small files in data/mywork_keep (one process makes it, the others use it).
    - The My work page itself (and the team view) is made fresh, as before, and refreshes what the minute check shows.
    - The error log notes when My work takes 2 seconds or more, with its slowest kinds of work.
    Fast kinds (approvals, tasks, ...) are always made fresh.
    v18y4 (Manesh 03-12-2026: "ye website ki screen nhi arrhi" - the dashboard took 1.5 minutes): on the server log the admin's
    slow kinds ran out of their 10 minutes and three server processes made them again at the same time (88 s, 39 s and 20 s at
    13:50 UTC; 120 s at 13:05; the aging 57 s at 13:24); while they ran, every screen of every user waited on the database.
    - Now one process makes a slow kind again (a small lock file next to the kept one); the others go on with the kept one of
      the same day meanwhile. A lock older than 4 minutes is taken as left behind.
    - Kept for 15 minutes (was 10)."""
    import copy
    import datetime as dt
    import functools
    import os
    import pickle
    import re
    import threading
    import time
    from . import mywork as MW
    if getattr(MW.compute, "_v18x4", False):
        return
    TL = threading.local()
    RES, LAST, KEEP = {}, {}, 900                      # v18y4: 15 minutes (was 10)

    def uname(user):
        try:
            return user["username"]
        except Exception:
            return ""

    # the server runs several processes; a slow kind made by one is kept in data/mywork_keep for the others
    KDIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(MW.__file__))), "data", "mywork_keep")

    def kpath(key):
        return os.path.join(KDIR, re.sub(r"[^A-Za-z0-9_.-]", "_", "%s__%s" % key)[:120] + ".pkl")

    def disk_get(key):
        try:
            with open(kpath(key), "rb") as f:
                return pickle.load(f)
        except Exception:
            return None

    def disk_put(key, entry):
        try:
            os.makedirs(KDIR, exist_ok=True)
            p = kpath(key)
            tmp = "%s.%d.tmp" % (p, os.getpid())
            with open(tmp, "wb") as f:
                pickle.dump(entry, f, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp, p)
        except Exception:
            pass

    def claim(key):
        """v18y4: None when another process is making this slow kind now; else the lock path ('' when no lock could be made)."""
        try:
            os.makedirs(KDIR, exist_ok=True)
            p = kpath(key)[:-4] + ".lock"
            try:
                if time.time() - os.path.getmtime(p) > 240:
                    os.remove(p)                        # left by a process that stopped
            except OSError:
                pass
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return p
        except FileExistsError:
            return None
        except Exception:
            return ""

    def unclaim(p):
        if p:
            try:
                os.remove(p)
            except OSError:
                pass

    def timer(fn):
        if getattr(fn, "_v18x4t", False):
            return fn
        name = getattr(fn, "__name__", "?")

        @functools.wraps(fn)
        def w(db, user, *a, **k):
            key, day = (name, uname(user)), dt.date.today().isoformat()

            def fresh(c):
                return bool(c) and c[0] == day and time.time() - c[1] < KEEP
            lock = ""
            if getattr(TL, "bg", False):
                c = RES.get(key) if LAST.get(name, 0) >= 1.0 else None
                if not fresh(c):
                    d = disk_get(key)                  # made by another server process
                    if d and d[0] == day and (not c or d[1] > c[1]):
                        c = d
                        RES[key] = c
                        LAST[name] = max(LAST.get(name, 0), 1.0)
                if fresh(c):
                    return copy.deepcopy(c[2])
                same = bool(c) and c[0] == day
                if same or LAST.get(name, 0) >= 1.0:    # v18y4: a slow kind is made again by one process only
                    lock = claim(key)
                    if lock is None:
                        return copy.deepcopy(c[2]) if same else None
            t0 = time.time()
            try:
                r = fn(db, user, *a, **k)
            finally:
                unclaim(lock)
                took = time.time() - t0
                LAST[name] = took
                lst = getattr(TL, "t", None)
                if lst is not None:
                    lst.append((name, took))
            try:
                RES[key] = (day, time.time(), copy.deepcopy(r))
                if took >= 1.0:
                    disk_put(key, RES[key])
            except Exception:
                pass
            return r
        w._v18x4t = True
        return w

    orig = MW.compute

    def compute(db, user):
        try:
            src = MW.SOURCES
            for i in range(len(src)):
                if not getattr(src[i], "_v18x4t", False):
                    src[i] = timer(src[i])
        except Exception:
            pass
        caller = ""
        try:
            caller = sys._getframe(1).f_code.co_name
        except Exception:
            pass
        TL.t, TL.bg = [], caller not in ("api_work", "api_team")
        t0 = time.time()
        try:
            return orig(db, user)
        finally:
            tot = time.time() - t0
            lst, TL.t, TL.bg = TL.t, None, False
            if tot >= 2:
                try:
                    slow = sorted(lst or [], key=lambda x: -x[1])[:6]
                    sys.stderr.write("v18x4 my work took %.1fs for %s (%s): %s\n" % (
                        tot, uname(user), caller, ", ".join("%s %.1fs" % s for s in slow)))
                except Exception:
                    pass
    for k, v in getattr(orig, "__dict__", {}).items():
        try:
            setattr(compute, k, v)
        except Exception:
            pass
    compute._v18x4 = True
    MW.compute = compute
