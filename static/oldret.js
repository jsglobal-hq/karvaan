/* v17qh: Sale return sent straight to vendor / mill — option for an OLD bill made before the software.
   The "Original sale invoice" list gets "Old bill (before software)". Choosing it shows a box for the
   paper bill number and an "+ Add item" button; items, party rate and mill rate are typed by hand.
   The server books it the same way (party at party rate, mill at mill rate, difference to 5701). */
(function () {
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.SCREENS.doc !== 'function' || W.__oldret17qh) return;
  W.__oldret17qh = 1;

  function $(i) { return D.getElementById(i); }
  function isOld() { return W.DT === 'VR' && !!$('dr2') && $('dr2').value === 'OLD'; }
  function say(t) {
    if (typeof W.msg === 'function') { W.msg($('dm'), t); return; }
    var m = $('dm'); if (m) m.innerHTML = '<div class="msg e">' + t + '</div>';
  }
  function addOpt() {
    var s = $('dr2');
    if (!s || [].some.call(s.options, function (o) { return o.value === 'OLD'; })) return;
    var o = D.createElement('option');
    o.value = 'OLD';
    o.textContent = 'Old bill (before software)';
    s.appendChild(o);
  }
  function box(show) {
    var s = $('dr2'), b = $('orbox');
    if (!b && s) {
      var lab = s.closest('label') || s.parentNode;
      lab.insertAdjacentHTML('afterend',
        '<span id="orbox" style="display:none">' +
        '<label>Old bill number<input id="orno" style="width:130px" placeholder="paper bill no."></label> ' +
        '<button type="button" class="btn" id="oradd">+ Add item</button></span>');
      b = $('orbox');
      $('oradd').onclick = function () { DL.push({}); W.drawL(); };
    }
    if (b) b.style.display = show ? '' : 'none';
  }

  var _doc = W.SCREENS.doc;
  W.SCREENS.doc = async function (t) {
    var r = await _doc.apply(this, arguments);
    try {
      var s = $('dr2');
      if (W.DT === 'VR' && s && !s.__oldret) {
        s.__oldret = 1;
        addOpt();
        /* the list is rebuilt whenever the party changes: put the option back and hide the box */
        new MutationObserver(function () { addOpt(); box(isOld()); }).observe(s, { childList: true });
        var orig = s.onchange;
        s.onchange = async function () {
          if (s.value === 'OLD') {
            DL = [{}];
            box(true);
            W.drawL();
            if ($('orno')) $('orno').focus();
            return;
          }
          box(false);
          if (typeof orig === 'function') return orig.apply(this, arguments);
        };
      }
    } catch (x) {}
    return r;
  };

  var _sub = W.submitDoc;
  if (typeof _sub === 'function') W.submitDoc = async function () {
    if (!isOld()) return _sub.apply(this, arguments);
    var no = (($('orno') && $('orno').value) || '').trim();
    var pid = $('dp') ? $('dp').value : '';
    if (!pid) { say('Choose the customer'); return; }
    if (!no) { say('Write the old bill number (bill made before the software)'); if ($('orno')) $('orno').focus(); return; }
    var api = W.api;
    W.api = function (m, u, b) {
      if (m === 'POST' && u === '/api/returns/vendor' && b && b.sale_invoice_id === 'OLD') {
        b.sale_invoice_id = '';
        b.party_id = pid;
        b.old_bill = no;
      }
      return api.apply(this, arguments);
    };
    try { return await _sub.apply(this, arguments); } finally { W.api = api; }
  };
})();

/* v17qi: Godown slip -> bill screen. What the office changes there (qty, rate, discount, cash, gaadi, kiraya, udhaar din, date,
   narration) is kept by itself in this browser, so going back and opening the slip again shows the same figures.
   The kept figures go away once the slip is no longer open (bill made / cancelled), when the slip itself is edited,
   after 10 days, or with "Slip wali qty / rate wapas laayein". */
