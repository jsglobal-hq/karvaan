/* Karvaan v18l - godown slips in the godown stock: a card on the Stock screen and on the stock count check.
   Manesh, 25-11-2026: "challan bnate stock plus minus ho taake stock ka balance mila sakein".
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (W.__slip18l) return;
  W.__slip18l = 1;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function fq(v) { var n = +v || 0; var r = Math.round(n * 1000) / 1000; return (r < 0 ? '-' : '') + Math.abs(r).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function sg(v) { var n = +v || 0; return (n > 0 ? '+' : '') + fq(n); }
  function cur() { var c = W.CUR || []; return [c[0] || '', c[1] == null ? '' : String(c[1])]; }
  var BUSY = {};

  async function stockCard() {
    var m = $('main'); if (!m || $('ssk-st') || BUSY.st) return;
    var h2 = m.querySelector('h2'); if (!h2 || !/^\s*Stock\s*$/i.test(h2.textContent)) return;
    BUSY.st = 1;
    try {
      var d = await W.api('GET', '/api/gslip/stock');
      m = $('main'); h2 = m && m.querySelector('h2');
      if (!h2 || $('ssk-st') || cur()[0] !== 'stock') return;
      var it = (d && d.items) || [];
      var h = '<div class="card" id="ssk-st" style="border-left:4px solid #b45309">';
      if (!it.length) {
        h += '<div class="muted">No godown slip is waiting for a bill: the stock below is the stock in the godown.</div></div>';
      } else {
        h += '<h3 style="margin-top:0">Godown mein asal stock (khuli slips ke saath)</h3>' +
          '<p class="muted" style="margin:0 0 6px">' + d.open_slips + ' godown slips are not billed yet. The "Total" below is only the billed stock; ' +
          'the real goods in the godown for these items are shown here. The difference goes away once the bill is made.</p><div style="overflow-x:auto"><table><tr><th>Item</th><th>Godown</th>' +
          '<th class="r">Books (billed)</th><th class="r">Open slips</th><th class="r">In the godown</th><th>Slips</th></tr>' +
          it.map(function (x) {
            return '<tr><td>' + esc(x.item) + '</td><td>' + esc(x.godown) + '</td><td class="r">' + fq(x.books) + '</td><td class="r" style="color:' + (x.slips < 0 ? '#b91c1c' : '#15803d') + '"><b>' +
              sg(x.slips) + '</b></td><td class="r"><b>' + fq(x.godown_qty) + '</b></td><td class="muted" style="font-size:12px">' + esc(x.nums.join(', ')) + '</td></tr>';
          }).join('') + '</table></div></div>';
      }
      h2.insertAdjacentHTML('afterend', h);
    } catch (e) {} finally { BUSY.st = 0; }
  }

  async function countCard() {
    var c = cur(); if (c[0] !== 'countchk' || !c[1]) return;
    var m = $('main'); if (!m || $('ssk-ct') || BUSY.ct) return;
    var tb = m.querySelector('table.cn-t'); if (!tb) return;
    BUSY.ct = 1;
    try {
      var R = await W.api('GET', '/api/count/sheet/' + c[1] + '?review=1');
      m = $('main'); tb = m && m.querySelector('table.cn-t');
      if (!tb || $('ssk-ct') || cur()[1] !== c[1]) return;
      var L = (R.lines || []).filter(function (l) { return l.slip_nums && l.slip_nums.length; });
      if (!L.length) return;
      var box = tb.closest('.card') || tb;
      box.insertAdjacentHTML('beforebegin', '<div class="card" id="ssk-ct" style="border-left:4px solid #b45309"><h3 style="margin-top:0">Open godown slips are included</h3>' +
        '<p class="muted" style="margin:0 0 6px">At the time of counting, the godown slips of these items were not billed: the goods had left / come into the godown but were not in the books. ' +
        'The "Books" in the table below include these slips, and so do the difference and Post. Once the slip is billed the stock will match the count.</p>' +
        '<div style="overflow-x:auto"><table><tr><th>Item</th><th class="r">Books (billed)</th><th class="r">Open slips</th><th class="r">Should be</th><th class="r">Counted</th><th class="r">Difference</th><th>Slips</th></tr>' +
        L.map(function (l) {
          return '<tr><td>' + esc(l.item) + '</td><td class="r">' + fq(l.book_books) + '</td><td class="r" style="color:' + (l.slips < 0 ? '#b91c1c' : '#15803d') + '">' + sg(l.slips) + '</td>' +
            '<td class="r"><b>' + fq(l.book) + '</b></td><td class="r">' + (l.counted == null ? '-' : fq(l.counted)) + '</td><td class="r" style="color:' + (l.diff < 0 ? '#b91c1c' : l.diff > 0 ? '#15803d' : 'inherit') + '"><b>' +
            (l.diff == null ? '-' : sg(l.diff)) + '</b></td><td class="muted" style="font-size:12px">' + esc(l.slip_nums.join(', ')) + '</td></tr>';
        }).join('') + '</table></div></div>');
    } catch (e) {} finally { BUSY.ct = 0; }
  }

  function check() {
    var c = cur()[0];
    if (c === 'stock') stockCard();
    else if (c === 'countchk') countCard();
  }
  try { new MutationObserver(check).observe(D.body || D.documentElement, {childList: true, subtree: true}); check(); } catch (e) {}
})();
