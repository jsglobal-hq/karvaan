/* v14l: Stock TP analysis - stock on hand of every item with its purchase price (average cost of the stock), trade price (TP), retail and
   wholesale prices; stock value, TP value, sale values, expected profit and margin. Barcode scan / search, Excel out, prices from Excel in.
   Worked out by the server on every load, so it follows each sale, purchase and price change.  Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  var W = window, D = document;
  function $(i) { return D.getElementById(i); }
  function E(s) { return W.esc(s == null ? '' : String(s)); }
  function fm(n) { return n == null || n === '' ? '-' : W.fm(n); }
  function pc(n) { return n == null ? '' : ' <span class="muted">(' + n + '%)</span>'; }
  var S = { R: null, show: 300, t: null, bc: '', dirty: false };
  var CSS = '#stp .row2{display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end}#stp .row2 label{flex:1;min-width:120px}' +
    '#stp .big{font-size:19px;padding:8px;width:100%;box-sizing:border-box}#stp .tiles{display:flex;flex-wrap:wrap;gap:8px}' +
    '#stp .tile{flex:1;min-width:140px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:8px 10px}#stp .tile b{display:block;font-size:18px}' +
    '#stp .tile span{font-size:12px;color:#64748b}#stp table{width:100%;font-size:13px;border-collapse:collapse}#stp td,#stp th{padding:4px 6px;white-space:nowrap}' +
    '#stp td.n{white-space:normal;min-width:180px}#stp .r{text-align:right}#stp table input{width:76px;text-align:right}#stp .neg{color:#b91c1c}' +
    '#stp tr.hl{background:#fef9c3}#stp .bill{font-size:11px;color:#92400e}#stp .warn{color:#b45309}#stp input.lo{background:#fee2e2;border-color:#ef4444}';

  function guide() {
    var open = true; try { open = localStorage.getItem('stp_guide') !== '0'; } catch (x) {}
    var li = function (t) { return '<li style="margin:3px 0">' + t + '</li>'; };
    return '<details' + (open ? ' open' : '') + ' style="margin:4px 0 10px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:8px 10px" ' +
      'ontoggle="try{localStorage.setItem(\'stp_guide\',this.open?\'1\':\'0\')}catch(x){}"><summary style="cursor:pointer;font-weight:bold">Guide: what this report shows</summary>' +
      '<ol style="margin:8px 0 0 18px;padding:0">' +
      li('<b>Stock qty</b>: the real stock in the ERP (opening + purchases - sales; it changes with every entry).') +
      li('<b>Purchase</b>: the average cost of this stock (from opening stock and purchase bills). <b>Stock value</b> = this cost x qty (the value in the books).') +
      li('<b>TP</b>: the item\'s trade price. For an item with no TP entered, the rate of the last purchase bill shows (with "bill" written below).') +
      li('<b>Profit</b> = sale value - stock value. Margin % = profit / sale value. Retail and wholesale separately.') +
      li('Scan a barcode (or type the number and press Enter) to see only that item. You can also search by name.') +
      li('<b>Excel</b>: downloads the full report. The owner / manager can change TP, retail and wholesale prices in Excel and load them back in "Prices from Excel" (Check first).') +
      '</ol></details>';
  }

  async function load(keep) {
    clearTimeout(S.t);
    if (!$('stp')) return;
    var u = '/api/stocktp?godown_id=' + encodeURIComponent($('stg').value) + ($('sta').checked ? '&all=1' : '') +
      (S.bc ? '&barcode=' + encodeURIComponent(S.bc) : '') + ($('stq').value.trim() ? '&q=' + encodeURIComponent($('stq').value.trim()) : '');
    try {
      var R = await W.api('GET', u, null, null, null, 1);
      if (S.bc && !R.rows.length && !$('sta').checked) R = await W.api('GET', u + '&all=1', null, null, null, 1);
      S.R = R; if (!keep) S.show = 300;
      tiles();
      var ae = D.activeElement;
      if (ae && $('stt').contains(ae) && ae.tagName === 'INPUT') S.dirty = true; else table();
      $('stat').textContent = 'Update: ' + R.at.replace('T', ' ').slice(11, 16) + ' (updates itself every minute)';
    } catch (e) { if (!e.stale) W.msg($('stm'), e.message); }
    S.t = setTimeout(function () { load(true); }, 60000);
  }
  function tiles() {
    var T = S.R.totals;
    var t = function (a, b, c, neg) { return '<div class="tile"><span>' + a + '</span><b' + (neg ? ' class="neg"' : '') + '>' + b + '</b>' + (c || '') + '</div>'; };
    $('sttot').innerHTML = '<div class="tiles">' + t('Items', T.items, '<span>qty ' + fm(T.qty) + '</span>') +
      t('Stock value (purchase)', 'Rs ' + fm(T.stock_value)) + t('TP value', 'Rs ' + fm(T.tp_value)) +
      t('Retail sale value', 'Rs ' + fm(T.retail_value)) + t('Retail profit', 'Rs ' + fm(T.retail_profit), pc(T.retail_margin), T.retail_profit < 0) +
      t('Wholesale sale value', 'Rs ' + fm(T.wholesale_value)) + t('Wholesale profit', 'Rs ' + fm(T.wholesale_profit), pc(T.wholesale_margin), T.wholesale_profit < 0) + '</div>' +
      '<p class="warn" style="margin:6px 0 0">' + [T.no_tp ? T.no_tp + ' items have no TP' : '', T.tp_bill ? T.tp_bill + ' with TP from the purchase bill' : '',
        T.no_retail ? T.no_retail + ' have no retail price' : '', T.no_wholesale ? T.no_wholesale + ' have no wholesale price' : '',
        T.negative ? '<span class="neg">' + T.negative + ' items with stock below zero</span>' : ''].filter(Boolean).join(' &middot; ') + '</p>' +
      (S.bc ? '<p>Barcode <b>' + E(S.bc) + '</b> item is shown. <a class="l" id="stclr">Show all items</a></p>' : '');
    if ($('stclr')) $('stclr').onclick = function () { S.bc = ''; $('stbc').value = ''; load(); };
  }
  function table() {
    var R = S.R; if (!R) return;
    S.dirty = false;
    var own = R.can_edit, rows = R.rows.slice(0, S.show);
    var inp = function (k, x, v) {
      var lo = k !== 'tp' && v && x.purchase && +v < +x.purchase;
      return '<input data-k="' + k + '" data-i="' + x.item_id + '" value="' + (v == null ? '' : E(v)) + '" inputmode="decimal"' + (lo ? ' class="lo" title="Below the purchase price"' : '') + '>';
    };
    var cell = function (k, x) {
      var v = x[k];
      if (k !== 'tp' && x.by_full) return fm(v) + '<br><span class="bill">atta rate</span>';
      if (own) return inp(k, x, k === 'tp' && x.tp_src === 'bill' ? '' : v) + (k === 'tp' && x.tp_src === 'bill' ? '<br><span class="bill">bill ' + fm(v) + '</span>' : '');
      return fm(v) + (k === 'tp' && x.tp_src === 'bill' ? '<br><span class="bill">bill</span>' : '');
    };
    var money = function (v) { return '<td class="r' + (v < 0 ? ' neg' : '') + '">' + fm(v) + '</td>'; };
    $('stt').innerHTML = '<table><tr><th>Item</th><th>Barcode</th><th class="r">Stock qty</th><th class="r">Purchase</th><th class="r">TP</th><th class="r">Retail</th>' +
      '<th class="r">Wholesale</th><th class="r">Stock value</th><th class="r">TP value</th><th class="r">Retail value</th><th class="r">Retail profit</th>' +
      '<th class="r">Wholesale value</th><th class="r">Wholesale profit</th></tr>' +
      rows.map(function (x) {
        return '<tr' + (S.bc && x.barcode === S.bc ? ' class="hl"' : '') + '><td class="n">' + E(x.item) + ' <span class="muted">' + E(x.unit) + '</span></td><td class="muted">' + E(x.barcode) + '</td>' +
          '<td class="r' + (+x.qty < 0 ? ' neg' : '') + '"><b>' + fm(x.qty) + '</b></td><td class="r">' + fm(x.purchase) + '</td>' +
          '<td class="r">' + cell('tp', x) + '</td><td class="r">' + cell('retail', x) + '</td><td class="r">' + cell('wholesale', x) + '</td>' +
          money(x.stock_value) + money(x.tp_value) + money(x.retail_value) +
          '<td class="r' + (x.retail_profit < 0 ? ' neg' : '') + '">' + fm(x.retail_profit) + pc(x.retail_margin) + '</td>' + money(x.wholesale_value) +
          '<td class="r' + (x.wholesale_profit < 0 ? ' neg' : '') + '">' + fm(x.wholesale_profit) + pc(x.wholesale_margin) + '</td></tr>';
      }).join('') + '</table>' +
      (!R.rows.length ? '<p class="muted">No item found.' + (R.all ? '' : ' If nothing is in stock right now, tick "Items without stock too".') + '</p>' : '') +
      (R.rows.length > S.show ? '<p><button id="stmore" class="sec2">Show more (' + (R.rows.length - S.show) + ' left)</button> <span class="muted">The full list is in Excel.</span></p>' : '');
    if ($('stmore')) $('stmore').onclick = function () { S.show += 300; table(); };
    $('stt').querySelectorAll('input[data-k]').forEach(function (i) {
      var k = i.getAttribute('data-k');
      i.onfocus = function () { i.select(); };
      i.onkeydown = function (e) {
        if (e.key !== 'Enter') return; e.preventDefault();
        var all = [].slice.call($('stt').querySelectorAll('input[data-k="' + k + '"]')), n = all[all.indexOf(i) + 1];
        if (n) n.focus(); else i.blur();
      };
      i.onchange = async function () {
        try {
          var r = await W.api('POST', '/api/stocktp/price', { item_id: +i.getAttribute('data-i'), kind: k, value: i.value });
          W.msg($('stm'), ({ tp: 'TP', retail: 'Retail price', wholesale: 'Wholesale price' })[k] + ' save: Rs ' + fm(r.value) + (k === 'tp' ? '' : ' (applied on the POS too)'), true);
          clearTimeout(S.t); S.t = setTimeout(function () { load(true); }, 1200);
        } catch (e) { W.msg($('stm'), e.message); }
      };
    });
  }
  async function importIt(dry) {
    var f = $('stf').files[0], m = $('stxm');
    if (!f) { W.msg(m, 'Choose the Excel file first'); return; }
    m.innerHTML = '<p class="muted">Working...</p>';
    try {
      var buf = await f.arrayBuffer();
      var r = await W.api('POST', '/api/stocktp/import' + (dry ? '?dry=1' : ''), null, buf, f.name);
      var li = function (a, more) { return a.map(E).join('<br>') + (more ? '<br>... and ' + more : ''); };
      m.innerHTML = '<div class="msg ' + (r.ok ? 'k' : 'e') + '">' + (dry ? '<b>Check (nothing is saved yet):</b> ' : r.ok ? '<b>Prices save ho gayin.</b> ' : '') +
        r.items + ' items found (by ERP ID ' + r.found_by_id + ', by barcode ' + r.found_by_barcode + ', by name ' + r.found_by_name + '). ' +
        'Badlengi: TP ' + r.tp + ', retail ' + r.retail + ', wholesale ' + r.wholesale + '. No new item will be made.' +
        (r.unmatched ? '<br><b>' + r.unmatched + ' lines have an item that is not in the ERP</b> (they will be skipped).' : '') +
        (r.ambiguous ? '<br>' + r.ambiguous + ' lines have a barcode / name that matches more than one item (they will be skipped).' : '') +
        (r.twice ? '<br>' + r.twice + ' items are in the sheet twice (the price of the last line is used).' : '') +
        (r.atta_skipped ? '<br>' + r.atta_skipped + ' flour items get their sale price from the full rate (skipped).' : '') +
        (r.purchase_ignored ? '<br>The purchase price column was skipped: the purchase price comes from the stock\'s cost (opening / purchase bill).' : '') +
        (r.errors.length ? '<br><b>Mistakes (fix the Excel first, nothing will be saved):</b><br>' + li(r.errors, r.more_errors) : '') + '</div>' +
        (r.samples.length ? '<details><summary>Examples of the changes</summary>' + li(r.samples) + '</details>' : '') +
        (r.unmatched_list.length ? '<details><summary>Items not found</summary>' + li(r.unmatched_list, r.unmatched - r.unmatched_list.length) + '</details>' : '') +
        (r.ambiguous_list.length ? '<details><summary>Matching more than one item</summary>' + li(r.ambiguous_list) + '</details>' : '') +
        (r.warnings.length ? '<div class="msg e"><b>Sale price below TP:</b><br>' + li(r.warnings, r.more_warnings) + '</div>' : '');
      $('stxb').disabled = !(dry && r.ok && (r.tp + r.retail + r.wholesale) > 0);
      if (!dry && r.ok) { $('stf').value = ''; load(true); }
    } catch (e) { W.msg(m, e.message); $('stxb').disabled = true; }
  }

  W.SCREENS = W.SCREENS || {};
  W.SCREENS.stocktp = async function () {
    var gs = []; try { gs = await W.api('GET', '/api/godowns'); } catch (e) {}
    $('main').innerHTML = '<style>' + CSS + '</style><div id="stp"><h2>Stock TP analysis</h2><div class="card">' + guide() +
      '<div class="row2"><label style="flex:2;min-width:220px">Barcode (scan or type + Enter)<input id="stbc" class="big" placeholder="Scan" autocomplete="off"></label>' +
      '<label style="flex:2;min-width:200px">Find by name<input id="stq" class="big" placeholder="e.g. masala" autocomplete="off"></label></div>' +
      '<div class="row2" style="margin-top:6px"><label>Godown<select id="stg"><option value="">All godowns</option>' +
      gs.map(function (g) { return '<option value="' + g.id + '">' + E(g.name) + '</option>'; }).join('') + '</select></label>' +
      '<label class="chk"><input type="checkbox" id="sta"> Items with no stock too</label>' +
      '<button id="str" class="sec2">Refresh</button><a class="l" id="stx">Excel download</a></div><p class="muted" id="stat"></p><div id="stm"></div></div>' +
      '<div class="card"><div id="sttot"></div></div>' +
      '<div class="card" id="stown" style="display:none"><details><summary style="cursor:pointer;font-weight:bold">Load prices from Excel (TP, retail, wholesale)</summary>' +
      '<p class="muted">The Excel needs Barcode or Item name, and Trade price (TP) / Retail price (or Sale price) / Wholesale price. Items are matched by ERP ID, barcode or full name; ' +
      'a new item is never made, and no item is made twice. Empty box = no change. First Check, then Save.</p>' +
      '<div class="row2"><label>File<input id="stf" type="file" accept=".xlsx,.csv"></label><button id="stxc" class="sec2">Check</button><button id="stxb" disabled>Save prices</button></div>' +
      '<div id="stxm"></div></details></div>' +
      '<div class="card"><div id="stt" style="overflow-x:auto"></div></div></div>';
    $('stbc').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); S.bc = $('stbc').value.trim(); $('stq').value = ''; load(); $('stbc').select(); } };
    var tm = null; $('stq').oninput = function () { clearTimeout(tm); tm = setTimeout(function () { S.bc = ''; $('stbc').value = ''; load(); }, 350); };
    $('stg').onchange = $('sta').onchange = function () { load(); };
    $('str').onclick = function () { load(); };
    $('stx').onclick = function () {
      W.open('/api/stocktp/report.xlsx?godown_id=' + encodeURIComponent($('stg').value) + ($('sta').checked ? '&all=1' : '') +
        (S.bc ? '&barcode=' + encodeURIComponent(S.bc) : '') + ($('stq').value.trim() ? '&q=' + encodeURIComponent($('stq').value.trim()) : ''), '_blank');
    };
    $('stxc').onclick = function () { importIt(true); }; $('stxb').onclick = function () { importIt(false); }; $('stf').onchange = function () { $('stxb').disabled = true; };
    $('stt').addEventListener('focusout', function () { setTimeout(function () { if (S.dirty && !$('stt').contains(D.activeElement)) table(); }, 300); });
    S.bc = ''; await load();
    if (S.R && S.R.can_edit) $('stown').style.display = '';
    $('stbc').focus();
  };
  var _go = W.go;
  if (_go && !_go._v14l) { W.go = function (s) { if (s !== 'stocktp') clearTimeout(S.t); return _go.apply(this, arguments); }; W.go._v14l = true; }
  function menu() {
    if (!Array.isArray(W.MENU)) return false;
    var g = W.MENU.filter(function (x) { return x.k === 'stk'; })[0] || W.MENU.filter(function (x) { return x.k === 'tool'; })[0];
    if (g && !g.items.some(function (x) { return x[1] === 'stocktp'; })) g.items.push(['Stock TP analysis', 'stocktp', '', 'stock']);
    return true;
  }
  if (!menu()) { var n = 0, t = setInterval(function () { if (menu() || ++n > 50) clearInterval(t); }, 100); }

  /* ---------- v14n: Items screen - "Edit" on every item (name, brand, company, unit, category, weight, packing, reorder) ---------- */
  var UNITS = ['bag', 'kg', 'piece', 'carton', 'tin', 'packet'], CATS = ['Goods', 'Bardana', 'Material'], COS = null;
  function itemById(id) { return (W.ITEMS || []).filter(function (i) { return i.id === id; })[0]; }
  function opt(list, v) { return list.map(function (x) { var k = Array.isArray(x) ? x[0] : x, t = Array.isArray(x) ? x[1] : x; return '<option value="' + E(k) + '"' + (String(k) === String(v) ? ' selected' : '') + '>' + E(t) + '</option>'; }).join(''); }
  function addEditLinks() {
    if (!W.can || !W.can('master')) return;
    [].forEach.call(D.querySelectorAll('#main a[onclick^="ePrice("]'), function (a) {
      var m = /ePrice\((\d+)/.exec(a.getAttribute('onclick') || ''), td = a.closest('td'); if (!m || !td || td.querySelector('[data-ied]')) return;
      a.insertAdjacentHTML('beforebegin', '<a class="l" data-ied="' + m[1] + '" style="font-weight:600">Edit</a> &middot; ');
    });
    var add = $('iab');                                             // Add item: a piece with no weight unless told (no more "50 kg (piece)")
    if (add && !add.dataset.v14n && $('iu') && $('iw')) {
      add.dataset.v14n = '1';
      if ($('iu').value === 'bag' && String($('iw').value) === '50') { $('iu').value = 'piece'; $('iw').value = '0'; }
      $('iu').addEventListener('change', function () { if ($('iu').value !== 'bag' && $('iu').value !== 'kg' && +$('iw').value >= 25) $('iw').value = '0'; });
    }
  }
  async function editPanel(id, tr) {
    var old = $('iedrow'); if (old) { var was = +old.dataset.id; old.remove(); if (was === id) return; }
    var it = itemById(id); if (!it || !tr) return;
    if (!COS) { try { var c = await W.api('GET', '/api/companies', null, null, null, 1); COS = (c.companies || []).filter(function (x) { return x.active || x.id === it.company_id; }); } catch (e) { COS = []; } }
    var row = D.createElement('tr'); row.id = 'iedrow'; row.dataset.id = id;
    var f = function (lab, html, w) { return '<label style="min-width:' + (w || 110) + 'px">' + lab + html + '</label>'; };
    row.innerHTML = '<td colspan="' + tr.children.length + '" style="background:#f8fafc"><div style="padding:8px 4px"><b>Edit: ' + E(it.label) + '</b>' +
      '<div class="row" style="flex-wrap:wrap;gap:8px;margin-top:6px">' +
      f('Name', '<input id="ied_n" value="' + E(it.name) + '" style="min-width:260px">', 260) + f('Brand', '<input id="ied_b" value="' + E(it.brand || '') + '">') +
      f('Company', '<select id="ied_c"><option value="0">No company</option>' + opt(COS.map(function (c) { return [c.id, c.name]; }), it.company_id || 0) + '</select>', 150) +
      f('Unit', '<select id="ied_u">' + opt(UNITS.concat(UNITS.indexOf(it.unit) < 0 ? [it.unit] : []), it.unit) + '</select>', 90) +
      f('Category', '<select id="ied_k">' + opt(CATS, it.category || 'Goods') + '</select>', 100) +
      f('Weight per unit, kg', '<input id="ied_w" type="number" min="0" step="any" value="' + E(it.weight_kg || 0) + '" style="width:90px">', 120) +
      f('Packing', '<input id="ied_p" value="' + E(it.packing || '') + '" style="width:100px" placeholder="450 GM">', 100) +
      f('Reorder at', '<input id="ied_r" type="number" min="0" step="any" value="' + E(it.reorder_level || 0) + '" style="width:80px">', 80) +
      '<button id="ied_s">Save</button><button id="ied_x" class="sec2">Cancel</button></div>' +
      '<p class="muted" style="margin:4px 0 0">Keep the weight of a piece / packet / carton at 0 as a rule (weight only for a bag, kg or tin). Once an item has stock or a bill, its unit and weight cannot change.</p>' +
      '<div id="ied_m"></div></div></td>';
    tr.parentNode.insertBefore(row, tr.nextSibling);
    $('ied_n').focus();
    $('ied_x').onclick = function () { row.remove(); };
    $('ied_s').onclick = async function () {
      var b = this; b.disabled = true;
      try {
        var r = await W.api('POST', '/api/items/' + id + '/edit', { name: $('ied_n').value, brand: $('ied_b').value, company_id: $('ied_c').value, unit: $('ied_u').value,
          category: $('ied_k').value, weight_kg: $('ied_w').value, packing: $('ied_p').value, reorder_level: $('ied_r').value });
        ['name', 'brand', 'unit', 'weight_kg', 'category', 'packing', 'company_id', 'label'].forEach(function (k) { it[k] = r[k]; });
        it.reorder_level = r.reorder_level;
        var first = tr.children[0]; if (first) first.textContent = r.label;
        row.remove();
        tr.style.background = '#dcfce7'; setTimeout(function () { tr.style.background = ''; }, 2500);
      } catch (e) { b.disabled = false; W.msg($('ied_m'), e.message); }
    };
    [].forEach.call(row.querySelectorAll('input'), function (i) { i.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); $('ied_s').click(); } }); });
  }
  D.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('#main [data-ied]'); if (!a) return;
    e.preventDefault(); editPanel(+a.getAttribute('data-ied'), a.closest('tr'));
  });
  function hookItems() {
    if (!W.SCREENS || !W.SCREENS.items) return false;
    if (W.SCREENS.items._v14n) return true;
    var orig = W.SCREENS.items;
    W.SCREENS.items = async function () { var r = await orig.apply(this, arguments); try { addEditLinks(); } catch (x) {} return r; };
    W.SCREENS.items._v14n = true; W.SCREENS.items._v12y = true;
    return true;
  }
  if (!hookItems()) { var n2 = 0, t2 = setInterval(function () { if (hookItems() || ++n2 > 50) clearInterval(t2); }, 100); }
})();
