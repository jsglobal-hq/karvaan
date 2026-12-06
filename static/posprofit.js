/* Karvaan v15w - Counter profit, item by item (POS > Profit detail).
   Each item sold at the counters with qty, sale, cost, profit and margin (returns taken off). Marks: no cost (kept out of the profit),
   loss, margin too high (check the purchase price), margin very low. An item opens to its bills. Counter summary: the profit counts
   only the lines with a cost; the sale without a cost is shown apart, with a link here. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function f0(n) { n = +n || 0; return n.toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function f2(n) { n = +n || 0; return n.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function iso(d) { return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function now() { return W.pkNow ? W.pkNow() : new Date(); }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }

  var st = D.createElement('style');
  st.textContent =
    '.pp{max-width:1250px}.pp .row{align-items:flex-end;flex-wrap:wrap;gap:8px}' +
    '.pp-kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin:12px 0}.pp-kpi div{border:1px solid #cbd5e1;border-radius:10px;padding:10px 12px;background:#fff}' +
    '.pp-kpi span{display:block;font-size:12.5px;color:#475569}.pp-kpi b{display:block;font-size:21px;color:#1f3a5f}.pp-kpi small{display:block;color:#64748b;font-size:11.5px;margin-top:2px}' +
    '.pp-kpi .g b{color:#15803d}.pp-kpi .o{border-color:#f59e0b;background:#fffbeb}.pp-kpi .o b{color:#b45309}.pp-kpi .r{border-color:#fca5a5;background:#fef2f2}.pp-kpi .r b{color:#b91c1c}' +
    '.pp-chips{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 10px}.pp-chips button{border:1px solid #cbd5e1;background:#fff;color:#1f3a5f;border-radius:16px;padding:5px 12px;font-size:13px;cursor:pointer}' +
    '.pp-chips button.on{background:#1f3a5f;color:#fff;border-color:#1f3a5f}' +
    '.pp table{width:100%;border-collapse:collapse;font-size:13.5px}.pp th{background:#f1f5f9;text-align:left;padding:6px 7px;font-size:12px;border-bottom:2px solid #cbd5e1;white-space:nowrap}' +
    '.pp td{padding:6px 7px;border-bottom:1px solid #e2e8f0;vertical-align:top}.pp .n{text-align:right;white-space:nowrap}.pp tr.it{cursor:pointer}.pp tr.it:hover td{background:#f8fafc}' +
    '.pp tr.tot td{font-weight:800;background:#f1f5f9;border-top:2px solid #1f3a5f}.pp .neg{color:#b91c1c;font-weight:700}.pp .pos{color:#15803d}' +
    '.pp .tag{display:inline-block;font-size:11px;font-weight:700;border-radius:10px;padding:1px 8px;white-space:nowrap}' +
    '.pp .t-nocost{background:#fef3c7;color:#92400e}.pp .t-loss{background:#fee2e2;color:#b91c1c}.pp .t-high{background:#ede9fe;color:#5b21b6}.pp .t-low{background:#e0f2fe;color:#075985}.pp .t-ok{background:#dcfce7;color:#166534}.pp .t-return{background:#f1f5f9;color:#334155}' +
    '.pp tr.sub td{background:#fbfdff;font-size:12.5px;color:#334155;padding-top:0}.pp tr.sub table{margin:4px 0 8px;background:#fff;border:1px solid #e2e8f0}' +
    '.pp .note{color:#475569;font-size:12.5px;margin:6px 0}.pp .warn{background:#fffbeb;border:1px solid #f59e0b;border-radius:8px;padding:8px 10px;margin:8px 0;color:#78350f;font-size:13px}' +
    '@media print{.pp .noprint,.pp-chips{display:none!important}.pp table{font-size:11px}.pp td,.pp th{padding:3px 4px}.pp-kpi div{padding:4px 6px}.pp-kpi b{font-size:15px}}';
  D.head.appendChild(st);

  var TAG = {nocost: ['Cost nahi', 'Purchase cost ERP mein nahi: is ki sale profit mein nahi gini'], loss: ['Nuqsan', 'Cost se kam pe bika'],
    high: ['Margin bohat zyada', 'Margin 30% se upar: purchase price check karein (piece / carton)'], low: ['Margin kam', 'Margin 2% se kam'], ok: ['Theek', ''],
    'return': ['Sirf wapsi', 'In dino mein sirf wapas aaya (sale pehle ki thi)']};
  var SHOW = [['all', 'Sab items'], ['top', 'Sab se zyada profit'], ['bottom', 'Sab se kam profit'], ['loss', 'Nuqsan'], ['nocost', 'Cost nahi (ghalat profit)'], ['high', 'Margin bohat zyada'], ['low', 'Margin kam']];
  var S = {from: '', to: '', counter: '', user: '', show: 'all', q: '', open: {}, d: null, bills: {}};

  W.SCREENS.posprofit = async function (arg) {
    var t = iso(now());
    if (typeof arg === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(arg)) S.from = S.to = arg;
    else { S.from = S.from || t; S.to = S.to || t; }
    $('main').innerHTML = '<h2>Profit detail (item-wise)</h2><div class="card pp"><div class="row noprint">' +
      '<label>From<input id="ppf" type="date" value="' + esc(S.from) + '"></label><label>To<input id="ppt" type="date" value="' + esc(S.to) + '"></label>' +
      '<label>Counter<select id="ppc"><option value="">Dono counter</option><option value="retail">Retail</option><option value="wholesale">Wholesale</option></select></label>' +
      '<label>Cashier<select id="ppu"><option value="">Sab cashier</option></select></label>' +
      '<button id="ppg" type="button">Show</button><button type="button" class="sec2" id="ppy">Kal</button><button type="button" class="sec2" id="ppn">Aaj</button>' +
      '<button type="button" class="sec2" id="ppm">Is mahine</button><button type="button" class="sec2" onclick="window.print()">Print / PDF</button><button type="button" class="sec2" id="ppx">Excel (CSV)</button></div>' +
      '<div id="ppr"><p class="muted">Loading...</p></div></div>';
    $('ppc').value = S.counter;
    function go() { S.from = $('ppf').value || t; S.to = $('ppt').value || S.from; S.counter = $('ppc').value; S.user = $('ppu').value; S.open = {}; S.bills = {}; return run(); }
    $('ppg').onclick = go;
    $('ppn').onclick = function () { $('ppf').value = $('ppt').value = t; go(); };
    $('ppy').onclick = function () { var y = iso(new Date(now().getTime() - 864e5)); $('ppf').value = $('ppt').value = y; go(); };
    $('ppm').onclick = function () { $('ppf').value = t.slice(0, 8) + '01'; $('ppt').value = t; go(); };
    $('ppc').onchange = go; $('ppu').onchange = go;
    $('ppx').onclick = csv;
    await run();
  };

  function qs() { return 'from=' + S.from + '&to=' + S.to + '&counter=' + encodeURIComponent(S.counter) + '&user=' + encodeURIComponent(S.user); }

  async function run() {
    var box = $('ppr'); if (!box) return;
    try { S.d = await get('/api/posprofit?' + qs()); } catch (e) { if (!e.stale) box.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    var u = $('ppu');
    if (u) { var keep = S.user; u.innerHTML = '<option value="">Sab cashier</option>' + S.d.users.map(function (x) { return '<option>' + esc(x) + '</option>'; }).join(''); u.value = keep; }
    draw();
  }

  function pick() {
    var rows = S.d.rows.slice(), q = S.q.toLowerCase();
    if (q) rows = rows.filter(function (r) { return r.item.toLowerCase().indexOf(q) >= 0; });
    var sh = S.show;
    if (sh === 'top') rows = rows.filter(function (r) { return r.profit > 0; }).sort(function (a, b) { return b.profit - a.profit; }).slice(0, 50);
    else if (sh === 'bottom') rows = rows.filter(function (r) { return r.sale_known > 0; }).sort(function (a, b) { return a.profit - b.profit; }).slice(0, 50);
    else if (sh === 'nocost') rows = rows.filter(function (r) { return r.sale_nocost; }).sort(function (a, b) { return b.sale_nocost - a.sale_nocost; });
    else if (sh !== 'all') rows = rows.filter(function (r) { return r.status === sh; });
    if (sh === 'loss') rows.sort(function (a, b) { return a.profit - b.profit; });
    if (sh === 'high') rows.sort(function (a, b) { return (b.margin || 0) - (a.margin || 0); });
    return rows;
  }

  function draw() {
    var d = S.d, T = d.totals, box = $('ppr'); if (!box) return;
    var per = dmy(d.from) + (d.to !== d.from ? ' to ' + dmy(d.to) : '');
    var k = function (cls, l, v, sm) { return '<div class="' + cls + '"><span>' + l + '</span><b>' + v + '</b>' + (sm ? '<small>' + sm + '</small>' : '') + '</div>'; };
    var h = '<div class="note"><b>' + esc(per) + '</b>' + (d.counter ? ' &middot; ' + esc(d.counter === 'retail' ? 'Retail counter' : 'Wholesale counter') : '') + (d.user ? ' &middot; ' + esc(d.user) : '') +
      ' &middot; ' + T.bills + ' bills &middot; ' + T.items + ' items.' + (T.ret_sale ? ' Counter wapsi minus ki gayi hai: Rs ' + f0(-T.ret_sale) + ' (profit pe asar Rs ' + f0(T.ret_profit) + ').' : '') + '</div>';
    h += '<div class="pp-kpi">' + k('', 'Kul sale', 'Rs ' + f0(T.sale), T.lines + ' lines') +
      k('', 'Cost (jin items ka cost pata hai)', 'Rs ' + f0(T.cost), 'Sale in items ki: Rs ' + f0(T.sale_known)) +
      k('g', 'Asal profit', 'Rs ' + f0(T.profit), T.margin != null ? 'Margin ' + T.margin + '%' : '') +
      k(T.sale_nocost ? 'o' : '', 'Cost nahi pata (profit mein nahi)', 'Rs ' + f0(T.sale_nocost), T.items_nocost + ' items, ' + T.lines_nocost + ' lines') +
      k(T.items_loss ? 'r' : '', 'Cost se kam pe bika (nuqsan)', T.items_loss ? 'Rs ' + f0(-T.loss) : '0', T.items_loss + ' items') +
      k(T.items_high ? 'o' : '', 'Margin 30% se zyada', String(T.items_high), 'purchase price check karein') + '</div>';
    if (T.sale_nocost) h += '<div class="warn">Pehle yahan profit <b>Rs ' + f0(T.profit_old) + '</b> dikhta tha. Is mein <b>Rs ' + f0(T.sale_nocost) + '</b> un items ki poori sale thi jin ka purchase cost ERP mein nahi (cost 0), ' +
      'is liye wo poori raqam profit ban jaati thi. Asal profit <b>Rs ' + f0(T.profit) + '</b> hai. In items ki purchase / opening stock entry hone ke baad un ka profit bhi sahi gina jayega.</div>';
    h += '<div class="pp-chips noprint">' + SHOW.map(function (s) {
      var n = s[0] === 'all' ? d.rows.length : s[0] === 'nocost' ? d.rows.filter(function (r) { return r.sale_nocost; }).length : s[0] === 'top' || s[0] === 'bottom' ? '' : (d.counts[s[0]] || 0);
      return '<button type="button" data-sh="' + s[0] + '" class="' + (S.show === s[0] ? 'on' : '') + '">' + esc(s[1]) + (n !== '' ? ' (' + n + ')' : '') + '</button>'; }).join('') +
      '<input id="ppq" placeholder="Item dhoondein..." value="' + esc(S.q) + '" style="margin-left:auto;min-width:200px"></div>';
    var rows = pick();
    h += '<div style="overflow-x:auto"><table><tr><th>#</th><th>Item</th><th class="n">Qty</th><th class="n">Bills</th><th class="n">Sale rate (avg)</th><th class="n">Cost rate (avg)</th>' +
      '<th class="n">Sale</th><th class="n">Cost</th><th class="n">Profit</th><th class="n">Margin</th><th>Status</th></tr>';
    var ts = 0, tc = 0, tp = 0, tn = 0;
    rows.forEach(function (r, i) {
      ts += r.sale; tc += r.cost; tp += r.profit; tn += r.sale_nocost;
      var tg = TAG[r.status] || TAG.ok;
      h += '<tr class="it" data-i="' + r.item_id + '"><td>' + (i + 1) + '</td><td><b>' + esc(r.item) + '</b>' + (r.sale_nocost && r.sale_known ? '<br><small class="muted">Rs ' + f0(r.sale_nocost) + ' ki sale bina cost ke</small>' : '') + '</td>' +
        '<td class="n">' + f0(r.qty) + ' ' + esc(r.unit) + '</td><td class="n">' + r.bills + '</td><td class="n">' + (r.rate != null ? f2(r.rate) : '') + '</td><td class="n">' + (r.cost_rate != null ? f2(r.cost_rate) : '<span class="neg">nahi</span>') + '</td>' +
        '<td class="n">' + f0(r.sale) + '</td><td class="n">' + (r.sale_known ? f0(r.cost) : '-') + '</td><td class="n ' + (r.profit < 0 ? 'neg' : 'pos') + '">' + (r.sale_known ? f0(r.profit) : '-') + '</td>' +
        '<td class="n' + (r.margin != null && r.margin < 0 ? ' neg' : '') + '">' + (r.margin != null ? r.margin + '%' : '') + '</td><td><span class="tag t-' + r.status + '" title="' + esc(tg[1]) + '">' + esc(tg[0]) + '</span>' +
        (r.loss_lines && r.status !== 'loss' ? ' <span class="tag t-loss">' + r.loss_lines + ' bill nuqsan</span>' : '') + '</td></tr>';
      if (S.open[r.item_id]) h += '<tr class="sub"><td></td><td colspan="10" id="ppb' + r.item_id + '">' + bills(r.item_id) + '</td></tr>';
    });
    h += '<tr class="tot"><td></td><td>Total (' + rows.length + ' items)</td><td></td><td></td><td></td><td></td><td class="n">' + f0(ts) + '</td><td class="n">' + f0(tc) + '</td><td class="n">' + f0(tp) + '</td><td></td><td>' +
      (tn ? 'bina cost: Rs ' + f0(tn) : '') + '</td></tr></table></div>';
    h += '<p class="note">Item pe click karein: us ke saare bills khul jayenge (bill no, waqt, cashier, rate, cost, profit). Cost = maal nikalte waqt ka average purchase cost (stock na ho to aakhri purchase rate). ' +
      'Jin items ka cost nahi, un ki sale profit mein nahi gini. Margin 30% se zyada ho to aksar purchase price ghalat hota hai (piece ki jagah carton ka, ya ulta).</p>';
    box.innerHTML = h;
    box.querySelectorAll('[data-sh]').forEach(function (b) { b.onclick = function () { S.show = b.getAttribute('data-sh'); draw(); }; });
    var q = $('ppq'); if (q) q.oninput = function () { S.q = q.value; var p = q.selectionStart; draw(); var q2 = $('ppq'); if (q2) { q2.focus(); try { q2.setSelectionRange(p, p); } catch (x) {} } };
    box.querySelectorAll('tr.it').forEach(function (tr) { tr.onclick = function () { var i = +tr.getAttribute('data-i'); S.open[i] = !S.open[i]; draw(); if (S.open[i] && !S.bills[i]) loadBills(i); }; });
  }

  function bills(i) {
    var b = S.bills[i];
    if (!b) return '<span class="muted">Loading bills...</span>';
    return '<table><tr><th>Bill</th><th>Date</th><th>Waqt</th><th>Cashier</th><th>Counter</th><th class="n">Qty</th><th class="n">Sale rate</th><th class="n">Cost rate</th><th class="n">Sale</th><th class="n">Profit</th><th></th></tr>' +
      b.map(function (x) {
        return '<tr><td><b>' + esc(x.bill) + '</b>' + (x.kind === 'Return' ? ' <span class="tag t-low">wapsi</span>' : '') + '</td><td>' + esc(dmy(x.date)) + '</td><td>' + esc(x.time) + '</td><td>' + esc(x.by) + '</td><td>' + esc(x.counter) + '</td>' +
          '<td class="n">' + f0(x.qty) + '</td><td class="n">' + (x.rate != null ? f2(x.rate) : '') + '</td><td class="n">' + (x.cost_rate != null ? f2(x.cost_rate) : '<span class="neg">nahi</span>') + '</td>' +
          '<td class="n">' + f0(x.sale) + '</td><td class="n ' + (x.profit != null && x.profit < 0 ? 'neg' : 'pos') + '">' + (x.profit != null ? f0(x.profit) : '-') + '</td>' +
          '<td>' + (x.flag ? '<span class="tag t-' + x.flag + '">' + esc(TAG[x.flag][0]) + '</span>' : '') + '</td></tr>';
      }).join('') + '</table>';
  }

  async function loadBills(i) {
    try { var r = await get('/api/posprofit/item?' + qs() + '&item_id=' + i); S.bills[i] = r.rows; } catch (e) { if (e.stale) return; S.bills[i] = []; }
    var c = $('ppb' + i); if (c) c.innerHTML = bills(i);
  }

  function csv() {
    if (!S.d) return;
    var out = [['Item', 'Unit', 'Qty', 'Bills', 'Sale rate avg', 'Cost rate avg', 'Sale', 'Cost', 'Profit', 'Margin %', 'Sale without cost', 'Status']];
    pick().forEach(function (r) { out.push([r.item, r.unit, r.qty, r.bills, r.rate, r.cost_rate, r.sale, r.cost, r.profit, r.margin, r.sale_nocost, (TAG[r.status] || TAG.ok)[0]]); });
    var T = S.d.totals;
    out.push(['TOTAL', '', '', T.bills, '', '', T.sale, T.cost, T.profit, T.margin, T.sale_nocost, '']);
    var txt = out.map(function (a) { return a.map(function (v) { v = v == null ? '' : String(v); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(','); }).join('\n');
    var a = D.createElement('a'); a.href = URL.createObjectURL(new Blob(['﻿' + txt], {type: 'text/csv'})); a.download = 'profit_' + S.from + (S.to !== S.from ? '_' + S.to : '') + '.csv';
    D.body.appendChild(a); a.click(); setTimeout(function () { a.remove(); }, 500);
  }

  /* Counter summary: the profit without the sale that has no cost, and a link here */
  var mo = null;
  function hookSummary() {
    var r = $('psr'); if (!r || r._pp) return; r._pp = 1;
    mo = new MutationObserver(function () { if (!$('ppsum') && r.querySelector('.cards')) addSum(); });
    mo.observe(r, {childList: true});
    if (r.querySelector('.cards')) addSum();
  }
  async function addSum() {
    var r = $('psr'), day = $('psd') ? $('psd').value : iso(now());
    if (!r || $('ppsum')) return;
    var mark = D.createElement('div'); mark.id = 'ppsum'; r.insertBefore(mark, r.firstChild.nextSibling);
    var s; try { s = await get('/api/counter/summary?date=' + day); } catch (e) { return; }
    if (s.profit === undefined) { mark.remove(); return; }
    r.querySelectorAll('.stat').forEach(function (x) { var sp = x.querySelector('span'); if (sp && /Profit on these bills/.test(sp.textContent)) sp.textContent = 'Profit (jin items ka cost pata hai)'; });
    mark.innerHTML = (s.sale_nocost ? '<div class="msg" style="background:#fffbeb;border:1px solid #f59e0b;color:#78350f;margin:8px 0">Rs <b>' + f0(s.sale_nocost) + '</b> ki sale (' + s.items_nocost + ' items) ka purchase cost ERP mein nahi, is liye wo profit mein nahi gini. ' +
      (s.loss ? 'Cost se kam pe bike items ka nuqsan: Rs <b>' + f0(-s.loss) + '</b>. ' : '') + '</div>' : (s.loss ? '<div class="msg" style="margin:8px 0">Cost se kam pe bike items ka nuqsan: Rs <b>' + f0(-s.loss) + '</b>.</div>' : '')) +
      '<p style="margin:6px 0 10px"><button type="button" id="ppgo">Item-wise profit detail dekhein</button></p>';
    $('ppgo').onclick = function () { W.go('posprofit', day); };
  }
  var oldSum = W.SCREENS.possum;
  if (typeof oldSum === 'function' && !oldSum._v15w) {
    W.SCREENS.possum = async function () { var p = oldSum.apply(this, arguments); setTimeout(hookSummary, 0); try { return await p; } finally { hookSummary(); } };
    W.SCREENS.possum._v15w = true;
  }

  /* menu: POS > Profit detail (item-wise), after Counter summary */
  var MN = W.MENU, pg = (Array.isArray(MN) ? MN : []).filter(function (g) { return g.k === 'pos'; })[0];
  if (pg && !pg.items.some(function (x) { return x[1] === 'posprofit'; })) {
    var at = pg.items.findIndex(function (x) { return x[1] === 'possum'; });
    pg.items.splice(at < 0 ? pg.items.length : at + 1, 0, ['Profit detail (item-wise)', 'posprofit', '', 'reports']);
  }
  if (W.SEARCH_WORDS && typeof W.SEARCH_WORDS === 'object') W.SEARCH_WORDS['posprofit|'] = 'profit munafa item wise counter pos nuqsan margin';
})();
