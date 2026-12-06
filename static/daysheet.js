/* Karvaan v15o2 - Daily sheet, simple: the day's work in plain books, for the owner and for the accountant who posts it in the
   manual books. 1 Counter sale (per user, credit given / received at the counter), 2 Cash book, 3 Bank book, 4 Sale bills, 5 Purchase bills,
   6 Journal vouchers (only those that touch no cash and no bank - the rest are already in the cash / bank book, so nothing is posted twice).
   Print / Save as PDF, or Download Excel (CSV). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function f0(n) { n = +n || 0; return n.toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function z(n) { return +n ? f0(n) : ''; }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function iso(d) { return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function now() { return W.pkNow ? W.pkNow() : new Date(); }
  function short(t, n) { t = String(t || '').replace(/\s+/g, ' ').trim(); return t.length > n ? t.slice(0, n - 1) + '…' : t; }

  var st = D.createElement('style');
  st.textContent =
    '.ds{max-width:1100px}.ds h3{margin:22px 0 6px;font-size:17px;color:#1f3a5f!important;border-bottom:3px solid #1f3a5f;padding-bottom:4px;letter-spacing:0;text-transform:none}' +
    '.ds h4{margin:12px 0 4px;font-size:14px;color:#334155}' +
    '.ds table{width:100%;border-collapse:collapse;font-size:14px;margin-bottom:4px}.ds th{background:#f1f5f9;text-align:left;padding:6px 8px;font-size:12.5px;border-bottom:2px solid #cbd5e1}' +
    '.ds td{padding:6px 8px;border-bottom:1px solid #e2e8f0;vertical-align:top}.ds .r{text-align:right;white-space:nowrap}' +
    '.ds tr.ob td{background:#f8fafc;font-weight:700}.ds tr.tot td{font-weight:800;background:#f1f5f9;border-top:2px solid #1f3a5f}' +
    '.ds .in{color:#15803d}.ds .out{color:#b91c1c}.ds .muted{color:#64748b}.ds .sm{font-size:12px;color:#64748b}' +
    '.ds-kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:10px 0}.ds-kpi div{border:1px solid #cbd5e1;border-radius:10px;padding:10px 12px}' +
    '.ds-kpi b{display:block;font-size:22px;color:#1f3a5f}.ds-bad{color:#b91c1c;font-weight:700}.ds-ok{color:#15803d;font-weight:700}' +
    '.ds-head{text-align:center;margin:4px 0 6px}.ds-head b{font-size:20px}.ds .none{color:#64748b;margin:4px 0 8px}' +
    '@media print{.ds table{font-size:11.5px}.ds td,.ds th{padding:3px 5px}.ds-kpi div{padding:4px 6px}.ds-kpi b{font-size:16px}}';
  D.head.appendChild(st);

  var CSV = [];
  function csvRow(a) { CSV.push(a.map(function (v) { v = v == null ? '' : String(v); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(',')); }

  W.SCREENS.daysheet = async function (arg) {
    var t = iso(now()), y = new Date(now().getTime() - 864e5);
    $('main').innerHTML = '<h2>Daily sheet</h2><div class="card"><div class="row noprint" style="align-items:flex-end;flex-wrap:wrap;gap:8px">' +
      '<label>From<input id="dsf" type="date" value="' + esc(arg || t) + '"></label><label>To<input id="dst" type="date" value="' + esc(arg || t) + '"></label>' +
      '<button id="dsg" type="button">Show</button><button type="button" class="sec2" id="dsy">Yesterday</button><button type="button" class="sec2" id="dsn">Today</button>' +
      '<button type="button" class="sec2" onclick="window.print()">Print / Save as PDF</button><button type="button" class="sec2" id="dsc">Download Excel (CSV)</button></div>' +
      '<div id="dsr" class="ds"></div></div>';
    $('dsy').onclick = function () { $('dsf').value = $('dst').value = iso(y); run(); };
    $('dsn').onclick = function () { $('dsf').value = $('dst').value = t; run(); };
    $('dsg').onclick = run;
    $('dsc').onclick = function () {
      if (!CSV.length) return;
      if (W.dlCsv) { W.dlCsv('daily_sheet_' + $('dsf').value + '.csv', CSV.join('\n')); return; }
      var a = D.createElement('a'); a.href = URL.createObjectURL(new Blob([CSV.join('\n')], {type: 'text/csv'})); a.download = 'daily_sheet.csv'; a.click();
    };
    async function run() {
      $('dsr').innerHTML = '<p class="muted">Loading...</p>';
      try { draw(await W.api('GET', '/api/daysheet?from=' + $('dsf').value + '&to=' + $('dst').value, 0, 0, 0, 1)); }
      catch (e) { $('dsr').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }
    }
    await run();
  };

  function draw(d) {
    CSV = [];
    var one = d.from === d.to, days = dmy(d.from) + (one ? '' : ' to ' + dmy(d.to)), s = d.summary, c = d.counter, h = '', n = 1;
    csvRow([d.company + ' - Daily sheet ' + days]);
    h += '<div class="ds-head"><b>' + esc(d.company) + '</b><br>Daily sheet: ' + esc(days) + '</div>';
    h += '<div class="ds-kpi"><div>Counter sale<b>' + f0(s.counter_net) + '</b><span class="sm">' + s.counter_bills + ' bills</span></div>' +
      '<div>Sale bills<b>' + f0(s.sales - s.sale_returns) + '</b></div><div>Purchase bills<b>' + f0(s.purchases - s.purchase_returns) + '</b></div>' +
      (d.cashbook ? '<div>Cash in hand<b>' + f0(d.cashbook.closing) + '</b><span class="sm">opening ' + f0(d.cashbook.opening) + '</span></div>' : '') + '</div>';

    // 1. counter sale
    h += '<h3>' + (n++) + '. Counter sale</h3>';
    csvRow([]); csvRow(['COUNTER SALE']);
    if (!c.rows.length) { h += '<p class="none">No counter sale.</p>'; csvRow(['None']); }
    else {
      csvRow(['User', 'Bills', 'Sale', 'Return', 'Credit', 'Card / bank', 'Cash'].concat(one ? ['Counter'] : []));
      h += '<table><tr><th>User</th><th class="r">Bills</th><th class="r">Sale</th><th class="r">Return</th><th class="r">Credit</th><th class="r">Card / bank</th><th class="r">Cash</th>' +
        (one ? '<th>Counter</th>' : '') + '</tr>' + c.rows.map(function (r) {
          var cl = '';
          if (one) {
            cl = r.counted == null ? '<span class="ds-bad">Not closed</span>' : (r.not_closed ? '<span class="ds-bad">Closed, then Rs ' + f0(r.not_closed) + ' more</span>' : '<span class="ds-ok">Closed</span>');
            if (r.short_over) cl += ' <span class="ds-bad">' + (r.short_over < 0 ? 'short ' : 'over ') + f0(Math.abs(r.short_over)) + '</span>';
          }
          csvRow([r.user, r.bills, r.sale, r.returns || '', r.udhaar || '', r.card_bank || '', r.cash].concat(one ? [cl.replace(/<[^>]+>/g, '')] : []));
          return '<tr><td><b>' + esc(r.user) + '</b></td><td class="r">' + r.bills + '</td><td class="r">' + f0(r.sale) + '</td><td class="r out">' + z(r.returns) + '</td>' +
            '<td class="r">' + z(r.udhaar) + '</td><td class="r">' + z(r.card_bank) + '</td><td class="r"><b>' + f0(r.cash) + '</b></td>' + (one ? '<td>' + cl + '</td>' : '') + '</tr>';
        }).join('') +
        '<tr class="tot"><td>Total</td><td class="r">' + c.total.bills + '</td><td class="r">' + f0(c.total.sale) + '</td><td class="r">' + z(c.total.returns) + '</td>' +
        '<td class="r">' + z(c.total.udhaar) + '</td><td class="r">' + z(c.total.card_bank) + '</td><td class="r">' + f0(c.total.cash) + '</td>' + (one ? '<td></td>' : '') + '</tr></table>';
      csvRow(['Total', c.total.bills, c.total.sale, c.total.returns || '', c.total.udhaar || '', c.total.card_bank || '', c.total.cash]);
      if ((d.counter_udhaar || []).length) {
        h += '<h4>Credit given at the counter</h4><table><tr><th>Bill</th><th>Customer</th><th>User</th><th class="r">Bill amount</th><th class="r">Paid now</th><th class="r">Credit</th></tr>' +
          d.counter_udhaar.map(function (r) { return '<tr><td>' + esc(r.number) + '</td><td>' + esc(r.party) + '</td><td>' + esc(r.user) + '</td><td class="r">' + f0(r.total) + '</td><td class="r">' + z(r.paid) + '</td><td class="r"><b>' + f0(r.udhaar) + '</b></td></tr>'; }).join('') + '</table>';
        csvRow([]); csvRow(['Credit given at the counter']); csvRow(['Bill', 'Customer', 'User', 'Bill amount', 'Paid now', 'Credit']);
        d.counter_udhaar.forEach(function (r) { csvRow([r.number, r.party, r.user, r.total, r.paid || '', r.udhaar]); });
      }
      if ((d.counter_received || []).length) {
        h += '<h4>Credit received at the counter</h4><table><tr><th>Customer</th><th>User</th><th class="r">Amount</th></tr>' +
          d.counter_received.map(function (r) { return '<tr><td>' + esc(r.party) + '</td><td>' + esc(r.user) + '</td><td class="r">' + f0(r.amount) + '</td></tr>'; }).join('') + '</table>';
        csvRow([]); csvRow(['Credit received at the counter']); csvRow(['Customer', 'User', 'Amount']);
        d.counter_received.forEach(function (r) { csvRow([r.party, r.user, r.amount]); });
      }
    }

    // 2. cash book, 3. bank book
    h += '<h3>' + (n++) + '. Cash book</h3>' + (d.cashbook ? book(d.cashbook, 'CASH BOOK') : '<p class="none">No cash account.</p>');
    h += '<h3>' + (n++) + '. Bank book</h3>';
    if (!d.banks.length) { h += '<p class="none">No bank entry.</p>'; csvRow([]); csvRow(['BANK BOOK']); csvRow(['None']); }
    d.banks.forEach(function (b) { var nm = String(b.account || '').replace(/^\S+\s/, ''); h += '<h4>' + esc(nm) + '</h4>' + book(b, 'BANK - ' + nm); });

    // 4. sale bills, 5. purchase bills
    h += '<h3>' + (n++) + '. Sale bills</h3>' + bills(d.sales, 'SALE BILLS', 'Credit');
    h += '<h3>' + (n++) + '. Purchase bills</h3>' + bills(d.purchases, 'PURCHASE BILLS', 'Balance');

    // 6. journal vouchers that touch no cash / bank
    h += '<h3>' + (n++) + '. Journal vouchers (JV)</h3>' + jvs(d.jvs || []);
    if (d.opening && d.opening.count) h += '<p class="sm">' + d.opening.count + ' opening balance entries of these days are not listed (they are the starting figures, not the day\'s work).</p>';
    $('dsr').innerHTML = h;
  }

  function book(b, title) {
    csvRow([]); csvRow([title]); csvRow(['Voucher', 'Detail', 'Account', 'In', 'Out', 'Balance']); csvRow(['', 'Opening balance', '', '', '', b.opening]);
    var h = '<table><tr><th style="width:95px">Voucher</th><th>Detail</th><th>Account</th><th class="r">In</th><th class="r">Out</th><th class="r">Balance</th></tr>' +
      '<tr class="ob"><td></td><td>Opening balance</td><td></td><td></td><td></td><td class="r">' + f0(b.opening) + '</td></tr>' +
      b.rows.map(function (r) {
        csvRow([r.vno, r.narration, r.against, r.in || '', r.out || '', r.balance]);
        return '<tr><td>' + esc(r.vno) + '</td><td title="' + esc(r.narration) + '">' + esc(short(r.narration, 90)) + '</td><td>' + esc(r.against) + '</td>' +
          '<td class="r in">' + z(r.in) + '</td><td class="r out">' + z(r.out) + '</td><td class="r">' + f0(r.balance) + '</td></tr>';
      }).join('') +
      '<tr class="tot"><td></td><td>Closing balance</td><td></td><td class="r">' + f0(b.in) + '</td><td class="r">' + f0(b.out) + '</td><td class="r">' + f0(b.closing) + '</td></tr></table>';
    csvRow(['', 'Closing balance', '', b.in, b.out, b.closing]);
    return h;
  }
  function bills(rows, title, last) {
    csvRow([]); csvRow([title]);
    if (!rows.length) { csvRow(['None']); return '<p class="none">None.</p>'; }
    csvRow(['Bill', 'Party', 'Amount', 'Paid now', last]);
    var tot = 0;
    var h = '<table><tr><th>Bill</th><th>Party</th><th class="r">Amount</th><th class="r">Paid now</th><th class="r">' + last + '</th></tr>' + rows.map(function (r) {
      var sg = r.doc === 'SR' || r.doc === 'PR' ? -1 : 1, amt = sg * r.total; tot += amt;
      csvRow([r.number + (sg < 0 ? ' (return)' : ''), r.party, amt, r.paid || '', sg * (r.total - r.paid)]);
      return '<tr><td>' + esc(r.number) + (sg < 0 ? ' <span class="ds-bad">return</span>' : '') + '</td><td>' + esc(r.party) + '</td><td class="r"><b>' + f0(amt) + '</b></td>' +
        '<td class="r">' + z(r.paid) + '</td><td class="r">' + z(sg * (r.total - r.paid)) + '</td></tr>';
    }).join('') + '<tr class="tot"><td colspan="2">Total</td><td class="r">' + f0(tot) + '</td><td colspan="2"></td></tr></table>';
    csvRow(['Total', '', Math.round(tot * 100) / 100]);
    return h;
  }
  function jvs(rows) {
    csvRow([]); csvRow(['JOURNAL VOUCHERS (JV)']);
    if (!rows.length) { csvRow(['None']); return '<p class="none">No JV.</p>'; }
    csvRow(['JV', 'Detail', 'Debit account', 'Debit', 'Credit account', 'Credit']);
    function side(ls, k) { return ls.filter(function (l) { return l[k]; }).map(function (l) { return '<div style="display:flex;justify-content:space-between;gap:10px"><span>' + esc(l.name || l.account) + '</span><b style="white-space:nowrap">' + f0(l[k]) + '</b></div>'; }).join(''); }
    var h = '<table><tr><th style="width:95px">JV</th><th>Detail</th><th style="width:28%">Debit</th><th style="width:28%">Credit</th></tr>' + rows.map(function (r) {
      var dr = r.lines.filter(function (l) { return l.debit; }), cr = r.lines.filter(function (l) { return l.credit; });
      for (var i = 0; i < Math.max(dr.length, cr.length); i++) {
        csvRow([i ? '' : r.vno, i ? '' : r.narration, dr[i] ? (dr[i].name || dr[i].account) : '', dr[i] ? dr[i].debit : '', cr[i] ? (cr[i].name || cr[i].account) : '', cr[i] ? cr[i].credit : '']);
      }
      return '<tr><td>' + esc(r.vno) + (r.date ? '<br><span class="sm">' + esc(dmy(r.date)) + '</span>' : '') + '</td><td title="' + esc(r.narration) + '">' + esc(short(r.narration, 140)) + '</td>' +
        '<td>' + side(r.lines, 'debit') + '</td><td>' + side(r.lines, 'credit') + '</td></tr>';
    }).join('') + '</table>';
    return h;
  }

  var MN = W.MENU, rep = (Array.isArray(MN) ? MN : []).filter(function (g) { return g.k === 'rep'; })[0];
  if (rep && !rep.items.some(function (x) { return x[1] === 'daysheet'; })) {
    var at = rep.items.findIndex(function (x) { return x[1] === 'daybook'; });
    rep.items.splice(at < 0 ? rep.items.length : at + 1, 0, ['Daily sheet (for accountant)', 'daysheet', '', 'reports']);
  }
})();
