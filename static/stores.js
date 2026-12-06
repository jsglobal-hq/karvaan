/* Karvaan - multi-store and franchise: stores, store-by-store performance, franchise royalty and marketing fees.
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
  function fm(n) { return typeof W.fm === 'function' ? W.fm(n) : String(n); }
  function today() { return typeof W.today === 'function' ? W.today() : new Date().toISOString().slice(0, 10); }
  function msg(el, t, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>'; }
  function head(t, sub) { return '<h2>' + esc(t) + '</h2>' + (sub ? '<p class="muted" style="margin-top:-6px">' + esc(sub) + '</p>' : ''); }
  function pct(v) { return v == null ? '' : v + '%'; }
  function css() {
    if ($('storecss')) return;
    var s = D.createElement('style'); s.id = 'storecss';
    s.textContent = '.st-form{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end}.st-form label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:#475569}' +
      '.st-form input{min-width:110px}.st-kpi{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px;margin:6px 0 12px}' +
      '.st-kpi div{border:1px solid #e2e8f0;border-radius:12px;padding:10px 12px;background:#fff}.st-kpi span{display:block;color:#64748b;font-size:12px}.st-kpi b{font-size:20px}' +
      '.st-bar{height:8px;border-radius:4px;background:#f1f5f9;min-width:80px}.st-bar i{display:block;height:100%;border-radius:4px;background:#6366f1}' +
      '.st-up{color:#166534}.st-dn{color:#b91c1c}';
    D.head.appendChild(s);
  }
  function range(key) { return W[key] || {from: today().slice(0, 8) + '01', to: today()}; }

  /* ---------- menu ---------- */
  if (W.IC && !W.IC.stores) W.IC.stores = 'M3 9l2-5h14l2 5M3 9h18v11H3zM3 9c0 1.7 1.3 3 3 3s3-1.3 3-3c0 1.7 1.3 3 3 3s3-1.3 3-3c0 1.7 1.3 3 3 3s3-1.3 3-3M10 20v-5h4v5';
  if (Array.isArray(W.MENU) && !W.MENU.some(function (g) { return g.k === 'stores'; })) {
    var at = W.MENU.findIndex(function (g) { return g.k === 'rep'; });
    W.MENU.splice(at < 0 ? W.MENU.length : at, 0, {k: 'stores', t: 'Stores', items: [
      ['sec', 'Multi-store'], ['Store performance', 'storeperf', '', 'reports'], ['Stores', 'stores', '', 'view'],
      ['sec', 'Franchise'], ['Royalty and marketing fees', 'storefees', '', 'reports']]});
  }

  /* ---------- stores ---------- */
  W.SCREENS.stores = async function (arg) {
    css(); var m = $('main'), T = 'Stores';
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var ss, gds; try { ss = await get('/api/stores'); gds = await get('/api/godowns'); } catch (e) { msg(m, e.message); return; }
    var s = ss.filter(function (x) { return x.id == arg; })[0] || {name: '', manager: '', phone: '', address: '', royalty_pct: 0, marketing_pct: 0, active: 1};
    var used = ss.map(function (x) { return x.godown_id; });
    m.innerHTML = head(T, 'Each store is a warehouse. Its sales, POS bills and returns are counted for the store automatically.') +
      '<div class="card">' + (ss.length ? W.table([{h: 'Store', raw: 1, f: function (r) { return '<a href="#" onclick="go(\'stores\',' + r.id + ');return false">' + esc(r.name) + '</a>' + (r.active ? '' : ' <span class="muted">(closed)</span>'); }},
        {h: 'Warehouse', k: 'warehouse'}, {h: 'Manager', k: 'manager'}, {h: 'Phone', k: 'phone'}, {h: 'Royalty', r: 1, f: function (r) { return pct(r.royalty_pct); }},
        {h: 'Marketing', r: 1, f: function (r) { return pct(r.marketing_pct); }}], ss) : '<p>No stores yet. Add your first store below.</p>') + '</div>' +
      (can('master') ? '<div class="card"><h3>' + (s.id ? 'Edit store: <span>' + esc(s.name) + '</span>' : 'Add a store') + '</h3><div class="st-form">' +
        '<label>Store name<input id="snm" value="' + esc(s.name) + '" placeholder="Downtown"></label>' +
        (s.id ? '' : '<label>Warehouse<select id="sgd"><option value="new">New warehouse with the store name</option>' + gds.filter(function (g) { return used.indexOf(g.id) < 0; })
          .map(function (g) { return '<option value="' + g.id + '">' + esc(g.name) + '</option>'; }).join('') + '</select></label>') +
        '<label>Manager<input id="smg" value="' + esc(s.manager) + '"></label><label>Phone<input id="sph" value="' + esc(s.phone) + '"></label>' +
        '<label>Address<input id="sad" value="' + esc(s.address) + '" style="min-width:220px"></label>' +
        '<label>Royalty % (franchise)<input id="sry" value="' + (s.royalty_pct || 0) + '" inputmode="decimal"></label>' +
        '<label>Marketing fund %<input id="smk" value="' + (s.marketing_pct || 0) + '" inputmode="decimal"></label>' +
        (s.id ? '<label><span><input type="checkbox" id="sac"' + (s.active ? ' checked' : '') + '> Store is open</span></label>' : '') +
        '<button id="ssv">Save store</button>' + (s.id ? '<button class="sec2" onclick="go(\'stores\')">New store</button>' : '') + '</div><div id="smsg"></div></div>' : '');
    if ($('ssv')) $('ssv').onclick = async function () {
      try {
        var r = await post('/api/stores', {id: s.id || null, name: $('snm').value, godown_id: $('sgd') ? $('sgd').value : null, manager: $('smg').value, phone: $('sph').value,
          address: $('sad').value, royalty_pct: $('sry').value, marketing_pct: $('smk').value, active: $('sac') ? ($('sac').checked ? 1 : 0) : 1});
        await W.SCREENS.stores(r.id); msg($('smsg'), 'Store saved.', 1);
      } catch (e) { msg($('smsg'), e.message); }
    };
  };

  /* ---------- performance ---------- */
  W.SCREENS.storeperf = async function () {
    css(); var m = $('main'), T = 'Store performance', f = range('_stperf');
    m.innerHTML = head(T, 'Net sales, cost and gross profit of each store, compared with the period just before.') +
      '<div class="card noprint"><div class="st-form"><label>From<input id="spf" type="date" value="' + f.from + '"></label><label>To<input id="spt" type="date" value="' + f.to + '"></label>' +
      '<button id="spb">Show</button></div></div><div id="spr"><p class="muted">Loading...</p></div>';
    $('spb').onclick = function () { W._stperf = {from: $('spf').value, to: $('spt').value}; W.SCREENS.storeperf(); };
    var d; try { d = await get('/api/stores/performance?from=' + f.from + '&to=' + f.to); } catch (e) { msg($('spr'), e.message); return; }
    if (!d.rows.length) { $('spr').innerHTML = '<div class="card"><p>No stores yet.</p>' + (can('master') ? '<button onclick="go(\'stores\')">Add stores</button>' : '') + '</div>'; return; }
    var t = d.total, best = d.rows.slice().sort(function (a, b) { return b.net_sales - a.net_sales; })[0];
    var cols = [{h: 'Store', k: 'store'}, {h: 'Net sales', r: 1, k: 'net_sales', f: function (r) { return fm(r.net_sales); }},
      {h: 'Share', raw: 1, k: 'share', f: function (r) { return '<div class="st-bar" title="' + r.share + '%"><i style="width:' + Math.max(0, Math.min(100, r.share)) + '%"></i></div>'; }},
      {h: 'vs before', r: 1, raw: 1, k: 'growth', f: function (r) { return r.growth == null ? '' : '<span class="' + (r.growth < 0 ? 'st-dn' : 'st-up') + '">' + (r.growth > 0 ? '+' : '') + r.growth + '%</span>'; }},
      {h: 'Cost of goods', r: 1, k: 'cost', f: function (r) { return fm(r.cost); }}, {h: 'Gross profit', r: 1, k: 'gross_profit', f: function (r) { return fm(r.gross_profit); }},
      {h: 'GP %', r: 1, k: 'gp_pct', f: function (r) { return pct(r.gp_pct); }}, {h: 'Tickets', r: 1, k: 'tickets'},
      {h: 'Avg ticket', r: 1, k: 'avg_ticket', f: function (r) { return fm(r.avg_ticket); }}, {h: 'Returns', r: 1, k: 'returns', f: function (r) { return fm(r.returns); }}];
    $('spr').innerHTML = '<div class="st-kpi"><div><span>Net sales, all stores</span><b>' + fm(t.net_sales) + '</b></div><div><span>Gross profit</span><b>' + fm(t.gross_profit) +
      '</b> <small>' + pct(t.gp_pct) + '</small></div><div><span>Tickets</span><b>' + t.tickets + '</b></div><div><span>Average ticket</span><b>' + fm(t.avg_ticket) +
      '</b></div><div><span>Top store</span><b style="font-size:16px">' + esc(best.store) + '</b></div></div>' +
      '<div class="card">' + W.table(cols, d.rows, {foot: ['Total', fm(t.net_sales), '', '', fm(t.cost), fm(t.gross_profit), pct(t.gp_pct), t.tickets, fm(t.avg_ticket), fm(t.returns)]}) +
      (W.tools ? W.tools('store-performance.csv', cols, d.rows) : '') + '</div>';
  };

  /* ---------- franchise fees ---------- */
  W.SCREENS.storefees = async function () {
    css(); var m = $('main'), T = 'Royalty and marketing fees', f = range('_stfee');
    m.innerHTML = head(T, 'For franchisees: the fees owed to the brand, worked out from each store\'s net sales.') +
      '<div class="card noprint"><div class="st-form"><label>From<input id="sff" type="date" value="' + f.from + '"></label><label>To<input id="sft" type="date" value="' + f.to + '"></label>' +
      '<button id="sfb">Show</button></div></div><div id="sfr"><p class="muted">Loading...</p></div>';
    $('sfb').onclick = function () { W._stfee = {from: $('sff').value, to: $('sft').value}; W.SCREENS.storefees(); };
    var d, h; try { d = await get('/api/stores/performance?from=' + f.from + '&to=' + f.to); h = await get('/api/stores/fees'); } catch (e) { msg($('sfr'), e.message); return; }
    var rows = d.rows.filter(function (r) { return r.royalty_pct || r.marketing_pct; });
    var open = rows.filter(function (r) { return !r.posted && (r.royalty || r.marketing); });
    $('sfr').innerHTML = '<div class="card">' + (rows.length ? W.table([{h: 'Store', k: 'store'}, {h: 'Net sales', r: 1, f: function (r) { return fm(r.net_sales); }},
        {h: 'Royalty', r: 1, f: function (r) { return fm(r.royalty) + ' (' + r.royalty_pct + '%)'; }}, {h: 'Marketing fund', r: 1, f: function (r) { return fm(r.marketing) + ' (' + r.marketing_pct + '%)'; }},
        {h: 'Total fees', r: 1, f: function (r) { return fm(Math.round((r.royalty + r.marketing) * 100) / 100); }}, {h: 'Posted', f: function (r) { return r.posted ? 'Yes' : ''; }}], rows,
        {foot: ['Total', fm(d.total.net_sales), fm(d.total.royalty), fm(d.total.marketing), fm(Math.round((d.total.royalty + d.total.marketing) * 100) / 100), '']}) :
        '<p>No store has royalty or marketing rates. Set them in Stores.</p>') +
      (open.length && can('post') ? '<p>Posting makes one journal entry per store: Franchise Royalty and Franchise Marketing Fund (expenses) against Franchise Fees Payable.</p>' +
        '<button id="sfp">Post fees for these dates</button>' : '') + '<div id="sfm"></div></div>' +
      '<div class="card"><h3>Posted fees</h3>' + (h.length ? W.table([{h: 'Store', k: 'store'}, {h: 'From', k: 'dfrom'}, {h: 'To', k: 'dto'},
        {h: 'Net sales', r: 1, f: function (r) { return fm(r.net_sales); }}, {h: 'Royalty', r: 1, f: function (r) { return fm(r.royalty); }},
        {h: 'Marketing', r: 1, f: function (r) { return fm(r.marketing); }}, {h: 'Entry', k: 'entry'}], h) : '<p class="muted">Nothing posted yet.</p>') + '</div>';
    if ($('sfp')) $('sfp').onclick = async function () {
      this.disabled = true;
      try {
        var r = await post('/api/stores/fees', {from: f.from, to: f.to});
        await W.SCREENS.storefees(); msg($('sfm'), 'Posted: ' + r.map(function (x) { return x.store + ' ' + x.entry; }).join(', '), 1);
      } catch (e) { this.disabled = false; msg($('sfm'), e.message); }
    };
  };
})();
