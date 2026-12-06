/* Karvaan v13b - drafts (adhi entries) and Hold.
   While a bill / order / voucher is being made it is kept by itself every few seconds: on this computer at once, and on the
   server too. If the connection or the power goes, or the tab is closed, nothing typed is lost: open the same screen again and
   press "Continue". "Hold" keeps the entry aside and opens a fresh one; held entries are continued later (also from My work).
   A draft is removed by itself when its entry is saved. Nothing in a draft goes into the books or the stock.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function' || W.__draft13b) return;
  W.__draft13b = 1;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function wait(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  function newId() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 10); }
  function user() { return (W.ME && W.ME.username) || ''; }
  function nowIso() { var d = (W.pkNow ? W.pkNow() : new Date()), p = function (n) { return (n < 10 ? '0' : '') + n; }; return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + 'T' + p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds()); }
  function when(t) { t = String(t || ''); var d = t.slice(0, 10), today = nowIso().slice(0, 10); return (d === today ? 'today ' : d.slice(8, 10) + '-' + d.slice(5, 7) + ' ') + t.slice(11, 16); }
  function n0(x) { var v = parseFloat(x); return isFinite(v) ? v : 0; }
  function pname(id) { var p = (W.PARTS || []).filter(function (x) { return String(x.id) === String(id); })[0]; return p ? p.name : ''; }
  function fire(el, ev) { try { el.dispatchEvent(new Event(ev, {bubbles: true})); } catch (e) {} }

  /* ---------------- where drafts are kept: this browser (at once) and the server ---------------- */
  function lk() { return 'sam-drafts:' + user(); }
  function dk() { return 'sam-drafts-del:' + user(); }
  function lget(k) { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } }
  function lset(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } }
  function local() { var o = lget(lk()); return o && typeof o === 'object' ? o : {}; }
  function keepLocal(d) { var o = local(); o[d.did] = d; lset(lk(), o); }
  function dropLocal(did) { var o = local(); delete o[did]; lset(lk(), o); }
  var SERVER = null, SERVER_T = 0;
  async function serverList(force) {
    if (!force && SERVER && Date.now() - SERVER_T < 20000) return SERVER;
    try { SERVER = await W.api('GET', '/api/drafts', 0, 0, 0, 1); SERVER_T = Date.now(); } catch (e) { SERVER = SERVER || []; }
    return SERVER;
  }
  async function all(force) {                                   // the newest copy of every draft
    var o = local(), out = {};
    (await serverList(force)).forEach(function (d) { out[d.did] = d; });
    Object.keys(o).forEach(function (k) { var d = o[k]; if (!out[k] || String(d.t) > String(out[k].t)) out[k] = d; });
    var del = lget(dk()) || [];
    del.forEach(function (k) { delete out[k]; });
    return Object.keys(out).map(function (k) { return out[k]; }).filter(function (d) { return d && d.state; })
      .sort(function (a, b) { return String(b.t).localeCompare(String(a.t)); });
  }
  var SYNC = {};                                                // did -> the copy last sent to the server
  function send(d, beacon) {
    var body = JSON.stringify({did: d.did, s: d.s, a: d.a, label: d.label, sum: d.sum, held: d.held ? 1 : 0, state: d.state});
    if (SYNC[d.did] === body) return Promise.resolve();
    if (beacon && navigator.sendBeacon) {
      try { if (navigator.sendBeacon('/api/drafts', new Blob([body], {type: 'application/json'}))) { SYNC[d.did] = body; } } catch (e) {}
      return Promise.resolve();
    }
    return W.api('POST', '/api/drafts', JSON.parse(body), 0, 0, 1).then(function () { SYNC[d.did] = body; SERVER = null; }, function () {});
  }
  function forget(did) {
    dropLocal(did); delete SYNC[did];
    var del = lget(dk()) || []; if (del.indexOf(did) < 0) del.push(did); lset(dk(), del.slice(-200));
    return flushDeletes();
  }
  function flushDeletes() {
    var del = lget(dk()) || []; if (!del.length) return Promise.resolve();
    return W.api('POST', '/api/drafts/delete', {dids: del}, 0, 0, 1).then(function () {
      var now = lget(dk()) || []; lset(dk(), now.filter(function (k) { return del.indexOf(k) < 0; })); SERVER = null;
    }, function () {});
  }

  /* ---------------- the screens that keep drafts ---------------- */
  var SKIP = '#dl,#pxt,#jt,#pot,#olines,#rvlines,#oitm,#rvitm,.dr-bar,#dm,#vm,#om,#rvm,#pom,#v_bills';
  function fields() {                                           // the boxes on top of the form (not the item lines)
    var o = {};
    [].forEach.call(D.querySelectorAll('#main input[id], #main select[id], #main textarea[id]'), function (el) {
      if (el.closest(SKIP) || el.disabled || el.type === 'search' || el.type === 'file' || el.type === 'button' || el.type === 'submit' || el.readOnly) return;
      o[el.id] = el.type === 'checkbox' ? (el.checked ? 1 : 0) : el.value;
    });
    return o;
  }
  var NOFIRE = {dp: 1, dk: 1, dr2: 1, dpo: 1, pcdm: 1, vp: 1, pov: 1, rvp: 1, ocp: 1};
  async function putFields(f, skip) {
    var ids = Object.keys(f || {}).filter(function (k) { return !(skip && skip[k]); });
    for (var round = 0; round < 8 && ids.length; round++) {   // lists that fill a moment later (P.O.s, contracts): try again
      ids = ids.filter(function (id) {
        var el = $(id); if (!el || el.disabled) return false;
        var v = f[id];
        if (el.type === 'checkbox') { el.checked = !!+v; if (!NOFIRE[id]) fire(el, 'change'); return false; }
        if (el.tagName === 'SELECT' && v !== '' && v != null && ![].some.call(el.options, function (o) { return o.value === String(v); })) return round < 7;
        if (el.value === String(v == null ? '' : v)) return false;
        el.value = v == null ? '' : v;
        if (!NOFIRE[id]) fire(el, el.tagName === 'SELECT' ? 'change' : 'input');
        return false;
      });
      if (ids.length) await wait(400);
    }
  }
  async function party(id, v) {                                 // the vendor / customer first: it loads its own lists
    var el = $(id); if (!el || v == null || v === '' || el.value === String(v)) return;
    el.value = v; fire(el, 'change'); await wait(700);
  }
  function doctitle(t) { var c = W.DOCS && W.DOCS[t]; return t === 'PI' ? 'Purchase invoice' : t === 'PR' ? 'Purchase return' : (c ? c.t.split(' (')[0] : t); }

  var AD = {
    doc: {
      ok: function (a) { return typeof a === 'string' && (a === 'PI' || a === 'PR' || !!(W.DOCS && W.DOCS[a])); },
      get: function (a) {
        if (!$('dsb')) return null;
        var px = (a === 'PI' || a === 'PR') && W.pxDraftGet ? W.pxDraftGet() : null;
        var lines = px ? px.rows : JSON.parse(JSON.stringify(W.DL || []));
        return {f: fields(), px: px, lines: px ? null : lines};
      },
      count: function (st) { return ((st.px ? st.px.rows : st.lines) || []).filter(function (l) { return l && l.item_id; }).length; },
      label: function (a, st) {
        var n = AD.doc.count(st), p = pname((st.f || {}).dp);
        return {label: doctitle(a) + (p ? ': ' + p : ''), sum: n + ' item' + (n === 1 ? '' : 's') + ((st.f || {}).pvi ? ' · vendor inv. ' + st.f.pvi : '')};
      },
      put: async function (a, st) {
        var f = st.f || {};
        await party('dp', f.dp);
        await putFields(f, {dp: 1});
        if (st.px && W.pxDraftSet) await W.pxDraftSet(st.px);
        else if (st.lines) { W.DL = st.lines.length ? st.lines : [{}]; if (typeof W.drawL === 'function') W.drawL(); if (typeof W.drawT === 'function') W.drawT(); }
      },
      hold: 'dsb', saved: /^\/api\/(invoices|chalans|contracts|returns\/vendor)$/
    },
    voucher: {
      ok: function (a) { return a === 'receipt' || a === 'payment' || a === 'expense' || a == null || a === ''; },
      get: function () { return $('vb') && $('vd') ? {f: fields()} : null; },
      count: function (st) { return n0((st.f || {}).va) > 0 ? 1 : 0; },
      label: function (a, st) {
        var f = st.f || {}, t = {receipt: 'Receipt', payment: 'Payment', expense: 'Expense'}[a || 'receipt'] || 'Voucher';
        return {label: t + (f.vp ? ': ' + pname(f.vp) : ''), sum: 'Rs ' + (f.va || 0) + (f.vn ? ' · ' + f.vn : '')};
      },
      put: async function (a, st) { var f = st.f || {}; await party('vp', f.vp); await putFields(f, {vp: 1}); },
      hold: 'vb', saved: /^\/api\/(vouchers\/(receipt|payment|expense)|cashbook\/entry)$/
    },
    orders: {
      ok: function (a) { return a === 'new'; },
      get: function () { var o = W.ordDraftGet ? W.ordDraftGet() : null; return o ? {o: o} : null; },
      count: function (st) { return ((st.o || {}).lines || []).filter(function (l) { return l && l.item_id; }).length; },
      label: function (a, st) { var n = AD.orders.count(st), p = pname((st.o || {}).party_id); return {label: 'New order' + (p ? ': ' + p : ''), sum: n + ' item'}; },
      prep: function (a, st) { W.__orderDraft = st.o; },
      hold: 'osave', saved: /^\/api\/orders$/
    },
    receive: {
      ok: function (a) { return a === 'new' || /^po:\d+$/.test(String(a || '')); },
      get: function () { var r = W.recvDraftGet ? W.recvDraftGet() : null; return r ? {r: r, f: fields()} : null; },
      count: function (st) { return ((st.r || {}).lines || []).filter(function (l) { return l && l.item_id && (String(l.qty).trim() !== '' || String(l.dmg).trim() !== ''); }).length; },
      label: function (a, st) { var n = AD.receive.count(st), p = pname((st.r || {}).party_id); return {label: 'Goods received' + (p ? ': ' + p : ''), sum: n + ' item likhe'}; },
      prep: function (a, st) { W.__recvDraft = st.r; },
      put: async function (a, st) { await putFields(st.f || {}); },
      hold: 'rvsave', saved: /^\/api\/recv$/
    },
    po: {
      ok: function () { return true; },
      get: function () { var p = W.poDraftGet ? W.poDraftGet() : null; return p ? {p: p, f: fields()} : null; },
      count: function (st) { return ((st.p || {}).rows || []).filter(function (r) { return r && r.item_id; }).length; },
      label: function (a, st) { var n = AD.po.count(st), p = pname((st.f || {}).pov); return {label: 'Purchase order' + (p ? ': ' + p : ''), sum: n + ' item' + (n === 1 ? '' : 's')}; },
      prep: function (a, st) { W.__poDraft = st.p; },
      put: async function (a, st) { var f = st.f || {}; await putFields(f, {pov: 1}); var el = $('pov'); if (el && f.pov) { el.value = f.pov; fire(el, 'change'); } },
      hold: 'pos', saved: /^\/api\/po$/
    }
  };

  /* ---------------- the entry open now ---------------- */
  var CUR = null, LAST = '', TICK = null, PENDING = null;
  function sameScreen() { var c = W.CUR || []; return CUR && c[0] === CUR.s && String(c[1] == null ? '' : c[1]) === String(CUR.a == null ? '' : CUR.a); }
  function snapshot(held) {
    if (!CUR || CUR.done || !sameScreen() || !$('main')) return null;
    var ad = AD[CUR.s], st; try { st = ad.get(CUR.a); } catch (e) { st = null; }
    if (!st || !ad.count(st)) return null;
    var lb = ad.label(CUR.a, st);
    return {did: CUR.did, s: CUR.s, a: CUR.a == null ? '' : String(CUR.a), label: lb.label, sum: lb.sum, held: held ? 1 : 0, t: nowIso(), state: st};
  }
  function save(how) {                                          // how: '' (by itself), 'beacon' (tab closing), 'held'
    var d = snapshot(how === 'held');
    if (!d) {                                                   // everything taken off the form again: no draft left behind
      if (CUR && CUR.kept && !CUR.done && sameScreen()) { CUR.kept = false; LAST = ''; forget(CUR.did); }
      return null;
    }
    var body = JSON.stringify(d.state) + d.held;
    if (body !== LAST || how) { LAST = body; keepLocal(d); markSaved(); CUR.kept = true; }
    if (how || !CUR.sent || Date.now() - CUR.sent > 8000) { CUR.sent = Date.now(); send(d, how === 'beacon'); }
    return d;
  }
  function markSaved() {
    var b = $('drstate'); if (!b) return;
    b.textContent = 'Draft saved ' + nowIso().slice(11, 16); b.style.color = '#15803d';
  }
  var SOON = null;
  function soon() { clearTimeout(SOON); SOON = setTimeout(function () { save(''); }, 1200); }
  D.addEventListener('input', function (e) { if (CUR && e.target && e.target.closest && e.target.closest('#main')) soon(); }, true);
  D.addEventListener('change', function (e) { if (CUR && e.target && e.target.closest && e.target.closest('#main')) soon(); }, true);
  D.addEventListener('click', function (e) { if (CUR && e.target && e.target.closest && e.target.closest('#main')) soon(); }, true);
  D.addEventListener('visibilitychange', function () { if (D.hidden) save('beacon'); });
  W.addEventListener('pagehide', function () { save('beacon'); });
  W.addEventListener('online', function () { flushDeletes(); if (CUR) { CUR.sent = 0; save(''); } });

  /* saved for real: the draft is not needed any more */
  var _api = W.api;
  W.api = function (m, u) {
    var p = _api.apply(this, arguments);
    var path = String(u || '').split('?')[0];
    if (m === 'POST' && CUR && !CUR.done && AD[CUR.s] && AD[CUR.s].saved.test(path) && p && typeof p.then === 'function') {
      var c = CUR;
      p.then(function () { done(c); }, function (e) { if (e && e.pending) done(c); });
    }
    return p;
  };
  function done(c) { c.done = true; forget(c.did); LAST = ''; }

  /* ---------------- opening a screen ---------------- */
  async function opened(s, a) {
    var ad = AD[s];
    if (!ad || !ad.ok(a)) { CUR = null; return; }
    var p = PENDING; PENDING = null;
    if (p && p.s === s && String(p.a || '') === String(a == null ? '' : a)) {
      CUR = {did: p.did, s: s, a: a, done: false, sent: 0};
      try { if (ad.put) await ad.put(a, p.state); } catch (e) { if (W.console) console.error('[draft]', e); }
      bar(true);
      setTimeout(function () { save(''); }, 600);
      return;
    }
    CUR = {did: newId(), s: s, a: a, done: false, sent: 0}; LAST = '';
    bar(false);
  }
  async function bar(continued) {
    var main = $('main'); if (!main || !CUR) return;
    var c = CUR, list = (await all()).filter(function (d) { return d.s === c.s && String(d.a || '') === String(c.a == null ? '' : c.a) && d.did !== c.did; });
    if (CUR !== c || !sameScreen()) return;
    var old = main.querySelector('.dr-bar'); if (old) old.remove();
    var h = '<div class="card dr-bar" style="border-left:4px solid #f59e0b;padding:8px 12px">';
    h += '<div class="row" style="align-items:center;gap:8px;margin:0"><b style="font-size:13px">' + (continued ? 'Continuing from the draft: your last unfinished entry is back.' : 'Draft (unfinished entry)') + '</b>' +
      '<span id="drstate" class="muted" style="font-size:12px">' + (continued ? 'Draft saved' : 'Saves by itself as you type') + '</span>' +
      '<button type="button" class="sec2" id="drhold" style="margin-left:auto">Hold (finish later)</button></div>';
    if (list.length) {
      h += '<div style="margin-top:6px;font-size:13px">' + (list.length === 1 ? 'One unfinished entry is waiting:' : list.length + ' unfinished entries are waiting:') + '</div>' + list.slice(0, 8).map(function (d) {
        return '<div class="row" style="align-items:center;gap:8px;margin:4px 0;font-size:13px"><span><b>' + esc(d.label) + '</b> <span class="muted">' + esc(d.sum || '') + ' &middot; ' + when(d.t) +
          (d.held ? ' &middot; hold' : '') + '</span></span><button type="button" data-dc="' + esc(d.did) + '">Continue</button><a class="l" style="color:#b91c1c" data-dx="' + esc(d.did) + '">Delete</a></div>';
      }).join('');
    }
    h += '</div>';
    main.insertAdjacentHTML('afterbegin', h);
    wire(main.querySelector('.dr-bar'), list);
  }
  function wire(box, list) {
    if (!box) return;
    var hb = box.querySelector('#drhold');
    if (hb) hb.onclick = function () { hold(); };
    box.querySelectorAll('[data-dc]').forEach(function (b) {
      b.onclick = function () { var d = list.filter(function (x) { return x.did === b.getAttribute('data-dc'); })[0]; if (d) resume(d); };
    });
    box.querySelectorAll('[data-dx]').forEach(function (b) {
      b.onclick = function () {
        var d = list.filter(function (x) { return x.did === b.getAttribute('data-dx'); })[0]; if (!d) return;
        if (!W.confirm('Delete this unfinished entry? ' + d.label + ' (' + (d.sum || '') + ')')) return;
        forget(d.did).then(function () { var r = b.closest('.row'); if (r) r.remove(); });
      };
    });
  }
  function hold() {
    if (!CUR) return;
    var d = save('held');
    if (!d) { W.alert('Nothing is written in this entry yet (no item). There is nothing to hold.'); return; }
    var c = CUR; c.done = true;
    W.go(c.s, c.a);                                             // a fresh empty form; the held one is in the list on top
  }
  function resume(d) {
    if (CUR && !CUR.done) save('held');                          // what is on the screen now is not lost either
    PENDING = d;
    var ad = AD[d.s]; if (ad && ad.prep) ad.prep(d.a, d.state);
    W.go(d.s, d.a || undefined);
  }
  W.draftResume = function (did) { all().then(function (L) { var d = L.filter(function (x) { return x.did === did; })[0]; if (d) resume(d); }); };

  /* every screen with drafts: know when it is drawn */
  Object.keys(AD).forEach(function (s) {
    var f0 = W.SCREENS[s]; if (typeof f0 !== 'function') return;
    W.SCREENS[s] = async function (a) {
      var r = await f0.apply(this, arguments);
      try { await opened(s, a); } catch (e) { if (W.console) console.error('[draft]', e); }
      return r;
    };
  });
  var _go = W.go;                                                // leaving the screen: keep what was typed
  W.go = function () { if (CUR && !CUR.done) { save(''); } CUR = null; return _go.apply(this, arguments); };
  setInterval(function () { if (CUR && !CUR.done && !D.hidden) save(''); }, 4000);

  /* My work: all the user's drafts */
  var mw = W.SCREENS.mywork;
  if (typeof mw === 'function') W.SCREENS.mywork = async function () {
    var r = await mw.apply(this, arguments);
    try {
      var L = await all(true), main = $('main');
      if (L.length && main && !main.querySelector('.dr-all')) {
        var h = '<div class="card dr-all dr-bar" style="border-left:4px solid #f59e0b"><h3 style="margin-top:0">Adhi entries (drafts / hold)</h3>' + L.slice(0, 30).map(function (d) {
          return '<div class="row" style="align-items:center;gap:8px;margin:4px 0;font-size:13px"><span><b>' + esc(d.label) + '</b> <span class="muted">' + esc(d.sum || '') + ' &middot; ' + when(d.t) +
            (d.held ? ' &middot; hold' : '') + '</span></span><button type="button" data-dc="' + esc(d.did) + '">Continue</button><a class="l" style="color:#b91c1c" data-dx="' + esc(d.did) + '">Delete</a></div>';
        }).join('') + '</div>';
        var at = main.querySelector('h2'); if (at) at.insertAdjacentHTML('afterend', h); else main.insertAdjacentHTML('afterbegin', h);
        wire(main.querySelector('.dr-all'), L);
      }
    } catch (e) {}
    return r;
  };
  setTimeout(flushDeletes, 3000);
})();
