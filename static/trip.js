/* Karvaan v9 - Mill Direct Trip screen, laid out like the agreed design.
   Item / Brand / Pack kg rows, full rate per 50 kg with cut, net per bag, amount and weight per row,
   party blocks with their own totals, a main store block that fills itself with what is left on the truck,
   truck freight, vehicle ledger and trip summary. The server checks and computes everything again. */
(function () {
  var W = window, D = document;
  if (!W.SCREENS || !W.SCREENS.trip) return;
  function $(id) { return D.getElementById(id); }
  function key(s) { return String(s == null ? '' : s).trim().toLowerCase(); }
  function n0(v) { v = +v; return isFinite(v) ? v : 0; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function esc(s) { return W.esc(String(s == null ? '' : s)); }
  function fm(v) { return W.fm(r2(v)); }
  function uniq(a) { var o = []; a.forEach(function (x) { if (o.indexOf(x) < 0) o.push(x); }); return o; }
  var ORDER = ['atta', 'maida', 'fine'];
  /* a mill whose credit days are locked (Parties > Lock credit days) always gives its own credit days on a trip; the server does the same */
  function lockCd() {
    var m = $('tm'), c = $('tcd'); if (!m || !c) return;
    var p = (W.PARTS || []).filter(function (x) { return String(x.id) === m.value; })[0], lk = p && +p.lock_credit ? (p.credit_days || 0) : undefined;
    if (lk != null) { c.value = lk; c.disabled = true; c.title = 'Locked for this mill'; }
    else { if (c.disabled && W.TRIP.status === 'draft' && p) c.value = p.credit_days || 0; c.disabled = W.TRIP.status !== 'draft'; c.title = ''; }   /* leaving a locked mill: take this mill's own credit days */
  }
  var OPEN = ['suji', 'bran'];   /* bought and sold at an open rate per bag: no full rate, no cut */
  function isOpen(it) { return !!it && OPEN.indexOf(key(it.name)) >= 0; }

  /* full rate of an item: its name must match a full-rate name; capital or small letters and spaces do not matter */
  W.frOf = function (it) {
    if (!it) return 0;
    var m = W.FR || {}, k = key(it.name);
    for (var n in m) if (key(n) === k) return +m[n] || 0;
    return 0;
  };
  function frName(k) { var m = W.FR || {}; for (var n in m) if (key(n) === k) return n; return ''; }
  function frNames() {
    var m = W.FR || {}, have = Object.keys(m), out = [];
    ORDER.forEach(function (k) { out.push(frName(k) || (k.charAt(0).toUpperCase() + k.slice(1))); });
    have.forEach(function (n) { if (ORDER.indexOf(key(n)) < 0) out.push(n); });
    return out;
  }
  function frVal(n) { var m = W.FR || {}; for (var x in m) if (key(x) === key(n)) return +m[x] || 0; return 0; }

  /* items a trip can use: goods with a bag weight and a full rate (plus any item already on this trip) */
  function pool() {
    var used = [];
    (W.TP || []).forEach(function (r) { if (r.item_id) used.push(+r.item_id); });
    (W.TBK || []).forEach(function (b) { b.rows.forEach(function (r) { if (r.item_id) used.push(+r.item_id); }); });
    return (W.ITEMS || []).filter(function (i) {
      return (i.active && i.weight_kg > 0 && i.category === 'Goods' && (W.frOf(i) > 0 || isOpen(i))) || used.indexOf(+i.id) >= 0;
    });
  }
  function bkey(i) { return key(i.brand) || '~'; }
  function syncPick(r) {
    var it = r.item_id ? W.itemOf(r.item_id) : null;
    if (it) { r.nm = key(it.name); r.br = bkey(it); r.pk = +it.weight_kg; }
    return r;
  }
  function resolve(r, p) {
    var c = p.filter(function (i) { return key(i.name) === r.nm; });
    var brands = uniq(c.map(bkey));
    if (brands.length === 1) r.br = brands[0];
    var c2 = c.filter(function (i) { return bkey(i) === r.br; });
    var packs = uniq(c2.map(function (i) { return +i.weight_kg; }));
    if (packs.length === 1) r.pk = packs[0];
    var it = c2.filter(function (i) { return +i.weight_kg === +r.pk; })[0];
    r.item_id = it ? it.id : '';
  }
  function opt(v, label, sel) { return '<option value="' + esc(v) + '"' + (String(v) === String(sel == null ? '' : sel) ? ' selected' : '') + '>' + esc(label) + '</option>'; }
  function pickCells(r, path, L, only) {
    var p = pool();
    if (only) p = p.filter(function (i) { return only.indexOf(+i.id) >= 0; });
    var names = uniq(p.map(function (i) { return key(i.name); })).sort(function (a, b) { var o = ['atta', 'maida', 'fine', 'bran', 'suji'], x = o.indexOf(a), y = o.indexOf(b); return (x < 0 ? 99 : x) - (y < 0 ? 99 : y); });
    var c = p.filter(function (i) { return key(i.name) === r.nm; });
    var brands = uniq(c.map(bkey));
    var c2 = c.filter(function (i) { return bkey(i) === r.br; });
    var packs = uniq(c2.map(function (i) { return +i.weight_kg; })).sort(function (a, b) { return a - b; });
    var dis = L ? ' disabled' : '';
    var bLow = r.nm && !r.br ? ' low' : '', pLow = r.nm && r.br && !r.pk ? ' low' : '';   /* point at the brand / pack still to choose */
    function nlab(k) { var it = p.filter(function (i) { return key(i.name) === k; })[0]; return frName(k) || (OPEN.indexOf(k) >= 0 ? k.charAt(0).toUpperCase() + k.slice(1) : (it ? it.name : k)); }
    function blab(k) { if (k === '~') return '(none)'; var it = c.filter(function (i) { return bkey(i) === k; })[0]; return it ? it.brand : k; }
    return '<td><select class="tp-s"' + dis + ' onchange="tpPick(\'' + path + '\',\'nm\',this.value)">' + opt('', 'Item', r.nm) + names.map(function (k) { return opt(k, nlab(k), r.nm); }).join('') + '</select></td>' +
      '<td><select class="tp-s' + bLow + '"' + dis + ' onchange="tpPick(\'' + path + '\',\'br\',this.value)">' + opt('', 'Brand', r.br) + brands.map(function (k) { return opt(k, blab(k), r.br); }).join('') + '</select></td>' +
      '<td><select class="tp-s' + pLow + '"' + dis + ' onchange="tpPick(\'' + path + '\',\'pk\',this.value)">' + opt('', 'kg', r.pk) + packs.map(function (k) { return opt(k, k, r.pk); }).join('') + '</select></td>';
  }
  function fixedCells(r) {
    var it = W.itemOf(r.item_id);
    return '<td>' + esc(it ? (frName(key(it.name)) || it.name) : '') + '</td><td>' + esc(it ? (it.brand || '') : '') + '</td><td>' + esc(it ? it.weight_kg : '') + '</td>';
  }

  /* ---------------- live maths (same formulas as the server) ---------------- */
  function prType() { var e = $('tpt'); return e ? e.value : W.TRIP.prate_type; }
  function frRate() { var e = $('tfr'); return e ? n0(e.value) : n0(W.TRIP.freight50); }
  function frApplied() { return prType() === 'Delivered' ? 0 : frRate(); }
  function calc(r, storeNet50) {
    var it = W.itemOf(r.item_id), w = it ? +it.weight_kg : 0, f = W.frOf(it), b = n0(r.bags), cut, net50;
    if (isOpen(it)) {   /* open rate per bag: no full rate, no cut */
      if (storeNet50 != null) f = storeNet50;
      else { var rb = n0(r.rate), n50 = w ? rb * 50 / w : 0; return {w: w, f: n50, kg: b * w, full: rb, cut: 0, net50: n50, net: rb, amt: b * rb, open: true}; }
    }
    if (storeNet50 != null) { net50 = storeNet50; cut = f - net50; } else { cut = n0(r.cut); net50 = f - cut; }
    return {w: w, f: f, kg: b * w, full: f * w / 50, cut: cut, net50: net50, net: net50 * w / 50, amt: b * w * net50 / 50};
  }
  /* until the pack is chosen, show the full and net rate per 50 kg (the rate depends only on the item) */
  function hint(r) {
    if (r.item_id || !r.nm) return null;
    var f = W.frOf({name: r.nm}); if (!f) return null;
    return {f: f, net50: f - n0(r.cut)};
  }
  function fullTxt(r, c) { var h = hint(r); return h ? fm(h.f) + '<small>per 50 kg</small>' : fm(c.full); }
  function netTxt(r, c) { var h = hint(r); return h ? '<b>' + fm(h.net50) + '</b><small>per 50 kg</small>' : '<b>' + fm(c.net) + '</b>'; }
  function cost50() {
    var m = {}, o = {};
    W.TP.forEach(function (r) { if (!r.item_id) return; var c = calc(r); var x = m[r.item_id] = m[r.item_id] || {kg: 0, amt: 0}; x.kg += c.kg; x.amt += c.amt; });
    for (var k in m) o[k] = m[k].kg ? m[k].amt * 50 / m[k].kg : 0;
    return o;
  }
  function purchaseIds() { return uniq(W.TP.filter(function (r) { return r.item_id; }).map(function (r) { return +r.item_id; })); }
  function storeRows() {
    var left = {}, order = [];
    W.TP.forEach(function (r) { if (!r.item_id) return; if (!(r.item_id in left)) { left[r.item_id] = 0; order.push(r.item_id); } left[r.item_id] += n0(r.bags); });
    W.TBK.forEach(function (b) { if (b.store) return; b.rows.forEach(function (r) { if (r.item_id && (r.item_id in left)) left[r.item_id] -= n0(r.bags); }); });
    return order.filter(function (id) { return left[id] > 0.0005; }).map(function (id) { return syncPick({item_id: id, bags: Math.round(left[id] * 1000) / 1000}); });
  }
  function totals() {
    var cs = cost50(), fa = frApplied(), t = {pkg: 0, pamt: 0, sales: 0, skg: 0, store: 0, storekg: 0, pfrt: 0, sfrt: 0, oversold: []};
    W.TP.forEach(function (r) { var c = calc(r); t.pkg += c.kg; t.pamt += c.amt; });
    var sold = {};
    W.TBK.forEach(function (b) {
      if (b.store) return;
      b.rows.forEach(function (r) { var c = calc(r); t.sales += c.amt; t.skg += c.kg; if (r.item_id) sold[r.item_id] = (sold[r.item_id] || 0) + n0(r.bags); if (b.rate_type === 'Delivered') t.pfrt += c.kg * fa / 50; });
    });
    storeRows().forEach(function (r) { var c = calc(r, (cs[r.item_id] || 0) + fa); t.store += c.amt; t.storekg += c.kg; t.sfrt += c.kg * fa / 50; });
    var have = {}; W.TP.forEach(function (r) { if (r.item_id) have[r.item_id] = (have[r.item_id] || 0) + n0(r.bags); });
    for (var id in sold) if (sold[id] > (have[id] || 0) + 0.0005) { var it = W.itemOf(id); t.oversold.push((it ? it.label : id) + ': ' + fm(sold[id]) + ' bags sold, ' + fm(have[id] || 0) + ' on the truck'); }
    t.gross = t.sales + t.store - t.pamt; t.trans = t.pfrt + t.sfrt; t.net = t.gross - t.trans;
    return t;
  }

  /* ---------------- state ---------------- */
  function buildState() {
    var T = W.TRIP;
    W.TP = T.purchase.length ? T.purchase.map(function (r) { return syncPick({item_id: r.item_id, bags: r.bags, cut: r.cut, rate: r.open ? r.rate_bag : null}); }) : [{cut: 450}];
    W.TBK = T.blocks.map(function (b) {
      return {id: b.id, store: b.store, party_id: b.party_id, rate_type: b.rate_type, credit_days: b.credit_days, saved: b.saved, saved_at: b.saved_at, errors: b.errors || [], warnings: b.warnings || [],
        rows: b.store ? [] : (b.rows.length ? b.rows.map(function (r) { return syncPick({item_id: r.item_id, bags: r.bags, cut: r.cut, rate: r.open ? r.rate_bag : null}); }) : [{cut: 350}])};
    });
    if (!W.TBK.some(function (b) { return b.store; })) W.TBK.push({store: true, rows: [], errors: [], saved: true});
  }
  function snapshot(except) {
    return {tp: W._tpDirty ? W.TP : null, bk: W.TBK.filter(function (b) { return !b.store && !b.saved && b !== except; })};
  }
  function restore(s) {
    if (s.tp) { W.TP = s.tp; W._tpDirty = true; }
    s.bk.forEach(function (lb) {
      if (lb.id) { for (var k = 0; k < W.TBK.length; k++) if (W.TBK[k].id === lb.id) { W.TBK[k] = lb; return; } }
      else W.TBK.splice(W.TBK.length - 1, 0, lb);
    });
  }
  function rowAt(path) { var a = path.split(':'); return a[0] === 'p' ? W.TP[+a[1]] : W.TBK[+a[1]].rows[+a[2]]; }
  function touched(path) { var a = path.split(':'); if (a[0] === 'p') W._tpDirty = true; else { W.TBK[+a[1]].saved = false; var s = $('bs' + a[1]); if (s) { s.textContent = 'Not saved'; s.className = 'pill'; } } }
  W.tpPick = function (path, f, v) {
    var r = rowAt(path); if (!r) return;
    r[f] = f === 'pk' ? (v === '' ? '' : +v) : v;
    if (f === 'nm') { r.br = ''; r.pk = ''; }
    if (f === 'br') r.pk = '';
    var p = pool();
    if (path.charAt(0) === 'b') { var ids = purchaseIds(); p = p.filter(function (i) { return ids.indexOf(+i.id) >= 0; }); }   /* sale rows: only what is on the truck, so a single brand or pack is picked by itself */
    resolve(r, p);
    touched(path);
    W.drawTP(); W.drawBK();
  };
  W.tpVal = function (path, f, v) { var r = rowAt(path); if (!r) return; r[f] = v; touched(path); tpNums(); };
  W.tpDel = function (path) {
    var a = path.split(':');
    if (a[0] === 'p') { if (W.TP.length > 1) W.TP.splice(+a[1], 1); else W.TP[0] = {cut: W.TP[0].cut}; W._tpDirty = true; }
    else { var b = W.TBK[+a[1]]; if (b.rows.length > 1) b.rows.splice(+a[2], 1); else b.rows[0] = {cut: b.rows[0].cut}; b.saved = false; }
    W.drawTP(); W.drawBK();
  };
  /* Enter on the last box of a row (cut, or rate for suji and bran): go to the next row, or open a new one. The cross is mouse only. */
  function focusRow(tbl, k) { var tr = tbl && tbl.rows[k + 1], s = tr && tr.querySelector('select'); if (s) s.focus(); }
  W.tpKey = function (e, path) {
    if (e.key !== 'Enter' || e.shiftKey || e.ctrlKey || e.altKey) return;
    e.preventDefault();
    var a = path.split(':');
    if (a[0] === 'p') {
      var i = +a[1];
      if (i >= W.TP.length - 1) { if (!W.TP[i].item_id) return; W.TP.push({cut: W.TP[i].cut}); W._tpDirty = true; W.drawTP(); W.drawBK(); }
      focusRow($('tpt2'), i + 1);
    } else {
      var bi = +a[1], j = +a[2], b = W.TBK[bi];
      if (j >= b.rows.length - 1) { if (!b.rows[j].item_id) return; b.rows.push({cut: b.rows[j].cut}); b.saved = false; W.drawBK(); }
      var card = D.querySelectorAll('#tbk > .card')[bi]; focusRow(card && card.querySelector('table'), j + 1);
    }
  };
  W.tpRefresh = function () { tpNums(); };
  W.tpAddParty = function () { W.TBK.splice(W.TBK.length - 1, 0, {party_id: '', rate_type: 'Delivered', rows: [{cut: 350}], errors: [], saved: false}); W.drawBK(); };
  W.tpAddRow = function (i) { var b = W.TBK[i], last = b.rows[b.rows.length - 1]; b.rows.push({cut: last ? last.cut : 350}); b.saved = false; W.drawBK(); };
  W.tpPopRow = function (i) { var b = W.TBK[i]; if (b.rows.length > 1) { b.rows.pop(); b.saved = false; W.drawBK(); } };

  /* ---------------- drawing ---------------- */
  var CSS = '<style id="trip9css">.trip9 table{width:100%;border-collapse:collapse}.trip9 th{font-size:12px;font-weight:600;color:var(--muted,#5b6877);text-align:left;padding:4px}' +
    '.trip9 td{padding:3px 4px;vertical-align:middle}.trip9 .tp-s{width:100%;min-width:70px}.trip9 input.tp-n{width:80px;text-align:right}' +
    '.trip9 .ro{background:var(--soft,#eef2f6);text-align:right;border-radius:6px;padding:6px 8px;white-space:nowrap}.trip9 .amt small{display:block;color:var(--muted,#5b6877);font-size:11px}' +
    '.trip9 .ro small{display:block;color:var(--muted,#5b6877);font-size:11px;font-weight:400}.trip9 .low{outline:2px solid var(--bad,#c0392b)}.trip9 .x{border:0;background:none;color:var(--bad,#c0392b);font-size:18px;cursor:pointer;padding:0 6px}' +
    '.trip9 .sumrow{display:flex;justify-content:space-between;padding:3px 0}.trip9 .sumrow.b{font-weight:700;border-top:1px solid var(--line,#d6dde5);margin-top:4px;padding-top:6px}' +
    '.trip9 .blk-h{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.trip9 .rates{display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end}.trip9 .rates label{font-size:12px}' +
    '.trip9 .rates input{width:90px}.trip9 .foot{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between}</style>';

  function statusText(T) {
    if (T.status !== 'draft') return T.status;
    var s = T.purchase_saved ? 'Purchase draft' : 'Draft';
    if (T.blocks_total != null) s += ' · ' + T.blocks_saved + ' of ' + T.blocks_total + ' sale blocks saved';
    return s;
  }

  /* v15y: the customer's own vehicle lifts the goods at the mill: no freight, no vehicle ledger */
  var OWN = 'PARTY\'S OWN VEHICLE';
  function ownId() { var p = (W.PARTS || []).filter(function (x) { return x.kind === 'transporter' && String(x.name).toUpperCase() === OWN; })[0]; return p ? String(p.id) : ''; }
  function isOwn(v) { v = String(v == null ? '' : v); return v === 'own' || (v !== '' && v === ownId()); }
  function vehOpts(sel) {
    var h = W.kOpts('transporter', sel);
    if (!ownId()) h += '<option value="own"' + (sel === 'own' ? ' selected' : '') + '>' + OWN + ' (customer\'s vehicle, no fare)</option>';
    return h;
  }
  W.tpVehOpts = vehOpts; W.tpIsOwn = isOwn;
  W.tpOwnVeh = function () { var v = $('tv'), l = $('tvnol'); if (v && l) l.style.display = isOwn(v.value) ? '' : 'none'; };
  W.drawTrip = function () { buildState(); render(); };
  function render() {
    var T = W.TRIP, L = T.status !== 'draft', dis = L ? ' disabled' : '', h = CSS + '<div class="trip9">';
    var frH = W._FRH || [], frFrom = frH.length ? frH[0].effective_from : '';
    h += '<h2>Mill direct trip ' + esc(T.number) + '</h2>';
    h += '<div class="card"><div class="row" style="align-items:flex-end">' +
      '<label>Date<input id="td" type="date" value="' + esc(T.date) + '"' + dis + '></label>' +
      '<label>Vehicle<select id="tv"' + dis + ' onchange="tpOwnVeh();TRIP_dirty();tpRefresh()">' + vehOpts(T.vehicle_id) + '</select></label>' +
      '<label id="tvnol"' + (isOwn(T.vehicle_id) ? '' : ' style="display:none"') + '>Customer\'s vehicle no.<input id="tvno" style="width:120px" placeholder="e.g. LES-1234" value="' + esc(T.vehicle_no || '') + '"' + dis + ' oninput="TRIP_dirty()"></label>' +
      '<label style="flex:1">Mill<select id="tm"' + dis + '>' + W.kOpts('supplier', T.mill_id) + '</select></label>' +
      '<label>Mill credit days<input id="tcd" type="number" style="width:80px" value="' + (T.mill_credit_days || 0) + '"' + dis + '></label>' +
      '<div><div class="muted" style="font-size:12px">Status</div><span class="pill ' + (T.status === 'posted' ? 'ok' : T.status === 'void' ? 'bad' : '') + '">' + esc(statusText(T)) + '</span></div></div>' +
      '<div class="rates" style="margin-top:8px"><div class="muted" style="font-size:12px;min-width:110px">Full rate / 50 kg' + (frFrom ? '<br>Effective ' + esc(frFrom) : '') + '</div>' +
      frNames().map(function (n) { return '<label>' + esc(n) + '<input value="' + fm(frVal(n)) + '" disabled></label>'; }).join('') + '</div>' +
      (!L && W.can('users') ? '<details style="margin-top:8px"><summary style="cursor:pointer"><b>Admin: update full rates</b></summary><div class="rates" style="margin-top:6px">' +
        frNames().map(function (n, i) { return '<label>' + esc(n) + '<input id="tfr' + i + '" data-n="' + esc(n) + '" type="number" value="' + frVal(n) + '"></label>'; }).join('') +
        '<label>Effective from<input id="tfre" type="date" value="' + esc(W.today()) + '" style="width:150px"></label><button id="tfrb" type="button">Save full rates</button></div>' +
        '<div id="tfrm"></div><p class="muted" style="margin:4px 0 0">Draft trips take the new rate at once. Their party blocks must be saved again. Posted trips do not change.</p></details>' : '') +
      '</div>';

    h += '<div class="card" style="border-top:4px solid var(--navy)"><div class="row" style="justify-content:space-between;align-items:center"><h2 style="font-size:17px;margin:0">PURCHASE</h2>' +
      '<label style="flex-direction:row;align-items:center;gap:6px">Rate type<select id="tpt"' + dis + ' onchange="TRIP_dirty();tpRefresh()">' +
      '<option' + (T.prate_type === 'Ex mill' ? ' selected' : '') + '>Ex mill</option><option' + (T.prate_type === 'Delivered' ? ' selected' : '') + '>Delivered</option></select></label></div>' +
      '<div style="overflow-x:auto"><table id="tpt2"></table></div><div id="tpsum" style="margin-top:6px"></div>' +
      (L ? '' : '<div class="row" style="margin-top:6px"><button class="sec2" type="button" onclick="TP.push({cut:(TP[TP.length-1]||{}).cut||450});TRIP_dirty();drawTP()">+ Item row</button>' +
        '<button class="sec2" type="button" onclick="if(TP.length>1){TP.pop();TRIP_dirty();drawTP();drawBK()}">&minus; Item row</button><button id="tps" type="button" style="flex:1">Save purchase as draft</button></div>') +
      '<div id="tpm"></div></div>';

    h += '<div class="card" style="border-top:4px solid var(--teal)"><h2 style="font-size:17px;color:var(--teal);margin:0">SALE</h2>' +
      '<p class="muted" style="margin:4px 0 8px">Add the sale when the driver brings the details. The trip stays a draft until the truck balance is zero. Whatever is left on the truck goes to the main store by itself.</p>' +
      '<div id="tbk"></div><div class="row" style="justify-content:space-between;align-items:center">' + (L ? '<span></span>' : '<button class="sec2" type="button" onclick="tpAddParty()">+ Add party</button>') +
      '<b id="tsalesum"></b></div></div>';

    h += '<div class="card"><div class="row" style="justify-content:space-between;align-items:center"><h3 style="margin:0">Truck freight</h3>' +
      '<label style="flex-direction:row;align-items:center;gap:6px">Rs per 50 kg, full load<input id="tfr" type="number" style="width:80px" value="' + esc(T.freight50) + '"' + dis + ' oninput="TRIP_dirty();tpRefresh()"></label></div>' +
      (L ? '' : '<p class="muted" style="margin:2px 0 6px">Freight and rate type are saved with the purchase.</p>') +
      '<div id="tveh"></div><h3 style="margin:12px 0 4px">Trip summary</h3><div id="tsum"></div></div>';

    h += '<div class="card" id="tfoot"></div><div id="tpm2"></div></div>';
    $('main').innerHTML = h;
    W.drawTP(); W.drawBK();
    if ($('tps')) $('tps').onclick = savePurchase;
    if ($('tfrb')) $('tfrb').onclick = saveRates;
    lockCd(); if ($('tm') && !L) $('tm').addEventListener('change', function () { lockCd(); W._tpDirty = true; });
  }
  W.TRIP_dirty = function () { W._tpDirty = true; };

  /* full and cut cells; open-rate items (suji, bran) get a rate per bag instead, and no cut */
  function rateCells(r, c, p, dis, fid, cid) {
    var num = ' min="0" step="any" onwheel="this.blur()" oninput="if(+this.value<0)this.value=0;tpVal(\'' + p + '\',\'';
    var kd = ' onkeydown="tpKey(event,\'' + p + '\')"';   /* Enter here opens the next row */
    if (isOpen(W.itemOf(r.item_id)) || (!r.item_id && OPEN.indexOf(r.nm) >= 0))
      return '<td><input class="tp-n" type="number"' + (cid ? ' id="' + cid + '"' : '') + ' placeholder="Rate / bag" title="Rate per bag" value="' + esc(r.rate == null ? '' : r.rate) + '"' + dis + kd + num + 'rate\',this.value)"></td><td class="ro">-</td>';
    return '<td class="ro" id="' + fid + '">' + fullTxt(r, c) + '</td>' +
      '<td><input class="tp-n"' + (cid ? ' id="' + cid + '"' : '') + ' type="number" value="' + esc(r.cut == null ? '' : r.cut) + '"' + dis + kd + num + 'cut\',this.value)"></td>';
  }
  function amtCell(id, c) { return '<td class="ro amt" id="' + id + '">Rs ' + fm(c.amt) + '<small>' + fm(c.kg) + ' kg</small></td>'; }
  W.drawTP = function () {
    var L = W.TRIP.status !== 'draft', dis = L ? ' disabled' : '';
    var h = '<tr><th style="width:15%">Item</th><th style="width:13%">Brand</th><th style="width:9%">Pack kg</th><th class="r">Bags</th><th class="r">Full / Rate</th><th class="r">Cut / 50</th><th class="r">Net</th><th class="r">Amount</th><th></th></tr>';
    W.TP.forEach(function (r, i) {
      var c = calc(r), p = 'p:' + i;
      h += '<tr>' + (L ? fixedCells(r) : pickCells(r, p, L)) +
        '<td><input class="tp-n" type="number" value="' + esc(r.bags == null ? '' : r.bags) + '"' + dis + ' min="0" step="any" onwheel="this.blur()" oninput="if(+this.value<0)this.value=0;tpVal(\'' + p + '\',\'bags\',this.value)"></td>' +
        rateCells(r, c, p, dis, 'tpf' + i, '') +

        '<td class="ro" id="tpn' + i + '">' + netTxt(r, c) + '</td>' + amtCell('tpa' + i, c) +
        '<td>' + (L ? '' : '<span class="x" role="button" title="Remove row (click with the mouse)" onclick="tpDel(\'' + p + '\')">&times;</span>') + '</td></tr>';
    });
    $('tpt2').innerHTML = h;
    tpNums();
  };
  function blockMin(b, cs, fa) {
    var add = b.store || b.rate_type === 'Delivered' ? fa : 0, seen = {}, parts = [];
    (b.store ? storeRows() : b.rows).forEach(function (r) {
      if (!r.item_id || seen[r.item_id]) return; seen[r.item_id] = 1;
      var it = W.itemOf(r.item_id); parts.push({label: it ? it.label : '', v: Math.ceil(((cs[r.item_id] || 0) + add) * 100) / 100});
    });
    var vals = uniq(parts.map(function (x) { return x.v; }));
    if (!parts.length) return '';
    if (vals.length === 1) return 'Rs ' + fm(vals[0]) + ' per 50 kg';
    return parts.map(function (x) { return esc(x.label) + ' Rs ' + fm(x.v); }).join(' · ') + ' per 50 kg';
  }
  W.drawBK = function () {
    var T = W.TRIP, L = T.status !== 'draft', dis = L ? ' disabled' : '', pids = purchaseIds(), h = '';
    W.TBK.forEach(function (b, i) {
      var hd = '<tr><th style="width:15%">Item</th><th style="width:13%">Brand</th><th style="width:9%">Pack kg</th><th class="r">Bags</th><th class="r">Full / Rate</th><th class="r">Cut / 50</th><th class="r">Net</th><th class="r">Amount</th><th></th></tr>';
      if (b.store) {
        h += '<div class="card" style="background:var(--warnbg)"><div class="blk-h"><b style="flex:1">Main store <span class="muted" style="font-weight:400">(auto transfer to godown)</span></b><b id="bh' + i + '"></b></div>' +
          '<div class="row" style="margin-top:6px"><label style="flex:1">Receiver name<input id="br' + i + '" value="' + esc(T.receiver || '') + '"' + dis + ' oninput="TBK[' + i + '].saved=false"></label>' +
          '<label>Godown<select id="bg' + i + '"' + dis + '>' + W.gdOpts(T.godown_id) + '</select></label>' +
          '<label style="flex:1">Remarks<input id="bm' + i + '" value="' + esc(T.remarks || '') + '"' + dis + ' placeholder="e.g. Unloaded in godown 1"></label></div>' +
          '<div style="overflow-x:auto"><table id="bst' + i + '">' + hd + '</table></div><div class="muted" id="bf' + i + '"></div>';
      } else {
        h += '<div class="card" style="background:var(--soft)"><div class="blk-h">' +
          '<select id="bp' + i + '" style="flex:1;min-width:160px"' + dis + ' onchange="TBK[' + i + '].party_id=this.value;var p=PARTS.filter(function(x){return x.id==this.value},this)[0];if(p){TBK[' + i + '].credit_days=p.credit_days;$(\'bc' + i + '\').value=p.credit_days}TBK[' + i + '].saved=false;tpRefresh()">' + W.custOpts(b.party_id) + '</select>' +
          '<select id="bt' + i + '"' + dis + ' onchange="TBK[' + i + '].rate_type=this.value;TBK[' + i + '].saved=false;tpRefresh()"><option' + (b.rate_type === 'Delivered' ? ' selected' : '') + '>Delivered</option><option' + (b.rate_type === 'Ex mill' ? ' selected' : '') + '>Ex mill</option></select>' +
          '<label style="flex-direction:row;align-items:center;gap:4px">Credit days<input id="bc' + i + '" type="number" style="width:60px" value="' + (b.credit_days == null ? '' : b.credit_days) + '"' + dis + ' oninput="TBK[' + i + '].credit_days=this.value;TBK[' + i + '].saved=false"></label>' +
          '<b id="bh' + i + '"></b>' +
          (L ? '' : '<button class="sec2" type="button" onclick="tpAddRow(' + i + ')">+ Row</button><button class="sec2" type="button" onclick="tpPopRow(' + i + ')">&minus; Row</button><button class="bad" type="button" onclick="rmBK(' + i + ')">Remove party</button>') +
          '</div><div style="overflow-x:auto"><table>' + hd;
        b.rows.forEach(function (r, j) {
          var c = calc(r), p = 'b:' + i + ':' + j;
          h += '<tr>' + (L ? fixedCells(r) : pickCells(r, p, L, pids)) +
            '<td><input class="tp-n" type="number" value="' + esc(r.bags == null ? '' : r.bags) + '"' + dis + ' min="0" step="any" onwheel="this.blur()" oninput="if(+this.value<0)this.value=0;tpVal(\'' + p + '\',\'bags\',this.value)"></td>' +
            rateCells(r, c, p, dis, 'bfu' + i + '_' + j, 'bcut' + i + '_' + j) +

            '<td class="ro" id="bn' + i + '_' + j + '">' + netTxt(r, c) + '</td>' + amtCell('ba' + i + '_' + j, c) +
            '<td>' + (L ? '' : '<span class="x" role="button" title="Remove row (click with the mouse)" onclick="tpDel(\'' + p + '\')">&times;</span>') + '</td></tr>';
        });
        h += '</table></div><div class="muted" id="bf' + i + '"></div>';
      }
      h += (b.errors && b.errors.length ? '<div class="msg e">' + b.errors.map(esc).join('<br>') + '</div>' : '') +
        (b.warnings && b.warnings.length ? '<div class="msg" style="background:#fff7ed;color:#9a3412;border:1px solid #fdba74"><b>Loss (below cost):</b><br>' + b.warnings.map(esc).join('<br>') + '</div>' : '') +
        (L ? '' : '<div class="row" style="margin-top:6px;justify-content:space-between;align-items:center"><span class="pill ' + (b.saved ? 'ok' : '') + '" id="bs' + i + '">' + (b.saved ? 'Draft saved ' + esc(b.saved_at || '') : 'Not saved') + '</span><button type="button" onclick="saveBK(' + i + ')">Save draft</button></div>') +
        '<div id="bmm' + i + '"></div></div>';
    });
    $('tbk').innerHTML = h;
    tpNums();
  };

  /* refresh every number without drawing the inputs again (the cursor stays where it is) */
  function tpNums() {
    if (!$('tpt2')) return;
    var T = W.TRIP, cs = cost50(), fa = frApplied(), veh = esc(T.vehicle || 'the vehicle'), vsel = $('tv');
    if (vsel && vsel.selectedIndex > 0) veh = esc(vsel.options[vsel.selectedIndex].text);
    W.TP.forEach(function (r, i) {
      var c = calc(r);
      if ($('tpn' + i)) { if ($('tpf' + i)) $('tpf' + i).innerHTML = fullTxt(r, c); $('tpn' + i).innerHTML = netTxt(r, c); $('tpa' + i).innerHTML = 'Rs ' + fm(c.amt) + '<small>' + fm(c.kg) + ' kg</small>'; }
    });
    var t = totals();
    if ($('tpsum')) $('tpsum').innerHTML = '<div class="sumrow"><span>Purchase weight ' + fm(t.pkg) + ' kg (' + fm(t.pkg / 1000) + ' ton)</span><b>Rs ' + fm(t.pamt) + '</b></div>' +
      '<div class="sumrow"><span>Average cost per 50 kg</span><b>Rs ' + fm(t.pkg ? t.pamt * 50 / t.pkg : 0) + '</b></div>';
    W.TBK.forEach(function (b, i) {
      var kg = 0, amt = 0;
      if (b.store) {
        var sr = storeRows(), net50s = {}, rowsH = '';
        sr.forEach(function (r) {
          var n50 = (cs[r.item_id] || 0) + fa, c = calc(r, n50); kg += c.kg; amt += c.amt; net50s[n50] = 1;
          rowsH += '<tr>' + fixedCells(r) + '<td class="ro">' + fm(r.bags) + '</td><td class="ro">' + fm(c.full) + '</td><td class="ro">' + fm(c.cut) + '</td><td class="ro"><b>' + fm(c.net) + '</b></td>' +
            '<td class="ro amt">Rs ' + fm(c.amt) + '<small>' + fm(c.kg) + ' kg</small></td><td></td></tr>';
        });
        var tb = $('bst' + i);
        if (tb) tb.innerHTML = tb.rows[0].outerHTML + (rowsH || '<tr><td colspan="9" class="muted">Nothing left on the truck.</td></tr>');
        var frt = kg * fa / 50;
        if ($('bf' + i)) $('bf' + i).innerHTML = kg ? 'Auto rate ' + blockMin(b, cs, fa) + ' (purchase rate' + (fa ? ' + freight' : '') + ').' + (fa ? ' Freight Rs ' + fm(frt) + ' credited to ' + veh + '.' : '') + ' Locked.' : '';
      } else {
        b.rows.forEach(function (r, j) {
          var c = calc(r); kg += c.kg; amt += c.amt;
          if ($('bn' + i + '_' + j)) { $('bn' + i + '_' + j).innerHTML = netTxt(r, c); if ($('bfu' + i + '_' + j)) $('bfu' + i + '_' + j).innerHTML = fullTxt(r, c); $('ba' + i + '_' + j).innerHTML = 'Rs ' + fm(c.amt) + '<small>' + fm(c.kg) + ' kg</small>'; }
          var add = b.rate_type === 'Delivered' ? fa : 0, low = r.item_id && c.kg && c.net50 + 0.0001 < Math.ceil(((cs[r.item_id] || 0) + add) * 100) / 100;
          var ci = $('bcut' + i + '_' + j); if (ci) { ci.className = 'tp-n' + (low ? ' low' : ''); ci.title = low ? (c.open ? 'Below cost: lowest rate per bag is ' + fm(Math.ceil(((cs[r.item_id] || 0) + add) * c.w / 50 * 100) / 100) : 'Below cost: highest cut is ' + fm(c.f - Math.ceil(((cs[r.item_id] || 0) + add) * 100) / 100)) : (c.open ? 'Rate per bag' : ''); }
        });
        var pf = b.rate_type === 'Delivered' ? kg * fa / 50 : 0, mn = blockMin(b, cs, fa);
        if ($('bf' + i)) $('bf' + i).innerHTML = (mn ? 'Minimum rate ' + mn + '. ' : '') + (b.rate_type === 'Delivered' ? (fa ? 'Freight Rs ' + fm(pf) + ' credited to ' + veh + '.' : '') : 'Ex mill: no freight.');
      }
      if ($('bh' + i)) $('bh' + i).textContent = fm(kg) + ' kg / Rs ' + fm(amt);
    });
    if ($('tsalesum')) $('tsalesum').textContent = 'Total sale weight ' + fm(t.skg + t.storekg) + ' kg (' + fm((t.skg + t.storekg) / 1000) + ' ton)';
    if ($('tveh')) $('tveh').innerHTML = isOwn(vsel ? vsel.value : T.vehicle_id) ? '<div class="card" style="background:var(--soft);margin:0"><b>Customer\'s own vehicle' +
      ($('tvno') && $('tvno').value ? ' (' + esc($('tvno').value) + ')' : '') + '</b><div class="muted">The customer\'s vehicle picked up the goods from the mill: no fare on this trip, nothing goes into any vehicle\'s ledger. Keep the party block on "Ex mill".</div></div>' :
      '<div class="card" style="background:var(--soft);margin:0"><div class="sumrow"><b>Vehicle ledger: ' + veh + '</b><b>Credit Rs ' + fm(t.trans) + '</b></div>' +
      '<div class="muted">Rs ' + fm(t.pfrt) + ' from delivered parties + Rs ' + fm(t.sfrt) + ' from main store, credited to the vehicle ledger</div></div>';
    if ($('tsum')) $('tsum').innerHTML = '<div class="sumrow"><span>Sales to parties</span><span>Rs ' + fm(t.sales) + '</span></div>' +
      '<div class="sumrow"><span>Godown stock (cost + freight)</span><span>Rs ' + fm(t.store) + '</span></div>' +
      '<div class="sumrow"><span>Purchase amount</span><span>&minus; Rs ' + fm(t.pamt) + '</span></div>' +
      '<div class="sumrow b"><span>Gross margin</span><span>Rs ' + fm(t.gross) + '</span></div>' +
      '<div class="sumrow"><span>Transportation (vehicle ledger credit)</span><span>&minus; Rs ' + fm(t.trans) + '</span></div>' +
      '<div class="sumrow b" style="color:' + (t.net < 0 ? 'var(--bad,#c0392b)' : 'var(--ok,#1e8449)') + '"><span>Net profit</span><span>Rs ' + fm(t.net) + '</span></div>';
    footer(t);
  }

  function dirty() { return W._tpDirty || W.TBK.some(function (b) { return !b.store && !b.saved && (b.id || b.rows.some(function (r) { return r.item_id && n0(r.bags); })); }); }
  function footer(t) {
    var T = W.TRIP, f = $('tfoot'); if (!f) return;
    if (T.status === 'posted' || T.status === 'void') {
      f.innerHTML = '<div class="foot"><span class="pill ' + (T.status === 'posted' ? 'ok' : 'bad') + '">Trip ' + esc(T.status) + '</span>' + (T.status === 'posted' ? '<div class="row">' +
        '<a href="/print/trip/' + T.id + '?print=1" target="_blank"><button class="sec2" type="button">Print trip invoice</button></a>' +
        '<a href="/print/trip/' + T.id + '?part=store&print=1" target="_blank"><button class="sec2" type="button">Print godown slip</button></a>' +
        '<button class="sec2" type="button" onclick="go(\'invlist\')">See the bills</button>' + (W.can('post') ? '<button class="sec2" type="button" id="tcvb">Change vehicle</button>' : '') +
        (W.can('void') ? '<button class="sec2" type="button" id="tedit">Edit trip</button><button class="bad" type="button" id="tvoid">Void trip</button>' : '') + '</div>' : '') + '</div><div id="tcvbox"></div>';
      if ($('tcvb')) $('tcvb').onclick = function () { tpVehBox(T); };
      if ($('tedit')) $('tedit').onclick = function () {
        if (!confirm('Edit ' + T.number + '?\n\nIts mill bill, party bills, godown stock and freight are reversed on the trip date (' + T.date + ') and the trip becomes a draft again with all its rows. ' +
          'Change what is wrong, save the drafts and Post again (the bills get new numbers).')) return;
        $('tedit').disabled = true;
        W.api('POST', '/api/trips/' + T.id + '/reopen').then(function (r) {
          if (r && r.pending) { W.msg($('tpm2'), r.message, true); return; }
          W.TRIP = r; W._tpDirty = false; W.drawTrip();
        }).catch(function (e) { $('tedit').disabled = false; W.msg($('tpm2'), e.message); });
      };
      if ($('tvoid')) $('tvoid').onclick = function () { if (confirm('Void the whole trip? Every bill and entry of this trip is reversed.')) W.api('POST', '/api/trips/' + T.id + '/void').then(function () { W.go('trip', String(T.id)); }).catch(function (e) { W.msg($('tpm2'), e.message); }); };
      return;
    }
    var left = t.pkg - t.skg - t.storekg, ready = T.can_post && !dirty() && !t.oversold.length;
    var why = [];
    if (dirty()) why.push('There are changes that are not saved yet. Save the purchase and the party drafts.');
    why = why.concat(t.oversold.map(function (x) { return 'Sold more than on the truck: ' + x; }));
    if (!dirty()) why = why.concat(T.reasons || []);
    f.style.background = ready ? 'var(--okbg,#e8f6ee)' : '';
    var loss = T.loss_warnings || [];
    f.innerHTML = (T.reopened ? '<div class="msg" style="background:#eff6ff;border:1px solid #93c5fd;margin:0 0 8px">This trip was posted and opened for editing: its old bills and entries are reversed. Change what is wrong, save the drafts and Post again.</div>' : '') +
      (loss.length ? '<div class="msg" style="background:#fff7ed;color:#9a3412;border:1px solid #fdba74;margin:0 0 8px"><b>Sold below cost (loss):</b><br>' + loss.map(esc).join('<br>') + '</div>' : '') +
      '<div class="foot"><span>' + (ready ? '<b style="color:var(--ok,#1e8449)">Truck balance is zero, trip closed</b>' : '<b>Not ready to post</b>') + '</span>' +
      '<b>' + fm(Math.max(left, 0)) + ' kg left</b><button id="tpost" type="button"' + (ready ? '' : ' disabled') + '>Post trip</button>' +
      (W.can('post') ? '<button class="bad" type="button" id="tdel">' + (T.reopened ? 'Cancel trip' : 'Delete draft') + '</button>' : '') + '</div>' +
      (ready ? '' : '<div class="muted" style="margin-top:6px">' + uniq(why).map(esc).join('<br>') + '</div>');
    if ($('tdel')) $('tdel').onclick = function () {
      if (!T.reopened) { W.tripDel(T.id, T.number); return; }
      if (!confirm('Cancel trip ' + T.number + '? It was posted before; its reversed bills stay for the record and the trip becomes void.')) return;
      W.api('POST', '/api/trips/' + T.id + '/delete').then(function () { W.go('trip', String(T.id)); }).catch(function (e) { W.msg($('tpm2'), e.message); });
    };
    if ($('tpost')) $('tpost').onclick = function () {
      if (!confirm((loss.length ? 'LOSS: ' + loss.length + ' row(s) are sold below cost.\n\n' : '') + 'Post this trip? Purchase, sales, godown stock and vehicle freight are posted together.')) return;
      W.api('POST', '/api/trips/' + T.id + '/post').then(function (r) { W.TRIP = r; W._tpDirty = false; W.drawTrip(); }).catch(function (e) { W.msg($('tpm2'), e.message); });
    };
  }

  /* v15y: mill gatepass box (stockplan.js) saves when it is left; Enter saves it too */
  document.addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.target && e.target.id === 'tgp') e.target.blur(); });

  /* v15y: wrong vehicle on a saved trip - change it (posted: the freight moves to the right vehicle's ledger, same date) */
  function tpVehBox(T) {
    var b = $('tcvbox'); if (!b) return;
    b.innerHTML = '<div class="card" style="margin-top:8px"><b>Change vehicle of ' + esc(T.number) + '</b> <span class="muted">(now: ' + esc(T.vehicle || '-') + (T.vehicle_no ? ' ' + esc(T.vehicle_no) : '') + ')</span>' +
      '<div class="row" style="align-items:flex-end;margin-top:6px"><label>Right vehicle<select id="tcv">' + vehOpts(T.vehicle_id) + '</select></label>' +
      '<label id="tcvnol"' + (isOwn(T.vehicle_id) ? '' : ' style="display:none"') + '>Customer\'s vehicle no.<input id="tcvno" style="width:120px" placeholder="e.g. LES-1234" value="' + esc(T.vehicle_no || '') + '"></label>' +
      '<button type="button" id="tcvs">Save vehicle</button><button class="sec2" type="button" id="tcvx">Cancel</button></div>' +
      '<div class="muted" style="margin-top:6px">' + (T.status === 'posted' && n0(T.freight_total) ? 'Freight Rs ' + fm(T.freight_total) + ' leaves the old vehicle\'s ledger and goes to the new one (same trip date). Bills, stock and profit do not change.' :
      'Only the vehicle of the trip changes.') + '</div><div id="tcvm"></div></div>';
    $('tcv').onchange = function () { $('tcvnol').style.display = isOwn($('tcv').value) ? '' : 'none'; };
    $('tcvx').onclick = function () { b.innerHTML = ''; };
    $('tcvs').onclick = function () {
      var vv = $('tcv').value, no = isOwn(vv) ? $('tcvno').value : '';
      if (!vv) { W.msg($('tcvm'), 'Choose the vehicle'); return; }
      var name = $('tcv').options[$('tcv').selectedIndex].text;
      if (!confirm('Change the vehicle of ' + T.number + ' to ' + name + (no ? ' (' + no + ')' : '') + '?')) return;
      $('tcvs').disabled = true;
      W.api('POST', '/api/trips/' + T.id + '/vehicle', {vehicle_id: vv, vehicle_no: no}).then(function (r) {
        if (r && r.pending) { W.msg($('tcvm'), r.message, true); return; }
        var done = function () { W.go('trip', String(T.id)); };
        if (typeof W.loadMasters === 'function') W.loadMasters().then(done, done); else done();
      }).catch(function (e) { $('tcvs').disabled = false; W.msg($('tcvm'), e.message); });
    };
  }

  W.tripDel = function (id, num) {                  // only a draft can be deleted; nothing of it is posted yet
    if (!confirm('Delete draft trip ' + num + '? Nothing of it is posted. Its purchase and party drafts are removed.')) return;
    W.api('POST', '/api/trips/' + id + '/delete').then(function () { W._tpDirty = false; W.go('trips'); }).catch(function (e) { alert(e.message); });
  };

  /* ---------------- saving ---------------- */
  function lineOut(r) { return {item_id: r.item_id, bags: r.bags, cut: r.cut, rate: r.rate}; }
  function savePurchase() {
    var body = {lines: W.TP.filter(function (r) { return r.item_id && n0(r.bags); }).map(lineOut), date: $('td').value, vehicle_id: $('tv').value, mill_id: $('tm').value,
      prate_type: $('tpt').value, freight50: n0($('tfr').value), mill_credit_days: n0($('tcd').value), vehicle_no: $('tvno') ? $('tvno').value : ''};
    $('tps').disabled = true;
    W.api('POST', '/api/trips/' + W.TRIP.id + '/purchase', body).then(function (r) {
      var s = snapshot(); s.tp = null; W.TRIP = r; W._tpDirty = false; buildState(); restore(s); render();
      var parties = W.TBK.filter(function (b) { return !b.store && b.id; }).length;
      W.msg($('tpm'), 'Purchase saved as draft: ' + fm(r.purchase_kg / 1000) + ' ton on the truck, Rs ' + fm(r.purchase_amount) + '. It is not posted to the mill account until the trip is posted.' +
        (parties ? ' Save each party draft again (the cost may have changed).' : ''), true);
    }).catch(function (e) { $('tps').disabled = false; W.msg($('tpm'), e.message); });
  }
  W.saveBK = function (i) {
    var b = W.TBK[i], body = {block_id: b.id || null, at: (W.pkNow ? W.pkNow() : new Date()).toTimeString().slice(0, 5)};
    if (b.store) { body.lines = []; body.receiver = $('br' + i).value; body.remarks = $('bm' + i).value; body.godown_id = $('bg' + i).value; }
    else { body.lines = b.rows.filter(function (r) { return r.item_id && n0(r.bags); }).map(lineOut); body.party_id = $('bp' + i).value; body.rate_type = $('bt' + i).value; body.credit_days = $('bc' + i).value; }
    W.api('POST', '/api/trips/' + W.TRIP.id + '/block', body).then(function (r) {
      var s = snapshot(b); W.TRIP = r; buildState(); restore(s); render();
    }).catch(function (e) { W.msg($('bmm' + i), e.message); });
  };
  W.rmBK = function (i) {
    var b = W.TBK[i];
    if (!b.id) { W.TBK.splice(i, 1); W.drawBK(); return; }
    if (!confirm('Remove this party from the trip? Its bags go back to the main store.')) return;
    W.api('POST', '/api/trips/' + W.TRIP.id + '/block/' + b.id + '/remove').then(function (r) { var s = snapshot(b); W.TRIP = r; buildState(); restore(s); render(); }).catch(function (e) { alert(e.message); });
  };
  function saveRates() {
    var r = {};
    frNames().forEach(function (n, i) { var e = $('tfr' + i); if (!e) return; var v = n0(e.value); if (v !== frVal(n)) r[n] = v; });
    if (!Object.keys(r).length) { W.msg($('tfrm'), 'Nothing changed'); return; }
    W.api('POST', '/api/fullrates', {rates: r, effective_from: $('tfre').value}).then(function () { W.go('trip', String(W.TRIP.id)); })
      .catch(function (e) { W.msg($('tfrm'), e.message); });
  }

  /* ---------------- screen ---------------- */
  var _trip = W.SCREENS.trip;
  W.SCREENS.trip = async function (id) {
    if (!id) {                                   /* v15y: new trip - the customer's own vehicle too, with its number */
      var res = await _trip.apply(this, arguments);
      var nv = $('nv'), nb = $('nb');
      if (nv && nb) {
        nv.innerHTML = vehOpts('');
        nv.parentNode.insertAdjacentHTML('afterend', '<label id="nvnol" style="display:none">Customer\'s vehicle no.<input id="nvno" style="width:120px" placeholder="e.g. LES-1234"></label>');
        nv.onchange = function () { $('nvnol').style.display = isOwn(nv.value) ? '' : 'none'; };
        nb.onclick = function () {
          W.api('POST', '/api/trips', {date: $('nd').value, vehicle_id: nv.value, vehicle_no: $('nvno') ? $('nvno').value : '', mill_id: $('nm').value, prate_type: $('npt').value,
            freight50: n0($('nf').value), godown_id: $('ng').value}).then(async function (r) { try { await W.loadMasters(true); } catch (e) {} W.go('trip', String(r.id)); })
            .catch(function (e) { W.msg($('nm2'), e.message); });
        };
      }
      return res;
    }
    await W.loadMasters();
    try { var fr = await W.api('GET', '/api/fullrates'); W.FR = fr.current || {}; W._FRH = fr.history || []; } catch (e) { W._FRH = []; }
    W.TRIP = await W.api('GET', '/api/trips/' + id);
    W._tpDirty = false;
    W.drawTrip();
  };
  if (W.CUR && W.CUR[0] === 'trip' && W.CUR[1] && W.TRIP && $('main')) { try { W.SCREENS.trip(W.CUR[1]); } catch (e) {} }

  /* v15y: trips list - customers, weight, sale, transport, profit, with totals; drafts / posted / all, dates */
  var TL = {status: 'draft', from: '', to: ''};
  W.SCREENS.trips = async function () {
    $('main').innerHTML = '<h2>Mill direct trips</h2><div class="card"><div class="row noprint" style="align-items:flex-end;flex-wrap:wrap;gap:8px">' +
      (W.can('post') ? '<button type="button" onclick="go(\'trip\')">New trip</button>' : '') +
      '<label>Show<select id="tls"><option value="draft">Drafts</option><option value="posted">Posted</option><option value="void">Void</option><option value="">All</option></select></label>' +
      '<label>From<input id="tlf" type="date" value="' + esc(TL.from) + '"></label><label>To<input id="tlt" type="date" value="' + esc(TL.to) + '"></label>' +
      '<button type="button" id="tlg">Show</button></div><div id="tlr"><p class="muted">Loading...</p></div></div>';
    $('tls').value = TL.status;
    function go() { TL.status = $('tls').value; TL.from = $('tlf').value; TL.to = $('tlt').value; return run(); }
    $('tlg').onclick = go; $('tls').onchange = go;
    async function run() {
      var rows;
      try { rows = await W.api('GET', '/api/trips?status=' + encodeURIComponent(TL.status) + '&from=' + TL.from + '&to=' + TL.to); }
      catch (e) { W.msg($('tlr'), e.message); return; }
      var T = {kg: 0, sold: 0, left: 0, sale: 0, pur: 0, frt: 0, net: 0}, NV = 0;
      if (!D.getElementById('tlvcss')) {                 /* v17pw3: a void trip is shown dim and is not in the totals */
        var vs = D.createElement('style'); vs.id = 'tlvcss';
        vs.textContent = 'tr.tl-void td{opacity:.45;background:#f4f4f5;text-decoration:line-through}tr.tl-void td:nth-child(3){text-decoration:none}';
        D.head.appendChild(vs);
      }
      rows.forEach(function (r) { r._cls = r.status === 'void' ? 'tl-void' : ''; if (r.status === 'void') { NV++; return; } T.kg += +r.purchase_kg || 0; T.sold += +r.sold_kg || 0; T.left += +r.balance_kg || 0; T.sale += +r.sale || 0; T.pur += +r.purchase_amount || 0; T.frt += +r.freight || 0; T.net += +r.net_profit || 0; });
      var cols = [{h: 'Trip', raw: 1, f: function (r) { return '<a class="l" onclick="go(\'trip\',\'' + r.id + '\')">' + esc(r.number) + '</a>'; }, csv: function (r) { return r.number; }},
        {h: 'Date', k: 'date'}, {h: 'Status', raw: 1, f: function (r) { return '<span class="pill ' + (r.status === 'posted' ? 'ok' : r.status === 'void' ? 'bad' : '') + '">' + esc(r.status) + '</span>' +
          (r.status === 'draft' && r.reasons && r.reasons.length ? '<div class="muted" style="font-size:11px;max-width:220px">' + esc(r.reasons[0]) + '</div>' : ''); }, csv: function (r) { return r.status; }},
        {h: 'Customer', raw: 1, f: function (r) { return r.customers.length ? '<b>' + esc(r.customers.join(', ')) + '</b>' : '<span class="muted">no party yet</span>'; }, csv: function (r) { return r.customer; }},
        {h: 'Mill', k: 'mill'},
        {h: 'Mill gatepass', raw: 1, f: function (r) { return r.gatepass ? esc(r.gatepass) : (r.status === 'void' ? '' : '<span class="pill bad">No gatepass</span>'); }, csv: function (r) { return r.gatepass || ''; }},
        {h: 'Vehicle', raw: 1, f: function (r) { return esc(r.own_vehicle ? 'Customer\'s vehicle' : r.vehicle) + (r.vehicle_no ? ' <small>(' + esc(r.vehicle_no) + ')</small>' : ''); }, csv: function (r) { return (r.own_vehicle ? 'Customer vehicle' : r.vehicle) + (r.vehicle_no ? ' ' + r.vehicle_no : ''); }},
        {h: 'Weight kg', r: 1, f: function (r) { return fm(r.purchase_kg); }, csv: function (r) { return r.purchase_kg; }},
        {h: 'Sold kg', r: 1, f: function (r) { return fm(r.sold_kg); }, csv: function (r) { return r.sold_kg; }},
        {h: 'Left on truck kg', r: 1, f: function (r) { return fm(r.balance_kg); }, csv: function (r) { return r.balance_kg; }},
        {h: 'Purchase Rs', r: 1, f: function (r) { return fm(r.purchase_amount); }, csv: function (r) { return r.purchase_amount; }},
        {h: 'Sale Rs', r: 1, f: function (r) { return fm(r.sale); }, csv: function (r) { return r.sale; }},
        {h: 'Transport Rs', r: 1, f: function (r) { return fm(r.freight); }, csv: function (r) { return r.freight; }},
        {h: 'Net profit Rs', r: 1, raw: 1, f: function (r) { return '<b style="color:' + (r.net_profit < 0 ? 'var(--bad,#c0392b)' : 'var(--ok,#1e8449)') + '">' + fm(r.net_profit) + '</b>'; }, csv: function (r) { return r.net_profit; }},
        {h: '', raw: 1, f: function (r) { return r.status === 'draft' && W.can('post') && W.tripDel ? '<a class="l" style="color:var(--bad,#c0392b)" onclick="tripDel(' + r.id + ',\'' + esc(r.number) + '\')">Delete draft</a>' : ''; }, csv: function () { return ''; }}];
      var nogp = rows.filter(function (r) { return r.status !== 'void' && !r.gatepass; }).length;
      var foot = ['TOTAL (' + (rows.length - NV) + ' trips' + (NV ? ', ' + NV + ' void, not in the total' : '') + ')', '', '', '', '', '', '', fm(T.kg), fm(T.sold), fm(T.left), fm(T.pur), fm(T.sale), fm(T.frt), fm(T.net), ''];
      $('tlr').innerHTML = '<div class="row" style="gap:14px;flex-wrap:wrap;margin:6px 0 10px"><span>Trips <b>' + (rows.length - NV) + '</b>' + (NV ? ' <span class="muted">(+' + NV + ' void, not in the total)</span>' : '') + '</span><span>Weight <b>' + fm(T.kg) + ' kg</b> (' + fm(T.kg / 1000) + ' ton)</span>' +
        (nogp ? '<span style="color:var(--bad,#c0392b)">No mill gatepass: <b>' + nogp + '</b> trips</span>' : '') + '<span>Sale <b>Rs ' + fm(T.sale) + '</b></span><span>Transport <b>Rs ' + fm(T.frt) + '</b></span><span>Net profit <b style="color:' + (T.net < 0 ? 'var(--bad,#c0392b)' : 'var(--ok,#1e8449)') + '">Rs ' + fm(T.net) + '</b></span></div>' +
        (rows.length ? W.table(cols, rows, {foot: foot}) + W.tools('trips.csv', cols, rows) : '<p class="muted">No trips here.</p>');
    }
    await run();
  };
})();
