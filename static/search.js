/* Karvaan v12u - main search: one box (top bar button, Ctrl+K or /) to find any screen the user may open (English or
   Roman Urdu words), a customer / vendor, an item, or a bill / chalan / order / voucher by its number.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return !p || p === 'any' || (typeof W.can === 'function' && W.can(p)); }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 2}); }
  function fq(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function norm(s) { return String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim(); }
  function every(n, q) { var w = q.split(' ').filter(Boolean); return w.length > 1 && w.every(function (x) { return n.indexOf(x) >= 0; }); }   // v13b: "masood 10 kg" finds it

  /* words people use for each screen (English and Roman Urdu), so a screen is found by any of them */
  var KW = {
    'dash|': 'home dashboard summary aaj ki sale profit munafa', 'mywork|': 'my work kaam tasks pending notification', 'approvals|pending': 'approve approval pending manzoori',
    'myentries|': 'my entries meri entries', 'smartaudit|': 'audit ghalti mistake double', 'audit|': 'activity log history kis ne kya kiya', 'deleted|': 'deleted void delete mitaye',
    'useract|': 'user working time hazri attendance', 'lateentries|': 'late entries back date purani tareekh', 'cashbook|': 'cash book rokar naqad cash in hand galla',
    'voucher|journal': 'jv journal voucher adjust', 'daybook|JV': 'jv list journal', 'ledger|head': 'head statement account ledger',
    'ledger|party': 'party statement khata ledger hisab customer balance udhaar baqaya vendor statement', 'parties|': 'parties customer vendor gahak party new party naya account',
    'coa|': 'chart of accounts accounts list', 'voucher|receipt': 'receipt payment expense wusooli adaigi kharcha paisa aaya gaya cash bank cheque raseed jama',
    'pdc|': 'post dated cheque pdc cheque', 'doc|PI': 'purchase invoice khareed bill vendor maal aaya', 'cf_purchases|': 'purchase list khareed bills',
    'gatepass|': 'gatepass register tally', 'tinentry|': 'tin gallon kanastar khali dabba empties', 'doc|PR': 'purchase return khareed wapsi vendor wapas',
    'millpu|': 'mill pickup mill rate', 'parties|supplier': 'vendor supplier mill party', 'po|': 'purchase order po order dena mangwana', 'polist|': 'po list purchase orders',
    'ordersheet|': 'order sheet kya mangwana reorder', 'expiry|': 'expiry expire purana maal', 'polist|receive': 'grn receive po maal aaya', 'purrep|purchase': 'purchase report company brand',
    'tpana|': 'tp analysis trade price', 'inquiry|': 'price stock inquiry rate pata', 'items|Goods': 'items products maal item list add item naya item', 'companies|': 'companies brands products',
    'sledger|Goods': 'item ledger maal ka hisab stock ledger', 'aging|supplier': 'purchase aging vendor dena hai', 'doc|PB': 'bardana purchase empty bags bori khali',
    'items|Bardana': 'bardana items bori', 'sledger|Bardana': 'bardana ledger bori', 'doc|SI': 'sale invoice bill farokht bech naya bill sale bill',
    'cf_sales|': 'sale list bills farokht', 'doc|MS': 'material sale chokar bran', 'doc|DC': 'delivery chalan gaari maal bhejna', 'chlist|': 'chalans list make bill chalan se bill',
    'orders|': 'orders order book aziz order list', 'orders|new': 'new order naya order order lena order dalna', 'loading|': 'loading load chalan load karna godown gaari maal load',
    'items|all': 'products list items maal rate', 'invlist|SI': 'sale ledger sales register', 'doc|SR': 'sale return wapsi customer wapas', 'doc|VR': 'sale return vendor mill wapsi',
    'aging|customer': 'sale aging udhaar overdue lena hai recovery wusooli baqaya', 'ratings|': 'customer rating kaun waqt pe deta', 'purrep|sale': 'sale report company brand',
    'ctlist|PC': 'purchase contract sauda', 'ctlist|SC': 'sale contract sauda', 'doc|PC': 'new purchase contract sauda', 'doc|SC': 'new sale contract sauda',
    'trip|': 'new trip mill trip direct', 'trips|': 'trips list mill', 'fullrates|': 'full rate daily cut atta rate', 'freight|': 'freight kiraya transport gaari',
    'fares|': 'vehicle fares kiraya', 'tsummary|pay': 'pay vehicle kiraya dena transporter', 'tsummary|': 'transport summary', 'parties|transporter': 'vehicles gaariyan transporter',
    'pos|': 'pos counter retail wholesale bill', 'possum|': 'counter summary', 'pos|return': 'pos return counter wapsi', 'poscash|': 'counter cash report galla',
    'posudhaar|': 'counter udhaar kis ne dena', 'rates|': 'counter rates retail wholesale rate list', 'cuts|': 'daily cut atta rate', 'stock|': 'stock report maal kitna hai godown stock',
    'transfer|': 'godown transfer maal shift', 'adjust|': 'stock adjustment kam zyada', 'godowns|': 'godowns godown list', 'count|': 'stock count ginti count',
    'countchk|': 'check stock count', 'countrep|': 'leakage count report chori kami', 'countset|': 'count settings', 'barcodes|': 'barcode labels sticker',
    'oilstock|': 'oil stock tanki tank', 'tins|': 'tins gallons customers kanastar', 'oilsetup|': 'oil setup', 'staff|': 'staff salary tankhwah employee mulazim',
    'salsheet|': 'salary sheet tankhwah', 'saladv|': 'advance staff peshgi', 'staffst|': 'staff statement', 'wages|': 'daily wages mazdoori labour', 'wagesetup|': 'labourers mazdoor rates',
    'wagerep|': 'labour report mazdoori', 'invlist|PI': 'purchase ledger register', 'sbi|': 'profit by item munafa', 'tb|': 'trial balance', 'pl|': 'profit loss munafa nuqsan',
    'bs|': 'balance sheet', 'aging|transporter': 'transporter aging', 'daybook|': 'daily activity day book aaj ki entries', 'ledger|': 'account statement ledger',
    'unpurchased|': 'sales without purchase bina khareed', 'import|': 'import excel', 'users|': 'users password role user banana', 'settings|': 'settings backup setting'
  };

  var css = D.createElement('style'); css.id = 'gscss';
  css.textContent = '.gs-ov{position:fixed;inset:0;background:rgba(15,23,42,.45);z-index:100000;display:flex;justify-content:center;align-items:flex-start;padding-top:7vh}' +
    '.gs-box{background:#fff;width:min(680px,94vw);border-radius:14px;box-shadow:0 18px 50px rgba(0,0,0,.3);overflow:hidden;display:flex;flex-direction:column;max-height:82vh}' +
    '.gs-in{border:0;border-bottom:1px solid #e2e8f0;font-size:18px;padding:14px 16px;outline:0;width:100%;box-sizing:border-box}' +
    '.gs-res{overflow-y:auto;padding:4px 0 8px}.gs-g{font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:.5px;padding:10px 16px 4px}' +
    '.gs-r{display:flex;align-items:center;gap:10px;padding:8px 16px;cursor:pointer}.gs-r.on{background:#eff6ff}.gs-r .l{flex:1;min-width:0}' +
    '.gs-r .t{font-weight:600;color:#0f172a;font-size:14.5px}.gs-r .s{font-size:12px;color:#64748b;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}' +
    '.gs-r .k{font-size:11px;color:#94a3b8}.gs-a{font-size:12px;padding:3px 9px;border-radius:8px;border:1px solid #bfdbfe;background:#eff6ff;color:#1d4ed8;cursor:pointer;white-space:nowrap}' +
    '.gs-f{font-size:11.5px;color:#64748b;padding:8px 16px;border-top:1px solid #f1f5f9}.gs-e{padding:14px 16px;color:#64748b;font-size:13px}' +
    '.gs-v{position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:100001;display:flex;align-items:center;justify-content:center}' +
    '.gs-vb{background:#fff;width:min(900px,96vw);height:90vh;border-radius:12px;display:flex;flex-direction:column;overflow:hidden}.gs-vb iframe{flex:1;border:0;width:100%}' +
    '.gs-vh{display:flex;gap:8px;align-items:center;padding:8px 12px;border-bottom:1px solid #e2e8f0}.gs-vh b{flex:1}' +
    '.gs-tb span{margin-left:4px}@media (max-width:800px){.gs-tb span{display:none}.gs-in{font-size:16px}}';
  D.head.appendChild(css);

  /* ---------------- recent ---------------- */
  function rkey() { return 'gs_recent_' + ((W.ME && W.ME.username) || ''); }
  function recent() { try { return JSON.parse(W.localStorage.getItem(rkey()) || '[]') || []; } catch (e) { return []; } }
  function remember(k) { try { var r = recent().filter(function (x) { return x !== k; }); r.unshift(k); W.localStorage.setItem(rkey(), JSON.stringify(r.slice(0, 12))); } catch (e) {} }

  /* ---------------- index of the screens this user may open ---------------- */
  function screens() {
    var out = [], seen = {};
    function add(label, grp, s, a, p) {
      if (!s || !can(p) || typeof W.SCREENS[s] !== 'function' && s !== 'mywork') return;
      if (typeof W.scopeAllowed === 'function' && !W.scopeAllowed(s, a)) return;          // v13b: only his own work
      var k = s + '|' + (a || '');
      if (seen[k]) { seen[k].sub += ', ' + grp; seen[k].hay += ' ' + norm(grp); return; }
      var e = {key: 'm:' + k, label: label, sub: grp, hay: norm(label + ' ' + grp + ' ' + (KW[k] || KW[s + '|'] || '')), s: s, a: a || ''};
      seen[k] = e; out.push(e);
    }
    (W.MENU || []).forEach(function (g) {
      if (g.go) add(g.t, 'Menu', g.go[0], g.go[1] || '', g.p);
      (g.items || []).forEach(function (it) { if (it[0] !== 'sec') add(it[0], g.t, it[1], it[2], it[3]); });
    });
    return out;
  }
  function match(e, toks, q) {
    var l = norm(e.label), sc = 10;
    for (var i = 0; i < toks.length; i++) if (l.indexOf(toks[i]) < 0 && (' ' + e.hay).indexOf(' ' + toks[i]) < 0) return -1;   // the name anywhere, other words from their start
    if (l.indexOf(q) === 0) sc += 40; else if (l.indexOf(q) >= 0) sc += 20;
    toks.forEach(function (t) { if ((' ' + l).indexOf(' ' + t) >= 0) sc += 8; });
    var r = recent().indexOf(e.key); if (r >= 0) sc += 12 - r;
    return sc;
  }

  /* ---------------- the box ---------------- */
  var RES = [], ON = 0, IDX = [], TM = null, SEQ = 0;
  function open() {
    if ($('gsov')) { $('gsin').focus(); return; }
    IDX = screens(); lastbuy();
    var ov = D.createElement('div'); ov.className = 'gs-ov'; ov.id = 'gsov';
    ov.innerHTML = '<div class="gs-box" role="dialog" aria-label="Search"><input class="gs-in" id="gsin" type="search" autocomplete="off" ' +
      'placeholder="Search: screen, customer, item, bill no... (talaash karein)"><div class="gs-res" id="gsres"></div>' +
      '<div class="gs-f">Type a screen name (sale bill, khata, stock, order...), a customer or item name, or a bill / chalan / order number. ' +
      '&uarr; &darr; to move, Enter to open, Esc to close.</div></div>';
    D.body.appendChild(ov);
    ov.addEventListener('mousedown', function (ev) { if (ev.target === ov) close(); });
    var inp = $('gsin');
    inp.oninput = function () { draw(inp.value); };
    inp.onkeydown = function (ev) {
      if (ev.key === 'ArrowDown') { ev.preventDefault(); mark(Math.min(ON + 1, RES.length - 1)); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); mark(Math.max(ON - 1, 0)); }
      else if (ev.key === 'Enter') { ev.preventDefault(); if (RES[ON]) run(RES[ON]); }
      else if (ev.key === 'Escape') { ev.preventDefault(); close(); }
    };
    draw('');
    setTimeout(function () { inp.focus(); }, 0);
  }
  function close() { var o = $('gsov'); if (o) o.remove(); clearTimeout(TM); }
  function mark(i) {
    ON = i;
    D.querySelectorAll('#gsres .gs-r').forEach(function (r) { r.classList.toggle('on', +r.getAttribute('data-i') === i); });
    var a = D.querySelector('#gsres .gs-r.on'); if (a && a.scrollIntoView) a.scrollIntoView({block: 'nearest'});
  }
  function row(e, i) {
    return '<div class="gs-r' + (i === ON ? ' on' : '') + '" data-i="' + i + '"><div class="l"><div class="t">' + esc(e.label) + '</div>' + (e.sub ? '<div class="s' + (e.wrap ? ' gs-w' : '') + '">' + esc(e.sub) + '</div>' : '') + '</div>' +
      (e.alt ? e.alt.map(function (a, j) { return '<span class="gs-a" data-a="' + j + '">' + esc(a.label) + '</span>'; }).join('') : '') + '</div>';
  }
  function draw(qraw) {
    var q = norm(qraw), toks = q ? q.split(' ') : [], groups = [];
    RES = []; ON = 0;
    var sc = [];
    if (!q) {
      var rec = recent(), byKey = {};
      IDX.forEach(function (e) { byKey[e.key] = e; });
      var r = rec.map(function (k) { return byKey[k]; }).filter(Boolean).slice(0, 8);
      if (r.length) groups.push(['Recent', r]);
      groups.push(['Screens', IDX.filter(function (e) { return r.indexOf(e) < 0; }).slice(0, 8)]);
    } else {
      IDX.forEach(function (e) { var s = match(e, toks, q); if (s >= 0) sc.push([s, e]); });
      sc.sort(function (a, b) { return b[0] - a[0]; });
      if (sc.length) groups.push(['Screens', sc.slice(0, 8).map(function (x) { return x[1]; })]);
      var P = parties(q, qraw); if (P.length) groups.push(['Customers / vendors', P]);
      var I = items(q, qraw); if (I.length) groups.push(['Items', I]);
    }
    render(groups, qraw);
    if (q && /\d/.test(qraw) && can('view')) {
      clearTimeout(TM); var my = ++SEQ;
      TM = setTimeout(function () {
        W.api('GET', '/api/find?q=' + encodeURIComponent(qraw.trim()), 0, 0, 0, 1).then(function (d) {
          if (my !== SEQ || !$('gsov') || !d || !d.length) return;
          groups.unshift(['Bills and documents', d.map(docEntry)]);
          render(groups, qraw);
        }).catch(function () {});
      }, 220);
    }
  }
  function render(groups, qraw) {
    var h = '', i = 0; RES = [];
    groups.forEach(function (g) {
      if (!g[1].length) return;
      h += '<div class="gs-g">' + esc(g[0]) + '</div>';
      g[1].forEach(function (e) { RES.push(e); h += row(e, i++); });
    });
    if (!RES.length) h = '<div class="gs-e">Nothing found for "' + esc(qraw) + '". Try another word (e.g. bill, khata, stock, order) or a number.</div>';
    var box = $('gsres'); if (!box) return;
    box.innerHTML = h; if (ON >= RES.length) ON = 0;
    box.querySelectorAll('.gs-r').forEach(function (r) {
      r.onclick = function (ev) {
        var e = RES[+r.getAttribute('data-i')], a = ev.target.closest('[data-a]');
        if (a && e.alt) { close(); e.alt[+a.getAttribute('data-a')].run(); return; }
        run(e);
      };
      r.onmousemove = function () { if (+r.getAttribute('data-i') !== ON) mark(+r.getAttribute('data-i')); };
    });
  }
  function run(e) {
    close();
    if (e.key && e.key.indexOf('m:') === 0) { remember(e.key); W.go(e.s, e.a); return; }
    if (e.run) e.run();
  }

  /* ---------------- customers / vendors and items (already loaded on the screen) ---------------- */
  function parties(q, qraw) {
    var mayKhata = can('reports'), mayOrder = can('order');
    if (q.length < 2 || !(mayKhata || mayOrder)) return [];
    var d = String(qraw).replace(/\D/g, '');
    var L = (W.PARTS || []).filter(function (p) {
      var n = norm(p.name);
      return n.indexOf(q) >= 0 || every(n, q) || (d.length >= 3 && String(p.phone || '').replace(/\D/g, '').indexOf(d) >= 0) || norm(p.city).indexOf(q) === 0;
    });
    L.sort(function (a, b) { return (norm(a.name).indexOf(q) === 0 ? 0 : 1) - (norm(b.name).indexOf(q) === 0 ? 0 : 1) || a.name.localeCompare(b.name); });
    return L.slice(0, 6).map(function (p) {
      var kind = {customer: 'Customer', supplier: 'Vendor', transporter: 'Vehicle'}[p.kind] || p.kind;
      function khata() { W.CF = W.CF || {st: {}}; W.CF.st = W.CF.st || {}; W.CF.st.ps = W.CF.st.ps || {}; W.CF.st.ps.pre = {t: 'p', id: p.id}; W.go('ledger', 'party'); }
      function order() { W.__orderParty = p.id; W.go('orders', 'new'); }
      var alt = [];
      if (mayKhata) alt.push({label: 'Khata', run: khata});
      if (mayOrder && p.kind === 'customer') alt.push({label: 'Naya order', run: order});
      return {label: p.name, sub: kind + (p.city ? ' - ' + p.city : '') + (p.phone ? ' - ' + p.phone : '') + (mayKhata ? ' - Balance Rs ' + fm(p.balance) : ''),
        alt: alt, run: mayKhata ? khata : order};
    });
  }
  /* v17lb: each item's live stock and last purchase rate (even when the stock is zero) */
