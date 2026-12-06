/* Karvaan v16a - sale invoice lists show the sale invoices made directly; counter (POS) bills apart (Show: direct /
   counter / all). Counter bills now have their own serial (POS-S00001), made on the server. (c) Karvaan, Karachi. */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  var SHOW = {inv: 'no', cf: 'no', rg: 'no'};
  var OPTS = '<option value="no">Sale invoices (direct)</option><option value="only">Counter POS bills</option><option value="all">All</option>';
  var _api = W.api;
  W.api = function (method, url, body) {
    try {
      if (method === 'GET' && typeof url === 'string') {
        if (url.indexOf('/api/invoices?') === 0 && $('ig') && $('it') && url.indexOf('&pos=') < 0) {
          var a = Array.prototype.slice.call(arguments); a[1] = url + '&pos=' + ($('ipos') ? $('ipos').value : SHOW.inv); return _api.apply(this, a);
        }
        if (url.indexOf('/api/cfm/invoice-lines?type=SI') === 0 && $('rg_go') && url.indexOf('ids=') < 0 && url.indexOf('&pos=') < 0) {
          var c = Array.prototype.slice.call(arguments); c[1] = url + '&pos=' + ($('rg_pos') ? $('rg_pos').value : SHOW.rg); return _api.apply(this, c);
        }
        if (url.indexOf('/api/cfm/invoices?type=SI') === 0 && $('iv_go') && url.indexOf('&pos=') < 0) {
          var b = Array.prototype.slice.call(arguments); b[1] = url + '&pos=' + ($('iv_pos') ? $('iv_pos').value : SHOW.cf); return _api.apply(this, b);
        }
      }
    } catch (x) {}
    return _api.apply(this, arguments);
  };
  function addSelects() {
    var it = $('it'), ig = $('ig');
    if (it && ig && !$('ipos')) {                       /* Sales > Sale ledger (classic list) */
      var lab = it.closest('label');
      if (lab) {
        lab.insertAdjacentHTML('afterend', '<label>Show<select id="ipos">' + OPTS + '</select></label>');
        $('ipos').value = SHOW.inv;
        $('ipos').onchange = function () { SHOW.inv = this.value; ig.click(); };
      }
    }
    var go = $('iv_go'), f3 = $('iv_f3');
    if (go && f3 && /^SI/.test(f3.getAttribute('placeholder') || '') && !$('iv_pos')) {   /* Sales > Sale invoices list */
      go.insertAdjacentHTML('beforebegin', '<label>Show<select id="iv_pos">' + OPTS + '</select></label>');
      $('iv_pos').value = SHOW.cf;
      $('iv_pos').onchange = function () { SHOW.cf = this.value; go.click(); };
    }
  }
  function addLedger() {                                /* Sales > Sale ledger (Classic, bill lines) */
    var go = $('rg_go'), f3 = $('rg_f3'), lab = f3 && f3.closest('label');
    if (!go || $('rg_pos') || !lab || !/^\s*Customer/.test(lab.textContent)) return;
    go.insertAdjacentHTML('beforebegin', '<label>Show<select id="rg_pos">' + OPTS + '</select></label>');
    $('rg_pos').value = SHOW.rg;
    $('rg_pos').onchange = function () { SHOW.rg = this.value; go.click(); };
  }
  var queued = false;
  if (D.body) new MutationObserver(function () {
    if (queued) return; queued = true;
    setTimeout(function () { queued = false; try { addSelects(); } catch (x) {} try { addLedger(); } catch (x) {} }, 60);
  }).observe(D.body, {childList: true, subtree: true});
})();
