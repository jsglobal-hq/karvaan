/* Karvaan v12o - payroll: staff on a fixed monthly salary (advance, salary sheet, pay, slips, statement)
   and daily wages (mazdoori) of labourers, by the day or by the bag / carton, paid the same day.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function n0(x) { x = +String(x == null ? '' : x).replace(/,/g, ''); return isFinite(x) ? x : 0; }
  function val(i) { var e = $(i); return e ? String(e.value).trim() : ''; }
  function f2(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function f0(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 0}); }
  function fq(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function today() { return typeof W.today === 'function' ? W.today() : new Date().toISOString().slice(0, 10); }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }
  function msg(el, text, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(text) + '</div>'; }
  function fail(el, e) { msg(el, e.message, !!e.pending); }
  function opts(list, sel, vk, tk, first) {
    return (first ? '<option value="">' + esc(first) + '</option>' : '') + list.map(function (x) {
      return '<option value="' + esc(x[vk]) + '"' + (String(x[vk]) === String(sel) ? ' selected' : '') + '>' + esc(x[tk]) + '</option>'; }).join('');
  }
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  function mname(m) { return MONTHS[+m.slice(5, 7) - 1] + ' ' + m.slice(0, 4); }
  function defMonth() { var t = today(), d = +t.slice(8, 10); if (d > 15) return t.slice(0, 7); var y = +t.slice(0, 4), mo = +t.slice(5, 7) - 1; if (!mo) { mo = 12; y--; } return y + '-' + (mo < 10 ? '0' : '') + mo; }
  function css() {
    if ($('paycss')) return;
    var s = D.createElement('style'); s.id = 'paycss';
    s.textContent = '.pay-sum{display:flex;flex-wrap:wrap;gap:10px;margin:4px 0 8px}.pay-sum div{background:#f1f5f9;border-radius:10px;padding:8px 12px;min-width:150px}' +
      '.pay-sum b{display:block;font-size:18px;color:#1e3a8a}.pay-sum span{font-size:12px;color:#64748b}.pay-adv{color:#b91c1c;font-weight:700}.pay-owe{color:#15803d;font-weight:700}' +
      '.pay-tb input{width:96px}.pay-tb input.nt{width:150px}.pay-tb td{vertical-align:middle}.pay-tb td:first-child{white-space:nowrap}.pay-w td input,.pay-w td select{width:100%;min-width:70px}' +
      '.pay-w td.lb{min-width:190px}.pay-w td.wk{min-width:190px}.pay-w td.nm{width:90px}.pay-w td.am{width:110px;text-align:right;font-weight:700}' +
      '.pay-tot{font-size:18px;font-weight:800;color:#1e3a8a}.pay-st{display:inline-block;padding:2px 9px;border-radius:9px;font-size:12px;font-weight:700}' +
      '.pay-st.ok{background:#dcfce7;color:#166534}.pay-st.no{background:#fef3c7;color:#92400e}' +
      '@media (max-width:760px){.pay-sum div{min-width:120px}.pay-tb input{width:80px}}';
    D.head.appendChild(s);
  }
  var CONF = null;
  async function staffList(all) { return get('/api/payroll/staff' + (all ? '?all=1' : '')); }

  /* ================= menu ================= */
  if (W.IC && !W.IC.pay) W.IC.pay = 'M3 7h18v12H3zM3 11h18M7 15h3M16 4H8';
  if (Array.isArray(W.MENU) && !W.MENU.some(function (g) { return g.k === 'pay'; })) {
    var at = W.MENU.findIndex(function (g) { return g.k === 'rep'; });
    W.MENU.splice(at < 0 ? W.MENU.length : at, 0, {k: 'pay', t: 'Payroll', items: [
      ['sec', 'Monthly staff'], ['Staff (monthly salary)', 'staff', '', 'reports'], ['Salary sheet (month)', 'salsheet', '', 'reports'],
      ['Advance to staff', 'saladv', '', 'reports'], ['Staff statement', 'staffst', '', 'reports'],
      ['sec', 'Daily wages'], ['Daily wages (mazdoori)', 'wages', '', 'post'], ['Labourers and work rates', 'wagesetup', '', 'view'], ['Labour report', 'wagerep', '', 'reports']]});
  }

  /* ================= Staff (monthly salary) ================= */
  var SF = {all: false, edit: null};
  W.SCREENS.staff = async function () {
    css(); var m = $('main');
    m.innerHTML = '<h2>Staff (monthly salary)</h2><div class="card"><p class="muted">Loading...</p></div>';
    var d; try { d = await staffList(SF.all); } catch (e) { m.innerHTML = '<h2>Staff (monthly salary)</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var act = d.staff.filter(function (x) { return x.active; });
    var h = '<h2>Staff (monthly salary)</h2><div class="card"><div class="pay-sum"><div><span>Staff working</span><b>' + act.length + '</b></div>' +
      '<div><span>Salaries a month</span><b>Rs ' + f0(d.total_salary) + '</b></div><div><span>Advance with staff</span><b class="pay-adv">Rs ' + f0(d.total_advance) + '</b></div>' +
      '<div><span>Salary we still owe</span><b class="pay-owe">Rs ' + f0(d.total_owed) + '</b></div></div>' +
      '<p class="muted" style="margin:0">Fixed monthly salary, no attendance. Each month make the <a class="l" onclick="go(\'salsheet\')">Salary sheet</a>: the advance a person took is cut from that salary in full. ' +
      'Give money before the salary with <a class="l" onclick="go(\'saladv\')">Advance to staff</a>.</p></div>';
    if (can('users')) {
      var x = SF.edit || {};
      h += '<div class="card noprint" id="sfform"><h3 style="margin-top:0">' + (SF.edit ? 'Change ' + esc(x.name) + ' (' + esc(x.code) + ')' : 'Add staff') + '</h3><div class="row">' +
        '<label style="flex:1;min-width:200px">Name<input id="sfn" value="' + esc(x.name || '') + '" placeholder="e.g. ASLAM KHAN" autocomplete="off"></label>' +
        '<label>Post / job<input id="sfp" value="' + esc(x.post || '') + '" placeholder="e.g. Salesman" style="width:150px"></label>' +
        '<label>Phone<input id="sfph" value="' + esc(x.phone || '') + '" placeholder="0300-1234567" style="width:140px"></label>' +
        '<label>Joining date<input id="sfj" type="date" value="' + esc(x.join_date || '') + '"></label>' +
        '<label>Monthly salary (Rs)<input id="sfs" type="number" min="0" step="any" value="' + esc(x.salary || '') + '" style="width:130px"></label></div>' +
        (SF.edit ? '<div class="row"><label class="ck" style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" id="sfa"' + (x.active ? ' checked' : '') + '> Still working (untick when he leaves)</label></div>'
          : '<div class="row"><label>Opening balance (Rs, optional)<input id="sfo" type="number" min="0" step="any" style="width:140px"></label>' +
            '<label>What is it<select id="sfos"><option value="advance">Advance he already took (he owes us)</option><option value="owed">Salary we still owe him</option></select></label>' +
            '<label>As on<input id="sfod" type="date" value="' + esc(today()) + '"></label></div>') +
        '<div class="row"><label style="flex:1">Note<input id="sfnote" value="' + esc(x.note || '') + '"></label>' +
        '<button type="button" id="sfsave">' + (SF.edit ? 'Save changes' : 'Add staff') + '</button>' + (SF.edit ? '<button type="button" class="sec2" id="sfcancel">Cancel</button>' : '') + '</div><div id="sfm"></div></div>';
    }
    h += '<div class="card"><div class="row noprint" style="align-items:center"><label class="ck" style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" id="sfall"' + (SF.all ? ' checked' : '') + '> Show staff who left</label></div>' +
      '<div style="overflow-x:auto"><table class="pay-tb"><tr><th>Code</th><th>Name</th><th>Post</th><th>Phone</th><th>Joined</th><th class="r">Monthly salary</th><th class="r">Advance (he owes)</th><th class="r">We owe him</th><th></th></tr>';
    d.staff.forEach(function (s) {
      h += '<tr><td>' + esc(s.code) + '</td><td><b>' + esc(s.name) + '</b>' + (s.active ? '' : ' <small class="muted">(left)</small>') + '</td><td>' + esc(s.post) + '</td><td>' + esc(s.phone) + '</td>' +
        '<td>' + esc(dmy(s.join_date)) + '</td><td class="r">' + f0(s.salary) + '</td><td class="r">' + (s.advance ? '<span class="pay-adv">' + f2(s.advance) + '</span>' : '-') + '</td>' +
        '<td class="r">' + (s.owed ? '<span class="pay-owe">' + f2(s.owed) + '</span>' : '-') + '</td><td class="noprint" style="white-space:nowrap">' +
        (can('users') ? '<a class="l" data-e="' + s.id + '">Change</a> &middot; ' : '') + '<a class="l" onclick="go(\'staffst\',\'' + s.id + '\')">Statement</a>' +
        (can('post') && s.active ? ' &middot; <a class="l" onclick="go(\'saladv\',\'' + s.id + '\')">Advance</a>' : '') + '</td></tr>';
    });
    if (!d.staff.length) h += '<tr><td colspan="9" class="muted">No staff yet.' + (can('users') ? ' Add them above.' : '') + '</td></tr>';
    m.innerHTML = h + '</table></div></div>';
    $('sfall').onchange = function () { SF.all = this.checked; W.SCREENS.staff(); };
    D.querySelectorAll('#main a[data-e]').forEach(function (a) {
      a.onclick = function () { SF.edit = d.staff.filter(function (s) { return String(s.id) === a.getAttribute('data-e'); })[0]; W.SCREENS.staff().then(function () { var f = $('sfform'); if (f) f.scrollIntoView({block: 'center'}); }); };
    });
    if ($('sfcancel')) $('sfcancel').onclick = function () { SF.edit = null; W.SCREENS.staff(); };
    if ($('sfsave')) $('sfsave').onclick = async function () {
      var b = {name: val('sfn'), post: val('sfp'), phone: val('sfph'), join_date: val('sfj'), salary: val('sfs'), note: val('sfnote')};
      if (SF.edit) { b.id = SF.edit.id; b.active = $('sfa').checked ? 1 : 0; } else { b.opening = val('sfo'); b.opening_side = val('sfos'); b.opening_date = val('sfod'); }
      this.disabled = true;
      try { var r = await W.api('POST', '/api/payroll/staff', b); SF.edit = null; await W.SCREENS.staff(); msg($('sfm'), (b.id ? 'Saved ' : 'Added ') + r.name + ' (' + r.code + ').', true); }
      catch (e) { this.disabled = false; fail($('sfm'), e); }
    };
  };

  /* ================= Salary sheet ================= */
  var SS = {month: ''};
  W.SCREENS.salsheet = async function (arg) {
    css(); var m = $('main');
    if (arg && /^\d{4}-\d{2}$/.test(arg)) SS.month = arg;
    if (!SS.month) SS.month = defMonth();
    m.innerHTML = '<h2>Salary sheet</h2><div class="card"><p class="muted">Loading...</p></div>';
    var d; try { d = await get('/api/payroll/sheet?month=' + SS.month); } catch (e) { m.innerHTML = '<h2>Salary sheet</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var edit = !d.posted && can('users'), payable = d.posted && can('post');
    var h = '<h2>Salary sheet</h2><div class="card"><div class="row noprint" style="align-items:flex-end"><label>Month<input type="month" id="ssm" value="' + esc(d.month) + '"></label>' +
      '<button type="button" id="ssgo">Show</button><span style="flex:1"></span><a class="l" href="/print/salary-sheet/' + esc(d.month) + '" target="_blank">Print sheet</a>' +
      (d.posted ? ' &middot; <a class="l" href="/print/salary-slip/' + d.run_id + '" target="_blank">Print all slips</a>' : '') + '</div>';
    if (d.posted) {
      h += '<p style="margin:6px 0"><span class="pay-st ok">MADE</span> Salary for <b>' + esc(d.name) + '</b> was made on ' + esc(dmy(d.date)) + ' (' + esc(d.vno) + ') by ' + esc(d.by) + '. ' +
        'Now pay each person below. ' + (can('users') ? '<a class="l" id="ssundo">Undo this month</a>' : '') + '</p>';
    } else {
      h += '<p style="margin:6px 0"><span class="pay-st no">NOT MADE YET</span> Salary for <b>' + esc(d.name) + '</b>. ' + (edit ? 'Type a bonus or deduction where needed, then press <b>Make salary for ' + esc(d.name) + '</b>. ' +
        'The advance each person took is cut from this salary in full.' : 'Only the owner / admin makes the salary.') +
        (d.last_posted ? ' Last month made: ' + esc(mname(d.last_posted)) + '.' : '') + '</p>';
    }
    h += '<div style="overflow-x:auto"><table class="pay-tb"><tr><th>Code</th><th>Name</th><th>Post</th><th class="r">Salary</th><th class="r">Bonus (+)</th><th class="r">Deduction (-)</th>' +
      '<th class="r">This month</th><th class="r">Advance cut (-)</th><th class="r">Due from before (+)</th><th class="r">Net to pay</th>' +
      (d.posted ? '<th class="r">Paid</th><th class="r">Still to pay</th>' + (payable ? '<th class="r">Pay now</th>' : '') + '<th></th>' : '<th>Note</th>') + '</tr>';
    d.rows.forEach(function (r, i) {
      h += '<tr data-i="' + i + '"><td>' + esc(r.code) + '</td><td><b>' + esc(r.name) + '</b></td><td>' + esc(r.post) + '</td><td class="r">' + f0(r.salary) + '</td>' +
        (edit ? '<td class="r"><input class="r ssb" type="number" min="0" step="any" value="' + (r.bonus || '') + '"></td><td class="r"><input class="r ssd" type="number" min="0" step="any" value="' + (r.deduction || '') + '"></td>'
          : '<td class="r">' + (r.bonus ? f0(r.bonus) : '-') + '</td><td class="r">' + (r.deduction ? f0(r.deduction) : '-') + '</td>') +
        '<td class="r ssa">' + f0(r.amount) + '</td><td class="r">' + (r.advance ? '<span class="pay-adv">' + f0(r.advance) + '</span>' : '-') + '</td><td class="r">' + (r.old_owed ? f0(r.old_owed) : '-') + '</td>' +
        '<td class="r ssn"><b>' + (r.net < 0 ? '0' : f0(r.net)) + '</b>' + (r.net < 0 ? '<br><small class="pay-adv">advance left ' + f0(-r.net) + '</small>' : '') + '</td>';
      if (d.posted) {
        h += '<td class="r">' + (r.paid ? f0(r.paid) : '-') + '</td><td class="r">' + (r.owed_now ? '<span class="pay-owe">' + f0(r.owed_now) + '</span>' : '-') + '</td>' +
          (payable ? '<td class="r">' + (r.owed_now ? '<input class="r ssp" type="number" min="0" step="any" value="' + r.owed_now + '">' : '') + '</td>' : '') +
          '<td class="noprint"><a class="l" href="/print/salary-slip/' + d.run_id + '/' + r.employee_id + '" target="_blank">Slip</a></td>';
      } else {
        h += '<td>' + (edit ? '<input class="nt ssnote" value="' + esc(r.note || '') + '" placeholder="e.g. Eid bonus">' : esc(r.note || '')) + '</td>';
      }
      h += '</tr>';
    });
    if (!d.rows.length) h += '<tr><td colspan="13" class="muted">No staff. Add them in <a class="l" onclick="go(\'staff\')">Staff (monthly salary)</a>.</td></tr>';
    h += '<tr class="tot"><td></td><td>Total</td><td></td><td class="r">' + f0(d.total_salary) + '</td><td class="r" id="sstb">' + f0(d.total_bonus) + '</td><td class="r" id="sstd">' + f0(d.total_deduction) + '</td>' +
      '<td class="r" id="ssta">' + f0(d.total_amount) + '</td><td class="r">' + f0(d.total_advance) + '</td><td class="r">' + f0(d.total_old_owed) + '</td><td class="r" id="sstn">' +
      f0(d.rows.reduce(function (s, r) { return s + Math.max(r.net, 0); }, 0)) + '</td>' + (d.posted ? '<td class="r">' + f0(d.total_paid) + '</td><td class="r">' + f0(d.total_owed_now) + '</td>' + (payable ? '<td></td>' : '') + '<td></td>' : '<td></td>') + '</tr></table></div>';
    if (edit && d.rows.length) h += '<div class="row noprint" style="margin-top:10px"><button type="button" id="sspost">Make salary for ' + esc(d.name) + '</button></div>';
    if (payable && d.rows.some(function (r) { return r.owed_now > 0; })) {
      h += '<div class="row noprint" style="margin-top:10px;align-items:flex-end"><label>Date paid<input type="date" id="sspd" value="' + esc(today()) + '"></label>' +
        '<label>Paid from<select id="sspf">' + opts(d.cash_accounts, '1100', 'code', 'name') + '</select></label>' +
        '<button type="button" id="sspay">Pay the amounts in "Pay now"</button><span class="muted">Clear a box to skip that person.</span></div>';
    }
    m.innerHTML = h + '<div id="ssmsg"></div></div>';
    $('ssgo').onclick = function () { SS.month = val('ssm') || SS.month; W.SCREENS.salsheet(); };
    if (edit) {
      var recalc = function () {
        var tb = 0, td = 0, ta = 0, tn = 0;
        D.querySelectorAll('#main tr[data-i]').forEach(function (tr) {
          var r = d.rows[+tr.dataset.i], b = n0(tr.querySelector('.ssb').value), dd = n0(tr.querySelector('.ssd').value), a = r.salary + b - dd, net = a - r.advance + r.old_owed;
          tr.querySelector('.ssa').textContent = f0(a);
          tr.querySelector('.ssn').innerHTML = '<b>' + (net < 0 ? '0' : f0(net)) + '</b>' + (net < 0 ? '<br><small class="pay-adv">advance left ' + f0(-net) + '</small>' : '');
          tb += b; td += dd; ta += a; tn += Math.max(net, 0);
        });
        $('sstb').textContent = f0(tb); $('sstd').textContent = f0(td); $('ssta').textContent = f0(ta); $('sstn').textContent = f0(tn);
      };
      D.querySelectorAll('#main .ssb, #main .ssd').forEach(function (i) { i.oninput = recalc; });
      if ($('sspost')) $('sspost').onclick = async function () {
        var rows = [];
        D.querySelectorAll('#main tr[data-i]').forEach(function (tr) { var r = d.rows[+tr.dataset.i]; rows.push({employee_id: r.employee_id, bonus: tr.querySelector('.ssb').value, deduction: tr.querySelector('.ssd').value, note: tr.querySelector('.ssnote').value}); });
        if (!confirm('Make the salary for ' + d.name + ' for ' + rows.length + ' staff (total Rs ' + $('ssta').textContent + ')?')) return;
        this.disabled = true;
        try { var r = await W.api('POST', '/api/payroll/sheet', {month: d.month, rows: rows}); await W.SCREENS.salsheet(); msg($('ssmsg'), 'Salary for ' + d.name + ' made (' + r.vno + ', Rs ' + f0(r.total) + '). Now pay each person.', true); }
        catch (e) { this.disabled = false; fail($('ssmsg'), e); }
      };
    }
    if ($('ssundo')) $('ssundo').onclick = async function () {
      if (!confirm('Undo the salary of ' + d.name + '? The salary entry is reversed. Payments already made must be deleted first.')) return;
      try { await W.api('POST', '/api/payroll/sheet/' + d.run_id + '/void', {}); await W.SCREENS.salsheet(); msg($('ssmsg'), 'Salary of ' + d.name + ' undone.', true); }
      catch (e) { fail($('ssmsg'), e); }
    };
    if ($('sspay')) $('sspay').onclick = async function () {
      var rows = [], tot = 0;
      D.querySelectorAll('#main tr[data-i]').forEach(function (tr) { var p = tr.querySelector('.ssp'); if (p && n0(p.value) > 0) { rows.push({employee_id: d.rows[+tr.dataset.i].employee_id, amount: p.value}); tot += n0(p.value); } });
      if (!rows.length) return msg($('ssmsg'), 'Type the amount to pay in "Pay now"');
      var from = $('sspf').options[$('sspf').selectedIndex].text;
      if (!confirm('Pay Rs ' + f0(tot) + ' to ' + rows.length + ' staff from ' + from + '?')) return;
      this.disabled = true;
      try { var r = await W.api('POST', '/api/payroll/pay', {run_id: d.run_id, date: val('sspd'), cash_account: val('sspf'), rows: rows}); await W.SCREENS.salsheet();
        msg($('ssmsg'), 'Paid Rs ' + f0(r.total) + ' to ' + r.paid.length + ' staff (' + r.paid.map(function (p) { return p.vno; }).join(', ') + '). Print the slips and get them signed.', true); }
      catch (e) { if (e.pending) { await W.SCREENS.salsheet(); } else this.disabled = false; fail($('ssmsg'), e); }
    };
  };

  /* ================= Advance to staff ================= */
  W.SCREENS.saladv = async function (arg) {
    css(); var m = $('main');
    var d; try { d = await staffList(false); } catch (e) { m.innerHTML = '<h2>Advance to staff</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    if (!can('post')) {             // view only: who has an advance now
      m.innerHTML = '<h2>Advance to staff</h2><div class="card"><p class="muted" style="margin-top:0">Only the owner, manager or accountant gives an advance. Advance with each staff member now:</p>' +
        '<table><tr><th>Name</th><th>Post</th><th class="r">Advance (he owes)</th></tr>' + d.staff.map(function (x) {
          return '<tr><td>' + esc(x.name) + '</td><td>' + esc(x.post) + '</td><td class="r">' + (x.advance ? f2(x.advance) : '-') + '</td></tr>'; }).join('') + '</table></div>';
      return;
    }
    var h = '<h2>Advance to staff</h2><div class="card"><p class="muted" style="margin-top:0">Money given to a staff member before his salary. It is cut in full from his next salary (Salary sheet).</p>' +
      '<div class="row"><label style="min-width:240px">Staff<select id="sae">' + opts(d.staff, arg || '', 'id', 'name', 'Choose staff') + '</select></label>' +
      '<label>Date<input type="date" id="sad" value="' + esc(today()) + '"></label><label>Amount (Rs)<input id="saa" type="number" min="0" step="any" style="width:130px"></label>' +
      '<label>Paid from<select id="saf">' + opts(d.cash_accounts, '1100', 'code', 'name') + '</select></label></div>' +
      '<div class="row"><label style="flex:1">Note<input id="san" placeholder="e.g. for his child\'s school fee"></label><button type="button" id="sasave">Give advance</button></div><div id="sainfo" class="muted"></div><div id="sam"></div></div>';
    m.innerHTML = h;
    var info = function () {
      var s = d.staff.filter(function (x) { return String(x.id) === val('sae'); })[0];
      $('sainfo').innerHTML = s ? esc(s.name) + ': salary Rs ' + f0(s.salary) + ' a month' + (s.advance ? ' &middot; <span class="pay-adv">advance already Rs ' + f2(s.advance) + '</span>' : '') +
        (s.owed ? ' &middot; <span class="pay-owe">we owe him Rs ' + f2(s.owed) + '</span>' : '') + ' &middot; <a class="l" onclick="go(\'staffst\',\'' + s.id + '\')">Statement</a>' : '';
    };
    $('sae').onchange = info; info();
    $('sasave').onclick = async function () {
      var s = d.staff.filter(function (x) { return String(x.id) === val('sae'); })[0];
      if (!s) return msg($('sam'), 'Choose the staff member');
      if (!(n0(val('saa')) > 0)) return msg($('sam'), 'Type the amount');
      if (n0(val('saa')) + s.advance > s.salary && !confirm('The advance (Rs ' + f0(n0(val('saa')) + s.advance) + ') is more than his salary (Rs ' + f0(s.salary) + '). Give it anyway?')) return;
      this.disabled = true;
      try { var r = await W.api('POST', '/api/payroll/advance', {employee_id: s.id, date: val('sad'), amount: val('saa'), cash_account: val('saf'), note: val('san')});
        await W.SCREENS.saladv(String(s.id)); msg($('sam'), 'Advance Rs ' + f2(r.amount) + ' given to ' + r.employee + ' (' + r.vno + '). His advance now: Rs ' + f2(r.advance_now) + '.', true); }
      catch (e) { this.disabled = false; fail($('sam'), e); }
    };
  };

  /* ================= Staff statement ================= */
  var ST = {from: '', to: ''};
  W.SCREENS.staffst = async function (arg) {
    css(); var m = $('main');
    var d; try { d = await staffList(true); } catch (e) { m.innerHTML = '<h2>Staff statement</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    if (!ST.from) { ST.from = today().slice(0, 4) + '-01-01'; ST.to = today(); }
    var eid = arg || ST.eid || (d.staff[0] ? String(d.staff[0].id) : ''); ST.eid = eid;
    var h = '<h2>Staff statement</h2><div class="card"><div class="row noprint" style="align-items:flex-end"><label style="min-width:240px">Staff<select id="ste">' + opts(d.staff, eid, 'id', 'name') + '</select></label>' +
      '<label>From<input type="date" id="stf" value="' + esc(ST.from) + '"></label><label>To<input type="date" id="stt" value="' + esc(ST.to) + '"></label><button type="button" id="stgo">Show</button>' +
      '<span style="flex:1"></span><a class="l" onclick="window.print()">Print</a></div><div id="stbody"></div></div>';
    m.innerHTML = h;
    var go1 = function () { ST.eid = val('ste'); ST.from = val('stf'); ST.to = val('stt'); W.SCREENS.staffst(ST.eid); };
    $('stgo').onclick = go1; $('ste').onchange = go1;
    if (!eid) { $('stbody').innerHTML = '<p class="muted">No staff yet.</p>'; return; }
    var s; try { s = await get('/api/payroll/statement?employee_id=' + eid + '&from=' + ST.from + '&to=' + ST.to); } catch (e) { msg($('stbody'), e.message); return; }
    var bt = function (b) { return b > 0 ? '<span class="pay-owe">we owe ' + f2(b) + '</span>' : b < 0 ? '<span class="pay-adv">advance ' + f2(-b) + '</span>' : '0'; };
    var t = '<p><b>' + esc(s.employee.name) + '</b> (' + esc(s.employee.code) + ') ' + esc(s.employee.post) + ' &middot; salary Rs ' + f0(s.employee.salary) + ' a month</p>' +
      '<div style="overflow-x:auto"><table><tr><th>Date</th><th>Voucher</th><th>Detail</th><th class="r">Salary (we owe)</th><th class="r">Paid / advance</th><th class="r">Balance</th></tr>' +
      '<tr><td>' + esc(dmy(s.from)) + '</td><td></td><td>Opening</td><td></td><td></td><td class="r">' + bt(s.opening) + '</td></tr>';
    s.rows.forEach(function (r) { t += '<tr><td>' + esc(dmy(r.date)) + '</td><td>' + esc(r.vno) + '</td><td>' + esc(r.text) + '</td><td class="r">' + (r.salary ? f2(r.salary) : '') + '</td><td class="r">' + (r.paid ? f2(r.paid) : '') + '</td><td class="r">' + bt(r.balance) + '</td></tr>'; });
    $('stbody').innerHTML = t + '<tr class="tot"><td></td><td></td><td>Closing</td><td></td><td></td><td class="r">' + bt(s.closing) + '</td></tr></table></div>';
  };

  /* ================= Daily wages (mazdoori) ================= */
  var WG = {rows: [], from: '', to: ''};
  async function wconf() { CONF = await get('/api/payroll/wage-conf'); return CONF; }
  function workOf(id) { return (CONF ? CONF.work : []).filter(function (w) { return String(w.id) === String(id); })[0]; }
  function labOf(name) { name = String(name || '').trim().toLowerCase(); return (CONF ? CONF.labourers : []).filter(function (l) { return l.name.toLowerCase() === name; })[0]; }
  function newRow() { var w = (CONF ? CONF.work.filter(function (x) { return x.active; }) : [])[0]; return {labourer: '', work: w ? w.id : '', qty: '', rate: w && w.rate ? w.rate : '', note: ''}; }
  function rateFor(r) {
    var w = workOf(r.work), l = labOf(r.labourer);
    if (w && w.unit === 'day' && l && l.day_rate) return l.day_rate;
    return w ? w.rate : 0;
  }
  W.SCREENS.wages = async function () {
    css(); var m = $('main');
    try { await wconf(); } catch (e) { m.innerHTML = '<h2>Daily wages (mazdoori)</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    if (!WG.rows.length) WG.rows = [newRow(), newRow(), newRow()];
    if (!WG.from) { WG.from = today(); WG.to = today(); }
    var works = CONF.work.filter(function (w) { return w.active; });
    var h = '<h2>Daily wages (mazdoori)</h2><div class="card"><p class="muted" style="margin-top:0">Labourers paid in cash the same day: by the day (dihari) or by the bag / carton. ' +
      'Type the name (a new name is added to the list by itself), choose the work, type days or bags. The rate comes from <a class="l" onclick="go(\'wagesetup\')">Labourers and work rates</a> and can be changed here.</p>' +
      '<div class="row"><label>Date<input type="date" id="wgd" value="' + esc(WG.date || today()) + '"></label><label>Paid from<select id="wgf">' + opts(CONF.cash_accounts, WG.acc || '1100', 'code', 'name') + '</select></label>' +
      '<label style="flex:1;min-width:220px">Note (optional)<input id="wgn" value="' + esc(WG.note || '') + '" placeholder="e.g. unloading AFTAB TRADERS truck"></label></div>' +
      '<datalist id="wgll">' + CONF.labourers.filter(function (l) { return l.active; }).map(function (l) { return '<option value="' + esc(l.name) + '">'; }).join('') + '</datalist>' +
      '<div style="overflow-x:auto"><table class="pay-w"><tr><th>#</th><th>Labourer</th><th>Work</th><th class="r">Days / bags</th><th class="r">Rate (Rs)</th><th class="r">Amount</th><th>Note</th><th></th></tr>';
    WG.rows.forEach(function (r, i) {
      var w = workOf(r.work), amt = n0(r.qty) * n0(r.rate);
      h += '<tr data-i="' + i + '"><td>' + (i + 1) + '</td><td class="lb"><input class="wgl" list="wgll" value="' + esc(r.labourer) + '" placeholder="Name" autocomplete="off"></td>' +
        '<td class="wk"><select class="wgw">' + opts(works, r.work, 'id', 'name') + '</select></td>' +
        '<td class="nm"><input class="r wgq" type="number" min="0" step="any" value="' + esc(r.qty) + '" placeholder="' + esc(w ? w.unit + 's' : '') + '"></td>' +
        '<td class="nm"><input class="r wgr" type="number" min="0" step="any" value="' + esc(r.rate) + '"></td><td class="am wga">' + (amt ? f2(amt) : '') + '</td>' +
        '<td><input class="wgo" value="' + esc(r.note) + '"></td><td><a class="l wgx" title="Remove">&times;</a></td></tr>';
    });
    h += '</table></div><div class="row" style="margin-top:8px;align-items:center"><button type="button" class="sec2" id="wgadd">+ Line</button><span style="flex:1"></span>' +
      '<span class="muted">Total</span> <span class="pay-tot" id="wgt">0</span><button type="button" id="wgsave">Save and pay</button></div><div id="wgm"></div></div>';
    h += '<div class="card"><div class="row noprint" style="align-items:flex-end"><h3 style="margin:0 auto 0 0">Wage entries</h3><label>From<input type="date" id="wgfr" value="' + esc(WG.from) + '"></label>' +
      '<label>To<input type="date" id="wgto" value="' + esc(WG.to) + '"></label><button type="button" class="sec2" id="wggo">Show</button></div><div id="wglist"><p class="muted">Loading...</p></div></div>';
    m.innerHTML = h;
    $('wgd').onchange = function () { WG.date = this.value; }; $('wgf').onchange = function () { WG.acc = this.value; }; $('wgn').oninput = function () { WG.note = this.value; };
    var total = function () { var t = 0; WG.rows.forEach(function (r) { t += Math.round(n0(r.qty) * n0(r.rate) * 100) / 100; }); $('wgt').textContent = 'Rs ' + f2(t); return t; };
    D.querySelectorAll('#main tr[data-i]').forEach(function (tr) {
      var i = +tr.dataset.i, r = WG.rows[i];
      var upd = function () { var a = n0(r.qty) * n0(r.rate); tr.querySelector('.wga').textContent = a ? f2(a) : ''; total(); };
      tr.querySelector('.wgl').oninput = function () { r.labourer = this.value; };
      tr.querySelector('.wgl').onchange = function () { r.labourer = this.value; var nr = rateFor(r); if (nr) { r.rate = nr; tr.querySelector('.wgr').value = nr; } upd(); };
      tr.querySelector('.wgw').onchange = function () { r.work = this.value; var w = workOf(r.work); r.rate = rateFor(r) || ''; tr.querySelector('.wgr').value = r.rate; tr.querySelector('.wgq').placeholder = w ? w.unit + 's' : ''; upd(); };
      tr.querySelector('.wgq').oninput = function () { r.qty = this.value; upd(); };
      tr.querySelector('.wgr').oninput = function () { r.rate = this.value; upd(); };
      tr.querySelector('.wgo').oninput = function () { r.note = this.value; };
      tr.querySelector('.wgo').onkeydown = function (ev) { if (ev.key === 'Enter' && i === WG.rows.length - 1) { ev.preventDefault(); WG.rows.push(newRow()); W.SCREENS.wages().then(function () { var l = D.querySelectorAll('#main .wgl'); l[l.length - 1].focus(); }); } };
      tr.querySelector('.wgx').onclick = function () { WG.rows.splice(i, 1); if (!WG.rows.length) WG.rows.push(newRow()); W.SCREENS.wages(); };
    });
    total();
    $('wgadd').onclick = function () { WG.rows.push(newRow()); W.SCREENS.wages().then(function () { var l = D.querySelectorAll('#main .wgl'); l[l.length - 1].focus(); }); };
    $('wgsave').onclick = async function () {
      var rows = WG.rows.filter(function (r) { return String(r.labourer).trim() || n0(r.qty); }).map(function (r) { return {labourer: r.labourer, work_type_id: r.work, qty: r.qty, rate: r.rate, note: r.note}; });
      if (!rows.length) return msg($('wgm'), 'Type the labourers and their work');
      var t = total(), from = $('wgf').options[$('wgf').selectedIndex].text;
      if (!confirm('Pay Rs ' + f2(t) + ' to ' + rows.length + ' labourer line(s) from ' + from + '?')) return;
      this.disabled = true;
      try { var r = await W.api('POST', '/api/payroll/wages', {date: val('wgd'), cash_account: val('wgf'), note: val('wgn'), rows: rows});
        WG.rows = []; WG.note = ''; await W.SCREENS.wages();
        msg($('wgm'), 'Saved ' + r.number + ' (' + r.vno + '): Rs ' + f2(r.total) + ' paid to ' + r.labourers + ' labourer(s).', true);
        $('wgm').insertAdjacentHTML('beforeend', '<p><a class="l" href="/print/wages/' + r.id + '" target="_blank">Print the wage sheet for signatures</a></p>'); }
      catch (e) { if (e.pending) { WG.rows = []; await W.SCREENS.wages(); } else this.disabled = false; fail($('wgm'), e); }
    };
    $('wggo').onclick = function () { WG.from = val('wgfr'); WG.to = val('wgto'); wlist(); };
    wlist();
  };
  async function wlist() {
    var el = $('wglist'); if (!el) return;
    var d; try { d = await get('/api/payroll/wages?from=' + WG.from + '&to=' + WG.to); } catch (e) { msg(el, e.message); return; }
    var h = '<div style="overflow-x:auto"><table><tr><th>Number</th><th>Date</th><th>Labourers and work</th><th>Paid from</th><th class="r">Total</th><th></th></tr>';
    d.entries.forEach(function (w) {
      h += '<tr><td>' + esc(w.number) + '</td><td>' + esc(dmy(w.date)) + '</td><td>' + w.lines.map(function (l) { return '<b>' + esc(l.labourer) + '</b> ' + esc(l.work) + ' ' + fq(l.qty) + ' ' + esc(l.unit) + ' x ' + f2(l.rate) + ' = ' + f2(l.amount); }).join('<br>') +
        (w.note ? '<br><small class="muted">' + esc(w.note) + '</small>' : '') + '</td><td>' + esc(w.paid_from) + '</td><td class="r"><b>' + f2(w.total) + '</b></td><td class="noprint" style="white-space:nowrap">' +
        '<a class="l" href="/print/wages/' + w.id + '" target="_blank">Print</a>' + (can('void') ? ' &middot; <a class="l" data-v="' + w.id + '" data-n="' + esc(w.number) + '">Delete</a>' : '') + '</td></tr>';
    });
    if (!d.entries.length) h += '<tr><td colspan="6" class="muted">No wage entry in these dates.</td></tr>';
    el.innerHTML = h + '<tr class="tot"><td></td><td></td><td>Total</td><td></td><td class="r">' + f2(d.total) + '</td><td></td></tr></table></div><div id="wglm"></div>';
    el.querySelectorAll('a[data-v]').forEach(function (a) {
      a.onclick = async function () {
        if (!confirm('Delete ' + a.getAttribute('data-n') + '? The money comes back into the cash book.')) return;
        try { await W.api('POST', '/api/payroll/wages/' + a.getAttribute('data-v') + '/void', {}); await wlist(); msg($('wglm'), 'Deleted ' + a.getAttribute('data-n'), true); }
        catch (e) { fail($('wglm'), e); }
      };
    });
  }

  /* ================= Labourers and work rates ================= */
  W.SCREENS.wagesetup = async function () {
    css(); var m = $('main');
    try { await wconf(); } catch (e) { m.innerHTML = '<h2>Labourers and work rates</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var ed = can('master');
    var h = '<h2>Labourers and work rates</h2><div class="card"><h3 style="margin-top:0">Work and its rate</h3><p class="muted" style="margin-top:0">The rate comes by itself on Daily wages (it can still be changed there). ' +
      'Each work goes to its own expense account.</p><div style="overflow-x:auto"><table class="pay-tb"><tr><th>Work</th><th>By the</th><th class="r">Rate (Rs)</th><th>Expense account</th><th>In use</th>' + (ed ? '<th></th>' : '') + '</tr>';
    CONF.work.forEach(function (w) {
      h += ed ? '<tr data-w="' + w.id + '"><td><input class="nt wwn" value="' + esc(w.name) + '" style="width:220px"></td><td><select class="wwu">' + CONF.units.map(function (u) { return '<option' + (u === w.unit ? ' selected' : '') + '>' + u + '</option>'; }).join('') + '</select></td>' +
        '<td class="r"><input class="r wwr" type="number" min="0" step="any" value="' + w.rate + '"></td><td><select class="wwa">' + opts(CONF.expense_accounts, w.account, 'code', 'name') + '</select></td>' +
        '<td><input type="checkbox" class="wwx"' + (w.active ? ' checked' : '') + '></td><td><button type="button" class="sec2 wws">Save</button></td></tr>'
        : '<tr><td>' + esc(w.name) + '</td><td>' + esc(w.unit) + '</td><td class="r">' + f2(w.rate) + '</td><td>' + esc(w.account_name) + '</td><td>' + (w.active ? 'yes' : 'no') + '</td></tr>';
    });
    if (ed) h += '<tr data-w=""><td><input class="nt wwn" placeholder="New work, e.g. Sugar bag stitching" style="width:220px"></td><td><select class="wwu">' + CONF.units.map(function (u) { return '<option>' + u + '</option>'; }).join('') + '</select></td>' +
      '<td class="r"><input class="r wwr" type="number" min="0" step="any"></td><td><select class="wwa">' + opts(CONF.expense_accounts, '5350', 'code', 'name') + '</select></td><td><input type="checkbox" class="wwx" checked></td><td><button type="button" class="wws">Add</button></td></tr>';
    h += '</table></div><div id="wwm"></div></div>';
    h += '<div class="card"><h3 style="margin-top:0">Labourers</h3><p class="muted" style="margin-top:0">A name typed on Daily wages is added here by itself. "Day wage" is his own dihari (empty = the rate of the work).</p>' +
      '<div style="overflow-x:auto"><table class="pay-tb"><tr><th>Name</th><th>Phone</th><th class="r">Day wage (Rs)</th><th>Working</th>' + (ed ? '<th></th>' : '') + '</tr>';
    CONF.labourers.forEach(function (l) {
      h += ed ? '<tr data-l="' + l.id + '"><td><input class="nt lln" value="' + esc(l.name) + '" style="width:200px"></td><td><input class="llp" value="' + esc(l.phone) + '" style="width:130px"></td>' +
        '<td class="r"><input class="r llr" type="number" min="0" step="any" value="' + (l.day_rate || '') + '"></td><td><input type="checkbox" class="llx"' + (l.active ? ' checked' : '') + '></td><td><button type="button" class="sec2 lls">Save</button></td></tr>'
        : '<tr><td>' + esc(l.name) + '</td><td>' + esc(l.phone) + '</td><td class="r">' + (l.day_rate ? f2(l.day_rate) : '-') + '</td><td>' + (l.active ? 'yes' : 'no') + '</td></tr>';
    });
    if (ed) h += '<tr data-l=""><td><input class="nt lln" placeholder="New labourer name" style="width:200px"></td><td><input class="llp" style="width:130px" placeholder="0300-1234567"></td>' +
      '<td class="r"><input class="r llr" type="number" min="0" step="any"></td><td><input type="checkbox" class="llx" checked></td><td><button type="button" class="lls">Add</button></td></tr>';
    m.innerHTML = h + '</table></div><div id="llm"></div></div>';
    D.querySelectorAll('#main .wws').forEach(function (b) {
      b.onclick = async function () {
        var tr = b.closest('tr'), body = {name: tr.querySelector('.wwn').value, unit: tr.querySelector('.wwu').value, rate: tr.querySelector('.wwr').value,
          account: tr.querySelector('.wwa').value, active: tr.querySelector('.wwx').checked ? 1 : 0};
        if (tr.dataset.w) body.id = tr.dataset.w;
        try { await W.api('POST', '/api/payroll/work', body); await W.SCREENS.wagesetup(); msg($('wwm'), 'Saved ' + body.name, true); } catch (e) { fail($('wwm'), e); }
      };
    });
    D.querySelectorAll('#main .lls').forEach(function (b) {
      b.onclick = async function () {
        var tr = b.closest('tr'), body = {name: tr.querySelector('.lln').value, phone: tr.querySelector('.llp').value, day_rate: tr.querySelector('.llr').value, active: tr.querySelector('.llx').checked ? 1 : 0};
        if (tr.dataset.l) body.id = tr.dataset.l;
        try { await W.api('POST', '/api/payroll/labourer', body); await W.SCREENS.wagesetup(); msg($('llm'), 'Saved ' + body.name.toUpperCase(), true); } catch (e) { fail($('llm'), e); }
      };
    });
  };

  /* ================= Labour report ================= */
  var WR = {from: '', to: ''};
  W.SCREENS.wagerep = async function () {
    css(); var m = $('main');
    if (!WR.from) { WR.from = today().slice(0, 8) + '01'; WR.to = today(); }
    m.innerHTML = '<h2>Labour report</h2><div class="card"><p class="muted">Loading...</p></div>';
    var d; try { d = await get('/api/payroll/wage-report?from=' + WR.from + '&to=' + WR.to); } catch (e) { m.innerHTML = '<h2>Labour report</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var units = {}; d.labourers.forEach(function (l) { Object.keys(l.qty).forEach(function (u) { units[u] = 1; }); }); units = Object.keys(units);
    var h = '<h2>Labour report</h2><div class="card"><div class="row noprint" style="align-items:flex-end"><label>From<input type="date" id="wrf" value="' + esc(d.from) + '"></label>' +
      '<label>To<input type="date" id="wrt" value="' + esc(d.to) + '"></label><button type="button" id="wrgo">Show</button><span style="flex:1"></span><a class="l" onclick="window.print()">Print</a></div>' +
      '<div class="pay-sum"><div><span>Total paid</span><b>Rs ' + f0(d.total) + '</b></div><div><span>Labourers</span><b>' + d.labourers.length + '</b></div><div><span>Days with work</span><b>' + d.days.length + '</b></div></div>' +
      '<h3>By labourer</h3><div style="overflow-x:auto"><table><tr><th>Labourer</th><th class="r">Days came</th>' + units.map(function (u) { return '<th class="r">' + esc(u) + 's</th>'; }).join('') + '<th class="r">Paid (Rs)</th></tr>';
    d.labourers.forEach(function (l) { h += '<tr><td><b>' + esc(l.name) + '</b></td><td class="r">' + l.days_worked + '</td>' + units.map(function (u) { return '<td class="r">' + (l.qty[u] ? fq(l.qty[u]) : '-') + '</td>'; }).join('') + '<td class="r">' + f2(l.amount) + '</td></tr>'; });
    if (!d.labourers.length) h += '<tr><td colspan="' + (3 + units.length) + '" class="muted">No wages in these dates.</td></tr>';
    h += '</table></div><h3>By work</h3><div style="overflow-x:auto"><table><tr><th>Work</th><th class="r">Quantity</th><th class="r">Paid (Rs)</th></tr>';
    d.work.forEach(function (w) { h += '<tr><td>' + esc(w.name) + '</td><td class="r">' + fq(w.qty) + ' ' + esc(w.unit) + 's</td><td class="r">' + f2(w.amount) + '</td></tr>'; });
    h += '</table></div><h3>By day</h3><div style="overflow-x:auto"><table><tr><th>Date</th><th class="r">Labourers</th><th class="r">Paid (Rs)</th></tr>';
    d.days.forEach(function (x) { h += '<tr><td>' + esc(dmy(x.date)) + '</td><td class="r">' + x.labourers + '</td><td class="r">' + f2(x.amount) + '</td></tr>'; });
    m.innerHTML = h + '</table></div></div>';
    $('wrgo').onclick = function () { WR.from = val('wrf'); WR.to = val('wrt'); W.SCREENS.wagerep(); };
  };
})();
