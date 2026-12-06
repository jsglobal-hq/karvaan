/* Karvaan v17pp - Update Product Price (any items).
   Purchase > Update product price: choose the items (all with stock, a vendor's items, a brand, a category, a name or barcode, or the
   items of a purchase bill), see cost (purchase + transport), last purchase, TP, M.R.P., retail and wholesale with the profit Rs / %,
   make new prices in bulk (from cost / TP / last purchase / M.R.P. / today's price, + or - a value or a %, rounded) or type them,
   and "Update prices" saves the ticked rows that changed. Retail / wholesale never go below cost + transport (counter rules);
   a user who cannot approve sends the change for approval. Excel: download this list, or put prices in from Excel (TP / retail /
   wholesale, the Stock TP sheet).
   v17pq: Product Price Inquiry - Alt+F9 on any screen (or menu Price inquiry): scan a barcode -> name, sale rate, qty, amount, stock.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function' || W.__pricetool17) return;
  W.__pricetool17 = 1;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function n0(x) { x = parseFloat(String(x == null ? '' : x).replace(/,/g, '')); return isFinite(x) ? x : 0; }
  function f2(x) { return (Math.round(n0(x) * 100) / 100).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function fq(x) { return (Math.round(n0(x) * 1000) / 1000).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(2, 4) : s; }
  function lget(k, d) { try { var v = localStorage.getItem('pt-' + k); return v == null ? d : v; } catch (e) { return d; } }
  function lset(k, v) { try { localStorage.setItem('pt-' + k, v); } catch (e) {} }

  var css = D.createElement('style');
  css.textContent =
    '.pt-bar{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:flex-end}.pt-bar label{font-size:12.5px;margin:0}.pt-bar input,.pt-bar select{min-width:0}' +
    '.pt-bar .w1{width:70px}.pt-bar .w2{width:150px}.pt-bar .w3{width:210px}.pt-sec{border-top:1px dashed #cbd5e1;margin-top:10px;padding-top:10px}' +
    '.pt-w{overflow:auto;max-height:68vh;border:1px solid #e2e8f0;border-radius:8px}' +
    '.pt-t{border-collapse:separate;border-spacing:0;font-size:12.5px;width:max-content;min-width:100%}' +
    '.pt-t th{position:sticky;top:0;background:#1e3a5f!important;color:#fff!important;z-index:2;padding:6px 7px!important;font-weight:600;white-space:nowrap;text-align:left;text-transform:none!important;letter-spacing:0!important;font-size:12px!important}' +
    '.pt-t th.n{background:#166534!important}.pt-t th .mut{color:#cbd5e1!important}.pt-t td{padding:3px 7px;border-bottom:1px solid #eef2f7;white-space:nowrap;vertical-align:middle}' +
    '.pt-t td.r,.pt-t th.r{text-align:right}.pt-t tr:nth-child(even) td{background:#fafbfd}.pt-t tr.off td{opacity:.45}' +
    '.pt-t tr.chg td{background:#fefce8}.pt-t td.it{max-width:290px;overflow:hidden;text-overflow:ellipsis}' +
    '.pt-t input.pn{width:82px!important;min-width:0!important;text-align:right;padding:3px 5px!important;margin:0!important}' +
    '.pt-t input.pn.ch{border-color:#ca8a04!important;background:#fffbeb}.pt-t input.pn.bad{border-color:#dc2626!important;background:#fef2f2}' +
    '.pt-t .mut{color:#64748b;font-size:11px;display:block}.pt-t .neg{color:#b91c1c;font-weight:600}.pt-t .pos{color:#15803d}' +
    '.pt-sum{margin:8px 0;font-size:13px;color:#334155}.pt-sum b{color:#0f172a}';
  D.head.appendChild(css);

  /* menu: Purchase > Update product price (all items); Stock too */
  function addMenu() {
    if (!Array.isArray(W.MENU)) return false;
    [['pur', 'Update product price (all items)'], ['stk', 'Update product price']].forEach(function (p) {
      var g = W.MENU.filter(function (x) { return x.k === p[0]; })[0];
      if (g && !g.items.some(function (x) { return x[1] === 'pricetool'; })) {
        var at = g.items.findIndex(function (x) { return x[1] === 'pricepi'; });
        g.items.splice(at < 0 ? g.items.length : at + 1, 0, [p[1], 'pricetool', '', 'purchase']);
      }
    });
    return true;
  }
  addMenu();

  /* the old page without a bill opens this one (a bill still opens the bill page, e.g. after saving a purchase) */
  if (W.SCREENS.pricepi && !W.SCREENS.pricepi._v17pp) {
    var _pp = W.SCREENS.pricepi;
    W.SCREENS.pricepi = function (arg) { if (!arg) return W.SCREENS.pricetool(); return _pp.apply(this, arguments); };
    W.SCREENS.pricepi._v17pp = true;
  }

  var S = {rows: [], view: [], src: null};
  var COLS = ['nt', 'nm', 'nr', 'nw'];
  var CNAME = {nt: 'New TP', nm: 'New M.R.P.', nr: 'New retail', nw: 'New wholesale'};
  var CURK = {nt: 'tp', nm: 'mrp', nr: 'retail', nw: 'wholesale'};

  W.SCREENS.pricetool = async function (arg) {
    var m = $('main');
    m.innerHTML = '<h2>Update Product Price</h2><div class="card"><p class="muted">Intezar karein...</p></div>';
    try { if (typeof W.loadMasters === 'function' && !(W.PARTS && W.PARTS.length)) await W.loadMasters(); } catch (e) {}
    var bills = [];
    try {
      var d0 = new Date(); d0.setDate(d0.getDate() - 60);
      bills = (await W.api('GET', '/api/invoices?type=PI&from=' + d0.toISOString().slice(0, 10))).filter(function (r) { return r.status !== 'void' && r.type !== 'PR'; });
    } catch (e) { if (e.stale) return; }
    var sup = (W.PARTS || []).filter(function (p) { return p.kind === 'supplier'; }).sort(function (a, b) { return a.name < b.name ? -1 : 1; });
    var brands = {}, cats = {};
    (W.ITEMS || []).forEach(function (i) { if (i.brand) brands[i.brand] = 1; if (i.category) cats[i.category] = 1; });
    var basis = lget('basis', 'cost');
    m.innerHTML = '<h2>Update Product Price</h2>' +
      '<div class="card"><div class="pt-bar">' +
      '<label>Naam / barcode<br><input id="ptq" class="w3" placeholder="Item ka naam ya barcode, Enter"></label>' +
      '<label>Vendor (jis se maal liya)<br><select id="ptv" class="w3"><option value="">Sab vendors</option>' + sup.map(function (p) { return '<option value="' + p.id + '">' + esc(p.name) + '</option>'; }).join('') + '</select></label>' +
      '<label>Brand<br><input id="ptb" class="w2" list="ptbl" placeholder="Sab"><datalist id="ptbl">' + Object.keys(brands).sort().map(function (b) { return '<option value="' + esc(b) + '">'; }).join('') + '</datalist></label>' +
      '<label>Category<br><select id="ptc"><option value="">Sab</option>' + Object.keys(cats).sort().map(function (c) { return '<option>' + esc(c) + '</option>'; }).join('') + '</select></label>' +
      '<label><input type="checkbox" id="pts"' + (lget('stock', '1') === '1' ? ' checked' : '') + '> Sirf stock wale</label>' +
      '<button type="button" id="ptgo">Show items</button></div>' +
      '<div class="pt-bar" style="margin-top:8px"><label>Ya purchase bill ke items (60 din)<br><select id="ptpi" class="w3"><option value="">Purchase bill chunein</option>' +
      bills.map(function (r) { return '<option value="' + r.id + '">' + esc(dmy(r.date) + ' ' + r.number + ' - ' + r.party) + '</option>'; }).join('') + '</select></label>' +
      '<button type="button" class="sec2" id="ptgb">Get purchase bill items</button></div>' +
      '<div class="pt-sec pt-bar">' +
      '<label>Set<br><select id="pttg">' + COLS.map(function (k) { return '<option value="' + k + '">' + CNAME[k] + '</option>'; }).join('') + '</select></label>' +
      '<label>=<br><select id="ptfr"><option value="cost">Cost (purchase + transport)</option><option value="tp">TP</option><option value="last">Last purchase</option>' +
      '<option value="mrp">M.R.P.</option><option value="retail">Retail now</option><option value="wholesale">Wholesale now</option><option value="fix">Sirf yeh value</option></select></label>' +
      '<label><br><select id="ptop"><option value="+">+</option><option value="-">-</option></select></label>' +
      '<label>Value<br><input id="ptval" class="w1" type="number" step="any" value="' + esc(lget('val', '10')) + '"></label>' +
      '<label><br><select id="ptun"><option value="%">%</option><option value="rs">Rs</option></select></label>' +
      '<label>Round<br><select id="ptrd"><option value="0.01">paisa</option><option value="1">Rs 1</option><option value="5">Rs 5</option><option value="10">Rs 10</option></select></label>' +
      '<button type="button" class="sec2" id="ptset">Set (ticked rows)</button>' +
      '<label style="margin-left:10px">GP kis par<br><select id="ptbs"><option value="cost">Cost (purchase + transport)</option><option value="tp">TP</option><option value="last">Last purchase</option></select></label>' +
      '<label>Dikhao<br><select id="ptf"><option value="">Sab rows</option><option value="rlo">Retail GP % kam</option><option value="rhi">Retail GP % zyada</option>' +
      '<option value="wlo">Wholesale GP % kam</option><option value="whi">Wholesale GP % zyada</option><option value="below">Cost se kam price</option>' +
      '<option value="nor">Retail price nahi</option><option value="now">Wholesale price nahi</option><option value="chg">Sirf badli hui</option></select></label>' +
      '<label>GP %<br><input id="ptfv" class="w1" type="number" step="any" value="' + esc(lget('fv', '5')) + '"></label></div>' +
      '<div id="ptsum" class="pt-sum"></div><div id="ptbox"><p class="muted">Upar se items chunein aur <b>Show items</b> dabayein. Default: sirf stock wale sab items.</p></div>' +
      '<div class="row" style="margin-top:10px"><button type="button" id="ptsave">Update prices</button>' +
      '<button type="button" class="sec2" id="ptcsv">Download Excel (CSV)</button>' +
      '<button type="button" class="sec2" id="ptxl">Excel se prices daalein</button></div><div id="ptm"></div><div id="ptimp"></div></div>';
    $('ptbs').value = basis; $('ptrd').value = lget('rd', '1');
    $('ptgo').onclick = function () { load({}); };
    $('ptq').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); load({}); } };
    $('ptgb').onclick = function () { var v = $('ptpi').value; if (!v) return msg('Pehle purchase bill chunein'); load({bill: v}); };
    $('pts').onchange = function () { lset('stock', this.checked ? '1' : '0'); };
    $('ptbs').onchange = function () { lset('basis', this.value); draw(); };
    $('ptrd').onchange = function () { lset('rd', this.value); };
    $('ptval').onchange = function () { lset('val', this.value); };
    $('ptfv').onchange = function () { lset('fv', this.value); draw(); };
    $('ptf').onchange = draw;
    $('ptset').onclick = setBulk;
    $('ptsave').onclick = save;
    $('ptcsv').onclick = csv;
    $('ptxl').onclick = importBox;
    if (/^\d+$/.test(String(arg || ''))) { $('ptpi').value = String(arg); load({bill: String(arg)}); }
    else if (/^q:/.test(String(arg || ''))) { $('ptq').value = String(arg).slice(2); $('pts').checked = false; load({}); }
    else load({});
  };

  async function load(o) {
    var box = $('ptbox'); if (!box) return;
    box.innerHTML = '<p class="muted">Items aa rahe hain...</p>'; msg('');
    var p = [], bill = null;
    if (o.bill) {
      p.push('invoice_id=' + encodeURIComponent(o.bill));
      try { bill = await W.api('GET', '/api/prices/bill/' + o.bill); } catch (e) { if (e.stale) return; }
    } else {
      var q = $('ptq').value.trim();
      if (/^\d{6,}$/.test(q)) p.push('barcode=' + encodeURIComponent(q)); else if (q) p.push('q=' + encodeURIComponent(q));
      if ($('ptv').value) p.push('vendor_id=' + $('ptv').value);
      if ($('ptb').value.trim()) p.push('brand=' + encodeURIComponent($('ptb').value.trim()));
      if ($('ptc').value) p.push('category=' + encodeURIComponent($('ptc').value));
      if ($('pts').checked) p.push('stock=1');
    }
    var r;
    try { r = await W.api('GET', '/api/pricetool/items?' + p.join('&')); }
    catch (e) { if (!e.stale) box.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    var bl = {};
    if (bill && bill.lines) bill.lines.forEach(function (l) { bl[l.item_id] = l; });
    S.src = bill ? {number: bill.number, party: bill.party} : null;
    S.more = r.more;
    S.rows = r.rows.map(function (x) {
      var y = {x: x, on: !x.by_full, nt: x.tp ? String(x.tp) : '', nm: x.mrp ? String(x.mrp) : '', nr: x.retail ? String(x.retail) : '', nw: x.wholesale ? String(x.wholesale) : ''};
      var b = bl[x.item_id];
      if (b) { y.bill = b; if (n0(b.ntp)) y.nt = String(Math.round(n0(b.ntp) * 100) / 100); if (n0(b.bill_mrp)) y.nm = String(b.bill_mrp); }
      return y;
    });
    draw();
  }

  function base(y, k) {
    var x = y.x, b = k || $('ptbs').value;
    var c = n0(x.cost), t = n0(x.tp) || n0(x.last_tp), l = n0(x.last_tp);
    if (b === 'tp') return t || c || l;
    if (b === 'last') return l || c || t;
    return c || t || l;
  }
  function gpHtml(v, bs, cost) {
    v = n0(v); if (!v || !bs) return '-';
    var g = v - bs, p = Math.round(g * 10000 / bs) / 100;
    return '<span class="' + (g < 0 ? 'neg' : 'pos') + '">' + f2(g) + '</span><span class="mut">' + p + '%</span>' + (cost && v < cost - 0.004 ? '<span class="mut neg">cost se kam</span>' : '');
  }
  function gpPct(v, bs) { v = n0(v); return v && bs ? (v - bs) * 100 / bs : null; }
  function changed(y) { return COLS.some(function (k) { return y[k] !== '' && Math.abs(n0(y[k]) - n0(y.x[CURK[k]])) >= 0.005; }); }

  function filterRows() {
    var f = $('ptf').value, fv = n0($('ptfv').value);
    return S.rows.filter(function (y) {
      var x = y.x, bs = base(y);
      if (!f) return true;
      if (f === 'rlo' || f === 'rhi') { var a = gpPct(x.retail, bs); return a != null && (f === 'rlo' ? a < fv : a > fv); }
      if (f === 'wlo' || f === 'whi') { var b = gpPct(x.wholesale, bs); return b != null && (f === 'wlo' ? b < fv : b > fv); }
      if (f === 'below') { var c = n0(x.cost); return c && ((n0(x.retail) && n0(x.retail) < c) || (n0(x.wholesale) && n0(x.wholesale) < c)); }
      if (f === 'nor') return !n0(x.retail);
      if (f === 'now') return !n0(x.wholesale);
      if (f === 'chg') return changed(y);
      return true;
    });
  }

  function draw() {
    var box = $('ptbox'); if (!box) return;
    S.view = filterRows();
    var nchg = S.rows.filter(changed).length;
    $('ptsum').innerHTML = S.rows.length ? '<b>' + S.view.length + '</b> items dikh rahe hain' + (S.view.length !== S.rows.length ? ' (kul ' + S.rows.length + ')' : '') +
      (S.more ? ' &middot; <span class="neg">list lambi hai, pehle 800 items - filter lagayein</span>' : '') +
      (S.src ? ' &middot; Purchase bill <b>' + esc(S.src.number) + '</b> ' + esc(S.src.party || '') + ' (New TP = bill ka net rate)' : '') +
      ' &middot; badli hui prices: <b>' + nchg + '</b>' : '';
    if (!S.rows.length) { box.innerHTML = '<p class="muted">Koi item nahi mila.</p>'; return; }
    var h = '<div class="pt-w"><table class="pt-t"><tr><th><input type="checkbox" id="ptall" checked title="Sab"></th><th class="r">#</th><th>Barcode</th><th>Item</th>' +
      '<th class="r">Stock</th><th class="r">Cost<span class="mut">purchase + transport</span></th><th class="r">Last purchase</th><th class="r">TP</th><th class="r">M.R.P.</th>' +
      '<th class="r">Retail</th><th class="r">GP</th><th class="r">Wholesale</th><th class="r">GP</th>' +
      '<th class="r n">New TP</th><th class="r n">New M.R.P.</th><th class="r n">New retail</th><th class="r n">New GP</th><th class="r n">New wholesale</th><th class="r n">New GP</th><th>Last badli</th></tr>';
    S.view.forEach(function (y, i) {
      var x = y.x, bs = base(y), cost = n0(x.cost), dis = x.by_full ? ' disabled title="Atta: full rate aur daily cut se price lagti hai"' : '';
      var idx = S.rows.indexOf(y);
      h += '<tr id="ptr' + idx + '" class="' + (y.on ? '' : 'off') + (changed(y) ? ' chg' : '') + '"><td><input type="checkbox" data-on="' + idx + '"' + (y.on ? ' checked' : '') + (x.by_full ? ' disabled' : '') + '></td>' +
        '<td class="r">' + (i + 1) + '</td><td>' + esc(x.barcode) + '</td><td class="it" title="' + esc(x.item) + '">' + esc(x.item) + (x.by_full ? '<span class="mut">atta: full rate / cut</span>' : '') + '</td>' +
        '<td class="r">' + fq(x.stock) + '</td><td class="r">' + (cost ? f2(cost) : '-') + (n0(x.transport) ? '<span class="mut">transport ' + f2(x.transport) + '</span>' : '') + '</td>' +
        '<td class="r">' + (n0(x.last_tp) ? f2(x.last_tp) + '<span class="mut">' + esc(dmy(x.last_date)) + ' ' + esc((x.last_vendor || '').slice(0, 16)) + '</span>' : '-') + '</td>' +
        '<td class="r">' + (n0(x.tp) ? f2(x.tp) : '-') + '</td><td class="r">' + (n0(x.mrp) ? f2(x.mrp) : '-') + '</td>' +
        '<td class="r">' + (n0(x.retail) ? f2(x.retail) : '-') + '</td><td class="r">' + gpHtml(x.retail, bs, cost) + '</td>' +
        '<td class="r">' + (n0(x.wholesale) ? f2(x.wholesale) : '-') + '</td><td class="r">' + gpHtml(x.wholesale, bs, cost) + '</td>' +
        COLS.map(function (k) {
          var dk = (k === 'nr' || k === 'nw') ? dis : '';
          var cell = '<td class="r"><input class="pn" data-k="' + k + '" data-i="' + idx + '" type="number" min="0" step="any" value="' + esc(y[k]) + '"' + dk + '></td>';
          if (k === 'nr') cell += '<td class="r" id="ptg' + idx + 'r">' + gpHtml(y.nr, bs, cost) + '</td>';
          if (k === 'nw') cell += '<td class="r" id="ptg' + idx + 'w">' + gpHtml(y.nw, bs, cost) + '</td>';
          return cell;
        }).join('') + '<td>' + esc(dmy(x.changed)) + '</td></tr>';
    });
    box.innerHTML = h + '</table></div>';
    box.querySelectorAll('input.pn').forEach(function (e) { mark(e); });
    box.querySelectorAll('input.pn').forEach(function (e) {
      e.oninput = function () {
        var y = S.rows[+e.getAttribute('data-i')], k = e.getAttribute('data-k'); y[k] = e.value; mark(e);
        if (k === 'nr' || k === 'nw') { var c = $('ptg' + e.getAttribute('data-i') + (k === 'nr' ? 'r' : 'w')); if (c) c.innerHTML = gpHtml(e.value, base(y), n0(y.x.cost)); }
        var tr = $('ptr' + e.getAttribute('data-i')); if (tr) tr.className = (y.on ? '' : 'off') + (changed(y) ? ' chg' : '');
      };
      e.onkeydown = function (ev) {
        if (ev.key !== 'Enter' && ev.key !== 'ArrowDown' && ev.key !== 'ArrowUp') return;
        ev.preventDefault();
        var all = Array.prototype.slice.call(box.querySelectorAll('input.pn[data-k="' + e.getAttribute('data-k') + '"]:not([disabled])'));
        var j = all.indexOf(e) + (ev.key === 'ArrowUp' ? -1 : 1);
        if (all[j]) { all[j].focus(); all[j].select(); }
      };
    });
    box.querySelectorAll('[data-on]').forEach(function (c) {
      c.onchange = function () { var i = +c.getAttribute('data-on'), y = S.rows[i]; y.on = c.checked; $('ptr' + i).className = (y.on ? '' : 'off') + (changed(y) ? ' chg' : ''); };
    });
    $('ptall').onchange = function () {
      var on = this.checked;
      S.view.forEach(function (y) { if (y.x.by_full) return; y.on = on; var i = S.rows.indexOf(y), c = box.querySelector('[data-on="' + i + '"]'); if (c) c.checked = on; $('ptr' + i).className = (on ? '' : 'off') + (changed(y) ? ' chg' : ''); });
    };
  }
  function mark(e) {
    var y = S.rows[+e.getAttribute('data-i')], k = e.getAttribute('data-k'), v = e.value;
    var ch = v !== '' && Math.abs(n0(v) - n0(y.x[CURK[k]])) >= 0.005;
    var bad = (k === 'nr' || k === 'nw') && v !== '' && n0(y.x.cost) && n0(v) < n0(y.x.cost) - 0.004;
    e.className = 'pn' + (bad ? ' bad' : ch ? ' ch' : '');
  }

  function round(v) {
    var s = n0($('ptrd').value) || 1;
    return s < 1 ? Math.round(v * 100) / 100 : Math.ceil(v / s - 1e-9) * s;
  }
  function setBulk() {
    var tg = $('pttg').value, fr = $('ptfr').value, op = $('ptop').value, val = n0($('ptval').value), un = $('ptun').value, n = 0, skip = 0;
    S.view.forEach(function (y) {
      if (!y.on) return;
      if (y.x.by_full && (tg === 'nr' || tg === 'nw')) return;
      var x = y.x, b;
      if (fr === 'fix') b = val;
      else {
        b = fr === 'cost' ? n0(x.cost) : fr === 'tp' ? (n0(x.tp) || n0(x.last_tp)) : fr === 'last' ? n0(x.last_tp) : fr === 'mrp' ? (n0(y.nm) || n0(x.mrp)) : fr === 'retail' ? n0(x.retail) : n0(x.wholesale);
        if (!b) { skip++; return; }
        var d = un === '%' ? b * val / 100 : val;
        b = op === '-' ? b - d : b + d;
      }
      if (!(b > 0)) { skip++; return; }
      y[tg] = String(round(b)); n++;
    });
    draw();
    msg(n ? n + ' rows mein ' + CNAME[tg] + ' lag gayi' + (skip ? ' (' + skip + ' rows chhor di: jis se banana tha wo price nahi thi)' : '') + '. Abhi save nahi hui: <b>Update prices</b> dabayein.' :
      'Koi row nahi badli' + (skip ? ' (' + skip + ' rows mein woh price hi nahi thi)' : '') + '.', !!n);
  }

  function msg(t, ok) { var e = $('ptm'); if (e) e.innerHTML = t ? '<div class="msg ' + (ok ? 'k' : 'e') + '">' + t + '</div>' : ''; }

  async function save() {
    var ch = [], low = [];
    S.rows.forEach(function (y) {
      if (!y.on || !changed(y)) return;
      var c = {item_id: y.x.item_id}, x = y.x;
      COLS.forEach(function (k) {
        if (y[k] === '' || Math.abs(n0(y[k]) - n0(x[CURK[k]])) < 0.005) return;
        if (x.by_full && (k === 'nr' || k === 'nw')) return;
        c[CURK[k]] = n0(y[k]);
        if ((k === 'nr' || k === 'nw') && n0(x.cost) && n0(y[k]) < n0(x.cost) - 0.004) low.push(x.item);
      });
      if (Object.keys(c).length > 1) ch.push(c);
    });
    if (!ch.length) return msg('Koi price nahi badli. Nayi price likhein ya "Set" se banayein, phir Update prices.');
    if (low.length) return msg('Yeh items cost (purchase + transport) se kam par lag rahe hain, ERP save nahi karega: ' + low.slice(0, 8).map(esc).join(', ') + (low.length > 8 ? ' ...' : ''));
    var b = $('ptsave'); b.disabled = true;
    try {
      var r = await W.api('POST', '/api/pricetool/update', {changes: ch, note: S.src ? 'Purchase ' + S.src.number : 'Update Product Price'});
      S.rows.forEach(function (y) {
        if (!y.on) return;
        var x = y.x; COLS.forEach(function (k) { if (y[k] !== '' && !(x.by_full && (k === 'nr' || k === 'nw'))) x[CURK[k]] = n0(y[k]); });
      });
      draw();
      msg('&#10004; ' + r.changed + ' prices update ho gayin (counter / POS par bhi).' + ((r.warnings || []).length ? '<br>' + r.warnings.map(esc).join('<br>') : ''), true);
      if (typeof W.liveCheck === 'function') W.liveCheck();
    } catch (e) {
      if (e.pending) msg(esc(e.message), true); else msg(esc(e.message));
    } finally { b.disabled = false; }
  }

  function csv() {
    if (!S.view.length) return msg('Pehle items dikhayein');
    var head = ['ERP ID', 'Barcode', 'Item name', 'Unit', 'Stock', 'Cost (purchase + transport)', 'Last purchase', 'Last purchase date', 'Last vendor', 'Trade price (TP)', 'MRP',
      'Retail price', 'Wholesale price', 'New TP', 'New MRP', 'New retail', 'New wholesale'];
    var rows = S.view.map(function (y) {
      var x = y.x;
      return [x.item_id, x.barcode, x.item, x.unit, x.stock, x.cost, x.last_tp, x.last_date, x.last_vendor, x.tp, x.mrp, x.retail, x.wholesale, y.nt, y.nm, y.nr, y.nw];
    });
    var text = [head].concat(rows).map(function (r) { return r.map(function (v) { v = String(v == null ? '' : v); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(','); }).join('\n');
    var a = D.createElement('a'); a.href = URL.createObjectURL(new Blob([text], {type: 'text/csv'})); a.download = 'product_prices.csv'; a.click();
  }

  function importBox() {
    var e = $('ptimp');
    if (!can('import')) { e.innerHTML = '<div class="msg e">Excel se prices sirf owner / manager daal sakte hain.</div>'; return; }
    e.innerHTML = '<div class="card" style="margin-top:10px"><b>Excel se prices</b><p class="muted" style="margin:4px 0">Sheet mein ERP ID ya Barcode ya Item name, aur ' +
      '"Trade price (TP)" / "Retail price" / "Wholesale price" columns. Upar ka "Download Excel" bhi chalega (New ... columns ke naam badal kar "Retail price" waghera karein), ' +
      'ya Stock TP analysis ki Excel. Pehle <b>Check</b>, phir <b>Save</b>. Koi naya item nahi banega.</p>' +
      '<div class="row2"><label>File<input id="ptf1" type="file" accept=".xlsx,.csv"></label><button type="button" id="ptxc" class="sec2">Check</button><button type="button" id="ptxs" disabled>Save prices</button></div><div id="ptxm"></div></div>';
    $('ptxc').onclick = function () { imp(true); };
    $('ptxs').onclick = function () { imp(false); };
  }
  async function imp(dry) {
    var f = $('ptf1').files[0], m = $('ptxm');
    if (!f) { m.innerHTML = '<div class="msg e">Pehle Excel file chunein</div>'; return; }
    m.innerHTML = '<p class="muted">Kaam ho raha hai...</p>';
    try {
      var buf = await f.arrayBuffer();
      var r = await W.api('POST', '/api/stocktp/import' + (dry ? '?dry=1' : ''), null, buf, f.name);
      var li = function (a) { return (a || []).map(esc).join('<br>'); };
      m.innerHTML = '<div class="msg ' + (r.ok ? 'k' : 'e') + '">' + (dry ? '<b>Check (abhi kuch save nahi hua):</b> ' : r.ok ? '<b>Prices save ho gayin.</b> ' : '') +
        r.items + ' items mile. Badlengi: TP ' + r.tp + ', retail ' + r.retail + ', wholesale ' + r.wholesale + '.' +
        (r.unmatched ? '<br>' + r.unmatched + ' lines ka item nahi mila (chhor di).' : '') +
        ((r.errors || []).length ? '<br><b>Ghaltiyan (kuch save nahi hoga):</b><br>' + li(r.errors) : '') + '</div>' +
        ((r.warnings || []).length ? '<div class="msg e"><b>Sale price TP se kam:</b><br>' + li(r.warnings) + '</div>' : '');
      $('ptxs').disabled = !(dry && r.ok && (r.tp + r.retail + r.wholesale) > 0);
      if (!dry && r.ok) { $('ptf1').value = ''; load({}); }
    } catch (e) { m.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; $('ptxs').disabled = true; }
  }
  /* ---------------------------------------------------------------- v17pq: Product Price Inquiry (Alt+F9 on any screen) */
  var iq = D.createElement('style');
  iq.textContent =
    '#pqov{position:fixed;inset:0;background:rgba(15,23,42,.45);z-index:9000;display:flex;align-items:flex-start;justify-content:center;padding:6vh 12px 12px}' +
    '.pq{background:#fff;border-radius:12px;box-shadow:0 20px 50px rgba(0,0,0,.3);width:100%;max-width:780px;overflow:hidden;color:#0f172a}' +
    '.pq-h{display:flex;align-items:center;justify-content:space-between;background:#1e3a5f;color:#fff;padding:10px 16px}' +
    '.pq-h b{font-size:17px;letter-spacing:.06em}.pq-h button{background:transparent!important;border:0!important;color:#fff!important;font-size:22px;line-height:1;padding:0 4px!important;margin:0!important;cursor:pointer}' +
    '.pq-b{padding:14px 16px 16px}.pq-in{display:flex;gap:8px;align-items:center}.pq-in label{font-weight:700;color:#b45309;margin:0;white-space:nowrap}' +
    '.pq-in input{flex:1;font-size:22px!important;padding:8px 10px!important;border:2px solid #f59e0b!important;border-radius:8px!important;margin:0!important;background:#fffdf5}' +
    '.pq-nm{font-size:25px;font-weight:800;color:#0369a1;margin:14px 0 2px;line-height:1.2;text-transform:uppercase}.pq-sub{color:#64748b;font-size:12.5px}' +
    '.pq-g{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:12px}.pq-c{border:1px solid #e2e8f0;border-radius:10px;padding:8px 10px;background:#f8fafc}' +
    '.pq-c span{display:block;font-size:12px;color:#b45309;font-weight:700}.pq-c b{font-size:22px}.pq-c.big{background:#ecfeff;border-color:#67e8f9}.pq-c.big b{font-size:30px;color:#0e7490}' +
    '.pq-c input{width:100%;font-size:20px!important;padding:3px 6px!important;margin:2px 0 0!important}.pq-c.neg b{color:#b91c1c}' +
    '.pq-rt{display:flex;gap:12px;margin-top:10px;font-size:13px}.pq-rt label{margin:0;display:flex;gap:4px;align-items:center;font-weight:600}' +
    '.pq-cost{margin-top:12px;border:1px dashed #94a3b8;border-radius:10px;padding:8px 10px;font-size:13px;background:#fefce8}.pq-cost b{font-size:14px}' +
    '.pq-cost .r{color:#b91c1c;font-weight:700}.pq-cost .g{color:#15803d;font-weight:700}' +
    '.pq-l{margin-top:10px;max-height:46vh;overflow:auto;border:1px solid #e2e8f0;border-radius:8px}.pq-l div{padding:7px 10px;border-bottom:1px solid #f1f5f9;cursor:pointer;display:flex;justify-content:space-between;gap:10px}' +
    '.pq-l div.on,.pq-l div:hover{background:#e0f2fe}.pq-l small{color:#64748b}.pq-f{margin-top:12px;font-size:11.5px;color:#64748b}' +
    '.pq-e{margin-top:12px;color:#b91c1c;font-weight:600;font-size:15px}.pq-page{max-width:820px}.pq-page .pq{box-shadow:0 1px 3px rgba(0,0,0,.08)}' +
    '@media (max-width:600px){.pq-g{grid-template-columns:1fr 1fr}.pq-nm{font-size:20px}.pq-c.big b{font-size:24px}}';
  D.head.appendChild(iq);

  var Q = {box: null, it: null, many: [], sel: 0, rate: ''};
  function pqHtml(modal) {
    return '<div class="pq"><div class="pq-h"><b>PRODUCT PRICE INQUIRY</b>' + (modal ? '<button type="button" id="pqx" title="Band karein (Esc)">&times;</button>' : '') + '</div>' +
      '<div class="pq-b"><div class="pq-in"><label for="pqc">Barcode :</label><input id="pqc" autocomplete="off" placeholder="Barcode scan karein ya naam likh kar Enter"></div>' +
      '<div id="pqr"><p class="pq-f">Barcode scan karein. Naam ke 2-3 lafz likh kar Enter dabayen to list aayegi.</p></div>' +
      '<div class="pq-f">Alt+F9 = Price Inquiry (har screen par) &nbsp;·&nbsp; Enter = dhoondo &nbsp;·&nbsp; &uarr;&darr; list &nbsp;·&nbsp; Esc = band</div></div></div>';
  }
  function rateNow() { var it = Q.it; if (!it) return 0; return Q.rate === 'wholesale' && n0(it.wholesale) > 0 ? n0(it.wholesale) : n0(it.retail); }
  function gp(price, cost) {
    if (!(n0(price) > 0) || !(n0(cost) > 0)) return '-';
    var d = n0(price) - n0(cost), pc = d * 100 / n0(cost);
    return '<span class="' + (d < 0 ? 'r' : 'g') + '">' + f2(d) + ' (' + (Math.round(pc * 10) / 10) + '%)</span>';
  }
  function pqShow() {
    var e = $('pqr'), it = Q.it;
    if (!e) return;
    if (Q.many.length) {
      e.innerHTML = '<div class="pq-l" id="pql">' + Q.many.map(function (x, i) {
        return '<div data-i="' + i + '" class="' + (i === Q.sel ? 'on' : '') + '"><span>' + esc(x.item) + ' <small>' + esc(x.barcode) + '</small></span>' +
          '<span><b>' + f2(x.retail) + '</b> <small>stock ' + fq(x.stock) + '</small></span></div>';
      }).join('') + '</div>';
      Array.prototype.forEach.call(e.querySelectorAll('#pql div'), function (d) { d.onclick = function () { pqPick(+d.getAttribute('data-i')); }; });
      var on = e.querySelector('#pql .on'); if (on && on.scrollIntoView) on.scrollIntoView({block: 'nearest'});
      return;
    }
    if (!it) return;
    var st = n0(it.stock), qn_ = $('pqq') ? n0($('pqq').value) || 1 : 1;
    var hasW = n0(it.wholesale) > 0;
    e.innerHTML = '<div class="pq-nm">' + esc(it.item) + '</div>' +
      '<div class="pq-sub">Barcode ' + esc(it.barcode || '-') + (it.other_barcodes && it.other_barcodes.length ? ' (aur: ' + esc(it.other_barcodes.join(', ')) + ')' : '') +
      (it.category ? ' · ' + esc(it.category) : '') + (it.last_sale ? ' · aakhri sale ' + esc(dmy(it.last_sale)) : '') + '</div>' +
      '<div class="pq-g"><div class="pq-c big"><span>Sale Rate' + (Q.rate === 'wholesale' && hasW ? ' (wholesale)' : ' (retail)') + '</span><b id="pqrt">' + f2(rateNow()) + '</b></div>' +
      '<div class="pq-c"><span>Qty</span><input id="pqq" type="number" step="any" min="0" value="' + qn_ + '"></div>' +
      '<div class="pq-c big"><span>Amount</span><b id="pqa">' + f2(rateNow() * qn_) + '</b></div>' +
      '<div class="pq-c"><span>Retail</span><b>' + f2(it.retail) + '</b></div>' +
      '<div class="pq-c"><span>Wholesale</span><b>' + (hasW ? f2(it.wholesale) : '-') + '</b></div>' +
      '<div class="pq-c' + (st <= 0 ? ' neg' : '') + '"><span>Inventory</span><b>' + fq(st) + '</b> <small>' + esc(it.unit || '') + '</small></div>' +
      (n0(it.mrp) > 0 ? '<div class="pq-c"><span>M.R.P.</span><b>' + f2(it.mrp) + '</b></div>' : '') + '</div>' +
      (hasW ? '<div class="pq-rt"><label><input type="radio" name="pqrr" value="retail"' + (Q.rate !== 'wholesale' ? ' checked' : '') + '> Retail rate</label>' +
        '<label><input type="radio" name="pqrr" value="wholesale"' + (Q.rate === 'wholesale' ? ' checked' : '') + '> Wholesale rate</label></div>' : '') +
      (it.see_cost ? '<div class="pq-cost"><b>Sirf owner / purchase ko dikhta hai:</b><br>Cost (purchase + transport): <b>' + f2(it.cost) + '</b>' +
        (n0(it.transport) ? ' <small>(transport ' + f2(it.transport) + ')</small>' : '') +
        ' &nbsp;·&nbsp; Last purchase: <b>' + (n0(it.last_tp) ? f2(it.last_tp) : '-') + '</b>' + (it.last_date ? ' <small>' + esc(dmy(it.last_date)) + ' ' + esc(it.last_vendor) + '</small>' : '') +
        (n0(it.tp) ? ' &nbsp;·&nbsp; TP: <b>' + f2(it.tp) + '</b>' : '') +
        '<br>Profit retail: ' + gp(it.retail, it.cost) + ' &nbsp;·&nbsp; Profit wholesale: ' + (hasW ? gp(it.wholesale, it.cost) : '-') +
        (can('purchase') ? ' &nbsp;·&nbsp; <a href="#" id="pqup">Price badlein</a>' : '') + '</div>' : '');
    $('pqq').oninput = function () { $('pqa').textContent = f2(rateNow() * (n0(this.value))); };
    $('pqq').onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); pqFocus(); } };
    Array.prototype.forEach.call(e.querySelectorAll('input[name=pqrr]'), function (r) {
      r.onchange = function () { Q.rate = this.value; lset('pqrate', Q.rate); pqShow(); pqFocus(); };
    });
    if ($('pqup')) $('pqup').onclick = function (ev) { ev.preventDefault(); var c = Q.it && (Q.it.barcode || Q.it.item); pqClose(); W.go('pricetool', 'q:' + (c || '')); };
  }
  function pqFocus() { var c = $('pqc'); if (c) { c.focus(); c.select(); } }
  async function pqFind(code, iid) {
    var e = $('pqr');
    code = String(code || '').trim();
    if (!code && !iid) { pqFocus(); return; }
    Q.many = []; Q.sel = 0;
    try {
      var r = await W.api('GET', '/api/pricetool/inquiry?' + (iid ? 'item_id=' + encodeURIComponent(iid) : 'code=' + encodeURIComponent(code)), null, null, null, true);
      if (r.many) { Q.many = r.many; Q.it = null; }
      else { Q.it = r; if (!Q.rate) Q.rate = r.counter === 'wholesale' ? 'wholesale' : 'retail'; if ($('pqq')) $('pqq').value = 1; }
      pqShow();
    } catch (x) { Q.it = null; if (e) e.innerHTML = '<div class="pq-e">' + esc(x.message) + '</div>'; }
    if (!Q.many.length) pqFocus();
  }
  function pqPick(i) { var x = Q.many[i]; if (!x) return; Q.many = []; $('pqc').value = x.barcode || x.item; pqFind('', x.item_id); }
  function pqWire(code) {
    Q.rate = lget('pqrate', '');
    var c = $('pqc');
    c.onkeydown = function (ev) {
      if (Q.many.length && (ev.key === 'ArrowDown' || ev.key === 'ArrowUp')) {
        ev.preventDefault(); Q.sel = Math.max(0, Math.min(Q.many.length - 1, Q.sel + (ev.key === 'ArrowDown' ? 1 : -1))); pqShow(); return;
      }
      if (ev.key === 'Enter') { ev.preventDefault(); ev.stopPropagation(); if (Q.many.length && c.value === Q.last) pqPick(Q.sel); else { Q.last = c.value; pqFind(c.value); } }
    };
    if (code) { c.value = code; Q.last = code; pqFind(code); }
    setTimeout(pqFocus, 30);
  }
  function pqClose() { var o = $('pqov'); if (o) o.remove(); Q.it = null; Q.many = []; if (Q.back && Q.back.focus) { try { Q.back.focus(); } catch (e) {} } Q.back = null; }
  W.priceInquiry = function (code) {
    if (!W.ME) return;
    if ($('pqov')) { if (code) { $('pqc').value = code; pqFind(code); } else pqFocus(); return; }
    Q.back = D.activeElement;
    var o = D.createElement('div'); o.id = 'pqov'; o.innerHTML = pqHtml(true); D.body.appendChild(o);
    o.addEventListener('mousedown', function (ev) { if (ev.target === o) pqClose(); });
    o.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); pqClose(); } });
    $('pqx').onclick = pqClose;
    Q.it = null; Q.many = [];
    pqWire(code);
  };
  W.SCREENS.priceinq = async function () {
    var m = $('main');
    m.innerHTML = '<h2>Product Price Inquiry</h2><div class="pq-page">' + pqHtml(false) + '</div>';
    Q.it = null; Q.many = [];
    pqWire('');
  };
  D.addEventListener('keydown', function (ev) {
    if (ev.altKey && (ev.key === 'F9' || ev.code === 'F9')) { ev.preventDefault(); ev.stopPropagation(); W.priceInquiry(); }
  }, true);
  (function () {
    if (!Array.isArray(W.MENU)) return;
    [['pos', 'pos'], ['sal', 'view'], ['stk', 'view'], ['pur', 'view']].forEach(function (p) {
      var g = W.MENU.filter(function (x) { return x.k === p[0]; })[0];
      if (g && g.items && !g.items.some(function (x) { return x[1] === 'priceinq'; })) g.items.push(['Price inquiry (Alt+F9)', 'priceinq', '', p[1]]);
    });
  })();
})();
