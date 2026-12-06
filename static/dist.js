/* Karvaan - distribution: delivery routes, the daily route sheet with collections, and van sales.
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
  function fq(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function fm(n) { return typeof W.fm === 'function' ? W.fm(n) : fq(n); }
  function today() { return typeof W.today === 'function' ? W.today() : new Date().toISOString().slice(0, 10); }
  function msg(el, t, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>'; }
  function head(t, sub) { return '<h2>' + esc(t) + '</h2>' + (sub ? '<p class="muted" style="margin-top:-6px">' + esc(sub) + '</p>' : ''); }
  var DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  var STATUS = [['visited', 'Visited'], ['order', 'Took an order'], ['no_order', 'No order'], ['closed', 'Shop closed'], ['skipped', 'Skipped']];
  function css() {
    if ($('distcss')) return;
    var s = D.createElement('style'); s.id = 'distcss';
    s.textContent = '.ds-form{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end}.ds-form label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:#475569}' +
      '.ds-days label{display:inline-flex;flex-direction:row;align-items:center;gap:4px;margin-right:8px;font-size:13px;color:#0f172a}' +
      '.ds-stops{margin:8px 0;padding:0;list-style:none;counter-reset:s}.ds-stops li{display:flex;gap:8px;align-items:center;padding:6px 8px;border:1px solid #e2e8f0;border-radius:8px;margin:4px 0;background:#fff}' +
      '.ds-stops li:before{counter-increment:s;content:counter(s);font-weight:800;color:#1e40af;min-width:22px}.ds-stops li span{flex:1}.ds-stops a{cursor:pointer;color:#475569;text-decoration:none;padding:0 4px}' +
      '.ds-rt{border:1px solid #e2e8f0;border-radius:12px;padding:12px 14px;margin:8px 0;background:#fff;display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center}' +
      '.ds-rt .nm{font-weight:800;font-size:16px;min-width:160px}.ds-rt .sb{color:#64748b;font-size:12.5px}.ds-rt .bt{margin-left:auto;display:flex;gap:6px;flex-wrap:wrap}' +
      '.ds-chip{display:inline-block;padding:1px 8px;border-radius:9px;font-size:12px;font-weight:700;background:#dcfce7;color:#166534}.ds-chip.n{background:#f1f5f9;color:#475569}' +
      '.ds-rec{background:#f8fafc;border-top:1px dashed #cbd5e1}.ds-lines input{width:90px}';
    D.head.appendChild(s);
  }
  async function customers() { try { return (await get('/api/parties')).filter(function (p) { return p.kind === 'customer'; }); } catch (e) { return []; } }

  /* ---------- menu ---------- */
  if (W.IC && !W.IC.dist) W.IC.dist = 'M2 6h11v9H2zM13 9h4l3 3v3h-7M6 18a2 2 0 100-4 2 2 0 000 4zM17 18a2 2 0 100-4 2 2 0 000 4z';
  if (Array.isArray(W.MENU) && !W.MENU.some(function (g) { return g.k === 'dist'; })) {
    var at = W.MENU.findIndex(function (g) { return g.k === 'stk'; });
    W.MENU.splice(at < 0 ? W.MENU.length : at, 0, {k: 'dist', t: 'Distribution', items: [
      ['sec', 'Routes'], ["Today's routes (route sheets)", 'routes', '', 'view'], ['Set up routes and stops', 'routeedit', '', 'master'],
      ['sec', 'Vans'], ['Van stock, load and sell', 'vans', '', 'view'], ['sec', 'Reports'], ['Route performance', 'routesum', '', 'reports']]});
  }

  /* ---------- routes list ---------- */
  W.SCREENS.routes = async function () {
    css(); var m = $('main'), T = "Today's routes";
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var rs; try { rs = (await get('/api/dist/routes')).filter(function (r) { return r.active; }); } catch (e) { msg(m, e.message); return; }
    var dn = DAYS[(new Date(today() + 'T12:00:00').getDay() + 6) % 7];
    if (!rs.length) {
      m.innerHTML = head(T, 'Group your customers into delivery routes, then print a route sheet each day.') + '<div class="card"><p>No routes yet.</p>' +
        (can('master') ? '<button onclick="go(\'routeedit\')">Set up the first route</button>' : '') + '</div>';
      return;
    }
    rs.sort(function (a, b) { return (b.days.indexOf(dn) >= 0) - (a.days.indexOf(dn) >= 0); });
    m.innerHTML = head(T, 'Routes that run today come first.') + rs.map(function (r) {
      var on = !r.days || r.days.indexOf(dn) >= 0;
      return '<div class="ds-rt"><div class="nm">' + esc(r.name) + '</div><div><span class="ds-chip' + (on ? '' : ' n') + '">' + esc(r.days ? r.days.split(',').join(' · ') : 'Any day') + '</span></div>' +
        '<div class="sb">' + r.stops.length + ' stops' + (r.salesman ? ' &middot; ' + esc(r.salesman) : '') + (r.vehicle ? ' &middot; ' + esc(r.vehicle) : '') + '</div>' +
        '<div class="bt"><button onclick="go(\'routesheet\',' + r.id + ')">Route sheet</button><button class="sec2" onclick="go(\'vans\',' + r.id + ')">Van</button>' +
        (can('master') ? '<button class="sec2" onclick="go(\'routeedit\',' + r.id + ')">Edit</button>' : '') + '</div></div>';
    }).join('');
  };

  /* ---------- route editor ---------- */
  W.SCREENS.routeedit = async function (arg) {
    css(); var m = $('main'), T = 'Set up routes and stops';
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var rs, cs; try { rs = await get('/api/dist/routes'); cs = await customers(); } catch (e) { msg(m, e.message); return; }
    var r = rs.filter(function (x) { return x.id == arg; })[0] || {name: '', days: '', salesman: '', vehicle: '', stops: [], active: 1};
    var stops = r.stops.map(function (s) { return s.id; });
    function nameOf(id) { var c = cs.filter(function (x) { return x.id == id; })[0]; return c ? c.name + (c.city ? ' (' + c.city + ')' : '') : '#' + id; }
    m.innerHTML = head(T, 'A route is a list of customers visited in order, on set days.') +
      '<div class="card"><div class="ds-form"><label>Route<select id="rsel"><option value="">+ New route</option>' +
      rs.map(function (x) { return '<option value="' + x.id + '"' + (x.id == r.id ? ' selected' : '') + '>' + esc(x.name) + '</option>'; }).join('') + '</select></label></div></div>' +
      '<div class="card"><div class="ds-form"><label>Route name<input id="rnm" value="' + esc(r.name) + '" placeholder="North side"></label>' +
      '<label>Sales rep / driver<input id="rsm" value="' + esc(r.salesman) + '"></label><label>Vehicle<input id="rvh" value="' + esc(r.vehicle) + '"></label></div>' +
      '<div class="ds-days" style="margin:10px 0">Runs on: ' + DAYS.map(function (d) { return '<label><input type="checkbox" class="rdy" value="' + d + '"' + (r.days.indexOf(d) >= 0 ? ' checked' : '') + '>' + d + '</label>'; }).join('') + '</div>' +
      '<h3>Stops in visiting order</h3><ul class="ds-stops" id="rst"></ul>' +
      '<div class="ds-form"><label>Add a customer<select id="rad"><option value="">Choose...</option>' + cs.map(function (c) { return '<option value="' + c.id + '">' + esc(c.name + (c.city ? ' (' + c.city + ')' : '')) + '</option>'; }).join('') +
      '</select></label></div><div class="ds-form" style="margin-top:12px">' + (r.id ? '<label><span><input type="checkbox" id="rac"' + (r.active ? ' checked' : '') + '> Active</span></label>' : '') +
      '<button id="rsv">Save route</button></div><div id="rmsg"></div></div>';
    function draw() {
      $('rst').innerHTML = stops.length ? stops.map(function (id, i) {
        return '<li><span>' + esc(nameOf(id)) + '</span><a data-u="' + i + '" title="Move up">&#9650;</a><a data-d="' + i + '" title="Move down">&#9660;</a><a data-x="' + i + '" title="Remove">&#10005;</a></li>';
      }).join('') : '<li><span class="muted">No stops yet. Add customers below.</span></li>';
    }
    draw();
    $('rsel').onchange = function () { W.SCREENS.routeedit(this.value); };
    $('rad').onchange = function () { var v = +this.value; if (v && stops.indexOf(v) < 0) stops.push(v); this.value = ''; draw(); };
    $('rst').onclick = function (e) {
      var a = e.target.closest('a'); if (!a) return;
      var i;
      if (a.hasAttribute('data-x')) { stops.splice(+a.getAttribute('data-x'), 1); }
      else if (a.hasAttribute('data-u')) { i = +a.getAttribute('data-u'); if (i > 0) stops.splice(i - 1, 0, stops.splice(i, 1)[0]); }
      else if (a.hasAttribute('data-d')) { i = +a.getAttribute('data-d'); if (i < stops.length - 1) stops.splice(i + 1, 0, stops.splice(i, 1)[0]); }
      draw();
    };
    $('rsv').onclick = async function () {
      var days = [].slice.call(D.querySelectorAll('.rdy:checked')).map(function (x) { return x.value; });
      try {
        var res = await post('/api/dist/routes', {id: r.id || null, name: $('rnm').value, salesman: $('rsm').value, vehicle: $('rvh').value, days: days, stops: stops,
          active: $('rac') ? ($('rac').checked ? 1 : 0) : 1});
        await W.SCREENS.routeedit(res.id); msg($('rmsg'), 'Route saved.', 1);
      } catch (e) { msg($('rmsg'), e.message); }
    };
  };

  /* ---------- route sheet ---------- */
  W.SCREENS.routesheet = async function (arg) {
    css(); var m = $('main'), T = 'Route sheet';
    var date = W._rsdate || today();
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var d; try { d = await get('/api/dist/routes/' + (+arg) + '/sheet?date=' + date); } catch (e) { msg(m, e.message); return; }
    var R = d.route;
    m.innerHTML = '<h2>' + esc(T) + ': <span>' + esc(R.name) + '</span></h2><p class="muted" style="margin-top:-6px">' + esc([R.salesman, R.vehicle, R.days ? R.days.split(',').join(' · ') : ''].filter(Boolean).join(' · ')) + '</p>' +
      '<div class="card noprint"><div class="ds-form"><label>Date<input id="rsd" type="date" value="' + d.date + '"></label>' +
      '<button class="sec2" onclick="window.print()">Print route sheet</button><button class="sec2" onclick="go(\'vans\',' + R.id + ')">Van stock and sales</button></div></div>' +
      '<div class="card"><p>' + d.visited + ' of ' + d.stops.length + ' stops done &middot; collected <b>' + fm(d.total.collected) + '</b>' +
      (d.total.sales ? ' &middot; van sales <b>' + fm(d.total.sales) + '</b>' : '') + ' &middot; total owed on this route <b>' + fm(d.total.balance) + '</b></p>' +
      '<table id="rsh"><tr><th>#</th><th>Customer</th><th class="r">Balance owed</th><th>Open orders</th><th>Open delivery notes</th><th>Result</th><th class="r">Collected</th><th class="noprint"></th></tr>' +
      d.stops.map(function (s, i) {
        return '<tr><td>' + s.seq + '</td><td><b>' + esc(s.name) + '</b><div class="muted" style="font-size:12px">' + esc([s.city, s.phone].filter(Boolean).join(' · ')) + '</div></td>' +
          '<td class="r">' + fm(s.balance) + '</td><td>' + esc(s.orders.join(', ')) + '</td><td>' + esc(s.notes.join(', ')) + '</td>' +
          '<td>' + (s.status ? '<span class="ds-chip">' + esc(s.status) + '</span>' : '') + (s.note ? '<div class="muted" style="font-size:12px">' + esc(s.note) + '</div>' : '') + '</td>' +
          '<td class="r">' + (s.collected ? fm(s.collected) : '') + '</td><td class="noprint">' + (can('post') ? '<button class="sec2" data-i="' + i + '">Record visit</button>' : '') + '</td></tr>';
      }).join('') + '</table></div>';
    $('rsd').onchange = function () { W._rsdate = this.value; W.SCREENS.routesheet(arg); };
    $('rsh').onclick = function (e) {
      var b = e.target.closest('button[data-i]'); if (!b) return;
      var s = d.stops[+b.getAttribute('data-i')], tr = b.closest('tr');
      if (tr.nextSibling && tr.nextSibling.className === 'ds-rec') { tr.parentNode.removeChild(tr.nextSibling); return; }
      var row = D.createElement('tr'); row.className = 'ds-rec';
      row.innerHTML = '<td></td><td colspan="7"><div class="ds-form"><label>Result<select class="vst">' + STATUS.map(function (x) { return '<option value="' + x[0] + '">' + x[1] + '</option>'; }).join('') +
        '</select></label><label>Payment collected<input class="vcl" inputmode="decimal"></label><label>How paid<select class="vmd"><option>Cash</option><option>Check</option><option>Card</option><option>Transfer</option></select></label>' +
        '<label>Note<input class="vnt" style="min-width:200px"></label><button class="vsv">Save</button></div><div class="vms"></div></td>';
      tr.parentNode.insertBefore(row, tr.nextSibling);
      row.querySelector('.vsv').onclick = async function () {
        try {
          var r = await post('/api/dist/routes/' + R.id + '/visit', {date: d.date, party_id: s.party_id, status: row.querySelector('.vst').value,
            collected: row.querySelector('.vcl').value, mode: row.querySelector('.vmd').value, note: row.querySelector('.vnt').value});
          await W.SCREENS.routesheet(arg);
          if (r.receipt) { var c = D.querySelector('#main .card:nth-of-type(2) p'); if (c) c.insertAdjacentHTML('afterend', '<div class="msg k">Receipt ' + esc(r.receipt) + ' saved.</div>'); }
        } catch (e) { msg(row.querySelector('.vms'), e.message); }
      };
    };
  };

  /* ---------- vans ---------- */
  function lineRows(items, id) {
    return '<table class="ds-lines" id="' + id + '"><tr><th>Item</th><th>Quantity</th></tr>' + [0, 1, 2, 3, 4].map(function () {
      return '<tr><td><select class="li"><option value="">-</option>' + items.map(function (i) { return '<option value="' + i.item_id + '">' + esc(i.item + (i.qty != null ? ' (' + fq(i.qty) + ')' : '')) + '</option>'; }).join('') +
        '</select></td><td><input class="lq" inputmode="decimal"></td></tr>';
    }).join('') + '</table>';
  }
  function linesOf(id) {
    return [].slice.call(D.querySelectorAll('#' + id + ' tr')).map(function (tr) {
      var s = tr.querySelector('.li'), q = tr.querySelector('.lq');
      return s && s.value && q.value ? {item_id: +s.value, qty: q.value} : null;
    }).filter(Boolean);
  }
  W.SCREENS.vans = async function (arg) {
    css(); var m = $('main'), T = 'Van stock, load and sell';
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var rs; try { rs = (await get('/api/dist/routes')).filter(function (r) { return r.active; }); } catch (e) { msg(m, e.message); return; }
    if (!rs.length) { m.innerHTML = head(T) + '<div class="card"><p>Set up a route first.</p></div>'; return; }
    var r = rs.filter(function (x) { return x.id == arg; })[0] || rs[0];
    var v, items = [], gds = [];
    try { v = await get('/api/dist/routes/' + r.id + '/van'); items = (await get('/api/items')).filter(function (i) { return i.active; }); gds = await get('/api/godowns'); } catch (e) { msg(m, e.message); return; }
    var all = items.map(function (i) { return {item_id: i.id, item: i.label || i.name, qty: i.on_hand}; });
    var vanItems = v.rows.map(function (x) { return {item_id: x.item_id, item: x.item, qty: x.qty}; });
    m.innerHTML = head(T, 'The van is a warehouse of its own: load it in the morning, sell from it, unload what is left.') +
      '<div class="card"><div class="ds-form"><label>Route<select id="vsel">' + rs.map(function (x) { return '<option value="' + x.id + '"' + (x.id == r.id ? ' selected' : '') + '>' + esc(x.name) + '</option>'; }).join('') +
      '</select></label></div></div>' +
      '<div class="card"><h3>On the van now</h3>' + (v.rows.length ? W.table([{h: 'Item', k: 'item'}, {h: 'Quantity', r: 1, f: function (x) { return fq(x.qty) + ' ' + x.unit; }},
        {h: 'Price', r: 1, f: function (x) { return fm(x.price); }}, {h: 'Value at price', r: 1, f: function (x) { return fm(x.qty * x.price); }}], v.rows, {foot: ['Total', '', '', fm(v.value)]}) : '<p class="muted">The van is empty.</p>') +
      (v.rows.length && can('stock') ? '<button class="sec2" id="vun">Unload everything back to the warehouse</button>' : '') + '<div id="vum"></div></div>' +
      (can('stock') ? '<div class="card"><h3>Load the van</h3><div class="ds-form"><label>From warehouse<select id="vgd">' + gds.filter(function (g) { return g.id != v.godown_id; }).map(function (g) { return '<option value="' + g.id + '">' + esc(g.name) + '</option>'; }).join('') +
        '</select></label></div>' + lineRows(all, 'vld') + '<button id="vlb">Load van</button><div id="vlm"></div></div>' : '') +
      (v.rows.length && can('post') ? '<div class="card"><h3>Sell from the van</h3><div class="ds-form"><label>Customer<select id="vcu"><option value="">Walk-in (cash)</option>' +
        r.stops.map(function (s) { return '<option value="' + s.id + '">' + esc(s.name) + '</option>'; }).join('') + '</select></label><label>Paid now<input id="vpd" inputmode="decimal" placeholder="0 = on account"></label></div>' +
        lineRows(vanItems, 'vsl') + '<button id="vsb">Make sales invoice</button><div id="vsm"></div></div>' : '');
    $('vsel').onchange = function () { W.SCREENS.vans(this.value); };
    async function run(btn, url, body, out, ok) {
      btn.disabled = true;
      try { var res = await post(url, body); await W.SCREENS.vans(r.id); msg($(out), ok(res), 1); } catch (e) { btn.disabled = false; msg($(out), e.message); }
    }
    if ($('vlb')) $('vlb').onclick = function () { run(this, '/api/dist/routes/' + r.id + '/load', {godown_id: $('vgd').value, lines: linesOf('vld')}, 'vum', function () { return 'Van loaded.'; }); };
    if ($('vun')) $('vun').onclick = function () { run(this, '/api/dist/routes/' + r.id + '/unload', {all: 1, godown_id: 1}, 'vum', function () { return 'Van unloaded.'; }); };
    if ($('vsb')) $('vsb').onclick = function () {
      run(this, '/api/dist/routes/' + r.id + '/sale', {party_id: $('vcu').value, paid: $('vpd').value, lines: linesOf('vsl')}, 'vum',
        function (x) { return 'Sales invoice ' + x.invoice + ' for ' + fm(x.total) + ' saved.'; });
    };
  };

  /* ---------- route performance ---------- */
  W.SCREENS.routesum = async function () {
    css(); var m = $('main'), T = 'Route performance';
    var f = W._rsum || {from: today().slice(0, 8) + '01', to: today()};
    m.innerHTML = head(T) + '<div class="card noprint"><div class="ds-form"><label>From<input id="usf" type="date" value="' + f.from + '"></label>' +
      '<label>To<input id="ust" type="date" value="' + f.to + '"></label><button id="usb">Show</button></div></div><div id="usr"><p class="muted">Loading...</p></div>';
    $('usb').onclick = function () { W._rsum = {from: $('usf').value, to: $('ust').value}; W.SCREENS.routesum(); };
    var d; try { d = await get('/api/dist/summary?from=' + f.from + '&to=' + f.to); } catch (e) { msg($('usr'), e.message); return; }
    var cols = [{h: 'Route', k: 'route'}, {h: 'Sales rep', k: 'salesman'}, {h: 'Stops', r: 1, k: 'stops'}, {h: 'Visits', r: 1, k: 'visits'},
      {h: 'Collected', r: 1, k: 'collected', f: function (r) { return fm(r.collected); }}, {h: 'Van sales', r: 1, k: 'van_sales', f: function (r) { return fm(r.van_sales); }}];
    $('usr').innerHTML = '<div class="card">' + (d.rows.length ? W.table(cols, d.rows) + (W.tools ? W.tools('route-performance.csv', cols, d.rows) : '') : '<p>No routes yet.</p>') + '</div>';
  };
})();
