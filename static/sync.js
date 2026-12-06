/* Karvaan v14a - shop server + online site, one set of books.
   A small mark at the bottom shows whether the shop server and the online site are connected (entries go across within a
   second; without internet both keep working and the entries go across later). Tools > Shop server sync: the details, the key
   for setting up the shop server, and the list of rows changed on both computers.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function ago(s) {
    if (s == null) return 'never';
    if (s < 5) return 'just now';
    if (s < 90) return s + ' seconds ago';
    if (s < 5400) return Math.round(s / 60) + ' minutes ago';
    if (s < 129600) return Math.round(s / 3600) + ' hours ago';
    return Math.round(s / 86400) + ' days ago';
  }
  var ST = null, busy = false;

  if (!$('sycss')) {
    var cs = D.createElement('style'); cs.id = 'sycss';
    cs.textContent = '#sy-chip{position:fixed;left:10px;bottom:8px;z-index:900;font:12px/1.2 system-ui,Segoe UI,Arial;padding:4px 10px;border-radius:12px;' +
      'box-shadow:0 1px 3px rgba(0,0,0,.18);cursor:default;max-width:70vw;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}' +
      '#sy-chip.up{background:#dcfce7;color:#166534}#sy-chip.down{background:#fef3c7;color:#92400e}#sy-chip.link{cursor:pointer}' +
      '#sy-chip b{font-weight:700}@media print{#sy-chip{display:none}}#cf-status #sy-chip{position:static;box-shadow:none;padding:2px 9px;max-width:46vw}' +
      '.sy-card{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:12px 16px;margin:0 0 14px;max-width:900px}' +
      '.sy-card h3{margin:0 0 8px;font-size:15px}.sy-kv{border-collapse:collapse;font-size:14px}.sy-kv td{padding:3px 14px 3px 0;vertical-align:top}' +
      '.sy-kv td:first-child{color:#64748b;white-space:nowrap}.sy-ok{color:#166534;font-weight:600}.sy-bad{color:#b45309;font-weight:600}' +
      '.sy-t{border-collapse:collapse;width:100%;font-size:13px}.sy-t th,.sy-t td{padding:5px 8px;border-bottom:1px solid #e2e8f0;text-align:left;vertical-align:top}' +
      '.sy-t tr.new td{background:#fffbeb}.sy-note{font-size:13px;color:#475569;margin:6px 0}';
    D.head.appendChild(cs);
  }

  function chip() {
    var c = $('sy-chip');
    var show = ST && ST.paired && W.ME && (ST.site === 'S' || can('users'));
    if (!show) { if (c) c.remove(); return; }
    var bar = D.querySelector('#cf-status .cf-end');           // the status bar at the bottom (new look), else a mark of its own
    if (!c || (bar && c.parentNode !== bar)) {
      if (c) c.remove();
      c = D.createElement(bar ? 'span' : 'div'); c.id = 'sy-chip';
      c.onclick = function () { if (can('users')) W.go('syncinfo'); };
      if (bar) bar.insertBefore(c, bar.firstChild); else D.body.appendChild(c);
    }
    var t;
    if (ST.site === 'S') {
      t = ST.up ? '&#9679; <b>Shop server</b> &middot; connected to online' + (ST.waiting > 20 ? ' &middot; sending ' + ST.waiting : '')
                : '&#9679; <b>Shop server</b> &middot; no internet: entries are kept here and go online by themselves' + (ST.waiting ? ' (' + ST.waiting + ' waiting)' : '');
    } else {
      t = ST.up ? '&#9679; <b>Shop server</b> connected' : '&#9679; <b>Shop server</b> not connected (last ' + ago(ST.ago) + ')';
    }
    if (ST.conflicts) t += ' &middot; ' + ST.conflicts + ' to check';
    c.className = (ST.up ? 'up' : 'down') + (can('users') ? ' link' : '');
    c.innerHTML = t;
    c.title = ST.site === 'S' ? (ST.up ? 'Entries made here reach the online site within a second, and the online entries come here.' :
      'The online site cannot be reached now. Keep working: everything goes across by itself when the internet is back.' + (ST.err ? '\n(' + ST.err + ')' : ''))
      : 'The shop server sends its entries here every second.';
  }

  function poll() {
    if (busy || !W.ME || D.hidden) return;
    busy = true;
    fetch('/api/sync/state', {credentials: 'same-origin', cache: 'no-store'}).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (s) { ST = s; chip(); if ($('sy-live')) draw(); }).catch(function () { ST = null; chip(); })
      .then(function () { busy = false; });
  }
  setInterval(poll, 5000);
  setTimeout(poll, 1500);
  setInterval(function () {                                    // the status bar is drawn again on every screen: put the mark back
    if (ST && ST.paired && W.ME && !D.querySelector('#cf-status .cf-end #sy-chip') && D.querySelector('#cf-status .cf-end')) chip();
  }, 700);

  /* ---------------- Tools > Shop server sync ---------------- */
  function draw() {
    var s = ST || {};
    var h = '<table class="sy-kv">';
    h += '<tr><td>This computer</td><td><b>' + (s.site === 'S' ? 'Shop server' : 'Online site') + '</b></td></tr>';
    if (!s.paired) {
      h += '<tr><td>Shop server</td><td class="sy-bad">' + (s.site === 'S' ? 'not set up' : 'none set up yet') + '</td></tr>';
    } else {
      h += '<tr><td>Connected</td><td class="' + (s.up ? 'sy-ok">Yes' : 'sy-bad">No') + '</td></tr>';
      h += '<tr><td>Last exchange</td><td>' + esc(ago(s.ago)) + '</td></tr>';
      h += '<tr><td>' + (s.site === 'S' ? 'Changes waiting to go online' : 'Changes waiting to go to the shop') + '</td><td>' + (s.waiting || 0) + '</td></tr>';
      if (s.url) h += '<tr><td>Online site</td><td>' + esc(s.url) + (s.rtt != null ? ' &middot; answer in ' + s.rtt + ' s' : '') + '</td></tr>';
      if (s.err) h += '<tr><td>Last problem</td><td class="sy-bad">' + esc(s.err) + '</td></tr>';
    }
    h += '</table>';
    if ($('sy-live')) $('sy-live').innerHTML = h;
  }

  async function conflicts() {
    var box = $('sy-cf'); if (!box) return;
    var rows = [];
    try { rows = await W.api('GET', '/api/sync/conflicts', 0, 0, 0, 1); } catch (e) { box.innerHTML = '<p class="sy-note">' + esc(e.message) + '</p>'; return; }
    if (!rows.length) { box.innerHTML = '<p class="sy-note">Nothing to check. Rows changed on both computers, or made twice with the same name, would be listed here.</p>'; return; }
    var h = '<table class="sy-t"><tr><th>When</th><th>What</th><th>Details</th></tr>';
    rows.forEach(function (r) {
      var k = r.kind === 'both' ? 'Changed on both' : r.kind === 'duplicate' ? 'Made twice' : r.kind;
      h += '<tr class="' + (r.seen ? '' : 'new') + '"><td>' + esc(r.ts) + '</td><td>' + esc(k) + '</td><td>' + esc(r.detail) + '</td></tr>';
    });
    box.innerHTML = h + '</table><p><button type="button" id="sy-seen">Mark all as checked</button></p>';
    $('sy-seen').onclick = async function () { await W.api('POST', '/api/sync/conflicts/seen', {}); conflicts(); poll(); };
  }

  function keyFile(k) {
    var txt = JSON.stringify({url: k.url, key: k.key}, null, 1);
    var a = D.createElement('a');
    a.href = URL.createObjectURL(new Blob([txt], {type: 'text/plain'}));
    a.download = k.file || 'sam_shop_key.txt';
    D.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }

  W.SCREENS.syncinfo = async function () {
    poll();
    var h = '<h2>Shop server sync</h2>' +
      '<div class="sy-card"><h3>Status</h3><div id="sy-live">Loading...</div>' +
      '<p class="sy-note">The shop server and the online site keep one set of books. Entries made on either go to the other within a second. ' +
      'Without internet both keep working; the entries go across by themselves later. Bills made on the shop server are numbered SI-S00001, JV-S00001 ...</p></div>';
    if (can('users') && (!ST || ST.site !== 'S')) {
      h += '<div class="sy-card"><h3>Set up the shop server</h3>' +
        '<p class="sy-note">1. On the shop server computer, open this site, log in as admin and click <b>Download the shop server key</b>.<br>' +
        '2. Run <b>SHOP_SETUP.bat</b> in the Karvaan folder. It copies the books from here and connects the two.</p>' +
        '<p><button type="button" id="sy-key">Download the shop server key</button> ' +
        '<button type="button" class="sec2" id="sy-new">Make a new key</button></p>' +
        '<p class="sy-note" id="sy-knote">Keep the key file private: with it a computer can send entries to these books.</p></div>';
    }
    h += '<div class="sy-card"><h3>To check</h3><div id="sy-cf">Loading...</div></div>';
    $('main').innerHTML = h;
    draw();
    conflicts();
    if ($('sy-key')) $('sy-key').onclick = async function () {
      try { keyFile(await W.api('POST', '/api/sync/key', {})); $('sy-knote').textContent = 'Downloaded sam_shop_key.txt. Now run SHOP_SETUP.bat on the shop server.'; }
      catch (e) { $('sy-knote').textContent = e.message; }
    };
    if ($('sy-new')) $('sy-new').onclick = async function () {
      var b = $('sy-new');
      if (!b.dataset.sure) { b.dataset.sure = '1'; b.textContent = 'Click again: the shop server stops until it is set up again'; return; }
      try { keyFile(await W.api('POST', '/api/sync/key', {'new': 1})); $('sy-knote').textContent = 'A new key is downloaded. Set up the shop server again with it.'; }
      catch (e) { $('sy-knote').textContent = e.message; }
      b.dataset.sure = ''; b.textContent = 'Make a new key';
    };
  };

  if (Array.isArray(W.MENU)) {
    var tl = W.MENU.filter(function (g) { return g.k === 'tool'; })[0];
    if (tl && !tl.items.some(function (x) { return x[1] === 'syncinfo'; })) tl.items.push(['Shop server sync', 'syncinfo', '', 'users']);
  }
})();
