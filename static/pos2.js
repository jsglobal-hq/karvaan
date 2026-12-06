/* Karvaan v11c - Counter POS.
   Bill line: Sr | Barcode | Item name | Qty | Sale price | Disc % | Flat disc | Total. After every scan the quantity is asked, then back to the scanner.
   F2 switch counter, F3 credit (bill on a customer's credit, receive his cash, who owes how much), F4 sale return (bill number or barcode; cash back or exchange),
   F6 counter cash (cash taken out, closing), F7 payment window (v15n: cash + card + bank / other in one bill, change, saved and printed),
   Shift+F7 mill pickup (paid here, goods lifted at the mill), F8 reprint, F9 receipt printing on / off.
   v15n: every line shows its purchase price; the counter may type the sale price (never below the purchase price), and an item with no
   counter rate asks for it. The server checks every rule again. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function n0(x) { x = +String(x == null ? '' : x).replace(/,/g, ''); return isFinite(x) ? x : 0; }
  function r2(n) { return Math.round((+n || 0) * 100) / 100; }
  function r3(n) { return Math.round((+n || 0) * 1000) / 1000; }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
  function f2(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }
  function send(u, b) { return W.api('POST', u, b); }
  function today() { var d = (W.pkNow ? W.pkNow() : new Date()); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function printOn() { try { return localStorage.getItem('pos_print') !== '0'; } catch (x) { return true; } }
  function beep() { try { var c = new (W.AudioContext || W.webkitAudioContext)(), o = c.createOscillator(); o.frequency.value = 330; o.connect(c.destination); o.start(); setTimeout(function () { o.stop(); c.close(); }, 180); } catch (x) {} }
  /* v15h: a weight packet line (Item Barcode Printing: 500 GM of a KG item): the qty box shows packets, the line keeps KG */
  function shownQ(l) { return l && l.pk ? r3(n0(l.qty) / l.pk) : (l ? l.qty : ''); }
  function setQ(l, v) { l.qty = r3(n0(v) * (l.pk || 1)); return l.qty; }
  /* v15r: an extra barcode with its own qty (carton barcode = 6 / 12 pieces) works the same way: the qty box counts scans (cartons) */
  function pkU(l) { return l && l.pq ? (l.pu || 'PCS') : 'KG'; }
  function pkTxt(l, n) { return l.pq ? fm(n) + ' x ' + l.pl + ' (' + fm(l.qty) + ' ' + pkU(l) + ')' : fm(n) + ' x ' + l.pl + ' packet (' + fm(l.qty) + ' KG)'; }
  function pkNote(l) { return l && l.pk ? '<br><small class="muted">' + (l.pq ? fm(shownQ(l)) + ' x ' + esc(l.pl) + ' (barcode) = ' + fm(l.qty) + ' ' + esc(pkU(l)) : esc(l.pl) + ' packet x ' + fm(shownQ(l)) + ' = ' + fm(l.qty) + ' KG') + '</small>' : ''; }
  function looksLikeCode(v) { v = String(v || '').trim(); return /^\d{7,}$/.test(v) || /[A-Za-z]/.test(v) && !/^\d+(\.\d+)?$/.test(v); }
  var NAME_USERS = [];   // v17qo: these counter users may also find an item by its name
  function nameOk() { if (NAME_USERS.indexOf(String((W.ME && W.ME.username) || '').toLowerCase()) >= 0) return true;              // v14g: only the owner / manager finds an item by its name; a cashier scans it or types its barcode number
    var r = String((W.ME && W.ME.role) || '').toLowerCase();
    return /(^|[+,\s])(owner|admin|manager)($|[+,\s])/.test(r);
  }
  function noName(v) {
    return /^\d+$/.test(v) ? 'Barcode ' + v + ' is not on any item. Scan the right barcode, or ask the owner / manager to put a barcode on this item.'
      : 'Searching items by name is off. Scan the item\'s barcode or type the barcode number and press Enter.';
  }

  var css = D.createElement('style');
  css.textContent =
    '.p2-band{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;margin:0 0 10px}.p2-badge{font-weight:800;letter-spacing:.06em;padding:6px 14px;border-radius:8px;color:#fff;font-size:15px}' +
    '.p2-retail .p2-badge{background:#15803d}.p2-wholesale .p2-badge{background:#1d4ed8}.p2-return .p2-badge{background:#b91c1c}.p2-mill .p2-badge{background:#c2410c}.p2-hint{font-size:12.5px;color:#475569}' +
    '.p2-held{display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:#ecfeff;border:2px solid #06b6d4;border-radius:8px;padding:6px 10px;margin:0 0 8px;color:#155e75}.p2-hchip{background:#fff;border:1px solid #06b6d4;border-radius:14px;padding:3px 10px;cursor:pointer;font-weight:700;color:#0e7490;text-decoration:none}.p2-hchip:hover{background:#cffafe}.p2-rule{background:#fef3c7;border:2px solid #f59e0b;border-radius:8px;padding:5px 10px;margin:0 0 8px;font-weight:800;color:#78350f;font-size:14px}.p2-millbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:#fff7ed;border:2px solid #fdba74;border-radius:8px;padding:6px 10px;margin:0 0 8px;font-weight:600;color:#9a3412}.p2-millbar select{font-weight:600}' +
    '.p2-k{display:inline-block;min-width:20px;padding:0 5px;border:1px solid #cbd5e1;border-radius:4px;text-align:center;font-weight:700;background:#fff}' +
    '.p2-grid{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:12px;align-items:start}@media(max-width:1000px){.p2-grid{grid-template-columns:1fr}}' +
    '.p2-t{width:100%;border-collapse:collapse;font-size:13px}.p2-t th{background:#1f3a5f;color:#fff;font-weight:600;padding:7px 6px;text-align:left;font-size:12px}' +
    '.p2-t td{border-bottom:1px solid #e2e8f0;padding:4px 6px;vertical-align:middle}.p2-t .r{text-align:right}.p2-t input{width:100%;box-sizing:border-box;text-align:right;padding:5px}' +
    '.p2-t tr.sel td{background:#fef9c3}.p2-t tr.new td{background:#ecfdf5}.p2-t td.nm{min-width:220px}' +
    '.p2-sum{border:1px solid #cbd5e1;border-radius:10px;padding:10px 12px;background:#f8fafc}.p2-sum table{width:100%;border-collapse:collapse}' +
    '.p2-sum td{padding:5px 2px;border-bottom:1px solid #e2e8f0;font-size:13.5px}.p2-sum td.r{text-align:right}.p2-sum tr.big td{font-size:22px;font-weight:800;color:#1f3a5f}' +
    '.p2-sum input{width:120px;text-align:right;font-size:16px;padding:6px}.p2-sum .chg{font-size:24px;font-weight:800;color:#15803d}' +
    '.p2-res{margin:6px 0;border:1px solid #cbd5e1;border-radius:8px;overflow:hidden}.p2-res table{width:100%;margin:0}.p2-res td{padding:6px 8px}.p2-res tr.on td{background:#fef08a}' +
    '.p2-in{font-size:20px!important;padding:10px!important}.p2-cash{border:2px solid #1f3a5f;border-radius:10px;padding:12px;margin-top:10px;background:#fff}' +
    '.p2-cash table{border-collapse:collapse}.p2-cash td{padding:4px 8px;border-bottom:1px solid #e2e8f0}.p2-cash td.r{text-align:right}.p2-cash input{width:90px;text-align:right}' +
    '.p2-credit{background:#fee2e2;color:#7f1d1d;border-radius:8px;padding:8px 10px;margin:6px 0;font-weight:700}' +
    '.p2-udhaar .p2-badge{background:#7e22ce}.p2-udbar{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;background:#faf5ff;border:2px solid #d8b4fe;border-radius:8px;padding:6px 10px;margin:0 0 8px;color:#581c87}' +
    '.p2-ud{border-color:#7e22ce}.p2-ud table{width:100%}.p2-ud tr.on td{background:#f3e8ff}.p2-ud td.r,.p2-ud th.r{text-align:right}.p2-ud input.p2ua{width:100px;text-align:right}' +
    '.p2-ud .big{font-size:20px;font-weight:800;color:#7e22ce}.p2-ud label{display:block}.p2-ud .row label{display:inline-block}' +
    '.p2-ud input#p2us{width:100%;max-width:560px;text-align:left}.p2-ud input#p2un,.p2-ud input#p2up{text-align:left}.p2-ud input#p2ra{width:150px}' +
    '#p2ul{max-height:340px;overflow:auto}';
  D.head.appendChild(css);

  var P = null;
  function millOn() { return typeof W.KV_TRADE !== 'function' || W.KV_TRADE(); }   // mill pickup belongs to the flour-trade menus (Settings > Region)
  function msg(t, ok) { var e = $('p2st'); if (e) { e.textContent = t; e.className = 'msg ' + (ok ? 'k' : 'e'); } }
  function line(i) { return P.lines[i]; }
  function calc(l) {
    var amt = r2(l.qty * l.price), d = r2(amt * n0(l.dp) / 100 + n0(l.flat));
    return {amt: amt, disc: d, net: r2(amt - d)};
  }
  function totals() {
    var t = {items: P.lines.length, qty: 0, gross: 0, disc: 0, net: 0, promo: 0};
    var pr = typeof W.KV_PROMO === 'function' ? W.KV_PROMO(P.lines) : null;      // promotions (cstore.js); the server applies the same rules
    P.lines.forEach(function (l, i) { var c = calc(l), pd = pr && pr[i] ? pr[i] : 0; t.qty = r3(t.qty + l.qty); t.gross = r2(t.gross + c.amt); t.disc = r2(t.disc + c.disc + pd); t.net = r2(t.net + c.net - pd); t.promo = r2(t.promo + pd); });
    var bt = String(P.billDisc || '').trim(), m = bt.match(/^(\d+(?:\.\d+)?)\s*%$/);
    t.bill = m ? r2(t.net * (+m[1]) / 100) : r2(n0(bt));
    t.total = r2(t.net - t.bill);
    t.credit = P.credit ? P.credit.amount : 0;
    t.due = r2(t.total - t.credit);
    return t;
  }

  /* ---------------- v15q: bill hold ----------------
     The bill in hand is kept (in this browser) until it is saved or cancelled: opening another screen, a refresh, F2 (other
     counter), F4 (sale return) or a bill from My bills does not lose it - it comes back when the counter opens again.
     Shift+F2 puts the bill on hold and starts a new one (serve the next customer); Shift+F2 again, or a click on the held
     bill, brings it back. */
  function hUser() { return (W.ME && W.ME.username) || ''; }
  function curKey(ctr) { return 'p2_cur_' + hUser() + '_' + (ctr || (P && P.counter) || ''); }
  function heldKey() { return 'p2_held_' + hUser(); }
  function heldAll() { try { var a = JSON.parse(localStorage.getItem(heldKey()) || '[]'); return Array.isArray(a) ? a : []; } catch (x) { return []; } }
  function heldSet(a) { try { localStorage.setItem(heldKey(), JSON.stringify(a.slice(-12))); } catch (x) {} }
  function heldMine() { return heldAll().filter(function (h) { return P && h.counter === P.counter; }); }
  function inHand() { return !!(P && P.mode === 'sale' && P.state !== 'done' && P.lines.length); }
  function saveCur() {
    if (!P || !P.counter || P.mode !== 'sale' || !$('p2q')) return;      // only while the sale screen is open
    try {
      if (inHand()) localStorage.setItem(curKey(), JSON.stringify({lines: P.lines, billDisc: P.billDisc, cust: P.cust, mill: P.mill, credit: P.credit, at: Date.now()}));
      else localStorage.removeItem(curKey());
    } catch (x) {}
  }
  function restoreCur() {
    var c = null; try { c = JSON.parse(localStorage.getItem(curKey()) || 'null'); } catch (x) {}
    if (!c || !c.lines || !c.lines.length) return false;
    P.lines = c.lines; P.billDisc = c.billDisc || ''; P.cust = c.cust || null; P.mill = c.mill || null; P.credit = c.credit || P.credit || null;
    P.state = 'scan'; P.sel = -1;
    return true;
  }
  function holdNow(auto) {               // the bill in hand goes on hold; the counter is left with a new, empty bill
    if (!inHand()) return null;
    var t = totals(), h = {id: Date.now(), counter: P.counter, at: new Date().toTimeString().slice(0, 5), lines: P.lines, billDisc: P.billDisc,
      cust: P.cust, mill: P.mill, total: t.total, n: P.lines.length, auto: !!auto};
    var a = heldAll(); a.push(h); heldSet(a);
    P.lines = []; P.sel = -1; P.billDisc = ''; P.state = 'scan'; P.cust = null; P.mill = null;
    try { localStorage.removeItem(curKey()); } catch (x) {}
    return h;
  }
  function recall(id) {                  // a held bill back on the counter (the bill in hand, if any, goes on hold in its place)
    var a = heldAll(), h = a.filter(function (x) { return x.id === id && x.counter === P.counter; })[0];
    if (!h) return false;
    if (inHand()) holdNow(false);
    heldSet(heldAll().filter(function (x) { return x.id !== id; }));
    if (P.state === 'done') { P.lastChange = null; }
    P.lines = h.lines || []; P.billDisc = h.billDisc || ''; P.cust = h.cust || null; P.mill = h.mill || null; P.state = 'scan'; P.sel = -1;
    return true;
  }
  function heldBar() {
    var hs = heldMine(); if (!hs.length || !P || P.mode !== 'sale') return '';
    return '<div class="p2-held"><b>On hold: ' + hs.length + ' bill:</b>' + hs.map(function (h, k) {
      return '<a class="p2-hchip" onclick="p2Recall(' + h.id + ')" title="Click to bring it back">' + esc(h.at) + ' &middot; ' + h.n + ' item &middot; Rs ' + fm(h.total) +
        (h.cust ? ' &middot; ' + esc(h.cust.name) : '') + '</a>';
    }).join('') + '<span class="muted" style="font-weight:400">Click = bring back &middot; Shift+F2 = hold / bring back</span></div>';
  }
  W.p2Recall = function (id) {
    if (!P || !$('p2q')) return;
    if (P.mode !== 'sale') { msg('Go back to the sale first (F4), then take the held bill.', false); return; }
    if (P.credit && inHand()) { msg('An exchange bill is open. Finish it first.', false); return; }
    if (recall(id)) { draw(); msg('The held bill is back. Keep scanning or take payment.', true); }
  };
  W.p2Hold = function () {
    if (!P || !$('p2q')) return;
    if (P.mode !== 'sale') { msg('Only a sale bill can be put on hold.', false); return; }
    if (inHand()) {
      if (P.credit) { msg('An exchange (return credit) bill cannot be held. Finish it first.', false); beep(); return; }
      var h = holdNow(false); draw();
      msg('Bill put on HOLD (' + h.n + ' item, Rs ' + fm(h.total) + '). Scan the next customer. To bring it back press Shift+F2 or click the held bill at the top.', true);
      return;
    }
    var hs = heldMine();
    if (!hs.length) { msg('No bill is on hold.', false); return; }
    W.p2Recall(hs[hs.length - 1].id);
  };
  setInterval(saveCur, 1000);
  W.addEventListener('pagehide', saveCur);
  if (typeof W.go === 'function' && !W.go._v15q) {
    var goOld = W.go;
    W.go = function () { try { saveCur(); } catch (x) {} return goOld.apply(this, arguments); };
    W.go._v15q = true;
  }

  /* ---------------- screen ---------------- */
  var OLD_POS = W.SCREENS.pos;   // the old counter screen stays as a fallback if the server part is not loaded
  W.SCREENS.pos = async function (arg) {
    var lk = 'pos_counter_' + ((W.ME && W.ME.username) || ''), mode = arg === 'return' ? 'return' : 'sale', ctr = arg === 'return' ? '' : (arg || '');
    if (!ctr) { try { ctr = localStorage.getItem(lk) || ''; } catch (x) {} }
    var info;
    try { info = await get('/api/pos2/info' + (ctr ? '?counter=' + encodeURIComponent(ctr) : '')); }
    catch (er) { if (typeof OLD_POS === 'function' && /not found/i.test(er && er.message || '')) { P = null; return OLD_POS(mode === 'return' ? undefined : arg); } throw er; }
    if (info.can_choose) { try { localStorage.setItem(lk, info.counter); } catch (x) {} }
    var keep = P && P.counter === info.counter ? {last: P.last, credit: P.credit} : {last: P ? P.last : null, credit: P ? P.credit : null};
    P = {info: info, counter: info.counter, mode: mode, lines: [], sel: -1, res: [], ri: 0, resQ: '', billDisc: '', last: keep.last, credit: keep.credit,
         state: 'scan', bill: null, rlines: [], busy: false, cashOpen: false, mill: null, cust: null, udOpen: false, ud: null, billsOpen: false};
    var back = mode === 'sale' && restoreCur();          // v15q: the bill that was in hand comes back
    draw();
    if (back) msg('The last bill is back (' + P.lines.length + ' item). Keep scanning or take the payment. * Enter = cancel.', true);
    if (mode === 'return' && W.__p2RetBill) { var nb = W.__p2RetBill; W.__p2RetBill = null; loadReturnBill(nb); }   // v13j: Return from My bills
  };

  function millName(id) { var m = (P.info.mills || []).filter(function (x) { return String(x.id) === String(id); })[0]; return m ? m.name : ''; }
  function fk(k, t, strong) {       // v14j: every key in the band is also a button (a tablet / phone has no F keys)
    return '<span class="p2-hint" style="cursor:pointer' + (strong ? ';border:1px solid #c2410c;border-radius:6px;padding:1px 6px' : '') + '" onclick="p2Key(\'' + k + '\')" title="' + k + ' or click here">' +
      '<span class="p2-k">' + k + '</span> ' + t + '</span>';
  }
  W.p2Key = function (k) { D.dispatchEvent(new KeyboardEvent('keydown', {key: k, bubbles: true, cancelable: true})); };
  function band() {
    var other = P.counter === 'retail' ? 'wholesale' : 'retail', ret = P.mode === 'return', mill = !ret && P.mill, cu = !ret && P.cust;
    return '<div class="p2-band p2-' + (ret ? 'return' : mill ? 'mill' : cu ? 'udhaar' : P.counter) + '"><span class="p2-badge">' +
      (ret ? 'SALE RETURN' : mill ? 'MILL PICKUP - ' + esc(P.info.name.toUpperCase()) : cu ? 'CREDIT - ' + esc(cu.name) : esc(P.info.name.toUpperCase())) + '</span>' +
      '<span>' + esc(P.info.user) + ' &middot; ' + esc(dmy(P.info.date)) + '</span>' +
      (P.info.can_choose ? fk('F2', esc(P.info.counters[other])) : '') +
      fk('F3', 'on credit') + fk('F4', ret ? 'back to sale' : 'sale return') +
      (ret ? '' : fk('F7', 'payment: cash / card / bank', true) + (mill || millOn() ? fk('Shift+F7', mill ? 'normal sale (from the shop)' : 'mill pickup (goods from the mill)', !!mill) : '')) +
      (ret ? '' : fk('Shift+F2', 'hold bill')) + fk('F6', 'counter cash') + fk('F8', 'reprint') +
      '<span class="p2-hint" style="cursor:pointer" onclick="p2Bills()"><span class="p2-k">F10</span> my bills</span>' +
      fk('F9', 'printing ' + (printOn() ? 'ON' : 'OFF')) + '</div>' +
      heldBar() + (ret ? '' : '<div class="p2-rule">To give cash to the owner during the day: F6 &gt; Cash taken out now (amount + who took it). Do NOT close the counter. Close only once, at the end of the day.</div>') +                 // v15p2: cash given in between is not a closing
      (mill ? '<div class="p2-millbar">Customer pays here and lifts the goods at the mill:<select id="p2mill" onchange="p2SetMill(this.value)">' +
        (P.info.mills || []).map(function (m) { return '<option value="' + m.id + '"' + (String(m.id) === String(P.mill) ? ' selected' : '') + '>' + esc(m.name) + '</option>'; }).join('') +
        '</select><span style="font-weight:400">The shop stock is not touched. Two slips print: one for the customer, one for the mill.</span></div>' : '') +
      (cu ? '<div class="p2-udbar"><b>Credit bill for ' + esc(cu.name) + (cu.phone ? ' (' + esc(cu.phone) + ')' : '') + '</b><span>Owes now Rs ' + fm(cu.owes) +
        (cu.limit ? ' &middot; limit Rs ' + fm(cu.limit) : '') + '</span><span>Cash now can be 0 or part of the bill.</span>' +
        '<a class="l" onclick="p2UdDrop()">Not on credit</a></div>' : '');
  }
  function redrawBand() {
    var b = D.querySelector('#p2box .p2-band'); if (!b) return;
    var mb = D.querySelector('#p2box .p2-millbar'); if (mb) mb.remove();
    var rb = D.querySelector('#p2box .p2-rule'); if (rb) rb.remove();
    var hb = D.querySelector('#p2box .p2-held'); if (hb) hb.remove();
    var ub = D.querySelector('#p2box .p2-udbar'); if (ub) ub.remove();
    b.outerHTML = band();
  }
  W.p2SetMill = function (v) { P.mill = v || null; setTimeout(focusMain, 0); };
  function draw() {
    var ret = P.mode === 'return'; P.payOpen = false;
    $('main').innerHTML = '<h2>POS - ' + esc(ret ? 'Sale return' : P.info.name) + '</h2><div id="p2box">' + band() +
      (P.credit && !ret ? '<div class="p2-credit">Return credit Rs ' + fm(P.credit.amount) + ' (' + esc(P.credit.number) + '): scan the goods the customer takes instead. ' +
        '<a class="l" onclick="p2GiveBack()">Give the cash back instead</a></div>' : '') +
      '<div class="card"><div class="row" style="align-items:flex-end">' +
      (ret ? '<label style="width:200px">Bill no. (optional)<input id="p2bill" class="p2-in" autocomplete="off" placeholder="e.g. 125" value="' + esc(P.bill ? P.bill.number : '') + '"></label>' : '') +
      '<label style="flex:1;min-width:260px">' + (ret ? 'Scan the item coming back' : nameOk() ? 'Scan barcode, or type item name and Enter' : 'Scan a barcode, or type the barcode number and press Enter') +
      '<input id="p2q" class="p2-in" autocomplete="off" spellcheck="false"></label></div><div id="p2res"></div><div id="p2st" class="msg k">' +
      (ret ? 'Type the bill number and Enter, or scan the items coming back.' : 'Scan an item.') + '</div></div>' +
      '<div id="p2ud"></div><div id="p2bills"></div>' +
      '<div class="p2-grid"><div class="card" style="margin:0;overflow-x:auto"><table class="p2-t" id="p2t"></table></div><div class="p2-sum" id="p2sum"></div></div>' +
      '<div id="p2cash"></div><div class="card p2-hint" style="margin-top:10px">' + help() + '</div>' + guide() + '</div>';
    $('p2q').onkeydown = scanKey;
    if ($('p2bill')) $('p2bill').onkeydown = billKey;
    $('p2box').addEventListener('click', function (e) { if (!e.target.closest('input,select,button,a,textarea')) setTimeout(focusMain, 0); });
    drawLines(); drawSum();
    if (P.cashOpen) cashPanel(); else if (P.udOpen) udPanel(); else if (P.billsOpen) billsPanel(); else focusMain();
  }
  function guide() {                // v14j: the counter's how-to, in Roman Urdu, on the screen itself (open / closed is kept on this computer)
    var open = true; try { open = localStorage.getItem('p2_guide') !== '0'; } catch (x) {}
    var li = function (t) { return '<li style="margin:3px 0">' + t + '</li>'; }, b = function (t) { return '<b>' + t + '</b>'; };
    var body = P.mode === 'return'
      ? li('If the customer has the bill, type the ' + b('Bill no.') + ' above and press Enter: that bill\'s items come in; write the qty coming back on each line.') +
        li('Without a bill, ' + b('scan the item\'s barcode') + ', then write the qty and press Enter.') +
        li('When everything is written, ' + b('press Enter on the empty box') + ': then Enter = money back, ' + b('E') + ' = other goods in exchange, Esc = back.') +
        li(b('F4') + ' = back to sale.')
      : li(b('Scan the item\'s barcode') + '. If the scanner cannot read it, ' + b('type the number and press Enter') + '.') +
        li('As soon as the item is on the bill, the ' + b('Qty') + ' box opens: write the qty and press Enter. For a single piece just press Enter.') +
        (nameOk() ? li('You (owner / manager) can also search for an item by typing its name.')
          : li('Items cannot be found by name. If an item has no barcode, call the manager.')) +
        li('Before typing the number of an item with a short number (like 5, 21), be sure to press ' + b('Enter') + ' on the last item\'s qty.') +
        li('Wrong item: choose the line and press ' + b('Del') + ', or type ' + b('-') + ' and press Enter (removes the last line). ' + b('*') + ' Enter = cancel the whole bill.') +
        li('When the bill is complete, ' + b('press Enter on the empty box') + ', write the money the customer gave and press Enter: the bill is saved and printed, and the change shows on the screen.') +
        li(b('F7') + ' payment screen: the bill amount is shown. Write the cash; for card or bank / mobile wallet, write that amount and choose the account (half cash, half card works too). ' +
          'The change is worked out by itself. Enter = save and print the bill.') +
        li('Each line shows the ' + b('Purchase') + ' price. You can write the sale price yourself, but not below purchase. An item with no rate must have its rate written.') +
        (millOn() ? li(b('Shift+F7') + ' mill pickup: the customer pays here at the counter and picks up the goods from the mill. Press Shift+F7 (or click "mill pickup" above), choose the mill, ' +
          'then scan the goods and make the bill. Press Shift+F7 again to go back to a normal sale.') : '') +
        li(b('Bill hold') + ': if you open something else while making a bill (another screen, F4 return, F2 counter), the bill stays on HOLD by itself and comes back when you return. ' +
          b('Shift+F2') + ' = hold the bill and serve the next customer; ' + b('Shift+F2') + ' again (or click the held bill above) = back.') +
        li(b('Giving cash during the day') + ' (to the owner): ' + b('F6') + ' > Cash taken out now, write the amount and the name. The counter is not closed. ' + b('Close counter only at night') + ', the last closing of the day.') +
        li(b('F3') + ' credit, ' + b('F4') + ' sale return, ' + b('F6') + ' counter cash, ' + b('F8') + ' print the bill again, ' + b('F10') + ' my bills. All of these also open by clicking the bar at the top.');
    return '<details class="card p2-guide"' + (open ? ' open' : '') + ' style="margin-top:10px" ontoggle="try{localStorage.setItem(\'p2_guide\',this.open?\'1\':\'0\')}catch(x){}">' +
      '<summary style="cursor:pointer;font-weight:bold">How to use the register</summary><ol style="margin:8px 0 0 18px;padding:0">' + body + '</ol></details>';
  }
  function help() {
    var k = function (a, b) { return '<span style="margin-right:14px;white-space:nowrap"><span class="p2-k">' + a + '</span> ' + b + '</span>'; };
    if (P.mode === 'return') return k('Bill no. + Enter', 'loads the bill') + k('Scan', 'adds the item, then type the quantity') + k('Enter', 'on an empty box: refund') +
      k('E', 'at the refund: exchange for other goods') + k('Del', 'removes the chosen line') + k('Esc', 'one step back');
    return k('Scan', 'adds the item, then type the quantity and Enter') + k('Tab', 'from Qty goes to Disc % and Flat disc') + (nameOk() ? k('Name + Enter', 'search list, &uarr; &darr; Enter') : k('Barcode no. + Enter', 'when the scanner does not read it')) +
      k('F3', 'on account: bill on a customer\'s credit, receive his cash, who owes') + k('F7', 'payment: cash + card + bank, change, save and print') + (millOn() ? k('Shift+F7', 'mill pickup: paid here, goods lifted at the mill') : '') +
      k('&uarr; &darr;', 'choose a line') + k('Del', 'removes the chosen line') + k('-', 'Enter: removes the last line') + k('*', 'Enter: cancels the bill') +
      k('Enter', 'on an empty box: cash received; type the amount, Enter = bill saved and printed') + k('F10', 'my bills: view, reprint or return a bill');
  }
  function focusMain() {
    if (P.cashOpen || P.udOpen || P.billsOpen || P.payOpen) return;
    var f = P.state === 'cash' ? $('p2cashin') : $('p2q');
    if (f && D.activeElement !== f) f.focus();
  }

  /* ---------------- sale lines ---------------- */
  function drawLines() {
    var t = $('p2t'); if (!t) return;
    if (P.mode === 'return') return drawReturnLines();
    var can = P.info.can_discount;
    t.innerHTML = '<tr><th>Sr</th><th>Barcode</th><th>Item name</th><th class="r">Qty</th><th class="r" title="Purchase price: sale price cannot be below it">Purchase</th><th class="r">Sale price</th><th class="r">Disc %</th><th class="r">Flat disc</th><th class="r">Total</th><th></th></tr>' +
      (P.lines.length ? P.lines.map(function (l, i) {
        var c = calc(l);
        return '<tr class="' + (i === P.sel ? 'sel' : '') + '"><td>' + (i + 1) + '</td><td>' + esc(l.bc) + '</td><td class="nm">' + esc(l.item) +
          (l.qty > l.stock ? ' <span class="pill bad">stock ' + fm(l.stock) + '</span>' : '') + pkNote(l) + '</td>' +
          '<td style="width:90px"><input id="p2qty' + i + '" data-i="' + i + '" class="p2qq" value="' + shownQ(l) + '" inputmode="decimal" autocomplete="off"' + (l.pk ? ' title="packets"' : '') + '></td>' +
          '<td class="r muted" style="width:82px">' + (l.floor ? f2(l.floor) : '-') + '</td>' +
          '<td style="width:96px"><input id="p2pp' + i + '" data-i="' + i + '" class="p2pp" value="' + (l.price > 0 ? r2(l.price) : '') + '" inputmode="decimal" autocomplete="off"' +
          (l.need ? ' placeholder="type the rate"' : '') +
          ' title="Counter rate ' + f2(l.list != null ? l.list : l.price) + (l.floor ? ', lowest ' + f2(l.floor) + ' (purchase price)' : '') + (l.pk ? ' - rate of 1 ' + pkU(l) : '') + '"' +
          (l.need && !(l.price > 0) ? ' style="font-weight:700;background:#fef3c7;border:2px solid #d97706"' :
           l.list != null && l.price !== l.list && !l.need ? ' style="font-weight:700;background:' + (l.price > l.list ? '#e6f4ea' : '#fdecea') + '"' : '') + '></td>' +
          '<td style="width:74px"><input id="p2dp' + i + '" data-i="' + i + '" class="p2dd" value="' + (l.dp || '') + '" inputmode="decimal" autocomplete="off"' + (can ? '' : ' disabled title="No discount at this counter"') + '></td>' +
          '<td style="width:90px"><input id="p2fl' + i + '" data-i="' + i + '" class="p2ff" value="' + (l.flat || '') + '" inputmode="decimal" autocomplete="off"' + (can ? '' : ' disabled title="No discount at this counter"') + '></td>' +
          '<td class="r"><b id="p2tot' + i + '">' + f2(c.net) + '</b>' + (c.disc ? '<br><small class="muted">-' + f2(c.disc) + '</small>' : '') + '</td>' +
          '<td><a class="l" title="Remove" onclick="p2Del(' + i + ')">&times;</a></td></tr>';
      }).join('') : '<tr><td colspan="10" class="muted">No items yet.</td></tr>');
    t.querySelectorAll('input.p2qq').forEach(function (e) { e.onkeydown = qtyKey; e.oninput = cellIn; e.onfocus = function () { var l = line(+this.dataset.i); this.dataset.prev = l ? shownQ(l) : 1; this.select(); }; });
    t.querySelectorAll('input.p2dd,input.p2ff').forEach(function (e) { e.onkeydown = discKey; e.oninput = cellIn; e.onfocus = function () { this.select(); }; });
    t.querySelectorAll('input.p2pp').forEach(function (e) { e.onkeydown = priceKey; e.onfocus = function () { this.dataset.prev = this.value; this.select(); }; e.onblur = function () { priceSet(this, false); }; });
  }
  function cellIn(e) {
    var i = +this.dataset.i, l = line(i); if (!l) return;
    if (this.classList.contains('p2qq')) { var q = n0(this.value); if (q > 0 && q < 100000) setQ(l, q); if (l === P.waitL) P.waitL = null; }
    else if (this.classList.contains('p2dd')) l.dp = Math.min(Math.max(n0(this.value), 0), 100);
    else l.flat = Math.max(n0(this.value), 0);
    var c = calc(l), tt = $('p2tot' + i); if (tt) tt.textContent = f2(c.net);
    drawSum();
  }
  function qtyKey(e) {
    var i = +this.dataset.i, l = line(i);
    if (e.key === 'Escape') { e.preventDefault(); if (+this.dataset.prev) setQ(l, +this.dataset.prev); this.value = shownQ(l); drawSum(); P.sel = -1; $('p2q').focus(); return; }
    if (e.key !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    var v = this.value.trim();
    if (looksLikeCode(v) || n0(v) >= 100000) {        // the next barcode was scanned into the Qty box: keep the quantity, take it as a scan
      setQ(l, +this.dataset.prev || 1); this.value = shownQ(l); drawSum(); doScan(v); return;
    }
    var q = n0(v);
    if (!(q > 0)) { msg('Quantity must be above zero', false); beep(); this.select(); return; }
    setQ(l, q); P.sel = -1; if (l === P.waitL) P.waitL = null; drawLines(); drawSum();
    msg((l.pk ? pkTxt(l, q) : fm(l.qty)) + ' x ' + l.item + ' = Rs ' + f2(calc(l).net) + (l.qty > l.stock ? '  WARNING: only ' + fm(l.stock) + ' in stock' : ''), l.qty <= l.stock);
    $('p2q').focus();
  }
  /* v15j: the counter may raise or lower the rate of a line; it cannot go below the purchase price (the server checks it again) */
  function priceSet(el, loud) {
    var l = line(+el.dataset.i); if (!l) return true;
    var p = r2(n0(el.value));
    if (!(p > 0)) { if (loud) { msg(l.need ? l.item + ': write the sale price (purchase Rs ' + f2(l.floor) + ' ), then Enter.' : 'Rate must be above zero', false); beep(); } el.value = l.price > 0 ? r2(l.price) : ''; return false; }
    if (l.floor && p < l.floor) { if (loud) { msg(l.item + ': rate cannot go below Rs ' + f2(l.floor) + ' (purchase price).', false); beep(); } el.value = l.price > 0 ? r2(l.price) : ''; return false; }
    var lst = l.list != null ? l.list : l.price;
    if (!l.floor && p < lst) { if (loud) { msg(l.item + ': purchase price not known, so the rate cannot go below Rs ' + f2(lst) + '.', false); beep(); } el.value = r2(l.price); return false; }
    l.price = p; var c = calc(l), tt = $('p2tot' + el.dataset.i); if (tt) tt.textContent = f2(c.net); drawSum();
    return true;
  }
  function priceKey(e) {
    var l = line(+this.dataset.i);
    if (e.key === 'Escape') { e.preventDefault(); if (l && l.list != null) { l.price = l.list; } drawLines(); drawSum(); P.sel = -1; $('p2q').focus(); return; }
    if (e.key !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    if (!priceSet(this, true)) { this.select(); return; }
    if (l) msg(l.item + ' rate Rs ' + f2(l.price) + (l.list > 0 && l.price !== l.list ? ' (counter rate ' + f2(l.list) + ')' : '') + ' = Rs ' + f2(calc(l).net) + (l === P.waitL ? ' - now type the qty and press Enter' : ''), true);
    P.sel = -1; drawLines(); drawSum();
    if (l && l === P.waitL) { var qi = $('p2qty' + P.lines.indexOf(l)); if (qi) { qi.focus(); qi.select(); return; } }
    $('p2q').focus();
  }
  function discKey(e) {
    var i = +this.dataset.i;
    if (e.key === 'Escape') { e.preventDefault(); $('p2q').focus(); return; }
    if (e.key !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    if (this.classList.contains('p2dd')) { var f = $('p2fl' + i); if (f) { f.focus(); return; } }
    drawLines(); drawSum(); $('p2q').focus();
  }
  function addLine(it) {
    if (it.error) { msg(it.error, false); beep(); return; }
    if (typeof W.KV_AGE === 'function' && W.KV_AGE(it, function () { addLine(it); })) return;      // age-restricted item: ID check first (cstore.js)
    var pk = +it.pack_kg || 0;
    P.lines.push({id: it.item_id, bc: it.barcode || '', item: it.item, unit: it.unit, price: +it.price, qty: pk || 1, dp: '', flat: '', stock: +it.in_stock,
      pk: pk, pl: it.pack_label || '', pq: !!it.pack_qty, pu: it.pack_unit || '', list: +it.price, floor: +it.floor || 0, need: !!it.needs_rate});       // v15j: list = counter rate, floor = lowest rate (purchase price)
    var i = P.lines.length - 1; P.sel = -1; P.waitL = P.lines[i];      // v14h: this line waits for its qty
    drawLines(); drawSum();
    if (it.needs_rate) {        // v15n: no counter rate (or it is below the purchase price): the counter types the sale price first
      msg(it.item + ': this item has no counter rate. Write the sale price (not below the purchase of Rs ' + f2(it.floor) + ' ) and Enter, then the qty.', true);
      var rp = $('p2pp' + i); if (rp) { rp.focus(); rp.select(); } return;
    }
    if (pk && it.pack_qty) msg(it.item + ': this barcode is ' + it.pack_label + ' (1 scan = ' + pk + ' ' + (it.pack_unit || 'PCS') + ') x Rs ' + f2(it.price) + ' = Rs ' + f2(r2(pk * it.price)) +
      '. Enter = ' + pk + ' ' + (it.pack_unit || 'PCS') + '; for more cartons write how many and press Enter.', true);       // v15r
    else if (pk) msg(it.item + ' ' + it.pack_label + ' packet = ' + pk + ' KG x Rs ' + f2(it.price) + '/KG = Rs ' + f2(r2(pk * it.price)) + ' - type how many packets and press Enter', true);
    else msg(it.item + ' Rs ' + f2(it.price) + ' - type the quantity and press Enter', true);
    var q = $('p2qty' + i); if (q) { q.focus(); q.select(); }
  }
  function search(q) {
    return get('/api/counter/search?counter=' + P.counter + '&q=' + encodeURIComponent(q)).then(function (rows) {
      if (!rows.length) { msg('Nothing found for "' + q + '"', false); beep(); return; }
      if (rows.length === 1) { addLine(rows[0]); return; }
      P.res = rows; P.ri = 0; P.resQ = q; $('p2q').value = q; drawRes();
      msg(rows.length + ' items found. Arrow keys and Enter to add one, Esc closes the list.', true);
    });
  }
  function drawRes() {
    var el = $('p2res'); if (!el) return;
    el.innerHTML = P.res.length ? '<div class="p2-res"><table>' + P.res.map(function (r, i) {
      return '<tr class="' + (i === P.ri ? 'on' : '') + '"><td>' + esc(r.item) + ' <span class="muted">(' + esc(r.unit) + ')</span></td><td class="muted">' + esc(r.barcode) + '</td>' +
        '<td class="r">' + (r.error ? '<span class="pill bad">cannot sell</span>' : r.needs_rate ? '<span class="pill">type the rate</span>' : '<b>Rs ' + fm(r.price) + '</b>') + '</td><td class="r muted">stock ' + fm(r.in_stock) + '</td></tr>'; }).join('') + '</table></div>' : '';
  }
  function closeRes() { P.res = []; P.ri = 0; P.resQ = ''; drawRes(); }
  function doScan(v) {
    if (/^\d+$/.test(v)) {        // v15j: the scanner read the same barcode twice: the same code again within 3 seconds is taken once
      var now = Date.now(), ls = P.lastScan;
      if (ls && ls.code === v && now - ls.t < 3000) {
        msg('Same barcode again within 3 seconds: taken once. For more, type the quantity, or scan again after 3 seconds.', false);
        return;
      }
      P.lastScan = {code: v, t: now};
    }
    if (P.state === 'done') newBill(true);
    if (/^\d+$/.test(v) || !nameOk()) {
      return get('/api/counter/lookup?counter=' + P.counter + '&packs=1&barcode=' + encodeURIComponent(v)).then(addLine, function (er) {
        if (/not in the item list/.test(er.message)) {
          if (nameOk()) return search(v).catch(function (e2) { msg(e2.message, false); beep(); });
          msg(noName(v), false); beep(); return;
        }
        msg(er.message, false); beep();
      });
    }
    return search(v).catch(function (er) { msg(er.message, false); beep(); });
  }
  function scanKey(e) {
    if (P.mode === 'return') return retScanKey.call(this, e);
    var k = e.key, inp = $('p2q'), v = inp.value.trim();
    if (k === 'ArrowDown' || k === 'ArrowUp') {
      e.preventDefault(); var d = k === 'ArrowDown' ? 1 : -1;
      if (P.res.length) { P.ri = (P.ri + d + P.res.length) % P.res.length; drawRes(); return; }
      if (!P.lines.length || v) return;
      P.sel = P.sel < 0 ? (d > 0 ? 0 : P.lines.length - 1) : Math.max(0, Math.min(P.lines.length - 1, P.sel + d)); drawLines(); return;
    }
    if (k === 'Escape') { e.preventDefault(); if (P.res.length) { closeRes(); inp.value = ''; return; } inp.value = ''; if (P.sel >= 0) { P.sel = -1; drawLines(); } return; }
    if (k === 'Delete' && !v && P.sel >= 0) { e.preventDefault(); W.p2Del(P.sel); return; }
    if (k === 'Enter' && !v && P.sel >= 0) { e.preventDefault(); var q = $('p2qty' + P.sel); if (q) q.focus(); return; }
    if (k !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    if (P.busy) return;
    inp.value = '';
    if (P.res.length) {
      if (!v || v === P.resQ) { var pick = P.res[P.ri]; closeRes(); if (P.state === 'done') newBill(true); if (pick) addLine(pick); return; }
      closeRes();
    }
    if (!v) {
      if (P.state === 'done') { newBill(); return; }
      if (!P.lines.length) { if (P.credit) { msg('Scan the goods for the exchange, or use "Give the cash back instead".', false); } else msg('Scan an item first.', false); return; }
      toCash(); return;
    }
    if (v === '-') { if (P.lines.length) { var g = P.lines.pop(); msg('Removed ' + g.item, true); drawLines(); drawSum(); } return; }
    if (v === '*') { if (!P.lines.length || W.confirm('Cancel this bill?')) { newBill(true); msg('Bill cancelled.', true); } return; }
    var m = v.match(/^=\s*(\d+(?:\.\d+)?)$/);
    if (m) { var l = P.sel >= 0 ? line(P.sel) : P.lines[P.lines.length - 1]; if (l) { setQ(l, +m[1]); drawLines(); drawSum(); } return; }
    if (P.state === 'scan' && P.waitL && P.lines.indexOf(P.waitL) >= 0 && /^\d{1,5}(\.\d+)?$/.test(v) && n0(v) > 0) {
      // v14h: the qty typed in the scan box while the item just scanned waits for its qty: it is that qty, not a short barcode
      var wl = P.waitL; setQ(wl, v); P.waitL = null; P.sel = -1; drawLines(); drawSum();
      msg((wl.pk ? pkTxt(wl, n0(v)) : fm(wl.qty)) + ' x ' + wl.item + ' = Rs ' + f2(calc(wl).net) + (wl.qty > wl.stock ? '  WARNING: only ' + fm(wl.stock) + ' in stock' : ''), wl.qty <= wl.stock);
      $('p2q').focus(); return;
    }
    doScan(v);
  }
  W.p2Api = {state: function () { return P; }, redraw: function () { if (P && P.mode !== 'return') { drawLines(); drawSum(); } } };   // v12m: the tins / gallons panel
  W.p2Del = function (i) { var g = P.lines.splice(i, 1)[0]; P.sel = -1; if (g) msg('Removed ' + g.item, true); drawLines(); drawSum(); $('p2q').focus(); };

  /* ---------------- totals and saving ---------------- */
  /* v11t: how the customer pays - Cash, Easypaisa, JazzCash, bank transfer, card (arrow up / down in the cash box, or choose with the mouse) */
  function pms() { return [{key: '0', label: 'Cash'}].concat((P.info && P.info.pay_methods) || []); }
  function pm() { var l = pms(); if (!(P.pay >= 0 && P.pay < l.length)) P.pay = 0; return l[P.pay]; }
  function payRow() {
    var l = pms(); if (l.length < 2) return '';
    return '<tr><td>Paid by <small class="muted">(arrow up / down)</small></td><td class="r"><select id="p2pm" onchange="p2Pay(this.selectedIndex)"' + (P.state === 'cash' ? '' : ' disabled') + '>' +
      l.map(function (m, i) { return '<option' + (i === P.pay ? ' selected' : '') + '>' + esc(m.label) + '</option>'; }).join('') + '</select></td></tr>';
  }
  function payMsg() {
    var t = totals(), m = pm(); if (m.key === '0') return;
    msg('Paid by ' + m.label + ': Rs ' + fm(P.cust ? t.total : Math.max(t.due, 0)) + (P.cust ? '. Type the amount paid now and Enter.' : '. Type the reference (TID / last 4 digits of the card) if any, and Enter to save.') + ' Arrow up / down = other way to pay. Esc = back to items.', true);
  }
  W.p2Pay = function (i) { var l = pms(); P.pay = ((i % l.length) + l.length) % l.length; if (pm().key === '0') { toCash(); return; } drawSum(); var c = $('p2cashin'); if (c) { c.disabled = false; c.value = ''; c.focus(); } payMsg(); };
  function drawSum() {
    var el = $('p2sum'); if (!el) return;
    saveCur();                                       // v15q
    if (P.mode === 'return') return drawReturnSum();
    var t = totals(), can = P.info.can_discount;
    el.innerHTML = '<table><tr><td>Items / Qty</td><td class="r">' + t.items + ' / ' + fm(t.qty) + '</td></tr><tr><td>Gross</td><td class="r">' + f2(t.gross) + '</td></tr>' +
      '<tr><td>Item discount' + (t.promo ? ' <small>(promotions ' + f2(t.promo) + ')</small>' : '') + '</td><td class="r">' + (t.disc ? '- ' + f2(t.disc) : '0.00') + '</td></tr>' +
      '<tr><td>Bill discount (Rs or %)</td><td class="r"><input id="p2bd" value="' + esc(P.billDisc) + '" placeholder="0" autocomplete="off"' + (can ? '' : ' disabled') + '></td></tr>' +
      '<tr class="big"><td>Net bill</td><td class="r">' + fm(t.total) + '</td></tr>' +
      (t.credit ? '<tr><td>Less return credit</td><td class="r">- ' + f2(t.credit) + '</td></tr><tr class="big"><td>' + (t.due >= 0 ? 'Cash due' : 'Cash back') + '</td><td class="r">' + fm(Math.abs(t.due)) + '</td></tr>' : '') +
      payRow() +
      '<tr><td>' + (P.cust ? (pm().key === '0' ? 'Cash paid now (rest on credit)' : 'Paid now by ' + esc(pm().label) + ' (rest on credit)') : (pm().key === '0' ? 'Cash received' : 'Ref / TID / last 4 (optional)')) + '</td><td class="r"><input id="p2cashin" autocomplete="off"' + (pm().key === '0' || P.cust ? ' inputmode="decimal"' : '') + ' placeholder="' + (P.cust ? '0' : pm().key !== '0' ? 'Rs ' + fm(Math.max(t.due, 0)) + ' by ' + esc(pm().label) : t.due > 0 ? 'Type amount' : '0') + '"' + (P.state === 'cash' ? '' : ' disabled') + '></td></tr>' +
      '<tr><td>Change</td><td class="r chg" id="p2chg">' + (P.lastChange != null && P.state === 'done' ? fm(P.lastChange) : '-') + '</td></tr></table>' +
      '<div class="muted" style="margin-top:6px" id="p2today">' + todayLine() + '</div>';
    var bd = $('p2bd');
    if (bd) { bd.oninput = function () { P.billDisc = this.value; var x = totals(); drawSumNumbers(x); }; bd.onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); toCash(); } if (e.key === 'Escape') { e.preventDefault(); $('p2q').focus(); } }; }
    var ci = $('p2cashin');
    if (ci) ci.onkeydown = cashKey;
  }
  function drawSumNumbers() { var keepFocus = D.activeElement && D.activeElement.id; drawSum(); if (keepFocus && $(keepFocus)) { var e = $(keepFocus); e.focus(); var v = e.value; e.value = ''; e.value = v; } }
  function todayLine() {
    var c = P.info.cash || {};
    return 'Today: ' + (c.bills || 0) + ' bills, cash Rs ' + fm(c.sales) + (c.returns ? ', returns Rs ' + fm(c.returns) : '') +
      (c.udhaar_given ? ', credit given Rs ' + fm(c.udhaar_given) : '') + (c.received ? ', credit received Rs ' + fm(c.received) : '') +
      (c.taken_out ? ', taken out Rs ' + fm(c.taken_out) : '') + (c.paid_out ? ', paid out Rs ' + fm(c.paid_out) : '') +
      '. Cash in drawer should be Rs ' + fm(c.expected) + '.' + (c.non_cash && c.non_cash.length ? ' Not in the drawer: ' + c.non_cash.map(function (x) { return x.method + ' Rs ' + fm(x.amount); }).join(', ') + '.' : '');
  }
  function noRate() {          // v15n: a line whose sale price is not typed yet
    var l = P.lines.filter(function (x) { return !(x.price > 0); })[0]; if (!l) return false;
    msg(l.item + ': write the sale price (purchase Rs ' + f2(l.floor) + ' ), then payment.', false); beep();
    var e = $('p2pp' + P.lines.indexOf(l)); if (e) { e.focus(); e.select(); }
    return true;
  }
  function toCash() {
    if (!P.lines.length) return;
    if (noRate()) return;
    P.state = 'cash'; drawSum();
    var c = $('p2cashin'); c.disabled = false; c.value = ''; c.focus();
    var t = totals();
    if (P.cust) { msg('Credit bill for ' + P.cust.name + ': Rs ' + fm(t.total) + '. Type the cash he pays now and Enter (Enter on empty = all on credit). Esc = back to items.', true); return; }
    msg('Net bill Rs ' + fm(t.total) + (t.credit ? ', less return Rs ' + fm(t.credit) + (t.due >= 0 ? ' = due Rs ' + fm(t.due) : ' = give back Rs ' + fm(-t.due)) : '') +
      '. Type the cash the customer gave, then Enter: the bill is saved and printed. Esc = back to items.', true);
  }
  function cashKey(e) {
    if (e.key === 'Escape') { e.preventDefault(); P.state = 'scan'; drawSum(); $('p2q').focus(); msg('Back to items.', true); return; }
    if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && pms().length > 1) { e.preventDefault(); W.p2Pay(P.pay + (e.key === 'ArrowDown' ? 1 : -1)); return; }
    if (e.key !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    if (P.busy) return;
    var t = totals(), v = this.value.trim(), m = pm(), other = m.key !== '0' && !P.cust;
    var cash = other ? Math.max(t.due, 0) : (v === '' ? (P.cust ? 0 : Math.max(t.due, 0)) : n0(v)), ref = other ? v : '';
    if (m.key !== '0' && P.credit) { msg('An exchange is settled in cash only. Arrow up / down to Cash.', false); beep(); return; }
    if (!other && !P.cust && v === '' && t.due > 0) { msg('Type the cash the customer gave (bill Rs ' + fm(t.due) + '), then Enter.', false); beep(); return; }   // v13h: no amount is taken by itself
    if (!P.cust && t.due > 0 && cash < t.due) { msg('Cash is less than the amount due (Rs ' + fm(t.due) + ')', false); beep(); return; }
    P.busy = true; msg('Saving the bill...', true);
    send('/api/pos2/sale', {counter: P.counter, lines: P.lines.map(function (l) { var o = {item_id: l.id, qty: l.qty, disc_pct: n0(l.dp), disc_flat: n0(l.flat)}; if (l.list != null && l.price !== l.list) o.rate = l.price; return o; }),
      discount: t.bill, cash: cash, pay_method: m.key, pay_ref: ref, return_id: P.credit ? P.credit.id : null, mill_id: P.mill || null, party_id: P.cust ? P.cust.id : null}).then(function (r) {
      P.busy = false; P.state = 'done'; P.lastChange = r.change; P.last = {id: r.id, cash: m.key === '0' ? cash : null}; P.credit = null; P.pay = 0;
      if (P.mill || P.cust) { P.mill = null; P.cust = null; redrawBand(); }
      var cb = D.querySelector('.p2-credit'); if (cb) cb.remove();
      drawSum(); $('p2chg').textContent = fm(r.change);
      if (r.customer) {
        msg('Saved credit bill ' + r.number + ' Rs ' + fm(r.total) + ' for ' + r.customer + ': ' + (m.key !== '0' ? r.pay_method : 'cash') + ' Rs ' + fm(r.paid) + ', credit Rs ' + fm(r.udhaar) +
          (r.change > 0 ? ', give back Rs ' + fm(r.change) : '') + '. ' + r.customer + ' now owes Rs ' + fm(r.owes) + '. Scan for the next customer.' +
          (r.warnings && r.warnings.length ? ' NOTE: ' + r.warnings.join(' | ') : ''), true);
        if (printOn()) print(r.id, null);
        refreshCash(); $('p2q').focus(); return;
      }
      msg('Saved bill ' + r.number + ' Rs ' + fm(r.total) + (r.credit ? ' (return ' + r.return_number + ' Rs ' + fm(r.credit) + ' adjusted)' : '') +
        '. ' + (m.key !== '0' ? 'Paid by ' + r.pay_method : r.due >= 0 ? 'Change Rs ' + fm(r.change) : 'Give back Rs ' + fm(r.change)) + '.' + (r.mill ? ' MILL PICKUP from ' + r.mill + ': give the customer both slips.' : '') +
        ' Scan for the next customer.' + (r.warnings && r.warnings.length ? ' NOTE: ' + r.warnings.join(' | ') : ''), true);
      if (printOn()) print(r.id, m.key === '0' ? cash : null);
      refreshCash(); $('p2q').focus();
    }).catch(function (er) {
      P.busy = false; beep(); msg(er.message, false);
      if (/discount/i.test(er.message)) { P.state = 'scan'; drawSum(); }
    });
  }
  function newBill(keepMsg) {
    if (P.cust && P.state !== 'done') { P.cust = null; redrawBand(); }
    P.lines = []; P.sel = -1; P.billDisc = ''; P.state = 'scan'; P.lastChange = null; closeRes(); P.pay = 0;
    drawLines(); drawSum(); if (!keepMsg) msg('Scan an item.', true); $('p2q').focus();
  }
  function print(id, cash) {
    var f = $('p2f');
    if (!f) { f = D.createElement('iframe'); f.id = 'p2f'; f.style.cssText = 'position:fixed;width:0;height:0;border:0;right:0;bottom:0'; D.body.appendChild(f); }
    f.src = '/print/pos2/' + id + '?print=1' + (cash != null ? '&cash=' + encodeURIComponent(cash) : '');
    setTimeout(focusMain, 1500);
  }
  function refreshCash() { get('/api/pos2/cash').then(function (c) { P.info.cash = c; var e = $('p2today'); if (e) e.textContent = todayLine(); }).catch(function () {}); }
  W.p2GiveBack = function () {
    if (!P.credit) return;
    if (!W.confirm('Give Rs ' + fm(P.credit.amount) + ' cash back for ' + P.credit.number + ' instead of goods?')) return;
    msg('Cash back Rs ' + fm(P.credit.amount) + ' for ' + P.credit.number + '. The return is already saved.', true); P.credit = null; draw();
  };

  /* ---------------- v15n: payment window (F7): cash + card + bank / other, change, saved and printed ---------------- */
  (function () {
    var st = D.createElement('style');
    st.textContent =
      '.p7-ov{position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:9000;display:flex;align-items:flex-start;justify-content:center;padding:4vh 12px;overflow:auto}' +
      '.p7{background:#fff;border-radius:14px;box-shadow:0 20px 50px rgba(0,0,0,.35);width:100%;max-width:640px;padding:18px 20px;border-top:8px solid #1f3a5f}' +
      '.p7 h3{margin:0 0 10px;font-size:20px;color:#1f3a5f}.p7-tot{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:baseline;background:#f1f5f9;border-radius:10px;padding:10px 14px;margin-bottom:12px}' +
      '.p7-tot .big{font-size:34px;font-weight:800;color:#1f3a5f}.p7-tot small{color:#475569}' +
      '.p7 table{width:100%;border-collapse:collapse}.p7 td{padding:7px 4px;border-bottom:1px solid #e2e8f0;vertical-align:middle}.p7 td.l{font-weight:700;width:150px;font-size:15px}' +
      '.p7 input.amt{width:150px;font-size:22px;padding:8px;text-align:right;font-weight:700}.p7 input.ref{width:120px;padding:7px}.p7 select{padding:7px;max-width:230px}' +
      '.p7-res{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0 6px}.p7-res div{border-radius:10px;padding:8px 10px;background:#f8fafc;border:1px solid #e2e8f0}' +
      '.p7-res b{display:block;font-size:24px}.p7-res .due b{color:#b91c1c}.p7-res .chg b{color:#15803d;font-size:30px}.p7-res .ok b{color:#15803d}' +
      '.p7-btn{display:flex;gap:10px;margin-top:12px;flex-wrap:wrap}.p7-btn button{font-size:17px;padding:10px 18px}.p7 .muted{font-size:12.5px}' +
      '@media(max-width:560px){.p7 td.l{width:auto}.p7 input.amt{width:110px;font-size:18px}.p7-res{grid-template-columns:1fr 1fr}}';
    D.head.appendChild(st);
  })();
  function payMethods() {
    var all = (P.info && P.info.pay_methods) || [], card = all.filter(function (m) { return /card/i.test(m.label); }), other = all.filter(function (m) { return !/card/i.test(m.label); });
    return {card: card.length ? card : all, other: other.length ? other : all, any: all.length > 0};
  }
  function p7v(id) { var e = $(id); return e ? Math.max(n0(e.value), 0) : 0; }
  function p7calc() {
    var t = totals(), due = P.cust ? t.total : t.due, cash = p7v('p7cash'), card = p7v('p7card'), bank = p7v('p7bank'), non = r2(card + bank), paid = r2(cash + non);
    var o = {t: t, due: r2(due), cash: cash, card: card, bank: bank, non: non, paid: paid, left: 0, change: 0, udhaar: 0, err: ''};
    if (non > Math.max(o.due, 0) + 0.001) o.err = 'Card + bank (Rs ' + fm(non) + ') bill (Rs ' + fm(Math.max(o.due, 0)) + '). Change can only be given in cash.';
    if (P.cust) { var pd = Math.min(paid, o.due); o.udhaar = r2(Math.max(o.due - paid, 0)); o.change = r2(Math.max(paid - o.due, 0)); o.paidNow = r2(pd); }
    else if (o.due <= 0) { o.change = r2(-o.due + cash); }
    else { o.left = r2(Math.max(o.due - paid, 0)); o.change = o.left > 0 ? 0 : r2(paid - o.due); }
    return o;
  }
  function p7draw() {
    var o = p7calc(), el = $('p7res'); if (!el) return;
    el.innerHTML = (P.cust
      ? '<div class="ok"><small>Paid now</small><b>' + fm(o.paidNow) + '</b></div><div class="due"><small>On credit on this bill</small><b>' + fm(o.udhaar) + '</b></div>'
      : '<div class="ok"><small>Mile (paid)</small><b>' + fm(o.paid) + '</b></div><div class="' + (o.left > 0 ? 'due' : 'ok') + '"><small>Remaining</small><b>' + fm(o.left) + '</b></div>') +
      '<div class="chg"><small>' + (o.due < 0 && !P.cust ? 'To give back to the customer' : 'Change') + '</small><b>' + fm(o.change) + '</b></div>';
    var m = $('p7msg'); if (m) { m.textContent = o.err || ''; m.className = o.err ? 'msg e' : 'msg k'; m.style.display = o.err ? '' : 'none'; }
  }
  W.p2PayOpen = function () {
    if (!P || P.mode !== 'sale') { msg('Payment is for a sale. Press F4 to go back to sale.', false); return; }
    if (P.state === 'done' || !P.lines.length) { msg('Scan the goods first, then F7.', false); return; }
    if (noRate()) return;
    if (P.cashOpen) W.p2CashClose(); if (P.udOpen) W.p2UdClose();
    var t = totals(), pm2 = payMethods(), ex = !!P.credit, due = P.cust ? t.total : t.due;
    function opts(list, pick) { return list.map(function (m) { return '<option value="' + esc(m.key) + '"' + (m.key === pick ? ' selected' : '') + '>' + esc(m.label) + '</option>'; }).join(''); }
    var noNon = ex || !pm2.any;
    var box = D.createElement('div'); box.className = 'p7-ov'; box.id = 'p7';
    box.innerHTML = '<div class="p7" role="dialog" aria-label="Payment"><h3>Payment (F7)' + (P.cust ? ' &middot; credit: ' + esc(P.cust.name) : '') + (P.mill ? ' &middot; mill pickup' : '') + '</h3>' +
      '<div class="p7-tot"><span><small>' + (P.cust ? 'Bill' : t.credit ? 'Bill ' + fm(t.total) + ' &minus; return ' + fm(t.credit) + ' =' : 'Bill amount') + '</small></span>' +
      '<span class="big">Rs ' + fm(Math.abs(due)) + '</span>' + (due < 0 && !P.cust ? '<small>to give back to the customer</small>' : '') +
      '<small>' + t.items + ' items &middot; qty ' + fm(t.qty) + '</small></div>' +
      '<table><tr><td class="l">Cash received</td><td><input id="p7cash" class="amt" inputmode="decimal" autocomplete="off" placeholder="0"></td><td class="muted">the cash the customer gave</td></tr>' +
      (noNon ? '' :
        '<tr><td class="l">Card</td><td><input id="p7card" class="amt" inputmode="decimal" autocomplete="off" placeholder="0"></td>' +
        '<td><select id="p7cardm">' + opts(pm2.card) + '</select> <input id="p7cardr" class="ref" autocomplete="off" placeholder="last 4 / ref"></td></tr>' +
        '<tr><td class="l">Bank / other</td><td><input id="p7bank" class="amt" inputmode="decimal" autocomplete="off" placeholder="0"></td>' +
        '<td><select id="p7bankm">' + opts(pm2.other) + '</select> <input id="p7bankr" class="ref" autocomplete="off" placeholder="TID / ref"></td></tr>') +
      '</table>' + (ex ? '<div class="muted" style="margin-top:6px">A bill in exchange for a return is cash only.</div>' : !pm2.any ? '<div class="muted" style="margin-top:6px">Card / bank accounts are not set up yet (owner: Counter cash report &gt; Other ways to pay).</div>' : '') +
      '<div class="p7-res" id="p7res"></div><div id="p7msg" class="msg k"></div>' +
      '<div class="muted">Enter: next box (the rest fills in by itself); once fully paid, Enter = save and print the bill. Esc = back to the bill.</div>' +
      '<div class="p7-btn"><button type="button" id="p7ok">Confirm &amp; print (Enter)</button><button type="button" class="sec2" id="p7no">Back (Esc)</button></div></div>';
    ($('p2box') || D.body).appendChild(box);
    P.payOpen = true;
    ['p7cash', 'p7card', 'p7bank'].forEach(function (i) { var e = $(i); if (e) e.oninput = p7draw; });
    box.onkeydown = p7Key;
    $('p7ok').onclick = function () { p7Save(); };
    $('p7no').onclick = function () { W.p2PayClose(); };
    box.onclick = function (e) { if (e.target === box) W.p2PayClose(); };
    p7draw();
    var c = $('p7cash'); c.focus();
    msg('Payment: Rs ' + fm(Math.abs(due)) + '. Write the cash; for card / bank press Enter to go on. Esc = back.', true);
  };
  W.p2PayClose = function () { var b = $('p7'); if (b) b.remove(); if (P) { P.payOpen = false; setTimeout(focusMain, 0); } };
  function p7Key(e) {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); W.p2PayClose(); msg('Back to the bill.', true); return; }
    if (e.key !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    var id = D.activeElement && D.activeElement.id, o = p7calc();
    if (id === 'p7ok') { p7Save(); return; }
    if (id === 'p7no') { W.p2PayClose(); return; }
    var full = P.cust || o.due <= 0 || o.left <= 0;
    if (full && !o.err) { p7Save(); return; }
    if (o.err) { var m = $('p7msg'); if (m) { m.textContent = o.err; m.className = 'msg e'; m.style.display = ''; } beep(); return; }
    var next = id === 'p7cash' || id === 'p7cardm' || id === 'p7cardr' ? (id === 'p7cash' ? 'p7card' : 'p7bank') : id === 'p7card' ? 'p7bank' : null;
    if (id === 'p7bank' || id === 'p7bankm' || id === 'p7bankr' || !next || !$(next)) { p7Save(); return; }
    var nx = $(next);
    if (!(n0(nx.value) > 0)) nx.value = r2(n0(nx.value) + o.left);      // the rest of the bill comes in by itself
    p7draw(); nx.focus(); nx.select();
  }
  function p7Save() {
    if (P.busy) return;
    var o = p7calc(), m = $('p7msg');
    function bad(t) { if (m) { m.textContent = t; m.className = 'msg e'; m.style.display = ''; } beep(); }
    if (o.err) { bad(o.err); return; }
    if (!P.cust && o.due > 0 && o.paid < o.due) { bad('Rs ' + fm(o.left) + ' is still due. Write it in cash or card / bank.'); return; }
    var pays = [{method: '0', amount: o.cash}];
    if (o.card > 0) pays.push({method: $('p7cardm').value, amount: o.card, ref: ($('p7cardr').value || '').trim()});
    if (o.bank > 0) pays.push({method: $('p7bankm').value, amount: o.bank, ref: ($('p7bankr').value || '').trim()});
    var t = o.t;
    P.busy = true; if (m) { m.textContent = 'Saving the bill...'; m.className = 'msg k'; m.style.display = ''; }
    $('p7ok').disabled = true;
    send('/api/pos2/sale', {counter: P.counter, lines: P.lines.map(function (l) { var x = {item_id: l.id, qty: l.qty, disc_pct: n0(l.dp), disc_flat: n0(l.flat)}; if (l.list != null && l.price !== l.list) x.rate = l.price; return x; }),
      discount: t.bill, payments: pays, return_id: P.credit ? P.credit.id : null, mill_id: P.mill || null, party_id: P.cust ? P.cust.id : null}).then(function (r) {
      P.busy = false; W.p2PayClose();
      P.state = 'done'; P.lastChange = r.change; P.last = {id: r.id, cash: o.cash > 0 ? o.cash : null}; P.credit = null; P.pay = 0;
      if (P.mill || P.cust) { P.mill = null; P.cust = null; redrawBand(); }
      var cb = D.querySelector('.p2-credit'); if (cb) cb.remove();
      drawSum(); if ($('p2chg')) $('p2chg').textContent = fm(r.change);
      var parts = (r.payments || []).map(function (x) { return x.method + ' ' + fm(x.amount); }).join(' + ');
      msg('Saved bill ' + r.number + ' Rs ' + fm(r.total) + (parts ? ' (' + parts + ')' : '') + (r.customer ? ', credit Rs ' + fm(r.udhaar) + ', ' + r.customer + ' now owes Rs ' + fm(r.owes) : '') +
        (r.change > 0 ? '. CHANGE: Rs ' + fm(r.change) : '') + (r.mill ? '. MILL PICKUP from ' + r.mill + ': give the customer both slips' : '') + '. Scan for the next customer.' +
        (r.warnings && r.warnings.length ? ' NOTE: ' + r.warnings.join(' | ') : ''), true);
      if (printOn()) print(r.id, o.cash > 0 ? o.cash : null);
      refreshCash(); $('p2q').focus();
    }).catch(function (er) {
      P.busy = false; var b = $('p7ok'); if (b) b.disabled = false; bad(er.message);
    });
  }

  /* ---------------- sale return ---------------- */
  function drawReturnLines() {
    var t = $('p2t');
    t.innerHTML = '<tr><th>Sr</th><th>Barcode</th><th>Item name</th><th class="r">Sold</th><th class="r">Returned before</th><th class="r">Return qty</th><th class="r">Rate paid</th><th class="r">Refund</th><th></th></tr>' +
      (P.rlines.length ? P.rlines.map(function (l, i) {
        return '<tr class="' + (i === P.sel ? 'sel' : '') + '"><td>' + (i + 1) + '</td><td>' + esc(l.barcode) + '</td><td class="nm">' + esc(l.item) + pkNote(l) + '<br><small class="muted">' + esc(l.source || '') + '</small></td>' +
          '<td class="r">' + (l.sold != null ? fm(l.sold) : '-') + '</td><td class="r">' + (l.returned != null ? fm(l.returned) : '-') + '</td>' +
          '<td style="width:90px"><input id="p2rq' + i + '" data-i="' + i + '" class="p2rr" value="' + (l.qty ? shownQ(l) : '') + '" inputmode="decimal" autocomplete="off" placeholder="0"' + (l.pk ? ' title="packets"' : '') + '></td>' +
          '<td class="r">' + (nameOk() ? '<input id="p2rp' + i + '" data-i="' + i + '" class="p2rp" value="' + r2(l.paid_rate) + '" inputmode="decimal" autocomplete="off" title="Return rate (owner / manager can change it)" style="width:90px;text-align:right">' + (l.hand ? '<br><small class="muted">bill ' + f2(l.bill_rate) + '</small>' : '') : f2(l.paid_rate)) + (!l.hand && l.rate > l.paid_rate ? '<br><small class="muted">list ' + f2(l.rate) + '</small>' : '') + '</td>' +
          '<td class="r"><b id="p2rt' + i + '">' + f2(r2(n0(l.qty) * l.paid_rate)) + '</b></td><td><a class="l" onclick="p2RDel(' + i + ')">&times;</a></td></tr>';
      }).join('') : '<tr><td colspan="9" class="muted">Nothing coming back yet.</td></tr>');
    t.querySelectorAll('input.p2rp').forEach(function (e) {      // 06-11-2026: owner / admin / manager types the return rate by hand
      e.onfocus = function () { this.select(); };
      e.oninput = function () {
        var l = P.rlines[+this.dataset.i];
        if (l.bill_rate == null) l.bill_rate = l.paid_rate;
        l.paid_rate = Math.max(n0(this.value), 0);
        l.hand = r2(l.paid_rate) !== r2(l.bill_rate);
        $('p2rt' + this.dataset.i).textContent = f2(r2(n0(l.qty) * l.paid_rate));
        drawReturnSum();
      };
      e.onkeydown = function (ev) {
        if (ev.key !== 'Enter' && ev.key !== 'Escape') return;
        ev.preventDefault(); ev.stopPropagation();
        var nx = $('p2rq' + (+this.dataset.i + 1));
        if (ev.key === 'Enter' && nx) { nx.focus(); return; }
        $('p2q').focus();
      };
    });
    t.querySelectorAll('input.p2rr').forEach(function (e) {
      e.onfocus = function () { this.select(); };
      e.oninput = function () { var l = P.rlines[+this.dataset.i]; if (l === P.rwaitL) P.rwaitL = null; setQ(l, Math.max(n0(this.value), 0)); $('p2rt' + this.dataset.i).textContent = f2(r2(l.qty * l.paid_rate)); drawReturnSum(); };
      e.onkeydown = function (ev) {
        if (ev.key !== 'Enter' && ev.key !== 'Escape') return;
        ev.preventDefault(); ev.stopPropagation();
        var i = +this.dataset.i, l = P.rlines[i], v = this.value.trim();
        if (ev.key === 'Enter' && looksLikeCode(v)) { this.value = l.qty ? shownQ(l) : ''; retScan(v); return; }
        if (ev.key === 'Enter' && l.can_return != null && r3(n0(v) * (l.pk || 1)) > l.can_return) { msg('Only ' + fm(l.can_return) + ' of ' + l.item + ' can come back on this bill', false); beep(); this.select(); return; }
        var nx = $('p2rq' + (i + 1));
        if (ev.key === 'Enter' && nx && P.bill) { nx.focus(); return; }
        $('p2q').focus();
      };
    });
  }
  function rTotal() { return r2(P.rlines.reduce(function (s, l) { return s + r2(n0(l.qty) * l.paid_rate); }, 0)); }
  function drawReturnSum() {
    var el = $('p2sum'); if (!el) return;
    var n = P.rlines.filter(function (l) { return n0(l.qty) > 0; }).length;
    el.innerHTML = '<table>' + (P.bill ? '<tr><td>Bill</td><td class="r"><b>' + esc(P.bill.number) + '</b><br><small>' + esc(dmy(P.bill.date)) + ' Rs ' + fm(P.bill.total) + '</small></td></tr>' : '') +
      (P.bill && P.bill.customer ? '<tr><td>Credit of</td><td class="r"><b>' + esc(P.bill.customer) + '</b></td></tr>' : '') +
      '<tr><td>Items coming back</td><td class="r">' + n + '</td></tr><tr class="big"><td>' + (P.bill && P.bill.customer ? 'Off credit' : 'Refund') + '</td><td class="r">' + fm(rTotal()) + '</td></tr></table>' +
      (P.bill && P.bill.customer ? '<div class="row" style="margin-top:10px;gap:6px"><button type="button" onclick="p2RSave(\'udhaar\')">Take off his credit (Enter)</button></div>' :
      '<div class="row" style="margin-top:10px;gap:6px"><button type="button" onclick="p2RSave(\'cash\')">Cash back (Enter)</button><button type="button" class="sec2" onclick="p2RSave(\'exchange\')">Exchange: other goods (E)</button></div>') +
      '<div class="muted" style="margin-top:6px" id="p2today">' + todayLine() + '</div>';
  }
  function billKey(e) {
    if (e.key === 'Escape') { e.preventDefault(); this.value = ''; return; }
    if (e.key !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    var v = this.value.trim();
    if (!v) { P.bill = null; P.rlines = []; drawLines(); drawSum(); $('p2q').focus(); msg('No bill: scan the items; the rate is the last counter sale rate.', true); return; }
    get('/api/pos2/bill?number=' + encodeURIComponent(v)).then(function (b) {
      P.bill = b; this.value = b.number;
      P.rlines = b.lines.map(function (l) { return {item_id: l.item_id, item: l.item, barcode: l.barcode, sold: l.sold, returned: l.returned, can_return: l.can_return, rate: l.rate, paid_rate: l.paid_rate, qty: '', source: 'bill ' + b.number}; });
      drawLines(); drawSum();
      msg('Bill ' + b.number + ' loaded.' + (b.customer ? ' It is a credit bill of ' + b.customer + ': the return is taken off his credit (no cash back).' : '') +
        ' Type the quantity coming back on each line (or scan the items), then Enter on the scan box.', true);
      var f = $('p2rq0'); if (f) f.focus();
    }.bind(this)).catch(function (er) { msg(er.message, false); beep(); });
  }
  function retScan(v) {
    var ex = P.rlines.filter(function (l) { return l.barcode && l.barcode === v; })[0];
    if (ex) { ex.qty = r3(n0(ex.qty) + (ex.pk || 1)); drawLines(); drawSum(); var f0 = $('p2rq' + P.rlines.indexOf(ex)); if (f0) { f0.focus(); f0.select(); } return; }
    if (!/^\d+$/.test(v) && nameOk()) {             // v12j: a name was typed: find the item the same way the sale does (v14g: owner / manager only)
      return get('/api/counter/search?counter=' + P.counter + '&q=' + encodeURIComponent(v)).then(function (rows) {
        if (!rows.length) { msg('Nothing found for "' + v + '"', false); beep(); return; }
        if (rows.length === 1) { retAdd('item_id', rows[0].item_id); return; }
        P.res = rows; P.ri = 0; P.resQ = v; $('p2q').value = v; drawRes();
        msg(rows.length + ' items found. Arrow keys and Enter to choose the item coming back, Esc closes the list.', true);
      }).catch(function (er) { msg(er.message, false); beep(); });
    }
    retAdd('barcode', v);
  }
  function retAdd(by, v) {
    var u = '/api/pos2/item-return?counter=' + P.counter + '&packs=1&' + by + '=' + encodeURIComponent(v) + (P.bill ? '&bill_id=' + P.bill.id : '');
    get(u).then(function (it) {
      var pk = +it.pack_kg || 0;
      P.rlines.push({item_id: it.item_id, item: it.item, barcode: it.barcode, sold: it.sold, returned: it.returned, can_return: it.can_return, rate: it.rate, paid_rate: it.paid_rate, qty: pk || 1, source: it.source,
        pk: pk, pl: it.pack_label || '', pq: !!it.pack_qty, pu: it.pack_unit || ''});
      P.rwaitL = P.rlines[P.rlines.length - 1];                        // v14h: waits for the qty coming back
      drawLines(); drawSum();
      var f = $('p2rq' + (P.rlines.length - 1)); if (f) { f.focus(); f.select(); }
      if (pk && it.pack_qty) msg(it.item + ': this barcode is ' + it.pack_label + ' (1 scan = ' + pk + ' ' + (it.pack_unit || 'PCS') + '): refund Rs ' + f2(r2(pk * it.paid_rate)) +
        ' (Rs ' + f2(it.paid_rate) + ' each, ' + it.source + '). Enter = ' + pk + ' ' + (it.pack_unit || 'PCS') + ', or type how many cartons and press Enter.', true);       // v15r
      else if (pk) msg(it.item + ' ' + it.pack_label + ' packet = ' + pk + ' KG: refund Rs ' + f2(r2(pk * it.paid_rate)) + ' per packet (Rs ' + f2(it.paid_rate) + '/KG, ' + it.source + '). Type how many packets and Enter.', true);
      else msg(it.item + ': refund Rs ' + f2(it.paid_rate) + ' each (' + it.source + '). Type the quantity and Enter.', true);
    }).catch(function (er) { msg(by === 'barcode' && !nameOk() && /not in the item list/.test(er.message) ? noName(v) : er.message, false); beep(); });
  }
  function retScanKey(e) {
    var k = e.key, inp = $('p2q'), v = inp.value.trim();
    if (P.state === 'confirm') {
      e.preventDefault();
      var ub = P.bill && P.bill.customer;
      if (k === 'Enter') { W.p2RSave(ub ? 'udhaar' : 'cash'); } else if ((k === 'e' || k === 'E') && !ub) { W.p2RSave('exchange'); } else if (k === 'Escape') { P.state = 'scan'; msg('Back.', true); }
      return;
    }
    if (k === 'ArrowDown' || k === 'ArrowUp') {
      e.preventDefault(); var d = k === 'ArrowDown' ? 1 : -1;
      if (P.res.length) { P.ri = (P.ri + d + P.res.length) % P.res.length; drawRes(); return; }
      if (!P.rlines.length || v) return; P.sel = P.sel < 0 ? 0 : Math.max(0, Math.min(P.rlines.length - 1, P.sel + d)); drawLines(); return;
    }
    if (k === 'Delete' && !v && P.sel >= 0) { e.preventDefault(); W.p2RDel(P.sel); return; }
    if (k === 'Escape') { e.preventDefault(); if (P.res.length) closeRes(); inp.value = ''; return; }
    if (k !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    inp.value = '';
    if (P.res.length) {
      if (!v || v === P.resQ) { var pk = P.res[P.ri]; closeRes(); if (pk) retAdd('item_id', pk.item_id); return; }
      closeRes();
    }
    if (v && P.rwaitL && P.rlines.indexOf(P.rwaitL) >= 0 && /^\d{1,5}(\.\d+)?$/.test(v) && n0(v) > 0) {
      // v14h: the qty typed in the scan box while the item just scanned waits for it: that qty, not a short barcode
      var rl = P.rwaitL, rq = r3(n0(v) * (rl.pk || 1));
      if (rl.can_return != null && rq > rl.can_return) { msg('Only ' + fm(rl.can_return) + ' of ' + rl.item + ' can come back on this bill', false); beep(); return; }
      rl.qty = rq; P.rwaitL = null; drawLines(); drawSum();
      msg(fm(rq) + ' x ' + rl.item + ' coming back. Scan the next item, or Enter on the empty box for the refund.', true); return;
    }
    if (!v) {
      if (!rTotal()) { msg('Type the quantity coming back first.', false); return; }
      P.state = 'confirm';
      if (P.bill && P.bill.customer) { msg('Rs ' + fm(rTotal()) + ' comes off the credit of ' + P.bill.customer + ': Enter = save, Esc = back.', true); return; }
      msg('Refund Rs ' + fm(rTotal()) + ': Enter = give cash back, E = exchange for other goods, Esc = back.', true); return;
    }
    retScan(v);
  }
  W.p2RDel = function (i) { P.rlines.splice(i, 1); P.sel = -1; drawLines(); drawSum(); $('p2q').focus(); };
  W.p2RSave = function (mode) {
    if (P.busy) return;
    var lines = P.rlines.filter(function (l) { return n0(l.qty) > 0; }).map(function (l) { var o = {item_id: l.item_id, qty: n0(l.qty)}; if (l.hand && nameOk()) o.rate = r2(l.paid_rate); return o; });
    if (!lines.length) { msg('Type the quantity coming back first.', false); P.state = 'scan'; return; }
    P.busy = true; msg('Saving the return...', true);
    send('/api/pos2/return', {counter: P.counter, bill_id: P.bill ? P.bill.id : null, lines: lines, mode: mode}).then(function (r) {
      P.busy = false; P.last = {id: r.id};
      if (printOn()) print(r.id);
      refreshCash();
      if (r.mode === 'udhaar') {
        P.bill = null; P.rlines = []; P.state = 'scan'; draw();
        msg('Return ' + r.number + ' saved: Rs ' + fm(r.total) + ' taken off the credit of ' + r.customer + '. ' + r.customer + ' now owes Rs ' + fm(r.owes) +
          (r.advance > 0 ? ' (Rs ' + fm(r.advance) + ' extra stays in his account and goes against his next credit bill)' : '') + '. No cash back.', true);
      } else if (mode === 'exchange') {
        P.credit = {id: r.id, number: r.number, amount: r.total}; P.mode = 'sale'; P.lines = []; P.state = 'scan'; P.bill = null; P.rlines = [];
        draw(); msg('Return ' + r.number + ' saved: Rs ' + fm(r.total) + ' credit. Now scan the goods the customer takes.', true);
      } else {
        P.bill = null; P.rlines = []; P.state = 'scan'; draw();
        msg('Return ' + r.number + ' saved. Give Rs ' + fm(r.total) + ' cash back to the customer.', true);
      }
    }).catch(function (er) { P.busy = false; P.state = 'scan'; msg(er.message, false); beep(); });
  };

  /* ---------------- counter cash (F6) ---------------- */
  function payToOpts(list) {                                 // v13c: expenses, suppliers and vehicles the drawer cash can be paid to
    var g = {}, order = [];
    (list || []).forEach(function (o) { if (!g[o.g]) { g[o.g] = []; order.push(o.g); } g[o.g].push('<option value="' + esc(o.v) + '">' + esc(o.t) + '</option>'); });
    return order.map(function (k) { return '<optgroup label="' + esc(k) + '">' + g[k].join('') + '</optgroup>'; }).join('');
  }
  function cashPanel() {
    var el = $('p2cash'); if (!el) return;
    get('/api/pos2/cash').then(function (c) {
      P.info.cash = c;
      var dn = P.info.denoms || [5000, 1000, 500, 100, 50, 20, 10, 5, 2, 1];
      el.innerHTML = '<div class="p2-cash"><div class="row" style="justify-content:space-between;align-items:center"><h3 style="margin:0">Counter cash - ' + esc(c.user) + ' - ' + esc(dmy(c.date)) + '</h3>' +
        '<a class="l" onclick="p2CashClose()">Close this box (F6 / Esc)</a></div>' +
        '<div class="p2-rule" style="margin:8px 0 0;font-size:15px">GIVING CASH DURING THE DAY = write the amount and who took it in &quot;Cash taken out now&quot;. The counter is NOT closed.<br>&quot;Close counter&quot; only at night - the LAST closing of the day.</div>' +
        '<div class="row" style="align-items:flex-start;gap:24px;margin-top:8px"><table>' +
        '<tr><td>' + (c.opened ? 'Cash in: opening + added (from Cash in Hand)' : 'Opening cash (from Cash in Hand)') + '</td><td class="r">' + f2(c.opening) + '</td><td><input id="p2op" placeholder="' + (c.opened ? 'add more' : '0') + '" inputmode="decimal" style="width:90px"> <button type="button" class="sec2" onclick="p2CashSave(\'open\')">' + (c.opened ? 'Add' : 'Save') + '</button></td></tr>' +
        '<tr><td>Cash sales (' + c.bills + ' bills)</td><td class="r">' + f2(c.sales) + '</td><td></td></tr>' +
        (c.received_count ? '<tr><td>Credit received (' + c.received_count + ')</td><td class="r">' + f2(c.received) + '</td><td></td></tr>' : '') +
        '<tr><td>Returns paid back (' + c.returns_count + ')</td><td class="r">- ' + f2(c.returns) + '</td><td></td></tr>' +
        '<tr><td>Cash taken out (to Cash in Hand)</td><td class="r">- ' + f2(c.taken_out) + '</td><td></td></tr>' +
        (c.paid_out ? '<tr><td>Paid out of the drawer</td><td class="r">- ' + f2(c.paid_out) + '</td><td></td></tr>' : '') +
        (c.moved || c.short_over ? '<tr><td>Moved to Cash in Hand at closing</td><td class="r">- ' + f2(c.moved) + '</td><td></td></tr>' +
          (c.short_over ? '<tr><td>' + (c.short_over < 0 ? 'Short' : 'Over') + ' at closing</td><td class="r">' + (c.short_over < 0 ? '- ' : '+ ') + f2(Math.abs(c.short_over)) + '</td><td></td></tr>' : '') : '') +
        '<tr><td><b>Cash in drawer should be</b></td><td class="r"><b style="font-size:20px">' + f2(c.expected) + '</b></td><td></td></tr>' +
        (c.udhaar_bills ? '<tr><td class="muted">Credit given (' + c.udhaar_bills + ' bills, not cash)</td><td class="r muted">' + f2(c.udhaar_given) + '</td><td></td></tr>' : '') +
        (c.closed ? '<tr><td>Last closing: counted</td><td class="r">' + f2(c.counted) + '</td><td>' + (c.difference ? '<span class="pill bad">' + (c.difference < 0 ? 'short ' : 'over ') + f2(Math.abs(c.difference)) + '</span>' : 'matched') + '</td></tr>' : '') +
        '</table><p class="muted" style="max-width:340px;margin:6px 0 0">Counter sales are kept in <b>Cash at Counter</b> (account ' + esc(c.account || '') + '), not in Cash in Hand or the cash book. Cash taken out and the closing move it to Cash in Hand.</p><div><b>Cash taken out now</b><div class="row" style="margin-top:4px"><label>Amount<input id="p2pk" inputmode="decimal"></label><label>Taken by<input id="p2pkby" style="width:130px" placeholder="e.g. Seth Sunny"></label>' +
        '<label>Note<input id="p2pkn" style="width:130px"></label><button type="button" id="p2pks" onclick="p2CashSave(\'pickup\')">Save</button></div>' +
        (c.entries.filter(function (x) { return x.kind === 'pickup'; }).length ? '<table style="margin-top:6px">' + c.entries.filter(function (x) { return x.kind === 'pickup'; }).map(function (x) {
          return '<tr><td>' + esc(x.time) + '</td><td>' + esc(x.taken_by) + '</td><td class="r">' + f2(x.amount) + '</td><td class="muted">' + esc(x.note) + '</td></tr>'; }).join('') + '</table>' : '') +
        /* v13e: kharcha / supplier / gaari payments are made in the cash book (accounts), not at the counter - the box stays simple:
           cash in, cash taken out, close. Anything paid out earlier today still shows below so the drawer figure adds up. */
        (c.entries.filter(function (x) { return x.kind === 'paid'; }).length ? '<div style="margin-top:12px"><b>Paid out of the drawer (earlier today)</b><table style="margin-top:6px">' + c.entries.filter(function (x) { return x.kind === 'paid'; }).map(function (x) {
          return '<tr><td>' + esc(x.time) + '</td><td>' + esc(x.taken_by) + '</td><td class="r">' + f2(x.amount) + '</td><td class="muted">' + esc(x.note) + '</td></tr>'; }).join('') + '</table></div>' : '') + '</div>' +
        '<div><b>Close the counter</b> <b style="color:#b45309">(only at night, at the end of the day)</b><table style="margin-top:4px"><tr><td colspan="3"><label><b>Total cash counted</b> (write the total)<br><input id="p2tot" inputmode="decimal" placeholder="e.g. 45200" style="width:150px;font-size:18px"></label>' +
        '<div class="muted" style="font-size:11.5px;margin-top:2px">Or count the notes below - the total adds up by itself.</div></td></tr>' + dn.map(function (d) {
          return '<tr><td class="r">' + fm(d) + ' x</td><td><input class="p2dn" data-d="' + d + '" inputmode="numeric" placeholder="0"></td><td class="r" id="p2dv' + d + '"></td></tr>'; }).join('') +
        '<tr><td><b>Counted</b></td><td colspan="2" class="r"><b id="p2cnt">0</b></td></tr><tr><td>Difference</td><td colspan="2" class="r" id="p2dif">-</td></tr></table>' +
        '<button type="button" onclick="p2CashSave(\'close\')">Close counter and print</button></div></div><div id="p2cm"></div></div>';
      var upd = function () {
        var tot = 0; D.querySelectorAll('.p2dn').forEach(function (i) { var d = +i.dataset.d, n = Math.max(Math.floor(n0(i.value)), 0); tot += d * n; $('p2dv' + d).textContent = n ? fm(d * n) : ''; });
        var tt = $('p2tot'), typed = tt && tt.value.trim() !== '';
        if (typed) tot = n0(tt.value);                                   // v13c: the total typed straight in wins over the note count
        $('p2cnt').textContent = fm(tot); var df = r2(tot - c.expected);
        $('p2dif').innerHTML = df ? '<span class="pill bad">' + (df < 0 ? 'short ' : 'over ') + f2(Math.abs(df)) + '</span>' : 'matched';
      };
      D.querySelectorAll('.p2dn').forEach(function (i) { i.oninput = upd; i.onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); var all = [].slice.call(D.querySelectorAll('.p2dn')), k = all.indexOf(this); if (all[k + 1]) all[k + 1].focus(); } }; });
      if ($('p2tot')) { $('p2tot').oninput = upd; $('p2tot').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); W.p2CashSave('close'); } }; }
      var f = c.opened ? $('p2pk') : $('p2op'); if (f) f.focus();
      [['p2op', 'open'], ['p2pk', 'pickup']].forEach(function (x) { var e = $(x[0]); if (e) e.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); W.p2CashSave(x[1]); } }; });
    }).catch(function (er) { el.innerHTML = '<div class="msg e">' + esc(er.message) + '</div>'; });
  }
  W.p2CashClose = function () { P.cashOpen = false; var el = $('p2cash'); if (el) el.innerHTML = ''; focusMain(); };
  W.p2CashSave = function (kind) {
    var b = {kind: kind, counter: P.counter}, m = $('p2cm');
    if (kind === 'open') b.amount = n0($('p2op').value);
    if (kind === 'pickup') { b.amount = n0($('p2pk').value); b.taken_by = $('p2pkby').value; b.note = $('p2pkn').value; }
    if (kind === 'paid') {                                   // v13c: paid from the drawer
      var sel = $('p2pdto');
      b.amount = n0($('p2pd').value); b.acct = sel ? sel.value : ''; b.taken_by = sel && sel.selectedIndex > 0 ? sel.options[sel.selectedIndex].text : ''; b.note = $('p2pdn').value;
      if (!(b.amount > 0)) { if (m) m.innerHTML = '<div class="msg e">Type the cash paid out</div>'; $('p2pd').focus(); return; }
      if (!b.acct) { if (m) m.innerHTML = '<div class="msg e">Paid to whom? Choose the expense, supplier or vehicle</div>'; if (sel) sel.focus(); return; }
    }
    if (kind === 'close') {
      if (!W.confirm('Is this the LAST closing of the day?\n\nTo give cash to the owner during the day, do NOT close: write the amount and name in "Cash taken out now".\n\nOK = yes, the day is over, close the counter.')) return;   // v15p2
      var tt = $('p2tot'), typed = tt && tt.value.trim() !== '', cnt = 0;
      var exp = (P.info.cash && P.info.cash.expected) || 0;
      if (typed) {                                           // v13c: the total counted, typed straight in (no note count needed)
        cnt = n0(tt.value);
        if (cnt < 0) { if (m) m.innerHTML = '<div class="msg e">The counted cash cannot be below zero</div>'; return; }
        b.amount = cnt;
        var ds = 0, any = false; D.querySelectorAll('.p2dn').forEach(function (i) { var n = Math.max(Math.floor(n0(i.value)), 0); if (n) { any = true; ds += (+i.dataset.d) * n; } });
        if (any && r2(ds - cnt) && !W.confirm('The notes add up to Rs ' + fm(ds) + ' but you typed a total of Rs ' + fm(cnt) + '.\n\nClose with Rs ' + fm(cnt) + '?')) return;
        if (cnt === 0 && !W.confirm('Close with Rs 0 in the drawer?')) return;
      } else {
        b.denoms = {}; D.querySelectorAll('.p2dn').forEach(function (i) { var n = Math.max(Math.floor(n0(i.value)), 0); if (n) b.denoms[i.dataset.d] = n; });
        if (!Object.keys(b.denoms).length && !W.confirm('No cash counted. Type the total counted (or count the notes). Close with Rs 0 in the drawer?')) return;
        Object.keys(b.denoms).forEach(function (d) { cnt += (+d) * b.denoms[d]; });
      }
      var df = r2(cnt - exp);                                // v15m: a counter does not close short - the user brings the full cash first
      if (df < 0) {
        if (m) m.innerHTML = '<div class="msg e">Cash is SHORT Rs ' + fm(-df) + ': the drawer should have Rs ' + fm(exp) + ', counted Rs ' + fm(cnt) + '. The counter cannot be closed until the full cash is there.<br>' +
          'Check: cash given to someone (enter it as Cash taken out), a bill paid by bank / JazzCash saved as cash, a bill made by mistake (delete it in My bills, F10). Otherwise put the missing cash in, then close.</div>';
        beep(); return;
      }
      if (cnt > 0 && df >= 1000 && !W.confirm('Counted Rs ' + fm(cnt) + ' but the drawer should have Rs ' + fm(exp) + ': OVER Rs ' + fm(df) + '.\n\nCount the cash again. Close the counter anyway?')) return;
    }
    if (P.cashBusy) return;                                  // v13d: one click = one entry (a double click on Close moved the cash twice)
    P.cashBusy = true;
    var box = $('p2cash'), btns = box ? [].slice.call(box.querySelectorAll('button')) : [];
    btns.forEach(function (x) { x.disabled = true; });
    var free = function () { P.cashBusy = false; btns.forEach(function (x) { x.disabled = false; }); };
    if (m) m.innerHTML = '<div class="msg k">Saving...</div>';
    var go = function () { return send('/api/pos2/cash', b).then(function (r) {
      free(); P.info.cash = r; var td = $('p2today'); if (td) td.textContent = todayLine();
      if (kind === 'close' && r.saved_id) { var f = $('p2f'); if (!f) { f = D.createElement('iframe'); f.id = 'p2f'; f.style.cssText = 'position:fixed;width:0;height:0;border:0'; D.body.appendChild(f); } f.src = '/print/pos2-close/' + r.saved_id + '?print=1'; }
      cashPanel();
      setTimeout(function () { var mm = $('p2cm'); if (mm) mm.innerHTML = '<div class="msg k">' + (kind === 'open' ? 'Opening cash saved.' : kind === 'pickup' ? 'Saved: Rs ' + fm(b.amount) + ' taken out.' :
        kind === 'paid' ? 'Saved: Rs ' + fm(b.amount) + ' paid to ' + esc(b.taken_by) + '. Cash in drawer should now be Rs ' + fm(r.expected) + '.' :
        'Counter closed: Rs ' + fm(r.counted) + ' moved to Cash in Hand. Should be Rs ' + fm(r.close_expected) + (r.difference ? (r.difference < 0 ? ', SHORT Rs ' : ', over Rs ') + fm(Math.abs(r.difference)) : ', matched') + '.') +
        (r.warning ? '<br>' + esc(r.warning) : '') + '</div>'; }, 300);
    }); };
    go().catch(function (er) {
      var msgT = String(er.message || '');
      if (msgT.indexOf('CONFIRM:') === 0) {                   // v13d: more than the books say is in the drawer: ask once, then save
        if (W.confirm(msgT.slice(8) + '\n\nBy the system\'s account this much cash is not in the drawer. Save anyway? (The difference will show at closing.)')) { b.force = true; return go().catch(function (e2) { free(); if (m) m.innerHTML = '<div class="msg e">' + esc(e2.message) + '</div>'; }); }
        free(); if (m) m.innerHTML = ''; return;
      }
      free(); if (m) m.innerHTML = '<div class="msg e">' + esc(msgT) + '</div>';
    });
  };

  /* ---------------- credit (F3): customer, bill on credit, cash received, who owes ---------------- */
  function udPanel() {
    var el = $('p2ud'); if (!el) return;
    if (!P.ud) P.ud = {view: 'list', q: '', rows: [], ri: 0, card: null};
    var U = P.ud;
    if (U.view === 'new') {
      el.innerHTML = '<div class="p2-cash p2-ud"><div class="row" style="justify-content:space-between;align-items:center"><h3 style="margin:0">New credit customer</h3>' +
        '<a class="l" onclick="p2UdBack()">Back (Esc)</a></div><div class="row" style="margin-top:8px;align-items:flex-end">' +
        '<label>Name<input id="p2un" class="p2-in" style="width:260px" autocomplete="off" value="' + esc(U.newName || '') + '"></label>' +
        '<label>Mobile<input id="p2up" class="p2-in" style="width:180px" autocomplete="off" inputmode="tel" placeholder="0300-1234567" value="' + esc(U.newPhone || '') + '"></label>' +
        '<button type="button" onclick="p2UdAdd()">Save customer</button></div><p class="muted" style="margin:6px 0 0">Name and mobile number are needed so you know who owes the money. ' +
        'If the name is already in the list, add the area or shop to it.</p><div id="p2um"></div></div>';
      $('p2un').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); $('p2up').focus(); } };
      $('p2up').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); W.p2UdAdd(); } };
      ($('p2un').value ? $('p2up') : $('p2un')).focus();
      return;
    }
    if (U.view === 'card' && U.card) {
      var c = U.card, canBill = P.mode === 'sale' && P.info.can_credit, nextBill = P.state === 'done' || !P.lines.length,
        billTxt = nextBill ? 'Make the next bill on his credit' : 'Put this bill on his credit';
      el.innerHTML = '<div class="p2-cash p2-ud"><div class="row" style="justify-content:space-between;align-items:center"><h3 style="margin:0">' + esc(c.name) +
        (c.phone ? ' &middot; ' + esc(c.phone) : '') + '</h3><a class="l" onclick="p2UdBack()">Back to the list (Esc)</a></div>' +
        '<div class="row" style="gap:24px;align-items:baseline;margin:6px 0"><span>Owes now <span class="big">Rs ' + fm(c.owes) + '</span></span>' +
        (c.days ? '<span>oldest unpaid bill ' + c.days + ' days</span>' : '') + (c.limit ? '<span>limit Rs ' + fm(c.limit) + '</span>' : '') +
        (c.advance ? '<span>advance Rs ' + fm(c.advance) + '</span>' : '') + '</div>' +
        (c.bills.length ? '<table><tr><th>Bill</th><th>Date</th><th class="r">Bill amount</th><th class="r">Still to pay</th><th class="r">Days late</th><th class="r">Paid now</th></tr>' +
          c.bills.map(function (b, i) {
            return '<tr><td>' + esc(b.bill) + '</td><td>' + esc(dmy(b.date)) + '</td><td class="r">' + f2(b.amount) + '</td><td class="r">' + f2(b.open) + '</td>' +
              '<td class="r">' + (b.days_late ? b.days_late : '') + '</td><td class="r"><input class="p2ua" data-i="' + i + '" data-o="' + b.open + '" inputmode="decimal" autocomplete="off" placeholder="0"></td></tr>';
          }).join('') + '</table>' : '<p class="muted">No unpaid bill.</p>') +
        '<div class="row" style="margin-top:8px;align-items:flex-end;gap:12px">' +
        (c.bills.length ? '<label>Cash received<input id="p2ra" class="p2-in" style="width:150px" inputmode="decimal" autocomplete="off" placeholder="0"></label>' +
          '<button type="button" onclick="p2UdReceive()">Save cash received</button>' : '<input id="p2ra" type="hidden">') +
        (canBill ? '<button type="button" class="sec2" onclick="p2UdUse()">' + billTxt + '</button>' : '') + '</div>' +
        '<p class="muted" style="margin:6px 0 0">' + (c.bills.length ? 'Type the cash he pays and Enter: it goes against his oldest bills first (change the Paid now boxes to choose the bills). ' : '') +
        (canBill ? '<b>Enter on an empty box = ' + billTxt.toLowerCase() + '.</b>' : (P.mode === 'sale' ? 'You cannot give credit at this counter.' : '')) + '</p>' +
        (c.receipts && c.receipts.length ? '<p class="muted" style="margin:4px 0 0">Last paid: ' + c.receipts.map(function (r) { return esc(dmy(r.date) + ' Rs ' + fm(r.amount)); }).join(' &middot; ') + '</p>' : '') +
        '<div id="p2um"></div></div>';
      var ra = $('p2ra');
      var spread = function () {
        var left = n0(ra.value);
        D.querySelectorAll('.p2ua').forEach(function (x) { var v = Math.min(left, n0(x.dataset.o)); x.value = v > 0 ? r2(v) : ''; left = r2(left - Math.max(v, 0)); });
      };
      ra.oninput = spread;
      ra.onkeydown = function (e) {
        if (e.key !== 'Enter') return;
        e.preventDefault();
        if (this.value.trim() === '' || (this.type === 'hidden')) { if (canBill) W.p2UdUse(); else udMsg('Type the cash received.', false); return; }
        W.p2UdReceive();
      };
      D.querySelectorAll('.p2ua').forEach(function (x) {
        x.oninput = function () { var t = 0; D.querySelectorAll('.p2ua').forEach(function (y) { t += n0(y.value); }); ra.value = t ? r2(t) : ''; };
        x.onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); ra.focus(); } };
      });
      if (ra.type === 'hidden') { el.tabIndex = -1; el.focus(); el.onkeydown = function (e) { if (e.key === 'Enter' && canBill) { e.preventDefault(); W.p2UdUse(); } }; }
      else ra.focus();
      return;
    }
    el.innerHTML = '<div class="p2-cash p2-ud"><div class="row" style="justify-content:space-between;align-items:center"><h3 style="margin:0">Credit - who owes how much</h3>' +
      '<a class="l" onclick="p2UdClose()">Close (F3 / Esc)</a></div>' +
      '<label style="display:block;margin-top:8px">Find the customer (name or mobile)<input id="p2us" class="p2-in" autocomplete="off" spellcheck="false" value="' + esc(U.q) + '"></label>' +
      '<div id="p2ul" style="margin-top:6px"></div><div id="p2um"></div></div>';
    var inp = $('p2us'), tmr = null;
    inp.oninput = function () { var v = this.value; clearTimeout(tmr); tmr = setTimeout(function () { U.q = v; udLoad(); }, 250); };
    inp.onkeydown = function (e) {
      var n = U.rows.length + 1;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); U.ri = (U.ri + (e.key === 'ArrowDown' ? 1 : -1) + n) % n; udList(); return; }
      if (e.key === 'Enter') { e.preventDefault(); clearTimeout(tmr); if (U.q !== this.value) { U.q = this.value; udLoad().then(function () { udPick(U.ri); }); } else udPick(U.ri); }
    };
    inp.focus(); inp.select();
    udLoad();
  }
  function udMsg(t, ok) { var m = $('p2um'); if (m) m.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>'; }
  function udLoad() {
    var U = P.ud, q = U.q;
    return get('/api/pos2/customers?q=' + encodeURIComponent(q)).then(function (rows) { if (P.ud !== U || U.q !== q) return; U.rows = rows; U.ri = 0; udList(); })
      .catch(function (er) { udMsg(er.message, false); });
  }
  function udList() {
    var U = P.ud, el = $('p2ul'); if (!el) return;
    el.innerHTML = '<table><tr><th>Customer</th><th>Mobile</th><th class="r">Owes</th><th class="r">Oldest unpaid</th></tr>' +
      U.rows.map(function (r, i) {
        return '<tr class="' + (i === U.ri ? 'on' : '') + '" style="cursor:pointer" onclick="p2UdPick(' + i + ')"><td><b>' + esc(r.name) + '</b></td><td>' + esc(r.phone) + '</td>' +
          '<td class="r">' + (r.owes ? '<b>Rs ' + fm(r.owes) + '</b>' : '<span class="muted">0</span>') + '</td><td class="r">' + (r.oldest ? esc(dmy(r.oldest)) + ' (' + r.days + ' days)' : '') + '</td></tr>';
      }).join('') +
      '<tr class="' + (U.ri === U.rows.length ? 'on' : '') + '" style="cursor:pointer" onclick="p2UdPick(' + U.rows.length + ')"><td colspan="4"><b>+ New customer</b>' + (U.q ? ' (' + esc(U.q) + ')' : '') + '</td></tr></table>' +
      (U.q ? '' : '<p class="muted" style="margin:4px 0 0">Counter credit customers, the most owing first. Type a name or mobile to find any customer. &uarr; &darr; choose, Enter = open.</p>');
    var on = el.querySelector('tr.on'); if (on && on.scrollIntoView) on.scrollIntoView({block: 'nearest'});
  }
  function udPick(i) {
    var U = P.ud;
    if (i >= U.rows.length) {
      if (!P.info.can_credit) { udMsg('You cannot give credit at this counter, so you cannot add a customer here.', false); return; }
      var q = (U.q || '').trim(), dg = q.replace(/\D/g, '');
      U.newName = dg.length >= 7 ? '' : q; U.newPhone = dg.length >= 7 ? q : ''; U.view = 'new'; udPanel(); return;
    }
    udOpen(U.rows[i].id);
  }
  W.p2UdPick = function (i) { P.ud.ri = i; udPick(i); };
  function udOpen(id) {
    return get('/api/pos2/customer/' + id).then(function (c) { P.ud.card = c; P.ud.view = 'card'; udPanel(); }).catch(function (er) { udMsg(er.message, false); });
  }
  W.p2UdAdd = function () {
    var b = {counter: P.counter, name: $('p2un').value, phone: $('p2up').value};
    P.ud.newName = b.name; P.ud.newPhone = b.phone;
    send('/api/pos2/customer', b).then(function (c) { P.ud.q = c.name; udOpen(c.id); }).catch(function (er) { udMsg(er.message, false); beep(); });
  };
  W.p2UdBack = function () { var U = P.ud; U.view = 'list'; U.card = null; udPanel(); };
  W.p2UdClose = function () { P.udOpen = false; P.ud = null; var el = $('p2ud'); if (el) el.innerHTML = ''; focusMain(); };
  W.p2UdUse = function () {
    var c = P.ud && P.ud.card; if (!c) return;
    if (P.mode !== 'sale') { udMsg('Credit is for a sale. Press F4 to go back to sale.', false); return; }
    if (P.credit) { udMsg('This bill is an exchange for a return. Use "Give the cash back instead" first.', false); return; }
    if (P.mill) { udMsg('A mill pickup bill must be paid in cash. Press F7 for a normal sale first.', false); return; }
    if (P.state === 'done') newBill(true);
    P.cust = {id: c.id, name: c.name, phone: c.phone, owes: c.owes, limit: c.limit};
    W.p2UdClose(); redrawBand();
    if (P.state === 'cash') { drawSum(); toCash(); } else msg('CREDIT bill for ' + c.name + ': scan the goods. At the end the cash he pays now can be 0.', true);
    focusMain();
  };
  W.p2UdDrop = function () { if (!P.cust) return; var n = P.cust.name; P.cust = null; redrawBand(); if (P.state === 'cash') { drawSum(); toCash(); } msg('Not on credit now: the bill is paid in cash (was ' + n + ').', true); focusMain(); };
  W.p2UdReceive = function () {
    var c = P.ud && P.ud.card; if (!c || P.busy) return;
    var amt = n0($('p2ra').value);
    if (!(amt > 0)) { udMsg('Type the cash received.', false); return; }
    if (amt > c.owes) { udMsg(c.name + ' owes only Rs ' + fm(c.owes) + '.', false); beep(); return; }
    var al = [];
    D.querySelectorAll('.p2ua').forEach(function (x) { var v = n0(x.value); if (v > 0) al.push({bill_line_id: c.bills[+x.dataset.i].bill_line_id, amount: v}); });
    P.busy = true;
    send('/api/pos2/receive', {counter: P.counter, party_id: c.id, amount: amt, allocations: al}).then(function (r) {
      P.busy = false;
      if (printOn()) { var f = $('p2f'); if (!f) { f = D.createElement('iframe'); f.id = 'p2f'; f.style.cssText = 'position:fixed;width:0;height:0;border:0;right:0;bottom:0'; D.body.appendChild(f); } f.src = '/print/pos2-recv/' + r.id + '?print=1'; }
      W.p2UdClose(); refreshCash();
      msg('Received Rs ' + fm(r.amount) + ' credit from ' + r.customer + '. Credit left Rs ' + fm(r.owes) + '. The cash goes in the drawer.', true);
    }).catch(function (er) { P.busy = false; udMsg(er.message, false); beep(); });
  };

  /* ---------------- v13j: My bills - the counter's bill history (F10 on the POS, or Counter POS > My bills) ----------------
     A cashier sees his own bills and returns; the owner / admin / manager / accountant see every counter. Each bill: View (its items),
     Reprint, and Return (opens the sale return with that bill). The bill being made on the POS is not touched. */
  var BS = null;
  function reprint(id) {
    var f = $('p2f');
    if (!f) { f = D.createElement('iframe'); f.id = 'p2f'; f.style.cssText = 'position:fixed;width:0;height:0;border:0;right:0;bottom:0'; D.body.appendChild(f); }
    f.src = '/print/pos2/' + id + '?print=1';
    if (P && $('p2q') && !P.billsOpen) setTimeout(focusMain, 1500);
  }
  function loadReturnBill(nb) {
    var bi = $('p2bill'); if (!bi) return;
    bi.value = nb; billKey.call(bi, {key: 'Enter', preventDefault: function () {}, stopPropagation: function () {}});
  }
  W.p2BillReturn = function (nb) {
    if (P && $('p2q')) {
      if (P.mode === 'sale' && P.credit && inHand() && !W.confirm('Open sale return? This exchange bill will be cancelled.')) return;
      if (P.mode === 'sale' && !P.credit) holdNow(true);       // v15q: held, not lost
      P.billsOpen = false; P.mode = 'return'; P.lines = []; P.rlines = []; P.bill = null; P.state = 'scan'; P.sel = -1; draw();
      loadReturnBill(nb);
    } else { W.__p2RetBill = nb; W.go('pos', 'return'); }
  };
  function billsUI(host, inPos) {
    var st = BS || (BS = {date: today(), q: '', user: '', open: {}});
    host.innerHTML = '<div class="p2-cash pb-box"><div class="row" style="align-items:flex-end;flex-wrap:wrap;gap:8px">' +
      (inPos ? '<b style="font-size:16px;margin-right:6px">My bills</b>' : '') +
      '<label>Date<input id="pbd" type="date" value="' + esc(st.date) + '"></label>' +
      '<label>Bill no. or amount<input id="pbq" autocomplete="off" placeholder="e.g. 125 or 1570" value="' + esc(st.q) + '" style="width:170px"></label>' +
      '<span id="pbuw"></span><button type="button" id="pbgo">Show</button>' +
      (inPos ? '<button type="button" onclick="p2BillsClose()">Close (Esc)</button>' : '') +
      '</div><div id="pbr"><p class="muted">Loading...</p></div></div>';
    function run() {
      st.date = $('pbd').value || today(); st.q = $('pbq').value.trim(); st.user = $('pbu') ? $('pbu').value : st.user;
      var qs = 'date=' + encodeURIComponent(st.date) + (st.q ? '&q=' + encodeURIComponent(st.q) : '') + (st.user ? '&user=' + encodeURIComponent(st.user) : '');
      return get('/api/pos2/bills?' + qs).then(draw2).catch(function (er) { var r = $('pbr'); if (r) r.innerHTML = '<div class="msg e">' + esc(er.message) + '</div>'; });
    }
    function draw2(d) {
      var r = $('pbr'); if (!r) return;
      if (d.all && $('pbuw') && !$('pbu')) {
        $('pbuw').innerHTML = '<label>Cashier<select id="pbu"><option value="">All counters</option>' +
          d.cashiers.map(function (u) { return '<option' + (u === st.user ? ' selected' : '') + '>' + esc(u) + '</option>'; }).join('') + '</select></label>';
        $('pbu').onchange = run;
      }
      var T = d.total;
      var h = '<p style="margin:8px 0"><b>' + esc(dmy(d.date)) + '</b>' + (d.who && d.all ? ' &middot; ' + esc(d.who) : d.all ? ' &middot; all counters' : '') +
        ' &middot; Bills <b>' + T.bills + '</b> &middot; Sales <b>Rs ' + fm(T.sales) + '</b> &middot; Returns <b>Rs ' + fm(T.returns) + '</b> &middot; Net <b>Rs ' + fm(T.net) + '</b></p>';
      if (!d.rows.length) { r.innerHTML = h + '<p class="muted">No bills ' + (st.q ? 'match "' + esc(st.q) + '"' : 'on this day') + '.</p>'; return; }
      h += '<div style="overflow-x:auto"><table class="pb-t"><tr><th>Bill</th><th>Time</th><th>Type</th><th>Customer</th><th class="r">Items</th><th class="r">Amount</th><th>Paid by</th>' +
        '<th class="r">Returned</th>' + (d.all ? '<th>Cashier</th>' : '') + '<th></th></tr>' +
        d.rows.map(function (b) {
          var tag = b.deleted ? ' <span class="pb-del"' + (b.del_note ? ' title="' + esc(b.del_note) + '"' : '') + '>Deleted</span>' +
            (b.del_note ? '<br><small class="muted" style="text-decoration:none">' + esc(b.del_note) + '</small>' : '') : '';
          return '<tr class="' + (b.deleted ? 'pb-gone' : b.kind === 'Return' ? 'pb-ret' : '') + '"><td><b>' + esc(b.number) + '</b>' + tag + '</td><td>' + esc(b.time) +
            (b.date !== d.date ? ' <small class="muted">' + esc(dmy(b.date)) + '</small>' : '') + '</td><td>' + esc(b.kind) + '</td><td>' + esc(b.customer) + '</td>' +
            '<td class="r">' + b.lines + '</td><td class="r"><b>' + fm(b.total) + '</b></td><td>' + esc(b.paid_by) + (b.ref ? ' <small class="muted">' + esc(b.ref) + '</small>' : '') + '</td>' +
            '<td class="r">' + (b.returned ? fm(b.returned) : '') + '</td>' + (d.all ? '<td>' + esc(b.cashier) + '</td>' : '') +
            '<td class="pb-act">' + (b.deleted ? '' : (b.kind !== 'Return' ? '<a class="l" data-pbv="' + b.id + '" data-n="' + esc(b.number) + '">' + (st.open[b.id] ? 'Hide' : 'View') + '</a> ' : '') +
              '<a class="l" data-pbp="' + b.id + '">Reprint</a>' + (b.can_return ? ' <a class="l" data-pbr="' + esc(b.number) + '">Return</a>' : '') +
              (b.can_delete ? ' <a class="l pb-x" data-pbx="' + b.id + '" data-n="' + esc(b.number) + '" data-k="' + esc(b.kind) + '" data-t="' + b.total + '">Delete</a>' : '')) + '</td></tr>' +
            (st.open[b.id] && !b.deleted ? '<tr class="pb-det"><td colspan="' + (d.all ? 10 : 9) + '" id="pbdet' + b.id + '"><span class="muted">Loading...</span></td></tr>' : '');
        }).join('') + '</table></div>';
      r.innerHTML = h;
      d.rows.forEach(function (b) { if (st.open[b.id] && !b.deleted) items(b.id, b.number); });
    }
    function items(id, nb) {
      get('/api/pos2/bill?number=' + encodeURIComponent(nb)).then(function (x) {
        var c = $('pbdet' + id); if (!c) return;
        c.innerHTML = '<table class="pb-items"><tr><th>Item</th><th class="r">Qty</th><th class="r">Rate</th><th class="r">Paid / unit</th><th class="r">Returned</th></tr>' +
          x.lines.map(function (l) {
            return '<tr><td>' + esc(l.item) + '</td><td class="r">' + fm(l.sold) + '</td><td class="r">' + fm(l.rate) + '</td><td class="r">' + fm(l.paid_rate) + '</td><td class="r">' + (l.returned ? fm(l.returned) : '') + '</td></tr>';
          }).join('') + '</table>';
      }).catch(function (er) { var c = $('pbdet' + id); if (c) c.innerHTML = '<span class="msg e">' + esc(er.message) + '</span>'; });
    }
    $('pbgo').onclick = run;
    [$('pbd'), $('pbq')].forEach(function (el) { el.onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); run(); } }; });
    $('pbr').onclick = function (e) {
      var a = e.target.closest && e.target.closest('a'); if (!a) return;
      if (a.hasAttribute('data-pbv')) { var id = +a.getAttribute('data-pbv'); if (st.open[id]) delete st.open[id]; else st.open[id] = 1; run(); }
      else if (a.hasAttribute('data-pbp')) reprint(+a.getAttribute('data-pbp'));
      else if (a.hasAttribute('data-pbr')) W.p2BillReturn(a.getAttribute('data-pbr'));
      else if (a.hasAttribute('data-pbx')) delBill(+a.getAttribute('data-pbx'), a.getAttribute('data-n'), a.getAttribute('data-k'), a.getAttribute('data-t'));
    };
    /* v15l: delete a bill / return made by mistake (e.g. made twice), with the reason; it stays in the list, struck through */
    function delBill(id, nb, kind, total) {
      var what = kind === 'Return' ? 'return' : 'bill';
      var why = W.prompt('Delete ' + what + ' ' + nb + ' (Rs ' + fm(+total) + ')?\n' + (kind === 'Return' ? 'The cash back is taken off and the goods go out of stock again.' :
        'The sale is taken off and the goods come back into stock.') + '\n\nWhy? (e.g. made twice by mistake)', '');
      if (why === null) return;
      if (why.trim().length < 3) { W.alert('Write why it is deleted (at least 3 letters).'); return; }
      send('/api/pos2/delete', {id: id, reason: why.trim()}).then(function (r) {
        run().then(function () {
          var x = $('pbr'); if (x) x.insertAdjacentHTML('afterbegin', '<div class="msg k">' + esc(r.number) + ' deleted. The counter cash and the stock are put right.</div>');
        });
        if (P && $('p2q') && typeof refreshCash === 'function') try { refreshCash(); } catch (x) {}
      }).catch(function (er) { var x = $('pbr'); if (x) x.insertAdjacentHTML('afterbegin', '<div class="msg e">' + esc(er.message) + '</div>'); else W.alert(er.message); });
    }
    if (inPos) setTimeout(function () { var q = $('pbq'); if (q) q.focus(); }, 0);
    return run();
  }
  function billsPanel() { var el = $('p2bills'); if (el) billsUI(el, true); }
  W.p2Bills = function () {
    if (!P || !$('p2q')) return;
    if (P.billsOpen) { W.p2BillsClose(); return; }
    if (P.cashOpen) W.p2CashClose();
    if (P.udOpen) W.p2UdClose();
    P.billsOpen = true; billsPanel();
  };
  W.p2BillsClose = function () { if (P) P.billsOpen = false; var el = $('p2bills'); if (el) el.innerHTML = ''; if (P && $('p2q')) focusMain(); };
  W.SCREENS.posbills = async function () {
    $('main').innerHTML = '<h2>My bills (counter bill history)</h2><div id="pbhost"></div>';
    await billsUI($('pbhost'), false);
  };
  W.p2OpenBills = function (date, user) { BS = {date: date, q: '', user: user || '', open: {}}; W.go('posbills'); };
  /* v15m: Counter user history - each user's sales, returns, deleted bills, cash and closing, day by day */
  W.SCREENS.posusers = async function () {
    var t = today();
    $('main').innerHTML = '<h2>Counter user history</h2><div class="card"><div class="row noprint" style="align-items:flex-end;flex-wrap:wrap;gap:8px">' +
      '<label>From<input id="puf" type="date" value="' + t + '"></label><label>To<input id="put" type="date" value="' + t + '"></label>' +
      '<label>User<select id="puu"><option value="">All users</option></select></label><button id="pug" type="button">Show</button></div>' +
      '<p class="muted" style="margin:6px 0 0">Every counter user answers for his own bills and their cash. A counter cannot be closed short: the user brings the full cash first.</p><div id="pur"></div></div>';
    var first = true;
    async function run() {
      var d = await get('/api/pos2/user-history?from=' + $('puf').value + '&to=' + $('put').value + '&user=' + encodeURIComponent($('puu').value));
      if (first) { first = false; $('puu').innerHTML = '<option value="">All users</option>' + d.users.map(function (u) { return '<option>' + esc(u) + '</option>'; }).join(''); }
      var st = function (r) {
        if (r.status === 'Closed') return '<span class="pill ok">Closed ' + esc(r.close_times.join(', ')) + '</span>';
        if (r.status === 'Open') return '<span class="pill bad">Not closed</span>';
        return '<span class="pill bad">Closed ' + esc(r.close_times.join(', ')) + ', then more: Rs ' + f2(r.still_at_counter) + ' not closed</span>';
      };
      var so = function (v) { return v ? '<span class="pill bad">' + (v < 0 ? 'short ' : 'over ') + f2(Math.abs(v)) + '</span>' : ''; };
      var h = '';
      if (d.totals.length) {
        h += '<h3>Total for ' + esc(dmy(d.from)) + (d.to !== d.from ? ' to ' + esc(dmy(d.to)) : '') + '</h3><table><tr><th>User</th><th class="r">Days</th><th class="r">Bills</th><th class="r">Sales</th><th class="r">Returns</th><th class="r">Deleted</th><th class="r">Short</th><th class="r">Over</th><th class="r">Days not closed</th></tr>' +
          d.totals.map(function (x) {
            return '<tr><td><b>' + esc(x.user) + '</b></td><td class="r">' + x.days + '</td><td class="r">' + x.bills + '</td><td class="r">' + f2(x.sales) + '</td><td class="r">' + f2(x.returns) + '</td>' +
              '<td class="r">' + (x.deleted_n ? x.deleted_n + ' / ' + f2(x.deleted) : '') + '</td><td class="r">' + (x.short ? '<span class="pill bad">' + f2(x.short) + '</span>' : '') + '</td><td class="r">' + (x.over ? f2(x.over) : '') + '</td>' +
              '<td class="r">' + (x.open_days ? '<span class="pill bad">' + x.open_days + '</span>' : '') + '</td></tr>';
          }).join('') + '</table>';
      }
      h += '<h3>Day by day</h3>' + (d.rows.length ? '<div style="overflow-x:auto"><table><tr><th>Date</th><th>User</th><th class="r">Bills</th><th class="r">Sales</th><th class="r">Cash</th><th class="r">Bank / wallet</th><th class="r">Credit</th>' +
        '<th class="r">Returns</th><th class="r">Deleted</th><th class="r">Taken out</th><th class="r">Paid out</th><th class="r">Drawer should have</th><th class="r">Counted</th><th>Short / over</th><th>Counter</th><th></th></tr>' +
        d.rows.map(function (r) {
          return '<tr><td>' + esc(dmy(r.date)) + '</td><td><b>' + esc(r.user) + '</b></td><td class="r">' + r.bills + '</td><td class="r">' + f2(r.sales) + '</td><td class="r">' + f2(r.cash_sales) + '</td><td class="r">' + f2(r.other_sales) + '</td>' +
            '<td class="r">' + f2(r.udhaar) + '</td><td class="r">' + (r.returns_n ? r.returns_n + ' / ' + f2(r.returns) : '') + '</td><td class="r">' + (r.deleted_n ? r.deleted_n + ' / ' + f2(r.deleted) : '') + '</td>' +
            '<td class="r">' + (r.taken_out ? f2(r.taken_out) : '') + '</td><td class="r">' + (r.paid_out ? f2(r.paid_out) : '') + '</td><td class="r"><b>' + f2(r.should_have) + '</b></td><td class="r">' + (r.close_times.length ? f2(r.counted) : '') + '</td>' +
            '<td>' + so(r.short_over) + '</td><td>' + st(r) + '</td><td><a class="l" onclick="p2OpenBills(\'' + esc(r.date) + '\',\'' + esc(r.user) + '\')">Bills</a>' +
            (r.status !== 'Closed' && r.date < t && nameOk() ? ' &middot; <a class="l" onclick="p2LateClose(\'' + esc(r.date) + '\',\'' + esc(r.user) + '\',' + (+r.still_at_counter || 0) + ',this)">Close</a>' : '') + '</td></tr>' +
            ((r.notes || []).length ? '<tr><td></td><td colspan="15" class="muted">' + r.notes.map(function (x) { return esc(x.time + ' ' + x.kind + ' Rs ' + fm(x.amount) + (x.by ? ' (' + x.by + ')' : '') + (x.note ? ': ' + x.note : '')); }).join('<br>') + '</td></tr>' : '') +
            (r.deleted_list.length ? '<tr><td></td><td colspan="15" class="muted">Deleted: ' + r.deleted_list.map(function (x) { return esc(x.kind + ' ' + x.number + ' Rs ' + fm(x.total) + (x.note ? ' (' + x.note + ')' : '')); }).join(' &middot; ') + '</td></tr>' : '');
        }).join('') + '</table></div>' : '<p class="muted">No counter work in these days.</p>');
      $('pur').innerHTML = h;
    }
    $('pug').onclick = function () { run().catch(function (e) { $('pur').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }); };
    /* v15p: owner / manager closes a counter left open on a past day */
    W.p2LateClose = function (date, user, should, a) {
      var tr = a.closest('tr'), old = $('plc'); if (old) old.remove();
      tr.insertAdjacentHTML('afterend', '<tr id="plc"><td colspan="16" style="background:#f8fafc"><b>Close ' + esc(user) + '\'s counter for ' + esc(dmy(date)) + '</b> &middot; drawer should have Rs ' + f2(should) +
        '<div class="row" style="align-items:flex-end;flex-wrap:wrap;gap:8px;margin-top:6px"><label>Cash counted / received<input id="plca" type="number" step="0.01" value="' + Math.max(should, 0) + '"></label>' +
        '<label style="flex:1;min-width:220px">Note<input id="plcn" placeholder="who brought the cash, any reason"></label>' +
        '<label style="white-space:nowrap"><input id="plcp" type="checkbox" checked> Post the closing entry (cash to Cash in Hand, difference to Short/Over)</label>' +
        '<button id="plcs" type="button">Close counter</button> <a class="l" onclick="var x=document.getElementById(\'plc\');if(x)x.remove()">Cancel</a></div>' +
        '<p class="muted" style="margin:4px 0 0">Untick "Post" only when a JV has already moved this cash; then the note must say which JV.</p><div id="plcm"></div></td></tr>');
      $('plca').focus(); $('plca').select();
      $('plcs').onclick = function () {
        var b = {user: user, date: date, counted: $('plca').value, note: $('plcn').value, post: $('plcp').checked};
        $('plcs').disabled = true;
        send('/api/pos2/close-past', b).then(function () { return run(); }).catch(function (e) {
          $('plcs').disabled = false; $('plcm').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>';
        });
      };
    };
    await run();
  };
  (function () {
    var st = D.createElement('style');
    st.textContent = '.pb-t{border-collapse:collapse;width:100%;font-size:14px}.pb-t th,.pb-t td{padding:5px 8px;border-bottom:1px solid #e2e8f0;text-align:left;white-space:nowrap}' +
      '.pb-t .r{text-align:right}.pb-t tr.pb-ret td{color:#b91c1c}.pb-t tr.pb-gone td{color:#94a3b8;text-decoration:line-through}.pb-t tr.pb-gone td.pb-act{text-decoration:none}' +
      '.pb-del{display:inline-block;margin-left:6px;padding:0 6px;border-radius:4px;background:#fee2e2;color:#b91c1c;font-size:11px;text-decoration:none}' +
      '.pb-act a{margin-right:8px;cursor:pointer}.pb-det td{background:#f8fafc}.pb-items{border-collapse:collapse;font-size:13px}.pb-items th,.pb-items td{padding:3px 10px}.pb-items .r{text-align:right}';
    D.head.appendChild(st);
  })();

  /* ---------------- keys ---------------- */
  D.addEventListener('keydown', function (e) {
    if (!P || !$('p2q')) return;
    if (P.payOpen && /^F([2-689]|10)$/.test(e.key)) W.p2PayClose();      // v15n: another panel closes the payment window first
    if (e.key === 'F2' && e.shiftKey || e.key === 'Shift+F2') {   // v15q: hold the bill / bring it back (key or the band button)
      e.preventDefault(); if (P.payOpen) W.p2PayClose(); W.p2Hold();
    } else if (e.key === 'F2') {
      e.preventDefault();
      if (!P.info.can_choose) { msg('Only the owner, the manager or a user set to Both counters can switch counters.', false); return; }
      saveCur();                                               // v15q: this counter's bill stays; it is back when you switch back
      W.go('pos', P.counter === 'retail' ? 'wholesale' : 'retail');
    } else if (e.key === 'F3') {
      e.preventDefault();
      if (P.udOpen) { W.p2UdClose(); return; }
      if (P.cashOpen) W.p2CashClose();
      P.udOpen = true; P.ud = null; udPanel();
    } else if (e.key === 'Escape' && P.udOpen && $('p2ud') && $('p2ud').contains(D.activeElement)) {
      e.preventDefault(); if (P.ud && P.ud.view !== 'list') W.p2UdBack(); else W.p2UdClose();
    } else if (e.key === 'F4') {
      e.preventDefault();
      if (P.udOpen) W.p2UdClose();
      var held = P.mode === 'sale' && !P.credit ? holdNow(true) : null;          // v15q: the bill in hand goes on hold, not lost
      if (P.mode === 'sale' && P.credit && inHand() && !W.confirm('Open sale return? This exchange bill will be cancelled.')) return;
      P.mode = P.mode === 'sale' ? 'return' : 'sale'; P.lines = []; P.rlines = []; P.bill = null; P.state = 'scan'; P.sel = -1;
      var auto = P.mode === 'sale' && !P.credit ? heldMine().filter(function (h) { return h.auto; }).pop() : null;
      if (auto) recall(auto.id);                                                     // back from the return: the held bill comes back
      else if (P.mode === 'sale' && !P.credit && restoreCur()) auto = {};         // or the bill kept from before the return screen opened
      draw();
      if (held) msg('Bill (' + held.n + ' item, Rs ' + fm(held.total) + ') is on HOLD. After the return, press F4 and it comes back.', true);
      if (auto) msg('The held bill is back. Keep scanning or take payment.', true);
      if (P.mode === 'return' && $('p2bill')) $('p2bill').focus();
    } else if (e.key === 'F7' && !e.shiftKey) {
      e.preventDefault();                                    // v15n: F7 = payment window (mill pickup moved to Shift+F7)
      if (P.payOpen) { W.p2PayClose(); return; }
      W.p2PayOpen();
    } else if (e.key === 'Escape' && P.payOpen) {
      e.preventDefault(); W.p2PayClose();
    } else if ((e.key === 'F7' || e.key === 'Shift+F7') && (millOn() || P.mill)) {
      e.preventDefault();
      if (P.payOpen) W.p2PayClose();
      if (P.mode !== 'sale') { msg('Mill pickup is for a sale. Press F4 to go back to sale.', false); return; }
      if (P.credit) { msg('A mill pickup bill cannot be an exchange. Use "Give the cash back instead" first.', false); return; }
      if (P.cust) { msg('A mill pickup bill must be paid in cash. Click "Not on credit" first.', false); return; }
      if (!(P.info.mills || []).length) { msg('Add the mill as a vendor first (Accounts > Parties).', false); return; }
      if (P.state === 'done') newBill(true);
      P.mill = P.mill ? null : String(P.info.default_mill || P.info.mills[0].id);
      redrawBand();
      msg(P.mill ? 'MILL PICKUP: scan the goods; the customer pays here and lifts them at ' + millName(P.mill) + '.' : 'Normal sale: goods from the shop.', true);
      focusMain();
    } else if (e.key === 'F6') {
      e.preventDefault(); if (P.udOpen) W.p2UdClose(); P.cashOpen = !P.cashOpen; if (P.cashOpen) cashPanel(); else W.p2CashClose();
    } else if (e.key === 'Escape' && P.cashOpen && $('p2cash') && $('p2cash').contains(D.activeElement)) {
      e.preventDefault(); W.p2CashClose();
    } else if (e.key === 'F10') {
      e.preventDefault(); W.p2Bills();
    } else if (e.key === 'Escape' && P.billsOpen && $('p2bills') && (!D.activeElement || D.activeElement === D.body || $('p2bills').contains(D.activeElement))) {
      e.preventDefault(); W.p2BillsClose();
    } else if (e.key === 'F8') {
      e.preventDefault(); if (P.last) print(P.last.id, P.last.cash); else msg('No bill yet on this screen', false);
    } else if (e.key === 'F9') {
      e.preventDefault(); var on = !printOn(); try { localStorage.setItem('pos_print', on ? '1' : '0'); } catch (x) {}
      redrawBand(); msg('Receipt printing is ' + (on ? 'ON' : 'OFF') + ' now.', true); focusMain();
    }
  });
  W.addEventListener('focus', function () { if (P && $('p2q')) setTimeout(focusMain, 50); });

  /* ---------------- owner: counter cash report ---------------- */
  W.SCREENS.poscash = async function () {
    try { if (!(W.ACCS && W.ACCS.length)) await W.loadMasters(); } catch (x) {}
    var PAYED = [];   /* v11t: the list being edited in "Other ways to pay" */
    function accOpts(sel) { return '<option value="">Choose account</option>' + (W.ACCS || []).filter(function (a) { return a.type === 'asset' && !a.is_group; }).map(function (a) { return '<option value="' + esc(a.code) + '"' + (a.code === sel ? ' selected' : '') + '>' + esc(a.code + ' ' + a.name) + '</option>'; }).join(''); }
    function payDraw() {
      var el = $('pcpay'); if (!el) return;
      el.innerHTML = PAYED.length ? '<table><tr><th>Name at the counter</th><th>Money goes to</th><th></th></tr>' + PAYED.map(function (m, i) {
        return '<tr><td><input data-pl="' + i + '" value="' + esc(m.label) + '" style="width:240px"></td><td><select data-pa="' + i + '">' + accOpts(m.account) + '</select></td>' +
          '<td><span data-pr="' + i + '" title="Remove" style="cursor:pointer;color:var(--bad,#c0392b);font-size:18px;padding:0 6px">&times;</span></td></tr>';
      }).join('') + '</table>' : '<p class="muted">Only cash. Press + Add.</p>';
      el.querySelectorAll('[data-pl]').forEach(function (e) { e.oninput = function () { PAYED[+e.getAttribute('data-pl')].label = e.value; }; });
      el.querySelectorAll('[data-pa]').forEach(function (e) { e.onchange = function () { PAYED[+e.getAttribute('data-pa')].account = e.value; }; });
      el.querySelectorAll('[data-pr]').forEach(function (e) { e.onclick = function () { PAYED.splice(+e.getAttribute('data-pr'), 1); payDraw(); }; });
    }
    $('main').innerHTML = '<h2>Counter cash report</h2><div class="card"><div class="row noprint"><label>Date<input id="pcd" type="date" value="' + today() + '"></label><button id="pcg" type="button">Show</button></div><div id="pcr"></div></div>' +
      (W.can('users') ? '<div class="card noprint"><h3>Who may give a discount at the counter</h3><div class="row"><select id="pcpol"></select><button id="pcps" type="button" class="sec2">Save</button></div><div id="pcpm"></div></div>' +
        '<div class="card noprint"><h3>Credit at the counter</h3><div class="row" style="align-items:flex-end"><label>Who may give credit<select id="pcup"></select></label>' +
        '<label>Days to pay (new customer)<input id="pcud" type="number" min="0" style="width:90px"></label><label>Credit limit for a new customer (0 = no limit)<input id="pcul" inputmode="decimal" style="width:130px"></label>' +
        '<button id="pcus" type="button" class="sec2">Save</button></div><div id="pcum"></div></div>' +
        '<div class="card noprint"><h3>Other ways to pay at the counter</h3><p class="muted" style="margin:0 0 6px">Easypaisa, JazzCash, bank transfer, card machine. Each goes to its own bank / wallet account, not to the counter cash. At the counter press arrow up / down in the cash box to choose.</p><div id="pcpay"></div><div class="row" style="margin-top:6px"><button id="pcpa" type="button" class="sec2">+ Add</button><button id="pcpsv" type="button">Save</button></div><div id="pcpym"></div></div>' : '');
    async function run() {
      var d = await get('/api/pos2/cash-report?date=' + $('pcd').value), T = d.total;
      $('pcr').innerHTML = '<p>Cash at Counter now (account ' + esc(d.account) + '): <b>Rs ' + f2(d.balance) + '</b>. Counter sales stay here until the counter is closed; then the cash is moved to Cash in Hand.</p>' +
        (d.rows.length ? '<table><tr><th>Cashier</th><th class="r">Opening</th><th class="r">Cash sales</th><th class="r">Credit received</th><th class="r">Returns</th><th class="r">Taken out</th><th class="r">Paid out</th><th class="r">Moved to cash in hand</th><th class="r">Still at counter</th><th class="r">Counted</th><th class="r">Short / over</th><th></th><th class="r">Credit given</th></tr>' +
        d.rows.map(function (r) {
          return '<tr><td>' + esc(r.user) + '</td><td class="r">' + f2(r.opening) + '</td><td class="r">' + f2(r.sales) + ' <small class="muted">(' + r.bills + ')</small></td><td class="r">' + f2(r.received) + '</td><td class="r">' + f2(r.returns) + '</td>' +
            '<td class="r">' + f2(r.taken_out) + '</td><td class="r">' + f2(r.paid_out || 0) + '</td><td class="r">' + f2(r.moved) + '</td><td class="r"><b>' + f2(r.expected) + '</b></td><td class="r">' + (r.closed ? f2(r.counted) : '<span class="muted">not closed</span>') + '</td>' +
            '<td class="r">' + (r.closed ? (r.difference ? '<span class="pill bad">' + (r.difference < 0 ? 'short ' : 'over ') + f2(Math.abs(r.difference)) + '</span>' : 'matched') : '') + '</td>' +
            '<td>' + (r.close_id ? '<a class="l" href="/print/pos2-close/' + r.close_id + '?print=1" target="_blank">Print</a>' : '') + '</td><td class="r">' + f2(r.udhaar_given) + '</td></tr>' + (r.non_cash && r.non_cash.length ? '<tr><td></td><td colspan="12" class="muted">Paid by other ways (not in the drawer): ' + r.non_cash.map(function (x) { return esc(x.method + ' Rs ' + fm(x.amount) + ' (' + x.bills + ')'); }).join(' &middot; ') + '</td></tr>' : '') +
            (r.entries.filter(function (x) { return x.kind === 'pickup'; }).length ? '<tr><td></td><td colspan="12" class="muted">Taken out: ' + r.entries.filter(function (x) { return x.kind === 'pickup'; }).map(function (x) {
              return esc(x.time + ' ' + x.taken_by + ' Rs ' + fm(x.amount) + (x.note ? ' (' + x.note + ')' : '')); }).join(' &middot; ') + '</td></tr>' : '') +
            (r.entries.filter(function (x) { return x.kind === 'paid'; }).length ? '<tr><td></td><td colspan="12" class="muted">Paid out of the drawer: ' + r.entries.filter(function (x) { return x.kind === 'paid'; }).map(function (x) {
              return esc(x.time + ' ' + x.taken_by + ' Rs ' + fm(x.amount) + (x.note ? ' (' + x.note + ')' : '')); }).join(' &middot; ') + '</td></tr>' : '');
        }).join('') + '<tr class="tot"><td>Total</td><td class="r">' + f2(T.opening) + '</td><td class="r">' + f2(T.sales) + '</td><td class="r">' + f2(T.received) + '</td><td class="r">' + f2(T.returns) + '</td><td class="r">' + f2(T.taken_out) + '</td><td class="r">' + f2(T.paid_out || 0) + '</td><td class="r">' + f2(T.moved) + '</td><td class="r">' + f2(T.expected) +
        '</td><td></td><td class="r">' + (T.difference ? f2(T.difference) : '') + '</td><td></td><td class="r">' + f2(T.udhaar_given) + '</td></tr></table>' : '<p class="muted">No counter activity on this date.</p>');
      if ($('pcup')) {
        $('pcup').innerHTML = Object.keys(d.credit_policies || {}).map(function (k) { return '<option value="' + k + '"' + (k === d.credit_policy ? ' selected' : '') + '>' + esc(d.credit_policies[k]) + '</option>'; }).join('');
        $('pcud').value = d.credit_days; $('pcul').value = d.credit_limit;
      }
      if ($('pcpay')) { PAYED = (d.pay_methods || []).map(function (m) { return {label: m.label, account: m.account}; }); payDraw(); }
      if ($('pcpol')) { $('pcpol').innerHTML = Object.keys(d.policies).map(function (k) { return '<option value="' + k + '"' + (k === d.policy ? ' selected' : '') + '>' + esc(d.policies[k]) + '</option>'; }).join(''); }
    }
    $('pcg').onclick = function () { run().catch(function (e) { $('pcr').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }); };
    if ($('pcps')) $('pcps').onclick = function () { send('/api/pos2/policy', {pos_discount: $('pcpol').value}).then(function () { $('pcpm').innerHTML = '<div class="msg k">Saved</div>'; }).catch(function (e) { $('pcpm').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }); };
    if ($('pcpa')) $('pcpa').onclick = function () { PAYED.push({label: '', account: ''}); payDraw(); };
    if ($('pcpsv')) $('pcpsv').onclick = function () {
      send('/api/pos2/policy', {pay_methods: PAYED}).then(function () { $('pcpym').innerHTML = '<div class="msg k">Saved. A counter gets the new list when it opens the POS screen again.</div>'; })
        .catch(function (e) { $('pcpym').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; });
    };
    if ($('pcus')) $('pcus').onclick = function () {
      send('/api/pos2/policy', {pos_credit: $('pcup').value, pos_credit_days: n0($('pcud').value), pos_credit_limit: n0($('pcul').value)})
        .then(function () { $('pcum').innerHTML = '<div class="msg k">Saved</div>'; }).catch(function (e) { $('pcum').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; });
    };
    await run();
  };
  /* ---------------- owner: counter credit (who owes) ---------------- */
  W.SCREENS.posudhaar = async function (arg) {
    var all = arg === 'all';
    var d = await get('/api/pos2/udhaar' + (all ? '?all=1' : ''));
    $('main').innerHTML = '<h2>Counter credit (who owes)</h2><div class="card"><div class="row noprint" style="align-items:center">' +
      '<button type="button" class="' + (all ? 'sec2' : '') + '" onclick="go(\'posudhaar\',\'\')">Counter credit customers</button>' +
      '<button type="button" class="' + (all ? '' : 'sec2') + '" onclick="go(\'posudhaar\',\'all\')">All customers who owe</button>' +
      '<button type="button" class="sec2" onclick="window.print()">Print</button></div>' +
      '<p>' + d.count + ' customers owe <b>Rs ' + f2(d.total) + '</b>' + (all ? '' : ' (customers given credit at the counter or added there)') + '.</p>' +
      (d.rows.length ? '<table><tr><th>Customer</th><th>Mobile</th><th class="r">Owes</th><th>Oldest unpaid bill</th><th class="r">Days</th><th>Last paid at counter</th><th class="r">Limit</th></tr>' +
        d.rows.map(function (r) {
          return '<tr><td><a class="l" onclick="p2UdRep(' + r.id + ')">' + esc(r.name) + '</a></td><td>' + esc(r.phone) + '</td><td class="r"><b>' + f2(r.owes) + '</b>' + (r.advance ? '<br><small class="muted">advance ' + f2(r.advance) + '</small>' : '') + '</td>' +
            '<td>' + esc(dmy(r.oldest)) + '</td><td class="r">' + (r.oldest ? (r.days > 7 ? '<span class="pill bad">' + r.days + '</span>' : r.days) : '') + '</td>' +
            '<td>' + esc(dmy(r.last_paid)) + '</td><td class="r">' + (r.limit ? f2(r.limit) : '') + '</td></tr>';
        }).join('') + '<tr class="tot"><td>Total</td><td></td><td class="r">' + f2(d.total) + '</td><td colspan="4"></td></tr></table>' : '<p class="muted">Nobody owes anything.</p>') +
      '</div><div id="pudet"></div>';
  };
  W.p2UdRep = function (id) {
    get('/api/pos2/customer/' + id).then(function (c) {
      $('pudet').innerHTML = '<div class="card"><h3>' + esc(c.name) + (c.phone ? ' &middot; ' + esc(c.phone) : '') + ' &middot; owes Rs ' + f2(c.owes) + '</h3>' +
        (c.bills.length ? '<table><tr><th>Bill</th><th>Date</th><th>Due date</th><th class="r">Bill amount</th><th class="r">Still to pay</th><th class="r">Days late</th></tr>' +
          c.bills.map(function (b) { return '<tr><td>' + esc(b.bill) + '</td><td>' + esc(dmy(b.date)) + '</td><td>' + esc(dmy(b.due_date)) + '</td><td class="r">' + f2(b.amount) + '</td><td class="r">' + f2(b.open) + '</td><td class="r">' + (b.days_late || '') + '</td></tr>'; }).join('') +
          '</table>' : '<p class="muted">No unpaid bill.</p>') +
        (c.receipts.length ? '<p class="muted">Paid at the counter: ' + c.receipts.map(function (r) { return esc(dmy(r.date) + ' Rs ' + fm(r.amount) + ' (' + r.by + ')'); }).join(' &middot; ') + '</p>' : '') + '</div>';
      $('pudet').scrollIntoView({behavior: 'smooth'});
    }).catch(function (e) { $('pudet').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; });
  };

  /* ---------------- supervision: deleted entries (left out of every list and report) ---------------- */
  W.SCREENS.deleted = async function () {
    var t = today(), f = t.slice(0, 8) + '01';
    $('main').innerHTML = '<h2>Deleted entries</h2><div class="card"><p class="muted" style="margin-top:0">Vouchers and bills that were deleted. They are left out of the cash book, ledgers, ' +
      'head statement, day book, item ledger and the bill lists. A reversing entry was posted for each one, so the balances are right.</p>' +
      '<div class="row noprint"><label>From<input id="dlf" type="date" value="' + f + '"></label><label>To<input id="dlt" type="date" value="' + t + '"></label>' +
      '<button type="button" id="dlg">Show</button><button type="button" class="sec2" onclick="window.print()">Print</button></div><div id="dlr"></div></div>';
    async function run() {
      var rows = await get('/api/cfm/vouchers?from=' + $('dlf').value + '&to=' + $('dlt').value + '&deleted=only');
      rows = (rows || []).filter(function (r) { return r.voided; });
      $('dlr').innerHTML = rows.length ? '<table><tr><th>Date</th><th>Voucher</th><th>Type</th><th>Bill</th><th>Narration</th><th class="r">Amount</th><th>Entered by</th></tr>' +
        rows.map(function (r) {
          return '<tr><td>' + esc(dmy(r.date)) + '</td><td>' + esc(r.vno) + '</td><td>' + esc(r.type) + '</td><td>' + esc(r.invoice || '') + '</td><td>' + esc(r.narration || '') + '</td>' +
            '<td class="r">' + f2(r.total) + '</td><td>' + esc(r.by || '') + '</td></tr>';
        }).join('') + '</table><p class="muted">' + rows.length + ' deleted. Who deleted them and when is in Supervision &gt; Activity log.</p>' : '<p class="muted">Nothing was deleted in these dates.</p>';
    }
    $('dlg').onclick = function () { run().catch(function (e) { $('dlr').innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }); };
    await run();
  };
  var sg = (Array.isArray(W.MENU) ? W.MENU : []).filter(function (g) { return g.k === 'sup'; })[0];
  if (sg && !sg.items.some(function (x) { return x[1] === 'deleted'; })) sg.items.push(['Deleted entries', 'deleted', '', 'reports']);

  /* ---------------- dashboard: Cash at Counter next to Cash in hand ---------------- */
  var _dash = W.SCREENS.dash;
  if (_dash) W.SCREENS.dash = async function () {
    var r = await _dash.apply(this, arguments);
    try {
      if (W.can && W.can('reports') && !$('p2dash')) {
        var cb = await get('/api/pos2/counter-balance');
        var st = [].slice.call(D.querySelectorAll('#main .cards .stat')).filter(function (x) { return /cash (in|on) hand/i.test(x.textContent); })[0];
        var html = '<div class="stat" id="p2dash" style="cursor:pointer" title="Counter sales not yet moved to Cash in Hand. Click for the counter cash report." onclick="go(\'poscash\')">' +
          '<span>Cash at counter</span><b>Rs ' + fm(cb.balance) + '</b></div>';
        if (st) st.insertAdjacentHTML('afterend', html);
      }
    } catch (x) {}
    return r;
  };
  /* ---------------- accountant: mill pickups -> purchase from the mill ---------------- */
  var MP = {d: null, tab: 'pending'};
  W.SCREENS.millpu = async function (tab) {
    MP.tab = tab === 'billed' ? 'billed' : 'pending';
    MP.d = await get('/api/pos2/mill-pickups');
    var d = MP.d, rows = d[MP.tab];
    var h = '<h2>Mill pickups</h2><div class="card"><p class="muted" style="margin-top:0">Counter bills where the customer paid at the counter and lifted the goods at the mill. ' +
      'Enter the mill\'s purchase rate and save: it goes for approval, then the purchase from the mill is booked (the shop stock stays the same).</p><div class="row noprint">' +
      '<button class="' + (MP.tab === 'pending' ? '' : 'sec2') + '" onclick="go(\'millpu\',\'pending\')">Rate to enter (' + d.pending.length + ')</button>' +
      '<button class="' + (MP.tab === 'billed' ? '' : 'sec2') + '" onclick="go(\'millpu\',\'billed\')">Purchase entered</button></div></div>';
    if (!rows.length) h += '<div class="card"><p class="muted">' + (MP.tab === 'pending' ? 'No mill pickup is waiting for its purchase rate.' : 'Nothing yet.') + '</p></div>';
    rows.forEach(function (m) {
      var pend = MP.tab === 'pending';
      h += '<div class="card" id="mpc' + m.id + '"><div class="row" style="justify-content:space-between;align-items:center"><h3 style="margin:0">' + esc(m.bill) + ' &middot; ' + esc(dmy(m.date)) +
        ' &middot; ' + esc(m.counter) + ' &middot; ' + esc(m.by) + '</h3><span>Sale Rs <b>' + f2(m.sale_total) + '</b></span></div>' +
        '<div class="row" style="margin:6px 0">' + (pend ? '<label>Mill<select id="mpm' + m.id + '">' + d.mills.map(function (x) { return '<option value="' + x.id + '"' + (x.id === m.mill_id ? ' selected' : '') + '>' + esc(x.name) + '</option>'; }).join('') + '</select></label>' +
          '<label>Mill bill / slip #<input id="mpv' + m.id + '" style="width:130px"></label><label>Credit days<input id="mpd' + m.id + '" type="number" min="0" style="width:80px" placeholder="vendor"></label>'
          : '<span>Mill: <b>' + esc(m.mill) + '</b> &middot; Purchase <b>' + esc(m.pi) + '</b> Rs ' + f2(m.pi_total) + ' &middot; by ' + esc(m.billed_by) + ' ' + esc(m.billed_at) + '</span>') + '</div>' +
        '<table><tr><th>Item</th><th class="r">Qty</th><th class="r">Sale rate</th><th class="r">Sale amount</th><th class="r">Mill purchase rate</th><th class="r">Purchase amount</th></tr>' +
        m.lines.map(function (l) {
          return '<tr><td>' + esc(l.item) + '</td><td class="r">' + fm(l.qty) + '</td><td class="r">' + f2(l.rate) + '</td><td class="r">' + f2(l.net) + '</td>' +
            (pend ? '<td class="r"><input class="mpr" data-m="' + m.id + '" data-l="' + l.line_id + '" data-q="' + l.qty + '" inputmode="decimal" style="width:100px;text-align:right" placeholder="rate"></td><td class="r" id="mpa' + l.line_id + '">-</td>'
              : '<td class="r">' + f2(l.qty ? l.cost / l.qty : 0) + '</td><td class="r">' + f2(l.cost) + '</td>') + '</tr>';
        }).join('') + (pend ? '<tr class="tot"><td>Total</td><td></td><td></td><td class="r">' + f2(m.sale_total) + '</td><td></td><td class="r" id="mpt' + m.id + '">-</td></tr>' : '') + '</table>' +
        (pend ? '<div class="row" style="margin-top:8px"><button type="button" onclick="mpSave(' + m.id + ')">Save purchase from the mill</button></div><div id="mpm_' + m.id + '"></div>' : '') + '</div>';
    });
    $('main').innerHTML = h;
    D.querySelectorAll('.mpr').forEach(function (i) {
      i.oninput = function () {
        var mid = this.dataset.m, tot = 0;
        D.querySelectorAll('.mpr[data-m="' + mid + '"]').forEach(function (x) { var a = r2(n0(x.value) * n0(x.dataset.q)); $('mpa' + x.dataset.l).textContent = x.value ? f2(a) : '-'; tot += a; });
        $('mpt' + mid).textContent = f2(tot);
      };
    });
    var f = D.querySelector('.mpr'); if (f) f.focus();
  };
  W.mpSave = function (id) {
    var rates = {}, miss = false, box = $('mpm_' + id);
    D.querySelectorAll('.mpr[data-m="' + id + '"]').forEach(function (x) { if (!(n0(x.value) > 0)) miss = true; rates[x.dataset.l] = n0(x.value); });
    if (miss) { box.innerHTML = '<div class="msg e">Enter the mill\'s purchase rate of every item.</div>'; return; }
    var body = {rates: rates, mill_id: $('mpm' + id).value, vendor_inv: $('mpv' + id).value, credit_days: $('mpd' + id).value === '' ? null : n0($('mpd' + id).value)};
    send('/api/pos2/mill-bill/' + id, body).then(function (r) {
      box.innerHTML = '<div class="msg k">Saved purchase ' + esc(r.number) + ' from ' + esc(r.mill) + ' (Rs ' + f2(r.total) + ') for ' + esc(r.bill) + '.</div>';
      setTimeout(function () { W.go('millpu', 'pending'); }, 1200);
    }).catch(function (e) {
      if (e.pending) { box.innerHTML = '<div class="msg k">' + esc(e.message) + '</div>'; return; }
      box.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>';
    });
  };
  var pur = (Array.isArray(W.MENU) ? W.MENU : []).filter(function (g) { return g.k === 'pur'; })[0];
  if (pur && !pur.items.some(function (x) { return x[1] === 'millpu'; })) {
    var pr = pur.items.findIndex(function (x) { return x[1] === 'doc' && x[2] === 'PR'; });
    pur.items.splice(pr < 0 ? pur.items.length : pr + 1, 0, ['Mill pickups (enter mill rate)', 'millpu', '', 'post']);
  }
  var MN = W.MENU, pg = (Array.isArray(MN) ? MN : []).filter(function (g) { return g.k === 'pos'; })[0];
  if (pg && !pg.items.some(function (x) { return x[1] === 'poscash'; })) {
    var at = pg.items.findIndex(function (x) { return x[1] === 'possum'; });
    pg.items.splice(at + 1, 0, ['POS sale return', 'pos', 'return', 'pos'], ['Counter cash report', 'poscash', '', 'reports']);
  }
  if (pg && !pg.items.some(function (x) { return x[1] === 'posbills'; })) {      // v13j
    var ps = pg.items.findIndex(function (x) { return x[1] === 'possum'; });
    pg.items.splice(ps < 0 ? pg.items.length : ps + 1, 0, ['My bills (bill history)', 'posbills', '', 'pos']);
  }
  if (pg && !pg.items.some(function (x) { return x[1] === 'posusers'; })) {        // v15m
    var cu = pg.items.findIndex(function (x) { return x[1] === 'poscash'; });
    pg.items.splice(cu < 0 ? pg.items.length : cu + 1, 0, ['Counter user history', 'posusers', '', 'reports']);
  }
  if (pg && !pg.items.some(function (x) { return x[1] === 'posudhaar'; })) {
    var cr = pg.items.findIndex(function (x) { return x[1] === 'poscash'; });
    pg.items.splice(cr < 0 ? pg.items.length : cr + 1, 0, ['Counter credit (who owes)', 'posudhaar', '', 'reports']);
  }
})();
