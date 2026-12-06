/* Karvaan v12s - after a bill is saved: a clear "Saved" box with Print / Share / WhatsApp / View, and a fresh empty
   screen for the next bill (sale, purchase, returns, delivery chalan, contracts). Customer / vendor search box on these screens.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function fm(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 2}); }
  function fq(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
  function cur() { return Array.isArray(W.CUR) ? W.CUR : []; }
  var NAMES = {SI: 'Sale invoice', PI: 'Purchase invoice', SR: 'Sale return', PR: 'Purchase return', DC: 'Delivery chalan', PC: 'Purchase contract',
    SC: 'Sale contract', VR: 'Sale return to vendor', MS: 'Material sale', PB: 'Bardana purchase'};
  var DOCURL = /^\/api\/(invoices|chalans|contracts|returns\/vendor)$/;
  /* v12u: what goes to a customer is written in Roman Urdu with the Urdu beside it (the customers read Urdu) */
  var CUST = {SI: 1, SR: 1, MS: 1, DC: 1, SC: 1, VR: 1};
  var UR = {SI: 'Sale invoice / Bill / فروخت کا بل', MS: 'Sale invoice / Bill / فروخت کا بل',
    SR: 'Sale return / Wapsi ka bill / واپسی کا بل', VR: 'Sale return / Wapsi ka bill / واپسی کا بل',
    DC: 'Delivery chalan / ڈلیوری چالان', SC: 'Sale contract / Sauda / سودا'};
  var W2 = {date: ['Date', 'Date / Tareekh / تاریخ'], cust: ['Customer', 'Customer / Gahak / گاہک'], veh: ['Vehicle', 'Vehicle / Gaari / گاڑی'],
    drv: ['Driver', 'Driver / ڈرائیور'], disc: ['Discount', 'Discount / Riayat / رعایت'], tot: ['Total', 'Total / Kul raqam / کل رقم'],
    paid: ['Paid', 'Paid / Wusool / وصول'], bal: ['Balance', 'Balance / Baqaya / بقایا'], due: ['Due', 'Due / Adaigi / ادائیگی'],
    val: ['Value', 'Value / Sauda ki raqam / سودے کی رقم'], days: ['days credit', 'days credit / din udhaar / دن ادھار'],
    thanks: ['', 'Thank you / Shukriya / شکریہ']};
  function w2(k, L) { return W2[k][CUST[L.dt] ? 1 : 0]; }
  function title2(L, d) { return CUST[L.dt] ? UR[L.dt] : ((d && d.title) || NAMES[L.dt] || 'Bill'); }

  if (!$('svcss')) {
    var st = D.createElement('style'); st.id = 'svcss';
    st.textContent = '.sv-box{border:2px solid #16a34a;background:#f0fdf4;border-radius:12px;padding:12px 14px;margin:0 0 12px;box-shadow:0 2px 10px rgba(22,163,74,.15)}' +
      '.sv-box.p{border-color:#d97706;background:#fffbeb;box-shadow:0 2px 10px rgba(217,119,6,.15)}.sv-t{font-size:18px;font-weight:800;color:#166534}.sv-box.p .sv-t{color:#92400e}' +
      '.sv-s{color:#334155;margin:3px 0 8px}.sv-a{display:flex;flex-wrap:wrap;gap:8px}.sv-a button{min-width:92px}.sv-x{float:right;cursor:pointer;color:#64748b;font-size:20px;line-height:1;padding:0 4px}' +
      '.sv-w{margin-top:8px;font-size:13px;color:#92400e;background:#fef3c7;border-radius:8px;padding:6px 8px}.sv-n{font-size:12px;color:#64748b;margin-top:6px}.sv-d{font-size:12.5px;color:#334155;margin-top:8px;line-height:1.45}' +
      '.sv-q{width:100%;box-sizing:border-box;margin-bottom:4px}.sv-c{font-size:11px;color:#64748b;font-weight:400}';
    D.head.appendChild(st);
  }

  /* ---------------- calls in flight (the screen is made empty only after every follow-up call is done) ---------------- */
  var INF = 0, LASTACT = 0, TODO = null;
  function partyText() {
    var s = $('dp');
    if (!s || s.selectedIndex < 0) return '';
    var o = s.options[s.selectedIndex];
    return o && o.value ? o.text : (o && /walk-in/i.test(o.text) ? 'Walk-in customer' : '');
  }
  var api0 = W.api;
  W.api = function (m, u, b) {
    var path = String(u || '').split('?')[0], c = cur(), doc = m === 'POST' && DOCURL.test(path) && c[0] === 'doc';
    var info = doc ? {dt: String(c[1] || W.DT || ''), party: partyText(), url: path} : null;
    INF++; LASTACT = Date.now();
    var p;
    try { p = api0.apply(this, arguments); } catch (x) { INF--; throw x; }
    return Promise.resolve(p).then(function (r) {
      INF--; LASTACT = Date.now();
      if (info && r && typeof r === 'object') { info.r = r; queue(info); }
      return r;
    }, function (e) {
      INF--; LASTACT = Date.now();
      if (info && e && e.pending) { info.pending = true; info.number = e.number || ''; info.message = e.message || ''; queue(info); }
      throw e;
    });
  };
  function queue(info) {
    TODO = info;
    var t0 = Date.now();
    (function wait() {
      if (TODO !== info) return;
      if ((INF > 0 || Date.now() - LASTACT < 350) && Date.now() - t0 < 5000) return setTimeout(wait, 100);
      TODO = null;
      fresh(info);
    })();
  }

  /* ---------------- the saved box on a fresh, empty screen ---------------- */
  var LAST = null;
  function fresh(info) {
    var c = cur();
    if (c[0] !== 'doc' || String(c[1] || '') !== info.dt) return;          // the user went to another screen meanwhile
    var r = info.r || {}, dt = info.dt;
    var id = r.id, num = r.number || '', tot = r.total;
    if (dt === 'VR' && r.sale_return) { id = r.sale_return.id; num = r.sale_return.number + (r.purchase_return ? ' and ' + r.purchase_return.number : ''); tot = r.sale_return.total; }
    var kind = /chalans/.test(info.url) ? 'chalan' : /contracts/.test(info.url) ? 'contract' : 'invoice';
    LAST = {dt: dt, id: id, number: num, total: tot, party: info.party, pending: !!info.pending, pnum: info.number, message: info.message || '',
      kind: kind, print: id ? '/print/' + kind + '/' + id : '', warnings: (r.warnings || []).concat(r.sale_return ? (r.sale_return.warnings || []).concat((r.purchase_return || {}).warnings || []) : []),
      extra: [r.tins, r.fare ? 'Vehicle fare Rs ' + fm(r.fare) + ' added' : '', r.po ? 'Against ' + r.po + ' (P.O. now ' + (r.po_status || '') + ')' : '',
        r.driver_fare ? 'Freight paid to driver Rs ' + fm(r.driver_fare.amount) + ' saved as ' + r.driver_fare.vno + ' against this bill (vendor\'s account); still to pay the vendor on it Rs ' + fm(r.driver_fare.left) : ''].filter(Boolean), text: ''};
    LAST.said = said();
    if (dt === 'PI' && typeof W.priceAfterSave === 'function' && W.priceAfterSave(LAST)) return;   // v13b: Update Product Price opens instead
    var old = $('dsb');
    W.go('doc', dt);
    var t0 = Date.now();
    (function wait() {
      var b = $('dsb');
      if ((!b || b === old) && Date.now() - t0 < 6000) return setTimeout(wait, 80);
      setTimeout(show, 250);
    })();
    if (!LAST.pending && id) detail(LAST);
  }
  function said() {                         // what the bill screen itself said after saving (fare, tins, due parts, expiry...), without its links
    var dm = $('dm'); if (!dm) return [];
    var c = dm.cloneNode(true);
    c.querySelectorAll('a,button').forEach(function (x) { x.remove(); });
    return [].map.call(c.querySelectorAll('.msg'), function (x) { return x.textContent.replace(/\s*(\u00b7\s*)+$/, '').replace(/\s+/g, ' ').trim(); })
      .filter(function (t) { return t && !/^Saved [A-Z]+-\d+\.?$/.test(t); });
  }
  function show() {
    var L = LAST, m = $('main');
    if (!L || !m || cur()[0] !== 'doc' || String(cur()[1] || '') !== L.dt) return;
    var x = $('svbox'); if (x) x.remove();
    var box = D.createElement('div'); box.id = 'svbox'; box.className = 'sv-box' + (L.pending ? ' p' : '');
    var name = NAMES[L.dt] || 'Entry';
    if (L.pending) {
      box.innerHTML = '<span class="sv-x" title="Close">&times;</span><div class="sv-t">&#9203; Sent for approval' + (L.pnum ? ' as ' + esc(L.pnum) : '') + '</div>' +
        '<div class="sv-s">' + esc(name) + (L.party ? ' &middot; ' + esc(L.party) : '') + '. It is saved in the books when the owner / manager approves it.</div>' +
        '<div class="sv-a"><button type="button" class="sec2" data-sv="mine">My entries</button></div><div class="sv-n">The screen is empty again for the next ' + esc(name.toLowerCase()) + '.</div>';
    } else {
      box.innerHTML = '<span class="sv-x" title="Close">&times;</span><div class="sv-t">&#10004; Saved ' + esc(L.number) + '</div>' +
        '<div class="sv-s">' + esc(name) + (L.party ? ' &middot; ' + esc(L.party) : '') + (L.total != null ? ' &middot; <b>Rs ' + fm(L.total) + '</b>' : '') + '</div>' +
        '<div class="sv-a">' + (L.print ? '<button type="button" data-sv="print">Print</button>' : '') +
        (navigator.share ? '<button type="button" class="sec2" data-sv="share">Share</button>' : '') + '<button type="button" class="sec2" data-sv="wa">WhatsApp</button>' +
        (L.print ? '<button type="button" class="sec2" data-sv="view">View</button>' : '') + '</div>' +
        (L.said && L.said.length ? '<div class="sv-d">' + L.said.map(esc).join('<br>') + '</div>' : (L.extra.length ? '<div class="sv-n">' + L.extra.map(esc).join(' &middot; ') + '</div>' : '') +
          (L.warnings.length ? '<div class="sv-w">' + L.warnings.map(esc).join('<br>') + '</div>' : '')) +
        '<div class="sv-n">The screen is empty again for the next ' + esc(name.toLowerCase()) + '.</div>';
    }
    var h2 = m.querySelector('h2');
    if (h2 && h2.parentNode === m) m.insertBefore(box, h2.nextSibling); else m.insertBefore(box, m.firstChild);
    box.querySelector('.sv-x').onclick = function () { box.remove(); };
    box.querySelectorAll('[data-sv]').forEach(function (b) { b.onclick = function () { act(b.getAttribute('data-sv')); }; });
    try { W.scrollTo({top: 0, behavior: 'smooth'}); } catch (e) { W.scrollTo(0, 0); }
  }
  function act(a) {
    var L = LAST; if (!L) return;
    if (a === 'mine') return W.go('myentries');
    if (a === 'print') return W.open(L.print + '?print=1', '_blank');
    if (a === 'view') return W.open(L.print, '_blank');
    var t = L.text || basic(L);
    if (a === 'share' && navigator.share) { navigator.share({title: title2(L) + ' ' + L.number, text: t}).catch(function () {}); return; }
    W.open('https://wa.me/?text=' + encodeURIComponent(t), '_blank');
  }
  function company() { return (W.ME && (W.ME.company || W.ME.company_name)) || 'My Company'; }
  function basic(L) {
    return company() + '\n' + title2(L) + ' ' + L.number + (L.party ? '\n' + (/^P/.test(L.dt) ? 'Vendor: ' : w2('cust', L) + ': ') + L.party : '') +
      (L.total != null ? '\n' + w2('tot', L) + ': Rs ' + fm(L.total) : '');
  }
  function detail(L) {                       // the bill's lines for the message (fetched now, so Share works at once on a tap)
    var u = L.kind === 'chalan' ? '/api/chalans/' + L.id : L.kind === 'contract' ? '/api/contracts/' + L.id : '/api/invoices/' + L.id;
    api0('GET', u, 0, 0, 0, 1).then(function (d) {
      if (!d || LAST !== L) return;
      var t = [company(), title2(L, d) + ' ' + (d.number || L.number), w2('date', L) + ': ' + dmy(d.date)];
      if (d.party) t.push((/^P/.test(L.dt) ? 'Vendor: ' : w2('cust', L) + ': ') + d.party);
      if (L.kind === 'chalan') { if (d.vehicle) t.push(w2('veh', L) + ': ' + d.vehicle); if (d.driver) t.push(w2('drv', L) + ': ' + d.driver); }
      (d.lines || []).forEach(function (l) {
        var q = fq(l.qty) + ' ' + (l.unit || '') + (l.kg && l.unit === 'bag' ? ' (' + fq(l.kg) + ' kg)' : '');
        t.push('- ' + l.item + ': ' + q + (l.rate && L.kind !== 'chalan' ? ' x ' + fm(l.rate) + (+l.disc ? ' - ' + (CUST[L.dt] ? 'riayat' : 'disc') + ' ' + fm(l.disc) : '') + ' = ' + fm(l.amount != null ? l.amount : l.value) : '') +
          (L.kind === 'invoice' && l.credit_days != null && d.due_parts && d.due_parts.length ? ' (' + l.credit_days + ' ' + w2('days', L) + ')' : ''));
      });
      if (L.kind === 'invoice') {
        if (+d.discount) t.push(w2('disc', L) + ': Rs ' + fm(d.discount));
        t.push(w2('tot', L) + ': Rs ' + fm(d.total));
        if (+d.paid) t.push(w2('paid', L) + ': Rs ' + fm(d.paid) + '\n' + w2('bal', L) + ': Rs ' + fm(d.balance));
        if (d.due_parts && d.due_parts.length > 1 && +d.balance) d.due_parts.forEach(function (p) { t.push(w2('due', L) + ' ' + dmy(p.due_date) + ': Rs ' + fm(p.amount)); });
        else if (d.due_date && +d.balance) t.push(w2('due', L) + ': ' + dmy(d.due_date));
      } else if (L.kind === 'contract' && d.total_value) t.push(w2('val', L) + ': Rs ' + fm(d.total_value));
      if (CUST[L.dt]) t.push(w2('thanks', L));
      L.text = t.join('\n');
    }).catch(function () {});
  }

  /* ---------------- customer / vendor search box ---------------- */
  function enhance() {
    var s = $('dp');
    if (!s || s.tagName !== 'SELECT' || s.getAttribute('data-svq') || s.options.length < 3 || !$('main') || !$('main').contains(s)) return;
    s.setAttribute('data-svq', '1');
    var all = [].map.call(s.options, function (o) { return {v: o.value, t: o.text}; });
    var phone = {};
    (W.PARTS || []).forEach(function (p) { phone[String(p.id)] = String(p.phone || '').replace(/\D/g, ''); });
    var who = /^(PI|PR)$/.test(String(W.DT || '')) ? 'vendor' : (/^(SI|SR|MS|DC)$/.test(String(W.DT || '')) ? 'customer' :
      (/supplier|vendor|mill/i.test((s.parentNode && s.parentNode.textContent) || '') ? 'vendor' : 'customer'));
    var q = D.createElement('input'); q.type = 'search'; q.className = 'sv-q'; q.id = 'dpq'; q.autocomplete = 'off';
    q.placeholder = 'Search ' + who + ' (name or phone)';
    var cnt = D.createElement('span'); cnt.className = 'sv-c';
    s.parentNode.insertBefore(q, s); s.parentNode.insertBefore(cnt, s.nextSibling);
    var tm = null, sent = s.value;                 // v12v: the party the screen last heard about (fast typing used to lose the change)
    s.addEventListener('change', function () { sent = s.value; });
    q.oninput = function () {
      var k = q.value.trim().toLowerCase(), kd = k.replace(/\D/g, ''), was = s.value;
      /* v17pw8: the closest name first (exact, then starting with what is typed, then a word starting with it, then anywhere),
         so "an traders" picks AN TRADERS, not KHAN TRADERS */
      var rank = function (o) {
        var t = o.t.toLowerCase().replace(/\s*\((supplier|customer|transporter)\)\s*$/, '');
        if (t === k) return 0;
        if (t.indexOf(k) === 0) return 1;
        if ((' ' + t).indexOf(' ' + k) >= 0) return 2;
        if (t.indexOf(k) >= 0) return 3;
        return (kd.length >= 3 && (phone[o.v] || '').indexOf(kd) >= 0) ? 4 : -1;
      };
      var list = !k ? all.slice() : [all[0]].concat(all.slice(1).map(function (o, i) { return {o: o, r: rank(o), i: i}; })
        .filter(function (x) { return x.r >= 0; }).sort(function (a, b) { return a.r - b.r || a.i - b.i; }).map(function (x) { return x.o; }));
      s.innerHTML = list.map(function (o) { return '<option value="' + esc(o.v) + '">' + esc(o.t) + '</option>'; }).join('');
      var vals = list.map(function (o) { return o.v; });
      var pick = vals.indexOf(was) >= 0 && (was || !k) ? was : (k && list.length > 1 ? list[1].v : was);
      if (vals.indexOf(pick) < 0) pick = vals[0];
      s.value = pick;
      cnt.textContent = k ? (list.length - 1) + ' found' : '';
      clearTimeout(tm);
      if (pick !== sent) tm = setTimeout(function () { if (s.value !== sent) s.dispatchEvent(new Event('change', {bubbles: true})); }, 350);
    };
    q.onkeydown = function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); s.focus(); } };
  }
  var mo = new MutationObserver(function () { if (cur()[0] === 'doc' && $('dp') && !$('dp').getAttribute('data-svq')) setTimeout(enhance, 30); });
  function watch() { var m = $('main'); if (m && !m._svw) { m._svw = 1; mo.observe(m, {childList: true, subtree: true}); } }
  watch();
  var sh = W.shell;
  if (typeof sh === 'function') W.shell = function () { var x = sh.apply(this, arguments); setTimeout(watch, 0); return x; };
})();
