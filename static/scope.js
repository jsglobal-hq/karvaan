/* Karvaan v13b - every user sees only his own work.
   The server sends the screens of the user's job(s) with /api/me (ME.scope); the menu shows only those, and no other screen opens.
   The server also answers only the requests of his job. Owner, admin, manager and accountant: the whole menu, as before.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.shell !== 'function') return;

  function S() { return (W.ME && W.ME.scope) || null; }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function arg(a) { return a == null ? '' : String(a); }
  function line(g, s, a) {                                    // his menu line for this group / screen / argument
    var sc = S(); if (!sc) return null;
    for (var i = 0; i < sc.menu.length; i++) { var m = sc.menu[i]; if (m[0] === g && m[1] === s && m[2] === arg(a)) return m; }
    return null;
  }
  function screenOk(s, a) {                                   // may he open this screen (from a link, the address bar or a button)
    var sc = S(); if (!sc || !s) return true;
    if ((sc.common || []).indexOf(s) >= 0) return true;
    var strict = (sc.strict || []).indexOf(s) >= 0;
    return sc.menu.some(function (m) { return m[1] === s && (!strict || m[2] === arg(a) || (a != null && typeof a !== 'string')); });
  }
  W.scopeAllowed = screenOk;
  W.scopeHome = function () { var sc = S(); return sc ? sc.home : null; };

  /* the menu: only his lines */
  var _shell = W.shell;
  W.shell = function () {
    var sc = S();
    if (!sc || !Array.isArray(W.MENU)) return _shell.apply(this, arguments);
    var keep = W.MENU.map(function (g) { return g.items ? g.items : null; });
    var tops = [], saved = [];
    W.MENU.forEach(function (g) {
      if (g.go) {                                             // a menu heading that is itself a screen (My work, Cash Book...)
        if (!line(g.k, g.go[0], g.go[1])) { tops.push(g); saved.push(g.p); g.p = '__none__'; }
        return;
      }
      if (!g.items) return;
      var its = g.items.filter(function (it) {
        if (it[0] === 'sec') return true;
        var m = line(g.k, it[1], it[2]);
        return !!m && (m[3] || can(it[3]));
      }).map(function (it) {
        if (it[0] === 'sec' || can(it[3])) return it;
        var c = it.slice(); c[3] = 'any';                     // his job's screen without a permission of its own: it opens to read
        if (c[1] === 'loading') c[0] = 'Delivery chalans (loaded / pending)';
        return c;
      });
      while (its.length && its[its.length - 1][0] === 'sec') its.pop();
      g.items = its.filter(function (it, i) { return it[0] !== 'sec' || (its[i + 1] && its[i + 1][0] !== 'sec'); });
    });
    try { return _shell.apply(this, arguments); }
    finally { W.MENU.forEach(function (g, i) { if (keep[i]) g.items = keep[i]; }); tops.forEach(function (g, i) { g.p = saved[i]; }); }
  };

  /* screens: only his own (also when a link or the address bar points elsewhere) */
  var _go = W.go;
  W.go = function (s, a) {
    var sc = S();
    if (sc && s && !screenOk(s, a)) { s = sc.home; a = undefined; }
    return _go.call(this, s, a);
  };

  /* the godown's stock report: quantities only (no costs or values) */
  var _stock = W.SCREENS.stock;
  if (typeof _stock === 'function') W.SCREENS.stock = async function () {
    var r = await _stock.apply(this, arguments), sc = S();
    if (sc && sc.money === false) {
      var t = D.querySelector('#main table'); if (!t) return r;
      var hs = [].map.call(t.rows[0] ? t.rows[0].cells : [], function (c) { return c.textContent.trim().toLowerCase(); });
      var drop = [];
      hs.forEach(function (h, i) { if (/^(avg cost|last purchase rate|last tp|value|)$/.test(h) || h.indexOf('last tp') === 0) drop.push(i); });
      [].forEach.call(t.rows, function (row) { for (var k = drop.length - 1; k >= 0; k--) if (row.cells[drop[k]]) row.deleteCell(drop[k]); });
      [].forEach.call(D.querySelectorAll('#main p'), function (p) { if (/stock value|inventory value|in the books/i.test(p.textContent)) p.remove(); });
    }
    return r;
  };

  if (D.getElementById('app') && S()) {                       // the screen is already open: draw the menu again and stay in his work
    var cur = W.CUR || [S().home, ''];
    try { W.shell(); W.go(cur[0], cur[1] || undefined); } catch (e) { if (W.console) console.error('[scope]', e); }
  }
})();
