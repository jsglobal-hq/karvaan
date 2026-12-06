/* Karvaan v12w - the godown incharge receives the goods (Roman Urdu, phone). The purchase bill is made from it.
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
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) + s.slice(10, 16).replace('T', ' ') : s; }
  function msg(el, t, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>'; }
  function css() {
    if ($('rcvcss')) return;
    var s = D.createElement('style'); s.id = 'rcvcss';
    s.textContent = '.rv-card{border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;margin:8px 0;background:#fff}.rv-card .nm{font-weight:700;font-size:15px}' +
      '.rv-card .sb{color:#64748b;font-size:12.5px;margin-top:2px}.rv-l{border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;margin:8px 0;background:#fff}' +
      '.rv-l .nm{font-weight:700;font-size:16px;display:flex;gap:8px;align-items:baseline}.rv-l .nm a{margin-left:auto;color:#b91c1c;font-size:22px;cursor:pointer;text-decoration:none}' +
      '.rv-in{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end;margin-top:6px}.rv-in label{font-size:12px;color:#475569;display:flex;flex-direction:column;gap:3px}' +
      '.rv-in input{width:110px;font-size:20px;padding:8px}.rv-k{color:#1e3a8a;font-weight:700;padding-bottom:10px}.rv-c{display:inline-block;padding:2px 9px;border-radius:9px;font-weight:700;font-size:12px}' +
      '.rv-c.g{background:#dcfce7;color:#166534}.rv-c.y{background:#fef3c7;color:#92400e}.rv-c.r{background:#fee2e2;color:#b91c1c}.rv-c.b{background:#dbeafe;color:#1e40af}' +
      '.rv-box{border:2px solid #16a34a;background:#f0fdf4;border-radius:12px;padding:10px 14px;margin:0 0 12px}.rv-box .t{font-size:17px;font-weight:800;color:#166534}' +
      '#main button.rv-ok{background:#16a34a!important;border-color:#16a34a!important;color:#fff!important;font-size:16px;padding:10px 22px}.rv-pk{margin:3px 6px 3px 0}' +
      '@media (max-width:760px){.rv-in input{width:96px}}';
    D.head.appendChild(s);
  }
  async function masters() {
    if ((!(W.ITEMS || []).length || !(W.PARTS || []).length) && typeof W.loadMasters === 'function') { try { await W.loadMasters(); } catch (e) {} }
  }
  function items() { return (W.ITEMS || []).filter(function (i) { return i.active; }); }
  function itemById(id) { return (W.ITEMS || []).filter(function (i) { return i.id == id; })[0]; }
  function vendors() { return (W.PARTS || []).filter(function (p) { return p.kind === 'supplier' || p.kind === 'customer'; }); }   // v17px: any party (Khan Traders is a customer)
  function godowns() { return (W.GODOWNS || []).filter(function (g) { return g.active !== 0; }); }
  function kgOf(it, q) { return it && it.weight_kg && it.unit === 'bag' ? q * it.weight_kg : 0; }
  function matches(v) {
    var w = String(v || '').trim().toLowerCase().split(/\s+/).filter(Boolean), out = [], P = items();
    if (!w.length) return [];
    for (var k = 0; k < P.length && out.length < 8; k++) { var t = P[k].label.toLowerCase(); if (w.every(function (x) { return t.indexOf(x) >= 0; })) out.push(P[k]); }
    return out;
  }
  function statusChip(r) {
    return r.status === 'open' ? '<span class="rv-c y">Not billed yet</span>' : r.status === 'billed' ? '<span class="rv-c g">Billed ' + esc(r.invoice || '') + '</span>' :
      '<span class="rv-c r">Cancel</span>';
  }

  /* ---------- menu ---------- */
  if (Array.isArray(W.MENU)) {
    var stk = W.MENU.filter(function (g) { return g.k === 'stk'; })[0];
    if (stk && !stk.items.some(function (x) { return x[1] === 'receive'; })) stk.items.unshift(['sec', 'Goods arriving'], ['Receive goods (unloaded from the vehicle)', 'receive', '', 'grn']);
    var pur = W.MENU.filter(function (g) { return g.k === 'pur'; })[0];
    if (pur && !pur.items.some(function (x) { return x[1] === 'receive'; })) {
      var at = pur.items.findIndex(function (x) { return x[1] === 'doc' && x[2] === 'PI'; });
      pur.items.splice(at < 0 ? 0 : at + 1, 0, ['Goods received by godown (make bill)', 'receive', '', 'purchase']);
    }
  }

  var F = null, FLASH = '';
  W.SCREENS.recvbill = function (id) { W.PI_FROM_RN = +id; W.go('doc', 'PI'); };
  W.SCREENS.receive = async function (arg) {
    css(); await masters();
    arg = String(arg || '');
    if (arg === 'new') return form(null);
    if (/^po:\d+$/.test(arg)) return form(+arg.slice(3));
    if (/^\d+$/.test(arg)) return view(+arg);
    return home();
  };

  async function home() {
    var m = $('main');
    m.innerHTML = '<h2>Receive goods</h2><div class="card"><p class="muted">Please wait...</p></div>';
    var pos = [], rs = [];
    try { pos = (await get('/api/po')).filter(function (p) { return p.status === 'Pending' || p.status === 'Partially Received'; }); } catch (e) {}
    try { rs = await get('/api/recv?days=10'); } catch (e) { m.innerHTML = '<h2>Receive goods</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var mayRecv = can('grn'), mayBill = can('purchase');
    var h = '<h2>Receive goods</h2>' + FLASH; FLASH = '';
    if (mayRecv) {
      h += '<div class="card"><p class="muted" style="margin-top:0">When the vehicle comes, unload the goods, count them, then write here how much was unloaded. This does not change the stock: the purchase person makes the bill from it.</p>' +
        '<div class="row"><button type="button" id="rvnew">Goods came without a P.O.</button></div>' +
        (pos.length ? '<h3>P.O. goods (coming)</h3>' + pos.map(function (p) {
          return '<div class="rv-card"><div class="nm">' + esc(p.number) + ' &middot; ' + esc(p.party) + '</div><div class="sb">' + dmy(p.date) + (p.deliver_by ? ' &middot; due ' + dmy(p.deliver_by) : '') +
            ' &middot; pending ' + fq(p.pending) + '</div><div class="row" style="margin-top:6px"><button type="button" data-po="' + p.id + '">Goods came</button></div></div>';
        }).join('') : '<p class="muted">No P.O. goods pending.</p>') + '</div>';
    }
    h += '<div class="card"><h3 style="margin-top:0">Goods received (last 10 days)</h3>' + (rs.length ? rs.map(function (r) {
      return '<div class="rv-card" data-r="' + r.id + '"><div class="nm">' + esc(r.number) + ' &middot; ' + esc(r.party) + ' ' + statusChip(r) + '</div>' +
        '<div class="sb">' + dmy(r.at) + ' &middot; ' + esc(r.by) + (r.po ? ' &middot; ' + esc(r.po) : '') + (r.vehicle ? ' &middot; Vehicle ' + esc(r.vehicle) : '') + '</div>' +
        '<div class="sb">' + r.lines.map(function (l) { return esc(l.item) + ' ' + fq(l.qty) + ' ' + esc(l.unit) + (l.damaged ? ' (' + fq(l.damaged) + ' toota)' : ''); }).join('; ') + '</div>' +
        (mayBill && r.status === 'open' ? '<div class="row" style="margin-top:6px"><button type="button" data-bill="' + r.id + '">Make purchase bill</button></div>' : '') + '</div>';
    }).join('') : '<p class="muted">Nothing yet.</p>') + '</div>';
    m.innerHTML = h;
    if ($('rvnew')) $('rvnew').onclick = function () { W.go('receive', 'new'); };
    m.querySelectorAll('[data-po]').forEach(function (b) { b.onclick = function () { W.go('receive', 'po:' + b.getAttribute('data-po')); }; });
    m.querySelectorAll('[data-bill]').forEach(function (b) { b.onclick = function (ev) { ev.stopPropagation(); W.SCREENS.recvbill(b.getAttribute('data-bill')); }; });
    m.querySelectorAll('.rv-card[data-r]').forEach(function (c) { c.onclick = function (ev) { if (ev.target.closest('button,a')) return; W.go('receive', c.getAttribute('data-r')); }; });
  }

  W.recvDraftGet = function () {                 // v13b: the receiving being written (for its draft)
    if (!F || !$('rvlines')) return null;
    return {po: F.po ? F.po.id : '', party_id: F.po ? F.po.party_id : ($('rvp') ? $('rvp').value : F.party_id), godown_id: $('rvg') ? $('rvg').value : F.godown_id,
      lines: F.lines.map(function (l) { return {item_id: l.item_id, qty: l.qty, dmg: l.dmg}; })};
  };
  async function form(poid) {
    var m = $('main');
    if (!can('grn')) { m.innerHTML = '<div class="msg e">You are not allowed to receive goods.</div>'; return; }
    F = {po: null, party_id: '', godown_id: '', lines: []};
    if (poid) {
      try { F.po = await get('/api/po/' + poid); } catch (e) { m.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
      F.party_id = F.po.party_id; F.godown_id = F.po.godown_id;
      F.lines = F.po.lines.filter(function (l) { return l.pending > 0; }).map(function (l) { return {item_id: l.item_id, pending: l.pending, qty: '', dmg: ''}; });
    } else { var gs = godowns(); F.godown_id = gs[0] ? gs[0].id : ''; }
    var dr = W.__recvDraft; W.__recvDraft = null;          // v13b: an unfinished receiving (draft) put back
    if (dr && String(dr.po || '') === String(poid || '')) {
      if (!poid) { F.party_id = dr.party_id || ''; if (dr.godown_id) F.godown_id = dr.godown_id; }
      var byId = {}; F.lines.forEach(function (l) { byId[l.item_id] = l; });
      (dr.lines || []).forEach(function (l) { if (!l || !l.item_id) return; var x = byId[l.item_id]; if (x) { x.qty = l.qty; x.dmg = l.dmg; } else F.lines.push({item_id: l.item_id, pending: null, qty: l.qty, dmg: l.dmg}); });
    }
    var gs2 = godowns();
    m.innerHTML = '<h2>' + (F.po ? 'Goods received: ' + esc(F.po.number) : 'Goods received (no P.O.)') + '</h2>' +
      '<div class="card">' + (F.po ? '<div><b>' + esc(F.po.party) + '</b> <span class="muted">' + esc(F.po.number) + '</span></div>' :
        '<label style="display:block">Vendor (who sent the goods)<input id="rvq" type="search" placeholder="Find the party (vendor or customer)" autocomplete="off" style="width:100%;box-sizing:border-box;margin-bottom:4px"><select id="rvp"></select></label>') +
      '<div class="row">' + (gs2.length > 1 ? '<label>Godown<select id="rvg">' + gs2.map(function (g) { return '<option value="' + g.id + '">' + esc(g.name) + '</option>'; }).join('') + '</select></label>' : '') +
      '<label>Vehicle number<input id="rvv" maxlength="40"></label><label>Driver<input id="rvd" maxlength="60"></label><label>Bilty<input id="rvb" maxlength="60"></label></div></div>' +
      '<div class="card"><h3 style="margin-top:0">Goods (write how much was unloaded)</h3>' +
      '<div class="row"><label style="flex:1">More items<input id="rvit" list="itemdl" autocomplete="off" placeholder="Type the name or scan the barcode, then Enter"></label></div><div id="rvitm"></div>' +
      '<div id="rvlines"></div><label style="display:block">Note<input id="rvn" maxlength="300" style="width:100%;box-sizing:border-box" placeholder="e.g. 2 bags were wet"></label>' +
      '<div class="row" style="margin-top:8px"><button type="button" class="rv-ok" id="rvsave">Goods received</button><button type="button" class="sec2" id="rvback">Back</button></div><div id="rvm"></div></div>';
    if (typeof W.itemDL === 'function') { try { W.itemDL(); } catch (e) {} }
    if ($('rvg')) { $('rvg').value = String(F.godown_id); $('rvg').onchange = function () { F.godown_id = +this.value; }; }
    if (!F.po) {
      var fill = function (k) {
        k = (k || '').trim().toLowerCase();
        var L = vendors().filter(function (p) { return !k || p.name.toLowerCase().indexOf(k) >= 0; });
        $('rvp').innerHTML = '<option value="">Choose the party</option>' + L.map(function (p) { return '<option value="' + p.id + '">' + esc(p.name) + (p.kind === 'customer' ? ' (customer)' : '') + '</option>'; }).join('');
        if (k && L.length) $('rvp').value = String(L[0].id);
      };
      fill(''); $('rvq').oninput = function () { fill(this.value); };
    }
    $('rvit').onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); addItem(this); } };
    $('rvit').onchange = function () { addItem(this); };
    $('rvit').oninput = function () { liveType(this); };
    $('rvit').onfocus = function () { keepVisible(this); };
    $('rvback').onclick = function () { W.go('receive', ''); };
    $('rvsave').onclick = function () { save(this); };
    draw();
  }
  function phone() { return W.innerWidth < 760 || ('ontouchstart' in W); }
  function keepVisible(el) {                     // v12y phone: the item box near the top, so the choices under it are not behind the keyboard
    if (!el || !phone()) return;
    setTimeout(function () { var r = el.getBoundingClientRect(); if (r.top > 90 || r.top < 0) W.scrollBy(0, r.top - 70); }, 250);
  }
  function showPicks(el, v, live) {
    var box = $('rvitm'); if (!box) return;
    var M = matches(v);
    if (!M.length && live) { box.innerHTML = ''; box.removeAttribute('data-v'); return; }
    box.setAttribute('data-v', v);
    box.innerHTML = M.length ? '<div class="muted" style="font-size:12.5px;margin:4px 0">Which item? Tap one:</div>' + M.map(function (x) {
      return '<button type="button" class="sec2 rv-pk" data-id="' + x.id + '">' + esc(x.label) + '</button>'; }).join('') :
      '<div class="msg e">"' + esc(v) + '" - no item with this name was found.</div>';
    box.querySelectorAll('.rv-pk').forEach(function (b) { b.onmousedown = function (e) { e.preventDefault(); }; b.onclick = function () { el.value = ''; addIt(itemById(+b.getAttribute('data-id'))); }; });
    keepVisible(el);
  }
  function addItem(el) {
    clearTimeout(LIVE);                            // Enter / leaving the box: no late choices over this answer
    var v = el.value.trim(), box = $('rvitm'); if (!v) return;
    var it = typeof W.findItem === 'function' ? W.findItem(v) : null;
    if (!it) {
      if (box.getAttribute('data-v') === v) return;
      showPicks(el, v, false);
      return;
    }
    el.value = ''; addIt(it);
  }
  var LIVE = null;
  function liveType(el) {                        // v12y: the choices come while typing (no Enter needed on the phone)
    var v = el.value.trim(), box = $('rvitm'), lv = v.toLowerCase(); clearTimeout(LIVE);
    var ex = lv ? items().filter(function (i) { return i.label.toLowerCase() === lv; })[0] : null;
    if (ex) { el.value = ''; addIt(ex); return; }
    if (v.length < 2 || /^\d+$/.test(v)) { if (box && v.length < 2) { box.innerHTML = ''; box.removeAttribute('data-v'); } return; }
    LIVE = setTimeout(function () { if (el.value.trim() === v) showPicks(el, v, true); }, 250);
  }
  function addIt(it) {
    var box = $('rvitm'); box.innerHTML = ''; box.removeAttribute('data-v');
    var i = F.lines.findIndex(function (l) { return l.item_id === it.id; });
    if (i < 0) { F.lines.push({item_id: it.id, pending: null, qty: '', dmg: ''}); i = F.lines.length - 1; }
    draw();
    var q = D.querySelector('.rv-q[data-i="' + i + '"]'); if (q) { q.focus(); q.select(); }
  }
  function draw() {
    var box = $('rvlines');
    box.innerHTML = F.lines.length ? F.lines.map(function (l, i) {
      var it = itemById(l.item_id) || {label: 'Item', unit: ''};
      return '<div class="rv-l"><div class="nm">' + esc(String(it.label).replace(/ \([^)]*\)$/, '')) + ' <span class="muted" style="font-weight:400">(' + esc(it.unit) + ')</span>' +
        (l.pending == null ? '<a data-x="' + i + '" title="Hatayein">&times;</a>' : '') + '</div>' +
        (l.pending != null ? '<div class="muted" style="font-size:13px">Pending on the P.O.: <b>' + fq(l.pending) + ' ' + esc(it.unit) + '</b></div>' : '') +
        '<div class="rv-in"><label>Unloaded (' + esc(it.unit) + ')<input class="rv-q" data-i="' + i + '" inputmode="decimal" value="' + esc(l.qty) + '"></label>' +
        '<label>Broken / damaged<input class="rv-dm" data-i="' + i + '" inputmode="decimal" value="' + esc(l.dmg) + '"></label><span class="rv-k" id="rvk' + i + '"></span></div></div>';
    }).join('') + '<div class="row" style="margin:6px 0"><button type="button" class="sec2" id="rvmore">+ Add another item</button></div>' : '<p class="muted">Write the item name above.</p>';
    if ($('rvmore')) $('rvmore').onclick = function () { var it = $('rvit'); if (it) { it.value = ''; it.focus(); keepVisible(it); } };
    box.querySelectorAll('.rv-q').forEach(function (x) { x.oninput = function () { F.lines[+x.getAttribute('data-i')].qty = x.value; calc(+x.getAttribute('data-i')); }; calc(+x.getAttribute('data-i')); });
    box.querySelectorAll('.rv-dm').forEach(function (x) { x.oninput = function () { F.lines[+x.getAttribute('data-i')].dmg = x.value; calc(+x.getAttribute('data-i')); }; });
    box.querySelectorAll('[data-x]').forEach(function (a) { a.onclick = function () { F.lines.splice(+a.getAttribute('data-x'), 1); draw(); }; });
  }
  function calc(i) {
    var l = F.lines[i], it = itemById(l.item_id), q = n0(l.qty), k = $('rvk' + i); if (!k) return;
    var kg = kgOf(it, q), t = kg ? fq(kg) + ' kg' : '';
    if (l.pending != null && String(l.qty).trim() !== '') {
      if (q < l.pending) t += ' <span class="rv-c y">' + fq(l.pending - q) + ' came short</span>';
      else if (q > l.pending) t += ' <span class="rv-c r">' + fq(q - l.pending) + ' more than the P.O.</span>';
      else t += ' <span class="rv-c g">poora</span>';
    }
    k.innerHTML = t;
  }
  async function save(btn) {
    var bad = '';
    var lines = F.lines.filter(function (l) { return String(l.qty).trim() !== '' || String(l.dmg).trim() !== ''; }).map(function (l) {
      var q = n0(l.qty), d = n0(l.dmg); if (q < 0 || d < 0) bad = 'Cannot write minus'; if (d > q) bad = 'Broken / damaged cannot be more than the goods unloaded';
      return {item_id: l.item_id, qty: q, damaged: d};
    }).filter(function (l) { return l.qty > 0 || l.damaged > 0; });
    if (bad) return msg($('rvm'), bad);
    if (!F.po && !$('rvp').value) return msg($('rvm'), 'Choose the vendor');
    if (!lines.length) return msg($('rvm'), 'Write how much of each item was unloaded');
    btn.disabled = true;
    try {
      var r = await post('/api/recv', {po_id: F.po ? F.po.id : '', party_id: F.po ? F.po.party_id : $('rvp').value, godown_id: $('rvg') ? $('rvg').value : F.godown_id,
        vehicle: $('rvv').value, driver: $('rvd').value, bilty: $('rvb').value, note: $('rvn').value, lines: lines});
      FLASH = '<div class="rv-box"><div class="t">&#10004; ' + esc(r.number) + ': goods received</div><div>' + esc(r.party) + (r.po ? ' &middot; ' + esc(r.po) : '') +
        '. Sent to the purchase person to make the bill. The stock goes up after the bill.</div><div class="row" style="margin-top:8px"><a class="l" href="/print/recv/' + r.id + '" target="_blank">Print</a></div></div>';
      W.go('receive', '');
    } catch (e) { btn.disabled = false; msg($('rvm'), e.message); }
  }

  async function view(id) {
    var m = $('main'), r;
    try { r = await get('/api/recv/' + id); } catch (e) { m.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    var h = '<h2>' + esc(r.number) + '</h2><div class="card"><div><b>' + esc(r.party) + '</b> ' + statusChip(r) + '</div><div class="muted">' + dmy(r.at) + ' &middot; ' + esc(r.by) +
      (r.po ? ' &middot; ' + esc(r.po) : '') + (r.vehicle ? ' &middot; Vehicle ' + esc(r.vehicle) : '') + (r.driver ? ' &middot; ' + esc(r.driver) : '') + (r.bilty ? ' &middot; Bilty ' + esc(r.bilty) : '') + '</div>' +
      (r.note ? '<div>Note: ' + esc(r.note) + '</div>' : '') + (r.cancel_note ? '<div class="msg e">Cancel: ' + esc(r.cancel_note) + '</div>' : '') +
      '<table style="margin-top:8px"><tr><th>Item</th><th class="r">Unloaded</th><th class="r">Broken / damaged</th><th class="r">Good</th></tr>' + r.lines.map(function (l) {
        return '<tr><td>' + esc(l.item) + ' <span class="muted">(' + esc(l.unit) + ')</span></td><td class="r">' + fq(l.qty) + '</td><td class="r">' + (l.damaged ? fq(l.damaged) : '') + '</td><td class="r"><b>' + fq(l.good) + '</b></td></tr>';
      }).join('') + '</table><div class="row" style="margin-top:8px"><a class="l" href="/print/recv/' + r.id + '" target="_blank">Print</a>' +
      (r.status === 'open' && can('purchase') ? '<button type="button" id="rvbill">Make purchase bill</button>' : '') +
      (r.status === 'open' && (r.by === (W.ME || {}).username || can('approve')) ? '<button type="button" class="sec2" id="rvcan">Cancel</button>' : '') +
      '<button type="button" class="sec2" id="rvlist">Back</button></div><div id="rvm"></div></div>';
    m.innerHTML = h;
    $('rvlist').onclick = function () { W.go('receive', ''); };
    if ($('rvbill')) $('rvbill').onclick = function () { W.SCREENS.recvbill(r.id); };
    if ($('rvcan')) $('rvcan').onclick = async function () {
      var why = prompt('Why cancel? (write the reason)'); if (!why) return;
      try { await post('/api/recv/' + r.id + '/cancel', {reason: why}); view(r.id); } catch (e) { msg($('rvm'), e.message); }
    };
  }
})();
