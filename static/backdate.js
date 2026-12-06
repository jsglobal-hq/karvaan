/* Karvaan v12r - no back date: every entry is saved on today's date; another date typed on an entry screen is kept as
   the bill date. Shows a note under the date box, the switch in Settings and Supervision > Late entries (old bill date).
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function today() { var d = (W.pkNow ? W.pkNow() : new Date()); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  var ON = true;
  function load() { W.api('GET', '/api/backdate/conf', 0, 0, 0, 1).then(function (r) { ON = !!(r && r.on); }).catch(function () {}); }
  load();

  /* entry date boxes (not the From / To of reports, not cheque or due dates) */
  var IDS = ['vd', 'dd', 'td2', 'ad2', 'qr', 'xd', 'nd', 'td', 'fd', 'pd', 'ce_d', 'gd', 'gbd', 'cf_d', 'jv_d', 'pqr', 'pxd', 'sspd', 'sad', 'wgd', 'ted', 'pod'];
  function hint(inp) {
    if (!inp || IDS.indexOf(inp.id) < 0 || !$('main') || !$('main').contains(inp)) return;
    var n = inp.parentNode.querySelector('.bd-hint');
    var v = inp.value, t = today();
    if (!ON || !v || v === t) { if (n) n.remove(); return; }
    if (!n) { n = D.createElement('div'); n.className = 'bd-hint'; inp.parentNode.appendChild(n); }
    var d = Math.round((new Date(t) - new Date(v)) / 86400000);
    n.textContent = 'Saved on today\'s date (' + dmy(t) + '). ' + dmy(v) + ' is written on it as the bill date (' + (d > 0 ? d + ' day' + (d === 1 ? '' : 's') + ' old' : (-d) + ' day' + (d === -1 ? '' : 's') + ' ahead') + ').';
  }
  if (!$('bdcss')) {
    var s = D.createElement('style'); s.id = 'bdcss';
    s.textContent = '.bd-hint{font-size:11px;color:#92400e;background:#fef3c7;border-radius:6px;padding:3px 6px;margin-top:3px;max-width:260px;line-height:1.3;font-weight:500}';
    D.head.appendChild(s);
  }
  D.addEventListener('change', function (ev) { if (ev.target && ev.target.type === 'date') hint(ev.target); }, true);
  D.addEventListener('input', function (ev) { if (ev.target && ev.target.type === 'date') hint(ev.target); }, true);

  /* menu: Supervision > Late entries */
  if (Array.isArray(W.MENU)) {
    var sup = W.MENU.filter(function (g) { return g.k === 'sup'; })[0];
    if (sup && !sup.items.some(function (x) { return x[1] === 'lateentries'; }))
      sup.items.push(['Late entries (old bill date)', 'lateentries', '', 'audit']);
  }
  var LF = {from: '', to: ''};
  W.SCREENS.lateentries = async function () {
    var m = $('main');
    if (!LF.from) { LF.from = today().slice(0, 8) + '01'; LF.to = today(); }
    m.innerHTML = '<h2>Late entries (old bill date)</h2><div class="card"><p class="muted">Loading...</p></div>';
    var d; try { d = await W.api('GET', '/api/backdate/late?from=' + LF.from + '&to=' + LF.to, 0, 0, 0, 1); }
    catch (e) { m.innerHTML = '<h2>Late entries (old bill date)</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var h = '<h2>Late entries (old bill date)</h2><div class="card"><p class="muted" style="margin-top:0">Every entry is saved on the day it is made. ' +
      'When the paper bill had another date, that date is written on the entry as the bill date and the entry is listed here.' +
      (d.on ? '' : ' <b style="color:#b91c1c">Back date is open now (Settings): entries can be saved on old dates.</b>') + '</p>' +
      '<div class="row noprint" style="align-items:flex-end"><label>From<input type="date" id="lef" value="' + d.from + '"></label><label>To<input type="date" id="let" value="' + d.to + '"></label>' +
      '<button type="button" id="leg">Show</button></div><div style="overflow-x:auto"><table><tr><th>Entered</th><th>By</th><th>Entry</th><th>Number</th><th>Bill date</th>' +
      '<th>Saved on</th><th class="r">Days</th><th>Status</th></tr>';
    d.rows.forEach(function (r) {
      h += '<tr><td>' + esc(dmy(String(r.when).slice(0, 10)) + String(r.when).slice(10)) + '</td><td>' + esc(r.by) + '</td><td>' + esc(r.entry) + '</td><td>' + esc(r.ref) + '</td><td><b>' + dmy(r.bill_date) + '</b></td><td>' + dmy(r.saved) +
        '</td><td class="r"><b style="color:' + (r.days > 3 ? '#b91c1c' : r.days < 0 ? '#1e40af' : '#92400e') + '">' + (r.days > 0 ? r.days + ' old' : (-r.days) + ' ahead') + '</b></td><td>' + esc(r.status) + '</td></tr>';
    });
    if (!d.rows.length) h += '<tr><td colspan="8" class="muted">No late entries in these dates.</td></tr>';
    m.innerHTML = h + '</table></div></div>';
    $('leg').onclick = function () { LF.from = $('lef').value; LF.to = $('let').value; W.SCREENS.lateentries(); };
  };

  /* Settings: the switch (owner only) */
  var set0 = W.SCREENS.settings;
  if (typeof set0 === 'function' && !set0._v12r) {
    W.SCREENS.settings = async function () {
      var r = await set0.apply(this, arguments);
      try {
        if (!can('users') || !$('main') || $('bdset')) return r;
        var c = await W.api('GET', '/api/backdate/conf', 0, 0, 0, 1);
        var card = D.createElement('div'); card.className = 'card'; card.id = 'bdset';
        card.innerHTML = '<h3 style="margin-top:0">Back date</h3><label class="ck" style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" id="bdon"' + (c.on ? ' checked' : '') + '> ' +
          'No back date: save every entry on today\'s date (another date is kept on the entry as the bill date)</label>' +
          '<p class="muted">Untick only for a short while, e.g. to enter old opening figures, then tick it again. Late entries: Supervision &gt; Late entries (old bill date).</p>' +
          '<div class="row"><button type="button" id="bdsave">Save</button></div><div id="bdm"></div>';
        var first = $('main').querySelector('.card');
        if (first && first.nextSibling) $('main').insertBefore(card, first.nextSibling); else $('main').appendChild(card);
        $('bdsave').onclick = async function () {
          try { var x = await W.api('POST', '/api/backdate/conf', {on: $('bdon').checked}); ON = x.on;
            $('bdm').innerHTML = '<div class="msg k">Saved. ' + (x.on ? 'Every entry is saved on today\'s date.' : 'Back date is open now. Tick it again when done.') + '</div>'; }
          catch (e) { $('bdm').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }
        };
      } catch (e) {}
      return r;
    };
    W.SCREENS.settings._v12r = true;
  }
})();