(function () {
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.SCREENS.gslips !== 'function' || W.__gsdraft17qi) return;
  W.__gsdraft17qi = 1;

  var PFX = 'gsbill-draft:', DAYS = 10, IDS = ['gbd', 'gbc', 'gbpaid', 'gbv', 'gbp', 'gbdisc', 'gbn'];
  var CUR = null;                                   // {id, base} while a slip's bill screen is open

  function $(i) { return D.getElementById(i); }
  function key(id) { return PFX + ((W.ME && W.ME.username) || '') + ':' + id; }
  function rd(id) {
    try { var d = JSON.parse(W.localStorage.getItem(key(id)) || 'null'); if (d && Date.now() - (+d.ts || 0) < DAYS * 864e5) return d; } catch (e) {}
    return null;
  }
  function wr(id, d) { try { W.localStorage.setItem(key(id), JSON.stringify(d)); } catch (e) {} }
  function rm(id) { try { W.localStorage.removeItem(key(id)); } catch (e) {} }
  function sweep() {
    try {
      for (var i = W.localStorage.length - 1; i >= 0; i--) {
        var k = W.localStorage.key(i);
        if (!k || k.indexOf(PFX) !== 0) continue;
        var d = null;
        try { d = JSON.parse(W.localStorage.getItem(k) || 'null'); } catch (e) {}
        if (!d || Date.now() - (+d.ts || 0) > DAYS * 864e5) W.localStorage.removeItem(k);
      }
    } catch (e) {}
  }
  function snap() {
    var s = {f: {}, q: [], r: []};
    IDS.forEach(function (i) { var e = $(i); if (e) s.f[i] = e.value; });
    [].forEach.call(D.querySelectorAll('#main .gb-q'), function (e) { s.q[+e.getAttribute('data-i')] = e.value; });
    [].forEach.call(D.querySelectorAll('#main .gb-r'), function (e) { s.r[+e.getAttribute('data-i')] = e.value; });
    return s;
  }
  function same(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
  function fire(e) {
    try { e.dispatchEvent(new Event('input', {bubbles: true})); } catch (x) {}
    try { e.dispatchEvent(new Event('change', {bubbles: true})); } catch (x) {}
  }
  function put(e, v) { if (e && v != null && e.value !== v) { e.value = v; fire(e); } }
  function apply(s) {
    IDS.forEach(function (i) { put($(i), s.f[i]); });
    [].forEach.call(D.querySelectorAll('#main .gb-q'), function (e) { put(e, s.q[+e.getAttribute('data-i')]); });
    [].forEach.call(D.querySelectorAll('#main .gb-r'), function (e) { put(e, s.r[+e.getAttribute('data-i')]); });
  }
  function onBill() { return !!(CUR && $('gbgo') && D.querySelector('#main .gb-q')); }
  function save() {
    if (!onBill()) return;
    var now = snap();
    if (same(now, CUR.base)) rm(CUR.id); else wr(CUR.id, {ts: Date.now(), base: CUR.base, now: now});
  }
  function note(id) {
    var go = $('gbgo');
    if (!go || $('gsdnote')) return;
    go.parentNode.insertAdjacentHTML('beforebegin',
      '<div id="gsdnote" class="msg k" style="margin-top:8px">Pichli dafa ki tabdeeliyan wapas aa gayi hain (ye khud save hoti hain). ' +
      '<a href="javascript:void 0" id="gsdreset">Slip wali qty / rate wapas laayein</a></div>');
    $('gsdreset').onclick = function () { rm(id); CUR = null; W.go('gslips', String(id)); };
  }
  function wire(id) {
    CUR = {id: id, base: snap()};
    var d = rd(id);
    if (d && same(d.base, CUR.base)) {
      if (!same(d.now, CUR.base)) { apply(d.now); note(id); }
    } else if (d) {
      rm(id);                                       // the slip itself was changed (Slip edit): its new figures win
    }
  }

  var main = $('main');
  if (main) { main.addEventListener('input', save, true); main.addEventListener('change', save, true); }

  var _gs = W.SCREENS.gslips;
  W.SCREENS.gslips = async function (arg) {
    CUR = null;
    var r = await _gs.apply(this, arguments);
    try {
      var a = String(arg == null ? '' : arg);
      if (/^\d+$/.test(a)) {
        if ($('gbgo') && D.querySelector('#main .gb-q')) wire(+a);
        else rm(+a);                                // bill made or slip cancelled: nothing to keep
      } else {
        sweep();
      }
    } catch (x) {}
    return r;
  };
})();

/* v17ql: Sale invoices list - an "Edit" button on every posted sale bill (admin / owner). It opens "Bill edit (number wahi
   rahega)" with that bill already loaded: change item, qty or rate, add / remove lines, Save - the bill keeps its number. */
(function () {
  var W = window, D = document;
  if (W.__siedit17ql || typeof W.SCREENS !== 'object') return;
  W.__siedit17ql = 1;

  function boss() { var r = String((W.ME && W.ME.role) || ''); return r.split('+').some(function (x) { return x === 'admin' || x === 'owner'; }); }
  function onList() { return W.CUR && W.CUR[0] === 'cf_sales'; }
  function add() {
    if (!onList() || !boss() || typeof W.SCREENS.invedit !== 'function') return;
    [].forEach.call(D.querySelectorAll('#main tr'), function (tr) {
      if (tr.__siedit) return;
      var no = tr.querySelector('.cf-vno'), acts = tr.querySelector('.cf-acts'), st = tr.querySelector('.cf-st');
      if (!no || !acts) return;
      var num = (no.textContent || '').trim();
      if (!/^SI-/.test(num) || (st && !/confirm|posted/i.test(st.textContent || ''))) return;
      tr.__siedit = 1;
      var b = D.createElement('button');
      b.type = 'button';
      b.className = 'cf-btn xs';
      b.title = 'Bill edit: the number stays the same';
      b.textContent = 'Edit';
      b.onclick = function (e) { e.preventDefault(); e.stopPropagation(); W.go('invedit', num); };
      var first = acts.querySelector('[data-act="print"]');
      acts.insertBefore(b, first ? first.nextSibling : null);
    });
  }
  var t = null;
  function soon() { if (t) return; t = setTimeout(function () { t = null; try { add(); } catch (x) {} }, 60); }
  var main = D.getElementById('main');
  if (main && W.MutationObserver) new MutationObserver(soon).observe(main, {childList: true, subtree: true});
  soon();
})();
