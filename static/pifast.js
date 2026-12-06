/* Karvaan v17pr - Purchase Invoice, market style (on top of purchase.js; the bill, its maths and saving stay the same).
   - Tool bar: New, Save (Ctrl+S), Hold, Item Ledger (Alt+L), Price Inquiry (Alt+F9), TP Analysis (Alt+T), vendor's items (F2),
     all items (F1), receive note (F3), Import from Excel / Download Template, "Update Net TP" after saving.  F4 = vendor.
   - Product detail of the row you are on: stock, cost price, Net TP, last TP, this vendor's last TP, TP difference, sale price, M.R.P., GP.
   - Rows coloured: TP increase, TP decrease, new item (never bought), free (FOC); click a colour to see only those rows.
   - Totals strip: items, qty, amount, discount, after discount, GST, FED, special discount, gross net, invoice discount, advance tax, invoice amount.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (W.__pifast17) return;
  W.__pifast17 = 1;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function n0(x) { x = parseFloat(String(x == null ? '' : x).replace(/,/g, '')); return isFinite(x) ? x : 0; }
  function P(x) { return Math.round(n0(x) * 100); }
  function fp(p) { return (Math.round(n0(p)) / 100).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function fq(x) { return (Math.round(n0(x) * 1000) / 1000).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(2, 4) : s; }
  function lget(k, d) { try { var v = localStorage.getItem('pf-' + k); return v == null ? d : v; } catch (e) { return d; } }
  function lset(k, v) { try { localStorage.setItem('pf-' + k, v); } catch (e) {} }
  function A() { return W.pxApi; }
  function X() { var a = A(); return a ? a.X() : null; }
  function isPI() { var x = X(); return !!(x && x.t === 'PI' && $('pxt') && $('pfbar')); }
  function vend() { var e = $('dp'); return e ? e.value : ''; }
  var F = {cur: -1, flt: ''};

  var css = D.createElement('style');
  css.textContent =
    '.pf-bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;background:#1e3a5f;padding:7px 9px;border-radius:10px;margin:0 0 6px}' +
    '.pf-bar button{margin:0!important;padding:6px 10px!important;font-size:12.5px!important;border-radius:7px!important;background:#fff!important;color:#1e3a5f!important;border:1px solid #fff!important;font-weight:600;line-height:1.2;cursor:pointer}' +
    '.pf-bar button small{display:block;font-weight:400;font-size:10px;color:#64748b}.pf-bar button.pf-pri{background:#16a34a!important;color:#fff!important;border-color:#16a34a!important}' +
    '.pf-bar button.pf-pri small{color:#dcfce7}.pf-bar .pf-sep{width:1px;align-self:stretch;background:rgba(255,255,255,.35);margin:0 3px}' +
    '.pf-bar label.pf-chk{color:#fff;font-size:12.5px;font-weight:600;display:flex;align-items:center;gap:5px;margin:0 0 0 auto;cursor:pointer}.pf-bar label.pf-chk input{width:auto;margin:0}' +
    '.pf-keys{font-size:11px;color:#64748b;margin:0 2px 8px}' +
    '.pf-det{display:grid;grid-template-columns:2.1fr repeat(7,minmax(92px,1fr));gap:6px;margin:0 0 8px}' +
    '.pf-det>div{border:1px solid #dbe3ec;border-radius:8px;padding:5px 8px;background:#f8fafc;min-width:0}.pf-det span{display:block;font-size:10.5px;color:#b45309;font-weight:700;white-space:nowrap}' +
    '.pf-det b{font-size:15px;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pf-det small{display:block;color:#64748b;font-size:10.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}' +
    '.pf-det .pf-nm{background:#eff6ff;border-color:#bfdbfe}.pf-det .pf-nm b{color:#0369a1;font-size:14px}.pf-det .up b{color:#c2410c}.pf-det .dn b{color:#15803d}.pf-det .neg b{color:#b91c1c}' +
    '@media(max-width:1100px){.pf-det{grid-template-columns:repeat(4,1fr)}.pf-det .pf-nm{grid-column:1/-1}}' +
    '.pf-lg{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0 0 6px;font-size:12px}.pf-lg b{margin-right:4px;color:#334155}' +
    '.pf-lg a{display:inline-flex;align-items:center;gap:5px;border:1px solid #cbd5e1;border-radius:999px;padding:3px 10px;cursor:pointer;color:#0f172a;text-decoration:none;background:#fff}' +
    '.pf-lg a i{width:12px;height:12px;border-radius:3px;display:inline-block}.pf-lg a.on{border-color:#1e3a5f;box-shadow:0 0 0 2px #1e3a5f33;font-weight:700}' +
    '.px-t.pi tr.pfr-up td{background:#fff1e6!important}.px-t.pi tr.pfr-dn td{background:#e9f8ef!important}.px-t.pi tr.pfr-new td{background:#e8f0fe!important}' +
    '.px-t.pi tr.pfr-foc td{background:#e6fffa!important}.px-t.pi tr.pfr-cur td{box-shadow:inset 0 2px 0 #1e3a5f,inset 0 -2px 0 #1e3a5f}' +
    '.pf-tot{display:grid;grid-template-columns:repeat(12,minmax(84px,1fr));gap:0;border:1px solid #cbd5e1;border-radius:8px;overflow:hidden;margin-top:8px;background:#fff}' +
    '.pf-tot div{padding:5px 7px;border-right:1px solid #e2e8f0;min-width:0}.pf-tot div:last-child{border-right:0;background:#fef9c3}.pf-tot span{display:block;font-size:10.5px;color:#475569;font-weight:600;white-space:nowrap}' +
    '.pf-tot b{font-size:13.5px;white-space:nowrap;color:#9a3412}.pf-tot div:last-child b{font-size:15px;color:#0f172a}' +
    '@media(max-width:1100px){.pf-tot{grid-template-columns:repeat(4,1fr)}.pf-tot div{border-bottom:1px solid #e2e8f0}}' +
    '#pfpop{position:fixed;inset:0;background:rgba(15,23,42,.45);z-index:8900;display:flex;align-items:flex-start;justify-content:center;padding:5vh 12px 12px}' +
    '#pfpop .pfp{background:#fff;border-radius:12px;box-shadow:0 20px 50px rgba(0,0,0,.3);width:100%;max-width:1240px;max-height:88vh;display:flex;flex-direction:column;overflow:hidden;color:#0f172a}' +
    '#pfpop .pfp-h{display:flex;align-items:center;justify-content:space-between;background:#1e3a5f;color:#fff;padding:9px 14px}#pfpop .pfp-h b{font-size:15px;letter-spacing:.04em}' +
    '#pfpop .pfp-h button{background:transparent!important;border:0!important;color:#fff!important;font-size:22px;line-height:1;padding:0 4px!important;margin:0!important;cursor:pointer}' +
    '#pfpop .pfp-b{padding:10px 14px;overflow:auto}#pfpop .pfp-f{padding:8px 14px;border-top:1px solid #e2e8f0;display:flex;gap:8px;align-items:center;flex-wrap:wrap}' +
    '#pfpop table{border-collapse:collapse;width:100%;font-size:12.5px}#pfpop th{position:sticky;top:0;background:#e2e8f0;color:#0f172a;text-align:left;padding:5px 6px;font-size:11.5px;white-space:nowrap}' +
    '#pfpop td{padding:4px 6px;border-bottom:1px solid #eef2f7;white-space:nowrap}#pfpop td.r,#pfpop th.r{text-align:right}#pfpop tr.hi td{background:#e0f2fe}#pfpop tr.dis td{opacity:.5}' +
    '#pfpop tr.up td{background:#fff1e6}#pfpop tr.dn td{background:#e9f8ef}#pfpop tr.nw td{background:#e8f0fe}#pfpop .pfp-q{width:280px;margin:0 0 8px}#pfpop td.it{max-width:340px;overflow:hidden;text-overflow:ellipsis}' +
    '#pfpop .neg{color:#b91c1c;font-weight:600}#pfpop .pos{color:#15803d}#pfpop .mut{color:#64748b;font-size:11px}';
  D.head.appendChild(css);

  /* ---------------------------------------------------------------- one row's figures */
  function fig(r) {
    var c = r && r._c, inf = A() ? A().info(r) : null, it = r && r.item_id && W.itemOf ? W.itemOf(r.item_id) : null;
    if (!r || !r.item_id) return null;
    var ntp = c && c.qm ? c.stock * 1000 / c.qm : 0, ltp = inf ? P(inf.last_tp) : 0, vd = inf && inf.vendor && inf.vendor.found ? inf.vendor : null;
    var sale = r.sale === '' || r.sale == null ? (it ? P(it.sale_price) : 0) : P(r.sale), gp = sale && ntp ? sale - ntp : 0;
    var st = '';
    if (inf && !ltp && !inf.last_rate) st = 'new';
    else if (ltp && ntp && ntp - ltp > 0.5) st = 'up';
    else if (ltp && ntp && ntp - ltp < -0.5) st = 'dn';
    if (c && c.qm > 0 && !P(r.rate)) st = 'foc';
    return {r: r, c: c, inf: inf, it: it, ntp: ntp, ltp: ltp, vd: vd, vtp: vd ? P(vd.cost) : 0, sale: sale, old: it ? P(it.sale_price) : 0, mrp: P(r.mrp), gp: gp,
            gpp: ntp ? gp * 100 / ntp : 0, stock: inf && inf.stock != null ? inf.stock : (it ? it.on_hand : 0), st: st, name: it ? it.label || it.name : ''};
  }
  var ST = {up: ['TP Increase', '#fb923c'], dn: ['TP Decrease', '#22c55e'], 'new': ['New Item', '#60a5fa'], foc: ['FOC (free)', '#2dd4bf']};

  /* ---------------------------------------------------------------- after every refresh of the bill */
  W.pxAfter = function (b) {
    if (!isPI()) return;
    var x = X(), cnt = {all: 0, up: 0, dn: 0, 'new': 0, foc: 0};
    var T = {n: 0, q: 0, G: 0, d: 0, a1: 0, g: 0, f: 0, s: 0, net: 0};
    x.rows.forEach(function (r, i) {
      var bc = $('pbc' + i), tr = bc ? bc.closest('tr') : null, f = fig(r);
      if (!tr) return;
      tr.classList.remove('pfr-up', 'pfr-dn', 'pfr-new', 'pfr-foc', 'pfr-cur');
      if (i === F.cur) tr.classList.add('pfr-cur');
      if (f) {
        cnt.all++; if (f.st) { cnt[f.st]++; tr.classList.add('pfr-' + f.st); }
        if (f.c) { T.n++; T.q += f.c.qm; T.G += f.c.G; T.d += f.c.disc; T.a1 += f.c.a1; T.g += f.c.gst; T.f += f.c.fed; T.s += f.c.spd; T.net += f.c.net; }
      }
      tr.style.display = F.flt && f && f.st !== F.flt ? 'none' : (F.flt && !f && r.item_id ? 'none' : '');
    });
    var lg = $('pflg');
    if (lg) {
      lg.innerHTML = '<b>TP</b>' + '<a data-f=""' + (F.flt ? '' : ' class="on"') + '><i style="background:#e2e8f0"></i>All (' + cnt.all + ')</a>' +
        ['up', 'dn', 'new', 'foc'].map(function (k) { return '<a data-f="' + k + '"' + (F.flt === k ? ' class="on"' : '') + '><i style="background:' + ST[k][1] + '"></i>' + ST[k][0] + ' (' + cnt[k] + ')</a>'; }).join('');
      Array.prototype.forEach.call(lg.querySelectorAll('a'), function (a) { a.onclick = function () { F.flt = a.getAttribute('data-f'); W.pxAfter(b); }; });
    }
    var t = $('pftot');
    if (t) {
      var cells = [['Total Items', String(T.n)], ['Qty / Wt', fq(T.q / 1000)], ['Amount', fp(T.G)], ['Disc Amt', fp(T.d)], ['After Disc Amt', fp(T.a1)], ['GST Amt', fp(T.g)],
        ['FED Amt', fp(T.f)], ['Spe. Disc Amt', fp(T.s)], ['Gross Net Amount', fp(T.net)], ['Invoice Disc', fp(b ? b.disc : 0)], ['Advance Tax', fp(b ? b.at : 0)], ['Invoice Amount', fp(b ? b.total : T.net)]];
      t.innerHTML = cells.map(function (c) { return '<div><span>' + c[0] + '</span><b>' + c[1] + '</b></div>'; }).join('');
    }
    detail();
  };

  function detail() {
    var e = $('pfdet'); if (!e) return;
    var x = X(), r = x && F.cur >= 0 ? x.rows[F.cur] : null, f = fig(r);
    if (!f) {
      e.innerHTML = '<div class="pf-nm" style="grid-column:1/-1"><span>Product detail</span><small>Kisi row par click karein ya barcode scan karein: uska stock, Net TP, last TP, vendor ka last TP, sale price aur GP yahan dikhega.</small></div>';
      return;
    }
    var df = f.ltp ? f.ntp - f.ltp : 0, dp = f.ltp ? df * 100 / f.ltp : 0;
    function t(lab, val, sub, cls) { return '<div' + (cls ? ' class="' + cls + '"' : '') + '><span>' + lab + '</span><b>' + val + '</b>' + (sub ? '<small>' + sub + '</small>' : '') + '</div>'; }
    e.innerHTML = '<div class="pf-nm"><span>Row ' + (F.cur + 1) + ' &middot; Product</span><b title="' + esc(f.name) + '">' + esc(f.name) + '</b><small>' + esc(f.r.bc || (f.it && f.it.barcode) || '') +
        (f.st ? ' &middot; ' + ST[f.st][0] : '') + '</small></div>' +
      t('Sys. Qty (stock)', fq(f.stock), f.it ? esc(f.it.unit || '') : '', n0(f.stock) <= 0 ? 'neg' : '') +
      t('Cost Price', fp(P(f.r.rate)), f.inf && f.inf.last_rate ? 'last ' + fp(P(f.inf.last_rate)) + ' ' + esc(dmy(f.inf.last_rate_date)) : '') +
      t('Net TP', f.ntp ? fp(f.ntp) : '-', f.ltp ? (df >= 0 ? '+' : '') + fp(df) + ' (' + (Math.round(dp * 100) / 100) + '%)' : (f.st === 'new' ? 'naya item' : ''), df > 0.5 ? 'up' : df < -0.5 ? 'dn' : '') +
      t('Last TP', f.ltp ? fp(f.ltp) : '-', f.inf && f.inf.last_date ? esc(dmy(f.inf.last_date)) : 'kabhi nahi liya') +
      t('Vendor Last TP', f.vtp ? fp(f.vtp) : '-', f.vd ? esc(dmy(f.vd.date)) + ' ' + esc(f.vd.number || '') : 'is vendor se pehli baar') +
      t('Sale Price / M.R.P.', fp(f.sale) + (f.mrp ? ' / ' + fp(f.mrp) : ''), f.old && f.old !== f.sale ? 'purani ' + fp(f.old) : '') +
      t('GP Amount (%)', f.sale && f.ntp ? fp(f.gp) : '-', f.sale && f.ntp ? (Math.round(f.gpp * 100) / 100) + '%' : '', f.gp < 0 ? 'neg' : '');
  }

  /* ---------------------------------------------------------------- the screen */
  W.pxScreen = function (t) {
    if (t !== 'PI') return;
    var m = $('main'), h2 = m && m.querySelector('h2'), wrap = m && m.querySelector('.px-w');
    if (!h2 || !wrap || $('pfbar')) return;
    var bar = D.createElement('div');
    bar.innerHTML = '<div id="pfbar" class="pf-bar">' +
      '<button type="button" data-a="new">New<small>Alt+N</small></button><button type="button" data-a="save" class="pf-pri">Save<small>Ctrl+S</small></button>' +
      '<button type="button" data-a="hold">Hold<small>baad mein</small></button><span class="pf-sep"></span>' +
      '<button type="button" data-a="ledger">Item Ledger<small>Alt+L</small></button><button type="button" data-a="inq">Price Inquiry<small>Alt+F9</small></button>' +
      '<button type="button" data-a="tpa">TP Analysis<small>Alt+T</small></button><span class="pf-sep"></span>' +
      '<button type="button" data-a="f2">Vendor items<small>F2</small></button><button type="button" data-a="f1">All items<small>F1</small></button>' +
      '<button type="button" data-a="f3">Receive note<small>F3</small></button><span class="pf-sep"></span>' +
      '<button type="button" data-a="imp">Import<small>Excel / CSV</small></button><button type="button" data-a="tpl">Download<small>Template</small></button>' +
      '<label class="pf-chk" title="Save ke baad: jin items ka apna TP laga hai unka TP is bill ke Net TP par aa jaye (baqi items ka TP pehle hi aakhri bill se aata hai)">' +
      '<input type="checkbox" id="pfntp"' + (lget('ntp', '1') === '1' ? ' checked' : '') + '> Update Net TP</label>' +
      '<input type="file" id="pffile" accept=".xlsx,.csv" style="display:none"></div>' +
      '<div class="pf-keys">F4 = vendor &middot; F2 = is vendor ke items &middot; F1 = sab items &middot; F3 = receive note &middot; Ctrl+S = save &middot; Alt+L = item ledger &middot; Alt+T = TP analysis &middot; Alt+F9 = price inquiry</div>';
    h2.parentNode.insertBefore(bar, h2.nextSibling);
    var det = D.createElement('div'); det.id = 'pfdet'; det.className = 'pf-det';
    var lg = D.createElement('div'); lg.id = 'pflg'; lg.className = 'pf-lg';
    var tot = D.createElement('div'); tot.id = 'pftot'; tot.className = 'pf-tot';
    wrap.parentNode.insertBefore(det, wrap); wrap.parentNode.insertBefore(lg, wrap); wrap.parentNode.insertBefore(tot, wrap.nextSibling);
    F.cur = -1; F.flt = '';
    Array.prototype.forEach.call(bar.querySelectorAll('button[data-a]'), function (b) { b.onclick = function () { act(b.getAttribute('data-a')); }; });
    $('pfntp').onchange = function () { lset('ntp', this.checked ? '1' : '0'); };
    $('pffile').onchange = function () { var f = this.files[0]; this.value = ''; if (f) importFile(f); };
    if (A()) A().refresh();
  };

  function note(t, ok) { var m = $('dm'); if (m) m.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + t + '</div>'; }
  function curRow() { var x = X(); return x && F.cur >= 0 ? x.rows[F.cur] : null; }
  function act(a) {
    if (a === 'new') { var x = X(); if (x && x.rows.some(function (r) { return r.item_id; }) && !W.confirm('Naya bill kholein? Yeh bill draft mein rahega (Hold / adhi entry se wapas aa sakta hai).')) return; W.go('doc', 'PI'); }
    else if (a === 'save') { var s = $('dsb'); if (s && !s.disabled) s.click(); }
    else if (a === 'hold') { var h = $('drhold'); if (h) h.click(); else note('Hold yahan nahi mila (draft band hai).'); }
    else if (a === 'ledger') ledger();
    else if (a === 'inq') { var r = curRow(); if (typeof W.priceInquiry === 'function') W.priceInquiry(r && r.item_id ? (r.bc || (W.itemOf(r.item_id) || {}).barcode || '') : ''); }
    else if (a === 'tpa') tpa();
    else if (a === 'f2') vendorItems();
    else if (a === 'f1') allItems();
    else if (a === 'f3') recvNotes();
    else if (a === 'imp') $('pffile').click();
    else if (a === 'tpl') template();
  }

  /* where the cursor is */
  D.addEventListener('focusin', function (e) {
    if (!isPI()) return;
    var tr = e.target && e.target.closest ? e.target.closest('#pxt tr') : null;
    if (!tr) return;
    var bc = tr.querySelector('input[id^="pbc"]'), i = bc ? +bc.id.slice(3) : -1;
    if (i >= 0 && i !== F.cur) {
      var old = $('pbc' + F.cur); if (old && old.closest('tr')) old.closest('tr').classList.remove('pfr-cur');
      F.cur = i; tr.classList.add('pfr-cur'); detail();
    }
  });

  /* keys of this screen */
  D.addEventListener('keydown', function (e) {
    if (!isPI()) return;
    if ($('pfpop')) { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); popClose(); } return; }
    var k = e.key;
    if (e.altKey && !e.ctrlKey && (k === 'F9' || e.code === 'F9')) { var r = curRow(); var c = r && r.item_id ? (r.bc || (W.itemOf(r.item_id) || {}).barcode || '') : ''; if (c) setTimeout(function () { W.priceInquiry(c); }, 0); return; }
    if ($('pqov')) return;
    if ((e.ctrlKey || e.metaKey) && !e.altKey && (k === 's' || k === 'S')) { e.preventDefault(); e.stopPropagation(); act('save'); return; }
    if (e.altKey && !e.ctrlKey && (e.code === 'KeyL' || k === 'l' || k === 'L')) { e.preventDefault(); act('ledger'); return; }
    if (e.altKey && !e.ctrlKey && (e.code === 'KeyT' || k === 't' || k === 'T')) { e.preventDefault(); act('tpa'); return; }
    if (e.altKey && !e.ctrlKey && (e.code === 'KeyN' || k === 'n' || k === 'N')) { e.preventDefault(); act('new'); return; }
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (k === 'F4') { e.preventDefault(); var d = $('dp'); if (d) { d.focus(); try { d.showPicker(); } catch (x) {} } }
    else if (k === 'F2') { e.preventDefault(); act('f2'); }
    else if (k === 'F1') { e.preventDefault(); act('f1'); }
    else if (k === 'F3') { e.preventDefault(); act('f3'); }
  }, true);

  /* ---------------------------------------------------------------- pop-up */
  function pop(title, body, foot) {
    popClose();
    var o = D.createElement('div'); o.id = 'pfpop';
    o.innerHTML = '<div class="pfp"><div class="pfp-h"><b>' + title + '</b><button type="button" id="pfpx" title="Band (Esc)">&times;</button></div><div class="pfp-b" id="pfpb">' + body + '</div>' +
      (foot ? '<div class="pfp-f" id="pfpf">' + foot + '</div>' : '') + '</div>';
    D.body.appendChild(o);
    o.addEventListener('mousedown', function (ev) { if (ev.target === o) popClose(); });
    $('pfpx').onclick = popClose;
    return o;
  }
  function popClose() { var o = $('pfpop'); if (o) o.remove(); }

  /* items into the bill: each on its own row (an item already on the bill is not added again); the boxes fill from this vendor's last bill */
  function inBill(id) { var x = X(); return x.rows.some(function (r) { return String(r.item_id) === String(id); }); }
  function addItems(list) {
    var x = X(), a = A(), n = 0, first = -1;
    list.forEach(function (o) {
      var it = W.itemOf(o.item_id); if (!it || inBill(it.id)) return;
      var i = x.rows.length - 1;
      if (i < 0 || x.rows[i].item_id) { x.rows.push(a.newRow()); i = x.rows.length - 1; }
      a.setItem(i, it);
      var r = x.rows[i];
      ['qty', 'rate', 'disc_pct', 'disc_amt', 'gst_rate', 'fed_rate', 'spd_pct', 'sale', 'mrp'].forEach(function (k) {
        if (o[k] !== undefined && o[k] !== '') { r[k] = o[k]; r._t[k] = true; }
      });
      if (first < 0) first = i;
      n++;
    });
    if (!x.rows.length || x.rows[x.rows.length - 1].item_id) x.rows.push(a.newRow());
    a.render();
    var q = $('pqty' + (first >= 0 ? first : 0)); if (q) { q.focus(); try { q.select(); } catch (e) {} }
    return n;
  }

  function pickList(title, rows, extraHead, extraCells, emptyMsg) {
    var o = pop(title, '<input class="pfp-q" id="pfpq" placeholder="Naam ya barcode se dhoondein" autocomplete="off">' +
      '<div id="pfpl"></div>', '<button type="button" id="pfpadd">Ticked items bill mein daalein (Enter)</button><span class="muted" id="pfpn"></span>' +
      '<span class="muted" style="margin-left:auto">&uarr;&darr; chunein &middot; Shift+Space = tick &middot; Enter = daalein (kuch tick nahi to chuna hua) &middot; double-click = daalein &middot; Esc = band</span>');
    var S = {hi: 0, on: {}, view: rows};
    function draw() {
      var q = $('pfpq').value.toLowerCase().split(/\s+/).filter(Boolean);
      S.view = rows.filter(function (r) { var t = (r.item + ' ' + r.barcode).toLowerCase(); return q.every(function (w) { return t.indexOf(w) >= 0; }); }).slice(0, 400);
      if (S.hi >= S.view.length) S.hi = Math.max(0, S.view.length - 1);
      $('pfpl').innerHTML = !S.view.length ? '<p class="muted">' + (rows.length ? 'Is naam ka koi item nahi.' : emptyMsg) + '</p>' :
        '<table><tr><th><input type="checkbox" id="pfpall" title="Sab"></th><th>Barcode</th><th>Item</th>' + extraHead + '</tr>' + S.view.map(function (r, i) {
          var dis = inBill(r.item_id);
          return '<tr data-i="' + i + '" class="' + (i === S.hi ? 'hi' : '') + (dis ? ' dis' : '') + '"><td><input type="checkbox" data-id="' + r.item_id + '"' + (S.on[r.item_id] ? ' checked' : '') + (dis ? ' disabled' : '') + '></td>' +
            '<td>' + esc(r.barcode) + '</td><td class="it" title="' + esc(r.item) + '">' + esc(r.item) + (dis ? ' <span class="mut">(bill mein hai)</span>' : '') + '</td>' + extraCells(r) + '</tr>';
        }).join('') + '</table>';
      Array.prototype.forEach.call($('pfpl').querySelectorAll('input[data-id]'), function (c) { c.onchange = function () { S.on[c.getAttribute('data-id')] = c.checked; count(); }; });
      Array.prototype.forEach.call($('pfpl').querySelectorAll('tr[data-i]'), function (tr) { tr.ondblclick = function () { var r = S.view[+tr.getAttribute('data-i')]; if (r && !inBill(r.item_id)) { S.on[r.item_id] = true; done(); } }; });
      var all = $('pfpall'); if (all) all.onchange = function () { var v = this.checked; S.view.forEach(function (r) { if (!inBill(r.item_id)) S.on[r.item_id] = v; }); draw(); count(); };
      var h = $('pfpl').querySelector('tr.hi'); if (h && h.scrollIntoView) h.scrollIntoView({block: 'nearest'});
    }
    function count() { var n = Object.keys(S.on).filter(function (k) { return S.on[k]; }).length; $('pfpn').textContent = n ? n + ' ticked' : ''; }
    function done() {
      var ids = rows.filter(function (r) { return S.on[r.item_id]; });
      if (!ids.length) { var r = S.view[S.hi]; if (r && !inBill(r.item_id)) ids = [r]; }
      popClose();
      var n = addItems(ids.map(function (r) { return {item_id: r.item_id}; }));
      note(n ? n + ' item bill mein aa gaye. Ab har item ki Qty likhein (cost price is vendor ke aakhri bill se aayi hai).' : 'Koi naya item nahi daala (pehle se bill mein the).', !!n);
    }
    $('pfpq').oninput = function () { S.hi = 0; draw(); };
    $('pfpq').onkeydown = function (ev) {
      if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { ev.preventDefault(); S.hi = Math.max(0, Math.min(S.view.length - 1, S.hi + (ev.key === 'ArrowDown' ? 1 : -1))); draw(); }
      else if (ev.key === 'Enter') { ev.preventDefault(); done(); }
    };
    o.addEventListener('keydown', function (ev) {
      if (ev.target !== $('pfpq') && ev.key === 'Enter') { ev.preventDefault(); done(); }
      if (ev.key === ' ' && (ev.shiftKey || ev.target !== $('pfpq'))) { ev.preventDefault(); var r = S.view[S.hi]; if (r && !inBill(r.item_id)) { S.on[r.item_id] = !S.on[r.item_id]; draw(); count(); } }
    });
    $('pfpadd').onclick = done;
    draw(); setTimeout(function () { $('pfpq').focus(); }, 20);
  }

  async function vendorItems() {
    var pid = vend();
    if (!pid) { note('Pehle vendor chunein (F4), phir F2.'); var d = $('dp'); if (d) d.focus(); return; }
    var name = $('dp').options[$('dp').selectedIndex].text;
    pop('VENDOR WISE ITEMS: ' + esc(name), '<p class="muted">Aa rahe hain...</p>');
    var r;
    try { r = await W.api('GET', '/api/pricetool/vendor-items?party_id=' + encodeURIComponent(pid), 0, 0, 0, 1); }
    catch (e) { var b = $('pfpb'); if (b) b.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    if (!$('pfpop')) return;
    pickList('VENDOR WISE ITEMS: ' + esc(name) + ' (' + r.rows.length + ')', r.rows,
      '<th class="r">Last cost price</th><th class="r">Last Net TP</th><th>Last bill</th><th class="r">Bills</th><th class="r">Stock</th><th class="r">Sale price</th>',
      function (x) { return '<td class="r">' + fp(P(x.cost_price)) + '</td><td class="r">' + fp(P(x.net_tp)) + '</td><td>' + esc(dmy(x.date)) + ' <span class="mut">' + esc(x.number) + '</span></td>' +
        '<td class="r">' + x.times + '</td><td class="r' + (n0(x.stock) <= 0 ? ' neg' : '') + '">' + fq(x.stock) + '</td><td class="r">' + fp(P(x.sale)) + '</td>'; },
      'Is vendor se abhi tak koi item nahi liya. F1 se sab items mein se chunein.');
  }
  function allItems() {
    var cats = W.DCAT || null;
    var rows = (W.ITEMS || []).filter(function (i) { return i.active !== 0 && (!cats || cats.indexOf(i.category || 'Goods') >= 0); }).map(function (i) {
      return {item_id: i.id, barcode: i.barcode || '', item: i.label || i.name, stock: i.on_hand, sale: i.sale_price, unit: i.unit};
    });
    pickList('ALL ITEMS (' + rows.length + ')', rows, '<th>Unit</th><th class="r">Stock</th><th class="r">Sale price</th>',
      function (x) { return '<td>' + esc(x.unit || '') + '</td><td class="r' + (n0(x.stock) <= 0 ? ' neg' : '') + '">' + fq(x.stock) + '</td><td class="r">' + fp(P(x.sale)) + '</td>'; }, 'Koi item nahi.');
  }

  async function recvNotes() {
    pop('RECEIVE NOTES (godown mein aaya maal, bill abhi nahi bana)', '<p class="muted">Aa rahe hain...</p>');
    var L;
    try { L = await W.api('GET', '/api/recv?status=open', 0, 0, 0, 1); }
    catch (e) { var b0 = $('pfpb'); if (b0) b0.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    var b = $('pfpb'); if (!b) return;
    var pid = vend(), mine = pid ? L.filter(function (r) { return String(r.party_id) === String(pid); }) : L, show = mine.length ? mine : L;
    b.innerHTML = !L.length ? '<p class="muted">Koi khula receive note nahi.</p>' :
      (pid && !mine.length ? '<p class="muted">Is vendor ka koi khula receive note nahi; sab vendors ke dikh rahe hain.</p>' : '') +
      '<table><tr><th>Receive note</th><th>Date</th><th>Vendor</th><th>Godown</th><th class="r">Items</th><th>Vehicle</th><th></th></tr>' + show.map(function (r) {
        return '<tr><td><b>' + esc(r.number) + '</b></td><td>' + esc(dmy(r.date)) + '</td><td>' + esc(r.party) + '</td><td>' + esc(r.godown) + '</td><td class="r">' + (r.lines || []).length + '</td>' +
          '<td>' + esc(r.vehicle || '') + '</td><td><button type="button" data-rn="' + r.id + '">Is se bill banayein</button></td></tr>';
      }).join('') + '</table>';
    Array.prototype.forEach.call(b.querySelectorAll('button[data-rn]'), function (bt) {
      bt.onclick = function () {
        var x = X();
        if (x && x.rows.some(function (r) { return r.item_id; }) && !W.confirm('Is bill mein items hain. Receive note se naya bill kholein? (Yeh bill draft mein rahega)')) return;
        popClose(); W.PI_FROM_RN = +bt.getAttribute('data-rn'); W.go('doc', 'PI');
      };
    });
  }

  async function ledger() {
    var r = curRow();
    if (!r || !r.item_id) { note('Pehle us item ki row par click karein, phir Item Ledger (Alt+L).'); return; }
    var it = W.itemOf(r.item_id) || {}, to = new Date(), fr = new Date(); fr.setDate(fr.getDate() - 90);
    var f = fr.toISOString().slice(0, 10), t = to.toISOString().slice(0, 10);
    pop('ITEM LEDGER: ' + esc(it.label || it.name || ''), '<p class="muted">Aa raha hai...</p>', '<button type="button" class="sec2" id="pflfull">Poora stock ledger kholein</button><span class="muted">Pichle 90 din</span>');
    $('pflfull').onclick = function () { popClose(); W.go('sledger', r.item_id); };
    var L;
    try { L = await W.api('GET', '/api/stock/ledger?item_id=' + r.item_id + '&from=' + f + '&to=' + t, 0, 0, 0, 1); }
    catch (e) { var b0 = $('pfpb'); if (b0) b0.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; return; }
    var b = $('pfpb'); if (!b) return;
    var rows = L.rows || [];
    b.innerHTML = '<p>Opening (' + esc(dmy(f)) + '): <b>' + fq(L.opening) + '</b> &middot; Closing: <b>' + fq(L.closing) + '</b></p>' +
      (rows.length ? '<table><tr><th>Date</th><th>Document</th><th>Godown</th><th class="r">In</th><th class="r">Out</th><th class="r">Balance</th><th>Note</th></tr>' +
        rows.slice(-200).map(function (x) {
          return '<tr><td>' + esc(dmy(x.date)) + '</td><td>' + esc(x.doc || '') + '</td><td>' + esc(x.godown || '') + '</td><td class="r pos">' + (x['in'] ? fq(x['in']) : '') + '</td>' +
            '<td class="r neg">' + (x.out ? fq(x.out) : '') + '</td><td class="r"><b>' + fq(x.balance) + '</b></td><td class="mut">' + esc(x.note || '') + '</td></tr>';
        }).join('') + '</table>' : '<p class="muted">90 din mein is item ki koi entry nahi.</p>');
  }

  function tpa() {
    var x = X(), rows = x ? x.rows.map(fig).filter(Boolean) : [];
    if (!rows.length) { note('Bill mein abhi koi item nahi.'); return; }
    var c = {up: 0, dn: 0, 'new': 0, foc: 0};
    rows.forEach(function (f) { if (f.st) c[f.st]++; });
    pop('TP ANALYSIS (is bill ke items)',
      '<p>TP barha: <b style="color:#c2410c">' + c.up + '</b> &middot; TP ghata: <b style="color:#15803d">' + c.dn + '</b> &middot; Naye items: <b style="color:#2563eb">' + c['new'] + '</b>' + (c.foc ? ' &middot; Free: <b>' + c.foc + '</b>' : '') + '</p>' +
      '<table><tr><th>#</th><th>Item</th><th class="r">Qty</th><th class="r">Cost price</th><th class="r">New Net TP</th><th class="r">Last TP</th><th class="r">Vendor last TP</th>' +
      '<th class="r">Farq Rs</th><th class="r">Farq %</th><th class="r">Sale price</th><th class="r">GP %</th><th>Status</th></tr>' + rows.map(function (f, i) {
        var d = f.ltp ? f.ntp - f.ltp : 0;
        return '<tr class="' + (f.st === 'up' ? 'up' : f.st === 'dn' ? 'dn' : f.st === 'new' ? 'nw' : '') + '"><td>' + (i + 1) + '</td><td class="it" title="' + esc(f.name) + '">' + esc(f.name) + '</td>' +
          '<td class="r">' + fq(f.r.qty) + '</td><td class="r">' + fp(P(f.r.rate)) + '</td><td class="r"><b>' + (f.ntp ? fp(f.ntp) : '-') + '</b></td>' +
          '<td class="r">' + (f.ltp ? fp(f.ltp) + ' <span class="mut">' + esc(dmy(f.inf && f.inf.last_date)) + '</span>' : '-') + '</td><td class="r">' + (f.vtp ? fp(f.vtp) : '-') + '</td>' +
          '<td class="r ' + (d > 0.5 ? 'neg' : d < -0.5 ? 'pos' : '') + '">' + (f.ltp ? fp(d) : '-') + '</td><td class="r">' + (f.ltp ? (Math.round(d * 10000 / f.ltp) / 100) + '%' : '-') + '</td>' +
          '<td class="r">' + fp(f.sale) + '</td><td class="r ' + (f.gp < 0 ? 'neg' : '') + '">' + (f.sale && f.ntp ? (Math.round(f.gpp * 100) / 100) + '%' : '-') + '</td><td>' + (f.st ? ST[f.st][0] : 'Same') + '</td></tr>';
      }).join('') + '</table>');
  }

  /* ---------------------------------------------------------------- Excel import / template */
  var HEAD = ['Barcode', 'Item name', 'Qty', 'Cost Price', 'Disc %', 'Disc Rs', 'GST %', 'FED %', 'Spe. Disc %', 'Sale Price', 'M.R.P.'];
  function template() {
    var text = HEAD.join(',') + '\n';
    var a = D.createElement('a'); a.href = URL.createObjectURL(new Blob(['﻿' + text], {type: 'text/csv'})); a.download = 'purchase_items_template.csv'; a.click();
    note('Template download ho gaya. Excel mein kholein, har line mein Barcode (ya Item name), Qty aur Cost Price likhein, save karein, phir <b>Import</b>.', true);
  }
  function colOf(h) {
    h = String(h || '').toLowerCase().replace(/\s+/g, ' ').trim();
    if (!h) return '';
    if (/bar ?code/.test(h)) return 'bc';
    if (/m\.?\s?r\.?\s?p/.test(h)) return 'mrp';
    if (/^(spe|special)/.test(h) && /%|disc/.test(h) && !/amt|amount|rs/.test(h)) return 'spd_pct';
    if (/fed/.test(h) && !/amt|amount/.test(h)) return 'fed_rate';
    if (/gst|sales tax/.test(h) && !/amt|amount|on/.test(h)) return 'gst_rate';
    if (/disc/.test(h) && /%|pct|percent/.test(h)) return 'disc_pct';
    if (/disc/.test(h) && /rs|amt|amount/.test(h) && !/per/.test(h)) return 'disc_amt';
    if (/sale|retail/.test(h)) return 'sale';
    if (/^qty|quantity|qty\/wt/.test(h)) return 'qty';
    if (/cost|unit price|purchase price|^price|^rate|trade price|^tp$/.test(h)) return 'rate';
    if (/item|product|description|name/.test(h)) return 'name';
    return '';
  }
  async function importFile(f) {
    if (!vend()) { note('Pehle vendor chunein (F4), phir Import.'); return; }
    note('File parh rahe hain...', true);
    var r;
    try { r = await W.api('POST', '/api/pricetool/sheet', null, await f.arrayBuffer(), f.name); }
    catch (e) { note(esc(e.message)); return; }
    var rows = r.rows || [], hi = -1, map = [];
    for (var i = 0; i < Math.min(rows.length, 10); i++) {
      var m = rows[i].map(colOf);
      if (m.indexOf('bc') >= 0 || m.indexOf('name') >= 0) { hi = i; map = m; break; }
    }
    if (hi < 0) { note('Pehli line mein column ke naam chahiye: Barcode (ya Item name), Qty, Cost Price... <b>Download Template</b> dekhein.'); return; }
    var byName = {};
    (W.ITEMS || []).forEach(function (it) { byName[String(it.label || it.name).toLowerCase().trim()] = it; byName[String(it.name || '').toLowerCase().trim()] = byName[String(it.name || '').toLowerCase().trim()] || it; });
    var add = [], miss = [], dup = 0, seen = {};
    rows.slice(hi + 1).forEach(function (row, k) {
      var o = {}, bc = '', nm = '';
      map.forEach(function (c, j) {
        var v = String(row[j] == null ? '' : row[j]).trim();
        if (!c || v === '') return;
        if (c === 'bc') bc = v.replace(/\.0+$/, ''); else if (c === 'name') nm = v; else o[c] = String(n0(v));
      });
      if (!bc && !nm) return;
      var it = (bc && W.findItem ? W.findItem(bc) : null) || (nm ? byName[nm.toLowerCase()] : null);
      if (!it) { miss.push('Line ' + (hi + k + 2) + ': ' + (bc || '') + ' ' + nm); return; }
      if (seen[it.id] || inBill(it.id)) { dup++; return; }
      seen[it.id] = 1; o.item_id = it.id; add.push(o);
    });
    var n = add.length ? addItems(add) : 0;
    note((n ? '&#10004; ' + n + ' items file se bill mein aa gaye. Qty / cost check kar lein.' : 'File se koi item nahi aaya.') +
      (dup ? '<br>' + dup + ' line(s) chhor di: item pehle se bill mein tha.' : '') +
      (miss.length ? '<br><b>' + miss.length + ' line(s) ka item nahi mila:</b> ' + miss.slice(0, 12).map(esc).join(' &middot; ') + (miss.length > 12 ? ' ...' : '') : ''), n > 0 && !miss.length);
  }

  /* ---------------------------------------------------------------- after saving: Update Net TP */
  W.pxSaved = function (res, t) {
    if (t !== 'PI' || !res || !res.id) return;
    var c = $('pfntp');
    if (!c || !c.checked) return;
    function box() { var m = $('dm'); if (m) return m; var mn = $('main'), c = mn && mn.querySelector('.card'); return c || mn; }
    W.api('POST', '/api/pricetool/net-tp', {invoice_id: res.id}).then(function (r) {
      var m = box(); if (!m || !r.changed) return;
      var d = D.createElement('div'); d.className = 'msg k';
      d.innerHTML = 'Update Net TP: ' + r.changed + ' item(s) ka TP is bill ke Net TP par aa gaya' + (r.items && r.items.length ? ' (' + r.items.slice(0, 6).map(function (x) { return esc(x.item) + ' ' + x.old + ' &rarr; ' + x['new']; }).join(', ') + (r.items.length > 6 ? ' ...' : '') + ')' : '') + '.';
      if (m.id === 'dm') m.appendChild(d); else m.insertBefore(d, m.firstChild);
    }).catch(function (e) {
      var m = box(); if (!m) return;
      var d = D.createElement('div'); d.className = 'msg e'; d.textContent = 'Bill save ho gaya, lekin Net TP update nahi hua: ' + e.message; m.insertBefore(d, m.firstChild);
    });
  };
})();
