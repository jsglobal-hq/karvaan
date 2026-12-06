/* Karvaan v11 - Purchase Invoice laid out like the shop's purchase invoice, and Purchase Return at the vendor's own cost.
   v12i: credit days for the whole bill, or for each item separately (the vendor gives sugar 7 days, oil 30 days on one bill).
   v12j: expiry date of each item.  v12l: vendor gatepass number; vehicle number on the purchase return.
   Line:  G. Amount = Qty x Cost Price;  less Disc %;  add GST % and FED % (on the amount after Disc);  less Spe. Disc %;  = Net Amount.
          GST in Cost Price: the cost price already has GST inside it, so GST = amount after Disc x GST % / (100 + GST %) and nothing is added on top.
          Both are shown; the ticked one is used.
   Bill:  Net Amount Bef. Inv. Disc - Invoice Discount + Advance Tax % = Net Amount.  Include in TP = Yes puts the invoice discount into the item cost.
   Return: choose the vendor, scan the barcode, type the quantity; the cost is that vendor's own last purchase cost.
   v17pr: hooks for the market-style purchase screen (pifast.js): W.pxApi, W.pxAfter (after every refresh), W.pxScreen, W.pxSaved.
   The server checks and computes everything again. */
(function () {
  var W = window, D = document;
  if (!W.SCREENS || !W.SCREENS.doc) return;
  var oldDoc = W.SCREENS.doc;
  function $(id) { return D.getElementById(id); }
  function n0(x) { x = +x; return isFinite(x) ? x : 0; }
  function P(x) { return Math.round(n0(x) * 100); }                       // rupees -> paisa, percent -> hundredths
  function of(a, h) { return h ? Math.round(a * h / 10000) : 0; }        // amount x percent, half up like the server
  function esc(s) { return W.esc(String(s == null ? '' : s)); }
  function f2(p) { return (Math.round(p) / 100).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function fq(x) { return W.fm(Math.round(n0(x) * 1000) / 1000); }
  function v(id) { var e = $(id); return e ? e.value : ''; }
  function blank(x) { return x === '' || x == null; }
  function pct(x) { return Math.round(x * 100) / 100; }
  function vehOpts() { return '<option value="">No vehicle / not our fare</option>' + (W.PARTS || []).filter(function (p) { return p.kind === 'transporter'; }).map(function (p) { return '<option value="' + p.id + '">' + esc(p.name) + '</option>'; }).join(''); }
  function loadFares() {
    var vid = v('pveh'); X.fares = null; X.fareVid = vid; refresh();
    if (!vid) return;
    W.api('GET', '/api/fares?vehicle_id=' + encodeURIComponent(vid), 0, 0, 0, 1).then(function (d) {
      if (X.fareVid !== vid) return; X.fares = {};
      d.items.forEach(function (r) { var x = r['in'] !== '' ? r['in'] : r.in_all; if (x !== '' && x != null) X.fares[r.item_id] = +x; });
      refresh();
    }).catch(function () {});
  }
  var X = {t: '', rows: [], info: {}, fares: null, fareVid: '', cdItem: false, cdDays: {}};

  var ONES = 'Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen'.split(' ');
  var TENS = '- - Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety'.split(' ');
  function w999(n) { var o = []; if (n >= 100) { o.push(ONES[Math.floor(n / 100)], 'Hundred'); n %= 100; } if (n >= 20) { o.push(TENS[Math.floor(n / 10)]); n %= 10; } if (n) o.push(ONES[n]); return o.join(' '); }
  function words(p) {
    p = Math.round(Math.abs(p)); var r = Math.floor(p / 100), ps = p % 100, parts = [];
    [[1e9, 'Billion'], [1e6, 'Million'], [1e3, 'Thousand'], [1, '']].forEach(function (d) { var q = Math.floor(r / d[0]); r = r % d[0]; if (q) parts.push(w999(q) + (d[1] ? ' ' + d[1] : '')); });
    return (parts.join(' ') || 'Zero') + (ps ? ' and ' + w999(ps) + ' Paisa' : '') + ' Only';
  }

  function css() {
    if ($('pxcss')) return;
    var s = D.createElement('style'); s.id = 'pxcss';
    s.textContent = '.px-w,.px-box,.px-words,.px-t{--px-bg:#fff;--px-tot:#f2f5f8;--px-line:#d6dde5;--px-line2:#e3e8ee;--px-mut:#5b6877;--px-hd:#1f3a5f;--px-big:#1f3a5f;--px-up:#9b2f2f;--px-dn:#1e8449}' +
      '.px-w{overflow-x:auto;border:1px solid var(--px-line);border-radius:8px;background:transparent}' +
      '.px-t{border-collapse:separate;border-spacing:0;width:100%;font-size:12px}.px-t.pi{min-width:1640px}' +
      '.px-t.pi th:nth-child(-n+3),.px-t.pi td:nth-child(-n+3){position:sticky;z-index:1;background:var(--px-bg)}.px-t.pi th:nth-child(-n+3){background:var(--cf-th,#1f3a5f);z-index:2}' +
      '.px-t.pi tr.tot td:nth-child(-n+3){background:var(--px-tot)}.px-t.pi th:nth-child(1),.px-t.pi td:nth-child(1){left:0;width:38px;min-width:38px;max-width:38px;text-align:center}' +
      '.px-t.pi th:nth-child(2),.px-t.pi td:nth-child(2){left:38px;width:112px;min-width:112px;max-width:112px}' +
      '.px-t.pi th:nth-child(3),.px-t.pi td:nth-child(3){left:150px;width:210px;min-width:210px;max-width:210px;box-shadow:2px 0 0 var(--px-line)}' +
      '.px-t.pi input.ipick{min-width:0!important}' +
      '.px-t th{background:#1f3a5f;color:#fff;font-weight:600;font-size:11px;padding:7px 4px;text-align:center;line-height:1.2}' +
      '.px-t td{border-bottom:1px solid var(--px-line2);padding:3px 3px;vertical-align:top}' +
      '.px-t input{padding:5px 5px;font-size:12px;text-align:right;width:100%;box-sizing:border-box}' +
      '.px-t input.pxb{text-align:left}.px-t input.ipick{text-align:left;min-width:210px!important}' +
      '.px-t .c{color:var(--px-mut);font-size:10.5px;display:block;text-align:right;margin-top:2px}.px-t .cl{text-align:left}' +
      '.px-t td.n{text-align:right;white-space:nowrap;padding-top:8px}.px-t tr.tot td{font-weight:700;background:var(--px-tot);border-top:2px solid #1f3a5f;padding:7px 4px}' +
      '.px-t a.l{font-size:16px;line-height:26px;padding:0 4px}' +
      '.px-t a.pxg{cursor:pointer;display:block;text-align:right;white-space:nowrap;color:var(--px-mut);text-decoration:none}.px-t a.pxg.on{color:inherit;font-weight:700}.px-t a.pxg:hover{text-decoration:underline}' +
      '.px-t th a.pxall{display:block;color:inherit;opacity:.8;font-weight:400;font-size:10px;text-transform:none;letter-spacing:0;cursor:pointer;text-decoration:underline;margin-top:3px}' +
      '.px-up{color:var(--px-up)}.px-dn{color:var(--px-dn)}' +
      '.px-ft{display:grid;grid-template-columns:1.4fr 1fr 1fr;gap:14px;margin-top:14px;align-items:start}@media(max-width:900px){.px-ft{grid-template-columns:1fr}}' +
      '.px-box{border:1px solid var(--px-line);border-radius:8px;padding:10px 12px;background:transparent}.px-box h3{margin:0 0 8px;font-size:14px;color:var(--px-hd)}' +
      '.px-box table{width:100%;border-collapse:collapse}.px-box td{padding:5px 2px;border-bottom:1px solid var(--px-line2);font-size:13px}.px-box td.n{text-align:right}' +
      '.px-box tr.big td{font-size:17px;font-weight:700;color:var(--px-big)}.px-box input,.px-box select{width:120px;text-align:right}' +
      '.px-words{border:1px solid var(--px-line);border-radius:8px;padding:9px 10px;margin-bottom:10px;font-size:13px;background:transparent}.px-words span{color:var(--px-mut)}' +
      '#pcds{margin:10px 0 0;padding:10px 12px;border:1px solid #bfdbfe;border-radius:10px;background:#eff6ff;font-size:13px;color:#1b2430}#pcds b{color:#1e3a8a}' +
      '#pcds table{border-collapse:collapse;margin-top:6px;width:auto;min-width:min(640px,100%)}#pcds th{background:#dbeafe;color:#1e3a8a;font-size:11.5px;font-weight:600;padding:5px 10px;text-align:left}' +
      '#pcds td{padding:4px 10px;border-bottom:1px solid #dbeafe;font-size:13px}#pcds .r{text-align:right}#pcds input.pcd{width:84px;text-align:right;padding:5px 6px}#pcdp{margin-top:8px}' +
      '#pcds .cdm{display:none;font-size:11px;color:#64748b;white-space:nowrap}' +
      '@media(max-width:700px){#pcds table{min-width:0;width:100%}#pcds th,#pcds td{padding:4px 5px}#pcds th:nth-child(4),#pcds td:nth-child(4){display:none}#pcds .cdm{display:block}#pcds input.pcd{width:64px}}' +
      '#pexs{margin:10px 0 0;padding:10px 12px;border:1px solid #fde68a;border-radius:10px;background:#fffbeb;font-size:13px;color:#1b2430}#pexs b{color:#92400e}' +
      '#pexs table{border-collapse:collapse;margin-top:6px;width:auto;min-width:min(560px,100%)}#pexs th{background:#fef3c7;color:#92400e;font-size:11.5px;font-weight:600;padding:5px 10px;text-align:left}' +
      '#pexs td{padding:4px 10px;border-bottom:1px solid #fde68a;font-size:13px}#pexs .r{text-align:right}#pexs input.pexp{width:150px;padding:5px 6px}' +
      '@media(max-width:700px){#pexs table{min-width:0;width:100%}#pexs th,#pexs td{padding:4px 5px}#pexs th:nth-child(4),#pexs td:nth-child(4){display:none}#pexs input.pexp{width:132px}}';
    D.head.appendChild(s);
  }

  /* ---------- maths (same steps as the server) ---------- */
  function calc(r) {
    var qm = Math.round(n0(r.qty) * 1000), G = Math.round(qm * P(r.rate) / 1000);
    if (X.t === 'PR') return {qm: qm, G: G, net: G, disc: 0, gst: 0, fed: 0, spd: 0};
    var disc = of(G, P(r.disc_pct)) + Math.max(0, P(r.disc_amt)), a1 = G - disc, gr = P(r.gst_rate);   // v13b: Disc % and / or a flat Rs on the item
    var gI = gr ? Math.round(a1 * gr / (10000 + gr)) : 0, gA = of(a1, gr), onM = !!r.gst_mrp, onI = !onM && !!r.gst_incl;   // gI: GST inside the cost price, gA: GST on top of the amount
    var mrp = P(r.mrp), unit = mrp && gr ? Math.round(mrp * gr / (10000 + gr)) : 0, gM = Math.round(qm * unit / 1000);   // v12y 3rd Schedule: GST on the M.R.P. (x 18/118 per unit)
    var gst = onM ? gM : onI ? gI : gA, fed = of(a1, P(r.fed_rate)), a2 = a1 + (onI ? 0 : gst) + fed, spd = of(a2, P(r.spd_pct));
    return {qm: qm, G: G, disc: disc, a1: a1, gI: gI, gA: gA, gM: gM, mrp: mrp, onI: onI, onM: onM, gst: gst, fed: fed, spd: spd, net: a2 - spd};
  }
  function bill() {
    var rows = X.rows.filter(function (r) { return r.item_id; }), sub = 0;
    X.rows.forEach(function (r) { r._c = null; });
    rows.forEach(function (r) { r._c = calc(r); sub += r._c.net; });
    var d = X.t === 'PI' ? Math.min(Math.max(P(v('pid')), 0), sub) : 0, left = d, inc = v('pinc') === '1';
    var atr = X.t === 'PI' ? Math.min(Math.max(P(v('dat')), 0), 10000) : 0, at = 0;
    rows.forEach(function (r, i) {
      var c = r._c, share = i === rows.length - 1 ? left : (sub ? Math.floor(d * c.net / sub) : 0);
      left -= share; c.after = c.net - share; c.stock = inc ? c.after : c.net; c.at = of(c.after, atr); at += c.at;
    });
    return {rows: rows, sub: sub, disc: d, at: at, total: sub - d + at};
  }

  /* ---------- item / vendor info from the server ---------- */
  function key(r) { return r.item_id + '_' + v('dp'); }
  function getInfo(r) {
    var k = key(r);
    if (X.info[k]) return Promise.resolve(X.info[k]);
    var u = '/api/purchase/item-info?item_id=' + encodeURIComponent(r.item_id) + (v('dp') ? '&party_id=' + encodeURIComponent(v('dp')) : '');
    return W.api('GET', u, 0, 0, 0, 1).then(function (x) { X.info[k] = x; return x; }).catch(function () { return null; });
  }
  function setField(i, f, val) {
    var r = X.rows[i]; if (!r) return;
    r[f] = val; var e = $('p' + f + i); if (e) e.value = blank(val) || val === 0 ? '' : val;
  }
  function applyInfo(i, inf) {                       // fill only the boxes the user has not typed in
    var r = X.rows[i]; if (!r || !inf) return;
    if (X.t === 'PR') { if (X.ref) return; var vd0 = inf.vendor; r.rate = vd0 && vd0.found ? vd0.cost : ''; return; }   // v13b: from a bill: that bill's cost
    var vd = inf.vendor;
    if (vd && vd.found) {
      if (!r._t.rate) setField(i, 'rate', vd.cost_price);           // last cost price from this vendor; type a new one if it changed
      if (vd.new) ['disc_pct', 'gst_rate', 'fed_rate', 'spd_pct'].forEach(function (f) { if (!r._t[f]) setField(i, f, vd[f] || ''); });
      if (vd.new && !r._t.gst_incl) r.gst_incl = vd.gst_incl ? 1 : 0;   // same GST basis as this vendor's last bill of the item
      if (vd.new && !r._t.gst_mrp) { r.gst_mrp = vd.gst_mrp ? 1 : 0; if (r.gst_mrp) r.gst_incl = 0; }
    } else if (!r._t.rate && inf.last_rate) setField(i, 'rate', inf.last_rate);   // not bought from this vendor yet: the item's last purchase rate
    if (!r._t.sale && inf.sale_price) setField(i, 'sale', inf.sale_price);
    if (!r._t.mrp && inf.mrp) setField(i, 'mrp', inf.mrp);
  }

  /* ---------- grid ---------- */
  function newRow() { return {item_id: '', bc: '', qty: '', rate: '', _t: {}}; }
  var COLS_PI = [['S.No', 38], ['Barcode', 112], ['Description', 210], ['Qty', 62], ['Cost Price', 78], ['G. Amount', 90], ['Disc %', 56], ['Disc Rs', 66], ['GST %', 56], ['GST in Cost Price<a class="pxall" onclick="pxGstAll(1)">use for all</a>', 96], ['GST on Amount<a class="pxall" onclick="pxGstAll(0)">use for all</a>', 96], ['3rd Schedule: GST on M.R.P.<a class="pxall" onclick="pxGstAll(2)">use for all</a>', 104], ['FED %', 56],
    ['Spe. Disc %', 60], ['Net Amount', 96], ['Net TP', 80], ['Last TP / Date', 86], ['TP Diff', 64], ['Sale Price', 76], ['Old Sale Price', 76], ['M.R.P.', 70],
    ['GP Amount (%)', 98], ['Current Stock', 66], ['', 24]];
  var COLS_PR = [['S.No', 34], ['Barcode', 130], ['Description', 280], ['Qty', 90], ['Purchase Cost', 110], ['Amount', 120], ['Bought / Returned', 130], ['Current Stock', 90], ['', 26]];
  function gridHead() {
    return '<tr>' + (X.t === 'PI' ? COLS_PI : COLS_PR).map(function (c) { return '<th style="min-width:' + c[1] + 'px">' + c[0] + '</th>'; }).join('') + '</tr>';
  }
  function billDays() { return Math.max(0, Math.floor(n0(v('dcd')))); }
  function rowDays(r) { return blank(r.cd) ? billDays() : Math.floor(n0(r.cd)); }
  function dueOf(days) {
    var d = new Date(v('dd')); if (isNaN(d)) return '';
    d.setDate(d.getDate() + (+days || 0));
    return ('0' + d.getDate()).slice(-2) + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + d.getFullYear();
  }
  function inp(r, i, f, extra) {
    return '<input id="p' + f + i + '" type="number" min="0" step="any" value="' + esc(blank(r[f]) || r[f] === 0 ? '' : r[f]) + '" oninput="pxSet(' + i + ',\'' + f + '\',this.value)"' + (extra || '') + '>';
  }
  function barcodeCell(r, i) {
    return '<td><input class="pxb" id="pbc' + i + '" value="' + esc(r.bc || '') + '" placeholder="Scan barcode" autocomplete="off" onkeydown="pxBarKey(' + i + ',event,this)" onchange="pxBar(' + i + ',this)"></td>';
  }
  function rowPI(r, i) {
    var last = i === X.rows.length - 1 ? ' data-addrow="pxAdd" data-i="' + i + '"' : '';
    return '<tr><td class="n">' + (i + 1) + '</td>' + barcodeCell(r, i) + '<td>' + W.itemPick(r.item_id, 'pxPick(' + i + ',this)') + '</td>' +
      '<td>' + inp(r, i, 'qty') + '</td><td>' + inp(r, i, 'rate') + '<span class="c" id="pR' + i + '"></span></td><td class="n" id="pG' + i + '"></td>' +
      '<td>' + inp(r, i, 'disc_pct') + '<span class="c" id="pD' + i + '"></span></td>' +
      '<td>' + inp(r, i, 'disc_amt', ' title="Flat discount in rupees on this item (the whole line)"') + '</td>' +
      '<td>' + inp(r, i, 'gst_rate') + '</td>' +
      '<td class="n"><a class="pxg" id="pM' + i + '" onclick="pxGstOn(' + i + ',1)" title="GST is already inside the cost price: take it out, add nothing"></a><span class="c" id="pMu' + i + '"></span></td>' +
      '<td class="n"><a class="pxg" id="pA' + i + '" onclick="pxGstOn(' + i + ',0)" title="Add GST on top of the amount after Disc %"></a><span class="c" id="pAu' + i + '"></span></td>' +
      '<td class="n"><a class="pxg" id="pS' + i + '" onclick="pxGstOn(' + i + ',2)" title="3rd Schedule goods: GST on the retail price printed on the pack (M.R.P. x Qty x 18/118), added on top"></a><span class="c" id="pSu' + i + '"></span></td>' +
      '<td>' + inp(r, i, 'fed_rate') + '<span class="c" id="pF' + i + '"></span></td>' +
      '<td>' + inp(r, i, 'spd_pct') + '<span class="c" id="pX' + i + '"></span></td>' +
      '<td class="n"><b id="pN' + i + '"></b></td><td class="n" id="pT' + i + '"></td><td class="n" id="pL' + i + '"></td><td class="n" id="pI' + i + '"></td>' +
      '<td>' + inp(r, i, 'sale') + '</td><td class="n" id="pO' + i + '"></td><td>' + inp(r, i, 'mrp', last) + '</td>' +
      '<td class="n" id="pP' + i + '"></td><td class="n" id="pK' + i + '"></td>' +
      '<td><a class="l" title="Remove this row" onclick="pxDel(' + i + ')">&times;</a></td></tr>';
  }
  function rowPR(r, i) {
    var last = i === X.rows.length - 1 ? ' data-addrow="pxAdd" data-i="' + i + '"' : '';
    return '<tr><td class="n">' + (i + 1) + '</td>' + barcodeCell(r, i) + '<td>' + W.itemPick(r.item_id, 'pxPick(' + i + ',this)') + '<span class="c cl" id="pV' + i + '"></span></td>' +
      '<td>' + inp(r, i, 'qty', last) + '</td><td class="n" id="pC' + i + '"></td><td class="n"><b id="pN' + i + '"></b></td><td class="n" id="pB' + i + '"></td><td class="n" id="pK' + i + '"></td>' +
      '<td><a class="l" title="Remove this row" onclick="pxDel(' + i + ')">&times;</a></td></tr>';
  }
  function totRow() {
    return X.t === 'PI'
      ? '<tr class="tot"><td></td><td></td><td>Total</td><td class="n" id="pTq"></td><td></td><td class="n" id="pTG"></td><td class="n" id="pTD"></td><td class="n" id="pTDa"></td><td></td><td class="n" id="pTM"></td><td class="n" id="pTA"></td><td class="n" id="pT3"></td>' +
        '<td class="n" id="pTF"></td><td class="n" id="pTX"></td><td class="n" id="pTN"></td><td colspan="9"></td></tr>'
      : '<tr class="tot"><td></td><td></td><td>Total</td><td class="n" id="pTq"></td><td></td><td class="n" id="pTN"></td><td colspan="3"></td></tr>';
  }
  function render() {
    var t = $('pxt'); if (!t) return;
    if (!X.rows.length) X.rows.push(newRow());
    if (X.cdItem) X.rows.forEach(function (r) { if (r.item_id && r.cd === undefined) r.cd = X.cdDays[r.item_id] != null ? X.cdDays[r.item_id] : ''; });
    t.innerHTML = gridHead() + X.rows.map(X.t === 'PI' ? rowPI : rowPR).join('') + totRow();
    refresh();
  }
  function put(id, h) { var e = $(id); if (e) e.innerHTML = h; }
  function refresh() {
    var b = bill(), T = {q: 0, G: 0, D: 0, S: 0, M: 0, A: 0, F: 0, X: 0, N: 0}, retail = 0, purch = 0, vendorName = $('dp') && $('dp').selectedIndex >= 0 ? $('dp').options[$('dp').selectedIndex].text : '';
    X.rows.forEach(function (r, i) {
      var c = r._c, inf = r.item_id ? X.info[key(r)] : null, it = r.item_id ? W.itemOf(r.item_id) : null;
      if (X.t === 'PR') {
        var vd = inf && inf.vendor, note = '';
        if (r.item_id) {
          if (!v('dp')) note = '<span class="pill bad">Choose the vendor first</span>';
          else if (X.ref) note = 'From ' + esc(X.ref.number) + (r._max != null ? ' &middot; can return ' + fq(r._max) : '');
          else if (!inf) note = 'Finding this vendor\'s cost...';
          else if (!vd || !vd.found) note = '<span class="pill bad">Never bought from ' + esc(vendorName) + '</span>';
          else note = 'Last bill ' + esc(vd.number) + ' (' + esc(vd.date) + ')';
        }
        put('pV' + i, note);
        put('pC' + i, c && X.ref ? f2(P(r.rate)) : c && vd && vd.found ? f2(P(vd.cost)) : (c ? '-' : ''));
        put('pB' + i, vd && vd.found ? fq(vd.bought) + ' / ' + fq(vd.returned) : '');
        put('pK' + i, it ? fq(inf && inf.stock != null ? inf.stock : it.on_hand) : '');
        put('pN' + i, c ? f2(c.net) : '');
        if (c) { T.q += c.qm; T.N += c.net; }
        return;
      }
      if (!c) { ['pG', 'pR', 'pD', 'pM', 'pMu', 'pA', 'pAu', 'pS', 'pSu', 'pF', 'pX', 'pN', 'pT', 'pL', 'pI', 'pO', 'pP', 'pK'].forEach(function (k) { put(k + i, ''); }); return; }
      T.q += c.qm; T.G += c.G; T.D += c.disc; T.Da = (T.Da || 0) + Math.max(0, P(r.disc_amt)); T.S += c.gst; T.M += c.gI; T.A += c.gA; T.T3 = (T.T3 || 0) + c.gM; T.F += c.fed; T.X += c.spd; T.N += c.net;
      var ntp = c.qm ? c.stock * 1000 / c.qm : 0, ltp = inf ? P(inf.last_tp) : 0, diff = ltp ? ntp - ltp : 0;
      var sale = blank(r.sale) ? 0 : P(r.sale), gp = sale ? sale - ntp : 0;
      if (sale) { retail += Math.round(c.qm * sale / 1000); purch += c.stock; }
      put('pG' + i, f2(c.G)); put('pD' + i, c.disc ? f2(c.disc) : ''); put('pF' + i, c.fed ? f2(c.fed) : ''); put('pX' + i, c.spd ? f2(c.spd) : '');
      put('pN' + i, f2(c.net));
      var vd2 = inf && inf.vendor, lr = vd2 && vd2.found ? [vd2.cost_price, vd2.number + ', ' + vd2.date + ', this vendor'] : (inf && inf.last_rate ? [inf.last_rate, inf.last_rate_no + ', ' + inf.last_rate_date + ', ' + inf.last_rate_party] : null);
      put('pR' + i, lr ? '<span title="' + esc(lr[1]) + '">last ' + f2(P(lr[0])) + '</span>' : '');
      var onA = !c.onI && !c.onM;
      put('pM' + i, (c.onI ? '&#9673; ' : '&#9675; ') + f2(c.gI));
      put('pA' + i, (onA ? '&#9673; ' : '&#9675; ') + f2(c.gA));
      put('pS' + i, (c.onM ? '&#9673; ' : '&#9675; ') + (c.mrp ? f2(c.gM) : (c.onM ? '<span class="px-up">Enter M.R.P.</span>' : '-')));
      var eM = $('pM' + i), eA = $('pA' + i), eS = $('pS' + i); if (eM) eM.className = 'pxg' + (c.onI ? ' on' : ''); if (eA) eA.className = 'pxg' + (onA ? ' on' : ''); if (eS) eS.className = 'pxg' + (c.onM ? ' on' : '');
      put('pMu' + i, 'without GST ' + f2(c.a1 - c.gI)); put('pAu' + i, 'on ' + f2(c.a1)); put('pSu' + i, c.mrp ? 'on M.R.P. ' + f2(c.mrp) : '');
      put('pT' + i, (ltp && diff > 0.5 ? '<span class="px-up">&#9650;</span> ' : ltp && diff < -0.5 ? '<span class="px-dn">&#9660;</span> ' : '') + f2(ntp));
      put('pL' + i, ltp ? f2(ltp) + '<span class="c">' + esc(inf.last_date || '') + '</span>' : '-');
      put('pI' + i, ltp ? f2(diff) : '-');
      put('pO' + i, it ? f2(P(it.sale_price)) : '');
      put('pP' + i, sale && ntp ? f2(gp) + '<span class="c">(' + pct(gp * 100 / ntp) + '%)</span>' : '-');
      put('pK' + i, fq(inf && inf.stock != null ? inf.stock : (it ? it.on_hand : 0)));
    });
    put('pTq', fq(T.q / 1000)); put('pTN', f2(T.N));
    if (X.t === 'PI') {
      put('pTG', f2(T.G)); put('pTD', T.D ? f2(T.D) : ''); put('pTDa', T.Da ? f2(T.Da) : ''); put('pTM', T.M ? f2(T.M) : ''); put('pTA', T.A ? f2(T.A) : ''); put('pT3', T.T3 ? f2(T.T3) : ''); put('pc2', f2(T.S)); put('pTF', T.F ? f2(T.F) : ''); put('pTX', T.X ? f2(T.X) : '');
      put('pc1', f2(b.sub)); put('pc4', f2(b.at)); put('pc5', f2(b.total)); X.total = b.total; W.pxDrv();
      if (!v('pveh')) put('pfare', '-');
      else if (!X.fares) put('pfare', '...');
      else { var fare = 0, miss = []; b.rows.forEach(function (r) { var rt = X.fares[r.item_id]; if (rt > 0) fare += Math.round(r._c.qm * P(rt) / 1000); else { var it2 = W.itemOf(r.item_id); miss.push(it2 ? it2.label : 'item'); } });
        put('pfare', miss.length ? '<span class="pill bad">No fare: ' + esc(miss.join(', ')) + '</span>' : f2(fare)); }
      put('pg1', f2(retail)); put('pg2', f2(purch)); put('pg3', f2(retail - purch)); put('pg4', (purch ? pct((retail - purch) * 100 / purch) : 0) + '%');
      cdBox(b); expBox();
    } else {
      put('pc1', fq(T.q / 1000)); put('pc5', f2(b.total));
    }
    put('pwords', b.total ? esc(words(b.total)) : '-');
    if (typeof W.pxAfter === 'function') { try { W.pxAfter(b); } catch (e) {} }   // v17pr
  }
  function cdBox(b) {                                // v12i: its own box under the items: every chosen item with a credit days box, and the payment parts
    var box = $('pcds'); if (!box) return;
    if (!X.cdItem) { box.style.display = 'none'; box.innerHTML = ''; box._sig = ''; return; }
    var idx = [], bd = billDays();
    X.rows.forEach(function (r, i) { if (r.item_id) idx.push(i); });
    var sig = idx.map(function (i) { return i + ':' + X.rows[i].item_id; }).join(',') || '-';
    box.style.display = '';
    if (box._sig !== sig) {                          // build again only when the items change, so typing keeps its place
      box._sig = sig;
      box.innerHTML = '<div><b>Credit days of each item</b> <span class="muted">&middot; an empty box takes the bill credit days (<span id="pcdb"></span>)</span></div>' +
        (idx.length ? '<table><tr><th>Item</th><th class="r">Net Amount</th><th class="r">Credit days</th><th>Due on</th></tr>' + idx.map(function (i) {
          var r = X.rows[i], it = W.itemOf(r.item_id);
          return '<tr><td>' + esc(it ? it.label : '') + '</td><td class="r" id="pCa' + i + '"></td><td class="r"><input class="pcd" id="pcd' + i + '" type="number" min="0" max="365" step="1" value="' +
            esc(blank(r.cd) ? '' : r.cd) + '" oninput="pxSet(' + i + ',\'cd\',this.value)"><span class="cdm" id="pCm' + i + '"></span></td><td id="pCd' + i + '"></td></tr>';
        }).join('') + '</table><div id="pcdp"></div>' : '<p class="muted" style="margin:6px 0 0">Choose the items above. Each item comes here with its own credit days box.</p>');
    }
    put('pcdb', bd + ' days');
    idx.forEach(function (i) {
      var r = X.rows[i], e = $('pcd' + i);
      if (e && e.placeholder !== String(bd)) e.placeholder = bd;
      put('pCa' + i, r._c ? f2(r._c.after + r._c.at) : '');
      put('pCd' + i, dueOf(rowDays(r))); put('pCm' + i, 'due ' + dueOf(rowDays(r)));
    });
    var grp = {};
    b.rows.forEach(function (r) { var d = rowDays(r), g = grp[d] || (grp[d] = 0); grp[d] = g + r._c.after + r._c.at; });
    var keys = Object.keys(grp).map(Number).sort(function (a, c) { return a - c; });
    put('pcdp', keys.length ? '<b>Payment to the vendor due ' + (keys.length > 1 ? 'in ' + keys.length + ' parts' : 'in one part') + ':</b> ' + keys.map(function (k) {
      return dueOf(k) + ' <b>Rs ' + f2(grp[k]) + '</b> <span class="muted">(' + k + ' days)</span>';
    }).join(' &nbsp;&middot;&nbsp; ') : '');
  }
  function expBox() {                                // v12j: expiry date of each item, in its own box under the items
    var box = $('pexs'); if (!box) return;
    var idx = []; X.rows.forEach(function (r, i) { if (r.item_id) idx.push(i); });
    if (!idx.length) { box.style.display = 'none'; box.innerHTML = ''; box._sig = ''; return; }
    var sig = idx.map(function (i) { return i + ':' + X.rows[i].item_id; }).join(',');
    box.style.display = '';
    if (box._sig !== sig) {                          // build again only when the items change, so typing keeps its place
      box._sig = sig;
      box.innerHTML = '<div><b>Expiry date of each item</b> <span class="muted">&middot; leave it empty if the item has no expiry. You get an alert before the goods expire.</span></div>' +
        '<table><tr><th>Item</th><th class="r">Qty</th><th>Expiry date</th><th></th></tr>' + idx.map(function (i) {
          var r = X.rows[i], it = W.itemOf(r.item_id);
          return '<tr><td>' + esc(it ? it.label : '') + '</td><td class="r" id="pEq' + i + '"></td><td><input type="date" class="pexp" id="pexp' + i + '" value="' + esc(r.exp || '') +
            '" oninput="pxSet(' + i + ',\'exp\',this.value)" onchange="pxSet(' + i + ',\'exp\',this.value)"></td><td class="muted" id="pEd' + i + '"></td></tr>';
        }).join('') + '</table>';
    }
    idx.forEach(function (i) {
      var r = X.rows[i], t = '';
      put('pEq' + i, n0(r.qty) ? fq(r.qty) : '');
      if (r.exp) { var dd = Math.round((new Date(r.exp) - new Date(v('dd'))) / 864e5); t = isNaN(dd) ? '' : dd < 0 ? '<span style="color:#b91c1c">before the bill date</span>' : dd + ' days from the bill date'; }
      put('pEd' + i, t);
    });
  }
  function locked() { var p = (W.PARTS || []).filter(function (x) { return String(x.id) === String(v('dp')); })[0]; return !!(p && +p.lock_credit); }
  function loadCdDays() {
    var pid = v('dp');
    return W.api('GET', '/api/purchase/item-days?party_id=' + encodeURIComponent(pid), 0, 0, 0, 1).then(function (d) {
      if (v('dp') === pid) X.cdDays = d || {};
    }).catch(function () { X.cdDays = {}; });
  }
  function cdMode(m) {
    X.cdItem = m === 'item' && !locked();
    var s = $('pcdm'); if (s) { s.value = X.cdItem ? 'item' : 'bill'; s.disabled = locked(); }
    var n = $('pcdn'); if (n) n.textContent = locked() ? 'Credit days are locked for this vendor' : X.cdItem ? 'Write the days of each item in the box under the items' : '';
    if (!X.cdItem) { render(); return; }
    X.rows.forEach(function (r) { if (!r._t.cd) delete r.cd; });
    loadCdDays().then(function () { if (X.cdItem) render(); });
  }
  W.pxCdMode = cdMode;
  W.pxRows = function () { return X.t === 'PI' ? X.rows : []; };   // v12m: the tins / gallons box reads the oil on the bill
  /* v13b: the items of this bill for "Update Product Price" (shown after saving) */
  W.pxPriceRows = function () {
    if (!X || X.t !== 'PI') return null;
    var b = bill(), seen = {}, out = [];
    b.rows.forEach(function (r) {
      var c = r._c, inf = X.info[key(r)], q = c.qm / 1000;
      var o = seen[r.item_id];
      if (!o) { o = seen[r.item_id] = {item_id: +r.item_id, qty: 0, cost: 0, bill_sale: blank(r.sale) ? 0 : n0(r.sale), bill_mrp: blank(r.mrp) ? 0 : n0(r.mrp),
        bill_last_tp: inf && inf.last_tp ? n0(inf.last_tp) : 0, bill_last_date: inf ? inf.last_date || '' : ''}; out.push(o); }
      o.qty += q; o.cost += c.stock / 100;
    });
    out.forEach(function (o) { o.ntp = o.qty ? Math.round(o.cost * 100 / o.qty) / 100 : 0; delete o.cost; });
    return {party: $('dp') && $('dp').selectedIndex >= 0 ? $('dp').options[$('dp').selectedIndex].text : '', date: v('dd'), lines: out};
  };
  /* v13b: the draft (adhi entry) of this bill - read it, and put it back after the screen is drawn again */
  W.pxDraftGet = function () {
    if (!X || !X.t || !$('pxt')) return null;
    return {t: X.t, cdItem: !!X.cdItem, gstAll: X.gstAll || 0, rn: X.rn ? X.rn.id : null, ref: X.ref || null,
      rows: X.rows.map(function (r) { var o = {}; Object.keys(r).forEach(function (k) { o[k] = r[k]; }); o._t = Object.assign({}, r._t || {}); return o; })};
  };
  W.pxDraftSet = async function (d) {
    if (!d || !X || X.t !== d.t) return false;
    if (d.rn) { try { X.rn = await W.api('GET', '/api/recv/' + d.rn, 0, 0, 0, 1); if (X.rn.status !== 'open') X.rn = null; } catch (e) { X.rn = null; } }
    X.gstAll = d.gstAll || 0; X.ref = d.ref || null;
    X.rows = (d.rows || []).filter(Boolean).map(function (r) { r._t = r._t || {}; return r; });
    if (!X.rows.length) X.rows = [newRow()];
    if (X.t === 'PI' && d.cdItem && !locked()) cdMode('item'); else render();
    X.rows.forEach(function (r) { if (r.item_id) getInfo(r).then(function () { refresh(); }); });
    return true;
  };
  W.pxGpCheck = function () {                         // v12l: the same gatepass of this vendor already on another bill?
    var gp = v('pgp').trim(), pid = v('dp'), el = $('pgpw'); if (!el) return;
    if (!gp || !pid) { el.innerHTML = ''; return; }
    W.api('GET', '/api/gatepass/check?party_id=' + encodeURIComponent(pid) + '&gatepass=' + encodeURIComponent(gp), 0, 0, 0, 1).then(function (r) {
      el.innerHTML = r.warning ? '<br><span style="color:#b45309">' + esc(r.warning) + '</span>' : '';
    }).catch(function () {});
  };
  function focusQ(i) { var q = $('pqty' + i); if (q) { q.focus(); try { q.select(); } catch (x) {} } }
  function bad(t) { var m = $('dm'); if (m) m.innerHTML = '<div class="msg e">' + esc(t) + '</div>'; }

  function setItem(i, it) {
    var r = X.rows[i]; if (!r) return;
    if (!it) { r.item_id = ''; render(); return; }
    var same = String(r.item_id) === String(it.id);
    r.item_id = it.id; r.bc = it.barcode || '';
    if (!same) {
      delete r.cd; delete r.exp;
      r._t = {}; r.rate = ''; r.disc_pct = ''; r.disc_amt = ''; r.gst_rate = ''; r.fed_rate = ''; r.spd_pct = ''; r.sale = it.sale_price || ''; r.mrp = ''; r.gst_incl = X.gstAll === 1 ? 1 : 0; r.gst_mrp = X.gstAll === 2 ? 1 : 0;
      if (X.t === 'PR') r.rate = '';
    }
    if ($('dm')) $('dm').innerHTML = '';
    render(); focusQ(i);
    getInfo(r).then(function (inf) {
      var now = X.rows[i];
      if (!now || String(now.item_id) !== String(it.id)) return;
      if (inf && (!same || X.t === 'PR')) applyInfo(i, inf);
      refresh();
    });
  }
  W.pxSet = function (i, f, val) { var r = X.rows[i]; if (!r) return; r[f] = val; r._t[f] = true; refresh(); };
  W.pxRef = function () { refresh(); };
  W.pxDrv = function () {                                // v13j: what the vendor is still owed on this bill after paid now and the driver's freight
    var el = $('pdfb'); if (!el) return;
    el.textContent = f2((X.total || 0) - P(v('dpa')) - P(v('pdf')));
  };
  function gstOn(r, k) { r.gst_incl = k === 1 ? 1 : 0; r.gst_mrp = k === 2 ? 1 : 0; r._t.gst_incl = r._t.gst_mrp = true; }      // k: 0 on amount, 1 in cost price, 2 3rd Schedule (M.R.P.)
  W.pxGstOn = function (i, k) { var r = X.rows[i]; if (!r || !r.item_id) return; gstOn(r, +k || 0); refresh(); };
  W.pxGstAll = function (k) { X.gstAll = +k || 0; X.rows.forEach(function (r) { if (r.item_id) gstOn(r, X.gstAll); }); refresh(); };
  W.pxDel = function (i) { X.rows.splice(i, 1); render(); };
  W.pxAdd = function (i) {
    var r = X.rows[i]; if (!r || !r.item_id) return false;
    if (i === X.rows.length - 1) X.rows.push(newRow());
    render(); var b = $('pbc' + (i + 1)); if (b) b.focus(); return true;
  };
  W.pxAddRow = function () { X.rows.push(newRow()); render(); var b = $('pbc' + (X.rows.length - 1)); if (b) b.focus(); };
  W.pxBarKey = function (i, e, el) {
    if (e.key !== 'Enter') return;
    e.preventDefault();
    var val = el.value.trim(), r = X.rows[i], pick = el.closest('tr').querySelector('.ipick');
    if (!val) { if (pick) pick.focus(); return; }
    var it = W.findItem(val), pk = !it && W.packOf ? W.packOf(val) : null;
    if (pk) { packRow(i, pk); return; }
    if (!it) { r.bc = val; bad('No item has barcode "' + val + '". Type the item name in Description.'); if (pick) pick.focus(); return; }
    if (String(r.item_id) === String(it.id)) focusQ(i); else setItem(i, it);
  };
  W.pxBar = function (i, el) {
    var val = el.value.trim(), r = X.rows[i]; if (!r || !val || val === (r.bc || '')) return;
    var it = W.findItem(val), pk = !it && W.packOf ? W.packOf(val) : null;
    if (pk) { packRow(i, pk); return; }
    if (it && String(r.item_id) !== String(it.id)) setItem(i, it); else r.bc = val;
  };
  /* v15h: a weight packet barcode (Item Barcode Printing): its KG item; each scan of the packet adds its weight (500 GM = 0.5 KG).
     The qty and the rate stay in KG. */
  var packing = false;                               // the box being redrawn fires its own change event: once only
  function packRow(i, pk) {
    var r = X.rows[i]; if (!r || packing) return;
    packing = true;
    try {
      var same = String(r.item_id) === String(pk.item.id), q = Math.round(((same ? n0(r.qty) : 0) + pk.kg) * 1000) / 1000;
      r.bc = pk.code;
      if (!same) setItem(i, pk.item);
      r = X.rows[i]; if (!r) return;
      r.qty = q; r._t = r._t || {}; r._t.qty = true; r.bc = pk.code;
      render(); focusQ(i); refresh();
      var m = $('dm');
      if (m) m.innerHTML = '<div class="msg k">' + esc(pk.item.name) + ': ' + esc(pk.label) + ' packet = ' + pk.kg + ' KG. Qty is in KG: now ' + q + ' KG (' +
        (Math.round(q / pk.kg * 1000) / 1000) + ' packets). For more packets type the total KG (packets x ' + pk.kg + '). The rate is per KG.</div>';
    } finally { packing = false; }
  }
  W.pxPick = function (i, el) {
    var it = W.findItem(el.value);
    if (!it && el.value.trim()) { bad('No single item matches "' + el.value + '". Type more of the name, pick from the list, or scan the barcode.'); return; }
    setItem(i, it);
  };

  /* ---------- header events ---------- */
  function due() {
    var d = new Date(v('dd')); if (isNaN(d)) return;
    d.setDate(d.getDate() + (+v('dcd') || 0)); put('ddue', 'Due ' + d.toISOString().slice(0, 10));
  }
  function onVendor() {
    if (X.ref && String(v('dp')) !== String(X.ref.party_id)) X.ref = null;          // v13b: another vendor: not that bill any more
    var pid = v('dp'), p = (W.PARTS || []).filter(function (x) { return String(x.id) === String(pid); })[0];
    X.info = {};
    if (X.t === 'PI') {
      $('dcd').value = p ? (p.credit_days || 0) : 0; due(); $('pntn').value = '';
      X.cdDays = {};
      if (X.cdItem || locked()) cdMode(X.cdItem ? 'item' : 'bill'); else { var cs = $('pcdm'); if (cs) cs.disabled = false; var cn = $('pcdn'); if (cn) cn.textContent = ''; }
      $('dk').innerHTML = '<option value="">None</option>';
      loadPOs(pid);
      if (p) {
        W.api('GET', '/api/purchase/party-info?party_id=' + encodeURIComponent(pid), 0, 0, 0, 1).then(function (x) { if (v('dp') === String(pid) && !v('pntn')) $('pntn').value = x.ntn || ''; }).catch(function () {});
        W.api('GET', '/api/contracts?type=PC&status=open', 0, 0, 0, 1).then(function (ks) {
          if (v('dp') !== String(pid)) return;
          $('dk').innerHTML = '<option value="">None</option>' + ks.filter(function (k) { return k.party === p.name; }).map(function (k) {
            return '<option value="' + k.id + '">' + esc(k.number) + ' (pending ' + W.fm(k.pending_qty) + ')</option>'; }).join('');
        }).catch(function () {});
      }
    }
    X.rows.forEach(function (r, i) {
      if (!r.item_id) return;
      if (X.t === 'PR') r.rate = '';
      getInfo(r).then(function (inf) { if (X.rows[i] === r) { applyInfo(i, inf); refresh(); } });
    });
    refresh();
  }
  function loadPOs(pid) {                            // the vendor's P.O.s that still have goods to come
    var sel = $('dpo'); if (!sel) return;
    sel.innerHTML = '<option value="">None</option>';
    if (!pid) return;
    W.api('GET', '/api/po?party_id=' + encodeURIComponent(pid), 0, 0, 0, 1).then(function (ps) {
      if (v('dp') !== String(pid)) return;
      sel.innerHTML = '<option value="">None</option>' + ps.filter(function (p) { return p.status === 'Pending' || p.status === 'Partially Received'; }).map(function (p) {
        return '<option value="' + p.id + '">' + esc(p.number + ' (' + p.date + ', pending ' + fq(p.pending) + ')') + '</option>'; }).join('');
      if (X.pickPO) { sel.value = String(X.pickPO); X.pickPO = null; if (sel.value) onPO(); }
    }).catch(function () {});
  }
  async function onPO() {
    var id = v('dpo'); if (!id) return;
    var po = await W.api('GET', '/api/po/' + id, 0, 0, 0, 1);
    if ($('dk')) $('dk').value = '';
    if ($('dg') && po.godown_id) $('dg').value = String(po.godown_id);
    X.rows = po.lines.filter(function (l) { return l.pending > 0; }).map(function (l) {
      var it = W.itemOf(l.item_id) || {};
      return {item_id: l.item_id, bc: it.barcode || '', qty: l.pending, rate: l.rate, sale: it.sale_price || '', _t: {rate: true}};
    });
    if (!X.rows.length) X.rows = [newRow()];
    render();
    X.rows.forEach(function (r, i) { if (r.item_id) getInfo(r).then(function (inf) { if (X.rows[i] === r) { applyInfo(i, inf); refresh(); } }); });
    var m = $('dm'); if (m) m.innerHTML = '<div class="msg k">Filled from ' + esc(po.number) + ': the pending quantity at the P.O. cost price. Change the quantity to what actually came; the rest stays pending on the P.O.</div>';
    if (X.rn) rnApply();
  }
  function rnApply() {                                 // v12w: the quantities the godown incharge received (good goods, damaged left out)
    var rn = X.rn; if (!rn) return;
    var have = {}, rows = [];
    X.rows.forEach(function (r) { if (r.item_id) have[r.item_id] = r; });
    rn.lines.forEach(function (l) {
      if (!(l.good > 0)) return;
      var r = have[l.item_id], it = W.itemOf(l.item_id) || {};
      if (r) { r.qty = l.good; rows.push(r); } else rows.push({item_id: l.item_id, bc: it.barcode || '', qty: l.good, rate: '', sale: it.sale_price || '', _t: {}});
    });
    X.rows = rows.length ? rows : [newRow()];
    render();
    X.rows.forEach(function (r, i) { if (r.item_id) getInfo(r).then(function (inf) { if (X.rows[i] === r) { applyInfo(i, inf); refresh(); } }); });
    var dmg = rn.lines.filter(function (l) { return l.damaged > 0; }).map(function (l) { return l.item + ' ' + W.fm(l.damaged) + ' ' + l.unit; });
    var m = $('dm'); if (m) m.innerHTML = '<div class="msg k">Filled from ' + esc(rn.number) + ' (received by ' + esc(rn.by) + (rn.vehicle ? ', vehicle ' + esc(rn.vehicle) : '') + (rn.po ? ', ' + esc(rn.po) : '') +
      '): the good goods received. Enter the rates as on the vendor\'s bill.' + (dmg.length ? ' Damaged (not on this bill): ' + esc(dmg.join(', ')) + '.' : '') + '</div>';
  }
  async function onContract() {
    var id = v('dk'); if (!id) return;
    if ($('dpo')) $('dpo').value = '';
    var k = await W.api('GET', '/api/contracts/' + id, 0, 0, 0, 1);
    X.rows = k.lines.filter(function (l) { return l.pending > 0; }).map(function (l) {
      var it = W.itemOf(l.item_id) || {};
      return {item_id: l.item_id, bc: it.barcode || '', qty: l.pending, rate: l.rate, gst_rate: '', sale: it.sale_price || '', _t: {rate: true, gst_rate: true}};
    });
    render();
    X.rows.forEach(function (r, i) { getInfo(r).then(function (inf) { if (X.rows[i] === r) { applyInfo(i, inf); refresh(); } }); });
  }

  /* ---------- saving ---------- */
  function check(b) {
    if (!v('dp')) { bad('Choose the vendor'); return false; }
    if (X.t === 'PI' && n0(v('pdf')) < 0) { bad('Freight paid to driver cannot be below zero'); return false; }
    if (X.t === 'PI' && P(v('pdf')) > 0 && X.total && P(v('pdf')) + P(v('dpa')) > X.total) {
      bad('Freight paid to driver (Rs ' + f2(P(v('pdf'))) + ') and paid now are more than this bill (Rs ' + f2(X.total) + ')'); return false;
    }
    if (!b.rows.length) { bad('Scan or choose at least one item'); return false; }
    for (var i = 0; i < b.rows.length; i++) {
      var r = b.rows[i], it = W.itemOf(r.item_id), nm = it ? it.label : 'the item', inf = X.info[key(r)];
      if (!(n0(r.qty) > 0)) { bad('Enter the quantity of ' + nm); return false; }
      if (X.t === 'PI' && !(n0(r.rate) > 0)) { bad('Enter the cost price of ' + nm); return false; }
      if (X.t === 'PI' && n0(r.disc_amt) < 0) { bad('Disc Rs of ' + nm + ' cannot be below zero'); return false; }
      if (X.t === 'PI' && r._c && r._c.a1 <= 0) { bad('Discount on ' + nm + ' cannot be the whole amount'); return false; }
      if (X.t === 'PI' && r.gst_mrp && !(n0(r.mrp) > 0)) { bad('Enter the M.R.P. of ' + nm + ' (3rd Schedule GST is on the M.R.P.), or choose another GST column'); return false; }
      if (X.t === 'PI' && r.exp && r.exp < v('dd')) { bad('Expiry date of ' + nm + ' is before the bill date'); return false; }
      if (X.t === 'PI' && X.cdItem && !blank(r.cd) && (!(n0(r.cd) >= 0 && n0(r.cd) <= 365) || Math.floor(n0(r.cd)) !== n0(r.cd))) { bad('Credit days of ' + nm + ' must be a whole number from 0 to 365'); return false; }
      if (X.t === 'PR' && X.ref && r._max != null && n0(r.qty) > n0(r._max) + 1e-9) { bad(nm + ': more than can be returned on ' + X.ref.number + ' (' + fq(r._max) + ')'); return false; }
      if (X.t === 'PR' && !X.ref && !(inf && inf.vendor && inf.vendor.found)) { bad(nm + ' was never bought from this vendor, so it cannot be returned to them'); return false; }
    }
    if (X.t === 'PI' && X.rn) {                          // v12w: more on the bill than the godown received?
      var got = {}, sum = {}, over = [];
      X.rn.lines.forEach(function (l) { got[l.item_id] = (got[l.item_id] || 0) + l.good; });
      b.rows.forEach(function (r) { sum[r.item_id] = (sum[r.item_id] || 0) + n0(r.qty); });
      Object.keys(sum).forEach(function (k) { if (sum[k] > (got[k] || 0) + 1e-9) { var it = W.itemOf(k); over.push((it ? it.label : 'item') + ': bill ' + W.fm(sum[k]) + ', received ' + W.fm(got[k] || 0)); } });
      if (over.length && !confirm('This bill has more than the godown received (' + X.rn.number + '):\n' + over.join('\n') + '\n\nSave anyway? The accountant will see this warning.')) return false;
    }
    return true;
  }
  async function save() {
    var b = bill(), m = $('dm'), body;
    if (!check(b)) return;
    if (X.t === 'PI') {
      body = {type: 'PI', date: v('dd'), party_id: v('dp'), godown_id: v('dg'),
        lines: b.rows.map(function (r) {
          var o = {item_id: +r.item_id, qty: n0(r.qty), rate: n0(r.rate), disc_pct: n0(r.disc_pct), disc_amt: n0(r.disc_amt), gst_rate: n0(r.gst_rate), fed_rate: n0(r.fed_rate), spd_pct: n0(r.spd_pct),
            sale_price: blank(r.sale) ? '' : n0(r.sale), mrp: blank(r.mrp) ? '' : n0(r.mrp), gst_incl: r.gst_mrp ? 0 : (r.gst_incl ? 1 : 0), gst_mrp: r.gst_mrp ? 1 : 0};
          if (X.cdItem && !locked() && !blank(r.cd)) o.credit_days = Math.floor(n0(r.cd));     // v12i: credit days of this item
          if (r.exp) o.expiry = r.exp;                                                          // v12j: expiry date of this item
          return o;
        }),
        discount: n0(v('pid')), include_tp: v('pinc') === '1', adv_tax_rate: n0(v('dat')), vendor_inv: v('pvi').trim(), ntn: v('pntn').trim(), vehicle_id: v('pveh'), gatepass: v('pgp').trim(),
        credit_days: +v('dcd') || 0, due_date: '', paid: n0(v('dpa')), cash_account: v('dca'), narration: v('dn'), contract_id: v('dk'), po_id: v('dpo'),
        recv_id: X.rn ? X.rn.id : '', driver_fare: n0(v('pdf')), driver_fare_from: v('pdfa'), driver_fare_note: v('pdfn').trim()};
    } else {
      body = {type: 'PR', date: v('dd'), party_id: v('dp'), godown_id: v('dg'), lines: b.rows.map(function (r) { return {item_id: +r.item_id, qty: n0(r.qty), rate: n0(r.rate) || 1}; }),
        auto_rate: !X.ref, ref_invoice_id: X.ref ? X.ref.id : '', paid: n0(v('dpa')), cash_account: v('dca'), narration: v('dn'), vehicle_no: v('pvn').trim()};
    }
    $('dsb').disabled = true;
    if (X.t === 'PI') { try { W.__pxLastRows = W.pxPriceRows(); } catch (e) { W.__pxLastRows = null; } }   // v13b: for Update Product Price
    try {
      var res = await W.api('POST', '/api/invoices', body), w = res.warnings || [];
      if ($('pno')) $('pno').value = res.number;
      m.innerHTML = '<div class="msg k">Saved ' + esc(res.number) + ' (Rs ' + f2(P(res.total)) + ')' + (res.po ? ' against ' + esc(res.po) + ' (P.O. now ' + esc(res.po_status) + ')' : '') + (res.fare ? ', vehicle fare Rs ' + f2(P(res.fare)) + ' added to the item cost' : '') + '. <a class="l" href="/print/invoice/' + res.id + '?print=1" target="_blank">Print</a> &middot; ' +
        '<a class="l" href="/print/invoice/' + res.id + '" target="_blank">View</a> &middot; <a class="l" onclick="go(\'doc\',\'' + X.t + '\')">New</a></div>' +
        (res.driver_fare ? '<div class="msg k">Freight paid to driver Rs ' + f2(P(res.driver_fare.amount)) + ' saved as ' + esc(res.driver_fare.vno) +
          ' against ' + esc(res.number) + ' (on the vendor\'s account). Still to pay the vendor on this bill: Rs ' + f2(P(res.driver_fare.left)) + '.</div>' : '') +
        (w.length ? '<div class="msg e" style="background:var(--warnbg);color:var(--warn)">' + w.map(esc).join('<br>') + '</div>' : '');
      if (typeof W.pxSaved === 'function') { try { W.pxSaved(res, X.t); } catch (e2) {} }   // v17pr
      W.loadMasters().catch(function () {});
    } catch (e) {
      if (e.pending) { m.innerHTML = '<div class="msg k">' + esc(e.message) + ' <a class="l" onclick="go(\'doc\',\'' + X.t + '\')">New</a> &middot; <a class="l" onclick="go(\'myentries\')">My entries</a></div>'; return; }
      $('dsb').disabled = false; bad(e.message);
    }
  }

  /* v13b: purchase return from the purchase invoice number */
  async function fromBill() {
    var no = v('prinv').trim(); if (!no) { bad('Type the purchase invoice number'); return; }
    var b;
    try { b = await W.api('GET', '/api/returns/from-invoice?type=PR&number=' + encodeURIComponent(no), 0, 0, 0, 1); }
    catch (e) { bad(e.message); return; }
    $('dp').value = String(b.party_id);
    if ($('dp').value !== String(b.party_id)) { bad(b.party + ' is not in the vendor list'); return; }
    X.ref = {id: b.id, number: b.number, party_id: b.party_id}; X.info = {};
    if ($('dg') && b.godown_id) $('dg').value = String(b.godown_id);
    X.rows = b.lines.filter(function (l) { return l.qty > 0; }).map(function (l) {
      var it = W.itemOf(l.item_id) || {};
      return {item_id: l.item_id, bc: it.barcode || '', qty: l.qty, rate: l.rate, _max: l.qty, _t: {rate: true}};
    });
    render();
    X.rows.forEach(function (r) { getInfo(r).then(function () { refresh(); }); });
    var m = $('dm'); if (m) m.innerHTML = '<div class="msg k">' + esc(b.number) + ' (' + esc(b.party) + ', ' + esc(b.date) + '): ' + X.rows.length + ' item(s) filled with all that can be returned, at that bill\'s cost. ' +
      'For part of the bill, lower the quantities (or remove rows).</div>';
  }

  /* ---------- screens ---------- */
  function headPI() {
    return '<h2>Purchase Invoice</h2><div class="card"><div class="row">' +
      '<label>Vendor<select id="dp">' + W.pOpts('supplier',0,1) + '</select></label>' +
      '<label>Invoice #<input id="pno" value="New" disabled style="width:110px"></label>' +
      '<label>Invoice Date<input id="dd" type="date" value="' + W.today() + '"></label>' +
      '<label>Vendor Inv. #<input id="pvi" style="width:120px" autocomplete="off"></label>' +
      '<label>Vendor gatepass #<input id="pgp" style="width:120px" autocomplete="off" onchange="pxGpCheck()"><span id="pgpw" style="font-size:11.5px;font-weight:400"></span></label>' +
      '<label>NTN #<input id="pntn" style="width:130px" autocomplete="off"></label>' +
      '<label>Into godown<select id="dg">' + W.gdOpts() + '</select></label>' +
      '<label>Vehicle (fare to shop)<select id="pveh">' + vehOpts() + '</select></label>' +
      '<label>Credit days<input id="dcd" type="number" min="0" value="0" style="width:70px"></label><span class="muted" id="ddue" style="align-self:center"></span>' +
      '<label>Credit days for<select id="pcdm" onchange="pxCdMode(this.value)"><option value="bill">Whole bill (vendor days)</option><option value="item">Each item separately</option></select>' +
      '<span class="muted" id="pcdn" style="font-size:11.5px;font-weight:400"></span></label>' +
      '<label>Against P.O. (optional)<select id="dpo"><option value="">None</option></select></label>' +
      '<label>Against contract (optional)<select id="dk"><option value="">None</option></select></label></div></div>';
  }
  function headPR() {
    return '<h2>Purchase Return</h2><div class="card"><div class="row">' +
      '<label>Vendor<select id="dp">' + W.pOpts('supplier',0,1) + '</select></label>' +
      '<label>Return #<input id="pno" value="New" disabled style="width:110px"></label>' +
      '<label>Return Date<input id="dd" type="date" value="' + W.today() + '"></label>' +
      '<label>From godown<select id="dg">' + W.gdOpts() + '</select></label>' +
      '<label>Vehicle number<input id="pvn" style="width:130px" autocomplete="off" placeholder="e.g. ABC-1234"></label>' +
      '<label>Purchase invoice # (return against that bill)<input id="prinv" style="width:140px" autocomplete="off" placeholder="PI-000012 or 12"></label>' +
      '<button type="button" class="sec2" id="prinvb" style="align-self:flex-end">Fill from the bill</button></div>' +
      '<p class="muted" style="margin:6px 0 0">Choose the vendor, scan the barcode and type the quantity. The cost is this vendor\'s own last purchase cost (never another vendor\'s).</p></div>';
  }
  function footPI() {
    return '<div class="px-ft"><div><div class="px-words"><span>In Words:</span> <b id="pwords">-</b></div>' +
      '<label style="display:block">Remarks<input id="dn" style="width:100%;box-sizing:border-box"></label>' +
      '<div class="row" style="margin-top:12px"><button id="dsb" type="button">Save purchase invoice</button></div><div id="dm"></div></div>' +
      '<div class="px-box"><h3>Invoice Calculations</h3><table>' +
      '<tr><td>Net Amount Bef. Inv. Disc</td><td class="n" id="pc1">0.00</td></tr>' +
      '<tr><td>GST in this bill</td><td class="n" id="pc2">0.00</td></tr>' +
      '<tr><td>(Less) Invoice Discount</td><td class="n"><input id="pid" type="number" min="0" step="any" placeholder="0" oninput="pxRef()"></td></tr>' +
      '<tr><td>Include in TP</td><td class="n"><select id="pinc" onchange="pxRef()"><option value="0">No</option><option value="1">Yes</option></select></td></tr>' +
      '<tr><td>Advance Tax %</td><td class="n"><input id="dat" type="number" min="0" max="100" step="any" placeholder="0" oninput="pxRef()" style="width:64px"> <span id="pc4">0.00</span></td></tr>' +
      '<tr class="big"><td>Net Amount</td><td class="n" id="pc5">0.00</td></tr>' +
      '<tr><td>Vehicle fare (into item cost)</td><td class="n" id="pfare">-</td></tr>' +
      '<tr><td>Paid now</td><td class="n"><input id="dpa" type="number" min="0" step="any" value="0" oninput="pxDrv()"></td></tr>' +
      '<tr><td>Cash / bank</td><td class="n"><select id="dca" style="width:160px">' + W.cashOpts() + '</select></td></tr>' +
      '<tr class="px-drv"><td title="Delivered rate (pohnch): the freight is in the vendor\'s rate, so what you give the driver is paid for the vendor. ' +
        'It is saved as a payment against this bill (the vendor\'s balance goes down), not as our expense.">Freight paid to driver<br><small class="muted">delivered rate, on the vendor\'s account</small></td>' +
        '<td class="n"><input id="pdf" type="number" min="0" step="any" placeholder="0" oninput="pxDrv()"></td></tr>' +
      '<tr class="px-drv"><td>Freight paid from</td><td class="n"><select id="pdfa" style="width:160px">' + W.cashOpts() + '</select></td></tr>' +
      '<tr class="px-drv"><td>Bilty / vehicle #</td><td class="n"><input id="pdfn" maxlength="60" style="width:150px" autocomplete="off"></td></tr>' +
      '<tr class="big"><td>Vendor balance on this bill</td><td class="n" id="pdfb">0.00</td></tr></table></div>' +
      '<div class="px-box"><h3>GP Calculations</h3><table>' +
      '<tr><td>Net Retail Amount</td><td class="n" id="pg1">0.00</td></tr><tr><td>Net Purchase Amount</td><td class="n" id="pg2">0.00</td></tr>' +
      '<tr><td>GP Amount</td><td class="n" id="pg3">0.00</td></tr><tr class="big"><td>GP %</td><td class="n" id="pg4">0%</td></tr></table></div></div>';
  }
  function footPR() {
    return '<div class="px-ft"><div><div class="px-words"><span>In Words:</span> <b id="pwords">-</b></div>' +
      '<label style="display:block">Remarks<input id="dn" style="width:100%;box-sizing:border-box"></label>' +
      '<div class="row" style="margin-top:12px"><button id="dsb" type="button">Save purchase return</button></div><div id="dm"></div></div>' +
      '<div class="px-box"><h3>Return Calculations</h3><table>' +
      '<tr><td>Total quantity</td><td class="n" id="pc1">0</td></tr><tr class="big"><td>Return amount</td><td class="n" id="pc5">0.00</td></tr>' +
      '<tr><td>Refund received now</td><td class="n"><input id="dpa" type="number" min="0" step="any" value="0"></td></tr>' +
      '<tr><td>Cash / bank</td><td class="n"><select id="dca" style="width:160px">' + W.cashOpts() + '</select></td></tr></table></div><div></div></div>';
  }
  W.pxApi = {X: function () { return X; }, info: function (r) { return r && r.item_id ? X.info[key(r)] : null; }, render: render, refresh: refresh,   // v17pr
    setItem: setItem, newRow: newRow, getInfo: getInfo, save: function () { return save(); }};
  async function screen(t) {
    await W.loadMasters();
    W.DT = t; W.DL = [{}]; W.DCAT = t === 'PI' ? ['Goods', 'Material'] : null;
    X = {t: t, rows: [newRow()], info: {}, fares: null, fareVid: '', cdItem: false, cdDays: {}};
    css();
    $('main').innerHTML = (t === 'PI' ? headPI() : headPR()) + '<div class="card"><div class="px-w"><table class="px-t' + (t === 'PI' ? ' pi' : '') + '" id="pxt"></table></div>' +
      '<div class="row" style="margin-top:6px"><button type="button" class="sec2" onclick="pxAddRow()">+ Item row</button>' +
      '<span class="muted">Scan the barcode (or type the item name). Enter moves to the next box; Enter on the last box of the last row adds a new row.</span></div>' +
      (t === 'PI' ? '<div id="pcds" style="display:none"></div><div id="pexs" style="display:none"></div>' : '') +
      (t === 'PI' ? footPI() : footPR()) + '</div>';
    render();
    $('dp').onchange = onVendor;
    if (t === 'PI') { $('dcd').oninput = function () { due(); refresh(); }; $('dd').addEventListener('input', function () { due(); refresh(); }); due(); $('dk').onchange = onContract; $('pveh').onchange = loadFares; $('dpo').onchange = onPO; }
    $('dsb').onclick = save;
    if (t === 'PR' && $('prinv')) {                       // v13b: the whole bill back at once (lower the quantities for part of it)
      $('prinv').onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); fromBill(); } };
      $('prinvb').onclick = fromBill;
    }
    $('dp').focus();
    if (typeof W.pxScreen === 'function') { try { W.pxScreen(t); } catch (e) {} }   // v17pr
    if (t === 'PI' && W.PI_FROM_PO) {                    // opened from the P.O. list: vendor and items come from the P.O.
      var poid = W.PI_FROM_PO; W.PI_FROM_PO = null;
      try {
        var po = await W.api('GET', '/api/po/' + poid, 0, 0, 0, 1);
        X.pickPO = po.id; $('dp').value = String(po.party_id); onVendor();
      } catch (e) { bad(e.message); }
    }
    if (t === 'PI' && W.PI_FROM_RN) {                    // v12w: opened from the godown's receiving note
      var rnid = W.PI_FROM_RN; W.PI_FROM_RN = null;
      try {
        var rn = await W.api('GET', '/api/recv/' + rnid, 0, 0, 0, 1);
        if (rn.status !== 'open') bad(rn.number + (rn.status === 'billed' ? ' already has its purchase bill ' + rn.invoice : ' is cancelled'));
        else {
          X.rn = rn; $('dp').value = String(rn.party_id);
          if (rn.po_id) X.pickPO = rn.po_id;
          onVendor();
          if ($('dg') && rn.godown_id) $('dg').value = String(rn.godown_id);
          if (!rn.po_id) rnApply();
        }
      } catch (e) { bad(e.message); }
    }
  }
  W.SCREENS.doc = function (t) {
    if (t === 'PI' || t === 'PR') return screen(t);
    return oldDoc.apply(this, arguments);
  };
})();
