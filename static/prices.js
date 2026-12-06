/* Karvaan v13b - Update Product Price.
   Saving a purchase invoice does not change the sale prices. After "Save" this page opens with the items of the bill: new cost
   (net TP), last TP, M.R.P., today's retail and wholesale price. Make the new prices from the cost (TP + margin %), from the
   M.R.P., from the sale price written on the bill, or type them; "Update prices" saves only the ticked rows.
   The same page: Purchase > Update product price, and the "Price" button on each bill in the purchase list.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function' || W.__prices13b) return;
  W.__prices13b = 1;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function n0(x) { x = parseFloat(x); return isFinite(x) ? x : 0; }
  function f2(x) { return (Math.round(n0(x) * 100) / 100).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function fq(x) { return (Math.round(n0(x) * 1000) / 1000).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function lget(k, d) { try { var v = localStorage.getItem('pp-' + k); return v == null ? d : v; } catch (e) { return d; } }
  function lset(k, v) { try { localStorage.setItem('pp-' + k, v); } catch (e) {} }

  var css = D.createElement('style');
  css.textContent = '.pp-t td,.pp-t th{white-space:nowrap}.pp-t input.pp-n{width:96px!important;min-width:0!important;text-align:right}.pp-t .mut{color:#64748b;font-size:11.5px;display:block}' +
    '.pp-t .up{color:#b91c1c}.pp-t .dn{color:#15803d}.pp-t tr.off td{opacity:.45}.pp-t .bad{color:#b91c1c;font-size:11.5px;display:block}' +
    '.pp-tools{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:flex-end;margin:6px 0 10px}.pp-tools label{font-size:12.5px}.pp-tools input{width:64px}' +
    '.pp-head{border:2px solid #16a34a;background:#f0fdf4;border-radius:12px;padding:10px 14px;margin:0 0 12px}.pp-head.p{border-color:#d97706;background:#fffbeb}' +
    '.pp-head b.t{font-size:17px}.pp-w{overflow-x:auto}';
  D.head.appendChild(css);

  /* menu: Purchase > Update product price */
  if (Array.isArray(W.MENU)) {
    var g = W.MENU.filter(function (x) { return x.k === 'pur'; })[0];
    if (g && !g.items.some(function (x) { return x[1] === 'pricepi'; })) {
      var at = g.items.findIndex(function (x) { return x[1] === 'cf_purchases'; });
      g.items.splice(at < 0 ? g.items.length : at + 1, 0, ['Update product price (sale price)', 'pricepi', '', 'purchase']);
    }
  }

  /* after saving a purchase invoice: this page instead of the empty bill (called by the saved box) */
  var AFTER = null;
  W.priceAfterSave = function (L) {
    if (!can('purchase')) return false;
    var rows = W.__pxLastRows; W.__pxLastRows = null;
    AFTER = {saved: L, rows: rows};
    if (L && L.id && !L.pending) W.go('pricepi', String(L.id));
    else if (rows && rows.lines && rows.lines.length) W.go('pricepi', 'bill');
    else return false;
    return true;
  };

  var S = null;                                               // the page: {src, rows, saved}
  W.SCREENS.pricepi = async function (arg) {
    var m = $('main'); arg = String(arg || '');
    var aft = AFTER; AFTER = null;
    if (!arg) return list();
    m.innerHTML = '<h2>Update Product Price</h2><div class="card"><p class="muted">Intezar karein...</p></div>';
    var src, lines;
    try {
      if (/^\d+$/.test(arg)) {
        var b = await W.api('GET', '/api/prices/bill/' + arg);
        src = {id: b.id, number: b.number, party: b.party, date: b.date, status: b.status};
        lines = b.lines;
      } else {
        var r = aft && aft.rows; if (!r || !r.lines.length) return list();
        var now = await W.api('GET', '/api/prices/items?ids=' + r.lines.map(function (l) { return l.item_id; }).join(','));
        var by = {}; now.forEach(function (x) { by[x.item_id] = x; });
        src = {id: null, number: aft.saved && aft.saved.pnum || '', party: r.party, date: r.date, pending: true};
        lines = r.lines.map(function (l) { return Object.assign({}, by[l.item_id] || {}, l); });
      }
    } catch (e) { if (!e.stale) m.innerHTML = '<h2>Update Product Price</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    S = {src: src, saved: aft ? aft.saved : null, rows: lines.map(function (l) {
      var lt = n0(l.bill_last_tp) || n0(l.last_tp);
      return {l: l, lt: lt, on: !l.by_full, r: l.retail ? String(l.retail) : '', w: l.wholesale ? String(l.wholesale) : ''};
    })};
    S.rows.forEach(function (x) { if (n0(x.l.bill_sale) && n0(x.l.bill_sale) !== n0(x.l.retail)) x.r = String(x.l.bill_sale); });   // the sale price written on the bill
    draw();
  };

  function head() {
    var sv = S.saved, s = S.src, h = '';
    var said = sv ? ((sv.said || []).length ? sv.said : (sv.extra || []).concat(sv.warnings || [])) : [];   // what the bill screen said (fare, tins, expiry...)
    var sd = said.length ? '<div class="muted" style="color:#334155;margin-top:4px">' + said.map(esc).join('<br>') + '</div>' : '';
    if (sv && !sv.pending) h = '<div class="pp-head" id="svbox"><b class="t">&#10004; Saved ' + esc(sv.number) + '</b> &middot; ' + esc(sv.party || s.party || '') + (sv.total != null ? ' &middot; <b>Rs ' + f2(sv.total) + '</b>' : '') +
      ' &middot; <a class="l" href="/print/invoice/' + sv.id + '?print=1" target="_blank">Print</a> &middot; <a class="l" href="/print/invoice/' + sv.id + '" target="_blank">View</a>' + sd + '</div>';
    else if (sv && sv.pending) h = '<div class="pp-head p" id="svbox"><b class="t">&#9203; Sent for approval' + (sv.pnum ? ' as ' + esc(sv.pnum) : '') + '</b> &middot; ' + esc(s.party || '') + sd +
      '<div class="muted">The bill goes into the books when it is approved. Prices you update here also go for approval' + (can('approve') ? '' : ' (the owner approves them)') + '.</div></div>';
    return h + '<div class="card"><div><b>' + (s.number ? 'Purchase bill ' + esc(s.number) : 'Purchase bill') + '</b> &middot; ' + esc(s.party || '') + (s.date ? ' &middot; ' + esc(dmy(s.date)) : '') +
      (s.status === 'void' ? ' <span class="pill bad">deleted</span>' : '') + '</div>' +
      '<p class="muted" style="margin:4px 0 0">Saving a purchase bill does not change any sale price. Set the new prices here and press <b>Update prices</b>. Only the ticked rows change.</p></div>';
  }
  function draw() {
    var m = $('main'), mr = lget('mr', '10'), mw = lget('mw', '5'), md = lget('md', '0'), rd = lget('rd', '1');
    var h = '<h2>Update Product Price</h2>' + head() + '<div class="card"><div class="pp-tools">' +
      '<label>Retail = Net TP +<br><input id="ppmr" type="number" step="any" value="' + esc(mr) + '"> %</label><button type="button" class="sec2" id="ppgr">Make retail</button>' +
      '<label>Wholesale = Net TP +<br><input id="ppmw" type="number" step="any" value="' + esc(mw) + '"> %</label><button type="button" class="sec2" id="ppgw">Make wholesale</button>' +
      '<label>Retail = M.R.P. less<br><input id="ppmd" type="number" step="any" value="' + esc(md) + '"> %</label><button type="button" class="sec2" id="ppgm">From M.R.P.</button>' +
      '<label>Round to<br><select id="pprd"><option value="0.01">paisa</option><option value="1">Rs 1</option><option value="5">Rs 5</option><option value="10">Rs 10</option></select></label>' +
      '<button type="button" class="sec2" id="ppgb">Sale price written on the bill</button></div>' +
      '<div class="pp-w"><table class="pp-t"><tr><th><input type="checkbox" id="ppall" checked title="All"></th><th>Item</th><th class="r">Qty</th><th class="r">Net TP<span class="mut">new cost</span></th>' +
      '<th class="r">Last TP</th><th class="r">M.R.P.</th><th class="r">Retail now</th><th class="r">New retail</th><th class="r">GP</th><th class="r">Wholesale now</th><th class="r">New wholesale</th><th class="r">GP</th></tr>' +
      S.rows.map(function (x, i) {
        var l = x.l, mrp = n0(l.bill_mrp) || n0(l.mrp), d = x.lt ? n0(l.ntp) - x.lt : 0;
        return '<tr id="ppr' + i + '" class="' + (x.on ? '' : 'off') + '"><td><input type="checkbox" data-on="' + i + '"' + (x.on ? ' checked' : '') + (l.by_full ? ' disabled' : '') + '></td>' +
          '<td>' + esc(l.item || '') + (l.by_full ? '<span class="mut">Priced from the full rate and the daily cut (change the cut)</span>' : '') + '</td><td class="r">' + fq(l.qty) + '</td>' +
          '<td class="r"><b>' + f2(l.ntp) + '</b>' + (x.lt && Math.abs(d) >= 0.005 ? '<span class="mut ' + (d > 0 ? 'up' : 'dn') + '">' + (d > 0 ? '&#9650; ' : '&#9660; ') + f2(Math.abs(d)) + '</span>' : '') + '</td>' +
          '<td class="r">' + (x.lt ? f2(x.lt) + '<span class="mut">' + esc(dmy(l.bill_last_date || l.last_date)) + '</span>' : '-') + '</td><td class="r">' + (mrp ? f2(mrp) : '-') + '</td>' +
          '<td class="r">' + (n0(l.retail) ? f2(l.retail) : '-') + '</td><td class="r"><input class="pp-n" id="ppn' + i + '" type="number" min="0" step="any" value="' + esc(x.r) + '"' + (l.by_full ? ' disabled' : '') + '></td><td class="r" id="ppg' + i + '"></td>' +
          '<td class="r">' + (n0(l.wholesale) ? f2(l.wholesale) : '-') + '</td><td class="r"><input class="pp-n" id="ppw' + i + '" type="number" min="0" step="any" value="' + esc(x.w) + '"' + (l.by_full ? ' disabled' : '') + '></td><td class="r" id="ppx' + i + '"></td></tr>';
      }).join('') + '</table></div>' +
      '<div class="row" style="margin-top:10px"><button type="button" id="ppsave">Update prices</button>' +
      (S.saved ? '<button type="button" class="sec2" id="ppnext">Price nahi badalni - agla purchase bill</button>' : '<button type="button" class="sec2" id="ppback">Wapas (purchase list)</button>') +
      '</div><div id="ppm"></div></div>';
    m.innerHTML = h;
    $('pprd').value = rd;
    S.rows.forEach(function (x, i) {
      $('ppn' + i).oninput = function () { x.r = this.value; gp(i); };
      $('ppw' + i).oninput = function () { x.w = this.value; gp(i); };
      gp(i);
    });
    m.querySelectorAll('[data-on]').forEach(function (c) { c.onchange = function () { var x = S.rows[+c.getAttribute('data-on')]; x.on = c.checked; $('ppr' + c.getAttribute('data-on')).className = x.on ? '' : 'off'; }; });
    $('ppall').onchange = function () { var on = this.checked; S.rows.forEach(function (x, i) { if (x.l.by_full) return; x.on = on; var c = m.querySelector('[data-on="' + i + '"]'); if (c) c.checked = on; $('ppr' + i).className = on ? '' : 'off'; }); };
    ['ppmr', 'ppmw', 'ppmd'].forEach(function (id) { $(id).onchange = function () { lset(id.slice(2), this.value); }; });
    $('pprd').onchange = function () { lset('rd', this.value); };
    $('ppgr').onclick = function () { make('r', function (x) { return n0(x.l.ntp) * (1 + n0($('ppmr').value) / 100); }); };
    $('ppgw').onclick = function () { make('w', function (x) { return n0(x.l.ntp) * (1 + n0($('ppmw').value) / 100); }); };
    $('ppgm').onclick = function () { make('r', function (x) { var mrp = n0(x.l.bill_mrp) || n0(x.l.mrp); return mrp ? mrp * (1 - n0($('ppmd').value) / 100) : null; }); };
    $('ppgb').onclick = function () { make('r', function (x) { return n0(x.l.bill_sale) || null; }, true); };
    $('ppsave').onclick = save;
    if ($('ppnext')) $('ppnext').onclick = function () { W.go('doc', 'PI'); };
    if ($('ppback')) $('ppback').onclick = function () { W.go('cf_purchases'); };
  }
  function round(v, exact) {
    if (exact) return Math.round(v * 100) / 100;
    var s = n0($('pprd').value) || 1;
    return s < 1 ? Math.round(v * 100) / 100 : Math.ceil(v / s - 1e-9) * s;          // up to the next Rs 1 / 5 / 10
  }
  function make(k, f, exact) {
    var n = 0;
    S.rows.forEach(function (x, i) {
      if (!x.on || x.l.by_full) return;
      var v = f(x); if (v == null || !(v > 0)) return;
      v = round(v, exact); x[k] = String(v); var e = $((k === 'r' ? 'ppn' : 'ppw') + i); if (e) e.value = x[k]; gp(i); n++;
    });
    if (!n) msg('Nothing to fill (no M.R.P. / no sale price on the bill for the ticked items).');
    else msg('');
  }
  function gp(i) {
    var x = S.rows[i], t = n0(x.l.ntp);
    [['ppg', x.r], ['ppx', x.w]].forEach(function (p) {
      var e = $(p[0] + i); if (!e) return;
      var v = n0(p[1]); if (!v || !t) { e.innerHTML = '-'; return; }
      var g = v - t, low = n0(x.l.floor) && v < n0(x.l.floor);
      e.innerHTML = f2(g) + '<span class="mut">' + (Math.round(g * 10000 / t) / 100) + '%</span>' + (low ? '<span class="bad">below cost + transport ' + f2(x.l.floor) + '</span>' : '');
    });
  }
  function msg(t, ok) { var e = $('ppm'); if (e) e.innerHTML = t ? '<div class="msg ' + (ok ? 'k' : 'e') + '">' + t + '</div>' : ''; }
  async function save() {
    var ch = [];
    S.rows.forEach(function (x) {
      if (!x.on || x.l.by_full) return;
      var c = {item_id: x.l.item_id}, any = false;
      if (x.r !== '' && n0(x.r) !== n0(x.l.retail)) { c.retail = n0(x.r); any = true; }
      if (x.w !== '' && n0(x.w) !== n0(x.l.wholesale)) { c.wholesale = n0(x.w); any = true; }
      if (any) ch.push(c);
    });
    if (!ch.length) return msg('No price is different from today\'s price. Change a price (or untick nothing) and try again.');
    var bad = ch.filter(function (c) { return (c.retail != null && !(c.retail > 0)) || (c.wholesale != null && !(c.wholesale > 0)); });
    if (bad.length) return msg('A price must be above zero.');
    var b = $('ppsave'); b.disabled = true;
    try {
      var r = await W.api('POST', '/api/prices/update', {source: S.src.number || '', changes: ch});
      msg('&#10004; ' + r.changed + ' price' + (r.changed === 1 ? '' : 's') + ' updated.' + ((r.warnings || []).length ? '<br>' + r.warnings.map(esc).join('<br>') : '') +
        ' <a class="l" onclick="go(\'doc\',\'PI\')">Next purchase bill</a> &middot; <a class="l" onclick="go(\'cf_purchases\')">Purchase list</a>', true);
      S.rows.forEach(function (x) { if (!x.on || x.l.by_full) return; if (x.r !== '') x.l.retail = n0(x.r); if (x.w !== '') x.l.wholesale = n0(x.w); });
      if (typeof W.liveCheck === 'function') W.liveCheck();
    } catch (e) {
      if (e.pending) { msg(esc(e.message) + ' <a class="l" onclick="go(\'doc\',\'PI\')">Next purchase bill</a>', true); return; }
      b.disabled = false; msg(esc(e.message));
    }
  }

  /* no bill chosen: the recent purchase bills */
  async function list() {
    var m = $('main');
    m.innerHTML = '<h2>Update Product Price</h2><div class="card"><p class="muted">Intezar karein...</p></div>';
    var d = new Date(); d.setDate(d.getDate() - 45);
    var L;
    try { L = await W.api('GET', '/api/invoices?type=PI&from=' + d.toISOString().slice(0, 10)); }
    catch (e) { if (!e.stale) m.innerHTML = '<h2>Update Product Price</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    L = L.filter(function (r) { return r.status !== 'void'; });
    m.innerHTML = '<h2>Update Product Price</h2><div class="card"><p class="muted" style="margin-top:0">Choose the purchase bill whose items need new sale prices (last 45 days).</p>' +
      (L.length ? '<table><tr><th>Date</th><th>Bill</th><th>Vendor</th><th class="r">Amount</th><th></th></tr>' + L.map(function (r) {
        return '<tr><td>' + esc(dmy(r.date)) + '</td><td>' + esc(r.number) + '</td><td>' + esc(r.party) + '</td><td class="r">' + f2(r.total) + '</td><td><button type="button" data-pp="' + r.id + '">Update price</button></td></tr>';
      }).join('') + '</table>' : '<p class="muted">No purchase bills in the last 45 days.</p>') + '</div>';
  }

  /* the purchase list: a "Price" button on each bill */
  D.addEventListener('click', function (e) {
    var b = e.target && e.target.closest && e.target.closest('[data-pp]'); if (!b) return;
    e.preventDefault(); e.stopPropagation();
    W.go('pricepi', b.getAttribute('data-pp'));
  }, true);
  function addButtons() {
    if (!can('purchase') || !Array.isArray(W.CUR) || W.CUR[0] !== 'cf_purchases') return;
    D.querySelectorAll('#iv_t tr').forEach(function (tr) {
      if (/cf-void/.test(tr.className || '')) return;
      var acts = tr.querySelector('.cf-acts'), v = acts && acts.querySelector('[data-act="view"][data-id]');
      if (!v || acts.querySelector('[data-pp]')) return;
      acts.insertAdjacentHTML('beforeend', '<button class="cf-btn xs g" data-pp="' + v.getAttribute('data-id') + '" title="Update Product Price (sale price)">Rs Price</button>');
    });
  }
  var pend = false;
  var mo = new MutationObserver(function () { if (!pend) { pend = true; setTimeout(function () { pend = false; addButtons(); }, 150); } });
  function watch() { var m = $('main'); if (m && !m._ppw) { m._ppw = 1; mo.observe(m, {childList: true, subtree: true}); } }
  watch();
  var sh = W.shell;
  if (typeof sh === 'function') W.shell = function () { var x = sh.apply(this, arguments); setTimeout(watch, 0); return x; };
})();
