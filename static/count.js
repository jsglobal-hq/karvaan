/* Karvaan v12q - stock count: today's count list for the store manager (blind count, full packs + loose),
   checking by the owner / manager, posting the differences, leakage report and settings.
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
  function f2(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function f0(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 0}); }
  function fq(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function today() { return typeof W.today === 'function' ? W.today() : new Date().toISOString().slice(0, 10); }
  function msg(el, t, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>'; }
  function css() {
    if ($('cntcss')) return;
    var s = D.createElement('style'); s.id = 'cntcss';
    s.textContent = '.cn-bar{height:10px;background:#e2e8f0;border-radius:6px;overflow:hidden;margin:6px 0}.cn-bar i{display:block;height:100%;background:#16a34a}' +
      '.cn-line{border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;margin:8px 0;background:#fff}.cn-line.done{border-color:#86efac;background:#f0fdf4}' +
      '.cn-line.again{border-color:#fca5a5;background:#fef2f2}.cn-line .nm{font-weight:700;font-size:15px}.cn-line .sb{color:#64748b;font-size:12px}' +
      '.cn-in{display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end;margin-top:8px}.cn-in label{font-size:12px;color:#475569;display:flex;flex-direction:column;gap:3px}' +
      '.cn-in input{width:110px;font-size:17px;padding:8px}.cn-in input.pp{width:80px;font-size:15px}.cn-tot{font-weight:700;color:#1e3a8a;min-width:120px;padding-bottom:10px}' +
      '.cn-ok{color:#15803d;font-weight:700;font-size:13px;margin-top:6px}.cn-tag{display:inline-block;padding:1px 8px;border-radius:9px;font-size:11px;font-weight:700;margin-left:6px}' +
      '.cn-tag.r{background:#fee2e2;color:#b91c1c}.cn-tag.y{background:#fef3c7;color:#92400e}.cn-tag.g{background:#dcfce7;color:#166534}.cn-tag.b{background:#dbeafe;color:#1e40af}' +
      '.cn-sum{display:flex;flex-wrap:wrap;gap:10px;margin:6px 0 10px}.cn-sum div{background:#f1f5f9;border-radius:10px;padding:8px 12px;min-width:130px}' +
      '.cn-sum b{display:block;font-size:18px}.cn-sum span{font-size:12px;color:#64748b}.cn-neg{color:#b91c1c}.cn-pos{color:#15803d}' +
      '.cn-t td{vertical-align:middle}.cn-t tr.big td{background:#fff7ed}.cn-t tr.skip td{opacity:.5}.cn-why{font-size:11px;color:#9a3412}' +
      '@media (max-width:760px){.cn-in input{width:90px}}';
    D.head.appendChild(s);
  }

  /* ================= menu ================= */
  if (Array.isArray(W.MENU)) {
    var stk = W.MENU.filter(function (g) { return g.k === 'stk'; })[0];
    if (stk && !stk.items.some(function (x) { return x[1] === 'count'; })) {
      var at = stk.items.findIndex(function (x) { return x[1] === 'godowns'; });
      stk.items.splice(at < 0 ? stk.items.length : at + 1, 0, ['sec', 'Stock count'], ['Stock count (today)', 'count', '', 'stock'],
        ['Check stock counts', 'countchk', '', 'approve'], ['Stock count report (leakage)', 'countrep', '', 'reports'], ['Stock count settings', 'countset', '', 'users']);
    }
    if (stk && !stk.items.some(function (x) { return x[3] === 'countview'; })) {         // v12w: purchaser / accountant see the plus / minus
      var at2 = stk.items.findIndex(function (x) { return x[1] === 'countchk'; });
      stk.items.splice(at2 < 0 ? stk.items.length : at2 + 1, 0, ['Stock count results (plus / minus)', 'countchk', '', 'countview']);
    }
  }

  /* ================= the counter: today's lists and counting ================= */
  W.SCREENS.count = async function (arg) {
    css(); var m = $('main');
    if (arg) return countSheet(+arg);
    m.innerHTML = '<h2>Stock count</h2><div class="card"><p class="muted">Loading...</p></div>';
    var L; try { L = await get('/api/count/sheets?status=open'); } catch (e) { m.innerHTML = '<h2>Stock count</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var h = '<h2>Stock count</h2><div class="card"><p class="muted" style="margin-top:0">Every day the ERP makes a short list of items to count. Count them on the shelf and in the godown, ' +
      'then send the list for checking. The computer stock is not shown to the one who counts.</p>';
    if (!L.length) h += '<p><b>Nothing to count now.</b> Today\'s list comes by itself in My work.</p>';
    L.forEach(function (s) {
      var p = s.items ? Math.round(s.counted * 100 / s.items) : 0;
      h += '<div class="cn-line' + (s.counted === s.items ? ' done' : '') + '"><div class="nm">' + esc(s.number) + ' &middot; ' + esc(s.godown || '') +
        (s.late ? '<span class="cn-tag r">late</span>' : '') + (s.again ? '<span class="cn-tag r">' + s.again + ' to count again</span>' : '') + '</div>' +
        '<div class="sb">' + esc(s.title || '') + ' &middot; ' + dmy(s.date) + ' &middot; for ' + esc(s.assigned.join(', ') || 'anyone') + '</div>' +
        '<div class="cn-bar"><i style="width:' + p + '%"></i></div><div class="row" style="align-items:center"><span>' + s.counted + ' of ' + s.items + ' counted</span>' +
        '<span style="flex:1"></span><button type="button" onclick="go(\'count\',\'' + s.id + '\')">Count</button></div></div>';
    });
    h += '</div>';
    if (can('approve')) {
      h += '<div class="card noprint"><h3 style="margin-top:0">Make a count list now</h3><div class="row" style="align-items:flex-end"><label>Godown<select id="cng"></select></label>' +
        '<label>Which items<select id="cnk"><option value="today">Today\'s kind of list (items that look wrong first)</option><option value="full">Full count: every item with stock</option></select></label>' +
        '<label>Company (full count)<select id="cnc"><option value="all">All companies</option></select></label><button type="button" id="cnb">Make the list</button></div><div id="cnm"></div>' +
        '<p class="muted">Lists go to the people chosen in <a class="l" onclick="go(\'countset\')">Stock count settings</a>. Check the counted lists in <a class="l" onclick="go(\'countchk\')">Check stock counts</a>.</p></div>';
    }
    m.innerHTML = h;
    if ($('cnb')) {
      try {
        var c = can('users') ? await get('/api/count/conf').catch(function () { return null; }) : null;
        if (!c && !(W.GODOWNS || []).length && typeof W.loadMasters === 'function') { try { await W.loadMasters(); } catch (e) {} }
        var gs = c ? c.godowns : (W.GODOWNS || []).filter(function (g) { return g.active !== 0; });
        $('cng').innerHTML = gs.map(function (g) { return '<option value="' + g.id + '">' + esc(g.name) + '</option>'; }).join('');
        var cos = await get('/api/companies').catch(function () { return []; });
        (Array.isArray(cos) ? cos : (cos.companies || [])).forEach(function (x) { $('cnc').insertAdjacentHTML('beforeend', '<option value="' + x.id + '">' + esc(x.name) + '</option>'); });
        $('cnc').insertAdjacentHTML('beforeend', '<option value="0">No company</option>');
      } catch (e) {}
      $('cnb').onclick = async function () {
        var b = this; b.disabled = true;
        try { var r = await post('/api/count/new', {godown_id: $('cng').value, kind: $('cnk').value, company_id: $('cnc').value}); go('count', String(r.id)); }
        catch (e) { b.disabled = false; msg($('cnm'), e.message, !!e.pending); }
      };
    }
  };

  var CS = null;
  async function countSheet(id) {
    var m = $('main');
    try { CS = await get('/api/count/sheet/' + id); } catch (e) { m.innerHTML = '<h2>Stock count</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    if (typeof W.loadMasters === 'function' && !(W.ITEMS || []).length) { try { await W.loadMasters(); } catch (e) {} }
    var open = CS.status === 'open';
    var h = '<h2>Stock count ' + esc(CS.number) + '</h2><div class="card"><div class="row" style="align-items:center"><b>' + esc(CS.godown || '') + '</b><span class="muted">' + dmy(CS.date) + '</span>' +
      '<span style="flex:1"></span><a class="l" href="/print/count/' + CS.id + '" target="_blank">Print the list (paper)</a></div>' +
      '<div class="cn-bar"><i id="cnp" style="width:0"></i></div><div id="cnpt" class="muted"></div>' +
      (open ? (CS.kind === 'verify' ? '<p class="muted" style="margin:6px 0"><b>Stock confirm:</b> each item shows the stock in the books. If the shelf / godown has the same, press <b>OK</b>. ' +
        'If it is less or more, write what is really there and press <b>Save</b> (0 if there is none). ' +
        'An item on the shelf / in the godown that is not on the list: type its name in <b>Find an item</b> below or scan its barcode, then press <b>Add it and count</b>.</p>' : '') +
        '<p class="muted" style="margin:6px 0">Count what is on the shelf and in the godown. <b>Full</b> = closed cartons / bags. <b>Loose</b> = open pieces / kg. ' +
        'Type 0 when there is none. Press Save on each item.</p><div class="row"><label style="flex:1">Find an item<input id="cnq" placeholder="Scan barcode or type item name" autocomplete="off"></label></div><div id="cnx"></div>'
        : '<div class="msg k">' + (CS.status === 'submitted' ? 'Sent for checking. The owner / manager checks it now.' : 'This list is ' + esc(CS.status) + '.') + '</div>') +
      '</div><div id="cnl"></div>' +
      (open ? '<div class="card"><div class="row" style="align-items:center"><span id="cnleft" class="muted"></span><span style="flex:1"></span><button type="button" id="cnsend">Done: send for checking</button></div><div id="cnsm"></div></div>' : '');
    m.innerHTML = h;
    $('cnl').innerHTML = CS.lines.map(lineHtml).join('');
    wire(); prog();
    if (open) {
      $('cnq').onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); find(this.value); } };
      $('cnsend').onclick = async function () {
        var left = CS.lines.filter(function (l) { return l.counted == null; }).length, dn = CS.lines.length - left;
        if (left && CS.kind !== 'verify') return msg($('cnsm'), left + ' item(s) are not counted yet. Count them (type 0 when there is none).');
        if (left && !dn) return msg($('cnsm'), 'No item has been OK\'d / counted yet. Do some items, then send.');
        if (!confirm(left ? dn + ' items for checking? Left ' + left + ' items will stay on this list (they will come again tomorrow evening).'
          : 'Send ' + CS.number + ' for checking? After this the counts cannot be changed.')) return;
        this.disabled = true;
        try { var sr = await post('/api/count/sheet/' + CS.id + '/submit'); await countSheet(CS.id); W.scrollTo(0, 0);
          if (sr && sr.split && $('cnsm')) msg($('cnsm'), sr.done + ' items ' + sr.number + ' mein checking ke liye chale gaye. Baqi ' + sr.left + ' items isi list mein hain.', true); }
        catch (e) { this.disabled = false; msg($('cnsm'), e.message); }
      };
    }
  }
  function lineHtml(l) {
    var open = CS.status === 'open', lb = l.labels, done = l.counted != null;
    var h = '<div class="cn-line' + (l.again ? ' again' : done ? ' done' : '') + '" data-l="' + l.id + '"><div class="nm">' + esc(l.item) + (l.again ? '<span class="cn-tag r">count again</span>' : '') + '</div>' +
      '<div class="sb">' + (l.barcode ? 'Barcode ' + esc(l.barcode) + ' &middot; ' : '') + 'Unit: ' + esc(l.unit) + '</div>' +
      (l.book != null ? '<div class="cn-bk" style="margin:4px 0">Books: <b>' + esc(l.book_how || (fq(l.book) + ' ' + l.unit)) + '</b>' +
        (open && !done ? ' <button type="button" class="cs-ok" style="margin-left:8px">OK, itna hi hai</button>' : '') + '</div>' : '');
    if (open) {
      h += '<div class="cn-in"><label>' + esc(lb[0]) + '<input class="cf" type="number" inputmode="decimal" min="0" step="any"></label>' +
        (lb[2] ? '<label>' + esc(lb[2]) + '<input class="pp" type="number" inputmode="decimal" min="0" step="any" value="' + (l.per_pack || '') + '"></label>' : '') +
        (lb[1] ? '<label>' + esc(lb[1]) + '<input class="cl" type="number" inputmode="decimal" min="0" step="any"></label>' : '') + '<span class="cn-tot"></span>' +
        '<button type="button" class="cs">Save</button></div>';
    }
    h += '<div class="cn-ok">' + (done ? '&#10003; Counted: ' + esc(l.how || fq(l.counted) + ' ' + l.unit) : '') + '</div><div class="cn-m"></div></div>';
    return h;
  }
  function total(l, el) {
    var f = n0(el.querySelector('.cf').value), lo = el.querySelector('.cl') ? n0(el.querySelector('.cl').value) : 0, pp = el.querySelector('.pp') ? n0(el.querySelector('.pp').value) : 0, q;
    if (l.mode === 'bagkg') q = f + (l.weight_kg ? lo / l.weight_kg : 0);
    else if (l.mode === 'bag') q = f + lo;
    else if (l.mode === 'carton') q = f + (pp ? lo / pp : 0);
    else q = f * pp + lo;
    return q;
  }
  function wire() {
    D.querySelectorAll('#cnl .cn-line').forEach(function (el, idx) {
      var l = CS.lines.filter(function (x) { return String(x.id) === el.getAttribute('data-l'); })[0];
      if (!el.querySelector('.cs')) return;
      var okb = el.querySelector('.cs-ok');                                         // v18p: stock confirm list - the books are right
      if (okb) okb.onclick = async function () {
        var b = this; b.disabled = true;
        try {
          var r = await post('/api/count/sheet/' + CS.id + '/line', {line_id: l.id, ok: 1, seen: l.book});
          if (r && r.changed) {                                                     // v18s: a challan / bill came after the screen was shown
            l.book = r.book; l.book_how = r.book_how; var bk = el.querySelector('.cn-bk b'); if (bk) bk.textContent = r.book_how;
            b.disabled = false; return msg(el.querySelector('.cn-m'), r.error);
          }
          l.counted = r.counted; l.how = r.how; l.again = false;
          el.className = 'cn-line done'; el.querySelector('.cn-ok').innerHTML = '&#10003; ' + esc(r.how); el.querySelector('.cn-m').innerHTML = '';
          b.remove(); prog();
          var nx = el.nextElementSibling; while (nx && nx.classList.contains('done')) nx = nx.nextElementSibling;
          if (nx) nx.scrollIntoView({block: 'center'});
        } catch (e) { b.disabled = false; msg(el.querySelector('.cn-m'), e.message); }
      };
      var cfi = el.querySelector('.cf'), cli = el.querySelector('.cl'), ppi = el.querySelector('.pp');
      var upd = function () { var q = total(l, el); el.querySelector('.cn-tot').textContent = (cfi.value !== '' || (cli && cli.value !== '')) ? '= ' + fq(q) + ' ' + l.unit : ''; };
      el.querySelectorAll('input').forEach(function (i) { i.oninput = upd; });
      [cli, ppi].forEach(function (i) { if (i) i.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); if (i === ppi && cli) cli.focus(); else el.querySelector('.cs').click(); } }; });
      cfi.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); var nx = ppi && !ppi.value ? ppi : cli; if (nx) nx.focus(); else el.querySelector('.cs').click(); } };
      el.querySelector('.cs').onclick = async function () {
        var cf = cfi.value, cl = cli ? cli.value : '', pp = ppi ? ppi.value : '';
        if (cf === '' && cl === '') { msg(el.querySelector('.cn-m'), 'Type the count (0 when there is none)'); el.querySelector('.cf').focus(); return; }
        var b = this; b.disabled = true;
        try {
          var r = await post('/api/count/sheet/' + CS.id + '/line', {line_id: l.id, full: cf || 0, loose: cl || 0, per_pack: pp});
          l.counted = r.counted; l.how = r.how; l.again = false; if (pp) l.per_pack = n0(pp);
          el.className = 'cn-line done'; el.querySelector('.cn-ok').innerHTML = '&#10003; Counted: ' + esc(r.how); el.querySelector('.cn-m').innerHTML = '';
          var ok2 = el.querySelector('.cs-ok'); if (ok2) ok2.remove();
          prog();
          var nx = el.nextElementSibling; while (nx && nx.classList.contains('done')) nx = nx.nextElementSibling;
          if (nx && nx.querySelector('.cf')) { nx.scrollIntoView({block: 'center'}); nx.querySelector('.cf').focus(); }
        } catch (e) { msg(el.querySelector('.cn-m'), e.message); }
        b.disabled = false;
      };
    });
  }
  if (!W._v18sVis) {                                                              // v18s: back in the app - the stock figures now
    W._v18sVis = 1;
    D.addEventListener('visibilitychange', async function () {
      if (D.hidden || !CS || CS.kind !== 'verify' || CS.status !== 'open' || !$('cnl')) return;
      try {
        var F = await get('/api/count/sheet/' + CS.id), by = {};
        (F.lines || []).forEach(function (x) { by[x.id] = x; });
        CS.lines.forEach(function (l) {
          var x = by[l.id]; if (!x || l.counted != null) return;
          l.book = x.book; l.book_how = x.book_how;
          var el = D.querySelector('#cnl .cn-line[data-l="' + l.id + '"] .cn-bk b'); if (el) el.textContent = x.book_how;
        });
      } catch (e) {}
    });
  }
  function prog() {
    var d = CS.lines.filter(function (l) { return l.counted != null; }).length, n = CS.lines.length;
    if ($('cnp')) $('cnp').style.width = (n ? Math.round(d * 100 / n) : 0) + '%';
    if ($('cnpt')) $('cnpt').textContent = d + ' of ' + n + ' counted';
    if ($('cnleft')) $('cnleft').textContent = n - d ? (n - d) + ' item(s) left' : 'All items counted. Send the list for checking.';
  }
  function find(q) {
    q = String(q || '').trim().toLowerCase(); if (!q) return;
    var hit = CS.lines.filter(function (l) { return l.barcode && l.barcode.toLowerCase() === q; })[0] ||
      (function () { var a = CS.lines.filter(function (l) { return l.item.toLowerCase().indexOf(q) >= 0; }); return a.length === 1 ? a[0] : null; })();
    $('cnx').innerHTML = '';
    if (hit) {
      var el = D.querySelector('#cnl .cn-line[data-l="' + hit.id + '"]'); el.scrollIntoView({block: 'center'}); if (el.querySelector('.cf')) el.querySelector('.cf').focus();
      $('cnq').value = ''; return;
    }
    var its = (W.ITEMS || []).filter(function (i) { return (i.barcode && String(i.barcode).toLowerCase() === q) || String(i.label || i.name || '').toLowerCase().indexOf(q) >= 0; });
    if (its.length !== 1) { msg($('cnx'), its.length ? its.length + ' items match. Type more of the name.' : 'No item matches "' + q + '".'); return; }
    var it = its[0];
    $('cnx').innerHTML = '<div class="msg k">' + esc(it.label || it.name) + ' is not on this list. <button type="button" class="sec2" id="cnadd">Add it and count</button></div>';
    $('cnadd').onclick = async function () {
      try { await post('/api/count/sheet/' + CS.id + '/line', {item_id: it.id, clear: 1}); await countSheet(CS.id); find(q); }
      catch (e) { msg($('cnx'), e.message); }
    };
  }

  /* ================= checking (owner / manager) ================= */
  var CK = {tab: 'submitted', skip: {}};
  W.SCREENS.countchk = async function (arg) {
    css(); var m = $('main');
    if (arg) return checkSheet(+arg);
    var ttl = can('approve') ? 'Check stock counts' : 'Stock count results (plus / minus)';
    m.innerHTML = '<h2>' + ttl + '</h2><div class="card"><p class="muted">Loading...</p></div>';
    var L; try { L = await get('/api/count/sheets?all=1' + (CK.tab === 'all' ? '' : '&status=' + CK.tab)); } catch (e) { m.innerHTML = '<h2>Check stock counts</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var tabs = [['submitted', 'Waiting for check'], ['open', 'Being counted'], ['posted', 'Posted'], ['all', 'All']];
    var h = '<h2>' + ttl + '</h2><div class="card">' + (can('approve') ? '' : '<p class="muted" style="margin-top:0">What the godown count found: minus = less on the shelf than in the books, plus = more. ' +
      'Find the reason and enter any missing purchase bill or return. The owner checks and posts the count.</p>') + '<div class="row">' + tabs.map(function (t) { return '<button type="button" class="' + (CK.tab === t[0] ? '' : 'sec2') + '" data-t="' + t[0] + '">' + t[1] + '</button>'; }).join('') + '</div>' +
      '<div style="overflow-x:auto"><table class="cn-t"><tr><th>Number</th><th>Date</th><th>Godown</th><th>List</th><th class="r">Items</th><th class="r">Counted</th><th>Counted by</th><th>Status</th><th></th></tr>';
    L.forEach(function (s) {
      h += '<tr><td><a class="l" onclick="go(\'countchk\',\'' + s.id + '\')">' + esc(s.number) + '</a></td><td>' + dmy(s.date) + '</td><td>' + esc(s.godown || '') + '</td><td>' + esc(s.kind) + '</td>' +
        '<td class="r">' + s.items + '</td><td class="r">' + s.counted + '</td><td>' + esc(s.submitted_by || s.assigned.join(', ')) + '</td><td>' + stTag(s) + '</td>' +
        '<td><a class="l" onclick="go(\'countchk\',\'' + s.id + '\')">' + (s.status === 'submitted' && can('approve') ? 'Check' : 'Open') + '</a></td></tr>';
    });
    if (!L.length) h += '<tr><td colspan="9" class="muted">Nothing here.</td></tr>';
    m.innerHTML = h + '</table></div></div>';
    m.querySelectorAll('[data-t]').forEach(function (b) { b.onclick = function () { CK.tab = b.getAttribute('data-t'); W.SCREENS.countchk(); }; });
  };
  function stTag(s) {
    return {open: '<span class="cn-tag y">being counted</span>', submitted: '<span class="cn-tag b">to check</span>', posted: '<span class="cn-tag g">posted</span>',
      cancelled: '<span class="cn-tag r">cancelled</span>'}[s.status] || esc(s.status);
  }
  async function checkSheet(id) {
    var m = $('main'), R;
    try { R = await get('/api/count/sheet/' + id + '?review=1'); } catch (e) { m.innerHTML = '<h2>Check stock count</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var sub = R.status === 'submitted' && can('approve'), skip = CK.skip[id] = CK.skip[id] || {};
    var h = '<h2>' + (can('approve') ? 'Check stock count ' : 'Stock count results ') + esc(R.number) + '</h2><div class="card"><div class="row" style="align-items:center"><b>' + esc(R.godown || '') + '</b><span class="muted">' + dmy(R.date) + ' &middot; ' +
      esc(R.title || '') + '</span>' + stTag(R) + '<span style="flex:1"></span><a class="l" onclick="go(\'countchk\')">All count lists</a></div>' +
      '<div class="cn-sum"><div><span>Shortage (less than the books)</span><b class="cn-neg">Rs ' + f0(-R.shortage) + '</b></div><div><span>Extra (more than the books)</span><b class="cn-pos">Rs ' + f0(R.extra) + '</b></div>' +
      '<div><span>Net</span><b class="' + (R.net < 0 ? 'cn-neg' : 'cn-pos') + '">Rs ' + f0(R.net) + '</b></div><div><span>Counted by</span><b style="font-size:15px">' + esc(R.submitted_by || R.assigned.join(', ') || '-') + '</b></div></div>' +
      (sub ? '<p class="muted" style="margin:0">Tick a line and press <b>Count again</b> for a second count (best by another person). <b>Leave out</b> = do not change the stock of that item. ' +
        '<b>Post</b> makes one stock adjustment for the differences.</p>' : R.status === 'posted' ? '<p class="msg k">Posted by ' + esc(R.posted_by) + ' on ' + esc(R.posted_at) + '. The stock now follows the count.</p>' :
        R.status === 'open' ? '<p class="msg k">Still being counted. Book stock and differences show after each item is counted.</p>' : '') + '</div>';
    var wl = R.lines.filter(function (l) { return l.waiting && l.waiting.length; }).length;
    if (wl && sub) h += '<div class="msg e">' + wl + ' item(s) have an entry waiting for approval. The books change only after approval, so their difference is not true yet. ' +
      'Approve or reject those entries in Supervision &gt; Approvals, then press Count again for them (or Leave out).</div>';
    h += '<div class="card"><div style="overflow-x:auto"><table class="cn-t"><tr>' + (sub ? '<th><input type="checkbox" id="ckall"></th>' : '') +
      '<th>Item</th><th class="r">Books</th><th>Counted</th><th class="r">Difference</th><th class="r">Value (Rs)</th><th>By</th><th>Note</th></tr>';
    R.lines.forEach(function (l) {
      var big = l.diff && (Math.abs(l.value) >= 1000 || l.moved_after), sk = skip[l.id];
      var notes = [];
      if (l.wait_bill) notes.push('<span class="cn-tag r">purchase bill not entered: enter it, then count again</span>');
      if (l.waiting && l.waiting.length) notes.push('<span class="cn-tag r">waiting for approval (' + esc(l.waiting.join(', ')) + '): approve or reject it first, then count again. Not adjusted at Post</span>');
      if (l.moved_after) notes.push('<span class="cn-tag y">stock moved after the count (' + l.moved_after + ')</span>');
      if (l.first != null) notes.push('first count ' + fq(l.first) + ' by ' + esc(l.first_by));
      if (l.status === 'skipped' || sk) notes.push('<span class="cn-tag y">left out</span>');
      if (l.status === 'adjusted') notes.push('<span class="cn-tag g">adjusted</span>');
      if (l.status === 'wait_approval') notes.push('<span class="cn-tag y">not adjusted: an entry was waiting for approval</span>');
      if (l.status === 'wait_bill') notes.push('<span class="cn-tag y">not adjusted: purchase bill not entered</span>');
      if (l.close && R.status !== 'posted') notes.push('<span class="cn-tag y">The item will close on posting (books 0, counted 0, no movement for 30 days)</span>');
      if (l.status === 'closed') notes.push('<span class="cn-tag y">item band kiya</span>' + (can('approve') ? ' <a class="l ck-reo" data-i="' + l.item_id + '">Dobara chalu</a>' : ''));
      h += '<tr class="' + (big ? 'big' : '') + (sk ? ' skip' : '') + '">' + (sub ? '<td><input type="checkbox" class="ckl" value="' + l.id + '"></td>' : '') +
        '<td><b>' + esc(l.item) + '</b>' + (l.abc ? '<span class="cn-tag b">' + esc(l.abc) + '</span>' : '') + (l.reason ? '<div class="cn-why">' + esc(l.reason) + '</div>' : '') + '</td>' +
        '<td class="r">' + (l.book == null ? '-' : fq(l.book)) + '</td><td>' + (l.counted == null ? '<span class="muted">not counted</span>' : '<b>' + fq(l.counted) + '</b><div class="sb muted" style="font-size:11px">' + esc(l.how) + '</div>') + '</td>' +
        '<td class="r ' + (l.diff < 0 ? 'cn-neg' : l.diff > 0 ? 'cn-pos' : '') + '"><b>' + (l.diff == null ? '-' : (l.diff > 0 ? '+' : '') + fq(l.diff)) + '</b></td>' +
        '<td class="r ' + (l.value < 0 ? 'cn-neg' : l.value > 0 ? 'cn-pos' : '') + '">' + (l.diff ? f0(l.value) : '-') + '</td><td>' + esc(l.by) + (l.at ? ' ' + esc(l.at) : '') + '</td><td>' + notes.join(' ') + '</td></tr>';
    });
    h += '</table></div>';
    if (sub) h += '<div class="row noprint" style="margin-top:10px;align-items:flex-end"><button type="button" class="sec2" id="ckre">Count again (ticked)</button><button type="button" class="sec2" id="ckskip">Leave out / take back (ticked)</button>' +
      '<label style="flex:1">Note<input id="cknote" placeholder="e.g. 2 cartons found torn"></label><button type="button" id="ckpost">Post: make the stock follow the count</button>' +
      '<button type="button" class="bad" id="ckcan">Cancel this list</button></div>';
    else if (R.status === 'open' && can('approve')) h += '<div class="row noprint" style="margin-top:10px"><button type="button" class="bad" id="ckcan">Cancel this list</button></div>';
    m.innerHTML = h + '<div id="ckm"></div></div>';
    var ticked = function () { return [].map.call(D.querySelectorAll('.ckl:checked'), function (c) { return +c.value; }); };
    if ($('ckall')) $('ckall').onchange = function () { var v = this.checked; D.querySelectorAll('.ckl').forEach(function (c) { c.checked = v; }); };
    if ($('ckre')) $('ckre').onclick = async function () {
      var ids = ticked(); if (!ids.length) return msg($('ckm'), 'Tick the items to count again');
      try { var r = await post('/api/count/sheet/' + id + '/recount', {ids: ids}); await checkSheet(id); msg($('ckm'), r.again + ' item(s) sent back for a second count.', true); } catch (e) { msg($('ckm'), e.message); }
    };
    D.querySelectorAll('.ck-reo').forEach(function (a) { a.onclick = async function () {               // v18s: open a closed item again
      try { await post('/api/count/item-reopen', {item_id: +a.getAttribute('data-i')}); a.outerHTML = '<span class="cn-tag g">dobara chalu</span>'; } catch (e) { msg($('ckm'), e.message); }
    }; });
    if ($('ckskip')) $('ckskip').onclick = function () { ticked().forEach(function (i) { if (skip[i]) delete skip[i]; else skip[i] = 1; }); checkSheet(id); };
    if ($('ckpost')) $('ckpost').onclick = async function () {
      var sk = Object.keys(skip).map(Number);
      if (!confirm('Post ' + R.number + '? The stock of the counted items is changed to the count' + (sk.length ? ' (' + sk.length + ' left out)' : '') + '. Net Rs ' + f0(R.net) + '.')) return;
      this.disabled = true;
      try { var r = await post('/api/count/sheet/' + id + '/post', {skip: sk, note: $('cknote').value}); delete CK.skip[id]; await checkSheet(id);
        msg($('ckm'), 'Posted ' + r.number + ': ' + r.adjusted + ' item(s) adjusted.' + (r.closed ? ' ' + r.closed + ' item(s) band kiye (dono taraf zero).' : ''), true); }
      catch (e) { this.disabled = false; msg($('ckm'), e.message); }
    };
    if ($('ckcan')) $('ckcan').onclick = async function () {
      if (!confirm('Cancel ' + R.number + '? Nothing in the stock changes.')) return;
      try { await post('/api/count/sheet/' + id + '/cancel'); await checkSheet(id); } catch (e) { msg($('ckm'), e.message); }
    };
  }

  /* ================= leakage report ================= */
  var RP = {from: '', to: ''};
  W.SCREENS.countrep = async function () {
    css(); var m = $('main');
    if (!RP.from) { RP.from = today().slice(0, 8) + '01'; RP.to = today(); }
    m.innerHTML = '<h2>Stock count report</h2><div class="card"><p class="muted">Loading...</p></div>';
    var d; try { d = await get('/api/count/report?from=' + RP.from + '&to=' + RP.to); } catch (e) { m.innerHTML = '<h2>Stock count report</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var tb = function (rows, cols) {
      return '<div style="overflow-x:auto"><table><tr>' + cols.map(function (c) { return '<th' + (c[2] ? ' class="r"' : '') + '>' + c[0] + '</th>'; }).join('') + '</tr>' +
        (rows.length ? rows.map(function (r) { return '<tr>' + cols.map(function (c) { return '<td' + (c[2] ? ' class="r"' : '') + '>' + c[1](r) + '</td>'; }).join('') + '</tr>'; }).join('')
          : '<tr><td colspan="' + cols.length + '" class="muted">Nothing in these dates.</td></tr>') + '</table></div>';
    };
    var money = function (v) { return '<span class="' + (v < 0 ? 'cn-neg' : v > 0 ? 'cn-pos' : '') + '">' + f0(v) + '</span>'; };
    var h = '<h2>Stock count report (leakage)</h2><div class="card"><div class="row noprint" style="align-items:flex-end"><label>From<input type="date" id="rpf" value="' + d.from + '"></label>' +
      '<label>To<input type="date" id="rpt" value="' + d.to + '"></label><button type="button" id="rpg">Show</button><span style="flex:1"></span><a class="l" onclick="window.print()">Print</a></div>' +
      '<div class="cn-sum"><div><span>Items counted</span><b>' + d.lines + '</b></div><div><span>With a difference</span><b>' + d.with_diff + '</b></div>' +
      '<div><span>Shortage</span><b class="cn-neg">Rs ' + f0(-d.shortage) + '</b></div><div><span>Extra found</span><b class="cn-pos">Rs ' + f0(d.extra) + '</b></div>' +
      '<div><span>Net</span><b class="' + (d.net < 0 ? 'cn-neg' : 'cn-pos') + '">Rs ' + f0(d.net) + '</b></div><div><span>Sales in these dates</span><b>Rs ' + f0(d.sales) + '</b></div>' +
      '<div><span>Leakage % of sales</span><b class="' + (d.leak_pct > 1 ? 'cn-neg' : '') + '">' + d.leak_pct + '%</b></div></div>' +
      '<p class="muted" style="margin:0">Only posted counts are in the figures. Shortage = less on the shelf than in the books. In good shops leakage stays below 1-2% of sales.</p></div>';
    h += '<div class="card"><h3 style="margin-top:0">Counted in time (items with stock now)</h3>' + tb(d.coverage, [['Class', function (r) { return '<b>' + r.class + '</b>'; }],
      ['Count every', function (r) { return r.days + ' days'; }], ['Items', function (r) { return r.items; }, 1], ['Counted in time', function (r) { return r.on_time; }, 1],
      ['%', function (r) { return r.items ? Math.round(r.on_time * 100 / r.items) + '%' : '-'; }, 1]]) + '<p class="muted">A = items making most of the sale (counted most often), C = slow items.</p></div>';
    h += '<div class="card"><h3 style="margin-top:0">Items: biggest shortage first</h3>' + tb(d.items, [['Item', function (r) { return esc(r.item); }], ['Times counted', function (r) { return r.counts; }, 1],
      ['Times short', function (r) { return r.short_times; }, 1], ['Difference', function (r) { return (r.qty > 0 ? '+' : '') + fq(r.qty) + ' ' + esc(r.unit); }, 1], ['Value (Rs)', function (r) { return money(r.value); }, 1]]) + '</div>';
    var grp = [['Name', function (r) { return esc(r.name); }], ['Items counted', function (r) { return r.counted; }, 1], ['With difference', function (r) { return r.diff; }, 1],
      ['Shortage (Rs)', function (r) { return money(r.short); }, 1], ['Extra (Rs)', function (r) { return money(r.extra); }, 1]];
    h += '<div class="card"><h3 style="margin-top:0">By company</h3>' + tb(d.companies, grp) + '<h3>By godown</h3>' + tb(d.godowns, grp) + '<h3>By the one who counted</h3>' + tb(d.people, grp) + '</div>';
    h += '<div class="card"><h3 style="margin-top:0">Count lists</h3>' + tb(d.sheets, [['Number', function (r) { return '<a class="l" onclick="go(\'countchk\',\'' + r.id + '\')">' + esc(r.number) + '</a>'; }],
      ['Date', function (r) { return dmy(r.date); }], ['Godown', function (r) { return esc(r.godown || ''); }], ['List', function (r) { return esc(r.kind); }],
      ['Counted by', function (r) { return esc(r.by); }], ['Checked by', function (r) { return esc(r.checked); }], ['Status', function (r) { return stTag(r); }]]) + '</div>';
    m.innerHTML = h;
    $('rpg').onclick = function () { RP.from = $('rpf').value; RP.to = $('rpt').value; W.SCREENS.countrep(); };
  };

  /* ================= settings ================= */
  W.SCREENS.countset = async function () {
    css(); var m = $('main');
    var d; try { d = await get('/api/count/conf'); } catch (e) { m.innerHTML = '<h2>Stock count settings</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var c = d.conf, days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    var h = '<h2>Stock count settings</h2><div class="card">' +
      '<label class="ck" style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" id="cson"' + (c.on ? ' checked' : '') + '> Make a count list every day by itself</label>' +
      '<h3>Who counts (gets the list in My work)</h3><div class="row">' + d.users.filter(function (u) { return u.role !== 'cashier' && u.role !== 'viewer'; }).map(function (u) {
        return '<label class="ck" style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" class="csu" value="' + esc(u.username) + '"' + (c.users.indexOf(u.username) >= 0 ? ' checked' : '') + '> ' +
          esc(u.username) + ' <small class="muted">(' + esc(u.role) + ')</small></label>'; }).join('') + '</div>' +
      '<p class="muted">None ticked = every store keeper (or the manager, or the owner when there is no store keeper). Now: <b>' + esc(d.counters_now.join(', ') || '-') + '</b>. ' +
      'For the store manager make a user with role "Store keeper" in Tools &gt; Users.</p>' +
      '<h3>Godowns to count</h3><div class="row">' + d.godowns.map(function (g) {
        return '<label class="ck" style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" class="csg" value="' + g.id + '"' + (c.godowns.indexOf(g.id) >= 0 ? ' checked' : '') + '> ' + esc(g.name) +
          (d.tanks.indexOf(g.id) >= 0 ? ' <small class="muted">(oil tank)</small>' : '') + '</label>'; }).join('') + '</div>' +
      '<p class="muted">None ticked = every godown except oil tanks. Now: <b>' + d.godowns.filter(function (g) { return d.godowns_now.indexOf(g.id) >= 0; }).map(function (g) { return esc(g.name); }).join(', ') + '</b></p>' +
      '<div class="row"><label>Items a day in each godown<input id="csn" type="number" min="1" max="300" value="' + c.per_day + '" style="width:90px"></label>' +
      '<label>A items: count every (days)<input id="csa" type="number" min="1" value="' + c.A + '" style="width:80px"></label>' +
      '<label>B items: every (days)<input id="csb" type="number" min="1" value="' + c.B + '" style="width:80px"></label>' +
      '<label>C items: every (days)<input id="csc" type="number" min="1" value="' + c.C + '" style="width:80px"></label></div>' +
      '<h3>Make the list on</h3><div class="row">' + days.map(function (n, i) { return '<label class="ck" style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" class="csd" value="' + i + '"' +
        (String(c.days).indexOf(String(i)) >= 0 ? ' checked' : '') + '> ' + n + '</label>'; }).join('') + '</div>' +
      '<p class="muted">Items that look wrong come first: stock below zero, a difference at the last count, a deleted sale bill, sale returns, a hand adjustment, ' +
      'an item that sells every week but not this week. Then the items due by their class, then a surprise item or two.</p>' +
      '<div class="row"><button type="button" id="cssave">Save</button></div><div id="csm"></div></div>';
    m.innerHTML = h;
    $('cssave').onclick = async function () {
      var vals = function (cl) { return [].map.call(D.querySelectorAll('.' + cl + ':checked'), function (x) { return x.value; }); };
      try { await post('/api/count/conf', {on: $('cson').checked, users: vals('csu'), godowns: vals('csg'), per_day: $('csn').value, A: $('csa').value, B: $('csb').value, C: $('csc').value, days: vals('csd')});
        await W.SCREENS.countset(); msg($('csm'), 'Saved.', true); }
      catch (e) { msg($('csm'), e.message); }
    };
  };
})();
