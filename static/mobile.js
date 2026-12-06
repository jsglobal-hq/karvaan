/* v15a (v17px14 owner expenses; v17px12f: bill / entry detail, party ledger, recovery list PDF and day plan, goods without a bill): Karvaan mobile app - installs on the phone (home screen icon) and opens a home screen for each job:
   order booking, recovery (due list, money received, cash handed in), loading / unloading, owner figures and approvals.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  var W = window, D = document;
  function $(i) { return D.getElementById(i); }
  function E(s) { return W.esc(s == null ? '' : String(s)); }
  function dmy(x) { x = String(x || ''); return /^\d{4}-\d{2}-\d{2}/.test(x) ? x.slice(8, 10) + '-' + x.slice(5, 7) + '-' + x.slice(0, 4) : x; }
  function fm(n) { return W.fm ? W.fm(n || 0) : String(n || 0); }
  function can(p) { return typeof W.can === 'function' && W.can(p); }
  function get(u) { return W.api('GET', u, null, null, null, 1); }
  var M = { home: null, inst: null, accs: null };
  var CSS = '#mob{max-width:760px;margin:0 auto}#mob h2{margin:6px 0 10px}#mob .tiles{display:grid;grid-template-columns:1fr 1fr;gap:10px}' +
    '#mob .tile{background:#fff;border:1px solid #dbe3ee;border-radius:12px;padding:14px 12px;cursor:pointer;min-height:64px;box-shadow:0 1px 2px rgba(0,0,0,.04)}' +
    '#mob .tile b{display:block;font-size:17px;color:#1e3a8a}#mob .tile span{font-size:13px;color:#64748b}#mob .tile.hot{border-color:#f59e0b;background:#fffbeb}' +
    '#mob .fig{display:grid;grid-template-columns:1fr 1fr;gap:8px}#mob .fig div{background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:8px 10px}' +
    '#mob .fig span{display:block;font-size:12px;color:#64748b}#mob .fig b{font-size:17px}#mob .row1{display:flex;gap:8px;align-items:center;flex-wrap:wrap}' +
    '#mob .li{display:flex;justify-content:space-between;gap:8px;padding:11px 4px;border-bottom:1px solid #eef2f7;cursor:pointer}#mob .li:active{background:#eef2ff}' +
    '#mob .li .n{font-weight:600}#mob .li .s{font-size:12.5px;color:#64748b}#mob .amt{text-align:right;white-space:nowrap}#mob .late{color:#b91c1c;font-weight:600}' +
    '#mob .badge{display:inline-block;padding:1px 7px;border-radius:9px;font-size:12px;background:#fee2e2;color:#991b1b}#mob .badge.o{background:#ffedd5;color:#9a3412}' +
    '#mob .big{font-size:22px;padding:10px;width:100%;box-sizing:border-box}#mob .btn{display:block;width:100%;font-size:18px;padding:12px;margin-top:8px}' +
    '#mob .back{display:inline-block;margin-bottom:6px;cursor:pointer;color:#1d4ed8}#mob table{width:100%;font-size:13.5px}#mob td,#mob th{padding:5px 4px}' +
    '#mob .wa{background:#16a34a;color:#fff;border:0;border-radius:8px}#mob .muted{color:#64748b}#mob .ok{background:#dcfce7;border-radius:10px;padding:12px;margin:8px 0}' +
    '@media(max-width:420px){#mob .tile b{font-size:15.5px}}' +
    '#mob tr[data-j]{cursor:pointer}#mob tr[data-j]:active{background:#eef2ff}#mob tr[data-j] td:first-child b{color:#1d4ed8;text-decoration:underline}' +
    '#mob .li[data-j] .s{color:#1d4ed8;text-decoration:underline}#mob .btn2{display:flex;gap:8px}#mob .btn2 .btn{flex:1;font-size:16px}' +
    '#mob .bt{display:table!important;width:100%!important}#mob .bt td{padding:6px 4px;border-bottom:1px solid #eef2f7;vertical-align:top}#mob .bt .tot td{font-weight:700;border-top:2px solid #cbd5e1}' +
    '#mob .bt .it{font-weight:600}#mob .bt .sm{font-size:12px;color:#64748b}' +
    '#mob .lg{display:flex;justify-content:space-between;gap:8px;padding:9px 4px;border-bottom:1px solid #eef2f7;cursor:pointer}#mob .lg:active{background:#eef2ff}' +
    '#mob .lg .n{color:#1d4ed8;font-weight:600}#mob .lg .s{font-size:12.5px;color:#64748b}#mob .lg .dr{color:#b91c1c;font-weight:600}#mob .lg .cr{color:#15803d;font-weight:600}' +
    '#mob .tb3{display:flex;gap:6px;margin:0 0 10px;flex-wrap:wrap}#mob .tb3 a{flex:1;text-align:center;padding:9px 6px;border:1px solid #cbd5e1;border-radius:9px;background:#fff;color:#1e3a8a;font-weight:600;cursor:pointer;min-width:90px}' +
    '#mob .tb3 a.on{background:#1e3a8a;color:#fff;border-color:#1e3a8a}#mob .pk{display:inline-flex;align-items:center;justify-content:center;width:30px;height:30px;border:2px solid #94a3b8;border-radius:8px;margin-right:8px;flex:0 0 auto;font-size:18px;color:#fff;background:#fff}' +
    '#mob .pk.on{background:#16a34a;border-color:#16a34a}#mob .li .lft{display:flex;align-items:flex-start}#mob .chip{display:inline-block;padding:2px 8px;border-radius:9px;font-size:12px;margin-top:3px}' +
    '#mob .chip.ok{background:#dcfce7;color:#166534}#mob .chip.no{background:#ffedd5;color:#9a3412}#mob .pl{border:1px solid #e2e8f0;border-radius:10px;padding:10px;margin:8px 0;background:#fff}' +
    '#mob .pl.ok{border-color:#86efac;background:#f0fdf4}#mob .pl .row1 button{flex:1;padding:8px 6px;font-size:14px}#mob .ld{border:1px dashed #f59e0b;background:#fffbeb;border-radius:10px;padding:8px 10px;margin:8px 0}' +
    '#mob .lg .bal{font-size:12.5px;color:#334155}#mob .dt{display:flex;gap:8px;align-items:end;flex-wrap:wrap}#mob .dt label{flex:1;min-width:130px}' +
    '@media print{body *{visibility:hidden!important}#mbill,#mbill *{visibility:visible!important}#mbill{position:absolute;left:0;top:0;width:100%}' +
    '#mbill .noprint{display:none!important}}';

  function shell(h) { $('main').innerHTML = '<style>' + CSS + '</style><div id="mob">' + h + '</div>'; }
  function back(to, t) { return '<a class="back" onclick="go(\'mobile\'' + (to ? ',\'' + to + '\'' : '') + ')">&larr; ' + (t || 'Back') + '</a>'; }
  function tile(t, s, go, hot) { return '<div class="tile' + (hot ? ' hot' : '') + '" onclick="' + go + '"><b>' + t + '</b><span>' + (s || '') + '</span></div>'; }
  function phone92(p) { var d = String(p || '').replace(/\D/g, ''); if (/^0\d{10}$/.test(d)) d = '92' + d.slice(1); else if (/^3\d{9}$/.test(d)) d = '92' + d; return /^92\d{10}$/.test(d) ? d : ''; }

  /* ---------- home ---------- */
  async function home() {
    shell('<h2>Karvaan</h2><p class="muted">Loading...</p>');
    var H = M.home = await get('/api/mobile/home'), c = H.can, t = [];
    var h = '<h2>Hello, <span>' + E(H.name) + '</span></h2>';
    if (c.order) { t.push(tile('New order', 'Write a customer\'s order', "go('orders','new')")); t.push(tile('My orders', (H.open_orders || 0) + ' open orders', "go('orders')")); }
    if (c.recover) { t.push(tile('Recovery list', 'Who owes us money', "go('mobile','due')")); if (!H.office) t.push(tile('Mera cash', 'Rs ' + fm(H.my_cash) + ' mere paas', "go('mobile','cash')")); }
    if (c.load) t.push(tile('Load a chalan', (H.to_load || 0) + ' chalans pending', "go('loading')", H.to_load > 0));
    if (c.grn) t.push(tile('Goods received (GRN)', 'Unloading purchased goods', "go('receive')"));
    if (c.approve || c.check) t.push(tile('Approvals', (H.pending || 0) + ' entries pending', "go('mobile','appr')", H.pending > 0));
    if (c.master) t.push(tile('Salesman parties', 'Who looks after which party', "go('mobile','reps')"));
    t.push(tile('My work', 'My tasks', "go('mywork')"));
    h += '<div class="tiles">' + t.join('') + '</div>';
    if (c.reports) h += '<div class="card" style="margin-top:12px" id="mown"><p class="muted">Loading today\'s summary...</p></div>';
    h += installBox();
    shell(h);
    wireInstall();
    if (c.reports) ownerBox().catch(function (e) { $('mown').innerHTML = '<div class="msg e">' + E(e.message) + '</div>'; });
  }
  async function ownerBox() {
    var O = await get('/api/mobile/owner'), f = function (a, b) { return '<div><span>' + a + '</span><b>' + b + '</b></div>'; };
    var exp = O.today_expenses != null;                              // v17px14: expenses in detail
    var h = '<h3 style="margin-top:0">Today\'s summary (' + E(dmy(O.today)) + ')</h3><div class="fig">' +
      f('Today\'s sales', 'Rs ' + fm(O.sale)) + f(exp ? 'Today\'s gross profit' : 'Today\'s profit', 'Rs ' + fm(exp ? O.today_gross : O.profit)) +
      (exp ? f('Today\'s expenses', '<em style="font-style:normal;color:#b91c1c">Rs ' + fm(O.today_expenses) + '</em>') + f('Today\'s net profit', 'Rs ' + fm(O.today_net)) : '') +
      f('Counter (POS) sale', 'Rs ' + fm(O.pos_sale) + ' <small>(' + (O.pos_bills || 0) + ' bill)</small>') +
      f('This month\'s profit', 'Rs ' + fm(O.month_profit)) + (exp ? f('This month\'s expenses', '<em style="font-style:normal;color:#b91c1c">Rs ' + fm(O.month_expenses) + '</em>') : '') + f('Cash', 'Rs ' + fm(O.cash)) + f('Bank', 'Rs ' + fm(O.bank)) +
      f('Stock value', 'Rs ' + fm(O.stock_value)) + f('To receive from customers', 'Rs ' + fm(O.receivable)) + f('To pay suppliers', 'Rs ' + fm(O.payable)) +
      f('Approval pending', (O.pending || 0) + ' <small>(check ' + O.pending_stage.check + ', final ' + O.pending_stage.final + ')</small>') + '</div>';
    if (exp) {
      h += '<h3>Today\'s expenses (' + (O.today_expense_items || []).length + ')</h3>' + ((O.today_expense_items || []).map(function (x) {
        return '<div class="li" style="cursor:default"><span><span class="n">' + E(x.account) + '</span><br><span class="s">' + E(x.vno) + (x.by ? ' &middot; ' + E(x.by) : '') +
          (x.note ? ' &middot; ' + E(x.note) : '') + '</span></span><span class="amt">Rs ' + fm(x.amount) + '</span></div>';
      }).join('') || '<p class="muted">No expenses today.</p>');
      if ((O.month_expense_lines || []).length) h += '<details style="margin-top:8px"><summary style="cursor:pointer;font-weight:600;color:#1e3a8a">This month\'s expenses (from ' + E(dmy(O.month_from)) + '), by account: Rs ' + fm(O.month_expenses) + '</summary>' +
        O.month_expense_lines.map(function (x) { return '<div class="li" style="cursor:default"><span class="n">' + E(x.name) + '</span><span class="amt">Rs ' + fm(x.amount) + '</span></div>'; }).join('') + '</details>';
    }
    if (O.collectors.length) h += '<h3>Collection cash held by each person</h3>' + O.collectors.map(function (x) { return '<div class="li"><span class="n">' + E(x.username) + '</span><span class="amt">Rs ' + fm(x.cash) + '</span></div>'; }).join('');
    if (O.late.length) h += '<h3>Late customers</h3>' + O.late.map(function (x) {
      var late = (x.d1_30 || 0) + (x.d31_60 || 0) + (x.d61_90 || 0) + (x.d90_plus || 0);
      return '<div class="li" onclick="go(\'mobile\',\'p' + x.party_id + '\')"><span><span class="n">' + E(x.party) + '</span><br><span class="s">total Rs ' + fm(x.total) + '</span></span><span class="amt late">Rs ' + fm(late) + ' late</span></div>';
    }).join('') + '<p><a class="l" onclick="go(\'mobile\',\'due\')">Full collection list &rarr;</a></p>';
    $('mown').innerHTML = h;
  }

  /* ---------- install on the phone ---------- */
  W.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); M.inst = e; var b = $('minst'); if (b) b.style.display = ''; });
  function standalone() { return (W.matchMedia && W.matchMedia('(display-mode: standalone)').matches) || W.navigator.standalone === true; }
  function installBox() {
    if (standalone()) return '';
    var ua = W.navigator.userAgent || '', ios = /iphone|ipad|ipod/i.test(ua) || (/Macintosh/.test(ua) && W.navigator.maxTouchPoints > 1);
    if (ios) {
      var crios = /CriOS|FxiOS|EdgiOS/.test(ua);
      return '<div class="card" style="margin-top:12px"><b>App on iPhone</b><p class="muted" style="margin:4px 0">iPhone has no install button (Apple\'s rule). Do these steps:</p><ol style="margin:4px 0 0 18px;padding:0;line-height:1.6">' +
        (crios ? '<li>Tap <b>Share</b> (the &#x2B06;&#xFE0E; box) in the address bar at the top</li>'
               : '<li>Tap <b>&bull;&bull;&bull;</b> (three dots) next to the address bar at the bottom, then <b>Share</b></li>') +
        '<li>Scroll down and tap <b>Add to Home Screen</b> (if it is not there, add it from "Edit Actions")</li>' +
        '<li>Keep <b>Open as Web App</b> on, then tap <b>Add</b></li><li>The app icon appears on the home screen: open it from there</li></ol></div>';
    }
    return '<div class="card" style="margin-top:12px"><b>App on the phone</b><p class="muted" style="margin:4px 0">' +
      'Press the button below: the Karvaan icon will appear on the phone\'s home screen. (In Chrome, menu &rarr; "Install app" / "Add to Home screen" also works.)</p>' +
      '<button id="minst" class="btn" style="display:' + (M.inst ? '' : 'none') + '">Install on the phone</button></div>';
  }
  function wireInstall() {
    var b = $('minst'); if (!b) return;
    b.onclick = async function () { if (!M.inst) return; M.inst.prompt(); try { await M.inst.userChoice; } catch (e) {} M.inst = null; b.style.display = 'none'; };
  }

  /* ---------- recovery: due list ---------- */
  function tabs(on, c) {
    c = c || {};
    return '<div class="tb3"><a data-tb="due" class="' + (on === 'due' ? 'on' : '') + '">All parties</a><a data-tb="rk" class="' + (on === 'rk' ? 'on' : '') + '">Tomorrow\'s list' + (c.tomorrow != null ? ' (' + c.tomorrow + ')' : '') + '</a>' +
      '<a data-tb="ra" class="' + (on === 'ra' ? 'on' : '') + '">Today\'s list' + (c.today != null ? ' (' + c.today + ')' : '') + '</a></div>';
  }
  function wireTabs() { [].forEach.call(D.querySelectorAll('#mob [data-tb]'), function (a) { a.onclick = function () { W.go('mobile', a.getAttribute('data-tb')); }; }); }
  async function dueList() {
    var S = M.rv || (M.rv = { pd: 'kal' });
    shell(back() + '<h2>Recovery list</h2><div id="mtabs">' + tabs('due') + '</div><div class="row1"><input id="mq" class="big" style="flex:1" placeholder="Party name / area / phone" autocomplete="off">' +
      '<label class="chk"><input type="checkbox" id="mlate"> Only late</label></div><div id="msum" class="muted" style="margin:6px 0"></div>' +
      '<div class="row1" style="margin:0 0 8px;font-size:14px"><span>&#9745; tick = </span><select id="mpd" style="padding:6px"><option value="kal">Tomorrow\'s list</option><option value="aaj">Today\'s list</option></select>' +
      '<span class="muted" style="font-size:12.5px">Tick the box of each party to collect from.</span></div>' +
      '<div class="btn2" style="margin:0 0 8px"><button id="mpdfw" class="btn wa">WhatsApp / Share (PDF)</button><button id="mpdfd" class="btn sec2">PDF download / Print</button></div>' +
      '<div id="mpdfm"></div><div id="mlist"></div>');
    var t = null, run = async function () {
      try {
        var r = await get('/api/recovery/due?q=' + encodeURIComponent($('mq').value) + ($('mlate').checked ? '&late=1' : '') + '&pd=' + S.pd);
        if (r.counts) { $('mtabs').innerHTML = tabs('due', r.counts); wireTabs(); }
        $('msum').innerHTML = r.rows.length + ' parties &middot; total owed <b>Rs ' + fm(r.total) + '</b> &middot; late <b class="late">Rs ' + fm(r.late) + '</b>' +
          (r.limited ? ' &middot; only your parties' : '');
        $('mlist').innerHTML = r.rows.map(function (x) {
          var b = x.late ? '<span class="badge' + (x.days < 30 ? ' o' : '') + '">' + x.days + ' days late</span>' : '<span class="s">on time</span>';
          return '<div class="li" data-p="' + x.party_id + '"><span class="lft">' + (x.planned != null ? '<span class="pk' + (x.planned ? ' on' : '') + '" data-k="' + x.party_id + '">' + (x.planned ? '&#10003;' : '') + '</span>' : '') +
            '<span><span class="n">' + E(x.name) + '</span><br><span class="s">' + E(x.city) + (x.last_paid ? ' &middot; aakhri payment ' + E(dmy(x.last_paid)) : '') +
            (x.rep ? ' &middot; ' + E(x.rep) : '') + '</span>' + (x.planned && x.done ? '<br><span class="chip ok">&#10003; contacted</span>' : '') + '</span></span><span class="amt">Rs ' + fm(x.balance) + '<br>' + b + '</span></div>';
        }).join('') || '<p class="muted">Nobody owes anything.</p>';
        [].forEach.call($('mlist').querySelectorAll('[data-p]'), function (el) { el.onclick = function () { W.go('mobile', 'p' + el.getAttribute('data-p')); }; });
        [].forEach.call($('mlist').querySelectorAll('[data-k]'), function (k) {
          k.onclick = async function (ev) {
            ev.stopPropagation();
            var on = !k.classList.contains('on');
            k.classList.toggle('on', on); k.innerHTML = on ? '&#10003;' : '';
            try { var x = await W.api('POST', '/api/recovery/plan', { date: S.pd, party_ids: [+k.getAttribute('data-k')], on: on });
              var c = r.counts || {}; c[S.pd === 'aaj' ? 'today' : 'tomorrow'] = x.count; r.counts = c; $('mtabs').innerHTML = tabs('due', c); wireTabs(); }
            catch (e) { k.classList.toggle('on', !on); k.innerHTML = !on ? '&#10003;' : ''; W.msg($('mpdfm'), e.message); }
          };
        });
      } catch (e) { $('mlist').innerHTML = '<div class="msg e">' + E(e.message) + '</div>'; }
    };
    M.plan = '';
    $('mq').oninput = function () { clearTimeout(t); t = setTimeout(run, 300); }; $('mlate').onchange = run;
    $('mpd').value = S.pd; $('mpd').onchange = function () { S.pd = this.value; run(); };
    wireTabs();
    $('mpdfw').onclick = function () { duePdf(true, this); };
    $('mpdfd').onclick = function () { duePdf(false, this); };
    await run();
  }

  /* ---------- v17px12d: one day's recovery list: who to contact, contacted or not ---------- */
  async function planScreen(which) {
    shell(back('due', 'Recovery list') + '<p class="muted">Loading...</p>');
    var L = await get('/api/recovery/plan?date=' + (which === 'ra' ? 'aaj' : 'kal')), day = which === 'ra' ? 'Today' : 'Tomorrow';
    M.plan = L.date;
    var cnt = { today: which === 'ra' ? L.count : null, tomorrow: which === 'rk' ? L.count : null };
    var h = back() + '<h2>' + day + '\'s collection list <span class="muted" style="font-size:15px">' + E(dmy(L.date)) + '</span></h2>' + tabs(which, cnt) +
      '<div class="fig"><div><span>Parties</span><b>' + L.count + '</b></div><div><span>Contacted / left</span><b><em style="font-style:normal;color:#15803d">' + L.done_count + '</em> / <em style="font-style:normal;color:#b91c1c">' + (L.count - L.done_count) + '</em></b></div>' +
      '<div><span>They owe</span><b>Rs ' + fm(L.total) + '</b></div><div><span>Received ' + day.toLowerCase() + '</span><b>Rs ' + fm(L.received) + '</b></div></div>';
    if (L.left.length) h += '<div class="ld"><b>' + L.left.length + ' parties from the last list are left (not contacted):</b><div style="margin:4px 0">' +
      L.left.map(function (x) { return E(x.name) + ' <span class="muted">(' + E(dmy(x.date)) + ', Rs ' + fm(x.balance) + ')</span>'; }).join('<br>') +
      '</div><button id="mcarry" class="btn" style="font-size:15px">Move all these to ' + day.toLowerCase() + '\'s list</button></div>';
    h += '<div class="btn2" style="margin:8px 0"><button id="mpdfw" class="btn wa">WhatsApp / Share (PDF)</button><button id="mpdfd" class="btn sec2">PDF download / Print</button></div><div id="mpdfm"></div>';
    h += L.rows.length ? L.rows.map(function (x) {
      var ph = phone92(x.phone);
      return '<div class="pl' + (x.ok ? ' ok' : '') + '" data-r="' + x.party_id + '"><div class="row1" style="justify-content:space-between;align-items:flex-start">' +
        '<span><a class="n" style="color:#1d4ed8;cursor:pointer" data-p="' + x.party_id + '">' + E(x.name) + '</a><br><span class="s muted" style="font-size:12.5px">' + E(x.city) +
        (x.phone ? ' &middot; <a href="tel:' + E(x.phone) + '">' + E(x.phone) + '</a>' : '') + '</span></span>' +
        '<span class="amt">Rs ' + fm(x.balance) + (x.late ? '<br><span class="badge' + (x.days < 30 ? ' o' : '') + '">' + x.days + ' days late</span>' : '') + '</span></div>' +
        (x.done ? '<span class="chip ok">&#10003; Contacted' + (x.done_by ? ' (' + E(x.done_by) + (x.done_at ? ' ' + E(x.done_at.slice(11, 16)) : '') + ')' : '') + '</span>' : (+x.received > 0 ? '' : '<span class="chip no">Not contacted</span>')) +
        (+x.received > 0 ? ' <span class="chip ok">Received Rs ' + fm(x.received) + '</span>' : '') + (x.note ? '<div style="font-size:13px;margin-top:4px">&#128172; ' + E(x.note) + '</div>' : '') +
        '<div class="row1" style="margin-top:8px">' + (x.done ? '<button class="sec2" data-un="' + x.party_id + '">Undo contacted</button>' : '<button data-ok="' + x.party_id + '">&#10003; Contacted</button>') +
        (ph ? '<a class="btn wa" style="flex:1;margin:0;padding:8px 6px;font-size:14px;text-align:center;text-decoration:none" target="_blank" href="https://wa.me/' + ph + '?text=' +
          encodeURIComponent('Karvaan: ' + x.name + ', your balance is Rs ' + fm(x.balance) + ' . Kindly make the payment. Thank you.') + '">WhatsApp</a>' : '') +
        '<button class="sec2" data-rm="' + x.party_id + '">Hatao</button></div></div>';
    }).join('') : '<p class="muted">This day\'s list is empty. Go to "All parties" and tick the box of those to collect from.</p>';
    shell(h);
    wireTabs();
    var d = L.date, again = function () { planScreen(which); };
    [].forEach.call(D.querySelectorAll('#mob [data-p]'), function (a) { a.onclick = function () { W.go('mobile', 'p' + a.getAttribute('data-p')); }; });
    [].forEach.call(D.querySelectorAll('#mob [data-ok]'), function (b) {
      b.onclick = async function () {
        var n = prompt('What was said? (optional) - e.g.: will pay 50,000 tomorrow', ''); if (n === null) return;
        b.disabled = true; try { await W.api('POST', '/api/recovery/plan/done', { date: d, party_id: +b.getAttribute('data-ok'), done: true, note: n }); again(); } catch (e) { b.disabled = false; W.msg($('mpdfm'), e.message); }
      };
    });
    [].forEach.call(D.querySelectorAll('#mob [data-un]'), function (b) {
      b.onclick = async function () { b.disabled = true; try { await W.api('POST', '/api/recovery/plan/done', { date: d, party_id: +b.getAttribute('data-un'), done: false }); again(); } catch (e) { b.disabled = false; W.msg($('mpdfm'), e.message); } };
    });
    [].forEach.call(D.querySelectorAll('#mob [data-rm]'), function (b) {
      b.onclick = async function () { if (!confirm('Remove this party from the list?')) return; b.disabled = true; try { await W.api('POST', '/api/recovery/plan', { date: d, party_ids: [+b.getAttribute('data-rm')], on: false }); again(); } catch (e) { b.disabled = false; W.msg($('mpdfm'), e.message); } };
    });
    if ($('mcarry')) $('mcarry').onclick = async function () {
      this.disabled = true; try { await W.api('POST', '/api/recovery/plan', { date: d, party_ids: L.left.map(function (x) { return x.party_id; }), on: true }); again(); } catch (e) { this.disabled = false; W.msg($('mpdfm'), e.message); }
    };
    $('mpdfw').onclick = function () { duePdf(true, this); };
    $('mpdfd').onclick = function () { duePdf(false, this); };
  }

  /* v17px12e: goods gone to the party without a bill (rate pending) */
  function loadsBox(LD, full) {
    if (!LD || !LD.length) return '';
    return '<div class="ld"><b>&#9888; Goods sent, bill / rate still pending (' + LD.length + '):</b><div class="muted" style="font-size:12.5px">This is not in the balance. It comes into the ledger when the bill is made.</div>' +
      LD.map(function (x) {
        return '<div style="margin-top:6px;padding-top:6px;border-top:1px dashed #fcd34d"><b>' + E(x.number) + '</b> ' + E(x.what) + ' &middot; ' + E(dmy(x.date)) + (x.by ? ' &middot; ' + E(x.by) : '') +
          (x.rate_pending ? ' <span class="chip no">rate pending</span>' : (+x.known ? ' <span class="chip ok">~Rs ' + fm(x.known) + '</span>' : '')) +
          (full ? '<div style="font-size:13px">' + x.lines.map(function (l) { return E(l.item) + ': ' + fm(l.qty) + ' ' + E(l.unit) + (+l.rate ? ' @ ' + fm(l.rate) : ' (rate ?)'); }).join('<br>') + '</div>'
            : '<div class="s muted" style="font-size:12.5px">' + x.lines.map(function (l) { return E(l.item) + ' x ' + fm(l.qty); }).join(', ') + '</div>') + '</div>';
      }).join('') + '</div>';
  }

  /* v17px12: the recovery list as a PDF - straight to WhatsApp (the phone's share), or saved / printed */
  async function duePdf(share, btn) {
    var m = $('mpdfm'), old = btn.textContent;
    btn.disabled = true; btn.textContent = 'Making the PDF...'; m.innerHTML = '';
    try {
      var u = M.plan ? '/api/recovery/due-pdf?plan=' + M.plan : '/api/recovery/due-pdf?q=' + encodeURIComponent($('mq').value) + ($('mlate').checked ? '&late=1' : '');
      var r = await fetch(u, { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) { var t = await r.text(); try { t = JSON.parse(t).error; } catch (x) {} throw new Error(t || ('Error ' + r.status)); }
      var blob = await r.blob(), d = (W.pkNow ? W.pkNow() : new Date());
      if (M.plan) d = new Date(M.plan + 'T12:00:00');
      var name = 'Recovery list ' + ('0' + d.getDate()).slice(-2) + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + d.getFullYear() + '.pdf', f = null;
      try { f = new File([blob], name, { type: 'application/pdf' }); } catch (x) {}
      if (share && f && W.navigator.canShare && W.navigator.canShare({ files: [f] })) {
        try { await W.navigator.share({ files: [f], title: name }); return; }
        catch (x) { if (x && x.name === 'AbortError') return; }
      }
      var a = D.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; D.body.appendChild(a); a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 60000);
      m.innerHTML = '<div class="ok">' + E(name) + ' downloaded. Open it in Downloads and send it on WhatsApp or print it.</div>';
    } catch (e) { W.msg(m, e.message); }
    finally { btn.disabled = false; btn.textContent = old; }
  }

  /* ---------- recovery: one party, money received ---------- */
  async function partyScreen(pid) {
    shell(back('due', 'Recovery list') + '<p class="muted">Loading...</p>');
    var P = await get('/api/recovery/party/' + pid);
    if (!M.accs) { try { M.accs = (await get('/api/recovery/accounts')).accounts; } catch (e) { M.accs = [{ code: 'cash', name: 'Cash (mere paas)' }]; } }
    var ph = phone92(P.phone);
    var h = back('due', 'Recovery list') + '<h2 style="margin-bottom:2px">' + E(P.name) + '</h2><p class="muted" style="margin:0 0 8px">' + E(P.city) +
      (P.phone ? ' &middot; <a href="tel:' + E(P.phone) + '">' + E(P.phone) + '</a>' : '') + '</p>' +
      '<div class="fig"><div><span>Total owed</span><b>Rs ' + fm(P.balance) + '</b></div><div><span>Credit limit / days</span><b>' + (P.limit ? 'Rs ' + fm(P.limit) : '-') + ' / ' + P.credit_days + '</b></div></div>' +
      '<button class="btn sec2" style="margin-top:10px" onclick="go(\'mobile\',\'l' + P.party_id + '\')">See the full account (ledger)</button>' + loadsBox(P.loads) +
      (P.plan ? '<div class="pl' + (P.plan.today.done ? ' ok' : '') + '"><b>Recovery list:</b><div class="row1" style="margin-top:6px">' +
        '<button class="' + (P.plan.today.on ? '' : 'sec2') + '" data-pt="aaj">' + (P.plan.today.on ? '&#10003; ' : '+ ') + 'Today\'s list</button>' +
        '<button class="' + (P.plan.tomorrow.on ? '' : 'sec2') + '" data-pt="kal">' + (P.plan.tomorrow.on ? '&#10003; ' : '+ ') + 'Tomorrow\'s list</button></div>' +
        (P.plan.today.done ? '<span class="chip ok">&#10003; Contacted today' + (P.plan.today.by ? ' (' + E(P.plan.today.by) + ')' : '') + '</span>' + (P.plan.today.note ? ' &#128172; ' + E(P.plan.today.note) : '') +
          ' <a class="l" data-pu="1" style="cursor:pointer">undo</a>' : '<button class="btn" data-pok="1" style="font-size:15px">&#10003; Contacted today</button>') + '<div id="mplm"></div></div>' : '') +
      '<div class="card" style="margin-top:10px"><h3 style="margin-top:0">Paise mile</h3>' +
      '<label>Amount (Rs)<input id="mamt" class="big" inputmode="decimal" autocomplete="off"></label>' +
      '<label>Received in<select id="mmode" class="big">' + M.accs.map(function (a) { return '<option value="' + E(a.code) + '">' + E(a.name) + '</option>'; }).join('') + '</select></label>' +
      '<label>Note (optional)<input id="mnote" autocomplete="off" placeholder="e.g. check, who paid"></label>' +
      '<button id="mrec" class="btn">Paise mil gaye - save</button><div id="mres"></div></div>';
    if (P.pending.length) h += '<div class="card"><b>Waiting for approval:</b> ' + P.pending.map(function (x) { return E(x.number) + ' Rs ' + fm(x.amount) + ' (' + E(x.by) + ')'; }).join(', ') + '</div>';
    h += '<div class="card"><h3 style="margin-top:0">Open bills</h3>' + (P.bills.length ? '<table><tr><th>Bill</th><th>Due</th><th class="r">Open</th><th class="r">Late</th></tr>' +
      P.bills.map(function (b) { return '<tr' + (b.journal_id ? ' data-j="' + b.journal_id + '"' : '') + '><td><b style="font-weight:600">' + E(b.invoice || b.vno) + '</b><br><span class="muted">' + E(dmy(b.date)) + '</span></td><td>' + E(dmy(b.due_date)) + '</td><td class="r">' + fm(b.open) + '</td><td class="r' + (b.days_late ? ' late' : '') + '">' + (b.days_late ? b.days_late + ' days' : '-') + '</td></tr>'; }).join('') + '</table>' +
      (P.bills.some(function (b) { return b.journal_id; }) ? '<p class="muted" style="margin:6px 0 0;font-size:12.5px">Click a bill: the full bill opens.</p>' : '') : '<p class="muted">No bill pending.</p>') +
      (P.advance ? '<p>Advance: Rs ' + fm(P.advance) + '</p>' : '') + '</div>';
    if (P.receipts.length) h += '<div class="card"><h3 style="margin-top:0">Pichhli payments</h3>' + P.receipts.map(function (r) { return '<div class="li"' + (r.journal_id ? ' data-j="' + r.journal_id + '"' : '') + '><span>' + E(dmy(r.date)) + ' <span class="s">' + E(r.vno) + '</span></span><span class="amt">Rs ' + fm(r.amount) + '</span></div>'; }).join('') + '</div>';
    if (ph) h += '<a class="btn wa" style="text-align:center;text-decoration:none" target="_blank" href="https://wa.me/' + ph + '?text=' + encodeURIComponent('Karvaan: ' + P.name + ', your balance due is Rs ' + fm(P.balance) + '. Please arrange the payment. Thank you.') + '">Reminder on WhatsApp</a>';
    shell(h);
    [].forEach.call(D.querySelectorAll('#mob [data-j]'), function (el) { el.onclick = function () { W.go('mobile', 'b' + el.getAttribute('data-j')); }; });
    [].forEach.call(D.querySelectorAll('#mob [data-pt]'), function (b) {
      b.onclick = async function () {
        var k = b.getAttribute('data-pt'), on = !P.plan[k === 'aaj' ? 'today' : 'tomorrow'].on;
        b.disabled = true; try { await W.api('POST', '/api/recovery/plan', { date: k, party_ids: [P.party_id], on: on }); partyScreen(pid); } catch (e) { b.disabled = false; W.msg($('mplm'), e.message); }
      };
    });
    if (D.querySelector('#mob [data-pok]')) D.querySelector('#mob [data-pok]').onclick = async function () {
      var n = prompt('What was said? (optional) - e.g.: will pay 50,000 tomorrow', ''); if (n === null) return;
      this.disabled = true; try { await W.api('POST', '/api/recovery/plan/done', { date: 'aaj', party_id: P.party_id, done: true, note: n }); partyScreen(pid); } catch (e) { this.disabled = false; W.msg($('mplm'), e.message); }
    };
    if (D.querySelector('#mob [data-pu]')) D.querySelector('#mob [data-pu]').onclick = async function () {
      try { await W.api('POST', '/api/recovery/plan/done', { date: 'aaj', party_id: P.party_id, done: false }); partyScreen(pid); } catch (e) { W.msg($('mplm'), e.message); }
    };
    $('mrec').onclick = async function () {
      var b = this, amt = +String($('mamt').value || '').replace(/,/g, ''), res = $('mres');
      if (!(amt > 0)) { W.msg(res, 'Write the amount'); return; }
      if (!confirm('Received Rs ' + fm(amt) + ' from ' + P.name + '?')) return;
      b.disabled = true;
      var done = function (head, left) {
        var t = 'Karvaan: ' + P.name + ': Rs ' + fm(amt) + ' received (' + (W.pkNow ? W.pkNow() : new Date()).toLocaleDateString('en-GB') + '). Thank you.' + (left != null ? ' Balance due: Rs ' + fm(left) : '');
        res.innerHTML = '<div class="ok"><b>' + head + '</b></div>' + (ph ? '<a class="btn wa" style="text-align:center;text-decoration:none" target="_blank" href="https://wa.me/' + ph + '?text=' + encodeURIComponent(t) + '">WhatsApp receipt to the customer</a>' : '<p class="muted">The party\'s phone number is not in the ERP, so WhatsApp cannot be sent.</p>') +
          '<button class="btn sec2" onclick="go(\'mobile\',\'due\')">Back to the list</button>';
      };
      try {
        var r = await W.api('POST', '/api/recovery/receive', { party_id: P.party_id, amount: amt, mode: $('mmode').value, note: $('mnote').value });
        done('Saved: ' + E(r.vno) + ', Rs ' + fm(r.amount), r.balance);
      } catch (e) {
        if (e.pending) { done('Sent for approval (' + E(e.number || '') + '). Rs ' + fm(amt) + ' will come into your cash after approval.', P.balance - amt); return; }
        b.disabled = false; W.msg(res, e.message);
      }
    };
  }

  /* ---------- v17px12c: the party's whole ledger (khata) ---------- */
  function drcr(v) { v = +v || 0; return fm(Math.abs(v)) + (v > 0.004 ? ' Dr' : v < -0.004 ? ' Cr' : ''); }
  async function ledgerScreen(pid) {
    shell(back('p' + pid, 'Party') + '<p class="muted">Loading...</p>');
    var F = M.lg && M.lg.pid === pid ? M.lg : (M.lg = { pid: pid, from: '', to: '' });
    var L = await get('/api/recovery/ledger/' + pid + '?from=' + encodeURIComponent(F.from) + '&to=' + encodeURIComponent(F.to));
    F.from = L.from; F.to = L.to;
    var h = back('p' + pid, L.name) + '<h2 style="margin-bottom:2px">Khata: ' + E(L.name) + '</h2><p class="muted" style="margin:0 0 8px">' + E(L.city) + (L.phone ? ' &middot; ' + E(L.phone) : '') + '</p>' +
      '<div class="dt"><label>From<input type="date" id="mlf" value="' + E(L.from) + '"></label><label>To<input type="date" id="mlt" value="' + E(L.to) + '"></label>' +
      '<button id="mlgo" class="btn" style="flex:0 0 auto;width:auto;margin:0;padding:10px 16px">Show</button></div>' +
      '<div class="fig" style="margin-top:10px"><div><span>Balance before (' + E(dmy(L.from)) + ')</span><b>Rs ' + drcr(L.opening) + '</b></div>' +
      '<div><span>Aakhri baqaya (' + E(dmy(L.to)) + ')</span><b' + (+L.closing > 0 ? ' class="late"' : '') + '>Rs ' + drcr(L.closing) + '</b></div>' +
      '<div><span>Bill / debit</span><b>Rs ' + fm(L.total_debit) + '</b></div><div><span>Received / credit</span><b>Rs ' + fm(L.total_credit) + '</b></div></div>' +
      '<div class="card" style="margin-top:10px;padding:6px 8px">' + (L.rows.length ? L.rows.map(function (r) {
        if (r.pending) return '<div class="lg" style="background:#fffbeb;cursor:default"><span><span class="n" style="color:#b45309">' + E(r.number) + '</span> <span class="chip no">' + E(r.kind) + '</span><br>' +
          '<span class="s">' + E(dmy(r.date)) + ' &middot; ' + E(r.desc) + '</span></span><span class="amt"><span class="s">rate ?</span><br><span class="bal">' + drcr(r.balance) + '</span></span></div>';
        return '<div class="lg" data-j="' + r.journal_id + '"><span><span class="n">' + E(r.number) + '</span> <span class="s">' + E(r.kind) + '</span><br><span class="s">' + E(dmy(r.date)) +
          (r.desc ? ' &middot; ' + E(r.desc) : '') + '</span></span><span class="amt">' + (+r.debit ? '<span class="dr">+' + fm(r.debit) + '</span>' : '') + (+r.debit && +r.credit ? '<br>' : '') +
          (+r.credit ? '<span class="cr">-' + fm(r.credit) + '</span>' : '') + '<br><span class="bal">' + drcr(r.balance) + '</span></span></div>';
      }).join('') : '<p class="muted">No entries in these dates.</p>') + '</div>' +
      '<p class="muted" style="font-size:12.5px;margin:4px 2px">Red (+) = bill / given to the party (they owe us), green (-) = received from the party. Click a line: full detail.</p>' +
      '<label class="chk" style="margin:6px 0"><input type="checkbox" id="mldet"> Items of the bills too</label>' +
      '<button id="mlpr" class="btn sec2">Khata print / PDF (Urdu + English)</button>';
    shell(h);
    $('mlgo').onclick = function () { F.from = $('mlf').value; F.to = $('mlt').value; ledgerScreen(pid); };
    [].forEach.call(D.querySelectorAll('#mob .lg[data-j]'), function (el) { el.onclick = function () { W.go('mobile', 'b' + el.getAttribute('data-j')); }; });
    $('mlpr').onclick = function () {
      W.open('/print/recovery-statement?party_id=' + pid + '&from=' + encodeURIComponent(F.from) + '&to=' + encodeURIComponent(F.to) + ($('mldet').checked ? '&det=1' : '') + '&print=1', '_blank');
    };
  }

  /* ---------- v17px12: one bill (or payment) in full ---------- */
  async function billScreen(jid) {
    shell(back('due', 'Recovery list') + '<p class="muted">Loading...</p>');
    var B = await get('/api/recovery/bill/' + jid), bk = back('p' + B.party_id, B.party), ph = phone92(B.phone);
    var bill = B.kind === 'bill', row = function (a, b, c) { return '<tr' + (c ? ' class="' + c + '"' : '') + '><td>' + a + '</td><td class="r">' + b + '</td></tr>'; };
    var h = '<div class="noprint">' + bk + '</div><div id="mbill"><h2 style="margin-bottom:2px">' + E(B.title || 'Bill') + ' ' + E(B.number) + '</h2>' +
      '<p class="muted" style="margin:0 0 8px">' + E(B.party) + (B.city ? ' &middot; ' + E(B.city) : '') + '<br>Tareekh ' + E(dmy(B.date)) +
      (bill && B.due_date ? ' &middot; Due ' + E(dmy(B.due_date)) : '') + (B.credit_days ? ' (' + B.credit_days + ' days credit)' : '') + (B.by ? ' &middot; ' + E(B.by) : '') +
      (B.trip ? ' &middot; Trip ' + E(B.trip) : '') + '</p>';
    if (bill) {
      h += '<div class="fig"><div><span>Bill total</span><b>Rs ' + fm(B.total) + '</b></div><div><span>Open on this bill</span><b' + (B.days_late ? ' class="late"' : '') + '>Rs ' + fm(B.open) +
        '</b>' + (B.days_late ? '<span class="late">' + B.days_late + ' days late</span>' : (+B.open > 0 ? '<span>on time</span>' : '<span>fully received</span>')) + '</div></div>';
      h += '<div class="card" style="margin-top:10px;padding:8px"><table class="bt"><tr><th>Item</th><th class="r">Qty</th><th class="r">Rate</th><th class="r">Amount</th></tr>' +
        B.lines.map(function (l) {
          return '<tr><td class="it">' + E(l.item) + (+l.disc > 0 ? '<div class="sm">Discount Rs ' + fm(l.disc) + '</div>' : '') + '</td><td class="r">' + fm(l.qty) + ' <span class="sm">' + E(l.unit || '') + '</span></td>' +
            '<td class="r">' + fm(l.rate) + '</td><td class="r">' + fm(l.net) + '</td></tr>';
        }).join('') + '</table><table class="bt" style="margin-top:6px">' +
        (+B.discount > 0 ? row('Items total', fm(B.subtotal)) + row('Bill discount', '- ' + fm(B.discount)) : '') +
        row('Bill total', 'Rs ' + fm(B.total), 'tot') + (+B.paid > 0 ? row('Cash received on the bill', 'Rs ' + fm(B.paid)) : '') +
        (+B.total - +B.paid - +B.open > 0.5 ? row('Received later', 'Rs ' + fm(+B.total - +B.paid - +B.open)) : '') + row('Balance', 'Rs ' + fm(B.open), 'tot') + '</table></div>';
      if (B.due_parts && B.due_parts.length) h += '<div class="card"><b>Credit in parts:</b>' + B.due_parts.map(function (d) { return '<div class="li"><span>' + E(dmy(d.due_date)) + (d.days != null ? ' <span class="s">(' + d.days + ' days)</span>' : '') + '<br><span class="s">' + E(d.items || '') + '</span></span><span class="amt">Rs ' + fm(d.amount) + '</span></div>'; }).join('') + '</div>';
    } else {
      h += '<div class="fig"><div><span>Amount</span><b>Rs ' + fm(B.amount) + '</b></div><div><span>' + (B.vtype === 'RV' ? 'Received in' : 'Left') + '</span><b>' +
        (B.vtype === 'RV' ? (B.paid_by.map(function (x) { return E(x.account); }).join(', ') || '-') : 'Rs ' + fm(B.open)) + '</b></div></div>';
      var EN = B.entries || [], td = 0, tc = 0;
      if (EN.length) {
        h += '<div class="card" style="margin-top:10px;padding:8px"><b>Full detail of the entry</b><table class="bt" style="margin-top:6px"><tr><th>Account</th><th class="r">Debit</th><th class="r">Credit</th></tr>' +
          EN.map(function (x) {
            td += +x.debit; tc += +x.credit;
            return '<tr><td class="it"' + (x.mine ? ' style="color:#1d4ed8"' : '') + '>' + E(x.account) + (x.memo ? '<div class="sm">' + E(x.memo) + '</div>' : '') + '</td>' +
              '<td class="r">' + (+x.debit ? fm(x.debit) : '') + '</td><td class="r">' + (+x.credit ? fm(x.credit) : '') + '</td></tr>';
          }).join('') + '<tr class="tot"><td>Total</td><td class="r">' + fm(td) + '</td><td class="r">' + fm(tc) + '</td></tr></table>' +
          '<p class="sm muted" style="margin:6px 0 0">' + (B.vtype === 'PV' ? 'Money paid to the party: debit in the party\'s account (they owe us).' : B.vtype === 'RV' ? 'Money received from the party: credit in the party\'s account.' : '') + '</p></div>';
      }
      if (B.parts && B.parts.length) h += '<div class="card"><b>Bills of this entry:</b><table class="bt" style="margin-top:6px"><tr><th>Bill</th><th>Due</th><th class="r">Amount</th><th class="r">Open</th></tr>' +
        B.parts.map(function (x) { return '<tr><td>' + E(x.memo || '-') + '</td><td>' + E(dmy(x.due_date)) + '</td><td class="r">' + fm(x.amount) + '</td><td class="r">' + fm(x.open) + '</td></tr>'; }).join('') + '</table></div>';
      if (B.made_at || B.approved_by) h += '<p class="sm muted">Made by: ' + E(B.by || '-') + (B.made_at ? ' (' + E(dmy(B.made_at.slice(0, 10)) + B.made_at.slice(10)) + ')' : '') + (B.approved_by ? ' &middot; Approve: ' + E(B.approved_by) : '') + '</p>';
      if (B.settled.length) h += '<div class="card" style="margin-top:10px"><b>Bills paid by this payment:</b>' + B.settled.map(function (x) { return '<div class="li"><span>' + E(x.bill) + ' <span class="s">' + E(dmy(x.date)) + '</span></span><span class="amt">Rs ' + fm(x.amount) + '</span></div>'; }).join('') + '</div>';
    }
    if (B.narration) h += '<p class="muted" style="font-size:13px">' + E(B.narration) + '</p>';
    h += '</div><div class="noprint btn2" style="margin-top:6px">' + (ph ? '<a id="mbwa" class="btn wa" style="text-align:center;text-decoration:none" target="_blank">WhatsApp</a>' : '') +
      '<button id="mbpr" class="btn sec2">Print</button></div>' + (ph ? '' : '<p class="muted noprint">The party\'s phone number is not in the ERP, so WhatsApp cannot be sent.</p>');
    shell(h);
    if (ph) {
      var t = 'Karvaan\n' + (B.title || 'Bill') + ': ' + B.number + ' (' + dmy(B.date) + ')\n' + B.party + '\n';
      if (bill) t += '\n' + B.lines.map(function (l) { return l.item + ': ' + fm(l.qty) + ' x ' + fm(l.rate) + ' = ' + fm(l.net); }).join('\n') +
        (+B.discount > 0 ? '\nDiscount: ' + fm(B.discount) : '') + '\n\nBill total: Rs ' + fm(B.total) + '\nBaqi: Rs ' + fm(B.open) + (B.due_date ? ' (due ' + dmy(B.due_date) + ')' : '');
      else t += 'Amount: Rs ' + fm(B.amount) + (B.narration ? '\n' + B.narration : '') + (+B.open > 0 ? '\nBaqi: Rs ' + fm(B.open) : '');
      $('mbwa').href = 'https://wa.me/' + ph + '?text=' + encodeURIComponent(t + '\nShukriya.');
    }
    $('mbpr').onclick = function () { W.print(); };
  }

  /* ---------- recovery: my cash, hand in at the shop ---------- */
  async function cashScreen() {
    shell(back() + '<p class="muted">Loading...</p>');
    var C = await get('/api/recovery/mine');
    var h = back() + '<h2>My collection cash</h2><div class="fig"><div><span>With me (approved)</span><b>Rs ' + fm(C.cash) + '</b></div><div><span>Waiting for approval</span><b>Rs ' + fm(C.pending_total) + '</b></div></div>' +
      '<div class="card" style="margin-top:10px"><h3 style="margin-top:0">Hand in at the shop</h3><label>Amount (Rs)<input id="mhamt" class="big" inputmode="decimal" value="' + (+C.cash > 0 ? C.cash : '') + '"></label>' +
      '<label>Kahan<select id="mhto" class="big"><option value="1100">Cash in Hand (office)</option><option value="1105">Cash at Counter</option></select></label>' +
      '<button id="mhgo" class="btn">Handed in</button><div id="mhres"></div></div>' +
      '<div class="card"><h3 style="margin-top:0">Today\'s collections (Rs ' + fm(C.today_total) + ')</h3>' + (C.today.map(function (x) { return '<div class="li"><span>' + E(x.party) + ' <span class="s">' + E(x.vno) + '</span></span><span class="amt">Rs ' + fm(x.amount) + '</span></div>'; }).join('') || '<p class="muted">None yet.</p>') + '</div>' +
      (C.pending.length ? '<div class="card"><h3 style="margin-top:0">Waiting for approval</h3>' + C.pending.map(function (x) { return '<div class="li"><span>' + E(x.number) + ' ' + (x.kind === 'handover' ? 'Handed in at the shop' : E(x.party)) + '</span><span class="amt">Rs ' + fm(x.amount) + '</span></div>'; }).join('') + '</div>' : '');
    shell(h);
    $('mhgo').onclick = async function () {
      var b = this, amt = +String($('mhamt').value || '').replace(/,/g, '');
      if (!(amt > 0)) { W.msg($('mhres'), 'Write the amount'); return; }
      if (!confirm('Rs ' + fm(amt) + ' handed in at the shop?')) return;
      b.disabled = true;
      try { await W.api('POST', '/api/recovery/handover', { amount: amt, to: $('mhto').value }); $('mhres').innerHTML = '<div class="ok">Handed in.</div>'; setTimeout(cashScreen, 1200); }
      catch (e) { if (e.pending) { $('mhres').innerHTML = '<div class="ok">Sent for approval (' + E(e.number || '') + ').</div>'; return; } b.disabled = false; W.msg($('mhres'), e.message); }
    };
  }

  /* ---------- approvals on the phone ---------- */
  async function apprScreen() {
    shell(back() + '<p class="muted">Loading...</p>');
    var L = await get('/api/approvals?status=pending');
    var h = back() + '<h2>Approvals (' + L.length + ')</h2>' + (L.map(function (r) {
      var st = r.stage === 'check' ? '<span class="badge o">Waiting for the accountant\'s check</span>' : '<span class="badge" style="background:#dbeafe;color:#1e3a8a">Final approval</span>';
      return '<div class="card" data-a="' + r.id + '"><div class="row1" style="justify-content:space-between"><b>' + E(r.label) + '</b>' + st + '</div>' +
        '<div class="muted" style="margin:4px 0">' + E(r.number) + ' &middot; ' + E(r.by) + ' &middot; ' + E(r.created_at) + (r.amount ? ' &middot; <b>Rs ' + fm(r.amount) + '</b>' : '') + '</div>' +
        '<div style="white-space:pre-wrap;font-size:13.5px">' + E(r.summary || '') + '</div><div class="row1" style="margin-top:8px">' +
        (can('check') && r.stage === 'check' && r.by !== (W.ME && W.ME.username) ? '<button data-do="check">Check (first approval)</button>' : '') +
        (can('approve') ? '<button data-do="approve">Approve</button>' : '') + (can('approve') ? '<button class="sec2" data-do="reject">Reject</button>' : '') + '</div><div class="ares"></div></div>';
    }).join('') || '<p class="muted">No entry pending.</p>');
    shell(h);
    [].forEach.call(D.querySelectorAll('#mob [data-a] button[data-do]'), function (b) {
      b.onclick = async function () {
        var card = b.closest('[data-a]'), id = card.getAttribute('data-a'), act = b.getAttribute('data-do'), r = L.filter(function (x) { return String(x.id) === id; })[0], body = {};
        if (act === 'reject') { var n = prompt('Reason for rejecting'); if (n === null) return; body.note = n; }
        if (act === 'approve' && r.stage === 'check') {
          if (!W.ME || (W.ME.role !== 'owner' && W.ME.role !== 'admin')) { W.msg(card.querySelector('.ares'), 'The accountant\'s check is needed first'); return; }
          if (!confirm('The accountant has not checked it yet. Approve anyway?')) return; body.skip_check = true;
        }
        b.disabled = true;
        try { await W.api('POST', '/api/approvals/' + id + '/' + act, body); card.querySelector('.ares').innerHTML = '<div class="ok">' + ({ check: 'Checked', approve: 'Approved', reject: 'Rejected' })[act] + '</div>'; [].forEach.call(card.querySelectorAll('button'), function (x) { x.disabled = true; }); }
        catch (e) { b.disabled = false; W.msg(card.querySelector('.ares'), e.message); }
      };
    });
  }

  /* ---------- owner: which salesman has which parties ---------- */
  async function repsScreen() {
    shell(back() + '<p class="muted">Loading...</p>');
    var R = await get('/api/mobile/reps'), F = { q: '', only: false };
    var h = back() + '<h2>Salesman\'s parties</h2><p class="muted" style="margin-top:0">A salesman with parties assigned sees orders and recovery for his own parties only. A salesman with no parties sees everyone.</p>' +
      '<div class="card"><div class="row1"><select id="mru" class="big" style="flex:1"><option value="">-- Choose the salesman --</option>' + R.users.map(function (u) { return '<option value="' + E(u.username) + '">' + E(u.name) + ' (' + u.parties + ' parties)</option>'; }).join('') + '<option value="-">(not assigned)</option></select></div>' +
      '<button id="mrgo" class="btn">Assign the ticked parties to this salesman</button><div id="mrres"></div></div>' +
      '<div class="row1"><input id="mrq" class="big" style="flex:1" placeholder="Search party"><label class="chk"><input type="checkbox" id="mronly"> Only parties without a salesman</label></div><div id="mrl"></div>';
    shell(h);
    var draw = function () {
      var q = F.q.toLowerCase(), list = R.parties.filter(function (p) { return (!F.only || !p.rep) && (!q || (p.name + ' ' + p.city).toLowerCase().indexOf(q) >= 0); });
      $('mrl').innerHTML = list.slice(0, 400).map(function (p) { return '<label class="li" style="cursor:pointer"><span><input type="checkbox" data-r="' + p.id + '"> <span class="n">' + E(p.name) + '</span><br><span class="s">' + E(p.city) + '</span></span><span class="amt s">' + (p.rep ? E(p.rep) : '-') + '</span></label>'; }).join('') +
        (list.length > 400 ? '<p class="muted">First 400; search to narrow down.</p>' : '');
    };
    $('mrq').oninput = function () { F.q = this.value; draw(); }; $('mronly').onchange = function () { F.only = this.checked; draw(); };
    draw();
    $('mrgo').onclick = async function () {
      var ids = [].map.call(D.querySelectorAll('#mrl [data-r]:checked'), function (c) { return +c.getAttribute('data-r'); }), u = $('mru').value;
      if (!u) { W.msg($('mrres'), 'Choose the salesman'); return; }
      if (!ids.length) { W.msg($('mrres'), 'Tick the parties'); return; }
      try { var r = await W.api('POST', '/api/mobile/reps', { party_ids: ids, username: u === '-' ? '' : u }); W.msg($('mrres'), r.changed + ' parties save ho gayin', true); setTimeout(repsScreen, 900); }
      catch (e) { W.msg($('mrres'), e.message); }
    };
  }

  W.SCREENS = W.SCREENS || {};
  W.SCREENS.mobile = async function (arg) {
    arg = String(arg || '');
    try {
      if (arg === 'due') return await dueList();
      if (/^p\d+$/.test(arg)) return await partyScreen(+arg.slice(1));
      if (/^b\d+$/.test(arg)) return await billScreen(+arg.slice(1));
      if (/^l\d+$/.test(arg)) return await ledgerScreen(+arg.slice(1));
      if (arg === 'rk' || arg === 'ra') return await planScreen(arg);
      if (arg === 'cash') return await cashScreen();
      if (arg === 'appr') return await apprScreen();
      if (arg === 'reps') return await repsScreen();
      return await home();
    } catch (e) { shell(back() + '<div class="msg e">' + E(e.message) + '</div>'); }
  };

  /* v15c: on the phone every screen fits the width - only up and down scrolling.
     iPhone: Safari zooms in when a box with small letters is tapped (the login boxes too) and stays zoomed, so the screen
     goes past the right edge; maximum-scale=1 stops that zoom (pinch zoom still works on the iPhone).
     The status bar at the bottom: short on the phone. A table wider than the phone scrolls inside its own box. */
  (function fit() {
    try {
      var ua = W.navigator.userAgent || '';
      if (/iphone|ipad|ipod/i.test(ua) || (/Macintosh/.test(ua) && W.navigator.maxTouchPoints > 1)) {
        var mv = D.querySelector('meta[name=viewport]');
        if (!mv) { mv = D.createElement('meta'); mv.name = 'viewport'; D.head.appendChild(mv); }
        mv.setAttribute('content', 'width=device-width,initial-scale=1,maximum-scale=1');
      }
      if (!$('mfit')) {
        var st = D.createElement('style'); st.id = 'mfit';
        st.textContent = '@media (max-width:760px){html,body{overflow-x:hidden;overflow-x:clip;max-width:100%}' +
          'body.cfm #cf-status{max-width:100vw;overflow:hidden;gap:8px;padding-left:10px;padding-right:10px}' +
          '#cf-status #cf-pr,#cf-status .cf-end>.cf-sp:last-child{font-size:0!important;white-space:nowrap}' +
          '#cf-status #cf-pr>*,#cf-status .cf-end>.cf-sp:last-child>*{font-size:12px}#cf-status #cf-pr svg,#cf-status .cf-end svg{margin-right:3px}' +
          '#cf-status .cf-end{min-width:0;flex:0 1 auto;gap:8px}#cf-status #sy-chip{min-width:0;max-width:34vw;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}' +
          '#main input:not([type=checkbox]):not([type=radio]),#main select,#main textarea{max-width:100%}#main img,#main video,#main canvas{max-width:100%}' +
          '#main pre{white-space:pre-wrap;word-break:break-word}.ad-grid{grid-template-columns:minmax(0,1fr)!important}.mfit-x{overflow-x:auto;max-width:100%;-webkit-overflow-scrolling:touch}}';
        D.head.appendChild(st);
      }
      var inBox = function (el) { for (var p = el.parentElement; p && p !== D.body; p = p.parentElement) { var ox = getComputedStyle(p).overflowX; if (ox === 'auto' || ox === 'scroll') return true; } return false; };
      var wide = function () {
        var vw = D.documentElement.clientWidth || W.innerWidth;
        if (vw > 760) return;
        var mn = $('main'); if (!mn) return;
        [].forEach.call(mn.querySelectorAll('table'), function (t) {           // a wide table: scrolls inside its own box
          if (!t.offsetParent || t.getBoundingClientRect().right <= vw + 1 || t.parentElement.closest('table') || inBox(t)) return;
          var d = D.createElement('div'); d.className = 'mfit-x'; t.parentNode.insertBefore(d, t); d.appendChild(t);
        });
        [].forEach.call(mn.querySelectorAll('span,a,b,label,p,li,small,em,strong,div'), function (el) {   // a long line that does not break: breaks
          if (el.closest('table,.mfit-x')) return;
          var r = el.getBoundingClientRect(); if (!r.width || r.right <= vw + 1) return;
          if (getComputedStyle(el).whiteSpace === 'nowrap' && !el.querySelector('table,input,select,textarea') && !inBox(el)) el.style.whiteSpace = 'normal';
        });
      };
      var tw = null, watch = function () { var mn = $('main'); if (!mn || mn._mfit) return !!mn; mn._mfit = 1;
        new MutationObserver(function () { clearTimeout(tw); tw = setTimeout(wide, 120); }).observe(mn, { childList: true, subtree: true }); return true; };
      if (!watch()) { var wn = 0, wt = setInterval(function () { if (watch() || ++wn > 100) clearInterval(wt); }, 150); }
      W.addEventListener('resize', function () { clearTimeout(tw); tw = setTimeout(wide, 200); });
    } catch (e) {}
  })();

  /* v17px12e: the office statement of a customer: goods gone without a bill (rate pending), under the statement */
  (function memo() {
    var n = 0, t = setInterval(function () {
      if (W.pdcMemo && !W.pdcMemo._ld) {
        var old = W.pdcMemo;
        W.pdcMemo = function (L) {
          var h = '';
          try { h = old(L) || ''; } catch (e) {}
          var LD = L && L.loads;
          if (!LD || !LD.length || (L.rows || []).some(function (r) { return r.pending; })) return h;   // v17px12f: they are lines of the statement now
          return h + '<div class="cf-panel"><div class="cf-hd"><span class="t">Goods sent, bill / rate still pending</span><span class="p">&middot; Not in the balance above. It comes in when the sale bill is made.</span></div>' +
            '<div class="cf-tw"><table class="cf-t"><thead><tr><th>Date</th><th>Slip / chalan</th><th class="l">Goods</th><th>By</th><th class="n">Rate</th></tr></thead><tbody>' +
            LD.map(function (x) {
              return '<tr><td>' + E(dmy(x.date)) + '</td><td>' + E(x.number) + '<br><span class="muted" style="font-size:11px">' + E(x.what) + '</span></td><td class="l">' +
                x.lines.map(function (l) { return E(l.item) + ': ' + fm(l.qty) + ' ' + E(l.unit) + (+l.rate ? ' @ ' + fm(l.rate) : ''); }).join('<br>') + (x.vehicle ? '<br><span class="muted">Vehicle: ' + E(x.vehicle) + '</span>' : '') +
                '</td><td>' + E(x.by) + '</td><td class="n">' + (x.rate_pending ? '<b style="color:#b45309">Rate pending</b>' : 'Rs ' + fm(x.known)) + '</td></tr>';
            }).join('') + '</tbody></table></div></div>';
        };
        W.pdcMemo._ld = true;
      }
      if (++n > 200) clearInterval(t);
    }, 300);
  })();

  /* v17px12f: a goods-without-a-bill line of the office statement stands out (pale yellow) */
  try {
    new MutationObserver(function () {
      var t = D.getElementById('ps_t'); if (!t || t._ld) return; t._ld = 1;
      [].forEach.call(t.querySelectorAll('tbody tr'), function (tr) { var c = tr.querySelector('td.l'); if (c && c.textContent.indexOf('\u26a0') === 0) tr.style.background = '#fffbeb'; });
    }).observe(D.body || D.documentElement, { childList: true, subtree: true });
  } catch (e) {}

  /* the menu line, the service worker, and the app opening on its own home screen */
  function menu() {
    if (!Array.isArray(W.MENU)) return false;
    if (W.IC && !W.IC.mob) W.IC.mob = 'M7 2h10v20H7zM11 18h2';
    if (!W.MENU.some(function (g) { return g.k === 'mob'; })) W.MENU.splice(1, 0, { k: 'mob', t: 'Mobile app', go: ['mobile'], p: 'view' });
    return true;
  }
  if (!menu()) { var n = 0, t = setInterval(function () { if (menu() || ++n > 50) clearInterval(t); }, 100); }
  try { if ('serviceWorker' in W.navigator) W.addEventListener('load', function () { W.navigator.serviceWorker.register('/sw.js').catch(function () {}); }); } catch (e) {}
  var appMode = standalone() || /[?&]app=1/.test(W.location.search);
  if (appMode) {
    var k = 0, tm = setInterval(function () {
      k++;
      if (W.ME && W.ME.username && $('main') && $('main').innerHTML && typeof W.go === 'function') { clearInterval(tm); if (!D.getElementById('mob')) W.go('mobile'); }
      else if (k > 100) clearInterval(tm);
    }, 150);
  }
})();
