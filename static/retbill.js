/* Karvaan v13b - sale return from the sale invoice number (the purchase return has the same box, in purchase.js).
   Type the bill number and press Enter: the customer, the godown and every item come with all that can still be returned,
   at the price the customer paid. For part of the bill, lower the quantities.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.SCREENS.doc !== 'function' || W.__retbill13b) return;
  W.__retbill13b = 1;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function say(t, ok) { var m = $('dm'); if (m) m.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + t + '</div>'; }
  function wait(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  var _doc = W.SCREENS.doc;
  W.SCREENS.doc = async function (t) {
    var r = await _doc.apply(this, arguments);
    if (t === 'SR' && W.DT === 'SR' && $('dr2') && !$('srinv')) {
      var row = $('dr2').closest('.row');
      if (row) {
        row.insertAdjacentHTML('afterbegin', '<label>Sale invoice # (return against that bill)<input id="srinv" style="width:140px" autocomplete="off" placeholder="SI-000015 or 15"></label>' +
          '<button type="button" class="sec2" id="srinvb" style="align-self:flex-end">Fill from the bill</button>');
        $('srinv').onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); fill(); } };
        $('srinvb').onclick = fill;
      }
    }
    return r;
  };

  async function fill() {
    var no = ($('srinv').value || '').trim(); if (!no) return say('Type the sale invoice number');
    var b;
    try { b = await W.api('GET', '/api/returns/from-invoice?type=SR&number=' + encodeURIComponent(no), 0, 0, 0, 1); }
    catch (e) { return say(esc(e.message)); }
    var dp = $('dp');
    if (dp) {
      dp.value = b.party_id ? String(b.party_id) : '';
      if (b.party_id && dp.value !== String(b.party_id)) return say(esc(b.party) + ' is not in the customer list');
      if (typeof dp.onchange === 'function') { try { await dp.onchange(); } catch (e) {} }
    }
    var sel = $('dr2');
    for (var k = 0; k < 20 && sel && ![].some.call(sel.options, function (o) { return o.value === String(b.id); }); k++) await wait(150);
    if (sel) sel.value = String(b.id);
    if ($('dg') && b.godown_id) $('dg').value = String(b.godown_id);
    W.DL = b.lines.filter(function (l) { return l.qty > 0; }).map(function (l) { return {item_id: l.item_id, bags: l.qty, rate: l.rate, rate2: l.rate, _max: l.qty}; });
    if (!W.DL.length) W.DL = [{}];
    if (typeof W.drawL === 'function') W.drawL();
    say(esc(b.number) + ' (' + esc(b.party) + ', ' + esc(b.date) + '): ' + b.lines.filter(function (l) { return l.qty > 0; }).length +
      ' item(s) filled with all that can be returned, at the price the customer paid. For part of the bill, lower the quantities (or remove rows).', true);
  }
})();
