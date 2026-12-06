/* Karvaan v18j - dashboard: gross profit split by where it came from (mill direct trip, counter POS, sale bills).
   Manesh, 20-11-2026: "daily profit aur gross profit ... mill trip ka alg krke counter pos ka alg aur direct sale bill ka alg teeno ki detail".
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). Copying or reuse of this software is not allowed. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function' || W.__dch18j) return;
  W.__dch18j = 1;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function fm(v) { var n = Math.round(+v || 0); return (n < 0 ? '-' : '') + Math.abs(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
  function pc(v) { return v == null ? '-' : (Math.round(v * 100) / 100).toFixed(2) + '%'; }
  function table(d, title, id) {
    var rows = (d.rows || []).map(function (x) {
      var neg = x.profit < 0 ? ' style="color:var(--bad,#b91c1c)"' : '';
      var late = !x.sale && x.profit && x.key !== 'adj' ? '<div class="muted" style="font-size:11px">pichle dinon ke bills ki cost aaj theek hui</div>' : '';
      return '<tr><td>' + esc(x.label) + late + (x.waiting_sale ? '<div class="muted" style="font-size:11px">Rs ' + fm(x.waiting_sale) + ' ki sale purchase bill ke intezar mein</div>' : '') +
        '</td><td class="r">' + (x.key === 'adj' ? '' : fm(x.bills)) + '</td><td class="r">' + fm(x.sale) + '</td><td class="r">' + fm(x.cost) +
        '</td><td class="r"' + neg + '><b>' + fm(x.profit) + '</b></td><td class="r">' + pc(x.margin) + '</td></tr>';
    }).join('');
    var t = d.total || {};
    return '<div class="card" id="' + id + '" style="margin:6px 0 14px"><h3 style="margin-top:0">' + esc(title) + '</h3>' +
      '<div style="overflow-x:auto"><table><tbody><tr><th>Kahan se</th><th class="r">Bills</th><th class="r">Sale</th><th class="r">Cost</th><th class="r">Gross profit</th><th class="r">Margin</th></tr>' +
      rows + '<tr style="font-weight:700;border-top:2px solid #cbd5e1"><td>Total</td><td class="r">' + fm(t.bills) + '</td><td class="r">' + fm(t.sale) + '</td><td class="r">' + fm(t.cost) +
      '</td><td class="r">' + fm(t.profit) + '</td><td class="r">' + pc(t.margin) + '</td></tr></tbody></table></div>' +
      '<div class="muted" style="font-size:11.5px;margin-top:6px">Mill direct trip = mill trip ke sale bills · Counter = POS bills aur counter returns · ' +
      'Sale bills = godown / office ke baqi sale bills aur returns' + ((d.rows || []).some(function (x) { return x.key === 'adj'; }) ?
      ' · Other cost entries = stock adjustment aur baad mein theek hui cost, jo kisi ek bill ki nahi' : '') + '.</div></div>';
  }
  async function draw() {
    var box = $('d17u'); if (!box) return;
    var d = await W.api('GET', '/api/dashboard/channels');
    box = $('d17u'); if (!box || !d) return;
    ['dch-today', 'dch-month'].forEach(function (i) { var e = $(i); if (e) e.parentNode.removeChild(e); });
    var hs = box.querySelectorAll('h3'), month = null;
    for (var i = 0; i < hs.length; i++) if (/^\s*this month/i.test(hs[i].textContent)) { month = hs[i]; break; }
    var today = table(d.today, 'Aaj ka gross profit: kahan se aaya', 'dch-today');
    if (month) month.insertAdjacentHTML('beforebegin', today); else box.insertAdjacentHTML('beforeend', today);
    box.insertAdjacentHTML('beforeend', table(d.month, 'Is mahine ka gross profit: kahan se aaya', 'dch-month'));
  }
  var f = W.SCREENS.dash;
  if (typeof f === 'function') {
    W.SCREENS.dash = async function () {
      var r = await f.apply(this, arguments);
      try { await draw(); } catch (e) {}
      return r;
    };
  }
  try { if ($('d17u') && !$('dch-today')) draw(); } catch (e) {}      // the dashboard already on the screen

  /* v18j-b: the phone (Mobile app) home - "Aaj ka hisaab" - gets the same split, in a narrow list under its figures */
  var MOB = { busy: false, at: 0, d: null };
  function mobRows(d, title) {
    var rows = (d.rows || []).map(function (x) {
      var sub = x.key === 'adj' ? 'stock adjustment / baad mein theek hui cost' : fm(x.bills) + ' bill' + (x.bills === 1 ? '' : 's') + ' · sale Rs ' + fm(x.sale);
      if (x.waiting_sale) sub += '<br>Rs ' + fm(x.waiting_sale) + ' ki sale purchase bill ke intezar mein';
      else if (!x.sale && x.profit && x.key !== 'adj') sub += '<br>pichle dinon ke bills ki cost aaj theek hui';
      return '<div class="li" style="cursor:default"><span><span class="n">' + esc(String(x.label).replace(' (godown / office)', '')) + '</span><br><span class="s">' + sub +
        '</span></span><span class="amt"><b' + (x.profit < 0 ? ' style="color:#b91c1c"' : '') + '>Rs ' + fm(x.profit) + '</b><br><span class="s">' + pc(x.margin) + '</span></span></div>';
    }).join('');
    var t = d.total || {};
    return '<h3>' + esc(title) + '</h3>' + rows + '<div class="li" style="cursor:default;border-bottom:0"><span><span class="n">Total</span><br><span class="s">' + fm(t.bills) +
      ' bills · sale Rs ' + fm(t.sale) + '</span></span><span class="amt"><b>Rs ' + fm(t.profit) + '</b><br><span class="s">' + pc(t.margin) + '</span></span></div>';
  }
  async function mobDraw() {
    if (MOB.busy) return;
    MOB.busy = true;
    try {
      if (!MOB.d || Date.now() - MOB.at > 30000) { MOB.d = await W.api('GET', '/api/dashboard/channels'); MOB.at = Date.now(); }
      var box = $('mown'), fig = box && box.querySelector('.fig');
      if (!fig || $('dch-mob') || !MOB.d) return;
      fig.insertAdjacentHTML('afterend', '<div id="dch-mob">' + mobRows(MOB.d.today, 'Aaj ka gross profit kahan se aaya') +
        mobRows(MOB.d.month, 'Is mahine ka gross profit kahan se aaya') + '</div>');
    } catch (e) {} finally { MOB.busy = false; }
  }
  function mobCheck() { var b = $('mown'); if (b && !$('dch-mob') && b.querySelector('.fig')) mobDraw(); }
  try { new MutationObserver(mobCheck).observe(D.body || D.documentElement, { childList: true, subtree: true }); mobCheck(); } catch (e) {}
})();
