/* Karvaan v11k2 - admin dashboard and genuine profit.
   Dashboard (admin): who is using the ERP now (users, devices, screen), each user's entries today and the latest entries; refreshes every 15 seconds.
   Dashboard (reports): the profit cards leave out sales whose purchase is not entered yet; a card shows that sale apart.
   Reports > Sales without purchase: the list (sold without stock, mill pickups waiting for the mill rate). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function f2(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function today() { var d = (W.pkNow ? W.pkNow() : new Date()); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function ago(s) { s = +s || 0; return s < 60 ? 'now' : s < 3600 ? Math.floor(s / 60) + ' min ago' : Math.floor(s / 3600) + ' h ' + Math.floor((s % 3600) / 60) + ' min ago'; }
  function can(p) { return typeof W.can === 'function' && W.can(p); }

  var css = D.createElement('style');
  css.textContent =
    '#adlive{margin-top:12px}.ad-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:6px 14px;margin-bottom:8px}.ad-head h3{margin:0}' +
    '.ad-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px}.ad-box{border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;background:#fff;min-width:0;overflow-x:auto}' +
    '.ad-box h4{margin:0 0 6px;font-size:14px}.ad-box table{width:100%;border-collapse:collapse;font-size:13px}.ad-box td,.ad-box th{padding:5px 4px;border-bottom:1px solid #f1f5f9;text-align:left;vertical-align:top}' +
    '.ad-box .r{text-align:right}.ad-dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;background:#cbd5e1}.ad-dot.on{background:#16a34a;box-shadow:0 0 0 3px #dcfce7}' +
    '.ad-sub{font-size:11.5px;color:#64748b}.ad-feed{max-height:420px;overflow:auto}.ad-feed .del td{color:#b91c1c;text-decoration:line-through}.ad-feed .rev td{color:#b91c1c}' +
    '.ad-chip{display:inline-block;padding:1px 7px;border-radius:10px;background:#f1f5f9;margin:1px 3px 1px 0;font-size:11.5px;white-space:nowrap}' +
    '.ad-new td{background:#fefce8}';
  D.head.appendChild(css);

  var timer = null, seen = {};
  var _dash = W.SCREENS.dash;
  if (_dash) W.SCREENS.dash = async function () {
    var r = await _dash.apply(this, arguments);
    try { await profitCards(); } catch (x) {}
    try { if (can('users')) await livePanel(); } catch (x) {}
    return r;
  };

  async function profitCards() {
    if (!can('reports') || $('adunp') || $('d17u')) return;      // v17u: the new dashboard shows the confirmed / waiting profit itself
    var u = await get('/api/admin/unpurchased');
    var stats = [].slice.call(D.querySelectorAll('#main .cards .stat'));
    var pc = stats.filter(function (x) { return /profit/i.test(x.textContent); });
    pc.forEach(function (x) {
      if (!x.querySelector('.ad-sub')) x.insertAdjacentHTML('beforeend', '<div class="ad-sub">Genuine: sales without purchase left out</div>');
    });
    var html = '<div class="stat" id="adunp" style="cursor:pointer" title="Sold without stock (purchase not entered yet) or mill pickups waiting for the mill rate. Not counted in the profit. Click for the list." onclick="go(\'unpurchased\')">' +
      '<span>Sale without purchase</span><b>Rs ' + fm(u.sale) + '</b><div class="ad-sub">' + u.count + ' items, not in profit</div></div>';
    var at = pc.length ? pc[pc.length - 1] : stats[stats.length - 1];
    if (at) at.insertAdjacentHTML('afterend', html);
  }

  async function livePanel() {
    if ($('adlive')) return;
    var box = D.createElement('div'); box.id = 'adlive'; box.className = 'card';
    box.innerHTML = '<div class="muted">Loading who is using the ERP...</div>';
    var cards = D.querySelector('#main .cards');
    if (cards && cards.parentNode) cards.parentNode.insertBefore(box, cards.nextSibling); else { var m = $('main'); if (!m) return; m.insertBefore(box, m.children[1] || null); }
    seen = {};
    await liveDraw(true);
    if (timer) clearInterval(timer);
    timer = setInterval(function () {
      if (!$('adlive')) { clearInterval(timer); timer = null; return; }
      if (D.hidden) return;
      liveDraw(false).catch(function () {});
    }, 15000);
  }

  async function liveDraw(first) {
    var d = await get('/api/admin/live'), el = $('adlive'); if (!el) return;
    var users = d.users || [];
    var uh = users.length ? '<table><tr><th>User</th><th>Devices</th><th>Where</th><th class="r">Last seen</th></tr>' + users.map(function (u) {
      return '<tr><td><span class="ad-dot' + (u.online ? ' on' : '') + '"></span><b>' + esc(u.user) + '</b>' + (u.role ? ' <span class="ad-sub">' + esc(u.role) + '</span>' : '') +
        (u.full_name ? '<div class="ad-sub">' + esc(u.full_name) + '</div>' : '') + '</td>' +
        '<td>' + (u.online ? '<b>' + u.online + '</b> online' : '<span class="muted">offline</span>') +
        u.sessions.map(function (s) { return '<div class="ad-sub">' + (s.online ? '&#9679; ' : '') + esc(s.device) + (s.ip ? ' &middot; ' + esc(s.ip) : '') + ' &middot; since ' + esc(s.since) + '</div>'; }).join('') + '</td>' +
        '<td>' + esc(u.where) + '</td><td class="r">' + (u.online ? '<b>' + ago(u.last) + '</b>' : ago(u.last)) + '</td></tr>';
    }).join('') + '</table>' : '<p class="muted">Nobody has used the ERP in the last 12 hours.</p>';
    var work = d.work || [];
    var wh = work.length ? '<table><tr><th>User</th><th class="r">Entries</th><th class="r">Amount</th><th>What</th><th class="r">Last</th></tr>' + work.map(function (w) {
      return '<tr><td><span class="ad-dot' + (w.online ? ' on' : '') + '"></span><b>' + esc(w.user) + '</b>' +
        (w.pending ? '<div class="ad-sub" style="color:#b45309">' + w.pending + ' waiting for approval</div>' : '') + (w.deleted ? '<div class="ad-sub" style="color:#b91c1c">' + w.deleted + ' deleted today</div>' : '') + '</td>' +
        '<td class="r"><b>' + w.entries + '</b></td><td class="r">' + fm(w.amount) + '</td><td>' +
        w.types.map(function (t) { return '<span class="ad-chip">' + esc(t.type) + ' ' + t.count + ' &middot; ' + fm(Math.round(t.amount)) + '</span>'; }).join('') + '</td><td class="r">' + esc(w.last) + '</td></tr>';
    }).join('') + '</table>' : '<p class="muted">No entries today yet.</p>';
    var feed = d.feed || [];
    var fh = feed.length ? '<table>' + feed.map(function (f) {
      var isNew = !first && !seen[f.id];
      seen[f.id] = 1;
      return '<tr class="' + (f.deleted ? 'del' : f.reversal ? 'rev' : '') + (isNew ? ' ad-new' : '') + '"><td>' + (f.today ? esc(f.time) : esc(dmy(f.day))) + '</td><td><b>' + esc(f.user) + '</b></td>' +
        '<td>' + esc(f.type) + ' <span class="ad-sub">' + esc(f.vno) + (f.bill && f.bill !== f.vno ? ' &middot; ' + esc(f.bill) : '') + '</span><div class="ad-sub">' + esc(String(f.narration).slice(0, 70)) + '</div></td>' +
        '<td class="r">' + fm(f.amount) + '</td></tr>';
    }).join('') + '</table>' : '<p class="muted">No entries yet.</p>';
    if (first) feed.forEach(function (f) { seen[f.id] = 1; });
    var un = d.unpurchased || {};
    el.innerHTML = '<div class="ad-head"><h3>Live now</h3><span class="muted"><b>' + d.online_users + '</b> ' + (d.online_users == 1 ? 'user' : 'users') + ' online on <b>' + d.online_devices + '</b> ' + (d.online_devices == 1 ? 'device' : 'devices') +
      (d.pending ? ' &middot; <a class="l" onclick="go(\'approvals\',\'pending\')">' + d.pending + ' entries waiting for approval</a>' : '') +
      (un.count ? ' &middot; <a class="l" onclick="go(\'unpurchased\')">sale without purchase Rs ' + fm(un.sale) + '</a>' : '') +
      ' &middot; updated ' + esc(String(d.now).slice(11, 19)) + ', refreshes every 15 seconds</span></div>' +
      '<div class="ad-grid"><div class="ad-box"><h4>Who is using the ERP</h4>' + uh + '</div><div class="ad-box"><h4>Today\'s entries by user</h4>' + wh + '</div>' +
      '<div class="ad-box ad-feed"><h4>Latest entries</h4>' + fh + '</div></div>';
  }

  /* ---------------- Reports > Sales without purchase ---------------- */
  W.SCREENS.unpurchased = async function () {
    $('main').innerHTML = '<h2>Sales without purchase</h2><div class="card"><p class="muted" style="margin-top:0">Goods sold when the item had no stock in the books (its purchase invoice is not entered yet), ' +
      'and mill pickups waiting for the mill rate. Their sale is kept out of the profit. When the purchase invoice of the item is saved, the cost of these sold units is taken from that purchase ' +
      '(rate + transport) and the sale moves into the profit.</p><div class="row noprint"><label>From (optional)<input id="upf" type="date"></label><label>To<input id="upt" type="date" value="' + today() + '"></label>' +
      '<button type="button" id="upg">Show</button><button type="button" class="sec2" onclick="window.print()">Print</button></div><div id="upr"></div></div>';
    async function run() {
      var d = await get('/api/admin/unpurchased?' + ($('upf').value ? 'from=' + $('upf').value + '&' : '') + 'to=' + $('upt').value);
      $('upr').innerHTML = '<p>' + d.count + ' items: sale <b>Rs ' + f2(d.sale) + '</b>, cost booked Rs ' + f2(d.cost) + ' (not counted in the profit).</p>' +
        (d.rows.length ? '<table><tr><th>Date</th><th>Bill</th><th>Item</th><th class="r">Qty</th><th class="r">Sale</th><th class="r">Cost booked</th><th>Why</th><th>By</th></tr>' +
          d.rows.map(function (r) {
            return '<tr><td>' + esc(dmy(r.date)) + '</td><td>' + esc(r.bill) + '</td><td>' + esc(r.item) + '</td><td class="r">' + fm(r.qty) + '</td><td class="r">' + f2(r.sale) + '</td>' +
              '<td class="r">' + (r.cost ? f2(r.cost) : '<span class="muted">0</span>') + '</td><td>' + (r.kind === 'Mill pickup' ? 'Mill pickup (mill rate not entered)' : 'No stock (purchase not entered)') + '</td><td>' + esc(r.by) + '</td></tr>';
          }).join('') + '<tr class="tot"><td>Total</td><td></td><td></td><td></td><td class="r">' + f2(d.sale) + '</td><td class="r">' + f2(d.cost) + '</td><td></td><td></td></tr></table>' :
          '<p class="muted">Nothing is waiting: every sale has its purchase.</p>');
    }
    $('upg').onclick = function () { run().catch(function (e) { $('upr').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }); };
    await run();
  };
  var rg = (Array.isArray(W.MENU) ? W.MENU : []).filter(function (g) { return g.k === 'rep'; })[0];
  if (rg && !rg.items.some(function (x) { return x[1] === 'unpurchased'; })) rg.items.push(['Sales without purchase', 'unpurchased', '', 'reports']);
})();

/* Karvaan v11q - locked credit days.
   The admin can lock a party's credit days (Parties > Lock credit days). Every bill for that party then takes the party's own credit
   days and the box cannot be changed: purchase and sale bills, mill pickup purchases and mill trip parties. The server applies the
   same rule, so this only keeps the screen honest. */
(function () {
  var W = window, D = document;
  function $(id) { return D.getElementById(id); }
  function esc(s) { return W.esc(String(s == null ? '' : s)); }
  function party(id) { return (W.PARTS || []).filter(function (p) { return String(p.id) === String(id); })[0]; }
  function kindName(k) { return k === 'supplier' ? 'Vendor' : k === 'transporter' ? 'Vehicle' : 'Customer'; }

  function lockBox(box, p) {
    if (!box) return;
    var was = box.value;
    if (p && +p.lock_credit) {
      box.value = p.credit_days || 0; box.disabled = true; box.title = 'Credit days locked for ' + p.name; box.setAttribute('data-cdlock', '1');
    } else if (box.getAttribute('data-cdlock')) {
      box.disabled = false; box.title = ''; box.removeAttribute('data-cdlock'); if (p) box.value = p.credit_days || 0;
    }
    if (box.value !== was) box.dispatchEvent(new Event('input', {bubbles: true}));
  }
  function apply() {
    if ($('dp')) lockBox($('dcd'), party($('dp').value));                                    /* purchase / sale bill */
    for (var i = 0; i < 60; i++) { var bp = $('bp' + i); if (bp) lockBox($('bc' + i), party(bp.value)); }   /* mill trip: sale parties */
    D.querySelectorAll('select[id^="mpm"]').forEach(function (s) { lockBox($('mpd' + s.id.slice(3)), party(s.value)); });   /* counter mill pickups */
  }
  var queued = false;
  function soon() { if (queued) return; queued = true; setTimeout(function () { queued = false; try { apply(); } catch (e) {} }, 50); }
  D.addEventListener('change', soon, true);
  if (D.body) new MutationObserver(soon).observe(D.body, {childList: true, subtree: true});

  /* Parties screen: lock or unlock a party's credit days (admin only) */
  function save(id, days, lock) {
    if (!id) return W.msg($('cdm'), 'Choose the party');
    var d = +days;
    if (days === '' || !(d >= 0 && d <= 365)) return W.msg($('cdm'), 'Credit days must be between 0 and 365');
    W.api('POST', '/api/parties/' + id + '/credit', {credit_days: d, lock: !!lock}).then(function () { return W.loadMasters(); }).then(function () { W.go('parties'); })
      .catch(function (e) { W.msg($('cdm'), e.message); });
  }
  function card() {
    if (!$('main') || $('cdlock') || !(W.can && W.can('users'))) return;
    var ps = (W.PARTS || []).slice().sort(function (a, b) { return a.name < b.name ? -1 : a.name > b.name ? 1 : 0; }), locked = ps.filter(function (p) { return +p.lock_credit; });
    var h = '<div class="card" id="cdlock"><h3>Lock credit days</h3><p class="muted" style="margin:2px 0 8px">A locked party gets these credit days on every bill: purchase, sale, mill pickup and mill trip. Nobody can change them on the bill.</p>' +
      '<div class="row" style="align-items:flex-end"><label style="flex:1;min-width:220px">Party<select id="cdp"><option value="">Choose</option>' +
      ps.map(function (p) { return '<option value="' + p.id + '">' + esc(p.name) + ' (' + kindName(p.kind) + ')</option>'; }).join('') + '</select></label>' +
      '<label>Credit days<input id="cdd" type="number" min="0" max="365" style="width:90px"></label>' +
      '<label style="flex-direction:row;align-items:center;gap:6px"><input id="cdl" type="checkbox" checked> Lock</label><button id="cds" type="button">Save</button></div><div id="cdm"></div>' +
      (locked.length ? '<table style="margin-top:8px"><tr><th>Locked party</th><th>Kind</th><th class="r">Credit days</th><th></th></tr>' +
        locked.map(function (p) { return '<tr><td>' + esc(p.name) + '</td><td>' + kindName(p.kind) + '</td><td class="r">' + (p.credit_days || 0) + '</td><td><button class="sec2" type="button" data-unlock="' + p.id + '">Unlock</button></td></tr>'; }).join('') + '</table>'
        : '<p class="muted" style="margin:8px 0 0">No party is locked yet.</p>') + '</div>';
    var h2 = $('main').querySelector('h2');
    if (h2) h2.insertAdjacentHTML('afterend', h); else $('main').insertAdjacentHTML('afterbegin', h);
    $('cdp').onchange = function () { var p = party(this.value); $('cdd').value = p ? (p.credit_days || 0) : ''; $('cdl').checked = true; };
    $('cds').onclick = function () { save($('cdp').value, $('cdd').value, $('cdl').checked); };
    $('cdlock').querySelectorAll('[data-unlock]').forEach(function (b) { b.onclick = function () { var p = party(b.getAttribute('data-unlock')); if (p) save(p.id, p.credit_days || 0, false); }; });
  }
  var _parties = W.SCREENS && W.SCREENS.parties;
  if (_parties) W.SCREENS.parties = async function () { var r = await _parties.apply(this, arguments); try { card(); } catch (e) {} return r; };
})();

