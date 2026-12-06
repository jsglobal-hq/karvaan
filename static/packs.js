/* Karvaan v15h - Item Barcode Printing: item + weight (1 KG, 500 GM, 250 GM, 100 GM ...) + number of labels -> Print.
   38 x 28 mm labels for the Zebra GK888t: item name, weight, barcode (Code 128) and its number. No invoice is made.
   The stock stays one item in KG; every item + weight has one permanent barcode: 2 + item number (8) + grams (5).
   Scanned at the POS, in the stock audit or a purchase bill, a 500 GM barcode is 0.5 KG of its item.
   Works on the shop server and the online site alike (the barcode is drawn here, nothing comes from the internet).
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 2}); }
  function say(t, ok) { var m = $('bclm'); if (m) m.innerHTML = t ? '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>' : ''; }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) + ' ' + s.slice(11, 16) : s; }
  var PACK = /^2(\d{8})(\d{5})$/;
  var LS = 'bcl_last';

  function wlabel(g) { g = +g || 0; return g >= 1000 ? (Math.round(g) / 1000).toString() + ' KG' : g + ' GM'; }
  function isKg(it) { return /^(kg|kgs|kilo)$/i.test(String(it && it.unit || '').trim()); }
  function itemsList() { return (W.ITEMS || []).filter(function (i) { return i && i.active; }); }
  function byId(id) { id = +id; var L = W.ITEMS || []; for (var i = 0; i < L.length; i++) if (+L[i].id === id) return L[i]; return null; }
  function plainOwner(v) {
    var L = W.ITEMS || [];
    for (var i = 0; i < L.length; i++) {
      var it = L[i];
      if (it.barcode && it.barcode === v) return it;
      if (it.old_barcodes && (' ' + it.old_barcodes + ' ').indexOf(' ' + v + ' ') >= 0) return it;
    }
    return null;
  }
  /* a weight packet barcode -> {item, grams, kg, label, code}; used by the purchase bill (purchase.js) and here */
  W.packOf = function (v) {
    v = String(v || '').trim();
    var m = PACK.exec(v); if (!m || plainOwner(v)) return null;
    var it = byId(+m[1]), g = +m[2];
    if (!it || !it.active || !isKg(it) || !(g > 0 && g <= 50000)) return null;
    return {item: it, grams: g, kg: g / 1000, label: wlabel(g), code: v};
  };

  /* ---------------- Code 128 (sets B and C), drawn as SVG in mm ---------------- */
  var C128 = ['212222', '222122', '222221', '121223', '121322', '131222', '122213', '122312', '132212', '221213', '221312', '231212', '112232', '122132',
    '122231', '113222', '123122', '123221', '223211', '221132', '221231', '213212', '223112', '312131', '311222', '321122', '321221', '312212', '322112',
    '322211', '212123', '212321', '232121', '111323', '131123', '131321', '112313', '132113', '132311', '211313', '231113', '231311', '112133', '112331',
    '132131', '113123', '113321', '133121', '313121', '211331', '231131', '213113', '213311', '213131', '311123', '311321', '331121', '312113', '312311',
    '332111', '314111', '221411', '431111', '111224', '111422', '121124', '121421', '141122', '141221', '112214', '112412', '122114', '122411', '142112',
    '142211', '241211', '221114', '413111', '241112', '134111', '111242', '121142', '121241', '114212', '124112', '124211', '411212', '421112', '421211',
    '212141', '214121', '412121', '111143', '111341', '131141', '114113', '114311', '411113', '411311', '113141', '114131', '311141', '411131', '211412',
    '211214', '211232', '2331112'];
  function c128codes(text) {
    var s = String(text), out = [], i;
    if (/^\d+$/.test(s) && s.length >= 4) {
      i = 0;
      if (s.length % 2) { out.push(104, s.charCodeAt(0) - 32, 99); i = 1; } else out.push(105);
      for (; i < s.length; i += 2) out.push(+s.substr(i, 2));
    } else {
      out.push(104);
      for (i = 0; i < s.length; i++) { var c = s.charCodeAt(i); if (c < 32 || c > 126) throw new Error('This barcode has a letter that cannot be printed: ' + s); out.push(c - 32); }
    }
    var sum = out[0];
    for (i = 1; i < out.length; i++) sum += out[i] * i;
    out.push(sum % 103, 106);
    return out;
  }
  function c128bars(text) {                 // [[x, w], ...] in modules, and the total width in modules
    var codes = c128codes(text), x = 0, bars = [];
    codes.forEach(function (v) {
      var p = C128[v];
      for (var k = 0; k < p.length; k++) { var w = +p[k]; if (k % 2 === 0) bars.push([x, w]); x += w; }
    });
    return {bars: bars, width: x};
  }
  W.c128bars = c128bars;
  function barSvg(text, maxMm, hMm) {
    var b = c128bars(text), mod = Math.min(0.25, maxMm / b.width), w = +(b.width * mod).toFixed(3), d = '';
    b.bars.forEach(function (r) { d += 'M' + r[0] + ' 0h' + r[1] + 'v100h-' + r[1] + 'z'; });
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + w + 'mm" height="' + hMm + 'mm" viewBox="0 0 ' + b.width + ' 100" preserveAspectRatio="none" ' +
      'shape-rendering="crispEdges"><path d="' + d + '" fill="#000"/></svg>';
  }

  /* ---------------- the label ---------------- */
  var LCSS = '.lbl{width:38mm;height:28mm;box-sizing:border-box;padding:1.4mm 1.6mm 1.4mm;overflow:hidden;display:flex;flex-direction:column;align-items:center;justify-content:center;' +
    'font-family:Arial,Helvetica,sans-serif;color:#000;background:#fff}' +
    '.lbl .nm{width:100%;font-size:2.75mm;line-height:3.05mm;max-height:6.1mm;overflow:hidden;font-weight:700;text-align:center;word-break:break-word}' +
    '.lbl .wt{font-size:4.3mm;line-height:4.7mm;font-weight:700;text-align:center;white-space:nowrap}' +
    '.lbl .bc{margin-top:0.6mm;line-height:0;text-align:center}.lbl .bc svg{display:block}' +
    '.lbl .no{font-size:2.55mm;line-height:3mm;letter-spacing:0.25mm;text-align:center;white-space:nowrap;font-family:Arial,Helvetica,sans-serif}';
  function labelHtml(d) {
    var hasW = !!d.weight;
    return '<div class="lbl"><div class="nm">' + esc(d.name) + '</div>' + (hasW ? '<div class="wt">' + esc(d.weight) + '</div>' : '') +
      '<div class="bc">' + barSvg(d.barcode, 34.4, hasW ? 10 : 12.5) + '</div><div class="no">' + esc(d.barcode) + '</div></div>';
  }
  /* v15h1: the shop's roll has 2 labels side by side (2-up, about 80 mm wide): one printed page = one row of the roll.
     Kept on each computer (its own roll and printer): labels across, gap between them, edge, and a small move right / down. */
  var RK = 'bcl_roll', ROLL0 = {across: 2, gap: 2, side: 1, dx: 0, dy: 0};
  function roll() {
    var r = {}, o = {};
    try { r = JSON.parse(localStorage.getItem(RK) || '{}') || {}; } catch (e) {}
    for (var k in ROLL0) o[k] = r[k] !== '' && r[k] != null && isFinite(+r[k]) ? +r[k] : ROLL0[k];
    o.across = o.across === 1 ? 1 : 2;
    o.gap = Math.min(Math.max(o.gap, 0), 20); o.side = Math.min(Math.max(o.side, 0), 20);
    o.dx = Math.min(Math.max(o.dx, -15), 15); o.dy = Math.min(Math.max(o.dy, -10), 10);
    return o;
  }
  function saveRoll(o) { try { localStorage.setItem(RK, JSON.stringify(o)); } catch (e) {} }
  function rowWidth(o) { return Math.round((o.across * 38 + (o.across - 1) * o.gap + 2 * o.side) * 100) / 100; }
  function rollText(o) { return o.across === 2 ? '2 labels side by side, row ' + rowWidth(o) + ' x 28 mm' : '1 label across, ' + rowWidth(o) + ' x 28 mm'; }
  function printLabels(d) {
    var f = $('bclfr');
    if (!f) {
      f = D.createElement('iframe'); f.id = 'bclfr'; f.setAttribute('aria-hidden', 'true'); f.title = 'labels';
      f.style.cssText = 'position:fixed;right:0;bottom:0;width:1px;height:1px;border:0;opacity:0;pointer-events:none';
      D.body.appendChild(f);
    }
    var o = roll(), w = rowWidth(o), one = labelHtml(d), n = Math.max(1, Math.min(1000, +d.count || 1)), rows = Math.ceil(n / o.across), body = [];
    for (var r = 0; r < rows; r++) {
      var cells = '';
      for (var c = 0; c < o.across; c++) {
        var k = r * o.across + c, x = o.side + c * (38 + o.gap) + o.dx;
        cells += '<div class="cell" style="left:' + x.toFixed(2) + 'mm;top:' + o.dy.toFixed(2) + 'mm">' + (k < n ? one : '') + '</div>';
      }
      body.push('<div class="pg' + (r === rows - 1 ? ' last' : '') + '">' + cells + '</div>');
    }
    var html = '<!doctype html><html><head><meta charset="utf-8"><title>' + esc(d.name + ' ' + (d.weight || '')) + '</title><style>' +
      '@page{size:' + w + 'mm 28mm;margin:0}html,body{margin:0;padding:0;background:#fff}' +
      '.pg{position:relative;width:' + w + 'mm;height:28mm;overflow:hidden;page-break-after:always;break-after:page}.pg.last{page-break-after:auto;break-after:auto}' +
      '.cell{position:absolute;width:38mm;height:28mm;overflow:hidden}' +
      '*{-webkit-print-color-adjust:exact;print-color-adjust:exact}' + LCSS + '</style></head><body>' + body.join('') + '</body></html>';
    var doc = f.contentWindow.document;
    doc.open(); doc.write(html); doc.close();
    setTimeout(function () { try { f.contentWindow.focus(); f.contentWindow.print(); } catch (e) { say('Could not open printing: ' + e.message, false); } }, 250);
  }
  W.bclPrintLabels = printLabels;

  /* ---------------- the screen ---------------- */
  var S = {it: null, info: null, hits: [], hi: 0, busy: false};
  var css = D.createElement('style');
  css.textContent = '#bcl .row{align-items:flex-end}#bcl .srch{position:relative;flex:2 1 280px}#bcl .srch input{width:100%;box-sizing:border-box}' +
    '#bcl .hits{position:absolute;z-index:30;left:0;right:0;top:100%;background:var(--card,#fff);border:1px solid #cbd5e1;border-radius:6px;max-height:300px;overflow:auto;box-shadow:0 6px 18px rgba(0,0,0,.12)}' +
    '#bcl .hits div{padding:7px 9px;cursor:pointer;border-bottom:1px solid #eef2f7}#bcl .hits div.on,#bcl .hits div:hover{background:#e0e7ff}' +
    '#bcl .hits small{opacity:.7}#bcl .pv{display:flex;gap:18px;flex-wrap:wrap;align-items:flex-start;margin-top:10px}' +
    '#bcl .pvbox{width:114mm;height:84mm;max-width:100%;overflow:hidden;border:1px dashed #94a3b8;border-radius:6px;background:#fff}' +
    '#bcl .pvbox .lbl{transform:scale(3);transform-origin:0 0}#bcl .big{font-size:18px}#bcl .pill2{display:inline-block;padding:2px 8px;border-radius:10px;background:#e0e7ff;font-size:12px}' +
    '#bcl table td,#bcl table th{padding:5px 7px}#bcl .mono{font-family:monospace}' +
    '@media(max-width:600px){#bcl .pvbox{width:76mm;height:56mm}#bcl .pvbox .lbl{transform:scale(2)}}' + LCSS;
  D.head.appendChild(css);

  function find(q) {
    q = String(q || '').trim().toLowerCase(); if (q.length < 2) return [];
    var words = q.split(/\s+/).filter(Boolean), out = [];
    itemsList().some(function (it) {
      var t = (it.label || it.name || '').toLowerCase() + ' ' + (it.barcode || '');
      if (words.every(function (w) { return t.indexOf(w) >= 0; })) out.push(it);
      return out.length >= 25;
    });
    out.sort(function (a, b) { return (isKg(b) ? 1 : 0) - (isKg(a) ? 1 : 0); });
    return out;
  }
  function drawHits() {
    var h = $('bclh'); if (!h) return;
    if (!S.hits.length) { h.style.display = 'none'; h.innerHTML = ''; return; }
    h.style.display = '';
    h.innerHTML = S.hits.map(function (it, i) {
      return '<div data-i="' + i + '" class="' + (i === S.hi ? 'on' : '') + '"><b>' + esc(it.label || it.name) + '</b> <small>' + esc(it.unit) + (it.barcode ? ' &middot; ' + esc(it.barcode) : '') + '</small></div>';
    }).join('');
    h.querySelectorAll('div[data-i]').forEach(function (d) { d.onmousedown = function (e) { e.preventDefault(); choose(S.hits[+d.getAttribute('data-i')]); }; });
  }
  function weightOpts(info) {
    var kg = info && info.item.kg, ws = (info && info.weights) || [1000, 500, 250, 100, 2000, 5000, 200, 50].map(function (g) { return {grams: g, weight: wlabel(g)}; });
    var made = {}; ((info && info.packs) || []).forEach(function (p) { made[p.grams] = 1; });
    var h = ws.map(function (w) { return '<option value="' + w.grams + '"' + (kg ? '' : ' disabled') + '>' + esc(w.weight) + (made[w.grams] ? '  (made)' : '') + '</option>'; }).join('');
    ((info && info.packs) || []).forEach(function (p) { if (!ws.some(function (w) { return +w.grams === +p.grams; })) h += '<option value="' + p.grams + '">' + esc(p.weight) + '  (made)</option>'; });
    return h + '<option value="other"' + (kg ? '' : ' disabled') + '>Other weight (grams)...</option><option value="0">Item\'s own barcode (no weight)</option>';
  }
  async function choose(it, grams) {
    S.hits = []; drawHits();
    if (!it) return;
    $('bcli').value = it.label || it.name;
    S.it = it; S.info = null; say('');
    try { S.info = await W.api('GET', '/api/packs/item?item_id=' + it.id, null, 0, 0, 1); } catch (e) { say(e.message, false); return; }
    var sel = $('bclw'); if (!sel) return;
    sel.innerHTML = weightOpts(S.info);
    if (grams != null) sel.value = String(grams);
    else if (!S.info.item.kg) sel.value = '0';
    else { var last = ''; try { last = localStorage.getItem(LS) || ''; } catch (e) {} sel.value = last && sel.querySelector('option[value="' + last + '"]:not([disabled])') ? last : '1000'; }
    onWeight();
    drawPacks();
    if (!S.info.item.kg) say(S.info.item.label + ' is kept in ' + S.info.item.unit + ', not in KG: only its own barcode can be printed. (Weight labels are for KG items.)', false);
    if (grams == null) sel.focus(); else { $('bcln').focus(); $('bcln').select(); }
  }
  function grams() {
    var v = $('bclw') ? $('bclw').value : '';
    if (v === 'other') { var g = Math.round(+($('bclg').value || 0)); return g > 0 ? g : NaN; }
    return +v;
  }
  function current() {
    if (!S.info) return null;
    var g = grams(), it = S.info.item;
    if (g === 0) return {name: it.label, weight: '', barcode: it.barcode || '', grams: 0};
    if (!(g > 0)) return null;
    return {name: it.pack_name || it.label, weight: wlabel(g), barcode: '2' + ('00000000' + it.id).slice(-8) + ('00000' + g).slice(-5), grams: g};
  }
  function onWeight() {
    var o = $('bclw') && $('bclw').value === 'other';
    if ($('bclgl')) $('bclgl').style.display = o ? '' : 'none';
    preview();
  }
  function preview() {
    var box = $('bclpv'), nt = $('bclpn'); if (!box) return;
    var d = current();
    if (!d) { box.innerHTML = ''; nt.innerHTML = '<span class="muted">Choose the item and the weight.</span>'; return; }
    if (!d.barcode) { box.innerHTML = ''; nt.innerHTML = 'This item has no barcode yet. <b>Print</b> gives it the ERP\'s own number (2000 + item number) and prints it.'; return; }
    try { box.innerHTML = labelHtml(d); } catch (e) { box.innerHTML = ''; nt.textContent = e.message; return; }
    var it = S.info.item, n = Math.max(1, +$('bcln').value || 1);
    nt.innerHTML = 'Barcode <b class="mono">' + esc(d.barcode) + '</b>' + (d.grams ? ' &middot; always the same for <b>' + esc(it.label) + ' ' + esc(d.weight) + '</b>' : ' (the item\'s own barcode)') +
      (d.grams ? '<br>Scanned at the POS: ' + (d.grams / 1000) + ' KG x Rs ' + fm(it.sale_price) + '/KG (retail list rate) = <b>Rs ' + fm(Math.round(d.grams * it.sale_price / 10) / 100) + '</b> a packet; ' +
        (d.grams / 1000) + ' KG off the stock.' : '') + '<br>' + n + ' label' + (n > 1 ? 's' : '') + ' of 38 x 28 mm.';
  }
  function drawPacks() {
    var el = $('bclp'); if (!el) return;
    var L = (S.info && S.info.packs) || [];
    el.innerHTML = !S.info ? '' : !S.info.item.kg ? '' : L.length ?
      '<h3 style="margin:0 0 6px">Weights already made for ' + esc(S.info.item.label) + '</h3><div style="overflow-x:auto"><table><tr><th>Weight</th><th>Barcode</th><th class="r">Labels printed</th><th>Last printed</th><th></th></tr>' +
      L.map(function (p) {
        return '<tr><td><b>' + esc(p.weight) + '</b></td><td class="mono">' + esc(p.barcode) + '</td><td class="r">' + fm(p.labels) + '</td><td>' + esc(dmy(p.last_at)) + ' ' + esc(p.added_by || '') + '</td>' +
          '<td><a class="l" data-g="' + p.grams + '">Print again</a></td></tr>';
      }).join('') + '</table></div>' : '<p class="muted">No weight made for this item yet. The first print makes its barcode (it never changes after that).</p>';
    el.querySelectorAll('a[data-g]').forEach(function (a) { a.onclick = function () { $('bclw').value = a.getAttribute('data-g'); onWeight(); $('bcln').focus(); $('bcln').select(); }; });
  }
  async function recent() {
    var el = $('bclr'); if (!el) return;
    var L;
    try { L = await W.api('GET', '/api/packs/recent', null, 0, 0, 1); } catch (e) { el.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    el.innerHTML = L.length ? '<div style="overflow-x:auto"><table><tr><th>Item</th><th>Weight</th><th>Barcode</th><th class="r">Labels</th><th>Last printed</th><th></th></tr>' +
      L.map(function (p, i) {
        return '<tr><td>' + esc(p.item) + '</td><td><b>' + esc(p.weight) + '</b></td><td class="mono">' + esc(p.barcode) + '</td><td class="r">' + fm(p.labels) + '</td><td>' + esc(dmy(p.last_at)) + '</td>' +
          '<td><a class="l" data-r="' + i + '">Print again</a></td></tr>';
      }).join('') + '</table></div>' : '<p class="muted">Nothing printed yet.</p>';
    el.querySelectorAll('a[data-r]').forEach(function (a) {
      a.onclick = function () { var p = L[+a.getAttribute('data-r')], it = byId(p.item_id); if (it) { W.scrollTo(0, 0); choose(it, p.grams); } else say('Item not in the list (refresh the page)', false); };
    });
  }
  async function doPrint() {
    if (S.busy) return;
    if (!S.info) { say('Choose the item first (type its name or scan its barcode).', false); $('bcli').focus(); return; }
    var g = grams(), n = Math.round(+$('bcln').value || 0);
    if (!(g >= 0)) { say('Type the weight in grams (for example 750).', false); $('bclg').focus(); return; }
    if (!(n >= 1 && n <= 1000)) { say('How many labels? 1 to 1000.', false); $('bcln').focus(); return; }
    S.busy = true; $('bclb').disabled = true;
    try {
      var r = await W.api('POST', '/api/packs/make', {item_id: S.info.item.id, grams: g, count: n});
      try { if (g) localStorage.setItem(LS, String(g)); } catch (e) {}
      printLabels({name: r.item, weight: r.weight, barcode: r.barcode, count: r.count});
      say(r.count + ' label' + (r.count > 1 ? 's' : '') + ' sent to the printer: ' + r.item + (r.weight ? ' ' + r.weight : '') + ', barcode ' + r.barcode +
        (r.new && r.grams ? ' (new barcode made)' : r.new ? ' (the item got this barcode now)' : '') + '.', true);
      if (r.new && !r.grams && S.it) { S.it.barcode = r.barcode; }
      S.info = await W.api('GET', '/api/packs/item?item_id=' + S.info.item.id, null, 0, 0, 1);
      var keep = $('bclw').value; $('bclw').innerHTML = weightOpts(S.info); $('bclw').value = keep; onWeight();
      drawPacks(); recent();
    } catch (e) { say(e.message, false); }
    S.busy = false; $('bclb').disabled = false;
  }
  function onScanOrEnter() {
    var v = $('bcli').value.trim();
    if (S.hits.length) { choose(S.hits[S.hi]); return; }
    if (!v) return;
    var pk = W.packOf(v);
    if (pk) { choose(pk.item, pk.grams); return; }
    var it = plainOwner(v);
    if (it) { choose(it); return; }
    S.hits = find(v); S.hi = 0; drawHits();
    if (S.hits.length === 1) choose(S.hits[0]);
    else if (!S.hits.length) say('Nothing found for "' + v + '"', false);
  }

  W.SCREENS.bclabels = async function () {
    if (!can('barcode')) { $('main').innerHTML = '<h2>Item Barcode Printing</h2><div class="msg e">You do not have permission for barcodes.</div>'; return; }
    S = {it: null, info: null, hits: [], hi: 0, busy: false};
    $('main').innerHTML = '<div id="bcl"><h2>Item Barcode Printing</h2><div class="card">' +
      '<p class="muted" style="margin-top:0">Choose the item and the weight, type how many labels, then <b>Print</b> (Enter moves to the next box). No bill is made. ' +
      'The stock stays one item in KG: a 500 GM label scanned at the POS, stock audit or purchase is 0.5 KG of that item.</p>' +
      '<div class="row"><label class="srch">Item (type the name or scan its barcode)<input id="bcli" autocomplete="off" placeholder="e.g. anjeer, or scan"><div id="bclh" class="hits" style="display:none"></div></label>' +
      '<label>Weight<select id="bclw">' + weightOpts(null) + '</select></label>' +
      '<label id="bclgl" style="display:none">Grams<input id="bclg" type="number" min="1" max="50000" step="1" style="width:100px" placeholder="750"></label>' +
      '<label>Labels<input id="bcln" type="number" min="1" max="1000" step="1" value="1" style="width:90px"></label>' +
      '<button id="bclb" type="button" class="big">Print</button></div><div id="bclm"></div>' +
      '<details id="bclrs" style="margin-top:8px"><summary style="cursor:pointer">Label roll on this computer: <b id="bclrt"></b> (change)</summary>' +
      '<div class="row" style="margin-top:6px"><label>Labels across<select id="bcra"><option value="2">2 side by side</option><option value="1">1 (single row roll)</option></select></label>' +
      '<label>Gap between (mm)<input id="bcrg" type="number" step="0.5" min="0" max="20" style="width:80px"></label>' +
      '<label>Edge (mm)<input id="bcrs" type="number" step="0.5" min="0" max="20" style="width:80px"></label>' +
      '<label>Move right (mm, minus = left)<input id="bcrx" type="number" step="0.5" min="-15" max="15" style="width:90px"></label>' +
      '<label>Move down (mm, minus = up)<input id="bcry" type="number" step="0.5" min="-10" max="10" style="width:90px"></label>' +
      '<button id="bcrp" type="button" class="sec2">Print 1 test row</button></div>' +
      '<p class="muted" style="margin:4px 0 0">One print = one row of the roll. If the print is not in the middle of each label, move it 1 mm at a time and print a test row. ' +
      'Saved on this computer only.</p></details>' +
      '<div class="pv"><div class="pvbox" id="bclpv"></div><div style="flex:1 1 240px" id="bclpn"></div></div></div>' +
      '<div class="card" id="bclp"></div>' +
      '<div class="card"><h3 style="margin:0 0 6px">Recently printed</h3><div id="bclr"></div></div>' +
      '<div class="card"><details><summary style="cursor:pointer;font-weight:bold">Printer: Zebra GK888t, labels 38 x 28 mm</summary><ol style="margin:8px 0 0 18px;line-height:1.6">' +
      '<li>Print from the counter computer that has the Zebra (USB), from its "Barcode labels" Chrome shortcut.</li>' +
      '<li>In the Zebra driver (ZDesigner GK888t): Printing Preferences &rarr; Page Setup &rarr; Stocks &rarr; New: the whole row of the roll, 80.0 mm x 28.0 mm for 2 labels side by side ' +
      '(38.0 x 28.0 mm for a single roll), Labels with gaps; Orientation Portrait.</li>' +
      '<li>First time only: print one label with the normal Chrome print box, choose the Zebra, Margins: None, Scale: Default, Headers and footers: off. After that the shortcut prints straight away.</li>' +
      '<li>If a label prints half on two labels: hold the Zebra\'s Feed button until the light flashes twice, then let go (it measures the labels).</li></ol></details></div></div>';
    var inp = $('bcli');
    inp.oninput = function () { var v = inp.value.trim(); if (W.packOf(v) || /^\d{8,}$/.test(v)) { S.hits = []; drawHits(); return; } S.hits = find(v); S.hi = 0; drawHits(); };
    inp.onkeydown = function (e) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { if (!S.hits.length) return; e.preventDefault(); S.hi = (S.hi + (e.key === 'ArrowDown' ? 1 : -1) + S.hits.length) % S.hits.length; drawHits(); return; }
      if (e.key === 'Escape') { S.hits = []; drawHits(); return; }
      if (e.key === 'Enter') { e.preventDefault(); onScanOrEnter(); }
    };
    inp.onblur = function () { setTimeout(function () { S.hits = []; drawHits(); }, 150); };
    $('bclw').onchange = onWeight;
    $('bclw').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); if (this.value === 'other') { $('bclg').focus(); } else { $('bcln').focus(); $('bcln').select(); } } };
    $('bclg').oninput = preview;
    $('bclg').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); $('bcln').focus(); $('bcln').select(); } };
    $('bcln').oninput = preview;
    $('bcln').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); doPrint(); } };
    $('bclb').onclick = doPrint;
    var ro = roll(), put = function (o) { $('bcra').value = String(o.across); $('bcrg').value = o.gap; $('bcrs').value = o.side; $('bcrx').value = o.dx; $('bcry').value = o.dy; $('bclrt').textContent = rollText(o); };
    put(ro);
    ['bcra', 'bcrg', 'bcrs', 'bcrx', 'bcry'].forEach(function (id) {
      $(id).onchange = function () {
        var o = roll(); o.across = +$('bcra').value === 1 ? 1 : 2; o.gap = +$('bcrg').value || 0; o.side = +$('bcrs').value || 0; o.dx = +$('bcrx').value || 0; o.dy = +$('bcry').value || 0;
        saveRoll(o); put(roll());
      };
    });
    $('bcrp').onclick = function () {
      var d = current();
      if (!d || !d.barcode) { say('Choose an item (and weight) first, then print the test row.', false); return; }
      var o = roll(); printLabels({name: d.name, weight: d.weight, barcode: d.barcode, count: o.across});
      say('Test row sent (' + o.across + ' label' + (o.across > 1 ? 's' : '') + ', not counted). Check that each print sits in the middle of its label.', true);
    };
    preview(); recent();
    inp.focus();
  };

  /* ---------------- menu: Stock > Item Barcode Printing ---------------- */
  function menu() {
    if (!Array.isArray(W.MENU)) return false;
    var g = W.MENU.filter(function (x) { return x.k === 'stk'; })[0] || W.MENU.filter(function (x) { return x.k === 'tool'; })[0];
    if (g && !g.items.some(function (x) { return x[1] === 'bclabels'; })) g.items.push(['Item Barcode Printing', 'bclabels', '', 'barcode']);
    return true;
  }
  if (!menu()) { var n = 0, t = setInterval(function () { if (menu() || ++n > 50) clearInterval(t); }, 100); }
})();
