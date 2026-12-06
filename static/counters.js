/* Karvaan v8 - two POS counters (Retail and Wholesale), counter rate lists, full rate and daily cut.
Loaded after cfm.js. The server (erp/counters.py) checks every rule again: rates, cost floor, discount, counter of the user.
- POS counter: keyboard only. Scan / type, Enter on empty = discount, Enter = cash, Enter = bill saved.
- Counter rates: retail and wholesale rate lists, transport per unit, which counter each POS user works on.
- Full rate and daily cut: full rate (also used by mill trips) and the cut of each counter for today. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function' || typeof W.go !== 'function') return;
  W.CTR = {v: '8.0'};

  /* ---------------- helpers ---------------- */
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function fm(n) { n = +n || 0; return n.toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function r2(n) { return Math.round((+n || 0) * 100) / 100; }
  function r3(n) { return Math.round((+n || 0) * 1000) / 1000; }
  function can(p) { try { return !!W.can(p); } catch (e) { return false; } }
  function today() { var d = (W.pkNow ? W.pkNow() : new Date()); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }
  function send(u, b) { return W.api('POST', u, b); }
  function say(el, t, ok) { if (typeof W.msg === 'function') W.msg(el, t, ok); else if (el) el.textContent = t; }
  function num(v) { v = String(v == null ? '' : v).replace(/,/g, '').trim(); return v === '' ? null : (isFinite(+v) ? +v : NaN); }

  var css = D.createElement('style');
  css.textContent =
    '.ctr-band{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;margin:0 0 10px}' +
    '.ctr-badge{font-weight:800;letter-spacing:.06em;padding:6px 14px;border-radius:8px;color:#fff;font-size:15px}' +
    '.ctr-retail .ctr-badge{background:#15803d}.ctr-wholesale .ctr-badge{background:#1d4ed8}' +
    '.ctr-hint{opacity:.8;font-size:13px}' +
    '.ctr-t{width:100%}.ctr-t td,.ctr-t th{padding:6px 8px}.ctr-t .r{text-align:right}' +
    'tr.ctr-sel td{background:rgba(250,204,21,.28)!important}' +
    '.ctr-tot{display:flex;flex-wrap:wrap;gap:12px 22px;align-items:flex-end;justify-content:flex-end;margin-top:10px}' +
    '.ctr-cell{display:flex;flex-direction:column;gap:4px;min-width:150px}.ctr-cell b{font-size:20px}.ctr-big{font-size:28px!important}' +
    '.ctr-tot input{width:170px}' +
    '.ctr-res{margin:6px 0;border:1px solid rgba(148,163,184,.5);border-radius:8px;overflow:hidden}' +
    '.ctr-res table{width:100%;margin:0}.ctr-res td{padding:6px 8px}.ctr-res tr.on td{background:rgba(250,204,21,.32)}' +
    '.ctr-keys{font-size:13px;line-height:1.75}.ctr-keys b{display:inline-block;min-width:22px;padding:0 5px;border:1px solid rgba(148,163,184,.6);border-radius:4px;text-align:center;margin-right:2px}' +
    'input.ctr-low{background:#fde2e2!important;color:#7f1d1d!important}.ctr-old{opacity:.75}' +
    '.ctr-rt input{width:100px;text-align:right}.ctr-rt td,.ctr-rt th{white-space:nowrap}.ctr-rt td:first-child{white-space:normal;min-width:200px}';
  D.head.appendChild(css);

  /* ================= POS counter (keyboard only) ================= */
  var CP = null;
  function cpPrintOn() { try { return localStorage.getItem('pos_print') !== '0'; } catch (x) { return true; } }
  function cpBeep() { try { var c = new (W.AudioContext || W.webkitAudioContext)(), o = c.createOscillator(); o.frequency.value = 330; o.connect(c.destination); o.start(); setTimeout(function () { o.stop(); c.close(); }, 180); } catch (x) {} }
  function cpMsg(t, ok) { var e = $('cp_st'); if (!e) return; e.textContent = t; e.className = 'msg ' + (ok ? 'k' : 'e'); }
  function cpSub() { return r2(CP.lines.reduce(function (s, l) { return s + r2(l.qty * l.price); }, 0)); }
  function cpNet() { return r2(cpSub() - (CP.disc || 0)); }
  function cpField() { return CP.state === 'disc' ? $('cp_d') : CP.state === 'cash' ? $('cp_c') : $('cp_in'); }
  function cpFocus() { var f = cpField(); if (f && D.activeElement !== f) f.focus(); }
  function cpPrintFlag() { var e = $('cp_pf'); if (e) e.textContent = 'Receipt printing: ' + (cpPrintOn() ? 'ON' : 'OFF') + ' (F9)'; }

  W.SCREENS.pos = async function (arg) {
    var lk = 'pos_counter_' + ((W.ME && W.ME.username) || '');
    if (!arg) { try { arg = localStorage.getItem(lk) || ''; } catch (x) {} }
    var info = await W.api('GET', '/api/counter/info' + (arg ? '?counter=' + encodeURIComponent(arg) : ''));
    if (info.can_choose) { try { localStorage.setItem(lk, info.counter); } catch (x) {} }
    var last = CP ? CP.last : null;
    CP = {info: info, counter: info.counter, lines: [], hist: [], state: 'scan', sel: -1, res: [], ri: 0, resq: '', resQty: 1, last: last, q: Promise.resolve(), nq: 1, disc: 0, discText: ''};
    var other = info.counter === 'retail' ? 'wholesale' : 'retail';
    var keys = [
      ['Scan', 'barcode: the item is added at once'],
      ['5*', 'then scan: adds 5 (2.5* for loose kg)'],
      ['Name', 'type a name + Enter: list, then &uarr; &darr; and Enter, Esc closes'],
      ['&uarr; &darr;', 'with the box empty: choose a line of the bill'],
      ['=3', 'Enter: chosen line (or last line) becomes 3'],
      ['Del', 'removes the chosen line'],
      ['-', 'Enter: takes back the last item'],
      ['*', 'Enter: cancels the bill'],
      ['Enter', 'on an empty box: Discount &rarr; Enter &rarr; Cash &rarr; Enter = bill saved'],
      ['Esc', 'one step back'],
      ['F8', 'reprint last bill'], ['F9', 'receipt printing on / off']
    ];
    if (info.can_choose) keys.push(['F2', 'switch to the ' + esc(info.counters[other].toLowerCase())]);
    $('main').innerHTML = '<h2>POS - ' + esc(info.name) + '</h2>' +
      '<div class="ctr-pos ctr-' + info.counter + '" id="cp_box">' +
      '<div class="ctr-band"><span class="ctr-badge">' + esc(info.name.toUpperCase()) + '</span><span>' + esc(info.user) + ' &middot; ' + esc(dmy(info.date)) + '</span>' +
      '<span class="ctr-hint" id="cp_pf"></span>' + (info.can_choose ? '<span class="ctr-hint">F2 = ' + esc(info.counters[other]) + '</span>' : '') + '</div>' +
      '<div class="card"><div class="row" style="align-items:flex-end"><label style="flex:3;min-width:240px">Barcode or item name<input id="cp_in" class="big" autocomplete="off" spellcheck="false" placeholder="Scan barcode, or type item name and press Enter"></label>' +
      '<label style="width:150px">Qty for next item<input id="cp_q" class="big" value="1" inputmode="decimal" autocomplete="off"></label></div>' +
      '<div id="cp_res"></div><div id="cp_st" class="msg k">Scan an item.</div></div>' +
      '<div class="card"><table id="cp_t" class="ctr-t"></table><div class="ctr-tot">' +
      '<div class="ctr-cell"><span>Subtotal</span><b id="cp_sub">Rs 0</b></div>' +
      '<label class="ctr-cell">Discount on whole bill (Rs or %)<input id="cp_d" class="big" autocomplete="off" disabled placeholder="0"></label>' +
      '<div class="ctr-cell"><span>Net bill</span><b id="cp_net" class="ctr-big">Rs 0</b></div>' +
      '<label class="ctr-cell">Cash received<input id="cp_c" class="big" autocomplete="off" disabled></label>' +
      '<div class="ctr-cell"><span>Change</span><b id="cp_ch">-</b></div></div>' +
      '<p class="muted" style="margin:8px 0 0">Rates come from the ' + esc(info.name.toLowerCase()) + ' rate list and cannot be changed here.</p></div>' +
      '<div class="card ctr-keys">' + keys.map(function (k) { return '<span style="margin-right:14px;white-space:nowrap"><b>' + k[0] + '</b> ' + k[1] + '</span>'; }).join(' ') + '</div>' +
      '<div id="cp_atta"></div><div id="cp_sum" class="muted"></div></div>';
    $('cp_in').onkeydown = cpScanKey;
    $('cp_d').onkeydown = cpDiscKey;
    $('cp_c').onkeydown = cpCashKey;
    /* qty-unlock */
    $('cp_q').onfocus = function () { this.select(); };
    $('cp_q').oninput = function () { var n = +this.value; CP.nq = n > 0 ? n : 1; };
    $('cp_q').onkeydown = function (e) {
      if (e.key !== 'Enter' && e.key !== 'Escape' && e.key !== 'Tab') return;
      e.preventDefault(); e.stopPropagation();
      var n = +this.value;
      if (e.key === 'Escape' || !(n > 0)) { n = 1; this.value = 1; }
      CP.nq = n; cpMsg('Quantity ' + n + ' for the next item.', true); $('cp_in').focus();
    };
    $('cp_box').addEventListener('click', function (e) { if (!e.target.closest('input,select,button,a')) setTimeout(cpFocus, 0); });
    cpPrintFlag(); cpDraw(); cpAtta(); cpSum(); $('cp_in').focus();
  };

  function cpAtta() {
    var a = CP.info.atta || [], el = $('cp_atta'); if (!el) return;
    if (!a.length) { el.innerHTML = ''; return; }
    el.innerHTML = '<div class="card"><h3>Today\'s atta rates on this counter (per 50 kg)</h3><table class="ctr-t"><tr><th>Item</th><th class="r">Full rate</th><th class="r">Cut</th><th class="r">Net</th><th>Cut set on</th></tr>' +
      a.map(function (x) { var old = x.since !== CP.info.date; return '<tr><td>' + esc(x.name) + '</td><td class="r">' + fm(x.full50) + '</td><td class="r">' + fm(x.cut50) + '</td><td class="r"><b>' + fm(x.net50) + '</b></td><td>' +
        (x.since ? esc(dmy(x.since)) + (old ? ' <span class="pill bad">not changed today</span>' : '') : '<span class="pill bad">no cut set</span>') + '</td></tr>'; }).join('') +
      '</table><p class="muted" style="margin:4px 0 0">Bag price = net &times; bag weight &divide; 50. The owner / manager sets the cut in Full rate and daily cut.</p></div>';
  }
  function cpSum() {
    get('/api/counter/summary').then(function (s) {
      var e = $('cp_sum'); if (!e) return;
      e.textContent = 'Today: ' + s.bills + ' bills, Rs ' + fm(s.total) + (s.discount ? ' (discount Rs ' + fm(s.discount) + ')' : '') + (s.mine ? ' - your bills' : ' - all counters') +
        (s.by_counter.length > 1 ? '. ' + s.by_counter.map(function (c) { return c.name + ': ' + c.bills + ' bills, Rs ' + fm(c.total); }).join(' / ') : '');
    }).catch(function () {});
  }
  function cpDraw() {
    if (!$('cp_t')) return;
    $('cp_t').innerHTML = '<tr><th>#</th><th>Item</th><th class="r">Qty</th><th class="r">Rate</th><th class="r">Amount</th></tr>' +
      (CP.lines.length ? CP.lines.map(function (l, i) { return '<tr class="' + (i === CP.sel ? 'ctr-sel' : '') + '"><td>' + (i + 1) + '</td><td>' + esc(l.item) + (l.qty > l.stock ? ' <span class="pill bad">stock ' + fm(l.stock) + '</span>' : '') +
        '</td><td class="r">' + fm(l.qty) + ' <span class="muted">' + esc(l.unit || '') + '</span></td><td class="r">' + fm(l.price) + '</td><td class="r">' + fm(r2(l.qty * l.price)) + '</td></tr>'; }).join('')
        : '<tr><td colspan="5" class="muted">No items yet.</td></tr>');
    $('cp_sub').textContent = 'Rs ' + fm(cpSub());
    $('cp_net').textContent = 'Rs ' + fm(cpNet());
  }
  function cpRes() {
    var el = $('cp_res'); if (!el) return;
    if (!CP.res.length) { el.innerHTML = ''; return; }
    el.innerHTML = '<div class="ctr-res"><table>' + CP.res.map(function (r, i) {
      return '<tr class="' + (i === CP.ri ? 'on' : '') + '"><td>' + esc(r.item) + ' <span class="muted">(' + esc(r.unit) + ')</span></td><td class="muted">' + esc(r.barcode) + '</td>' +
        '<td class="r">' + (r.error ? '<span class="pill bad">cannot sell</span>' : '<b>Rs ' + fm(r.price) + '</b>') + '</td><td class="r muted">stock ' + fm(r.in_stock) + '</td></tr>';
    }).join('') + '</table></div>';
  }
  function cpResClose() { CP.res = []; CP.ri = 0; CP.resq = ''; cpRes(); }
  function cpNew(keep) {
    var last = CP.last;
    CP.lines = []; CP.hist = []; CP.state = 'scan'; CP.sel = -1; CP.res = []; CP.ri = 0; CP.nq = 1; CP.disc = 0; CP.discText = ''; CP.last = last; CP.q = Promise.resolve();
    $('cp_q').value = 1; $('cp_d').value = ''; $('cp_d').disabled = true; $('cp_c').value = ''; $('cp_c').disabled = true; $('cp_c').placeholder = ''; $('cp_ch').textContent = '-';
    cpRes(); cpDraw(); if (!keep) cpMsg('Scan an item.', true); $('cp_in').focus();
  }
  function cpAdd(it, qty) {
    if (it.error) { cpMsg(it.error, false); cpBeep(); return; }
    var ex = CP.lines.filter(function (l) { return l.id === it.item_id; })[0];
    if (ex) ex.qty = r3(ex.qty + qty);
    else { ex = {id: it.item_id, item: it.item, unit: it.unit, price: +it.price, qty: qty, stock: +it.in_stock}; CP.lines.push(ex); }
    CP.hist.push({id: it.item_id, qty: qty, item: it.item}); CP.sel = -1;
    var warn = ex.qty > ex.stock;
    cpMsg(fm(qty) + ' x ' + it.item + '   Rs ' + fm(it.price) + (warn ? '   WARNING: only ' + fm(ex.stock) + ' in stock' : ''), !warn);
    if (warn) cpBeep();
    cpDraw();
  }
  function cpSearchNow(q, qty) {
    return get('/api/counter/search?counter=' + CP.counter + '&q=' + encodeURIComponent(q)).then(function (rows) {
      if (!rows.length) { cpMsg('Nothing found for "' + q + '"', false); cpBeep(); return; }
      if (rows.length === 1) { cpAdd(rows[0], qty); return; }
      CP.res = rows; CP.ri = 0; CP.resq = q; CP.resQty = qty; $('cp_in').value = q; cpRes();
      cpMsg(rows.length + ' items found. Use the arrow keys and Enter to add one, or Esc to close the list.', true);
    });
  }
  function cpQueue(fn) {
    CP.q = CP.q.then(fn).catch(function (er) { cpMsg(er.message, false); cpBeep(); });
  }
  function cpTakeBack() {
    cpQueue(function () {
      var h = CP.hist.pop(); if (!h) { cpMsg('Nothing to take back', false); return; }
      var l = CP.lines.filter(function (x) { return x.id === h.id; })[0];
      if (l) { l.qty = r3(l.qty - h.qty); if (l.qty <= 0) CP.lines.splice(CP.lines.indexOf(l), 1); }
      CP.sel = -1; cpMsg('Took back ' + fm(h.qty) + ' x ' + h.item, true); cpDraw();
    });
  }
  function cpSetQty(q) {
    var l = CP.sel >= 0 ? CP.lines[CP.sel] : CP.lines[CP.lines.length - 1];
    if (!l) { cpMsg('No line to change. Scan an item first.', false); return; }
    CP.hist = CP.hist.filter(function (h) { return h.id !== l.id; });
    if (!(q > 0)) { CP.lines.splice(CP.lines.indexOf(l), 1); CP.sel = -1; cpMsg('Removed ' + l.item, true); cpDraw(); return; }
    l.qty = r3(q); CP.hist.push({id: l.id, qty: l.qty, item: l.item});
    cpMsg(l.item + ' is now ' + fm(l.qty) + (l.qty > l.stock ? '   WARNING: only ' + fm(l.stock) + ' in stock' : ''), l.qty <= l.stock); cpDraw();
  }
  function cpToDisc() {
    cpQueue(function () {
      if (!CP.lines.length) { cpMsg('Bill is empty. Scan an item.', false); return; }
      CP.state = 'disc'; CP.sel = -1; cpDraw();
      var d = $('cp_d'); d.disabled = false; d.value = CP.discText || ''; d.focus(); try { d.select(); } catch (x) {}
      cpMsg('Discount on the whole bill: type Rs (e.g. 50) or percent (e.g. 2%), or press Enter for no discount. Esc = back to items.', true);
    });
  }
  function cpBackToScan(t) {
    CP.state = 'scan'; $('cp_d').disabled = true; $('cp_c').disabled = true; $('cp_c').value = '';
    cpMsg(t || 'Back to items. Scan more, or - Enter to take back the last item.', !t); $('cp_in').focus();
  }

  function cpScanKey(e) {
    var k = e.key, inp = $('cp_in'), v = inp.value.trim();
    if (k === 'ArrowDown' || k === 'ArrowUp') {
      e.preventDefault();
      var d = k === 'ArrowDown' ? 1 : -1;
      if (CP.res.length) { CP.ri = (CP.ri + d + CP.res.length) % CP.res.length; cpRes(); return; }
      if (!CP.lines.length || v) return;
      CP.sel = CP.sel < 0 ? (d > 0 ? 0 : CP.lines.length - 1) : Math.max(0, Math.min(CP.lines.length - 1, CP.sel + d));
      cpDraw(); return;
    }
    if (k === 'Escape') { e.preventDefault(); if (CP.res.length) { cpResClose(); inp.value = ''; cpMsg('List closed.', true); return; } inp.value = ''; if (CP.sel >= 0) { CP.sel = -1; cpDraw(); } return; }
    if (k === 'Delete' && !v && CP.sel >= 0) {
      e.preventDefault();
      var gone = CP.lines.splice(CP.sel, 1)[0];
      CP.hist = CP.hist.filter(function (h) { return h.id !== gone.id; });
      CP.sel = CP.lines.length ? Math.min(CP.sel, CP.lines.length - 1) : -1;
      cpMsg('Removed ' + gone.item, true); cpDraw(); return;
    }
    if (k !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    if (CP.state === 'saving') return;
    inp.value = '';
    if (CP.res.length) {
      if (!v || v === CP.resq) { var pick = CP.res[CP.ri], pq = CP.resQty; cpResClose(); if (CP.state === 'done') cpNew(true); if (pick) cpAdd(pick, pq); return; }
      cpResClose();
    }
    if (CP.state === 'done') { cpNew(true); if (!v) { cpMsg('Scan an item.', true); return; } }
    if (CP.state !== 'scan') { cpFocus(); return; }
    if (!v) { cpToDisc(); return; }
    if (v === '-') { cpTakeBack(); return; }
    if (v === '*') {
      cpQueue(function () { if (CP.lines.length && !W.confirm('Cancel this bill?')) { $('cp_in').focus(); return; } cpNew(true); cpMsg('Bill cancelled.', true); });
      return;
    }
    var m = v.match(/^=\s*(\d+(?:\.\d+)?)$/);
    if (m) { var setq = +m[1]; cpQueue(function () { cpSetQty(setq); }); return; }
    m = v.match(/^(\d+(?:\.\d+)?)\*$/);
    if (m) { CP.nq = +m[1]; $('cp_q').value = m[1]; cpMsg('Quantity ' + m[1] + ' for the next item.', true); return; }
    var qty = CP.nq, code = v;
    m = v.match(/^(\d+(?:\.\d+)?)\*(.+)$/);
    if (m) { qty = +m[1]; code = m[2].trim(); }
    if (!(qty > 0)) { cpMsg('Quantity must be above zero', false); return; }
    CP.nq = 1; $('cp_q').value = 1;
    if (/^\d+$/.test(code)) {
      cpQueue(function () {
        return get('/api/counter/lookup?counter=' + CP.counter + '&barcode=' + encodeURIComponent(code)).then(function (it) { cpAdd(it, qty); }, function (er) {
          if (/not in the item list/.test(er.message)) return cpSearchNow(code, qty);
          throw er;
        });
      });
    } else {
      cpQueue(function () { return cpSearchNow(code, qty); });
    }
  }

  function cpDiscKey(e) {
    if (e.key === 'Escape') { e.preventDefault(); cpBackToScan(); return; }
    if (e.key !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    var t = $('cp_d').value.trim(), sub = cpSub(), d = 0, m = t.match(/^(\d+(?:\.\d+)?)\s*%$/);
    if (m) d = Math.round(sub * (+m[1]) / 100);
    else if (t) { d = num(t); if (d === null || isNaN(d) || d < 0) { cpMsg('Type the discount as Rs (50) or percent (2%)', false); return; } }
    d = r2(d);
    if (d >= sub) { cpMsg('Discount cannot be the whole bill', false); return; }
    CP.disc = d; CP.discText = t; cpDraw();
    CP.state = 'cash';
    var c = $('cp_c'); c.disabled = false; c.value = ''; c.placeholder = fm(cpNet()); c.focus();
    cpMsg((d ? 'Discount Rs ' + fm(d) + '. ' : '') + 'Net bill Rs ' + fm(cpNet()) + '. Type the cash received and press Enter (Enter on empty = exact amount). Esc = back to discount.', true);
  }

  function cpCashKey(e) {
    if (e.key === 'Escape') {
      e.preventDefault(); if (CP.state !== 'cash') return;
      CP.state = 'disc'; $('cp_c').disabled = true; $('cp_c').value = '';
      var d = $('cp_d'); d.focus(); try { d.select(); } catch (x) {}
      cpMsg('Change the discount and press Enter. Esc = back to items.', true); return;
    }
    if (e.key !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    if (CP.state !== 'cash') return;
    var net = cpNet(), t = $('cp_c').value.trim(), cash = t === '' ? net : num(t);
    if (cash === null || isNaN(cash) || cash < net) { cpMsg('Cash is less than the bill (Rs ' + fm(net) + ')', false); cpBeep(); return; }
    CP.state = 'saving'; cpMsg('Saving the bill...', true);
    send('/api/counter/sale', {counter: CP.counter, lines: CP.lines.map(function (l) { return {item_id: l.id, qty: l.qty}; }), discount: CP.disc || 0, cash: cash}).then(function (r) {
      CP.state = 'done'; CP.last = {id: r.id, cash: cash, number: r.number};
      $('cp_ch').textContent = 'Rs ' + fm(r.change); $('cp_net').textContent = 'Rs ' + fm(r.total);
      $('cp_c').disabled = true; $('cp_d').disabled = true;
      cpMsg('Saved bill ' + r.number + '. Change Rs ' + fm(r.change) + '. Press Enter or scan for the next customer.' + (r.warnings && r.warnings.length ? '   NOTE: ' + r.warnings.join(' | ') : ''), true);
      if (cpPrintOn()) cpPrint(r.id, cash);
      cpSum(); $('cp_in').focus();
    }).catch(function (er) {
      cpBeep();
      if (/discount/i.test(er.message)) {
        CP.state = 'disc'; $('cp_c').disabled = true; $('cp_c').value = '';
        var d = $('cp_d'); d.focus(); try { d.select(); } catch (x) {}
        cpMsg(er.message + ' Change the discount and press Enter.', false); return;
      }
      CP.state = 'cash'; $('cp_c').focus();
      cpMsg(er.message + ' (Esc = go back and change the bill.)', false);
    });
  }
  function cpPrint(id, cash) {
    var f = $('ctrf');
    if (!f) { f = D.createElement('iframe'); f.id = 'ctrf'; f.style.cssText = 'position:fixed;width:0;height:0;border:0;right:0;bottom:0'; D.body.appendChild(f); }
    f.src = '/print/counter-receipt/' + id + '?print=1&cash=' + encodeURIComponent(cash);
    setTimeout(function () { if ($('cp_in')) cpFocus(); }, 1500);
  }
  D.addEventListener('keydown', function (e) {
    if (!CP || !$('cp_in')) return;
    if (e.key === 'F2') {
      e.preventDefault();
      if (!CP.info.can_choose) { cpMsg('Only the owner, the manager or a user set to Both counters can switch counters.', false); return; }
      if (CP.lines.length && CP.state !== 'done' && !W.confirm('Switch counter? This bill will be cancelled.')) { cpFocus(); return; }
      W.go('pos', CP.counter === 'retail' ? 'wholesale' : 'retail');
    } else if (e.key === 'F8') {
      e.preventDefault();
      if (CP.last) cpPrint(CP.last.id, CP.last.cash); else cpMsg('No bill yet on this screen', false);
    } else if (e.key === 'F9') {
      e.preventDefault();
      var on = !cpPrintOn(); try { localStorage.setItem('pos_print', on ? '1' : '0'); } catch (x) {}
      cpPrintFlag(); cpMsg('Receipt printing is ' + (on ? 'ON' : 'OFF') + ' now.', true); cpFocus();
    }
  });
  W.addEventListener('focus', function () { if (CP && $('cp_in')) setTimeout(cpFocus, 50); });

  /* counter summary with retail / wholesale split */
  W.SCREENS.possum = async function () {
    $('main').innerHTML = '<h2>Counter summary</h2><div class="card"><div class="row noprint"><label>Date<input id="psd" type="date" value="' + today() + '"></label><button id="psg">Show</button></div><div id="psr"></div></div>';
    async function run() {
      var s = await get('/api/counter/summary?date=' + $('psd').value);
      var st = function (l, v) { return '<div class="stat"><span>' + l + '</span><b>' + v + '</b></div>'; };
      var tb = function (rows, cols) { return rows.length ? '<table class="ctr-t"><tr>' + cols.map(function (c) { return '<th class="' + (c[2] ? 'r' : '') + '">' + c[0] + '</th>'; }).join('') + '</tr>' +
        rows.map(function (r) { return '<tr>' + cols.map(function (c) { var v = r[c[1]]; return '<td class="' + (c[2] ? 'r' : '') + '">' + (c[2] ? fm(v) : esc(v)) + '</td>'; }).join('') + '</tr>'; }).join('') + '</table>' : '<p class="muted">No POS bills on this date.</p>'; };
      $('psr').innerHTML = '<div class="cards">' + st('Bills', s.bills) + st('Net sales', 'Rs ' + fm(s.total)) + st('Discount given', 'Rs ' + fm(s.discount)) + (s.profit !== undefined ? st('Profit on these bills', 'Rs ' + fm(s.profit)) : '') + '</div>' +
        '<h3>By counter</h3>' + tb(s.by_counter, [['Counter', 'name'], ['Bills', 'bills', 1], ['Net sales', 'total', 1], ['Discount', 'discount', 1]]) +
        '<h3>By cashier</h3>' + tb(s.by_user, [['Cashier', 'user'], ['Counter', 'counter'], ['Bills', 'bills', 1], ['Net sales', 'total', 1], ['Discount', 'discount', 1]]) +
        (s.mine ? '<p class="muted">You see your own bills only.</p>' : '');
    }
    $('psg').onclick = function () { run().catch(function (e) { say($('psr'), e.message); }); };
    await run();
  };

  /* ================= Counter rates (retail and wholesale lists) ================= */
  var RS = null;
  function rVal(i) { var c = RS.ch[i.id] || {}; return {retail: c.retail !== undefined ? c.retail : i.retail, wholesale: c.wholesale !== undefined ? c.wholesale : i.wholesale, transport: c.transport !== undefined ? c.transport : i.transport}; }
  function rMin(i) { if (!RS.show) return 0; return r2((i.min || 0) - (i.transport || 0) + rVal(i).transport); }
  function rShown() {
    var q = (($('rq') || {}).value || '').toLowerCase().trim(), c = ($('rc') || {}).value, f = ($('rf') || {}).value;
    return RS.items.filter(function (i) {
      if (c && i.category !== c) return false;
      if (q && (i.label + ' ' + i.barcode).toLowerCase().indexOf(q) < 0) return false;
      var v = rVal(i), mn = rMin(i);
      if (f === 'nowh') return !i.by_full && !(v.wholesale > 0);
      if (f === 'noret') return !i.by_full && !(v.retail > 0);
      if (f === 'low') return RS.show && ((v.retail > 0 && v.retail < mn) || (v.wholesale > 0 && v.wholesale < mn));
      if (f === 'full') return i.by_full;
      return true;
    });
  }
  function rCell(i, k, canSet) {
    var v = rVal(i)[k], low = RS.show && k !== 'transport' && v > 0 && v < rMin(i);
    if (i.by_full && k !== 'transport') return '<td class="r" title="From the full rate and the daily cut">' + fm(v) + ' <span class="muted">(full rate)</span></td>';
    if (!canSet) return '<td class="r">' + fm(v) + '</td>';
    return '<td><input class="rin' + (low ? ' ctr-low' : '') + '" data-id="' + i.id + '" data-k="' + k + '" inputmode="decimal" value="' + (v || v === 0 ? v : '') + '"></td>';
  }
  function rDraw() {
    var L = rShown(), canSet = can('rates'), more = L.length > 300; L = L.slice(0, 300);
    var nch = Object.keys(RS.ch).length;
    $('rtab').innerHTML = (more ? '<p class="muted">Showing the first 300. Use search or the filters to find others.</p>' : '') +
      '<div style="overflow-x:auto"><table class="ctr-rt"><tr><th>Item</th><th class="r">Retail rate</th><th class="r">Wholesale rate</th>' + (RS.show ? '<th class="r">Lowest rate allowed</th><th class="r">Purchase cost</th>' : '') +
      '<th class="r">Transport / unit</th><th class="r">Stock</th><th>Barcode</th></tr>' +
      L.map(function (i) {
        return '<tr data-row="' + i.id + '"><td>' + esc(i.label) + ' <span class="muted">(' + esc(i.unit) + ')</span></td>' + rCell(i, 'retail', canSet) + rCell(i, 'wholesale', canSet) +
          (RS.show ? '<td class="r" data-min="' + i.id + '">' + fm(rMin(i)) + '</td><td class="r">' + fm(i.cost) + '</td>' : '') +
          rCell(i, 'transport', canSet) + '<td class="r">' + fm(i.on_hand) + '</td><td>' + esc(i.barcode) + '</td></tr>';
      }).join('') + '</table></div>' + (nch ? '<p class="muted">' + nch + ' item(s) changed, not saved yet.</p>' : '');
  }
  function rInput(el) {
    var id = +el.dataset.id, k = el.dataset.k, it = RS.items.filter(function (x) { return x.id === id; })[0]; if (!it) return;
    var v = num(el.value), c = RS.ch[id] || {};
    if (v === null || isNaN(v) || v === it[k]) delete c[k]; else c[k] = v;
    if (Object.keys(c).length) RS.ch[id] = c; else delete RS.ch[id];
    var row = el.closest('tr'), mn = rMin(it);
    if (RS.show) {
      var mc = row.querySelector('[data-min]'); if (mc) mc.textContent = fm(mn);
      row.querySelectorAll('input.rin').forEach(function (x) { if (x.dataset.k === 'transport') return; var xv = num(x.value); x.classList.toggle('ctr-low', xv > 0 && xv < mn); });
    }
  }
  function rBulk(fn, onlyEmptyWholesale) {
    rShown().forEach(function (i) {
      if (i.by_full) return;
      var v = rVal(i), c = RS.ch[i.id] || {};
      var r = fn(v, i); if (!r) return;
      Object.keys(r).forEach(function (k) { if (r[k] > 0 && r[k] !== i[k]) c[k] = r[k]; });
      if (Object.keys(c).length) RS.ch[i.id] = c;
    });
    rDraw();
  }
  async function rReload(text, ok) {
    var d = await get('/api/counter/rates'); RS.items = d.items; RS.ch = {}; rDraw(); if (text) say($('rm'), text, ok);
  }
  async function rUsers() {
    var box = $('ru'); if (!box) return;
    var us = await get('/api/counter/users');
    box.innerHTML = us.length ? '<table class="ctr-t"><tr><th>User</th><th>Role</th><th>Name</th><th>Works on</th></tr>' + us.map(function (u) {
      return '<tr><td>' + esc(u.username) + '</td><td>' + esc(u.role) + '</td><td>' + esc(u.full_name) + '</td><td><select data-u="' + esc(u.username) + '"><option value="">Retail counter (not chosen)</option><option value="retail">Retail counter</option><option value="wholesale">Wholesale counter</option><option value="both">Both counters (F2 switches)</option></select> <span class="muted" data-ok="' + esc(u.username) + '"></span></td></tr>';
    }).join('') + '</table>' : '<p class="muted">No POS users yet. Make them in Tools &gt; Users (role Cashier).</p>';
    box.insertAdjacentHTML('beforeend', '<p class="muted">The choice saves by itself (no Save button). Owner, manager and users set to Both counters can switch counters on the POS screen with F2. Everyone else works only on the counter chosen here.</p><div id="rum"></div>');
    box.querySelectorAll('select[data-u]').forEach(function (s) {
      var u = us.filter(function (x) { return x.username === s.dataset.u; })[0]; s.value = u ? u.counter : '';
      s.onchange = function () {
        var okEl = box.querySelector('[data-ok="' + CSS.escape(s.dataset.u) + '"]');
        send('/api/counter/assign', {username: s.dataset.u, counter: s.value}).then(function () {
          var what = s.value === 'both' ? 'both counters (F2 switches)' : 'the ' + (s.value === 'wholesale' ? 'wholesale' : 'retail') + ' counter';
          if (okEl) okEl.textContent = 'Saved';
          say($('rum'), s.dataset.u + ' now works on ' + what + '.', true);
        }).catch(function (e) { if (okEl) okEl.textContent = ''; say($('rum'), e.message); });
      };
    });
  }
  W.SCREENS.rates = async function (mode) {
    if (mode === 'history') {
      var h = await W.api('GET', '/api/counter/rate-history');
      $('main').innerHTML = '<h2>Rate change history</h2><div class="card"><div class="row noprint"><button class="sec2" type="button" onclick="go(\'rates\')">Back to counter rates</button></div>' +
        '<table class="ctr-t"><tr><th>When</th><th>Item</th><th>List</th><th class="r">Old</th><th class="r">New</th><th class="r">Change</th><th>By</th><th>Note</th></tr>' +
        h.map(function (r) { return '<tr><td>' + esc(r.ts) + '</td><td>' + esc(r.item) + '</td><td>' + esc(r.list) + '</td><td class="r">' + fm(r.old) + '</td><td class="r">' + fm(r.new) + '</td><td class="r" style="color:' + (r.change >= 0 ? 'var(--ok)' : 'var(--bad)') + '">' +
          (r.change > 0 ? '+' : '') + fm(r.change) + (r.pct !== null ? ' (' + r.pct + '%)' : '') + '</td><td>' + esc(r.by) + '</td><td>' + esc(r.note) + '</td></tr>'; }).join('') + '</table></div>';
      return;
    }
    var d = await W.api('GET', '/api/counter/rates');
    RS = {items: d.items, show: d.show_cost, ch: {}};
    var canSet = can('rates');
    $('main').innerHTML = '<h2>Counter rates (retail and wholesale)</h2>' +
      '<p class="muted">Two rate lists: <b>Retail counter</b> and <b>Wholesale counter</b>. ' + (canSet ? (can('approve') ? 'Change the rates and press Save; both counters use them at once.' : 'Your changes go to the manager / owner for approval before the counters use them.') : 'Only the owner, manager or accountant can change rates.') +
      ' The counters cannot change any rate. A rate cannot be below purchase cost + transport' + (d.show_cost ? ' (purchase cost = latest purchase or average cost, whichever is higher)' : '') + '. Atta-type items take their price from the full rate and the daily cut: <a class="l" onclick="go(\'cuts\')">Full rate and daily cut</a>.</p>' +
      '<div class="card"><div class="row noprint"><label style="flex:1;min-width:200px">Search<input id="rq" placeholder="item name, brand or barcode"></label>' +
      '<label>Category<select id="rc"><option value="">All</option><option>Goods</option><option>Bardana</option><option>Material</option></select></label>' +
      '<label>Show<select id="rf"><option value="">All items</option><option value="nowh">No wholesale rate yet</option><option value="noret">No retail rate yet</option>' + (d.show_cost ? '<option value="low">Below cost</option>' : '') + '<option value="full">Priced by full rate</option></select></label></div>' +
      (canSet ? '<div class="row noprint"><label>Change<select id="rt2"><option value="retail">Retail rates</option><option value="wholesale">Wholesale rates</option></select></label><label>by %<input id="rp" inputmode="decimal" style="width:100px" placeholder="2 or -1.5"></label><button class="sec2" type="button" id="rpb">Apply %</button>' +
        '<label>or by Rs<input id="rr" inputmode="decimal" style="width:100px" placeholder="50 or -20"></label><button class="sec2" type="button" id="rrb">Apply Rs</button>' +
        '<label>Empty wholesale = retail minus %<input id="rw" inputmode="decimal" style="width:100px" placeholder="e.g. 3"></label><button class="sec2" type="button" id="rwb">Fill</button></div><p class="muted" style="margin:0">These buttons change only the items shown below (use search / filters first). Nothing is saved until you press Save.</p>' : '') +
      '<div id="rtab"></div><div class="row noprint">' + (canSet ? '<label style="flex:1">Note<input id="rn" placeholder="e.g. new purchase rates"></label><button id="rs" type="button">Save changed rates</button>' : '') +
      '<a href="/print/counter-rates?counter=retail&print=1" target="_blank"><button class="sec2" type="button">Print retail list</button></a> <a href="/print/counter-rates?counter=wholesale&print=1" target="_blank"><button class="sec2" type="button">Print wholesale list</button></a> ' +
      '<button class="sec2" type="button" onclick="go(\'rates\',\'history\')">History</button></div><div id="rm"></div></div>' +
      (can('users') ? '<div class="card"><h3>Which counter each POS user works on</h3><div id="ru"></div></div>' : '');
    $('rq').oninput = rDraw; $('rc').onchange = rDraw; $('rf').onchange = rDraw;
    $('rtab').addEventListener('input', function (e) { if (e.target.classList.contains('rin')) rInput(e.target); });
    rDraw();
    if (canSet) {
      $('rpb').onclick = function () { var p = num($('rp').value), k = $('rt2').value; if (!p) return; rBulk(function (v) { var o = {}; if (v[k] > 0) o[k] = Math.round(v[k] * (1 + p / 100)); return o; }); };
      $('rrb').onclick = function () { var a = num($('rr').value), k = $('rt2').value; if (!a) return; rBulk(function (v) { var o = {}; if (v[k] > 0) o[k] = Math.round(v[k] + a); return o; }); };
      $('rwb').onclick = function () { var p = num($('rw').value); if (p === null || isNaN(p)) return; rBulk(function (v) { return (!(v.wholesale > 0) && v.retail > 0) ? {wholesale: Math.round(v.retail * (1 - p / 100))} : null; }); };
      $('rs').onclick = function () {
        var ch = Object.keys(RS.ch).map(function (id) { var c = RS.ch[id], o = {item_id: +id}; Object.keys(c).forEach(function (k) { o[k] = c[k]; }); return o; });
        if (!ch.length) { say($('rm'), 'No rate was changed'); return; }
        $('rs').disabled = true;
        send('/api/counter/rates', {changes: ch, note: $('rn').value}).then(function (r) {
          return rReload(r.changed + ' change(s) saved. The counters use them now.' + (r.warnings && r.warnings.length ? ' Check: ' + r.warnings.join('; ') : ''), true);
        }).catch(function (e) { if (e.pending) return rReload(e.message, true); say($('rm'), e.message); }).then(function () { $('rs').disabled = false; });
      };
    }
    rUsers().catch(function () {});
  };

  /* ================= Full rate and daily cut ================= */
  var CT = null;
  function ctCut(name, c) { var el = D.querySelector('input.cti[data-n="' + CSS.escape(name) + '"][data-c="' + c + '"]'); if (el) { var v = num(el.value); return v === null || isNaN(v) ? null : v; } var n = CT.names.filter(function (x) { return x.name === name; })[0]; return n ? n[c].cut : 0; }
  function ctPrice(full, cut, w) { return Math.round((full - cut) * w / 50); }
  function ctDraw() {
    var box = $('cpv'); if (!box) return;
    var any = false, h = '<table class="ctr-t"><tr><th>Item</th><th class="r">Stock</th><th class="r">Retail price</th><th class="r">Wholesale price</th>' + (CT.show_cost ? '<th class="r">Lowest allowed (cost + transport)</th>' : '') + '</tr>';
    CT.names.forEach(function (n) {
      if (!(n.full50 > 0)) return;
      var cr = ctCut(n.name, 'retail'), cw = ctCut(n.name, 'wholesale');
      var nr = $('ctn_' + n.name + '_retail'), nw = $('ctn_' + n.name + '_wholesale');
      if (nr) nr.textContent = cr === null ? '-' : fm(n.full50 - cr);
      if (nw) nw.textContent = cw === null ? '-' : fm(n.full50 - cw);
      n.items.forEach(function (it) {
        any = true;
        var pr = cr === null ? null : ctPrice(n.full50, cr, it.weight_kg), pw = cw === null ? null : ctPrice(n.full50, cw, it.weight_kg);
        var bad = function (p) { return CT.show_cost && p !== null && it.min > 0 && p < it.min; };
        h += '<tr><td>' + esc(it.label) + '</td><td class="r">' + fm(it.on_hand) + '</td><td class="r"' + (bad(pr) ? ' style="color:var(--bad);font-weight:700"' : '') + '>' + (pr === null ? '-' : fm(pr)) + (bad(pr) ? ' below cost' : '') + '</td>' +
          '<td class="r"' + (bad(pw) ? ' style="color:var(--bad);font-weight:700"' : '') + '>' + (pw === null ? '-' : fm(pw)) + (bad(pw) ? ' below cost' : '') + '</td>' + (CT.show_cost ? '<td class="r">' + fm(it.min) + '</td>' : '') + '</tr>';
      });
    });
    box.innerHTML = any ? h + '</table>' : '<p class="muted">No items with these names and a bag weight yet. The item name must be the same as here (for example item "Atta", brand "Sultan", 10 kg).</p>';
  }
  W.SCREENS.cuts = async function () {
    var d = await W.api('GET', '/api/counter/cuts');
    CT = d;
    var canCut = can('rates'), canFull = can('users');
    var setOn = function (x) { return x.since ? esc(dmy(x.since)) + (x.since !== d.today ? ' <span class="pill bad">old</span>' : '') + (x.by ? ' <span class="muted">' + esc(x.by) + '</span>' : '') : '<span class="muted">never</span>'; };
    var cutIn = function (n, c) { return canCut && n.full50 > 0 ? '<input class="cti r" data-n="' + esc(n.name) + '" data-c="' + c + '" inputmode="decimal" style="width:90px" value="' + n[c].cut + '">' : fm(n[c].cut); };
    $('main').innerHTML = '<h2>Full rate and daily cut</h2>' +
      '<div class="card"><p style="margin:0 0 6px">Full rate is per 50 kg. <b>Mill direct trip</b> takes this full rate by itself. <b>POS counters</b>: price of a bag = (full rate &minus; today\'s cut of that counter) &times; bag weight &divide; 50, in whole rupees.</p>' +
      '<p class="muted" style="margin:0">Example: full rate 8,000, retail cut 150 &rarr; 7,850 per 50 kg &rarr; 10 kg bag Rs 1,570 on the retail counter. Set the cut every morning. If it is not changed, the last cut stays. A cut that makes a bag cheaper than its cost + transport is not accepted.</p></div>' +
      '<div class="card"><h3>Full rates (per 50 kg)</h3>' + (canFull ?
        '<div class="row">' + d.names.map(function (n, i) { return '<label>' + esc(n.name) + '<input id="fr' + i + '" inputmode="decimal" style="width:100px" value="' + (n.full50 || 0) + '"></label>'; }).join('') +
        '<label>New item name<input id="frn" placeholder="e.g. Chokar" style="width:110px"></label><label>Rate<input id="frv" inputmode="decimal" style="width:90px"></label><label>Effective from<input id="fre" type="date" value="' + d.today + '"></label><button id="frb" type="button">Save full rates</button></div><div id="frm"></div>'
        : '<p>' + d.names.map(function (n) { return esc(n.name) + ' <b>' + fm(n.full50) + '</b>'; }).join(' &middot; ') + '</p><p class="muted">Only the owner / admin changes the full rate.</p>') +
      '<p class="muted" style="margin:4px 0 0">The item name must be the same as the item name in Items (for example Atta for "Atta Sultan 10 kg").</p></div>' +
      '<div class="card"><h3>Daily cut per 50 kg (today ' + esc(dmy(d.date)) + ')</h3><div style="overflow-x:auto"><table class="ctr-t"><tr><th>Item</th><th class="r">Full rate</th><th class="r">Retail cut</th><th class="r">Retail net</th><th>Retail cut set on</th><th class="r">Wholesale cut</th><th class="r">Wholesale net</th><th>Wholesale cut set on</th></tr>' +
      d.names.map(function (n) {
        return '<tr><td><b>' + esc(n.name) + '</b></td><td class="r">' + (n.full50 > 0 ? fm(n.full50) : '<span class="pill bad">not set</span>') + '</td><td class="r">' + cutIn(n, 'retail') + '</td><td class="r"><b id="ctn_' + esc(n.name) + '_retail">' + fm(n.retail.net50) + '</b></td><td>' + setOn(n.retail) +
          '</td><td class="r">' + cutIn(n, 'wholesale') + '</td><td class="r"><b id="ctn_' + esc(n.name) + '_wholesale">' + fm(n.wholesale.net50) + '</b></td><td>' + setOn(n.wholesale) + '</td></tr>';
      }).join('') + '</table></div>' +
      (canCut ? '<div class="row"><button id="cs" type="button">Save cuts for today</button><span class="muted">Saving also marks unchanged cuts as checked today.</span></div>' : '<p class="muted">Only the owner, manager or accountant sets the cut.</p>') + '<div id="cm"></div></div>' +
      '<div class="card"><h3>Bag prices at the counters</h3><div id="cpv"></div></div>' +
      '<div class="card"><h3>Cut history</h3>' + (d.history.length ? '<table class="ctr-t"><tr><th>When</th><th>For date</th><th>Item</th><th>Counter</th><th class="r">Cut / 50 kg</th><th>By</th></tr>' +
        d.history.map(function (r) { return '<tr><td>' + esc(r.ts) + '</td><td>' + esc(dmy(r.date)) + '</td><td>' + esc(r.name) + '</td><td>' + esc(r.counter) + '</td><td class="r">' + fm(r.cut) + '</td><td>' + esc(r.by) + '</td></tr>'; }).join('') + '</table>' : '<p class="muted">No cut saved yet.</p>') + '</div>' +
      '<div class="card"><h3>Full rate history</h3>' + (d.full_history.length ? '<table class="ctr-t"><tr><th>Item</th><th class="r">Rate</th><th>Effective from</th><th>By</th></tr>' +
        d.full_history.map(function (r) { return '<tr><td>' + esc(r.name) + '</td><td class="r">' + fm(r.rate) + '</td><td>' + esc(dmy(r.from)) + '</td><td>' + esc(r.by) + '</td></tr>'; }).join('') + '</table>' : '<p class="muted">No full rate saved yet.</p>') + '</div>';
    ctDraw();
    D.querySelectorAll('input.cti').forEach(function (el) { el.oninput = ctDraw; });
    if ($('cs')) $('cs').onclick = function () {
      var cuts = {}, bad = '';
      D.querySelectorAll('input.cti').forEach(function (el) { var v = num(el.value); if (v === null || isNaN(v) || v < 0) { bad = bad || el.dataset.n; return; } (cuts[el.dataset.n] = cuts[el.dataset.n] || {})[el.dataset.c] = v; });
      if (bad) { say($('cm'), 'Check the cut of ' + bad); return; }
      if (!Object.keys(cuts).length) { say($('cm'), 'Set the full rate first'); return; }
      $('cs').disabled = true;
      send('/api/counter/cuts', {date: d.date, cuts: cuts}).then(function (r) { W.go('cuts'); setTimeout(function () { say($('cm'), r.saved + ' cut(s) saved for ' + dmy(r.date) + '. The counters use them now.', true); }, 600); })
        .catch(function (e) { say($('cm'), e.message, !!e.pending); }).then(function () { if ($('cs')) $('cs').disabled = false; });
    };
    if ($('frb')) $('frb').onclick = function () {
      var r = {};
      d.names.forEach(function (n, i) { var v = num($('fr' + i).value); if (v !== null && !isNaN(v) && v !== (n.full50 || 0)) r[n.name] = v; });
      if ($('frn').value.trim() && num($('frv').value)) r[$('frn').value.trim()] = num($('frv').value);
      if (!Object.keys(r).length) { say($('frm'), 'Nothing changed'); return; }
      var ef = $('fre').value;
      send('/api/fullrates', {rates: r, effective_from: ef}).then(function () { W.go('cuts'); setTimeout(function () { say($('frm'), ef && ef > today() ? 'Full rates saved. They start on ' + dmy(ef) + '; till then the present rate stays.' : 'Full rates saved. Mill trips and both counters use them now.', true); }, 600); })
        .catch(function (e) { say($('frm'), e.message, !!e.pending); });
    };
  };
  W.SCREENS.fullrates = function () { return W.SCREENS.cuts.apply(this, arguments); };

  /* dashboard: quick buttons for the daily work */
  var _dash = W.SCREENS.dash;
  if (_dash) W.SCREENS.dash = async function () {
    var r = await _dash.apply(this, arguments);
    try {
      var h = [].slice.call(D.querySelectorAll('#main .card h3')).filter(function (x) { return /quick actions/i.test(x.textContent); })[0];
      var row = h && h.parentNode.querySelector('.row');
      if (row && !row.querySelector('[data-ctr]')) {
        if (can('view')) row.insertAdjacentHTML('beforeend', '<button class="sec2" data-ctr="1" onclick="go(\'cuts\')">Full rate and daily cut</button><button class="sec2" data-ctr="2" onclick="go(\'rates\')">Counter rates</button>');
      }
    } catch (e) {}
    return r;
  };

  /* menu */
  (function () {
    var MN = W.MENU; if (!Array.isArray(MN)) return;
    function grp(k) { return MN.filter(function (g) { return g.k === k; })[0]; }
    var pos = grp('pos');
    if (pos) pos.items = [['POS counter', 'pos', '', 'pos'], ['Counter summary', 'possum', '', 'pos'], ['sec', 'Rates'], ['Counter rates (retail / wholesale)', 'rates', '', 'view'], ['Full rate and daily cut', 'cuts', '', 'view']];
    var stk = grp('stk'); if (stk) stk.items.forEach(function (x) { if (x[1] === 'rates') { x[0] = 'Counter rates (retail / wholesale)'; x[3] = 'view'; } });
    var trip = grp('trip'); if (trip) trip.items.forEach(function (x) { if (x[1] === 'fullrates') x[0] = 'Full rates and daily cut'; });
  })();

  /* settings: counter POS (sale without stock, receipt terms) */
  (function () {
    if (!W.SCREENS || typeof W.SCREENS.settings !== 'function') return;
    var prev = W.SCREENS.settings;
    function eh(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
    W.SCREENS.settings = async function () {
      await prev.apply(this, arguments);
      var s, m = D.getElementById('main');
      if (!m) return;
      try { s = await W.api('GET', '/api/counter/settings'); } catch (e) { return; }
      m.insertAdjacentHTML('beforeend', '<div class="card"><h3>POS slip and sale</h3>' +
        '<div class="row"><label>Name on POS slip<input id="ctr_pc" value="' + eh(s.pos_company) + '"></label>' +
        '<label>Address on POS slip<input id="ctr_pa" value="' + eh(s.pos_address) + '"></label>' +
        '<label>Phone on POS slip<input id="ctr_pp" value="' + eh(s.pos_phone) + '"></label></div>' +
        '<div class="muted" style="margin:4px 0 10px">Leave the name empty to use Company on printed bills.</div>' +
        '<label style="flex-direction:row;align-items:center;gap:8px;font-size:14px;color:var(--ink)"><input type="checkbox" id="ctr_short"' +
        (s.pos_allow_short === '1' ? ' checked' : '') + '> Allow sale on POS even when stock is zero (stock goes minus until the purchase is entered)</label>' +
        '<label style="margin-top:10px">Receipt terms and conditions (one per line)<textarea id="ctr_terms" rows="4" style="width:100%">' + eh(s.receipt_terms) + '</textarea></label>' +
        '<div class="row" style="margin-top:8px;align-items:center;gap:10px"><button id="ctr_save">Save counter settings</button><span id="ctr_msg" class="muted"></span></div></div>');
      D.getElementById('ctr_save').onclick = function () {
        var out = D.getElementById('ctr_msg');
        out.textContent = 'Saving...';
        W.api('POST', '/api/counter/settings', {pos_company: D.getElementById('ctr_pc').value, pos_address: D.getElementById('ctr_pa').value, pos_phone: D.getElementById('ctr_pp').value, pos_allow_short: D.getElementById('ctr_short').checked ? '1' : '0', receipt_terms: D.getElementById('ctr_terms').value})
          .then(function () { out.textContent = 'Saved.'; }, function (e) { out.textContent = (e && e.message) || 'Could not save'; });
      };
    };
  })();

  /* restart the screen that is open, so the new menu and screens show at once */
  if ($('app') && W.ME && typeof W.shell === 'function') {
    var cur = W.CUR || ['dash', ''];
    try { W.shell(); W.go(cur[0], cur[1] || undefined); } catch (e) { if (W.console) console.error('[counters] restart', e); }
  }
})();
