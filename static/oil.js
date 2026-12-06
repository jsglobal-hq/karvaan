/* Karvaan v12m - loose oil in tanks (kg), empty tins / gallons (iron kanastar, plastic gallon) with customers and vendors,
   and the oil fare (Rs 1 a kg + Rs 2 a tin) to the vehicle or on the vendor's bill.
   Sale and purchase bills get a "Tins / gallons" box. Stock menu: Oil stock, Tins / gallons with parties, Tin / gallon entry, Oil setup. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function n0(x) { x = +x; return isFinite(x) ? x : 0; }
  function val(i) { var e = $(i); return e ? String(e.value).trim() : ''; }
  function f2(n) { return (+n || 0).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function fk(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function f0(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 0}); }
  function f1(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 1}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function today() { return typeof W.today === 'function' ? W.today() : new Date().toISOString().slice(0, 10); }
  function mstart() { return today().slice(0, 8) + '01'; }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }
  function setH(el, html) { if (el && el._h !== html) { el._h = html; el.innerHTML = html; } }     // no change, no DOM write (the page watcher would loop)
  function note(html) { return '<div class="msg" style="background:#fffbeb;color:#92400e;border:1px solid #fcd34d">' + html + '</div>'; }
  function msg(el, text, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(text) + '</div>'; }

  var CONF = null, CONF_P = null, CONF_FAIL = 0;
  function conf(force) {
    if (force) { CONF = null; CONF_P = null; CONF_FAIL = 0; }
    if (CONF) return Promise.resolve(CONF);
    if (!CONF_P && Date.now() - CONF_FAIL < 60000) return Promise.resolve(null);      // failed a moment ago: do not ask again and again
    if (!CONF_P) CONF_P = get('/api/oil/conf').then(function (c) { CONF = c; return c; }).catch(function () { CONF_P = null; CONF_FAIL = Date.now(); return null; });
    return CONF_P;
  }
  function isOil(id) { return !!(CONF && id && CONF.oil.some(function (o) { return String(o.id) === String(id); })); }
  function isTin(id) { return !!(CONF && id && CONF.tins.some(function (o) { return String(o.id) === String(id); })); }
  function oilKgOf(id) { var o = CONF && CONF.oil.filter(function (x) { return String(x.id) === String(id); })[0]; return o ? (+o.kg || 1) : 0; }

  function css() {
    if ($('oilcss')) return;
    var s = D.createElement('style'); s.id = 'oilcss';
    s.textContent = '.oil-box{margin:10px 0 0;padding:10px 12px;border:1px solid #fcd34d;border-radius:10px;background:#fffbeb;font-size:13px}' +
      '.oil-box .oh{color:#92400e;font-weight:700}.oil-box .ow{overflow-x:auto}.oil-box table{margin-top:6px;width:auto;min-width:min(820px,100%)}' +
      '.oil-box th{font-size:11.5px;white-space:normal;vertical-align:bottom}.oil-box td.ni{width:86px}.oil-box td.nr{width:96px}.oil-box td.bal{white-space:nowrap}' +
      '.oil-tog{margin:6px 0 0}.oil-fare{margin-top:8px;display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end}.oil-fare input{width:110px}' +
      '.oil-x{margin-top:6px;color:#78350f}.oil-bar{height:9px;background:#e5e7eb;border-radius:6px;overflow:hidden;min-width:90px}' +
      '.oil-bar i{display:block;height:100%;background:#2563eb}.oil-bar i.hi{background:#dc2626}.oil-tb td.ni{width:96px}.oil-res a{margin-left:6px}' +
      '@media (max-width:700px){.oil-box{padding:8px}.oil-box table{min-width:620px}.oil-fare input{width:90px}}';
    D.head.appendChild(s);
  }

  /* ================= the Tins / gallons box on a sale bill and a purchase bill ================= */
  var SI_COLS = [['sold', 'Sold with the oil (charged)'], ['exchange', 'Exchanged (he gave his empty)'], ['loan', 'Given on loan (empty comes back later)'],
    ['back', 'Our empties back'], ['lost', 'Lost, not returned (charged)']];
  var PI_COLS = [['back', 'Our empties came back filled'], ['bought', 'His tins bought with the oil'], ['exchange', 'Exchanged (we gave our empties, took his)'],
    ['sent', 'Our empties left with the vendor now']];
  var BOX = {t: '', open: false, bal: {}, party: null, fareEdited: false, fareTo: ''};

  function lines() {
    if (BOX.t === 'PI') return (typeof W.pxRows === 'function' ? W.pxRows() : []).map(function (r) { return {item_id: r.item_id, qty: n0(r.qty)}; });
    return (W.DL || []).map(function (l) { return {item_id: l.item_id, qty: typeof W.lqty === 'function' ? W.lqty(l) : n0(l.bags), rate: n0(l.rate)}; });
  }
  function boxVals() {
    var cols = BOX.t === 'SI' ? SI_COLS : PI_COLS, out = {};
    (CONF ? CONF.tins : []).forEach(function (tn) {
      var r = {}; cols.forEach(function (c) { r[c[0]] = n0(val('ot_' + tn.id + '_' + c[0])); }); r.rate = val('ot_' + tn.id + '_rate'); out[tn.id] = r;
    });
    return out;
  }
  function anyVal() { var v = boxVals(); return Object.keys(v).some(function (k) { var r = v[k]; return Object.keys(r).some(function (c) { return c !== 'rate' && r[c]; }); }); }
  function boxHtml() {
    var t = BOX.t, cols = t === 'SI' ? SI_COLS : PI_COLS, rateAfter = t === 'SI' ? 'sold' : 'bought';
    var h = '<div><span class="oh">Tins / gallons with this bill</span> <span class="muted">&middot; ' + (t === 'SI'
      ? 'tins sold or lost are added to the bill at their rate. Exchanged and loaned tins are not charged; tins on loan are kept against the customer until the empties come back.'
      : 'his tins bought are added to the bill at their rate. Our empties going to him and coming back are kept against the vendor.') + '</span></div>';
    h += '<div class="ow"><table class="oil-tb"><tr><th>Tin / gallon</th>';
    cols.forEach(function (c) { h += '<th class="r">' + esc(c[1]) + '</th>'; if (c[0] === rateAfter) h += '<th class="r">Rate (Rs)</th>'; });
    h += '<th class="r">' + (t === 'SI' ? 'With this customer now' : 'With this vendor now') + '</th></tr>';
    CONF.tins.forEach(function (tn) {
      h += '<tr><td>' + esc(tn.label) + '</td>';
      cols.forEach(function (c) {
        h += '<td class="ni"><input class="r oil-in" type="number" min="0" step="1" id="ot_' + tn.id + '_' + c[0] + '" autocomplete="off"></td>';
        if (c[0] === rateAfter) {
          var dr = t === 'SI' ? tn.rate : (tn.cost || '');
          h += '<td class="nr"><input class="r oil-in" type="number" min="0" id="ot_' + tn.id + '_rate" value="' + esc(dr || '') + '" autocomplete="off"></td>';
        }
      });
      h += '<td class="r bal" id="ot_' + tn.id + '_bal"></td></tr>';
    });
    h += '</table></div>';
    if (t === 'PI') {
      h += '<div class="oil-fare"><label>Fare of the oil and tins<select id="ofto"><option value="vehicle">To the vehicle chosen above (fare list)</option>' +
        '<option value="vendor">On the vendor\'s bill</option><option value="none">No fare on this bill</option></select></label>' +
        '<label class="ofv">Rs per kg of oil<input id="ofk" type="number" min="0" step="0.01" value="' + esc(CONF.fare_kg) + '"></label>' +
        '<label class="ofv">Rs per tin / gallon carried<input id="oft" type="number" min="0" step="0.01" value="' + esc(CONF.fare_tin) + '"></label>' +
        '<label class="ofv">Fare total (Rs)<input id="ofa" type="number" min="0" step="0.01"></label></div>';
    }
    h += '<div class="oil-x" id="oilx"></div>';
    return h;
  }
  async function loadBal() {
    var pid = val('dp');
    if (BOX.party === pid) return;
    BOX.party = pid; BOX.bal = {};
    if (pid) { try { var d = await get('/api/oil/tins?party_id=' + encodeURIComponent(pid)); if (val('dp') === pid) BOX.bal = (d.party && d.party.balance) || {}; } catch (e) {} }
    refresh();
  }
  function hasOilOrTin() { return lines().some(function (l) { return isOil(l.item_id) || isTin(l.item_id); }); }
  function balAny() { return Object.keys(BOX.bal).some(function (k) { return +BOX.bal[k]; }); }
  function refresh() {
    var box = $('oilbox'), tog = $('oiltog'); if (!box || !CONF) return;
    var show = BOX.open || hasOilOrTin() || anyVal() || (BOX.t === 'PI' && balAny());
    if (box.style.display !== (show ? '' : 'none')) box.style.display = show ? '' : 'none';
    if (tog && tog.style.display !== (show ? 'none' : '')) tog.style.display = show ? 'none' : '';
    if (!show) { addTotal(); return; }
    var v = boxVals(), moved = 0, extra = 0, charged = 0;
    CONF.tins.forEach(function (tn) {
      var r = v[tn.id], b = +BOX.bal[tn.id] || 0, el = $('ot_' + tn.id + '_bal');
      var after;
      if (BOX.t === 'SI') { charged += (r.sold + r.lost) * n0(r.rate); after = b + r.loan - r.back - r.lost; }
      else { moved += r.back + r.bought + 2 * r.exchange + r.sent; extra += r.back + 2 * r.exchange + r.sent; after = b - r.back + r.sent; }
      setH(el, (b < 0 ? 'their ' + (-b) + ' with us' : String(b)) + (after !== b ? ' <span class="muted">&rarr; ' + (after < 0 ? '<b style="color:#b91c1c">' + after + '</b>' : after) + '</span>' : ''));
    });
    var x = $('oilx'), kg = 0;
    if (BOX.t === 'PI') {
      lines().forEach(function (l) { if (isOil(l.item_id)) kg += n0(l.qty) * oilKgOf(l.item_id); });
      var to = val('ofto'), veh = val('pveh');
      D.querySelectorAll('#oilbox .ofv').forEach(function (e) { var want = to === 'vendor' ? '' : 'none'; if (e.style.display !== want) e.style.display = want; });
      var calc = Math.round((kg * n0(val('ofk')) + moved * n0(val('oft'))) * 100) / 100;
      if (to === 'vendor' && !BOX.fareEdited && $('ofa') && $('ofa').value !== String(calc ? calc : '')) $('ofa').value = calc ? calc : '';
      var t = '';
      if (to === 'vehicle') {
        t = veh ? 'The vehicle gets its fare list rate: oil ' + fk(kg) + ' kg on this bill' + (extra ? ', and ' + extra + ' tins / gallons carried that are not bill lines (about Rs ' + f2(extra * n0(CONF.fare_tin)) + ')' : '') + '. It goes into the oil cost.'
          : '<b style="color:#b91c1c">Choose the vehicle (fare to shop) above</b>, or choose "On the vendor\'s bill" / "No fare".';
      } else if (to === 'vendor') {
        t = 'Oil ' + fk(kg) + ' kg &times; Rs ' + esc(val('ofk') || 0) + ' + ' + moved + ' tins / gallons carried &times; Rs ' + esc(val('oft') || 0) + ' = <b>Rs ' + f2(calc) + '</b>' +
          (BOX.fareEdited ? ' &middot; you typed Rs ' + f2(n0(val('ofa'))) + ' <a class="l" id="ofreset">use Rs ' + f2(calc) + '</a>' : '') + '. It is added to the vendor\'s account and the oil cost.';
      } else t = 'No fare is booked for this bill.';
      if (moved && to !== 'vendor') t += ' Tins / gallons carried: ' + moved + ' (going and coming).';
      setH(x, t);
      var rs = $('ofreset'); if (rs) rs.onclick = function () { BOX.fareEdited = false; refresh(); };
    } else {
      setH(x, charged ? 'Tins charged on this bill: <b>Rs ' + f2(charged) + '</b>' : '');
    }
    addTotal(charged);
  }
  function addTotal(charged) {
    if (BOX.t !== 'SI') return;
    var tt = $('dtot'); if (!tt) return;
    var old = $('oiltot');
    if (!charged) { if (old) old.remove(); return; }
    var base = 0; lines().forEach(function (l) { base += n0(l.qty) * l.rate; });
    base -= n0(val('ddi'));
    var html = '+ Tins / gallons Rs ' + f2(charged) + ' &middot; Bill with tins Rs ' + f2(base + charged);
    if (old && old._h === html) return;
    if (old) old.remove();
    tt.insertAdjacentHTML('beforeend', '<div id="oiltot" style="font-size:13px;color:#92400e">' + html + '</div>'); $('oiltot')._h = html;
  }
  var _drawT = W.drawT;
  if (typeof _drawT === 'function') W.drawT = function () { var r = _drawT.apply(this, arguments); try { if ($('oilbox') && BOX.t === 'SI') refresh(); } catch (x) {} return r; };

  async function addBox(t) {
    var c = await conf();
    if (!c || !c.tins.length || $('oilbox')) return;
    var anchor = null;
    if (t === 'PI') anchor = $('pexs');
    else { var tbl = $('dl'); if (tbl) anchor = tbl.nextElementSibling || tbl; }
    if (!anchor) return;
    css();
    BOX = {t: t, open: false, bal: {}, party: null, fareEdited: false, fareTo: ''};
    anchor.insertAdjacentHTML('afterend', '<div id="oiltog" class="oil-tog"><a class="l" id="oiltogl">+ Tins / gallons with this bill</a></div><div id="oilbox" class="oil-box" style="display:none">' + boxHtml() + '</div>');
    $('oiltogl').onclick = function () { BOX.open = true; refresh(); };
    if (t === 'PI') {
      var sel = $('ofto');
      sel.value = val('pveh') ? 'vehicle' : 'none';
      sel.onchange = function () { BOX.fareTo = sel.value; refresh(); };
      var veh = $('pveh');
      if (veh) veh.addEventListener('change', function () { if (!BOX.fareTo || BOX.fareTo === 'vehicle' || BOX.fareTo === 'none') { sel.value = val('pveh') ? 'vehicle' : (BOX.fareTo === 'vendor' ? 'vendor' : 'none'); } refresh(); });
      $('ofa').addEventListener('input', function () { BOX.fareEdited = val('ofa') !== ''; refresh(); });
    }
    var dp = $('dp'); if (dp) dp.addEventListener('change', function () { BOX.party = null; loadBal(); });
    $('oilbox').addEventListener('input', function (e) { if (e.target && e.target.id !== 'ofa') refresh(); });
    loadBal();
  }
  function collect(t) {
    var box = $('oilbox'); if (!box || box.style.display === 'none' || !CONF) return null;
    var cols = t === 'SI' ? SI_COLS : PI_COLS, rows = [], v = boxVals();
    CONF.tins.forEach(function (tn) {
      var r = v[tn.id], o = {item_id: tn.id}, any = false;
      cols.forEach(function (c) { o[c[0]] = r[c[0]]; if (r[c[0]]) any = true; });
      if (!any) return;
      if (r.rate !== '') o.rate = n0(r.rate);
      rows.push(o);
    });
    if (t === 'SI') return rows.length ? {rows: rows} : null;
    var to = val('ofto') || 'none';
    if (!rows.length && to !== 'vendor') return null;
    var out = {rows: rows, fare_to: to};
    if (to === 'vendor') { out.fare_kg = val('ofk'); out.fare_tin = val('oft'); if (BOX.fareEdited && val('ofa') !== '') out.fare_amount = val('ofa'); }
    return out;
  }
  var _api = W.api;
  W.api = function (m, u, b) {
    var add = null, pos = false;
    try {
      if (m === 'POST' && u === '/api/invoices' && b && typeof b === 'object' && !b.tins && (b.type === 'SI' || b.type === 'PI') && BOX.t === b.type && $('oilbox')) {
        add = collect(b.type);
        if (add) b.tins = add;
      } else if (m === 'POST' && u === '/api/pos2/sale' && b && typeof b === 'object' && !b.tins && $('p2tins')) {
        add = posCollect(); pos = true;
        if (add) b.tins = add;
      }
    } catch (x) { add = null; }
    var p = _api.apply(this, arguments);
    if (pos && add && p && typeof p.then === 'function') {
      p.then(function (r) { TP.vals = {}; TP.lastN = 0; posDraw(r && r.tins ? 'Saved with the bill: ' + r.tins : ''); }).catch(function () {});
    } else if (add && p && typeof p.then === 'function') {
      p.then(function (r) {
        if (r && r.tins) setTimeout(function () { var dm = $('dm'); if (dm) dm.insertAdjacentHTML('beforeend', '<div class="msg k">' + esc(r.tins) + '</div>'); }, 80);
      }).catch(function () {});
    }
    return p;
  };
  var _doc = W.SCREENS.doc;
  if (_doc) W.SCREENS.doc = async function (t) {
    BOX.t = '';
    var r = await _doc.apply(this, arguments);
    try { if ((t === 'SI' || t === 'PI') && W.DT === t) await addBox(t); } catch (x) {}
    return r;
  };
  var queued = false;
  function soon() { if (queued) return; queued = true; setTimeout(function () { queued = false; try { if ($('oilbox')) refresh(); } catch (x) {} }, 150); }
  D.addEventListener('input', function (e) { if ($('oilbox') && e.target && !(e.target.closest && e.target.closest('#oilbox'))) soon(); }, true);
  D.addEventListener('change', function () { if ($('oilbox')) soon(); }, true);
  if (D.body) new MutationObserver(function () { if ($('oilbox')) soon(); }).observe(D.body, {childList: true, subtree: true});

  /* ================= Counter POS: tins / gallons panel ================= */
  var TP = {vals: {}, lastN: 0};
  var POS_COLS = [['sold', 'Sold with oil (charged)'], ['exchange', 'Exchanged'], ['loan', 'Given on loan'], ['back', 'Our empties back'], ['lost', 'Lost (charged)']];
  function posP() { return W.p2Api && typeof W.p2Api.state === 'function' ? W.p2Api.state() : null; }
  function tpAny() { return Object.keys(TP.vals).some(function (k) { var v = TP.vals[k]; return Object.keys(v).some(function (c) { return v[c]; }); }); }
  async function posPanel() {
    var P = posP(), grid = D.querySelector('#p2box .p2-grid');
    if (!P || !grid || P.mode === 'return' || $('p2tins')) return;
    var c = await conf();
    if (!c || !c.tins.length || $('p2tins') || !D.querySelector('#p2box .p2-grid')) return;
    css();
    D.querySelector('#p2box .p2-grid').insertAdjacentHTML('afterend', '<div id="p2tins" class="oil-box" style="margin-top:10px"></div>');
    posDraw('');
  }
  function posDraw(note) {
    var box = $('p2tins'); if (!box || !CONF) return;
    var h = '<div><span class="oh">Tins / gallons with this bill</span> <span class="muted">&middot; sold or lost tins are added to the bill at the counter rate; exchanged: he gave his empty. ' +
      'Loan, empties back and lost need an credit customer (F3).</span> <span id="p2tcu"></span></div>' +
      '<div class="ow"><table class="oil-tb"><tr><th>Tin / gallon</th>' + POS_COLS.map(function (c) { return '<th class="r">' + esc(c[1]) + '</th>'; }).join('') + '<th class="r">With this customer</th></tr>' +
      CONF.tins.map(function (t) {
        var v = TP.vals[t.id] || {};
        return '<tr><td>' + esc(t.label) + '</td>' + POS_COLS.map(function (c) {
          return '<td class="ni"><input class="r p2ti" type="number" min="0" step="1" id="p2t_' + t.id + '_' + c[0] + '" data-t="' + t.id + '" data-k="' + c[0] + '" value="' + (v[c[0]] || '') + '" autocomplete="off"></td>';
        }).join('') + '<td class="r bal" id="p2tb' + t.id + '"></td></tr>';
      }).join('') + '</table></div><div class="oil-x" id="p2tx">' + esc(note || '') + '</div>';
    box.innerHTML = h;
    box.querySelectorAll('input.p2ti').forEach(function (e) {
      e.oninput = posInput;
      e.onkeydown = function (ev) { if (ev.key === 'Enter' || ev.key === 'Escape') { ev.preventDefault(); var q = $('p2q'); if (q) q.focus(); } };
    });
    TP.cust = null; posCust();
  }
  async function posCust() {
    var P = posP(), cu = P && P.cust, el = $('p2tcu'); if (!el) return;
    var key = cu ? String(cu.id) : '';
    if (TP.cust === key) return;
    TP.cust = key; TP.bal = {};
    setH(el, cu ? 'Customer: <b>' + esc(cu.name) + '</b>' : '');
    if (cu) { try { var d = await get('/api/oil/tins?party_id=' + encodeURIComponent(cu.id)); if (TP.cust === key) TP.bal = (d.party && d.party.balance) || {}; } catch (x) {} }
    (CONF ? CONF.tins : []).forEach(function (t) { var b = +((TP.bal || {})[t.id]) || 0; setH($('p2tb' + t.id), cu ? (b < 0 ? 'their ' + (-b) : String(b)) : '-'); });
  }
  function posInput() {
    var t = +this.getAttribute('data-t'), k = this.getAttribute('data-k'), n = Math.max(0, Math.floor(n0(this.value)));
    TP.vals[t] = TP.vals[t] || {}; TP.vals[t][k] = n;
    if (k === 'sold' || k === 'lost') posLine(t);
  }
  function posMsg(t, ok) { var e = $('p2tx'); if (e) setH(e, t ? '<span style="color:' + (ok ? '#15803d' : '#b91c1c') + '">' + esc(t) + '</span>' : ''); }
  var posBusy = {};
  async function posLine(tid) {
    var P = posP(); if (!P || P.mode === 'return') return;
    var v = TP.vals[tid] || {}, want = (v.sold || 0) + (v.lost || 0);
    var l = P.lines.filter(function (x) { return String(x.id) === String(tid); })[0];
    if (want > 0 && !l) {
      if (posBusy[tid]) return; posBusy[tid] = 1;
      var tn = CONF.tins.filter(function (x) { return x.id === tid; })[0], rows = [];
      try { rows = await get('/api/counter/search?counter=' + encodeURIComponent(P.counter) + '&q=' + encodeURIComponent(tn.label)); }
      catch (e) { posBusy[tid] = 0; posMsg(e.message, false); return; }
      posBusy[tid] = 0;
      var it = rows.filter(function (r) { return r.item_id === tid; })[0];
      if (!it) { posMsg(tn.label + ' was not found at the counter', false); return; }
      if (it.error) { posMsg(it.error, false); return; }
      v = TP.vals[tid] || {}; want = (v.sold || 0) + (v.lost || 0);
      l = P.lines.filter(function (x) { return String(x.id) === String(tid); })[0];
      if (want > 0 && !l) P.lines.push({id: it.item_id, bc: it.barcode || '', item: it.item, unit: it.unit, price: +it.price, qty: want, dp: '', flat: '', stock: +it.in_stock, _tin: 1});
    }
    l = P.lines.filter(function (x) { return String(x.id) === String(tid); })[0];
    if (l && want > 0) l.qty = want;
    else if (l && !want && l._tin) P.lines.splice(P.lines.indexOf(l), 1);
    posMsg('', true);
    TP.lastN = P.lines.length;
    W.p2Api.redraw();
  }
  function posCollect() {
    if (!CONF) return null;
    var rows = [];
    CONF.tins.forEach(function (t) {
      var v = TP.vals[t.id] || {}, o = {item_id: t.id}, any = false;
      POS_COLS.forEach(function (c) { o[c[0]] = v[c[0]] || 0; if (o[c[0]]) any = true; });
      if (any) rows.push(o);
    });
    return rows.length ? {rows: rows} : null;
  }
  function posWatch() {
    var P = posP();
    if (!$('p2box') || !P) return;
    if (!$('p2tins')) { if (P.mode !== 'return') posPanel(); return; }
    var n = P.lines.length;
    if (TP.lastN > 0 && n === 0 && tpAny()) { TP.vals = {}; posDraw(''); }      // the bill was cancelled or a new one started
    TP.lastN = n;
    posCust();
  }
  var pq = false;
  if (D.body) new MutationObserver(function () { if (!$('p2box') || pq) return; pq = true; setTimeout(function () { pq = false; try { posWatch(); } catch (x) {} }, 120); }).observe(D.body, {childList: true, subtree: true});

  /* ================= menus ================= */
  function grp(k) { return (Array.isArray(W.MENU) ? W.MENU : []).filter(function (g) { return g.k === k; })[0]; }
  (function () {
    var s = grp('stk');
    if (s && !s.items.some(function (i) { return i[1] === 'oilstock'; })) {
      s.items.push(['Oil stock (tanks, tins / gallons)', 'oilstock', '', 'view'], ['Tins / gallons with customers and vendors', 'tins', '', 'view'],
        ['Tin / gallon entry (empties out / back)', 'tinentry', '', 'post'], ['Oil setup (oil items, tins, tanks, fare)', 'oilsetup', '', 'users']);
    }
    var p = grp('pur');
    if (p && !p.items.some(function (i) { return i[1] === 'tinentry'; })) {
      var at = p.items.findIndex(function (i) { return i[1] === 'gatepass'; });
      p.items.splice(at < 0 ? p.items.length : at + 1, 0, ['Tin / gallon entry (empties out / back)', 'tinentry', '', 'post']);
    }
  })();

  /* ================= Oil stock ================= */
  var OS = {from: '', to: ''};
  W.SCREENS.oilstock = async function () {
    var m = $('main'); css();
    if (!OS.from) { OS.from = mstart(); OS.to = today(); }
    m.innerHTML = '<h2>Oil stock</h2><div class="card"><p class="muted">Loading...</p></div>';
    var d;
    try { d = await get('/api/oil/stock?from=' + OS.from + '&to=' + OS.to); } catch (e) { m.innerHTML = '<h2>Oil stock</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var h = '<h2>Oil stock</h2><div class="card"><div class="row noprint" style="align-items:flex-end"><label>From<input id="osf" type="date" value="' + esc(d.from) + '"></label>' +
      '<label>To<input id="ost" type="date" value="' + esc(d.to) + '"></label><button type="button" id="osgo">Show</button>' +
      (can('users') ? '<a class="l" style="margin-left:auto" onclick="go(\'oilsetup\')">Oil setup</a>' : '') + '</div>';
    if (!d.oil.length && !d.tins.length) {
      h += note('No oil items or tins / gallons are set yet. ' + (can('users') ? '<a class="l" onclick="go(\'oilsetup\')">Open Oil setup</a>' : 'Ask the admin to open Stock &gt; Oil setup.')) + '</div>';
      m.innerHTML = h; $('osgo').onclick = go1; return;
    }
    h += '<h3 style="margin:12px 0 4px">Oil (kg)</h3><div style="overflow-x:auto"><table><tr><th>Oil</th><th class="r">Opening kg</th><th class="r">Bought (less returns)</th><th class="r">Sold (less returns)</th>' +
      '<th class="r">Adjustments</th><th class="r">Closing kg</th><th class="r">Closing litres</th><th class="r">Avg cost / kg</th><th class="r">Value (Rs)</th></tr>' +
      d.oil.map(function (r) {
        return '<tr><td>' + esc(r.label) + '</td><td class="r">' + fk(r.opening) + '</td><td class="r">' + fk(r.bought) + '</td><td class="r">' + fk(r.sold) + '</td><td class="r">' + fk(r.other) +
          '</td><td class="r"><b>' + fk(r.closing) + '</b></td><td class="r">' + f1(r.litres) + '</td><td class="r">' + f2(r.avg_kg) + '</td><td class="r">' + f2(r.value) + '</td></tr>';
      }).join('') +
      '<tr class="tot" style="font-weight:700"><td>Total</td><td class="r">' + fk(d.totals.opening) + '</td><td class="r">' + fk(d.totals.bought) + '</td><td class="r">' + fk(d.totals.sold) + '</td><td class="r">' + fk(d.totals.other) +
      '</td><td class="r">' + fk(d.totals.closing) + '</td><td class="r">' + f1(d.totals.litres) + '</td><td></td><td class="r">' + f2(d.totals.value) + '</td></tr></table></div>';
    h += '<h3 style="margin:14px 0 4px">Tanks and godowns (on ' + esc(dmy(d.to)) + ')</h3>' + (d.places.length ? '<div style="overflow-x:auto"><table><tr><th>Tank / godown</th><th>Oil in it</th><th class="r">Kg</th><th class="r">Litres</th>' +
      '<th class="r">Capacity (litres)</th><th>Full</th><th class="r">Free litres</th></tr>' + d.places.map(function (p) {
        var pc = p.full_pct == null ? null : p.full_pct;
        return '<tr><td>' + esc(p.name) + (p.tank ? ' <span class="pill">tank</span>' : '') + '</td><td>' + (p.oil.map(function (o) { return esc(o.label) + ' ' + fk(o.kg) + ' kg'; }).join('<br>') || '<span class="muted">empty</span>') +
          '</td><td class="r">' + fk(p.kg) + '</td><td class="r">' + f1(p.litres) + '</td><td class="r">' + (p.capacity_l ? f0(p.capacity_l) : '-') + '</td><td>' +
          (pc == null ? '-' : '<div style="display:flex;align-items:center;gap:6px"><div class="oil-bar" style="flex:1" title="' + pc + '%"><i class="' + (pc > 100 ? 'hi' : '') + '" style="width:' + Math.min(100, Math.max(0, pc)) + '%"></i></div><span>' + f1(pc) + '%</span></div>') +
          '</td><td class="r">' + (p.free_l == null ? '-' : (p.free_l < 0 ? '<b style="color:#b91c1c">' + f1(p.free_l) + '</b>' : f1(p.free_l))) + '</td></tr>';
      }).join('') + '</table></div>' : '<p class="muted">No oil in any godown and no tank set.</p>') +
      '<p class="muted noprint" style="margin:4px 0 0">Oil going from a tank into tins / gallons at the shop: <a class="l" onclick="go(\'transfer\')">Godown transfer</a> (kg of oil from the tank to the shop godown).</p>';
    h += '<h3 style="margin:14px 0 4px">Tins / gallons</h3>' + (d.tins.length ? '<div style="overflow-x:auto"><table><tr><th>Tin / gallon</th><th class="r">Ours in total</th><th class="r">Ours with customers / vendors</th>' +
      '<th class="r">Their tins with us</th><th class="r">In our godowns</th><th class="r">Sale rate</th><th class="r">Avg cost</th><th class="r">Value (Rs)</th><th>In this period</th></tr>' + d.tins.map(function (r) {
        var pm = r.period, bits = [];
        [['sold', 'sold'], ['bought', 'bought'], ['exchange', 'exchanged'], ['given', 'given'], ['back', 'came back'], ['lost', 'lost']].forEach(function (k) { if (pm[k[0]]) bits.push(pm[k[0]] + ' ' + k[1]); });
        return '<tr><td>' + esc(r.label) + '</td><td class="r"><b>' + f0(r.owned) + '</b></td><td class="r"><a class="l" onclick="go(\'tins\')">' + f0(r.with_parties) + '</a></td><td class="r">' + f0(r.theirs_with_us) +
          '</td><td class="r">' + f0(r.in_godowns) + '</td><td class="r">' + f2(r.rate) + '</td><td class="r">' + f2(r.avg) + '</td><td class="r">' + f2(r.value) + '</td><td class="muted">' + esc(bits.join(', ') || '-') + '</td></tr>';
      }).join('') + '</table></div>' : '<p class="muted">No tins / gallons set.</p>');
    h += '<p class="muted" style="margin-top:8px">' + esc(d.note) + '</p>' +
      W.tools('oil_stock_' + d.to + '.csv', [{h: 'Oil', k: 'label'}, {h: 'Opening kg', k: 'opening'}, {h: 'Bought kg', k: 'bought'}, {h: 'Sold kg', k: 'sold'}, {h: 'Adjustments kg', k: 'other'},
        {h: 'Closing kg', k: 'closing'}, {h: 'Closing litres', k: 'litres'}, {h: 'Avg cost per kg', k: 'avg_kg'}, {h: 'Value', k: 'value'}], d.oil) + '</div>';
    m.innerHTML = h;
    $('osgo').onclick = go1;
    function go1() { OS.from = val('osf') || OS.from; OS.to = val('ost') || OS.to; W.SCREENS.oilstock(); }
  };

  /* ================= Tins / gallons with customers and vendors ================= */
  var TB = {party: '', asof: ''};
  function partyOpts(sel, withAll) {
    var P = W.PARTS || [], o = withAll ? '<option value="">All customers and vendors</option>' : '<option value="">Choose the customer or vendor</option>';
    [['customer', 'Customers'], ['supplier', 'Vendors / mills']].forEach(function (k) {
      var ps = P.filter(function (p) { return p.kind === k[0]; });
      if (ps.length) o += '<optgroup label="' + k[1] + '">' + ps.map(function (p) { return '<option value="' + p.id + '"' + (String(p.id) === String(sel) ? ' selected' : '') + '>' + esc(p.name) + '</option>'; }).join('') + '</optgroup>';
    });
    return o;
  }
  W.SCREENS.tins = async function () {
    var m = $('main'); css();
    if (W.loadMasters) { try { await W.loadMasters(); } catch (x) {} }
    m.innerHTML = '<h2>Tins / gallons with customers and vendors</h2><div class="card"><p class="muted">Loading...</p></div>';
    var d;
    try { d = await get('/api/oil/tins?party_id=' + encodeURIComponent(TB.party) + (TB.asof ? '&as_of=' + TB.asof : '')); }
    catch (e) { m.innerHTML = '<h2>Tins / gallons with customers and vendors</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var h = '<h2>Tins / gallons with customers and vendors</h2><div class="card"><p class="muted" style="margin-top:0">How many of OUR tins / gallons each customer or vendor has (given on loan, or our empties sent for filling). ' +
      'A minus number means their tins are with us.</p><div class="row noprint" style="align-items:flex-end"><label>Customer / vendor<select id="tbp">' + partyOpts(TB.party, true) + '</select></label>' +
      '<label>As on<input id="tba" type="date" value="' + esc(TB.asof || today()) + '"></label><button type="button" id="tbgo">Show</button>' +
      (can('post') ? '<button type="button" class="sec2" onclick="go(\'tinentry\')">Tin / gallon entry</button>' : '') + '</div>';
    var rows = d.rows.filter(function (r) { return !TB.party || String(r.party_id) === String(TB.party); });
    h += rows.length ? '<div style="overflow-x:auto"><table><tr><th>Customer / vendor</th><th>Type</th><th>Phone</th>' + d.tins.map(function (t) { return '<th class="r">' + esc(t.label) + '</th>'; }).join('') +
      '<th class="r">Ours with them</th><th></th></tr>' + rows.map(function (r) {
        return '<tr><td>' + esc(r.party) + '</td><td>' + (r.kind === 'supplier' ? 'Vendor' : r.kind === 'customer' ? 'Customer' : esc(r.kind)) + '</td><td>' + esc(r.phone) + '</td>' +
          d.tins.map(function (t) { var b = r.tins[String(t.item_id)] || 0; return '<td class="r">' + (b < 0 ? '<span class="muted">their ' + (-b) + '</span>' : b || '') + '</td>'; }).join('') +
          '<td class="r"><b>' + r.total + '</b></td><td><a class="l tbh" data-p="' + r.party_id + '">History</a></td></tr>';
      }).join('') + '</table></div>' : '<p class="muted">No tins / gallons are with anyone.</p>';
    if (d.party) {
      var tl = {}; d.tins.forEach(function (t) { tl[t.item_id] = t.label; });
      h += '<h3 style="margin:14px 0 4px">' + esc(d.party.name) + ': history</h3>' + (d.history.length ? '<div style="overflow-x:auto"><table><tr><th>Date</th><th>Bill / entry</th><th>Tin / gallon</th><th>What</th><th class="r">Qty</th><th class="r">Ours with them after</th></tr>' +
        d.history.map(function (x) {
          var doc = x.invoice_id ? '<a class="l" href="/print/invoice/' + x.invoice_id + '" target="_blank">' + esc(x.doc) + '</a>' : esc(x.doc);
          return '<tr><td>' + dmy(x.date) + '</td><td>' + doc + '</td><td>' + esc(tl[x.item_id] || '') + '</td><td>' + esc(x.what) + (x.rate ? ' @ Rs ' + f2(x.rate) : '') + '</td><td class="r">' + x.qty + '</td><td class="r">' + x.balance + '</td></tr>';
        }).join('') + '</table></div>' : '<p class="muted">Nothing yet.</p>');
    }
    var csvCols = [{h: 'Customer / vendor', k: 'party'}, {h: 'Type', k: 'kind'}, {h: 'Phone', k: 'phone'}].concat(d.tins.map(function (t) { return {h: t.label, csv: function (r) { return r.tins[String(t.item_id)] || 0; }}; })).concat([{h: 'Ours with them', k: 'total'}]);
    h += W.tools('tins_with_parties.csv', csvCols, rows) + '</div>';
    m.innerHTML = h;
    $('tbgo').onclick = function () { TB.party = val('tbp'); TB.asof = val('tba') === today() ? '' : val('tba'); W.SCREENS.tins(); };
    D.querySelectorAll('.tbh').forEach(function (a) { a.onclick = function () { TB.party = a.getAttribute('data-p'); W.SCREENS.tins(); }; });
  };

  /* ================= Tin / gallon entry ================= */
  W.SCREENS.tinentry = async function (arg) {
    var m = $('main'); css();
    if (W.loadMasters) { try { await W.loadMasters(); } catch (x) {} }
    var c = await conf(true);
    if (!c || !c.tins.length) { m.innerHTML = '<h2>Tin / gallon entry</h2>' + note('No tins / gallons are set yet. ' + (can('users') ? '<a class="l" onclick="go(\'oilsetup\')">Open Oil setup</a>' : 'Ask the admin to open Stock &gt; Oil setup.')); return; }
    var veh = (W.PARTS || []).filter(function (p) { return p.kind === 'transporter'; });
    m.innerHTML = '<h2>Tin / gallon entry</h2><div class="card"><p class="muted" style="margin-top:0">Our empty tins / gallons given to a vendor (for filling) or a customer, and our tins coming back. ' +
      'Tins that go or come with a sale or purchase bill are entered on that bill instead.</p>' +
      '<div class="row" style="align-items:flex-end"><label>Date<input id="ted" type="date" value="' + today() + '"></label><label>Customer / vendor<select id="tep">' + partyOpts('', false) + '</select></label></div>' +
      '<div class="oil-box" style="background:#fff"><div class="ow"><table class="oil-tb"><tr><th>Tin / gallon</th><th class="r">Given to them (our empties go)</th><th class="r">Back from them (ours come back)</th><th class="r">Ours with them now</th></tr>' +
      c.tins.map(function (t) {
        return '<tr><td>' + esc(t.label) + '</td><td class="ni"><input class="r" type="number" min="0" step="1" id="teg' + t.id + '"></td><td class="ni"><input class="r" type="number" min="0" step="1" id="teb' + t.id + '"></td><td class="r bal" id="tel' + t.id + '"></td></tr>';
      }).join('') + '</table></div>' +
      '<div class="oil-fare"><label>Fare<select id="tef"><option value="none">No fare</option><option value="vehicle">To a vehicle</option><option value="vendor">On the vendor\'s bill</option></select></label>' +
      '<label class="tev">Vehicle<select id="tev"><option value="">Choose vehicle</option>' + veh.map(function (v) { return '<option value="' + v.id + '">' + esc(v.name) + '</option>'; }).join('') + '</select></label>' +
      '<label class="tefr">Rs per tin / gallon<input id="ter" type="number" min="0" step="0.01" placeholder="' + esc(c.fare_tin) + '"></label>' +
      '<label class="tefr">Fare total (Rs)<input id="tea" type="number" min="0" step="0.01"></label></div><div class="oil-x" id="tex"></div></div>' +
      '<div class="row"><label style="flex:1">Note<input id="ten" maxlength="200"></label></div><div class="row"><button type="button" id="tes">Save tin / gallon entry</button></div><div id="tem"></div></div>' +
      '<div class="card"><h3 style="margin:0 0 6px">This month\'s entries</h3><div id="tel"><p class="muted">Loading...</p></div></div>';
    var bal = {}, edited = false;
    function moved() { var n = 0; c.tins.forEach(function (t) { n += n0(val('teg' + t.id)) + n0(val('teb' + t.id)); }); return n; }
    function upd() {
      var to = val('tef');
      D.querySelectorAll('.tev').forEach(function (e) { e.style.display = to === 'vehicle' ? '' : 'none'; });
      D.querySelectorAll('.tefr').forEach(function (e) { e.style.display = to === 'none' ? 'none' : ''; });
      c.tins.forEach(function (t) {
        var b = +bal[t.id] || 0, a = b + n0(val('teg' + t.id)) - n0(val('teb' + t.id)), el = $('tel' + t.id);
        if (el) el.innerHTML = (b < 0 ? 'their ' + (-b) + ' with us' : b) + (a !== b ? ' <span class="muted">&rarr; ' + (a < 0 ? '<b style="color:#b91c1c">' + a + '</b>' : a) + '</span>' : '');
      });
      var n = moved(), rate = val('ter') !== '' ? n0(val('ter')) : n0(c.fare_tin), calc = Math.round(n * rate * 100) / 100;
      if (to !== 'none' && !edited) $('tea').value = calc || '';
      $('tex').innerHTML = to === 'none' ? (n ? n + ' tins / gallons' : '') : n + ' tins / gallons &times; Rs ' + f2(rate) + ' = <b>Rs ' + f2(calc) + '</b>' +
        (to === 'vehicle' ? ' (to the vehicle; leave the rate empty to use the vehicle fare list)' : ' (added to the vendor\'s account)') + '. It is freight expense.';
    }
    async function loadBal() {
      var pid = val('tep'); bal = {};
      if (pid) { try { var d = await get('/api/oil/tins?party_id=' + pid); if (val('tep') === pid) bal = d.party.balance || {}; } catch (e) {} }
      upd();
    }
    async function list() {
      var el = $('tel'); if (!el) return;
      try {
        var r = await get('/api/oil/tin-entries?from=' + mstart() + '&to=' + today());
        el.innerHTML = r.length ? '<div style="overflow-x:auto"><table><tr><th>No.</th><th>Date</th><th>Customer / vendor</th><th>What</th><th class="r">Fare</th><th>Status</th><th></th></tr>' + r.map(function (x) {
          return '<tr><td>' + esc(x.number) + '</td><td>' + dmy(x.date) + '</td><td>' + esc(x.party) + '</td><td>' + esc(x.what) + (x.note ? '<div class="muted">' + esc(x.note) + '</div>' : '') + '</td><td class="r">' +
            (x.fare ? f2(x.fare) + '<div class="muted">' + esc(x.fare_to === 'vehicle' ? x.vehicle : 'vendor bill') + '</div>' : '-') + '</td><td>' +
            (x.status === 'void' ? '<span class="pill bad">void</span>' : '<span class="pill ok">posted</span>') + '</td><td>' +
            (x.status !== 'void' && can('void') ? '<a class="l tevd" data-id="' + x.id + '" data-n="' + esc(x.number) + '">Void</a>' : '') + '</td></tr>';
        }).join('') + '</table></div>' : '<p class="muted">No entries this month.</p>';
        D.querySelectorAll('.tevd').forEach(function (a) {
          a.onclick = async function () {
            if (!W.confirm('Void ' + a.getAttribute('data-n') + '? The tins and its fare are taken back.')) return;
            try { var r2 = await W.api('POST', '/api/oil/tins/' + a.getAttribute('data-id') + '/void', {}); msg($('tem'), r2 && r2.pending ? r2.message : 'Voided ' + a.getAttribute('data-n'), true); }
            catch (e) { msg($('tem'), e.pending ? e.message : e.message, !!e.pending); }
            list(); loadBal();
          };
        });
      } catch (e) { el.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }
    }
    $('tep').onchange = loadBal; $('tef').onchange = function () { edited = false; upd(); };
    $('tea').oninput = function () { edited = val('tea') !== ''; };
    m.querySelector('.oil-box').addEventListener('input', function (e) { if (e.target.id !== 'tea') upd(); });
    $('ter').oninput = function () { edited = false; upd(); };
    $('tes').onclick = async function () {
      var rows = c.tins.map(function (t) { return {item_id: t.id, given: n0(val('teg' + t.id)), back: n0(val('teb' + t.id))}; }).filter(function (r) { return r.given || r.back; });
      var b = {date: val('ted'), party_id: val('tep'), rows: rows, fare_to: val('tef'), vehicle_id: val('tev'), note: val('ten')};
      if (val('ter') !== '') b.fare_rate = val('ter');
      if (edited && val('tea') !== '') b.fare_amount = val('tea');
      $('tes').disabled = true;
      try {
        var r = await W.api('POST', '/api/oil/tins', b);
        $('tem').innerHTML = '<div class="msg k">Saved ' + esc(r.number) + (r.fare ? ', fare Rs ' + f2(r.fare) : '') + '. Ours with them now: ' + esc(r.balance) + '. <a class="l" onclick="go(\'tinentry\')">New</a></div>' +
          ((r.warnings || []).length ? note(r.warnings.map(esc).join('<br>')) : '');
        list();
      } catch (e) {
        if (e.pending) { $('tem').innerHTML = '<div class="msg k">' + esc(e.message) + ' <a class="l" onclick="go(\'tinentry\')">New</a></div>'; return; }
        $('tes').disabled = false; msg($('tem'), e.message);
      }
    };
    if (arg) { $('tep').value = String(arg); }
    loadBal(); list();
  };

  /* ================= Oil setup ================= */
  var SET = null;
  W.SCREENS.oilsetup = async function () {
    var m = $('main'); css();
    m.innerHTML = '<h2>Oil setup</h2><div class="card"><p class="muted">Loading...</p></div>';
    try { SET = await get('/api/oil/setup'); } catch (e) { m.innerHTML = '<h2>Oil setup</h2><div class="msg e">' + esc(e.message) + '</div>'; return; }
    var S = {oil: SET.oil.map(function (o) { return o.id; }), tin: SET.tins.map(function (t) { return t.id; }), rate: {}, tanks: SET.tanks.map(function (t) { return {godown_id: t.godown_id, capacity_l: t.capacity_l}; })};
    SET.tins.forEach(function (t) { S.rate[t.id] = t.rate; });
    var lab = {}; SET.items.forEach(function (it) { lab[it.id] = it; });
    function draw() {
      var h = '<h2>Oil setup</h2><div class="card"><p class="muted" style="margin-top:0">Loose oil is kept in kg. A storage tank is a godown with a capacity in litres. ' +
        'Tins / gallons are counted one by one; their rate is charged when one is sold with the oil.</p>' +
        '<div class="row"><button type="button" class="sec2" id="osstd">Make the usual items (Olein, Canola, POD, Sarso, iron tin, plastic gallon)</button></div>' +
        '<h3 style="margin:12px 0 4px">Oil items (kg)</h3>' + (S.oil.length ? '<table style="width:auto"><tr><th>Item</th><th>Unit</th><th></th></tr>' + S.oil.map(function (id) {
          var it = lab[id] || {}; return '<tr><td>' + esc(it.label || id) + '</td><td>' + esc(it.unit || '') + (it.weight_kg ? ' (' + it.weight_kg + ' kg)' : '') + '</td><td><a class="l osrm" data-k="oil" data-id="' + id + '">remove</a></td></tr>';
        }).join('') + '</table>' : '<p class="muted">None yet.</p>') +
        '<h3 style="margin:12px 0 4px">Tins / gallons</h3>' + (S.tin.length ? '<table style="width:auto" class="oil-tb"><tr><th>Item</th><th class="r">Rate when sold with the oil (Rs)</th><th></th></tr>' + S.tin.map(function (id) {
          var it = lab[id] || {}; return '<tr><td>' + esc(it.label || id) + '</td><td class="ni"><input class="r osrt" type="number" min="0" step="0.01" data-id="' + id + '" value="' + esc(S.rate[id] == null ? '' : S.rate[id]) + '"></td><td><a class="l osrm" data-k="tin" data-id="' + id + '">remove</a></td></tr>';
        }).join('') + '</table>' : '<p class="muted">None yet.</p>') +
        '<div class="row" style="align-items:flex-end;margin-top:8px"><label>Find an item to add<input id="osq" placeholder="type the item name" style="width:240px" autocomplete="off"></label></div><div id="osres" class="oil-res"></div>' +
        '<h3 style="margin:14px 0 4px">Storage tanks</h3><table style="width:auto" class="oil-tb"><tr><th>Godown (tank)</th><th class="r">Capacity (litres)</th><th></th></tr>' + S.tanks.map(function (t, i) {
          return '<tr><td><select class="ostg" data-i="' + i + '">' + SET.godowns.map(function (g) { return '<option value="' + g.id + '"' + (g.id === t.godown_id ? ' selected' : '') + '>' + esc(g.name) + '</option>'; }).join('') +
            '</select></td><td class="ni"><input class="r ostc" type="number" min="0" step="1" data-i="' + i + '" value="' + esc(t.capacity_l) + '"></td><td><a class="l ostr" data-i="' + i + '">remove</a></td></tr>';
        }).join('') + '<tr><td><input id="osnn" placeholder="New tank name, e.g. OIL TANK 1"></td><td class="ni"><input class="r" id="osnc" type="number" min="0" step="1" placeholder="70000"></td><td class="muted">new</td></tr></table>' +
        '<div class="row" style="margin-top:4px"><a class="l" id="ostadd">+ Use an existing godown as a tank</a></div>' +
        '<h3 style="margin:14px 0 4px">Numbers</h3><div class="row" style="align-items:flex-end"><label>Kg per litre of oil<input id="oskpl" type="number" step="0.001" min="0.5" max="1.5" value="' + esc(SET.kg_per_l) + '" style="width:110px"></label>' +
        '<label>Fare on a vendor\'s bill: Rs per kg<input id="osfk" type="number" step="0.01" min="0" value="' + esc(SET.fare_kg) + '" style="width:110px"></label>' +
        '<label>Rs per tin / gallon carried<input id="osft" type="number" step="0.01" min="0" value="' + esc(SET.fare_tin) + '" style="width:110px"></label></div>' +
        '<p class="muted">The vehicle fare comes from Transport &gt; Vehicle fares (oil pays the kg rate, Rs 50 per 50 kg). New tins / gallons start at the Rs per tin above for every vehicle.</p>' +
        '<div class="row"><button type="button" id="ossave">Save oil setup</button></div><div id="osm"></div></div>';
      m.innerHTML = h;
      D.querySelectorAll('.osrm').forEach(function (a) { a.onclick = function () { keep(); var k = a.getAttribute('data-k'), id = +a.getAttribute('data-id'); S[k] = S[k].filter(function (x) { return x !== id; }); draw(); }; });
      D.querySelectorAll('.ostr').forEach(function (a) { a.onclick = function () { keep(); S.tanks.splice(+a.getAttribute('data-i'), 1); draw(); }; });
      $('ostadd').onclick = function () { keep(); var used = S.tanks.map(function (t) { return t.godown_id; }), g = SET.godowns.filter(function (x) { return used.indexOf(x.id) < 0; })[0]; if (g) { S.tanks.push({godown_id: g.id, capacity_l: 70000}); draw(); } };
      $('osq').oninput = function () {
        var q = val('osq').toLowerCase(), out = '';
        if (q.length >= 2) {
          out = SET.items.filter(function (it) { return it.label.toLowerCase().indexOf(q) >= 0 && S.oil.indexOf(it.id) < 0 && S.tin.indexOf(it.id) < 0; }).slice(0, 12).map(function (it) {
            return '<div style="padding:3px 0">' + esc(it.label) + ' <span class="muted">(' + esc(it.unit) + ', ' + esc(it.category) + ')</span>' +
              '<a class="l osadd" data-k="oil" data-id="' + it.id + '">add as oil</a><a class="l osadd" data-k="tin" data-id="' + it.id + '">add as tin / gallon</a></div>';
          }).join('') || '<span class="muted">No item found.</span>';
        }
        $('osres').innerHTML = out;
        D.querySelectorAll('.osadd').forEach(function (a) { a.onclick = function () { keep(); var k = a.getAttribute('data-k'), id = +a.getAttribute('data-id'); if (S[k].indexOf(id) < 0) S[k].push(id); if (k === 'tin') S.rate[id] = (lab[id] || {}).rate || ''; draw(); }; });
      };
      $('osstd').onclick = async function () {
        try { SET = await W.api('POST', '/api/oil/standard', {}); await conf(true); W.SCREENS.oilsetup().then(function () { msg($('osm'), SET.made && SET.made.length ? 'Made: ' + SET.made.join(', ') : 'The usual items were already there; they are set now.', true); }); }
        catch (e) { msg($('osm'), e.message); }
      };
      $('ossave').onclick = async function () {
        keep();
        var b = {oil_items: S.oil, tin_items: S.tin, tin_rates: S.rate, tanks: S.tanks, kg_per_l: val('oskpl'), fare_kg: val('osfk'), fare_tin: val('osft')};
        if (val('osnn')) b.new_tank = {name: val('osnn'), capacity_l: val('osnc')};
        $('ossave').disabled = true;
        try { SET = await W.api('POST', '/api/oil/setup', b); await conf(true); if (W.loadMasters) { try { await W.loadMasters(); } catch (x) {} } W.SCREENS.oilsetup().then(function () { msg($('osm'), 'Oil setup saved.', true); }); }
        catch (e) { $('ossave').disabled = false; msg($('osm'), e.message); }
      };
    }
    function keep() {
      D.querySelectorAll('.osrt').forEach(function (e) { S.rate[+e.getAttribute('data-id')] = e.value; });
      D.querySelectorAll('.ostg').forEach(function (e) { S.tanks[+e.getAttribute('data-i')].godown_id = +e.value; });
      D.querySelectorAll('.ostc').forEach(function (e) { S.tanks[+e.getAttribute('data-i')].capacity_l = e.value; });
      SET.kg_per_l = val('oskpl') || SET.kg_per_l; SET.fare_kg = val('osfk') || SET.fare_kg; SET.fare_tin = val('osft') || SET.fare_tin;
    }
    draw();
  };
})();
