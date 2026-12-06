/* Karvaan v12w - barcode change: the company prints a new barcode on a product; the old barcode keeps working
   while old stock is on the shelf.
   v13f: any number of extra barcodes on one item - the "Barcodes" panel in the items list: scan one after another (Enter after
   each), or paste many at once; each one can be taken off.
   v15r: every alternate barcode has its own qty (main barcode = 1): a carton barcode = 6, a box = 12. Scanned at the counter it
   adds that many at once. Set it on Add item, on Edit, or in the Barcodes panel. Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function say(el, t, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>'; }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) + s.slice(10, 16).replace('T', ' ') : s; }
  function oldHas(i, v) { return !!(i && i.old_barcodes && (' ' + i.old_barcodes + ' ').indexOf(' ' + v + ' ') >= 0); }

  /* an old barcode finds its item on every screen that uses findItem (bills, purchase, P.O., GRN...) */
  if (typeof W.findItem === 'function' && !W.findItem._v12w) {
    var f0 = W.findItem;
    W.findItem = function (v) {
      var r = f0.apply(this, arguments); if (r) return r;
      v = String(v || '').trim(); if (!v) return null;
      return (W.ITEMS || []).filter(function (i) { return i.active && oldHas(i, v); })[0] || null;
    };
    W.findItem._v12w = 1;
  }
  W.itemByOldBarcode = function (v) { v = String(v || '').trim(); return (W.ITEMS || []).filter(function (i) { return oldHas(i, v); })[0] || null; };

  /* ---------- menu ---------- */
  if (Array.isArray(W.MENU)) {
    ['stk', 'pur'].forEach(function (k) {
      var g = W.MENU.filter(function (x) { return x.k === k; })[0];
      if (!g || g.items.some(function (x) { return x[1] === 'bcchange'; })) return;
      var at = g.items.findIndex(function (x) { return x[1] === 'barcodes'; });
      if (at < 0 && k === 'pur') return;
      g.items.splice(at < 0 ? g.items.length : at + 1, 0, ['Barcode change (company changed it)', 'bcchange', '', 'barcode']);
    });
  }

  /* ---------- item master (Items / Products list): extra barcodes (no limit) ---------- */
  var _items = W.SCREENS.items;
  if (_items && !_items._v12y) {
    W.SCREENS.items = async function () {
      var r = await _items.apply(this, arguments);
      try { itemsAlt(); } catch (e) {}
      try { addForm(); } catch (e) {}
      return r;
    };
    W.SCREENS.items._v12y = true;
  }
  var css = D.createElement('style');
  css.textContent = '.bcx-row td{background:#f8fafc}.bcx{padding:8px 4px}.bcx .chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}' +
    '.bcx .chip{display:inline-flex;align-items:center;gap:6px;border:1px solid #cbd5e1;border-radius:14px;padding:3px 10px;background:#fff;font-family:monospace;font-size:13px}' +
    '.bcx .chip.main{border-color:#16a34a;background:#f0fdf4}.bcx .chip a{color:#b91c1c;cursor:pointer;font-family:sans-serif;font-weight:700}' +
    '.bcx textarea{width:320px;max-width:100%;min-height:34px;height:34px;font-family:monospace;resize:vertical}';
  D.head.appendChild(css);
  function itemsAlt() {
    var byId = {}; (W.ITEMS || []).forEach(function (i) { byId[i.id] = i; });
    [].forEach.call(D.querySelectorAll('#main a[onclick^="eBar("]'), function (a) {
      var m = /eBar\((\d+)/.exec(a.getAttribute('onclick') || ''); if (!m) return;
      var id = +m[1], it = byId[id], td = a.closest('td'), tr = a.closest('tr'), tb = a.closest('table');
      if (!td || td.querySelector('[data-alt]')) return;
      var n = it && it.old_barcodes ? it.old_barcodes.split(' ').filter(Boolean).length : 0;
      td.insertAdjacentHTML('beforeend', ' &middot; <a class="l" data-alt="' + id + '">' + (n ? 'Barcodes (+' + n + ')' : 'Add more barcodes') + '</a>');
      if (it && it.old_barcodes && tb && tr) {
        var hs = [].map.call(tb.querySelectorAll('tr:first-child th'), function (h) { return h.textContent.trim().toLowerCase(); }), k = hs.indexOf('barcode');
        var cell = k >= 0 ? tr.children[k] : null;
        var aq = it.alt_qty || {};
        if (cell) cell.insertAdjacentHTML('beforeend', '<div class="muted" style="font-size:11.5px">also: ' + it.old_barcodes.split(' ').filter(Boolean).map(function (c) {
          return esc(c) + (aq[c] ? ' <b style="color:#0e7490">(= ' + esc(aq[c]) + ')</b>' : ''); }).join(' ') + '</div>');
      }
    });
    [].forEach.call(D.querySelectorAll('#main [data-alt]'), function (a) {
      a.onclick = function () { panel(+a.getAttribute('data-alt'), a.closest('tr')); };
    });
  }
  /* the panel under the item's row: all its barcodes, scan more (Enter after each) or paste many, take one off */
  var OPEN = null;
  async function panel(id, tr) {
    if (OPEN && OPEN.id === id) { closePanel(); return; }
    closePanel();
    if (!tr) return;
    var row = D.createElement('tr'); row.className = 'bcx-row';
    row.innerHTML = '<td colspan="' + tr.children.length + '"><div class="bcx" id="bcx"><span class="muted">Loading...</span></div></td>';
    tr.parentNode.insertBefore(row, tr.nextSibling);
    OPEN = {id: id, row: row, changed: false};
    draw();
  }
  function closePanel() {
    if (!OPEN) return;
    var ch = OPEN.changed; OPEN.row.remove(); OPEN = null;
    if (ch) {                                             // the list shows the new barcodes
      var go = function () { W.go((W.CUR || ['items'])[0], (W.CUR || [])[1]); };
      if (typeof W.loadMasters === 'function') W.loadMasters().then(go, go); else go();
    }
  }
  async function draw(msg) {
    if (!OPEN) return;
    var box = $('bcx');
    box.innerHTML = '<div><b>Barcodes</b> &middot; <a class="l" id="bcxclose">Close</a></div><div id="bcxq"></div>';
    $('bcxclose').onclick = closePanel;
    return altBlock($('bcxq'), OPEN.id, msg, function () { if (OPEN) OPEN.changed = true; });
  }
  async function drawOld(msg) {            // the v13f panel (kept for reference; the v15r block above replaces it)
    if (!OPEN) return;
    var box = $('bcx'), d;
    try { d = await W.api('GET', '/api/items/' + OPEN.id + '/barcodes'); } catch (e) { box.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    if (!OPEN) return;
    var edit = can('barcode') || can('purchase');
    box.innerHTML = '<div><b>' + esc(d.item) + '</b> &middot; ' + (1 + d.old.length) + ' barcode' + (d.old.length ? 's' : '') + ' &middot; <a class="l" id="bcxclose">Close</a></div>' +
      '<div class="chips">' + (d.barcode ? '<span class="chip main" title="On the labels and the purchase">' + esc(d.barcode) + ' <small style="font-family:sans-serif">(main)</small></span>' : '<span class="muted">No main barcode yet (Set barcode)</span>') +
      d.old.map(function (o) { return '<span class="chip" title="' + esc((o.note || '') + (o.by ? ' - ' + o.by : '')) + '">' + esc(o.barcode) + (edit ? ' <a data-bxoff="' + esc(o.barcode) + '" title="Take off">&times;</a>' : '') + '</span>'; }).join('') + '</div>' +
      (edit ? '<div class="row" style="align-items:flex-end;gap:8px"><label>Scan barcode, Enter (as many as you want)<br><textarea id="bcxin" placeholder="Scan here. Or paste many: one per line / space / comma"></textarea></label>' +
        '<button type="button" id="bcxadd">Add</button></div>' : '') +
      '<div id="bcxm">' + (msg || '') + '</div>';
    $('bcxclose').onclick = closePanel;
    var inp = $('bcxin');
    if (inp) {
      inp.onkeydown = function (ev) { if (ev.key === 'Enter' && !ev.shiftKey) { ev.preventDefault(); add(); } if (ev.key === 'Escape') { ev.preventDefault(); closePanel(); } };
      $('bcxadd').onclick = add;
      inp.focus();
    }
    box.querySelectorAll('[data-bxoff]').forEach(function (x) {
      x.onclick = async function () {
        var c = x.getAttribute('data-bxoff');
        if (!W.confirm('Take off the barcode ' + c + '? Scanning it will not find ' + d.item + ' any more.')) return;
        try { await W.api('POST', '/api/items/' + d.id + '/barcode-old/remove', {barcode: c}); OPEN.changed = true; draw('<div class="msg k">' + esc(c) + ' taken off.</div>'); }
        catch (e) { $('bcxm').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }
      };
    });
  }
  async function add() {
    var inp = $('bcxin'); if (!inp || !OPEN) return;
    var v = inp.value.trim(); if (!v) return;
    inp.disabled = true;
    try {
      var r = await W.api('POST', '/api/items/' + OPEN.id + '/barcode-add-many', {barcodes: v});
      if (r.added.length) OPEN.changed = true;
      draw((r.added.length ? '<div class="msg k">Added: ' + r.added.map(esc).join(', ') + '</div>' : '') +
        (r.errors.length ? '<div class="msg e">' + r.errors.map(function (x) { return esc(x.barcode + ': ' + x.error); }).join('<br>') + '</div>' : ''));
    } catch (e) { inp.disabled = false; $('bcxm').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }
  }

  /* ---------- v15r: barcodes with qty (main = 1; each alternate barcode its own qty) ---------- */
  css.textContent += '.bq-t{border-collapse:collapse;margin:6px 0;font-size:14px;width:auto!important}.bq-t .bq-q,.bq-t .bq-nq{width:90px!important}.bq-t .bq-nb{width:230px!important}.bq-t th,.bq-t td{padding:4px 8px;border-bottom:1px solid #e2e8f0;text-align:left}' +
    '.bq-t .r{text-align:right}.bq-t input{padding:4px 6px}.bq-pend{display:inline-flex;gap:6px;align-items:center;border:1px solid #06b6d4;border-radius:14px;padding:2px 10px;margin:2px;background:#ecfeff;font-family:monospace}' +
    '.bq-pend a{color:#b91c1c;cursor:pointer;font-family:sans-serif;font-weight:700}';
  function qOk(v) { var q = +String(v || '').replace(/,/g, ''); return q > 0 && Math.round(q * 1000) === q * 1000 ? q : 0; }
  async function altBlock(host, id, msg, onChange) {
    var d; try { d = await W.api('GET', '/api/items/' + id + '/barcodes'); } catch (e) { host.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    var edit = can('barcode') || can('purchase');
    host.innerHTML = '<div class="muted">' + esc(d.item) + ': scan karne par <b>Qty per scan</b> jitni qty bill mein khud judti hai (carton = 6, dabba = 12).</div>' +
      '<table class="bq-t"><tr><th>Barcode</th><th class="r">Qty per scan</th><th></th></tr>' +
      '<tr><td><b>' + (d.barcode ? esc(d.barcode) : '<span class="muted">no main barcode</span>') + '</b> <small class="muted">main</small></td><td class="r">1</td><td></td></tr>' +
      d.old.map(function (o) {
        return '<tr><td>' + esc(o.barcode) + '</td><td class="r">' + (edit ? '<input class="bq-q" data-c="' + esc(o.barcode) + '" value="' + esc(o.qty) + '" inputmode="decimal" style="width:80px;text-align:right">' : esc(o.qty)) +
          '</td><td>' + (edit ? '<a class="l" data-bqoff="' + esc(o.barcode) + '" style="color:#b91c1c">Take off</a>' : '') + '</td></tr>';
      }).join('') +
      (edit ? '<tr><td><input class="bq-nb" placeholder="Alternate barcode scan karein" style="width:220px" autocomplete="off"></td>' +
        '<td class="r"><input class="bq-nq" placeholder="e.g. 6" inputmode="decimal" style="width:80px;text-align:right"></td><td><button type="button" class="bq-add">Add</button></td></tr>' : '') +
      '</table><div class="bq-m">' + (msg || '') + '</div>';
    var m = host.querySelector('.bq-m');
    var bad = function (t) { m.innerHTML = '<div class="msg e">' + esc(t) + '</div>'; };
    var redo = function (t) { if (onChange) onChange(); altBlock(host, id, t ? '<div class="msg k">' + esc(t) + '</div>' : '', onChange); };
    host.querySelectorAll('.bq-q').forEach(function (inp) {
      var save = async function () {
        var q = qOk(inp.value), c = inp.getAttribute('data-c');
        if (!q) return bad('Qty sahi likhein (0 se zyada), jaise 6 ya 12');
        try { await W.api('POST', '/api/items/' + id + '/barcode-qty', {barcode: c, qty: q}); redo(c + ': ab 1 scan = ' + q); } catch (e) { bad(e.message); }
      };
      inp.onchange = save;
      inp.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); inp.onchange = null; save(); } };
    });
    host.querySelectorAll('[data-bqoff]').forEach(function (a) {
      a.onclick = async function () {
        var c = a.getAttribute('data-bqoff');
        if (!W.confirm('Barcode ' + c + ' hata dein? Scan karne par ' + d.item + ' nahi milega.')) return;
        try { await W.api('POST', '/api/items/' + id + '/barcode-old/remove', {barcode: c}); redo(c + ' hata diya.'); } catch (e) { bad(e.message); }
      };
    });
    var nb = host.querySelector('.bq-nb'), nq = host.querySelector('.bq-nq'), ab = host.querySelector('.bq-add');
    if (!nb) return;
    var add = async function () {
      var c = nb.value.trim(); if (!c) { nb.focus(); return bad('Alternate barcode scan karein'); }
      var q = nq.value.trim() === '' ? 1 : qOk(nq.value);
      if (!q) { nq.focus(); return bad('Qty sahi likhein (0 se zyada), jaise 6 ya 12'); }
      ab.disabled = true;
      try {
        var r = await W.api('POST', '/api/items/' + id + '/barcode-add-many', {barcodes: c, qty: q});
        if (r.errors.length && !r.added.length) { ab.disabled = false; return bad(r.errors.map(function (x) { return x.barcode + ': ' + x.error; }).join(' | ')); }
        redo('Add ho gaya: ' + r.added.join(', ') + ' (1 scan = ' + q + ')' + (r.errors.length ? '. Nahi hua: ' + r.errors.map(function (x) { return x.barcode + ' (' + x.error + ')'; }).join(', ') : ''));
      } catch (e) { ab.disabled = false; bad(e.message); }
    };
    nb.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); if (nb.value.trim()) nq.focus(); } };
    nq.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); add(); } };
    ab.onclick = add;
  }
  W.bqBlock = altBlock;

  /* Edit item (the Edit row of the Items list): the same barcodes + qty block under it */
  D.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('#main [data-ied]'); if (!a) return;
    var id = +a.getAttribute('data-ied'), n = 0;
    var t = setInterval(function () {
      var row = $('iedrow');
      if (row && +row.dataset.id === id) {
        clearInterval(t);
        if (row.querySelector('.bq-edit')) return;
        var box = row.querySelector('td > div') || row.querySelector('td');
        box.insertAdjacentHTML('beforeend', '<div class="bq-edit" style="margin-top:10px;border-top:1px dashed #cbd5e1;padding-top:8px"><b>Alternate barcodes aur qty</b><div class="bq-host"></div></div>');
        altBlock(box.querySelector('.bq-host'), id, '', function () { if (typeof W.loadMasters === 'function') W.loadMasters().catch(function () {}); });
      } else if (++n > 40) clearInterval(t);
    }, 100);
  });

  /* Add item: alternate barcodes with qty, saved together with the new item */
  var PEND = [];
  function addForm() {
    var ab = $('iab'); if (!ab || $('iqalt')) return;
    var card = ab.closest('.card') || ab.parentNode;
    PEND = [];
    card.insertAdjacentHTML('beforeend', '<div id="iqalt" style="margin-top:8px"><b>Alternate barcodes</b> <span class="muted">(carton / dabba ka barcode aur us ki qty - item ke saath save hoga)</span>' +
      '<div class="row" style="align-items:flex-end;gap:8px;margin-top:4px"><label>Alternate barcode<input id="iqb" autocomplete="off" style="width:180px" placeholder="scan"></label>' +
      '<label>Qty per scan<input id="iqq" inputmode="decimal" style="width:80px" placeholder="e.g. 6"></label><button type="button" class="sec2" id="iqadd">+ Add</button></div>' +
      '<div id="iqlist"></div><div id="iqm"></div></div>');
    var list = function () {
      $('iqlist').innerHTML = PEND.map(function (p, k) { return '<span class="bq-pend">' + esc(p.barcode) + ' = ' + esc(p.qty) + ' <a data-iqx="' + k + '" title="Remove">&times;</a></span>'; }).join('');
      $('iqlist').querySelectorAll('[data-iqx]').forEach(function (x) { x.onclick = function () { PEND.splice(+x.getAttribute('data-iqx'), 1); list(); }; });
    };
    var push = function () {
      var c = $('iqb').value.trim(), q = $('iqq').value.trim() === '' ? 1 : qOk($('iqq').value);
      if (!c) { $('iqb').focus(); return; }
      if (!q) { $('iqm').innerHTML = '<div class="msg e">Qty sahi likhein (0 se zyada), jaise 6 ya 12</div>'; $('iqq').focus(); return; }
      if (PEND.some(function (p) { return p.barcode === c; })) { $('iqm').innerHTML = '<div class="msg e">' + esc(c) + ' pehle se list mein hai</div>'; return; }
      PEND.push({barcode: c, qty: q}); $('iqb').value = ''; $('iqq').value = ''; $('iqm').innerHTML = ''; list(); $('iqb').focus();
    };
    $('iqb').onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); if ($('iqb').value.trim()) $('iqq').focus(); } };
    $('iqq').onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); push(); } };
    $('iqadd').onclick = push;
  }
  if (typeof W.api === 'function' && !W.api._v15r) {
    var api0 = W.api;
    W.api = function (m, u, b) {
      var mine = m === 'POST' && u === '/api/items' && b && typeof b === 'object' && PEND.length && $('iqalt');
      if (mine) b.alt_barcodes = PEND.slice();
      var p = api0.apply(this, arguments);
      if (mine && p && p.then) p.then(function (r) {
        if (!r || !r.id) return;
        PEND = [];
        var t = (r.alt_added || []).length ? 'Alternate barcodes bhi save: ' + r.alt_added.join(', ') : '';
        if ((r.alt_errors || []).length) t += ' Nahi hue: ' + r.alt_errors.map(function (x) { return x.barcode + ' (' + x.error + ')'; }).join(', ');
        setTimeout(function () { var mm = $('iqm') || $('im'); if (mm && t) mm.innerHTML = '<div class="msg k">' + esc(t) + '</div>'; }, 600);
      }, function () {});
      return p;
    };
    W.api._v15r = true;
  }

  var CUR = null;
  W.SCREENS.bcchange = async function (arg) {
    var m = $('main');
    if (typeof W.loadMasters === 'function' && !(W.ITEMS || []).length) { try { await W.loadMasters(); } catch (e) {} }
    if (typeof W.itemDL === 'function') { try { W.itemDL(); } catch (e) {} }
    m.innerHTML = '<h2>Barcode change</h2><div class="card"><p class="muted" style="margin-top:0">When the company prints a new barcode on a product: find the item ' +
      '(scan the old barcode or type its name), scan the new barcode and save. The new barcode goes on the labels and the purchase. ' +
      'The old barcode keeps working at the counter, on bills, purchase, P.O. and stock count while old stock is on the shelf. Take it off when the old stock is finished.</p>' +
      '<div class="row" style="align-items:flex-end"><label style="flex:1;min-width:260px">Item: scan the old barcode or type the item name' +
      '<input id="bcq" list="itemdl" autocomplete="off" placeholder="Scan or type, then Enter"></label><button type="button" id="bcfind">Find</button></div><div id="bcm"></div></div>' +
      '<div id="bcbox"></div>';
    $('bcq').onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); find(); } };
    $('bcq').onchange = function () { if (this.value.trim()) find(); };
    $('bcfind').onclick = find;
    if (/^\d+$/.test(String(arg || ''))) show(+arg); else setTimeout(function () { var q = $('bcq'); if (q) q.focus(); }, 50);
  };
  async function find() {
    var v = $('bcq').value.trim(); if (!v) return;
    var it = typeof W.findItem === 'function' ? W.findItem(v) : null;
    if (it) return show(it.id);
    try { var d = await W.api('GET', '/api/items/by-code?code=' + encodeURIComponent(v)); return show(d.id); }
    catch (e) { say($('bcm'), 'No single item found for "' + v + '". Type more of the name and pick it from the list, or scan its barcode.'); }
  }
  async function show(id, done) {
    var d; try { d = await W.api('GET', '/api/items/' + id + '/barcodes'); } catch (e) { return say($('bcm'), e.message); }
    CUR = d; $('bcm').innerHTML = '';
    var h = '<div class="card">' + (done ? '<div class="msg k">' + esc(done) + ' <a class="l" onclick="go(\'barcodes\')">Print new labels</a></div>' : '') +
      '<h3 style="margin-top:0">' + esc(d.item) + '</h3>' +
      '<p>Barcode now: <b style="font-size:18px">' + esc(d.barcode || '(none)') + '</b></p>' +
      (d.old.length ? '<p class="muted" style="margin-bottom:4px">Other barcodes that also find this item (extra / old barcodes):</p><table><tr><th>Barcode</th><th>Since</th><th>By</th><th>Note</th><th></th></tr>' +
        d.old.map(function (o) {
          return '<tr><td><b>' + esc(o.barcode) + '</b></td><td>' + esc(dmy(o.since)) + '</td><td>' + esc(o.by) + '</td><td>' + esc(o.note) + '</td><td>' +
            (can('barcode') ? '<a class="l" data-off="' + esc(o.barcode) + '">Take off</a>' : '') + '</td></tr>';
        }).join('') + '</table>' : '') +
      (can('barcode') ? '<div class="row" style="align-items:flex-end;margin-top:10px"><label>New barcode<input id="bcnew" autocomplete="off" placeholder="Scan the new barcode"></label>' +
        '<label style="flex:1;min-width:200px">Note<input id="bcnote" maxlength="200" placeholder="e.g. new pack from the company"></label></div>' +
        '<label class="ck" style="display:flex;gap:6px;align-items:center;margin:8px 0"><input type="checkbox" id="bckeep" checked> Old barcode keeps working (old stock still on the shelf)</label>' +
        '<div class="row"><button type="button" id="bcsave">Save new barcode</button><button type="button" class="sec2" id="bcadd">Add as extra barcode (both work)</button></div>' +
        '<p class="muted" style="margin:6px 0 0">Save new barcode = the new one goes on the labels. Add as extra barcode = the item keeps its barcode, and this one finds it too (add as many as you need; several can be pasted at once).</p><div id="bcm2"></div>' : '') + '</div>';
    if (d.log.length) h += '<div class="card"><h3 style="margin-top:0">Barcode history</h3><table><tr><th>When</th><th>Old</th><th>New</th><th>Old kept</th><th>By</th><th>Note</th></tr>' +
      d.log.map(function (l) {
        return '<tr><td>' + esc(dmy(l.at)) + '</td><td>' + esc(l.old || '-') + '</td><td>' + esc(l.new || '-') + '</td><td>' + (l.new ? (l.kept ? 'Yes' : 'No') : '') + '</td><td>' + esc(l.by) + '</td><td>' + esc(l.note) + '</td></tr>';
      }).join('') + '</table></div>';
    $('bcbox').innerHTML = h;
    var nb = $('bcnew');
    if (nb) {
      nb.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); $('bcsave').focus(); } };
      nb.focus();
      $('bcsave').onclick = async function () {
        var v = nb.value.trim(); if (!v) return say($('bcm2'), 'Scan or type the new barcode');
        this.disabled = true;
        try {
          await W.api('POST', '/api/items/' + d.id + '/barcode-change', {barcode: v, keep_old: $('bckeep').checked, note: $('bcnote').value});
          if (typeof W.loadMasters === 'function') W.loadMasters().catch(function () {});
          show(d.id, 'Saved. New barcode ' + v + (d.barcode && $('bckeep').checked ? '; the old barcode ' + d.barcode + ' still works.' : '.'));
        } catch (e) { this.disabled = false; say($('bcm2'), e.message); }
      };
    }
    if ($('bcadd')) $('bcadd').onclick = async function () {
      var v = nb.value.trim(); if (!v) return say($('bcm2'), 'Scan or type the extra barcode');
      this.disabled = true;
      try {
        var r = await W.api('POST', '/api/items/' + d.id + '/barcode-add-many', {barcodes: v, note: $('bcnote').value});
        if (typeof W.loadMasters === 'function') W.loadMasters().catch(function () {});
        if (!r.added.length) { this.disabled = false; return say($('bcm2'), r.errors.map(function (x) { return x.barcode + ': ' + x.error; }).join(' | ')); }
        show(d.id, 'Saved. ' + r.added.join(', ') + (r.added.length > 1 ? ' are now extra barcodes' : ' is now an extra barcode') + ' of this item; ' + (d.barcode || 'its barcode') + ' still works.' +
          (r.errors.length ? ' Not added: ' + r.errors.map(function (x) { return x.barcode + ' (' + x.error + ')'; }).join(', ') : ''));
      } catch (e) { this.disabled = false; say($('bcm2'), e.message); }
    };
    $('bcbox').querySelectorAll('[data-off]').forEach(function (a) {
      a.onclick = async function () {
        var c = a.getAttribute('data-off');
        if (!confirm('Take off the barcode ' + c + '? After this, scanning it will not find ' + d.item + '.')) return;
        try { await W.api('POST', '/api/items/' + d.id + '/barcode-old/remove', {barcode: c}); if (typeof W.loadMasters === 'function') W.loadMasters().catch(function () {});
          show(d.id, 'Barcode ' + c + ' taken off.'); }
        catch (e) { say($('bcm'), e.message); }
      };
    });
  }
})();
