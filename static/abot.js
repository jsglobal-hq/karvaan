/* Karvaan v18c - Bot screen (v18c: ask anything - AI answers with ledgers, PDFs, reports): notifications on this phone, Telegram, what to send, ask the bot, the bot's messages (inbox),
   and for the admin the bot settings (times, who gets the owner reports, WhatsApp, Telegram, status).
   A notification tap opens the screen it is about (?abgo=screen&abarg=arg, or a message from the service worker). */
(function () {
  'use strict';
  var W = window, D = document, N = W.navigator;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function api(m, u, b) { return W.api(m, u, b); }

  var st = D.createElement('style');
  st.textContent =
    '.ab{max-width:980px}.ab .card{margin-bottom:14px}.ab h3{margin:0 0 8px;font-size:16px;color:#1f3a5f}.ab .muted{color:#64748b;font-size:13px}' +
    '.ab .ok{color:#15803d;font-weight:700}.ab .bad{color:#b91c1c;font-weight:700}.ab .row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}' +
    '.ab .msgs .m{border-bottom:1px solid #e2e8f0;padding:8px 2px}.ab .msgs .m b{color:#1f3a5f}.ab .msgs .m .t{color:#64748b;font-size:12px;margin-left:6px}' +
    '.ab .msgs pre,.ab .ans pre{white-space:pre-wrap;font-family:inherit;margin:4px 0 0;font-size:14px}.ab .m.alert b{color:#b91c1c}' +
    '.ab .qb{padding:6px 12px!important;border-radius:16px!important;border:1px solid #93c5fd!important;background:#eff6ff!important;color:#1e3a8a!important;cursor:pointer;font-size:13px!important;font-weight:600}' +
    '.ab label.ck{display:flex!important;flex-direction:row!important;align-items:center!important;gap:8px!important;margin:4px 0!important;text-align:left!important}' +
    '.ab label.ck input{width:auto!important;margin:0!important;flex:0 0 auto}.ab .rtl{display:flex;flex-direction:column;gap:2px}' +
    '.ab .rtl .r{color:#64748b;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:60vw}' +
    '.ab details.wa>summary{cursor:pointer;font-weight:700;margin:10px 0 6px}' +
    '.ab .ans{background:#f1f5f9;border-radius:10px;padding:10px;margin-top:8px}.ab label.ck{display:flex;gap:8px;align-items:center;margin:4px 0}' +
    '.ab table{width:100%;border-collapse:collapse;font-size:13px}.ab td,.ab th{padding:5px 6px;border-bottom:1px solid #e2e8f0;text-align:left}' +
    '.ab .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px}.ab .grid label{display:flex;flex-direction:column;font-size:13px}' +
    '#abot-nb{position:fixed;left:10px;right:10px;bottom:12px;z-index:9999;background:#1e3a8a;color:#fff;border-radius:12px;padding:12px 14px;' +
    'box-shadow:0 6px 24px rgba(0,0,0,.25);display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:15px;max-width:560px;margin:0 auto}' +
    '#abot-nb button{border:0;border-radius:8px;padding:8px 12px;font-weight:700;cursor:pointer}#abot-nb .y{background:#fff;color:#1e3a8a}#abot-nb .n{background:transparent;color:#fff;border:1px solid #fff}';
  D.head.appendChild(st);

  // ---------------------------------------------------------------- menu: everyone who is logged in sees it
  try {
    var oc = W.can;
    if (typeof oc === 'function' && !oc._abot) {
      W.can = function (p) { return p === '__abot' ? !!W.ME : oc.apply(this, arguments); };
      W.can._abot = true;
    }
    var MN = W.MENU, tool = (Array.isArray(MN) ? MN : []).filter(function (g) { return g.k === 'tool'; })[0];
    if (tool && !tool.items.some(function (x) { return x[1] === 'abot'; })) tool.items.unshift(['Bot / notifications', 'abot', '', '__abot']);
  } catch (e) {}

  // ---------------------------------------------------------------- push on this device
  function pushOk() { return 'serviceWorker' in N && 'PushManager' in W && 'Notification' in W && W.isSecureContext; }
  function isIOS() { return /iPhone|iPad|iPod/.test(N.userAgent || ''); }
  function standalone() { return (W.matchMedia && W.matchMedia('(display-mode: standalone)').matches) || N.standalone === true; }
  function u8(s) {
    s = String(s).replace(/-/g, '+').replace(/_/g, '/'); while (s.length % 4) s += '=';
    var r = atob(s), a = new Uint8Array(r.length); for (var i = 0; i < r.length; i++) a[i] = r.charCodeAt(i); return a;
  }
  function devName() {
    var ua = N.userAgent || '', m;
    if (/iPhone/.test(ua)) return 'iPhone';
    if (/iPad/.test(ua)) return 'iPad';
    if ((m = ua.match(/Android[^;]*;\s*([^;)]+)/))) return 'Android ' + m[1].replace(/Build.*$/, '').trim();
    if (/Windows/.test(ua)) return 'Windows PC' + (/Edg\//.test(ua) ? ' (Edge)' : ' (Chrome)');
    if (/Mac OS/.test(ua)) return 'Mac';
    return 'Device';
  }
  async function reg() {
    var r = await N.serviceWorker.getRegistration('/');
    if (!r) r = await N.serviceWorker.register('/sw.js');
    try { await r.update(); } catch (e) {}
    await N.serviceWorker.ready;
    return r;
  }
  async function mySub() {
    if (!pushOk()) return null;
    try { var r = await N.serviceWorker.getRegistration('/'); return r ? await r.pushManager.getSubscription() : null; } catch (e) { return null; }
  }
  function sameKey(s, key) {
    try {
      var k = s.options && s.options.applicationServerKey; if (!k) return true;
      var a = new Uint8Array(k), b = u8(key); if (a.length !== b.length) return false;
      for (var i = 0; i < a.length; i++) if (a[i] !== b[i]) return false; return true;
    } catch (e) { return true; }
  }
  async function enable(key) {
    if (!pushOk()) {
      if (isIOS() && !standalone()) throw new Error('iPhone pe: Safari mein ye site kholein, Share button > "Add to Home Screen" dabayein. Phir home screen wali app khol kar yahan ON dabayein (iPhone iOS 16.4 ya naya chahiye).');
      throw new Error('Is browser mein notifications nahi chal saktin. Phone pe Chrome (Android) ya home screen wali app (iPhone) istemal karein.');
    }
    var p = await Notification.requestPermission();
    if (p !== 'granted') throw new Error('Notifications ki ijazat nahi mili. Phone ki Settings > Apps / Notifications mein is app ki notifications allow karein, phir dobara dabayein.');
    var r = await reg(), s = await r.pushManager.getSubscription();
    if (s && !sameKey(s, key)) { try { await s.unsubscribe(); } catch (e) {} s = null; }
    if (!s) s = await r.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: u8(key)});
    var j = s.toJSON();
    await api('POST', '/api/abot/sub', {endpoint: j.endpoint, keys: j.keys, device: devName()});
    try { localStorage.removeItem('abot_nb'); } catch (e) {}
    return s;
  }
  async function disable() {
    var s = await mySub();
    if (s) { try { await api('POST', '/api/abot/unsub', {endpoint: s.endpoint}); } catch (e) {} try { await s.unsubscribe(); } catch (e) {} }
  }

  // ---------------------------------------------------------------- the screen
  var ME2 = null;
  W.SCREENS.abot = async function () {
    $('main').innerHTML = '<div class="ab"><h2>Bot / notifications</h2><p class="muted">Load ho raha hai...</p></div>';
    ME2 = await api('GET', '/api/abot/me');
    var s = await mySub(), mine = s && ME2.subs.some(function (x) { return x.endpoint === s.endpoint; });
    var h = '<div class="ab"><h2>Bot / notifications</h2>';
    h += '<div class="card"><h3>Is phone / computer pe notifications</h3><p>' + (mine ? '<span class="ok">ON hain.</span> Aap ka kaam aur zaroori baatein yahan aayengi.' :
      '<span class="bad">OFF hain.</span> ON karein taake kaam ki khabar foran mile.') + '</p><div class="row">' +
      (mine ? '<button type="button" class="sec2" id="ab-off">Is phone pe band karein</button>' : '<button type="button" id="ab-on">Notifications ON karein</button>') +
      '<button type="button" class="sec2" id="ab-test">Test bhejein</button></div><div id="ab-pm" class="muted" style="margin-top:6px"></div>';
    if (ME2.subs.length) h += '<p class="muted" style="margin-top:8px">Aap ke devices: ' + ME2.subs.map(function (x) {
      return esc(x.device || 'device') + ' (' + esc(x.made_at) + ')' + (s && x.endpoint === s.endpoint ? ' - ye wala' : '');
    }).join(', ') + '</p>';
    if (isIOS() && !standalone()) h += '<p class="muted">iPhone: pehle Safari > Share > "Add to Home Screen", phir home screen wali app se ON karein.</p>';
    h += '</div>';
    if (ME2.tg_on || ME2.tg.length) {
      h += '<div class="card"><h3>Telegram</h3>' + (ME2.tg.length ? '<p><span class="ok">Juda hua</span>: ' + ME2.tg.map(function (x) { return esc(x.name || x.chat); }).join(', ') +
        '</p><button type="button" class="sec2" id="ab-tgx">Telegram hatayein</button>' : '<p>Telegram pe bhi messages chahiye to jodein (phone pe Telegram chalna chahiye).</p>' +
        '<button type="button" id="ab-tg">Telegram jodein</button><div id="ab-tgl" style="margin-top:8px"></div>') + '</div>';
    }
    if (ME2.wa.length) h += '<div class="card"><h3>WhatsApp</h3><p>Messages WhatsApp pe bhi jaate hain: ' + ME2.wa.map(esc).join(', ') + '</p></div>';
    var P = ME2.prefs;
    h += '<div class="card"><h3>Kya kya bhejein</h3>' +
      '<label class="ck"><input type="checkbox" data-p="morning"' + (P.morning ? ' checked' : '') + '> Subah aaj ka kaam (aur recovery list)</label>' +
      (ME2.boss ? '<label class="ck"><input type="checkbox" data-p="hourly"' + (P.hourly ? ' checked' : '') + '> Har ghante ka hisaab aur raat ki report</label>' : '') +
      '<label class="ck"><input type="checkbox" data-p="alerts"' + (P.alerts ? ' checked' : '') + '> Foran alerts (naya kaam, approval, ghaltiyan)</label>' +
      ((ME2.wa.length || ME2.tg.length) ? '<label class="ck"><input type="checkbox" data-p="push_too"' + (P.push_too ? ' checked' : '') + '> WhatsApp / Telegram ke saath app notification bhi</label>' : '') +
      '<div id="ab-pp" class="muted"></div></div>';
    h += '<div class="card"><h3>Bot se poochein</h3><div class="row">' + ME2.quick.map(function (q) { return '<button type="button" class="qb" data-q="' + esc(q) + '">' + esc(q) + '</button>'; }).join('') +
      '</div><div class="row" style="margin-top:8px"><input id="ab-q" placeholder="jaise: naeem ka ledger, dalda kitna hai, store ne aaj kya kiya, kaun si slips pending hain" style="flex:1;min-width:200px"><button type="button" id="ab-ask">Poochein</button></div>' +
      '<div id="ab-ans"></div><details style="margin-top:6px"><summary class="muted">Kya kya pooch sakte hain</summary><pre class="muted" style="white-space:pre-wrap">' + esc(ME2.help) + '</pre></details></div>';
    h += '<div class="card"><h3>Bot ke messages</h3><div id="ab-in" class="msgs"><p class="muted">Load ho raha hai...</p></div></div>';
    if (ME2.admin) h += '<div class="card" id="ab-adm"><h3>Bot settings (admin)</h3><p class="muted">Load ho raha hai...</p></div>';
    h += '</div>';
    $('main').innerHTML = h;

    function pm(t, bad) { var e = $('ab-pm'); if (e) e.innerHTML = '<span class="' + (bad ? 'bad' : 'ok') + '">' + esc(t) + '</span>'; }
    if ($('ab-on')) $('ab-on').onclick = async function () {
      this.disabled = true; pm('Ruk jayein...');
      try { await enable(ME2.vapid); W.go('abot'); } catch (e) { pm(e.message, 1); this.disabled = false; }
    };
    if ($('ab-off')) $('ab-off').onclick = async function () { if (!confirm('Is phone pe notifications band karein?')) return; await disable(); W.go('abot'); };
    $('ab-test').onclick = async function () {
      try { var r = await api('POST', '/api/abot/test', {}); pm('Bhej diya (' + r.queued + '). 10-20 second mein aana chahiye.'); } catch (e) { pm(e.message, 1); }
    };
    if ($('ab-tg')) $('ab-tg').onclick = async function () {
      try { var r = await api('POST', '/api/abot/tglink', {});
        $('ab-tgl').innerHTML = '<a href="' + esc(r.link) + '" target="_blank" rel="noopener" style="font-weight:700">Telegram kholein aur Start dabayein</a>' +
          '<p class="muted">Ye link 1 ghante tak chalega. Start dabane ke baad ye screen dobara kholein.</p>';
      } catch (e) { $('ab-tgl').innerHTML = '<span class="bad">' + esc(e.message) + '</span>'; }
    };
    if ($('ab-tgx')) $('ab-tgx').onclick = async function () { if (!confirm('Telegram hata dein?')) return; await api('POST', '/api/abot/tgunlink', {}); W.go('abot'); };
    D.querySelectorAll('.ab input[data-p]').forEach(function (c) {
      c.onchange = async function () {
        var b = {}; b[c.getAttribute('data-p')] = c.checked;
        try { await api('POST', '/api/abot/prefs', b); $('ab-pp').textContent = 'Save ho gaya.'; } catch (e) { $('ab-pp').textContent = e.message; }
      };
    });
    function showAns(r) {
      var h = '';
      if (r.answer) h += '<pre>' + esc(r.answer) + '</pre>';
      (r.outs || []).forEach(function (o) {
        if (o.type === 'text') h += '<div style="margin-top:8px"><b>' + esc(o.title) + '</b><pre>' + esc(o.body) + '</pre></div>';
        else if (o.type === 'doc') h += '<p style="margin-top:6px"><a href="' + esc(o.url) + '" target="_blank" rel="noopener" style="font-weight:700">PDF: ' + esc(o.name) + '</a></p>';
      });
      $('ab-ans').innerHTML = '<div class="ans">' + (h || '<span class="muted">Jawab khali aaya.</span>') + '</div>';
    }
    async function ask(q) {
      if (!q) return; $('ab-ans').innerHTML = '<div class="ans muted">Soch raha hai...</div>';
      try {
        var r = await api('POST', '/api/abot/ask', {text: q}), id = r.id, t0 = Date.now();
        while (!r.done && Date.now() - t0 < 90000) {
          await new Promise(function (ok) { setTimeout(ok, 1500); });
          r = await api('GET', '/api/abot/ask/' + id);
        }
        if (!r.done) { $('ab-ans').innerHTML = '<div class="ans bad">Jawab mein der ho rahi hai. Thodi der baad neeche Bot ke messages dekhein.</div>'; return; }
        showAns(r);
      } catch (e) { $('ab-ans').innerHTML = '<div class="ans bad">' + esc(e.message) + '</div>'; }
    }
    D.querySelectorAll('.ab .qb').forEach(function (b) { b.onclick = function () { $('ab-q').value = b.getAttribute('data-q'); ask(b.getAttribute('data-q')); }; });
    $('ab-ask').onclick = function () { ask($('ab-q').value.trim()); };
    $('ab-q').onkeydown = function (e) { if (e.key === 'Enter') ask($('ab-q').value.trim()); };
    inbox();
    if (ME2.admin) admin();
  };

  function wireGo(el) {
    el.querySelectorAll('[data-go]').forEach(function (a) { a.onclick = function () { W.go(a.getAttribute('data-go'), a.getAttribute('data-arg') || undefined); }; });
  }

  async function inbox() {
    try {
      var r = await api('GET', '/api/abot/inbox');
      $('ab-in').innerHTML = r.rows.length ? r.rows.map(function (m) {
        return '<div class="m ' + esc(m.kind) + '"><b>' + esc(m.title) + '</b><span class="t">' + esc(m.at) + '</span>' + (m.body ? '<pre>' + esc(m.body) + '</pre>' : '') +
          (m.go && m.go !== 'abot' ? '<a href="javascript:void 0" data-go="' + esc(m.go) + '" data-arg="' + esc(m.arg || '') + '" style="font-size:13px">Kholein</a>' : '') + '</div>';
      }).join('') : '<p class="muted">Abhi koi message nahi.</p>';
      wireGo($('ab-in'));
    } catch (e) { $('ab-in').innerHTML = '<p class="bad">' + esc(e.message) + '</p>'; }
  }

  // ---------------------------------------------------------------- admin settings
  async function admin() {
    var A = await api('GET', '/api/abot/admin'), c = A.cfg, rt = c.report_to;
    var eff = Array.isArray(rt) ? rt : A.users.filter(function (u) { return u.boss; }).map(function (u) { return u.username; });
    function inp(k, label, type, extra) { return '<label>' + esc(label) + '<input data-k="' + k + '" type="' + (type || 'text') + '" value="' + esc(c[k] == null ? '' : c[k]) + '"' + (extra || '') + '></label>'; }
    function sec(k, label, isSet) { return '<label>' + esc(label) + '<input data-s="' + k + '" type="password" autocomplete="new-password" placeholder="' + (isSet ? 'saved (khali chhorein to wahi rahega)' : '') + '"></label>'; }
    var h = '<h3>Bot settings (admin)</h3>';
    h += '<p>Bot ka pump: ' + (A.pump.ok ? '<span class="ok">chal raha hai</span>' : '<span class="bad">nahi chal raha</span>') + (A.pump.seen ? ' (aakhri: ' + esc(A.pump.seen) + ')' : '') +
      ' &nbsp; Shop server: ' + esc(A.shop) + '</p>';
    var tk = Object.keys(A.today || {});
    if (tk.length) h += '<p class="muted">24 ghante: ' + tk.map(function (k) { return esc(k) + ' ' + A.today[k]; }).join(', ') + '</p>';
    if (A.job_error) h += '<p class="muted">Aakhri job error: ' + esc(A.job_error) + '</p>';
    h += '<h4>Waqt</h4><div class="grid">' + inp('open', 'Dukan khulti', 'time') + inp('close', 'Dukan band', 'time') + inp('morning', 'Subah ka message', 'time') +
      inp('night', 'Raat ki report', 'time') + inp('audit_min', 'Audit har (minute)', 'number', ' min="3" max="120"') + inp('down_min', 'Shop server band alert (minute)', 'number', ' min="3" max="240"') +
      '</div><label class="ck"><input type="checkbox" data-k="hourly"' + (c.hourly ? ' checked' : '') + '> Har ghante ka hisaab bhejein</label>';
    h += '<h4>Owner wali reports kis ko (audit, hisaab, alerts)</h4><div class="rtl">' + A.users.map(function (u) {
      return '<label class="ck"><input type="checkbox" data-rt="' + esc(u.username) + '"' + (eff.indexOf(u.username) >= 0 ? ' checked' : '') + '> <b>' + esc(u.name) +
        '</b> <span class="r">' + esc(String(u.role).split('+').slice(0, 2).join('+') + (String(u.role).split('+').length > 2 ? '+...' : '')) + (u.devices ? ', ' + u.devices + ' device' : '') + '</span></label>';
    }).join('') + '</div>';
    var U = A.ai_usage || {}, ud = U.day || {}, um = U.month || {};
    h += '<h4>AI (har sawal samajhne wala bot)</h4><label class="ck"><input type="checkbox" data-k="ai_on"' + (c.ai_on ? ' checked' : '') + '> AI chalu</label><div class="grid">' +
      sec('ai_key', 'Anthropic API key (console.anthropic.com)', c.ai_key_set) + inp('ai_model', 'Model') + inp('ai_daily', 'Din mein zyada se zyada sawal', 'number', ' min="10" max="5000"') +
      inp('slip_late_h', 'Slip itne ghante bina bill ho to alert', 'number', ' min="1" max="72"') + '</div>' +
      '<p class="muted">24 ghante: ' + (ud.questions || 0) + ' sawal, taqreeban $' + (ud.usd || 0) + ' &nbsp; 30 din: ' + (um.questions || 0) + ' sawal, taqreeban $' + (um.usd || 0) + '</p>' +
      (A.ai_error ? '<p class="bad">AI error: ' + esc(A.ai_error) + '</p>' : '') +
      (!c.ai_key_set ? '<p class="muted">Key ke baghair bhi bot commands aur party / item ke naam samajhta hai.</p>' : '');
    h += '<h4>Telegram</h4><label class="ck"><input type="checkbox" data-k="tg_on"' + (c.tg_on ? ' checked' : '') + '> Telegram chalu</label><div class="grid">' +
      inp('tg_bot', 'Bot ka username (jaise SamAuditBot)') + sec('tg_token', 'Bot token (BotFather)', c.tg_token_set) + '</div>' +
      '<div class="row" style="margin-top:6px"><button type="button" class="sec2" id="ab-tgh">Telegram webhook set karein</button><span class="muted">' + esc(A.tg_hook || '') + '</span></div>' +
      (A.tg_error ? '<p class="bad">Telegram error: ' + esc(A.tg_error) + '</p>' : '') +
      (A.tg_chats.length ? '<p class="muted">Jude hue: ' + A.tg_chats.map(function (x) { return esc(x.username) + ' (' + esc(x.name) + ')'; }).join(', ') + '</p>' : '');
    h += '<details class="wa"' + (c.wa_on ? ' open' : '') + '><summary>WhatsApp (Meta Cloud API) - zaroorat ho to</summary><label class="ck"><input type="checkbox" data-k="wa_on"' + (c.wa_on ? ' checked' : '') + '> WhatsApp chalu</label><div class="grid">' +
      inp('wa_phone_id', 'Phone number ID') + sec('wa_token', 'Access token', c.wa_token_set) + sec('wa_app_secret', 'App secret', c.wa_app_secret_set) +
      inp('wa_tpl', 'Template ka naam') + inp('wa_lang', 'Template language') + inp('wa_ver', 'API version') + '</div>' +
      '<p class="muted">Webhook URL: <b>' + esc(A.webhook) + '</b> &nbsp; Verify token: <b>' + esc(A.verify) + '</b></p>' +
      '<table id="ab-wan"><tr><th>WhatsApp number (923001234567)</th><th>ERP user</th><th>Aakhri message</th><th></th></tr>' +
      A.wa_numbers.map(function (w) { return waRow(w.phone, w.username, w.last_in, A.users); }).join('') + '</table>' +
      '<div class="row" style="margin-top:6px"><button type="button" class="sec2" id="ab-waadd">+ Number</button><input id="ab-wat" placeholder="test number"><button type="button" class="sec2" id="ab-watb">Test WhatsApp</button></div>' +
      (A.wa_error ? '<p class="bad">WhatsApp error: ' + esc(A.wa_error) + '</p>' : '') + '</details>';
    h += '<div class="row" style="margin-top:12px"><button type="button" id="ab-save">Settings save karein</button><span id="ab-sm" class="muted"></span></div>';
    if (A.errors.length) h += '<h4>Aakhri na pohnche messages</h4><table><tr><th>Waqt</th><th>Kis ko</th><th>Kahan</th><th>Message</th><th>Wajah</th></tr>' + A.errors.map(function (e) {
      return '<tr><td>' + esc(e.at) + '</td><td>' + esc(e.to) + '</td><td>' + esc(e.channel) + '</td><td>' + esc(e.title) + '</td><td>' + esc(e.err) + '</td></tr>';
    }).join('') + '</table>';
    $('ab-adm').innerHTML = h;
    $('ab-waadd').onclick = function () { $('ab-wan').insertAdjacentHTML('beforeend', waRow('', '', '', A.users)); wireDel(); };
    wireDel();
    $('ab-save').onclick = async function () {
      var b = {};
      $('ab-adm').querySelectorAll('[data-k]').forEach(function (e) { b[e.getAttribute('data-k')] = e.type === 'checkbox' ? e.checked : e.value; });
      $('ab-adm').querySelectorAll('[data-s]').forEach(function (e) { if (e.value.trim()) b[e.getAttribute('data-s')] = e.value.trim(); });
      b.report_to = []; $('ab-adm').querySelectorAll('[data-rt]').forEach(function (e) { if (e.checked) b.report_to.push(e.getAttribute('data-rt')); });
      b.wa_numbers = []; $('ab-wan').querySelectorAll('tr[data-wa]').forEach(function (tr) {
        var p = tr.querySelector('input').value.trim(), u = tr.querySelector('select').value; if (p) b.wa_numbers.push({phone: p, username: u});
      });
      $('ab-sm').textContent = 'Save ho raha hai...';
      try { await api('POST', '/api/abot/admin', b); $('ab-sm').textContent = 'Save ho gaya.'; admin(); } catch (e) { $('ab-sm').textContent = e.message; }
    };
    $('ab-watb').onclick = async function () {
      try { await api('POST', '/api/abot/admin/wa-test', {phone: $('ab-wat').value}); $('ab-sm').textContent = 'WhatsApp test bhej diya. Thodi der mein yahan error ya phone pe message dekhein.'; }
      catch (e) { $('ab-sm').textContent = e.message; }
    };
    $('ab-tgh').onclick = async function () {
      try { await api('POST', '/api/abot/admin/tg-hook', {}); $('ab-sm').textContent = 'Telegram ko bata diya. 10 second baad ye screen dobara kholein.'; }
      catch (e) { $('ab-sm').textContent = e.message; }
    };
  }
  function waRow(p, u, last, us) {
    return '<tr data-wa="1"><td><input value="' + esc(p) + '" placeholder="923001234567"></td><td><select>' + us.map(function (x) {
      return '<option value="' + esc(x.username) + '"' + (x.username === u ? ' selected' : '') + '>' + esc(x.name) + '</option>';
    }).join('') + '</select></td><td class="muted">' + esc(last || '') + '</td><td><button type="button" class="sec2" data-del="1">x</button></td></tr>';
  }
  function wireDel() { D.querySelectorAll('#ab-wan [data-del]').forEach(function (b) { b.onclick = function () { b.closest('tr').remove(); }; }); }

  // ---------------------------------------------------------------- open what a notification is about; ask once to switch them on
  function whenReady(fn, tries) {
    tries = tries || 0;
    if (W.ME && $('main') && typeof W.go === 'function') return fn();
    if (tries < 120) setTimeout(function () { whenReady(fn, tries + 1); }, 500);
  }
  try {
    var q = new URLSearchParams(W.location.search), g = q.get('abgo');
    if (g) whenReady(function () {
      setTimeout(function () {
        W.go(g, q.get('abarg') || undefined);
        try { q.delete('abgo'); q.delete('abarg'); history.replaceState(null, '', W.location.pathname + (q.toString() ? '?' + q : '') + W.location.hash); } catch (e) {}
      }, 1200);
    });
  } catch (e) {}
  try {
    if ('serviceWorker' in N) N.serviceWorker.addEventListener('message', function (e) {
      var d = e.data || {}; if (d.abgo) whenReady(function () { W.go(d.abgo, d.abarg || undefined); });
    });
  } catch (e) {}

  async function nudge() {
    try {
      if (!pushOk() || Notification.permission === 'denied' || $('abot-nb')) return;
      var t = +(localStorage.getItem('abot_nb') || 0); if (Date.now() - t < 3 * 864e5) return;
      if (/^#?pos/.test(W.location.hash || '')) return;                 // never over the counter screen
      var s = await mySub(); if (s && Notification.permission === 'granted') return;
      var me = await api('GET', '/api/abot/me'); if (!me.vapid) return;
      if (s && me.subs.some(function (x) { return x.endpoint === s.endpoint; })) return;
      var b = D.createElement('div'); b.id = 'abot-nb';
      b.innerHTML = '<span style="flex:1;min-width:180px">&#128276; Apne kaam ki notifications is phone pe paayein</span><button class="y">ON karein</button><button class="n">Baad mein</button>';
      D.body.appendChild(b);
      b.querySelector('.n').onclick = function () { try { localStorage.setItem('abot_nb', Date.now()); } catch (e) {} b.remove(); };
      b.querySelector('.y').onclick = async function () {
        this.disabled = true;
        try { await enable(me.vapid); b.innerHTML = '<span>&#9989; Notifications ON ho gayi.</span>'; setTimeout(function () { b.remove(); }, 2500); }
        catch (e) { b.innerHTML = '<span style="flex:1">' + esc(e.message) + '</span><button class="n">Theek hai</button>'; b.querySelector('.n').onclick = function () { b.remove(); }; }
      };
    } catch (e) {}
  }
  whenReady(function () { setTimeout(nudge, 4000); });
})();
