/* Karvaan v12w - two-step approval: the accountant checks an entry first (first approval), then the owner approves it.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function me() { return W.ME || {}; }
  function own() { return ['owner', 'admin'].indexOf(me().role) >= 0; }
  function checker() { return can('check') && !can('approve'); }
  function fm(n) { return typeof W.fm === 'function' ? W.fm(n) : (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 2}); }
  function say(t, ok) { var m = $('apm'); if (m) m.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>'; }

  /* ---------- menu: the accountant's check list ---------- */
  if (Array.isArray(W.MENU)) {
    var sup = W.MENU.filter(function (g) { return g.k === 'sup'; })[0];
    if (sup && !sup.items.some(function (x) { return x[3] === 'check'; })) {
      var at = sup.items.findIndex(function (x) { return x[1] === 'approvals'; });
      sup.items.splice(at < 0 ? 0 : at + 1, 0, ['Check entries (first approval)', 'approvals', 'pending', 'check']);
    }
  }

  function chip(r) {
    if (r.status === 'approved') return '<span class="pill ok">Approved</span>';
    if (r.status !== 'pending') return '<span class="pill bad">' + esc(r.status) + '</span>';
    if (r.stage === 'check') return '<span class="pill" style="background:#fef3c7;color:#92400e">Waiting: check</span>';
    return '<span class="pill" style="background:var(--warnbg);color:var(--warn)">Waiting: final approval</span>';
  }
  function checkedLine(r) {
    var c = r.checked_by || '';
    if (c && c !== '-' && c !== r.by) return '<div class="muted">Checked by ' + esc(c) + ' ' + esc((r.checked_at || '').replace('T', ' ')) + (r.check_note ? ' (' + esc(r.check_note) + ')' : '') + '</div>';
    if (c === '-' && r.check_note && r.check_note.indexOf('without') >= 0) return '<div class="muted">' + esc(r.check_note) + '</div>';
    return '';
  }
  function tickable(r) {
    if (r.status !== 'pending') return false;
    if (checker()) return r.stage === 'check' && r.by !== me().username;
    if (can('approve')) return r.stage !== 'check';
    return false;
  }
  function actions(r, desk) {
    if (r.status !== 'pending') return '';
    var mine = r.by === me().username, rej = ' <button class="bad" onclick="apNO(' + r.id + ')">Reject</button>';
    if (!desk) return '<a class="l" onclick="apCancel(' + r.id + ')">Take back</a>';
    if (r.stage === 'check') {
      if (checker()) return mine ? '<a class="l" onclick="apCancel(' + r.id + ')">Take back</a>' : '<button onclick="apCheck(' + r.id + ')">Check OK</button>' + rej;
      if (can('approve')) return (own() ? '<button class="sec2" onclick="apSkip(' + r.id + ')">Approve without check</button>' : '<span class="muted">Waiting for the accountant\'s check</span>') + rej;
      return '';
    }
    if (can('approve')) return '<button onclick="apOK(' + r.id + ')">Approve</button>' + rej;
    return mine ? '<a class="l" onclick="apCancel(' + r.id + ')">Take back</a>' : '<span class="muted">Checked. Waiting for the final approval</span>';
  }

  /* the table of entries: the stage of each entry and the buttons for this user */
  W.apprTable = function (rows, desk) {
    var tk = desk && (checker() || can('approve'));
    return '<table><tr>' + (tk ? '<th><input type="checkbox" onclick="document.querySelectorAll(\'.apk\').forEach(function(x){x.checked=this.checked},this)"></th>' : '') +
      '<th>No.</th><th>Made by</th><th>When</th><th>Entry</th><th class="r">Amount</th><th>Status</th><th></th></tr>' +
      rows.map(function (r) {
        return '<tr>' + (tk ? '<td>' + (tickable(r) ? '<input type="checkbox" class="apk" value="' + r.id + '">' : '') + '</td>' : '') +
          '<td>' + esc(r.number) + '</td><td>' + esc(r.by) + '</td><td>' + esc((r.created_at || '').slice(0, 16)) + '</td><td style="max-width:520px">' + esc(r.summary) +
          (r.error ? '<div class="msg e" style="margin:4px 0">' + esc(r.error) + '</div>' : '') + checkedLine(r) +
          (r.note ? '<div class="muted">Note: ' + esc(r.note) + '</div>' : '') +
          (r.decided_by ? '<div class="muted">' + esc(r.status) + ' by ' + esc(r.decided_by) + ' ' + esc(r.decided_at || '') + '</div>' : '') +
          '</td><td class="r">' + (r.amount ? fm(r.amount) : '') + '</td><td>' + chip(r) + '</td><td style="white-space:nowrap">' + actions(r, desk) +
          ' <a class="l" onclick="apView(' + r.id + ')">Details</a></td></tr>';
      }).join('') + '</table>';
  };
  try { apprTable = W.apprTable; } catch (e) {}

  W.SCREENS.approvals = async function (st) {
    st = st || 'pending';
    var rows = await W.api('GET', '/api/approvals?status=' + (st === 'all' ? '' : st));
    var chk = checker();
    var tabs = [['pending', 'Pending'], ['approved', 'Approved'], ['rejected', 'Rejected'], ['all', 'All']];
    var nCheck = rows.filter(function (r) { return r.status === 'pending' && r.stage === 'check'; }).length;
    var nFinal = rows.filter(function (r) { return r.status === 'pending' && r.stage !== 'check'; }).length;
    var intro = chk ? 'First approval: check each entry made by the other users. If it is right press <b>Check OK</b>; it then goes to the owner for the final approval. If it is wrong press <b>Reject</b> and write why.' :
      'Entries made by the accountant, purchaser and store keeper wait here. The accountant checks them first (first approval), then you approve them. Nothing is posted to the books or the stock until you approve it. Approving posts it exactly as it was entered, under the maker\'s name.';
    var bulk = st === 'pending' && rows.length ? (chk ? '<button id="apall">Check ticked</button>' : can('approve') ? '<button id="apall">Approve ticked</button>' : '') : '';
    $('main').innerHTML = '<h2>' + (chk ? 'Check entries (first approval)' : 'Approvals') + '</h2><p class="muted">' + intro + '</p>' +
      (st === 'pending' && rows.length ? '<p><span class="pill" style="background:#fef3c7;color:#92400e">Waiting for check: ' + nCheck + '</span> <span class="pill" style="background:var(--warnbg);color:var(--warn)">Waiting for final approval: ' + nFinal + '</span></p>' : '') +
      '<div class="card"><div class="row noprint">' + tabs.map(function (t) { return '<button class="' + (t[0] === st ? '' : 'sec2') + '" onclick="go(\'approvals\',\'' + t[0] + '\')">' + t[1] + '</button>'; }).join('') + bulk +
      '</div><div id="apm"></div>' + (rows.length ? W.apprTable(rows, true) : '<p class="muted">Nothing here.</p>') + '<div id="apd"></div></div>';
    if ($('apall')) $('apall').onclick = async function () {
      var ids = [].slice.call(D.querySelectorAll('.apk:checked')).map(function (x) { return +x.value; });
      if (!ids.length) return say('Tick the entries first');
      var ok = 0, bad = [];
      for (var i = 0; i < ids.length; i++) {
        try { await W.api('POST', '/api/approvals/' + ids[i] + (chk ? '/check' : '/approve'), {}); ok++; } catch (e) { bad.push(e.message); }
      }
      await W.SCREENS.approvals('pending');
      var m = $('apm'); if (m) m.innerHTML = '<div class="msg k">' + ok + (chk ? ' checked and sent for the final approval.' : ' approved and posted.') + '</div>' +
        (bad.length ? '<div class="msg e">' + bad.map(esc).join('<br>') + '</div>' : '');
    };
  };

  W.apCheck = function (id) {
    W.api('POST', '/api/approvals/' + id + '/check', {}).then(function (r) {
      W.go('approvals', 'pending'); setTimeout(function () { say(r.number + ' checked. It now waits for the owner\'s final approval.', true); }, 600);
    }).catch(function (e) { say(e.message); });
  };
  W.apSkip = function (id) {
    if (!confirm('The accountant has not checked this entry yet. Approve and post it without the check?')) return;
    W.api('POST', '/api/approvals/' + id + '/approve', {skip_check: true}).then(function (r) {
      W.go('approvals', 'pending'); setTimeout(function () { say(r.number + ' approved (without the check) and posted.', true); }, 600);
    }).catch(function (e) { say(e.message); });
  };
})();
