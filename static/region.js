/* Karvaan: Settings > Region - currency, date format, time zone, default language, business type (which menus), Urdu bills and trade menus.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  var CURRENCIES = ['$', '€', '£', 'Rs', '₹', 'AED', 'SAR', '৳', '₺', 'Rp', 'KSh', '₦', 'R', '¥', 'RM', '₱'];
  var ZONES = ['UTC', 'Asia/Karachi', 'Asia/Kolkata', 'Asia/Dhaka', 'Asia/Dubai', 'Asia/Riyadh', 'Asia/Jakarta', 'Asia/Manila',
    'Europe/Istanbul', 'Europe/London', 'Europe/Paris', 'Africa/Nairobi', 'Africa/Lagos', 'Africa/Cairo', 'America/New_York',
    'America/Chicago', 'America/Los_Angeles', 'America/Mexico_City', 'America/Sao_Paulo', 'Australia/Sydney'];
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function get(u) { return fetch(u, {credentials: 'same-origin'}).then(function (r) { return r.json(); }); }
  var MODS = [['fuel', 'Gas station (fuel, pumps, shifts, wet stock)'], ['dist', 'Distribution (routes, route sheets, van sales)'],
    ['stores', 'Multi-store / franchise (store reports, royalty fees)'], ['cst', 'Convenience store (promotions, ID checks, loyalty)']];
  function on(me, k) { return (',' + String(me.modules == null ? 'fuel,dist,stores,cst' : me.modules) + ',').indexOf(',' + k + ',') >= 0; }

  function card(L, me) {
    var names = {};
    ((W.KV_I18N && W.KV_I18N.languages) || []).forEach(function (l) { names[l.code] = l.name; });
    var langs = (L.languages || ['en']).map(function (c) { return '<option value="' + c + '"' + (c === L.lang ? ' selected' : '') + '>' + esc(names[c] || c) + '</option>'; }).join('');
    var fmts = ['DD-MM-YYYY', 'DD/MM/YYYY', 'MM/DD/YYYY', 'YYYY-MM-DD'].map(function (f) { return '<option' + (f === L.date_format ? ' selected' : '') + '>' + f + '</option>'; }).join('');
    return '<div class="card" id="rgcard"><style>#rgcard label.chk{display:inline-flex;flex-direction:row;align-items:center;gap:6px;margin:4px 16px 4px 0;font-size:13.5px}' +
      '#rgcard label.chk input{width:auto;margin:0}</style><h3>Region</h3>' +
      '<p class="muted">How money and dates look on every screen and printed paper. Each user can still pick a language in the top bar.</p>' +
      '<div class="row">' +
      '<label>Currency<input id="rgcur" list="rgcurl" maxlength="6" style="width:90px" value="' + esc(L.currency) + '"></label>' +
      '<datalist id="rgcurl">' + CURRENCIES.map(function (c) { return '<option value="' + esc(c) + '">'; }).join('') + '</datalist>' +
      '<label>Date format<select id="rgdf">' + fmts + '</select></label>' +
      '<label>Time zone<input id="rgtz" list="rgtzl" placeholder="computer time zone" value="' + esc(L.timezone) + '"></label>' +
      '<datalist id="rgtzl">' + ZONES.map(function (z) { return '<option value="' + z + '">'; }).join('') + '</datalist>' +
      '<label>Default language<select id="rglang">' + langs + '</select></label>' +
      '<label>Business words<select id="rgvoc"><option value="international"' + (L.vocabulary !== 'south_asia' ? ' selected' : '') + '>International (warehouse, delivery note, check)</option>' +
      '<option value="south_asia"' + (L.vocabulary === 'south_asia' ? ' selected' : '') + '>South Asia (godown, chalan, cheque)</option></select></label>' +
      '</div><p style="margin:10px 0 4px"><b>Business type</b> <span class="muted">(menus to show; turn off what you do not use)</span></p><div class="row">' +
      MODS.map(function (x) { return '<label class="chk"><input type="checkbox" class="rgmod" value="' + x[0] + '"' + (on(me, x[0]) ? ' checked' : '') + '> ' + esc(x[1]) + '</label>'; }).join('') +
      '</div><div class="row">' +
      '<label class="chk"><input type="checkbox" id="rgtrade"' + (me.trade_menus === '1' ? ' checked' : '') + '> Flour trade menus (mill trips, bardana)</label>' +
      '<label class="chk"><input type="checkbox" id="rgurdu"' + (me.bill_urdu === '1' ? ' checked' : '') + '> Customer bills in Roman Urdu + Urdu</label>' +
      '<button id="rgsave">Save</button></div>' +
      '<p class="muted" style="font-size:12px">A new time zone is used after the ERP is started again (Linux / Mac). Old entries keep their dates.</p>' +
      '<div id="rgmsg"></div></div>';
  }

  function hook() {
    var S = W.SCREENS;
    if (!S || typeof S.settings !== 'function' || S.settings.__rg) return false;
    var prev = S.settings;
    S.settings = async function () {
      var r = await prev.apply(this, arguments);
      try {
        var L = await get('/api/locale'), me = await get('/api/region');
        var m = D.getElementById('main');
        if (m && !D.getElementById('rgcard')) m.insertAdjacentHTML('afterbegin', card(L, me));
        D.getElementById('rgsave').onclick = function () {
          var body = {currency: D.getElementById('rgcur').value.trim() || 'Rs', date_format: D.getElementById('rgdf').value,
            timezone: D.getElementById('rgtz').value.trim(), default_lang: D.getElementById('rglang').value, vocabulary: D.getElementById('rgvoc').value,
            trade_menus: D.getElementById('rgtrade').checked ? '1' : '0', bill_urdu: D.getElementById('rgurdu').checked ? '1' : '0',
            modules: [].map.call(D.querySelectorAll('.rgmod:checked'), function (x) { return x.value; }).join(',') || 'none'};
          fetch('/api/settings', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})
            .then(function (x) { return x.json().then(function (j) { if (!x.ok) throw new Error(j.error || 'Not saved'); }); })
            .then(function () { D.getElementById('rgmsg').innerHTML = '<div class="msg k">Saved. Loading again...</div>'; setTimeout(function () { location.reload(); }, 700); })
            .catch(function (e) { D.getElementById('rgmsg').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; });
        };
      } catch (e) {}
      return r;
    };
    S.settings.__rg = 1;
    return true;
  }

  /* Flour trade menus (mill direct trips, bardana, full rates, mill pickups, loose oil) only when Settings > Region turns them on */
  var TRADE = null, REG = {};
  function trade() {
    if (TRADE === null) {
      TRADE = false;
      try { var x = new XMLHttpRequest(); x.open('GET', '/api/region', false); x.send(); if (x.status === 200) { REG = JSON.parse(x.responseText); TRADE = REG.trade_menus === '1'; } } catch (e) {}
    }
    return TRADE;
  }
  var GO = {trip: 1, trips: 1, fullrates: 1, millpu: 1};
  var LABEL = /bardana|mill pickup|full rate|mill direct|tins? \/ gallons?|oil stock|oil setup/i;
  function prune() {
    var M = W.MENU;
    if (!Array.isArray(M)) return;
    var tr = trade();
    for (var k = M.length - 1; k >= 0; k--) if (MODS.some(function (x) { return x[0] === M[k].k; }) && !on(REG, M[k].k)) M.splice(k, 1);    // business type
    if (tr) return;
    for (var i = M.length - 1; i >= 0; i--) {
      var g = M[i];
      if (g.k === 'trip' || LABEL.test(g.t || '')) { M.splice(i, 1); continue; }
      if (!Array.isArray(g.items)) continue;
      g.items = g.items.filter(function (it) {
        if (it[0] === 'sec') return !LABEL.test(it[1] || '');
        return !(GO[it[1]] || it[2] === 'PB' || it[2] === 'Bardana' || LABEL.test(it[0] || ''));
      });
      g.items = g.items.filter(function (it, j, a) { return it[0] !== 'sec' || (a[j + 1] && a[j + 1][0] !== 'sec'); });
    }
  }
  function wrapShell() {
    var sh = W.shell;
    if (typeof sh !== 'function' || sh.__rg) return;
    var f = function () { try { prune(); } catch (e) {} return sh.apply(this, arguments); };
    f.__rg = 1;
    W.shell = f;
  }
  wrapShell();
  W.KV_TRADE = trade;
  var n = 0, t = setInterval(function () { if (hook() || ++n > 80) clearInterval(t); }, 250);
})();
