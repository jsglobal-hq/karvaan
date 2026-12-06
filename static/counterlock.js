/* Karvaan v17pv - the counter users do only their own work.
   - F4 (sale return) is closed for everyone except the admin / owner and accountant (the server refuses it too).
   - v17pv2: counter users cannot delete a bill or reprint one (F8, My bills); a bill prints once, when it is made.
   - the accountant's counter return: he chooses whose drawer the cash comes out of; the return waits for the admin's approval.
   - Counter users: the counter cash box (F6) shows only what they enter themselves (opening, cash taken out) and the closing;
     the "should be", short / over and the day's totals are not shown (the server does not send them either).
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (W.__cl17) return;
  W.__cl17 = 1;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function n0(x) { x = +String(x == null ? '' : x).replace(/,/g, ''); return isFinite(x) ? x : 0; }
  function f2(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function CL() { return (W.ME && W.ME.cl) || {}; }
  function me() { return (W.ME && W.ME.username) || ''; }
  function ls(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (x) { return null; } }
  function say(t, ok) { var e = $('p2st'); if (e) { e.textContent = t; e.className = 'msg ' + (ok ? 'k' : 'e'); } else W.alert(t); }
  function api(m, u, b) { return W.api(m, u, b, 0, 0, m === 'GET' ? 1 : 0); }

  var css = D.createElement('style');
  css.textContent = 'body.cl-blind #p2today{display:none!important}.cl-cash table td{padding:3px 6px}.cl-cash input{width:110px}' +
    '#cldr{margin:6px 0;padding:6px 10px;background:#fef2f2;border:1px solid #fecaca;border-radius:6px;font-size:14px}#cldr select{margin-left:6px;font-size:14px}';
  D.head.appendChild(css);

  /* ---------- keys: F4 closed, F6 = the simple cash box for counter users ---------- */
  W.addEventListener('keydown', function (e) {
    if (!$('p2box')) return;
    var c = CL();
    if (e.key === 'F4' && c.returns === false) {
      e.preventDefault(); e.stopImmediatePropagation();
      say('Returns are not done here. Only the Accountant does returns (with the admin\'s approval): send the customer to the accountant.', false);
    } else if (e.key === 'F8' && c.blind) {
      e.preventDefault(); e.stopImmediatePropagation();
      say('Reprint is off. If the bill is needed again, ask the admin or accountant to print it.', false);
    } else if (e.key === 'F6' && c.blind) {
      e.preventDefault(); e.stopImmediatePropagation(); toggleCash();
    } else if (e.key === 'Escape' && c.blind && $('p2cash') && $('p2cash').querySelector('.cl-cash')) {
      e.preventDefault(); e.stopImmediatePropagation(); closeCash();
    }
  }, true);

  /* ---------- the counter cash box without the books' figures ---------- */
  var DN = [5000, 1000, 500, 100, 50, 20, 10, 5, 2, 1], busy = false;
  function counter() { return ls('pos_counter_' + me()) || ''; }
  function closeCash() { var el = $('p2cash'); if (el) el.innerHTML = ''; var q = $('p2q'); if (q) q.focus(); }
  function toggleCash() { var el = $('p2cash'); if (!el) return; if (el.querySelector('.cl-cash')) { closeCash(); return; } drawCash(''); }
  function drawCash(note, ok) {
    var el = $('p2cash'); if (!el) return;
    api('GET', '/api/pos2/cash').then(function (c) {
      var pk = (c.entries || []).filter(function (x) { return x.kind === 'pickup'; });
      el.innerHTML = '<div class="p2-cash cl-cash"><div class="row" style="justify-content:space-between;align-items:center"><h3 style="margin:0">Counter cash - ' + esc(c.user) + '</h3>' +
        '<a class="l" id="clx">Close (F6 / Esc)</a></div>' +
        '<div class="p2-rule" style="margin:8px 0 0;font-size:15px">GIVING CASH DURING THE DAY = write the amount and who took it in &quot;Cash taken out now&quot;. The counter is NOT closed.<br>&quot;Close counter&quot; only at night - the LAST closing of the day.</div>' +
        '<div class="row" style="align-items:flex-start;gap:28px;margin-top:8px">' +
        '<div><b>' + (c.opened ? 'Opening cash (given)' : 'Opening cash') + '</b><table><tr><td>Ab tak</td><td class="r"><b>' + f2(c.opening) + '</b></td></tr>' +
        '<tr><td><input id="clop" inputmode="decimal" placeholder="' + (c.opened ? 'more' : '0') + '"></td><td><button type="button" id="clops" class="sec2">' + (c.opened ? 'Add' : 'Save') + '</button></td></tr></table></div>' +
        '<div><b>Cash taken out now</b><div class="row" style="margin-top:4px"><label>Amount<input id="clpk" inputmode="decimal"></label><label>Taken by<input id="clpkby" placeholder="e.g. the owner"></label>' +
        '<label>Note<input id="clpkn"></label><button type="button" id="clpks">Save</button></div>' +
        (pk.length ? '<table style="margin-top:6px">' + pk.map(function (x) { return '<tr><td>' + esc(x.time) + '</td><td>' + esc(x.taken_by) + '</td><td class="r">' + f2(x.amount) + '</td><td class="muted">' + esc(x.note) + '</td></tr>'; }).join('') + '</table>' : '') + '</div>' +
        '<div><b>Close the counter</b> <b style="color:#b45309">(only at night)</b><table style="margin-top:4px"><tr><td colspan="3"><label><b>Total cash counted</b><br><input id="cltot" inputmode="decimal" placeholder="e.g. 45200" style="width:150px;font-size:18px"></label>' +
        '<div class="muted" style="font-size:11.5px">Or count the notes - the total adds up by itself.</div></td></tr>' +
        DN.map(function (d) { return '<tr><td class="r">' + fm(d) + ' x</td><td><input class="cldn" data-d="' + d + '" inputmode="numeric" placeholder="0" style="width:70px"></td><td class="r" id="cldv' + d + '"></td></tr>'; }).join('') +
        '<tr><td><b>Counted</b></td><td colspan="2" class="r"><b id="clcnt">0</b></td></tr></table>' +
        '<button type="button" id="clcl">Close counter and print</button></div></div>' +
        '<p class="muted" style="margin:6px 0 0">The day\'s account (how much there should be) is seen by the admin / accountant.</p><div id="clcm">' +
        (note ? '<div class="msg ' + (ok ? 'k' : 'e') + '">' + note + '</div>' : '') + '</div></div>';
      $('clx').onclick = closeCash;
      var upd = function () {
        var t = 0;
        D.querySelectorAll('.cldn').forEach(function (i) { var d = +i.dataset.d, n = Math.max(Math.floor(n0(i.value)), 0); t += d * n; $('cldv' + d).textContent = n ? fm(d * n) : ''; });
        if ($('cltot').value.trim() !== '') t = n0($('cltot').value);
        $('clcnt').textContent = fm(t);
      };
      D.querySelectorAll('.cldn').forEach(function (i) { i.oninput = upd; });
      $('cltot').oninput = upd;
      $('cltot').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); save('close'); } };
      $('clops').onclick = function () { save('open'); };
      $('clop').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); save('open'); } };
      $('clpks').onclick = function () { save('pickup'); };
      $('clpk').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); save('pickup'); } };
      $('clcl').onclick = function () { save('close'); };
      var f = c.opened ? $('clpk') : $('clop'); if (f) f.focus();
    }).catch(function (er) { el.innerHTML = '<div class="msg e">' + esc(er.message) + '</div>'; });
  }
  function save(kind) {
    if (busy) return;
    var b = {kind: kind, counter: counter()}, m = $('clcm');
    var bad = function (t) { if (m) m.innerHTML = '<div class="msg e">' + esc(t) + '</div>'; };
    if (kind === 'open') { b.amount = n0($('clop').value); if (!(b.amount > 0)) return bad('Write the opening cash'); }
    if (kind === 'pickup') {
      b.amount = n0($('clpk').value); b.taken_by = $('clpkby').value.trim(); b.note = $('clpkn').value.trim();
      if (!(b.amount > 0)) return bad('Write how much cash was taken out');
      if (!b.taken_by) return bad('Who took it? Write the name');
    }
    if (kind === 'close') {
      if (!W.confirm('Is this the LAST closing of the day?\n\nTo give cash to the owner during the day, do NOT close: write it in "Cash taken out now".\n\nOK = yes, close the counter.')) return;
      var typed = $('cltot').value.trim() !== '', cnt = 0;
      if (typed) { cnt = n0($('cltot').value); if (cnt < 0) return bad('Cash cannot be minus'); b.amount = cnt; }
      else {
        b.denoms = {};
        D.querySelectorAll('.cldn').forEach(function (i) { var n = Math.max(Math.floor(n0(i.value)), 0); if (n) { b.denoms[i.dataset.d] = n; cnt += (+i.dataset.d) * n; } });
        if (!Object.keys(b.denoms).length) return bad('Count the cash and write it (total or notes)');
      }
    }
    busy = true; if (m) m.innerHTML = '<div class="msg k">Saving...</div>';
    api('POST', '/api/pos2/cash', b).then(function (r) {
      busy = false;
      if (kind === 'close' && r && r.saved_id) {
        var fr = $('p2f'); if (!fr) { fr = D.createElement('iframe'); fr.id = 'p2f'; fr.style.cssText = 'position:fixed;width:0;height:0;border:0'; D.body.appendChild(fr); }
        fr.src = '/print/pos2-close/' + r.saved_id + '?print=1';
      }
      drawCash(kind === 'open' ? 'Opening cash saved.' : kind === 'pickup' ? 'Save: Rs ' + fm(b.amount) + ' nikala (' + esc(b.taken_by) + ').' :
        'Counter closed. Rs ' + fm(cnt) + ' deposited.', true);
    }).catch(function (er) { busy = false; bad(er.message); });
  }

  /* ---------- the accountant's counter return: whose drawer, and it waits for the admin ---------- */
  var DR = null;
  function drawerList() {
    if (DR) return Promise.resolve(DR);
    return api('GET', '/api/counterlock/drawers').then(function (r) { DR = r || []; return DR; });
  }
  function drawerBox() {
    var band = D.querySelector('#p2box .p2-band.p2-return'), c = CL();
    if (!band || !c.returns || $('cldr')) return;
    var box = D.createElement('div'); box.id = 'cldr';
    box.innerHTML = '<b>From which register user\'s drawer is the cash given back?</b><select id="cldrs"><option value="">' + (c.full ? '(my own)' : '- choose -') + '</option></select>' +
      (c.full ? '' : ' <span class="muted">The return is posted only after the admin approves it.</span>');
    band.parentNode.insertBefore(box, band.nextSibling);
    drawerList().then(function (L) {
      var s = $('cldrs'); if (!s) return;
      L.forEach(function (u) { var o = D.createElement('option'); o.value = u.username; o.textContent = u.username + (u.name ? ' (' + u.name + ')' : ''); s.appendChild(o); });
      s.value = ls('cl_drawer') || '';
      s.onchange = function () { ls('cl_drawer', s.value); };
    }).catch(function () {});
  }
  var api0 = W.api;
  if (typeof api0 === 'function') {
    W.api = function (m, u, b) {
      if (m === 'POST' && /^\/api\/pos2\/return(\?|$)/.test(String(u || '')) && b && typeof b === 'object' && CL().returns) {
        var s = $('cldrs'); b.drawer = s ? s.value : (ls('cl_drawer') || '');
        if (!CL().full && !b.drawer) return Promise.reject(new Error('First choose which counter user\'s drawer the cash goes back from (the list above).'));
        return api0.apply(this, arguments).then(function (r) {
          if (r && r.pending) throw new Error('Return sent for approval (' + (r.number || '') + '). Admin approve kare to cash ' + b.drawer +
            ' will be refunded from the drawer of this user. Do not give the customer cash before it is approved.');
          return r;
        });
      }
      return api0.apply(this, arguments);
    };
  }

  /* ---------- the page: no day totals for counter users ---------- */
  function tidy() {
    var c = CL();
    D.body.classList.toggle('cl-blind', !!c.blind);
    if (c.blind) {
      var r = $('pbr'), p = r && r.querySelector('p');
      if (p && p.innerHTML.indexOf('Sales <b>') >= 0) p.innerHTML = p.innerHTML.split(' · Sales')[0];
      if (r) r.querySelectorAll('a[data-pbp], a[data-pbx], a[data-pbr]').forEach(function (a) { a.remove(); });
    }
    drawerBox();
  }
  new MutationObserver(function () { try { tidy(); } catch (x) {} }).observe(D.body, {childList: true, subtree: true});
})();
