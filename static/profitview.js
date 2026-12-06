/* v17pw13: Item profit screen - opened from the dashboard's Gross profit (Manesh, 07-11-2026). Every item sold in the period, best
   earner first: qty, sale, cost, profit, margin, share and running share of the profit (class A = items making the first 80%),
   its stock now, days of stock and earning per Rs 100 of stock; tabs for money stuck in stock, loss items and items not sold.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  function E(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function F(v, d) { if (v == null || v === '') return ''; var n = +v; if (isNaN(n)) return E(v); return n.toLocaleString('en-US', { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 }); }
  function P(v) { return v == null ? '' : F(v, 1) + '%'; }
  function today() { var d = window.pkNow ? window.pkNow() : new Date(); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function dmy(s) { s = String(s || ''); return s.length === 10 ? s.slice(8) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  var S = { from: '', to: '', kind: 'all', tab: 'earn', sort: 'rank', dir: 1, q: '', d: null };
  var CSS = '<style>#pv .pvbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:6px 0 12px}#pv .pvbar button.on{background:#1F3A5F;color:#fff}' +
    '#pv .pvcards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-bottom:12px}' +
    '#pv .pvc{border:1px solid #d8dee6;border-radius:8px;padding:8px 10px;background:#fff}#pv .pvc span{display:block;font-size:12px;color:#5b6877}#pv .pvc b{font-size:17px}' +
    '#pv .pvc small{display:block;color:#5b6877;font-size:11.5px;margin-top:3px}#pv .pvtabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}' +
    '#pv .pvtabs a{padding:6px 10px;border:1px solid #d8dee6;border-radius:6px;cursor:pointer}#pv .pvtabs a.on{background:#1F3A5F;color:#fff;border-color:#1F3A5F}' +
    '#pv .pvwrap{overflow:auto;max-height:68vh;border:1px solid #d8dee6;border-radius:6px}#pv table{border-collapse:collapse;width:100%;font-size:12.5px}' +
    '#pv th{position:sticky;top:0;background:#eef1f5;cursor:pointer;white-space:nowrap;padding:6px;border-bottom:1px solid #d8dee6;text-align:right}' +
    '#pv th.l,#pv td.l{text-align:left}#pv td{padding:5px 6px;border-bottom:1px solid #eef1f5;text-align:right;white-space:nowrap}' +
    '#pv tr.A td{background:#f1faf3}#pv tr.loss td{background:#fdf0f0}#pv td.neg{color:#b42318}#pv .cls{display:inline-block;width:18px;text-align:center;border-radius:4px;font-weight:700}' +
    '#pv .cA{background:#d1f0da}#pv .cB{background:#fff1c2}#pv .cC{background:#eceff3}#pv .note{color:#5b6877;font-size:11.5px;white-space:normal;text-align:left;min-width:140px}</style>';

  var COLS = {
    earn: [['rank', '#'], ['item', 'Item', 'l'], ['qty', 'Qty sold'], ['sale', 'Sale'], ['cost', 'Cost'], ['profit', 'Profit'], ['margin', 'Margin'],
      ['share', 'Share of profit'], ['running', 'Running'], ['cls', 'Class'], ['stock_qty', 'Stock now'], ['stock_value', 'Stock value'],
      ['days_stock', 'Days of stock'], ['per100', 'Earning per Rs 100 stock'], ['note', 'Note', 'l']],
    stuck: [['item', 'Item', 'l'], ['stock_value', 'Stock value'], ['stock_qty', 'Stock now'], ['days_stock', 'Days of stock'], ['qty', 'Qty sold'],
      ['profit', 'Profit'], ['per100', 'Earning per Rs 100 stock'], ['margin', 'Margin'], ['note', 'Note', 'l']],
    loss: [['item', 'Item', 'l'], ['qty', 'Qty sold'], ['sale', 'Sale'], ['cost', 'Cost'], ['profit', 'Profit'], ['margin', 'Margin'], ['stock_qty', 'Stock now'], ['note', 'Note', 'l']],
    idle: [['item', 'Item', 'l'], ['stock_qty', 'Stock now'], ['stock_value', 'Stock value'], ['last_sale', 'Last sold', 'l']]
  };

  function note(x) {
    var n = [];
    if (+x.waiting_sale) n.push('Rs ' + F(x.waiting_sale) + ' sold before purchase bill (not counted yet)');
    if (+x.nocost_sale) n.push('Rs ' + F(x.nocost_sale) + ' sold with no cost');
    if (x.stock_qty < 0) n.push('stock below zero');
    return n.join('; ');
  }
  function rows() {
    var d = S.d, q = S.q.toLowerCase(), a;
    if (!d) return [];
    if (S.tab === 'idle') a = d.idle.slice();
    else if (S.tab === 'loss') a = d.items.filter(function (x) { return x.profit < 0; });
    else if (S.tab === 'stuck') a = d.items.filter(function (x) { return x.stock_value >= 5000 && (x.profit <= 0 || x.per100 == null || x.per100 < 2 || (x.days_stock || 0) > 30); });
    else a = d.items.slice();
    if (q) a = a.filter(function (x) { return String(x.item).toLowerCase().indexOf(q) >= 0; });
    var k = S.sort, dir = S.dir;
    a.sort(function (x, y) {
      var u = x[k], v = y[k];
      if (k === 'item' || k === 'last_sale' || k === 'cls') return String(u).localeCompare(String(v)) * dir;
      u = u == null ? -1e15 : +u; v = v == null ? -1e15 : +v; return (u - v) * dir;
    });
    return a;
  }
  function cell(x, c) {
    var k = c[0], v = x[k], cls = c[2] || '';
    if (k === 'item') return '<td class="l">' + E(v) + '</td>';
    if (k === 'note') return '<td class="note">' + E(note(x)) + '</td>';
    if (k === 'cls') return '<td><span class="cls c' + E(v) + '">' + E(v) + '</span></td>';
    if (k === 'last_sale') return '<td class="l">' + (v ? dmy(v) : 'Not sold since the opening') + '</td>';
    if (k === 'margin' || k === 'share' || k === 'running') return '<td' + (+v < 0 ? ' class="neg"' : '') + '>' + P(v) + '</td>';
    if (k === 'qty' || k === 'stock_qty') return '<td' + (+v < 0 ? ' class="neg"' : '') + '>' + F(v, (+v % 1) ? 2 : 0) + ' <small>' + E(x.unit || '') + '</small></td>';
    if (k === 'days_stock') return '<td>' + (v == null ? '' : F(v, 1)) + '</td>';
    if (k === 'per100') return '<td' + (+v < 0 ? ' class="neg"' : '') + '>' + (v == null ? '' : F(v, 2)) + '</td>';
    if (k === 'rank') return '<td>' + v + '</td>';
    return '<td' + (+v < 0 ? ' class="neg"' : '') + (cls ? ' class="' + cls + '"' : '') + '>' + F(v) + '</td>';
  }
  function table() {
    var cols = COLS[S.tab], a = rows();
    var h = '<div class="pvwrap"><table><thead><tr>' + cols.map(function (c) {
      return '<th class="' + (c[2] || '') + '" data-k="' + c[0] + '">' + E(c[1]) + (S.sort === c[0] ? (S.dir > 0 ? ' &#9650;' : ' &#9660;') : '') + '</th>';
    }).join('') + '</tr></thead><tbody>';
    h += a.map(function (x) {
      return '<tr class="' + (S.tab === 'earn' && x.cls === 'A' ? 'A' : '') + (x.profit < 0 ? ' loss' : '') + '">' + cols.map(function (c) { return cell(x, c); }).join('') + '</tr>';
    }).join('') || '<tr><td class="l" colspan="' + cols.length + '">Nothing to show</td></tr>';
    return h + '</tbody></table></div><div class="muted" style="font-size:12px;margin-top:6px">' + a.length + ' items</div>';
  }
  function card(l, v, s, col) { return '<div class="pvc"><span>' + E(l) + '</span><b' + (col ? ' style="color:' + col + '"' : '') + '>' + v + '</b>' + (s ? '<small>' + s + '</small>' : '') + '</div>'; }
  function draw() {
    var d = S.d, t = d ? d.total : null, m = document.getElementById('pvbody');
    if (!m) return;
    if (!d) { m.innerHTML = '<div class="muted">Loading...</div>'; return; }
    var h = '<div class="pvcards">' +
      card('Sale', 'Rs ' + F(t.sale), t.lines + ' bill lines, ' + t.items_sold + ' items') +
      card('Cost of goods sold', 'Rs ' + F(t.cost)) +
      card('Profit (earned)', 'Rs ' + F(t.profit), 'Margin ' + P(t.margin), t.profit < 0 ? '#b42318' : '#127a3a') +
      card('Waiting for purchase bill', 'Rs ' + F(t.waiting_sale), 'Sold before the purchase bill; its profit is counted when the bill comes') +
      card('Top earners (class A)', t.a_items + ' items', 'make 80% of the profit, on ' + F(t.a_share_sale, 1) + '% of the sale') +
      card('Loss items', t.loss_items + ' items', '', t.loss_items ? '#b42318' : '') +
      card('Stock not sold in this period', 'Rs ' + F(t.idle_value), t.idle_items + ' items, of Rs ' + F(t.stock_value) + ' stock') + '</div>';
    h += '<div class="pvtabs">' + [['earn', 'Earning (best first)'], ['stuck', 'Money stuck (stock high, earning low)'], ['loss', 'Loss items'], ['idle', 'Not sold (stock lying)']].map(function (x) {
      return '<a data-tab="' + x[0] + '" class="' + (S.tab === x[0] ? 'on' : '') + '">' + E(x[1]) + '</a>';
    }).join('') + '</div>' + table();
    m.innerHTML = h;
    m.querySelectorAll('[data-tab]').forEach(function (a) {
      a.onclick = function () { S.tab = a.getAttribute('data-tab'); S.sort = { earn: 'rank', stuck: 'stock_value', loss: 'profit', idle: 'stock_value' }[S.tab]; S.dir = { earn: 1, stuck: -1, loss: 1, idle: -1 }[S.tab]; draw(); };
    });
    m.querySelectorAll('th[data-k]').forEach(function (th) {
      th.onclick = function () { var k = th.getAttribute('data-k'); if (S.sort === k) S.dir = -S.dir; else { S.sort = k; S.dir = (k === 'item' || k === 'rank') ? 1 : -1; } draw(); };
    });
  }
  async function load() {
    S.d = null; draw();
    try {
      S.d = await api('GET', '/api/profit/items?from=' + S.from + '&to=' + S.to + '&kind=' + S.kind, null, null, null, true);
      var p = document.getElementById('pvper'); if (p) p.textContent = dmy(S.d.from) + ' to ' + dmy(S.d.to) + ' (' + S.d.days + ' days)';
      draw();
    } catch (e) { var m = document.getElementById('pvbody'); if (m) m.innerHTML = '<div class="msg e">' + E(e.message) + '</div>'; }
  }
  function csv() {
    var cols = COLS[S.tab], a = rows();
    var lines = [cols.map(function (c) { return c[1]; }).join(',')].concat(a.map(function (x) {
      return cols.map(function (c) { var v = c[0] === 'note' ? note(x) : x[c[0]]; v = v == null ? '' : String(v); return /[",]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(',');
    }));
    var b = new Blob([lines.join('\n')], { type: 'text/csv' }), u = URL.createObjectURL(b), l = document.createElement('a');
    l.href = u; l.download = 'item-profit-' + S.from + '-' + S.to + '-' + S.tab + '.csv'; document.body.appendChild(l); l.click(); setTimeout(function () { URL.revokeObjectURL(u); l.remove(); }, 500);
  }
  var MR = null;
  async function monthRange() {                    // the same month as the dashboard (books started on 31-10-2026)
    var t = today();
    if (MR && MR.to === t) return MR;
    try { var D = await api('GET', '/api/dashboard', null, null, null, true); MR = { from: D.month_from || t.slice(0, 8) + '01', to: D.month_to || t }; }
    catch (e) { MR = { from: t.slice(0, 8) + '01', to: t }; }
    return MR;
  }
  window.SCREENS = window.SCREENS || {};
  SCREENS.profit = async function (arg) {
    var t = today();
    arg = arg || {};
    if (arg.period === 'today') { S.from = t; S.to = t; } else if (arg.from) { S.from = arg.from; S.to = arg.to || t; } else if (!S.from || arg.period === 'month') { var mr = await monthRange(); S.from = mr.from; S.to = mr.to; }
    S.q = '';
    var main = document.getElementById('main');
    main.innerHTML = CSS + '<div id="pv"><h2 style="margin-bottom:2px">Item profit</h2><div class="muted" id="pvper"></div>' +
      '<div class="pvbar"><button data-p="today">Today</button><button data-p="month">This month</button>' +
      '<label>From <input type="date" id="pvf" value="' + S.from + '"></label><label>To <input type="date" id="pvt" value="' + S.to + '"></label>' +
      '<button id="pvgo">Show</button><select id="pvk"><option value="all">All sales</option><option value="pos">Counter (POS)</option>' +
      '<option value="bill">Godown sale bills</option><option value="trip">Mill trips</option></select>' +
      '<input id="pvq" placeholder="Search item" style="min-width:160px"><button id="pvcsv">Excel (CSV)</button>' +
      '<a style="cursor:pointer;margin-left:auto" id="pvback">&larr; Dashboard</a></div><div id="pvbody"></div></div>';
    document.getElementById('pvk').value = S.kind;
    main.querySelectorAll('[data-p]').forEach(function (b) {
      b.onclick = async function () { var x = today(); if (b.getAttribute('data-p') === 'today') { S.from = x; S.to = x; } else { var mr = await monthRange(); S.from = mr.from; S.to = mr.to; }
        document.getElementById('pvf').value = S.from; document.getElementById('pvt').value = S.to; load(); };
    });
    document.getElementById('pvgo').onclick = function () { S.from = document.getElementById('pvf').value || S.from; S.to = document.getElementById('pvt').value || S.to; load(); };
    document.getElementById('pvk').onchange = function () { S.kind = this.value; load(); };
    document.getElementById('pvq').oninput = function () { S.q = this.value; draw(); };
    document.getElementById('pvcsv').onclick = csv;
    document.getElementById('pvback').onclick = function () { go('dash'); };
    await load();
  };

  // Dashboard: the Gross profit cards open this screen
  function hook() {
    document.querySelectorAll('#main .stat').forEach(function (el) {
      if (el.getAttribute('data-pv')) return;
      var sp = el.querySelector('span'); if (!sp) return;
      var l = (sp.textContent || '').trim().toLowerCase();
      if (l.indexOf('gross profit') !== 0 && l.indexOf('net profit') !== 0) return;
      el.setAttribute('data-pv', '1');
      el.style.cursor = 'pointer';
      el.title = 'Item-wise profit';
      var tag = document.createElement('div'); tag.className = 'muted'; tag.style.cssText = 'font-size:11.5px;margin-top:4px;color:#1F3A5F;text-decoration:underline';
      tag.textContent = 'Item-wise profit ›'; el.appendChild(tag);
      el.onclick = function () { go('profit', { period: l.indexOf('today') >= 0 ? 'today' : 'month' }); };
    });
  }
  try { new MutationObserver(function () { hook(); }).observe(document.body, { childList: true, subtree: true }); } catch (e) {}
  hook();
})();
