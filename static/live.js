/* Karvaan v13b - lists stay up to date without a refresh.
   A new item, a new / changed barcode, a new vendor or customer made in one tab (or by another user) shows in the item and party
   search of every open screen within seconds: the other tabs of this browser at once, other computers within 15 seconds.
   v13i: the screen asks every second. A list or report screen that is open (stock, approvals, chalans, orders, loading, aging,
   cash book, statements, reports ...) shows a new entry made anywhere within about a second, with its filters and scroll kept.
   A form being filled, a filter being typed, an open window, or a user in the middle of working is never disturbed.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.api !== 'function' || W.__live13b) return;
  W.__live13b = 1;
  var LAST = null, BUSY = false, AGAIN = false, MISS = null, BC = null, EVERY = 1000, SLOW = 5000, FAILS = 0;
  try { BC = new BroadcastChannel('sam-erp-live'); BC.onmessage = function () { check(); }; } catch (e) { BC = null; }
  W.addEventListener('storage', function (e) { if (e && e.key === 'sam-erp-live') check(); });
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function tell() {                                           // the other tabs of this browser: look now
    try { if (BC) BC.postMessage('check'); } catch (e) {}
    try { localStorage.setItem('sam-erp-live', String(Date.now())); } catch (e) {}
  }
  function note(t) {
    var n = D.getElementById('livenote');
    if (!n) {
      n = D.createElement('div'); n.id = 'livenote';
      n.style.cssText = 'position:fixed;right:14px;bottom:14px;z-index:9999;background:#1e293b;color:#fff;padding:7px 12px;border-radius:8px;font-size:13px;box-shadow:0 4px 14px rgba(0,0,0,.2);transition:opacity .4s';
      D.body.appendChild(n);
    }
    n.textContent = t; n.style.opacity = '1';
    clearTimeout(n._t); n._t = setTimeout(function () { n.style.opacity = '0'; }, 2600);
  }

  /* the item lists every screen uses */
  function redrawItems() {
    var d = D.getElementById('itemdl'); if (d) { d.dataset.k = ''; if (typeof W.itemDL === 'function') { try { W.itemDL(); } catch (e) {} } }
    var o = D.getElementById('orditems');                     // the order screen's list (goods only)
    if (o) {
      var P = (W.ITEMS || []).filter(function (i) { return i.active && i.category === 'Goods'; });
      o.innerHTML = P.map(function (i) { return '<option value="' + esc(i.label) + '">' + esc(i.barcode || '') + '</option>'; }).join('');
      o.setAttribute('data-k', P.length + '|' + (P[0] && P[0].id));
    }
  }
  function again() {                                          // what was typed and not found a moment ago: try it once more
    var m = MISS; MISS = null;
    if (!m || Date.now() - m.t > 30000 || !m.el || !m.el.isConnected || String(m.el.value || '').trim() !== m.v) return;
    if (typeof W.findItem === 'function' && W.findItem(m.v)) {
      try {
        if (m.el.getAttribute('onkeydown')) m.el.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cancelable: true}));   // a barcode box: as if Enter was pressed
        else m.el.dispatchEvent(new Event('change', {bubbles: true}));
      } catch (e) {}
    }
  }
  function items() {
    return W.api('GET', '/api/items', 0, 0, 0, 1).then(function (d) {
      if (!Array.isArray(d)) return;
      W.ITEMS = d; redrawItems();
      try { D.dispatchEvent(new CustomEvent('erp:items')); } catch (e) {}
      note('Items list updated (new item / barcode)');
      again();
    });
  }
  function parties() {
    return W.api('GET', '/api/parties', 0, 0, 0, 1).then(function (d) {
      if (!Array.isArray(d)) return;
      W.PARTS = d;
      try { D.dispatchEvent(new CustomEvent('erp:parties')); } catch (e) {}
    });
  }
  function poll() {                                         // straight to the server: no "Loading..." flicker in the status bar every second
    return fetch('/api/live', {credentials: 'same-origin', cache: 'no-store'}).then(function (r) {
      if (!r.ok) throw new Error('live ' + r.status);
      return r.json();
    });
  }
  function check() {
    if (!W.ME) return Promise.resolve();
    if (BUSY) { AGAIN = true; return Promise.resolve(); }
    BUSY = true;
    return poll().then(function (s) {
      var old = LAST; LAST = s || {}; var p = [];
      if (old && LAST.items !== old.items && (W.ITEMS || []).length) p.push(items());
      if (old && LAST.parties !== old.parties && (W.PARTS || []).length) p.push(parties());
      if (old && (LAST.data !== old.data || LAST.items !== old.items || LAST.parties !== old.parties)) PENDING = true;
      FAILS = 0;
      return Promise.all(p);
    }).catch(function () { FAILS++; }).then(function () { BUSY = false; refresh(); if (AGAIN) { AGAIN = false; check(); } });
  }
  W.liveCheck = check;

  /* after this tab changes an item, a barcode, a company or a party: look now, and tell the other tabs */
  var CHANGES = /^\/api\/(items(\/|$)|items\/barcodes|item-company|companies|v11\/import|import\/(items|parties)|parties(\/|$)|pos2\/customer$)/;
  var _api = W.api;
  W.api = function (m, u) {
    var p = _api.apply(this, arguments);
    if (m === 'POST' && p && typeof p.then === 'function') {
      LASTPOST = Date.now();
      var mine = CHANGES.test(String(u || '').split('?')[0]);
      p.then(function () { LASTPOST = Date.now(); setTimeout(function () { if (mine) check(); tell(); }, 150); }, function () {});
    }
    return p;
  };

  /* an item typed / scanned and not found: maybe it was just made in another tab - look at once */
  if (typeof W.findItem === 'function') {
    var f0 = W.findItem;
    W.findItem = function (v) {
      var r = f0.apply(this, arguments);
      if (!r && String(v || '').trim()) { MISS = {el: D.activeElement, v: String(v).trim(), t: Date.now()}; check(); }
      return r;
    };
    for (var k in f0) { try { W.findItem[k] = f0[k]; } catch (e) {} }
  }

  /* ---------------- v13i: the open list / report screen follows new entries made anywhere ----------------
     R = open the same screen again (lists without a Show button), B = press the screen's own Show / Generate button again
     (so the filters the user chose stay), S = only when a result is already on the screen. Forms are never in this list. */
  function R() { return {r: 1}; }
  function B(id, shown) { return function () { return {b: id, shown: !!shown}; }; }
  function only(a0, f) { return function (a) { return String(a || '') === a0 ? f(a) : null; }; }
  var RULES = {
    dash: R, approvals: R, myentries: R, audit: R, chlist: R, ctlist: R, polist: R, trips: R, stock: R, ratings: R,
    posudhaar: R, millpu: R, receive: only('', R), orders: only('', R), loading: only('', R), pricepi: only('', R),
    deleted: B('dlg'), useract: B('uag'), lateentries: B('leg'), cashbook: B('cb_go'), cf_purchases: B('iv_go'), cf_sales: B('iv_go'),
    gatepass: B('gpgo'), purrep: B('rpgo'), tpana: B('tag'), aging: B('ag_go'), possum: B('psg'), poscash: B('pcg'), countrep: B('rpg'),
    oilstock: B('osgo'), tins: B('tbgo'), salsheet: B('ssgo'), staffst: B('stgo', 1), wagerep: B('wrgo'), invlist: B('rg_go'),
    sbi: B('bg2'), unpurchased: B('upg'), tsummary: only('', B('sg2')), sledger: B('il_go', 1), posbills: B('pbgo'),
    daybook: function (a) { return a === 'JV' ? {b: 'jv_go'} : a ? null : {b: 'dg', shown: true}; },
    ledger: function (a) { return a === 'head' ? {b: 'hs_go'} : {b: 'ps_go', shown: true}; }
  };
  var PENDING = false, DIRTY = false, OPENED = Date.now(), LASTACT = Date.now(), LASTPOST = 0, LASTREF = 0, REFRESHING = false;
  var IDLE = 15 * 60000;                                     // nobody touched this computer for 15 minutes: ask every 5 seconds only
  var GAP = 2500;                                            // one screen is redrawn at most every 2.5 seconds
  function act() { var was = Date.now() - LASTACT > IDLE; LASTACT = Date.now(); if (was) tick(50); }   // back at the computer: ask now, then every second
  ['keydown', 'mousedown', 'touchstart', 'wheel'].forEach(function (ev) { D.addEventListener(ev, act, true); });
  ['input', 'change'].forEach(function (ev) {                // the user typed / chose something on the screen: leave it alone
    D.addEventListener(ev, function (e) {
      var m = D.getElementById('main');
      if (REFRESHING || Date.now() - OPENED < 1200 || !m || !e.target || !m.contains(e.target)) return;   // the screen drawing itself
      DIRTY = true; act();
    }, true);
  });
  D.addEventListener('click', function (e) {                // he pressed the screen's own Show button: his filters are now on the screen
    var b = e.target && e.target.closest && e.target.closest('button'), r = rule();
    if (!REFRESHING && b && r && r.b && b.id === r.b) DIRTY = false;
    else if (!REFRESHING && b && b.classList && b.classList.contains('cf-pg')) DIRTY = true;   // he went to another page of the list: stay there
  }, true);
  if (typeof W.go === 'function') {
    var g0 = W.go;
    W.go = function () {                                     // a new screen: nothing typed on it yet (the old screen's last "change" does not count)
      DIRTY = false; OPENED = Date.now();
      var r = g0.apply(this, arguments);
      DIRTY = false; OPENED = Date.now(); return r;
    };
  }
  function cur() { var c = W.CUR || []; return [String(c[0] || ''), c[1] == null ? '' : String(c[1])]; }
  function rule() { var c = cur(), f = RULES[c[0]]; return f ? f(c[1]) : null; }
  function busy() {
    if (Date.now() - LASTACT < 2000 || Date.now() - OPENED < 1500) return true;
    if (D.querySelector('#cf-modal, #se-modal, .gs-ov, .gs-v, #se-login')) return true;
    try { var sel = W.getSelection && W.getSelection(); if (sel && String(sel).trim()) return true; } catch (e) {}
    return false;
  }
  function keepScroll(y) {                                  // after the screen is drawn again, back to where he was reading
    var m = D.getElementById('main'); if (!m || !y || typeof MutationObserver !== 'function') return;
    var t = null, ob = new MutationObserver(function () { clearTimeout(t); t = setTimeout(done, 150); });
    function done() { ob.disconnect(); if (Date.now() - LASTACT > 1500) W.scrollTo(0, y); }
    ob.observe(m, {childList: true, subtree: true}); setTimeout(function () { ob.disconnect(); }, 6000);
  }
  // v18i (Manesh, 20-11-2026: "dashboard screen to ek jgah pe rok ke rkho jab kholke betho ooper neeche load hoti rehti hai"):
  // a screen that draws itself again keeps its height while it redraws and stays at the same scroll place until all its parts
  // are back (no jump up and back down), and the dashboard draws itself again at most once a minute.
  var SLOW_SCREENS = {dash: 60000};
  function holdHeight(m, y) {
    var h = m.offsetHeight; if (!h) return;
    var t = null, ob = null, done = false;
    function stay() { if (Date.now() - LASTACT > 1500 && Math.abs((W.scrollY || 0) - y) > 2) W.scrollTo(0, y); }
    function end() { if (done) return; done = true; if (ob) ob.disconnect(); clearTimeout(t); m.style.minHeight = ''; stay(); }
    m.style.minHeight = h + 'px';
    if (typeof MutationObserver === 'function') {
      ob = new MutationObserver(function () { stay(); clearTimeout(t); t = setTimeout(end, 800); });
      ob.observe(m, {childList: true, subtree: true});
    }
    setTimeout(end, 6000);
  }
  function refresh() {
    if (!PENDING || D.hidden || !W.ME) return;
    var r = rule();
    if (!r || DIRTY) { PENDING = false; return; }            // a form, or filters he is still choosing: nothing to do
    if (Date.now() - LASTPOST < 2500) { PENDING = false; return; }   // his own save: the screen already drew itself
    if (busy() || Date.now() - LASTREF < GAP) return;          // working / just redrawn: try again on the next tick
    var m = D.getElementById('main'); if (!m) return;
    var y = W.scrollY || 0, c = cur();
    if (SLOW_SCREENS[c[0]] && Date.now() - Math.max(LASTREF, OPENED) < SLOW_SCREENS[c[0]]) return;   // v18i: comes again on a later tick
    if (r.b) {
      var b = D.getElementById(r.b);
      if (!b || b.disabled || !m.contains(b) || (r.shown && !m.querySelector('tbody tr'))) { PENDING = false; return; }
      PENDING = false; LASTREF = Date.now(); REFRESHING = true;
      try { holdHeight(m, y); keepScroll(y); b.click(); } catch (e) {}
      REFRESHING = false;
    } else {
      var f = W.SCREENS && W.SCREENS[c[0]]; if (typeof f !== 'function') { PENDING = false; return; }
      var fid = D.activeElement && D.activeElement.id && m.contains(D.activeElement) ? D.activeElement.id : '';
      PENDING = false; LASTREF = Date.now(); REFRESHING = true;
      holdHeight(m, y);
      var p; try { p = f(c[1] || undefined); } catch (e) { p = null; }
      Promise.resolve(p).catch(function () {}).then(function () {
        REFRESHING = false; DIRTY = false;
        if (Date.now() - LASTACT > 1500) { W.scrollTo(0, y); if (fid && D.getElementById(fid)) { try { D.getElementById(fid).focus({preventScroll: true}); } catch (e) {} } }
      });
      setTimeout(function () { REFRESHING = false; }, 8000);
    }
    note('Updated: new entry');
  }
  W.liveState = function () { return {pending: PENDING, dirty: DIRTY, rule: rule(), every: EVERY, idle: IDLE, last: LAST}; };
  W.liveIdle = function (ms) { IDLE = Math.max(1000, +ms || IDLE); };       // tests

  var TT = null;
  function tick(wait) {                                    // every second while the screen is in front; slower when the line is down
    clearTimeout(TT);
    TT = setTimeout(function () {
      var t0 = Date.now(), p = (!D.hidden && !BUSY) ? check() : null;
      Promise.resolve(p).catch(function () {}).then(function () {
        tick(FAILS ? Math.min(SLOW * FAILS, 30000) : Date.now() - LASTACT > IDLE ? SLOW : Math.max(250, EVERY - (Date.now() - t0)));
      });
    }, wait);
  }
  tick(EVERY);
  D.addEventListener('visibilitychange', function () { if (!D.hidden) check(); });
  W.addEventListener('focus', function () { check(); });
  W.addEventListener('online', function () { check(); });
  setTimeout(check, 1500);
})();
