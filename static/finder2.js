/* Karvaan v13b - search inside every screen.
   1. Item boxes (sale, purchase, returns, P.O., transfer...): a list of matching items opens while typing; any words of the name
      in any order ("atta 10"), the barcode or an old barcode; arrow keys + Enter, or tap. Stock shows beside each item.
   2. Long drop-down lists (vendor, customer, account, item...): a small search box beside the list.
   3. Long tables (lists and reports): "Is list mein dhoondein" box on top that hides the rows that do not match.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || W.__find13b) return;
  W.__find13b = 1;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function low(s) { return String(s == null ? '' : s).toLowerCase(); }
  function words(q) { return low(q).replace(/[^a-z0-9.؀-ۿ]+/g, ' ').trim().split(' ').filter(Boolean); }
  function fq(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 3}); }

  var css = D.createElement('style');
  css.textContent = '.f2-dd{position:fixed;z-index:9998;background:#fff;border:1px solid #cbd5e1;border-radius:8px;box-shadow:0 8px 24px rgba(15,23,42,.18);max-height:320px;overflow:auto;min-width:260px;font-size:13px}' +
    '.f2-dd .f2-o{padding:6px 10px;cursor:pointer;display:flex;gap:10px;align-items:baseline;border-bottom:1px solid #f1f5f9}.f2-dd .f2-o:last-child{border-bottom:0}' +
    '.f2-dd .f2-o.on,.f2-dd .f2-o:hover{background:#eef2ff}.f2-dd .f2-o b{font-weight:600;flex:1}.f2-dd .f2-o small{color:#64748b;white-space:nowrap}' +
    '.f2-dd .f2-n{padding:8px 10px;color:#64748b}.f2-sq{display:block;width:100%;box-sizing:border-box;margin:0 0 3px;font-size:12.5px;padding:4px 7px}' +
    '.f2-tf{display:flex;gap:8px;align-items:center;margin:6px 0}.f2-tf input{flex:1;max-width:360px;padding:5px 8px}.f2-tf span{font-size:12px;color:#64748b}' +
    '@media (max-width:760px){.f2-dd{left:8px!important;right:8px!important;min-width:0}.f2-dd .f2-o{padding:10px}}@media print{.f2-tf,.f2-sq,.f2-dd{display:none!important}}';
  D.head.appendChild(css);

  /* ---------------- 1. item boxes ---------------- */
  function pool(inp) {
    var L = inp.getAttribute('data-list') === 'orditems' ? (W.ITEMS || []).filter(function (i) { return i.active && i.category === 'Goods'; })
      : (typeof W.itemPool === 'function' ? W.itemPool() : (W.ITEMS || []).filter(function (i) { return i.active; }));
    return L || [];
  }
  function search(inp, q) {
    var raw = String(q || '').trim(); if (!raw) return [];
    var w = words(raw), P = pool(inp), exact = [], first = [], rest = [];
    for (var k = 0; k < P.length; k++) {
      var it = P[k], lab = low(it.label);
      if ((it.barcode && it.barcode === raw) || (it.old_barcodes && (' ' + it.old_barcodes + ' ').indexOf(' ' + raw + ' ') >= 0)) { exact.push(it); continue; }
      if (!w.length || !w.every(function (x) { return lab.indexOf(x) >= 0; })) continue;
      if (lab.indexOf(w[0]) === 0) first.push(it); else rest.push(it);
      if (first.length + rest.length > 300) break;
    }
    return exact.concat(first, rest).slice(0, 15);
  }
  var DD = null;
  function closeDD() { if (DD) { DD.el.remove(); DD = null; } }
  function place(inp, el) {
    var r = inp.getBoundingClientRect(), below = W.innerHeight - r.bottom;
    el.style.left = Math.max(4, r.left) + 'px'; el.style.minWidth = Math.max(260, r.width) + 'px';
    if (below < 200 && r.top > below) { el.style.top = ''; el.style.bottom = (W.innerHeight - r.top + 2) + 'px'; }
    else { el.style.bottom = ''; el.style.top = (r.bottom + 2) + 'px'; }
  }
  function show(inp) {
    var q = inp.value, L = search(inp, q);
    if (!String(q).trim()) { closeDD(); return; }
    if (!DD || DD.inp !== inp) { closeDD(); var el = D.createElement('div'); el.className = 'f2-dd'; D.body.appendChild(el); DD = {el: el, inp: inp, on: 0, L: []}; }
    DD.L = L; DD.on = L.length ? 0 : -1;
    DD.el.innerHTML = L.length ? L.map(function (it, i) {
      return '<div class="f2-o' + (i === 0 ? ' on' : '') + '" data-i="' + i + '"><b>' + esc(it.label) + '</b><small>' + esc(it.barcode || '') + '</small><small>Stock ' + fq(it.on_hand) + '</small></div>';
    }).join('') : '<div class="f2-n">Koi item nahi mila. Naam ke aur hisse likhein (jaise "atta 10") ya barcode.</div>';
    place(inp, DD.el);
    DD.el.querySelectorAll('.f2-o').forEach(function (o) {
      o.onmousedown = function (ev) { ev.preventDefault(); };
      o.onclick = function () { pick(inp, DD.L[+o.getAttribute('data-i')]); };
    });
  }
  function mark(i) {
    if (!DD || !DD.L.length) return;
    DD.on = Math.max(0, Math.min(DD.L.length - 1, i));
    DD.el.querySelectorAll('.f2-o').forEach(function (o) { o.classList.toggle('on', +o.getAttribute('data-i') === DD.on); });
    var a = DD.el.querySelector('.f2-o.on'); if (a && a.scrollIntoView) a.scrollIntoView({block: 'nearest'});
  }
  function pick(inp, it) {
    if (!it) return;
    closeDD();
    var fired = false, f = function () { fired = true; };
    inp.addEventListener('change', f);
    inp.value = it.label;
    if (D.activeElement === inp) inp.blur();                  // the browser's own "change" (only one, even if the screen redraws the row)
    inp.removeEventListener('change', f);
    if (!fired && inp.isConnected) inp.dispatchEvent(new Event('change', {bubbles: true}));
  }
  function attachItem(inp) {
    if (inp._f2 || inp.id === 'oit' || inp.id === 'rvit') return;    // orders and receiving have their own tap list
    inp._f2 = 1;
    inp.setAttribute('data-list', inp.getAttribute('list') || ''); inp.removeAttribute('list');   // our list instead of the browser's
    inp.setAttribute('autocomplete', 'off');
    inp.addEventListener('input', function (e) { if (e.isTrusted !== false) show(inp); });
    inp.addEventListener('focus', function () { if (inp.value.trim() && !search(inp, inp.value).some(function (x) { return x.label === inp.value; })) show(inp); });
    inp.addEventListener('blur', function () { setTimeout(function () { if (DD && DD.inp === inp) closeDD(); }, 180); });
    inp.addEventListener('keydown', function (e) {
      if (!DD || DD.inp !== inp) { if (e.key === 'ArrowDown' && inp.value.trim()) { show(inp); e.preventDefault(); } return; }
      if (e.key === 'ArrowDown') { e.preventDefault(); mark(DD.on + 1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); mark(DD.on - 1); }
      else if (e.key === 'Escape') { closeDD(); }
      else if (e.key === 'Enter' || e.key === 'Tab') {
        var it = DD.L[DD.on];
        if (it && (DD.L.length === 1 || DD.on > 0 || e.key === 'Enter' && it.label !== inp.value)) {
          if (e.key === 'Enter') { e.preventDefault(); e.stopImmediatePropagation(); }
          pick(inp, it);
        } else closeDD();
      }
    }, true);
  }
  W.addEventListener('scroll', function () { if (DD) place(DD.inp, DD.el); }, true);
  W.addEventListener('resize', function () { if (DD) place(DD.inp, DD.el); });

  /* ---------------- 2. long drop-down lists ---------------- */
  function attachSelect(s) {
    if (s._f2 || s.multiple || s.options.length < 15 || s.closest('table,.dr-bar,.gs-ov') || s.getAttribute('data-svq')) return;
    var pv = s.previousElementSibling;
    if (pv && pv.tagName === 'INPUT' && (pv.type === 'search' || /search|dhoond/i.test(pv.placeholder || ''))) return;   // it has one already
    s._f2 = 1;
    var all = null, mine = false;
    function grab() { all = [].map.call(s.options, function (o) { return {v: o.value, t: o.text, g: o.parentNode && o.parentNode.tagName === 'OPTGROUP' ? o.parentNode.label : ''}; }); }
    var q = D.createElement('input'); q.type = 'search'; q.className = 'f2-sq'; q.autocomplete = 'off'; q.placeholder = 'Search (dhoondein)...';
    q.style.maxWidth = Math.max(140, s.offsetWidth || 0) + 'px';
    s.parentNode.insertBefore(q, s);
    try { new MutationObserver(function () { if (!mine && !q.value) all = null; }).observe(s, {childList: true, subtree: true}); } catch (e) {}
    var tm = null, sent = s.value;
    s.addEventListener('change', function () { sent = s.value; });
    q.addEventListener('focus', function () { if (!q.value) grab(); });
    q.addEventListener('input', function () {
      if (!all) grab();
      var w = words(q.value), was = s.value;
      var list = all.filter(function (o, i) { var t = low(o.t + ' ' + o.g); return !w.length || (i === 0 && o.v === '') || w.every(function (x) { return t.indexOf(x) >= 0; }); });
      mine = true;
      var h = '', grp = null;
      list.forEach(function (o) {
        if (o.g !== grp) { if (grp) h += '</optgroup>'; grp = o.g; if (grp) h += '<optgroup label="' + esc(grp) + '">'; }
        h += '<option value="' + esc(o.v) + '">' + esc(o.t) + '</option>';
      });
      if (grp) h += '</optgroup>';
      s.innerHTML = h;
      setTimeout(function () { mine = false; }, 0);
      var vals = list.map(function (o) { return o.v; }), real = list.filter(function (o) { return o.v !== ''; });
      var keep = vals.indexOf(was) >= 0 && (was || !w.length) ? was : (w.length && real.length ? real[0].v : (vals[0] || ''));
      s.value = keep;
      clearTimeout(tm);
      if (s.value !== sent) tm = setTimeout(function () { if (s.value !== sent) s.dispatchEvent(new Event('change', {bubbles: true})); }, 400);
    });
    q.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); s.focus(); } });
  }

  /* ---------------- 3. long tables ---------------- */
  function bodyRows(t) { return [].filter.call(t.rows, function (r) { return !r.querySelector('th') && !/\b(tot|total)\b/.test(r.className || ''); }); }
  function hasSearch(main) {
    return [].some.call(main.querySelectorAll('input'), function (i) {
      return !i.classList.contains('f2-sq') && !i.closest('.f2-tf,.dr-bar') && (i.type === 'search' || /search|dhoond|filter/i.test(i.placeholder || ''));
    });
  }
  function filterTable(t, q) {
    var w = words(q), n = 0, all = 0;
    bodyRows(t).forEach(function (r) {
      all++;
      var ok = !w.length || (function () { var x = low(r.textContent); return w.every(function (k) { return x.indexOf(k) >= 0; }); })();
      r.style.display = ok ? '' : 'none'; if (ok) n++;
    });
    return [n, all];
  }
  function attachTable(t, main) {
    if (t._f2 || t.closest('.dr-bar,.gs-ov,.f2-dd') || /\bcf-t\b/.test(t.className || '') || t.querySelector('input,select,textarea') || bodyRows(t).length < 8) return;
    t._f2 = 1;
    var box = t.previousElementSibling;
    if (!box || !box.classList || !box.classList.contains('f2-tf')) {
      box = D.createElement('div'); box.className = 'f2-tf';
      box.innerHTML = '<input type="search" autocomplete="off" placeholder="Is list mein dhoondein (search in this list)"><span></span>';
      t.parentNode.insertBefore(box, t);
    }
    var inp = box.querySelector('input'), cnt = box.querySelector('span');
    inp.oninput = function () { var r = filterTable(t, inp.value); cnt.textContent = inp.value.trim() ? r[0] + ' / ' + r[1] : ''; };
    if (inp.value) inp.oninput();
  }

  /* ---------------- watch the screen ---------------- */
  var pend = false;
  function scan() {
    pend = false;
    var main = $('main'); if (!main) return;
    main.querySelectorAll('input[list="itemdl"], input[list="orditems"], input.ipick').forEach(attachItem);
    main.querySelectorAll('select').forEach(attachSelect);
    if (!hasSearch(main)) main.querySelectorAll('table').forEach(function (t) { attachTable(t, main); });
    if (DD && !D.body.contains(DD.inp)) closeDD();
  }
  var mo = new MutationObserver(function () { if (!pend) { pend = true; setTimeout(scan, 120); } });
  function watch() { var m = $('main'); if (m && !m._f2w) { m._f2w = 1; mo.observe(m, {childList: true, subtree: true}); scan(); } }
  watch();
  var sh = W.shell;
  if (typeof sh === 'function') W.shell = function () { var x = sh.apply(this, arguments); setTimeout(watch, 0); return x; };
})();
