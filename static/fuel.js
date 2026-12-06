/* Karvaan - gas station: tanks, pumps, shifts with meter readings, fuel deliveries, tank dips and wet-stock reconciliation.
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
  function fq(n) { return n == null || n === '' ? '' : (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function fm(n) { return typeof W.fm === 'function' ? W.fm(n) : fq(n); }
  function today() { return typeof W.today === 'function' ? W.today() : new Date().toISOString().slice(0, 10); }
  function msg(el, t, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>'; }
  function opts(list, sel, label) { return list.map(function (x) { return '<option value="' + x.id + '"' + (x.id == sel ? ' selected' : '') + '>' + esc(label ? label(x) : x.name) + '</option>'; }).join(''); }
  function css() {
    if ($('fuelcss')) return;
    var s = D.createElement('style'); s.id = 'fuelcss';
    s.textContent = '.fu-tanks{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px;margin:6px 0 14px}' +
      '.fu-t{border:1px solid #e2e8f0;border-radius:12px;padding:12px 14px;background:#fff}.fu-t .nm{font-weight:800;font-size:15px}.fu-t .gr{color:#64748b;font-size:12.5px}' +
      '.fu-bar{height:12px;border-radius:6px;background:#f1f5f9;margin:10px 0 6px;overflow:hidden}.fu-bar i{display:block;height:100%;background:#0ea5e9}' +
      '.fu-bar i.lo{background:#f59e0b}.fu-bar i.vlo{background:#dc2626}.fu-t .q{font-size:20px;font-weight:800}.fu-t .sb{color:#64748b;font-size:12px}' +
      '.fu-act{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 12px}.fu-act button{font-size:14px}' +
      '.fu-in input{width:120px}.fu-in td{vertical-align:middle}.fu-big{font-size:22px;font-weight:800}.fu-ok{color:#166534}.fu-bad{color:#b91c1c}' +
      '.fu-form{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end}.fu-form label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:#475569}' +
      '.fu-form input,.fu-form select{min-width:120px}';
    D.head.appendChild(s);
  }
  async function load() { return get('/api/fuel'); }
  async function suppliers() {
    try { return (await get('/api/parties')).filter(function (p) { return p.kind === 'supplier'; }); } catch (e) { return []; }
  }
  function head(t, sub) {
    return '<h2>' + esc(t) + '</h2>' + (sub ? '<p class="muted" style="margin-top:-6px">' + esc(sub) + '</p>' : '');
  }
  function sname(n) { n = String(n || ''); return /shift$/i.test(n) ? n : (n ? n + ' shift' : 'Shift'); }
  function shiftSub(sh, extra) {
    return '<p class="muted" style="margin-top:-6px"><b>' + esc(sname(sh.name)) + '</b> &middot; ' + esc(sh.date) + (extra || '') + '</p>';
  }
  function fail(m, t, e) { m.innerHTML = head(t) + '<div class="msg e">' + esc(e.message) + '</div>'; }

  /* ---------- menu ---------- */
  if (W.IC && !W.IC.fuel) W.IC.fuel = 'M4 21V5a2 2 0 012-2h6a2 2 0 012 2v16M3 21h12M6 8h6M14 9h2a2 2 0 012 2v5a1.5 1.5 0 003 0V8l-3-3';
  if (Array.isArray(W.MENU) && !W.MENU.some(function (g) { return g.k === 'fuel'; })) {
    var at = W.MENU.findIndex(function (g) { return g.k === 'pur'; });
    W.MENU.splice(at < 0 ? W.MENU.length : at, 0, {k: 'fuel', t: 'Fuel', items: [
      ['sec', 'Forecourt'], ['Fuel dashboard', 'fuel', '', 'view'], ['Shift and meter readings', 'fuelshift', '', 'post'],
      ['Fuel delivery (from supplier)', 'fueldel', '', 'post'], ['Tank dip readings', 'fueldip', '', 'post'],
      ['sec', 'Reports and setup'], ['Wet-stock reconciliation', 'fuelrecon', '', 'reports'], ['Tanks, pumps and prices', 'fuelsetup', '', 'master']]});
  }

  /* ---------- dashboard ---------- */
  function tankCard(t) {
    var pct = t.pct == null ? null : Math.max(0, Math.min(100, t.pct));
    var cls = pct == null ? '' : pct < 10 ? 'vlo' : pct < 25 ? 'lo' : '';
    return '<div class="fu-t"><div class="nm">' + esc(t.name) + '</div><div class="gr">' + esc(t.grade) + ' &middot; ' + fm(t.price) + ' / ' + esc(t.unit) + '</div>' +
      (pct == null ? '' : '<div class="fu-bar"><i class="' + cls + '" style="width:' + pct + '%"></i></div>') +
      '<div class="q">' + fq(t.book) + ' <small>' + esc(t.unit) + '</small></div>' +
      '<div class="sb">' + (t.capacity ? 'Book stock, ' + fq(t.pct) + '% of ' + fq(t.capacity) : 'Book stock') + '</div>' +
      '<div class="sb">' + (t.last_dip ? 'Last dip ' + esc(t.last_dip.ddate) + ': ' + fq(t.last_dip.qty) : 'No dip reading yet') + '</div></div>';
  }
  W.SCREENS.fuel = async function () {
    css(); var m = $('main'), T = 'Fuel dashboard';
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var d; try { d = await load(); } catch (e) { return fail(m, T, e); }
    if (!d.tanks.length) {
      m.innerHTML = head(T, 'Track fuel tanks, pumps, shifts and wet stock.') + '<div class="card"><p>No tanks yet. Start by adding your fuel grades, tanks and pumps.</p>' +
        (can('master') ? '<button onclick="go(\'fuelsetup\')">Set up tanks and pumps</button>' : '') + '</div>';
      return;
    }
    var h = head(T) + '<div class="fu-act">' +
      (can('post') ? '<button onclick="go(\'fuelshift\')">' + (d.open_shift ? 'Close the open shift' : 'Open a shift') + '</button>' +
        '<button class="sec2" onclick="go(\'fueldel\')">Fuel delivery</button><button class="sec2" onclick="go(\'fueldip\')">Tank dip</button>' : '') +
      (can('reports') ? '<button class="sec2" onclick="go(\'fuelrecon\')">Wet-stock reconciliation</button>' : '') + '</div>' +
      '<div class="fu-tanks">' + d.tanks.map(tankCard).join('') + '</div>';
    if (d.open_shift) h += '<div class="card"><b>Open shift:</b> <b>' + esc(sname(d.open_shift.name)) + '</b> &middot; ' + esc(d.open_shift.date) +
      ' &middot; <span>opened by</span> <b>' + esc(d.open_shift.opened_by) + '</b></div>';
    h += '<div class="card"><h3>Recent shifts</h3>' + (d.recent.length ? W.table([
      {h: 'Shift', f: function (r) { return '<a href="#" onclick="go(\'fuelshift\',' + r.id + ');return false">' + esc(sname(r.name)) + '</a>'; }, raw: 1},
      {h: 'Date', k: 'date'}, {h: 'Closed by', k: 'closed_by'}, {h: 'Fuel sales', r: 1, f: function (r) { return fm(r.total); }},
      {h: 'Cash counted', r: 1, f: function (r) { return r.cash_counted == null ? '' : fm(r.cash_counted); }},
      {h: 'Over / short', r: 1, raw: 1, f: function (r) { return r.short == null ? '' : '<span class="' + (r.short < 0 ? 'fu-bad' : 'fu-ok') + '">' + fm(r.short) + '</span>'; }},
      {h: 'Invoice', f: function (r) { return r.invoices.join(', '); }}], d.recent) : '<p class="muted">No closed shifts yet.</p>') + '</div>';
    m.innerHTML = h;
  };

  /* ---------- shift ---------- */
  W.SCREENS.fuelshift = async function (arg) {
    css(); var m = $('main'), T = 'Shift and meter readings';
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var d, sh;
    try {
      if (/^\d+$/.test(String(arg || ''))) sh = await get('/api/fuel/shifts/' + arg);
      else { d = await load(); sh = d.open_shift; }
    } catch (e) { return fail(m, T, e); }
    if (!sh) {
      m.innerHTML = head(T, 'Opening readings are taken from the last closing readings of each pump.') +
        '<div class="card"><div class="fu-form"><label>Date<input id="fsd" type="date" value="' + today() + '"></label>' +
        '<label>Shift name<input id="fsn" placeholder="Morning"></label><button id="fso">Open shift</button></div><div id="fsm"></div></div>';
      $('fso').onclick = async function () {
        try { await post('/api/fuel/shifts/open', {date: $('fsd').value, name: $('fsn').value}); W.go('fuelshift'); } catch (e) { msg($('fsm'), e.message); }
      };
      return;
    }
    if (sh.status !== 'open') return closedView(m, T, sh);
    var h = head(T) + shiftSub(sh) + '<p class="muted">Write the closing meter reading of every pump. Pump test is fuel put back into the tank.</p>' +
      '<div class="card"><table class="fu-in"><tr><th>Pump</th><th>Tank / grade</th><th class="r">Opening</th><th>Closing</th><th>Pump test</th>' +
      '<th class="r">Sold</th><th class="r">Price</th><th class="r">Amount</th></tr>' +
      sh.meters.map(function (r, i) {
        return '<tr><td><b>' + esc(r.pump) + '</b></td><td>' + esc(r.tank) + ' &middot; ' + esc(r.grade) + '</td><td class="r">' + fq(r.open) + '</td>' +
          '<td><input class="fcl" data-i="' + i + '" inputmode="decimal"></td><td><input class="fts" data-i="' + i + '" inputmode="decimal" value="0"></td>' +
          '<td class="r" id="fso' + i + '"></td><td class="r">' + fm(r.price) + '</td><td class="r" id="fsa' + i + '"></td></tr>';
      }).join('') + '<tr class="tot"><td colspan="7">Total fuel sales</td><td class="r" id="fstot">0</td></tr></table>' +
      '<div class="fu-form" style="margin-top:12px"><label>Cash counted (optional)<input id="fcc" inputmode="decimal"></label>' +
      '<label>Note<input id="fnt" style="min-width:220px"></label><button id="fsc">Close shift and post sales</button></div>' +
      '<p class="muted" id="fsx"></p><div id="fsm"></div></div>';
    m.innerHTML = h;
    function calc() {
      var tot = 0;
      sh.meters.forEach(function (r, i) {
        var c = D.querySelector('.fcl[data-i="' + i + '"]').value, t = +D.querySelector('.fts[data-i="' + i + '"]').value || 0;
        if (String(c).trim() === '') { $('fso' + i).textContent = ''; $('fsa' + i).textContent = ''; return; }
        var sold = Math.round(((+c) - r.open - t) * 1000) / 1000, amt = Math.round(sold * r.price * 100) / 100;
        $('fso' + i).innerHTML = sold < 0 ? '<span class="fu-bad">' + fq(sold) + '</span>' : fq(sold);
        $('fsa' + i).textContent = fm(amt); tot += amt;
      });
      $('fstot').textContent = fm(tot);
      var cc = $('fcc').value.trim();
      $('fsx').textContent = cc === '' ? '' : 'Cash over / short: ' + fm(Math.round(((+cc) - tot) * 100) / 100);
    }
    m.addEventListener('input', calc);
    $('fsc').onclick = async function () {
      var rd = sh.meters.map(function (r, i) {
        return {pump_id: r.pump_id, close_reading: D.querySelector('.fcl[data-i="' + i + '"]').value, test_qty: D.querySelector('.fts[data-i="' + i + '"]').value};
      });
      this.disabled = true;
      try { var r = await post('/api/fuel/shifts/' + sh.id + '/close', {readings: rd, cash_counted: $('fcc').value, note: $('fnt').value}); closedView(m, T, r, true); }
      catch (e) { this.disabled = false; msg($('fsm'), e.message); }
    };
  };
  function closedView(m, T, sh, fresh) {
    m.innerHTML = head(T) + shiftSub(sh, sh.status === 'open' ? ' &middot; <span>open</span>' : ' &middot; <span>closed by</span> <b>' + esc(sh.closed_by || '') + '</b>') +
      (fresh ? '<div class="msg k">Shift closed. Sales posted on ' + esc(sh.invoices.join(', ') || 'no invoice (nothing sold)') + '.</div>' : '') +
      '<div class="card">' + W.table([{h: 'Pump', k: 'pump'}, {h: 'Grade', k: 'grade'}, {h: 'Opening', r: 1, f: function (r) { return fq(r.open); }},
        {h: 'Closing', r: 1, f: function (r) { return fq(r.close); }}, {h: 'Pump test', r: 1, f: function (r) { return fq(r.test); }},
        {h: 'Sold', r: 1, f: function (r) { return fq(r.sold); }}, {h: 'Price', r: 1, f: function (r) { return fm(r.price); }},
        {h: 'Amount', r: 1, f: function (r) { return fm(r.amount); }}], sh.meters, {foot: ['Total', '', '', '', '', '', '', fm(sh.total)]}) +
      (sh.cash_counted != null ? '<p>Cash counted <b>' + fm(sh.cash_counted) + '</b>, over / short <b class="' + (sh.short < 0 ? 'fu-bad' : 'fu-ok') + '">' + fm(sh.short) + '</b></p>' : '') +
      (sh.note ? '<p class="muted">' + esc(sh.note) + '</p>' : '') +
      '<div class="fu-act noprint"><button class="sec2" onclick="window.print()">Print</button><button class="sec2" onclick="go(\'fuel\')">Fuel dashboard</button>' +
      (can('post') ? '<button onclick="go(\'fuelshift\')">Open the next shift</button>' : '') + '</div></div>';
  }

  /* ---------- delivery ---------- */
  W.SCREENS.fueldel = async function () {
    css(); var m = $('main'), T = 'Fuel delivery';
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var d, sp; try { d = await load(); sp = await suppliers(); } catch (e) { return fail(m, T, e); }
    if (!d.tanks.length) { m.innerHTML = head(T) + '<div class="card"><p>Add a tank first.</p><button onclick="go(\'fuelsetup\')">Tanks, pumps and prices</button></div>'; return; }
    m.innerHTML = head(T, 'A purchase invoice is made from the supplier and the fuel goes into the tank.') +
      '<div class="card"><div class="fu-form"><label>Date<input id="fdd" type="date" value="' + today() + '"></label>' +
      '<label>Tank<select id="fdt">' + opts(d.tanks, 0, function (t) { return t.name + ' (' + t.grade + ')'; }) + '</select></label>' +
      '<label>Supplier<select id="fds">' + opts(sp) + '</select></label><label>Quantity<input id="fdq" inputmode="decimal"></label>' +
      '<label>Cost per unit<input id="fdc" inputmode="decimal"></label><label>Note (BOL / truck)<input id="fdn"></label>' +
      '<button id="fdb">Save delivery</button></div><div id="fdm"></div></div>' +
      '<div class="card"><h3>Recent deliveries</h3>' + (d.deliveries.length ? W.table([{h: 'Date', k: 'ddate'}, {h: 'Tank', k: 'tank'}, {h: 'Supplier', k: 'supplier'},
        {h: 'Quantity', r: 1, f: function (r) { return fq(r.qty); }}, {h: 'Cost', r: 1, f: function (r) { return fm(r.cost); }},
        {h: 'Value', r: 1, f: function (r) { return fm(Math.round(r.qty * r.cost * 100) / 100); }}, {h: 'Invoice', k: 'invoice'}], d.deliveries) : '<p class="muted">None yet.</p>') + '</div>';
    if (!sp.length) msg($('fdm'), 'Add the fuel supplier first (Accounts > Manage accounts).');
    $('fdb').onclick = async function () {
      this.disabled = true;
      try {
        var r = await post('/api/fuel/deliveries', {date: $('fdd').value, tank_id: $('fdt').value, supplier_id: $('fds').value, qty: $('fdq').value, cost: $('fdc').value, note: $('fdn').value});
        await W.SCREENS.fueldel(); msg($('fdm'), 'Saved. Purchase invoice ' + r.invoice + '.', 1);
      } catch (e) { this.disabled = false; msg($('fdm'), e.message); }
    };
  };

  /* ---------- dips ---------- */
  W.SCREENS.fueldip = async function () {
    css(); var m = $('main'), T = 'Tank dip readings';
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var d; try { d = await load(); } catch (e) { return fail(m, T, e); }
    if (!d.tanks.length) { m.innerHTML = head(T) + '<div class="card"><p>Add a tank first.</p></div>'; return; }
    m.innerHTML = head(T, 'The fuel measured in each tank (stick or gauge), usually at the end of the day.') +
      '<div class="card"><div class="fu-form"><label>Date<input id="fpd" type="date" value="' + today() + '"></label></div>' +
      '<table class="fu-in" style="margin-top:8px"><tr><th>Tank</th><th class="r">Book stock now</th><th>Dip (fuel)</th><th>Water</th><th>Note</th></tr>' +
      d.tanks.map(function (t) {
        return '<tr><td><b>' + esc(t.name) + '</b> &middot; ' + esc(t.grade) + '</td><td class="r">' + fq(t.book) + '</td>' +
          '<td><input class="fpq" data-t="' + t.id + '" inputmode="decimal"></td><td><input class="fpw" data-t="' + t.id + '" inputmode="decimal" value="0"></td>' +
          '<td><input class="fpn" data-t="' + t.id + '"></td></tr>';
      }).join('') + '</table><div class="fu-act" style="margin-top:10px"><button id="fpb">Save dips</button></div><div id="fpm"></div></div>' +
      '<div class="card"><h3>Recent dips</h3>' + (d.dips.length ? W.table([{h: 'Date', k: 'ddate'}, {h: 'Tank', k: 'tank'},
        {h: 'Fuel', r: 1, f: function (r) { return fq(r.qty); }}, {h: 'Water', r: 1, f: function (r) { return fq(r.water); }}, {h: 'Note', k: 'note'}], d.dips) : '<p class="muted">None yet.</p>') + '</div>';
    $('fpb').onclick = async function () {
      var n = 0, btn = this; btn.disabled = true;
      try {
        var ins = D.querySelectorAll('.fpq');
        for (var i = 0; i < ins.length; i++) {
          if (ins[i].value.trim() === '') continue;
          var t = ins[i].getAttribute('data-t');
          await post('/api/fuel/dips', {date: $('fpd').value, tank_id: t, qty: ins[i].value,
            water: D.querySelector('.fpw[data-t="' + t + '"]').value, note: D.querySelector('.fpn[data-t="' + t + '"]').value});
          n++;
        }
        if (!n) throw new Error('Write the dip of at least one tank');
        await W.SCREENS.fueldip(); msg($('fpm'), n + ' dip reading(s) saved.', 1);
      } catch (e) { btn.disabled = false; msg($('fpm'), e.message); }
    };
  };

  /* ---------- wet-stock reconciliation ---------- */
  W.SCREENS.fuelrecon = async function () {
    css(); var m = $('main'), T = 'Wet-stock reconciliation';
    var f = W._fuelrange || {from: today().slice(0, 8) + '01', to: today()};
    m.innerHTML = head(T, 'Opening (last dip) + deliveries - meter sales = book stock. Dip - book = variance (gain or loss).') +
      '<div class="card noprint"><div class="fu-form"><label>From<input id="frf" type="date" value="' + f.from + '"></label>' +
      '<label>To<input id="frt" type="date" value="' + f.to + '"></label><button id="frb">Show</button></div></div><div id="frr"><p class="muted">Loading...</p></div>';
    $('frb').onclick = function () { W._fuelrange = {from: $('frf').value, to: $('frt').value}; W.SCREENS.fuelrecon(); };
    var d; try { d = await get('/api/fuel/recon?from=' + f.from + '&to=' + f.to); } catch (e) { msg($('frr'), e.message); return; }
    if (!d.length) { $('frr').innerHTML = '<div class="card"><p>No tanks yet.</p></div>'; return; }
    var all = [];
    $('frr').innerHTML = d.map(function (t) {
      t.rows.forEach(function (r) { all.push(Object.assign({tank: t.tank}, r)); });
      return '<div class="card"><h3>' + esc(t.tank) + ' &middot; ' + esc(t.grade) + ' <small class="muted">(' + esc(t.unit) + ')</small></h3>' +
        (t.rows.length ? W.table([{h: 'Date', k: 'date'}, {h: 'Opening', r: 1, f: function (r) { return fq(r.opening); }},
          {h: 'Delivered', r: 1, f: function (r) { return fq(r.delivered); }}, {h: 'Meter sales', r: 1, f: function (r) { return fq(r.sold); }},
          {h: 'Book', r: 1, f: function (r) { return fq(r.book); }}, {h: 'Dip', r: 1, f: function (r) { return r.dip == null ? '' : fq(r.dip); }},
          {h: 'Variance', r: 1, raw: 1, f: function (r) { return r.variance == null ? '' : '<span class="' + (r.variance < 0 ? 'fu-bad' : 'fu-ok') + '">' + fq(r.variance) + '</span>'; }},
          {h: '% of sales', r: 1, f: function (r) { return r.pct == null ? '' : r.pct + '%'; }}], t.rows) : '<p class="muted">No movement in these dates.</p>') +
        '<p>Total variance <b class="' + (t.variance < 0 ? 'fu-bad' : 'fu-ok') + '">' + fq(t.variance) + '</b>' + (t.pct == null ? '' : ' &middot; <b>' + t.pct + '%</b> <span>of sales on dip days</span>') +
        '</p><p class="muted">A loss above about 0.5% of sales is worth checking (leak, theft or meter fault).</p></div>';
    }).join('') + (typeof W.tools === 'function' ? W.tools('wet-stock.csv', [{h: 'Tank', k: 'tank'}, {h: 'Date', k: 'date'}, {h: 'Opening', k: 'opening'},
      {h: 'Delivered', k: 'delivered'}, {h: 'Meter sales', k: 'sold'}, {h: 'Book', k: 'book'}, {h: 'Dip', k: 'dip'}, {h: 'Variance', k: 'variance'}], all) : '');
  };

  /* ---------- setup ---------- */
  W.SCREENS.fuelsetup = async function () {
    css(); var m = $('main'), T = 'Tanks, pumps and prices';
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var d, items = [], gds = [];
    try { d = await load(); items = (await get('/api/items')).filter(function (i) { return i.active; }); gds = await get('/api/godowns'); } catch (e) { return fail(m, T, e); }
    var h = head(T, 'Each fuel grade is an item, so fuel shows in inventory, sales and profit like everything else.') +
      '<div class="card"><h3>1. Fuel grades and prices</h3>' + (d.grades.length ? W.table([{h: 'Grade', k: 'name'}, {h: 'Unit', k: 'unit'},
        {h: 'Price', r: 1, f: function (r) { return fm(r.price); }}], d.grades) : '') +
      '<div class="fu-form"><label>New grade<input id="fgn" placeholder="Regular 87"></label><label>Unit<select id="fgu"><option>gal</option><option>L</option></select></label>' +
      '<label>Selling price<input id="fgp" inputmode="decimal"></label><button id="fgb">Add grade</button></div>' +
      (d.grades.length && can('rates') ? '<div class="fu-form" style="margin-top:10px"><label>Change price of<select id="fpi">' + opts(d.grades) + '</select></label>' +
        '<label>New price<input id="fpp" inputmode="decimal"></label><button id="fpc" class="sec2">Change price</button></div>' : '') + '<div id="fgm"></div></div>' +
      '<div class="card"><h3>2. Tanks</h3>' + (d.tanks.length ? W.table([{h: 'Tank', k: 'name'}, {h: 'Grade', k: 'grade'}, {h: 'Capacity', r: 1, f: function (r) { return fq(r.capacity); }},
        {h: 'Book stock', r: 1, f: function (r) { return fq(r.book); }}], d.tanks) : '') +
      '<div class="fu-form"><label>Tank name<input id="ftn" placeholder="Tank 1"></label><label>Grade (item)<select id="fti">' +
      opts(d.grades.length ? d.grades : items, 0, function (i) { return i.label || i.name; }) + '</select></label>' +
      '<label>Warehouse<select id="ftg">' + opts(gds) + '</select></label><label>Capacity<input id="ftc" inputmode="decimal"></label>' +
      '<label>Fuel in it now<input id="ftq" inputmode="decimal" value="0"></label><label>Cost per unit<input id="ftu" inputmode="decimal"></label>' +
      '<button id="ftb">Add tank</button></div><div id="ftm"></div></div>' +
      '<div class="card"><h3>3. Pumps (nozzles)</h3>' + (d.pumps.length ? W.table([{h: 'Pump', k: 'name'}, {h: 'Tank', k: 'tank'},
        {h: 'Last meter reading', r: 1, f: function (r) { return fq(r.last_reading); }}], d.pumps) : '') +
      (d.tanks.length ? '<div class="fu-form"><label>Pump name<input id="fpn" placeholder="Pump 1 Regular"></label><label>Tank<select id="fpt">' +
        opts(d.tanks, 0, function (t) { return t.name + ' (' + t.grade + ')'; }) + '</select></label><label>Meter reading now<input id="fpr" inputmode="decimal" value="0"></label>' +
        '<button id="fpa">Add pump</button></div>' : '<p class="muted">Add a tank first.</p>') + '<div id="fpm2"></div></div>';
    m.innerHTML = h;
    function act(id, fn, out) {
      var b = $(id); if (!b) return;
      b.onclick = async function () { b.disabled = true; try { await fn(); await W.SCREENS.fuelsetup(); msg($(out), 'Saved.', 1); } catch (e) { b.disabled = false; msg($(out), e.message); } };
    }
    act('fgb', function () { return post('/api/fuel/grades', {name: $('fgn').value, unit: $('fgu').value, price: $('fgp').value}); }, 'fgm');
    act('fpc', function () { return post('/api/fuel/price', {item_id: $('fpi').value, price: $('fpp').value}); }, 'fgm');
    act('ftb', function () { return post('/api/fuel/tanks', {name: $('ftn').value, item_id: $('fti').value, godown_id: $('ftg').value, capacity: $('ftc').value, opening_qty: $('ftq').value, unit_cost: $('ftu').value}); }, 'ftm');
    act('fpa', function () { return post('/api/fuel/pumps', {name: $('fpn').value, tank_id: $('fpt').value, reading: $('fpr').value}); }, 'fpm2');
  };
})();
