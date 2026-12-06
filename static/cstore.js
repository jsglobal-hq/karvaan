/* Karvaan - convenience store extras: ID check for age-restricted items, promotions at the register, loyalty points.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }
  function post(u, b) { return W.api('POST', u, b || {}); }
  function fm(n) { return typeof W.fm === 'function' ? W.fm(n) : String(n); }
  function today() { return typeof W.today === 'function' ? W.today() : new Date().toISOString().slice(0, 10); }
  function msg(el, t, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>'; }
  function head(t, sub) { return '<h2>' + esc(t) + '</h2>' + (sub ? '<p class="muted" style="margin-top:-6px">' + esc(sub) + '</p>' : ''); }
  function css() {
    if ($('cstcss')) return;
    var s = D.createElement('style'); s.id = 'cstcss';
    s.textContent = '.cs-form{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end}.cs-form label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:#475569}' +
      '.cs-ov{position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:9999;display:flex;align-items:center;justify-content:center}' +
      '.cs-id{background:#fff;border-radius:16px;padding:22px 26px;max-width:440px;width:92%;box-shadow:0 20px 50px rgba(0,0,0,.3);border-top:8px solid #dc2626}' +
      '.cs-id .t{margin:0 0 6px;font-size:24px;font-weight:900;color:#b91c1c}.cs-id .it{font-size:16px;font-weight:700;margin:6px 0}.cs-id .dob{font-size:30px;font-weight:900;margin:10px 0;color:#0f172a}' +
      '.cs-id .bt{display:flex;gap:10px;margin-top:14px}.cs-id .bt button{flex:1;font-size:17px;padding:12px}.cs-id button.ok{background:#16a34a!important;border-color:#16a34a!important;color:#fff!important}' +
      '.cs-id button.no{background:#dc2626!important;border-color:#dc2626!important;color:#fff!important}.cs-tag{display:inline-block;padding:1px 8px;border-radius:9px;font-size:12px;font-weight:700;background:#dcfce7;color:#166534}' +
      '.cs-tag.off{background:#f1f5f9;color:#64748b}.cs-pick{max-height:220px;overflow:auto;border:1px solid #e2e8f0;border-radius:8px;padding:6px;min-width:280px;background:#fff}' +
      '.cs-pick label{display:flex;flex-direction:row;align-items:center;gap:6px;font-size:13px;color:#0f172a;padding:2px 0}';
    D.head.appendChild(s);
  }

  /* ---------- register rules (age checks and promotions), kept fresh in the background ---------- */
  var RULES = {age: {}, promos: [], at: 0};
  function loadRules() {
    if (!W.ME) return;
    get('/api/cstore/rules').then(function (r) { RULES = r; RULES.at = Date.now(); }).catch(function () {});
  }
  setTimeout(loadRules, 1500);
  setInterval(function () { if (!RULES.at || Date.now() - RULES.at > 5 * 60000) loadRules(); }, 20000);

  /* the same rules as cstore.promo_discounts on the server: one promotion per line, percent off, or N for a price (mix and match in bill order) */
  W.KV_PROMO = function (lines) {
    var out = lines.map(function () { return 0; }), taken = {};
    (RULES.promos || []).forEach(function (p) {
      var idx = [];
      lines.forEach(function (l, k) { if (!taken[k] && p.items.indexOf(+l.id) >= 0) idx.push(k); });
      if (!idx.length) return;
      if (p.kind === 'pct') {
        idx.forEach(function (k) {
          var amt = Math.round(lines[k].qty * lines[k].price * 100);
          out[k] = Math.min(Math.round(amt * p.pct / 100), Math.max(amt - 1, 0)) / 100; taken[k] = 1;
        });
      } else {
        var n = +p.n, pp = Math.round(p.price * 100), units = {}, tot = 0;
        idx.forEach(function (k) { units[k] = Math.floor(+lines[k].qty + 1e-9); tot += units[k]; });
        var left = Math.floor(tot / n) * n;
        idx.forEach(function (k) {
          var take = Math.min(units[k], left); left -= take; if (take <= 0) return;
          var pc = Math.round(lines[k].price * 100), amt = Math.round(lines[k].qty * lines[k].price * 100);
          var d = Math.round(take * (pc * n - pp) / n);
          if (d > 0) { out[k] = Math.min(d, Math.max(amt - 1, 0)) / 100; taken[k] = 1; }
        });
      }
    });
    return out;
  };

  /* ID check: returns true when it takes over (the item is added only after "ID checked") */
  var OKD = {};
  W.KV_AGE = function (it, then) {
    var age = RULES.age && RULES.age[String(it.item_id)];
    if (!age || it._age_ok) return false;
    var key = String(it.item_id);
    if (OKD[key] && Date.now() - OKD[key] < 90000) { it._age_ok = true; return false; }      // same customer, same item scanned again
    css();
    var d = new Date(today() + 'T12:00:00'); d.setFullYear(d.getFullYear() - age);
    var born = d.toLocaleDateString((W.KV_I18N && W.KV_I18N.lang !== 'en') ? W.KV_I18N.lang : 'en-US', {year: 'numeric', month: 'short', day: 'numeric'});
    var ov = D.createElement('div'); ov.className = 'cs-ov';
    ov.innerHTML = '<div class="cs-id" role="dialog" aria-modal="true"><div class="t">Check ID: ' + age + '+ only</div><div class="it">' + esc(it.item) + '</div>' +
      '<div>The customer must be born on or before</div><div class="dob">' + esc(born) + '</div>' +
      '<div class="muted">Look at a photo ID. If in doubt, do not sell.</div><div class="bt"><button class="ok">ID checked, sell</button><button class="no">Refused</button></div></div>';
    D.body.appendChild(ov);
    var done = function (ok) {
      ov.parentNode && ov.parentNode.removeChild(ov);
      post('/api/cstore/agecheck', {item_id: it.item_id, result: ok ? 'ok' : 'refused'}).catch(function () {});
      if (ok) { OKD[key] = Date.now(); it._age_ok = true; then(); }
      else { var q = $('p2q'); if (q) q.focus(); }
    };
    ov.querySelector('.ok').onclick = function () { done(true); };
    ov.querySelector('.no').onclick = function () { done(false); };
    ov.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.preventDefault(); done(false); } e.stopPropagation(); });
    setTimeout(function () { ov.querySelector('.no').focus(); }, 30);
    return true;
  };

  /* ---------- menu ---------- */
  if (W.IC && !W.IC.cst) W.IC.cst = 'M20.6 13.4l-7.2 7.2a2 2 0 01-2.8 0L3 13V3h10l7.6 7.6a2 2 0 010 2.8zM7.5 7.5h.01';
  if (Array.isArray(W.MENU) && !W.MENU.some(function (g) { return g.k === 'cst'; })) {
    var at = W.MENU.findIndex(function (g) { return g.k === 'pur'; });
    W.MENU.splice(at < 0 ? W.MENU.length : at, 0, {k: 'cst', t: 'Store extras', items: [
      ['sec', 'Register'], ['Promotions', 'promos', '', 'view'], ['Age-restricted items', 'agerules', '', 'view'], ['ID check log', 'agelog', '', 'reports'],
      ['sec', 'Customers'], ['Loyalty points', 'loyalty', '', 'reports']]});
  }

  async function itemList() { try { return (await get('/api/items')).filter(function (i) { return i.active; }); } catch (e) { return []; } }

  /* ---------- promotions ---------- */
  W.SCREENS.promos = async function () {
    css(); var m = $('main'), T = 'Promotions';
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var ps, its; try { ps = await get('/api/cstore/promos'); its = await itemList(); } catch (e) { msg(m, e.message); return; }
    m.innerHTML = head(T, 'Applied at the register automatically between the dates: "2 for 5.00" (mix and match across the chosen items) or a percent off.') +
      '<div class="card">' + (ps.length ? W.table([{h: 'Promotion', k: 'name'}, {h: 'Deal', k: 'label'}, {h: 'Items', f: function (p) { return p.items.map(function (i) { return i.name; }).join(', '); }},
        {h: 'From', k: 'from'}, {h: 'To', f: function (p) { return p.to >= '2099' ? 'No end date' : p.to; }}, {h: 'Status', raw: 1, f: function (p) { return '<span class="cs-tag' + (p.live ? '' : ' off') + '">' + (p.live ? 'Running' : p.active ? 'Scheduled / ended' : 'Stopped') + '</span>'; }},
        {h: '', raw: 1, f: function (p) { return p.active && can('rates') ? '<button class="sec2" data-stop="' + p.id + '">Stop</button>' : ''; }}], ps) : '<p>No promotions yet.</p>') + '<div id="pmm"></div></div>' +
      (can('rates') ? '<div class="card"><h3>New promotion</h3><div class="cs-form"><label>Name<input id="pnm" placeholder="Candy 2 for 3"></label>' +
        '<label>Kind<select id="pkd"><option value="multi">N for a price</option><option value="pct">Percent off</option></select></label>' +
        '<label class="pmu">How many<input id="pn" value="2" inputmode="numeric" style="width:70px"></label><label class="pmu">For price<input id="ppr" inputmode="decimal" style="width:90px"></label>' +
        '<label class="ppc" style="display:none">Percent off<input id="ppt" inputmode="decimal" style="width:80px"></label>' +
        '<label>From<input id="pfr" type="date" value="' + today() + '"></label><label>To<input id="pto" type="date"></label></div>' +
        '<div class="cs-form" style="margin-top:10px"><label>Items (search)<input id="pfi" placeholder="Type to filter"><div class="cs-pick" id="pit">' +
        its.map(function (i) { return '<label data-n="' + esc((i.label || i.name).toLowerCase()) + '"><input type="checkbox" value="' + i.id + '">' + esc(i.label || i.name) + ' <span class="muted">' + fm(i.sale_price) + '</span></label>'; }).join('') +
        '</div></label></div><div style="margin-top:10px"><button id="psv">Save promotion</button></div><div id="psm"></div></div>' : '');
    m.onclick = async function (e) {
      var b = e.target.closest('button[data-stop]'); if (!b) return;
      try { await post('/api/cstore/promos/' + b.getAttribute('data-stop') + '/stop'); loadRules(); await W.SCREENS.promos(); } catch (x) { msg($('pmm'), x.message); }
    };
    if (!$('psv')) return;
    $('pkd').onchange = function () { var multi = this.value === 'multi'; [].forEach.call(D.querySelectorAll('.pmu'), function (x) { x.style.display = multi ? '' : 'none'; }); D.querySelector('.ppc').style.display = multi ? 'none' : ''; };
    $('pfi').oninput = function () { var v = this.value.toLowerCase(); [].forEach.call(D.querySelectorAll('#pit label'), function (x) { x.style.display = x.getAttribute('data-n').indexOf(v) >= 0 ? '' : 'none'; }); };
    $('psv').onclick = async function () {
      var items = [].map.call(D.querySelectorAll('#pit input:checked'), function (x) { return +x.value; });
      try {
        var r = await post('/api/cstore/promos', {name: $('pnm').value, kind: $('pkd').value, n: $('pn').value, price: $('ppr').value, pct: $('ppt').value, from: $('pfr').value, to: $('pto').value, items: items});
        loadRules(); await W.SCREENS.promos(); msg($('pmm'), 'Promotion saved.' + (r.warnings && r.warnings.length ? ' Note: ' + r.warnings.join('; ') : ''), 1);
      } catch (e) { msg($('psm'), e.message); }
    };
  };

  /* ---------- age-restricted items ---------- */
  W.SCREENS.agerules = async function () {
    css(); var m = $('main'), T = 'Age-restricted items';
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var rs, its; try { rs = await get('/api/cstore/age'); its = await itemList(); } catch (e) { msg(m, e.message); return; }
    m.innerHTML = head(T, 'Tobacco, vapes, alcohol, lottery and similar. The register asks the cashier to check ID before the item goes on the bill, and every check is logged.') +
      '<div class="card">' + (rs.length ? W.table([{h: 'Item', k: 'name'}, {h: 'Barcode', k: 'barcode'}, {h: 'Minimum age', r: 1, k: 'min_age'},
        {h: '', raw: 1, f: function (r) { return can('master') ? '<button class="sec2" data-rm="' + r.item_id + '">Remove</button>' : ''; }}], rs) : '<p>No age-restricted items yet.</p>') + '<div id="arm"></div></div>' +
      (can('master') ? '<div class="card"><div class="cs-form"><label>Item<select id="ait">' + its.map(function (i) { return '<option value="' + i.id + '">' + esc(i.label || i.name) + '</option>'; }).join('') +
        '</select></label><label>Minimum age<select id="aag"><option>21</option><option>18</option><option>19</option><option>16</option><option>25</option></select></label>' +
        '<button id="asv">Add</button></div></div>' : '');
    async function set(id, a) { try { await post('/api/cstore/age', {item_id: id, min_age: a}); loadRules(); await W.SCREENS.agerules(); msg($('arm'), 'Saved.', 1); } catch (e) { msg($('arm'), e.message); } }
    m.onclick = function (e) { var b = e.target.closest('button[data-rm]'); if (b) set(b.getAttribute('data-rm'), 0); };
    if ($('asv')) $('asv').onclick = function () { set($('ait').value, $('aag').value); };
  };

  W.SCREENS.agelog = async function () {
    css(); var m = $('main'), T = 'ID check log', f = W._agl || {from: today().slice(0, 8) + '01', to: today()};
    m.innerHTML = head(T, 'Every ID check at the register, for compliance checks.') + '<div class="card noprint"><div class="cs-form"><label>From<input id="lgf" type="date" value="' + f.from + '"></label>' +
      '<label>To<input id="lgt" type="date" value="' + f.to + '"></label><button id="lgb">Show</button></div></div><div id="lgr"><p class="muted">Loading...</p></div>';
    $('lgb').onclick = function () { W._agl = {from: $('lgf').value, to: $('lgt').value}; W.SCREENS.agelog(); };
    var d; try { d = await get('/api/cstore/agelog?from=' + f.from + '&to=' + f.to); } catch (e) { msg($('lgr'), e.message); return; }
    var cols = [{h: 'Time', k: 'at'}, {h: 'Cashier', k: 'username'}, {h: 'Item', k: 'item'}, {h: 'Age', r: 1, k: 'min_age'}, {h: 'Result', k: 'result', raw: 1,
      f: function (r) { return r.result === 'ok' ? '<span class="cs-tag">ID checked</span>' : '<span class="cs-tag off">Refused</span>'; }}];
    $('lgr').innerHTML = '<div class="card">' + (d.length ? W.table(cols, d) + (W.tools ? W.tools('id-checks.csv', cols, d) : '') : '<p>No ID checks in these dates.</p>') + '</div>';
  };

  /* ---------- loyalty ---------- */
  W.SCREENS.loyalty = async function () {
    css(); var m = $('main'), T = 'Loyalty points';
    m.innerHTML = head(T) + '<div class="card"><p class="muted">Loading...</p></div>';
    var d; try { d = await get('/api/cstore/loyalty'); } catch (e) { msg(m, e.message); return; }
    var c = d.conf, rows = d.rows.filter(function (r) { return r.earned || r.redeemed; });
    m.innerHTML = head(T, 'Customers with an account earn points on what they buy. Redeeming gives them credit on their account.') +
      (can('rates') ? '<div class="card"><div class="cs-form"><label><span><input type="checkbox" id="lon"' + (c.on ? ' checked' : '') + '> Loyalty points on</span></label>' +
        '<label>Points per 1.00 spent<input id="lrt" value="' + c.rate + '" inputmode="decimal" style="width:80px"></label><label>Value of 1 point<input id="lvl" value="' + c.value + '" inputmode="decimal" style="width:80px"></label>' +
        '<label>Least points to redeem<input id="lmn" value="' + c.min_redeem + '" inputmode="numeric" style="width:90px"></label><label>Count sales from<input id="lst" type="date" value="' + (c.start > '2000-01-01' ? c.start : today().slice(0, 4) + '-01-01') + '"></label>' +
        '<button id="lsv">Save</button></div><div id="lsm"></div></div>' : '') +
      '<div class="card">' + (rows.length ? W.table([{h: 'Customer', k: 'name'}, {h: 'Phone', k: 'phone'}, {h: 'Spent', r: 1, f: function (r) { return fm(r.spent); }},
        {h: 'Earned', r: 1, k: 'earned'}, {h: 'Redeemed', r: 1, k: 'redeemed'}, {h: 'Balance', r: 1, k: 'balance'}, {h: 'Worth', r: 1, f: function (r) { return fm(r.worth); }},
        {h: '', raw: 1, f: function (r) { return c.on && can('post') && r.balance >= c.min_redeem ? '<button class="sec2" data-red="' + r.party_id + '" data-b="' + r.balance + '">Redeem</button>' : ''; }}], rows) :
        '<p>No points yet. Points come from sales to customer accounts' + (c.on ? '' : ' once loyalty is on') + '.</p>') + '<div id="lrm"></div></div>';
    if ($('lsv')) $('lsv').onclick = async function () {
      try { await post('/api/cstore/loyalty', {on: $('lon').checked ? 1 : 0, rate: $('lrt').value, value: $('lvl').value, min_redeem: $('lmn').value, start: $('lst').value}); await W.SCREENS.loyalty(); msg($('lsm'), 'Saved.', 1); }
      catch (e) { msg($('lsm'), e.message); }
    };
    m.onclick = function (e) {
      var b = e.target.closest('button[data-red]'); if (!b) return;
      var cell = b.parentNode, bal = +b.getAttribute('data-b');
      cell.innerHTML = '<input class="lrp" value="' + bal + '" style="width:80px" inputmode="numeric"> <button class="lrg">Redeem points</button>';
      cell.querySelector('.lrg').onclick = async function () {
        try { var r = await post('/api/cstore/loyalty/redeem', {party_id: b.getAttribute('data-red'), points: cell.querySelector('.lrp').value}); await W.SCREENS.loyalty(); msg($('lrm'), r.points + ' points = ' + fm(r.amount) + ' credited (entry ' + r.entry + ').', 1); }
        catch (x) { msg($('lrm'), x.message); }
      };
    };
  };
})();