/* v11u - post dated cheques: cheques we got and cheques we gave.
   A cheque is only a note until it is realised: it shows under the party's statement and under our bank's statement
   ("not yet realised", outside the balance). Realise posts it on both sides (party and our bank).
   Dashboard: reminders for cheques due in the next 7 days or past their date, and a warning when a bank is short. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function f2(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function today() { var d = (W.pkNow ? W.pkNow() : new Date()); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function drcr(v) { v = Math.round((+v || 0) * 100) / 100; return f2(Math.abs(v)) + (v > 0 ? ' Dr' : v < 0 ? ' Cr' : ''); }
  function when(r) {
    if (r.status !== 'pending' && r.status !== 'deposited') return '';
    var d = r.days;
    if (d < 0) return '<span class="pq-pill bad">' + (-d) + (d === -1 ? ' day' : ' days') + ' passed</span>';
    if (d === 0) return '<span class="pq-pill bad">due today</span>';
    if (d === 1) return '<span class="pq-pill warn">tomorrow</span>';
    if (d <= 7) return '<span class="pq-pill warn">in ' + d + ' days</span>';
    return '<span class="pq-pill">in ' + d + ' days</span>';
  }
  var STATUS = {pending: 'Waiting', deposited: 'Deposited', cleared: 'Realised', bounced: 'Bounced', cancelled: 'Cancelled'};
  function billsTxt(r) {                                    // v13g: which bills the cheque pays
    if (!r.bills || !r.bills.length) return '';
    return '<div class="pq-sub">Bills: ' + r.bills.map(function (b) { return '<b>' + esc(b.bill) + '</b> Rs ' + fm(b.amount) + (b.due_date ? ' (due ' + dmy(b.due_date) + ')' : ''); }).join(' &middot; ') + '</div>';
  }
  function bankTxt(r) {
    if (r.kind === 'issued') return esc(r.bank_account_name || r.bank || '');
    return esc(r.bank || '') + (r.bank_account_name ? ' <span class="pq-sub">into ' + esc(r.bank_account_name) + '</span>' : '');
  }

  var css = D.createElement('style');
  css.textContent =
    '.pq-pill{display:inline-block;padding:1px 8px;border-radius:10px;font-size:11.5px;background:#e2e8f0;color:#334155;white-space:nowrap;margin-left:4px}' +
    '.pq-pill.bad{background:#fee2e2;color:#b91c1c}.pq-pill.warn{background:#fef3c7;color:#92400e}.pq-pill.ok{background:#dcfce7;color:#166534}' +
    '.pq-sub{font-size:11.5px;color:#64748b}.pq-t{width:100%;border-collapse:collapse;font-size:13px}.pq-t th{text-align:left;font-size:11.5px;text-transform:uppercase;color:#475569;padding:7px 6px;border-bottom:2px solid #e2e8f0;white-space:nowrap}' +
    '.pq-t td{padding:7px 6px;border-bottom:1px solid #eef2f7;vertical-align:top}.pq-t .r{text-align:right;white-space:nowrap}.pq-t tr.late td{background:#fff5f5}.pq-t tr.today td{background:#fffbeb}' +
    '.pq-t tfoot td{font-weight:700;border-top:2px solid #e2e8f0}.pq-act td{background:#f8fafc!important}.pq-acts button{padding:3px 9px;font-size:12px;margin:0 4px 3px 0}' +
    '.pq-box{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:flex-end;padding:6px 2px}.pq-box label{display:flex;flex-direction:column;font-size:12px;color:#475569}' +
    '.pq-msg{padding:8px 10px;border-radius:8px;margin:8px 0;font-size:13px}.pq-msg.ok{background:#dcfce7;color:#166534}.pq-msg.bad{background:#fee2e2;color:#b91c1c}' +
    '.pq-tabs{display:flex;flex-wrap:wrap;gap:6px;align-items:flex-end}.pq-tabs .on{outline:2px solid #1e3a8a}.pq-sum{display:flex;flex-wrap:wrap;gap:8px 18px;margin:10px 0;font-size:13px}' +
    '.pq-rem .ad-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:12px}.pq-rem .ad-box{border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;background:#fff}' +
    '.pq-rem h4{margin:0 0 6px;font-size:14px}.pq-short{color:#b91c1c;font-weight:600}.pq-memo{margin-top:12px}';
  D.head.appendChild(css);

  var BANKS = null;
  async function banks() {
    if (!BANKS) BANKS = await W.api('GET', '/api/pdc/banks');
    return BANKS;
  }
  function bankOpts(list, sel) {
    return list.map(function (b) { return '<option value="' + esc(b.code) + '"' + (b.code === sel ? ' selected' : '') + '>' + esc(b.name) + '</option>'; }).join('');
  }
  async function parties() {
    if (W.PARTS && W.PARTS.length) return W.PARTS;
    try { return await W.api('GET', '/api/parties'); } catch (e) { return []; }
  }
  function say(box, t, ok) { if (box) box.innerHTML = t ? '<div class="pq-msg ' + (ok ? 'ok' : 'bad') + '">' + esc(t) + '</div>' : ''; }

  /* ---------------- Post dated cheques screen ---------------- */
  var PS = {st: 'open', kind: '', q: ''}, ROWS = [], PL = [];
  W.SCREENS.pdc = async function (arg) {
    var act = null;
    if (typeof arg === 'string' && /^r\d+$/.test(arg)) { act = +arg.slice(1); PS.st = 'open'; }
    else if (typeof arg === 'string' && arg) PS.st = arg;
    if (typeof W.loadMasters === 'function') { try { await W.loadMasters(); } catch (e) {} }
    var B = await banks(); PL = await parties();
    var tabs = [['open', 'Not yet realised'], ['cleared', 'Realised'], ['bounced', 'Bounced'], ['cancelled', 'Cancelled'], ['all', 'All']];
    var m = $('main');
    m.innerHTML = '<h2>Post dated cheques</h2>' +
      '<p class="muted">A cheque is not in any balance until you press <b>Realise</b>. Till then it shows under the party\'s statement and under our bank\'s statement as "not yet realised". ' +
      'Realise posts it on both sides: the party and our bank. Cheques due in the next 7 days show on the Dashboard.</p>' +
      (can('post') ? '<div class="card noprint"><h3>Add cheque</h3><div class="pq-box">' +
        '<label>Type<select id="pqk"><option value="received">Cheque we got (received from party)</option><option value="issued">Cheque we gave (issued to party)</option></select></label>' +
        '<label>Party<input id="pqp" list="pqpl" placeholder="Type party name" autocomplete="off" style="min-width:250px"></label>' +
        '<label id="pqbaL" style="display:none">Our bank (cheque drawn on)<select id="pqba"><option value="">Choose bank</option>' + bankOpts(B.issued, '') + '</select></label>' +
        '<label id="pqbL">Party\'s bank<input id="pqb" placeholder="e.g. MCB" style="width:120px"></label>' +
        '<label id="pqdaL">Deposit into (optional)<select id="pqda"><option value="">Decide later</option>' + bankOpts(B.received, '') + '</select></label>' +
        '<label>Cheque no<input id="pqn" style="width:110px"></label>' +
        '<label>Amount (Rs)<input id="pqa" type="number" min="0" step="any" style="width:120px" onwheel="this.blur()"></label>' +
        '<label>Cheque date<input id="pqd" type="date"></label>' +
        '<label><span id="pqrT">Received on</span><input id="pqr" type="date" value="' + today() + '"></label>' +
        '<label>Note<input id="pqnote" style="width:170px"></label>' +
        '<button id="pqbtn" type="button">Add cheque</button></div><div id="pqbills"></div><div id="pqm"></div>' +
        '<datalist id="pqpl">' + PL.map(function (p) { return '<option value="' + esc(p.name) + '">' + esc(p.kind || '') + '</option>'; }).join('') + '</datalist></div>' : '') +
      '<div class="card"><div class="pq-tabs noprint">' + tabs.map(function (t) {
        return '<button type="button" class="' + (t[0] === PS.st ? 'on' : 'sec2') + '" data-st="' + t[0] + '">' + t[1] + '</button>'; }).join('') +
      '<label style="margin-left:8px">Show<select id="pqfk"><option value="">Both</option><option value="received">Cheques we got</option><option value="issued">Cheques we gave</option></select></label>' +
      '<label>Search<input id="pqs" placeholder="Party, cheque no, bank" style="width:190px"></label></div>' +
      '<div id="pqmsg"></div><div id="pqsum" class="pq-sum"></div><div id="pqlist"><p class="muted">Loading...</p></div></div>';
    [].forEach.call(m.querySelectorAll('.pq-tabs button[data-st]'), function (b) { b.onclick = function () { W.go('pdc', b.getAttribute('data-st')); }; });
    $('pqfk').value = PS.kind; $('pqs').value = PS.q;
    $('pqfk').onchange = function () { PS.kind = this.value; loadList(); };
    $('pqs').oninput = function () { PS.q = this.value; draw(); };
    if ($('pqbtn')) wireAdd();
    await loadList(act);
  };

  function wireAdd() {
    function kind() {
      var iss = $('pqk').value === 'issued';
      $('pqbaL').style.display = iss ? '' : 'none'; $('pqbL').style.display = iss ? 'none' : ''; $('pqdaL').style.display = iss ? 'none' : '';
      $('pqrT').textContent = iss ? 'Given on' : 'Received on';
    }
    $('pqk').onchange = function () { kind(); loadBills(); }; kind();
    /* v13g: the party's unpaid bills - tick the ones this cheque is for; amount and date come from them */
    var BL = {pid: null, kind: null, rows: [], autoNote: ''};
    function partyOf() { var n = $('pqp').value.trim().toLowerCase(); return PL.filter(function (x) { return String(x.name).toLowerCase() === n; })[0]; }
    async function loadBills() {
      var box = $('pqbills'), p = partyOf(), k = $('pqk').value;
      if (!p) { BL = {pid: null, kind: null, rows: [], autoNote: BL.autoNote}; box.innerHTML = ''; return; }
      if (BL.pid === p.id && BL.kind === k) return;
      BL.pid = p.id; BL.kind = k; BL.rows = [];
      box.innerHTML = '<p class="pq-sub">Finding the unpaid bills of ' + esc(p.name) + '...</p>';
      var d; try { d = await W.api('GET', '/api/pdc/bills?party_id=' + p.id + '&kind=' + k, 0, 0, 0, 1); } catch (e) { box.innerHTML = ''; return; }
      if (BL.pid !== p.id || BL.kind !== k) return;
      if (!d.fits) { box.innerHTML = ''; return; }
      BL.rows = d.bills.map(function (b) { return {b: b, on: false, v: ''}; });
      if (!BL.rows.length) { box.innerHTML = '<p class="pq-sub" style="margin:6px 0">' + esc(p.name) + ' has no unpaid bill.' + (d.advance ? ' Advance already: Rs ' + fm(d.advance) : '') + '</p>'; return; }
      box.innerHTML = '<div class="pq-memo" style="border:1px solid #e2e8f0;border-radius:10px;padding:8px 10px;background:#f8fafc">' +
        '<b>Which bills is this cheque for?</b> <span class="pq-sub">Tick the bills: the amount is their unpaid total and the cheque date is their due date. You can lower an amount for part of a bill.</span>' +
        '<div style="overflow-x:auto"><table class="pq-t" style="margin-top:6px"><thead><tr><th><input type="checkbox" id="pqball" title="All"></th><th>Bill</th><th>Bill date</th><th>Due date</th><th class="r">Unpaid</th><th>Already on a cheque</th><th class="r">This cheque</th></tr></thead><tbody>' +
        BL.rows.map(function (x, i) {
          var b = x.b, busy = +b.cheque_amount > 0;
          return '<tr><td><input type="checkbox" data-bk="' + i + '"' + (+b.free > 0 ? '' : ' disabled') + '></td><td><b>' + esc(b.invoice || b.vno) + '</b>' + (b.part ? '<div class="pq-sub">' + esc(b.part) + '</div>' : '') + '</td>' +
            '<td>' + dmy(b.date) + '</td><td>' + dmy(b.due_date) + (b.days_late ? ' <span class="pq-pill bad">' + b.days_late + (b.days_late === 1 ? ' day' : ' days') + ' late</span>' : '') + '</td><td class="r">' + fm(b.open) + '</td>' +
            '<td>' + (busy ? '<span class="pq-pill warn">Rs ' + fm(b.cheque_amount) + ' on ' + esc(b.cheques.join(', ')) + '</span>' : '-') + '</td>' +
            '<td class="r"><input type="number" min="0" step="any" data-bv="' + i + '" style="width:110px" onwheel="this.blur()" placeholder="' + fm(b.free) + '"></td></tr>';
        }).join('') + '</tbody></table></div><div id="pqbsum" class="pq-sub" style="margin-top:4px"></div></div>';
      var box2 = $('pqbills');
      box2.querySelectorAll('[data-bk]').forEach(function (c) {
        c.onchange = function () { var x = BL.rows[+c.getAttribute('data-bk')]; x.on = c.checked; x.v = c.checked ? String(x.b.free) : ''; box2.querySelector('[data-bv="' + c.getAttribute('data-bk') + '"]').value = x.v; billsSum(); };
      });
      box2.querySelectorAll('[data-bv]').forEach(function (inp) {
        inp.oninput = function () { var i = +inp.getAttribute('data-bv'), x = BL.rows[i]; x.v = inp.value; x.on = +inp.value > 0; box2.querySelector('[data-bk="' + i + '"]').checked = x.on; billsSum(); };
      });
      $('pqball').onchange = function () { var on = this.checked; BL.rows.forEach(function (x, i) { if (!(+x.b.free > 0)) return; x.on = on; x.v = on ? String(x.b.free) : ''; box2.querySelector('[data-bk="' + i + '"]').checked = on; box2.querySelector('[data-bv="' + i + '"]').value = x.v; }); billsSum(); };
    }
    function chosen() { return BL.rows.filter(function (x) { return x.on && +x.v > 0; }); }
    function billsSum() {
      var ch = chosen(), tot = 0, due = '';
      ch.forEach(function (x) { tot += +x.v; if (x.b.due_date > due) due = x.b.due_date; });
      tot = Math.round(tot * 100) / 100;
      var el = $('pqbsum');
      if (!ch.length) { if (el) el.innerHTML = 'No bill ticked: type the amount and date yourself.'; return; }
      $('pqa').value = tot;                                            // the amount from the bills
      if (due) $('pqd').value = due;                                   // the date from their due date (the latest of them)
      var note = 'For ' + ch.map(function (x) { return x.b.invoice || x.b.vno; }).join(', ');
      if (!$('pqnote').value || $('pqnote').value === BL.autoNote) { $('pqnote').value = note; BL.autoNote = note; }
      var dues = ch.map(function (x) { return x.b.due_date; }).filter(function (v, i, a) { return a.indexOf(v) === i; });
      if (el) el.innerHTML = 'Cheque amount: <b>Rs ' + fm(tot) + '</b> (' + ch.length + ' bill' + (ch.length > 1 ? 's' : '') + ') &middot; Cheque date: <b>' + dmy(due) + '</b>' +
        (dues.length > 1 ? ' (the latest due date; the bills are due on ' + dues.map(dmy).join(', ') + ')' : ' (the bill\'s due date)') + '. You can still change the date.';
    }
    $('pqp').addEventListener('change', loadBills);
    $('pqp').addEventListener('blur', loadBills);
    $('pqa').addEventListener('input', function () {
      var el = $('pqbsum'), ch = chosen(), tot = 0; ch.forEach(function (x) { tot += +x.v; });
      if (el && ch.length && Math.abs((+this.value || 0) - tot) > 0.004) el.innerHTML = '<span class="pq-pill ' + ((+this.value || 0) < tot ? 'bad' : 'warn') + '">The ticked bills add up to Rs ' + fm(tot) + '</span>' +
        ((+this.value || 0) < tot ? ' The cheque cannot be less than the bills ticked.' : ' The rest stays as an advance (pays the oldest bills).');
    });
    var order = ['pqk', 'pqp', 'pqba', 'pqb', 'pqda', 'pqn', 'pqa', 'pqd', 'pqr', 'pqnote'];
    order.forEach(function (id, i) {
      $(id).addEventListener('keydown', function (e) {
        if (e.key !== 'Enter') return;
        e.preventDefault();
        for (var k = i + 1; k < order.length; k++) { var el = $(order[k]); if (el && el.parentNode.style.display !== 'none' && el.offsetParent !== null) { el.focus(); return; } }
        $('pqbtn').click();
      });
    });
    $('pqbtn').onclick = function () {
      var name = $('pqp').value.trim().toLowerCase(), iss = $('pqk').value === 'issued';
      var p = PL.filter(function (x) { return String(x.name).toLowerCase() === name; })[0];
      if (!p) { say($('pqm'), 'Choose the party from the list (type and pick the name).'); $('pqp').focus(); return; }
      if (iss && !$('pqba').value) { say($('pqm'), 'Choose our bank account this cheque is drawn on.'); $('pqba').focus(); return; }
      if (!$('pqd').value) { say($('pqm'), 'Enter the cheque date.'); $('pqd').focus(); return; }
      var body = {kind: $('pqk').value, party_id: p.id, cheque_no: $('pqn').value, amount: +$('pqa').value, cheque_date: $('pqd').value,
        received_date: $('pqr').value, note: $('pqnote').value, bank: iss ? '' : $('pqb').value, bank_account: iss ? $('pqba').value : $('pqda').value,
        bills: BL.pid === p.id ? chosen().map(function (x) { return {bill_line_id: x.b.bill_line_id, amount: +x.v}; }) : []};
      $('pqbtn').disabled = true;
      W.api('POST', '/api/pdc', body).then(function () {
        say($('pqm'), (iss ? 'Cheque to ' : 'Cheque from ') + p.name + ' added (Rs ' + fm(body.amount) + ', dated ' + dmy(body.cheque_date) +
          (body.bills.length ? ', for ' + body.bills.length + ' bill' + (body.bills.length > 1 ? 's' : '') : '') +
          '). It shows in the party\'s statement as not yet realised; the balance does not change.', true);
        ['pqp', 'pqb', 'pqn', 'pqa', 'pqd', 'pqnote'].forEach(function (id) { $(id).value = ''; });
        BL = {pid: null, kind: null, rows: [], autoNote: ''}; $('pqbills').innerHTML = '';
        $('pqbtn').disabled = false; $('pqp').focus(); PS.st = 'open'; loadList();
      }).catch(function (e) { $('pqbtn').disabled = false; say($('pqm'), e.message); });
    };
  }

  async function loadList(act) {
    try {
      ROWS = await W.api('GET', '/api/pdc?status=' + (PS.st === 'all' ? '' : PS.st) + (PS.kind ? '&kind=' + PS.kind : ''));
      draw(act);
    } catch (e) { $('pqlist').innerHTML = '<p class="pq-msg bad">' + esc(e.message) + '</p>'; }
  }

  function draw(act) {
    var q = (PS.q || '').trim().toLowerCase();
    var rows = ROWS.filter(function (r) { return !q || [r.party, r.cheque_no, r.bank, r.bank_account_name, r.note, String(r.amount)].join(' ').toLowerCase().indexOf(q) >= 0; });
    var tg = 0, ti = 0, ng = 0, ni = 0, late = 0;
    rows.forEach(function (r) { if (r.kind === 'received') { tg += r.amount; ng++; } else { ti += r.amount; ni++; } if (r.flag === 'overdue') late++; });
    $('pqsum').innerHTML = '<span>Cheques we got: <b>Rs ' + fm(tg) + '</b> (' + ng + ')</span><span>Cheques we gave: <b>Rs ' + fm(ti) + '</b> (' + ni + ')</span>' +
      (late ? '<span class="pq-pill bad">' + late + ' past their date</span>' : '');
    var post = can('post');
    $('pqlist').innerHTML = rows.length ? '<div style="overflow-x:auto"><table class="pq-t"><thead><tr><th>Cheque date</th><th>Type</th><th>Party</th><th>Cheque no</th><th>Bank</th><th class="r">Amount</th><th>Status</th><th class="noprint"></th></tr></thead><tbody>' +
      rows.map(function (r) {
        var open = r.status === 'pending' || r.status === 'deposited';
        var acts = !open || !post ? '' : '<span class="pq-acts"><button type="button" data-a="clear" data-id="' + r.id + '">Realise</button>' +
          (r.kind === 'received' && r.status === 'pending' ? '<button type="button" class="sec2" data-a="deposit" data-id="' + r.id + '">Deposited</button>' : '') +
          '<button type="button" class="sec2" data-a="bounce" data-id="' + r.id + '">Bounced</button>' +
          (r.status === 'pending' ? '<button type="button" class="sec2" data-a="cancel" data-id="' + r.id + '">Cancel</button>' : '') + '</span>';
        return '<tr id="pqr' + r.id + '" class="' + (r.flag === 'overdue' ? 'late' : r.flag === 'due_today' ? 'today' : '') + '"><td>' + dmy(r.cheque_date) + ' ' + when(r) + '</td>' +
          '<td>' + (r.kind === 'received' ? 'We got' : 'We gave') + '<div class="pq-sub">' + (r.kind === 'received' ? 'received ' : 'given ') + dmy(r.received_date) + '</div></td>' +
          '<td>' + esc(r.party) + (r.note ? '<div class="pq-sub">' + esc(r.note) + '</div>' : '') + billsTxt(r) + '</td><td>' + esc(r.cheque_no) + '</td><td>' + bankTxt(r) + '</td>' +
          '<td class="r"><b>' + fm(r.amount) + '</b></td><td>' + (STATUS[r.status] || esc(r.status)) + (r.cleared_date ? '<div class="pq-sub">' + dmy(r.cleared_date) + '</div>' : '') + '</td>' +
          '<td class="noprint">' + acts + '</td></tr>';
      }).join('') + '</tbody><tfoot><tr><td colspan="5">Total (' + rows.length + ' cheques)</td><td class="r">' + fm(tg + ti) + '</td><td colspan="2"></td></tr></tfoot></table></div>'
      : '<p class="muted">No cheques here.</p>';
    [].forEach.call($('pqlist').querySelectorAll('button[data-a]'), function (b) {
      b.onclick = function () { panel(+b.getAttribute('data-id'), b.getAttribute('data-a')); };
    });
    if (act && rows.some(function (r) { return r.id === act; })) { panel(act, 'clear'); var tr = $('pqr' + act); if (tr) tr.scrollIntoView({block: 'center'}); }
  }

  function panel(id, a) {
    var r = ROWS.filter(function (x) { return x.id === id; })[0]; if (!r) return;
    var old = D.querySelector('.pq-act'); if (old) old.remove();
    var tr = $('pqr' + id); if (!tr) return;
    var B = BANKS || {issued: [], received: []}, rec = r.kind === 'received', head = esc(r.cheque_no) + ' &middot; ' + esc(r.party) + ' &middot; Rs ' + fm(r.amount), h = '';
    if (a === 'clear') {
      var fixed = !rec && r.bank_account;
      var bk = fixed ? '<label>From our bank<input value="' + esc(r.bank_account_name || r.bank_account) + '" disabled style="width:150px"></label>'
        : '<label>' + (rec ? 'Money goes into' : 'From our bank') + '<select id="pxa">' + bankOpts(rec ? B.received : B.issued, r.bank_account || '1210') + '</select></label>';
      h = '<b>Realise cheque ' + head + '</b><div class="pq-sub">' + (rec ? 'Posts: our bank Dr, ' + esc(r.party) + ' Cr (a receipt).' : 'Posts: ' + esc(r.party) + ' Dr, our bank Cr (a payment).') +
        '</div>' + (r.days > 0 ? '<div class="pq-msg bad">This cheque is dated ' + dmy(r.cheque_date) + '. It can be realised on or after that date.</div>' : '') +
        '<div class="pq-box"><label>Realised on<input id="pxd" type="date" value="' + today() + '" max="' + today() + '"></label>' + bk +
        '<button type="button" id="pxb"' + (r.days > 0 ? ' disabled' : '') + '>Realise</button><button type="button" class="sec2" id="pxc">Close</button></div>';
    } else if (a === 'bounce') {
      h = '<b>Cheque bounced: ' + head + '</b><div class="pq-sub">Nothing is posted for the cheque; the party\'s balance stays as it is. Bank charges (if any) go to Bank charges.</div>' +
        '<div class="pq-box"><label>Date<input id="pxd" type="date" value="' + today() + '"></label><label>Bank charges (Rs)<input id="pxch" type="number" min="0" step="any" value="0" style="width:110px"></label>' +
        '<label>Charged by<select id="pxa">' + bankOpts(rec ? B.received : B.issued, r.bank_account || '1210') + '</select></label>' +
        '<button type="button" id="pxb">Mark bounced</button><button type="button" class="sec2" id="pxc">Close</button></div>';
    } else if (a === 'deposit') {
      h = '<b>Cheque deposited: ' + head + '</b><div class="pq-box"><label>Deposited into<select id="pxa">' + bankOpts(B.received, r.bank_account || '1210') + '</select></label>' +
        '<button type="button" id="pxb">Mark deposited</button><button type="button" class="sec2" id="pxc">Close</button></div>';
    } else {
      h = '<b>Cancel cheque ' + head + '?</b><div class="pq-sub">Use this when the cheque is taken back or torn. Nothing is posted.</div>' +
        '<div class="pq-box"><button type="button" id="pxb">Yes, cancel it</button><button type="button" class="sec2" id="pxc">No</button></div>';
    }
    tr.insertAdjacentHTML('afterend', '<tr class="pq-act"><td colspan="8">' + h + '<div id="pxm"></div></td></tr>');
    $('pxc').onclick = function () { var x = D.querySelector('.pq-act'); if (x) x.remove(); };
    $('pxb').onclick = function () {
      var body = {};
      if ($('pxd')) body.date = $('pxd').value;
      if ($('pxa')) body.account = $('pxa').value;
      if ($('pxch')) body.bank_charge = +$('pxch').value || 0;
      $('pxb').disabled = true;
      W.api('POST', '/api/pdc/' + id + '/' + a, body).then(function (res) {
        var t = res && res.pending ? (res.message || 'Sent for approval.') :
          a === 'clear' ? 'Cheque ' + r.cheque_no + ' realised' + (res && res.vno ? ': voucher ' + res.vno + ' posted' : '') + '. ' + r.party + ' and our bank are both updated.' :
          a === 'bounce' ? 'Cheque ' + r.cheque_no + ' marked bounced.' : a === 'deposit' ? 'Cheque ' + r.cheque_no + ' marked deposited.' : 'Cheque ' + r.cheque_no + ' cancelled.';
        say($('pqmsg'), t, true); loadList();
      }).catch(function (e) { $('pxb').disabled = false; say($('pxm'), e.message); });
    };
    var f = $('pxd') || $('pxb'); if (f) f.focus();
  }

  /* ---------------- statement (party / bank): cheques not yet realised ---------------- */
  W.pdcMemo = function (L) {
    var rows = L && L.pdc;
    if (!rows || !rows.length) return '';
    var bal = +L.closing || 0;
    return '<div class="cf-panel pq-memo"><div class="cf-hd"><span class="t">Cheques not yet realised</span><span class="p">&middot; Not in the balance above. The balance moves only when a cheque is realised.</span></div>' +
      '<div class="cf-tw"><table class="cf-t"><thead><tr><th>Cheque date</th><th class="l">Description</th><th>Cheque no</th><th class="n">Debit</th><th class="n">Credit</th><th class="n">Balance if realised</th></tr></thead><tbody>' +
      rows.map(function (r) {
        bal = Math.round((bal + (+r.debit || 0) - (+r.credit || 0)) * 100) / 100;
        var d = r.kind === 'received' ? 'Cheque received from ' + esc(r.party) + (r.bank ? ' (' + esc(r.bank) + ')' : '') + (r.bank_account_name ? ', into ' + esc(r.bank_account_name) : '')
          : 'Cheque given to ' + esc(r.party) + ' from ' + esc(r.bank_account_name || r.bank || 'our bank');
        return '<tr><td>' + dmy(r.cheque_date) + '</td><td class="l">' + d + ' ' + when(r) + (r.status === 'deposited' ? ' <span class="pq-pill">deposited</span>' : '') + billsTxt(r) + '</td><td>' + esc(r.cheque_no) + '</td>' +
          '<td class="n">' + (r.debit ? f2(r.debit) : '-') + '</td><td class="n">' + (r.credit ? f2(r.credit) : '-') + '</td><td class="n"><b>' + drcr(bal) + '</b></td></tr>';
      }).join('') + '</tbody></table></div></div>';
  };

  /* ---------------- dashboard reminders ---------------- */
  var _dash = W.SCREENS.dash;
  if (_dash) W.SCREENS.dash = async function () {
    var r = await _dash.apply(this, arguments);
    try { await remCard(); } catch (x) { if (W.console) console.error('[pdc]', x); }
    return r;
  };

  function remTable(rows, rec) {
    if (!rows.length) return '<p class="muted" style="margin:4px 0">Nothing due.</p>';
    var post = can('post');
    return '<table class="pq-t"><thead><tr><th>Date</th><th>' + (rec ? 'From' : 'To') + '</th><th>Bank</th><th>Cheque</th><th class="r">Amount</th>' + (post ? '<th></th>' : '') + '</tr></thead><tbody>' +
      rows.map(function (r) {
        return '<tr class="' + (r.flag === 'overdue' ? 'late' : r.flag === 'due_today' ? 'today' : '') + '"><td>' + dmy(r.cheque_date) + '<br>' + when(r) + '</td><td>' + esc(r.party) + billsTxt(r) + '</td><td>' + bankTxt(r) + '</td>' +
          '<td>' + esc(r.cheque_no) + '</td><td class="r"><b>' + fm(r.amount) + '</b></td>' +
          (post ? '<td><button type="button" class="pq-go" data-id="' + r.id + '" style="padding:3px 9px;font-size:12px">Realise</button></td>' : '') + '</tr>';
      }).join('') + '</tbody></table>';
  }

  async function remCard() {
    if (!can('view') || $('pqrem')) return;
    var s = await W.api('GET', '/api/pdc/reminders');
    [].forEach.call(D.querySelectorAll('#main h3'), function (h) {
      if (h.textContent.trim() === 'Post dated cheques') { var c = h.closest('.card'); if (c) c.remove(); }
    });
    var gave = s.issued_due || [], got = s.received_due || [];
    var short = (s.bank_cover || []).filter(function (b) { return b.short > 0; });
    var box = D.createElement('div'); box.id = 'pqrem'; box.className = 'card pq-rem';
    box.innerHTML = '<div class="ad-head" style="display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline;justify-content:space-between;margin-bottom:8px">' +
      '<h3 style="margin:0">Cheque reminders</h3><span class="pq-sub">Due in the next ' + (s.days_ahead || 7) + ' days, and cheques past their date' +
      (s.overdue_count ? ' &middot; <span class="pq-pill bad">' + s.overdue_count + ' past their date</span>' : '') +
      (s.due_today_count ? ' <span class="pq-pill bad">' + s.due_today_count + ' due today</span>' : '') + '</span>' +
      '<a class="l" style="cursor:pointer" id="pqall">All post dated cheques</a></div>' +
      (short.length ? '<div class="pq-msg bad">' + short.map(function (b) {
        return esc(b.name) + ': balance Rs ' + fm(b.balance) + ', cheques we gave coming due Rs ' + fm(b.due) + ' - short by Rs ' + fm(b.short) + '. Put money in this bank.'; }).join('<br>') + '</div>' : '') +
      (!gave.length && !got.length ? '<p class="muted" style="margin:4px 0">No cheque is due in the next ' + (s.days_ahead || 7) + ' days.</p>' :
      '<div class="ad-grid"><div class="ad-box"><h4>Cheques we gave (money goes out of our bank)</h4>' + remTable(gave, false) +
      ((s.bank_cover || []).length ? '<div class="pq-sub" style="margin-top:6px">' + s.bank_cover.map(function (b) {
        return esc(b.name) + ': balance Rs ' + fm(b.balance) + ', due Rs ' + fm(b.due) + (b.short > 0 ? ' <span class="pq-short">short Rs ' + fm(b.short) + '</span>' : ' <span class="pq-pill ok">enough</span>'); }).join(' &middot; ') + '</div>' : '') +
      '</div><div class="ad-box"><h4>Cheques we got (deposit in the bank)</h4>' + remTable(got, true) + '</div></div>') +
      '<p class="pq-sub" style="margin:8px 0 0">Not yet realised in total: cheques we got Rs ' + fm(s.received_open) + ' (' + (s.received_count || 0) + ') &middot; cheques we gave Rs ' + fm(s.issued_open) + ' (' + (s.issued_count || 0) + ')</p>';
    var cards = D.querySelector('#main .cards');
    if (cards && cards.parentNode) cards.parentNode.insertBefore(box, cards.nextSibling);
    else { var m = $('main'); if (!m) return; m.insertBefore(box, m.children[1] || null); }
    $('pqall').onclick = function () { W.go('pdc'); };
    [].forEach.call(box.querySelectorAll('.pq-go'), function (b) { b.onclick = function () { W.go('pdc', 'r' + b.getAttribute('data-id')); }; });
  }
})();

