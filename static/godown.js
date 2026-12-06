/* Karvaan v17px10 - Godown entry: the godown boy writes on his phone what went out (sale / loading), what came in
   (purchase) and what came back (return). The office makes the bill from the slip with one click.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }
  function post(u, b) { return W.api('POST', u, b || {}); }
  function n0(x) { x = +String(x == null ? '' : x).replace(/,/g, ''); return isFinite(x) ? x : 0; }
  function fq(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function r2(n) { return Math.round((+n || 0) * 100) / 100; }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) + s.slice(10, 16).replace('T', ' ') : s; }
  function ymd(d) { var p = function (n) { return (n < 10 ? '0' : '') + n; }; return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()); }
  function dayBack(n) { var d = W.pkNow ? W.pkNow() : new Date(); d.setDate(d.getDate() - n); return ymd(d); }
  function sday(r) {                             // v17px8: the day the goods went / came; the entry time only when it was typed that day
    var at = String(r.at || '');
    return at.slice(0, 10) === r.date ? dmy(at) : '<b>' + dmy(r.date) + '</b> (entry ' + dmy(at) + ')';
  }
  function msg(el, t, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>'; }
  var KT = {sale: 'Goods out (sale / loading)', purchase: 'Goods in (purchase)', 'return': 'Goods back (return)', vreturn: 'Goods returned (to mill / vendor)'};
  var KS = {sale: 'Sale', purchase: 'Purchase', 'return': 'Return', vreturn: 'Return to mill'};
  var DOC = {sale: 'SI', purchase: 'PI', 'return': 'SR', vreturn: 'PR'};   // v18l: mill / vendor return slip -> purchase return
  function css() {
    if ($('gdcss')) return;
    var s = D.createElement('style'); s.id = 'gdcss';
    s.textContent = '.gd-tiles{display:grid;grid-template-columns:1fr;gap:10px;margin:6px 0 12px}.gd-t{border:2px solid #1e3a8a;border-radius:12px;padding:14px;background:#eff6ff;cursor:pointer}' +
      '.gd-t b{display:block;font-size:18px;color:#1e3a8a}.gd-t span{font-size:13px;color:#475569}.gd-t.o{border-color:#16a34a;background:#f0fdf4}.gd-t.o b{color:#166534}' +
      '.gd-t.rt{border-color:#b45309;background:#fffbeb}.gd-t.rt b{color:#92400e}.gd-t.vr{border-color:#b91c1c;background:#fef2f2}.gd-t.vr b{color:#991b1b}' +
      '.gd-card{border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;margin:8px 0;background:#fff;cursor:pointer}.gd-card .nm{font-weight:700;font-size:15px}' +
      '.gd-card .sb{color:#64748b;font-size:12.5px;margin-top:2px}.gd-l{border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;margin:8px 0;background:#fff}' +
      '.gd-l .nm{font-weight:700;font-size:16px;display:flex;gap:8px;align-items:baseline}.gd-l .nm a{margin-left:auto;color:#b91c1c;font-size:22px;cursor:pointer;text-decoration:none}' +
      '.gd-in{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end;margin-top:6px}.gd-in label{font-size:12px;color:#475569;display:flex;flex-direction:column;gap:3px}' +
      '.gd-in input{width:110px;font-size:19px;padding:7px}.gd-k{color:#1e3a8a;font-weight:700;padding-bottom:10px}.gd-c{display:inline-block;padding:2px 9px;border-radius:9px;font-weight:700;font-size:12px}' +
      '.gd-c.g{background:#dcfce7;color:#166534}.gd-c.y{background:#fef3c7;color:#92400e}.gd-c.rd{background:#fee2e2;color:#b91c1c}.gd-c.b{background:#dbeafe;color:#1e40af}' +
      '.gd-box{border:2px solid #16a34a;background:#f0fdf4;border-radius:12px;padding:10px 14px;margin:0 0 12px}.gd-box .t{font-size:17px;font-weight:800;color:#166534}' +
      '.gd-ch{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0}.gd-ch label{border:2px solid #cbd5e1;border-radius:10px;padding:9px 14px;font-size:15px;cursor:pointer;background:#fff;display:flex;gap:6px;align-items:center}' +
      '.gd-ch label.on{border-color:#1e3a8a;background:#eff6ff;font-weight:700}.gd-ch input{width:auto;margin:0}' +
      '#main button.gd-ok{background:#16a34a!important;border-color:#16a34a!important;color:#fff!important;font-size:16px;padding:10px 22px}.gd-pk{margin:3px 6px 3px 0}' +
      '.gd-np{border:1px dashed #1e3a8a;border-radius:10px;padding:10px;margin:8px 0;background:#f8fafc}.gd-tb td,.gd-tb th{padding:5px 6px}.gd-tb input{width:96px;font-size:15px;padding:5px}' +
      '.gd-sm{font-size:11.5px;color:#64748b}#main button.gd-pr,button.gd-pr{background:#1e3a8a!important;border-color:#1e3a8a!important;color:#fff!important;font-size:15px;padding:10px 16px;border-radius:10px;font-weight:700}' +
      '#gdprint{position:fixed;inset:0;z-index:9999;background:#fff;display:flex;flex-direction:column}#gdprint .bar{display:flex;gap:8px;padding:8px;background:#1e3a8a}' +
      '#gdprint .bar button{font-size:16px;padding:9px 16px;border-radius:9px;border:0;font-weight:700}#gdprint iframe{flex:1;border:0;width:100%}' +
      '.gd-dr{border:2px solid #f59e0b;background:#fffbeb;border-radius:12px;padding:10px 14px;margin:0 0 12px}.gd-dr .t{font-weight:800;color:#92400e;font-size:15px}' +
      '.gd-drl{border-top:1px solid #fde68a;padding:8px 0 2px;margin-top:6px;font-size:14px}.gd-drl:first-of-type{border-top:0}' +
      'a.gd-wa{display:inline-block;background:#25D366;color:#fff!important;padding:10px 16px;border-radius:10px;font-weight:700;font-size:15px;text-decoration:none}@media (max-width:760px){.gd-in input{width:92px}.gd-tb input{width:78px}}';
    D.head.appendChild(s);
  }
  async function masters() {
    if ((!(W.ITEMS || []).length || !(W.PARTS || []).length) && typeof W.loadMasters === 'function') { try { await W.loadMasters(); } catch (e) {} }
  }
  var META = null;
  async function meta() { if (!META) { try { META = await get('/api/gslip/meta'); } catch (e) { META = {vehicles: [], godowns: [], own_id: null}; } } return META; }
  function items() { return (W.ITEMS || []).filter(function (i) { return i.active; }); }
  function itemById(id) { return (W.ITEMS || []).filter(function (i) { return i.id == id; })[0]; }
  function parties() { return (W.PARTS || []).filter(function (p) { return p.kind === 'customer' || p.kind === 'supplier'; }); }
  function kgOf(it, q) { return it && it.weight_kg && it.unit === 'bag' ? q * it.weight_kg : 0; }
  function isKg(it) { return it && String(it.unit).toLowerCase() === 'kg'; }
  function skel(s) {                             // v17px4: spelling-proof key: no vowels, no h, no double letters (olien = olein, kajoor = khajoor)
    return String(s || '').toLowerCase().replace(/[^a-z0-9]/g, '').replace(/h/g, '').replace(/[aeiouy]/g, '').replace(/(.)\1+/g, '$1');
  }
  var SYN = {cheeni: 'sugar', chini: 'sugar', cheni: 'sugar', chawal: 'rice', chaawal: 'rice', chawel: 'rice', ghee: 'banaspati', ghe: 'banaspati',
    tel: 'oil', sabun: 'soap', saban: 'soap', chai: 'tea', patti: 'tea', namak: 'salt', daal: 'dal', sarson: 'sarso', sarsoon: 'sarso', sooji: 'suji', olien: 'olein'};
  function matches(v) {
    var w = String(v || '').trim().toLowerCase().split(/\s+/).filter(Boolean).map(function (x) { return SYN[x] || x; }), out = [], P = items();
    if (!w.length) return [];
    for (var k = 0; k < P.length && out.length < 8; k++) { var t = String(P[k].label || P[k].name).toLowerCase(); if (w.every(function (x) { return t.indexOf(x) >= 0; })) out.push(P[k]); }
    if (out.length < 8) {
      var ks = w.map(skel);
      if (ks.every(function (x) { return x.length >= 2; })) {
        for (var j = 0; j < P.length && out.length < 8; j++) {
          var it = P[j]; if (out.indexOf(it) >= 0) continue;
          if (it._sk == null) it._sk = skel(it.label || it.name);
          if (ks.every(function (x) { return it._sk.indexOf(x) >= 0; })) out.push(it);
        }
      }
    }
    return out;
  }
  function pscore(name, q) {                     // v17px2: every word typed must be in the name ('khan trading' finds KHAN TRADERS); best first
    var n = String(name || '').toLowerCase(), ws = q.split(/\s+/).filter(Boolean), wordStart = true;
    for (var i = 0; i < ws.length; i++) {
      var w = ws[i], at = n.indexOf(w);
      if (at < 0 && w.length > 4) { w = w.slice(0, Math.max(4, w.length - 3)); at = n.indexOf(w); }
      if (at < 0) { var sk = skel(ws[i]); if (sk.length < 2 || skel(n).indexOf(sk) < 0) return -1; wordStart = false; at = 1; }
      if (at > 0 && /[a-z0-9]/.test(n.charAt(at - 1))) wordStart = false;
    }
    return n.indexOf(q) === 0 ? 0 : n.indexOf(ws[0]) === 0 ? 1 : wordStart ? 2 : 3;
  }
  function waPhone(p) {                          // v17px3: 0300-1234567 / +92 300 1234567 -> 923001234567
    var d = String(p || '').replace(/[^0-9]/g, '');
    if (/^03\d{9}$/.test(d)) return '92' + d.slice(1);
    if (/^923\d{9}$/.test(d)) return d;
    if (/^00923\d{9}$/.test(d)) return d.slice(2);
    return '';
  }
  function waText(r) {
    var tot = 0, n = 0;
    var ls = r.lines.map(function (l, i) {
      var a = l.rate ? r2(l.qty * l.rate) : 0; tot += a; if (l.rate) n++;
      return (i + 1) + '. ' + l.item + ' ' + fq(l.qty) + ' ' + l.unit + (l.rate ? ' @' + fm(l.rate) + ' = ' + fm(a) : '');
    });
    return '*Karvaan* - ' + r.number + '\n' + (KT[r.kind] || r.kind) + '\nParty: ' + r.party + '\nDate: ' + dmy(r.date) +
      '\nSoda: ' + (r.terms === 'pohnch' ? 'Pohnch' : 'Ex') + '\nGaadi: ' + gaadi(r).replace(/&amp;/g, '&') + '\n\n' + ls.join('\n') +
      (n ? '\n\n*Total: Rs ' + fm(tot) + '*' + (n < r.lines.length ? ' (some items have no rate yet)' : '') : '') + (r.note ? '\n\nNote: ' + r.note : '') + '\n\nEntry: ' + r.by;
  }
  function waBtns(r) {
    var t = encodeURIComponent(waText(r)), ph = waPhone(r.party_phone);
    return '<div class="row" style="margin-top:8px;gap:8px;flex-wrap:wrap"><a class="gd-wa" href="https://wa.me/?text=' + t + '" target="_blank" rel="noopener">Send on WhatsApp</a>' +
      '<button type="button" class="gd-pr" data-pr="' + r.id + '">Print slip</button>' +
      (ph ? '<a class="gd-wa" href="https://wa.me/' + ph + '?text=' + t + '" target="_blank" rel="noopener">Party ko WhatsApp (' + esc(r.party_phone) + ')</a>' : '') + '</div>';
  }
  async function openPrint(id) {                 // v17px5: the slip on paper, inside the app (the phone app has no browser tabs)
    var html;
    try { var res = await fetch('/print/gslip/' + id, {credentials: 'same-origin'}); html = await res.text(); if (!res.ok) throw new Error('Print did not open'); }
    catch (e) { alert(e.message || 'Print did not open'); return; }
    var o = $('gdprint'); if (o) o.remove();
    o = D.createElement('div'); o.id = 'gdprint';
    o.innerHTML = '<div class="bar"><button type="button" id="gdpp" style="background:#16a34a;color:#fff">Print / PDF</button><button type="button" id="gdpx">Close</button></div><iframe id="gdpf"></iframe>';
    D.body.appendChild(o);
    var f = $('gdpf'); f.srcdoc = html;
    $('gdpp').onclick = function () { try { f.contentWindow.focus(); f.contentWindow.print(); } catch (e) {} };
    $('gdpx').onclick = function () { o.remove(); };
  }
  D.addEventListener('click', function (ev) { var b = ev.target && ev.target.closest ? ev.target.closest('[data-pr]') : null; if (b) { ev.preventDefault(); openPrint(b.getAttribute('data-pr')); } });
  function chip(r) {
    return r.status === 'open' ? '<span class="gd-c y">Not billed yet</span>' : r.status === 'billed' ? '<span class="gd-c g">Bill ' + esc(r.invoice || '') + '</span>' :
      '<span class="gd-c rd">Cancel</span>';
  }
  function kchip(k) { return '<span class="gd-c ' + (k === 'sale' ? 'b' : k === 'purchase' ? 'g' : k === 'vreturn' ? 'rd' : 'y') + '">' + esc(KS[k] || k) + '</span>'; }
  // v18i (Manesh, 20-11-2026): a sale slip on Ex goes in the party's own vehicle and no kiraya is paid by anyone, so the vehicle
  // and kiraya boxes close; choosing one of our vehicles on a sale makes it Pohnch (we deliver).
  function gdRule(src) {
    if (!F || F.kind !== 'sale') return;
    var v = $('gdv'); if (!v) return;
    if (v.value !== 'own' && F.terms === 'ex') { if (src === 'terms') v.value = 'own'; else F.terms = 'pohnch'; }
    D.querySelectorAll('#gdterms label').forEach(function (x) { var on = x.getAttribute('data-v') === F.terms; x.classList.toggle('on', on); var i = x.querySelector('input'); if (i) i.checked = on; });
    var own = v.value === 'own';
    if ($('gdpay')) $('gdpay').style.display = own ? 'none' : '';
    if ($('gdvno')) $('gdvno').style.display = own ? '' : 'none';
    v.disabled = F.terms === 'ex';
  }
  function gaadi(r) {
    if (!r.vehicle_id) return 'Party\'s own vehicle' + (r.vehicle_no ? ' ' + esc(r.vehicle_no) : '');
    return esc(r.vehicle) + ', fare paid by ' + (r.fare_payer === 'party' ? 'the party' : 'us');
  }

  /* ---------- menu ---------- */
  if (Array.isArray(W.MENU)) {
    var stk = W.MENU.filter(function (g) { return g.k === 'stk'; })[0];
    if (stk && !stk.items.some(function (x) { return x[1] === 'godown'; })) stk.items.unshift(['Godown entry (goods out / in / back)', 'godown', '', 'grn']);
    var sal = W.MENU.filter(function (g) { return g.k === 'sal'; })[0];
    if (sal && !sal.items.some(function (x) { return x[1] === 'gslips'; })) sal.items.unshift(['Godown slips (make bill)', 'gslips', '', 'post']);
  }

  /* ---------- the phone app's home: the tiles (mobile.js draws the home; the tiles are added when it appears) ---------- */
  var TB = false;
  function tiles() {
    var box = D.querySelector('#mob .tiles');
    if (!box || box.querySelector('.gdtile')) return;
    var st = can('grn') || can('load'), of = can('post');
    if (!st && !of) return;
    var h = '';
    if (st) h += '<div class="tile hot gdtile" data-go="godown"><b>Godown entry</b><span id="gdtm">Goods out / in / back</span></div>';
    if (of) h += '<div class="tile gdtile" data-go="gslips"><b>Godown slips</b><span id="gdto">To be billed</span></div>';
    box.insertAdjacentHTML('afterbegin', h);
    box.querySelectorAll('.gdtile').forEach(function (t) { t.onclick = function () { W.go(t.getAttribute('data-go'), ''); }; });
    if (TB) return;
    TB = true;
    get('/api/gslip/count').then(function (c) {
      TB = false;
      if ($('gdtm') && c.mine) $('gdtm').textContent = 'Goods out / in / returned (today ' + c.mine + ')';
      if ($('gdto')) $('gdto').textContent = (c.open || 0) + ' slips not billed';
    }).catch(function () { TB = false; });
  }
  try { new MutationObserver(function () { if (D.querySelector('#mob .tiles') && !D.querySelector('#mob .gdtile')) tiles(); }).observe(D.body || D.documentElement, {childList: true, subtree: true}); } catch (e) {}

  /* v17px7: the dashboard's own boxes stay on the dashboard. Some are drawn a few seconds after it opens (what is waiting, cheque reminders,
     users, who is online, quick actions); when another screen had been opened in the meantime they were put on top of that screen and pushed
     its own work down. */
  var DASHONLY = ['wk-dash', 'pqrem', 'usec', 'adlive', 'adunp', 'p2dash'];
  function onDash() { var c = W.CUR; return !c || !c[0] || c[0] === 'dash' || typeof W.SCREENS[c[0]] !== 'function'; }
  function undash() {
    if (onDash()) return;
    var m = $('main'); if (!m) return;
    DASHONLY.forEach(function (id) { var el = $(id); if (el && m.contains(el)) el.remove(); });
    [].forEach.call(m.querySelectorAll(':scope > .card > h3'), function (h) { if (/^(Quick actions|Start here)$/i.test(h.textContent.trim())) h.parentNode.remove(); });
  }
  try { new MutationObserver(undash).observe(D.body || D.documentElement, {childList: true, subtree: true}); } catch (e) {}
  /* v17px10: the purchase list leaves out the mill direct trip bills (the server does it); say so on the list */
  function tripNote() {
    var c = W.CUR; if (!c || c[0] !== 'cf_purchases' || !$('iv_t') || $('gdtrn')) return;
    var f = D.querySelector('#main .cf-filter'); if (!f) return;
    f.insertAdjacentHTML('afterend', '<div id="gdtrn" class="muted" style="margin:6px 2px 10px;font-size:13px">Mill Direct Trip purchase bills are not in this list. ' +
      'They are in <a href="#" id="gdtrl">Mill Direct Trip &gt; Trips</a>.</div>');
    $('gdtrl').onclick = function (e) { e.preventDefault(); W.go('trips', ''); };
  }
  try { new MutationObserver(tripNote).observe(D.body || D.documentElement, {childList: true, subtree: true}); } catch (e) {}

  /* ================= the godown boy ================= */
  var F = null, FLASH = '';
  /* v17px6: the form keeps itself on the phone while it is being filled. Back, a call, the net going or the app closing: nothing is lost.
     The same entry comes back when the same tile is opened again; it is removed once the slip is saved. */
  function dkey(kind) { return 'gd-draft:' + ((W.ME && W.ME.username) || '') + ':' + kind; }
  function newCid() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 10); }
  function dget(kind) {
    try { var d = JSON.parse(W.localStorage.getItem(dkey(kind)) || 'null'); if (d && d.kind === kind && Date.now() - (+d.ts || 0) < 10 * 864e5) return d; } catch (e) {}
    return null;
  }
  function ddrop(kind) { try { W.localStorage.removeItem(dkey(kind)); } catch (e) {} }
  function dempty(d) { return !d || (!d.party_id && !(d.lines || []).length && !d.note && !d.vehicle_no); }
  function dsnap() {                             // what is on the form now (a new slip only; the office's slip edit is not kept)
    if (!F || F.edit || !$('gdsave') || !$('gdp')) return null;
    var pid = $('gdp').value, p = pid ? parties().filter(function (x) { return String(x.id) === String(pid); })[0] : null;
    return {kind: F.kind, cid: F.cid, sdate: F.sdate, party_id: pid, party: p ? p.name : '', party_kind: p ? p.kind : '', terms: F.terms, payer: F.payer,
      vehicle: $('gdv') ? $('gdv').value : 'own', vehicle_no: $('gdvn') ? $('gdvn').value : '', note: $('gdn') ? $('gdn').value : '', godown_id: $('gdg') ? $('gdg').value : '',
      lines: F.lines.map(function (l) { return {item_id: l.item_id, qty: l.qty, rate: l.rate, bori: l.bori, bw: l.bw, brate: l.brate}; }), ts: Date.now()};
  }
  function dkeep() {
    var d = dsnap(); if (!d) return;
    try { if (dempty(d)) W.localStorage.removeItem(dkey(d.kind)); else W.localStorage.setItem(dkey(d.kind), JSON.stringify(d)); } catch (e) {}
  }
  ['input', 'change', 'click'].forEach(function (ev) { D.addEventListener(ev, function () { if (F && !F.edit && $('gdsave')) dkeep(); }); });
  D.addEventListener('visibilitychange', function () { if (D.hidden && F && !F.edit && $('gdsave')) dkeep(); });
  W.addEventListener('pagehide', function () { if (F && !F.edit && $('gdsave')) dkeep(); });
  function dwhen(ts) { var d = new Date(+ts || 0), p = function (n) { return (n < 10 ? '0' : '') + n; }; return p(d.getDate()) + '-' + p(d.getMonth() + 1) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes()); }
  function netErr(e) { return !W.navigator.onLine || (e && (e.name === 'TypeError' || /fetch|network|load failed|internet/i.test(String(e.message || '')))); }
  W.SCREENS.godown = async function (arg) {
    css(); await masters(); await meta();
    arg = String(arg || '');
    if (KT[arg]) return form(arg);
    if (/^edit:\d+$/.test(arg)) {
      var S;
      try { S = await get('/api/gslip/' + arg.slice(5)); } catch (e) { $('main').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
      return form(S.kind, S);
    }
    if (/^\d+$/.test(arg)) return view(+arg, 'godown');
    return home();
  };

  async function home() {
    var m = $('main');
    m.innerHTML = '<h2>Godown entry</h2><p class="muted">Please wait...</p>';
    var rs = [], er = '';
    try { rs = await get('/api/gslip?days=3'); } catch (e) { er = netErr(e) ? 'No internet. Slips will show when the internet is back; you can still fill a new entry, it stays safe on the phone.' : e.message; }
    var h = '<h2>Godown entry</h2>' + FLASH; FLASH = '';
    var dr = ['sale', 'purchase', 'return', 'vreturn'].map(dget).filter(function (d) { return d && !dempty(d); });
    if (dr.length) h += '<div class="gd-dr"><div class="t">Unfinished entry (not saved)</div>' + dr.map(function (d) {
      var n = (d.lines || []).length;
      return '<div class="gd-drl"><div><b>' + esc(KS[d.kind]) + '</b> &middot; ' + esc(d.party || 'no party chosen') + ' &middot; ' + n + ' item' + (d.sdate && d.sdate !== dayBack(0) ? ' &middot; date ' + dmy(d.sdate) : '') + ' &middot; ' + dwhen(d.ts) + '</div>' +
        '<div class="row" style="gap:8px;margin-top:6px"><button type="button" class="gd-ok" data-dk="' + d.kind + '">Jaari rakhein</button><button type="button" class="sec2" data-dx="' + d.kind + '">Hata dein</button></div></div>';
    }).join('') + '</div>';
    h += '<div class="gd-tiles"><div class="gd-t" data-k="sale"><b>Goods out (Sale / Loading)</b><span>Goods given to a customer / loaded on a vehicle</span></div>' +
      '<div class="gd-t o" data-k="purchase"><b>Goods in (Purchase)</b><span>Goods came from a vendor / mill</span></div>' +
      '<div class="gd-t rt" data-k="return"><b>Goods back (Return)</b><span>A customer returned goods</span></div>' +
      '<div class="gd-t vr" data-k="vreturn"><b>Goods returned (to mill / vendor)</b><span>Old / damaged goods sent back to the mill or vendor</span></div></div>';
    h += '<div class="card"><h3 style="margin-top:0">Slips of the last 3 days</h3>' + (er ? '<div class="msg e">' + esc(er) + '</div>' : rs.length ? rs.map(card).join('') : '<p class="muted">No slip yet.</p>') + '</div>';
    m.innerHTML = h;
    m.querySelectorAll('[data-dk]').forEach(function (b) { b.onclick = function () { W.go('godown', b.getAttribute('data-dk')); }; });
    m.querySelectorAll('[data-dx]').forEach(function (b) { b.onclick = function () { if (confirm('Remove this unfinished entry? It cannot be brought back.')) { ddrop(b.getAttribute('data-dx')); home(); } }; });
    m.querySelectorAll('.gd-t').forEach(function (t) { t.onclick = function () { W.go('godown', t.getAttribute('data-k')); }; });
    m.querySelectorAll('.gd-card[data-s]').forEach(function (c) { c.onclick = function () { W.go('godown', c.getAttribute('data-s')); }; });
  }
  function card(r) {
    return '<div class="gd-card" data-s="' + r.id + '"><div class="nm">' + esc(r.number) + ' &middot; ' + esc(r.party) + ' ' + kchip(r.kind) + ' ' + chip(r) + '</div>' +
      '<div class="sb">' + sday(r) + ' &middot; ' + esc(r.by) + ' &middot; ' + (r.terms === 'pohnch' ? 'Pohnch' : 'Ex') + ' &middot; ' + gaadi(r) + '</div>' +
      '<div class="sb">' + r.lines.map(function (l) { return esc(l.item) + ' ' + fq(l.qty) + ' ' + esc(l.unit) + (l.rate ? ' @' + fm(l.rate) : ''); }).join('; ') + '</div></div>';
  }

  async function form(kind, S) {
    var m = $('main');
    if (!(can('grn') || can('load') || can('post'))) { m.innerHTML = '<div class="msg e">You are not allowed.</div>'; return; }
    var M = META || {vehicles: [], godowns: []};
    var P = S ? {sdate: S.date, party_id: S.party_id, party: S.party, party_kind: S.party_kind, terms: S.terms, payer: S.fare_payer, vehicle: S.vehicle_id ? String(S.vehicle_id) : 'own',
      vehicle_no: S.vehicle_no, note: S.note, godown_id: S.godown_id,
      lines: S.lines.map(function (l) { return {item_id: l.item_id, qty: String(l.qty), rate: l.rate ? String(l.rate) : '', bori: '', bw: 50, brate: ''}; })} : dget(kind);
    if (P && !S && dempty(P)) P = null;
    F = {kind: kind, lines: [], party_id: '', terms: '', vehicle: '', payer: 'us', edit: S || null, cid: (P && !S && P.cid) || newCid(), sdate: (P && P.sdate) || dayBack(0)};
    if (P) {
      F.terms = P.terms || ''; F.payer = P.payer === 'party' ? 'party' : 'us';
      F.lines = (P.lines || []).map(function (l) { return {item_id: l.item_id, qty: l.qty == null ? '' : String(l.qty), rate: l.rate == null ? '' : String(l.rate), bori: l.bori == null ? '' : String(l.bori), bw: l.bw == null || l.bw === '' ? 50 : l.bw, brate: l.brate == null ? '' : String(l.brate)}; });
      if (P.party_id && P.party && !(W.PARTS || []).some(function (p) { return p.id == P.party_id; })) (W.PARTS || (W.PARTS = [])).push({id: +P.party_id, name: P.party, kind: P.party_kind || 'customer'});
    }
    var who = kind === 'purchase' ? 'Party (who the goods came from)' : kind === 'return' ? 'Party (who returned them)' : kind === 'vreturn' ? 'Party (who they went back to: mill / vendor)' : 'Party (who the goods went to)';
    m.innerHTML = '<h2>' + (S ? 'Slip edit: ' + esc(S.number) + ' ' : '') + esc(KT[kind]) + '</h2>' +
      (P && !S ? '<div class="gd-dr" id="gddr"><div class="t">Your last unfinished entry is back (' + dwhen(P.ts) + ')</div><div class="gd-sm">Everything you wrote is here. Save it, or start a new one.</div>' +
        '<div class="row" style="margin-top:6px"><button type="button" class="sec2" id="gddrx">Remove it and start a new one</button></div></div>' : '') +
      '<div class="card"><b>Which day are the goods from?</b><div class="gd-ch" id="gddt"><label data-v="0">Today</label><label data-v="1">Yesterday</label><label data-v="2">Day before</label>' +
      '<label data-v="x">Other day</label></div><input id="gdd" type="date" style="display:none;font-size:16px;margin-bottom:4px"><div id="gddn" class="gd-sm" style="margin-bottom:8px"></div>' +
      '<label style="display:block">' + who + '<input id="gdq" type="search" placeholder="Type a name to find" autocomplete="off" style="width:100%;box-sizing:border-box;margin-bottom:4px">' +
      '<select id="gdp" style="width:100%"></select></label><div id="gdpk"></div><div class="row" style="margin-top:6px"><button type="button" class="sec2" id="gdnp">+ New party</button></div><div id="gdnpb"></div>' +
      (M.godowns.length > 1 ? '<label>Godown<select id="gdg">' + M.godowns.map(function (g) { return '<option value="' + g.id + '">' + esc(g.name) + '</option>'; }).join('') + '</select></label>' : '') +
      '<div style="margin-top:10px"><b>Soda</b><div class="gd-ch" id="gdterms"><label data-v="ex"><input type="radio" name="gdt" value="ex">Ex</label><label data-v="pohnch"><input type="radio" name="gdt" value="pohnch">Pohnch</label></div></div>' +
      '<div style="margin-top:6px"><b>Vehicle</b><select id="gdv" style="width:100%;font-size:16px;margin-top:4px"><option value="own">Party\'s own vehicle</option>' +
      M.vehicles.map(function (v) { return '<option value="' + v.id + '">' + esc(v.name) + '</option>'; }).join('') + '</select>' +
      '<div id="gdvno" style="margin-top:6px"><label>Party\'s vehicle number (if known)<input id="gdvn" maxlength="40"></label></div>' +
      '<div id="gdpay" style="display:none"><b>Fare</b><div class="gd-ch"><label data-v="us" class="on"><input type="radio" name="gdpy" value="us" checked>We pay</label>' +
      '<label data-v="party"><input type="radio" name="gdpy" value="party">Party degi</label></div></div></div></div>' +
      '<div class="card"><h3 style="margin-top:0">Goods</h3>' +
      '<div class="row"><label style="flex:1">Item<input id="gdit" list="itemdl" autocomplete="off" placeholder="Type the name or scan the barcode"></label></div><div id="gditm"></div>' +
      '<div id="gdlines"></div><p class="gd-sm">The rate is not needed. Write it if you know it; the office will check it and make the bill.</p>' +
      '<label style="display:block">Note<input id="gdn" maxlength="300" style="width:100%;box-sizing:border-box" placeholder="e.g. 2 bags were wet, bill number ..."></label>' +
      '<div class="row" style="margin-top:8px"><button type="button" class="gd-ok" id="gdsave">Save</button><button type="button" class="sec2" id="gdback">Back</button></div><div id="gdm"></div></div>';
    if (typeof W.itemDL === 'function') { try { W.itemDL(); } catch (e) {} }
    var fill = function (k, keep) {
      k = (k || '').trim().toLowerCase();
      var L = parties().map(function (p) { return {p: p, s: k ? pscore(p.name, k) : 0}; }).filter(function (x) { return x.s >= 0; });
      L.sort(function (a, b) { return a.s - b.s || a.p.name.localeCompare(b.p.name); });
      L = L.map(function (x) { return x.p; });
      $('gdp').innerHTML = '<option value="">Choose the party (' + L.length + ')</option>' + L.slice(0, 300).map(function (p) {
        return '<option value="' + p.id + '">' + esc(p.name) + (p.kind === 'supplier' ? ' (vendor)' : '') + '</option>'; }).join('');
      if (keep) $('gdp').value = String(keep); else if (k && L.length) $('gdp').value = String(L[0].id);
      var pk = $('gdpk');
      if (pk) {
        pk.innerHTML = k && !keep ? (L.length ? '<div class="gd-sm" style="margin:4px 0">Tap one:</div>' + L.slice(0, 8).map(function (p) {
          return '<button type="button" class="sec2 gd-pk" data-p="' + p.id + '">' + esc(p.name) + '</button>'; }).join('') : '<div class="msg e">No party with this name. Write the first part of the name, or + New party.</div>') : '';
        pk.querySelectorAll('[data-p]').forEach(function (b) { b.onclick = function () { $('gdp').value = b.getAttribute('data-p'); pk.innerHTML = ''; }; });
      }
    };
    fill('', P ? P.party_id : ''); $('gdq').oninput = function () { fill(this.value); };
    $('gdp').onchange = function () { if ($('gdpk')) $('gdpk').innerHTML = ''; };
    $('gdnp').onclick = function () { newParty(kind, fill); };
    D.querySelectorAll('#gdterms label').forEach(function (l) { l.onclick = function () { F.terms = l.getAttribute('data-v'); D.querySelectorAll('#gdterms label').forEach(function (x) { x.classList.toggle('on', x === l); }); gdRule('terms'); }; });
    D.querySelectorAll('#gdpay label').forEach(function (l) { l.onclick = function () { F.payer = l.getAttribute('data-v'); D.querySelectorAll('#gdpay label').forEach(function (x) { x.classList.toggle('on', x === l); }); }; });
    var showDay = function () {                  // v17px8: the day the goods went / came (not always today)
      var n = [0, 1, 2].filter(function (k) { return dayBack(k) === F.sdate; })[0];
      D.querySelectorAll('#gddt label').forEach(function (x) { var v = x.getAttribute('data-v'); x.classList.toggle('on', n == null ? v === 'x' : v === String(n)); });
      $('gdd').style.display = n == null ? '' : 'none'; $('gdd').value = F.sdate; $('gdd').max = dayBack(0);
      $('gddn').innerHTML = 'Date: <b>' + dmy(F.sdate) + '</b>' + (F.sdate !== dayBack(0) ? ' <span style="color:#b45309">(not today)</span>' : '');
    };
    D.querySelectorAll('#gddt label').forEach(function (l) { l.onclick = function () {
      var v = l.getAttribute('data-v');
      if (v === 'x') { D.querySelectorAll('#gddt label').forEach(function (x) { x.classList.toggle('on', x === l); }); $('gdd').style.display = ''; try { $('gdd').showPicker(); } catch (e) { $('gdd').focus(); } return; }
      F.sdate = dayBack(+v); showDay();
    }; });
    $('gdd').onchange = function () { if (/^\d{4}-\d{2}-\d{2}$/.test(this.value)) { F.sdate = this.value; showDay(); } };
    showDay();
    $('gdv').onchange = function () { var own = this.value === 'own'; $('gdpay').style.display = own ? 'none' : ''; $('gdvno').style.display = own ? '' : 'none'; gdRule('veh'); };
    $('gdit').onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); addItem(this); } };
    $('gdit').onchange = function () { addItem(this); };
    $('gdit').oninput = function () { liveType(this); };
    $('gdit').onfocus = function () { keepVisible(this); };
    $('gdback').onclick = function () { if (S) W.go('gslips', String(S.id)); else W.go('godown', ''); };
    $('gdsave').onclick = function () { save(this); };
    if (P) {
      D.querySelectorAll('#gdterms label').forEach(function (x) { x.classList.toggle('on', x.getAttribute('data-v') === F.terms); var i = x.querySelector('input'); if (i) i.checked = x.getAttribute('data-v') === F.terms; });
      $('gdv').value = P.vehicle || 'own'; if (!$('gdv').value) $('gdv').value = 'own'; $('gdv').onchange();
      D.querySelectorAll('#gdpay label').forEach(function (x) { x.classList.toggle('on', x.getAttribute('data-v') === F.payer); var i = x.querySelector('input'); if (i) i.checked = x.getAttribute('data-v') === F.payer; });
      if ($('gdvn')) $('gdvn').value = P.vehicle_no || '';
      $('gdn').value = P.note || '';
      if ($('gdg') && P.godown_id) $('gdg').value = String(P.godown_id);
    }
    if (S) $('gdsave').textContent = 'Save the slip changes';
    if ($('gddrx')) $('gddrx').onclick = function () { if (confirm('Drop the last unfinished entry and start a new one?')) { ddrop(kind); form(kind); } };
    draw();
  }
  function newParty(kind, fill) {
    var b = $('gdnpb');
    if (b.innerHTML) { b.innerHTML = ''; return; }
    b.innerHTML = '<div class="gd-np"><b>New party</b><label style="display:block">Full name (with place)<input id="npn" maxlength="80" style="width:100%;box-sizing:border-box" placeholder="e.g.: AKBAR STORE NOOR MOHD GOTH"></label>' +
      '<div class="gd-ch" id="npk"><label data-v="customer"' + (kind !== 'purchase' && kind !== 'vreturn' ? ' class="on"' : '') + '><input type="radio" name="npk">Customer</label>' +
      '<label data-v="supplier"' + (kind === 'purchase' || kind === 'vreturn' ? ' class="on"' : '') + '><input type="radio" name="npk">Vendor</label></div>' +
      '<div class="row"><label>Phone<input id="npp" maxlength="30" inputmode="tel"></label><label>Area / shehar<input id="npc" maxlength="60"></label></div>' +
      '<div class="row"><button type="button" id="npsave">Create party</button></div><div id="npm"></div></div>';
    var k = kind === 'purchase' || kind === 'vreturn' ? 'supplier' : 'customer';
    b.querySelectorAll('#npk label').forEach(function (l) { l.onclick = function () { k = l.getAttribute('data-v'); b.querySelectorAll('#npk label').forEach(function (x) { x.classList.toggle('on', x === l); }); }; });
    $('npsave').onclick = async function () {
      var n = $('npn').value.trim(); if (n.length < 3) return msg($('npm'), 'Write the party\'s full name');
      this.disabled = true;
      try {
        var r = await post('/api/gslip/party', {name: n, kind: k, phone: $('npp').value, city: $('npc').value});
        (W.PARTS || (W.PARTS = [])).push({id: r.id, name: r.name, kind: r.kind});
        try { if (typeof PARTS !== 'undefined' && PARTS !== W.PARTS) PARTS.push({id: r.id, name: r.name, kind: r.kind}); } catch (e) {}
        b.innerHTML = '<div class="msg k">New party made: ' + esc(r.name) + '</div>';
        $('gdq').value = ''; fill('', r.id); dkeep();
      } catch (e) { this.disabled = false; msg($('npm'), e.message); }
    };
    $('npn').focus();
  }
  function phone() { return W.innerWidth < 760 || ('ontouchstart' in W); }
  function keepVisible(el) {
    if (!el || !phone()) return;
    setTimeout(function () { var r = el.getBoundingClientRect(); if (r.top > 90 || r.top < 0) W.scrollBy(0, r.top - 70); }, 250);
  }
  function showPicks(el, v, live) {
    var box = $('gditm'); if (!box) return;
    var M = matches(v);
    if (!M.length && live) { box.innerHTML = ''; box.removeAttribute('data-v'); return; }
    box.setAttribute('data-v', v);
    box.innerHTML = M.length ? '<div class="muted" style="font-size:12.5px;margin:4px 0">Which item? Tap one:</div>' + M.map(function (x) {
      return '<button type="button" class="sec2 gd-pk" data-id="' + x.id + '">' + esc(x.label || x.name) + '</button>'; }).join('') :
      '<div class="msg e">"' + esc(v) + '" - no item with this name was found.</div>';
    box.querySelectorAll('.gd-pk').forEach(function (b) { b.onmousedown = function (e) { e.preventDefault(); }; b.onclick = function () { el.value = ''; addIt(itemById(+b.getAttribute('data-id'))); }; });
    keepVisible(el);
  }
  function addItem(el) {
    clearTimeout(LIVE);
    var v = el.value.trim(), box = $('gditm'); if (!v) return;
    var it = typeof W.findItem === 'function' ? W.findItem(v) : null;
    if (!it) { if (box.getAttribute('data-v') === v) return; showPicks(el, v, false); return; }
    el.value = ''; addIt(it);
  }
  var LIVE = null;
  function liveType(el) {
    var v = el.value.trim(), box = $('gditm'), lv = v.toLowerCase(); clearTimeout(LIVE);
    var ex = lv ? items().filter(function (i) { return String(i.label || '').toLowerCase() === lv; })[0] : null;
    if (ex) { el.value = ''; addIt(ex); return; }
    if (v.length < 2 || /^\d+$/.test(v)) { if (box && v.length < 2) { box.innerHTML = ''; box.removeAttribute('data-v'); } return; }
    LIVE = setTimeout(function () { if (el.value.trim() === v) showPicks(el, v, true); }, 250);
  }
  function addIt(it) {
    if (!it) return;
    var box = $('gditm'); box.innerHTML = ''; box.removeAttribute('data-v');
    var i = F.lines.findIndex(function (l) { return l.item_id === it.id; });
    if (i < 0) { F.lines.push({item_id: it.id, qty: '', rate: '', bori: '', bw: 50, brate: ''}); i = F.lines.length - 1; }
    draw();
    var q = D.querySelector((isKg(it) ? '.gd-b' : '.gd-q') + '[data-i="' + i + '"]'); if (q) { q.focus(); q.select(); }
  }
  function draw() {
    var box = $('gdlines');
    box.innerHTML = F.lines.length ? F.lines.map(function (l, i) {
      var it = itemById(l.item_id) || {label: 'Item', unit: ''}, kg = isKg(it);
      return '<div class="gd-l"><div class="nm">' + esc(String(it.label || it.name).replace(/ \([^)]*\)$/, '')) + ' <span class="muted" style="font-weight:400">(' + esc(it.unit) + ')</span>' +
        '<a data-x="' + i + '" title="Hatayein">&times;</a></div><div class="gd-in">' +
        (kg ? '<label>Bori<input class="gd-b" data-i="' + i + '" inputmode="decimal" value="' + esc(l.bori) + '"></label><label>Kg / bori<input class="gd-bw" data-i="' + i + '" inputmode="decimal" value="' + esc(l.bw) + '"></label>' : '') +
        '<label>' + (kg ? 'Total kg' : 'Qty (' + esc(it.unit) + ')') + '<input class="gd-q" data-i="' + i + '" inputmode="decimal" value="' + esc(l.qty) + '"></label>' +
        (kg ? '<label>Rate / bori<input class="gd-br" data-i="' + i + '" inputmode="decimal" value="' + esc(l.brate) + '"></label>' : '') +
        '<label>Rate' + (kg ? ' / kg' : '') + ' (optional)<input class="gd-r" data-i="' + i + '" inputmode="decimal" value="' + esc(l.rate) + '"></label>' +
        '<span class="gd-k" id="gdk' + i + '"></span></div></div>';
    }).join('') + '<div class="row" style="margin:6px 0"><button type="button" class="sec2" id="gdmore">+ Another item</button></div>' : '<p class="muted">Type the item name above or scan the barcode.</p>';
    if ($('gdmore')) $('gdmore').onclick = function () { var it = $('gdit'); if (it) { it.value = ''; it.focus(); keepVisible(it); } };
    function on(cls, fn) { box.querySelectorAll(cls).forEach(function (x) { x.oninput = function () { var i = +x.getAttribute('data-i'); fn(F.lines[i], x.value, i); calc(i); }; }); }
    on('.gd-q', function (l, v) { l.qty = v; });
    on('.gd-r', function (l, v) { l.rate = v; l.brate = ''; var b = D.querySelector('.gd-br[data-i="' + F.lines.indexOf(l) + '"]'); if (b) b.value = ''; });
    on('.gd-b', function (l, v, i) { l.bori = v; if (String(v).trim() !== '') { l.qty = String(r2(n0(v) * n0(l.bw))); var q = D.querySelector('.gd-q[data-i="' + i + '"]'); if (q) q.value = l.qty; } });
    on('.gd-bw', function (l, v, i) { l.bw = v; if (String(l.bori).trim() !== '') { l.qty = String(r2(n0(l.bori) * n0(v))); var q = D.querySelector('.gd-q[data-i="' + i + '"]'); if (q) q.value = l.qty; }
      if (String(l.brate).trim() !== '' && n0(v)) { l.rate = String(Math.round(n0(l.brate) / n0(v) * 10000) / 10000); var r = D.querySelector('.gd-r[data-i="' + i + '"]'); if (r) r.value = l.rate; } });
    on('.gd-br', function (l, v, i) { l.brate = v; if (n0(l.bw)) { l.rate = String(v).trim() === '' ? '' : String(Math.round(n0(v) / n0(l.bw) * 10000) / 10000); var r = D.querySelector('.gd-r[data-i="' + i + '"]'); if (r) r.value = l.rate; } });
    box.querySelectorAll('[data-x]').forEach(function (a) { a.onclick = function () { F.lines.splice(+a.getAttribute('data-x'), 1); draw(); }; });
    F.lines.forEach(function (l, i) { calc(i); });
    if (!F.edit) dkeep();
  }
  function calc(i) {
    var l = F.lines[i], it = itemById(l.item_id), q = n0(l.qty), k = $('gdk' + i); if (!k) return;
    var kg = kgOf(it, q), t = kg ? fq(kg) + ' kg' : '';
    if (n0(l.rate) && q) t += (t ? ' &middot; ' : '') + 'Rs ' + fm(r2(q * n0(l.rate)));
    k.innerHTML = t;
  }
  async function save(btn) {
    var bad = '';
    var lines = F.lines.map(function (l) {
      var q = n0(l.qty), r = n0(l.rate); if (q < 0 || r < 0) bad = 'Cannot write minus';
      return {item_id: l.item_id, qty: q, rate: r};
    }).filter(function (l) { return l.qty > 0; });
    if (bad) return msg($('gdm'), bad);
    var pid = $('gdp').value;
    if (!pid) return msg($('gdm'), 'Choose the party (or + New party)');
    if (!F.terms) return msg($('gdm'), 'Choose Ex or Delivered');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(F.sdate || '') || F.sdate > dayBack(0)) return msg($('gdm'), 'Choose the date properly (today, yesterday, day before ...)');
    if (!lines.length) return msg($('gdm'), 'Write the qty of every item');
    var v = $('gdv').value;
    btn.disabled = true;
    if (F.edit) {
      try {
        await post('/api/gslip/' + F.edit.id + '/edit', {date: F.sdate, party_id: pid, godown_id: $('gdg') ? $('gdg').value : F.edit.godown_id, terms: F.terms,
          vehicle_id: v === 'own' ? '' : v, vehicle_no: v === 'own' ? $('gdvn').value : '', fare_payer: v === 'own' ? '' : F.payer, note: $('gdn').value, lines: lines});
        W.go('gslips', String(F.edit.id));
      } catch (e) { btn.disabled = false; msg($('gdm'), e.message); }
      return;
    }
    dkeep();
    try {
      var r = await post('/api/gslip', {kind: F.kind, cid: F.cid, date: F.sdate, party_id: pid, godown_id: $('gdg') ? $('gdg').value : '', terms: F.terms,
        vehicle_id: v === 'own' ? '' : v, vehicle_no: v === 'own' ? $('gdvn').value : '', fare_payer: v === 'own' ? '' : F.payer, note: $('gdn').value, lines: lines});
      ddrop(F.kind); F = null;
      var wa = '';
      try { wa = waBtns(await get('/api/gslip/' + r.id)); } catch (e) {}
      FLASH = '<div class="gd-box"><div class="t">&#10004; ' + esc(r.number) + ' saved' + (r.date && r.date !== dayBack(0) ? ' (date ' + dmy(r.date) + ')' : '') + '</div><div>' + esc(r.party) + '. Office isi se bill banayega.' +
        (r.again ? ' (This slip was already saved before the internet went, it was not made twice.)' : '') + '</div>' + wa + '</div>';
      W.go('godown', '');
    } catch (e) {
      btn.disabled = false;
      if (netErr(e)) { dkeep(); msg($('gdm'), 'No internet, the slip is not saved yet. The entry is safe on the phone and will not be lost. Press "Save" again when the internet is back.'); }
      else msg($('gdm'), e.message);
    }
  }

  async function view(id, back) {
    var m = $('main'), r;
    try { r = await get('/api/gslip/' + id); } catch (e) { m.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    var h = '<h2>' + esc(r.number) + ' ' + kchip(r.kind) + '</h2><div class="card"><div><b>' + esc(r.party) + '</b> ' + chip(r) + '</div><div class="muted">' + sday(r) + ' &middot; ' + esc(r.by) +
      ' &middot; ' + (r.terms === 'pohnch' ? 'Pohnch' : 'Ex') + ' &middot; ' + gaadi(r) + '</div>' + (r.note ? '<div>Note: ' + esc(r.note) + '</div>' : '') +
      (r.cancel_note ? '<div class="msg e">Cancel: ' + esc(r.cancel_note) + '</div>' : '') +
      '<table style="margin-top:8px"><tr><th>Item</th><th class="r">Qty</th><th class="r">Rate</th></tr>' + r.lines.map(function (l) {
        return '<tr><td>' + esc(l.item) + ' <span class="muted">(' + esc(l.unit) + ')</span></td><td class="r">' + fq(l.qty) + '</td><td class="r">' + (l.rate ? fm(l.rate) : '') + '</td></tr>';
      }).join('') + '</table>' + waBtns(r) + '<div class="row" style="margin-top:8px">' +
      (r.status === 'open' && (r.by === (W.ME || {}).username || can('approve') || can('post')) ? '<button type="button" class="sec2" id="gdcan">Cancel</button>' : '') +
      '<button type="button" class="sec2" id="gdlist">Wapas</button></div><div id="gdm"></div></div>';
    m.innerHTML = h;
    $('gdlist').onclick = function () { W.go(back, ''); };
    if ($('gdcan')) $('gdcan').onclick = async function () {
      var why = prompt('Why cancel? (write the reason)'); if (!why) return;
      try { await post('/api/gslip/' + r.id + '/cancel', {reason: why}); view(r.id, back); } catch (e) { msg($('gdm'), e.message); }
    };
  }

  /* ================= the office: bill from the slip ================= */
  var LAST = '';
  W.SCREENS.gslips = async function (arg) {
    css(); await masters(); await meta();
    arg = String(arg || '');
    if (/^\d+$/.test(arg)) return bill(+arg);
    return list(arg);
  };
  async function list(k) {
    var m = $('main');
    m.innerHTML = '<h2>Godown slips</h2><p class="muted">Please wait...</p>';
    var open = [], done = [];
    try { open = await get('/api/gslip?status=open'); done = await get('/api/gslip?days=3'); } catch (e) { m.innerHTML = '<h2>Godown slips</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    done = done.filter(function (r) { return r.status !== 'open'; });
    var h = '<h2>Godown slips</h2>' + LAST; LAST = '';
    h += '<div class="card"><h3 style="margin-top:0">To be billed (' + open.length + ')</h3>' + (open.length ? open.map(card).join('') : '<p class="muted">No slip pending.</p>') + '</div>';
    h += '<div class="card"><h3 style="margin-top:0">Last 3 days: billed / cancelled</h3>' + (done.length ? done.map(card).join('') : '<p class="muted">Nothing.</p>') + '</div>';
    m.innerHTML = h;
    m.querySelectorAll('.gd-card[data-s]').forEach(function (c) { c.onclick = function () { W.go('gslips', c.getAttribute('data-s')); }; });
  }
  async function bill(id) {
    var m = $('main'), r;
    try { r = await get('/api/gslip/' + id); } catch (e) { m.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    if (r.status !== 'open') return view(id, 'gslips');
    var M = META || {vehicles: []}, doc = DOC[r.kind];
    var B = {lines: r.lines.map(function (l) { return {item_id: l.item_id, item: l.item, unit: l.unit, qty: l.qty, rate: l.rate || l.suggest || '', src: l.rate ? 'slip' : l.src}; })};
    var srcT = {slip: 'godown ne likha', party: 'is party ka pichla rate', last: 'pichla rate', list: 'rate list', '': 'write the rate'};
    m.innerHTML = '<h2>' + esc(r.number) + ' &rarr; ' + doc + ' bill ' + kchip(r.kind) + '</h2>' +
      '<div class="card"><div><b>' + esc(r.party) + '</b> <span class="muted">' + esc(r.party_kind === 'supplier' ? 'vendor' : 'customer') + '</span></div>' +
      '<div class="muted">' + sday(r) + ' &middot; ' + esc(r.by) + ' &middot; ' + (r.terms === 'pohnch' ? 'Pohnch' : 'Ex') + (r.note ? ' &middot; Note: ' + esc(r.note) : '') +
      (r.edited_by ? ' &middot; <b>edit: ' + esc(r.edited_by) + ' ' + dmy(r.edited_at) + '</b>' : '') + '</div>' +
      '<div class="row" style="margin-top:8px"><label>Bill date<input id="gbd" type="date" value="' + esc(r.date) + '"></label>' +
      '<label>Credit days<input id="gbc" inputmode="numeric" value="' + esc(r.credit_days || 0) + '" style="width:70px"></label>' +
      '<label>' + (doc === 'SI' ? 'Cash received now (Rs)' : doc === 'PI' ? 'Cash given now (Rs)' : doc === 'PR' ? 'Cash received back now (Rs)' : 'Cash given back now (Rs)') + '<input id="gbpaid" inputmode="decimal" value="0" style="width:90px"></label>' +
      '<label>Vehicle<select id="gbv"><option value="own">Party\'s own vehicle (no fare)</option>' + M.vehicles.map(function (v) { return '<option value="' + v.id + '">' + esc(v.name) + '</option>'; }).join('') + '</select></label>' +
      '<label>Fare<select id="gbp"><option value="us">We pay</option><option value="party">The party pays</option></select></label></div>' +
      '<table class="gd-tb" style="margin-top:8px"><tr><th>Item</th><th class="r">Qty</th><th class="r">Rate</th><th class="r">Amount</th></tr>' + B.lines.map(function (l, i) {
        return '<tr><td>' + esc(l.item) + ' <span class="muted">(' + esc(l.unit) + ')</span><div class="gd-sm" id="gbs' + i + '">' + esc(srcT[l.src || ''] || '') + '</div></td>' +
          '<td class="r"><input class="gb-q" data-i="' + i + '" inputmode="decimal" value="' + esc(l.qty) + '"></td>' +
          '<td class="r"><input class="gb-r" data-i="' + i + '" inputmode="decimal" value="' + esc(l.rate) + '"></td><td class="r" id="gba' + i + '"></td></tr>';
      }).join('') + '<tr><td colspan="3" class="r">Discount (Rs)</td><td class="r"><input id="gbdisc" inputmode="decimal" value="0" style="width:70px"></td></tr>' +
      '<tr><td colspan="3" class="r"><b>Total</b></td><td class="r"><b id="gbt"></b></td></tr></table>' +
      '<label style="display:block">Narration (bill par)<input id="gbn" maxlength="200" style="width:100%;box-sizing:border-box" value=""></label>' +
      '<div class="row" style="margin-top:8px"><button type="button" class="gd-ok" id="gbgo">' + doc + ' - make the bill</button><button type="button" class="sec2" id="gbed">Slip edit</button>' +
      '<button type="button" class="sec2" data-pr="' + r.id + '">Print slip</button><button type="button" class="sec2" id="gbcan">Slip cancel</button>' +
      '<button type="button" class="sec2" id="gbback">Wapas</button></div><div id="gbm"></div></div>';
    $('gbv').value = r.vehicle_id ? String(r.vehicle_id) : 'own';
    $('gbp').value = r.fare_payer === 'party' ? 'party' : 'us';
    var sync = function () { $('gbp').disabled = $('gbv').value === 'own'; };
    $('gbv').onchange = sync; sync();
    var tot = function () {
      var t = 0;
      B.lines.forEach(function (l, i) { var a = r2(n0(l.qty) * n0(l.rate)); t += a; var c = $('gba' + i); if (c) c.textContent = a ? fm(a) : ''; });
      $('gbt').textContent = fm(r2(t - n0($('gbdisc').value)));
    };
    m.querySelectorAll('.gb-q').forEach(function (x) { x.oninput = function () { B.lines[+x.getAttribute('data-i')].qty = x.value; tot(); }; });
    m.querySelectorAll('.gb-r').forEach(function (x) { x.oninput = function () { var i = +x.getAttribute('data-i'); B.lines[i].rate = x.value; $('gbs' + i).textContent = ''; tot(); }; });
    $('gbdisc').oninput = tot; tot();
    $('gbback').onclick = function () { W.go('gslips', ''); };
    $('gbed').onclick = function () { W.go('godown', 'edit:' + r.id); };
    $('gbcan').onclick = async function () {
      var why = prompt('Why cancel the slip? (write the reason)'); if (!why) return;
      try { await post('/api/gslip/' + r.id + '/cancel', {reason: why}); W.go('gslips', ''); } catch (e) { msg($('gbm'), e.message); }
    };
    $('gbgo').onclick = async function () {
      var miss = B.lines.filter(function (l) { return !(n0(l.rate) > 0) || !(n0(l.qty) > 0); });
      if (miss.length) return msg($('gbm'), 'Write the qty and rate of every item: ' + miss.map(function (l) { return l.item; }).join(', '));
      var paid = n0($('gbpaid').value), total = r2(B.lines.reduce(function (a, l) { return a + r2(n0(l.qty) * n0(l.rate)); }, 0) - n0($('gbdisc').value));
      if (paid < 0 || paid > total) return msg($('gbm'), 'Cash must be from 0 to the bill total (Rs ' + fm(total) + ')');
      var v = $('gbv').value, payer = $('gbp').value;
      var body = {type: doc, date: $('gbd').value || r.date, party_id: r.party_id, godown_id: r.godown_id, paid: paid, cash_account: '1100',
        discount: n0($('gbdisc').value), credit_days: Math.max(0, Math.round(n0($('gbc').value))), narration: $('gbn').value.trim(), gslip_id: r.id,
        lines: B.lines.map(function (l) { return {item_id: l.item_id, qty: n0(l.qty), rate: n0(l.rate)}; })};
      if (doc === 'SI') { if (v === 'own') body.own_vehicle = true; else { body.vehicle_id = +v; body.fare_payer = payer === 'party' ? 'customer' : 'us'; } }
      else if (v !== 'own') { body.vehicle_id = +v; body.slip_fare_payer = payer; }
      this.disabled = true;
      try {
        var x = await post('/api/invoices', body);
        if (x.pending) { LAST = '<div class="gd-box"><div class="t">' + esc(x.number) + ' went for approval</div><div>' + esc(x.message || '') + '</div></div>'; W.go('gslips', ''); return; }
        LAST = '<div class="gd-box"><div class="t">&#10004; ' + esc(x.number) + ' made: Rs ' + fm(x.total) + '</div><div>' + esc(r.number) + ', ' + esc(r.party) +
          (x.fare ? ' &middot; fare Rs ' + fm(x.fare) : '') + '</div>' + ((x.warnings || []).length ? '<div class="gd-sm">' + x.warnings.map(esc).join('<br>') + '</div>' : '') +
          (x.fare_note ? '<div class="gd-sm">' + esc(x.fare_note) + '</div>' : '') + '<div class="row" style="margin-top:6px"><a class="l" href="/print/invoice/' + x.id + '" target="_blank">Print</a></div></div>';
        W.go('gslips', '');
      } catch (e) { this.disabled = false; msg($('gbm'), e.message); }
    };
  }
})();
