/* Karvaan v12u - sale orders, delivery chalans for loading, loading by the godown keeper (phone).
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
  function fm(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 2}); }
  function fq(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) + s.slice(10, 16) : s; }
  function msg(el, t, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>'; }
  function company() { return (W.ME && (W.ME.company || W.ME.company_name)) || 'My Company'; }
  function css() {
    if ($('ordcss')) return;
    var s = D.createElement('style'); s.id = 'ordcss';
    s.textContent = '.or-l{border:1px solid #e2e8f0;border-radius:10px;padding:8px 10px;margin:8px 0;background:#fff}.or-n{display:flex;gap:6px;align-items:baseline;flex-wrap:wrap}' +
      '.or-n b{font-size:15px}.or-x{margin-left:auto;cursor:pointer;color:#b91c1c;font-size:22px;line-height:1;padding:0 6px;text-decoration:none}' +
      '.or-in{display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end;margin-top:6px}.or-in label{font-size:12px;color:#475569;display:flex;flex-direction:column;gap:3px}' +
      '.or-in input{width:110px;font-size:16px;padding:7px}.or-a{font-weight:700;color:#1e3a8a;min-width:110px;padding-bottom:6px;font-size:14px}.or-a span{font-weight:400;font-size:12px}' +
      '.or-s{margin-top:6px;font-size:12.5px}.or-c{display:inline-block;padding:2px 9px;border-radius:9px;font-weight:700;font-size:12px}' +
      '.or-c.g{background:#dcfce7;color:#166534}.or-c.y{background:#fef3c7;color:#92400e}.or-c.r{background:#fee2e2;color:#b91c1c}.or-c.b{background:#dbeafe;color:#1e40af}.or-c.s{background:#f1f5f9;color:#475569}' +
      '.or-tot{display:flex;flex-wrap:wrap;gap:10px;margin:8px 0}.or-tot div{background:#f1f5f9;border-radius:10px;padding:8px 12px;min-width:120px}.or-tot b{display:block;font-size:18px}.or-tot span{font-size:12px;color:#64748b}' +
      '.or-card{border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;margin:8px 0;background:#fff;cursor:pointer}.or-card:hover{border-color:#93c5fd}' +
      '.or-card .nm{font-weight:700;font-size:15px}.or-card .sb{color:#64748b;font-size:12.5px;margin-top:2px}.or-bar{height:8px;background:#e2e8f0;border-radius:6px;overflow:hidden;margin:6px 0}' +
      '.or-bar i{display:block;height:100%;background:#16a34a}.or-meta{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:4px 16px;margin:4px 0 8px}.or-meta span{color:#64748b}' +
      '.or-box{border:2px solid #16a34a;background:#f0fdf4;border-radius:12px;padding:10px 14px;margin:0 0 12px}.or-box.y{border-color:#d97706;background:#fffbeb}' +
      '.or-box .t{font-size:17px;font-weight:800;color:#166534}.or-box.y .t{color:#92400e}.or-w{margin-top:6px;font-size:13px;color:#92400e;background:#fef3c7;border-radius:8px;padding:6px 8px}' +
      '.ld-l{border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;margin:8px 0;background:#fff}.ld-l .nm{font-weight:700;font-size:16px}.ld-l .sb{color:#475569;font-size:13px;margin:2px 0 6px}' +
      '.ld-l input{width:120px;font-size:20px;padding:8px}.ld-l label{font-size:12px;color:#475569;display:flex;flex-direction:column;gap:3px}.ld-k{color:#1e3a8a;font-weight:700}' +
      '#main button.ok,button.ok{background:#16a34a!important;border-color:#16a34a!important;color:#fff!important;font-size:16px;padding:10px 22px}.or-pk{margin:3px 6px 3px 0}.or-tb td,.or-tb th{white-space:nowrap}.or-tb td.l{white-space:normal}.or-q2{width:100%;box-sizing:border-box;margin-bottom:4px}' +
      '@media (max-width:760px){.or-in input{width:92px}.ld-l input{width:100px}}';
    D.head.appendChild(s);
  }
  async function masters() {
    if ((!(W.ITEMS || []).length || !(W.GODOWNS || []).length || !(W.PARTS || []).length) && typeof W.loadMasters === 'function') { try { await W.loadMasters(); } catch (e) {} }
  }
  function items() { return (W.ITEMS || []).filter(function (i) { return i.active && i.category === 'Goods'; }); }
  function itemById(id) { return (W.ITEMS || []).filter(function (i) { return i.id == id; })[0]; }
  function customers() { return (W.PARTS || []).filter(function (p) { return p.kind === 'customer'; }); }
  function godowns() { return (W.GODOWNS || []).filter(function (g) { return g.active !== 0; }); }
  function gname(id) { var g = (W.GODOWNS || []).filter(function (x) { return x.id == id; })[0]; return g ? g.name : ''; }
  function itemDL() {
    var d = $('orditems'); if (!d) { d = D.createElement('datalist'); d.id = 'orditems'; D.body.appendChild(d); }
    var P = items(), key = P.length + '|' + (P[0] && P[0].id);
    if (d.getAttribute('data-k') !== key) { d.innerHTML = P.map(function (i) { return '<option value="' + esc(i.label) + '">' + esc(i.barcode || '') + '</option>'; }).join(''); d.setAttribute('data-k', key); }
  }
  function findItem(v) {
    v = String(v || '').trim(); if (!v) return null;
    var P = items(), lv = v.toLowerCase();
    var b = P.filter(function (i) { return (i.barcode && i.barcode === v) || (i.old_barcodes && (' ' + i.old_barcodes + ' ').indexOf(' ' + v + ' ') >= 0); })[0]; if (b) return b;
    var e = P.filter(function (i) { return i.label.toLowerCase() === lv; })[0]; if (e) return e;
    var m = matches(v, 2);
    return m.length === 1 ? m[0] : null;
  }
  function matches(v, max) {                     // every word typed is in the item name ("atta sultan 10")
    var w = String(v || '').trim().toLowerCase().split(/\s+/).filter(Boolean); if (!w.length) return [];
    var out = [], P = items();
    for (var k = 0; k < P.length && out.length < (max || 8); k++) {
      var t = P[k].label.toLowerCase();
      if (w.every(function (x) { return t.indexOf(x) >= 0; })) out.push(P[k]);
    }
    return out;
  }
  function uname(it) { return it ? (it.unit || '') : ''; }
  function kgOf(it, q) { return it && it.weight_kg && it.unit === 'bag' ? q * it.weight_kg : 0; }
  /* stock chip for qty q: in stock / short / not in stock (godown stock in the books less goods on chalans waiting to load) */
  function chip(st, q, unit) {
    if (!st) return '<span class="or-c s">Stock dekh rahe hain...</span>';
    var u = unit ? ' ' + esc(unit) : '', h;
    if (st.free >= q - 1e-9) h = '<span class="or-c g">Stock mein hai: ' + fq(st.free) + u + '</span>';
    else if (st.free > 0) h = '<span class="or-c y">Kam hai: sirf ' + fq(st.free) + u + ' hai</span>';
    else h = '<span class="or-c r">Stock mein nahi</span>';
    if (st.booked > 0) h += ' <span class="muted">(' + fq(st.booked) + u + ' pehle se chalan pe)</span>';
    if (st.free < q - 1e-9 && st.other > 0) h += ' <span class="muted">Doosre godown mein: ' + fq(st.other) + u + '</span>';
    return h;
  }
  async function stockOf(gid, ids) {
    ids = ids.filter(Boolean); if (!ids.length || !gid) return {};
    try { return await get('/api/orders/stock?godown_id=' + gid + '&ids=' + ids.join(',')); } catch (e) { return {}; }
  }
  function statusChip(s) {
    return {open: '<span class="or-c b">Khula - maal baqi</span>', done: '<span class="or-c g">Mukammal - sab load</span>', closed: '<span class="or-c s">Band</span>',
      cancelled: '<span class="or-c r">Cancel</span>'}[s] || esc(s);
  }
  function chStatus(c) {
    return {to_load: '<span class="or-c y">Load hona hai</span>', open: '<span class="or-c b">Load ho gaya - bill baqi</span>',
      invoiced: '<span class="or-c g">Bill ban gaya' + (c.invoice ? ' ' + esc(c.invoice) : '') + '</span>', cancelled: '<span class="or-c r">Cancel</span>'}[c.status] || esc(c.status);
  }
  function searchSelect(inp, sel, list, cur, onpick) {         // a search box over a select (name or phone)
    function fill(k) {
      k = (k || '').trim().toLowerCase(); var kd = k.replace(/\D/g, '');
      var L = list.filter(function (p) { return !k || p.name.toLowerCase().indexOf(k) >= 0 || (kd.length >= 3 && String(p.phone || '').replace(/\D/g, '').indexOf(kd) >= 0); });
      sel.innerHTML = '<option value="">Customer chunein</option>' + L.map(function (p) { return '<option value="' + p.id + '">' + esc(p.name) + (p.city ? ' (' + esc(p.city) + ')' : '') + '</option>'; }).join('');
      return L;
    }
    fill('');
    if (cur) sel.value = String(cur);
    var tm;
    inp.oninput = function () {
      var was = sel.value, L = fill(inp.value);
      var keep = L.some(function (p) { return String(p.id) === was; });
      sel.value = keep ? was : (inp.value.trim() && L.length ? String(L[0].id) : '');
      clearTimeout(tm); tm = setTimeout(function () { onpick(sel.value); }, 250);     // v12v: always (fast typing used to lose the pick)
    };
    inp.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); onpick(sel.value); var n = $('oit'); if (n) n.focus(); } };
    sel.onchange = function () { onpick(sel.value); };
  }

  /* ================= menu ================= */
  if (Array.isArray(W.MENU)) {
    var sal = W.MENU.filter(function (g) { return g.k === 'sal'; })[0];
    if (sal && !sal.items.some(function (x) { return x[1] === 'orders'; })) {
      var at = sal.items.findIndex(function (x) { return x[1] === 'chlist'; });
      sal.items.splice(at < 0 ? sal.items.length : at + 1, 0, ['sec', 'Order aur loading'], ['Orders (order book)', 'orders', '', 'order'], ['Naya order', 'orders', 'new', 'order'],
        ['Loading: chalan load karein', 'loading', '', 'load']);
    }
    var stk = W.MENU.filter(function (g) { return g.k === 'stk'; })[0];
    if (stk && !stk.items.some(function (x) { return x[1] === 'loading'; })) stk.items.unshift(['Loading: chalan load karein', 'loading', '', 'load']);
  }

  var FLASH = '', OPENCH = false;

  /* ================= orders: list / new / one order ================= */
  W.SCREENS.orders = async function (arg) {
    css(); await masters();
    arg = String(arg || '');
    if (arg === 'new') return orderForm(null);
    if (/^edit:\d+$/.test(arg)) return orderForm(+arg.slice(5));
    if (/^\d+$/.test(arg)) return orderView(+arg);
    return orderList();
  };

  var LF = {status: 'active', q: '', mine: false};
  async function orderList() {
    var m = $('main');
    m.innerHTML = '<h2>Orders</h2><div class="card"><p class="muted">Intezar karein...</p></div>';
    var L;
    try { L = await get('/api/orders?status=' + LF.status + (LF.mine && W.ME ? '&by=' + encodeURIComponent(W.ME.username) : '') + '&q=' + encodeURIComponent(LF.q)); }
    catch (e) { if (!e.stale) m.innerHTML = '<h2>Orders</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var h = '<h2>Orders</h2><div class="card"><div class="row noprint" style="align-items:flex-end">' +
      (can('order') ? '<button type="button" id="olnew">Naya order</button>' : '') +
      '<label>Dikhayein<select id="olst"><option value="active">Khule (maal baqi)</option><option value="done">Mukammal (sab load)</option><option value="closed">Band</option>' +
      '<option value="cancelled">Cancel</option><option value="all">Sab</option></select></label>' +
      '<label style="flex:1;min-width:180px">Dhoondein<input id="olq" type="search" placeholder="Customer ya order number" value="' + esc(LF.q) + '"></label>' +
      '<label class="ck" style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" id="olme"' + (LF.mine ? ' checked' : '') + '> Sirf mere orders</label></div>';
    if (!L.length) h += '<p class="muted">Yahan koi order nahi.</p>';
    L.forEach(function (o) {
      var p = o.total ? Math.min(100, Math.round(o.loaded_amount * 100 / o.total)) : (o.qty ? Math.min(100, Math.round(o.loaded * 100 / o.qty)) : 0);
      h += '<div class="or-card" data-o="' + o.id + '"><div class="nm">' + esc(o.number) + ' &middot; ' + esc(o.party) + ' ' + statusChip(o.status) + '</div>' +
        '<div class="sb">' + dmy(o.date) + ' &middot; ' + esc(o.by || '') + ' ne liya &middot; ' + o.items + ' item &middot; Rs ' + fm(o.total) + '</div>' +
        '<div class="or-bar"><i style="width:' + p + '%"></i></div><div class="sb">Load hua Rs ' + fm(o.loaded_amount) + ' / Rs ' + fm(o.total) +
        (o.pending > 0 && o.status === 'open' ? ' &middot; <span class="or-c y">Baqi: ' + esc(o.left) + '</span>' : '') +
        (o.to_load ? ' &middot; <span class="or-c b">' + o.to_load + ' chalan load hone hain</span>' : '') + '</div></div>';
    });
    m.innerHTML = h + '</div>';
    $('olst').value = LF.status;
    $('olst').onchange = function () { LF.status = this.value; orderList(); };
    $('olme').onchange = function () { LF.mine = this.checked; orderList(); };
    var tm; $('olq').oninput = function () { var v = this.value; clearTimeout(tm); tm = setTimeout(function () { LF.q = v; orderList().then(function () { var q = $('olq'); if (q) { q.focus(); q.setSelectionRange(v.length, v.length); } }); }, 400); };
    if ($('olnew')) $('olnew').onclick = function () { W.go('orders', 'new'); };
    m.querySelectorAll('.or-card').forEach(function (c) { c.onclick = function () { W.go('orders', c.getAttribute('data-o')); }; });
  }

  /* ---------- new order / change an order ---------- */
  var OF = null, OST = {}, IDAYS = {};
  async function orderForm(id) {
    var m = $('main');
    if (!can('order')) { m.innerHTML = '<div class="msg e">Aap ko order lene ki ijazat nahi.</div>'; return; }
    OF = {id: id, party_id: '', godown_id: '', note: '', lines: []};
    if (id) {
      var o = await get('/api/orders/' + id);
      OF.party_id = o.party_id; OF.godown_id = o.godown_id; OF.note = o.note; OF.number = o.number; OF.status = o.status;
      OF.lines = o.lines.map(function (l) { return {item_id: l.item_id, qty: l.qty, rate: l.rate, cd: l.credit_days == null ? '' : l.credit_days, cdSet: true, used: l.loaded + l.loading}; });
    } else {
      if (W.__orderParty) { OF.party_id = +W.__orderParty; W.__orderParty = null; }      // from the main search: new order for this customer
      var gs = godowns(); var pg = W.ME && W.ME.pos_godown;
      OF.godown_id = gs.some(function (g) { return String(g.id) === String(pg); }) ? +pg : (gs[0] ? gs[0].id : '');
      var dr = W.__orderDraft; W.__orderDraft = null;      // v13b: an unfinished order (draft) put back
      if (dr) { OF.party_id = dr.party_id || ''; if (dr.godown_id && gs.some(function (g) { return String(g.id) === String(dr.godown_id); })) OF.godown_id = +dr.godown_id; OF.note = dr.note || ''; OF.lines = (dr.lines || []).filter(function (l) { return l && l.item_id; }); }
    }
    itemDL();
    var gs2 = godowns();
    m.innerHTML = '<h2>' + (id ? 'Order badlein ' + esc(OF.number) : 'Naya order') + '</h2>' +
      '<div class="card"><div class="row" style="align-items:flex-start">' +
      '<label style="flex:2;min-width:240px">Customer<input id="ocq" type="search" class="or-q2" placeholder="Customer dhoondein (naam ya phone)" autocomplete="off"><select id="ocp"></select></label>' +
      '<label>Godown<select id="ogd">' + gs2.map(function (g) { return '<option value="' + g.id + '">' + esc(g.name) + '</option>'; }).join('') + '</select></label></div>' +
      '<div id="ocinfo" class="muted" style="font-size:13px"></div></div>' +
      '<div class="card"><h3 style="margin-top:0">Maal (items)</h3><div class="row"><label style="flex:1">Item daalein<input id="oit" list="orditems" placeholder="Item ka naam likhein ya barcode scan karein, phir Enter" autocomplete="off"></label></div><div id="oitm"></div>' +
      '<div id="olines"></div><div id="otot" class="or-tot"></div>' +
      '<label style="display:block">Note<input id="onote" maxlength="300" style="width:100%;box-sizing:border-box" value="' + esc(OF.note) + '"></label>' +
      '<p class="muted" style="font-size:12.5px">Stock = godown ka stock (books mein) minus jo maal pehle se load hone wale chalan pe hai. Stock kam ho tab bhi order aur chalan ban jata hai.</p>' +
      '<div class="row"><button type="button" id="osave">' + (id ? 'Tabdeeli save karein' : 'Order save karein') + '</button>' + (id ? '' : '<button type="button" class="sec2" id="osave2">Save karke chalan banayein</button>') +
      '<button type="button" class="sec2" id="oback">Wapas</button></div><div id="om"></div></div>';
    $('ogd').value = String(OF.godown_id);
    searchSelect($('ocq'), $('ocp'), customers(), OF.party_id, function (v) { var n = v ? +v : ''; if (n === OF.party_id) return; OF.party_id = n; custInfo(); itemDays(); });
    if (id) { $('ocq').disabled = OF.lines.some(function (l) { return l.used > 0; }); $('ocp').disabled = $('ocq').disabled; }
    $('ogd').onchange = function () { OF.godown_id = +this.value; loadStock(); };
    $('oit').onchange = function () { addItem(this); };
    $('oit').onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); addItem(this); } };
    $('oit').oninput = function () { liveType(this); };
    $('oit').onfocus = function () { keepVisible(this); };
    $('onote').oninput = function () { OF.note = this.value; };
    $('oback').onclick = function () { W.go('orders', id ? String(id) : ''); };
    $('osave').onclick = function () { saveOrder(false, this); };
    if ($('osave2')) $('osave2').onclick = function () { saveOrder(true, this); };
    drawLines(); custInfo(); loadStock(); if (OF.party_id) itemDays();
    if (!id) setTimeout(function () { var q = $('ocq'); if (q) q.focus(); }, 50);
  }
  W.ordDraftGet = function () {                  // v13b: the new order being made (for its draft)
    if (!OF || OF.id || !$('olines')) return null;
    return {party_id: OF.party_id, godown_id: OF.godown_id, note: OF.note, lines: OF.lines.map(function (l) { return {item_id: l.item_id, qty: l.qty, rate: l.rate, cd: l.cd, cdSet: l.cdSet}; })};
  };
  function phone() { return W.innerWidth < 760 || ('ontouchstart' in W); }
  function keepVisible(el) {                     // v12y phone: the item box near the top, so the choices under it are not behind the keyboard
    if (!el || !phone()) return;
    setTimeout(function () { var r = el.getBoundingClientRect(); if (r.top > 90 || r.top < 0) W.scrollBy(0, r.top - 70); }, 250);
  }
  function exactLabel(v) {                       // v12y: an item picked from the phone's suggestion list (its full name)
    var lv = String(v || '').trim().toLowerCase(); if (!lv) return null;
    return items().filter(function (i) { return i.label.toLowerCase() === lv; })[0] || null;
  }
  function showPicks(el, v, live) {
    var box = $('oitm'); if (!box) return;
    var M = matches(v, 8);
    if (!M.length && live) { box.innerHTML = ''; box.removeAttribute('data-v'); return; }
    box.setAttribute('data-v', v);
    box.innerHTML = M.length ? '<div class="muted" style="font-size:12.5px;margin:4px 0">Kaunsa item? Tap karein:</div>' + M.map(function (x) {
      return '<button type="button" class="sec2 or-pk" data-id="' + x.id + '">' + esc(x.label) + '</button>'; }).join('') :
      '<div class="msg e">"' + esc(v) + '" naam ka koi item nahi mila. Naam ka thora hissa likhein (jaise "atta 10").</div>';
    box.querySelectorAll('.or-pk').forEach(function (b) {
      b.onmousedown = function (ev) { ev.preventDefault(); };
      b.onclick = function () { el.value = ''; addIt(itemById(+b.getAttribute('data-id'))); };
    });
    keepVisible(el);
  }
  function addItem(el) {
    clearTimeout(LIVE);                            // Enter / leaving the box: no late choices over this answer
    var v = el.value.trim(), it = findItem(v), box = $('oitm');
    if (!it) {                                   // v12v: several items match: show them right here to tap
      if (!v || !box || box.getAttribute('data-v') === v) return;
      showPicks(el, v, false);
      return;
    }
    el.value = ''; addIt(it);
  }
  var LIVE = null;
  function liveType(el) {                        // v12y: the choices come while typing (no Enter needed on the phone)
    var v = el.value.trim(), box = $('oitm'); clearTimeout(LIVE);
    var ex = exactLabel(v); if (ex) { el.value = ''; addIt(ex); return; }
    if (v.length < 2 || /^\d+$/.test(v)) { if (box && v.length < 2) { box.innerHTML = ''; box.removeAttribute('data-v'); } return; }
    LIVE = setTimeout(function () { if (el.value.trim() === v) showPicks(el, v, true); }, 250);
  }
  function addIt(it) {
    var box = $('oitm'); if (box) { box.innerHTML = ''; box.removeAttribute('data-v'); }
    $('om').innerHTML = '';
    var i = OF.lines.findIndex(function (l) { return l.item_id === it.id; });
    if (i < 0) { OF.lines.push({item_id: it.id, qty: '', rate: it.sale_price || '', cd: dayOf(it.id), cdSet: false}); i = OF.lines.length - 1; }
    drawLines(); loadStock();
    var q = D.querySelector('.or-q[data-i="' + i + '"]'); if (q) { q.focus(); q.select(); }
  }
  function lineHtml(l, i) {
    var it = itemById(l.item_id), q = n0(l.qty), u = uname(it);
    return '<div class="or-l" data-i="' + i + '"><div class="or-n"><b>' + esc(it ? it.label.replace(/ \([^)]*\)$/, '') : 'Item') + '</b><span class="muted">(' + esc(u) + ')</span>' +
      (l.used ? '<span class="muted">' + fq(l.used) + ' ' + esc(u) + ' pehle se chalan pe</span>' : '') +
      (l.used ? '' : '<a class="or-x" data-x="' + i + '" title="Hatayein">&times;</a>') + '</div>' +
      '<div class="or-in"><label>Qty (' + esc(u) + ')<input class="or-q" data-i="' + i + '" inputmode="decimal" value="' + esc(l.qty) + '"></label>' +
      '<label>Rate (Rs)<input class="or-r" data-i="' + i + '" inputmode="decimal" value="' + esc(l.rate) + '"></label>' +
      '<label>Udhaar din<input class="or-d" data-i="' + i + '" inputmode="numeric" value="' + esc(l.cd) + '" style="width:70px"' + (lockDays() != null ? ' disabled title="Is customer ke udhaar din lock hain"' : '') + '></label>' +
      '<div class="or-a" id="oa' + i + '"></div></div><div class="or-s" id="os' + i + '"></div></div>';
  }
  function drawLines() {
    var box = $('olines'); if (!box) return;
    box.innerHTML = OF.lines.length ? OF.lines.map(lineHtml).join('') + '<div class="row" style="margin:6px 0"><button type="button" class="sec2" id="omore">+ Aur item daalein</button></div>' :
      '<p class="muted">Abhi koi item nahi. Upar item ka naam likhein.</p>';
    if ($('omore')) $('omore').onclick = function () { var it = $('oit'); if (it) { it.value = ''; it.focus(); keepVisible(it); } };
    box.querySelectorAll('.or-q').forEach(function (x) {
      x.oninput = function () { OF.lines[+x.getAttribute('data-i')].qty = x.value; lineCalc(+x.getAttribute('data-i')); };
      x.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); var r = D.querySelector('.or-r[data-i="' + x.getAttribute('data-i') + '"]'); if (r) { r.focus(); r.select(); } } };
    });
    box.querySelectorAll('.or-r').forEach(function (x) {
      x.oninput = function () { OF.lines[+x.getAttribute('data-i')].rate = x.value; lineCalc(+x.getAttribute('data-i')); };
      x.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); var d = D.querySelector('.or-d[data-i="' + x.getAttribute('data-i') + '"]'); if (d && !d.disabled) { d.focus(); d.select(); } else $('oit').focus(); } };
    });
    box.querySelectorAll('.or-d').forEach(function (x) {
      x.oninput = function () { var l = OF.lines[+x.getAttribute('data-i')]; l.cd = x.value; l.cdSet = true; total(); };
      x.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); $('oit').focus(); } };
    });
    box.querySelectorAll('.or-x').forEach(function (x) { x.onclick = function () { OF.lines.splice(+x.getAttribute('data-x'), 1); drawLines(); }; });
    OF.lines.forEach(function (l, i) { lineCalc(i, true); });
    total();
  }
  function lineCalc(i, quiet) {
    var l = OF.lines[i], it = itemById(l.item_id), q = n0(l.qty), r = n0(l.rate), kg = kgOf(it, q);
    var a = $('oa' + i); if (a) a.innerHTML = 'Rs ' + fm(q * r) + (kg ? '<br><span>' + fq(kg) + ' kg</span>' : '');
    var s = $('os' + i); if (s) s.innerHTML = q > 0 || OST[l.item_id] ? chip(OST[l.item_id], q, uname(it)) : '';
    if (!quiet) total();
  }
  function total() {
    var t = 0, n = 0, kg = 0, short = 0, due = {};
    OF.lines.forEach(function (l) {
      var it = itemById(l.item_id), q = n0(l.qty); t += q * n0(l.rate); n += q ? 1 : 0; kg += kgOf(it, q);
      var st = OST[l.item_id]; if (q && st && st.free < q - 1e-9) short++;
      var d = String(l.cd).trim() === '' ? partyDays() : n0(l.cd); if (q) due[d] = (due[d] || 0) + q * n0(l.rate);
    });
    var dk = Object.keys(due).sort(function (a, b) { return a - b; });
    var b = $('otot'); if (b) b.innerHTML = '<div><span>Item</span><b>' + n + '</b></div><div><span>Total</span><b>Rs ' + fm(t) + '</b></div>' + (kg ? '<div><span>Wazan</span><b>' + fq(kg) + ' kg</b></div>' : '') +
      (short ? '<div style="background:#fef3c7"><span>Stock kam</span><b style="color:#92400e">' + short + ' item</b></div>' : '') +
      (dk.length > 1 ? '<div><span>Payment kab (ek hi bill)</span>' + dk.map(function (d) { return '<div style="font-size:13px"><b style="display:inline;font-size:14px">' + d + ' din</b>: Rs ' + fm(due[d]) + '</div>'; }).join('') + '</div>' : '');
  }
  function party() { return customers().filter(function (x) { return OF && x.id == OF.party_id; })[0]; }
  function lockDays() { var p = party(); return p && p.lock_credit ? (+p.credit_days || 0) : null; }
  function partyDays() { var p = party(); return p ? (+p.credit_days || 0) : 0; }
  function dayOf(iid) { var L = lockDays(); if (L != null) return L; var d = IDAYS[String(iid)]; return d != null ? d : (party() ? partyDays() : ''); }
  async function itemDays() {
    var pid = OF.party_id; IDAYS = {};
    if (pid) { try { IDAYS = await get('/api/sale/item-days?party_id=' + pid) || {}; } catch (e) { IDAYS = {}; } }
    if (!OF || OF.party_id !== pid) return;
    var L = lockDays();
    OF.lines.forEach(function (l) { if (L != null || !l.cdSet) l.cd = dayOf(l.item_id); });
    drawLines();
  }
  async function loadStock() {
    var gid = OF.godown_id, ids = OF.lines.map(function (l) { return l.item_id; });
    var st = await stockOf(gid, ids);
    if (!OF || OF.godown_id !== gid) return;
    OST = {}; Object.keys(st).forEach(function (k) { OST[+k] = st[k]; });
    OF.lines.forEach(function (l, i) { lineCalc(i, true); }); total();
  }
  async function custInfo() {
    var box = $('ocinfo'); if (!box) return;
    var p = customers().filter(function (x) { return x.id == OF.party_id; })[0];
    if (!p) { box.innerHTML = ''; return; }
    var h = 'Balance: <b>Rs ' + fm(Math.abs(p.balance)) + '</b> ' + (p.balance > 0 ? '(lena hai)' : p.balance < 0 ? '(advance hai)' : '') +
      (p.credit_limit ? ' &middot; Udhaar limit Rs ' + fm(p.credit_limit) + (p.balance > p.credit_limit ? ' <span class="or-c r">Limit se zyada</span>' : '') : '') +
      (p.credit_days ? ' &middot; ' + p.credit_days + ' din udhaar' + (p.lock_credit ? ' <b>(lock: har item pe yehi din)</b>' : '') : '') + (p.phone ? ' &middot; ' + esc(p.phone) : '');
    box.innerHTML = h;
    try {
      var r = await get('/api/ratings/' + p.id);
      if (r && r.grade && $('ocinfo') && OF.party_id == p.id) $('ocinfo').insertAdjacentHTML('beforeend', ' &middot; Rating: <b>' + esc(r.grade) + ' ' + esc(r.label || '') + '</b>' + (r.advice ? ' - ' + esc(r.advice) : ''));
    } catch (e) {}
  }
  async function saveOrder(andChalan, btn) {
    var lines = OF.lines.filter(function (l) { return n0(l.qty) > 0; }).map(function (l) { return {item_id: l.item_id, qty: n0(l.qty), rate: n0(l.rate), credit_days: String(l.cd).trim() === '' ? null : n0(l.cd)}; });
    var badd = OF.lines.filter(function (l) { var t = String(l.cd).trim(); return t !== '' && !/^\d{1,3}$/.test(t) || n0(l.cd) > 365; })[0];
    if (badd) return msg($('om'), 'Udhaar din 0 se 365 tak poora number likhein.');
    if (!OF.party_id) return msg($('om'), 'Customer chunein.');
    if (!lines.length) return msg($('om'), 'Kam se kam ek item qty ke saath daalein.');
    var bad = OF.lines.filter(function (l) { return String(l.qty).trim() !== '' && !(n0(l.qty) > 0); })[0];
    if (bad) return msg($('om'), 'Har item ki qty zero se zyada likhein (ya item hata dein).');
    btn.disabled = true;
    try {
      var b = {party_id: OF.party_id, godown_id: OF.godown_id, note: OF.note, lines: lines};
      var r = OF.id ? await post('/api/orders/' + OF.id, b) : await post('/api/orders', b);
      FLASH = '<div class="or-box"><div class="t">&#10004; ' + (OF.id ? 'Tabdeeli save ho gayi' : 'Order save ho gaya ' + esc(r.number)) + '</div>' +
        (r.total != null ? '<div>' + esc(r.party || '') + ' &middot; Rs ' + fm(r.total) + '</div>' : '') +
        (r.warnings && r.warnings.length ? '<div class="or-w">' + r.warnings.map(esc).join('<br>') + '</div>' : '') + '</div>';
      OPENCH = !!andChalan;
      W.go('orders', String(r.id));
    } catch (e) { btn.disabled = false; msg($('om'), e.message); }
  }

  /* ---------- one order ---------- */
  var OV = null, CST = {};
  async function orderView(id) {
    var m = $('main');
    try { OV = await get('/api/orders/' + id); } catch (e) { if (!e.stale) m.innerHTML = '<h2>Order</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var o = OV, open = o.status === 'open', pend = o.lines.some(function (l) { return l.pending > 0; });
    var h = '<h2>Order ' + esc(o.number) + '</h2>' + FLASH + '<div id="ochf"></div>';
    FLASH = '';
    h += '<div class="card"><div style="margin-bottom:6px">' + statusChip(o.status) + '</div><div class="or-meta"><div><span>Customer:</span> <b>' + esc(o.party) + '</b>' + (o.phone ? ' &middot; ' + esc(o.phone) : '') + '</div>' +
      '<div><span>Godown:</span> ' + esc(o.godown) + '</div><div><span>Tareekh:</span> ' + dmy(o.date) + '</div><div><span>Order liya:</span> ' + esc(o.by) + ' ' + dmy(o.at).slice(10) + '</div>' +
      (o.note ? '<div><span>Note:</span> ' + esc(o.note) + '</div>' : '') +
      (o.status === 'closed' || o.status === 'cancelled' ? '<div><span>' + (o.status === 'closed' ? 'Band kiya' : 'Cancel kiya') + ':</span> ' + esc(o.closed_by) + ' ' + dmy(o.closed_at) + (o.close_note ? ' (' + esc(o.close_note) + ')' : '') + '</div>' : '') +
      '</div><div class="or-tot"><div><span>Order ki raqam</span><b>Rs ' + fm(o.total) + '</b></div><div><span>Load ho gaya</span><b>Rs ' + fm(o.loaded_amount) + '</b></div>' +
      (o.loading ? '<div><span>Chalan pe (load hona hai)</span><b>Rs ' + fm(o.loading_amount) + '</b></div>' : '') + '<div' + (o.pending && open ? ' style="background:#fef3c7"' : '') + '><span>Baqi bhejna hai</span><b>Rs ' + fm(open ? o.pending_amount : 0) + '</b></div></div>' +
      '<div class="row noprint">' + (open && pend && can('order') ? '<button type="button" id="omk">Delivery chalan banayein</button>' : '') +
      ((open || o.status === 'done') && can('order') ? '<button type="button" class="sec2" id="oed">Order badlein</button>' : '') +
      '<button type="button" class="sec2" id="opr">Print</button><button type="button" class="sec2" id="owa">WhatsApp</button>' +
      ((open || o.status === 'done') && can('order') && pend ? '<button type="button" class="sec2" id="ocl">Order band karein (aur maal nahi jayega)</button>' : '') +
      (o.status !== 'cancelled' && can('order') && !o.chalans.some(function (c) { return c.status !== 'cancelled'; }) ? '<button type="button" class="sec2" id="ocn">Order cancel karein</button>' : '') +
      (o.status === 'closed' && can('order') ? '<button type="button" class="sec2" id="oro">Dobara kholein</button>' : '') +
      '<button type="button" class="sec2" id="olist">Sab orders</button></div><div id="ovm"></div>' +
      '<div id="oclw" style="display:none;margin-top:8px"><label style="display:block">Wajah (agar ho)<input id="ocln" maxlength="200" style="width:100%;box-sizing:border-box"></label><button type="button" id="oclok">Order band karein</button></div></div>';
    h += '<div class="card" id="ochp" style="display:none"></div>';
    h += '<div class="card"><h3 style="margin-top:0">Maal (items)</h3><div style="overflow-x:auto"><table class="or-tb"><tr><th>Item</th><th class="r">Order</th><th class="r">Load hua</th><th class="r">Load hona hai</th>' +
      '<th class="r">Baqi</th><th class="r">Rate</th><th class="r">Raqam</th><th class="r">Udhaar din</th><th>' + esc(o.godown) + ' mein stock</th></tr>' +
      o.lines.map(function (l) {
        return '<tr><td class="l">' + esc(l.item) + '</td><td class="r">' + fq(l.qty) + ' ' + esc(l.unit) + '</td><td class="r">' + fq(l.loaded) + '</td><td class="r">' + (l.loading ? fq(l.loading) : '') + '</td>' +
          '<td class="r"><b>' + (open && l.pending ? fq(l.pending) : '') + '</b></td><td class="r">' + fm(l.rate) + '</td><td class="r">' + fm(l.amount) + '</td><td class="r">' + (l.credit_days == null ? '' : l.credit_days) + '</td><td>' + (open && l.pending ? chip(l.stock, l.pending, l.unit) : '') + '</td></tr>';
      }).join('') + '</table></div></div>';
    h += '<div class="card"><h3 style="margin-top:0">Chalans</h3>' + (o.chalans.length ? '<div style="overflow-x:auto"><table class="or-tb"><tr><th>Chalan</th><th>Tareekh</th><th>Maal</th><th>Haalat</th><th></th></tr>' +
      o.chalans.map(function (c) {
        return '<tr><td>' + esc(c.number) + '</td><td>' + dmy(c.date) + '</td><td class="l">' + esc(c.items) + (c.note ? '<div class="muted" style="font-size:12px">' + esc(c.note) + '</div>' : '') +
          (c.loaded_by && c.status !== 'cancelled' ? '<div class="muted" style="font-size:12px">Load kiya: ' + esc(c.loaded_by) + ' ' + dmy(c.loaded_at) + '</div>' : '') + '</td><td>' + chStatus(c) + '</td>' +
          '<td><a class="l" href="/print/chalan/' + c.id + '" target="_blank">Print</a>' + (c.status === 'to_load' && (can('load')) ? ' &middot; <a class="l" onclick="go(\'loading\',\'' + c.id + '\')">Load karein</a>' : '') + '</td></tr>';
      }).join('') + '</table></div>' : '<p class="muted">Abhi koi chalan nahi.</p>') + '</div>';
    m.innerHTML = h;
    if ($('omk')) $('omk').onclick = function () { chalanPanel(); };
    if ($('oed')) $('oed').onclick = function () { W.go('orders', 'edit:' + o.id); };
    $('opr').onclick = function () { W.open('/print/order/' + o.id, '_blank'); };
    $('owa').onclick = function () { W.open('https://wa.me/?text=' + encodeURIComponent(orderText(o)), '_blank'); };
    $('olist').onclick = function () { W.go('orders', ''); };
    if ($('ocl')) $('ocl').onclick = function () { $('oclw').style.display = ''; $('ocln').focus(); };
    if ($('oclok')) $('oclok').onclick = function () { state('close', {note: $('ocln').value}, this); };
    if ($('ocn')) $('ocn').onclick = function () { if (confirm('Order ' + o.number + ' cancel karein?')) state('cancel', {}, this); };
    if ($('oro')) $('oro').onclick = function () { state('reopen', {}, this); };
    if (OPENCH && $('omk')) chalanPanel();
    OPENCH = false;
  }
  async function state(a, b, btn) {
    btn.disabled = true;
    try { await post('/api/orders/' + OV.id + '/' + a, b); W.go('orders', String(OV.id)); }
    catch (e) { btn.disabled = false; msg($('ovm'), e.message); }
  }
  function orderText(o) {           // goes to the customer: Roman Urdu with the Urdu beside it
    var t = [company(), 'Sale order / Order / آرڈر ' + o.number, 'Date / Tareekh / تاریخ: ' + dmy(o.date), 'Customer / Gahak / گاہک: ' + o.party];
    o.lines.forEach(function (l) {
      t.push('- ' + l.item + ': ' + fq(l.qty) + ' ' + l.unit + ' x ' + fm(l.rate) + ' = ' + fm(l.amount) + (l.credit_days != null ? ' (' + l.credit_days + ' days credit / din udhaar)' : '') +
        (l.pending && o.status === 'open' && l.pending !== l.qty ? ' (still to send / baqi ' + fq(l.pending) + ')' : ''));
    });
    t.push('Total / Kul raqam / کل رقم: Rs ' + fm(o.total));
    t.push('Thank you / Shukriya / شکریہ');
    return t.join('\n');
  }

  /* ---------- make a delivery chalan from the order ---------- */
  function chalanPanel() {
    var o = OV, p = $('ochp'), gs = godowns();
    p.style.display = '';
    p.innerHTML = '<h3 style="margin-top:0">Delivery chalan (loading ke liye)</h3><p class="muted" style="margin-top:0">Chalan godown wale ke paas jayega (Loading). Stock books se tab kam hoga jab woh "Load ho gaya" dabayega. ' +
      'Stock kam ho tab bhi chalan banega: jo maal mojood hai woh load karega.</p>' +
      '<div class="row"><label>Kis godown se<select id="ccg">' + gs.map(function (g) { return '<option value="' + g.id + '">' + esc(g.name) + '</option>'; }).join('') + '</select></label>' +
      '<label>Gaari number<input id="ccv" maxlength="40" placeholder="jaise LES-1234"></label><label>Driver<input id="ccd" maxlength="60"></label></div>' +
      o.lines.filter(function (l) { return l.pending > 0; }).map(function (l) {
        return '<div class="or-l"><div class="or-n"><b>' + esc(l.item) + '</b><span class="muted">baqi: ' + fq(l.pending) + ' ' + esc(l.unit) + '</span></div>' +
          '<div class="or-in"><label>Abhi bhejein (' + esc(l.unit) + ')<input class="cc-q" data-id="' + l.item_id + '" data-max="' + l.pending + '" inputmode="decimal" value="' + l.pending + '"></label>' +
          '<div class="or-a" id="cck' + l.item_id + '"></div></div><div class="or-s" id="ccs' + l.item_id + '"></div></div>';
      }).join('') +
      '<label style="display:block">Godown ke liye note<input id="ccn" maxlength="300" style="width:100%;box-sizing:border-box"></label>' +
      '<div class="row"><button type="button" id="ccb">Chalan banayein aur loading ke liye bhejein</button><button type="button" class="sec2" id="ccx">Band karein</button></div><div id="ccm"></div>';
    $('ccg').value = String(o.godown_id);
    CST = {}; o.lines.forEach(function (l) { if (l.stock) CST[l.item_id] = l.stock; });
    p.querySelectorAll('.cc-q').forEach(function (x) { x.oninput = function () { ccCalc(+x.getAttribute('data-id')); }; });
    ccAll();
    $('ccg').onchange = async function () {
      var gid = +this.value, st = await stockOf(gid, o.lines.map(function (l) { return l.item_id; }));
      CST = {}; Object.keys(st).forEach(function (k) { CST[+k] = st[k]; }); ccAll();
    };
    $('ccx').onclick = function () { p.style.display = 'none'; };
    $('ccb').onclick = function () { makeChalan(this); };
    p.scrollIntoView({behavior: 'smooth', block: 'start'});
  }
  function ccAll() { OV.lines.forEach(function (l) { if (l.pending > 0) ccCalc(l.item_id); }); }
  function ccCalc(iid) {
    var x = D.querySelector('.cc-q[data-id="' + iid + '"]'); if (!x) return;
    var it = itemById(iid), q = n0(x.value), kg = kgOf(it, q), l = OV.lines.filter(function (y) { return y.item_id === iid; })[0];
    var k = $('cck' + iid); if (k) k.innerHTML = kg ? fq(kg) + ' kg' : '';
    var s = $('ccs' + iid); if (s) s.innerHTML = q > 0 ? chip(CST[iid], q, l ? l.unit : '') : '<span class="muted">Is chalan pe nahi</span>';
  }
  async function makeChalan(btn) {
    var lines = [], bad = '';
    D.querySelectorAll('.cc-q').forEach(function (x) {
      var q = n0(x.value), mx = n0(x.getAttribute('data-max'));
      if (String(x.value).trim() !== '' && (q < 0 || !isFinite(q))) bad = 'Sahi qty likhein.';
      if (q > mx + 1e-9) bad = 'Baqi (' + fq(mx) + ') se zyada nahi bhej sakte.';
      if (q > 0) lines.push({item_id: +x.getAttribute('data-id'), qty: q});
    });
    if (bad) return msg($('ccm'), bad);
    if (!lines.length) return msg($('ccm'), 'Kam se kam ek item ki qty likhein.');
    btn.disabled = true;
    var gid = +$('ccg').value, veh = $('ccv').value, drv = $('ccd').value;
    try {
      var r = await post('/api/orders/' + OV.id + '/chalan', {godown_id: gid, vehicle: veh, driver: drv, note: $('ccn').value, lines: lines});
      var txt = [company(), 'Loading slip ' + r.number, 'Customer: ' + r.party, 'Godown: ' + r.godown].concat(veh ? ['Gaari: ' + veh] : []).concat(drv ? ['Driver: ' + drv] : []);
      lines.forEach(function (l) { var it = itemById(l.item_id), kg = kgOf(it, l.qty); txt.push('- ' + (it ? it.label.replace(/ \([^)]*\)$/, '') : '') + ': ' + fq(l.qty) + ' ' + uname(it) + (kg ? ' (' + fq(kg) + ' kg)' : '')); });
      FLASH = '<div class="or-box' + (r.warnings && r.warnings.length ? ' y' : '') + '" id="ccbox"><div class="t">&#10004; Chalan ' + esc(r.number) + ' loading ke liye godown bhej diya</div>' +
        '<div>' + esc(r.party) + ' &middot; ' + esc(r.godown) + ' se. Godown wala isay Loading mein dekhega.</div>' +
        (r.warnings && r.warnings.length ? '<div class="or-w"><b>Books mein stock kam hai:</b><br>' + r.warnings.map(esc).join('<br>') + '</div>' : '') +
        '<div class="row" style="margin-top:8px"><button type="button" onclick="window.open(\'/print/chalan/' + r.id + '?print=1\',\'_blank\')">Loading slip print karein</button>' +
        '<button type="button" class="sec2" id="ccwa" data-t="' + esc(txt.join('\n')) + '">WhatsApp</button></div></div>';
      await orderView(OV.id);
      var wa = $('ccwa'); if (wa) wa.onclick = function () { W.open('https://wa.me/?text=' + encodeURIComponent(wa.getAttribute('data-t')), '_blank'); };
      W.scrollTo(0, 0);
    } catch (e) { btn.disabled = false; msg($('ccm'), e.message); }
  }

  /* ================= loading (godown keeper, phone) ================= */
  var LG = '';
  function bookTxt(l, u) { var f = l.stock ? Math.max(0, l.stock.free) : 0; return f > 0 ? 'Books mein sirf ' + fq(f) + (u ? ' ' + esc(l.unit) : '') : 'Books mein stock nahi'; }
  W.SCREENS.loading = async function (arg) {
    css(); await masters();
    if (/^\d+$/.test(String(arg || ''))) return loadOne(+arg);
    var m = $('main');
    m.innerHTML = '<h2>Loading: chalan load karein</h2><div class="card"><p class="muted">Intezar karein...</p></div>';
    var d;
    try { d = await get('/api/loading' + (LG ? '?godown_id=' + LG : '')); } catch (e) { if (!e.stale) m.innerHTML = '<h2>Loading: chalan load karein</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var gs = godowns();
    var h = '<h2>Loading: chalan load karein</h2><div class="card">' + (gs.length > 1 ? '<div class="row noprint" style="align-items:flex-end"><label>Godown<select id="lgg"><option value="">Sab godown</option>' +
      gs.map(function (g) { return '<option value="' + g.id + '">' + esc(g.name) + '</option>'; }).join('') + '</select></label></div>' : '') +
      (d.waiting.length ? '<p class="muted" style="margin:4px 0">Maal gaari pe load karein, phir chalan kholein, jitna load hua likhein aur "Load ho gaya" dabayein.</p>' : '<p><b>Abhi load karne ko kuch nahi.</b> Naye chalan My work mein aayenge.</p>');
    d.waiting.forEach(function (c) {
      h += '<div class="or-card" data-c="' + c.id + '"><div class="nm">' + esc(c.number) + ' &middot; ' + esc(c.party) + '</div>' +
        '<div class="sb">' + esc(c.godown) + (c.vehicle ? ' &middot; Gaari ' + esc(c.vehicle) : '') + (c.order ? ' &middot; Order ' + esc(c.order) : '') + ' &middot; ' + esc(c.made_by) + ' ne banaya ' + dmy(c.made_at) + '</div>' +
        '<ul style="margin:6px 0 4px 18px;padding:0">' + c.lines.map(function (l) {
          return '<li><b>' + esc(l.item) + '</b>: ' + fq(l.asked) + ' ' + esc(l.unit) + (l.kg ? ' (' + fq(l.kg) + ' kg)' : '') +
            (l.state !== 'ok' ? ' <span class="or-c ' + (l.state === 'short' ? 'y' : 'r') + '">' + bookTxt(l) + '</span>' : '') + '</li>';
        }).join('') + '</ul>' + (c.note ? '<div class="sb">Note: ' + esc(c.note) + '</div>' : '') +
        '<div class="row" style="margin-top:6px"><button type="button" data-l="' + c.id + '">' + (can('load') ? 'Load karein' : 'Kholein') + '</button><a class="l" href="/print/chalan/' + c.id + '?print=1" target="_blank">Loading slip</a></div></div>';
    });
    h += '</div>';
    if (d.done.length) {
      h += '<div class="card"><h3 style="margin-top:0">Pichle 2 din</h3><div style="overflow-x:auto"><table class="or-tb"><tr><th>Chalan</th><th>Customer</th><th>Haalat</th><th>Kab</th><th>Kis ne</th><th></th></tr>' +
        d.done.map(function (c) {
          return '<tr><td>' + esc(c.number) + '</td><td class="l">' + esc(c.party) + (c.load_note ? '<div class="muted" style="font-size:12px">' + esc(c.load_note) + '</div>' : '') + '</td><td>' + (c.status === 'cancelled' ? '<span class="or-c r">' + (/^Load nahi hua/.test(c.load_note) ? 'Load nahi hua' : 'Cancel') + '</span>' : '<span class="or-c g">Load ho gaya</span>') +
            '</td><td>' + dmy(c.loaded_at) + '</td><td>' + esc(c.loaded_by) + '</td>' +
            '<td><a class="l" href="/print/chalan/' + c.id + '" target="_blank">Print</a></td></tr>';
        }).join('') + '</table></div></div>';
    }
    m.innerHTML = h;
    if ($('lgg')) { $('lgg').value = LG; $('lgg').onchange = function () { LG = this.value; W.SCREENS.loading(); }; }
    m.querySelectorAll('[data-l]').forEach(function (b) { b.onclick = function (ev) { ev.stopPropagation(); W.go('loading', b.getAttribute('data-l')); }; });
    m.querySelectorAll('.or-card[data-c]').forEach(function (c) { c.onclick = function (ev) { if (ev.target.closest('a')) return; W.go('loading', c.getAttribute('data-c')); }; });
  };

  var LC = null;
  async function loadOne(id) {
    var m = $('main');
    try { LC = await get('/api/loading/' + id); } catch (e) { if (!e.stale) m.innerHTML = '<h2>Loading</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var c = LC, wait = c.status === 'to_load', mayLoad = can('load'), mayCancel = can('load') || can('order');
    var h = '<h2>' + (wait ? 'Load karein ' : 'Chalan ') + esc(c.number) + '</h2><div id="ldbox"></div><div class="card"><div class="or-meta"><div><span>Customer:</span> <b>' + esc(c.party) + '</b></div>' +
      '<div><span>Godown:</span> ' + esc(c.godown) + '</div>' + (c.order ? '<div><span>Order:</span> ' + esc(c.order) + '</div>' : '') +
      '<div><span>Banaya:</span> ' + esc(c.made_by) + ' ' + dmy(c.made_at) + '</div>' + (c.note ? '<div><span>Note:</span> <b>' + esc(c.note) + '</b></div>' : '') + '</div>';
    if (!wait) {
      h += '<div class="msg ' + (c.status === 'cancelled' ? 'e' : 'k') + '">' + (c.status === 'cancelled' ? esc(c.load_note || 'Cancel') : 'Load kiya: ' + esc(c.loaded_by) + ' ' + dmy(c.loaded_at) + (c.load_note ? '. ' + esc(c.load_note) : '')) + '</div>';
      h += '<table class="or-tb"><tr><th>Item</th><th class="r">Manga</th><th class="r">Load hua</th></tr>' + c.lines.map(function (l) {
        return '<tr><td class="l">' + esc(l.item) + '</td><td class="r">' + fq(l.asked) + ' ' + esc(l.unit) + '</td><td class="r">' + (l.loaded != null ? fq(l.loaded) : '') + '</td></tr>';
      }).join('') + '</table><div class="row" style="margin-top:8px"><a class="l" href="/print/chalan/' + c.id + '" target="_blank">Print</a><button type="button" class="sec2" id="ldback">Loading list</button></div></div>';
      m.innerHTML = h; $('ldback').onclick = function () { W.go('loading', ''); }; return;
    }
    h += c.lines.map(function (l) {
      return '<div class="ld-l"><div class="nm">' + esc(l.item) + '</div><div class="sb">Load karna hai: <b>' + fq(l.asked) + ' ' + esc(l.unit) + '</b>' + (l.kg ? ' (' + fq(l.kg) + ' kg)' : '') +
        (l.state !== 'ok' ? ' &middot; <span class="or-c ' + (l.state === 'short' ? 'y' : 'r') + '">' + bookTxt(l, 1) + '</span>' : '') + '</div>' +
        (mayLoad ? '<div class="or-in"><label>Kitna load hua (' + esc(l.unit) + ')<input class="ld-q" data-id="' + l.item_id + '" data-max="' + l.asked + '" inputmode="decimal" value="' + l.asked + '"></label>' +
          '<span class="ld-k" id="ldk' + l.item_id + '"></span></div>' : '') + '</div>';
    }).join('');
    if (mayLoad) h += '<div class="row"><label>Gaari number<input id="ldv" maxlength="40" value="' + esc(c.vehicle) + '"></label><label>Driver<input id="ldd" maxlength="60" value="' + esc(c.driver) + '"></label></div>' +
      '<label style="display:block">Note (agar ho)<input id="ldn" maxlength="200" style="width:100%;box-sizing:border-box"></label>';
    h += '<div class="row" style="margin-top:8px">' + (mayLoad ? '<button type="button" class="ok" id="ldok">Load ho gaya</button>' : '') +
      (mayCancel ? '<button type="button" class="sec2" id="ldno">Load nahi ho sakta</button>' : '') +
      '<a class="l" href="/print/chalan/' + c.id + '?print=1" target="_blank">Loading slip</a><button type="button" class="sec2" id="ldback">Wapas</button></div>' +
      '<div id="ldwhy" style="display:none;margin-top:8px"><label style="display:block">Maal kyun load nahi ho sakta?<input id="ldr" maxlength="200" style="width:100%;box-sizing:border-box"></label>' +
      '<button type="button" id="ldnc">Load nahi hua: chalan cancel karein</button></div><div id="ldm"></div></div>';
    m.innerHTML = h;
    m.querySelectorAll('.ld-q').forEach(function (x) { x.oninput = function () { ldCalc(+x.getAttribute('data-id')); }; ldCalc(+x.getAttribute('data-id')); });
    $('ldback').onclick = function () { W.go('loading', ''); };
    if ($('ldno')) $('ldno').onclick = function () { $('ldwhy').style.display = ''; $('ldr').focus(); };
    if ($('ldnc')) $('ldnc').onclick = async function () {
      var why = $('ldr').value.trim(); if (!why) return msg($('ldm'), 'Wajah likhein ke maal kyun load nahi ho sakta.');
      this.disabled = true;
      try { await post('/api/loading/' + c.id + '/cancel', {reason: why}); await loadOne(c.id); }
      catch (e) { this.disabled = false; msg($('ldm'), e.message); }
    };
    if ($('ldok')) $('ldok').onclick = async function () {
      var lines = [], bad = '', short = [];
      m.querySelectorAll('.ld-q').forEach(function (x) {
        var raw = String(x.value).trim(), q = n0(raw), mx = n0(x.getAttribute('data-max')), l = c.lines.filter(function (y) { return y.item_id === +x.getAttribute('data-id'); })[0];
        if (raw === '' || q < 0) bad = 'Har item ka likhein kitna load hua (kuch nahi to 0).';
        else if (q > mx + 1e-9) bad = l.item + ': ' + fq(mx) + ' manga tha. Is chalan pe is se zyada load nahi ho sakta.';
        lines.push({item_id: +x.getAttribute('data-id'), qty: q});
        if (q < mx) short.push(l.item + ' ' + fq(mx - q) + ' ' + l.unit);
      });
      if (bad) return msg($('ldm'), bad);
      if (!lines.some(function (l) { return l.qty > 0; })) return msg($('ldm'), 'Kuch load nahi hua. Agar maal nahi ja sakta to "Load nahi ho sakta" dabayein.');
      if (!confirm('Maal ' + ($('ldv').value || 'gaari') + ' pe load ho gaya?' + (short.length ? '\nLoad nahi hua: ' + short.join(', ') : '') + '\nAb stock books se kam ho jayega.')) return;
      this.disabled = true;
      try {
        var r = await post('/api/loading/' + c.id + '/loaded', {lines: lines, vehicle: $('ldv').value, driver: $('ldd').value, note: $('ldn').value});
        await loadOne(c.id);
        $('ldbox').innerHTML = '<div class="or-box' + (r.short.length || (r.minus && r.minus.length) ? ' y' : '') + '"><div class="t">&#10004; ' + esc(r.number) + ' load ho gaya</div><div>Stock books se kam ho gaya. Is chalan se sale bill banega (Chalans - make bill).</div>' +
          (r.short.length ? '<div class="or-w">Load nahi hua: ' + r.short.map(esc).join(', ') + '. Yeh order pe baqi rahega.</div>' : '') +
          (r.minus && r.minus.length ? '<div class="or-w"><b>Books mein stock minus ho gaya:</b> ' + r.minus.map(esc).join(', ') + '. Is maal ki purchase / stock entry check karwayein.</div>' : '') +
          '<div class="row" style="margin-top:8px"><button type="button" onclick="window.open(\'/print/chalan/' + r.id + '?print=1\',\'_blank\')">Chalan print karein (driver ke liye)</button>' +
          '<button type="button" class="sec2" onclick="go(\'loading\',\'\')">Loading list</button></div></div>';
        W.scrollTo(0, 0);
      } catch (e) { this.disabled = false; msg($('ldm'), e.message); }
    };
  }
  function ldCalc(iid) {
    var x = D.querySelector('.ld-q[data-id="' + iid + '"]'); if (!x) return;
    var it = itemById(iid), q = n0(x.value), kg = kgOf(it, q), mx = n0(x.getAttribute('data-max'));
    var k = $('ldk' + iid); if (k) k.innerHTML = (kg ? fq(kg) + ' kg' : '') + (String(x.value).trim() !== '' && q < mx ? ' <span class="or-c y">' + fq(mx - q) + ' load nahi hua</span>' : '');
  }

  /* ================= chalans list: a chalan waiting for loading ================= */
  var ch0 = W.SCREENS.chlist;
  if (typeof ch0 === 'function' && !ch0._v12u) {
    W.SCREENS.chlist = async function () {
      var r = await ch0.apply(this, arguments);
      try { $('main').querySelectorAll('td').forEach(function (td) { if (td.textContent === 'to_load') td.innerHTML = '<span class="or-c y">To load (godown)</span>'; }); } catch (e) {}
      return r;
    };
    W.SCREENS.chlist._v12u = true;
  }
})();