/* Karvaan v12e - user security on the dashboard (owner / admin).
   Lock a user (signed out at once on every device, cannot log in until unlocked), unlock, sign a user out of every device,
   and the emergency lock of every other user. The server checks the right and writes every action in the audit log. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function ago(s) { if (s == null) return 'never'; return s < 60 ? 'just now' : s < 3600 ? Math.floor(s / 60) + ' min ago' : s < 86400 ? Math.floor(s / 3600) + ' h ago' : Math.floor(s / 86400) + ' days ago'; }

  var st = D.createElement('style');
  st.textContent =
    '#usec .us-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px 14px;margin-bottom:8px}#usec .us-head h3{margin:0}' +
    '#usec .us-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center}#usec .us-tools input{min-width:200px}' +
    '#usec .us-w{overflow-x:auto}#usec table{width:100%;border-collapse:collapse;font-size:13.5px}#usec td,#usec th{padding:7px 6px;border-bottom:1px solid #eef2f7;text-align:left;vertical-align:middle}' +
    '#usec .us-sub{font-size:11.5px;color:#64748b}#usec .us-role{display:inline-block;padding:1px 7px;border-radius:9px;background:#eef2ff;color:#3730a3;font-size:11px;margin-left:6px}' +
    '#usec .us-on{color:#15803d;font-weight:700}#usec .us-lk{color:#b91c1c;font-weight:700}#usec .us-acts{white-space:nowrap;text-align:right}#usec .us-acts button{margin:2px 0 2px 6px;padding:6px 12px}' +
    '#usec .us-emg{background:#b91c1c!important;color:#fff!important;border-color:#b91c1c!important;font-weight:700}#usec .us-ok{background:#15803d!important;color:#fff!important;border-color:#15803d!important}' +
    '#usec .us-msg{margin:6px 0 0}';
  D.head.appendChild(st);

  var _dash = W.SCREENS.dash;
  if (_dash) W.SCREENS.dash = async function () {
    var r = await _dash.apply(this, arguments);
    try { if (can('users')) await panel(); } catch (x) {}
    return r;
  };

  async function panel() {
    var m = $('main'); if (!m || $('usec')) return;
    var box = D.createElement('div'); box.id = 'usec'; box.className = 'card';
    box.innerHTML = '<div class="muted">Loading users...</div>';
    var first = m.querySelector('.card');
    if (first && first.parentNode) first.parentNode.insertBefore(box, first.nextSibling); else m.appendChild(box);
    await draw();
  }

  async function draw(note, ok) {
    var el = $('usec'); if (!el) return;
    var d = await W.api('GET', '/api/security/users', 0, 0, 0, 1);
    var others = d.users.filter(function (u) { return !u.me && u.active; }).length;
    var rows = d.users.map(function (u) {
      var status;
      if (!u.active) status = '<span class="us-lk">&#128274; Locked</span>' + (u.locked ? '<div class="us-sub">' + esc(u.locked.at) + ' by ' + esc(u.locked.by) + ' &middot; ' + esc(u.locked.reason) + '</div>' : '');
      else if (u.online) status = '<span class="us-on">&#9679; Online now</span><div class="us-sub">' + u.online + (u.online === 1 ? ' device' : ' devices') + '</div>';
      else status = 'Active<div class="us-sub">' + (u.logged_in ? 'logged in, ' : '') + 'last seen ' + ago(u.last_seen) + '</div>';
      var acts = u.me ? '<span class="us-sub">You</span>' : !u.active
        ? '<button type="button" class="us-ok" data-a="unlock" data-u="' + esc(u.username) + '">Unlock</button>'
        : '<button type="button" class="sec2" data-a="signout" data-u="' + esc(u.username) + '">Sign out</button><button type="button" class="bad" data-a="lock" data-u="' + esc(u.username) + '">Lock</button>';
      return '<tr><td><b>' + esc(u.username) + '</b><span class="us-role">' + esc(u.role) + '</span>' + (u.full_name ? '<div class="us-sub">' + esc(u.full_name) + '</div>' : '') + '</td>' +
        '<td>' + status + '</td><td class="us-acts">' + acts + '</td></tr>';
    }).join('');
    var emg = d.emergency.length
      ? '<button type="button" class="us-ok" data-a="unlock-all">Unlock the ' + d.emergency.length + ' users of the emergency lock</button>'
      : (others ? '<button type="button" class="us-emg" data-a="lock-all">Emergency: lock all ' + others + ' other users</button>' : '');
    el.innerHTML = '<div class="us-head"><div><h3>User security</h3><div class="us-sub">Lock = the user is signed out at once on every device and cannot log in until you unlock. ' +
      'Sign out = logged out everywhere, can log in again. <a class="l" onclick="go(\'useract\')">Working time of each user &rarr;</a></div></div><div class="us-tools"><input id="usreason" placeholder="Reason (written in the audit log)" autocomplete="off">' + emg + '</div></div>' +
      '<div class="us-w"><table><tr><th>User</th><th>Status</th><th></th></tr>' + rows + '</table></div>' +
      (note ? '<div class="msg ' + (ok ? 'k' : 'e') + ' us-msg">' + esc(note) + '</div>' : '');
    [].forEach.call(el.querySelectorAll('button[data-a]'), function (b) {
      b.onclick = function () { act(b.getAttribute('data-a'), b.getAttribute('data-u'), b); };
    });
  }

  async function act(what, name, b) {
    var reason = ($('usreason') || {}).value || '';
    var ask = {
      lock: 'Lock ' + name + '? ' + name + ' is signed out now on every device and cannot log in until you unlock.',
      signout: 'Sign ' + name + ' out of every device now? ' + name + ' can log in again.',
      'lock-all': 'EMERGENCY: lock every other user now? All of them are signed out at once on every device and cannot log in until you unlock them.',
      'unlock-all': 'Unlock the users locked by the emergency lock?'
    }[what];
    if (ask && !W.confirm(ask)) return;
    var url = what === 'lock-all' || what === 'unlock-all' ? '/api/security/' + what : '/api/security/' + what + '/' + encodeURIComponent(name);
    if (b) b.disabled = true;
    try {
      var r = await W.api('POST', url, {reason: reason});
      var note = what === 'lock' ? name + ' is locked and signed out of ' + r.devices + (r.devices === 1 ? ' device.' : ' devices.')
        : what === 'unlock' ? name + ' is unlocked and can log in again.'
        : what === 'signout' ? name + ' is signed out of ' + r.devices + (r.devices === 1 ? ' device.' : ' devices.')
        : what === 'lock-all' ? r.locked.length + ' users locked: ' + (r.locked.join(', ') || 'none') + '.'
        : r.unlocked.length + ' users unlocked: ' + (r.unlocked.join(', ') || 'none') + '.';
      await draw(note, true);
    } catch (e) {
      if (b) b.disabled = false;
      await draw(e.message, false).catch(function () {});
    }
  }
})();

/* Karvaan v12f - user working time.
   Every open ERP screen tells the server once a minute whether it is in front and whether the user typed, clicked or touched.
   Owner / admin: Supervision > User working time - one day with a timeline per user, or the history of many days. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function hm(m) { m = +m || 0; return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + ('0' + (m % 60)).slice(-2) + ' min'; }
  function clock(m) { return ('0' + Math.floor(m / 60)).slice(-2) + ':' + ('0' + (m % 60)).slice(-2); }
  function iso(d) { return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }

  /* ---------------- the signal, once a minute, from every open ERP screen ---------------- */
  var lastInput = 0, inputs = 0;
  ['keydown', 'mousedown', 'touchstart', 'wheel', 'input'].forEach(function (ev) {
    D.addEventListener(ev, function () { lastInput = Date.now(); inputs++; }, {capture: true, passive: true});
  });
  function beat() {
    if (!W.ME) return;
    var h = D.querySelector('#main h2');
    var body = {vis: D.visibilityState === 'visible' ? 1 : 0, act: Date.now() - lastInput < 61000 ? 1 : 0, n: inputs, screen: h ? h.textContent.trim().slice(0, 60) : ''};
    inputs = 0;
    try { W.fetch('/api/presence', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}).catch(function () {}); } catch (x) {}
  }
  W.__seBeat = beat;
  setInterval(beat, 60000);
  setTimeout(beat, 4000);

  /* ---------------- Supervision > User working time ---------------- */
  var st = D.createElement('style');
  st.textContent =
    '.ua-tabs{display:flex;gap:6px;margin-bottom:10px}.ua-tabs button.on{background:#1e3a8a!important;color:#fff!important;border-color:#1e3a8a!important}' +
    '.ua-leg{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:12.5px;color:#475569;margin:6px 0 10px}.ua-leg i{display:inline-block;width:14px;height:10px;border-radius:2px;margin-right:5px;vertical-align:middle}' +
    '.ua-u{border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;margin:10px 0;background:#fff}.ua-uh{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 12px;align-items:baseline}' +
    '.ua-uh b{font-size:15px}.ua-sub{font-size:12px;color:#64748b}.ua-nums{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:13px;margin:4px 0 6px}.ua-nums span b{color:#0f172a}' +
    '.ua-tl{display:block;width:100%;height:28px}.ua-ax{position:relative;height:16px;font-size:10.5px;color:#64748b}.ua-ax span{position:absolute;transform:translateX(-50%);white-space:nowrap}' +
    '.ua-r{display:inline-block;padding:1px 8px;border-radius:9px;font-size:11.5px;font-weight:700}.ua-r.g{background:#dcfce7;color:#166534}.ua-r.a{background:#fef3c7;color:#92400e}.ua-r.b{background:#fee2e2;color:#991b1b}.ua-r.n{background:#f1f5f9;color:#475569}' +
    '.ua-u details{margin-top:6px}.ua-u summary{cursor:pointer;color:#1d4ed8;font-size:13px}.ua-u table{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:6px}' +
    '.ua-u td,.ua-u th{padding:4px 5px;border-bottom:1px solid #f1f5f9;text-align:left}.ua-u .r{text-align:right}.ua-note{font-size:12px;color:#64748b;margin:6px 0}';
  D.head.appendChild(st);

  function rate(r) { var c = r === 'Busy' ? 'g' : r === 'Average' ? 'a' : r === 'Mostly idle' ? 'b' : 'n'; return r ? '<span class="ua-r ' + c + '">' + esc(r) + '</span>' : ''; }
  var COL = {2: '#16a34a', 1: '#f59e0b', 0: '#cbd5e1'}, WHAT = {2: 'Working', 1: 'Open, nobody using it', 0: 'Open in the background'};

  function timeline(u, a, b) {
    var span = Math.max(b - a, 60), tick = Math.max(span / 500, 0.8);
    var r = u.bars.map(function (x) {
      return '<rect x="' + (x[0] - a) + '" y="6" width="' + (x[1] - x[0] + 1) + '" height="16" fill="' + COL[x[2]] + '"><title>' + clock(x[0]) + '-' + clock(x[1] + 1) + ' ' + WHAT[x[2]] + '</title></rect>';
    }).join('');
    var m = u.marks.map(function (x) { return '<rect x="' + (x - a) + '" y="0" width="' + tick + '" height="28" fill="#1e3a8a"><title>Entry saved ' + clock(x) + '</title></rect>'; }).join('');
    var step = span > 720 ? 120 : 60, ax = '';
    for (var h = a; h <= b; h += step) ax += '<span style="left:' + ((h - a) * 100 / span) + '%">' + clock(h) + '</span>';
    return '<svg class="ua-tl" viewBox="0 0 ' + span + ' 28" preserveAspectRatio="none"><rect x="0" y="6" width="' + span + '" height="16" fill="#f1f5f9"/>' + r + m + '</svg><div class="ua-ax">' + ax + '</div>';
  }

  function legend() {
    return '<div class="ua-leg"><span><i style="background:#16a34a"></i>Working (typing, clicking, touching)</span><span><i style="background:#f59e0b"></i>Open, nobody using it</span>' +
      '<span><i style="background:#cbd5e1"></i>Open in the background (another tab or app in front)</span><span><i style="background:#1e3a8a;width:3px"></i>Entry saved</span><span>Empty = ERP closed</span></div>';
  }

  async function showDay() {
    var d = await W.api('GET', '/api/presence/day?date=' + encodeURIComponent($('uad').value), 0, 0, 0, 1), el = $('uar');
    if (!d.users.length) { el.innerHTML = '<p class="muted">Nobody used the ERP on ' + esc(dmy(d.date)) + '.</p>' + note(d); return; }
    var lo = 1440, hi = 0;
    d.users.forEach(function (u) { u.bars.forEach(function (x) { lo = Math.min(lo, x[0]); hi = Math.max(hi, x[1] + 1); }); u.marks.forEach(function (x) { lo = Math.min(lo, x); hi = Math.max(hi, x + 1); }); });
    if (lo >= hi) { lo = 540; hi = 1080; }
    var a = Math.floor(lo / 60) * 60, b = Math.min(1440, Math.ceil(hi / 60) * 60);
    var sum = '<div style="overflow-x:auto"><table><tr><th>User</th><th>Start - End</th><th class="r">ERP open</th><th class="r">Working</th><th class="r">Open, not used</th><th class="r">Working %</th><th class="r">Entries</th><th class="r">Amount</th><th>Rating</th></tr>' +
      d.users.map(function (u) {
        return '<tr><td><b>' + esc(u.user) + '</b> <span class="ua-sub">' + esc(u.role) + '</span></td><td>' + esc(u.first) + (u.last ? ' - ' + esc(u.last) : '') + '</td><td class="r">' + hm(u.open_min) + '</td>' +
          '<td class="r"><b>' + hm(u.work_min) + '</b></td><td class="r">' + hm(u.idle_min + u.bg_min) + '</td><td class="r">' + (u.open_min ? u.work_pct + '%' : '-') + '</td>' +
          '<td class="r">' + u.entries + '</td><td class="r">' + fm(u.amount) + '</td><td>' + rate(u.rating) + '</td></tr>';
      }).join('') + '</table></div>';
    var each = d.users.map(function (u) {
      var ent = u.entry_list.length ? '<table><tr><th>Time</th><th>Entry</th><th>No.</th><th class="r">Amount</th><th>Note</th></tr>' + u.entry_list.map(function (e) {
        return '<tr style="' + (e.deleted || e.voided ? 'color:#b91c1c;text-decoration:line-through' : '') + '"><td>' + esc(e.time) + '</td><td>' + esc(e.type) + '</td><td>' + esc(e.vno) + '</td><td class="r">' + fm(e.amount) + '</td><td>' + esc(e.narration) + '</td></tr>';
      }).join('') + '</table>' : '<p class="ua-sub">No entries saved.</p>';
      var more = '<p class="ua-sub">' + (u.logins.length ? 'Log in / out: ' + u.logins.map(function (l) { return esc(l.time) + ' ' + esc(l.what); }).join(', ') + '<br>' : '') +
        (u.devices.length ? 'Devices: ' + esc(u.devices.join(', ')) + '<br>' : '') +
        (u.screens.length ? 'Screens: ' + u.screens.map(function (s) { return esc(s.screen) + ' (' + hm(s.min) + ')'; }).join(', ') : '') + '</p>';
      return '<div class="ua-u"><div class="ua-uh"><div><b>' + esc(u.user) + '</b> <span class="ua-sub">' + esc(u.role) + (u.full_name ? ' &middot; ' + esc(u.full_name) : '') + (u.active ? '' : ' &middot; locked') + '</span></div>' + rate(u.rating) + '</div>' +
        '<div class="ua-nums"><span>Start <b>' + esc(u.first || '-') + '</b></span><span>End <b>' + esc(u.last || '-') + '</b></span><span>Open <b>' + hm(u.open_min) + '</b></span>' +
        '<span>Working <b>' + hm(u.work_min) + '</b></span><span>Not used <b>' + hm(u.idle_min + u.bg_min) + '</b></span><span>Entries <b>' + u.entries + '</b>' + (u.per_hour != null ? ' (' + u.per_hour + ' per working hour)' : '') + '</span>' +
        (u.deleted ? '<span style="color:#b91c1c">Deleted <b>' + u.deleted + '</b></span>' : '') + '</div>' + timeline(u, a, b) +
        '<details><summary>Entries, log in times, devices and screens</summary>' + ent + more + '</details></div>';
    }).join('');
    el.innerHTML = legend() + sum + each + note(d);
  }

  function note(d) {
    return d.recorded_since ? '<p class="ua-note">Screen time is recorded from ' + esc(dmy(d.recorded_since)) + '. Before that only saved entries and log in times are known.</p>' :
      '<p class="ua-note">Screen time starts recording now; saved entries and log in times are shown for older days.</p>';
  }

  async function showHistory() {
    var u = $('uau').value, d = await W.api('GET', '/api/presence/history?from=' + $('uaf').value + '&to=' + $('uat').value + (u ? '&user=' + encodeURIComponent(u) : ''), 0, 0, 0, 1), el = $('uar');
    var sel = $('uau'); if (sel && sel.options.length <= 1) { sel.innerHTML = '<option value="">All users</option>' + d.users.map(function (x) { return '<option>' + esc(x) + '</option>'; }).join(''); sel.value = u; }
    var tcols = [{h: 'User', k: 'user'}, {h: 'Days', r: 1, k: 'days'}, {h: 'ERP open', r: 1, f: function (r) { return hm(r.open_min); }, csv: function (r) { return r.open_min; }},
      {h: 'Working', r: 1, f: function (r) { return hm(r.work_min); }, csv: function (r) { return r.work_min; }}, {h: 'Open, not used', r: 1, f: function (r) { return hm(r.idle_min); }, csv: function (r) { return r.idle_min; }},
      {h: 'Working %', r: 1, f: function (r) { return r.open_min ? r.work_pct + '%' : '-'; }, csv: function (r) { return r.work_pct; }}, {h: 'Entries', r: 1, k: 'entries'},
      {h: 'Per working hour', r: 1, f: function (r) { return r.per_hour == null ? '-' : r.per_hour; }, csv: function (r) { return r.per_hour == null ? '' : r.per_hour; }},
      {h: 'Amount', r: 1, f: function (r) { return fm(r.amount); }, csv: function (r) { return r.amount; }}, {h: 'Rating', raw: 1, f: function (r) { return rate(r.rating); }, csv: function (r) { return r.rating; }}];
    var dcols = [{h: 'Date', f: function (r) { return dmy(r.day); }, csv: function (r) { return r.day; }}, {h: 'User', k: 'user'}, {h: 'Start', k: 'first'}, {h: 'End', k: 'last'},
      {h: 'ERP open', r: 1, f: function (r) { return hm(r.open_min); }, csv: function (r) { return r.open_min; }}, {h: 'Working', r: 1, f: function (r) { return hm(r.work_min); }, csv: function (r) { return r.work_min; }},
      {h: 'Open, not used', r: 1, f: function (r) { return hm(r.idle_min); }, csv: function (r) { return r.idle_min; }}, {h: 'Working %', r: 1, f: function (r) { return r.open_min ? r.work_pct + '%' : '-'; }, csv: function (r) { return r.work_pct; }},
      {h: 'Entries', r: 1, k: 'entries'}, {h: 'Amount', r: 1, f: function (r) { return fm(r.amount); }, csv: function (r) { return r.amount; }}, {h: 'Log ins', r: 1, k: 'logins'},
      {h: 'Rating', raw: 1, f: function (r) { return rate(r.rating); }, csv: function (r) { return r.rating; }}];
    el.innerHTML = '<h3 style="margin:6px 0">Each user, ' + esc(dmy(d.from)) + ' to ' + esc(dmy(d.to)) + '</h3>' + (d.totals.length ? W.table(tcols, d.totals) : '<p class="muted">Nothing in these days.</p>') +
      '<h3 style="margin:14px 0 6px">Day by day</h3>' + (d.rows.length ? W.table(dcols, d.rows) + W.tools('user_working_time.csv', dcols, d.rows) : '<p class="muted">Nothing in these days.</p>') + note(d);
  }

  W.SCREENS.useract = async function (arg) {
    var mode = arg === 'history' ? 'history' : 'day', t = (W.pkNow ? W.pkNow() : new Date()), w = new Date(t.getTime() - 6 * 86400000);
    $('main').innerHTML = '<h2>User working time</h2><div class="card"><div class="ua-tabs noprint"><button type="button" class="sec2' + (mode === 'day' ? ' on' : '') + '" onclick="go(\'useract\')">One day</button>' +
      '<button type="button" class="sec2' + (mode === 'history' ? ' on' : '') + '" onclick="go(\'useract\',\'history\')">History</button></div>' +
      '<div class="row noprint">' + (mode === 'day' ? '<label>Date<input id="uad" type="date" value="' + iso(t) + '"></label>' :
        '<label>From<input id="uaf" type="date" value="' + iso(w) + '"></label><label>To<input id="uat" type="date" value="' + iso(t) + '"></label><label>User<select id="uau"><option value="">All users</option></select></label>') +
      '<button type="button" id="uag">Show</button></div><div id="uar"><p class="muted">Loading...</p></div></div>';
    var run = mode === 'day' ? showDay : showHistory;
    $('uag').onclick = function () { run().catch(function (e) { $('uar').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }); };
    await run().catch(function (e) { $('uar').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; });
  };
  var sg = (Array.isArray(W.MENU) ? W.MENU : []).filter(function (g) { return g.k === 'sup'; })[0];
  if (sg && !sg.items.some(function (x) { return x[1] === 'useract'; })) sg.items.push(['User working time', 'useract', '', 'users']);
})();

