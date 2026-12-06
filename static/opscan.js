/* v14f: Stock audit (scan) - barcode (scan or type) -> item, purchase and sale price shown -> qty typed -> added to the item's audited
   total. Several audits, saved as they go, continued later; report (print / Excel); owner: import the Excel list, complete, post as
   opening stock.  (File name kept from v14e.)  Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  var W = window, D = document;
  function $(i) { return D.getElementById(i); }
  function E(s) { return W.esc(s == null ? '' : String(s)); }
  function fm(n) { return n == null || n === '' ? '-' : (W.fm ? W.fm(n) : n); }
  var S = { sid: null, s: null, rep: null, cur: null, busy: false, cam: null, t: null, last: { code: '', at: 0 }, owner: false };
  var CSS = '#aud .big{font-size:21px;padding:9px;width:100%;box-sizing:border-box}#aud .row2{display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end}' +
    '#aud .row2 label{flex:1;min-width:110px}#aud .flash{padding:12px;border-radius:8px;margin:8px 0;font-size:17px}#aud .ok{background:#dcfce7;color:#14532d}' +
    '#aud .bad{background:#fee2e2;color:#7f1d1d}#aud .unk{background:#fef9c3;color:#713f12}#aud .hit{padding:8px;border-bottom:1px solid #e5e7eb;cursor:pointer}' +
    '#aud .hit:hover{background:#eef2ff}#aud .pr{display:inline-block;margin-right:14px}#aud video{width:100%;max-height:260px;background:#000;border-radius:8px}' +
    '#aud .mine table,#aud .rep table{width:100%;font-size:14px}#aud .mine td,#aud .mine th{padding:4px 6px}#aud .rep table input{width:84px}' +
    '#aud .rep input.lo{background:#fee2e2;border-color:#ef4444}#aud .rep .atta{font-size:12px;color:#92400e}' +
    '#aud .tag{display:inline-block;padding:2px 8px;border-radius:10px;font-size:12px;background:#e0e7ff}#aud .tag.done{background:#dcfce7}#aud .tag.posted{background:#fde68a}' +
    '#aud .sgw{overflow-x:auto;max-width:100%}#aud .sgrid{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}' +
    '#aud .sgrid>div{flex:1 1 96px;min-width:0;background:rgba(255,255,255,.7);border:1px solid rgba(0,0,0,.1);border-radius:8px;padding:4px 9px}' +
    '#aud .sgrid>div:first-child{flex:2 1 150px}#aud .sgrid span{display:block;font-size:11px;text-transform:uppercase;opacity:.75}' +
    '#aud .aqf input{border-color:#2563eb}#aud .aqf input:disabled{background:#f1f5f9;border-color:#cbd5e1}' +
    '#aud .sgrid b{font-size:17px;word-break:break-all}#aud .me{padding:7px 2px;border-bottom:1px solid #e5e7eb}#aud .me .mr{display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:3px;font-size:14px}' +
    '@media(max-width:560px){#aud .tm{display:none}#aud .mine td,#aud .mine th{padding:4px 3px}}';

  function beep(ok) {
    try {
      var A = W.AudioContext || W.webkitAudioContext; if (!A) return;
      var c = S.ac || (S.ac = new A()), o = c.createOscillator(), g = c.createGain();
      o.frequency.value = ok ? 1200 : 300; o.connect(g); g.connect(c.destination); g.gain.value = 0.15;
      o.start(); o.stop(c.currentTime + (ok ? 0.08 : 0.35));
    } catch (e) {}
  }
  function flash(cls, html) { var f = $('auflash'); if (f) f.innerHTML = '<div class="flash ' + cls + '">' + html + '</div>'; }
  function isOpen() { return S.s && S.s.status === 'open'; }
  function refocus() { var q = $('auq'); if (q && !S.cam) q.focus(); }
  function quick() { return $('au1') && $('au1').checked; }
  function lsGet(k, d) { try { var v = localStorage.getItem(k); return v == null ? d : v; } catch (x) { return d; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (x) {} }
  function priceOn() { return !!(S.owner && $('aqp') && $('aupa') && $('aupa').checked); }
  function askPrice(r) { return priceOn() && !quick() && r && r.item_id; }
  function guide() {                // v14j: how to count, in Roman Urdu, on the screen itself (open / closed is kept on this phone)
    var open = true; try { open = localStorage.getItem('au_guide') !== '0'; } catch (x) {}
    var li = function (t) { return '<li style="margin:3px 0">' + t + '</li>'; }, b = function (t) { return '<b>' + t + '</b>'; };
    return '<details' + (open ? ' open' : '') + ' style="margin:4px 0 10px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:8px 10px" ' +
      'ontoggle="try{localStorage.setItem(\'au_guide\',this.open?\'1\':\'0\')}catch(x){}"><summary style="cursor:pointer;font-weight:bold">Guide: how to count</summary>' +
      '<ol style="margin:8px 0 0 18px;padding:0">' +
      li(b('Scan the item\'s barcode') + ' (or type the barcode number and press Enter). The item\'s name, purchase and sale price will show.') +
      li('Write the ' + b('Qty') + ' and press ' + b('Enter') + '. The count is saved and shows below in "My entries".') +
      li('If the same item is kept somewhere else too, scan it again and write the qty: the new qty ' + b('is added to the old one') + '.') +
      li('If "Barcode is on 2 items" shows, ' + b('type the number (1 or 2) and press Enter') + ', or tap the item. Then the qty.') +
      li('If "Not in the list" shows, type the item name in ' + b('Search') + ' and choose it. If it is not found, ' + b('Make a new item') + ' (name, unit, price).') +
      li('A wrong entry: in "My entries" press ' + b('undo') + ' on that line, then write the right qty again.') +
      li('To scan each piece separately, tick ' + b('Each scan = 1') + '; no need to write the qty. ' + b('Esc') + ' = skip the item.') +
      li('With the phone camera: ' + b('Scan with camera') + ' (in Chrome on Android).') +
      (S.owner ? li(b('Owner:') + ' when the count is done, enter each item\'s ' + b('purchase, retail and wholesale price') + ' in the report below (or from Excel), then ' + b('Complete the audit') + ', choose the opening date, ' +
        b('Check') + ', and ' + b('Post as opening stock') + '.') : '') +
      '</ol></details>';
  }
  function rt(a) { return a.retail != null ? a.retail : a.sale; }      // v15e: the counter retail rate (the list's sale price while there is none)
  function prices(a) { return '<span class="pr">Purchase: <b>' + fm(a.purchase) + '</b></span><span class="pr">Retail: <b>' + fm(rt(a)) + '</b></span>' +
    '<span class="pr">Wholesale: <b>' + fm(a.wholesale) + '</b></span>'; }
  /* v15e: after a scan - Barcode, Qty, Purchase and both sale prices in one row */
  function grid(a, code, qty) {                       // boxes in one row on the computer; on the phone they go on two lines, never off the screen
    return '<div class="sgrid">' + [['Barcode', E(code || a.barcode || '-')], ['Qty', qty], ['Purchase', fm(a.purchase)], ['Retail', fm(rt(a))], ['Wholesale', fm(a.wholesale)]]
      .map(function (c) { return '<div><span>' + c[0] + '</span><b>' + c[1] + '</b></div>'; }).join('') + '</div>';
  }

  /* ---------- 1. a barcode (scanned or typed) -> its item(s) */
  async function pick(code) {
    code = String(code || '').trim(); if (!code || S.busy || !isOpen()) return;
    var shortNo = /^\d{1,5}(\.\d+)?$/.test(code);
    if (S.choice && shortNo) {                        // v14h: one barcode on two items: the number typed picks the item (1, 2, ...)
      var ch = /^\d+$/.test(code) ? S.choice.list[+code - 1] : null;
      $('auq').value = '';
      if (ch) { var cc = S.choice.code; S.choice = null; ready(ch, cc); return; }
      beep(false); flash('bad', 'First choose the right item: type a number from 1 to ' + S.choice.list.length + ' and Enter, or tap the item.' + S.choice.html); wireChoice(); return;
    }
    if (S.cur && shortNo) {                           // v14h: the qty typed in the barcode box while the item waits for its qty: it is that qty, not a barcode
      $('auq').value = ''; $('auqty').value = code; return commit();
    }
    S.choice = null;
    if (/^(https?:\/\/|www\.)/i.test(code)) {            // v15e: the QR code on the pack (the company's website), not its barcode
      $('auq').value = ''; beep(false);
      flash('bad', 'A <b>QR code</b> was scanned (' + E(code.slice(0, 40)) + '). Scan the <b>barcode</b> with the long lines on the pack.'); refocus(); return;
    }
    $('auq').value = ''; S.busy = true;
    try {
      var r = await W.api('GET', '/api/saudit/look?session=' + S.sid + '&packs=1&code=' + encodeURIComponent(code), null, null, null, 1);
      S.busy = false;
      if (!r.found) { beep(false); return unknown(code); }
      if (r.items.length > 1) { beep(true); return choose(code, r.items); }
      ready(r.items[0], code);
    } catch (e) { S.busy = false; beep(false); flash('bad', E(e.message)); refocus(); }
  }
  function ready(a, code) {
    S.choice = null;
    S.cur = { a: a, code: code || a.barcode };
    if (quick()) { $('auqty').value = '1'; return commit(); }
    beep(true);
    flash('unk', '<b>' + E(a.name) + '</b>' + grid(a, S.cur.code, 'So far <b>' + fm(a.total) + '</b>') +
      (a.pack_g && a.pack_qty ? '<div style="margin:4px 0"><b>This barcode is ' + E(a.pack_label) + '</b> (1 scan = ' + E(a.pack_kg) + ' ' + E(a.pack_unit || 'PCS') + '). In Qty write <b>how many cartons</b>; ' +
        'total ' + E(a.pack_unit || 'PCS') + ' is added up.</div>' :                                        // v15r: extra barcode with its own qty
       a.pack_g ? '<div style="margin:4px 0"><b>' + E(a.pack_label) + ' packet</b> (1 packet = ' + E(a.pack_kg) + ' KG). In Qty write <b>how many packets</b>; ' +
        'the total KG is added up.</div>' : '') +
      'Now write the <b>Qty</b> and press Enter' + (priceOn() && a.item_id ? ', then <b>purchase, retail, wholesale</b> (Enter = next box)' : '') + ' (Esc = skip).');
    if (priceOn()) wirePrice(a.item_id ? a : null, false);
    var q = $('auqty'); q.value = ''; q.focus();
  }
  function choose(code, list) {
    S.cur = null;
    S.choice = { code: code, list: list, html: list.map(function (a, i) {
      return '<div class="hit" data-i="' + i + '"><b>' + (i + 1) + '.</b> <b>' + E(a.name) + '</b><br>' + prices(a) + '<span class="pr">So far: ' + fm(a.total) + '</span></div>';
    }).join('') };
    flash('unk', '<b>Barcode ' + E(code) + ' ' + list.length + ' items.</b> Type the number of the right item (1, 2) and press Enter, or tap the item. ' +
      'Then write the qty.' + S.choice.html);
    wireChoice(); refocus();
  }
  function wireChoice() {
    var c = S.choice; if (!c) return;
    $('auflash').querySelectorAll('.hit').forEach(function (d) { d.onclick = function () { var a = c.list[+d.getAttribute('data-i')]; S.choice = null; ready(a, c.code); }; });
  }
  function unknown(code) {
    S.cur = null; S.choice = null; if (priceOn()) wirePrice(null, false);
    flash('unk', '<b>Barcode ' + E(code) + ' is not in the list.</b> Type the name in "Search" above and choose the item, or make a new item.' +
      '<details style="margin-top:8px"' + (S.owner ? ' open' : '') + '><summary>Make a new item</summary><div class="row2"><label>Name<input id="aunn"></label>' +
      '<label>Unit<select id="aunu">' + ['piece', 'bag', 'kg', 'carton', 'dozen', 'litre', 'tin', 'box', 'packet'].map(function (u) { return '<option>' + u + '</option>'; }).join('') +
      '</select></label><label>Purchase price<input id="aunp" inputmode="decimal"></label><label>Sale price<input id="auns" inputmode="decimal"></label>' +
      '<button id="aunb">Make it, then qty</button></div></details>');
    $('aunb').onclick = async function () {
      try {
        var a = await W.api('POST', '/api/saudit/item', { session_id: S.sid, barcode: code, name: $('aunn').value, unit: $('aunu').value, purchase: $('aunp').value, sale: $('auns').value });
        a.total = 0; ready(a, code);
      } catch (e) { W.msg($('auflash'), e.message); }
    };
    if ($('aufind')) { $('aufind').value = ''; }
    S.pending = code;
  }

  /* ---------- 2. qty + Enter -> added to the item's total */
  async function commit() {
    var c = S.cur;
    if (!c) { flash('bad', 'First scan a barcode or search for an item.'); refocus(); return; }
    var q = ($('auqty').value || '').trim();
    if (!q) { flash('bad', 'Write the qty, then Enter.'); $('auqty').focus(); return; }
    if (/^\d{7,}$/.test(q)) {                         // a barcode scanned into the qty box
      S.cur = null; $('auqty').value = '';
      flash('bad', 'Pichle item (' + E(c.a.name) + ') had no qty written, so it was not counted. Looking at the new barcode...');
      setTimeout(function () { pick(q); }, 600); return;
    }
    if (S.busy) return; S.busy = true;
    try {
      var r = await W.api('POST', '/api/saudit/add', { session_id: S.sid, aitem_id: c.a.id, barcode: c.code, qty: q });
      beep(true);
      var ask = askPrice(r);
      flash('ok', '<b>' + E(r.name) + '</b>' + grid(r, c.code, '<b>+' + E(r.added) + '</b> &rarr; Total <b>' + E(r.total) + '</b>') +
        (r.pack_g && r.pack_qty ? '<div>' + E(r.packets) + ' x ' + E(r.pack_label) + ' = <b>' + E(r.added) + ' ' + E(r.pack_unit || 'PCS') + '</b></div>' :
         r.pack_g ? '<div>' + E(r.packets) + ' packet x ' + E(r.pack_label) + ' = <b>' + E(r.added) + ' KG</b></div>' : '') +
        (ask ? '<span style="font-size:14px">Now write <b>Purchase, Retail, Wholesale</b> above (Enter = next box, Enter on the last = next barcode, Esc = skip).</span>' : ''));
      S.mine = [{ id: r.line_id, at: (W.pkNow ? W.pkNow() : new Date()).toTimeString().slice(0, 8), barcode: c.code, item: r.name, qty: r.added, total: r.total,
        purchase: r.purchase, retail: rt(r), wholesale: r.wholesale }].concat(S.mine || []).slice(0, 20);
      drawMine(); S.cur = null; $('auqty').value = ''; later();
      if (ask) { S.busy = false; wirePrice(r, true); return; }
      if (priceOn()) wirePrice(null, false);
    } catch (e) { beep(false); flash('bad', E(e.message)); S.busy = false; $('auqty').focus(); return; }
    S.busy = false; refocus();
  }
  /* v15f: right after the qty - the item's purchase, retail and wholesale price, so the owner never looks for it in the list below.
     Enter = next box (each box is saved when left), Enter in the last box = back to the barcode, Esc = leave the prices. A barcode
     scanned into a price box is taken as the next item. */
  function wirePrice(r, go) {
    var ids = ['aqp', 'aqr', 'aqw'].filter(function (i) { return $(i); });
    if (r && r.by_full) ids = ['aqp'];
    ['aqp', 'aqr', 'aqw'].forEach(function (i) {          // fill the boxes with this item's prices (or empty them)
      var el = $(i); if (!el) return;
      var v = !r ? null : i === 'aqp' ? r.purchase : i === 'aqr' ? r.retail : r.wholesale;
      el.value = v == null ? '' : String(v); el.disabled = !r || ids.indexOf(i) < 0;
      el.placeholder = !r ? '-' : (i === 'aqr' && r.retail == null && r.sale ? 'list ' + r.sale : r.by_full && i !== 'aqp' ? 'atta rate' : '');
      el.onchange = el.onkeydown = el.onfocus = null;
    });
    if ($('aqm') && !go) $('aqm').innerHTML = '';
    if (!r) return;
    var say = function (c, h) { var m = $('aqm'); if (m) m.innerHTML = '<div class="msg ' + c + '" style="margin:6px 0 0">' + h + '</div>'; };
    ids.forEach(function (id, n) {
      var el = $(id), was = el.value;
      el.onfocus = function () { el.select(); };
      el.onchange = async function () {
        var v = el.value.trim(); if (!v || v === was) return;
        try {
          if (id === 'aqp') { await W.api('POST', '/api/saudit/price', { aitem_id: r.id, kind: 'purchase', value: v }); say('k', 'Purchase price save: Rs ' + E(v)); }
          else {
            var x = await W.api('POST', '/api/saudit/rate', { aitem_id: r.id, kind: id === 'aqr' ? 'retail' : 'wholesale', value: v });
            say(x.warning ? 'e' : 'k', (id === 'aqr' ? 'Retail' : 'Wholesale') + ' price applied (on the POS too): Rs ' + fm(x.value) + (x.warning ? '. <b>Note:</b> this is below the purchase price.' : ''));
          }
          was = v; later();
          var gb = D.querySelectorAll('#auflash .sgrid > div > b'), gi = { aqp: 2, aqr: 3, aqw: 4 }[id]; if (gb[gi]) gb[gi].textContent = fm(v);   // the boxes above show the new price
        } catch (e) { say('e', E(e.message)); }
      };
      el.onkeydown = function (e) {
        if (e.key === 'Escape') { e.preventDefault(); el.value = was; wirePrice(null, false); refocus(); return; }
        if (e.key !== 'Enter') return;
        e.preventDefault();
        var v = el.value.trim();
        if (/^\d{7,}$/.test(v) || /^(https?:\/\/|www\.)/i.test(v)) { el.value = was; S.busy = false; pick(v); return; }   // the next barcode, scanned into a price box
        if (n < ids.length - 1) $(ids[n + 1]).focus(); else { el.blur(); setTimeout(function () { refocus(); }, 0); }
      };
    });
    if (go) { if (ids.length) $(ids[0]).focus(); else refocus(); }
  }
  function cancel() { S.cur = null; S.choice = null; $('auqty').value = ''; if (priceOn()) wirePrice(null, false); flash('unk', 'Skipped. Scan the next barcode.'); refocus(); }

  /* ---------- search by barcode or name */
  async function search() {
    var v = ($('aufind').value || '').trim(), h = $('auhits');
    if (v.length < 2 || !S.sid) { h.innerHTML = ''; return; }
    try {
      var r = await W.api('GET', '/api/saudit/find?session=' + S.sid + '&q=' + encodeURIComponent(v), null, null, null, 1);
      if (($('aufind').value || '').trim() !== v) return;
      h.innerHTML = r.items.map(function (a, i) {
        return '<div class="hit" data-i="' + i + '"><b>' + E(a.name) + '</b> <span class="muted">' + E(a.barcode) + '</span><br>' + prices(a) + '<span class="pr">So far: ' + fm(a.total) + '</span></div>';
      }).join('') || '<p class="muted">Nothing found.</p>';
      h.querySelectorAll('.hit').forEach(function (d) {
        d.onclick = function () { if (!isOpen()) return; var a = r.items[+d.getAttribute('data-i')]; h.innerHTML = ''; $('aufind').value = ''; ready(a, S.pending || a.barcode); S.pending = null; };
      });
    } catch (e) { if (!e.stale) W.msg(h, e.message); }
  }

  function drawMine() {
    var el = $('aumine'); if (!el) return;
    var L = S.mine || [];
    if (L.length && W.innerWidth < 560) {               // the phone: one card per entry, everything visible without sideways scroll
      el.innerHTML = '<b>Mere entries</b>' + L.map(function (m) {
        return '<div class="me"><b>' + E(m.item) + '</b> <span class="muted">' + E(m.barcode) + '</span><div class="mr"><span>Qty <b>' + E(m.qty) + '</b></span>' +
          '<span>Total <b>' + E(m.total) + '</b></span><span>Purchase <b>' + fm(m.purchase) + '</b></span><span>Retail <b>' + fm(rt(m)) + '</b></span>' +
          '<span>Wholesale <b>' + fm(m.wholesale) + '</b></span>' + (isOpen() ? '<a class="l" data-u="' + m.id + '">wapas</a>' : '') + '</div></div>';
      }).join('');
    } else
    el.innerHTML = L.length ? '<b>Mere entries</b><div class="sgw"><table><tr><th class="tm">Waqt</th><th>Barcode</th><th>Item</th><th class="r">Qty</th><th class="r">Total</th>' +
      '<th class="r">Purchase</th><th class="r">Retail</th><th class="r">Wholesale</th><th></th></tr>' + L.map(function (m) {
      return '<tr><td class="tm">' + E(m.at) + '</td><td>' + E(m.barcode) + '</td><td>' + E(m.item) + '</td><td class="r"><b>' + E(m.qty) + '</b></td><td class="r"><b>' + E(m.total) + '</b></td>' +
        '<td class="r">' + fm(m.purchase) + '</td><td class="r">' + fm(rt(m)) + '</td><td class="r">' + fm(m.wholesale) + '</td>' +
        '<td>' + (isOpen() ? '<a class="l" data-u="' + m.id + '">wapas</a>' : '') + '</td></tr>';
    }).join('') + '</table></div>' : '';
    el.querySelectorAll('[data-u]').forEach(function (a) {
      a.onclick = async function () {
        try { await W.api('POST', '/api/saudit/undo', { id: +a.getAttribute('data-u') }); S.mine = (S.mine || []).filter(function (x) { return x.id !== +a.getAttribute('data-u'); }); drawMine(); flash('ok', 'Entry undone'); load(); }
        catch (e) { flash('bad', E(e.message)); }
      };
    });
  }
  function later() { clearTimeout(S.t); S.t = setTimeout(load, 1200); }

  /* ---------- the audit: totals and report */
  async function load() {
    clearTimeout(S.t);
    if (!$('aud') || !S.sid) return;
    try {
      var R = S.rep = await W.api('GET', '/api/saudit/' + S.sid, null, null, null, 1);
      S.s = R.session; S.mine = R.mine; drawMine(); head();
      var ae = D.activeElement;                       // v14k: never redraw the report under the owner's typing; it is redrawn when he leaves it
      if (ae && $('aurep') && $('aurep').contains(ae) && ae.tagName === 'INPUT') S.dirty = true; else table();
    } catch (e) { if (!e.stale) W.msg($('autot'), e.message); }
    S.t = setTimeout(load, 20000);
  }
  function head() {
    var s = S.s, T = S.rep.totals;
    $('austat').innerHTML = '<span class="tag ' + s.status + '">' + ({ open: 'Running', done: 'Complete', posted: 'Posted to the opening stock: ' + E(s.posted) })[s.status] + '</span> &nbsp; ' +
      E(s.godown) + ' &middot; shuru ' + E((s.started_at || '').replace('T', ' ').slice(0, 16)) + ' (' + E(s.started_by) + ')';
    $('autot').innerHTML = '<b>' + T.items + '</b> items &middot; qty <b>' + fm(T.qty) + '</b> &middot; purchase value <b>Rs ' + fm(T.purchase_value) + '</b> &middot; sale value <b>Rs ' + fm(T.sale_value) + '</b>' +
      (T.no_purchase ? ' &middot; <span style="color:#b45309">' + T.no_purchase + ' items have no purchase price</span>' : '') +
      (T.no_retail ? ' &middot; <span style="color:#b45309">' + T.no_retail + ' have no retail price</span>' : '') +
      (T.no_wholesale ? ' &middot; <span style="color:#b45309">' + T.no_wholesale + ' have no wholesale price</span>' : '') +
      (T.below ? ' &middot; <span style="color:#b91c1c">' + T.below + ' sell below the purchase price</span>' : '') +
      (Object.keys(S.rep.people).length ? '<br><span class="muted">Kis ne kitni entries: ' + Object.keys(S.rep.people).map(function (p) { return E(p) + ' ' + S.rep.people[p].entries; }).join(', ') + '</span>' : '');
    $('auscan').style.display = isOpen() ? '' : 'none';
    var o = $('auown'); if (!o) return;
    o.innerHTML = (s.status === 'open' ? '<button id="audone" class="sec2">Complete the audit</button>' : '') +
      (s.status === 'done' ? '<button id="aureopen" class="sec2">Open again</button> <label style="display:inline-block">Opening date <input id="aud8" type="date" value="' + W.today() + '"></label> ' +
        '<button id="aupc" class="sec2">Check (opening stock)</button> <button id="aupb" disabled>Post as opening stock</button>' : '') + '<div id="aupm"></div>';
    if ($('audone')) $('audone').onclick = function () { status('done'); };
    if ($('aureopen')) $('aureopen').onclick = function () { status('open'); };
    if ($('aupc')) $('aupc').onclick = function () { postIt(true); };
    if ($('aupb')) $('aupb').onclick = function () { postIt(false); };
  }
  function missing(x) { return !x.purchase || (x.erp && !x.by_full && (!x.retail || !x.wholesale)); }
  function lo(v, x) { var n = +String(v || '').replace(/,/g, ''); return !!(x.purchase && n > 0 && n < +x.purchase); }
  function table() {
    var R = S.rep; if (!R || !$('aurep')) return;
    S.dirty = false;
    var f = ($('aufilter').value || '').toLowerCase(), np = $('aunp2').checked, own = S.owner && S.s.status !== 'posted', op = isOpen();
    var rows = R.items.filter(function (x) { return (!np || missing(x)) && (!f || (x.name + ' ' + x.barcode).toLowerCase().indexOf(f) >= 0); });
    if (!$('ausort') || $('ausort').value !== 'name') rows.sort(function (a, b) { return String(b.last_at || '').localeCompare(String(a.last_at || '')); });   // v15f: the last scanned on top
    var inp = function (k, x, v, ph) {
      return '<input data-k="' + k + '" data-a="' + x.id + '" value="' + (v == null ? '' : E(v)) + '" inputmode="decimal"' + (ph ? ' placeholder="' + E(ph) + '"' : '') +
        (k !== 'p' && k !== 'q' && lo(v, x) ? ' class="lo" title="Purchase price se kam"' : '') + '>';
    };
    var rate = function (k, x) {                      // v14k: the ERP item's own retail / wholesale counter rate
      var v = k === 'r' ? x.retail : x.wholesale;
      if (!x.erp) return '<span class="muted" title="This item is not in the ERP item list">-</span>';
      if (x.by_full) return fm(v) + '<br><span class="atta">atta rate</span>';
      return own ? inp(k, x, v, k === 'r' && v == null && x.sale ? 'list ' + x.sale : '') : '<span' + (lo(v, x) ? ' style="color:#b91c1c"' : '') + '>' + fm(v) + '</span>';
    };
    $('aurep').innerHTML = '<table><tr><th>Item name</th><th>Barcode</th><th class="r">Purchase</th><th class="r">Retail price</th><th class="r">Wholesale price</th>' +
      '<th class="r">Audited qty</th><th class="r">Purchase value</th><th class="r">Sale value</th></tr>' +
      rows.slice(0, 500).map(function (x) {
        return '<tr' + (missing(x) ? ' style="background:#fff7ed"' : '') + '><td>' + E(x.name) + '</td><td class="muted">' + E(x.barcode) + '</td>' +
          '<td class="r">' + (own ? inp('p', x, x.purchase) : fm(x.purchase)) + '</td>' +
          '<td class="r">' + rate('r', x) + '</td><td class="r">' + rate('w', x) + '</td>' +
          '<td class="r">' + (op ? inp('q', x, x.qty) : '<b>' + fm(x.qty) + '</b>') + '</td>' +
          '<td class="r">' + fm(x.purchase_value) + '</td><td class="r">' + fm(x.sale_value) + '</td></tr>';
      }).join('') + '</table>' + (rows.length > 500 ? '<p class="muted">Showing the first 500; search above. The full list is in Excel.</p>' : '');
    $('aurep').querySelectorAll('input[data-k]').forEach(function (i) {
      var k = i.getAttribute('data-k'), id = +i.getAttribute('data-a'), x = R.items.filter(function (y) { return y.id === id; })[0];
      i.onkeydown = function (e) {                   // Enter: the same box of the next row (like Excel)
        if (e.key !== 'Enter') return; e.preventDefault();
        var all = [].slice.call($('aurep').querySelectorAll('input[data-k="' + k + '"]')), n = all[all.indexOf(i) + 1];
        if (n) n.focus(); else i.blur();
      };
      i.onfocus = function () { i.select(); };
      i.onchange = async function () {
        try {
          if (k === 'q') { await W.api('POST', '/api/saudit/set', { session_id: S.sid, aitem_id: id, qty: i.value }); rmsg('k', 'Qty theek kar di: ' + E(x.name)); }
          else if (k === 'p') { await W.api('POST', '/api/saudit/price', { aitem_id: id, kind: 'purchase', value: i.value }); x.purchase = i.value; rmsg('k', 'Purchase price save: ' + E(x.name)); }
          else {
            var r = await W.api('POST', '/api/saudit/rate', { aitem_id: id, kind: k === 'r' ? 'retail' : 'wholesale', value: i.value });
            i.classList.toggle('lo', !!r.warning);
            rmsg(r.warning ? 'e' : 'k', (k === 'r' ? 'Retail' : 'Wholesale') + ' price applied (on the POS too): ' + E(x.name) + ' Rs ' + fm(r.value) + (r.warning ? '. <b>Note:</b> this is below the purchase price; after the opening stock is posted the POS will not sell at this rate.' : ''));
          }
          later();
        } catch (e) { rmsg('e', E(e.message)); }
      };
    });
  }
  function rmsg(c, h) { var m = $('aurm'); if (m) m.innerHTML = '<div class="msg ' + c + '">' + h + '</div>'; }
  async function pricesXl(dry) {                     // v14k: the report Excel with the prices filled in, uploaded back (Check, then Save)
    var f = $('aupf').files[0], m = $('aupxm');
    if (!f) { W.msg(m, 'Choose the Excel file first'); return; }
    m.innerHTML = '<p class="muted">Working...</p>';
    try {
      var buf = await f.arrayBuffer();
      var r = await W.api('POST', '/api/saudit/' + S.sid + '/prices' + (dry ? '?dry=1' : ''), null, buf, f.name);
      var li = function (a, more) { return a.map(E).join('<br>') + (more ? '<br>... and ' + more : ''); };
      m.innerHTML = '<div class="msg ' + (r.ok ? 'k' : 'e') + '">' + (dry ? '<b>Check (nothing is saved yet):</b> ' : r.ok ? '<b>Prices save ho gayin.</b> ' : '') +
        r.rows + ' items in the sheet. Will change: purchase ' + r.purchase + ', retail ' + r.retail + ', wholesale ' + r.wholesale + '.' +
        (r.errors.length ? '<br><b>Mistakes (fix them in Excel first, nothing will be saved):</b><br>' + li(r.errors, r.more_errors) : '') + '</div>' +
        (r.warnings.length ? '<div class="msg e"><b>Sale price below purchase</b> (it will be saved, but after the opening stock the POS will not sell at this rate):<br>' + li(r.warnings, r.more_warnings) + '</div>' : '');
      $('aups').disabled = !(dry && r.ok && (r.purchase + r.retail + r.wholesale) > 0);
      if (!dry && r.ok) { $('aupf').value = ''; load(); }
    } catch (e) { W.msg(m, e.message); $('aups').disabled = true; }
  }
  async function status(to) { try { await W.api('POST', '/api/saudit/status', { session_id: S.sid, status: to }); await list(); load(); } catch (e) { W.msg($('aupm'), e.message); } }
  async function postIt(dry) {
    var m = $('aupm');
    try {
      var r = await W.api('POST', '/api/saudit/post', { session_id: S.sid, date: $('aud8').value, dry: dry });
      m.innerHTML = r.ok ? '<div class="msg k">' + (dry ? 'All fine. Press Post. ' : 'Posted to the opening stock: ' + E(r.vno) + '. ') + r.items + ' items, qty ' + fm(r.qty) + ', value Rs ' + fm(r.value) + '</div>'
        : '<div class="msg e">' + (r.errors || []).map(E).join('<br>') + '</div>';
      if ($('aupb')) $('aupb').disabled = !(dry && r.ok);
      if (!dry && r.ok) { await list(); load(); }
    } catch (e) { W.msg(m, e.message); }
  }

  /* ---------- the audits list, a new audit, the Excel list */
  async function list() {
    var r = await W.api('GET', '/api/saudit', null, null, null, 1);
    S.owner = r.owner; S.size = r.list_size;
    var sel = $('ausel'); if (!sel) return r;
    sel.innerHTML = r.sessions.map(function (s) {
      return '<option value="' + s.id + '">' + E(s.name) + ' (' + E(s.godown) + ', ' + ({ open: 'chal raha', done: 'complete', posted: 'posted' })[s.status] + ', ' + s.items + ' items)</option>';
    }).join('') || '<option value="">No audit yet</option>';
    if (S.sid && r.sessions.some(function (s) { return s.id === S.sid; })) sel.value = S.sid;
    else { S.sid = r.sessions.length ? r.sessions[0].id : null; }
    $('aubody').style.display = S.sid ? '' : 'none';
    $('ausize').innerHTML = 'The audit list has <b>' + r.list_size + '</b> items' + (r.list_size ? '' : ' (import the Excel list first)');
    return r;
  }
  async function newAudit() {
    try {
      var r = await W.api('POST', '/api/saudit/new', { name: $('aunm').value, godown_id: $('aug').value });
      S.sid = r.id; $('aunm').value = ''; await list(); load(); refocus();
    } catch (e) { W.msg($('aunewm'), e.message); }
  }
  async function importIt(dry) {
    var f = $('auxf').files[0], m = $('auxm');
    if (!f) { W.msg(m, 'Choose the Excel file'); return; }
    m.innerHTML = '<p class="muted">Working... (7,000+ items take a little time)</p>';
    try {
      var buf = await f.arrayBuffer();
      var r = await W.api('POST', '/api/saudit/import?' + (dry ? 'dry=1&' : '') + 'erp=' + ($('auxe').checked ? '1' : '0'), null, buf, f.name);
      var e = r.erp, s = r.samples || {};
      m.innerHTML = '<div class="msg k">' + (dry ? '<b>Check (nothing saved yet):</b> ' : '<b>Imported.</b> ') + r.items + ' items (' + r.repeats_merged + ' repeated lines merged). ' +
        'Purchase price: ' + r.with_purchase + ', sale price: ' + r.with_sale + ', bina barcode: ' + r.without_barcode + '. ' +
        'Audit list: ' + r.audit_new + ' naye, ' + r.audit_updated + ' update.' +
        (r.shared_barcodes ? '<br>' + r.shared_barcodes + ' barcodes are on two items (you will be asked when scanning): ' + E(r.shared_list.slice(0, 12).join(', ')) + (r.shared_barcodes > 12 ? ' ...' : '') : '') +
        (e ? '<br><b>ERP items:</b> found by barcode ' + e.linked_barcode + ', found by name ' + e.linked_name + ', new barcodes added ' + e.barcode_added +
          ', sale price changed ' + e.price_changed + ', <b>new items to create ' + e.new_items + '</b>' : '<br>ERP items are not changed.') + '</div>' +
        (e && s.price_changed && s.price_changed.length ? '<details><summary>Sale price badalne ki misaalein</summary>' + s.price_changed.map(E).join('<br>') + '</details>' : '') +
        (e && s.new_items && s.new_items.length ? '<details><summary>Naye items ki misaalein</summary>' + s.new_items.map(E).join('<br>') + '</details>' : '');
      $('auxb').disabled = !dry;
      if (!dry) list();
    } catch (x) { W.msg(m, x.message); }
  }

  async function camera() {
    if (S.cam) { stopCam(); return; }
    if (!('BarcodeDetector' in W)) { flash('bad', 'Camera scan does not work in this phone / browser. Open it in Chrome on Android, or scan with a scanner.'); return; }
    try {
      var det = new W.BarcodeDetector();
      var st = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      var v = $('auvid'); v.style.display = 'block'; v.srcObject = st; await v.play();
      S.cam = { st: st }; $('aucam').textContent = 'Close the camera';
      (async function tick() {
        if (!S.cam) return;
        try {
          var bs = await det.detect(v);
          if (bs && bs.length) {
            var c = bs[0].rawValue, now = Date.now();
            if (c && !(c === S.last.code && now - S.last.at < 2500) && !S.busy && !S.cur && !S.choice) { S.last = { code: c, at: now }; await pick(c); }
          }
        } catch (e) {}
        setTimeout(tick, 250);
      })();
    } catch (e) { flash('bad', 'Camera did not open: ' + E(e.message)); stopCam(); }
  }
  function stopCam() {
    if (S.cam) { try { S.cam.st.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {} }
    S.cam = null; var v = $('auvid'); if (v) v.style.display = 'none'; if ($('aucam')) $('aucam').textContent = 'Camera se scan';
  }

  W.SCREENS.opscan = async function () {
    stopCam(); S.cur = null; S.choice = null; S.mine = []; S.rep = null;
    var gs = []; try { gs = await W.api('GET', '/api/godowns'); } catch (e) {}
    var r0 = { owner: false }; try { r0 = await W.api('GET', '/api/saudit', null, null, null, 1); } catch (e) {}
    S.owner = r0.owner;
    $('main').innerHTML = '<style>' + CSS + '</style><div id="aud"><h2>Stock audit (scan)</h2>' +
      '<div class="card"><div class="row2"><label style="flex:3">Audit<select id="ausel"></select></label>' +
      '<details style="flex:2"><summary>Start a new audit</summary><div class="row2"><label>Name<input id="aunm" placeholder="Godown audit ' + W.today() + '"></label>' +
      '<label>Godown<select id="aug">' + gs.map(function (g) { return '<option value="' + g.id + '">' + E(g.name) + '</option>'; }).join('') + '</select></label>' +
      '<button id="aunew">Shuru</button></div><div id="aunewm"></div></details></div><p class="muted" id="ausize"></p></div>' +
      '<div id="aubody"><div class="card"><div id="austat"></div>' +
      '<div id="auscan">' + guide() +
      '<div class="row2"><label style="flex:3;min-width:220px">Barcode<input id="auq" class="big" placeholder="Scan / type" autocomplete="off"></label>' +
      '<label>Qty<input id="auqty" class="big" placeholder="qty" inputmode="decimal"></label>' +
      (S.owner ? '<label class="aqf">Purchase<input id="aqp" class="big" inputmode="decimal" autocomplete="off" placeholder="-" disabled></label>' +
        '<label class="aqf">Retail<input id="aqr" class="big" inputmode="decimal" autocomplete="off" placeholder="-" disabled></label>' +
        '<label class="aqf">Wholesale<input id="aqw" class="big" inputmode="decimal" autocomplete="off" placeholder="-" disabled></label>' : '') +
      '</div><div id="aqm"></div>' +
      '<div class="row2" style="margin-top:6px"><label style="flex:3">Find (barcode or name)<input id="aufind" placeholder="e.g. soap 1kg" autocomplete="off"></label>' +
      '<button id="aucam" class="sec2">Scan with the camera</button><label class="chk"><input type="checkbox" id="au1"> Each scan = 1</label>' +
      (S.owner ? '<label class="chk"><input type="checkbox" id="aupa"' + (lsGet('aud_pa', '1') === '1' ? ' checked' : '') + '> Ask the price after the qty</label>' : '') +
      '</div><div id="auhits"></div>' +
      '<video id="auvid" playsinline muted style="display:none;margin-top:8px"></video></div>' +
      '<div id="auflash"></div><div id="aumine" class="mine"></div></div>' +
      '<div class="card rep"><h3>Audit report</h3><div id="autot"></div><div id="aurm"></div><div class="row2"><label style="flex:3">Find in the report<input id="aufilter" placeholder="Name or barcode"></label>' +
      '<label>Sort<select id="ausort"><option value="new">Newest scan on top</option><option value="name"' + (lsGet('aud_sort', 'new') === 'name' ? ' selected' : '') + '>Naam (A-Z)</option></select></label>' +
      '<label class="chk"><input type="checkbox" id="aunp2"> Only items with a price missing</label><a class="l" id="auprint">Print</a> <a class="l" id="auxl">Excel download</a></div>' +
      (S.owner ? '<details style="margin:8px 0"><summary style="cursor:pointer;font-weight:bold">Load prices from Excel (purchase, retail, wholesale)</summary>' +
        '<p class="muted">1. Press "Excel download". 2. Fill in Purchase price, Retail price, Wholesale price in Excel (empty box = no change; do not change the Audit ID). ' +
        '3. Choose the file here and press "Check", then "Save prices". Retail and wholesale prices go on both POS counters at once.</p>' +
        '<div class="row2"><label>File<input id="aupf" type="file" accept=".xlsx"></label><button id="aupc2" class="sec2">Check</button><button id="aups" disabled>Save prices</button></div>' +
        '<div id="aupxm"></div></details>' : '') +
      '<div id="aurep" style="overflow-x:auto"></div>' + (S.owner ? '<div id="auown" style="margin-top:10px"></div>' : '') + '</div></div>' +
      (S.owner ? '<div class="card"><h3>Audit list (Excel import)</h3><p class="muted">Excel: Barcode, Item name, Purchase price, Sale price. Press "Check" first; ' +
        'look at the result, then "Import". With "Update ERP items too": an item found by barcode gets the new sale price, an item found by name gets the barcode, the rest become new items.</p>' +
        '<div class="row2"><label>File<input id="auxf" type="file" accept=".xlsx,.csv"></label><label class="chk"><input type="checkbox" id="auxe" checked> ERP items bhi update</label>' +
        '<button id="auxc" class="sec2">Check</button><button id="auxb" disabled>Import</button></div><div id="auxm"></div></div>' : '') + '</div>';
    $('aunew').onclick = newAudit;
    $('ausel').onchange = function () { S.sid = +$('ausel').value || null; S.cur = null; S.choice = null; $('aubody').style.display = S.sid ? '' : 'none'; load(); };
    $('auq').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); pick($('auq').value); } };
    $('auqty').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); commit(); } else if (e.key === 'Escape') { e.preventDefault(); cancel(); } };
    var tm = null; $('aufind').oninput = function () { clearTimeout(tm); tm = setTimeout(search, 250); };
    $('aucam').onclick = camera;
    $('aufilter').oninput = table; $('aunp2').onchange = table;
    $('ausort').onchange = function () { lsSet('aud_sort', this.value); table(); };
    var showPa = function () { [].forEach.call(D.querySelectorAll('#aud .aqf'), function (l) { l.style.display = $('aupa') && $('aupa').checked ? '' : 'none'; }); };
    if ($('aupa')) $('aupa').onchange = function () { lsSet('aud_pa', this.checked ? '1' : '0'); showPa(); refocus(); };
    showPa();
    $('aurep').addEventListener('focusout', function () { setTimeout(function () { if (S.dirty && !$('aurep').contains(D.activeElement)) table(); }, 300); });
    if ($('aupc2')) { $('aupc2').onclick = function () { pricesXl(true); }; $('aups').onclick = function () { pricesXl(false); }; $('aupf').onchange = function () { $('aups').disabled = true; }; }
    $('auprint').onclick = function () { if (S.sid) W.open('/print/saudit/' + S.sid, '_blank'); };
    $('auxl').onclick = function () { if (S.sid) W.open('/api/saudit/' + S.sid + '/report.xlsx', '_blank'); };
    if ($('auxc')) { $('auxc').onclick = function () { importIt(true); }; $('auxb').onclick = function () { importIt(false); }; $('auxf').onchange = $('auxe').onchange = function () { $('auxb').disabled = true; }; }
    await list();
    if (S.sid) { await load(); refocus(); }
  };
  var _go = W.go;
  if (_go && !_go._v14e) { W.go = function (s) { if (s !== 'opscan') stopCam(); return _go.apply(this, arguments); }; W.go._v14e = true; }
  function menu() {
    if (!Array.isArray(W.MENU)) return false;
    var g = W.MENU.filter(function (x) { return x.k === 'stk'; })[0] || W.MENU.filter(function (x) { return x.k === 'tool'; })[0];
    if (g && !g.items.some(function (x) { return x[1] === 'opscan'; })) g.items.push(['Stock audit (scan)', 'opscan', '', 'stock']);
    return true;
  }
  if (!menu()) { var n = 0, t = setInterval(function () { if (menu() || ++n > 50) clearInterval(t); }, 100); }
})();
