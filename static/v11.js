/* Karvaan v11 - purchase orders (P.O.) and GRN against P.O., vehicle fares (fixed kiraya per product), mill trip freight
   locked to the fare list, purchaser / accounts IDs, purchase TP analysis, price and stock inquiry. The server checks everything again. */
(function () {
  var W = window, D = document;
  if (!W.SCREENS) return;
  function $(id) { return D.getElementById(id); }
  function esc(s) { return W.esc(String(s == null ? '' : s)); }
  function n0(x) { x = +x; return isFinite(x) ? x : 0; }
  function f2(v) { return (Math.round(n0(v) * 100) / 100).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function fq(v) { return W.fm(Math.round(n0(v) * 1000) / 1000); }
  function get(u) { return W.api('GET', u, 0, 0, 0, 1); }
  function role() { return (W.ME && W.ME.role) || ''; }
  function say(el, t, ok) { if (el) el.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + t + '</div>'; }
  function vehOpts(sel, none) {
    return '<option value="">' + esc(none || 'No vehicle') + '</option>' + (W.PARTS || []).filter(function (p) { return p.kind === 'transporter'; }).map(function (p) {
      return '<option value="' + p.id + '"' + (String(p.id) === String(sel) ? ' selected' : '') + '>' + esc(p.name) + '</option>'; }).join('');
  }
  function pill(st) {
    var c = {'Pending': 'background:#fff7d6;color:#92400e', 'Partially Received': 'background:#e0ecff;color:#1e40af', 'Completed': 'background:#e7f6ec;color:#166534',
      'Closed': 'background:#eef2f7;color:#334155', 'Cancelled': 'background:#fde8e8;color:#991b1b'}[st] || '';
    return '<span class="pill" style="' + c + '">' + esc(st) + '</span>';
  }

  /* ---------------- menu ---------------- */
  var MN = W.MENU;
  function grp(k) { return (Array.isArray(MN) ? MN : []).filter(function (g) { return g.k === k; })[0]; }
  function has(g, scr) { return g.items.some(function (x) { return x[1] === scr; }); }
  var pur = grp('pur');
  if (pur && !has(pur, 'po')) {
    var at = pur.items.findIndex(function (x) { return x[1] === 'doc' && x[2] === 'PR'; });
    pur.items.splice(at + 1, 0, ['sec', 'Purchase orders'], ['New purchase order (P.O.)', 'po', '', 'purchase'], ['Purchase orders list', 'polist', '', 'view'],
      ['sec', 'Purchase tools'], ['Purchase TP analysis', 'tpana', '', 'purchase'], ['Price and stock inquiry', 'inquiry', '', 'view']);
  }
  var trs = grp('trans');
  if (trs && !has(trs, 'fares')) trs.items.splice(1, 0, ['Vehicle fares (fixed kiraya)', 'fares', '', 'view']);
  var stk = grp('stk');
  // v11f: everything is bought through the purchase invoice; the GRN screens are taken off the menu (two ways confused people)
  if (stk) stk.items = stk.items.filter(function (x) { return x[1] !== 'grn' && x[1] !== 'grnlist' && !(x[1] === 'polist' && x[2] === 'receive'); });
  if (stk) stk.items = stk.items.filter(function (x, i, a) { return x[0] !== 'sec' || (a[i + 1] && a[i + 1][0] !== 'sec'); });   // no empty headings
  if (pur && !pur.items.some(function (x) { return x[1] === 'polist' && x[2] === 'receive'; })) {
    var pl = pur.items.findIndex(function (x) { return x[1] === 'polist' && !x[2]; });
    if (pl >= 0) pur.items.splice(pl + 1, 0, ['Purchase invoice against P.O.', 'polist', 'receive', 'post']);
  }
  if (pur && !has(pur, 'companies')) {
    var ii = pur.items.findIndex(function (x) { return x[1] === 'items' && x[2] === 'Goods'; });
    pur.items.splice(ii + 1, 0, ['Companies and products', 'companies', '', 'view']);
    var ti = pur.items.findIndex(function (x) { return x[1] === 'tpana'; });
    pur.items.splice(ti < 0 ? pur.items.length : ti, 0, ['Purchase report (company / brand / packing)', 'purrep', 'purchase', 'purchase']);
  }
  var sal = grp('sal');
  if (sal && !has(sal, 'purrep')) sal.items.push(['Sale report (company / brand / packing)', 'purrep', 'sale', 'reports']);
  var rep = grp('rep');
  if (rep && !has(rep, 'purrep')) {
    var ri = rep.items.findIndex(function (x) { return x[1] === 'invlist' && x[2] === 'PI'; });
    rep.items.splice(ri + 1, 0, ['Purchase report (company wise)', 'purrep', 'purchase', 'purchase'], ['Sale report (company wise)', 'purrep', 'sale', 'reports']);
  }
  if (stk && !has(stk, 'companies')) stk.items.push(['Companies and products', 'companies', '', 'view']);
  var pur0 = grp('pur');                          // v12o: the purchaser adds vendors from the Purchase menu (Accounts is hidden for him)
  if (pur0 && !pur0.items.some(function (x) { return x[1] === 'parties' && x[2] === 'supplier'; })) {
    var pri = pur0.items.findIndex(function (x) { return x[1] === 'doc' && x[2] === 'PR'; });
    pur0.items.splice(pri < 0 ? pur0.items.length : pri + 1, 0, ['Vendors (suppliers)', 'parties', 'supplier', 'master']);
  }
  var _parties0 = W.SCREENS.parties;
  if (_parties0) W.SCREENS.parties = async function (kind) {
    var r = await _parties0.apply(this, arguments);
    if (kind && $('pk') && [].some.call($('pk').options, function (o) { return o.value === kind; })) $('pk').value = kind;     // Add party: the kind of the list shown
    return r;
  };
  function hideFor() {
    var r = role(), hide = [];
    if (r === 'purchaser') hide = ['g_cash', 'g_dash', 'grp_jv', 'grp_acc', 'grp_sal', 'grp_ctr', 'grp_trip', 'grp_trans', 'grp_rep', 'grp_pos', 'grp_tool', 'grp_pay', 'n_transfer_'];
    if (r === 'accounts') hide = ['grp_pur', 'grp_sal', 'grp_ctr', 'grp_trip', 'grp_stk', 'grp_pos'];
    hide.forEach(function (id) { var el = $(id); if (el) el.style.display = 'none'; });
    if (r === 'purchaser') setTimeout(function () { if (W.CUR && (W.CUR[0] === 'parties' || W.CUR[0] === 'dash')) W.go('polist'); }, 0);
  }
  if (typeof W.shell === 'function') { var _sh = W.shell; W.shell = function () { var x = _sh.apply(this, arguments); hideFor(); return x; }; }

  /* ---------------- vehicle and P.O. fields sent with the old screens ---------------- */
  var _api = W.api, ICACHE = null;
  W.api = function (m, u, b) {
    if (m === 'POST' && b && u === '/api/grns' && $('gveh') && $('gveh').value) b.vehicle_id = $('gveh').value;
    if (m === 'POST' && b && u === '/api/invoices' && b.type === 'SI' && $('dveh') && $('dveh').value) { b.vehicle_id = $('dveh').value; b.fare_payer = $('dfp') ? $('dfp').value : 'us'; }
    if (m === 'POST' && b && u === '/api/items' && $('icmp')) {   // Items screen: company and packing
      if ($('icmp').value === '' && (b.category || 'Goods') === 'Goods') return Promise.reject(new Error('Choose the company, or "No company / other". A new company is added in Purchase > Companies and products.'));
      b.company_id = +$('icmp').value || null; b.packing = $('ipk') ? $('ipk').value : '';
    }
    if (m === 'GET' && u === '/api/items') {   // the full product list is fetched again only when something in it changed
      var self = this, args = arguments;
      return _api.call(self, 'GET', '/api/items-version', 0, 0, 0, 1).then(function (r) {
        if (ICACHE && r && ICACHE.v === r.v) return ICACHE.d;
        return _api.apply(self, args).then(function (d) { if (r && r.v && Array.isArray(d)) ICACHE = {v: r.v, d: d}; return d; });   // v15d: a half-downloaded list is never kept
      }, function () { return _api.apply(self, args); });
    }
    return _api.apply(this, arguments);
  };

  /* ---------------- sale invoice: delivery vehicle ---------------- */
  var _doc = W.SCREENS.doc;
  W.SCREENS.doc = async function (t) {
    var r = await _doc.apply(this, arguments);
    if (t === 'SI' && W.DT === 'SI' && $('dp') && !$('dveh')) {
      var row = $('dp').closest('.row');
      if (row) row.insertAdjacentHTML('beforeend', '<label>Delivery vehicle<select id="dveh">' + vehOpts('', '-- Gaadi chunein (zaroori) --').replace('</option>', '</option><option value="own">Customer khud le gaya (apni gaadi)</option>') + '</select></label>' +
        '<label>Delivery fare paid by<select id="dfp"><option value="us">We pay (freight expense)</option><option value="customer">Customer pays</option></select></label>');
    }
    return r;
  };

  /* ---------------- mill trip freight: locked, comes from the fare list ---------------- */
  function lockTrip() {
    ['tfr', 'tf', 'nf'].forEach(function (id) {
      var el = $(id); if (!el || el.tagName !== 'INPUT' || el.dataset.lock) return;      // v12p: not the godown list of Godown transfer (same id)
      el.dataset.lock = '1'; el.readOnly = true; el.tabIndex = -1; el.style.background = '#f1f5fa';
      el.title = 'Set in Transport > Vehicle fares. It cannot be changed here.';
      el.insertAdjacentHTML('afterend', '<small class="muted" style="display:block">Locked: from Transport &gt; Vehicle fares</small>');
      if (id === 'nf') {
        var nv = $('nv');
        var upd = function () {
          if (!nv || !nv.value) { el.value = ''; return; }
          get('/api/fares/trip?vehicle_id=' + encodeURIComponent(nv.value)).then(function (r) {
            el.value = r.rate50 == null ? '' : r.rate50;
            if (r.rate50 == null && $('nm2')) say($('nm2'), 'Trip freight for this vehicle is not set. Set it in Transport &gt; Vehicle fares first.');
          }).catch(function () {});
        };
        if (nv) nv.addEventListener('change', upd); upd();
      }
    });
  }
  try { new MutationObserver(lockTrip).observe(D.body, {childList: true, subtree: true}); } catch (x) {}

  /* ---------------- new purchase order ---------------- */
  var PO = {rows: [{}], info: {}};
  function poKey(r) { return r.item_id + '_' + ($('pov') ? $('pov').value : ''); }
  function poDraw() {
    var h = '<tr><th>S.No</th><th>Barcode</th><th style="min-width:230px">Item</th><th class="r">Qty</th><th class="r">Cost price (agreed)</th><th class="r">Amount</th>' +
      '<th class="r">Last purchase TP</th><th class="r">Sale price</th><th class="r">Stock in hand</th><th></th></tr>';
    PO.rows.forEach(function (r, i) {
      var last = i === PO.rows.length - 1 ? ' data-addrow="poAddAt" data-i="' + i + '"' : '';
      h += '<tr><td>' + (i + 1) + '</td><td><input id="pqbc' + i + '" style="width:130px" placeholder="Scan barcode" autocomplete="off" value="' + esc(r.bc || '') + '" onkeydown="poBar(' + i + ',event,this)"></td>' +
        '<td>' + W.itemPick(r.item_id, 'poPick(' + i + ',this)') + '</td>' +
        '<td><input id="pqq' + i + '" class="r" type="number" min="0" step="any" style="width:90px" value="' + esc(r.qty || '') + '" oninput="poSet(' + i + ',\'qty\',this.value)"></td>' +
        '<td><input id="pqr' + i + '" class="r" type="number" min="0" step="any" style="width:100px" value="' + esc(r.rate || '') + '" oninput="poSet(' + i + ',\'rate\',this.value)"' + last + '></td>' +
        '<td class="r" id="pqa' + i + '"></td><td class="r" id="pqt' + i + '"></td><td class="r" id="pqs' + i + '"></td><td class="r" id="pqk' + i + '"></td>' +
        '<td><a class="l" onclick="poDel(' + i + ')">remove</a></td></tr>';
    });
    $('pot').innerHTML = h; poTot();
  }
  function poTot() {
    var q = 0, a = 0;
    PO.rows.forEach(function (r, i) {
      var amt = n0(r.qty) * n0(r.rate), inf = r.item_id ? PO.info[poKey(r)] : null, it = r.item_id ? W.itemOf(r.item_id) : null;
      if (r.item_id) { q += n0(r.qty); a += amt; }
      if ($('pqa' + i)) $('pqa' + i).textContent = r.item_id ? f2(amt) : '';
      if ($('pqt' + i)) $('pqt' + i).innerHTML = inf ? (inf.last_tp ? f2(inf.last_tp) + '<small class="muted" style="display:block">' + esc(inf.last_date) + '</small>' : '-') : '';
      if ($('pqs' + i)) $('pqs' + i).textContent = it ? f2(inf ? inf.sale_price : it.sale_price) : '';
      if ($('pqk' + i)) $('pqk' + i).textContent = it ? fq(inf ? inf.stock : it.on_hand) : '';
    });
    $('potot').textContent = 'Items ' + PO.rows.filter(function (r) { return r.item_id; }).length + ' · Quantity ' + fq(q) + ' · Order value Rs ' + f2(a);
  }
  function poInfo(i) {
    var r = PO.rows[i]; if (!r || !r.item_id) return;
    var k = poKey(r), pv = $('pov') ? $('pov').value : '';
    get('/api/purchase/item-info?item_id=' + r.item_id + (pv ? '&party_id=' + pv : '')).then(function (inf) {
      PO.info[k] = inf;
      var vd = inf.vendor;
      if (!r.rate && vd && vd.found) { r.rate = vd.cost_price; var e1 = $('pqr' + i); if (e1) e1.value = r.rate; }
      poTot();
    }).catch(function () {});
  }
  function poSetItem(i, it) {
    var r = PO.rows[i]; if (!r) return;
    if (!it) { r.item_id = ''; poDraw(); return; }
    var same = String(r.item_id) === String(it.id);
    r.item_id = it.id; r.bc = it.barcode || ''; if (!same) r.rate = '';
    poDraw(); var q = $('pqq' + i); if (q) { q.focus(); try { q.select(); } catch (x) {} }
    poInfo(i);
  }
  W.poBar = function (i, e, el) {
    if (e.key !== 'Enter') return; e.preventDefault();
    var v = el.value.trim(), pk = el.closest('tr').querySelector('.ipick');
    if (!v) { if (pk) pk.focus(); return; }
    var it = W.findItem(v);
    if (!it) { say($('pom'), 'No item has barcode "' + esc(v) + '". Type the item name, or add the item first (Items).'); if (pk) pk.focus(); return; }
    poSetItem(i, it);
  };
  W.poPick = function (i, el) { var it = W.findItem(el.value); if (!it && el.value.trim()) { say($('pom'), 'No single item matches "' + esc(el.value) + '".'); return; } poSetItem(i, it); };
  W.poSet = function (i, f, v) { if (PO.rows[i]) { PO.rows[i][f] = v; poTot(); } };
  W.poDel = function (i) { PO.rows.splice(i, 1); if (!PO.rows.length) PO.rows.push({}); poDraw(); };
  W.poAdd = function () { PO.rows.push({}); poDraw(); var b = $('pqbc' + (PO.rows.length - 1)); if (b) b.focus(); };
  W.poAddAt = function (i) { if (!PO.rows[i] || !PO.rows[i].item_id) return false; if (i === PO.rows.length - 1) PO.rows.push({}); poDraw(); var b = $('pqbc' + (i + 1)); if (b) b.focus(); return true; };
  async function poSave() {
    var lines = PO.rows.filter(function (r) { return r.item_id; }).map(function (r) { return {item_id: +r.item_id, qty: n0(r.qty), rate: n0(r.rate)}; });
    if (!$('pov').value) return say($('pom'), 'Choose the vendor');
    if (!lines.length) return say($('pom'), 'Add at least one item');
    $('pos').disabled = true;
    try {
      var r = await W.api('POST', '/api/po', {date: $('pod').value, party_id: $('pov').value, godown_id: $('pog').value, deliver_by: $('pob').value, note: $('pon').value, lines: lines});
      say($('pom'), 'Saved ' + esc(r.number) + ' (Rs ' + f2(r.total) + '). <a class="l" href="/print/po/' + r.id + '?print=1" target="_blank">Print for the vendor</a> &middot; ' +
        '<a class="l" onclick="go(\'polist\')">Purchase orders list</a> &middot; <a class="l" onclick="go(\'po\')">New</a>', true);
    } catch (e) { $('pos').disabled = false; say($('pom'), esc(e.message)); }
  }
  W.poDraftGet = function () { return $('pot') ? {rows: PO.rows.map(function (r) { return {item_id: r.item_id, bc: r.bc, qty: r.qty, rate: r.rate}; })} : null; };   // v13b: for the draft
  W.SCREENS.po = async function () {
    await W.loadMasters(); W.DCAT = ['Goods', 'Material'];
    PO = {rows: [{}], info: {}};
    var dr = W.__poDraft; W.__poDraft = null;             // v13b: an unfinished P.O. (draft) put back
    if (dr && (dr.rows || []).length) PO.rows = dr.rows.filter(Boolean);
    $('main').innerHTML = '<h2>New Purchase Order (P.O.)</h2><div class="card"><div class="row">' +
      '<label>Vendor<select id="pov">' + W.pOpts('supplier') + '</select></label><label>P.O. date<input id="pod" type="date" value="' + W.today() + '"></label>' +
      '<label>Deliver by<input id="pob" type="date"></label><label>Deliver to<select id="pog">' + W.gdOpts() + '</select></label>' +
      '<label style="flex:1;min-width:220px">Note for the vendor<input id="pon"></label></div></div>' +
      '<div class="card"><div style="overflow-x:auto"><table id="pot"></table></div>' +
      '<div class="row" style="margin-top:6px"><button type="button" class="sec2" onclick="poAdd()">+ Item row</button><span class="muted">Scan the barcode or type the item name. Last purchase TP, sale price and stock show on the row.</span></div>' +
      '<div class="row" style="justify-content:space-between;align-items:center;margin-top:10px"><b id="potot"></b><button id="pos" type="button">Save purchase order</button></div><div id="pom"></div></div>';
    poDraw();
    $('pov').onchange = function () { PO.info = {}; PO.rows.forEach(function (r, i) { if (r.item_id) poInfo(i); }); };
    if (dr) PO.rows.forEach(function (r, i) { if (r.item_id) poInfo(i); });
    $('pos').onclick = poSave; $('pov').focus();
  };

  /* ---------------- purchase orders list ---------------- */
  var ST = ['Pending', 'Partially Received', 'Completed', 'Closed', 'Cancelled'];
  W.SCREENS.polist = async function (arg) {
    await W.loadMasters();
    var recv = arg === 'receive', st = recv ? '' : (ST.indexOf(arg) >= 0 ? arg : '');
    var rows = await get('/api/po' + (st ? '?status=' + encodeURIComponent(st) : ''));
    if (recv) rows = rows.filter(function (r) { return r.status === 'Pending' || r.status === 'Partially Received'; });
    var tabs = [['', 'All']].concat(ST.map(function (s) { return [s, s]; })).concat([['receive', 'To bill (goods to come)']]);
    var cur = recv ? 'receive' : st;
    var h = '<h2>' + (recv ? 'Purchase invoice against P.O.' : 'Purchase orders') + '</h2><div class="card"><div class="row noprint">' +
      tabs.map(function (t) { return '<button class="' + (t[0] === cur ? '' : 'sec2') + '" onclick="go(\'polist\',\'' + t[0] + '\')">' + esc(t[1]) + '</button>'; }).join('') +
      (W.can('purchase') ? '<button class="sec2" onclick="go(\'po\')">+ New P.O.</button>' : '') + '</div>' +
      '<table><tr><th>P.O.</th><th>Date</th><th>Vendor</th><th class="r">Items</th><th class="r">Ordered</th><th class="r">Received</th><th class="r">Pending</th><th class="r">Value</th><th>Status</th><th></th></tr>' +
      (rows.length ? rows.map(function (r) {
        var open = r.status === 'Pending' || r.status === 'Partially Received';
        return '<tr><td><a class="l" onclick="poView(' + r.id + ')">' + esc(r.number) + '</a></td><td>' + esc(r.date) + '</td><td>' + esc(r.party) + '</td><td class="r">' + r.items + '</td>' +
          '<td class="r">' + fq(r.ordered) + '</td><td class="r">' + fq(r.received) + '</td><td class="r"><b>' + fq(r.pending) + '</b></td><td class="r">' + f2(r.value) + '</td><td>' + pill(r.status) + '</td>' +
          '<td style="white-space:nowrap"><a class="l" href="/print/po/' + r.id + '?print=1" target="_blank">Print</a>' +
          (open && W.can('post') ? ' &middot; <a class="l" onclick="poBill(' + r.id + ')"><b>Make purchase invoice</b></a>' : '') +
          (open && W.can('purchase') ? ' &middot; <a class="l" onclick="poState(' + r.id + ',\'close\')">Close</a>' : '') +
          (r.status === 'Pending' && W.can('purchase') ? ' &middot; <a class="l" onclick="poState(' + r.id + ',\'cancel\')">Cancel</a>' : '') +
          (r.status === 'Closed' && W.can('purchase') ? ' &middot; <a class="l" onclick="poState(' + r.id + ',\'reopen\')">Open again</a>' : '') + '</td></tr>';
      }).join('') : '<tr><td colspan="10" class="muted">No purchase orders here.</td></tr>') + '</table><div id="pom2"></div></div><div id="podet"></div>';
    $('main').innerHTML = h;
  };
  W.poState = function (id, a) {
    var words = {close: 'Close this P.O.? Whatever is still pending will not be received on it.', cancel: 'Cancel this P.O.?', reopen: 'Open this P.O. again?'};
    if (!confirm(words[a])) return;
    W.api('POST', '/api/po/' + id + '/' + a, {}).then(function () { W.go('polist', W.CUR ? W.CUR[1] : ''); }).catch(function (e) { say($('pom2'), esc(e.message)); });
  };
  W.poView = async function (id) {
    var p = await get('/api/po/' + id);
    $('podet').innerHTML = '<div class="card"><div class="row" style="justify-content:space-between;align-items:center"><h3 style="margin:0">' + esc(p.number) + ' &middot; ' + esc(p.party) + ' ' + pill(p.status) + '</h3>' +
      '<span><a class="l" href="/print/po/' + p.id + '?print=1" target="_blank">Print</a>' + ((p.status === 'Pending' || p.status === 'Partially Received') && W.can('post') ? ' &middot; <a class="l" onclick="poBill(' + p.id + ')"><b>Make purchase invoice</b></a>' : '') + '</span></div>' +
      '<p class="muted">Date ' + esc(p.date) + (p.deliver_by ? ' &middot; deliver by ' + esc(p.deliver_by) : '') + ' &middot; to ' + esc(p.godown) + (p.note ? ' &middot; ' + esc(p.note) : '') + ' &middot; made by ' + esc(p.by) + '</p>' +
      '<table><tr><th>Barcode</th><th>Item</th><th class="r">Ordered</th><th class="r">Received</th><th class="r">Pending</th><th class="r">Cost price</th><th class="r">Amount</th></tr>' +
      p.lines.map(function (l) { return '<tr><td>' + esc(l.barcode || '') + '</td><td>' + esc(l.item) + '</td><td class="r">' + fq(l.qty) + '</td><td class="r">' + fq(l.received) + '</td><td class="r"><b>' + fq(l.pending) + '</b></td><td class="r">' + f2(l.rate) + '</td><td class="r">' + f2(l.amount) + '</td></tr>'; }).join('') +
      '<tr class="tot"><td></td><td>Total</td><td class="r">' + fq(p.total.qty) + '</td><td class="r">' + fq(p.total.received) + '</td><td class="r">' + fq(p.total.pending) + '</td><td></td><td class="r">' + f2(p.total.amount) + '</td></tr></table>' +
      '<h3>Purchase invoices on this P.O.</h3>' + ((p.bills || []).length ? '<table><tr><th>Invoice</th><th>Date</th><th>Vendor inv. #</th><th>Status</th><th class="r">Amount</th><th></th></tr>' + p.bills.map(function (b) {
        return '<tr><td>' + esc(b.number) + '</td><td>' + esc(b.date) + '</td><td>' + esc(b.vendor_inv) + '</td><td>' + esc(b.status) + '</td><td class="r">' + f2(b.total) + '</td><td><a class="l" href="/print/invoice/' + b.id + '?print=1" target="_blank">Print</a></td></tr>'; }).join('') + '</table>' : '<p class="muted">Nothing billed on this P.O. yet.</p>') +
      (p.grns.length ? '<h3>Older GRNs on this P.O.</h3><table><tr><th>GRN</th><th>Date</th><th>Status</th><th class="r">Value</th><th></th></tr>' + p.grns.map(function (g) {
        return '<tr><td>' + esc(g.number) + '</td><td>' + esc(g.date) + '</td><td>' + esc(g.status) + '</td><td class="r">' + f2(g.value) + '</td><td><a class="l" href="/print/grn/' + g.id + '?print=1" target="_blank">Print</a></td></tr>'; }).join('') + '</table>' : '') + '</div>';
    $('podet').scrollIntoView();
  };
  W.poBill = function (id) { W.PI_FROM_PO = id; W.go('doc', 'PI'); };

  /* ---------------- GRN: against a P.O., and the registered vehicle ---------------- */
  var _grn = W.SCREENS.grn;
  if (_grn) W.SCREENS.grn = async function (arg) {
    W.GRNPO = null;
    var r = await _grn.apply(this, arguments);
    var gp = $('gp'); if (!gp) return r;
    gp.closest('label').insertAdjacentHTML('beforebegin', '<label>Against P.O. (optional)<select id="gpo"><option value="">No P.O. (direct)</option></select></label>');
    var gv = $('gv'); if (gv) gv.closest('label').insertAdjacentHTML('beforebegin', '<label>Registered vehicle (fare)<select id="gveh">' + vehOpts('', 'None / not our fare') + '</select></label>');
    try {
      var pos = (await get('/api/po')).filter(function (p) { return p.status === 'Pending' || p.status === 'Partially Received'; });
      $('gpo').insertAdjacentHTML('beforeend', pos.map(function (p) { return '<option value="' + p.id + '">' + esc(p.number + ' - ' + p.party + ' (pending ' + fq(p.pending) + ')') + '</option>'; }).join(''));
    } catch (x) {}
    $('gpo').onchange = async function () {
      var id = this.value; W.GRNPO = null; $('gp').disabled = false;
      if (!id) { W.GL = [{}]; W.drawGL(); if ($('gm')) $('gm').innerHTML = ''; return; }
      var po = await get('/api/po/' + id); W.GRNPO = po;
      $('gp').value = String(po.party_id); $('gp').disabled = true;
      if ($('gg')) $('gg').value = String(po.godown_id);
      W.GL = po.lines.filter(function (l) { return l.pending > 0; }).map(function (l) { return {item_id: l.item_id, bags: l.pending, kg: '', rate: l.rate}; });
      W.drawGL();
      say($('gm'), 'Quantities are filled with what is still pending on ' + esc(po.number) + '. Change them to what actually arrived; the rest stays pending.', true);
    };
    if (arg && /^po:\d+$/.test(arg)) { $('gpo').value = arg.slice(3); await $('gpo').onchange(); }
    var save = $('gsave'), old = save.onclick;
    save.onclick = function () {
      if (!W.GRNPO) return old.apply(this, arguments);
      var lines = (W.GL || []).filter(function (l) { return l.item_id && (n0(l.bags) || n0(l.kg)); }).map(function (l) { return {item_id: +l.item_id, bags: n0(l.bags), kg: n0(l.kg)}; });
      if (!lines.length) return say($('gm'), 'Enter the received quantity of at least one item');
      save.disabled = true;
      W.api('POST', '/api/po/' + W.GRNPO.id + '/grn', {date: $('gd').value, godown_id: $('gg') ? $('gg').value : '', lines: lines, vehicle_id: $('gveh') ? $('gveh').value : '',
        vehicle: $('gv') ? $('gv').value : '', driver: $('gdr') ? $('gdr').value : '', bilty: $('gb') ? $('gb').value : '', note: $('gn') ? $('gn').value : ''}).then(function (x) {
        say($('gm'), 'Saved ' + esc(x.number) + ' against ' + esc(x.po) + ' (now ' + esc(x.po_status) + '). Stock value Rs ' + f2(x.total) + (x.fare ? ', vehicle fare Rs ' + f2(x.fare) + ' added to the item cost' : '') +
          '. <a class="l" href="/print/grn/' + x.id + '?print=1" target="_blank">Print</a> &middot; <a class="l" onclick="go(\'polist\',\'receive\')">Receive more</a>', true);
      }).catch(function (e2) { if (e2.pending) { say($('gm'), esc(e2.message), true); return; } save.disabled = false; say($('gm'), esc(e2.message)); });
    };
    return r;
  };

  /* ---------------- vehicle fares ---------------- */
  var FA = {d: null, vid: '0'};
  W.SCREENS.fares = async function (vid) {
    await W.loadMasters(); vid = vid || '0';
    var d = await get('/api/fares?vehicle_id=' + encodeURIComponent(vid)); FA = {d: d, vid: vid};
    var canSet = W.can('rates'), all = vid === '0';
    /* v11r: goods sold by weight (bag or kg, weight set) with an empty box pay the kg rate per 50 kg */
    var kin = d.kg_in50 !== '' ? d.kg_in50 : d.kg_in50_all, kout = d.kg_out50 !== '' ? d.kg_out50 : d.kg_out50_all;
    function noFare(r) { return !(r.kg > 0) && ((r['in'] === '' && r.in_all === '') || (r.out === '' && r.out_all === '')); }
    var nKg = d.items.filter(function (r) { return r.kg > 0; }).length, nPc = d.items.length - nKg, nNf = d.items.filter(noFare).length;
    function autoKg(r, k) { var x = k === 'in' ? kin : kout; return r.kg > 0 && x !== '' && x != null ? 'auto ' + W.fm(Math.round(x * r.kg / 50 * 100) / 100) : ''; }
    $('main').innerHTML = '<h2>Vehicle fares (fixed kiraya)</h2><div class="card"><div class="row">' +
      '<label>Vehicle<select id="fav"><option value="0">All vehicles (default)</option>' + vehOpts(vid, '').replace(/^<option value="">[^<]*<\/option>/, '') + '</select></label>' +
      '<label>Mill trip freight (Rs per 50 kg)<input id="fat" type="number" min="0" step="any" style="width:130px" value="' + esc(d.trip_rate50) + '" placeholder="' + esc(all ? '' : (d.trip_rate50_all !== '' ? 'all: ' + d.trip_rate50_all : 'not set')) + '"' + (canSet ? '' : ' disabled') + '></label>' +
      '<label>Kg goods to shop (Rs per 50 kg)<input id="fkin" type="number" min="0" step="any" style="width:130px" value="' + esc(d.kg_in50) + '" placeholder="' + esc(all ? '' : (d.kg_in50_all !== '' ? 'all: ' + d.kg_in50_all : 'not set')) + '"' + (canSet ? '' : ' disabled') + '></label>' +
      '<label>Kg goods delivery (Rs per 50 kg)<input id="fkout" type="number" min="0" step="any" style="width:130px" value="' + esc(d.kg_out50) + '" placeholder="' + esc(all ? '' : (d.kg_out50_all !== '' ? 'all: ' + d.kg_out50_all : 'not set')) + '"' + (canSet ? '' : ' disabled') + '></label>' +
      '<label style="flex:1;min-width:200px">Find item<input id="faf" placeholder="Type to filter" oninput="faFilter()"></label>' +
      '<label>Show<select id="fash" onchange="faFilter()"><option value="pc">Carton / piece items</option><option value="nf">Carton / piece with no fare</option><option value="kg">Kg items (auto by weight)</option><option value="all">All items</option></select></label></div>' +
      '<p style="margin:8px 0 0"><b>' + nKg + ' kg items</b> (atta, rice, daal, oil sold by kg...) pay by weight automatically: Rs ' + W.fm(kin || 0) + ' per 50 kg to the shop and Rs ' + W.fm(kout || 0) + ' per 50 kg for delivery. They are hidden from the list (choose Show: Kg items to see them). ' +
      '<b>' + nPc + ' carton / piece items</b> need a fare typed below' + (nNf ? ': <b>' + nNf + '</b> have no fare yet.' : '.') + '</p>' +
      '<p class="muted" style="margin:6px 0 0">Rs per unit (bag / carton / piece). <b>To shop</b> = vehicle brings goods to our shop (purchase); it goes into the item cost. <b>Delivery</b> = from our shop to the customer (sale bill). ' +
      'Returns carry no fare. ' + (all ? '' : 'An empty box uses the "All vehicles" rate shown in grey.') + ' Mill trip freight is locked on the trip screen and comes only from here.</p></div>' +
      '<div class="card"><div style="overflow-x:auto"><table id="fatab"><tr><th>Item</th><th>Barcode</th><th class="r">To shop (purchase) Rs / unit</th><th class="r">Delivery to customer Rs / unit</th></tr>' +
      d.items.map(function (r, i) {
        return '<tr data-n="' + esc((r.label + ' ' + (r.barcode || '')).toLowerCase()) + '" data-kg="' + (r.kg > 0 ? 1 : 0) + '" data-nf="' + (noFare(r) ? 1 : 0) + '"' + (r.kg > 0 ? ' style="display:none"' : '') + '><td>' + esc(r.label) + '</td><td>' + esc(r.barcode || '') + '</td>' +
          '<td class="r"><input class="r fai" data-i="' + i + '" data-d="in" type="number" min="0" step="any" style="width:110px" value="' + esc(r['in']) + '" placeholder="' + esc(r.in_all !== '' ? r.in_all : autoKg(r, 'in')) + '"' + (canSet ? '' : ' disabled') + '></td>' +
          '<td class="r"><input class="r fai" data-i="' + i + '" data-d="out" type="number" min="0" step="any" style="width:110px" value="' + esc(r.out) + '" placeholder="' + esc(r.out_all !== '' ? r.out_all : autoKg(r, 'out')) + '"' + (canSet ? '' : ' disabled') + '></td></tr>';
      }).join('') + '</table></div>' +
      (canSet ? '<div class="row" style="margin-top:10px"><button id="fas" type="button">Save fares</button></div>' : '<p class="muted">Only the owner, manager or accountant can change fares.</p>') + '<div id="fam"></div></div>';
    $('fav').onchange = function () { W.go('fares', this.value); };
    if ($('fas')) $('fas').onclick = async function () {
      var ch = {}, d2 = FA.d;
      D.querySelectorAll('.fai').forEach(function (inp) {
        var r = d2.items[+inp.dataset.i], k = inp.dataset.d, v = inp.value.trim(), was = String(r[k] === '' ? '' : r[k]);
        if (v !== was) { ch[r.item_id] = ch[r.item_id] || {item_id: r.item_id}; ch[r.item_id][k] = v; }
      });
      var t = $('fat').value.trim(), body = {vehicle_id: FA.vid, rates: Object.keys(ch).map(function (k) { return ch[k]; })};
      if (t !== String(d2.trip_rate50)) body.trip_rate50 = t;
      var ki = $('fkin').value.trim(), ko = $('fkout').value.trim();
      if (ki !== String(d2.kg_in50)) body.kg_in50 = ki;
      if (ko !== String(d2.kg_out50)) body.kg_out50 = ko;
      if (!body.rates.length && body.trip_rate50 === undefined && body.kg_in50 === undefined && body.kg_out50 === undefined) return say($('fam'), 'Nothing changed');
      this.disabled = true;
      try { var r2 = await W.api('POST', '/api/fares', body); say($('fam'), r2.pending ? esc(r2.message) : 'Saved ' + r2.changed + ' fare(s).', true); setTimeout(function () { W.go('fares', FA.vid); }, 900); }
      catch (e3) { this.disabled = false; say($('fam'), esc(e3.message)); }
    };
  };
  W.faFilter = function () {   /* v11s: find + show group; a search in the default group also finds kg items */
    var q = ($('faf').value || '').toLowerCase(), m = $('fash') ? $('fash').value : 'all';
    D.querySelectorAll('#fatab tr[data-n]').forEach(function (tr) {
      var kg = tr.dataset.kg === '1', grp = m === 'all' || (q && m === 'pc') || (m === 'kg' ? kg : !kg && (m !== 'nf' || tr.dataset.nf === '1'));
      tr.style.display = (!q || tr.dataset.n.indexOf(q) >= 0) && grp ? '' : 'none';
    });
  };

  /* ---------------- purchase TP analysis ---------------- */
  W.SCREENS.tpana = async function (iid) {
    await W.loadMasters(); W.DCAT = null;
    var d0 = new Date(); d0.setDate(d0.getDate() - 90);
    $('main').innerHTML = '<h2>Purchase TP analysis</h2><div class="card"><div class="row noprint"><label style="min-width:260px">Item (scan or type, empty = all items)' + W.itemPick(iid || '', 'tpaPick(this)') + '</label>' +
      '<label>From<input id="taf" type="date" value="' + d0.toISOString().slice(0, 10) + '"></label><label>To<input id="tat" type="date" value="' + W.today() + '"></label><button id="tag" type="button">Show</button></div><div id="tar"></div></div>';
    W.TPI = iid || '';
    $('tag').onclick = tpRun; tpRun();
  };
  W.tpaPick = function (el) { var it = W.findItem(el.value); W.TPI = it ? it.id : ''; tpRun(); };
  async function tpRun() {
    var u = '/api/purchase/tp?from=' + $('taf').value + '&to=' + $('tat').value + (W.TPI ? '&item_id=' + W.TPI : ''), d;
    try { d = await get(u); } catch (e) { return say($('tar'), esc(e.message)); }
    if (!W.TPI) {
      $('tar').innerHTML = '<p class="muted">Items bought ' + esc(d.from) + ' to ' + esc(d.to) + '. Click an item to see its history.</p><table><tr><th>Item</th><th>Barcode</th><th class="r">Last TP</th><th class="r">Previous TP</th><th class="r">Change %</th>' +
        '<th class="r">Sale price</th><th class="r">Margin %</th><th class="r">Stock</th><th>Last vendor</th><th>Date</th></tr>' +
        (d.rows.length ? d.rows.map(function (r) {
          var up = r.change_pct !== '' && r.change_pct > 0;
          return '<tr><td><a class="l" onclick="W_tp(' + r.item_id + ')">' + esc(r.item) + '</a></td><td>' + esc(r.barcode || '') + '</td><td class="r"><b>' + f2(r.last_tp) + '</b></td><td class="r">' + (r.previous_tp === '' ? '-' : f2(r.previous_tp)) + '</td>' +
            '<td class="r" style="color:' + (up ? '#b91c1c' : '#15803d') + '">' + (r.change_pct === '' ? '-' : r.change_pct + '%') + '</td><td class="r">' + f2(r.sale_price) + '</td><td class="r">' + (r.margin_pct === '' ? '-' : r.margin_pct + '%') + '</td>' +
            '<td class="r">' + fq(r.stock) + '</td><td>' + esc(r.last_vendor) + '</td><td>' + esc(r.last_date) + '</td></tr>';
        }).join('') : '<tr><td colspan="10" class="muted">No purchases in this period.</td></tr>') + '</table>';
      return;
    }
    var card = function (t, v) { return '<div class="stat"><span>' + t + '</span><b>' + v + '</b></div>'; };
    $('tar').innerHTML = '<h3>' + esc(d.item) + (d.barcode ? ' &middot; ' + esc(d.barcode) : '') + '</h3><div class="cards">' + card('Last TP', 'Rs ' + f2(d.last_tp)) + card('Previous TP', d.previous_tp ? 'Rs ' + f2(d.previous_tp) : '-') +
      card('Change', d.previous_tp ? 'Rs ' + f2(d.change) : '-') + card('Average TP (period)', 'Rs ' + f2(d.avg_tp)) + card('Lowest / highest', 'Rs ' + f2(d.min_tp) + ' / ' + f2(d.max_tp)) +
      card('Sale price', 'Rs ' + f2(d.sale_price)) + card('Margin on last TP', d.margin_pct + '%') + card('Stock in hand', fq(d.stock)) + '</div>' +
      '<h3>Last TP by vendor</h3><table><tr><th>Vendor</th><th class="r">Last TP</th><th>Date</th></tr>' + d.vendors.map(function (v) { return '<tr><td>' + esc(v.vendor) + '</td><td class="r">' + f2(v.last_tp) + '</td><td>' + esc(v.date) + '</td></tr>'; }).join('') + '</table>' +
      '<h3>Purchase history</h3><table><tr><th>Date</th><th>Bill</th><th>Vendor</th><th class="r">Qty</th><th class="r">Cost price</th><th class="r">Net TP</th><th class="r">Sale price set</th></tr>' +
      d.rows.map(function (r) { return '<tr><td>' + esc(r.date) + '</td><td>' + esc(r.number) + '</td><td>' + esc(r.vendor) + '</td><td class="r">' + fq(r.qty) + '</td><td class="r">' + f2(r.cost_price) + '</td><td class="r"><b>' + f2(r.tp) + '</b></td><td class="r">' + (r.sale_price ? f2(r.sale_price) : '-') + '</td></tr>'; }).join('') + '</table>';
  }
  W.W_tp = function (id) { W.go('tpana', String(id)); };

  /* ---------------- price and stock inquiry ---------------- */
  W.SCREENS.inquiry = async function () {
    await W.loadMasters(); W.DCAT = null;
    $('main').innerHTML = '<h2>Price and stock inquiry</h2><div class="card"><div class="row"><label style="flex:1;min-width:280px">Scan the barcode or type the item name' + W.itemPick('', 'inqPick(this)') + '</label>' +
      (W.can('master') ? '<button class="sec2" type="button" onclick="go(\'items\',\'Goods\')">+ New item</button>' : '') + '</div><div id="inqr"></div></div>';
    var p = D.querySelector('#main .ipick'); if (p) { p.focus(); p.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); W.inqPick(p); } }); }
  };
  W.inqPick = async function (el) {
    var it = W.findItem(el.value);
    if (!it) return say($('inqr'), el.value.trim() ? 'No item found for "' + esc(el.value) + '"' : 'Scan or type an item');
    var inf; try { inf = await get('/api/purchase/item-info?item_id=' + it.id); } catch (e) { return say($('inqr'), esc(e.message)); }
    var big = function (t, v) { return '<div class="stat" style="min-width:180px"><span>' + t + '</span><b style="font-size:22px">' + v + '</b></div>'; };
    $('inqr').innerHTML = '<div class="cards" style="margin-top:10px">' + big('Barcode', esc(it.barcode || '-')) + big('Item name', esc(it.label)) + big('Purchase TP', inf.last_tp ? 'Rs ' + f2(inf.last_tp) : '-') +
      big('Sale price', 'Rs ' + f2(inf.sale_price)) + big('Stock in hand', fq(inf.stock)) + '</div>' +
      '<p class="muted">Last purchase ' + esc(inf.last_date || '-') + (W.can('purchase') ? ' &middot; <a class="l" onclick="W_tp(' + it.id + ')">Purchase TP history</a>' : '') + '</p>';
    el.value = ''; el.focus();
  };

  /* ---------------- companies, brands and packing ---------------- */
  var UNITS = ['bag', 'kg', 'piece', 'carton', 'tin', 'packet'];
  var CO = {list: [], none: 0};
  async function loadCompanies() { var d = await get('/api/companies'); CO = {list: d.companies || [], none: d.no_company || 0}; W.COMPANIES = CO.list; return CO; }
  function coOpts(sel, first) {
    return '<option value="">' + esc(first || 'No company') + '</option>' + CO.list.filter(function (c) { return c.active || String(c.id) === String(sel); }).map(function (c) {
      return '<option value="' + c.id + '"' + (String(c.id) === String(sel) ? ' selected' : '') + '>' + esc(c.name) + '</option>'; }).join('');
  }
  function coOf(id) { return CO.list.filter(function (c) { return String(c.id) === String(id); })[0]; }
  function uniq(a) { var s = {}, o = []; a.forEach(function (x) { var k = String(x).toLowerCase(); if (x && !s[k]) { s[k] = 1; o.push(x); } }); return o.sort(function (x, y) { return String(x).localeCompare(String(y)); }); }
  var PKU = {KG: 'KG', KGS: 'KG', GM: 'GM', GMS: 'GM', GRAM: 'GM', GRAMS: 'GM', GRM: 'GM', G: 'GM', ML: 'ML', MLS: 'ML', LTR: 'LTR', LTRS: 'LTR', LITRE: 'LTR', LITRES: 'LTR',
    LITER: 'LTR', LITERS: 'LTR', LT: 'LTR', L: 'LTR', "'S": "'S", S: "'S", PCS: 'PCS', PC: 'PCS'};
  var PKRX = /(^|[^A-Z0-9.\-])(\d+(?:\.\d+)?)\s*(KGS?|GMS?|GRAMS?|GRM|G|MLS?|LTRS?|LITRES?|LITERS?|LT|L|'S|PCS?)(?![A-Z0-9])/, PKS = /(^|[^A-Z0-9.\-])(\d+)(S)(?![A-Z0-9])/,
    PKRS = /(^|[^A-Z])RS\s*[-.]?\s*(\d+)(?![0-9])/;
  function pkOf(n, u) { u = PKU[u]; if (n.indexOf('.') >= 0) n = n.replace(/0+$/, '').replace(/\.$/, ''); return u === "'S" ? n + "'S" : n + ' ' + u; }
  function suggestPacking(name, unit, w) {
    var s = String(name || '').toUpperCase().replace(/[`’]/g, "'"), m = PKRX.exec(s) || PKS.exec(s);
    if (m) return pkOf(m[2], m[3]);
    m = PKRS.exec(s); if (m) return 'RS-' + m[2];
    return unit === 'bag' && +w ? (+w) + ' KG' : '';
  }
  W.suggestPacking = suggestPacking;

  /* Items screen: company and packing on "Add item" */
  var _items = W.SCREENS.items;
  if (_items) W.SCREENS.items = async function (cat) {
    var r = await _items.apply(this, arguments);
    try { await loadCompanies(); } catch (x) { return r; }
    var ib = $('ib');
    if (ib && $('iab') && !$('icmp')) {
      ib.closest('label').insertAdjacentHTML('afterend', '<label>Company<select id="icmp"><option value="">Choose company</option><option value="0">No company / other</option>' +
        coOpts('', '').replace(/^<option value="">[^<]*<\/option>/, '') + '</select></label>');
      ib.setAttribute('list', 'icbl'); ib.insertAdjacentHTML('afterend', '<datalist id="icbl"></datalist>');
      var after = $('iw') ? $('iw').closest('label') : $('icmp').closest('label');
      after.insertAdjacentHTML('afterend', '<label>Packing<input id="ipk" style="width:110px" placeholder="50 KG / 250 GM / 24\'S"></label>');
      if (cat === 'Bardana') $('icmp').value = '0';
      var fillBrands = function () { var c = coOf($('icmp').value); $('icbl').innerHTML = (c ? c.brands : []).map(function (b) { return '<option value="' + esc(b) + '">'; }).join(''); };
      $('icmp').addEventListener('change', fillBrands);
      ib.addEventListener('change', function () {
        if ($('icmp').value) return;
        var v = ib.value.trim().toLowerCase(), hit = CO.list.filter(function (c) { return c.active && c.brands.some(function (b) { return b.toLowerCase() === v; }); });
        if (hit.length === 1) { $('icmp').value = String(hit[0].id); fillBrands(); }
      });
      var pk = $('ipk'), sug = function () { if (!pk.dataset.typed) pk.value = suggestPacking($('in') ? $('in').value : '', $('iu') ? $('iu').value : '', $('iw') ? $('iw').value : 0); };
      pk.addEventListener('input', function () { pk.dataset.typed = pk.value ? '1' : ''; });
      ['in', 'iu', 'iw'].forEach(function (id) { if ($(id)) { $(id).addEventListener('input', sug); $(id).addEventListener('change', sug); } });
      sug();
    }
    var h2 = D.querySelector('#main h2');
    if (h2 && !$('icolink')) h2.insertAdjacentHTML('beforeend', ' <a id="icolink" class="l" style="font-size:14px;font-weight:normal;margin-left:10px" onclick="go(\'companies\')">Company-wise list &rarr;</a>');
    return r;
  };

  /* Companies and products */
  var CS = {tab: '', q: '', shown: []};
  W.SCREENS.companies = async function (tab) {
    await W.loadMasters(); await loadCompanies();
    if (String(tab || '') !== CS.tab) CS.q = '';
    CS.tab = String(tab || '');
    var canM = W.can('master'), co = coOf(CS.tab);
    var tb = function (k, t) { return '<button type="button" class="' + (CS.tab === k ? '' : 'sec2') + '" onclick="go(\'companies\',\'' + k + '\')">' + t + '</button>'; };
    var h = '<h2>Companies and products</h2><div class="card"><div class="row noprint" style="flex-wrap:wrap;gap:6px">' + tb('', 'All products') +
      CO.list.map(function (c) { return tb(String(c.id), esc(c.name) + ' <small>(' + c.items + ')</small>' + (c.active ? '' : ' <small>closed</small>')); }).join('') +
      tb('none', 'No company yet <small>(' + CO.none + ')</small>') + '</div>' +
      (canM ? '<div class="row noprint" style="margin-top:10px"><label>New company<input id="cona" placeholder="e.g. Nestle"></label>' +
        '<label style="flex:1;min-width:220px">Its brands (comma separated, optional)<input id="conb" placeholder="e.g. Milkpak, Nido, Everyday"></label>' +
        '<button type="button" onclick="coAdd()">Add company</button></div>' : '') + '<div id="com"></div></div>';
    if (co) {
      h += '<div class="card"><div class="row" style="justify-content:space-between;align-items:center"><h3 style="margin:0">' + esc(co.name) + (co.active ? '' : ' <small class="muted">(closed)</small>') + '</h3>' +
        (canM ? '<span class="noprint"><a class="l" onclick="coRen(' + co.id + ')">Rename</a> &middot; <a class="l" onclick="coAct(' + co.id + ',' + (co.active ? 0 : 1) + ')">' + (co.active ? 'Close company' : 'Open again') + '</a></span>' : '') + '</div>' +
        '<p style="margin:8px 0"><b>Brands:</b> ' + (co.brands.length ? co.brands.map(function (b) {
          return '<span class="pill" style="background:#e0ecff;color:#1e40af;margin:2px;display:inline-block">' + esc(b) + (canM ? ' <a class="l noprint" title="Remove from the list" data-b="' + esc(b) + '" onclick="coBrDel(' + co.id + ',this)">&times;</a>' : '') + '</span>'; }).join(' ') : '<span class="muted">none yet</span>') +
        (canM ? ' <span class="noprint"><input id="cobn" placeholder="New brand" style="width:150px"> <button type="button" class="sec2" onclick="coBrAdd(' + co.id + ')">Add brand</button></span>' : '') + '</p>' +
        (canM && co.active ? '<h3 class="noprint">Add a product under ' + esc(co.name) + '</h3><div class="row noprint"><label style="flex:1;min-width:200px">Product name<input id="cpn" placeholder="e.g. Atta"></label>' +
          '<label>Brand<input id="cpb" list="cpbl" style="width:150px"></label><datalist id="cpbl">' + co.brands.map(function (b) { return '<option value="' + esc(b) + '">'; }).join('') + '</datalist>' +
          '<label>Unit<select id="cpu">' + UNITS.map(function (u) { return '<option' + (u === 'piece' ? ' selected' : '') + '>' + u + '</option>'; }).join('') + '</select></label>' +
          '<label>Weight per unit, kg<input id="cpw" type="number" min="0" step="any" style="width:90px" value="0"></label>' +
          '<label>Packing<input id="cpk" style="width:100px" placeholder="50 KG"></label><label>Sale price<input id="cpp" type="number" min="0" step="any" style="width:100px"></label>' +
          '<label>Barcode<input id="cpc" style="width:140px"></label><button type="button" onclick="coNewItem(' + co.id + ')">Add product</button></div>' : '') + '</div>';
    }
    if (CS.tab === 'none' && canM) h += cgCard();
    h += '<div class="card"><div class="row noprint"><label style="flex:1;min-width:260px">Find product (name, barcode, brand or packing)<input id="cof" value="' + esc(CS.q) + '" autocomplete="off"></label></div>' +
      '<div id="cot" style="overflow-x:auto"></div>' +
      (canM ? '<div class="row noprint" style="margin-top:10px;align-items:flex-end;flex-wrap:wrap"><b style="align-self:center">Ticked products:</b><label>Put under company<select id="cobc">' + coOpts('', 'No company') + '</select></label>' +
        '<label>Brand<input id="cobb" style="width:150px" placeholder="empty = no change"></label><button type="button" class="sec2" onclick="coBulk()">Apply to ticked</button>' +
        '<span style="flex:1"></span><button type="button" onclick="coSave()">Save changes</button></div>' : '') + '<div id="com2"></div></div>';
    $('main').innerHTML = h;
    var t; $('cof').addEventListener('input', function () { clearTimeout(t); t = setTimeout(function () { CS.q = $('cof').value; coDraw(); }, 200); });
    if ($('cpn')) {
      var sugg = function () { var k = $('cpk'); if (!k.dataset.typed) k.value = suggestPacking($('cpb').value + ' ' + $('cpn').value, $('cpu').value, $('cpw').value); };
      $('cpk').addEventListener('input', function () { this.dataset.typed = this.value ? '1' : ''; });
      ['cpn', 'cpb', 'cpu', 'cpw'].forEach(function (id) { $(id).addEventListener('input', sugg); $(id).addEventListener('change', sugg); });
    }
    coDraw();
    if ($('cgt')) cgInit();
    if (CS.msg) { if ($(CS.msg[0])) say($(CS.msg[0]), CS.msg[1], true); CS.msg = null; }
  };
  function coList() {
    var q = (CS.q || '').trim().toLowerCase();
    return (W.ITEMS || []).filter(function (i) {
      if (!i.active || (i.category !== 'Goods' && i.category !== 'Material')) return false;
      if (CS.tab === 'none') { if (i.company_id) return false; } else if (CS.tab && String(i.company_id) !== CS.tab) return false;
      return !q || (i.label + ' ' + (i.barcode || '') + ' ' + (i.rbrand || '') + ' ' + (i.packing || '') + ' ' + (i.company || '')).toLowerCase().indexOf(q) >= 0;
    });
  }
  function coDraw() {
    var all = coList(), list = all.slice(0, 300), canM = W.can('master'); CS.shown = list;
    var h = '<p class="muted" style="margin:4px 0">' + (all.length > list.length ? 'Showing ' + list.length + ' of ' + all.length + ' products. Type in Find to narrow.' : all.length + ' product(s).') +
      (canM ? ' Change company, brand, packing or unit in the rows, then press <b>Save changes</b>. Unit and weight can change only while the product has no stock entries.' : '') + '</p>' +
      '<table><tr>' + (canM ? '<th><input type="checkbox" title="Tick all shown" onclick="coTickAll(this)"></th>' : '') + '<th>Product</th><th>Barcode</th><th>Company</th><th>Brand</th><th>Packing</th><th>Unit</th><th class="r">Kg / unit</th><th class="r">Sale price</th><th class="r">Stock</th></tr>';
    list.forEach(function (i) {
      if (canM) {
        h += '<tr data-id="' + i.id + '"><td><input type="checkbox" class="cotk"></td><td>' + esc(i.label) + '</td><td>' + esc(i.barcode || '') + '</td>' +
          '<td><select class="coc">' + coOpts(i.company_id || '', 'No company') + '</select></td>' +
          '<td><input class="cob" style="width:130px" value="' + esc(i.rbrand || '') + '"></td><td><input class="cok" style="width:90px" value="' + esc(i.packing || '') + '"></td>' +
          '<td><select class="cou">' + UNITS.concat(UNITS.indexOf(i.unit) < 0 ? [i.unit] : []).map(function (u) { return '<option' + (u === i.unit ? ' selected' : '') + '>' + esc(u) + '</option>'; }).join('') + '</select></td>' +
          '<td class="r"><input class="cow r" type="number" min="0" step="any" style="width:70px" value="' + esc(i.weight_kg || 0) + '"></td>' +
          '<td class="r">' + f2(i.sale_price) + '</td><td class="r">' + fq(i.on_hand) + '</td></tr>';
      } else {
        h += '<tr><td>' + esc(i.label) + '</td><td>' + esc(i.barcode || '') + '</td><td>' + esc(i.company || '') + '</td><td>' + esc(i.rbrand || '') + '</td><td>' + esc(i.packing || '') + '</td>' +
          '<td>' + esc(i.unit) + '</td><td class="r">' + esc(i.weight_kg || 0) + '</td><td class="r">' + f2(i.sale_price) + '</td><td class="r">' + fq(i.on_hand) + '</td></tr>';
      }
    });
    $('cot').innerHTML = h + (list.length ? '' : '<tr><td colspan="10" class="muted">No products here.</td></tr>') + '</table>';
  }
  function coReload(msgEl, text) { CS.msg = [msgEl, text]; W.go('companies', CS.tab); }
  W.coTickAll = function (el) { D.querySelectorAll('#cot .cotk').forEach(function (c) { c.checked = el.checked; }); };
  W.coAdd = async function () {
    try {
      var r = await W.api('POST', '/api/companies', {name: $('cona').value, brands: ($('conb').value || '').split(',').map(function (s) { return s.trim(); }).filter(Boolean)});
      W.go('companies', String(r.id));
    } catch (e) { say($('com'), esc(e.message)); }
  };
  W.coRen = async function (id) {
    var c = coOf(id), n = prompt('New name for ' + c.name, c.name); if (n === null) return;
    try { await W.api('POST', '/api/companies/' + id, {name: n}); W.go('companies', String(id)); } catch (e) { say($('com'), esc(e.message)); }
  };
  W.coAct = async function (id, on) {
    if (!on && !confirm('Close this company? Its products stay, but it is not offered for new products.')) return;
    try { await W.api('POST', '/api/companies/' + id, {active: on}); W.go('companies', String(id)); } catch (e) { say($('com'), esc(e.message)); }
  };
  W.coBrAdd = async function (id) {
    try { await W.api('POST', '/api/companies/' + id, {add_brand: $('cobn').value}); W.go('companies', String(id)); } catch (e) { say($('com'), esc(e.message)); }
  };
  W.coBrDel = async function (id, el) {
    var b = el.getAttribute('data-b'); if (!confirm('Remove brand "' + b + '" from the list? Products keep their brand.')) return;
    try { await W.api('POST', '/api/companies/' + id, {remove_brand: b}); W.go('companies', String(id)); } catch (e) { say($('com'), esc(e.message)); }
  };
  W.coNewItem = async function (cid) {
    var name = $('cpn').value.trim(); if (!name) return say($('com'), 'Enter the product name');
    try {
      await W.api('POST', '/api/items', {name: name, brand: $('cpb').value.trim(), unit: $('cpu').value, weight_kg: n0($('cpw').value), sale_price: n0($('cpp').value), reorder_level: 0,
        category: 'Goods', barcode: $('cpc').value.trim(), company_id: cid, packing: $('cpk').value});
      coReload('com', 'Added ' + esc(name) + ' under ' + esc(coOf(cid).name) + '.');
    } catch (e) { say($('com'), esc(e.message)); }
  };
  W.coSave = async function () {
    var ch = [];
    D.querySelectorAll('#cot tr[data-id]').forEach(function (tr) {
      var it = W.itemOf(+tr.dataset.id); if (!it) return;
      var g = function (c) { return tr.querySelector(c).value; }, row = {item_id: it.id}, n = 0;
      if (String(g('.coc')) !== String(it.company_id || '')) { row.company_id = g('.coc'); n++; }
      if (g('.cob').trim() !== (it.rbrand || '')) { row.brand = g('.cob'); n++; }
      if (g('.cok').trim() !== (it.packing || '')) { row.packing = g('.cok'); n++; }
      if (g('.cou') !== it.unit) { row.unit = g('.cou'); n++; }
      if (n0(g('.cow')) !== n0(it.weight_kg)) { row.weight_kg = g('.cow'); n++; }
      if (n) ch.push(row);
    });
    if (!ch.length) return say($('com2'), 'Nothing changed');
    try { var r = await W.api('POST', '/api/item-company', {items: ch}); coReload('com2', 'Saved ' + r.changed + ' product(s).'); } catch (e) { say($('com2'), esc(e.message)); }
  };
  W.coBulk = async function () {
    var ids = []; D.querySelectorAll('#cot tr[data-id]').forEach(function (tr) { if (tr.querySelector('.cotk').checked) ids.push(+tr.dataset.id); });
    if (!ids.length) return say($('com2'), 'Tick the products first');
    var cid = $('cobc').value, br = $('cobb').value.trim(), cn = cid ? coOf(cid).name : 'No company';
    if (!confirm('Put ' + ids.length + ' product(s) under ' + cn + (br ? ', brand ' + br : '') + '?')) return;
    try {
      var r = await W.api('POST', '/api/item-company', {items: ids.map(function (id) { var o = {item_id: id, company_id: cid}; if (br) o.brand = br; return o; })});
      coReload('com2', 'Saved ' + r.changed + ' product(s).');
    } catch (e) { say($('com2'), esc(e.message)); }
  };

  /* v12n: products with no company, grouped by the first word(s) of the name: make the company and put the whole group under it */
  var CG = {n: 1, q: '', show: 100, co: {}, br: {}, tick: {}, skip: {}, open: '', groups: {}};
  function cgKey(i) {
    var w = String(i.name || i.label || '').toUpperCase().replace(/[`’]/g, "'").split(/\s+/).map(function (x) { return x.replace(/^[^A-Z0-9&']+|[^A-Z0-9&']+$/g, ''); }).filter(Boolean);
    return w.slice(0, CG.n).join(' ');
  }
  function cgGroups() {
    var g = {}, out = [];
    (W.ITEMS || []).forEach(function (i) {
      if (!i.active || i.category !== 'Goods' || i.company_id) return;
      var k = cgKey(i); if (k) (g[k] = g[k] || []).push(i);
    });
    Object.keys(g).forEach(function (k) { out.push({k: k, items: g[k]}); });
    return out.sort(function (a, b) { return b.items.length - a.items.length || a.k.localeCompare(b.k); });
  }
  function cgSuggest(k) {
    var w = k.toLowerCase(), f = w.split(' ')[0], m = function (x) { x = String(x).toLowerCase(); return x === w || x === f; };
    var hit = CO.list.filter(function (c) { return c.active && (m(c.name) || c.brands.some(m)); });
    if (hit.length === 1) return hit[0].name;
    var bs = {}, g = CG.groups[k];                // else: the brands already on the products of the group
    (g ? g.items : []).forEach(function (i) { var b = String(i.brand || '').trim().toLowerCase(); if (b) bs[b] = 1; });
    var keys = Object.keys(bs);
    if (!keys.length) return '';
    hit = CO.list.filter(function (c) { return c.active && keys.some(function (b) { return c.brands.some(function (x) { return String(x).toLowerCase() === b; }); }); });
    return hit.length === 1 ? hit[0].name : '';
  }
  function cgCo(k) { return CG.co[k] !== undefined ? CG.co[k] : cgSuggest(k); }
  function cgIds(k) { var sk = CG.skip[k] || {}; return (CG.groups[k] ? CG.groups[k].items : []).filter(function (i) { return !sk[i.id]; }).map(function (i) { return i.id; }); }
  function cgCard() {
    return '<div class="card noprint" id="cgc"><h3 style="margin-top:0">Put many products under a company at once</h3>' +
      '<p class="muted" style="margin:4px 0 8px">Products with no company are grouped here by the first word of their name (most names start with the company or brand). ' +
      'Type the company for a group (pick one from the list, or type a new name and it is made for you), tick the group, then press <b>Put ticked groups under their companies</b>. ' +
      'Click the number of products to see the group and untick any product that does not belong.</p>' +
      '<div class="row" style="flex-wrap:wrap"><label style="min-width:200px">Find word<input id="cgq" autocomplete="off" value="' + esc(CG.q) + '"></label>' +
      '<label>Group by<select id="cgn"><option value="1"' + (CG.n === 1 ? ' selected' : '') + '>First word</option><option value="2"' + (CG.n === 2 ? ' selected' : '') + '>First two words</option></select></label></div>' +
      '<datalist id="cgcl">' + CO.list.filter(function (c) { return c.active; }).map(function (c) { return '<option value="' + esc(c.name) + '">'; }).join('') + '</datalist>' +
      '<div id="cgt" style="overflow-x:auto"></div>' +
      '<div class="row" style="margin-top:10px;align-items:center;flex-wrap:wrap"><button type="button" id="cgb" onclick="cgSave()">Put ticked groups under their companies</button><span id="cgsum" class="muted"></span></div><div id="cgm"></div></div>';
  }
  function cgInit() {
    var t; $('cgq').addEventListener('input', function () { clearTimeout(t); t = setTimeout(function () { CG.q = $('cgq').value; CG.show = 100; cgDraw(); }, 200); });
    $('cgn').addEventListener('change', function () { CG.n = +this.value || 1; CG.co = {}; CG.br = {}; CG.tick = {}; CG.skip = {}; CG.open = ''; CG.show = 100; cgDraw(); });
    cgDraw();
  }
  function cgDraw() {
    var all = cgGroups(), q = CG.q.trim().toUpperCase(), list = all.filter(function (g) { return !q || g.k.indexOf(q) >= 0; }), shown = list.slice(0, CG.show);
    CG.groups = {}; all.forEach(function (g) { CG.groups[g.k] = g; });
    var h = '<p class="muted" style="margin:4px 0">' + all.length + ' group(s), ' + all.reduce(function (s, g) { return s + g.items.length; }, 0) + ' product(s) with no company.' +
      (list.length > shown.length ? ' Showing the biggest ' + shown.length + ' of ' + list.length + ' groups. Type in Find word to narrow.' : '') + '</p>' +
      '<table><tr><th></th><th>First word' + (CG.n === 2 ? 's' : '') + '</th><th class="r">Products</th><th>Examples</th><th>Company</th><th>Brand for reports <small>(optional)</small></th></tr>';
    shown.forEach(function (g) {
      var k = g.k, sk = CG.skip[k] || {}, n = cgIds(k).length;
      h += '<tr data-k="' + esc(k) + '"><td><input type="checkbox" class="cgk"' + (CG.tick[k] ? ' checked' : '') + '></td><td><b>' + esc(k) + '</b></td>' +
        '<td class="r"><a class="l cgo" title="See the products of this group">' + (n !== g.items.length ? n + ' of ' + g.items.length : n) + '</a></td>' +
        '<td class="muted" style="max-width:360px;font-size:12px">' + esc(g.items.slice(0, 3).map(function (i) { return i.label; }).join(' / ')) + (g.items.length > 3 ? ' ...' : '') + '</td>' +
        '<td><input class="cgco" list="cgcl" style="width:170px" value="' + esc(cgCo(k)) + '" placeholder="Company name" autocomplete="off"></td>' +
        '<td><input class="cgbr" style="width:130px" value="' + esc(CG.br[k] || '') + '" autocomplete="off"></td></tr>';
      if (CG.open === k) {
        h += '<tr class="cgsub"><td></td><td colspan="5"><div style="max-height:260px;overflow:auto;border:1px solid #e5e7eb;border-radius:6px;padding:6px 8px">' +
          g.items.map(function (i) {
            return '<label style="display:block;font-size:13px;padding:2px 0"><input type="checkbox" class="cgi" data-id="' + i.id + '"' + (sk[i.id] ? '' : ' checked') + '> ' + esc(i.label) +
              (i.barcode ? ' <small class="muted">' + esc(i.barcode) + '</small>' : '') + '</label>';
          }).join('') + '</div></td></tr>';
      }
    });
    $('cgt').innerHTML = h + '</table>' + (list.length ? '' : '<p class="muted">No group here.</p>') +
      (list.length > shown.length ? '<button type="button" class="sec2" style="margin-top:6px" onclick="cgMore()">Show more groups</button>' : '');
    D.querySelectorAll('#cgt tr[data-k]').forEach(function (tr) {
      var k = tr.getAttribute('data-k');
      tr.querySelector('.cgk').addEventListener('change', function () { CG.tick[k] = this.checked; cgSum(); });
      tr.querySelector('.cgco').addEventListener('input', function () { CG.co[k] = this.value; if (this.value.trim() && !CG.tick[k]) { CG.tick[k] = true; tr.querySelector('.cgk').checked = true; } cgSum(); });
      tr.querySelector('.cgbr').addEventListener('input', function () { CG.br[k] = this.value; });
      tr.querySelector('.cgo').addEventListener('click', function () { CG.open = CG.open === k ? '' : k; cgDraw(); });
    });
    D.querySelectorAll('#cgt .cgi').forEach(function (c) {
      c.addEventListener('change', function () {
        var k = CG.open, sk = CG.skip[k] = CG.skip[k] || {}; sk[this.getAttribute('data-id')] = !this.checked;
        var tr = D.querySelector('#cgt tr[data-k="' + k.replace(/"/g, '\\"') + '"]'), n = cgIds(k).length, all = CG.groups[k].items.length;
        if (tr) tr.querySelector('.cgo').textContent = n !== all ? n + ' of ' + all : String(n);
        cgSum();
      });
    });
    cgSum();
  }
  function cgSum() {
    var g = 0, n = 0;
    Object.keys(CG.tick).forEach(function (k) { if (CG.tick[k] && CG.groups[k]) { var c = cgIds(k).length; if (c) { g++; n += c; } } });
    var el = $('cgsum'); if (el) el.textContent = g ? 'Ticked: ' + g + ' group(s), ' + n + ' product(s)' : '';
  }
  W.cgMore = function () { CG.show += 100; cgDraw(); };
  W.cgSave = async function () {
    var groups = [], newc = [], bad = [], low = function (x) { return String(x).toLowerCase(); };
    Object.keys(CG.tick).forEach(function (k) {
      if (!CG.tick[k] || !CG.groups[k]) return;
      var co = String(cgCo(k)).trim(), ids = cgIds(k);
      if (!ids.length) return;
      if (!co) { bad.push(k); return; }
      if (!CO.list.some(function (c) { return low(c.name) === low(co); }) && newc.map(low).indexOf(low(co)) < 0) newc.push(co);
      groups.push({company: co, brand: String(CG.br[k] || '').trim(), item_ids: ids});
    });
    if (bad.length) return say($('cgm'), 'Type the company for: ' + esc(bad.join(', ')));
    if (!groups.length) return say($('cgm'), 'Tick a group and type its company first');
    var n = groups.reduce(function (s, g) { return s + g.item_ids.length; }, 0);
    if (!confirm('Put ' + n + ' product(s) in ' + groups.length + ' group(s) under their companies?' + (newc.length ? '\n\nNew companies will be made: ' + newc.join(', ') : ''))) return;
    $('cgb').disabled = true;
    try {
      var r = await W.api('POST', '/api/companies/assign', {groups: groups});
      CG.tick = {}; CG.co = {}; CG.br = {}; CG.skip = {}; CG.open = '';
      coReload('cgm', 'Done: ' + r.changed + ' product(s) put under ' + r.companies + ' company(ies).' + (r.made.length ? ' New companies made: ' + esc(r.made.join(', ')) + '.' : '') +
        (r.skipped ? ' ' + r.skipped + ' skipped because they already had a company.' : ''));
    } catch (e) { if ($('cgb')) $('cgb').disabled = false; say($('cgm'), esc(e.message)); }
  };

  /* Import screen: the shop's own lists (products with barcodes, vendors, customers / ledger) */
  var _imp = W.SCREENS['import'];
  if (_imp) W.SCREENS['import'] = async function () {
    var r = await _imp.apply(this, arguments);
    if (!W.can('users') || $('v11imp')) return r;
    var box = function (k, t, hint) {
      return '<div class="card"><h3>' + t + '</h3><p class="muted">' + hint + '</p><div class="row"><label>File (.xlsx or .csv)<input type="file" id="v11f_' + k + '" accept=".xlsx,.csv"></label>' +
        '<button type="button" class="sec2" onclick="v11Imp(\'' + k + '\',1)">Check only</button><button type="button" onclick="v11Imp(\'' + k + '\',0)">Import</button></div><div id="v11m_' + k + '"></div></div>';
    };
    $('main').insertAdjacentHTML('afterbegin', '<div id="v11imp"><h2>Import your lists</h2>' +
      box('products', 'Products with barcodes', 'Columns ITEM_CODE (barcode) and ITEM_FULL_NAME (name); BRAND and SALE_PRICE are used if there. A product listed twice is added once. Unit and packing are read from the name; Unilever and P&G brands go under their company. Products already in the ERP (same barcode) are skipped.') +
      box('vendors', 'Vendors', 'Column NAME (PHONE_NUMBER and CITY if there). Vendors already in the ERP are skipped.') +
      box('ledger', 'Customers and ledger list', 'Column NAME, with group rows like RECEIVABLE, BAD DEBITS, CASH AT BANK, LOAN ACCOUNT, FIX ASSETS, STAF SALARY ACCOUNT, EXPENSES, TRANSPORTER EXPENCES and PAIDUP CAPITAL. Customers become parties, GADI NO ... become vehicles, the rest become accounts in the chart of accounts.') + '</div>');
    return r;
  };
  W.v11Imp = async function (k, dry) {
    var f = $('v11f_' + k).files[0], m = $('v11m_' + k);
    if (!f) return say(m, 'Choose a file first');
    say(m, (dry ? 'Checking ' : 'Importing ') + esc(f.name) + ' ...', true);
    var r;
    try { r = await W.api('POST', '/api/v11/import/' + k + (dry ? '?dry=1' : ''), null, await f.arrayBuffer(), f.name); } catch (e) { return say(m, esc(e.message)); }
    var n = function (x) { return Number(x || 0).toLocaleString('en-US'); }, h;
    if (k === 'products') {
      h = '<b>' + n(r.rows) + '</b> products in the file' + (r.twice ? ' (' + n(r.twice) + ' listed twice, counted once)' : '') + '. With barcode: ' + n(r.with_barcode) + '. ' +
        'Units: ' + Object.keys(r.units).map(function (u) { return u + ' ' + n(r.units[u]); }).join(', ') + '. Packing read from the name: ' + n(r.with_packing) + '. ' +
        'Under companies: ' + (Object.keys(r.companies).map(function (c) { return esc(c) + ' ' + n(r.companies[c]); }).join(', ') || 'none') + '.' +
        (dry ? (r.already ? ' Already in the ERP: ' + n(r.already) + '.' : '') + ' Nothing saved yet. Press Import to add them.' : '<br><b>Added ' + n(r.added) + '</b>, already there ' + n(r.skipped) + '.');
      if (r.notes_count) h += '<details style="margin-top:6px"><summary>' + n(r.notes_count) + ' note(s) about barcodes</summary><ul>' + r.notes.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul></details>';
    } else {
      var a = Object.keys(r.added).map(function (g) { return esc(g) + ' ' + n(r.added[g]); }).join(', ') || 'nothing new';
      h = (dry ? 'Will add: ' : '<b>Added:</b> ') + a + '. ' + (r.already ? 'Already in the ERP: ' + n(r.already) + '. ' : '') + (dry ? 'Nothing saved yet. Press Import to add them.' : '') +
        (r.existing_accounts.length ? '<br>Used existing accounts: ' + r.existing_accounts.map(esc).join('; ') : '') +
        (r.errors.length ? '<div class="msg e">Not added: ' + r.errors.map(esc).join('<br>') + '</div>' : '');
    }
    m.innerHTML = '<div class="msg k">' + h + '</div>';
    if (!dry) { try { await W.loadMasters(); } catch (x) {} }
  };

  /* Purchase report / sale report */
  var RP = {side: 'purchase', item: ''};
  W.SCREENS.purrep = async function (side) {
    side = side === 'sale' ? 'sale' : 'purchase'; RP = {side: side, item: ''};
    await W.loadMasters(); try { await loadCompanies(); } catch (x) {}
    W.DCAT = null;
    var P = side === 'purchase', d0 = W.today().slice(0, 8) + '01';
    var parties = (W.PARTS || []).filter(function (p) { return p.kind === (P ? 'supplier' : 'customer'); }).sort(function (a, b) { return a.name.localeCompare(b.name); });
    var opt = function (v, t) { return '<option value="' + esc(v) + '">' + esc(t) + '</option>'; };
    $('main').innerHTML = '<h2>' + (P ? 'Purchase report' : 'Sale report') + '</h2><div class="card noprint"><div class="row" style="flex-wrap:wrap">' +
      '<label>From<input id="rpf" type="date" value="' + d0 + '"></label><label>To<input id="rpt" type="date" value="' + W.today() + '"></label>' +
      '<label>' + (P ? 'Vendor (party)' : 'Customer') + '<select id="rpp">' + opt('', 'All') + parties.map(function (p) { return opt(p.id, p.name); }).join('') + '</select></label>' +
      '<label>Company<select id="rpc">' + opt('', 'All companies') + CO.list.map(function (c) { return opt(c.id, c.name); }).join('') + opt('none', 'No company') + '</select></label>' +
      '<label>Brand<select id="rpb"></select></label><label>Packing<select id="rpk"></select></label>' +
      '<label style="min-width:240px">Item (optional)' + W.itemPick('', 'rpItem(this)') + '</label>' +
      '<label>Show<select id="rps">' + opt('in', P ? 'Purchases' : 'Sales') + opt('back', P ? 'Purchase returns' : 'Sale returns') + opt('net', P ? 'Purchases less returns' : 'Sales less returns') + '</select></label>' +
      '<label>Group by<select id="rpg">' + opt('bill', 'Bill-wise') + opt('line', 'Every item line (detail)') + opt('item', 'Item-wise') + opt('party', P ? 'Vendor-wise' : 'Customer-wise') +
      opt('company', 'Company-wise') + opt('brand', 'Brand-wise') + opt('packing', 'Packing-wise') + opt('date', 'Date-wise') + opt('month', 'Month-wise') + '</select></label>' +
      '<button id="rpgo" type="button">Show</button></div></div><div class="card"><div id="rpr"></div></div>';
    var fillBP = function () {
      var c = $('rpc').value, pool = (W.ITEMS || []).filter(function (i) { return !c || (c === 'none' ? !i.company_id : String(i.company_id) === c); });
      var bs = uniq(pool.map(function (i) { return i.rbrand; }).concat(c && c !== 'none' && coOf(c) ? coOf(c).brands : [])), ps = uniq(pool.map(function (i) { return i.packing; }));
      $('rpb').innerHTML = opt('', 'All brands') + bs.map(function (b) { return opt(b, b); }).join('') + opt('none', 'No brand');
      $('rpk').innerHTML = opt('', 'All packings') + ps.map(function (b) { return opt(b, b); }).join('') + opt('none', 'Not set');
    };
    $('rpc').onchange = fillBP; fillBP();
    $('rpgo').onclick = rpRun; rpRun();
  };
  W.rpItem = function (el) { var it = W.findItem(el.value); RP.item = it ? it.id : ''; if (el.value.trim() && !it) say($('rpr'), 'No single item matches "' + esc(el.value) + '"'); };
  async function rpRun() {
    var P = RP.side === 'purchase', ps = {from: $('rpf').value, to: $('rpt').value, party_id: $('rpp').value, company_id: $('rpc').value, brand: $('rpb').value,
      packing: $('rpk').value, item_id: RP.item, show: $('rps').value, group: $('rpg').value};
    var qs = Object.keys(ps).filter(function (k) { return ps[k] !== '' && ps[k] != null; }).map(function (k) { return k + '=' + encodeURIComponent(ps[k]); }).join('&'), d;
    try { d = await get('/api/' + RP.side + '-report?' + qs); } catch (e) { return say($('rpr'), esc(e.message)); }
    var T = d.total, money = function (k) { return {h: {gross: 'Gross amount', disc: 'Discount', tax: 'GST + FED', adv: 'Advance tax', net: 'Net amount'}[k], r: 1, f: function (r) { return f2(r[k]); }, csv: function (r) { return r[k]; }}; };
    var txt = function (h, k) { return {h: h, k: k}; }, num = function (h, k, fn) { return {h: h, r: 1, f: function (r) { return fn ? fn(r[k]) : r[k]; }, csv: function (r) { return r[k]; }}; };
    var pl = P ? 'Vendor' : 'Customer', g = d.group, cols = [];
    if (g === 'bill') cols = [txt('Date', 'date'), txt('Bill no.', 'number'), txt('Type', 'doc'), txt(pl, 'party')].concat(P ? [txt('Vendor bill no.', 'vendor_inv')] : []).concat([num('Lines', 'lines')]);
    else if (g === 'line') cols = [txt('Date', 'date'), txt('Bill no.', 'number'), txt('Type', 'doc'), txt(pl, 'party'), txt('Item', 'item'), txt('Barcode', 'barcode'), txt('Company', 'company'), txt('Brand', 'brand'), txt('Packing', 'packing'), num('Rate', 'rate', f2)];
    else if (g === 'item') cols = [txt('Item', 'item'), txt('Barcode', 'barcode'), txt('Company', 'company'), txt('Brand', 'brand'), txt('Packing', 'packing'), num('Bills', 'bills'), num('Avg rate', 'avg_rate', f2)];
    else if (g === 'party') cols = [txt(pl, 'party'), num('Bills', 'bills')];
    else if (g === 'company') cols = [txt('Company', 'company'), num('Bills', 'bills')];
    else if (g === 'brand') cols = [txt('Brand', 'brand'), txt('Company', 'company'), num('Bills', 'bills')];
    else if (g === 'packing') cols = [txt('Packing', 'packing'), num('Bills', 'bills')];
    else cols = [txt(g === 'date' ? 'Date' : 'Month', g), num('Bills', 'bills')];
    cols.push(num('Qty', 'qty', fq));
    if (T.kg) cols.push(num('Weight kg', 'kg', fq));
    cols.push(money('gross'), money('disc'));
    if (T.tax || d.rows.some(function (r) { return r.tax; })) cols.push(money('tax'));
    if (T.adv || d.rows.some(function (r) { return r.adv; })) cols.push(money('adv'));
    cols.push(money('net'));
    if (g === 'item') cols.push(num('Net rate / unit', 'avg_net', f2));
    var foot = cols.map(function (c, i) {
      if (i === 0) return '<b>Total</b>';
      var k = {Qty: 'qty', 'Weight kg': 'kg', 'Gross amount': 'gross', Discount: 'disc', 'GST + FED': 'tax', 'Advance tax': 'adv', 'Net amount': 'net'}[c.h];
      if (k) return '<b>' + (k === 'qty' || k === 'kg' ? fq(T[k]) : f2(T[k])) + '</b>';
      return c.h === 'Bills' || c.h === 'Lines' ? '<b>' + (c.h === 'Bills' ? T.bills : T.lines) + '</b>' : '';
    });
    var sel = function (id) { var e = $(id); return e && e.value ? e.options[e.selectedIndex].text : ''; };
    var fl = [['Company', sel('rpc')], ['Brand', sel('rpb')], [pl, sel('rpp')], ['Packing', sel('rpk')], ['Item', RP.item && W.itemOf(RP.item) ? W.itemOf(RP.item).label : '']].filter(function (x) { return x[1]; });
    var card = function (t, v) { return '<div class="stat"><span>' + t + '</span><b>' + v + '</b></div>'; };
    $('rpr').innerHTML = '<p style="margin:0 0 6px"><b>' + esc((P ? 'Purchase report' : 'Sale report') + ' · ' + sel('rps') + ' · ' + sel('rpg')) + '</b> &middot; ' + esc(d.from) + ' to ' + esc(d.to) +
      (fl.length ? ' &middot; ' + fl.map(function (x) { return esc(x[0] + ': ' + x[1]); }).join(' &middot; ') : '') + '</p>' +
      '<div class="cards">' + card('Bills', T.bills) + card('Quantity', fq(T.qty)) + (T.kg ? card('Weight', fq(T.kg) + ' kg') : '') + card('Gross', 'Rs ' + f2(T.gross)) + card('Discount', 'Rs ' + f2(T.disc)) +
      (T.tax ? card('GST + FED', 'Rs ' + f2(T.tax)) : '') + card('Net amount', 'Rs ' + f2(T.net)) + '</div>' +
      (d.rows.length ? '<div style="overflow-x:auto">' + W.table(cols, d.rows, {foot: foot}) + '</div>' + W.tools((P ? 'purchase' : 'sale') + '-report-' + d.from + '-to-' + d.to + '.csv', cols, d.rows)
        : '<p class="muted">Nothing found for these filters.</p>');
  }
})();