/* Karvaan v12g - My work: every user's pending work in one place, number badges in the menu, and notifications.
   The server counts the work of each user by the user's rights. The menu shows the count next to each option, the bell
   shows new notifications, and the owner / manager can give a task or send a note to one user, a role or everyone. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }
  function post(u, b) { return W.api('POST', u, b || {}); }
  function bdg(n) { return '<b class="wk-b">' + (n > 99 ? '99+' : n) + '</b>'; }
  function jgo(g) { return g ? ' data-wkgo="' + esc(JSON.stringify(g)) + '"' : ''; }
  var S = {sum: null, last: 0, busy: false, greeted: false, lastAt: 0, user: '', work: null, ac: null};
  var SOUND = true;
  try { SOUND = W.localStorage.getItem('se_wk_sound') !== 'off'; } catch (x) {}

  var st = D.createElement('style');
  st.textContent =
    '.wk-b{display:inline-block;min-width:18px;height:18px;line-height:18px;padding:0 5px;margin-left:6px;border-radius:9px;background:#dc2626;color:#fff!important;font-size:11px;font-weight:700;font-style:normal;text-align:center;vertical-align:middle;box-sizing:border-box}' +
    'nav a.gh .wk-b{margin-left:0}' +
    '#wk-bell{position:absolute;right:14px;top:50%;transform:translateY(-50%);z-index:5}#wk-bell.fx{position:fixed;top:8px;right:10px;transform:none;z-index:70}' +
    '#wk-bell button{display:inline-flex;align-items:center;gap:6px;padding:6px 10px;border-radius:10px;background:#eef4ff;border:1px solid #bcd0f7;color:#1e3a8a;font-weight:700;cursor:pointer;line-height:1}' +
    '#wk-bell button:hover{background:#dbeafe}#wk-bell .wk-b{margin-left:0}' +
    '#wk-panel{position:fixed;z-index:400;width:370px;max-width:calc(100vw - 16px);max-height:72vh;overflow:auto;background:#fff;border:1px solid #dbe3ef;border-radius:12px;box-shadow:0 14px 34px rgba(15,40,80,.24)}' +
    '#wk-panel .wk-ph{display:flex;justify-content:space-between;align-items:center;padding:10px 12px;border-bottom:1px solid #eef2f7;font-weight:700;color:#1f3a5f}' +
    '.wk-nl{padding:9px 12px;border-bottom:1px solid #f1f5f9;cursor:pointer}.wk-nl:hover{background:#f8fafc}.wk-nl.un{background:#eff6ff}' +
    '.wk-nl b{display:block;font-size:13.5px;color:#0f172a}.wk-nl span{display:block;font-size:12.5px;color:#475569;margin-top:1px}.wk-nl i{display:block;font-style:normal;font-size:11px;color:#94a3b8;margin-top:2px}' +
    '#wk-panel .wk-pf{display:flex;flex-wrap:wrap;gap:8px;padding:10px 12px}' +
    '#wk-toasts{position:fixed;right:16px;bottom:100px;z-index:500;display:flex;flex-direction:column;gap:8px;width:360px;max-width:calc(100vw - 16px)}' +
    '.wk-toast{position:relative;background:#1e3a8a;color:#fff;border-radius:12px;padding:11px 32px 11px 14px;box-shadow:0 10px 26px rgba(15,40,80,.3);cursor:pointer;font-size:13.5px;animation:wkin .25s ease}' +
    '.wk-toast b{display:block;font-size:14px}.wk-toast span{display:block;opacity:.92;margin-top:2px}.wk-toast .x{position:absolute;right:10px;top:7px;color:#fff;font-size:18px;line-height:1;text-decoration:none;opacity:.8}' +
    '@keyframes wkin{from{transform:translateY(8px);opacity:0}to{transform:none;opacity:1}}' +
    '.wk-tabs{display:flex;flex-wrap:wrap;gap:6px}.wk-tabs button.on{background:#1e3a8a!important;color:#fff!important;border-color:#1e3a8a!important}' +
    '.wk-hero{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;justify-content:space-between}' +
    '.wk-big{display:flex;align-items:baseline;gap:10px}.wk-big b{font-size:34px;line-height:1;color:#b91c1c}.wk-big b.ok{color:#15803d}.wk-big span{font-size:15px;color:#334155;font-weight:600}' +
    '.wk-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;width:100%}.wk-chip{display:inline-flex;align-items:center;gap:6px;padding:5px 11px;border-radius:999px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;font-size:12.5px;font-weight:600;cursor:pointer}' +
    '.wk-chip:hover{background:#fee2e2}.wk-chip b{font-size:13px}' +
    '.wk-area h3{margin:0 0 4px;font-size:15px;color:#1f3a5f}' +
    '.wk-it{border:1px solid #e2e8f0;border-radius:10px;margin:8px 0;background:#fff}.wk-ih{display:flex;align-items:center;gap:12px;padding:10px 12px;cursor:pointer}.wk-ih:hover{background:#f8fafc}' +
    '.wk-n{flex:none;min-width:42px;height:42px;padding:0 6px;border-radius:10px;background:#fee2e2;color:#b91c1c;font-weight:800;font-size:19px;display:flex;align-items:center;justify-content:center;box-sizing:border-box}' +
    '.wk-it.soft .wk-n{background:#f1f5f9;color:#475569}.wk-t{flex:1;min-width:0}.wk-t b{display:block;font-size:14.5px;color:#0f172a}.wk-t span{display:block;font-size:12.5px;color:#64748b}' +
    '.wk-amt{font-weight:700;color:#0f172a;white-space:nowrap}.wk-go{flex:none;color:#1d4ed8;font-weight:600;font-size:13px;white-space:nowrap}' +
    '.wk-rows{border-top:1px solid #eef2f7;padding:2px 12px 8px}.wk-r{display:flex;gap:10px;align-items:flex-start;padding:8px 0;border-bottom:1px dashed #e9eef5}.wk-r:last-child{border-bottom:0}' +
    '.wk-r .rt{flex:1;min-width:0}.wk-r .rt b{font-size:13.5px;color:#0f172a;font-weight:600}.wk-r .rt div{font-size:12.5px;color:#475569;word-break:break-word}.wk-r .rt .w{color:#b91c1c}' +
    '.wk-r .rt i{display:block;font-style:normal;font-size:11.5px;color:#94a3b8;margin-top:1px}.wk-r .ra{display:flex;flex-wrap:wrap;gap:6px;flex:none;justify-content:flex-end}.wk-r .ra button{padding:5px 11px}' +
    '.wk-more{display:inline-block;margin-top:6px;font-size:13px}.wk-none{text-align:center;padding:24px 10px;color:#15803d;font-size:16px;font-weight:700}' +
    '.wk-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px 14px}.wk-form label{display:flex;flex-direction:column;gap:4px;margin:0}.wk-form .full{grid-column:1/-1}' +
    '.wk-form textarea{min-height:70px;resize:vertical}.wk-form .ck{flex-direction:row;align-items:center;gap:8px}' +
    '.wk-st{display:inline-block;padding:2px 8px;border-radius:9px;font-size:11.5px;margin:2px 4px 2px 0;white-space:nowrap}.wk-st.d{background:#dcfce7;color:#166534}.wk-st.r{background:#e0f2fe;color:#075985}.wk-st.n{background:#f1f5f9;color:#475569}' +
    '.wk-late{color:#b91c1c;font-weight:700}' +
    '@media (max-width:800px){#wk-toasts{left:8px;right:8px;bottom:58px;width:auto}body.cfm #bar{padding-right:70px!important}.wk-ih{padding:9px 10px;gap:10px}' +
    '.wk-r{flex-direction:column;gap:6px}.wk-r .ra{justify-content:flex-start}.wk-go{display:none}}';
  D.head.appendChild(st);

  /* ---------------- menu: "My work" right after the dashboard ---------------- */
  if (W.IC && !W.IC.work) W.IC.work = 'M9 6h11M9 12h11M9 18h11M3.5 6l1.5 1.5L7.5 5M3.5 12l1.5 1.5 2.5-2.5M3.5 18l1.5 1.5 2.5-2.5';
  if (Array.isArray(W.MENU) && !W.MENU.some(function (g) { return g.k === 'work'; })) {
    var di = W.MENU.findIndex(function (g) { return g.k === 'dash'; });
    W.MENU.splice(di + 1, 0, {k: 'work', t: 'My work', go: ['mywork'], p: 'any'});
  }

  function open(g) {
    if (!g || !g[0]) return;
    if (g[0] === 'fn') { if (typeof W[g[1]] === 'function') W[g[1]](); return; }
    W.go(g[0], g[1] ? g[1] : undefined);
  }

  /* ---------------- number badges in the menu ---------------- */
  function setB(el, n, before) {
    if (!el) return;
    var o = el.querySelector(':scope > .wk-b');
    if (!n) { if (o) o.remove(); return; }
    if (o) { o.textContent = n > 99 ? '99+' : n; return; }
    if (before) before.insertAdjacentHTML('beforebegin', bdg(n)); else el.insertAdjacentHTML('beforeend', bdg(n));
  }
  function paint() {
    var s = S.sum; if (!s) return;
    var B = s.badges || {};
    var sp = D.querySelector('#grp_sup a.gh span');                // the old approvals pill is now part of these numbers
    if (sp && sp.querySelector('.pill')) sp.textContent = 'Supervision';
    D.querySelectorAll('nav a[id^="n_"]').forEach(function (a) { setB(a, B[a.id.slice(2)] || 0); });
    D.querySelectorAll('nav .grp').forEach(function (g) {
      var t = 0, seen = {};
      g.querySelectorAll('.gi a[id^="n_"]').forEach(function (a) { var k = a.id.slice(2); if (!seen[k]) { seen[k] = 1; t += B[k] || 0; } });
      var gh = g.querySelector('a.gh'); if (gh) setB(gh, t, gh.querySelector(':scope > i'));
    });
    setB($('g_work'), s.total || 0);
    bell();
  }

  /* ---------------- bell ---------------- */
  var BELL = '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8a6 6 0 10-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 01-3.4 0"/></svg>';
  function bell() {
    if (!W.ME) return;
    var b = $('wk-bell'), bar = $('bar');
    if (!b) {
      b = D.createElement('div'); b.id = 'wk-bell';
      b.innerHTML = '<button type="button" title="Notifications" aria-label="Notifications">' + BELL + '<span id="wk-bn"></span></button>';
      b.firstChild.onclick = function (e) { e.stopPropagation(); panel(); };
    }
    var host = bar && bar.offsetParent !== null ? bar : D.body;
    if (b.parentNode !== host) host.appendChild(b);
    b.className = host === D.body ? 'fx' : '';
    var n = S.sum ? S.sum.unread : 0;
    $('wk-bn').innerHTML = n ? bdg(n) : '';
  }
  function closePanel() { var p = $('wk-panel'); if (p) p.remove(); }
  function noticeLine(n) {
    return '<div class="wk-nl' + (n.read ? '' : ' un') + '"' + jgo(n.go || ['mywork', 'notices']) + '><b>' + esc(n.title) + '</b>' + (n.body ? '<span>' + esc(n.body) + '</span>' : '') +
      '<i>' + esc(n.when) + (n.from ? ' &middot; from ' + esc(n.from) : '') + '</i></div>';
  }
  async function panel() {
    if ($('wk-panel')) { closePanel(); return; }
    var p = D.createElement('div'); p.id = 'wk-panel';
    var r = $('wk-bell').getBoundingClientRect();
    p.style.top = Math.round(r.bottom + 6) + 'px'; p.style.right = Math.max(8, Math.round(W.innerWidth - r.right)) + 'px';
    var tot = S.sum ? S.sum.total : 0;
    p.innerHTML = '<div class="wk-ph"><span>Notifications</span><a class="l" id="wk-pa">Mark all read</a></div><div id="wk-pl"><p class="muted" style="padding:10px 12px;margin:0">Loading...</p></div>' +
      '<div class="wk-pf"><button type="button"' + jgo(['mywork', '']) + '>My work' + (tot ? ' ' + bdg(tot) : '') + '</button><button type="button" class="sec2"' + jgo(['mywork', 'notices']) + '>All notifications</button></div>';
    D.body.appendChild(p);
    $('wk-pa').onclick = function () { readAll().then(function () { D.querySelectorAll('#wk-pl .un').forEach(function (x) { x.classList.remove('un'); }); }); };
    try {
      var d = await get('/api/notices'), rows = d.rows.slice(0, 12), box = $('wk-pl');
      if (!box) return;
      box.innerHTML = rows.length ? rows.map(noticeLine).join('') : '<p class="muted" style="padding:10px 12px;margin:0">No notifications yet. New work, approvals and tasks given to you will show here.</p>';
      if (d.unread) readAll();
    } catch (e) { if ($('wk-pl')) $('wk-pl').innerHTML = '<div class="msg e" style="margin:8px">' + esc(e.message) + '</div>'; }
  }
  function readAll() {
    return post('/api/notices/read', {all: 1}).then(function (r) { if (S.sum) S.sum.unread = r.unread || 0; bell(); }).catch(function () {});
  }
  D.addEventListener('click', function (e) {
    var p = $('wk-panel'), t = e.target;
    if (p && t && t.closest && !p.contains(t) && !t.closest('#wk-bell')) closePanel();
    if (!t || !t.closest) return;
    var g = t.closest('[data-wkgo]');
    if (g) { e.preventDefault(); closePanel(); try { open(JSON.parse(g.getAttribute('data-wkgo'))); } catch (x) {} return; }
    var dn = t.closest('[data-wkdone]'); if (dn) { e.preventDefault(); taskDone(+dn.getAttribute('data-wkdone'), dn); return; }
    var hd = t.closest('[data-wkhide]'); if (hd) { e.preventDefault(); hideLine(hd.getAttribute('data-wkhide'), hd); return; }
    var mr = t.closest('[data-wkmore]'); if (mr) { e.preventDefault(); showAll(mr.getAttribute('data-wkmore')); }
  });

  /* ---------------- pop-ups and sound ---------------- */
  function toast(title, body, g, ms) {
    var box = $('wk-toasts');
    if (!box) { box = D.createElement('div'); box.id = 'wk-toasts'; D.body.appendChild(box); }
    var el = D.createElement('div'); el.className = 'wk-toast';
    el.innerHTML = '<b>' + esc(title) + '</b>' + (body ? '<span>' + esc(body) + '</span>' : '') + '<a class="x" title="Close">&times;</a>';
    el.onclick = function (e) { el.remove(); if (!(e.target && e.target.classList.contains('x'))) open(g); };
    box.appendChild(el);
    while (box.children.length > 4) box.removeChild(box.firstChild);
    setTimeout(function () { if (el.parentNode) el.remove(); }, ms || 9000);
  }
  D.addEventListener('pointerdown', function () {
    try {
      if (!S.ac) { var C = W.AudioContext || W.webkitAudioContext; if (C) S.ac = new C(); }
      else if (S.ac.state === 'suspended') S.ac.resume();
    } catch (x) {}
  }, {capture: true, passive: true});
  function ding() {
    if (!SOUND || !S.ac) return;
    try {
      var c = S.ac, t0 = c.currentTime;
      [[880, 0], [1320, 0.17]].forEach(function (f) {
        var o = c.createOscillator(), g = c.createGain();
        o.type = 'sine'; o.frequency.value = f[0];
        g.gain.setValueAtTime(0.0001, t0 + f[1]); g.gain.exponentialRampToValueAtTime(0.16, t0 + f[1] + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t0 + f[1] + 0.26);
        o.connect(g); g.connect(c.destination); o.start(t0 + f[1]); o.stop(t0 + f[1] + 0.3);
      });
    } catch (x) {}
  }
  function sysPop(n) {
    try {
      if (!('Notification' in W) || W.Notification.permission !== 'granted' || !D.hidden) return;
      var x = new W.Notification(n.title, {body: n.body || '', tag: 'se-' + n.id});
      x.onclick = function () { try { W.focus(); } catch (e) {} open(n.go); x.close(); };
    } catch (e) {}
  }

  /* ---------------- checking for work, once a minute ---------------- */
  async function refresh(force) {
    if (!W.ME || S.busy) return;
    if (S.user !== W.ME.username) { S.sum = null; S.last = 0; S.greeted = false; S.user = W.ME.username; S.lastAt = 0; closePanel(); }
    var now = Date.now();
    if (!force && now - S.lastAt < 15000) return;
    S.busy = true; S.lastAt = now;
    try {
      var s = await get('/api/work/summary?since=' + S.last);
      if (!W.ME || W.ME.username !== S.user) return;
      S.sum = s;
      if (S.last && s.new && s.new.length) {
        s.new.slice().reverse().forEach(function (n) { toast(n.title, n.body, n.go || ['mywork', 'notices']); sysPop(n); });
        ding();
      }
      S.last = Math.max(S.last, s.last_id || 0);
      paint();
      if (!S.greeted) {
        S.greeted = true;
        if (s.total || s.unread) toast(s.total ? 'You have ' + s.total + (s.total === 1 ? ' thing' : ' things') + ' to do' : 'You have new notifications',
          (s.unread ? s.unread + ' new notification' + (s.unread === 1 ? '' : 's') + '. ' : '') + 'Open My work to see all of it in one place.', ['mywork', ''], 12000);
      }
    } catch (e) { /* the ERP keeps working */ } finally { S.busy = false; }
  }
  W.wkRefresh = refresh;
  W.apprBadge = function () { refresh(true); };
  setInterval(function () { refresh(true); }, 60000);
  setInterval(function () { if (W.ME && (!S.sum || S.user !== W.ME.username)) refresh(true); else if (S.sum && !$('wk-bell')) paint(); }, 3000);
  var _go = W.go;
  if (typeof _go === 'function' && !_go._wk) {
    W.go = function () { var r = _go.apply(this, arguments); setTimeout(function () { refresh(false); paint(); }, 900); return r; };
    W.go._wk = 1;
  }

  /* ---------------- the My work screen ---------------- */
  function chips(items) {
    return items.length ? '<div class="wk-chips">' + items.map(function (it) {
      return '<span class="wk-chip"' + jgo(it.go) + ' title="' + esc(it.hint) + '"><b>' + it.n + '</b>' + esc(it.label) + '</span>';
    }).join('') + '</div>' : '';
  }
  function rowHtml(it, r) {
    var a = '';
    if (it.key === 'tasks') {
      if (r.go) a += '<button type="button" class="sec2"' + jgo(r.go) + '>Open</button>';
      a += '<button type="button" data-wkdone="' + r.id + '">Done</button>';
    } else {
      a += '<button type="button" class="sec2"' + jgo(r.go || it.go) + '>Open</button>';
    }
    if (it.dismiss) a += '<button type="button" class="sec2" data-wkhide="' + esc(it.key + '|' + r.ref) + '">Hide</button>';
    var meta = [r.by ? 'by ' + r.by : '', r.when || ''].filter(Boolean).map(esc).join(' &middot; ');
    if (r.due) meta += (meta ? ' &middot; ' : '') + '<span class="' + (r.late ? 'wk-late' : '') + '">do by ' + esc(dmy(r.due)) + (r.late ? ' (late)' : '') + '</span>';
    return '<div class="wk-r"><div class="rt"><b>' + esc(r.title) + '</b>' + (r.amount ? ' &nbsp;<span class="wk-amt">Rs ' + fm(r.amount) + '</span>' : '') +
      (r.sub ? '<div>' + esc(r.sub) + '</div>' : '') + (r.warn && r.warn !== 'late' ? '<div class="w">' + esc(r.warn) + '</div>' : '') +
      (meta ? '<i>' + meta + '</i>' : '') + '</div><div class="ra">' + a + '</div></div>';
  }
  function itemHtml(it, all) {
    var rows = all ? it.rows : it.rows.slice(0, 5);
    return '<div class="wk-it' + (it.soft ? ' soft' : '') + '" id="wk-i-' + esc(it.key) + '"><div class="wk-ih"' + jgo(it.go) + '><div class="wk-n">' + it.n + '</div>' +
      '<div class="wk-t"><b>' + esc(it.label) + '</b><span>' + esc(it.hint) + '</span></div>' + (it.amount ? '<div class="wk-amt">Rs ' + fm(it.amount) + '</div>' : '') +
      (it.go && it.go[0] !== 'mywork' ? '<div class="wk-go">Open &rsaquo;</div>' : '') + '</div>' +
      (rows.length ? '<div class="wk-rows">' + rows.map(function (r) { return rowHtml(it, r); }).join('') +
        (!all && it.rows.length > rows.length ? '<a class="l wk-more" data-wkmore="' + esc(it.key) + '">Show all ' + it.rows.length + '</a>' : '') +
        (it.n > it.rows.length ? '<div class="muted" style="font-size:12px;margin-top:4px">' + (it.n - it.rows.length) + ' more on the screen itself.</div>' : '') + '</div>' : '') + '</div>';
  }
  function showAll(key) {
    var it = S.work && S.work.items.filter(function (x) { return x.key === key; })[0], el = $('wk-i-' + key);
    if (it && el) el.outerHTML = itemHtml(it, true);
  }
  async function hideLine(v, b) {
    var p = v.split('|'); if (b) b.disabled = true;
    try { await post('/api/work/dismiss', {key: p[0], ref: p.slice(1).join('|')}); await drawWork(); refresh(true); }
    catch (e) { if (b) b.disabled = false; toast('Could not hide it', e.message); }
  }
  async function taskDone(id, b) {
    var note = W.prompt('Task done. Anything to tell the one who gave it? (you can leave it empty)', '');
    if (note === null) return;
    if (b) b.disabled = true;
    try { await post('/api/notices/' + id + '/done', {note: note}); toast('Task done', 'The one who gave it is told.', null, 5000); if ($('wk-home')) await drawWork(); refresh(true); }
    catch (e) { if (b) b.disabled = false; toast('Could not save', e.message); }
  }
  async function drawWork() {
    var d = await get('/api/work'), el = $('wk-home'); if (!el) return;
    S.work = d;
    var hard = d.items.filter(function (i) { return !i.soft; }), soft = d.items.filter(function (i) { return i.soft; });
    var h = '<div class="card"><div class="wk-hero"><div class="wk-big"><b class="' + (d.total ? '' : 'ok') + '">' + d.total + '</b><span>' +
      (d.total ? (d.total === 1 ? 'thing is' : 'things are') + ' waiting for you' : 'Nothing is waiting for you') + '</span></div>' +
      '<div class="muted">Checked ' + esc(d.now) + ' &middot; <a class="l" onclick="go(\'mywork\')">Check again</a></div>' + chips(hard) + '</div></div>';
    if (!hard.length) h += '<div class="card wk-none">&#10003; All done. Nothing is pending for you right now.</div>';
    var areas = d.areas.slice();
    hard.forEach(function (i) { if (areas.indexOf(i.area) < 0) areas.push(i.area); });
    areas.forEach(function (a) {
      var its = hard.filter(function (i) { return i.area === a; });
      if (its.length) h += '<div class="card wk-area"><h3>' + esc(a) + '</h3>' + its.map(function (i) { return itemHtml(i); }).join('') + '</div>';
    });
    if (soft.length) h += '<div class="card wk-area"><h3>For your information</h3>' + soft.map(function (i) { return itemHtml(i); }).join('') + '</div>';
    el.innerHTML = h;
  }
  function noticeCard(n) {
    var st = n.task ? (n.done_at ? '<span class="wk-st d">Done ' + esc(n.done_at.slice(0, 16)) + '</span>' : '<button type="button" data-wkdone="' + n.id + '">Done</button>') : '';
    return '<div class="wk-r"><div class="rt"><b>' + esc(n.title) + '</b>' + (n.read ? '' : ' <span class="wk-st r">new</span>') + (n.body ? '<div>' + esc(n.body) + '</div>' : '') +
      '<i>' + esc(n.when) + (n.from ? ' &middot; from ' + esc(n.from) : '') + (n.due ? ' &middot; do by ' + esc(dmy(n.due)) : '') + '</i></div><div class="ra">' +
      (n.go ? '<button type="button" class="sec2"' + jgo(n.go) + '>Open</button>' : '') + st + '</div></div>';
  }
  async function drawNotices() {
    var d = await get('/api/notices'), el = $('wk-home'); if (!el) return;
    var perm = ('Notification' in W) ? W.Notification.permission : 'none';
    el.innerHTML = '<div class="card"><div class="row noprint" style="justify-content:space-between;align-items:center;margin-top:0"><h3 style="margin:0">Notifications</h3><div class="row" style="margin:0">' +
      '<button type="button" class="sec2" id="wk-snd">' + (SOUND ? 'Sound: on' : 'Sound: off') + '</button>' +
      (perm === 'default' ? '<button type="button" class="sec2" id="wk-sys">Show pop-ups on this computer</button>' : perm === 'granted' ? '<span class="muted">Pop-ups on this computer: on</span>' : '') +
      '</div></div><p class="muted" style="margin:4px 0 6px">New work, approved or rejected entries, and notes and tasks from the owner come here. A pop-up shows while the ERP is open.</p>' +
      (d.rows.length ? d.rows.map(noticeCard).join('') : '<p class="muted">No notifications yet.</p>') + '</div>';
    $('wk-snd').onclick = function () { SOUND = !SOUND; try { W.localStorage.setItem('se_wk_sound', SOUND ? 'on' : 'off'); } catch (x) {} this.textContent = SOUND ? 'Sound: on' : 'Sound: off'; if (SOUND) ding(); };
    if ($('wk-sys')) $('wk-sys').onclick = function () {
      try { W.Notification.requestPermission().then(function () { if ($('wk-home')) drawNotices(); }); } catch (x) {}
    };
    if (d.unread) readAll();
  }
  function screens() {
    var out = [];
    (Array.isArray(W.MENU) ? W.MENU : []).forEach(function (g) {
      if (g.go) { if (g.k !== 'work') out.push([g.t, [g.go[0], '']]); return; }
      (g.items || []).forEach(function (it) { if (it[0] !== 'sec') out.push([g.t + ' > ' + it[0], [it[1], it[2] || '']]); });
    });
    return out;
  }
  async function drawSend(note) {
    var pp = await get('/api/notices/people'), sent = await get('/api/notices/sent'), el = $('wk-home'); if (!el) return;
    var me = W.ME ? W.ME.username : '';
    var to = '<option value="">Choose who gets it</option><option value="all">Everyone</option>' + pp.roles.map(function (r) { return '<option value="role:' + esc(r) + '">Every ' + esc(r) + '</option>'; }).join('') +
      pp.users.map(function (u) { return '<option value="user:' + esc(u.username) + '">' + esc(u.username + (u.full_name ? ' (' + u.full_name + ')' : '') + ' - ' + u.role + (u.username === me ? ' (you)' : '')) + '</option>'; }).join('');
    var sc = '<option value="">No screen</option>' + screens().map(function (s) { return '<option value="' + esc(JSON.stringify(s[1])) + '">' + esc(s[0]) + '</option>'; }).join('');
    var list = sent.rows.map(function (m) {
      var done = m.to.filter(function (x) { return x.done_at; }).length;
      return '<div class="wk-r"><div class="rt"><b>' + esc(m.title) + '</b>' + (m.body ? '<div>' + esc(m.body) + '</div>' : '') +
        '<i>' + esc(m.when) + (m.task ? ' &middot; task' + (m.due ? ', do by ' + esc(dmy(m.due)) : '') + ' &middot; ' + done + ' of ' + m.to.length + ' done' : ' &middot; note') + '</i>' +
        '<div style="margin-top:4px">' + m.to.map(function (x) {
          return x.done_at ? '<span class="wk-st d" title="' + esc(x.done_note) + '">&#10003; ' + esc(x.user) + ' done ' + esc(x.done_at.slice(11, 16)) + (x.done_note ? ': ' + esc(x.done_note) : '') + '</span>'
            : x.read ? '<span class="wk-st r">' + esc(x.user) + ': seen</span>' : '<span class="wk-st n">' + esc(x.user) + ': not seen yet</span>';
        }).join('') + '</div></div></div>';
    }).join('');
    el.innerHTML = '<div class="card"><h3 style="margin-top:0">Give a task or send a note</h3><p class="muted" style="margin-top:0">It shows at once in the bell of each user and as a pop-up on the screen. ' +
      'A task stays in the user\'s My work until the user presses Done, and you see here who has done it.</p>' +
      '<div class="wk-form"><label>To<select id="wk-to">' + to + '</select></label><label>Open this screen (optional)<select id="wk-ln">' + sc + '</select></label>' +
      '<label class="full">What has to be done<input id="wk-tt" maxlength="150" placeholder="Example: Enter all purchase bills of today before 6 pm"></label>' +
      '<label class="full">Details (optional)<textarea id="wk-bd" maxlength="1200"></textarea></label>' +
      '<label class="ck"><input type="checkbox" id="wk-tk" checked> It is a task: the user must press Done</label><label>Do by (optional)<input type="date" id="wk-du"></label></div>' +
      '<div class="row"><button type="button" id="wk-sd">Send</button></div><div id="wk-sm">' + (note ? '<div class="msg k">' + esc(note) + '</div>' : '') + '</div></div>' +
      '<div class="card"><h3 style="margin-top:0">Sent by you</h3>' + (list || '<p class="muted">Nothing sent yet.</p>') + '</div>';
    $('wk-sd').onclick = async function () {
      var b = this, ln = $('wk-ln').value;
      b.disabled = true;
      try {
        var r = await post('/api/notices/send', {to: $('wk-to').value, title: $('wk-tt').value, body: $('wk-bd').value, link: ln ? JSON.parse(ln) : '', task: $('wk-tk').checked, due: $('wk-du').value});
        await drawSend('Sent to ' + r.sent + (r.sent === 1 ? ' user: ' : ' users: ') + r.to.join(', ') + '.');
      } catch (e) { b.disabled = false; $('wk-sm').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }
    };
  }
  async function drawTeam() {
    var d = await get('/api/work/team'), el = $('wk-home'); if (!el) return;
    el.innerHTML = '<div class="card"><h3 style="margin-top:0">Pending work of each user</h3><p class="muted" style="margin-top:0">Checked ' + esc(d.now) + '. What each user has waiting now, by the user\'s rights.</p>' +
      '<div style="overflow-x:auto"><table><tr><th>User</th><th class="r">Pending</th><th class="r">Open tasks</th><th class="r">Unread</th><th>What is waiting</th></tr>' +
      d.rows.map(function (r) {
        return '<tr><td><b>' + esc(r.user) + '</b> <span class="muted">' + esc(r.role) + '</span>' + (r.full_name ? '<div class="muted" style="font-size:12px">' + esc(r.full_name) + '</div>' : '') + '</td>' +
          '<td class="r"><b' + (r.total ? ' style="color:#b91c1c"' : '') + '>' + r.total + '</b></td><td class="r">' + r.open_tasks + '</td><td class="r">' + r.unread + '</td>' +
          '<td>' + (r.items.length ? r.items.map(function (i) { return '<span class="wk-st n">' + esc(i.label) + ': <b>' + i.n + '</b></span>'; }).join('') : '<span class="muted">Nothing</span>') + '</td></tr>';
      }).join('') + '</table></div></div>';
  }
  W.SCREENS.mywork = async function (arg) {
    var tab = ['notices', 'send', 'team'].indexOf(arg) >= 0 ? arg : 'work';
    if (tab === 'send' && !can('approve')) tab = 'work';
    if (tab === 'team' && !can('users')) tab = 'work';
    var tabs = [['work', 'My work'], ['notices', 'Notifications']].concat(can('approve') ? [['send', 'Give a task / send a note']] : []).concat(can('users') ? [['team', 'Everyone\'s work']] : []);
    var unread = S.sum ? S.sum.unread : 0;
    $('main').innerHTML = '<h2>My work</h2><div class="card noprint" style="padding-top:10px;padding-bottom:10px"><div class="wk-tabs">' + tabs.map(function (t) {
      return '<button type="button" class="sec2' + (t[0] === tab ? ' on' : '') + '" onclick="go(\'mywork\',\'' + t[0] + '\')">' + esc(t[1]) + (t[0] === 'notices' && unread ? ' ' + bdg(unread) : '') + '</button>';
    }).join('') + '</div></div><div id="wk-home"><p class="muted">Loading...</p></div>';
    var gw = $('g_work'); if (gw) gw.classList.add('on');
    var run = tab === 'notices' ? drawNotices : tab === 'send' ? drawSend : tab === 'team' ? drawTeam : drawWork;
    try { await run(); } catch (e) { if ($('wk-home')) $('wk-home').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }
  };

  /* ---------------- dashboard: what is waiting, at the top ---------------- */
  var _dash = W.SCREENS.dash;
  if (_dash) W.SCREENS.dash = async function () {
    var r = await _dash.apply(this, arguments);
    try { await dashCard(); } catch (x) {}
    return r;
  };
  async function dashCard() {
    var m = $('main'); if (!m || $('wk-dash')) return;
    var s = await get('/api/work/summary'); if (!$('main') || $('wk-dash')) return;
    var hard = s.items.filter(function (i) { return !i.soft; });
    var box = D.createElement('div'); box.id = 'wk-dash'; box.className = 'card';
    box.innerHTML = '<div class="wk-hero"><div class="wk-big"><b class="' + (s.total ? '' : 'ok') + '">' + s.total + '</b><span>' + (s.total ? (s.total === 1 ? 'thing is' : 'things are') + ' waiting for you' : 'Nothing is waiting for you') + '</span></div>' +
      '<button type="button"' + jgo(['mywork', '']) + '>Open My work</button>' + chips(hard) + '</div>';
    var first = m.querySelector(':scope > .card');
    if (first) m.insertBefore(box, first); else m.appendChild(box);
  }
})();