var LB = null, LBT = 0, LBW = 0, LBH = 0;
function fr(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
function lastbuy() {
if (LBW || (LB && Date.now() - LBT < 30000) || typeof W.api !== 'function' || !can('view')) return;
LBW = 1;
W.api('GET', '/api/lastbuy', 0, 0, 0, 1).then(function (d) {
var m = {};
((d && d.rows) || []).forEach(function (r) { m[r[0]] = r; });
LB = m; LBH = d && d.hidden ? 1 : 0; LBT = Date.now(); LBW = 0;
var inp = $('gsin');
if (inp && $('gsov') && norm(inp.value).length >= 2) { var keep = ON; draw(inp.value); if (keep > 0 && keep < RES.length) mark(keep); }
}).catch(function () { LBW = 0; LBT = Date.now(); if (!LB) { LB = {}; LBH = 1; } });
}
function itemSub(it) {
if (!$('gslbcss')) { var cs = D.createElement('style'); cs.id = 'gslbcss'; cs.textContent = '.gs-r .s.gs-w{white-space:normal;overflow:visible;text-overflow:clip}'; D.head.appendChild(cs); }
var r = LB && LB[it.id], st = 'Stock ' + fq(r ? r[1] : it.on_hand) + ' ' + (it.unit || '');
if (!LB || LBH) return st;
if (r && r[2]) return 'Last purchase Rs ' + fr(r[2]) + (r[3] && Math.abs(r[3] - r[2]) >= 0.01 ? ' (cost Rs ' + fr(r[3]) + ')' : '') + (r[4] ? ' on ' + dmy(r[4]) : '') + ' - ' + st + (r[5] ? ' - ' + r[5] : '');
return 'No purchase bill yet' + (r && r[6] ? ' (avg cost Rs ' + fr(r[6]) + ')' : '') + ' - ' + st;
}
function items(q, qraw) {
lastbuy();
    if (q.length < 2 || !can('view')) return [];
    var raw = String(qraw).trim();
    var L = (W.ITEMS || []).filter(function (it) { return it.active && (norm(it.label).indexOf(q) >= 0 || every(norm(it.label), q) || (it.barcode && it.barcode === raw) || (it.old_barcodes && (' ' + it.old_barcodes + ' ').indexOf(' ' + raw + ' ') >= 0)); });
    L.sort(function (a, b) { return (norm(a.label).indexOf(q) === 0 ? 0 : 1) - (norm(b.label).indexOf(q) === 0 ? 0 : 1); });
    return L.slice(0, 6).map(function (it) {
      return {label: it.label, sub: itemSub(it), wrap: 1,
        run: function () { if (typeof W.scopeAllowed !== 'function' || W.scopeAllowed('sledger')) W.go('sledger', String(it.id)); }};
    });
  }

  /* ---------------- bills / chalans / orders / vouchers by number ---------------- */
  function docEntry(d) {
    var url = {invoice: (d.pos && can('pos') ? '/print/pos2/' : '/print/invoice/') + d.id, chalan: '/print/chalan/' + d.id, voucher: '/print/voucher/' + d.id,
      contract: '/print/contract/' + d.id}[d.kind];
    return {label: d.number + '  ' + d.title, sub: [d.party, dmy(d.date), d.amount != null ? 'Rs ' + fm(d.amount) : '', d.status && d.status !== 'posted' ? d.status : ''].filter(Boolean).join(' - '),
      run: d.kind === 'order' ? function () { W.go('orders', String(d.id)); } : function () { view(d.number + '  ' + d.title, url); }};
  }
  function view(title, url) {
    var v = D.createElement('div'); v.className = 'gs-v'; v.id = 'gsview';
    v.innerHTML = '<div class="gs-vb"><div class="gs-vh"><b>' + esc(title) + '</b><button type="button" id="gsvp">Print</button><button type="button" class="sec2" id="gsvc">Close</button></div>' +
      '<iframe title="' + esc(title) + '" src="' + esc(url) + '"></iframe></div>';
    D.body.appendChild(v);
    $('gsvc').onclick = function () { v.remove(); };
    $('gsvp').onclick = function () { W.open(url + '?print=1', '_blank'); };
    v.addEventListener('mousedown', function (ev) { if (ev.target === v) v.remove(); });
  }

  /* ---------------- the button (top bar on the computer and on the phone) and the keys ---------------- */
  function addBtn() {
    var r = D.querySelector('#cf-top .cf-right');
    if (r && !$('gsbtn2')) {
      var c = D.createElement('span'); c.className = 'cf-chip gs-tb'; c.id = 'gsbtn2'; c.setAttribute('role', 'button'); c.tabIndex = 0; c.title = 'Search (Ctrl+K)';
      c.innerHTML = '&#128269;<span>Search</span>'; c.onclick = open; r.insertBefore(c, r.firstChild);
    }
    var t = $('topbar');
    if (t && !$('gsbtn')) {
      var b = D.createElement('button'); b.type = 'button'; b.className = 'tb gs-tb'; b.id = 'gsbtn'; b.title = 'Search'; b.setAttribute('aria-label', 'Search');
      b.innerHTML = '&#128269;<span>Search</span>'; b.onclick = open;
      var who = t.querySelector('.who'); t.insertBefore(b, who || null);
    }
  }
  var pend = false;
  var mo = new MutationObserver(function () { if (pend) return; pend = true; setTimeout(function () { pend = false; addBtn(); }, 60); });
  var root = $('root') || D.body; mo.observe(root, {childList: true, subtree: true});
  addBtn();
  D.addEventListener('keydown', function (ev) {
    if (!W.ME) return;
    var k = (ev.key || '').toLowerCase(), t = ev.target, typing = t && (/^(input|textarea|select)$/i.test(t.tagName) || t.isContentEditable);
    if ((ev.ctrlKey || ev.metaKey) && k === 'k') { ev.preventDefault(); open(); }
    else if (k === '/' && !typing && !ev.ctrlKey && !ev.metaKey && !ev.altKey) { ev.preventDefault(); open(); }
  });
  W.openSearch = open;
})();
