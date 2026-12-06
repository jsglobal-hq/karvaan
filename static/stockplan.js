/* Karvaan v12j - Auto order sheet (what to order and how much, from the sale of the last 4 weeks)
   and Expiring stock (goods to sell first). The server works out the numbers; these screens show them and make the P.O. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function f2(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }
  function today() { return typeof W.today === 'function' ? W.today() : new Date().toISOString().slice(0, 10); }
  function addDays(iso, n) { var d = new Date(iso + 'T00:00:00'); d.setDate(d.getDate() + n); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }

  var st = D.createElement('style');
  st.textContent =
    '.os-bar{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:flex-end;margin:4px 0 10px}.os-bar label{display:flex;flex-direction:column;font-size:12.5px;gap:3px}' +
    '.os-bar input{width:70px}.os-chips{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 12px}.os-chip{padding:4px 10px;border-radius:999px;font-weight:700;font-size:12.5px}' +
    '.os-s0{background:#fee2e2;color:#991b1b}.os-s1{background:#ffedd5;color:#9a3412}.os-s2{background:#fef3c7;color:#92400e}.os-s3{background:#f1f5f9;color:#475569}' +
    '.os-st{display:inline-block;padding:1px 8px;border-radius:999px;font-size:11.5px;font-weight:700;white-space:nowrap}' +
    '.os-w{overflow-x:auto}.os-t{min-width:1080px}.os-t td{vertical-align:middle}.os-t input.os-q{width:78px;text-align:right}.os-t input.os-r{width:86px;text-align:right}' +
    '.os-t .wk{color:#475569;font-size:12.5px}.os-t .wk.now{color:#0f172a;font-weight:700}.os-up{color:#b91c1c}.os-dn{color:#15803d}' +
    '.os-g h3{margin:0 0 4px;display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline}.os-g h3 small{font-weight:400;color:#64748b;font-size:12.5px}' +
    '.os-act{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:8px}.os-msg{margin-top:6px}' +
    '.ex-t td{vertical-align:middle}.ex-red{color:#b91c1c;font-weight:700}.ex-amb{color:#b45309;font-weight:700}.ex-ok{color:#15803d}' +
    '.ex-hint{color:#b45309;font-weight:700}' +
    '@media print{.os-act,.os-bar,.os-chips,.noprint{display:none!important}.os-t{min-width:0}}';
  D.head.appendChild(st);

  /* ---------------- menu ---------------- */
  function grp(k) { return (Array.isArray(W.MENU) ? W.MENU : []).filter(function (g) { return g.k === k; })[0]; }
  function addItem(k, after, item) {
    var g = grp(k); if (!g || g.items.some(function (i) { return i[1] === item[1]; })) return;
    var at = after ? g.items.findIndex(function (i) { return i[1] === after[0] && (after[1] == null || (i[2] || '') === after[1]); }) : -1;
    g.items.splice(at < 0 ? g.items.length : at + 1, 0, item);
  }
  addItem('pur', ['polist', ''], ['Auto order sheet (what to order)', 'ordersheet', '', 'purchase']);
  addItem('stk', null, ['Auto order sheet (what to order)', 'ordersheet', '', 'purchase']);
  addItem('stk', null, ['Expiring stock (sell first)', 'expiry', '', 'view']);
  addItem('pur', ['ordersheet', ''], ['Expiring stock (sell first)', 'expiry', '', 'view']);
  addItem('sal', ['ratings', ''], ['Expiring stock (sell first)', 'expiry', '', 'view']);

  /* ---------------- Auto order sheet ---------------- */
  var OS = {lead: '', weeks: '', all: false, data: null, edits: {}};
  var STC = {'Out of stock': 0, 'Order now': 1, 'Order this week': 2, 'At reorder level': 2};
  function stBadge(s) { var c = STC[s] != null ? STC[s] : 3; return '<span class="os-st os-s' + c + '">' + esc(s) + '</span>'; }
  function key(g, l) { return (g.vendor_id || 0) + '_' + l.item_id; }
  function ed(g, l) { var k = key(g, l); return OS.edits[k] || (OS.edits[k] = {on: l.rank < 3 && l.qty > 0, qty: l.qty, rate: l.rate}); }

  W.SCREENS.ordersheet = async function () {
    var m = $('main');
    m.innerHTML = '<h2>Auto order sheet</h2><div class="card"><p class="muted">Loading...</p></div>';
    if (W.loadMasters) { try { await W.loadMasters(); } catch (x) {} }
    var q = '/api/ordersheet?lead=' + encodeURIComponent(OS.lead) + '&weeks=' + encodeURIComponent(OS.weeks) + (OS.all ? '&all=1' : '');
    var d;
    try { d = await get(q); } catch (e) { m.innerHTML = '<h2>Auto order sheet</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    OS.data = d; OS.lead = d.lead_days; OS.weeks = d.cover_weeks;
    var wk = d.weeks;
    var h = '<h2>Auto order sheet</h2><div class="card"><p class="muted" style="margin-top:0">Made by itself from the sale of the last 4 weeks (sale bills, counter and chalans, less returns). ' +
      'The latest weeks count the most, so a rising or falling sale shows at once. <b>Order qty</b> = sale expected in the weeks you order for + the days until the goods arrive, ' +
      'less the stock now and less what is already ordered on purchase orders. Change the quantity if you want, tick the items, and make the P.O. for each vendor.</p>' +
      '<div class="os-bar noprint"><label>Goods arrive in (days)<input id="os-lead" style="width:80px" type="number" min="0" max="60" value="' + esc(d.lead_days) + '"></label>' +
      '<label>Order for<select id="os-weeks">' + [1, 2, 3, 4].map(function (n) { return '<option value="' + n + '"' + (n === d.cover_weeks ? ' selected' : '') + '>' + n + ' week' + (n > 1 ? 's' : '') + '</option>'; }).join('') + '</select></label>' +
      '<label>Show<select id="os-all"><option value="0">Items to order</option><option value="1"' + (d.show_all ? ' selected' : '') + '>All items that sell</option></select></label>' +
      '<button type="button" class="sec2" id="os-go">Work it out again</button>' +
      (can('master') ? '<button type="button" class="sec2" id="os-save">Keep these as the normal settings</button>' : '') + '</div>' +
      '<div class="os-chips"><span class="os-chip os-s0">Out of stock: ' + d.count.out + '</span><span class="os-chip os-s1">Order now: ' + d.count.now + '</span>' +
      '<span class="os-chip os-s2">Order this week: ' + d.count.week + '</span></div>' +
      '<p class="muted" style="margin:0">Weeks: ' + wk.map(function (w, i) { return '<b>W' + (i + 1) + '</b> ' + esc(w.label) + (i === 3 ? ' (this week)' : ''); }).join(' &middot; ') + '</p></div>';
    if (!d.groups.length) h += '<div class="card"><p>Nothing to order now. ' + (d.show_all ? 'No item was sold in the last 4 weeks.' : 'Every item that sells has enough stock for ' + d.cover_weeks + ' week' + (d.cover_weeks > 1 ? 's' : '') + '.') + '</p></div>';
    d.groups.forEach(function (g, gi) {
      var lines = g.lines;
      h += '<div class="card os-g" id="osg' + gi + '"><h3>' + esc(g.vendor) + ' <small>' + (g.need ? g.need + ' item' + (g.need > 1 ? 's' : '') + ' to order' : 'nothing urgent') +
        (g.amount ? ' &middot; about Rs ' + fm(g.amount) : '') + '</small></h3>' +
        '<div class="os-w"><table class="os-t"><tr><th class="noprint"><input type="checkbox" data-g="' + gi + '" class="os-all" title="Tick all"></th><th>Item</th><th class="r">Stock now</th><th class="r">On order</th>' +
        wk.map(function (w, i) { return '<th class="r" title="' + esc(w.label) + '">W' + (i + 1) + '</th>'; }).join('') +
        '<th class="r">Sells per week</th><th class="r">Days left</th><th>Status</th><th class="r">Order qty</th><th class="r">Cost price</th><th class="r">Amount</th></tr>' +
        lines.map(function (l, li) {
          var e = ed(g, l);
          var tr = l.trend === 'Rising' ? ' <span class="os-up" title="Sale is rising">&#9650;</span>' : l.trend === 'Falling' ? ' <span class="os-dn" title="Sale is falling">&#9660;</span>' : '';
          return '<tr><td class="noprint"><input type="checkbox" class="os-on" data-g="' + gi + '" data-l="' + li + '"' + (e.on ? ' checked' : '') + '></td>' +
            '<td>' + esc(l.item) + (l.company ? '<div class="muted" style="font-size:11.5px">' + esc(l.company) + '</div>' : '') + '</td>' +
            '<td class="r">' + fm(l.stock) + ' <span class="muted">' + esc(l.unit) + '</span></td><td class="r">' + (l.on_order ? fm(l.on_order) : '-') + '</td>' +
            l.weeks.map(function (x, i) { return '<td class="r wk' + (i === 3 ? ' now' : '') + '">' + fm(x) + '</td>'; }).join('') +
            '<td class="r"><b>' + fm(l.weekly) + '</b>' + tr + '</td><td class="r">' + (l.days_left == null ? '-' : fm(l.days_left)) + '</td><td>' + stBadge(l.status) + '</td>' +
            '<td class="r" style="width:90px"><input class="os-q" type="number" min="0" step="1" data-g="' + gi + '" data-l="' + li + '" value="' + esc(e.qty) + '"></td>' +
            '<td class="r" style="width:100px"><input class="os-r" type="number" min="0" step="any" data-g="' + gi + '" data-l="' + li + '" value="' + esc(e.rate || '') + '" placeholder="rate"></td>' +
            '<td class="r" id="osa' + gi + '_' + li + '">' + f2((+e.qty || 0) * (+e.rate || 0)) + '</td></tr>';
        }).join('') + '<tr class="tot"><td class="noprint"></td><td colspan="12">Ticked items</td><td class="r" id="ost' + gi + '"></td></tr></table></div>' +
        '<div class="os-act noprint">' + (can('purchase') ? (g.vendor_id ? '' : '<select id="osv' + gi + '">' + (W.pOpts ? W.pOpts('supplier') : '') + '</select>') +
          '<button type="button" data-g="' + gi + '" class="os-po">Make P.O. for the ticked items</button>' : '') +
        '<button type="button" class="sec2 os-print" data-g="' + gi + '">Print demand list</button><button type="button" class="sec2 os-csv" data-g="' + gi + '">Download Excel (CSV)</button></div>' +
        '<div class="os-msg" id="osm' + gi + '"></div></div>';
    });
    m.innerHTML = h;
    d.groups.forEach(function (g, gi) { total(gi); });
    $('os-go').onclick = function () { OS.lead = $('os-lead').value; OS.weeks = $('os-weeks').value; OS.all = $('os-all').value === '1'; OS.edits = {}; W.SCREENS.ordersheet(); };
    if ($('os-save')) $('os-save').onclick = async function () {
      try { await W.api('POST', '/api/stockplan/settings', {lead_days: $('os-lead').value, cover_weeks: $('os-weeks').value}); this.textContent = 'Saved'; } catch (e) { alertMsg(0, e.message); }
    };
  };
  function line(gi, li) { var g = OS.data.groups[gi]; return g && g.lines[li]; }
  function total(gi) {
    var g = OS.data.groups[gi], t = 0; if (!g) return;
    g.lines.forEach(function (l) { var e = ed(g, l); if (e.on) t += (+e.qty || 0) * (+e.rate || 0); });
    var el = $('ost' + gi); if (el) el.textContent = f2(t);
  }
  function alertMsg(gi, t, ok) { var el = $('osm' + gi); if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + t + '</div>'; }
  D.addEventListener('input', function (e) {
    var t = e.target; if (!t || !t.classList || !OS.data) return;
    var gi = +t.getAttribute('data-g'), li = +t.getAttribute('data-l'), g = OS.data.groups[gi], l = line(gi, li);
    if (!g || !l) return;
    var x = ed(g, l);
    if (t.classList.contains('os-q')) { x.qty = t.value; if (+t.value > 0 && !x.on) { x.on = true; var cb = D.querySelector('.os-on[data-g="' + gi + '"][data-l="' + li + '"]'); if (cb) cb.checked = true; } }
    else if (t.classList.contains('os-r')) x.rate = t.value;
    else return;
    var a = $('osa' + gi + '_' + li); if (a) a.textContent = f2((+x.qty || 0) * (+x.rate || 0));
    total(gi);
  }, true);
  D.addEventListener('change', function (e) {
    var t = e.target; if (!t || !t.classList || !OS.data) return;
    var gi = +t.getAttribute('data-g'), g = OS.data.groups[gi]; if (!g) return;
    if (t.classList.contains('os-on')) { var l = line(gi, +t.getAttribute('data-l')); if (l) ed(g, l).on = t.checked; total(gi); }
    else if (t.classList.contains('os-all')) {
      g.lines.forEach(function (l, li) { ed(g, l).on = t.checked; var cb = D.querySelector('.os-on[data-g="' + gi + '"][data-l="' + li + '"]'); if (cb) cb.checked = t.checked; });
      total(gi);
    }
  }, true);
  function ticked(g) { return g.lines.filter(function (l) { var e = ed(g, l); return e.on && +e.qty > 0; }); }
  D.addEventListener('click', async function (e) {
    var t = e.target; if (!t || !t.classList || !OS.data) return;
    var gi = +t.getAttribute('data-g'), g = OS.data.groups[gi]; if (!g) return;
    if (t.classList.contains('os-po')) {
      var vid = g.vendor_id || ($('osv' + gi) || {}).value, ls = ticked(g);
      if (!vid) { alertMsg(gi, 'Choose the vendor for this order'); return; }
      if (!ls.length) { alertMsg(gi, 'Tick at least one item and give its order quantity'); return; }
      var bad = ls.filter(function (l) { return !(+ed(g, l).rate > 0); });
      if (bad.length) { alertMsg(gi, 'Enter the cost price of ' + esc(bad.map(function (l) { return l.item; }).join(', '))); return; }
      t.disabled = true;
      try {
        var r = await W.api('POST', '/api/po', {date: today(), party_id: vid, deliver_by: addDays(today(), +OS.data.lead_days || 0), note: 'Made from the auto order sheet',
          lines: ls.map(function (l) { var x = ed(g, l); return {item_id: l.item_id, qty: +x.qty, rate: +x.rate}; })});
        alertMsg(gi, 'P.O. ' + esc(r.number) + ' made (Rs ' + f2(r.total) + '). <a class="l" onclick="go(\'polist\')">Purchase orders list</a> &middot; <a class="l" onclick="go(\'ordersheet\')">Work out the sheet again</a>', true);
      } catch (x) { t.disabled = false; alertMsg(gi, esc(x.message)); }
    } else if (t.classList.contains('os-print')) {
      var ls2 = ticked(g); if (!ls2.length) { alertMsg(gi, 'Tick the items to put on the demand list'); return; }
      var vn = g.vendor_id ? g.vendor : (($('osv' + gi) || {}).selectedIndex > 0 ? $('osv' + gi).options[$('osv' + gi).selectedIndex].text : '');
      var w = W.open('', '_blank'); if (!w) { alertMsg(gi, 'The browser stopped the new window. Allow pop-ups for this site.'); return; }
      w.document.write('<!doctype html><html><head><meta charset="utf-8"><title>Demand list</title><style>body{font-family:Segoe UI,Arial,sans-serif;margin:24px;color:#111}' +
        'table{border-collapse:collapse;width:100%}th,td{border:1px solid #cbd5e1;padding:6px 8px;font-size:13px}th{background:#f1f5f9;text-align:left}.r{text-align:right}</style></head><body>' +
        '<h2 style="margin:0">Karvaan - Demand list</h2><p>To: <b>' + esc(vn || '') + '</b> &middot; Date: ' + dmy(today()) + ' &middot; Please send by: ' + dmy(addDays(today(), +OS.data.lead_days || 0)) + '</p>' +
        '<table><tr><th>#</th><th>Item</th><th class="r">Quantity</th><th>Unit</th></tr>' + ls2.map(function (l, i) {
          return '<tr><td>' + (i + 1) + '</td><td>' + esc(l.item) + '</td><td class="r"><b>' + fm(ed(g, l).qty) + '</b></td><td>' + esc(l.unit) + '</td></tr>'; }).join('') +
        '</table><p style="margin-top:30px">Signature: ____________________</p><script>window.onload=function(){window.print()}<\/script></body></html>');
      w.document.close();
    } else if (t.classList.contains('os-csv')) {
      var rows = g.lines.map(function (l) { var x = ed(g, l); return [l.item, l.company, l.unit, l.stock, l.on_order].concat(l.weeks).concat([l.weekly, l.days_left == null ? '' : l.days_left, l.status, x.on ? x.qty : 0, x.rate, (+x.qty || 0) * (+x.rate || 0)]); });
      var head = ['Item', 'Company', 'Unit', 'Stock now', 'On order', 'W1', 'W2', 'W3', 'W4 (this week)', 'Sells per week', 'Days left', 'Status', 'Order qty', 'Cost price', 'Amount'];
      var txt = [head].concat(rows).map(function (r) { return r.map(function (v) { v = String(v == null ? '' : v); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(','); }).join('\n');
      if (W.dlCsv) W.dlCsv('order_sheet_' + (g.vendor || 'vendor').replace(/[^A-Za-z0-9]+/g, '_') + '.csv', txt);
    }
  }, true);

  /* ---------------- Expiring stock ---------------- */
  var EX = {days: '', all: false, map: null, at: 0};
  function exCls(b, days) { return b.days_left < 0 ? 'ex-red' : b.days_left <= Math.min(7, days) ? 'ex-red' : b.days_left <= days ? 'ex-amb' : 'ex-ok'; }
  W.SCREENS.expiry = async function () {
    var m = $('main');
    m.innerHTML = '<h2>Expiring stock</h2><div class="card"><p class="muted">Loading...</p></div>';
    var d;
    try { d = await get('/api/expiry?days=' + encodeURIComponent(EX.days) + (EX.all ? '&all=1' : '')); } catch (e) { m.innerHTML = '<h2>Expiring stock</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    EX.days = d.days; EX.map = d.by_item; EX.at = Date.now();
    var cols = [
      {h: 'Item', k: 'item'},
      {h: 'Expiry date', raw: 1, f: function (b) { return '<span class="' + exCls(b, d.days) + '">' + dmy(b.expiry) + '</span>'; }, csv: function (b) { return b.expiry; }},
      {h: 'Status', raw: 1, f: function (b) { return '<span class="' + exCls(b, d.days) + '">' + esc(b.status) + '</span>'; }, csv: function (b) { return b.status; }},
      {h: 'Qty left (about)', r: 1, f: function (b) { return fm(b.qty) + ' ' + b.unit; }, csv: function (b) { return b.qty; }},
      {h: 'Value', r: 1, f: function (b) { return f2(b.value); }, csv: function (b) { return b.value; }},
      {h: 'Purchase bill', raw: 1, f: function (b) { return b.bill ? '<a class="l" href="/print/invoice/' + b.bill_id + '" target="_blank">' + esc(b.bill) + '</a> <span class="muted">' + dmy(b.bill_date) + '</span>' : ''; }, csv: function (b) { return b.bill; }},
      {h: 'Vendor', k: 'vendor'}];
    m.innerHTML = '<h2>Expiring stock</h2><div class="card"><p class="muted" style="margin-top:0">From the expiry dates typed on the purchase invoices. The stock left of an item is taken from its latest purchases ' +
      '(the oldest goods are sold first), so the quantity is close, not exact. Sell these goods first, or return them to the vendor before they expire.</p>' +
      '<div class="os-bar noprint"><label>Warn me this many days before<input id="ex-days" style="width:80px" type="number" min="1" max="365" value="' + esc(d.days) + '"></label>' +
      '<label>Show<select id="ex-all"><option value="0">Expired and expiring soon</option><option value="1"' + (d.show_all ? ' selected' : '') + '>All stock with an expiry date</option></select></label>' +
      '<button type="button" class="sec2" id="ex-go">Show</button>' + (can('master') ? '<button type="button" class="sec2" id="ex-save">Keep as the normal setting</button>' : '') + '</div>' +
      '<div class="os-chips"><span class="os-chip os-s0">Expired: ' + d.count.expired + '</span><span class="os-chip os-s1">Expiring in ' + d.days + ' days: ' + d.count.soon + '</span>' +
      '<span class="os-chip os-s3">Value: Rs ' + f2(d.value) + '</span></div>' +
      (d.rows.length ? '<div class="os-w"><div class="ex-t">' + W.table(cols, d.rows) + '</div></div>' + W.tools('expiring_stock.csv', cols, d.rows)
        : '<p>' + (d.show_all ? 'No stock with an expiry date. Type the expiry date of each item on the purchase invoice.' : 'Nothing expires in the next ' + d.days + ' days.') + '</p>') + '</div>';
    $('ex-go').onclick = function () { EX.days = $('ex-days').value; EX.all = $('ex-all').value === '1'; W.SCREENS.expiry(); };
    if ($('ex-save')) $('ex-save').onclick = async function () { try { await W.api('POST', '/api/stockplan/settings', {expiry_days: $('ex-days').value}); this.textContent = 'Saved'; } catch (e) { this.textContent = e.message; } };
  };

  /* ---------------- sale screens: "sell first" next to an item with stock expiring soon ---------------- */
  function loadExp() {
    if (!W.ME || (EX.map && Date.now() - EX.at < 120000)) return Promise.resolve(EX.map);
    if (EX.p) return EX.p;
    EX.p = get('/api/expiry').then(function (d) { EX.map = d.by_item || {}; EX.at = Date.now(); EX.p = null; return EX.map; }).catch(function () { EX.p = null; EX.map = EX.map || {}; return EX.map; });
    return EX.p;
  }
  function hint() {
    if (!EX.map || ['SI', 'DC', 'SC'].indexOf(W.DT) < 0 || !$('dl')) return;
    (W.DL || []).forEach(function (l, i) {
      var x = l.item_id && EX.map[String(l.item_id)], row = $('dl').rows[i + 1]; if (!row) return;
      var cell = row.cells[0], old = cell && cell.querySelector('.ex-hint'); if (old) old.remove();
      if (!x || !cell) return;
      var box = cell.querySelector('.muted') || cell;
      box.insertAdjacentHTML('beforeend', ' <span class="ex-hint">&middot; Sell first: ' + fm(x.qty) + (x.days_left < 0 ? ' expired on ' : ' expire on ') + dmy(x.expiry) + '</span>');
    });
  }
  var _drawL = W.drawL;
  if (typeof _drawL === 'function') W.drawL = function () { var r = _drawL.apply(this, arguments); try { hint(); if (!EX.map || Date.now() - EX.at > 120000) loadExp().then(hint); } catch (x) {} return r; };
})();

/* Karvaan v12l - vendor gatepass number on purchase invoices and mill trips (Gatepass register to tally them),
   and the vehicle number on sale returns and returns sent to the vendor. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function f2(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }
  function today() { return typeof W.today === 'function' ? W.today() : new Date().toISOString().slice(0, 10); }

  /* ---------------- sale returns: vehicle number ---------------- */
  var RET = ['SR', 'VR'];
  var _doc = W.SCREENS.doc;
  if (_doc) W.SCREENS.doc = async function (t) {
    var r = await _doc.apply(this, arguments);
    try {
      if (RET.indexOf(W.DT) >= 0 && $('dg') && !$('dvn')) {
        var lab = $('dg').closest('label');
        if (lab) lab.insertAdjacentHTML('afterend', '<label>Vehicle number<input id="dvn" style="width:130px" autocomplete="off" placeholder="e.g. KHI-1234"></label>');
      }
    } catch (x) {}
    return r;
  };
  var _sub = W.submitDoc;
  if (typeof _sub === 'function') W.submitDoc = async function () {
    if (RET.indexOf(W.DT) < 0 || !$('dvn')) return _sub.apply(this, arguments);
    var orig = W.api, vn = $('dvn').value.trim();
    W.api = function (m, u, b) {
      if (m === 'POST' && b && vn && ((u === '/api/invoices' && b.type === 'SR') || u === '/api/returns/vendor')) b.vehicle_no = vn;
      return orig.apply(this, arguments);
    };
    try { return await _sub.apply(this, arguments); } finally { W.api = orig; }
  };

  /* ---------------- mill trip: the mill's gatepass number ---------------- */
  function tripTitle() {
    var h = $('main') && $('main').querySelector('.trip9 h2'), CF = W.CF;
    if (!h || !CF || !CF.cur || CF.cur[0] !== 'trip') return;
    var t = h.textContent.trim();
    if (!t || CF.title === t) return;
    CF.title = t;
    ['cf-title', 'cf-cp'].forEach(function (i) { var e = $(i); if (e) e.textContent = t; });
  }
  function tripBox() {
    tripTitle();
    var tm = $('tm'), tl = tm && tm.closest('label');
    if (tl && tl.style.minWidth !== '220px') tl.style.minWidth = '220px';   /* phone: the mill box was squeezed to nothing */
    var T = W.TRIP, cd = $('tcd');
    if (!T || !T.id || !cd || $('tgp') || !$('main') || !$('main').querySelector('.trip9')) return;
    var row = cd.closest('.row'); if (!row) return;
    var off = T.status === 'void' || !can('post');
    row.insertAdjacentHTML('afterend', '<div class="row" style="align-items:flex-end;margin-top:6px"><label>Mill gatepass #<input id="tgp" style="width:150px" autocomplete="off" value="' + esc(T.gatepass || '') + '"' + (off ? ' disabled' : '') +
      ' title="The gatepass number the mill gives with the truck. It can be filled in later too."></label>' +
      '<span id="tgpw" class="muted" style="font-size:12px;padding-bottom:8px">' + (off ? '' : 'The gatepass number on the mill\'s slip. It can be filled in later too.') + '</span></div>');
    var inp = $('tgp');
    inp.onchange = function () {
      var w = $('tgpw'), val = inp.value.trim();
      W.api('POST', '/api/gatepass', {trip_id: T.id, gatepass: val}).then(function (r) {
        T.gatepass = r.gatepass;
        if (w) w.innerHTML = r.warning ? '<span style="color:#b45309">' + esc(r.warning) + '</span>' : '<span style="color:#15803d">Saved</span>';
      }).catch(function (e) { if (w) w.innerHTML = '<span style="color:#b91c1c">' + esc(e.message) + '</span>'; });
    };
  }
  var queued = false;
  if (D.body) new MutationObserver(function () {
    if (queued) return; queued = true;
    setTimeout(function () { queued = false; try { tripBox(); } catch (x) {} }, 80);
  }).observe(D.body, {childList: true, subtree: true});

  /* ---------------- Gatepass register (tally) ---------------- */
  function grp(k) { return (Array.isArray(W.MENU) ? W.MENU : []).filter(function (g) { return g.k === k; })[0]; }
  [['pur', 'cf_purchases'], ['trip', 'trips']].forEach(function (x) {
    var g = grp(x[0]); if (!g || g.items.some(function (i) { return i[1] === 'gatepass'; })) return;
    var at = g.items.findIndex(function (i) { return i[1] === x[1]; });
    g.items.splice(at < 0 ? g.items.length : at + 1, 0, ['Gatepass register (tally)', 'gatepass', '', 'view']);
  });
  var GP = {from: '', to: '', party: '', q: '', show: 'all'};
  W.SCREENS.gatepass = async function () {
    var m = $('main');
    if (!GP.from) { var t = today(); GP.from = t.slice(0, 8) + '01'; GP.to = t; }
    if (W.loadMasters) { try { await W.loadMasters(); } catch (x) {} }
    m.innerHTML = '<h2>Gatepass register</h2><div class="card"><p class="muted">Loading...</p></div>';
    var d;
    try { d = await get('/api/gatepass?from=' + GP.from + '&to=' + GP.to + '&party_id=' + encodeURIComponent(GP.party) + '&q=' + encodeURIComponent(GP.q) + '&show=' + GP.show); }
    catch (e) { m.innerHTML = '<h2>Gatepass register</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var edit = can('post');
    var rows = d.rows.map(function (x, i) {
      var link = x.invoice_id ? '<a class="l" href="/print/invoice/' + x.invoice_id + '" target="_blank">' + esc(x.number) + '</a>' : '<a class="l" onclick="go(\'trip\',\'' + x.trip_id + '\')">' + esc(x.number) + '</a>';
      var note = (x.missing ? '<span class="pill bad">No gatepass</span> ' : '') + (x.twice ? '<span class="pill bad">Same gatepass twice</span>' : '');
      return '<tr><td>' + dmy(x.date) + '</td><td>' + esc(x.kind) + (x.trip && x.invoice_id ? '<div class="muted" style="font-size:11.5px">' + esc(x.trip) + '</div>' : '') + '</td><td>' + link + '</td><td>' + esc(x.party) + '</td>' +
        '<td>' + esc(x.vendor_inv) + '</td><td style="width:170px">' + (edit ? '<input class="gp-in" data-i="' + i + '" value="' + esc(x.gatepass) + '" placeholder="type it" style="width:150px">' : esc(x.gatepass)) +
        '<div class="gp-m" id="gpm' + i + '" style="font-size:11.5px"></div></td><td class="r">' + (x.amount ? f2(x.amount) : '-') + '</td><td>' + note + '</td></tr>';
    }).join('');
    m.innerHTML = '<h2>Gatepass register</h2><div class="card"><p class="muted" style="margin-top:0">Every purchase invoice and mill trip with the gatepass number the vendor / mill gave. ' +
      'Search a gatepass number from the vendor\'s list to find our bill, see bills that have no gatepass yet, and the same gatepass entered twice. A missing number can be typed here (it changes no amount).</p>' +
      '<div class="row noprint" style="align-items:flex-end"><label>From<input id="gpf" type="date" value="' + esc(GP.from) + '"></label><label>To<input id="gpt" type="date" value="' + esc(GP.to) + '"></label>' +
      '<label>Vendor / mill<select id="gpp">' + (W.pOpts ? W.pOpts('supplier').replace('>Choose supplier<', '>All vendors / mills<') : '') + '</select></label>' +
      '<label>Search (gatepass / bill / vendor inv #)<input id="gpq" value="' + esc(GP.q) + '" style="width:180px"></label>' +
      '<label>Show<select id="gps"><option value="all">All</option><option value="missing">No gatepass</option><option value="twice">Same gatepass twice</option></select></label>' +
      '<button type="button" id="gpgo">Show</button></div>' +
      '<p style="margin:8px 0"><b>' + d.count.all + '</b> bills &middot; <span style="color:#b91c1c">' + d.count.missing + ' with no gatepass</span> &middot; <span style="color:#b91c1c">' + d.count.twice + ' with the same gatepass twice</span></p>' +
      (d.rows.length ? '<div style="overflow-x:auto"><table><tr><th>Date</th><th>Type</th><th>Bill / trip</th><th>Vendor / mill</th><th>Vendor inv #</th><th>Gatepass #</th><th class="r">Amount</th><th></th></tr>' + rows + '</table></div>' +
        W.tools('gatepass_register.csv', [{h: 'Date', k: 'date'}, {h: 'Type', k: 'kind'}, {h: 'Bill / trip', k: 'number'}, {h: 'Vendor', k: 'party'}, {h: 'Vendor inv #', k: 'vendor_inv'},
          {h: 'Gatepass #', k: 'gatepass'}, {h: 'Amount', k: 'amount'}, {h: 'Note', csv: function (x) { return (x.missing ? 'No gatepass ' : '') + (x.twice ? 'Same gatepass twice' : ''); }}], d.rows)
        : '<p class="muted">Nothing found.</p>') + '</div>';
    $('gpp').value = GP.party; $('gps').value = GP.show;
    $('gpgo').onclick = function () { GP.from = $('gpf').value; GP.to = $('gpt').value; GP.party = $('gpp').value; GP.q = $('gpq').value.trim(); GP.show = $('gps').value; W.SCREENS.gatepass(); };
    $('gpq').onkeydown = function (e) { if (e.key === 'Enter') $('gpgo').click(); };
    D.querySelectorAll('.gp-in').forEach(function (inp) {
      inp.onchange = function () {
        var x = d.rows[+inp.getAttribute('data-i')], msg = $('gpm' + inp.getAttribute('data-i'));
        W.api('POST', '/api/gatepass', x.invoice_id ? {invoice_id: x.invoice_id, gatepass: inp.value.trim()} : {trip_id: x.trip_id, gatepass: inp.value.trim()}).then(function (r) {
          x.gatepass = r.gatepass;
          if (msg) msg.innerHTML = r.warning ? '<span style="color:#b45309">' + esc(r.warning) + '</span>' : '<span style="color:#15803d">Saved</span>';
        }).catch(function (e) { if (msg) msg.innerHTML = '<span style="color:#b91c1c">' + esc(e.message) + '</span>'; });
      };
      inp.onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); inp.blur(); } };
    });
  };
})();