/* Karvaan v12h - customer rating and credit days of each item on a sale bill.
   Rating: A Excellent ... E Risky, from how each customer really paid his bills (on time, late, still unpaid, bounced cheques).
   It shows on Sales > Customer ratings, next to the customer on sale bills, chalans and contracts, in the parties list,
   sale aging, mill trip parties and the counter credit. Sale invoice: credit days for the whole bill, or for each item. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }

  var st = D.createElement('style');
  st.textContent =
    '.cr{display:inline-flex;align-items:center;gap:5px;padding:1px 8px;border-radius:999px;font-size:11.5px;font-weight:700;white-space:nowrap;vertical-align:middle;line-height:18px;border:1px solid transparent}' +
    '.cr i{font-style:normal;letter-spacing:-1px;font-size:11px}.cr.sm{padding:0 6px;font-size:11px;margin-left:6px}' +
    '.cr-A{background:#dcfce7;color:#166534;border-color:#bbf7d0}.cr-B{background:#ecfccb;color:#3f6212;border-color:#d9f99d}.cr-C{background:#fef3c7;color:#92400e;border-color:#fde68a}' +
    '.cr-D{background:#ffedd5;color:#9a3412;border-color:#fed7aa}.cr-E{background:#fee2e2;color:#991b1b;border-color:#fecaca}.cr-N{background:#f1f5f9;color:#475569;border-color:#e2e8f0}' +
    '#cr-card{margin:8px 0 2px;padding:10px 12px;border-radius:10px;border:1px solid #e2e8f0;background:#f8fafc;display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;font-size:13px}' +
    '#cr-card .cr{font-size:13px;padding:3px 10px}#cr-card .cr-m{color:#334155}#cr-card .cr-adv{flex-basis:100%;font-weight:700}#cr-card .cr-adv.bad{color:#b91c1c}#cr-card .cr-adv.ok{color:#15803d}#cr-card .cr-adv.mid{color:#b45309}' +
    '#cr-card .cr-f{color:#475569}#cr-card .cr-f b{color:#0f172a}' +
    '.cr-chips{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 10px}.cr-chips button.on{outline:2px solid #1e3a8a}' +
    '.cr-leg{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:6px 14px;font-size:12.5px;color:#475569;margin:6px 0 8px}' +
    '.cr-tbl td{vertical-align:top}.cr-tbl .adv{font-size:12.5px;color:#334155;max-width:300px}' +
    '#cd-sum{margin:10px 0 0;padding:10px 12px;border:1px solid #bfdbfe;border-radius:10px;background:#eff6ff;font-size:13px}#cd-sum b{color:#1e3a8a}' +
    '#cd-sum table.cd-tb{margin-top:6px;width:auto;min-width:min(640px,100%)}#cd-sum .cd-in{width:84px}#cd-parts{margin-top:8px}#cd-sum .cdm{display:none;font-size:11px;color:#64748b;white-space:nowrap}' +
    '@media (max-width:700px){#cd-sum table.cd-tb{min-width:0;width:100%}#cd-sum .cd-tb th,#cd-sum .cd-tb td{padding:4px 5px}#cd-sum .cd-tb th:nth-child(4),#cd-sum .cd-tb td:nth-child(4){display:none}#cd-sum .cdm{display:block}#cd-sum .cd-in{width:64px}}' +
    '@media (max-width:800px){#cr-card{font-size:12.5px}.cr-leg{grid-template-columns:1fr}}@media print{.cr,#cr-card{display:none!important}}';
  D.head.appendChild(st);

  /* ---------------- ratings: loaded once a minute at most ---------------- */
  var R = {byId: {}, byName: {}, at: 0, p: null, grades: []};
  function load(force) {
    if (!W.ME) return Promise.resolve(R);
    if (!force && R.at && Date.now() - R.at < 60000) return Promise.resolve(R);
    if (R.p) return R.p;
    R.p = get('/api/ratings').then(function (d) {
      R.byId = {}; R.byName = {}; R.grades = d.grades || [];
      d.rows.forEach(function (r) { R.byId[r.party_id] = r; R.byName[String(r.name).toUpperCase()] = r; });
      R.rows = d.rows; R.count = d.count; R.at = Date.now(); R.p = null; return R;
    }).catch(function () { R.p = null; return R; });
    return R.p;
  }
  W.crLoad = load;
  function stars(n) { var s = '', e = ''; for (var i = 1; i <= 5; i++) { if (i <= n) s += '&#9733;'; else e += '&#9733;'; } return n ? '<i>' + s + (e ? '<span style="opacity:.28">' + e + '</span>' : '') + '</i>' : ''; }
  function badge(r, small) {
    if (!r) return '';
    var t = r.label + ': ' + r.meaning + '. ' + r.advice;
    return '<span class="cr cr-' + r.grade + (small ? ' sm' : '') + '" title="' + esc(t) + '">' + r.grade + ' ' + (small ? stars(r.stars) : stars(r.stars) + ' ' + esc(r.label)) + '</span>';
  }
  W.crBadge = function (pid, small) { return badge(R.byId[pid], small); };
  function facts(r) {
    var f = [];
    if (r.on_time_pct != null) f.push('Paid on time <b>' + r.on_time_pct + '%</b>');
    if (r.avg_late) f.push('Late by <b>' + fm(r.avg_late) + ' days</b> on average');
    if (r.overdue) f.push('Overdue now <b>Rs ' + fm(r.overdue) + '</b> (' + r.overdue_days + ' days)');
    if (r.bounced) f.push('<b>' + r.bounced + '</b> bounced cheque' + (r.bounced === 1 ? '' : 's'));
    if (r.over_limit) f.push('<b style="color:#b91c1c">over the credit limit</b>');
    f.push('Balance <b>Rs ' + fm(r.balance) + '</b>');
    return f;
  }

  /* ---------------- the rating card next to the customer on sale bills, chalans and contracts ---------------- */
  function card() {
    var dp = $('dp'); if (!dp || ['SI', 'DC', 'SC'].indexOf(W.DT) < 0) return;
    var c = $('cr-card');
    var r = R.byId[dp.value];
    if (!dp.value || !r) { if (c) c.remove(); return; }
    if (!c) {
      c = D.createElement('div'); c.id = 'cr-card';
      var row = dp.closest('.row'); if (row && row.parentNode) row.parentNode.insertBefore(c, row.nextSibling); else return;
    }
    var cls = r.grade === 'A' || r.grade === 'B' ? 'ok' : r.grade === 'C' || r.grade === 'N' ? 'mid' : 'bad';
    c.innerHTML = '<span>Customer rating</span>' + badge(r) + '<span class="cr-m">' + esc(r.meaning) + '</span>' +
      facts(r).map(function (x) { return '<span class="cr-f">' + x + '</span>'; }).join('') +
      '<a class="l" onclick="go(\'ratings\',\'' + r.party_id + '\')">details</a><span class="cr-adv ' + cls + '">Advice: ' + esc(r.advice) + '</span>';
  }
  var _doc = W.SCREENS.doc;
  if (_doc) W.SCREENS.doc = async function (t) {
    var res = await _doc.apply(this, arguments);
    try {
      if (['SI', 'DC', 'SC'].indexOf(W.DT) >= 0 && $('dp')) {
        $('dp').addEventListener('change', function () { load().then(card); });
        load().then(card);
      }
      if (W.DT === 'SI' && $('dcd')) itemDaysSetup();
    } catch (x) {}
    return res;
  };

  /* ---------------- small badges next to customers everywhere ---------------- */
  function decorate() {
    if (!R.at) return;
    D.querySelectorAll('#main a[onclick^="go(\'ledger\',"]').forEach(function (a) {
      if (a.getAttribute('data-cr') || a.closest('#crd')) return;
      var m = (a.getAttribute('onclick') || '').match(/go\('ledger',\s*(\d+)\)/); if (!m) return;
      a.setAttribute('data-cr', '1');
      var r = R.byId[m[1]]; if (r) a.insertAdjacentHTML('afterend', badge(r, true));
    });
    D.querySelectorAll('#ag_r [data-st^="p:"]').forEach(function (a) {                     // sale aging (recovery sheet)
      if (a.getAttribute('data-cr')) return; a.setAttribute('data-cr', '1');
      var r = R.byId[(a.getAttribute('data-st') || '').slice(2)]; if (r) a.insertAdjacentHTML('afterend', badge(r, true));
    });
    D.querySelectorAll('#main a[onclick^="p2UdRep("]').forEach(function (a) {
      if (a.getAttribute('data-cr')) return; a.setAttribute('data-cr', '1');
      var m = (a.getAttribute('onclick') || '').match(/\d+/); var r = m && R.byId[m[0]]; if (r) a.insertAdjacentHTML('afterend', badge(r, true));
    });
    D.querySelectorAll('select[id^="bp"]').forEach(function (s) {                          // mill trip: sale parties
      if (!/^bp\d+$/.test(s.id)) return;
      var nx = s.nextElementSibling, r = R.byId[s.value];
      if (nx && nx.classList.contains('cr-sel')) { if ((nx.getAttribute('data-p') || '') === s.value) return; nx.remove(); }
      if (r) s.insertAdjacentHTML('afterend', '<span class="cr-sel" data-p="' + esc(s.value) + '">' + badge(r, true) + '</span>');
    });
    D.querySelectorAll('.p2-udbar > b').forEach(function (b) {                              // counter: credit bill for a customer
      if (b.parentNode.querySelector('.cr')) return;
      var m = b.textContent.match(/(?:Credit|Credit) bill for (.+?)(?: \(|$)/); var r = m && R.byName[m[1].trim().toUpperCase()];
      if (r) b.insertAdjacentHTML('afterend', badge(r, true));
    });
    if ($('dp') && ['SI', 'DC', 'SC'].indexOf(W.DT) >= 0 && !$('cr-card') && R.byId[$('dp').value]) card();
  }
  var queued = false;
  function soon() { if (queued) return; queued = true; setTimeout(function () { queued = false; try { decorate(); } catch (e) {} }, 120); }
  if (D.body) new MutationObserver(soon).observe(D.body, {childList: true, subtree: true});
  D.addEventListener('change', soon, true);
  setInterval(function () { if (W.ME && (can('view') || can('pos'))) load().then(soon); }, 30000);
  setTimeout(function () { if (W.ME) load().then(soon); }, 2500);

  /* ---------------- Sales > Customer ratings ---------------- */
  var ORDER = {A: 1, B: 2, C: 3, D: 4, E: 5, N: 6};
  W.SCREENS.ratings = async function (arg) {
    await load(true);
    var sel = arg && /^\d+$/.test(arg) ? arg : '', only = arg && /^[A-EN]$/.test(arg) ? arg : '';
    var rows = (R.rows || []).slice().sort(function (a, b) { return (ORDER[a.grade] - ORDER[b.grade]) || (b.overdue - a.overdue) || (a.name < b.name ? -1 : 1); });
    if (only) rows = rows.filter(function (r) { return r.grade === only; });
    var leg = (R.grades || []).map(function (g) { return '<div>' + badge(g) + ' ' + esc(g.meaning) + '. <b>' + esc(g.advice) + '</b></div>'; }).join('');
    var chips = '<button type="button" class="sec2' + (only ? '' : ' on') + '" onclick="go(\'ratings\')">All ' + (R.rows || []).length + '</button>' +
      (R.grades || []).map(function (g) { var n = (R.count || {})[g.grade] || 0; return n ? '<button type="button" class="sec2' + (only === g.grade ? ' on' : '') + '" onclick="go(\'ratings\',\'' + g.grade + '\')">' + badge(g) + ' ' + n + '</button>' : ''; }).join('');
    var cols = [
      {h: 'Customer', raw: 1, f: function (r) { return '<a class="l" onclick="crShow(' + r.party_id + ')">' + esc(r.name) + '</a>' + (r.phone ? '<div class="muted" style="font-size:12px">' + esc(r.phone) + '</div>' : ''); }, csv: function (r) { return r.name; }},
      {h: 'Rating', raw: 1, f: function (r) { return badge(r); }, csv: function (r) { return r.grade + ' ' + r.label; }},
      {h: 'Score', r: 1, f: function (r) { return r.score == null ? '-' : r.score; }, csv: function (r) { return r.score == null ? '' : r.score; }},
      {h: 'Paid on time', r: 1, f: function (r) { return r.on_time_pct == null ? '-' : r.on_time_pct + '%'; }, csv: function (r) { return r.on_time_pct; }},
      {h: 'Late by (avg days)', r: 1, f: function (r) { return r.avg_late ? fm(r.avg_late) : '-'; }, csv: function (r) { return r.avg_late; }},
      {h: 'Overdue now', r: 1, raw: 1, f: function (r) { return r.overdue ? '<b>' + fm(r.overdue) + '</b><div class="muted" style="font-size:12px">' + r.overdue_days + ' days</div>' : '-'; }, csv: function (r) { return r.overdue; }},
      {h: 'Bounced cheques', r: 1, f: function (r) { return r.bounced || '-'; }, csv: function (r) { return r.bounced; }},
      {h: 'Balance', r: 1, f: function (r) { return fm(r.balance); }, csv: function (r) { return r.balance; }},
      {h: 'Advice', raw: 1, f: function (r) { return '<div class="adv">' + esc(r.advice) + '</div>'; }, csv: function (r) { return r.advice; }}];
    $('main').innerHTML = '<h2>Customer ratings</h2><div class="card"><p class="muted" style="margin-top:0">Worked out from how each customer really paid: bills paid by the due date, ' +
      'how many days late, bills still unpaid after the due date, and bounced cheques (last 12 months). It changes by itself as payments come in.</p>' +
      '<div class="cr-leg">' + leg + '</div><div class="cr-chips noprint">' + chips + '</div>' +
      '<div style="overflow-x:auto" class="cr-tbl">' + (rows.length ? W.table(cols, rows) : '<p class="muted">No customers here.</p>') + '</div>' + (rows.length ? W.tools('customer_ratings.csv', cols, rows) : '') +
      '</div><div id="crd"></div>';
    if (sel) W.crShow(+sel);
  };
  W.crShow = async function (pid) {
    var el = $('crd'); if (!el) return;
    el.innerHTML = '<div class="card"><p class="muted">Loading...</p></div>';
    try {
      var r = await get('/api/ratings/' + pid);
      var cols = [{h: 'Bill', k: 'no'}, {h: 'Date', f: function (x) { return dmy(x.date); }}, {h: 'Due', f: function (x) { return dmy(x.due); }},
        {h: 'Amount', r: 1, f: function (x) { return fm(x.amount); }}, {h: 'Paid on', f: function (x) { return x.paid_on ? dmy(x.paid_on) : ''; }},
        {h: 'Still to pay', r: 1, f: function (x) { return x.open ? fm(x.open) : ''; }},
        {h: 'How it was paid', raw: 1, f: function (x) { var c = /on time|Not due|Due today|returned/.test(x.status) ? '#15803d' : /Unpaid/.test(x.status) ? '#b91c1c' : '#b45309'; return '<span style="color:' + c + ';font-weight:600">' + esc(x.status) + '</span>'; }}];
      el.innerHTML = '<div class="card"><h3 style="margin-top:0">' + esc(r.name) + (r.phone ? ' &middot; ' + esc(r.phone) : '') + ' ' + badge(r) + '</h3>' +
        '<p style="margin:4px 0">' + esc(r.meaning) + '. <b>Advice: ' + esc(r.advice) + '</b></p><p class="muted" style="margin:4px 0">' + facts(r).join(' &middot; ') +
        (r.last_payment ? ' &middot; Last payment ' + esc(dmy(r.last_payment)) : '') + ' &middot; Credit days ' + r.credit_days + (r.credit_limit ? ' &middot; Credit limit Rs ' + fm(r.credit_limit) : '') + '</p>' +
        '<div style="overflow-x:auto">' + W.table(cols, r.history) + '</div><p class="muted">The last 40 bills. <a class="l" onclick="go(\'ledger\',' + r.party_id + ')">Open the statement</a></p></div>';
      el.scrollIntoView();
    } catch (e) { el.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }
  };
  [['sal', 'aging'], ['rep', null]].forEach(function (x) {
    var g = (Array.isArray(W.MENU) ? W.MENU : []).filter(function (m) { return m.k === x[0]; })[0];
    if (!g || g.items.some(function (i) { return i[1] === 'ratings'; })) return;
    var at = x[1] ? g.items.findIndex(function (i) { return i[1] === x[1]; }) : -1;
    g.items.splice(at < 0 ? g.items.length : at + 1, 0, ['Customer ratings', 'ratings', '', 'view']);
  });

  /* ---------------- sale invoice: credit days for the whole bill, or for each item ---------------- */
  var CD = {mode: 'bill', days: {}};
  function party() { var id = $('dp') ? $('dp').value : ''; return (W.PARTS || []).filter(function (p) { return String(p.id) === String(id); })[0]; }
  function locked() { var p = party(); return !!(p && +p.lock_credit); }
  function billDays() { return Math.max(0, Math.floor(+(($('dcd') || {}).value) || 0)); }
  function fetchDays() {
    var p = $('dp') ? $('dp').value : '';
    return get('/api/sale/item-days?party_id=' + encodeURIComponent(p)).then(function (d) { CD.days = d || {}; }).catch(function () { CD.days = {}; });
  }
  function fill() {                                   // v12i: a newly chosen item takes the days it got last time; empty = the bill days
    (W.DL || []).forEach(function (l) {
      if (!l.item_id || l._cdi === String(l.item_id)) return;
      l._cdi = String(l.item_id); l.cd = CD.days[l.item_id] != null ? CD.days[l.item_id] : '';
    });
  }
  function dueOf(days) { var d = new Date(($('dd') || {}).value || Date.now()); d.setDate(d.getDate() + (+days || 0)); return ('0' + d.getDate()).slice(-2) + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + d.getFullYear(); }
  function dayOf(l) { return l.cd === '' || l.cd == null ? billDays() : Math.floor(+l.cd); }
  function amtOf(l) { return (typeof W.lqty === 'function' ? W.lqty(l) : (+l.bags || 0)) * (+l.rate || 0); }
  function nameOf(id) { var it = typeof W.itemOf === 'function' ? W.itemOf(id) : null; return it ? (it.name + (it.brand ? ' ' + it.brand : '')) : ''; }
  function box() {                                    // v12i: its own box under the items: every chosen item with a credit days box
    var s = $('cd-sum'); if (!s) return;
    if (CD.mode !== 'item' || W.DT !== 'SI') { s.style.display = 'none'; s.innerHTML = ''; s._sig = ''; return; }
    fill();
    var idx = []; (W.DL || []).forEach(function (l, i) { if (l.item_id) idx.push(i); });
    var sig = idx.map(function (i) { return i + ':' + W.DL[i].item_id; }).join(',') || '-';
    s.style.display = '';
    if (s._sig !== sig) {                              // build again only when the items change, so typing keeps its place
      s._sig = sig;
      s.innerHTML = '<div><b>Credit days of each item</b> <span class="muted">&middot; an empty box takes the bill credit days (<span id="cd-bd"></span>)</span></div>' +
        (idx.length ? '<table class="cd-tb"><tr><th>Item</th><th class="r">Amount</th><th class="r">Credit days</th><th>Due on</th></tr>' + idx.map(function (i) {
          var l = W.DL[i];
          return '<tr><td>' + esc(nameOf(l.item_id)) + '</td><td class="r" id="cda' + i + '"></td><td class="r"><input class="r cd-in" type="number" min="0" max="365" step="1" data-i="' + i + '" value="' +
            esc(l.cd == null ? '' : l.cd) + '"><span class="cdm" id="cdx' + i + '"></span></td><td id="cdd' + i + '"></td></tr>';
        }).join('') + '</table><div id="cd-parts"></div>' : '<p class="muted" style="margin:6px 0 0">Choose the items above. Each item comes here with its own credit days box.</p>');
    }
    update();
  }
  function update() {
    var s = $('cd-sum'); if (!s || CD.mode !== 'item' || W.DT !== 'SI') return;
    var bd = billDays(), b = $('cd-bd'); if (b) b.textContent = bd + ' days';
    var grp = {}, tot = 0;
    (W.DL || []).forEach(function (l, i) {
      if (!l.item_id) return;
      var a = amtOf(l), d = dayOf(l), x = $('cda' + i), y = $('cdd' + i), inp = s.querySelector('.cd-in[data-i="' + i + '"]');
      if (x) x.textContent = fm(a); if (y) y.textContent = dueOf(d); if (inp && inp.placeholder !== String(bd)) inp.placeholder = bd;
      var z = $('cdx' + i); if (z) z.textContent = 'due ' + dueOf(d);
      if (!(+l.bags || +l.kg)) return;
      grp[d] = (grp[d] || 0) + a; tot += a;
    });
    var disc = +(($('ddi') || {}).value) || 0, keys = Object.keys(grp).map(Number).sort(function (a, c) { return a - c; }), pt = $('cd-parts');
    if (!pt) return;
    pt.innerHTML = keys.length ? '<b>Payment due ' + (keys.length > 1 ? 'in ' + keys.length + ' parts' : 'in one part') + ':</b> ' + keys.map(function (k) {
      var a = tot ? grp[k] - disc * grp[k] / tot : 0;
      return dueOf(k) + ' <b>Rs ' + fm(Math.round(a * 100) / 100) + '</b> <span class="muted">(' + k + ' days)</span>';
    }).join(' &nbsp;&middot;&nbsp; ') + (disc ? ' <span class="muted">(after the bill discount)</span>' : '') : '';
  }
  var _drawL = W.drawL;
  if (typeof _drawL === 'function') W.drawL = function () { var r = _drawL.apply(this, arguments); try { box(); } catch (x) {} return r; };
  var _drawT = W.drawT;
  if (typeof _drawT === 'function') W.drawT = function () { var r = _drawT.apply(this, arguments); try { box(); } catch (x) {} return r; };
  D.addEventListener('input', function (e) {
    var t = e.target; if (!t || !t.classList) return;
    if (t.classList.contains('cd-in')) {
      var i = +t.getAttribute('data-i'); if (W.DL && W.DL[i]) W.DL[i].cd = t.value;
      update();
    } else if ((t.id === 'dcd' || t.id === 'dd' || t.id === 'ddi') && CD.mode === 'item') update();
  }, true);
  function setMode(m) {
    CD.mode = m === 'item' && !locked() ? 'item' : 'bill';
    var s = $('cdmode'); if (s) { s.value = CD.mode; s.disabled = locked(); }
    var n = $('cdm-note'); if (n) n.textContent = locked() ? 'Credit days are locked for this customer' : CD.mode === 'item' ? 'Write the days of each item in the box under the items' : '';
    if (CD.mode === 'item') fetchDays().then(function () { (W.DL || []).forEach(function (l) { if (l.cd === '' || l.cd == null) l._cdi = undefined; }); W.drawL(); }); else W.drawL();
  }
  function itemDaysSetup() {
    CD.mode = 'bill'; CD.days = {};
    var lab = $('dcd').closest('label'); if (!lab || $('cdmode')) return;
    lab.insertAdjacentHTML('afterend', '<label>Credit days for<select id="cdmode"><option value="bill">Whole bill (customer days)</option><option value="item">Each item separately</option></select>' +
      '<span class="muted" id="cdm-note" style="font-size:11.5px;font-weight:400"></span></label>');
    $('cdmode').onchange = function () { setMode(this.value); };
    var tbl = $('dl'); if (tbl && !$('cd-sum')) { var box = D.createElement('div'); box.id = 'cd-sum'; box.style.display = 'none'; var row = tbl.nextElementSibling; (row || tbl).insertAdjacentElement('afterend', box); }
    $('dp').addEventListener('change', function () {
      setTimeout(function () {
        if (locked() && CD.mode === 'item') setMode('bill'); else { var s = $('cdmode'); if (s) s.disabled = locked(); var n = $('cdm-note'); if (n && locked()) n.textContent = 'Credit days are locked for this customer'; }
        if (CD.mode === 'item') { (W.DL || []).forEach(function (l) { l.cd = undefined; l._cdi = undefined; }); fetchDays().then(function () { W.drawL(); }); }
      }, 60);
    });
  }
  var _sub = W.submitDoc;
  if (typeof _sub === 'function') W.submitDoc = async function (ov) {
    if (W.DT !== 'SI' || CD.mode !== 'item' || locked()) return _sub.apply(this, arguments);
    var orig = W.api, keep = (W.DL || []).filter(function (l) { return l.item_id && (+l.bags || +l.kg); });
    W.api = function (m, u, b) {
      if (m === 'POST' && u === '/api/invoices' && b && b.type === 'SI' && Array.isArray(b.lines)) {
        b.lines.forEach(function (l, i) { var k = keep[i]; if (k && k.cd !== '' && k.cd != null && String(k.item_id) === String(l.item_id)) l.credit_days = Math.floor(+k.cd); });
      }
      return orig.apply(this, arguments);
    };
    try { return await _sub.apply(this, arguments); } finally { W.api = orig; }
  };
})();
