/* Karvaan v17qb (+v17qc tins, v17qd edit button) - Supervision: every waiting entry in full (lines, accounts, balances now and after, items, stock, trip),
   warnings before approving, and the admin can correct a waiting entry, or a posted journal voucher / receipt / payment (same number).
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function' || W.__apdetail17) return;
  W.__apdetail17 = 1;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function n0(x) { x = parseFloat(String(x == null ? '' : x).replace(/,/g, '')); return isFinite(x) ? x : 0; }
  function f2(x) { return (Math.round(n0(x) * 100) / 100).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function admin() { var r = String((W.ME || {}).role || ''); return r.split('+').some(function (x) { return x === 'admin' || x === 'owner'; }); }

  var css = D.createElement('style');
  css.textContent =
    '.apd{background:var(--card);border:2px solid var(--navy,#1e3a5f);border-radius:8px;padding:14px;margin:14px 0}' +
    '.apd h3{margin:0 0 4px}.apd .sub{color:var(--muted);margin-bottom:8px}' +
    '.apd-h{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:4px 16px;margin:8px 0 10px}' +
    '.apd-h div{font-size:13px}.apd-h b{color:var(--muted);font-weight:600;margin-right:6px}' +
    '.apd-w{background:var(--badbg);color:var(--bad);border-radius:6px;padding:8px 10px 8px 26px;margin:8px 0}.apd-w li{margin:3px 0}' +
    '.apd-n{background:#fef3c7;color:#92400e;border-radius:6px;padding:8px 10px 8px 26px;margin:8px 0}.apd-n li{margin:3px 0}' +
    '.apd-ok{background:var(--okbg);color:var(--ok);border-radius:6px;padding:8px 10px;margin:8px 0}' +
    '.apd table{font-size:13px;margin:4px 0 12px}.apd td.r,.apd th.r{text-align:right;white-space:nowrap}' +
    '.apd .st{font-weight:700;margin:10px 0 2px;color:var(--navy,#1e3a5f)}' +
    '.apd-e input,.apd-e select{padding:4px 6px;font-size:13px}.apd-e td{padding:3px}' +
    '.apd-bad{display:inline-block;margin-left:6px;padding:0 7px;border-radius:9px;font-size:11px;font-weight:700;background:var(--badbg);color:var(--bad)}' +
    '.apd-good{display:inline-block;margin-left:6px;padding:0 7px;border-radius:9px;font-size:11px;background:var(--okbg);color:var(--ok)}';
  D.head.appendChild(css);

  function table(s) {
    var R = s.right || [];
    return '<div class="st">' + esc(s.title || '') + '</div><table><tr>' + (s.cols || []).map(function (c, i) {
      return '<th' + (R.indexOf(i) >= 0 ? ' class="r"' : '') + '>' + esc(c) + '</th>';
    }).join('') + '</tr>' + (s.rows || []).map(function (r) {
      return '<tr>' + r.map(function (c, i) {
        var t = esc(c), red = /MINUS|advance|paid more|wrong side/.test(String(c));
        return '<td' + (R.indexOf(i) >= 0 ? ' class="r"' : '') + (red ? ' style="color:var(--bad);font-weight:700"' : '') + '>' + t + '</td>';
      }).join('') + '</tr>';
    }).join('') + '</table>';
  }

  var EDIT_KINDS = ['/api/vouchers/journal', '/api/cashbook/entry', '/api/invoices', '/api/pricetool/update'];

  function render(r, raw) {
    var h = '<div class="apd" id="apdcard"><h3>' + esc(r.number) + ' &middot; ' + esc(r.label) + '</h3>' +
      '<div class="sub">Made by <b>' + esc(r.by) + '</b> on ' + esc(r.created_at) + (r.checked_by && r.checked_by !== '-' ? ' &middot; checked by ' + esc(r.checked_by) : '') +
      ' &middot; ' + esc(r.status) + '</div>';
    if (r.head && r.head.length) h += '<div class="apd-h">' + r.head.map(function (x) { return '<div><b>' + esc(x[0]) + ':</b>' + esc(x[1]) + '</div>'; }).join('') + '</div>';
    if (r.warnings && r.warnings.length) h += '<ul class="apd-w">' + r.warnings.map(function (w) { return '<li>' + esc(w) + '</li>'; }).join('') + '</ul>';
    else if (r.status === 'pending') h += '<div class="apd-ok">No problem found in the checks. Still compare it with the paper / bank statement.</div>';
    if (r.notes && r.notes.length) h += '<ul class="apd-n">' + r.notes.map(function (w) { return '<li>' + esc(w) + '</li>'; }).join('') + '</ul>';
    (r.sections || []).forEach(function (s) { h += table(s); });
    /* v17qc (05-11-2026): tins / kanastar sold, exchanged or lent on a sale or purchase bill (their amount is in the bill total) */
    var tn = ((raw && raw.body && raw.body.tins && raw.body.tins.rows) || []).filter(function (t) {
      return t && t.item_id && (n0(t.sold) || n0(t.exchange) || n0(t.loan) || n0(t.back) || n0(t.lost));
    });
    if (tn.length) {
      var ta = 0, tq = function (t, k) { return n0(t[k]) ? String(n0(t[k])) : ''; };
      var trs = tn.map(function (t) {
        var a = n0(t.sold) * n0(t.rate), it = typeof W.itemOf === 'function' ? W.itemOf(t.item_id) : null;
        ta += a;
        return [it ? it.label : ('#' + t.item_id), tq(t, 'sold'), tq(t, 'exchange'), tq(t, 'loan'), tq(t, 'back'), tq(t, 'lost'),
                n0(t.rate) ? f2(t.rate) : '', a ? f2(a) : ''];
      });
      trs.push(['Total', '', '', '', '', '', '', f2(ta)]);
      h += table({title: 'Tins / kanastar on this bill', cols: ['Tin', 'Sold', 'Exchange', 'Loan', 'Back', 'Lost', 'Rate', 'Amount (sold)'],
                  right: [1, 2, 3, 4, 5, 6, 7], rows: trs});
    }
    var p = (r && r.path) || (raw && raw.path) || '';      /* v17qd: the server now says the kind of entry */
    if (r.status === 'pending' && admin()) {
      if (EDIT_KINDS.indexOf(p) >= 0) h += '<div class="row noprint"><button onclick="apdEdit(' + r.id + ')">Edit this entry</button> <span class="muted">Change it here, then approve. The maker and number stay the same.</span></div>';
      else if (/^\/api\/trips\/\d+\/post$/.test(p)) h += '<div class="row noprint"><button onclick="go(\'trip\',\'' + p.split('/')[3] + '\')">Open the trip to change it</button> <span class="muted">The trip is a draft: it posts as it is when approved.</span></div>';
    }
    h += '<div id="apded"></div></div>';
    return h;
  }

  W.apView = async function (id) {
    var box = $('apd') || $('main');
    box.innerHTML = '<div class="apd">Loading the full detail&hellip;</div>';
    try {
      var both = await Promise.all([W.api('GET', '/api/approvals/' + id + '/detail'), W.api('GET', '/api/approvals/' + id)]);
      W.__apdRaw = both[1];
      box.innerHTML = render(both[0], both[1]);
    } catch (e) {
      box.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>';
    }
    var c = $('apdcard') || box.firstElementChild;
    if (c && c.scrollIntoView) c.scrollIntoView({behavior: 'smooth', block: 'start'});
  };

  /* ---------- pick lists: accounts / parties / items ---------- */
  function moneyAccounts() {
    var A = W.ACCS || [], grp = {};
    A.forEach(function (a) { if (a.is_group && (a.code === '1050' || a.code === '1200')) grp[a.id] = 1; });
    return A.filter(function (a) { return !a.is_group && a.active !== 0 && grp[a.parent_id]; });
  }
  var ACCL = null;
  function accList() {
    if (ACCL) return ACCL;
    ACCL = {byLabel: {}, html: ''};
    var o = [];
    (W.PARTS || []).forEach(function (p) { var l = p.name + ' - ' + p.kind; ACCL.byLabel[l] = {party_id: p.id}; o.push(l); });
    (W.ACCS || []).forEach(function (a) { if (a.is_group || a.party_id || a.active === 0) return; var l = a.name + ' (' + a.code + ')'; ACCL.byLabel[l] = {account_id: a.id}; o.push(l); });
    o.sort();
    ACCL.html = '<datalist id="apdAcc">' + o.map(function (l) { return '<option value="' + esc(l) + '">'; }).join('') + '</datalist>';
    return ACCL;
  }
  function accLabel(l) {
    if (l.party_id) { var p = (W.PARTS || []).filter(function (x) { return x.id == l.party_id; })[0]; if (p) return p.name + ' - ' + p.kind; }
    if (l.account_id) {
      var a = (W.ACCS || []).filter(function (x) { return x.id == l.account_id; })[0];
      if (a && a.party_id) { var q = (W.PARTS || []).filter(function (x) { return x.id == a.party_id; })[0]; if (q) return q.name + ' - ' + q.kind; }
      if (a) return a.name + ' (' + a.code + ')';
    }
    if (l.account) { var b = (W.ACCS || []).filter(function (x) { return x.code == l.account; })[0]; if (b) return b.name + ' (' + b.code + ')'; }
    return l.name || '';
  }
  function itemLabel(id) { var it = typeof W.itemOf === 'function' ? W.itemOf(id) : null; return it ? it.label : ''; }
  var ILAB = null;
  function itemByLabel(l) {
    if (!ILAB) { ILAB = {}; (W.ITEMS || []).forEach(function (i) { if (i.active) ILAB[i.label] = i.id; }); }
    return ILAB[l];
  }
  W.apdItemSearch = function (el) {
    var q = String(el.value || '').toUpperCase().split(/\s+/).filter(Boolean), dl = $('apdItems');
    if (!dl || !q.length) return;
    var out = [];
    for (var i = 0, A = W.ITEMS || []; i < A.length && out.length < 30; i++) {
      var L = String(A[i].label || ''), U = L.toUpperCase();
      if (A[i].active && q.every(function (w) { return U.indexOf(w) >= 0; })) out.push(L);
    }
    dl.innerHTML = out.map(function (l) { return '<option value="' + esc(l) + '">'; }).join('');
  };

  /* ---------- the journal voucher line editor (waiting entries and posted vouchers) ---------- */
  var E = null;
  function jvRows() {
    var h = '<table class="apd-e"><tr><th>Dr / Cr</th><th>Account / party</th><th class="r">Amount</th><th>Memo</th><th></th></tr>';
    E.lines.forEach(function (l, i) {
      h += '<tr><td><select onchange="apdSet(' + i + ',\'side\',this.value)"><option' + (l.side === 'Dr' ? ' selected' : '') + '>Dr</option><option' + (l.side === 'Cr' ? ' selected' : '') + '>Cr</option></select></td>' +
        '<td><input list="apdAcc" style="width:320px" value="' + esc(l.label) + '" onchange="apdSet(' + i + ',\'label\',this.value)"></td>' +
        '<td><input class="r" type="number" step="any" style="width:120px" value="' + esc(l.amount) + '" oninput="apdSet(' + i + ',\'amount\',this.value)"></td>' +
        '<td><input style="width:220px" value="' + esc(l.memo) + '" oninput="apdSet(' + i + ',\'memo\',this.value)"></td>' +
        '<td><a class="l" onclick="apdDel(' + i + ')">remove</a></td></tr>';
    });
    h += '<tr><td></td><td class="r" id="apdtot">' + totText() + '</td><td colspan="3"><a class="l" onclick="apdAdd()">+ add line</a> &middot; <a class="l" onclick="apdSwap()">swap Dr / Cr of a pair&hellip;</a></td></tr></table>';
    return h;
  }
  function totText() {
    var d = 0, c = 0;
    E.lines.forEach(function (l) { if (l.side === 'Dr') d += n0(l.amount); else c += n0(l.amount); });
    return '<b>Dr ' + f2(d) + ' &middot; Cr ' + f2(c) + '</b>' + (Math.abs(d - c) > 0.004 ? ' <span class="apd-bad">not equal</span>' : '');
  }
  function jvFrom(lines) {
    return (lines || []).map(function (l) {
      var d = n0(l.debit), c = n0(l.credit);
      return {side: d ? 'Dr' : 'Cr', label: accLabel(l), amount: d || c, memo: l.memo || '', due_date: l.due_date || ''};
    });
  }
  function jvOut() {
    var L = accList(), out = [];
    for (var i = 0; i < E.lines.length; i++) {
      var l = E.lines[i]; if (!n0(l.amount)) continue;
      var a = L.byLabel[l.label];
      if (!a) throw new Error('Line ' + (i + 1) + ': choose the account / party from the list ("' + l.label + '" is not found)');
      var x = {memo: l.memo || ''};
      if (a.party_id) x.party_id = a.party_id; else x.account_id = a.account_id;
      if (l.side === 'Dr') x.debit = n0(l.amount); else x.credit = n0(l.amount);
      if (l.due_date) x.due_date = l.due_date;
      out.push(x);
    }
    return out;
  }
  W.apdSet = function (i, k, v) {
    E.lines[i][k] = v;
    if (k === 'side' || k === 'label') { drawE(); return; }
    var t = $('apdtot'); if (t) t.innerHTML = totText();
    var m = $('apdmsg'); if (m && E.mode === 'posted') m.innerHTML = '';      // a check made before this change is out of date
  };
  W.apdDel = function (i) { E.lines.splice(i, 1); drawE(); };
  W.apdAdd = function () { E.lines.push({side: 'Dr', label: '', amount: '', memo: E.lines.length ? E.lines[E.lines.length - 1].memo : ''}); drawE(); };
  W.apdSwap = function () {
    var n = prompt('Swap Dr and Cr of which line pair? Write the first line number (e.g. 5 swaps lines 5 and 6)');
    var i = parseInt(n, 10) - 1;
    if (!(i >= 0 && i + 1 < E.lines.length)) return;
    [i, i + 1].forEach(function (k) { E.lines[k].side = E.lines[k].side === 'Dr' ? 'Cr' : 'Dr'; });
    drawE();
  };

  /* ---------- bill editor (waiting sale / purchase / return bill) ---------- */
  function billRows() {
    var h = '<table class="apd-e"><tr><th>Item</th><th class="r">Bags / qty</th><th class="r">Loose kg</th><th class="r">Rate</th><th></th></tr>';
    E.lines.forEach(function (l, i) {
      h += '<tr><td><input list="apdItems" style="width:360px" value="' + esc(l.label) + '" oninput="apdItemSearch(this)" onchange="apdBill(' + i + ',\'label\',this.value)"></td>' +
        '<td><input class="r" type="number" step="any" style="width:90px" value="' + esc(l.q) + '" oninput="apdBill(' + i + ',\'q\',this.value)"></td>' +
        '<td><input class="r" type="number" step="any" style="width:80px" value="' + esc(l.kg) + '" oninput="apdBill(' + i + ',\'kg\',this.value)"' + (E.qtyMode ? ' disabled' : '') + '></td>' +
        '<td><input class="r" type="number" step="any" style="width:100px" value="' + esc(l.rate) + '" oninput="apdBill(' + i + ',\'rate\',this.value)"></td>' +
        '<td><a class="l" onclick="apdDel(' + i + ')">remove</a></td></tr>';
    });
    h += '<tr><td colspan="5"><a class="l" onclick="apdBillAdd()">+ add item</a></td></tr></table>';
    return h;
  }
  W.apdBill = function (i, k, v) { E.lines[i][k] = v; };
  W.apdBillAdd = function () { E.lines.push({label: '', q: '', kg: '', rate: '', extra: {}}); drawE(); };

  function drawE() {
    var box = $('apded'); if (!box || !E) return;
    if (E.drawn) {                                   // keep what was typed above the lines when the form is drawn again
      var keep = {apdnar: 'narration', apdparty: 'party', apdcd: 'cd', apdamt: 'amount', apddir: 'dir', apdcash: 'cash', apdoth: 'other'};
      Object.keys(keep).forEach(function (k) { var el = $(k); if (el) E[keep[k]] = el.value; });
    }
    E.drawn = 1;
    var h = '<div class="st">Edit ' + esc(E.title) + '</div>' + accList().html + '<datalist id="apdItems"></datalist>';
    if (E.kind === 'jv') {
      h += '<div class="row"><label>Narration <input id="apdnar" style="width:420px" value="' + esc(E.narration) + '"></label></div><div id="apdjv">' + jvRows() + '</div>';
    } else if (E.kind === 'cash') {
      var M = moneyAccounts();
      h += '<div class="row"><label>Money <select id="apddir"><option value="in"' + (E.dir === 'in' ? ' selected' : '') + '>received (cash in)</option><option value="out"' + (E.dir === 'out' ? ' selected' : '') + '>paid (cash out)</option></select></label> ' +
        '<label>Amount <input id="apdamt" type="number" step="any" class="r" style="width:120px" value="' + esc(E.amount) + '"></label> ' +
        '<label>Cash / bank book <select id="apdcash">' + M.map(function (a) { return '<option value="' + esc(a.code) + '"' + (a.code == E.cash ? ' selected' : '') + '>' + esc(a.name) + '</option>'; }).join('') + '</select></label></div>' +
        '<div class="row"><label>From / to <input id="apdoth" list="apdAcc" style="width:340px" value="' + esc(E.other) + '"></label> ' +
        '<label>Narration <input id="apdnar" style="width:360px" value="' + esc(E.narration) + '"></label></div>';
    } else if (E.kind === 'bill') {
      h += '<div class="row"><label>Party <input id="apdparty" list="apdAcc" style="width:340px" value="' + esc(E.party) + '"></label> ' +
        '<label>Credit days <input id="apdcd" type="number" style="width:70px" value="' + esc(E.cd) + '"></label> ' +
        '<label>Narration <input id="apdnar" style="width:300px" value="' + esc(E.narration) + '"></label></div>' + billRows();
    } else if (E.kind === 'prices') {
      h += '<table class="apd-e"><tr><th>Item</th><th class="r">TP</th><th class="r">M.R.P.</th><th class="r">Retail</th><th class="r">Wholesale</th></tr>' + E.lines.map(function (c, i) {
        return '<tr><td>' + esc(itemLabel(c.item_id)) + '</td>' + ['tp', 'mrp', 'retail', 'wholesale'].map(function (k) {
          return '<td><input class="r" type="number" step="any" style="width:90px" value="' + esc(c[k] == null ? '' : c[k]) + '" oninput="apdPrice(' + i + ',\'' + k + '\',this.value)"></td>';
        }).join('') + '</tr>';
      }).join('') + '</table>';
    }
    var why = $('apdwhy') ? $('apdwhy').value : '';
    h += '<div class="row"><label>Why changed <input id="apdwhy" style="width:360px" value="' + esc(why) + '" placeholder="(optional) e.g. rate 440 as told by Manesh"></label> ' +
      (E.mode === 'posted' ? '<button onclick="apdCheck()">Check the change</button> ' : '<button onclick="apdSave()">Save the change</button> ') +
      '<button class="sec2" onclick="apdCancel()">Cancel</button></div><div id="apdmsg"></div>';
    box.innerHTML = h;
  }
  /* posted voucher: first show what the change does (balances now / after, warnings), then save */
  W.apdCheck = async function () {
    var m = $('apdmsg');
    try {
      var nar = $('apdnar').value, lines = jvOut();
      var r = await W.api('POST', '/api/jvedit/' + E.jid + '/check', {lines: lines, narration: nar});
      var h = '<div class="apd" style="border-width:1px">';
      if (r.warnings && r.warnings.length) h += '<ul class="apd-w">' + r.warnings.map(function (w) { return '<li>' + esc(w) + '</li>'; }).join('') + '</ul>';
      else h += '<div class="apd-ok">No problem found in the checks.</div>';
      (r.sections || []).forEach(function (s) { h += table(s); });
      h += r.ok ? '<div class="row"><button onclick="apdSave()">Save the change to ' + esc(r.vno) + '</button> <span class="muted">The number stays ' + esc(r.vno) + '; the old version is kept as a voided copy.</span></div>'
                : '<div class="msg e">Correct the lines first.</div>';
      m.innerHTML = h + '</div>';
    } catch (e) { m.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }
  };
  W.apdPrice = function (i, k, v) { E.lines[i][k] = v; };
  W.apdCancel = function () { E = null; var b = $('apded'); if (b) b.innerHTML = ''; };

  W.apdEdit = function (id) {
    var p = W.__apdRaw || {}, b = p.body || {}, path = '';
    try { path = String((p.path) || ''); } catch (e) { path = ''; }
    W.api('GET', '/api/approvals/' + id).then(function (r) {
      b = r.body || {};
      var lab = r.label || '';
      if (/^Journal voucher/.test(lab) || (b.lines && b.lines.length && (b.lines[0].debit !== undefined || b.lines[0].credit !== undefined))) {
        E = {kind: 'jv', id: id, title: r.number + ' (journal voucher)', narration: b.narration || '', lines: jvFrom(b.lines)};
      } else if (/^Cash book/.test(lab)) {
        E = {kind: 'cash', id: id, title: r.number + ' (cash book)', dir: b.direction, amount: b.amount, cash: String(b.cash_account || ''), narration: b.narration || '',
             other: accLabel(b.party_id ? {party_id: b.party_id} : {account_id: b.account_id})};
      } else if (b.changes) {
        E = {kind: 'prices', id: id, title: r.number + ' (prices)', lines: b.changes.map(function (c) { return Object.assign({}, c); })};
      } else if (b.type) {
        var qm = (b.type === 'PI' || b.type === 'PR');
        E = {kind: 'bill', id: id, type: b.type, qtyMode: qm, title: r.number + ' (' + lab + ')', party: accLabel({party_id: b.party_id}), cd: b.credit_days == null ? '' : b.credit_days,
             narration: b.narration || '', lines: (b.lines || []).map(function (l) {
               return {item_id: l.item_id, label: itemLabel(l.item_id), q: qm ? l.qty : (l.bags != null ? l.bags : l.qty), kg: l.kg || '', rate: l.rate, extra: l};
             })};
      } else { alert('This entry cannot be edited here'); return; }
      E.body = b;
      drawE();
      var x = $('apded'); if (x && x.scrollIntoView) x.scrollIntoView({behavior: 'smooth', block: 'center'});
    }).catch(function (e) { alert(e.message); });
  };

  function partyOf(label) { var a = accList().byLabel[label]; return a && a.party_id; }

  W.apdSave = async function () {
    var m = $('apdmsg'), nb = {};
    try {
      if (E.kind === 'jv') {
        nb.narration = $('apdnar').value; nb.lines = jvOut();
        var d = 0, c = 0; nb.lines.forEach(function (l) { d += n0(l.debit); c += n0(l.credit); });
        if (Math.abs(d - c) > 0.004) throw new Error('Debit ' + f2(d) + ' and credit ' + f2(c) + ' are not equal');
      } else if (E.kind === 'cash') {
        nb.direction = $('apddir').value; nb.amount = n0($('apdamt').value); nb.cash_account = $('apdcash').value; nb.narration = $('apdnar').value;
        var o = accList().byLabel[$('apdoth').value];
        if (!o) throw new Error('Choose who the money is from / for from the list');
        if (o.party_id) { nb.party_id = o.party_id; nb.account_id = ''; } else { nb.account_id = o.account_id; nb.party_id = ''; }
      } else if (E.kind === 'bill') {
        var pid = partyOf($('apdparty').value);
        if (!pid) throw new Error('Choose the party from the list');
        nb.party_id = String(pid); nb.narration = $('apdnar').value;
        var cd = $('apdcd').value; if (cd !== '') nb.credit_days = parseInt(cd, 10);
        nb.lines = E.lines.filter(function (l) { return l.label || l.q; }).map(function (l, i) {
          var id = itemByLabel(l.label) || l.item_id;
          if (!id || (l.label && itemLabel(id) !== l.label && !itemByLabel(l.label))) throw new Error('Line ' + (i + 1) + ': choose the item from the list');
          var x = Object.assign({}, l.extra || {});
          x.item_id = id; x.rate = n0(l.rate);
          if (E.qtyMode) x.qty = n0(l.q); else { x.bags = n0(l.q); x.kg = n0(l.kg); delete x.qty; }
          return x;
        });
        if (!nb.lines.length) throw new Error('The bill needs at least one item');
      } else if (E.kind === 'prices') {
        nb.changes = E.lines.map(function (c) {
          var x = {item_id: c.item_id};
          ['tp', 'mrp', 'retail', 'wholesale'].forEach(function (k) { if (c[k] !== '' && c[k] != null) x[k] = n0(c[k]); });
          return x;
        });
      }
      if (E.mode === 'posted') {
        var r2 = await W.api('POST', '/api/jvedit/' + E.jid, {lines: nb.lines, narration: nb.narration, note: $('apdwhy').value});
        await W.jvLoad();
        var inf = $('jvinfo');
        if (inf) inf.insertAdjacentHTML('afterbegin', '<div class="msg k">' + esc(r2.number) + ' is changed: Rs ' + f2(r2.old_total) + ' &rarr; Rs ' + f2(r2.total) + '. The old version is kept as voided ' + esc(r2.old_copy) + '.</div>');
        return;
      }
      var r = await W.api('POST', '/api/approvals/' + E.id + '/edit', {body: nb, note: $('apdwhy').value});
      var id = E.id; E = null;
      await W.apView(id);
      var box = $('apdcard'); if (box) box.insertAdjacentHTML('afterbegin', '<div class="msg k">' + esc(r.number) + ' is changed. Check it below, then approve.</div>');
    } catch (e) {
      if (m) m.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>';
    }
  };

  /* ---------- list: a red mark next to entries that have warnings ---------- */
  function mark() {
    var links = Array.prototype.slice.call(D.querySelectorAll('a[onclick^="apView("]')).slice(0, 60);
    var i = 0;
    function next() {
      if (i >= links.length) return;
      var a = links[i++], m = /apView\((\d+)\)/.exec(a.getAttribute('onclick') || '');
      if (!m || a.getAttribute('data-apd')) return next();
      a.setAttribute('data-apd', '1');
      W.api('GET', '/api/approvals/' + m[1] + '/detail', 0, 0, 0, 1).then(function (r) {
        var n = (r.warnings || []).length;
        if (r.status === 'pending') a.insertAdjacentHTML('afterend', n ? '<span class="apd-bad" title="' + esc((r.warnings || []).join('\n')) + '">&#9888; ' + n + '</span>' : '<span class="apd-good">&#10003;</span>');
      }).catch(function () {}).then(next);
    }
    next(); next(); next();
  }
  var _ap = W.SCREENS.approvals;
  if (typeof _ap === 'function') {
    W.SCREENS.approvals = async function () {
      var r = await _ap.apply(this, arguments);
      try { mark(); } catch (e) {}
      return r;
    };
  }

  /* ---------- admin: edit a posted journal voucher / receipt / payment, the number stays ---------- */
  if (Array.isArray(W.MENU)) {
    var g = W.MENU.filter(function (x) { return x.k === 'jv'; })[0];
    if (g && g.items && !g.items.some(function (x) { return x[1] === 'jvedit'; })) g.items.push(['Edit posted voucher (admin)', 'jvedit', '', 'void']);
  }
  W.SCREENS.jvedit = async function (arg) {
    var main = $('main');
    if (!admin()) { main.innerHTML = '<h2>Edit posted voucher</h2><div class="msg e">Only the admin / owner can edit a posted voucher.</div>'; return; }
    main.innerHTML = '<h2>Edit posted voucher</h2><p class="muted">A journal voucher, receipt or payment that is already posted can be corrected here. It keeps its number; the old version stays as a voided copy, so the history is kept. Vouchers made by a bill, a trip or the counter are changed from there.</p>' +
      '<div class="card"><div class="row"><label>Voucher number <input id="jvno" style="width:160px" value="' + esc(arg || '') + '" placeholder="JV-000057"></label> <button onclick="jvLoad()">Load</button></div>' +
      '<div id="jvinfo"></div><div class="apd" style="border:0;padding:0" id="jvwrap"><div id="apded"></div></div></div>';
    $('jvno').addEventListener('keydown', function (e) { if (e.key === 'Enter') W.jvLoad(); });
    if (arg) W.jvLoad();
  };
  W.jvLoad = async function () {
    var info = $('jvinfo'), no = ($('jvno').value || '').trim();
    E = null; $('apded').innerHTML = '';
    try {
      var j = await W.api('GET', '/api/jvedit/load?number=' + encodeURIComponent(no), 0, 0, 0, 1);
      info.innerHTML = '<div class="apd-h"><div><b>Voucher:</b>' + esc(j.vno) + '</div><div><b>Date:</b>' + esc(j.vdate) + '</div><div><b>Made by:</b>' + esc(j.created_by) + ' ' + esc(j.created_at) + '</div>' +
        (j.approved_by ? '<div><b>Approved by:</b>' + esc(j.approved_by) + '</div>' : '') + '</div>' + (j.why_not ? '<div class="msg e">' + esc(j.why_not) + '</div>' : '');
      if (j.why_not) return;
      E = {kind: 'jv', mode: 'posted', jid: j.id, title: j.vno, narration: j.narration, lines: jvFrom(j.lines)};
      drawE();
    } catch (e) { info.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }
  };
})();
