/* Karvaan v17ps - Bill edit (the bill number stays the same).
   Sales > Bill edit: type the bill number, change items / qty / rate, add or remove lines, Save. The bill is posted again under the
   same number (party, date, credit days, due date, narration stay); the old version stays as a voided bill for the record.
   v17pt: only the admin / owner sees and uses it.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function' || W.__invedit17) return;
  W.__invedit17 = 1;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function n0(x) { x = parseFloat(String(x == null ? '' : x).replace(/,/g, '')); return isFinite(x) ? x : 0; }
  function f2(x) { return (Math.round(n0(x) * 100) / 100).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }

  var css = D.createElement('style');
  css.textContent = '.ie-t{border-collapse:collapse;width:100%;font-size:13px}.ie-t th{background:#1e3a5f!important;color:#fff!important;padding:6px!important;text-align:left;font-size:12px!important}' +
    '.ie-t td{padding:3px 5px;border-bottom:1px solid #e2e8f0;vertical-align:middle}.ie-t td.r,.ie-t th.r{text-align:right}.ie-t input.n{width:96px!important;text-align:right;margin:0!important}' +
    '.ie-t tr.ch td{background:#fefce8}.ie-t tr.nw td{background:#ecfdf5}.ie-hd{display:flex;flex-wrap:wrap;gap:6px 22px;margin:6px 0 10px;font-size:13.5px}.ie-hd b{color:#0f172a}' +
    '.ie-sum{display:flex;gap:22px;flex-wrap:wrap;margin:10px 0;font-size:14px}.ie-sum b{font-size:16px}.ie-old{color:#64748b;font-size:11px;display:block}';
  D.head.appendChild(css);

  (function () {
    if (!Array.isArray(W.MENU)) return;
    var g = W.MENU.filter(function (x) { return x.k === 'sal'; })[0];
    if (g && g.items && !g.items.some(function (x) { return x[1] === 'invedit'; })) g.items.push(['Bill edit (number stays the same)', 'invedit', '', 'billedit']);
    if (typeof W.can === 'function' && !W.can._v17pt) {           // v17pt: only the admin / owner sees it
      var cn = W.can;
      W.can = function (p) { return p === 'billedit' ? isAdm() : cn.apply(this, arguments); };
      W.can._v17pt = 1;
    }
  })();

  function isAdm() { var r = String((W.ME && W.ME.role) || ''); return r.split('+').some(function (x) { return x === 'admin' || x === 'owner'; }); }
  var E = {inv: null, rows: []};
  W.SCREENS.invedit = async function (arg) {
    var m = $('main');
    if (!isAdm()) { m.innerHTML = '<h2>Bill edit</h2><div class="card"><div class="msg e">Only the admin can edit a bill.</div></div>'; return; }
    m.innerHTML = '<h2>Bill edit (number stays the same)</h2><div class="card"><div class="row">' +
      '<label>Sale bill number<input id="ien" placeholder="e.g. SI-000179" style="width:200px" autocomplete="off"></label>' +
      '<button type="button" id="ieg">Open bill</button></div>' +
      '<p class="muted" style="margin:6px 0 0">Change the item, qty or rate, add / delete lines, then Save. The bill number, party, date, credit days and due date stay the same. ' +
      'The old version stays on record like a void bill.</p><div id="iebox"></div><div id="iem"></div></div>';
    $('ieg').onclick = function () { open($('ien').value); };
    $('ien').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); open($('ien').value); } };
    if (arg) { $('ien').value = String(arg); open(String(arg)); } else $('ien').focus();
  };
  function msg(t, ok) { var e = $('iem'); if (e) e.innerHTML = t ? '<div class="msg ' + (ok ? 'k' : 'e') + '">' + t + '</div>' : ''; }

  async function open(no) {
    no = String(no || '').trim(); if (!no) return msg('Write the bill number');
    msg(''); $('iebox').innerHTML = '<p class="muted">Loading the bill...</p>';
    try { if (typeof W.loadMasters === 'function' && !(W.ITEMS && W.ITEMS.length)) await W.loadMasters(); } catch (e) {}
    var r;
    try { r = await W.api('GET', (/^\d+$/.test(no) && no.length > 6 ? '/api/invedit/load?id=' : '/api/invedit/load?number=') + encodeURIComponent(no), null, null, null, true); }
    catch (e) { $('iebox').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    E.inv = r;
    E.rows = r.lines.map(function (l) { return {item_id: l.item_id, qty: String(l.qty), rate: String(l.rate), o: l}; });
    draw();
  }
  function draw() {
    var r = E.inv, b = $('iebox'); if (!b || !r) return;
    var h = '<div class="ie-hd"><span>Bill <b>' + esc(r.number) + '</b></span><span>Date <b>' + esc(dmy(r.date)) + '</b></span><span>Party <b>' + esc(r.party || 'Walk-in') + '</b></span>' +
      '<span>Due <b>' + esc(dmy(r.due_date)) + '</b> (' + (r.credit_days || 0) + ' days)</span><span>Made by <b>' + esc(r.by || '') + '</b></span>' +
      (r.narration ? '<span>Note <b>' + esc(r.narration) + '</b></span>' : '') + '</div>';
    if (r.why_not) { b.innerHTML = h + '<div class="msg e">This bill cannot be edited here: ' + esc(r.why_not) + '</div>'; return; }
    h += '<table class="ie-t"><tr><th>#</th><th>Item</th><th class="r">Qty</th><th class="r">Rate</th><th class="r">Amount</th><th></th></tr>';
    E.rows.forEach(function (x, i) {
      var o = x.o, ch = o && (String(o.item_id) !== String(x.item_id) || n0(o.qty) !== n0(x.qty) || n0(o.rate) !== n0(x.rate));
      h += '<tr class="' + (!o ? 'nw' : ch ? 'ch' : '') + '"><td>' + (i + 1) + '</td><td>' + W.itemPick(x.item_id, 'iePick(' + i + ',this)') +
        (o && String(o.item_id) !== String(x.item_id) ? '<span class="ie-old">was: ' + esc(o.item) + '</span>' : '') + '</td>' +
        '<td class="r"><input class="n" type="number" step="any" min="0" data-i="' + i + '" data-k="qty" value="' + esc(x.qty) + '">' + (o && n0(o.qty) !== n0(x.qty) ? '<span class="ie-old">was ' + o.qty + '</span>' : '') + '</td>' +
        '<td class="r"><input class="n" type="number" step="any" min="0" data-i="' + i + '" data-k="rate" value="' + esc(x.rate) + '">' + (o && n0(o.rate) !== n0(x.rate) ? '<span class="ie-old">was ' + f2(o.rate) + '</span>' : '') + '</td>' +
        '<td class="r" id="iea' + i + '">' + f2(n0(x.qty) * n0(x.rate)) + '</td><td><a class="l" title="Line hatayein" onclick="ieDel(' + i + ')">&times;</a></td></tr>';
    });
    h += '</table><div class="row" style="margin-top:6px"><button type="button" class="sec2" id="ieadd">+ Line</button></div>' +
      '<div class="ie-sum"><span>Old total <b>' + f2(r.total) + '</b></span><span>New total <b id="ietot"></b></span><span>Difference <b id="iedif"></b></span></div>' +
      '<div class="row"><label style="flex:1">Reason (for the record)<input id="iewhy" placeholder="e.g. cooking oil rate is 55.00"></label></div>' +
      '<div class="row" style="margin-top:8px"><button type="button" id="iesave">Update the bill (same number)</button></div>';
    b.innerHTML = h;
    Array.prototype.forEach.call(b.querySelectorAll('input.n'), function (e) {
      e.oninput = function () { var x = E.rows[+e.getAttribute('data-i')]; x[e.getAttribute('data-k')] = e.value; $('iea' + e.getAttribute('data-i')).textContent = f2(n0(x.qty) * n0(x.rate)); tot(); };
    });
    $('ieadd').onclick = function () { E.rows.push({item_id: '', qty: '', rate: '', o: null}); draw(); };
    $('iesave').onclick = save;
    tot();
  }
  function tot() {
    var t = E.rows.reduce(function (a, x) { return a + (x.item_id ? Math.round(n0(x.qty) * n0(x.rate) * 100) / 100 : 0); }, 0);
    if ($('ietot')) $('ietot').textContent = f2(t);
    if ($('iedif')) { var d = t - n0(E.inv.total); $('iedif').textContent = (d > 0 ? '+' : '') + f2(d); }
  }
  W.iePick = function (i, el) {
    var it = W.findItem(el.value), x = E.rows[i]; if (!x) return;
    if (!it) { if (el.value.trim()) msg('No single item found with this name: "' + esc(el.value) + '". Type a little more or choose from the list.'); return; }
    x.item_id = it.id;
    if (!x.rate && it.sale_price) x.rate = String(it.sale_price);
    msg(''); draw();
  };
  W.ieDel = function (i) { E.rows.splice(i, 1); draw(); };
  async function save() {
    var lines = E.rows.filter(function (x) { return x.item_id; }).map(function (x) { return {item_id: x.item_id, qty: n0(x.qty), rate: n0(x.rate)}; });
    if (!lines.length) return msg('The bill needs at least one item');
    if (lines.some(function (l) { return !(l.qty > 0); })) return msg('Write the qty of every line');
    var same = lines.length === E.inv.lines.length && lines.every(function (l, i) { var o = E.inv.lines[i]; return String(o.item_id) === String(l.item_id) && n0(o.qty) === l.qty && n0(o.rate) === l.rate; });
    if (same) return msg('Nothing changed');
    var b = $('iesave'); b.disabled = true; msg('Saving...', true);
    try {
      var r = await W.api('POST', '/api/invedit/' + E.inv.id, {lines: lines, note: ($('iewhy').value || '').trim()});
      msg('&#10004; Bill <b>' + esc(r.number) + '</b> updated. Total ' + f2(r.old_total) + ' to <b>' + f2(r.total) + '</b>. The old version is kept as void bill ' + esc(r.old_copy) + ' is on record. ' +
        '<a class="l" href="/print/invoice/' + r.id + '" target="_blank">Print / View</a>' + ((r.warnings || []).length ? '<br>' + r.warnings.map(esc).join('<br>') : ''), true);
      E.inv = null; $('iebox').innerHTML = '';
      try { W.loadMasters(); } catch (e) {}
    } catch (e) {
      b.disabled = false;
      msg(esc(e.message), !!e.pending);
    }
  }
})();
